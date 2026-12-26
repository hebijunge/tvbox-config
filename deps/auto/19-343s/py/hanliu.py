# -*- coding: utf-8 -*-
# 韩流（csp_Hxq 改写 py 版）
# 实测 2026-12-25：公开站 jennyhow.com /hxq/ 栏目（韩小圈/韩圈同站）列表可达；
# 详情页我方网络反复超时、搜索有浏览器验证（不绕），详情/播放按 module 模板通用结构写，未联网验通。
NAME = '韩流'
HOST = 'https://www.jennyhow.com'
CATS = [('1', '最新韩剧'), ('2', '韩国电影'), ('3', '韩国综艺'), ('4', '韩国动漫')]

import re, json, time, html, base64
import urllib.request, urllib.parse, urllib.error

try:
    from base.spider import Spider as _Base
except Exception:
    try:
        import sys; sys.path.append('..')
        from base.spider import Spider as _Base
    except Exception:
        class _Base(object):
            pass

UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
BAD = ('幼态','萝莉','师生','偷拍','流出','无码','成人','伦理片','福利姬')

def _clean(s):
    if not s: return ''
    s = re.sub(r'<[^>]+>', ' ', str(s))
    return re.sub(r'\s+', ' ', html.unescape(s)).strip()

def _bad(name):
    return any(w in (name or '') for w in BAD)

class Spider(_Base):
    def __init__(self):
        self.host = HOST
        self._meta = {}
        self._deadline = 0

    def getDependence(self): return []
    def getName(self): return NAME
    def destroy(self): return None
    def action(self, action=None): return {}
    def manualVideoCheck(self): return False
    def isVideoFormat(self, url=''):
        return bool(re.search(r'\.(m3u8|mp4|flv|mkv)(\?|$)', url or '', re.I))

    def init(self, extend=''):
        try:
            if isinstance(extend, dict):
                h = extend.get('host') or extend.get('url') or ''
            elif isinstance(extend, str) and extend.strip().startswith('{'):
                d = json.loads(extend); h = d.get('host') or d.get('url') or ''
            elif isinstance(extend, str) and extend.strip().startswith('http'):
                h = extend.strip()
            else:
                h = ''
            if h:
                p = urllib.parse.urlparse(h)
                if p.scheme and p.netloc:
                    self.host = p.scheme + '://' + p.netloc
        except Exception:
            pass
        return None

    def _begin(self):
        self._deadline = time.time() + 12

    def _get(self, url, referer=None):
        # 单请求 5 秒，总时限 12 秒；失败抛错由上层转失败条目，不缓存失败
        left = self._deadline - time.time() if self._deadline else 5
        if left <= 0.3:
            raise TimeoutError('总时限12秒已到')
        last = None
        for _try in range(2):  # 连接被断时在总时限内重试一次
            left = self._deadline - time.time() if self._deadline else 5
            if left <= 0.3: break
            req = urllib.request.Request(url, headers={
                'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9',
                'Accept-Encoding': 'gzip', 'Referer': referer or (self.host + '/')})
            try:
                with urllib.request.urlopen(req, timeout=min(5, left)) as r:
                    raw = r.read(3 * 1024 * 1024)
                    if r.headers.get('Content-Encoding') == 'gzip':
                        import gzip as _gz; raw = _gz.decompress(raw)
                    return raw.decode('utf-8', 'ignore')
            except Exception as e:
                last = e
        raise last if last else TimeoutError('总时限12秒已到')

    def _abs(self, u):
        if not u: return ''
        u = html.unescape(u.strip())
        if u.startswith('//'): return 'https:' + u
        return urllib.parse.urljoin(self.host + '/', u)

    def _fail(self, reason):
        return [{'vod_id': 'fail', 'vod_name': '加载失败: ' + str(reason)[:80],
                 'vod_pic': '', 'vod_remarks': '请稍后重试', 'vod_content': str(reason)[:200]}]

    def _remember(self, items):
        for it in items:
            self._meta[it['vod_id']] = dict(it)

    def _probe(self, url, referer=None):
        # parse:0 门禁：m3u8 验 #EXTM3U，mp4 验 ftyp；网络异常降 parse:1 不误杀
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA, 'Referer': referer or (self.host + '/'),
                'Range': 'bytes=0-2047'})
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(2048)
                if r.status not in (200, 206): return False
                if b'#EXTM3U' in head: return True
                if len(head) > 8 and head[4:8] == b'ftyp': return True
                ct = (r.headers.get('Content-Type') or '').lower()
                return ('mpegurl' in ct or ct.startswith('video/')) and b'<html' not in head.lower()
        except Exception:
            return False

    def localProxy(self, param=None):
        return [404, 'text/plain; charset=utf-8', b'not found', {}]

    def _cards(self, page):
        items, seen = [], set()
        for m in re.finditer(r'href="/hanxiaoquan/(\d+)\.html"[^>]*title="([^"]*)"[^>]*>\s*<img[^>]*data-src="([^"]*)"', page):
            vid, name, pic = m.group(1), _clean(m.group(2)), m.group(3)
            if vid in seen or not name or _bad(name): continue
            seen.add(vid)
            items.append({'vod_id': vid, 'vod_name': name, 'vod_pic': self._abs(pic),
                          'vod_remarks': '', 'vod_content': ''})
        self._remember(items)
        return items

    def homeContent(self, filter=None):
        self._begin()
        cls = [{'type_id': t, 'type_name': n} for t, n in CATS]
        try:
            lst = self._cards(self._get(self.host + '/hxq/1.html'))[:24] or self._fail('首页无列表')
        except Exception as e:
            lst = self._fail(e)
        return {'class': cls, 'filters': {}, 'list': lst}

    def homeVideoContent(self):
        self._begin()
        try:
            return {'list': self._cards(self._get(self.host + '/hxq/1.html'))[:24]}
        except Exception as e:
            return {'list': self._fail(e)}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            pg = max(1, int(pg))
            url = '%s/hxq/%s.html' % (self.host, tid) if pg == 1 else '%s/hxq/%s-%d.html' % (self.host, tid, pg)
            page = self._get(url)
            items = self._cards(page)
            pages = [int(x) for x in re.findall(r'/hxq/%s-(\d+)\.html' % tid, page)]
            pagecount = max(pages) if pages else pg
            return {'list': items or self._fail('分类无内容'), 'page': pg,
                    'pagecount': pagecount, 'limit': len(items),
                    'total': pagecount * max(1, len(items))}
        except Exception as e:
            return {'list': self._fail(e), 'page': int(pg or 1), 'pagecount': 1, 'limit': 1, 'total': 1}

    def detailContent(self, ids):
        self._begin()
        vid = re.sub(r'\D', '', str(ids[0] if isinstance(ids, (list, tuple)) else ids))
        try:
            page = self._get('%s/hanxiaoquan/%s.html' % (self.host, vid))
            title = re.search(r'<h1[^>]*>(.*?)</h1>', page, re.S) or re.search(r'<title>([^<_]+)', page)
            pic = re.search(r'data-src="(https?://[^"]+)"', page)
            groups = {}
            for m in re.finditer(r'href="([^"]*(?:play|bofang)[^"]*)"[^>]*>([^<]{1,40})<', page):
                href, text = m.group(1), _clean(m.group(2))
                sm = re.search(r'-(\d+)-(\d+)(?:\.html)?$', href)
                sid = sm.group(1) if sm else '1'
                groups.setdefault(sid, []).append((text, href))
            lines, eps_all = [], []
            for sid in sorted(groups, key=lambda x: int(x) if x.isdigit() else 99):
                eps, seen = [], set()
                for text, href in groups[sid]:
                    if href in seen: continue
                    seen.add(href)
                    eps.append('%s$%s' % ((text or '播放').replace('$', '').replace('#', '')[:30], href))
                if eps:
                    lines.append('线路' + sid); eps_all.append('#'.join(eps))
            def field(label):
                m = re.search(label + r'[:：]\s*(.*?)(?:</li>|</p>|<br)', page, re.S)
                return _clean(m.group(1)) if m else ''
            vod = {'vod_id': vid,
                   'vod_name': _clean(title.group(1)) if title else self._meta.get(vid, {}).get('vod_name', vid),
                   'vod_pic': self._abs(pic.group(1)) if pic else self._meta.get(vid, {}).get('vod_pic', ''),
                   'vod_remarks': '', 'vod_content': field('简介') or field('剧情'),
                   'type_name': field('类型'), 'vod_year': field('年份'), 'vod_area': '韩国',
                   'vod_actor': field('主演'), 'vod_director': field('导演'),
                   'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(eps_all)}
            return {'list': [vod]}
        except Exception as e:
            meta = self._meta.get(vid, {})
            return {'list': [dict(meta, vod_id=vid, vod_name=meta.get('vod_name') or ('加载失败: ' + str(e)[:60]),
                                  vod_play_from='', vod_play_url='')]}

    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try:
            pg = max(1, int(pg))
            page = self._get('%s/vodsearch/%s----------%d---.html' % (self.host, urllib.parse.quote(str(key)), pg))
            if '验证浏览器' in page or '安全验证' in page:
                return {'list': self._fail('站方搜索需浏览器验证，未绕过；请用分类浏览'),
                        'page': pg, 'pagecount': 1, 'limit': 1, 'total': 1}
            items = self._cards(page)
            return {'list': items or self._fail('无搜索结果'), 'page': pg, 'pagecount': pg,
                    'limit': len(items), 'total': len(items)}
        except Exception as e:
            return {'list': self._fail(e), 'page': 1, 'pagecount': 1, 'limit': 1, 'total': 1}

    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        play_url = self._abs(str(id))
        try:
            page = self._get(play_url)
            url = ''
            m = re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*(?:</script>|;)', page, re.S)
            if m:
                try:
                    data = json.loads(m.group(1)); url = data.get('url') or ''
                    if url and data.get('encrypt') == 1:
                        url = base64.b64decode(url).decode('utf-8', 'ignore')
                    elif url and data.get('encrypt') == 2:
                        url = urllib.parse.unquote(base64.b64decode(url).decode('utf-8', 'ignore'))
                except Exception:
                    url = ''
            if not url:
                cand = re.findall(r'https?://[^\s"\'<>]+?\.(?:m3u8|mp4)(?:\?[^\s"\'<>]*)?', page)
                url = cand[0] if cand else ''
            if url and self._probe(url, play_url):
                fmt = 'application/x-mpegURL' if '.m3u8' in url else 'video/mp4'
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                        'header': {'User-Agent': UA, 'Referer': play_url}, 'format': fmt}
        except Exception:
            pass
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': play_url,
                'header': {'User-Agent': UA, 'Referer': self.host + '/'}}
