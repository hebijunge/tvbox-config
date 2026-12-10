# -*- coding: utf-8 -*-
import sys, re, time, json, hashlib, base64
from urllib.parse import quote
sys.path.append('..')
try:
    from base.spider import Spider
except:
    class Spider: pass

HOSTS = ['https://323433ssdfd.top', 'https://duoduosdf12223234334.top', 'https://xds2435u23422342342u.top', 'https://dduotv01.top']
HOST = HOSTS[0]
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36'
F = 'WF-2c064bc5b3400788f31b848849bc3a60f835423ba2dfe69d7ea93974c216e4f2'
SK = 'WEB-50a8e9c84a1dc05669a692ded99a2dac46527229e607a7be15db88dbc59059d1'
ID = 'com.web.player'
W = 'ddtvf65f3a83d6d9ad6f'
XC = '8f3d2a1c7b6e5d4c9a0b1f2e3d4c5b6a'
CATEGORIES = [{'type_id': '1', 'type_name': '电影'}, {'type_id': '2', 'type_name': '剧集'}, {'type_id': '3', 'type_name': '动漫'}, {'type_id': '4', 'type_name': '综艺'}]

def _vint(n):
    out = b''
    while True:
        b = n & 0x7f
        n >>= 7
        if n:
            out += bytes([b | 0x80])
        else:
            out += bytes([b])
            break
    return out

def _pb(url, vf, ts):
    sig = hashlib.sha256(('finger=%s&id=%s&nonce=%s&sk=%s&time=%s&v=1' % (F, ID, '0' * 32, SK, ts)).encode()).hexdigest().upper()
    b = b'\x0a' + _vint(len(url)) + url.encode()
    b += b'\x12' + _vint(len(vf)) + vf.encode()
    b += b'\x18' + _vint(ts)
    b += b'\x22' + _vint(32) + b'0' * 32
    b += b'\x2a' + _vint(64) + sig.encode()
    b += b'\x32' + _vint(14) + b'com.web.player'
    b += b'\x38\x01'
    return b

def _parse_pb(b):
    i, fields = 0, {}
    while i < len(b):
        tag = b[i]; i += 1
        f = tag >> 3; w = tag & 7
        if w == 0:
            v = 0; s = 0
            while True:
                x = b[i]; i += 1
                v |= (x & 0x7f) << s
                if not x & 0x80: break
                s += 7
            fields[f] = v
        elif w == 2:
            ln = 0; s2 = 0
            while True:
                x = b[i]; i += 1
                ln |= (x & 0x7f) << s2
                if not x & 0x80: break
                s2 += 7
            fields[f] = b[i:i + ln].decode('utf-8', errors='replace')
            i += ln
        elif w == 5:
            i += 4
        elif w == 1:
            i += 8
    return fields

def _parse_pb_raw(b):
    i, results = 0, []
    while i < len(b):
        tag = b[i]; i += 1
        f = tag >> 3; w = tag & 7
        if w == 0:
            v = 0; s = 0
            while True:
                x = b[i]; i += 1
                v |= (x & 0x7f) << s
                if not x & 0x80: break
                s += 7
            results.append((f, w, v))
        elif w == 2:
            ln = 0; s2 = 0
            while True:
                x = b[i]; i += 1
                ln |= (x & 0x7f) << s2
                if not x & 0x80: break
                s2 += 7
            results.append((f, w, b[i:i + ln]))
            i += ln
        elif w == 5:
            results.append((f, w, b[i:i + 4]))
            i += 4
        elif w == 1:
            results.append((f, w, b[i:i + 8]))
            i += 8
        else:
            break
    return results


class Spider(Spider):
    def __init__(self):
        self.h = {'web-sign': W, 'X-Client': XC, 'User-Agent': UA}
        self._host = HOST

    def init(self, extend=""):
        self.__init__()

    def _fetch(self, url, params=None, headers=None, data=None, method='GET'):
        hosts = [self._host] + [h for h in HOSTS if h != self._host]
        for host in hosts:
            u = url.replace(HOST, host, 1) if HOST in url else url
            try:
                import requests
                kw = dict(timeout=6, verify=False)
                if method == 'POST':
                    r = requests.post(u, params=params, headers=headers, data=data, **kw)
                else:
                    r = requests.get(u, params=params, headers=headers, **kw)
                if r.status_code == 200:
                    self._host = host
                    return r.content
            except Exception:
                pass
            try:
                import urllib.request, ssl
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                if params:
                    u += ('&' if '?' in u else '?') + '&'.join('%s=%s' % (k, quote(str(v))) for k, v in params.items())
                req = urllib.request.Request(u, data=data, headers=headers or {})
                r = urllib.request.urlopen(req, timeout=6, context=ctx)
                self._host = host
                return r.read()
            except Exception:
                pass
        return b''

    def _get(self, path, params=None):
        for _ in range(2):
            r = self._fetch(HOST + path, params=params, headers=self.h)
            if r:
                try:
                    return json.loads(r)
                except Exception:
                    pass
            time.sleep(0.3)
        return {}

    def _norm(self, v):
        return {'vod_id': v.get('vod_id'), 'vod_name': v.get('vod_name'), 'vod_pic': v.get('vod_pic'), 'vod_remarks': v.get('vod_remarks')}

    def homeContent(self, filter=False):
        j = self._get('/api.php/web/index/home')
        d = j.get('data') or {}
        cats = []
        vids = []
        for c in d.get('categories') or []:
            cats.append({'type_id': str(c.get('type_id')), 'type_name': c.get('type_name')})
            for v in c.get('videos') or []:
                vids.append(self._norm(v))
        return {'class': cats, 'list': vids}

    def homeVideoContent(self):
        j = self._get('/api.php/web/index/home')
        d = j.get('data') or {}
        vids = []
        for c in d.get('categories') or []:
            for v in c.get('videos') or []:
                vids.append(self._norm(v))
        return {'list': vids}

    def categoryContent(self, tid, pg=1, filter=False, extend=""):
        name = next((c['type_name'] for c in CATEGORIES if c['type_id'] == str(tid)), '电影')
        j = self._get('/api.php/web/filter/vod', {'type_name': name, 'page': pg, 'sort': 'hits'})
        data = j.get('data') or []
        vids = [self._norm(v) for v in data]
        return {'list': vids, 'page': pg, 'pagecount': 9999, 'limit': 18, 'total': 9999}

    def detailContent(self, ids):
        j = self._get('/api.php/web/vod/get_detail', {'vod_id': ids[0]})
        d = (j.get('data') or [{}])[0]
        v = {'vod_id': d.get('vod_id'), 'vod_name': d.get('vod_name'), 'vod_pic': d.get('vod_pic'),
             'type_name': d.get('type_name'), 'vod_year': d.get('vod_year'), 'vod_area': d.get('vod_area'),
             'vod_remarks': d.get('vod_remarks'), 'vod_actor': d.get('vod_actor'), 'vod_director': d.get('vod_director'),
             'vod_content': d.get('vod_content'), 'vod_play_from': d.get('vod_play_from'), 'vod_play_url': d.get('vod_play_url')}
        return {'list': [v]}

    def searchContent(self, key, quick=False, pg='1'):
        j = self._get('/api.php/web/search/index', {'wd': key, 'page': pg, 'limit': 15})
        data = j.get('data') or []
        return {'list': [self._norm(v) for v in data]}

    # ============================================================
    # 播放（精修：多线路、三层 PB、直链自动播放、动态兜底）
    # ============================================================
    def _decode_play_url(self, flag, id):
        """调用解密接口，返回真实播放地址；失败返回空字符串"""
        ts = int(time.time() * 1000)
        body = _pb(id, flag, ts)
        h = dict(self.h)
        h['Content-Type'] = 'application/x-protobuf'
        h['Accept'] = 'application/x-protobuf'

        resp = b''
        for attempt in range(3):
            try:
                resp = self._fetch(HOST + '/api.php/web/decode/url',
                                   headers=h, data=body, method='POST')
                if resp:
                    break
            except Exception as e:
                print(f"[播放] 请求异常 attempt={attempt}: {e}")
            time.sleep(0.3)

        if not resp:
            return ''

        url = ''
        # 方案1：常规 PB 解析，field 3 为 URL
        try:
            fields = _parse_pb(resp)
            cand = fields.get(3) or ''
            if isinstance(cand, str):
                url = cand
        except Exception as e:
            print(f"[播放] PB 解析异常: {e}")

        # 方案2：raw 解析遍历 wire=2 字段
        if not url or not url.startswith(('http://', 'https://')):
            try:
                for f, w, v in _parse_pb_raw(resp):
                    if w != 2 or not isinstance(v, bytes):
                        continue
                    try:
                        s = v.decode('utf-8', 'ignore')
                    except Exception:
                        continue
                    if s.startswith(('http://', 'https://')):
                        url = s
                        break
            except Exception:
                pass

        # 方案3：原始响应文本正则兜底
        if not url or not url.startswith(('http://', 'https://')):
            text = resp.decode('utf-8', 'ignore')
            m = re.search(r'https?://[^\s"\'<>\\]+?\.(?:m3u8|mp4|flv|ts|mkv)[^\s"\'<>\\]*', text)
            if not m:
                m = re.search(r'https?://[^\s"\'<>\\]+', text)
            if m:
                url = m.group(0)

        # 清理转义
        url = (url or '').replace('\\/', '/').strip()

        # 处理 "名称$URL" 格式
        if '$' in url:
            parts = url.split('$', 1)
            if len(parts) == 2 and parts[1].startswith(('http://', 'https://')):
                url = parts[1]

        # base64 兜底
        if url and not url.startswith(('http://', 'https://')):
            try:
                decoded = base64.b64decode(url + '=' * (-len(url) % 4)).decode('utf-8', 'ignore')
                if decoded.startswith(('http://', 'https://')):
                    url = decoded
            except Exception:
                pass

        return url

    def _extract_from_html(self, html):
        """从播放页 HTML 中提取真实地址（兜底）"""
        # 1. player_aaaa 配置
        m = re.search(r'player_aaaa\s*=\s*(\{[^{}]*\})', html)
        if m:
            try:
                info = json.loads(m.group(1))
                u = info.get('url', '') or ''
                if u.startswith(('http://', 'https://')):
                    return u
            except Exception:
                pass
        # 2. 直接嵌的 m3u8/mp4
        for pat in [
            r'(https?://[^\s"\'<>]+?\.m3u8[^\s"\'<>]*)',
            r'(https?://[^\s"\'<>]+?\.mp4[^\s"\'<>]*)',
        ]:
            m = re.search(pat, html)
            if m:
                return m.group(1).replace('\\/', '/')
        # 3. iframe src
        m = re.search(r'src\s*=\s*["\'](https?://[^"\']+)["\']', html)
        if m:
            return m.group(1).replace('\\/', '/')
        return ''

    def _pick_referer(self, url):
        u = (url or '').lower()
        if 'dduotv' in u or 'duoduo' in u:
            return self._host + '/'
        return ''

    def playerContent(self, flag, id, vipFlags=None):
        try:
            if not id:
                return {'parse': 1, 'url': '', 'header': {'User-Agent': UA}}

            url = self._decode_play_url(flag, id)

            # 解密结果为空，尝试把 id 当作播放页 URL 解析
            if not url:
                if str(id).startswith(('http://', 'https://')):
                    html = self._fetch(id, headers=self.h).decode('utf-8', 'ignore')
                    url = self._extract_from_html(html)

            # 仍然拿不到，交给播放器嗅探
            if not url or not url.startswith(('http://', 'https://')):
                print(f"[播放] 未获取到有效地址，flag={flag} id={id}")
                return {'parse': 1, 'url': str(id), 'header': {'User-Agent': UA}}

            headers = {'User-Agent': UA}
            ref = self._pick_referer(url)
            if ref:
                headers['Referer'] = ref

            low = url.lower()
            # 媒体直链自动播放
            if any(ext in low for ext in (
                '.m3u8', 'm3u8?', '.mp4', 'mp4?',
                '.flv', 'flv?', '.ts', '.mkv', 'format=m3u8',
            )):
                result = {'parse': 0, 'url': url, 'header': headers}
                if '.m3u8' in low or 'm3u8?' in low or 'format=m3u8' in low:
                    result['format'] = 'application/x-mpegurl'
                return result

            # 非标准扩展名，交给播放器
            return {'parse': 1, 'url': url, 'header': headers}
        except Exception as e:
            print(f"[播放] 异常: {e}")
            return {'parse': 1, 'url': str(id), 'header': {'User-Agent': UA}}

    def destroy(self):
        pass