# -*- coding: utf-8 -*-
# MyFreeCams — TVBox py 源（直播 cam 站）
# host: app.myfreecams.com（主域 myfreecams.com）
#
# 站点结构（2026-10-24 实测）：
#   列表数据不在网页 HTML 里，走站方自己的 FCS 长连接协议：
#   wss://wchatXX.myfreecams.com/fcsl 游客登录后，服务器持续
#   推送 type 20 的主播状态包（URL 编码 JSON：nm 房间名、uid、
#   u.camserv 视频服务器编号、u.phase、m.camscore/m.rc 在线
#   人数、m.continent 大洲、u.country 国家）。源里用原始
#   socket 实现极简 WebSocket 客户端收一段时间的快照（带
#   120 秒缓存），本地排序/过滤/切页——站方没有服务端分页，
#   分页是对同一次实时快照的切分，缓存期内页间不重叠。
#   分类 = 全部在线（按 camscore 排序）/ 新主播（注册 30 天
#   内，与站内 selection 口径一致）/ 六大洲（按 m.continent
#   过滤）。站内标签（tags）不随状态包下发，无法据此过滤，
#   故未做标签分类。
#   封面 = 实时快照图（已验真 JPEG 魔数）：
#   https://snap.mfcimg.com/snapimg/{视频服务器数字}/
#   427x240/mfc_{uid+100000000}
#   播放 = Wowza HLS（普通 GET 实测 #EXTM3U + 子清单 + 分片）：
#   https://{video主机}.myfreecams.com/NxServer/ngrp:
#   mfc_{uid+100000000}.f4v_mobile/playlist.m3u8
#   主机名由 camserv 编号查站方 serverconfig 映射得到；
#   NG/OBS 系主播流名前缀是 phase（如 a_），player 里两式
#   都探活，命中才 parse=0；全灭退房间页 parse=1（个别主播
#   的流会回 403，属主播侧限制）。
#   搜索 = 站方用户名查询接口 modelUsernameLookup/{词}
#   （精确/前缀匹配）+ 快照内房名子串匹配合并，只回第一页，
#   非全站分页搜索。分类为 2026-10-24 实测内置表，复测时
#   确认是否为最新全集；标签不随状态包下发，故无标签分类。

import os
import re
import ssl
import json
import time
import socket
import struct
import base64
import urllib.request
import urllib.parse
import urllib.error

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider(object):
        pass


class Spider(BaseSpider):

    UA = ('Mozilla/5.0 (Linux; Android 13; SM-G991B) '
          'AppleWebKit/537.36 (KHTML, like Gecko) '
          'Chrome/131.0.0.0 Mobile Safari/537.36')
    CHAT_HOSTS = ['wchat67', 'wchat74', 'wchat75', 'wchat14']
    SERVERCONFIG = 'https://assets.mfcimg.com/_js/serverconfig.js'
    LOOKUP = 'https://api-edge.myfreecams.com/utility/modelUsernameLookup/'
    PAGE_SIZE = 60
    SNAP_TTL = 120
    SNAP_BUDGET = 22
    SNAP_NEED = 260

    CLASSES = [
        ('all', '全部在线'), ('new', '新主播'),
        ('EU', '欧洲'), ('NA', '北美'), ('SA', '南美'),
        ('AS', '亚洲'), ('OC', '大洋洲'), ('AF', '非洲'),
    ]

    def __init__(self):
        self.host = 'https://app.myfreecams.com'
        self._maps = None
        self._snap = None
        self._snap_ts = 0.0

    def getName(self):
        return 'MyFreeCams'

    def init(self, extend=''):
        try:
            ex = json.loads(extend) if isinstance(extend, str) and extend else extend
            if isinstance(ex, dict):
                if ex.get('chat'):
                    self.CHAT_HOSTS = [str(ex['chat'])] + self.CHAT_HOSTS
                if ex.get('host'):
                    self.host = str(ex['host']).rstrip('/')
        except Exception:
            pass
        return True

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|m4v|ts)(\?|$)', str(url or ''), re.I))

    def manualVideoCheck(self):
        return False

    # ---------- 基础 HTTP ----------
    def _get(self, url, timeout=15):
        try:
            rq = urllib.request.Request(url, headers={
                'User-Agent': self.UA,
                'Accept': '*/*',
                'Referer': self.host + '/',
            })
            resp = urllib.request.urlopen(rq, timeout=timeout)
            return resp.read().decode('utf-8', 'ignore')
        except Exception:
            return ''

    def _server_maps(self):
        """camserv 编号 -> 视频主机名（如 video948），站方配置现取。"""
        if self._maps is not None:
            return self._maps
        maps = {}
        text = self._get(self.SERVERCONFIG, timeout=12)
        if text:
            try:
                cfg = json.loads(text)
                for key in ('h5video_servers', 'ngvideo_servers',
                            'wzext_servers', 'wzobs_servers'):
                    sub = cfg.get(key) or {}
                    for num, host in sub.items():
                        maps[str(num)] = str(host)
            except Exception:
                pass
        self._maps = maps
        return maps

    # ---------- FCS 长连接（极简 WebSocket 客户端） ----------
    def _ws_connect(self, host):
        proxy = os.environ.get('https_proxy') or os.environ.get('http_proxy') or ''
        if proxy:
            p = urllib.parse.urlparse(proxy)
            raw = socket.create_connection((p.hostname, p.port), timeout=15)
            auth = ''
            if p.username:
                cred = '%s:%s' % (urllib.parse.unquote(p.username),
                                   urllib.parse.unquote(p.password or ''))
                auth = ('Proxy-Authorization: Basic %s\r\n'
                        % base64.b64encode(cred.encode()).decode())
            raw.sendall(('CONNECT %s:443 HTTP/1.1\r\nHost: %s:443\r\n%s\r\n'
                         % (host, host, auth)).encode())
            buf = b''
            while b'\r\n\r\n' not in buf:
                chunk = raw.recv(4096)
                if not chunk:
                    break
                buf += chunk
            if b' 200 ' not in buf.split(b'\r\n')[0]:
                raw.close()
                raise RuntimeError('proxy CONNECT failed')
            sock = raw
        else:
            sock = socket.create_connection((host, 443), timeout=15)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        s = ctx.wrap_socket(sock, server_hostname=host)
        key = base64.b64encode(os.urandom(16)).decode()
        s.sendall(('GET /fcsl HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\n'
                   'Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n'
                   'Sec-WebSocket-Version: 13\r\nUser-Agent: %s\r\n'
                   'Origin: https://app.myfreecams.com\r\n\r\n'
                   % (host, key, self.UA)).encode())
        buf = b''
        while b'\r\n\r\n' not in buf:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
        head, _, rest = buf.partition(b'\r\n\r\n')
        if b' 101 ' not in head.split(b'\r\n')[0]:
            s.close()
            raise RuntimeError('ws upgrade failed')
        return s, rest

    @staticmethod
    def _ws_send(s, data):
        if isinstance(data, str):
            data = data.encode('utf-8')
        mask = os.urandom(4)
        n = len(data)
        if n < 126:
            hdr = struct.pack('!BB', 0x81, 0x80 | n)
        elif n < 65536:
            hdr = struct.pack('!BBH', 0x81, 0x80 | 126, n)
        else:
            hdr = struct.pack('!BBQ', 0x81, 0x80 | 127, n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        s.sendall(hdr + mask + masked)

    @staticmethod
    def _ws_pong(s, data):
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        s.sendall(struct.pack('!BB', 0x8A, 0x80 | len(data)) + mask + masked)

    def _collect(self):
        """连 FCS 收主播状态快照，返回 {uid: record}。"""
        maps = self._server_maps()
        models = {}
        sock = None
        buf = b''
        for chat in self.CHAT_HOSTS:
            try:
                sock, buf = self._ws_connect(chat + '.myfreecams.com')
                break
            except Exception:
                sock = None
        if sock is None:
            return models
        try:
            sock.settimeout(6)
            self._ws_send(sock, 'fcsws_20180422\n\0')
            self._ws_send(sock, '1 0 0 20080910 0 1/guest:guest\n\0')
            text_buf = ''
            deadline = time.time() + self.SNAP_BUDGET
            frag = b''
            while time.time() < deadline:
                # 收一帧
                try:
                    while len(buf) < 2:
                        chunk = sock.recv(65536)
                        if not chunk:
                            raise RuntimeError('closed')
                        buf += chunk
                    h0, h1 = buf[0], buf[1]
                    fin, op = h0 & 0x80, h0 & 0x0F
                    ln = h1 & 0x7F
                    off = 2
                    if ln == 126:
                        while len(buf) < off + 2:
                            buf += sock.recv(65536)
                        ln = struct.unpack('!H', buf[off:off + 2])[0]
                        off += 2
                    elif ln == 127:
                        while len(buf) < off + 8:
                            buf += sock.recv(65536)
                        ln = struct.unpack('!Q', buf[off:off + 8])[0]
                        off += 8
                    if h1 & 0x80:
                        off += 4
                    while len(buf) < off + ln:
                        chunk = sock.recv(65536)
                        if not chunk:
                            raise RuntimeError('closed')
                        buf += chunk
                    payload, buf = buf[off:off + ln], buf[off + ln:]
                except Exception:
                    break
                if op == 9:
                    try:
                        self._ws_pong(sock, payload)
                    except Exception:
                        pass
                    continue
                if op == 8:
                    break
                frag += payload
                if not fin:
                    continue
                text_buf += frag.decode('utf-8', 'ignore')
                frag = b''
                # 按 6 位长度前缀切 FCS 包
                while len(text_buf) >= 6:
                    if not text_buf[:6].isdigit():
                        text_buf = text_buf[1:]
                        continue
                    plen = int(text_buf[:6])
                    if len(text_buf) < 6 + plen:
                        break
                    body = text_buf[6:6 + plen]
                    text_buf = text_buf[6 + plen:]
                    parts = body.split(' ', 5)
                    if len(parts) < 6 or parts[0] != '20':
                        continue
                    try:
                        d = json.loads(urllib.parse.unquote(parts[5]))
                    except Exception:
                        continue
                    uid = d.get('uid')
                    if not uid:
                        continue
                    rec = models.setdefault(uid, {})
                    for k, v in d.items():
                        if isinstance(v, dict) and isinstance(rec.get(k), dict):
                            rec[k].update(v)
                        else:
                            rec[k] = v
                usable = 0
                for rec in models.values():
                    if (rec.get('vs') == 0 and rec.get('nm')
                            and str((rec.get('u') or {}).get('camserv')) in maps):
                        usable += 1
                if usable >= self.SNAP_NEED:
                    break
        except Exception:
            pass
        finally:
            try:
                sock.close()
            except Exception:
                pass
        return models

    def _snapshot(self):
        now = time.time()
        if self._snap is not None and now - self._snap_ts < self.SNAP_TTL:
            return self._snap
        raw = self._collect()
        maps = self._server_maps()
        out = []
        for uid, rec in raw.items():
            u = rec.get('u') or {}
            m = rec.get('m') or {}
            nm = rec.get('nm') or ''
            host = maps.get(str(u.get('camserv')))
            if rec.get('vs') != 0 or not nm or not host:
                continue
            out.append({
                'nm': nm,
                'uid': uid,
                'host': host,
                'phase': u.get('phase') or '',
                'camscore': m.get('camscore') or 0,
                'rc': m.get('rc') or 0,
                'continent': m.get('continent') or '',
                'country': u.get('country') or '',
                'creation': u.get('creation') or 0,
                'topic': m.get('topic') or '',
                'blurb': u.get('blurb') or '',
            })
        out.sort(key=lambda x: -x['camscore'])
        self._snap = out
        self._snap_ts = now
        return out

    # ---------- 卡片 ----------
    def _card(self, it):
        num = re.search(r'\d+', it['host'])
        pic = ''
        if num:
            pic = ('https://snap.mfcimg.com/snapimg/%s/427x240/mfc_%d'
                   % (num.group(0), it['uid'] + 100000000))
        remarks = '%d人在看' % it['rc']
        if it['country']:
            remarks += ' · ' + it['country']
        packed = '%s|%s|%s|%s' % (it['nm'], it['uid'], it['host'], it['phase'])
        return {'vod_id': packed, 'vod_name': it['nm'],
                'vod_pic': pic, 'vod_remarks': remarks}

    def _filter(self, snap, tid):
        if tid == 'all':
            return snap
        if tid == 'new':
            since = time.time() - 30 * 86400
            return [x for x in snap if x['creation'] >= since]
        return [x for x in snap if x['continent'] == tid]

    # ---------- 首页 / 分类 ----------
    def homeContent(self, filter=True):
        classes = [{'type_id': tid, 'type_name': name}
                   for tid, name in self.CLASSES]
        return {'class': classes, 'filters': {}, 'list': []}

    def homeVideoContent(self):
        snap = self._snapshot()
        return {'list': [self._card(x) for x in snap[:self.PAGE_SIZE]]}

    def categoryContent(self, tid, pg, filter=True, extend=None):
        page = int(pg) if str(pg).isdigit() else 1
        snap = self._filter(self._snapshot(), str(tid))
        total = len(snap)
        pagecount = max(1, (total + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        start = (page - 1) * self.PAGE_SIZE
        items = snap[start:start + self.PAGE_SIZE]
        return {'list': [self._card(x) for x in items], 'page': page,
                'pagecount': pagecount, 'limit': self.PAGE_SIZE,
                'total': total}

    # ---------- 详情 ----------
    @staticmethod
    def _unpack(packed):
        parts = str(packed or '').split('|')
        while len(parts) < 4:
            parts.append('')
        return parts[0], parts[1], parts[2], parts[3]

    def detailContent(self, ids):
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        nm, uid, host, phase = self._unpack(raw)
        if not nm:
            return {'list': []}
        snap = self._snapshot() if self._snap else []
        info = None
        for x in snap:
            if str(x['uid']) == str(uid):
                info = x
                break
        it = info or {'nm': nm, 'uid': int(uid) if str(uid).isdigit() else 0,
                      'host': host, 'phase': phase, 'rc': 0, 'country': '',
                      'topic': '', 'blurb': '', 'camscore': 0, 'continent': ''}
        card = self._card(it) if it['host'] else {
            'vod_pic': '', 'vod_remarks': ''}
        content_bits = []
        if info:
            if info['topic']:
                content_bits.append('话题：' + urllib.parse.unquote(info['topic']))
            if info['blurb']:
                content_bits.append(urllib.parse.unquote(info['blurb']))
            if info['country']:
                content_bits.append('国家/地区：' + info['country'])
        vod = {
            'vod_id': raw,
            'vod_name': nm,
            'vod_pic': card['vod_pic'],
            'vod_content': ' '.join(content_bits),
            'vod_play_from': 'MyFreeCams',
            'vod_play_url': '直播$%s' % raw,
        }
        return {'list': [vod]}

    # ---------- 播放 ----------
    def _probe(self, url):
        try:
            rq = urllib.request.Request(url, headers={
                'User-Agent': self.UA, 'Referer': self.host + '/'})
            resp = urllib.request.urlopen(rq, timeout=10)
            body = resp.read(1024).decode('utf-8', 'ignore')
            return body.lstrip().startswith('#EXTM3U')
        except Exception:
            return False

    def playerContent(self, flag, id, vipFlags=None):
        nm, uid, host, phase = self._unpack(id)
        hdr = {'User-Agent': self.UA, 'Referer': self.host + '/'}
        room = '%s/%s' % (self.host, nm)
        if not host or not str(uid).isdigit():
            return {'parse': 1, 'jx': 0, 'url': room, 'header': hdr}
        chan = int(uid) + 100000000
        names = ['mfc_%d' % chan]
        if phase:
            names.append('%s_%d' % (phase, chan))
        for name in names:
            url = ('https://%s.myfreecams.com/NxServer/ngrp:%s.f4v_mobile'
                   '/playlist.m3u8' % (host, name))
            if self._probe(url):
                return {'parse': 0, 'jx': 0, 'url': url, 'header': hdr}
        return {'parse': 1, 'jx': 0, 'url': room, 'header': hdr}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=None, pg='1'):
        result = {'list': [], 'page': 1, 'pagecount': 1,
                  'limit': self.PAGE_SIZE, 'total': 0}
        if not key:
            return result
        snap = self._snapshot()
        by_uid = {str(x['uid']): x for x in snap}
        cards = []
        seen = set()
        # 站方用户名查询（精确/前缀）
        text = self._get(self.LOOKUP + urllib.parse.quote(str(key), safe=''),
                         timeout=12)
        if text:
            try:
                data = json.loads(text)
                matches = (data.get('result') or {}).get('matching_usernames') or []
                for entry in matches:
                    for uid_s, obj in entry.items():
                        uname = (obj or {}).get('username') or ''
                        if not uname or uid_s in seen:
                            continue
                        seen.add(uid_s)
                        it = by_uid.get(uid_s)
                        if it:
                            cards.append(self._card(it))
                        else:
                            packed = '%s|%s||' % (uname, uid_s)
                            cards.append({'vod_id': packed,
                                          'vod_name': uname,
                                          'vod_pic': '',
                                          'vod_remarks': '点播时打开房间页'})
            except Exception:
                pass
        # 快照内子串匹配
        kw = str(key).lower()
        for x in snap:
            if kw in x['nm'].lower() and str(x['uid']) not in seen:
                seen.add(str(x['uid']))
                cards.append(self._card(x))
        result['list'] = cards
        result['total'] = len(cards)
        return result

    def localProxy(self, params):
        # 2026-10-27 更新：补图片透传兜底。封面平时是直链，一般用不上；
        # 图床规则变化时走代理仍可出图，验魔数后才下发，不下发空图。
        try:
            p = params
            if isinstance(p, str):
                p = json.loads(p)
            if isinstance(p, dict) and p.get('type') == 'pic' and p.get('url'):
                rq = urllib.request.Request(str(p['url']), headers={
                    'User-Agent': self.UA, 'Referer': self.host + '/'})
                with urllib.request.urlopen(rq, timeout=15) as resp:
                    raw = resp.read()
                if raw[:3] == b'\xff\xd8\xff':
                    return [200, 'image/jpeg', raw]
                if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
                    return [200, 'image/webp', raw]
                if raw[:8] == b'\x89PNG\r\n\x1a\n':
                    return [200, 'image/png', raw]
        except Exception:
            pass
        return [404, 'text/plain', b'']
