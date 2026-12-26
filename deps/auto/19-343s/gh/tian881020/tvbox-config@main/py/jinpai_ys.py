# -*- coding: utf-8 -*-
# [影视]金牌影视: 原站 jpyy.com 播放需应用签名未解, 换同名镜像 www.ujpulzr.com 自写
# 2026-12-20 实测: 首页/分类/搜索(POST /jins/)/详情通, /play-eps/ 出选集,
# 播放页 videoSrc 为 m3u8 直链, 剧集线路 CDN 本机200出m3u8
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
ADULT = re.compile(r'交合|色欲|淫妻|淫乱|性爱|做爱|波多野|女优|AV女|无码|有码', re.I)

class Spider(_Base):
    NAME = '[影视]金牌影视'
    HOST = 'https://www.ujpulzr.com'
    CLASSES = [('dianying', '电影'), ('dianshiju', '电视剧'), ('dongman', '动漫'),
               ('zongyi', '综艺'), ('duanju', '短剧'), ('jilupian', '纪录片')]
    SNAPSHOT = [
        {'vod_id': '29932889', 'vod_name': '叛谍猎手', 'vod_pic': 'https://www.ujpulzr.com/jind/29932889.jpg', 'vod_remarks': 'HD中字'},
        {'vod_id': '86740801', 'vod_name': '黎明殉命', 'vod_pic': 'https://www.ujpulzr.com/jind/86740801.jpg', 'vod_remarks': ''},
        {'vod_id': '22054598', 'vod_name': '暴烈司机', 'vod_pic': 'https://www.ujpulzr.com/jind/22054598.jpg', 'vod_remarks': ''},
        {'vod_id': '59793757', 'vod_name': '一击3', 'vod_pic': 'https://www.ujpulzr.com/jind/59793757.jpg', 'vod_remarks': ''},
        {'vod_id': '50874304', 'vod_name': '复仇者联盟5', 'vod_pic': 'https://www.ujpulzr.com/jind/50874304.jpg', 'vod_remarks': ''},
        {'vod_id': '60696629', 'vod_name': '出租特警', 'vod_pic': 'https://www.ujpulzr.com/jind/60696629.jpg', 'vod_remarks': ''},
        {'vod_id': '61154782', 'vod_name': '盛夏的猎户座', 'vod_pic': 'https://www.ujpulzr.com/jind/61154782.jpg', 'vod_remarks': ''},
        {'vod_id': '72033858', 'vod_name': '为了你的母亲', 'vod_pic': 'https://www.ujpulzr.com/jind/72033858.jpg', 'vod_remarks': ''},
        {'vod_id': '26879015', 'vod_name': '烈探', 'vod_pic': 'https://www.ujpulzr.com/jind/26879015.jpg', 'vod_remarks': ''},
        {'vod_id': '65344825', 'vod_name': '拉纳巴利', 'vod_pic': 'https://www.ujpulzr.com/jind/65344825.jpg', 'vod_remarks': ''},
        {'vod_id': '89764359', 'vod_name': '鼓手男孩', 'vod_pic': 'https://www.ujpulzr.com/jind/89764359.jpg', 'vod_remarks': ''},
        {'vod_id': '8577502', 'vod_name': '美国开膛手:失控', 'vod_pic': 'https://www.ujpulzr.com/jind/8577502.jpg', 'vod_remarks': ''},
    ]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self._err = ''; self._deadline = 0; self._meta = {}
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
    def _http(self, path, data=None):
        url = self.HOST + path
        hdrs = {'User-Agent': UA, 'Accept': 'text/html,application/json,*/*',
                'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': self.HOST + '/'}
        body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else None
        errs = []
        try:
            import requests as _rq
            r = _rq.request('POST' if body else 'GET', url, headers=hdrs,
                            data=data, timeout=self._timeout(), verify=False)
            r.encoding = 'utf-8'
            if r.status_code < 400 and r.text:
                return r.text
            errs.append('HTTP %s' % r.status_code)
        except ImportError:
            pass
        except Exception as e:
            errs.append('%s %s' % (type(e).__name__, str(e)[:50]))
        if time.time() < (self._deadline or time.time() + 12):
            try:
                req = urllib.request.Request(url, headers=hdrs, data=body)
                with urllib.request.urlopen(req, timeout=self._timeout()) as r:
                    return r.read(8 * 1024 * 1024).decode('utf-8', 'ignore')
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:50]))
        self._err = errs[-1] if errs else '网络超时'
        return ''
    def _cards(self, text, cap=400):
        items, seen = [], set()
        for m in re.finditer(r'href="/jind/(\d+)/" title="([^"]+)"(?: data-original="([^"]+)")?', text or ''):
            vid, name = m.group(1), self._clean(m.group(2))
            if vid in seen or not name or BAD.search(name) or ADULT.search(name):
                continue
            chunk = text[m.start():m.start() + 400]
            rm = re.search(r'pic-text[^>]*>([^<]+)<', chunk)
            pic = m.group(3) or ('/jind/%s.jpg' % vid)
            if pic.startswith('/'): pic = self.HOST + pic
            seen.add(vid)
            it = {'vod_id': vid, 'vod_name': name, 'vod_pic': pic,
                  'vod_remarks': self._clean(rm.group(1)) if rm else ''}
            self._meta[vid] = it; items.append(it)
            if len(items) >= cap: break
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
            if tid not in [t for t, _ in self.CLASSES]: tid = 'dianying'
            items = self._cards(self._http('/jpyc/%s/' % tid))
            if not items:
                self._err = self._err or '列表无数据'; return self._page([], pg)
            pagecount = max(1, (len(items) + 59) // 60)
            return self._page(items[(pg - 1) * 60:pg * 60], pg, pagecount)
        except Exception as e:
            self._err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try:
            text = self._http('/jins/', data={'wd': str(key or '')})
            items = self._cards(text, cap=60)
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
            name = meta.get('vod_name', ''); pic = meta.get('vod_pic', '')
            text = self._http('/jind/%s/' % vid)
            tabs = re.findall(r'switchPlayLine\(\s*\d+\s*\)[^>]*>([^<]+)', text or '')
            panes = re.findall(r'data-sid="(\d+)" data-total="(\d+)"', text or '')
            if text:
                tm = re.search(r'<title>《([^》]+)》', text) or \
                     re.search(r'当前位置.*?《([^》]+)》', text, re.S)
                if tm: name = self._clean(tm.group(1)) or name
                pm = re.search(r'data-original="([^"]+\.jpg)"', text)
                if pm:
                    pic = pm.group(1)
                    if pic.startswith('/'): pic = self.HOST + pic
            lines, urls = [], []
            for idx, (sid, _total) in enumerate(panes[:6]):
                if self._deadline and time.time() > self._deadline - 1: break
                eps = []
                # 第一线路选集已在详情页内, 其余走公开选集接口
                if idx == 0:
                    for mm in re.finditer(r'href="(/play/%s-%s-\d+/)"[^>]*>([^<]+)</a>' % (vid, sid), text or ''):
                        eps.append(self._clean(mm.group(2)).replace('$', ' ')[:40] + '$' + mm.group(1))
                if not eps:
                    raw = self._http('/play-eps/%s-%s/' % (vid, sid))
                    try:
                        for e in json.loads(raw or '[]'):
                            if e.get('u'):
                                eps.append(self._clean(e.get('t') or '播放').replace('$', ' ')[:40]
                                           + '$' + str(e['u']))
                    except Exception:
                        pass
                if eps:
                    lines.append(self._clean(tabs[idx]) if idx < len(tabs) else '线路%d' % (idx + 1))
                    urls.append('#'.join(eps[:300]))
            if not lines:
                lines = ['播放']
                urls = ['加载失败: ' + (self._err or '无可用线路') + '$/jind/%s/' % vid]
            out.append({'vod_id': vid, 'vod_name': name or vid, 'vod_pic': pic,
                        'vod_remarks': meta.get('vod_remarks', ''), 'vod_content': '',
                        'vod_play_from': '$$$'.join(lines),
                        'vod_play_url': '$$$'.join(urls)})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        url = _html.unescape(str(id or '')).strip()
        header = {'User-Agent': UA, 'Referer': self.HOST + '/'}
        if url.startswith('http') and ('.m3u8' in url or '.mp4' in url):
            fmt = 'application/x-mpegURL' if '.m3u8' in url.split('?')[0] else 'video/mp4'
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header, 'format': fmt}
        path = url if url.startswith('/') else '/' + url
        text = self._http(path)
        if text:
            m = re.search(r'videoSrc\s*=\s*"([^"]+)"', text) or \
                re.search(r'(https?:\\/\\/[^"\']+\.(?:m3u8|mp4)[^"\']*)', text)
            if m:
                src = m.group(1).replace('\\/', '/')
                fmt = 'application/x-mpegURL' if '.m3u8' in src.split('?')[0] else 'video/mp4'
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': src,
                        'header': header, 'format': fmt}
            self._err = '播放页无直链'
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.HOST + path,
                'header': header, 'format': 'video/mp4'}
