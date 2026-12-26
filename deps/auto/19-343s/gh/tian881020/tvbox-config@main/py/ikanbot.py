# -*- coding: utf-8 -*-
# [影视]爱看机器人: 镜像 aikanbot.vip / www.ikanbot.com, 公开接口 /api/getResN 出多线路 m3u8
# 2026-12-20 自行新写实测: 首页/分类/搜索/详情通, 详情30线路, 部分线路CDN本机200出m3u8
# 规格: 单文件Spider五接口、首页快照、移动UA、单请求5s/总12s、失败显示原因、parse=0直连
import sys, re, json, time
import html as _html
import urllib.request, urllib.parse
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        sys.path.append('..'); from base.spider import Spider as _Base
    except Exception:
        try: from spider import Spider as _Base
        except Exception: _Base = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'未成年|偷拍|乱伦|萝莉|幼女|loli|preteen|underage', re.I)

class Spider(_Base):
    NAME = '[影视]爱看机器人'
    HOSTS = ['https://aikanbot.vip', 'https://www.ikanbot.com']
    CLASSES = [('movie', '热门电影'), ('tv', '热门剧集'), ('billboard', '榜单')]
    SNAPSHOT = [
        {'vod_id': '1045979', 'vod_name': '以他人之名', 'vod_pic': 'https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2938157648.jpg', 'vod_remarks': ''},
        {'vod_id': '1030599', 'vod_name': '泥面人', 'vod_pic': 'https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2935829283.jpg', 'vod_remarks': ''},
        {'vod_id': '1047889', 'vod_name': '冷藏', 'vod_pic': 'https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2932201020.jpg', 'vod_remarks': ''},
        {'vod_id': '1048301', 'vod_name': '温柔以待', 'vod_pic': 'https://img9.doubanio.com/view/photo/m_ratio_poster/public/p2937251914.jpg', 'vod_remarks': ''},
        {'vod_id': '1045564', 'vod_name': '蝙蝠侠：骑士陨落 第二部', 'vod_pic': 'https://img9.doubanio.com/view/photo/m_ratio_poster/public/p2938325755.jpg', 'vod_remarks': ''},
        {'vod_id': '979257', 'vod_name': '峡湾', 'vod_pic': 'https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2932686142.jpg', 'vod_remarks': ''},
        {'vod_id': '1032566', 'vod_name': '可能的爱', 'vod_pic': 'https://img3.doubanio.com/view/photo/s_ratio_poster/public/p2935488630.jpg', 'vod_remarks': ''},
        {'vod_id': '1043697', 'vod_name': '疯了！我女友是女性主义者', 'vod_pic': 'https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2937986758.jpg', 'vod_remarks': ''},
        {'vod_id': '985382', 'vod_name': '故土', 'vod_pic': 'https://img9.doubanio.com/view/photo/s_ratio_poster/public/p2935691855.jpg', 'vod_remarks': ''},
        {'vod_id': '1031629', 'vod_name': '柳条人', 'vod_pic': 'https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2934502832.jpg', 'vod_remarks': ''},
        {'vod_id': '994137', 'vod_name': '戴高乐之战：淬炼时代', 'vod_pic': 'https://img3.doubanio.com/view/photo/m_ratio_poster/public/p2932756467.jpg', 'vod_remarks': ''},
        {'vod_id': '1023899', 'vod_name': '黑球', 'vod_pic': 'https://img9.doubanio.com/view/photo/s_ratio_poster/public/p2935652656.jpg', 'vod_remarks': ''},
    ]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = self.HOSTS[0]; self._err = ''; self._deadline = 0; self._meta = {}
    def getName(self): return self.NAME
    def getDependence(self): return []
    def init(self, extend=''): pass
    def destroy(self): pass
    def action(self, action=''): return {}
    def liveContent(self, url=''): return ''
    def manualVideoCheck(self): return False
    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4)(\?|$)', str(url or ''), re.I))
    def localProxy(self, param=None): return [404, 'text/plain', b'Not Found', {}]
    def _begin(self): self._deadline = time.time() + 12
    def _timeout(self):
        left = self._deadline - time.time() if self._deadline else 12
        return max(1.0, min(5.0, left))
    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _fail(self):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (self._err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试/换网络'}
    def _page(self, items, pg=1, pagecount=1):
        items = [i for i in items if i]
        if not items:
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg, 'pagecount': pagecount,
                'limit': len(items), 'total': len(items)}
    def _http(self, url, referer=''):
        hdrs = {'User-Agent': UA, 'Accept': 'text/html,application/json,*/*',
                'Accept-Language': 'zh-CN,zh;q=0.9'}
        if referer: hdrs['Referer'] = referer
        errs = []
        fetch = getattr(self, 'fetch', None)
        if _Base is not object and callable(fetch):
            try:
                r = fetch(url, headers=hdrs, timeout=self._timeout(), verify=False)
                text = getattr(r, 'text', None)
                if text is None and isinstance(r, dict):
                    text = r.get('content') or r.get('text') or ''
                code = getattr(r, 'status_code', None) or (r.get('code') if isinstance(r, dict) else 200)
                if text and (not code or int(code) < 400) and 'Just a moment' not in text[:2000]:
                    return text
                errs.append('HTTP %s' % code)
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:50]))
        if time.time() < (self._deadline or time.time() + 12):
            try:
                import requests as _rq
                r = _rq.get(url, headers=hdrs, timeout=self._timeout(), verify=False)
                r.encoding = 'utf-8'
                if r.status_code < 400 and r.text and 'Just a moment' not in r.text[:2000]:
                    return r.text
                errs.append('HTTP %s' % r.status_code)
            except ImportError:
                pass
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:50]))
        if time.time() < (self._deadline or time.time() + 12):
            try:
                req = urllib.request.Request(url, headers=hdrs)
                with urllib.request.urlopen(req, timeout=self._timeout()) as r:
                    text = r.read(8 * 1024 * 1024).decode('utf-8', 'ignore')
                    if 'Just a moment' not in text[:2000]:
                        return text
                    errs.append('站点验证拦截')
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:50]))
        self._err = errs[-1] if errs else '网络超时'
        return ''
    def _get(self, path):
        for h in self.HOSTS:
            if self._deadline and time.time() > self._deadline - 0.5: break
            text = self._http(h + path, h + '/')
            if text:
                self.host = h; return text
        return ''
    def _cards(self, text):
        items, seen = [], set()
        for m in re.finditer(r'href="/play/(\d+)"', text or ''):
            vid = m.group(1)
            if vid in seen: continue
            chunk = text[m.start():m.start() + 700]
            am = re.search(r'alt="([^"]+)"', chunk)
            name = self._clean(am.group(1)) if am else ''
            if not name:
                pm = re.search(r'<p[^>]*>([^<]+)</p>', chunk)
                name = self._clean(pm.group(1)) if pm else ''
            if not name or BAD.search(name): continue
            dm = re.search(r'data-src="(https?://[^"]+)"', chunk)
            seen.add(vid)
            it = {'vod_id': vid, 'vod_name': name,
                  'vod_pic': dm.group(1) if dm else '', 'vod_remarks': ''}
            self._meta[vid] = it; items.append(it)
            if len(items) >= 60: break
        return items
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': list(self.SNAPSHOT)}
    def homeVideoContent(self):
        return {'list': list(self.SNAPSHOT)}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            pg = max(1, int(pg or 1))
            if tid == 'tv':
                path = '/hot/index-tv-' + urllib.parse.quote('热门') + '.html'
            elif tid == 'billboard':
                path = '/billboard.html'
            else:
                path = '/hot/index-movie-' + urllib.parse.quote('热门') + '.html'
            items = self._cards(self._get(path))
            if not items: self._err = self._err or '列表无数据'
            return self._page(items, pg, 1)
        except Exception as e:
            self._err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try:
            text = self._get('/search?q=' + urllib.parse.quote(str(key or '')))
            items = self._cards(text)
            if not items: self._err = self._err or '搜索无结果'
            return self._page(items, 1, 1)
        except Exception as e:
            self._err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        self._begin()
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            meta = self._meta.get(vid, {})
            name = meta.get('vod_name', ''); pic = meta.get('vod_pic', ''); mtype = '1'
            text = self._get('/play/' + vid)
            if text:
                tm = re.search(r'<h1[^>]*id="video_title"[^>]*>(.*?)</h1>', text, re.S) or \
                     re.search(r'<title>(.*?)-免费在线观看', text, re.S)
                if tm: name = self._clean(tm.group(1)) or name
                pm = re.search(r'property="og:image"[^>]+content="([^"]+)', text)
                if pm: pic = pm.group(1)
                mm = re.search(r'id="mtype"[^>]+value="(\d+)"', text)
                if mm: mtype = mm.group(1)
            lines, urls = [], []
            api = self._get('/api/getResN?videoId=%s&mtype=%s' % (vid, mtype))
            try:
                data = json.loads(api) if api else {}
                lst = ((data.get('data') or {}).get('list') or []) if isinstance(data, dict) else []
            except Exception:
                lst = []; self._err = '播放接口返回异常'
            # 本机实测 bdzy/sbjxc 线路 CDN 返回200 m3u8, 排前面; 其余保持站内原序
            def _prio(item):
                s = str(item.get('resData') or '')
                return 0 if ('bdzy' in s or 'sbjxc' in s) else 1
            lst = sorted(lst, key=_prio)
            for item in lst[:20]:
                eps = []
                try:
                    res = json.loads(item.get('resData') or '[]')
                except Exception:
                    res = []
                for r in res:
                    for part in str(r.get('url') or '').split('#'):
                        if '$' in part:
                            ep, u = part.split('$', 1)
                            u = u.strip()
                            if u.startswith('http'):
                                eps.append(self._clean(ep).replace('$', ' ')[:40] + '$' + u)
                if eps:
                    lines.append('线路%d' % (len(lines) + 1))
                    urls.append('#'.join(eps[:200]))
            if not lines:
                lines = ['播放']
                urls = ['加载失败: ' + (self._err or '无可用线路') + '$' + self.host + '/play/' + vid]
            out.append({'vod_id': vid, 'vod_name': name or vid, 'vod_pic': pic,
                        'vod_remarks': ('共%d条线路' % len(lines)) if len(lines) > 1 else '',
                        'vod_content': '',
                        'vod_play_from': '$$$'.join(lines),
                        'vod_play_url': '$$$'.join(urls)})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        url = _html.unescape(str(id or '')).strip()
        header = {'User-Agent': UA, 'Referer': self.host + '/'}
        if url.startswith('http') and ('.m3u8' in url or '.mp4' in url):
            fmt = 'application/x-mpegURL' if '.m3u8' in url.split('?')[0] else 'video/mp4'
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url or self.host + '/',
                'header': header, 'format': 'video/mp4'}
