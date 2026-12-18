# -*- coding: utf-8 -*-
# ccMixter 音乐型 TVBox Python源（2026-12-17 实测新写，打法：HTML正则）
# 站点：ccmixter.org，CC 授权免费音乐社区，整曲 mp3 公开直链。
# 结构实测：列表页 <div class="upload"> 块（upload_avatar封面/dc:title曲名+站内id/
#   dc:creator艺人/upload_date/taglinks标签/upload_info about=mp3直链）；
#   栏目 /view/media/remix/latest、/tags/editorial_pick 与 /tags/<tag>，翻页 ?offset=(页-1)*12
#   （/view/media/remix|picks 本身是无列表的落地页，实测改用 latest/标签页）；
#   详情 /files/<user>/<id>（h1.title/credit_info艺人·时长·BPM/简介/taglinks/mp3）；
#   站内搜索页无 SSR 结果，搜索先走 /tags/<词>，无果再走 dig.ccmixter.org/search HTML。
# 骨架：继承 base.spider 三级导入、移动UA、单请求5秒/总时限12秒、失败条目带原因、
# 失败不缓存、vod_id只存站内id(user/id)、敏感过滤、gzip、extend镜像、
# 栏目快照带homeContent.list且封面非空、真直链门禁（parse:0前验媒体头，验不过降parse:1）、
# header dict、localProxy四项。只GET公开免费内容，不登录、不付费、不绕验证码。
import sys, re, json, time, gzip, zlib, base64, html as _html
import urllib.request, urllib.parse, urllib.error
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'伦理|情色|成人|萝莉|幼女|未成年|loli|preteen|underage|porn|xxx|nsfw|explicit', re.I)
LOGO = 'https://ccmixter.org/mixter-files/images/cc-mixter-logo-new.png'
_SNAP_B64 = "eNrNl01v2zYYx78KkdMOTiJZ8etpTtKuL3Mb1G2DYigIWqIlxpIokFQSpyjQHYa1wIAl2xAM64Ch627DsGBbsJcMPQzYN6nz8i1GSbZjm7Qbpz3sYFgm+X/48OeHf1KP5mwfcT5XBR89mhOdCEPiyB9zDAdkey4HsrYQBThpPf72yfH+wZ2073EOjCgiYre5ojj5e//01d7JL6/OnjxTJAK5VexjWzAaElvVfnXY/WlXq9pAOzvq+KeH3Zc/asczarfV1ex9enz0jXa8RyLo0UiRdL8+6n75VCtJORIb+aro8x+6n/yhFbWor8nrYO/04KV2fKTJ6fjw49MXn2mHo6BJcCg0MzzvPv9NPwNBIVUEZ198f7KrF7gxEYipi9599vpoX0/KI75KaSVt1Y0nIRcsDuRCNHBP/vr57LtfX/8p6+Sh7PMJF1kxb1KnF2P59grDW4sls1C2En3S05fXKXU6YAUx6ve7ZCEnPZ4QEa8uLtq2rHaB2QJl7qJNQyHzWOyFvF1fvnMFXrkFMYRCfmDeMOZNs2JtV5YWNiK3H1LuJsTaPE2G2lIJ/vkd3PXiHFjFNjBLOZA38kXwPjCrBRPU6n0dsgVl5ypl8VsMRREJXdjBiOVAumlzIMK+nwMBdgjKeJ6jEHgbcYYcQluEewmSUmUcyXovKLgXyRwxeCBjg3UiPNAQeGFhYRZOY/NtoCAgIeQB8v0JfEYVCadGHPY4WQNOpeqSBdZUTqPqt+fVoLG/ge6FRKSsykr5ICE8+XeugHVGXE+AeVADdRQC2gJ3Z2Q1NFf2CJNnOA8/pFzAVYZRwLPKikIduUwEEtFkbFZZh21IqjBLuQxYNaMAmoYhP4Uc6LvkGLRaRLepg1NixXFiN6Rzy/22iVk4C5x+TJ+61MzPo5AEKYsMiEtaGiA9TQoDiR6M/ADGUjVf0sHoyS4CwpQgTAnCtiM/5uMckBMQhvwmbZZKKYzCtK0m+lvtvWuysQOuzVg+I7Ndr38ADatiTHOiWiYAy7Q5CZFVNQ0tonPpBTAZ5QI0KsYkTDzCdjvlkx/nk9jPVcK4kP4jV8lAg/pcEBvPAiaLb5YnYGgk3QmAq4z0AJhDNWKWdH6cit7eXm7gVkuGwk6xnAAoKl5sgZsyHp9lucMxB89TfUPglnSsm4hJfRMzd/RwMgYwilXL0sIYD/DuwSjGex0sY5/gTfy/QWNcDo3GVfIFaFoydksm4mO4SeWlUtk1dQYfYC5X6KBOikhx2lW0FYJbiaPc7/z7AnvyWJwF1sgEdRoLLyLYxveXYAHWfLHcdh1YsVamOcxwiITcOnYycpVhcFoTHpa+gVnmKiNHk2IxtCVkVoKEKSrlFmh7VJoKBxIRiKOZzOU8cvbFMZpWUYNBaSXFOONRPr8AmtW8qQMyEF6ogoykinJg5OY8xmSVyHZOaIh8uBb7PD2vi4oFNzzUjj0k7+yXMl91lv6w5CSfVjzphUe+F+5I25/AyqhaRR2rIek7uAIiu32D5vMpHnMcTw2sMRoQjiXr9AhflfnPdOvrh+dx6CavkFB4cdCc6ko9yWQshraE+rrLMHn4+D/s2FaM"

class Spider(_BaseSpider):
    HOSTS = ['https://ccmixter.org']
    CLASSES = [('remix', '最新Remix'), ('picks', '编辑精选'),
               ('tag:electronic', '电子'), ('tag:jazz', '爵士'), ('tag:rock', '摇滚'),
               ('tag:hip_hop', '嘻哈'), ('tag:classical', '古典'), ('tag:folk', '民谣'),
               ('tag:pop', '流行'), ('tag:ambient', '氛围'), ('tag:piano', '钢琴'),
               ('tag:guitar', '吉他'), ('tag:chill', 'Chill'), ('tag:instrumental', '纯音乐')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._last_err = ''
    def getDependence(self): return []
    def getName(self): return 'ccMixter音乐'
    def destroy(self): return None
    def action(self, action): return {}
    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict): extend = json.dumps(extend)
            if isinstance(extend, (list, tuple)): extend = json.dumps({'hosts': list(extend)})
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'):
                    extra += [h.strip() for h in re.split(r'[,#]', ext) if h.strip().startswith('http')]
            norm = []
            for h in extra:
                p = urllib.parse.urlparse(h)
                if p.scheme in ('http', 'https') and p.netloc:
                    norm.append('%s://%s' % (p.scheme, p.netloc))
            if norm:
                self.hosts = norm + [h for h in self.hosts if h not in norm]
                self.host = self.hosts[0]
        except Exception: pass
    def _clean(self, s):
        if isinstance(s, (list, tuple)): s = ', '.join(str(x) for x in s)
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:30] or '播放'
    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': LOGO, 'vod_remarks': '下拉刷新重试'}
    def _get_text(self, path, deadline=None):
        deadline = deadline or time.time() + 12
        if path.startswith('http'):
            urls = [path]
        else:
            hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
            if self.host in hosts:
                hosts.remove(self.host); hosts.insert(0, self.host)
            urls = [h + path for h in hosts]
        for url in urls + urls:
            if time.time() >= deadline: break
            host = '%s://%s' % (urllib.parse.urlparse(url).scheme, urllib.parse.urlparse(url).netloc)
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip',
                    'Accept': 'text/html,application/xhtml+xml,*/*',
                    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8', 'Referer': host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(4 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    text = raw.decode('utf-8', 'ignore')
                    if len(text) > 2000 and ('/files/' in text or 'upload' in text):
                        if not path.startswith('http'): self.host = host
                        return text
                    self._last_err = '页面无数据(疑似挑战页)'
            except Exception as e:
                self._last_err = '%s %s' % (type(e).__name__, str(e)[:60])
            self._bad_until[host] = time.time() + 600
        return None
    def _page(self, items, pg, pagecount=None, total=None):
        items = [i for i in items if i]
        if not items:
            if pg > 1:
                return {'list': [], 'page': pg, 'pagecount': pg, 'limit': 0, 'total': 0}
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg,
                'pagecount': pagecount if pagecount else (999 if len(items) >= 12 else pg),
                'limit': len(items), 'total': total if total is not None else 9999}
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class') and snap.get('list'):
                return {'class': snap['class'], 'filters': {}, 'list': snap['list']}
        except Exception: pass
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        try:
            lst = self.categoryContent(self.CLASSES[0][0], 1).get('list', [])
            if lst and lst[0].get('vod_id') != 'fail':
                return {'list': lst}
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('list'): return {'list': snap['list']}
        except Exception: pass
        return {'list': [self._fail()]}
    def _probe_media(self, url, header):
        try:
            req = urllib.request.Request(url, headers=dict(header, Range='bytes=0-2047'))
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(2048)
                ct = (r.headers.get('Content-Type') or '').lower()
                if head.startswith(b'#EXTM3U') or b'ftyp' in head[:16]: return True
                if head.startswith(b'ID3') or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0): return True
                if head[:4] in (b'OggS', b'\x1aE\xdf\xa3') or head[4:8] == b'ftyp': return True
                return any(k in ct for k in ('video', 'audio', 'mpegurl', 'octet-stream'))
        except urllib.error.HTTPError as e:
            return e.code in (403, 429) or e.code >= 500
        except Exception:
            return True
    def _play(self, url, referer, fmt='audio/mpeg'):
        header = {'User-Agent': UA, 'Referer': referer}
        url = _html.unescape(str(url or '')).strip()
        path = url.lower().split('?')[0]
        if url.startswith('http') and path.endswith(('.m3u8', '.mp4', '.m4v', '.mov', '.mkv', '.webm', '.ogv', '.mp3', '.m4a')):
            if self._probe_media(url, header):
                if path.endswith('.m3u8'): fmt = 'application/x-mpegURL'
                elif path.endswith(('.mp3', '.m4a')): fmt = 'audio/mpeg'
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url or referer, 'header': header, 'format': fmt}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(
            ('.mp4', '.m3u8', '.mov', '.mkv', '.webm', '.ogv', '.mp3', '.m4a'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        try:
            if isinstance(param, str): param = json.loads(param)
        except Exception: pass
        return [404, 'text/plain', b'Not Found', {}]

    # ---- ccMixter HTML正则 ----
    def _parse_list(self, text):
        items, seen = [], set()
        for block in re.split(r'<div class="upload"', text or '')[1:]:
            try:
                m = re.search(r'property="dc:title"[^>]*href="https?://[^"/]+/files/([^"/]+)/(\d+)"[^>]*>(.*?)</a>',
                              block, re.S)
                if not m: continue
                vid = '%s/%s' % (m.group(1), m.group(2))
                name = self._clean(m.group(3))
                if not name or vid in seen or BAD.search(name): continue
                tags = re.findall(r'href="https?://[^"/]+/tags/([^"]+)"', block)
                if any(BAD.search(t) for t in tags): continue
                seen.add(vid)
                pic = re.search(r'upload_avatar"><img src="([^"]+)"', block)
                creator = re.search(r'property="dc:creator"[^>]*>(.*?)</a>', block, re.S)
                date = re.search(r'upload_date">.*?</div>(.*?)</div>', block, re.S)
                artist = self._clean(creator.group(1)) if creator else m.group(1)
                it = {'vod_id': vid, 'vod_name': name,
                      'vod_pic': _html.unescape(pic.group(1)) if pic else LOGO,
                      'vod_remarks': artist + ((' · ' + self._clean(date.group(1))) if date else ''),
                      'vod_actor': artist,
                      'type_name': ', '.join(tags[:4])}
                self._meta[vid] = it
                items.append(it)
            except Exception:
                continue
        return items
    def _list_page(self, path, pg):
        text = self._get_text(path)
        if text is None:
            return self._page([], pg)
        items = self._parse_list(text)
        if not items:
            self._last_err = '列表解析为空'
            return self._page([], pg)
        offsets = [int(x) for x in re.findall(r'[?&]offset=(\d+)', text)]
        pagecount = (max(offsets) // 12 + 1) if offsets else None
        return self._page(items, pg, pagecount=pagecount)
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1)); tid = str(tid or 'remix')
            off = (pg - 1) * 12
            if tid.startswith('tag:'):
                path = '/tags/' + urllib.parse.quote(tid[4:])
            elif tid == 'remix':
                path = '/view/media/remix/latest'
            elif tid == 'picks':
                path = '/tags/editorial_pick'
            else:
                path = '/tags/' + urllib.parse.quote(tid)
            if off: path += '?offset=%d' % off
            return self._list_page(path, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = max(1, int(pg or 1)); k = str(key or '').strip()
            if not k or BAD.search(k): return self._page([], 1)
            tag = re.sub(r'[^a-z0-9_]+', '_', k.lower()).strip('_')
            if tag:
                r = self.categoryContent('tag:' + tag, pg)
                if r['list'] and r['list'][0].get('vod_id') != 'fail':
                    return r
            if pg > 1:
                return self._page([], pg)
            # dig.ccmixter.org 搜索 HTML 兜底（无封面，用站标，详情页补真封面）
            text = self._get_text('https://dig.ccmixter.org/search?searchp=' +
                                  urllib.parse.quote(k))
            items, seen = [], set()
            for m in re.finditer(r'class="upload-link"[^>]*href="https?://[^"/]+/files/([^"/]+)/(\d+)"[^>]*>(.*?)</a>\s*'
                                 r'(?:<a class="people-link[^>]*>(.*?)</a>)?', text or '', re.S):
                vid = '%s/%s' % (m.group(1), m.group(2))
                name = self._clean(m.group(3))
                if not name or vid in seen or BAD.search(name): continue
                seen.add(vid)
                artist = self._clean(m.group(4)) if m.group(4) else m.group(1)
                it = {'vod_id': vid, 'vod_name': name, 'vod_pic': LOGO,
                      'vod_remarks': artist, 'vod_actor': artist}
                self._meta[vid] = it
                items.append(it)
            if not items: self._last_err = '无搜索结果'
            return self._page(items[:40], pg, pagecount=1)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip().strip('/')
            if not vid or vid == 'fail': continue
            text = self._get_text('/files/' + urllib.parse.quote(vid, safe='/'))
            meta = self._meta.get(vid, {})
            if not text:
                out.append(dict(meta, vod_id=vid,
                                vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_pic=meta.get('vod_pic') or LOGO,
                                vod_play_from='ccMixter MP3', vod_play_url='重试$' + vid))
                continue
            title = re.search(r'<h1 class="title">(.*?)</h1>', text, re.S)
            name = self._clean(title.group(1)) if title else meta.get('vod_name', '')
            pic = re.search(r'<img src="(https?://[^"]+/content/[^"]+\.(?:jpg|png|gif))" style="float:right"', text)
            if not pic:
                pic = re.search(r'<img src="(https?://[^"]+/content/[^"]+\.(?:jpg|png|gif))"', text)
            credit = {}
            for th, td in re.findall(r'<tr><th>([^<]+)</th><td>(.*?)</td></tr>', text, re.S):
                credit[self._clean(th).lower()] = self._clean(td)
            desc = ''
            dm = re.search(r'</table>\s*(.*?)\s*<div class="taglinks">', text, re.S)
            if dm: desc = self._clean(dm.group(1))[:2000]
            tags = re.findall(r'href="https?://[^"/]+/tags/([^"]+)"', text)
            mp3s, seen = [], set()
            for u in re.findall(r'https?://[^\s"\'<>]+\.mp3', text):
                u = _html.unescape(u)
                if u not in seen and not re.search(r'preview|sample|trailer', u, re.I):
                    seen.add(u); mp3s.append(u)
            eps = []
            for i, u in enumerate(mp3s[:10]):
                label = name if len(mp3s) == 1 else '%s %d' % (name, i + 1)
                if credit.get('length'): label += ' ' + credit['length']
                eps.append(self._ep(label) + '$' + u)
            it = {'vod_id': vid, 'vod_name': name or meta.get('vod_name', ''),
                  'vod_pic': _html.unescape(pic.group(1)) if pic else (meta.get('vod_pic') or LOGO),
                  'vod_remarks': ' · '.join(x for x in [credit.get('by', ''), credit.get('length', ''),
                                                         ('BPM ' + credit['bpm']) if credit.get('bpm') else ''] if x),
                  'vod_actor': credit.get('featuring') or credit.get('by') or meta.get('vod_actor', ''),
                  'type_name': ', '.join(dict.fromkeys(tags[:6])),
                  'vod_content': desc,
                  'vod_play_from': 'ccMixter MP3',
                  'vod_play_url': '#'.join(eps) if eps else '打开原页$' + self.host + '/files/' + vid}
            self._meta[vid] = it
            out.append(it)
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '')
        if not url.startswith('http'):
            d = self.detailContent([url]).get('list') or []
            if d:
                ep = str(d[0].get('vod_play_url') or '').split('#')[0]
                if '$http' in ep: url = ep.split('$', 1)[1]
        return self._play(url, self.host + '/', 'audio/mpeg')
