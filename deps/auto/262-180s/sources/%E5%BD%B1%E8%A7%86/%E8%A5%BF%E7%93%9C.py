# -*- coding: utf-8 -天*-
# 西瓜TV · 神马壳爬虫源（TVBox / 影视壳通用 py）
# 内容站 http://114.66.60.183:2028   换链站 http://114.66.60.183:809
# 播放中转 http://114.66.60.183:7966/lzff_m3u8.php
#
# 用法：JSON 只需填 api 指向本文件；需要换账号/域名的，在 ext 里覆盖即可。
# 说明：
#   1) 内容接口必须 POST + 固定签名（app=3&data=..&os=31&sign=..&time=..&key=..），GET 一律 404；
#   2) 换链接口 /Client/ 的 app=3 返回 encrypt=1 密文，本脚本用实测密钥流(KEYSTREAM)异或还原；
#   3) KEYSTREAM 为本站固定密钥流，若站点更换 key 会导致播放地址还原失败，此时按 README 重新校准龙。

import sys
sys.path.append("..")
from base.spider import Spider as _Base
import time
import json
import re
import base64
import hashlib
from urllib.parse import quote, unquote, urlencode

try:
    import requests as req
except Exception:
    req = None


class Spider(_Base):

    # ================= 基础配置（可在 ext 覆盖） =================
    host = 'http://114.66.60.183:2028'          # 内容片库站
    api_base = 'http://114.66.60.183:809'       # 授权换链站
    client_api = '/Client/'
    m3u8_gw = 'http://114.66.60.183:7966/lzff_m3u8.php'

    app = '3'
    edition = '8.1'
    os = '31'
    account = 'cee206f1d6223cf9'
    password = 'cee206f1d6223cf9'
    machineid = 'cee206f1d6223cf9'
    token = '5ce1779805d8d239ef4f79be0312b21b'

    # 内容接口固定签名（本站与 114.66.60.x 系列同壳）
    BODY_DATA = "wjBO%2B0pJGs6v%2BcG2gYZNkja9nV80T%2BZb1gOWrqpuyqtTHnW6jUWbY%2FYGdSyQM9EX"
    BODY_SIGN = "cjJ1cjJjclZVVGN3ZlNXSg==%0A"

    # 换链密文还原用密钥流（92 字节，对应 lzff 网关链接长度）
    KEYSTREAM = bytes.fromhex(
        "51c6a5bf1dc7d83559228dae8218c1e80341d35cbc3db9279f24265395c64fab"
        "3449ab9ed9d5b25e4bcd77f462a74462e9fe0b23796a63d4583db541df21349146"
        "aa7a12ef8df68a57c7b2413ff2aff094ebb1445f71b6fd8d69e381")

    # 列表/筛选类接口返回 RC4 密文，用该 key 池还原
    KEY_POOL = ('GN8ZGa4DmaHQrHhSTyQ3FwnhCQt68EXQ', '67eb9580d9ededc2a3a48694d1088f13')

    default_ua = 'Dalvik/2.1.0 (Linux; U; Android 12; PLA-AL10 Build/HUAWEIPLA-AL10)'
    req_headers = {
        'User-Agent': 'Dalvik/2.1.0 (Linux; U; Android 12; PLA-AL10 Build/HUAWEIPLA-AL10)',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
    }
    auth_header = {'Authorization': 'Basic c2hlbm1hOnNoZW5tYQ=='}

    # 播放线路：360zy 的换链密文超出密钥流长度，默认剔除
    BAD_LINES = {'360zy'}
    # 线路优先级（越前越先试）
    LINE_ORDER = ['1080zyk', 'rym3u8', 'tym3u8', 'bfzym3u8', 'iqym3u8',
                  'jsm3u8', 'wjm3u8', 'modum3u8']
    DEAD_HOSTS = ('diaoxian.m3u8', 'baidu.com/diaoxian')

    page_size = 20
    search_param = 'zm'

    _cat_cache = None
    _flitter_cache = {}
    _detail_cache = {}

    # ================= 初始化 =================
    def init(self, extend=""):
        try:
            ext = json.loads(extend) if extend else {}
        except Exception:
            ext = {}
        if not isinstance(ext, dict):
            ext = {}
        if ext.get('host'):
            self.host = str(ext['host']).rstrip('/')
        if ext.get('api_base'):
            self.api_base = str(ext['api_base']).rstrip('/')
        if ext.get('client_api'):
            self.client_api = str(ext['client_api'])
        if ext.get('m3u8_gw'):
            self.m3u8_gw = str(ext['m3u8_gw'])
        for k in ('app', 'edition', 'os', 'account', 'password', 'machineid', 'token'):
            if ext.get(k):
                setattr(self, k, str(ext[k]))
        if ext.get('BODY_DATA'):
            self.BODY_DATA = str(ext['BODY_DATA'])
        if ext.get('BODY_SIGN'):
            self.BODY_SIGN = str(ext['BODY_SIGN'])
        if ext.get('KEYSTREAM'):
            try:
                self.KEYSTREAM = bytes.fromhex(str(ext['KEYSTREAM']))
            except Exception:
                pass
        if ext.get('BAD_LINES'):
            v = ext['BAD_LINES']
            self.BAD_LINES = set(v.split(',') if isinstance(v, str) else v)
        if ext.get('LINE_ORDER'):
            v = ext['LINE_ORDER']
            self.LINE_ORDER = v.split(',') if isinstance(v, str) else list(v)
        if ext.get('page_size'):
            try:
                self.page_size = int(ext['page_size'])
            except Exception:
                pass
        self.req_headers['User-Agent'] = ext.get('ua') or self.default_ua
        return None

    def getName(self):
        return '西瓜TV'

    def isVideoFormat(self, url):
        return bool(url and ('.m3u8' in url or '.mp4' in url or '.flv' in url))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self._flitter_cache = {}
        self._detail_cache = {}

    def localProxy(self, param):
        return None

    # ================= 工具 =================
    def _log(self, msg):
        try:
            print("[西瓜TV] " + str(msg))
        except Exception:
            pass

    def _str(self, v):
        if isinstance(v, (list, tuple)):
            return '、'.join(str(x) for x in v if str(x).strip())
        return str(v or '')

    def _sign(self):
        ts = int(time.time())
        key = self._rc4_hex(str(ts), str(ts))
        return f"app={self.app}&data={self.BODY_DATA}&os={self.os}&sign={self.BODY_SIGN}&time={ts}&key={key}&"

    def _rc4(self, key, data):
        if isinstance(key, str):
            key = key.encode()
        if isinstance(data, str):
            data = data.encode()
        if not key:
            key = b'\x00'
        S = list(range(256))
        j = 0
        for i in range(256):
            j = (j + S[i] + key[i % len(key)]) % 256
            S[i], S[j] = S[j], S[i]
        i = j = 0
        out = bytearray()
        for b in data:
            i = (i + 1) % 256
            j = (j + S[i]) % 256
            S[i], S[j] = S[j], S[i]
            out.append(b ^ S[(S[i] + S[j]) % 256])
        return bytes(out)

    def _rc4_hex(self, w, k):
        return self._rc4(k, w).hex()

    def _first_json(self, text):
        if not text:
            return None
        t = text.strip()
        for i, ch in enumerate(t):
            if ch in '{[':
                try:
                    return json.JSONDecoder().raw_decode(t[i:])[0]
                except Exception:
                    continue
        return None

    def _to_raw(self, s):
        s = str(s or '').strip()
        if not s:
            return b''
        if re.match(r'^[0-9a-fA-F]+$', s) and len(s) % 2 == 0:
            try:
                return bytes.fromhex(s)
            except Exception:
                pass
        try:
            return base64.b64decode(s + '=' * (-len(s) % 4))
        except Exception:
            return b''

    def _rc4_decrypt(self, cipher, key):
        raw = self._to_raw(cipher)
        if not raw:
            return ''
        try:
            return self._rc4(key, raw).decode('utf-8', 'ignore')
        except Exception:
            return ''

    def _parse_body(self, text):
        """响应可能是明文 JSON，也可能是 RC4 密文，统一还原成对象"""
        if not text:
            return None
        t = text.strip()
        j = self._first_json(t)
        if isinstance(j, (dict, list)):
            return j
        for k in self.KEY_POOL:
            d = self._rc4_decrypt(t, k)
            if not d:
                continue
            d = d.strip()
            if d[:1] in ('{', '['):
                j = self._first_json(d)
                if isinstance(j, (dict, list)):
                    return j
        return None

    def _post_feed(self, path, extra=''):
        """内容站：POST 表单签名，返回 JSON 对象（明文或 RC4 密文均可）"""
        if req is None:
            return None
        sig = self._sign()
        sep = '&' if path.find('?') >= 0 else '?'
        url = f"{self.host}{path}{sep}{extra}{sig}"
        headers = dict(self.req_headers)
        headers.update(self.auth_header)
        for attempt in (0, 1):
            try:
                r = req.post(url, data=sig, headers=headers, timeout=15)
                if r.status_code == 200:
                    j = self._parse_body(r.text)
                    if isinstance(j, (dict, list)):
                        return j
                self._log(f"feed {path} -> {r.status_code} len={len(r.text or '')}")
            except Exception as e:
                self._log(f"feed err {e}")
            time.sleep(0.2)
        return None

    def _client_url(self, ep_url, line, vod_name, ep_name):
        """换链：取真实播放地址"""
        if req is None:
            return ''
        if not ep_url:
            return ''
        name = quote(f"{vod_name}-{ep_name}", safe='')
        url = (f"{self.api_base}{self.client_api}?url={ep_url}&app={self.app}"
               f"&account={self.account}&password={self.password}&token={self.token}"
               f"&machineid={self.machineid}&edition={self.edition}"
               f"&vodname={name}&line={line}&new=1")
        headers = dict(self.auth_header)
        headers['User-Agent'] = self.default_ua
        try:
            r = req.get(url, headers=headers, timeout=15)
            j = self._first_json(r.text)
            if not isinstance(j, dict):
                self._log(f"client 非JSON code={r.status_code}")
                return ''
            data = j.get('data') or {}
            cipher = str(data.get('url') or '')
            if not cipher:
                return ''
            if j.get('encrypt') == 1:
                return self._ks_decrypt(cipher)
            return cipher if cipher.startswith('http') else ''
        except Exception as e:
            self._log(f"client err {e}")
            return ''

    def _ks_decrypt(self, cipher):
        """换链密文还原：base64 解码后与固定密钥流异或"""
        s = str(cipher).strip().replace(' ', '+')
        try:
            raw = base64.b64decode(s + '=' * (-len(s) % 4))
        except Exception:
            return ''
        if len(raw) > len(self.KEYSTREAM):
            self._log(f"密文{len(raw)}字节超出密钥流{len(self.KEYSTREAM)}字节，无法完整还原")
            return ''
        out = bytes(a ^ b for a, b in zip(raw, self.KEYSTREAM))
        text = out.decode('utf-8', 'ignore').strip()
        if text.startswith('http') and ('.m3u8' in text or '.mp4' in text or '.php' in text):
            return text
        return ''

    def _line_rank(self, code):
        try:
            return self.LINE_ORDER.index(code)
        except ValueError:
            return len(self.LINE_ORDER) + 1

    # ================= 首页 / 分类 =================
    def _categories(self):
        if self._cat_cache:
            return self._cat_cache
        obj = self._post_feed('/api.php/smtv/Category')
        out = []
        if isinstance(obj, list):
            for it in obj:
                if not isinstance(it, dict):
                    continue
                en = str(it.get('type_en') or '').strip()
                nm = str(it.get('type_name') or '').strip()
                if en and nm and str(it.get('type_status', 1)) != '0':
                    out.append({'type_id': en.lower(), 'type_name': nm})
        self._cat_cache = out
        return out

    def homeContent(self, filter):
        cats = self._categories()
        result = {'class': cats, 'filters': {}}
        if filter:
            for c in cats:
                f = self._filters(c['type_id'])
                if f:
                    result['filters'][c['type_id']] = f
        return result

    def homeVideoContent(self):
        obj = self._post_feed('/api.php/smtv/vod/', '&ac=list&class=tvplay&pg=1&')
        return {'list': self._videos(obj)}

    def _flitter(self, tid):
        if tid in self._flitter_cache:
            return self._flitter_cache[tid]
        obj = self._post_feed('/api.php/smtv/vod/', f'&ac=flitter&class={tid}&')
        items = []
        if isinstance(obj, dict):
            for g in (obj.get('flitter') or []):
                if not isinstance(g, dict):
                    continue
                field = str(g.get('field') or '').strip()
                name = str(g.get('name') or '').strip()
                vals = g.get('values') or []
                if not field or not name or not isinstance(vals, list):
                    continue
                vlist = [{'n': '全部', 'v': ''}]
                for v in vals:
                    v = str(v).strip()
                    if v:
                        vlist.append({'n': v, 'v': v})
                if len(vlist) > 1:
                    items.append({'key': field, 'name': name, 'value': vlist})
        self._flitter_cache[tid] = items
        return items

    def _filters(self, tid):
        return self._flitter(tid)

    def _videos(self, obj):
        arr = []
        if isinstance(obj, list):
            arr = obj
        elif isinstance(obj, dict):
            arr = obj.get('data') or obj.get('list') or []
        out = []
        if not isinstance(arr, list):
            return out
        for it in arr:
            if not isinstance(it, dict):
                continue
            nxt = str(it.get('nextlink') or '')
            m = re.search(r'ids=(\d+)', nxt)
            vid = m.group(1) if m else str(it.get('id') or it.get('vod_id') or '')
            if not vid:
                continue
            out.append({
                'vod_id': vid,
                'vod_name': str(it.get('title') or it.get('name') or ''),
                'vod_pic': str(it.get('pic') or it.get('img_url') or ''),
                'vod_remarks': str(it.get('state') or it.get('trunk') or ''),
            })
        return out

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or '').lower() or 'tvplay'
        try:
            page = int(pg)
        except Exception:
            page = 1
        extra = f'&ac=list&class={tid}&pg={page}&'
        if isinstance(extend, dict):
            for k in ('type', 'year', 'area', 'lang', 'sort'):
                v = extend.get(k)
                if v:
                    extra += f"{k}={quote(str(v), safe='')}&"
        obj = self._post_feed('/api.php/smtv/vod/', extra)
        vids = self._videos(obj)
        total = 0
        if isinstance(obj, dict):
            try:
                total = int(obj.get('videonum') or 0)
            except Exception:
                total = 0
        pc = 0
        if isinstance(obj, dict):
            try:
                pc = int(obj.get('totalpage') or 0)
            except Exception:
                pc = 0
        if not pc and total:
            pc = (total + self.page_size - 1) // self.page_size
        return {
            'list': vids,
            'page': page,
            'pagecount': pc or 1,
            'limit': self.page_size,
            'total': total or len(vids),
        }

    def searchContent(self, key, quick, pg='1'):
        try:
            page = int(pg)
        except Exception:
            page = 1
        extra = f"&ac=list&{self.search_param}={quote(str(key), safe='')}&pg={page}&"
        obj = self._post_feed('/api.php/smtv/vod/', extra)
        return {'list': self._videos(obj), 'page': page}

    # ================= 详情 =================
    def _raw_detail(self, vid):
        vid = str(vid or '').strip()
        if vid in self._detail_cache:
            return self._detail_cache[vid]
        obj = self._post_feed('/api.php/smtv/vod/', f'&ac=detail&ids={vid}&')
        if isinstance(obj, dict) and (obj.get('video_list') or obj.get('title')):
            self._detail_cache[vid] = obj
            return obj
        return None

    def detailContent(self, ids):
        vid = ''
        if isinstance(ids, (list, tuple)) and ids:
            vid = str(ids[0])
        else:
            vid = str(ids or '')
        m = re.search(r'ids=(\d+)', vid)
        if m:
            vid = m.group(1)
        obj = self._raw_detail(vid)
        if not obj:
            return {'list': []}

        lines = []
        for ln in (obj.get('video_list') or []):
            if not isinstance(ln, dict):
                continue
            code = str(ln.get('type') or '').strip()
            name = str(ln.get('name') or code).strip()
            eps = ln.get('list') or []
            if not code or not eps or code in self.BAD_LINES:
                continue
            lines.append({'code': code, 'name': name, 'eps': eps})
        lines.sort(key=lambda x: self._line_rank(x['code']))

        title = str(obj.get('title') or '')
        froms = []
        urls = []
        for ln in lines:
            froms.append(ln['name'])
            parts = []
            for ep in ln['eps']:
                if not isinstance(ep, dict):
                    continue
                ep_name = str(ep.get('title') or '').strip()
                ep_url = str(ep.get('url') or '').strip()
                if not ep_url:
                    continue
                payload = '@@'.join([ln['code'], title, ep_name, ep_url, vid])
                parts.append(f"{ep_name}${payload}")
            urls.append('#'.join(parts))

        vod = {
            'vod_id': vid,
            'vod_name': title,
            'vod_pic': str(obj.get('img_url') or ''),
            'vod_remarks': str(obj.get('trunk') or ''),
            'type_name': self._str(obj.get('type')),
            'vod_year': self._str(obj.get('pubtime')),
            'vod_area': self._str(obj.get('area')),
            'vod_actor': self._str(obj.get('actor')),
            'vod_director': self._str(obj.get('director')),
            'vod_content': str(obj.get('intro') or ''),
            'vod_play_from': '$$$'.join(froms),
            'vod_play_url': '$$$'.join(urls),
        }
        return {'list': [vod]}

    # ================= 播放 =================
    def _is_dead(self, url):
        if not url:
            return True
        for d in self.DEAD_HOSTS:
            if d in url:
                return True
        return False

    def _play_header(self, url):
        return {'User-Agent': self.default_ua}

    def playerContent(self, flag, vid, vipFlags):
        raw = str(vid or '')
        parts = raw.split('@@')
        if len(parts) < 5:
            return {'parse': 0, 'url': '', 'header': self._play_header('')}
        line_code, vod_name, ep_name, ep_url, vod_id = parts[0], parts[1], parts[2], parts[3], parts[4]

        # 主线路
        candidates = [(line_code, ep_url)]
        # 备用：同剧同一集序号的其他线路
        try:
            obj = self._raw_detail(vod_id)
            if obj:
                idx = None
                for ln in (obj.get('video_list') or []):
                    if str(ln.get('type') or '') != line_code:
                        continue
                    for i, ep in enumerate(ln.get('list') or []):
                        if isinstance(ep, dict) and str(ep.get('url') or '') == ep_url:
                            idx = i
                            break
                    break
                if idx is not None:
                    for ln in (obj.get('video_list') or []):
                        code = str(ln.get('type') or '')
                        if code == line_code or code in self.BAD_LINES:
                            continue
                        eps = ln.get('list') or []
                        if idx < len(eps) and isinstance(eps[idx], dict):
                            candidates.append((code, str(eps[idx].get('url') or '')))
        except Exception as e:
            self._log(f"备线查询失败 {e}")

        for code, u in candidates:
            if not u:
                continue
            real = self._client_url(u, code, vod_name, ep_name)
            if real and not self._is_dead(real):
                return {'parse': 0, 'url': real, 'header': self._play_header(real)}
            if real:
                self._log(f"{code} 返回掉线占位")

        self._log("播放地址还原失败，请检查 token 或 KEYSTREAM")
        return {'parse': 0, 'url': '', 'header': self._play_header('')}
