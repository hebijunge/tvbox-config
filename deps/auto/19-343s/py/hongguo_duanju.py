# -*- coding: utf-8 -*-
# 红果短剧·听书 jar(csp_ZakaHongguoAmns) 改 py：官网 hongguoduanju.com SSR 公开页
# ext.host 给出官网域名；首页/分类页 SSR 含 detail?series_id 锚点+封面，
# 详情页 SSR 含前3集 player 链接，播放页 SSR 含公开 mp4 直链(360p)。
# 限制：官网 SSR 只公开前3集，其余集数导流 App，本源如实只给公开集数；
# 不复刻签名、不登录。听书部分官网无公开接口，未改。
import sys, re, json, html as _html
import urllib.request, urllib.parse
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _Base
    except Exception:
        _Base = object
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36')  # 桌面UA的SSR列表更全
HOST = 'https://hongguoduanju.com'
CLASSES = [('home', '首页推荐'), ('real-drama', '真人剧'),
           ('comic-drama', '漫剧'), ('ai-drama', 'AI剧')]  # comic 分类SSR为空，未收

class Spider(_Base):
    def getName(self): return '红果短剧官网'
    def init(self, extend=''): pass
    def _get(self, url):
        req = urllib.request.Request(url, headers={'User-Agent': UA,
            'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': HOST + '/'})
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read().decode('utf-8', 'ignore')
    def _parse_list(self, page):
        out, seen = [], set()
        # 首选 JSON-LD ItemList（name/image/url 齐全，分类页尤其完整）
        for m in re.finditer(r'"name":"([^"]+)","image":"([^"]+)","url":"[^"]*series_id=(\d+)"', page):
            if m.group(3) in seen: continue
            seen.add(m.group(3))
            out.append({'vod_id': m.group(3), 'vod_name': _html.unescape(m.group(1)),
                        'vod_pic': _html.unescape(m.group(2)), 'vod_remarks': ''})
        if len(out) >= 5: return out
        for m in re.finditer(r'href="/detail\?series_id=(\d+)"', page):
            sid = m.group(1)
            if sid in seen: continue
            seen.add(sid)
            before = page[max(0, m.start() - 400):m.start()]
            body = page[m.end():m.end() + 2500]
            title = ''
            ams = re.findall(r'aria-label="(?:查看)?([^"]+?)(?:短剧)?"', before)
            if ams: title = _html.unescape(ams[-1])
            pic = ''
            im = re.search(r'<img[^>]+src="(https://[^"]+)"[^>]+alt="([^"]*)"', body)
            if im:
                pic = _html.unescape(im.group(1))
                if not title:
                    title = _html.unescape(re.sub(r'(短剧)?海报$', '', im.group(2)))
            if not title: continue
            eps = re.search(r'全(\d+)集', body)
            out.append({'vod_id': sid, 'vod_name': title, 'vod_pic': pic,
                        'vod_remarks': ('全%s集' % eps.group(1)) if eps else ''})
        return out
    def homeContent(self, filter=False):
        lst = []
        try: lst = self._parse_list(self._get(HOST + '/'))[:30]
        except Exception as e:
            lst = [{'vod_id': 'fail', 'vod_name': '加载失败: %s' % e, 'vod_pic': '', 'vod_remarks': '下拉刷新重试'}]
        return {'class': [{'type_id': t, 'type_name': n} for t, n in CLASSES], 'list': lst}
    def homeVideoContent(self):
        return {'list': self.homeContent()['list']}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        url = HOST + '/' if tid == 'home' else HOST + '/category/' + tid
        try: lst = self._parse_list(self._get(url))
        except Exception as e:
            lst = [{'vod_id': 'fail', 'vod_name': '加载失败: %s' % e, 'vod_pic': '', 'vod_remarks': '下拉刷新重试'}]
        return {'list': lst, 'page': 1, 'pagecount': 1, 'limit': len(lst), 'total': len(lst)}
    def detailContent(self, ids):
        sid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        page = self._get(HOST + '/detail?series_id=' + sid)
        title = ''
        tm = re.search(r'og:title" content="([^"_]+)', page) or re.search(r'<title>([^<_]+)', page)
        if tm: title = _html.unescape(tm.group(1)).strip()
        pic = ''
        im = re.search(r'src="(https://[^"]*novel-pic[^"]+)"', page)
        if im: pic = _html.unescape(im.group(1))
        desc = ''
        dm = re.search(r'简介：(.*?)</', page, re.S)
        if dm: desc = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', _html.unescape(dm.group(1)))).strip()
        # SSR 公开集：/player/<sid> 为第1集，/player/<sid>/<vid> 为后续公开集
        vids = []
        for v in re.findall(r'href="/player/' + sid + r'/([A-Za-z0-9_-]+)"', page):
            if v not in vids: vids.append(v)
        eps = ['第1集$' + sid] + ['第%d集$%s/%s' % (i + 2, sid, v) for i, v in enumerate(vids)]
        return {'list': [{'vod_id': sid, 'vod_name': title, 'vod_pic': pic,
                          'vod_content': desc, 'vod_remarks': '官网公开%d集' % len(eps),
                          'vod_play_from': '红果官网', 'vod_play_url': '#'.join(eps)}]}
    def searchContent(self, key, quick=False, pg=1):
        # 官网无公开搜索页，返回空（不伪造）
        return {'list': [], 'page': 1, 'pagecount': 1, 'limit': 0, 'total': 0}
    def playerContent(self, flag, id, vipFlags=None):
        page = self._get(HOST + '/player/' + str(id))
        m = re.search(r'(https://[^"\']+\.mp4[^"\']*)', page)
        if m:
            return {'parse': 0, 'url': _html.unescape(m.group(1)),
                    'header': {'User-Agent': UA, 'Referer': HOST + '/'}}
        return {'parse': 1, 'url': HOST + '/player/' + str(id)}
    def isVideoFormat(self, url): return bool(re.search(r'\.(mp4|m3u8)(\?|$)', url or ''))
    def manualVideoCheck(self): return False
    def localProxy(self, param): return [404, 'text/plain', b'', {}]
