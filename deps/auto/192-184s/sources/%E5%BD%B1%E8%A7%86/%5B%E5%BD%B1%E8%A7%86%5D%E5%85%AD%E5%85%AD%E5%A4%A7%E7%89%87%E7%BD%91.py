# -*- coding: utf-8 -*-
# FongMi/TVBox Python Spider - 66大片网 (www.66dpw.vip)
# 修复: 补全 class(剧情) / lang(语言) / letter(字母) 筛选
import re, json, base64, time
from urllib.parse import urljoin, quote, unquote
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def fetch(self, url, headers=None, timeout=15, **kwargs):
            import requests
            return requests.get(url, headers=headers, timeout=timeout, verify=False)
        def post(self, url, headers=None, data=None, timeout=15, **kwargs):
            import requests
            return requests.post(url, headers=headers, data=data, timeout=timeout, verify=False)

class Spider(BaseSpider):
    def __init__(self):
        self.host = 'https://www.66dpw.vip'
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': self.host + '/',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
        }
        self.classes = [
            {'type_id': '1',  'type_name': '电影'},
            {'type_id': '3',  'type_name': '剧集'},
            {'type_id': '4',  'type_name': '短剧'},
            {'type_id': '2',  'type_name': '动漫'},
            {'type_id': '5',  'type_name': '综艺'},
            {'type_id': '14', 'type_name': '电影·剧情'},
            {'type_id': '10', 'type_name': '电影·动作'},
            {'type_id': '13', 'type_name': '电影·喜剧'},
            {'type_id': '12', 'type_name': '电影·爱情'},
            {'type_id': '8',  'type_name': '电影·科幻奇幻'},
            {'type_id': '9',  'type_name': '电影·恐怖惊悚'},
            {'type_id': '11', 'type_name': '电影·战争'},
            {'type_id': '15', 'type_name': '纪录片'},
            {'type_id': '22', 'type_name': '剧集·国产'},
            {'type_id': '27', 'type_name': '剧集·欧美'},
            {'type_id': '23', 'type_name': '剧集·日剧'},
            {'type_id': '24', 'type_name': '剧集·韩剧'},
            {'type_id': '25', 'type_name': '剧集·港剧'},
            {'type_id': '26', 'type_name': '剧集·台剧'},
            {'type_id': '16', 'type_name': '动漫·国产'},
            {'type_id': '17', 'type_name': '动漫·日本'},
            {'type_id': '21', 'type_name': '动漫·欧美'},
            {'type_id': '28', 'type_name': '综艺·大陆'},
            {'type_id': '30', 'type_name': '综艺·日韩'},
            {'type_id': '29', 'type_name': '综艺·港台'},
            {'type_id': '31', 'type_name': '综艺·欧美'},
        ]
        # 官方源线路 → qlplayer 解析器
        self.PARSE_HOST = 'https://svip.qlplayer.cyou'
        self.OFFICIAL_FROM = {'qq', 'youku', 'qiyi', 'bilibili', 'mgtv'}

        # ===== 播放速度优化相关 =====
        self._cache = {}
        self._cache_ts = {}
        self._token = ''
        self._token_ts = 0
        self.PLAY_CACHE_TTL = 600     # 播放解析结果缓存 10 分钟
        self.TOKEN_TTL = 300          # qlplayer token 缓存 5 分钟
        self.PLAY_TIMEOUT = 8         # 播放页 / 解析接口请求超时（秒）

    def getName(self): return '66大片网'
    def getDependence(self): return []
    def init(self, extend=''): pass
    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|mkv|ts)(\?|$)', str(url), re.I))
    def manualVideoCheck(self): return True
    def action(self, action): return None
    def destroy(self): pass
    def liveContent(self, url): return {'list': []}
    def localProxy(self, param): return [404, 'text/plain', 'Not Found']

    def log(self, msg):
        try: print('[66大片网] ' + str(msg))
        except Exception: pass

    def getHtml(self, url, referer=None, timeout=15):
        if not str(url).startswith('http'): url = urljoin(self.host, url)
        h = dict(self.headers)
        if referer: h['Referer'] = referer
        try:
            r = self.fetch(url, headers=h, timeout=timeout)
            if hasattr(r, 'content'):
                enc = getattr(r, 'encoding', None) or 'utf-8'
                return r.content.decode(enc, 'ignore')
            return getattr(r, 'text', '') or ''
        except Exception as e:
            self.log('请求失败 %s %s' % (url, e)); return ''

    def clean(self, s):
        s = str(s or '')
        s = re.sub(r'<script[\s\S]*?</script>|<style[\s\S]*?</style>', ' ', s, flags=re.I)
        s = re.sub(r'<[^>]+>', ' ', s)
        s = s.replace('\xa0', ' ').replace('&nbsp;', ' ')
        return re.sub(r'\s+', ' ', s).strip()

    def fix(self, u):
        if not u: return ''
        u = str(u).replace('\\/', '/').strip()
        if u.startswith('//'): u = 'https:' + u
        return urljoin(self.host, u)

    # ---------------- 首页 / 分类 ----------------
    def homeContent(self, filter):
        return {'class': self.classes, 'filters': self.makeFilters() if filter else {}}

    def makeFilters(self):
        """构造 6 组筛选：class(剧情)/area(地区)/lang(语言)/year(年份)/letter(字母)/by(排序)"""
        def _pack(items):
            return [{'n': n, 'v': v} for n, v in items]

        movie_class = [('全部', ''), ('警匪', '警匪'), ('犯罪', '犯罪'), ('动画', '动画'),
                       ('奇幻', '奇幻'), ('武侠', '武侠'), ('冒险', '冒险'), ('枪战', '枪战'),
                       ('恐怖', '恐怖'), ('悬疑', '悬疑'), ('惊悚', '惊悚'), ('经典', '经典'),
                       ('青春', '青春'), ('文艺', '文艺'), ('微电影', '微电影'), ('古装', '古装'),
                       ('历史', '历史'), ('运动', '运动'), ('农村', '农村'), ('儿童', '儿童'),
                       ('网络电影', '网络电影')]
        tv_class = [('全部', ''), ('古装', '古装'), ('战争', '战争'), ('青春偶像', '青春偶像'),
                    ('喜剧', '喜剧'), ('家庭', '家庭'), ('犯罪', '犯罪'), ('动作', '动作'),
                    ('奇幻', '奇幻'), ('剧情', '剧情'), ('历史', '历史'), ('悬疑', '悬疑'),
                    ('言情', '言情'), ('武侠', '武侠'), ('励志', '励志'), ('伦理', '伦理'),
                    ('谍战', '谍战'), ('年代', '年代'), ('都市', '都市')]
        anime_class = [('全部', ''), ('热血', '热血'), ('科幻', '科幻'), ('搞笑', '搞笑'),
                       ('冒险', '冒险'), ('战斗', '战斗'), ('恋爱', '恋爱'), ('竞技', '竞技'),
                       ('校园', '校园'), ('日常', '日常'), ('治愈', '治愈'), ('魔幻', '魔幻'),
                       ('悬疑', '悬疑'), ('推理', '推理'), ('运动', '运动'), ('历史', '历史'),
                       ('战争', '战争'), ('机战', '机战'), ('亲子', '亲子'), ('童话', '童话'),
                       ('后宫', '后宫'), ('真人', '真人')]
        short_class = [('全部', ''), ('重生', '重生'), ('穿越', '穿越'), ('逆袭', '逆袭'),
                       ('甜宠', '甜宠'), ('虐恋', '虐恋'), ('爽剧', '爽剧'), ('喜剧', '喜剧'),
                       ('悬疑', '悬疑'), ('玄幻', '玄幻'), ('现代', '现代'), ('古装', '古装')]
        zongyi_class = [('全部', ''), ('真人秀', '真人秀'), ('脱口秀', '脱口秀'),
                        ('选秀', '选秀'), ('访谈', '访谈'), ('情感', '情感'),
                        ('搞笑', '搞笑'), ('亲子', '亲子'), ('音乐', '音乐'),
                        ('舞蹈', '舞蹈'), ('美食', '美食'), ('旅游', '旅游'),
                        ('时尚', '时尚'), ('竞技', '竞技')]

        areas = [('全部', '')] + [(n, n) for n in
                 ['大陆', '香港', '台湾', '美国', '法国', '英国', '日本', '韩国',
                  '德国', '泰国', '印度', '意大利', '西班牙', '加拿大', '其他']]
        langs = [('全部', '')] + [(n, n) for n in
                 ['国语', '英语', '粤语', '闽南语', '韩语', '日语', '法语', '德语', '其它']]
        years = [('全部', '')] + [(str(y), str(y)) for y in range(2026, 2007, -1)]
        letters = [('全部', '')] + [(chr(c), chr(c)) for c in range(ord('A'), ord('Z') + 1)] + [('0-9', '0-9')]
        bys = [('时间', 'time'), ('人气', 'hits'), ('评分', 'score')]

        class_map = {
            '1': movie_class, '8': movie_class, '9': movie_class, '10': movie_class,
            '11': movie_class, '12': movie_class, '13': movie_class,
            '14': movie_class, '15': movie_class,
            '3': tv_class, '22': tv_class, '23': tv_class, '24': tv_class,
            '25': tv_class, '26': tv_class, '27': tv_class,
            '2': anime_class, '16': anime_class, '17': anime_class, '21': anime_class,
            '4': short_class,
            '5': zongyi_class, '28': zongyi_class, '29': zongyi_class,
            '30': zongyi_class, '31': zongyi_class,
        }

        filters = {}
        for c in self.classes:
            tid = c['type_id']
            fs = []
            if tid in class_map:
                fs.append({'key': 'class', 'name': '剧情', 'value': _pack(class_map[tid])})
            fs.append({'key': 'area',   'name': '地区', 'value': _pack(areas)})
            fs.append({'key': 'lang',   'name': '语言', 'value': _pack(langs)})
            fs.append({'key': 'year',   'name': '年份', 'value': _pack(years)})
            fs.append({'key': 'letter', 'name': '字母', 'value': _pack(letters)})
            fs.append({'key': 'by',     'name': '排序', 'value': _pack(bys)})
            filters[tid] = fs
        return filters

    def extractMainList(self, txt):
        start = (txt or '').find('<div class="module-main')
        if start < 0: return txt or ''
        depth = 0; i = start
        in_tag = in_q = False; q = ''
        while i < len(txt):
            c = txt[i]
            if in_q:
                if c == q: in_q = False
            elif in_tag:
                if c in '"\'': in_q = True; q = c
                elif c == '>': in_tag = False
            else:
                if c == '<':
                    in_tag = True
                    if txt[i:i+6] == '</div>':
                        depth -= 1
                        if depth == 0:
                            return txt[start:i+6]
                        i += 5
                    elif txt[i:i+4] == '<div':
                        depth += 1; i += 3
            i += 1
        return txt or ''

    def parseList(self, txt):
        txt = self.extractMainList(txt)
        vods, seen = [], set()
        for m in re.finditer(
                r'<a[^>]*href="(/voddetail/(\d+)\.html)"[^>]*title="([^"]*)"'
                r'[^>]*class="[^"]*module-poster-item[^"]*"[^>]*>([\s\S]*?)</a>', txt or '', re.I):
            vid = m.group(2)
            if vid in seen: continue
            seen.add(vid)
            block = m.group(4)
            pm = re.search(r'data-original="([^"]*)"', block)
            rm = re.search(r'class="[^"]*module-item-note[^"]*"[^>]*>([\s\S]*?)<', block)
            vods.append({
                'vod_id': vid,
                'vod_name': self.clean(m.group(3)),
                'vod_pic': self.fix(pm.group(1)) if pm else '',
                'vod_remarks': self.clean(rm.group(1)) if rm else '',
            })
        if not vods:
            for m in re.finditer(r'href="/voddetail/(\d+)\.html"[^>]*title="([^"]*)"', txt or ''):
                vid = m.group(1)
                if vid in seen: continue
                seen.add(vid)
                vods.append({'vod_id': vid, 'vod_name': self.clean(m.group(2)),
                             'vod_pic': '', 'vod_remarks': ''})
        return vods

    # ---------------- 首页 / 分类（ajax/data 接口，支持全部 6 组筛选） ----------------
    def ajaxList(self, tid, pg, limit=30, ext=None):
        ext = ext or {}
        qs = 'mid=1&tid=%s&page=%s&limit=%d' % (tid, str(pg or 1), limit)
        for k in ('class', 'area', 'lang', 'year', 'letter', 'by'):
            if ext.get(k):
                qs += '&%s=%s' % (k, quote(str(ext[k]), safe=''))
        txt = self.getHtml(self.host + '/index.php/ajax/data?' + qs)
        try:
            d = json.loads(txt)
        except Exception:
            return [], 1
        if d.get('code') != 1:
            return [], 1
        lst = []
        for v in (d.get('list') or []):
            lst.append({
                'vod_id': str(v.get('vod_id', '')),
                'vod_name': v.get('vod_name', ''),
                'vod_pic': (v.get('vod_pic') or '').replace('\\/', '/'),
                'vod_remarks': v.get('vod_remarks', ''),
            })
        return lst, int(d.get('pagecount', 1) or 1)

    def homeVideoContent(self):
        lst, _ = self.ajaxList('0', 1, 30)
        if not lst:
            lst = self.parseList(self.getHtml(self.host + '/vodtype/1.html'))[:30]
        return {'list': lst}

    def _buildShowUrl(self, tid, pg, ext):
        area   = quote(str(ext.get('area', '') or ''), safe='')
        by     = ext.get('by', '') or ''
        klass  = quote(str(ext.get('class', '') or ''), safe='')
        lang   = quote(str(ext.get('lang', '') or ''), safe='')
        letter = ext.get('letter', '') or ''
        year   = ext.get('year', '') or ''
        page   = str(pg or '1')

        if page == '1' and not year:
            return '%s/vodshow/%s-%s-%s-%s-%s-%s----.html' % (
                self.host, tid, area, by, klass, lang, letter)
        base = '%s/vodshow/%s-%s-%s-%s-%s-%s-------%s.html' % (
            self.host, tid, area, by, klass, lang, letter, year)
        return base

    def categoryContent(self, tid, pg, filter, extend):
        pg = str(pg or '1')
        ext = extend or {}
        lst, pagecount = self.ajaxList(tid, pg, 30, ext)
        if lst:
            return {'list': lst, 'page': int(pg), 'pagecount': pagecount,
                    'limit': len(lst), 'total': pagecount * 30}
        url = self._buildShowUrl(tid, pg, ext)
        vods = self.parseList(self.getHtml(url))
        if vods:
            return {'list': vods, 'page': int(pg),
                    'pagecount': 999999, 'limit': len(vods), 'total': 999999}
        if not ext:
            url2 = self.host + '/vodtype/%s.html' % tid
            if pg != '1':
                url2 = self.host + '/vodtype/%s-%s.html' % (tid, pg)
            vods2 = self.parseList(self.getHtml(url2))
            if vods2:
                return {'list': vods2, 'page': int(pg),
                        'pagecount': 999999, 'limit': len(vods2), 'total': 999999}
        return {'list': [], 'page': int(pg), 'pagecount': int(pg), 'limit': 0, 'total': 0}

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick, pg='1'):
        txt = self.getHtml(self.host + '/index.php/ajax/suggest?mid=1&wd=%s&limit=30' % quote(str(key)))
        try:
            d = json.loads(txt)
        except Exception:
            return {'list': []}
        vods = []
        for v in (d.get('list') or []):
            vods.append({
                'vod_id': str(v.get('id', '')),
                'vod_name': v.get('name', ''),
                'vod_pic': (v.get('pic') or '').replace('\\/', '/'),
                'vod_remarks': '',
            })
        return {'list': vods, 'page': int(pg or 1), 'pagecount': 1,
                'limit': len(vods), 'total': len(vods)}

    # ---------------- 详情 ----------------
    def detailContent(self, ids):
        url = str(ids[0])
        if re.fullmatch(r'\d+', url):
            url = self.host + '/voddetail/%s.html' % url
        txt = self.getHtml(url, self.host + '/')
        mt = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', txt, re.I)
        title = self.clean(mt.group(1)) if mt else ''
        pm = re.search(r'<meta[^>]*property="og:image"[^>]*content="([^"]*)"', txt, re.I)
        pic = self.fix(pm.group(1)) if pm else ''
        cm = re.search(r'<meta[^>]*property="og:description"[^>]*content="([^"]*)"', txt, re.I)
        content = self.clean(cm.group(1)) if cm else ''
        names = re.findall(r'class="[^"]*module-tab-item[^"]*"[^>]*data-dropdown-value="([^"]*)"', txt)
        groups = re.findall(r'<div class="module-play-list">([\s\S]*?)</div>\s*</div>\s*</div>', txt, re.I)
        if not groups:
            groups = re.findall(r'<div class="module-play-list-content[^"]*"[^>]*>([\s\S]*?)</div>\s*</div>\s*</div>', txt, re.I)
        play_from, play_url = [], []
        for i, g in enumerate(groups):
            eps = []
            for h, n in re.findall(r'<a[^>]*href="(/vodplay/\d+-\d+-\d+\.html)"[^>]*>([\s\S]*?)</a>', g, re.I):
                item = (self.clean(n) or ('第%d集' % (len(eps) + 1))) + '$' + self.fix(h)
                if item not in eps: eps.append(item)
            if eps:
                line = names[i] if i < len(names) and names[i] else ('线路%d' % (i + 1))
                if re.search(r'网盘|云盘|下载|夸克|百度|迅雷', line, re.I):
                    continue
                play_from.append(line); play_url.append('#'.join(eps))
        if not play_url:
            eps = []
            for h, n in re.findall(r'<a[^>]*href="(/vodplay/\d+-\d+-\d+\.html)"[^>]*>([\s\S]*?)</a>', txt, re.I):
                item = (self.clean(n) or '播放') + '$' + self.fix(h)
                if item not in eps: eps.append(item)
            if eps: play_from, play_url = ['默认'], ['#'.join(eps)]
        vod = {
            'vod_id': url, 'vod_name': title, 'vod_pic': pic,
            'type_name': '', 'vod_year': '', 'vod_area': '', 'vod_remarks': '',
            'vod_actor': '', 'vod_director': '', 'vod_content': content,
            'vod_play_from': '$$$'.join(play_from), 'vod_play_url': '$$$'.join(play_url),
        }
        return {'list': [vod]}

    # ---------------- 播放（重点优化） ----------------
    def decodePlayerUrl(self, raw):
        if not raw: return ''
        try:
            s = base64.b64decode(unquote(str(raw))).decode('utf-8', 'ignore')
            return unquote(s)
        except Exception:
            return str(raw).replace('\\/', '/')

    def _getToken(self, page_url, force=False):
        """获取 qlplayer apiToken，带 300 秒缓存"""
        now = time.time()
        if not force and self._token and now - self._token_ts < self.TOKEN_TTL:
            return self._token
        try:
            body = self.getHtml(
                self.PARSE_HOST + '/?url=' + quote(page_url, safe=''),
                self.host + '/', timeout=6
            )
            m = re.search(r'apiToken:\s*"([^"]+)"', body) or \
                re.search(r'apiToken["\']?\s*[:=]\s*["\']([^"\']+)', body)
            if m:
                self._token = m.group(1)
                self._token_ts = now
                return self._token
        except Exception as e:
            self.log('获取 token 失败 %s' % e)
        return ''

    def _callResolveApi(self, token):
        try:
            r = self.fetch(
                self.PARSE_HOST + '/api/resolve.php?token=' + quote(token, safe=''),
                headers={'User-Agent': self.headers['User-Agent'],
                         'Referer': self.PARSE_HOST + '/'},
                timeout=self.PLAY_TIMEOUT
            )
            txt = r.content.decode(getattr(r, 'encoding', None) or 'utf-8', 'ignore') \
                if hasattr(r, 'content') else (getattr(r, 'text', '') or '')
            d = json.loads(txt)
            if d.get('code') == 200 and d.get('url'):
                return (d.get('url') or '').replace('\\/', '/')
        except Exception as e:
            self.log('解析接口失败 %s' % e)
        return ''

    def resolveOfficial(self, page_url):
        """官方源解析：token 复用 + 结果缓存 + 失效自动重试一次"""
        now = time.time()
        cache_key = 'official_' + page_url
        cached = self._cache.get(cache_key)
        if cached and now - self._cache_ts.get(cache_key, 0) < self.PLAY_CACHE_TTL:
            return cached

        token = self._getToken(page_url)
        if token:
            u = self._callResolveApi(token)
            if u:
                self._cache[cache_key] = u
                self._cache_ts[cache_key] = now
                return u

        # 缓存 token 可能失效，强制刷新一次
        token = self._getToken(page_url, force=True)
        if token:
            u = self._callResolveApi(token)
            if u:
                self._cache[cache_key] = u
                self._cache_ts[cache_key] = now
                return u
        return ''

    def makePlayHeader(self, url):
        h = {'User-Agent': self.headers['User-Agent']}
        if 'jisuzyv' in url or 'qlplayer' in url or 'cache.0567890' in url:
            h['Referer'] = self.host + '/'
        return h

    def playerContent(self, flag, id, vipFlags):
        id = str(id or '').strip()
        if not id:
            return {'parse': 0, 'url': ''}

        # 直链快路径：最快返回
        if self.isVideoFormat(id):
            return {'parse': 0, 'url': id, 'header': self.makePlayHeader(id)}

        # 命中缓存直接返回（切集/回看秒开）
        cache_key = 'play_' + id
        now = time.time()
        cached = self._cache.get(cache_key)
        if cached and now - self._cache_ts.get(cache_key, 0) < self.PLAY_CACHE_TTL:
            return cached

        # 播放页请求使用短超时，快速失败
        txt = self.getHtml(id, self.host + '/', timeout=self.PLAY_TIMEOUT)

        m = re.search(r'player_aaaa\s*=\s*(\{[\s\S]*?\})\s*</script>', txt, re.I)
        if m:
            try:
                data = json.loads(m.group(1).replace('\\/', '/'))
            except Exception:
                data = None

            if data:
                frm = str(data.get('from', ''))
                real_url = self.decodePlayerUrl(data.get('url', ''))

                # 1) 解码后是直链，直接返回
                if self.isVideoFormat(real_url):
                    result = {'parse': 0, 'url': real_url,
                              'header': self.makePlayHeader(real_url)}
                    self._cache[cache_key] = result
                    self._cache_ts[cache_key] = now
                    return result

                # 2) 官方源：走 qlplayer 解析（带缓存）
                if frm in self.OFFICIAL_FROM and real_url:
                    u = self.resolveOfficial(real_url)
                    if self.isVideoFormat(u):
                        result = {'parse': 0, 'url': u,
                                  'header': self.makePlayHeader(u)}
                        self._cache[cache_key] = result
                        self._cache_ts[cache_key] = now
                        return result

        # 3) 兜底：页面内直接抓 m3u8/mp4
        mm = re.search(r'(https?:\\?/\\?/[^"\']+?\.(?:m3u8|mp4)[^"\']*)', txt, re.I)
        if mm:
            u = self.fix(mm.group(1))
            result = {'parse': 0, 'url': u, 'header': self.makePlayHeader(u)}
            self._cache[cache_key] = result
            self._cache_ts[cache_key] = now
            return result

        # 解析失败不缓存，交给播放器兜底，下次可重试
        return {'parse': 1, 'url': id, 'header': self.headers}


spider = Spider()