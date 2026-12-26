# -*- coding: utf-8 -*-
# 电视直播 jar(csp_ZakaLiveTvAmns) 改 py：用 ZakaTV 配置 lives 段公开 m3u 订阅
# (虎牙/斗鱼/B站/YY 一起看，sub.ottiptv.cc 公开列表)。Kimentanm m3u 我方被 CF 拦、
# 综合直播为 http 明文 IP，未收。只 GET 公开订阅，不登录。
import sys, re, json, html as _html
import urllib.request, urllib.parse, base64
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _Base
    except Exception:
        _Base = object
UA = ('Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
SOURCES = [('huyayqk', '虎牙一起看'), ('douyuyqk', '斗鱼一起看'),
           ('bililive', 'B站直播'), ('yylunbo', 'YY轮播')]

class Spider(_Base):
    def getName(self): return '电视直播m3u'
    def init(self, extend=''): self._cache = {}
    def _fetch(self, tid):
        if tid in self._cache: return self._cache[tid]
        url = 'https://sub.ottiptv.cc/%s.m3u' % tid
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=12) as r:
            text = r.read().decode('utf-8', 'ignore')
        items, name, pic, group = [], '', '', ''
        for line in text.splitlines():
            line = line.strip()
            if line.startswith('#EXTINF'):
                name = line.rsplit(',', 1)[-1].strip()
                lm = re.search(r'tvg-logo="([^"]*)"', line)
                pic = lm.group(1) if lm else ''
                gm = re.search(r'group-title="([^"]*)"', line)
                group = gm.group(1) if gm else ''
            elif line.startswith('http') and name:
                vid = base64.urlsafe_b64encode(json.dumps(
                    {'n': name, 'u': line, 'p': pic}, ensure_ascii=False).encode()).decode()
                items.append({'vod_id': vid, 'vod_name': name, 'vod_pic': pic,
                              'vod_remarks': group})
                name = ''
        self._cache[tid] = items
        return items
    def homeContent(self, filter=False):
        lst = []
        try: lst = self._fetch('huyayqk')[:30]
        except Exception as e:
            lst = [{'vod_id': 'fail', 'vod_name': '加载失败: %s' % e, 'vod_pic': '', 'vod_remarks': '下拉刷新重试'}]
        return {'class': [{'type_id': t, 'type_name': n} for t, n in SOURCES], 'list': lst}
    def homeVideoContent(self):
        return {'list': self.homeContent()['list']}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        try: lst = self._fetch(tid)
        except Exception as e:
            lst = [{'vod_id': 'fail', 'vod_name': '加载失败: %s' % e, 'vod_pic': '', 'vod_remarks': '下拉刷新重试'}]
        return {'list': lst, 'page': 1, 'pagecount': 1, 'limit': len(lst), 'total': len(lst)}
    def detailContent(self, ids):
        vid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        d = json.loads(base64.urlsafe_b64decode(vid.encode()).decode())
        return {'list': [{'vod_id': vid, 'vod_name': d['n'], 'vod_pic': d.get('p', ''),
                          'vod_play_from': '直播', 'vod_play_url': '直播$' + d['u']}]}
    def searchContent(self, key, quick=False, pg=1):
        out = []
        for tid, _ in SOURCES:
            try: out += [x for x in self._fetch(tid) if key in x['vod_name']]
            except Exception: pass
        return {'list': out[:60], 'page': 1, 'pagecount': 1, 'limit': len(out[:60]), 'total': len(out)}
    def playerContent(self, flag, id, vipFlags=None):
        return {'parse': 0, 'url': str(id), 'header': {'User-Agent': UA}}
    def isVideoFormat(self, url): return bool(re.search(r'\.(mp4|m3u8)(\?|$)', url or ''))
    def manualVideoCheck(self): return False
    def localProxy(self, param): return [404, 'text/plain', b'', {}]
