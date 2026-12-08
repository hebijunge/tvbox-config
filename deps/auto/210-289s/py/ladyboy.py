# -*- coding: utf-8 -*-
import re
import sys
import json
import gzip
import base64
import html as html_mod
import http.client
import http.cookiejar
import urllib.request
import urllib.parse
import urllib.error

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider:
        def __init__(self):
            pass


# 站点结构（2026-10-24 实测，www.ladyboy.tv，外链聚合站）：
# - 本站不托管视频：视频页只有封面海报 + 一条「Watch this video on
#   <来源站>」外链（联盟短链，跟随跳转即来源站视频页明文地址）。
#   来源站已抽样：xhamster、MZ 系（gettranny/upornia/transtxxx 等）、
#   KVS 系（analdin/anyporn 等）
# - 分类：首页是分类索引（83 个 /{slug}/ 分类，名称在卡片 img 的
#   alt="X Videos"）；另有 /best/ 精选列表。分类分页 /{slug}/{n}/，
#   分页器带末页号，pagecount 直接取最大页码
# - 卡片：整页约 190 张，结构锚点是 <a href="/videos/{id}-{slug}.html">，
#   封面是其后 img[data-src]（cdn 直链），时长是其后第一个 时:分 文本；
#   标题不在卡片里，由 slug 还原，详情页有正式标题。
#   类名是构建期随机串（aimee/jennifer 之类），解析不依赖类名
# - 翻页相邻页偶有 1-2 条重叠：榜单实时插入的边界漂移，源内按
#   「上一页 id 集」做相邻页去重（回到第 1 页自动重置）
# - 搜索：GET /search/{词}/ ，翻页 /search/{词}/{n}/
# - 播放按来源站分三路（player 现解）：
#   ① xhamster：视频页 <link rel=preload> 的签名 HLS 主清单
#   ② MZ 系：/api/videofile.php?video_id={id}&lifetime=86400000
#      回 JSON，video_url 是 base164 编码（字母表含西里尔同形字，
#      解码后是站内相对 get_file 地址）；加 &f=video.m3u8 得 HLS，
#      不加是 mp4，两个候选都经 get_file 现签、普通 GET 探活
#   ③ KVS 系：视频页 flashvars 的 video_url / 全页 get_file 地址
#      （先脱 \/ 转义；排除 _vthumb/预览/广告位），跟 302 探活
#   全灭退来源页 parse=1 让壳嗅探
_B164_CYR = {'А': 'A', 'В': 'B', 'С': 'C', 'Е': 'E', 'М': 'M'}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Spider(BaseSpider):
    def getName(self):
        return 'Ladyboy'

    def init(self, extend=''):
        self.host = 'https://www.ladyboy.tv'
        if extend:
            try:
                cfg = json.loads(extend) if isinstance(extend, str) else extend
                if isinstance(cfg, dict) and cfg.get('host'):
                    self.host = str(cfg['host']).rstrip('/')
            except Exception:
                pass
        self.ua = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                   'AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/126.0.0.0 Safari/537.36')
        self.headers = {'User-Agent': self.ua,
                        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'}
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj))
        self.opener_nr = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj), _NoRedirect)
        self.classes_cache = None
        self._last_page = {}  # tid -> (pg, set(ids))，相邻页去重用

    # ---------- 基础工具 ----------
    def _clean(self, s):
        s = html_mod.unescape(s or '')
        s = re.sub(r'<!--.*?-->', '', s, flags=re.S)
        s = re.sub(r'<[^>]+>', '', s)
        return re.sub(r'\s+', ' ', s).strip()

    def _fetch(self, url, referer='', timeout=30):
        # chunked 响应偶发截断（IncompleteRead）：截断时多抓几次，
        # 取最完整的一份；读全的那次直接返回
        best = ''
        for attempt in range(3):
            text = self._fetch_once(url, referer, timeout)
            if len(text) > len(best):
                best = text
            if text and not self._truncated:
                return text
        return best

    def _fetch_once(self, url, referer='', timeout=30):
        headers = {'User-Agent': self.ua,
                   'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'}
        if referer:
            headers['Referer'] = referer
        data = b''
        self._truncated = False
        try:
            req = urllib.request.Request(url, headers=headers)
            r = self.opener.open(req, timeout=timeout)
            try:
                data = r.read()
            except http.client.IncompleteRead as e:
                data = e.partial or b''
                self._truncated = True
            finally:
                r.close()
        except urllib.error.HTTPError as e:
            try:
                data = e.read()
            except http.client.IncompleteRead as e2:
                data = e2.partial or b''
                self._truncated = True
            except Exception:
                data = b''
        except Exception:
            return ''
        try:
            if data[:2] == b'\x1f\x8b':
                data = gzip.decompress(data)
            return data.decode('utf-8', 'ignore')
        except Exception:
            return ''

    def _final_url(self, url, referer=''):
        """跟随跳转拿最终地址（联盟短链 → 来源页明文地址）。"""
        headers = {'User-Agent': self.ua}
        if referer:
            headers['Referer'] = referer
        try:
            r = self.opener.open(
                urllib.request.Request(url, headers=headers), timeout=25)
            try:
                r.read(512)
                return r.geturl()
            finally:
                r.close()
        except Exception:
            return ''

    def _location(self, url, referer=''):
        headers = {'User-Agent': self.ua}
        if referer:
            headers['Referer'] = referer
        try:
            r = self.opener_nr.open(
                urllib.request.Request(url, headers=headers), timeout=20)
            try:
                return r.geturl()
            finally:
                r.close()
        except urllib.error.HTTPError as e:
            return e.headers.get('Location') or ''
        except Exception:
            return ''

    def _probe_media(self, url, referer='', timeout=12):
        """普通 GET 读头部字节判媒体：HLS 看 #EXTM3U，mp4 看 ftyp。"""
        try:
            headers = {'User-Agent': self.ua}
            if referer:
                headers['Referer'] = referer
            req = urllib.request.Request(url, headers=headers)
            r = self.opener.open(req, timeout=timeout)
            try:
                head = r.read(1024)
            finally:
                r.close()
            if head.lstrip().startswith(b'#EXTM3U'):
                return True
            return len(head) >= 8 and head[4:8] == b'ftyp'
        except Exception:
            return False

    # ---------- 卡片解析 ----------
    def _parse_cards(self, html):
        cards = []
        if not html:
            return cards
        anchors = list(re.finditer(
            r'href="(/videos/(\d+)-([a-z0-9-]+)\.html)"', html))
        seen = set()
        for i, m in enumerate(anchors):
            vid = m.group(2)
            if vid in seen:
                continue
            seen.add(vid)
            end = anchors[i + 1].start() if i + 1 < len(anchors) else len(html)
            seg = html[m.start():min(end, m.start() + 3000)]
            pm = re.search(r'data-src="(https?://[^"]+)"', seg)
            if not pm:
                pm = re.search(r'<img[^>]+src="(https?://[^"]+)"', seg)
            dm = re.search(r'>(\d{1,2}:\d{2}(?::\d{2})?)<', seg)
            slug = m.group(3).rstrip('-')
            name = slug.replace('-', ' ').strip()
            name = name[:1].upper() + name[1:] if name else vid
            payload = {'t': name, 'p': pm.group(1) if pm else '',
                       'v': m.group(1), 'd': dm.group(1) if dm else ''}
            token = 'L1.' + base64.urlsafe_b64encode(
                json.dumps(payload, ensure_ascii=False).encode('utf-8')
            ).decode('ascii')
            cards.append({
                'vod_id': token,
                'vod_name': name,
                'vod_pic': payload['p'],
                'vod_remarks': payload['d'],
                'style': {'type': 'rect', 'ratio': 1.78},
            })
        return cards

    def _pagecount(self, html, pg, cards):
        nums = [int(x) for x in re.findall(
            r'class="page[^"]*">\s*<a href="[^"]*?(\d+)/?"', html or '')]
        # 分页器链接形如 /{slug}/{n}/，取链接里最大的页码
        linknums = []
        i = (html or '').find('id="paginator"')
        if i >= 0:
            seg = html[i:i + 4000]
            linknums = [int(x) for x in re.findall(r'/(\d+)/"', seg)]
        cand = nums + linknums
        if cand:
            return max(cand + [pg])
        return pg + 1 if len(cards) >= 150 else pg

    def _list_result(self, tid, pg, html):
        cards = self._parse_cards(html)
        if tid:
            last = self._last_page.get(tid)
            if pg == 1 or not last or last[0] != pg - 1:
                self._last_page[tid] = (pg, {c['vod_id'] for c in cards})
            else:
                prev = last[1]
                cards = [c for c in cards if c['vod_id'] not in prev]
                self._last_page[tid] = (pg, prev | {c['vod_id'] for c in cards})
        return cards

    # ---------- 接口 ----------
    def _classes(self):
        if self.classes_cache:
            return self.classes_cache
        cats = [{'type_id': '/best/', 'type_name': '精选推荐'}]
        seen = {'/best/'}
        html = self._fetch(self.host + '/')
        for m in re.finditer(
                r'<a href="(/[a-z0-9-]+/)"[^>]*>\s*<img[^>]+alt="([^"]+?)\s*Videos"',
                html or ''):
            slug, name = m.group(1), self._clean(m.group(2))
            if slug not in seen and name:
                seen.add(slug)
                cats.append({'type_id': slug, 'type_name': name})
        self.classes_cache = cats
        return cats

    def homeContent(self, filter):
        return {'class': self._classes(), 'filters': {}}

    def homeVideoContent(self):
        html = self._fetch(self.host + '/best/')
        return {'list': self._list_result('/best/', 1, html)}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        tid = str(tid)
        if not tid.startswith('/'):
            tid = '/' + tid
        if not tid.endswith('/'):
            tid += '/'
        url = self.host + tid + (('%d/' % pg) if pg > 1 else '')
        html = self._fetch(url, referer=self.host + '/')
        cards = self._list_result(tid, pg, html)
        pc = self._pagecount(html, pg, cards)
        return {'list': cards, 'page': pg, 'pagecount': pc,
                'limit': len(cards), 'total': pc * max(len(cards), 1)}

    def searchContent(self, key, quick, pg='1'):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        kw = urllib.parse.quote(str(key).strip(), safe='')
        url = '%s/search/%s/' % (self.host, kw)
        if pg > 1:
            url += '%d/' % pg
        html = self._fetch(url, referer=self.host + '/')
        cards = self._parse_cards(html)
        pc = self._pagecount(html, pg, cards)
        return {'list': cards, 'page': pg, 'pagecount': pc,
                'limit': len(cards), 'total': pc * max(len(cards), 1)}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            token = str(ids[0]) if ids else ''
        else:
            token = str(ids)
        info = {}
        if token.startswith('L1.'):
            try:
                info = json.loads(base64.urlsafe_b64decode(
                    token[3:] + '=' * (-len(token[3:]) % 4)).decode('utf-8'))
            except Exception:
                info = {}
        vpath = info.get('v', '')
        if not vpath:
            return {'list': []}
        page = self.host + vpath
        html = self._fetch(page, referer=self.host + '/')
        title = info.get('t', '')
        pic = info.get('p', '')
        target = ''
        site = ''
        if html:
            tm = re.search(r'<title>([^<]+)</title>', html)
            if tm:
                t = self._clean(tm.group(1))
                t = re.sub(r'\s*-\s*Ladyboy TV\s*$', '', t).strip()
                if t:
                    title = t
            pm = re.search(r'embed-poster.*?<img[^>]+src="(https?://[^"]+)"',
                           html, re.S)
            if pm:
                pic = pm.group(1)
            wm = re.search(
                r'href="(https?://[^"]+)"[^>]*>\s*Watch this video on\s*([^<]+)<',
                html)
            if wm:
                site = self._clean(wm.group(2)).replace('.com', '').strip()
                target = self._final_url(wm.group(1), referer=page)
            if not target:
                # 另一类视频页没有海报外链，播放区直接是 iframe 嵌入页
                im = re.search(r'player-section.*?<iframe[^>]+src="(https?://[^"]+)"',
                                 html, re.S)
                if im:
                    target = html_mod.unescape(im.group(1))
                    site = urllib.parse.urlparse(target).netloc
                    site = site.replace('www.', '').replace('.com', '').strip()
        if not target:
            target = page
            site = '本站页面'
        vod = {
            'vod_id': token,
            'vod_name': title,
            'vod_pic': pic,
            'vod_remarks': info.get('d', ''),
            'vod_actor': site,
            'vod_play_from': site or '来源站',
            'vod_play_url': '正片$%s' % target,
        }
        return {'list': [vod]}

    # ---------- 播放：按来源站分路 ----------
    def _b164_decode(self, s):
        s = re.sub(r'[^АВСЕМA-Za-z0-9.,~]', '', s or '')
        out = []
        for ch in s:
            if ch in _B164_CYR:
                out.append(_B164_CYR[ch])
            elif ch == '.':
                out.append('+')
            elif ch == ',':
                out.append('/')
            elif ch == '~':
                out.append('=')
            else:
                out.append(ch)
        t = ''.join(out)
        t += '=' * (-len(t) % 4)
        try:
            return base64.b64decode(t).decode('utf-8', 'ignore')
        except Exception:
            return ''

    def _play_xhamster(self, url):
        html = self._fetch(url, referer='https://xhamster.com/')
        if not html:
            return ''
        cands = re.findall(r'rel="preload"[^>]+href="([^"]+\.m3u8[^"]*)"', html)
        cands += re.findall(r'https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*', html)
        for u in cands:
            u = html_mod.unescape(u)
            if self._probe_media(u, referer='https://xhamster.com/'):
                return u
        return ''

    def _play_mz(self, url):
        """MZ 系：videofile.php -> base164 -> get_file（HLS/mp4）。"""
        # 嵌入页域名（videotxxx 类）会跳到主站，先跟随拿最终地址再取 id/域名
        final = self._final_url(url, referer=url)
        if final:
            url = final
        pr = urllib.parse.urlparse(url)
        m = re.search(r'/(\d{5,})(?:[/?#]|$)', pr.path)
        if not m:
            return ''
        api = '%s://%s/api/videofile.php?video_id=%s&lifetime=86400000' % (
            pr.scheme, pr.netloc, m.group(1))
        raw = self._fetch(api, referer=url)
        if not raw:
            return ''
        try:
            data = json.loads(raw)
        except Exception:
            return ''
        if not isinstance(data, list):
            return ''
        for item in data:
            if not isinstance(item, dict) or not item.get('video_url'):
                continue
            rel = self._b164_decode(item['video_url'])
            if not rel:
                continue
            if rel.startswith('/'):
                rel = '%s://%s%s' % (pr.scheme, pr.netloc, rel)
            if not rel.startswith('http'):
                continue
            hls = rel + ('&f=video.m3u8' if '?' in rel else '?f=video.m3u8')
            for cand in (hls, rel):
                if self._probe_media(cand, referer=url):
                    return cand
        return ''

    def _play_kvs(self, url):
        pr = urllib.parse.urlparse(url)
        referer = '%s://%s/' % (pr.scheme, pr.netloc)
        html = self._fetch(url, referer=referer)
        if not html:
            return ''
        flat = html.replace('\\/', '/')
        gfs = []
        for m in re.finditer(
                r"""["']?(?:video_url|video_alt_url\d*)["']?\s*:\s*["'](https?://[^"']+)["']""",
                flat):
            gfs.append(m.group(1))
        gfs += re.findall(r'https?://[^\s"\'<>]+get_file[^\s"\'<>]*', flat)
        gfs.sort(key=lambda u: ('_vthumb' in u or 'preview' in u.lower()
                                or '/ads/' in u))
        seen = set()
        for gf in gfs:
            gf = html_mod.unescape(gf).rstrip('\\')
            if gf in seen or '_vthumb' in gf or '/ads/' in gf:
                continue
            seen.add(gf)
            # 先直接探 get_file 本身（探活会跟随 302 到 CDN），
            # 不行再探 302 的落点地址
            if self._probe_media(gf, referer=url):
                return gf
            loc = self._location(gf, referer=url)
            if loc and loc != gf and self._probe_media(loc, referer=referer):
                return loc
        media = []
        for m in re.finditer(r'https?://[^\s"\'<>]+\.(?:m3u8|mp4)[^\s"\'<>]*',
                             flat):
            u = html_mod.unescape(m.group(0))
            if '/ads/' in u or '/ad/' in u or '_vthumb' in u:
                continue
            if u not in media:
                media.append(u)
        # 预览/预告片排最后：正片候选都探不活时才轮到它们
        media.sort(key=lambda u: ('preview' in u.lower()
                                  or '_tr.mp4' in u.lower()))
        for u in media:
            if self._probe_media(u, referer=referer):
                return u
        return ''

    def playerContent(self, flag, id, vipFlags):
        url = str(id)
        header = {'User-Agent': self.ua, 'Referer': url}
        host = urllib.parse.urlparse(url).netloc.lower()
        got = ''
        if 'xhamster' in host:
            got = self._play_xhamster(url)
        if not got:
            got = self._play_mz(url)
        if not got:
            got = self._play_kvs(url)
        if got:
            return {'parse': 0, 'jx': 0, 'url': got,
                    'header': {'User-Agent': self.ua, 'Referer': url}}
        return {'parse': 1, 'jx': 1, 'url': url, 'header': header}

    def isVideoFormat(self, url):
        u = (url or '').lower()
        return '.m3u8' in u or '.mp4' in u

    def localProxy(self, params):
        # 只返 3 段 [状态码, mime, bytes]
        try:
            if isinstance(params, dict) and params.get('type') == 'pic':
                url = params.get('url', '')
                if url:
                    req = urllib.request.Request(
                        url, headers={'User-Agent': self.ua,
                                      'Referer': self.host + '/'})
                    r = self.opener.open(req, timeout=15)
                    try:
                        raw = r.read()
                    finally:
                        r.close()
                    if raw[:3] == b'\xff\xd8\xff':
                        return [200, 'image/jpeg', raw]
                    if raw[:8] == b'\x89PNG\r\n\x1a\n':
                        return [200, 'image/png', raw]
                    if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
                        return [200, 'image/webp', raw]
        except Exception:
            pass
        return [404, 'text/plain', b'']

    def destroy(self):
        pass
