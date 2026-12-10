# coding=utf-8
import sys, re, json, ssl, gzip
import urllib.request as ur
from urllib.parse import unquote, quote, urljoin

sys.path.append('..')

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def __init__(self, extend=''):
            pass

        def fetch(self, url, headers=None, timeout=10):
            return ''

CTX = ssl._create_unverified_context()


class Spider(BaseSpider):
    name = '1234影视'
    host = 'https://www.1234sp.cc'
    ua = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
    proxy = 'https://ttss.langfeng888.com'

    CATEGORIES = {
        'A2xeflx0UY1tu': '连续剧',
        'A2mOC0y4HbZ3l': '电影',
        'A2ttqWI1YGgTu': '动漫',
        'A2b7iFz0ozYru': '综艺',
    }

    def __init__(self, extend=''):
        try:
            super(Spider, self).__init__(extend)
        except Exception:
            pass
        self.extend = extend

    def init(self, extend=''):
        if extend:
            self.extend = extend
        return True

    def getName(self):
        return self.name

    # ------------------------------------------------------------------ 网络
    def _get(self, url, referer='', retry=2):
        for _ in range(retry):
            try:
                h = {
                    'User-Agent': self.ua,
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9',
                }
                if referer:
                    h['Referer'] = referer
                r = ur.urlopen(ur.Request(url, headers=h), timeout=15, context=CTX)
                b = r.read()
                if str(r.headers.get('Content-Encoding', '')).lower() == 'gzip':
                    try:
                        b = gzip.decompress(b)
                    except Exception:
                        pass
                return b.decode('utf-8', 'ignore')
            except Exception:
                continue
        return ''

    def _jget(self, url, referer=''):
        try:
            h = {'User-Agent': self.ua, 'Accept': 'application/json'}
            if referer:
                h['Referer'] = referer
            r = ur.urlopen(ur.Request(url, headers=h), timeout=15, context=CTX)
            return json.loads(r.read().decode('utf-8', 'ignore'))
        except Exception:
            return {}

    # ------------------------------------------------------------------ 工具
    def _fix(self, u):
        return (u or '').replace('&amp;', '&').strip()

    def _abs(self, u, base=None):
        u = self._fix(u)
        if not u:
            return ''
        if u.startswith('//'):
            return 'https:' + u
        if u.startswith('/'):
            return self.host + u
        if not u.startswith('http'):
            return urljoin(base or (self.host + '/'), u)
        return u

    def _clean(self, s):
        if not s:
            return ''
        s = re.sub(r'<br\s*/?>', '\n', s, flags=re.I)
        s = re.sub(r'</p\s*>', '\n', s, flags=re.I)
        s = re.sub(r'<[^>]+>', '', s)
        s = (s.replace('&nbsp;', ' ')
              .replace('&amp;', '&')
              .replace('&lt;', '<')
              .replace('&gt;', '>')
              .replace('&quot;', '"')
              .replace('&#39;', "'")
              .replace('&ldquo;', '“')
              .replace('&rdquo;', '”'))
        s = re.sub(r'[ \t\r\f\v]+', ' ', s)
        s = re.sub(r'\n{2,}', '\n', s)
        return s.strip()

    # ------------------------------------------------------------- 列表解析
    def _parse_list(self, html):
        out = []
        seen = set()
        if not html:
            return out
        for m in re.finditer(r'<a[^>]+href=["\'](/v/([^"\'/]+?))\.html["\'][^>]*>',
                             html, re.I):
            vid = m.group(2)
            href = '/v/%s.html' % vid
            if not vid or href in seen:
                continue
            start = m.start()
            end = html.find('</a>', m.end())
            seg = html[start:end + 4] if end > 0 else html[start:m.end() + 800]

            img = re.search(
                r'<img[^>]*?(?:data-original|data-src|src)=["\']([^"\']+)["\']',
                seg, re.I)
            if not img:
                continue
            pic = self._abs(img.group(1))
            if not pic:
                continue

            name = ''
            nm = re.search(r'<img[^>]*alt=["\']([^"\']*)["\']', seg, re.I)
            if nm:
                name = nm.group(1)
            if not name:
                nm = re.search(r'title=["\']([^"\']*)["\']', m.group(0), re.I)
                if nm:
                    name = nm.group(1)
            if not name and end > 0:
                nm = re.search(r'>([^<>]{1,80})</a>\s*$', seg)
                if nm:
                    name = nm.group(1)

            rm = re.search(
                r'(更新至[^<>"\']*|全集|HD中字|TC中字|第\d+集|完结|全\d+集)',
                seg)
            seen.add(href)
            out.append({
                'vod_id': vid,
                'vod_name': self._clean(name),
                'vod_pic': pic,
                'vod_remarks': rm.group(1) if rm else '',
            })
        return out

    # ------------------------------------------------------------- 首页内容
    def homeContent(self, filter=False):
        return {
            'class': [{'type_id': k, 'type_name': v}
                      for k, v in self.CATEGORIES.items()],
            'filters': {},
        }

    def homeVideoContent(self):
        return {'list': self._parse_list(self._get(self.host + '/'))[:72]}

    def categoryContent(self, tid, pg='1', filter=False, extend=None):
        try:
            page = max(1, int(str(pg)))
        except Exception:
            page = 1
        tid = str(tid or '').strip()
        if tid not in self.CATEGORIES:
            for k, v in self.CATEGORIES.items():
                if v == tid:
                    tid = k
                    break
        if tid not in self.CATEGORIES:
            return {'list': [], 'page': page, 'pagecount': page,
                    'limit': 36, 'total': 0}

        html = self._get('%s/list/%s/%s.html' % (self.host, tid, page),
                         referer=self.host + '/')
        items = self._parse_list(html)
        nxt = bool(re.search(
            r'href=["\'][^"\']*/%s/%d\.html["\']' % (re.escape(tid), page + 1),
            html or ''))
        total = 0
        tm = re.search(r'共\s*(\d+)\s*[部条]', html or '')
        if tm:
            total = int(tm.group(1))
        return {
            'list': items,
            'page': page,
            'pagecount': page + 1 if (nxt or len(items) >= 20) else page,
            'limit': 36,
            'total': total,
        }

    # ------------------------------------------------------------- 详情内容
    def _parse_intro(self, html):
        """按优先级抽取剧情简介"""
        # 1) 常见容器 class
        patterns = [
            r'<div[^>]*class=["\'][^"\']*(?:detail-content|vod-content|vod-detail|'
            r'content-desc|introduction|desc)[^"\']*["\'][^>]*>(.*?)</div>',
            r'<span[^>]*class=["\'][^"\']*(?:detail-content|introduction|desc)'
            r'[^"\']*["\'][^>]*>(.*?)</span>',
            r'<p[^>]*class=["\'][^"\']*(?:detail-content|introduction|desc)'
            r'[^"\']*["\'][^>]*>(.*?)</p>',
            r'<div[^>]*id=["\'](?:desc|content|intro|introduction)["\'][^>]*>(.*?)</div>',
        ]
        for pat in patterns:
            m = re.search(pat, html, re.I | re.S)
            if m:
                c = self._clean(m.group(1))
                if c:
                    return c

        # 2) “简介 / 剧情介绍”关键字后面的一段
        for pat in [
            r'(?:剧情简介|内容简介|简介|剧情介绍|剧情)[：:]?\s*(?:</?[^>]+>\s*)*([^<]{5,})',
            r'(?:剧情简介|内容简介|简介|剧情介绍|剧情)[：:]?\s*<[^>]+>\s*([^<]{5,})',
        ]:
            m = re.search(pat, html, re.S)
            if m:
                c = self._clean(m.group(1))
                if c:
                    return c

        # 3) meta description 兜底
        m = re.search(
            r'<meta[^>]*name=["\']description["\'][^>]*content=["\']([^"\']+)["\']',
            html, re.I)
        if m:
            return self._clean(m.group(1))
        m = re.search(
            r'<meta[^>]*content=["\']([^"\']+)["\'][^>]*name=["\']description["\']',
            html, re.I)
        if m:
            return self._clean(m.group(1))
        return ''

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, list) else ids).strip()
        vod = {
            'vod_id': vid, 'vod_name': '', 'vod_pic': '', 'vod_remarks': '',
            'vod_year': '', 'vod_area': '', 'vod_director': '', 'vod_actor': '',
            'vod_content': '', 'vod_play_from': '', 'vod_play_url': '',
        }
        if not vid:
            return {'list': [vod]}

        page_url = '%s/v/%s.html' % (self.host, vid)
        html = self._get(page_url, referer=self.host + '/')
        if not html:
            return {'list': [vod]}

        # 片名
        hm = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.I | re.S)
        if hm:
            vod['vod_name'] = self._clean(hm.group(1))
        if not vod['vod_name']:
            tm = re.search(r'<title>([^<>]+?)\s*(?:在线观看|全集|-\s*|\|)', html, re.I)
            if tm:
                vod['vod_name'] = self._clean(tm.group(1))

        # 海报
        pm = re.search(
            r'<div[^>]*class=["\'][^"\']*(?:detail-pic|vod-pic|poster|pic)'
            r'[^"\']*["\'][^>]*>(.*?)</div>', html, re.I | re.S)
        if pm:
            im = re.search(
                r'<img[^>]*?(?:data-original|data-src|src)=["\']([^"\']+)["\']',
                pm.group(1), re.I)
            if im:
                vod['vod_pic'] = self._abs(im.group(1))
        if not vod['vod_pic']:
            im = re.search(
                r'<img[^>]*?(?:data-original|data-src|src)=["\']([^"\']+)["\']',
                html, re.I)
            if im:
                vod['vod_pic'] = self._abs(im.group(1))

        # 导演 / 主演
        m = re.search(r'<dt>\s*导演\s*</dt>\s*<dd>(.*?)</dd>', html, re.S)
        if m:
            vod['vod_director'] = self._clean(m.group(1))
        m = re.search(r'<dt>\s*主演\s*</dt>\s*<dd>(.*?)</dd>', html, re.S)
        if m:
            vod['vod_actor'] = self._clean(m.group(1))

        # 地区 / 年份
        m = re.search(r'<dt>\s*地区\s*/\s*年份\s*</dt>\s*<dd>(.*?)</dd>', html, re.S)
        if m:
            parts = [x.strip() for x in self._clean(m.group(1)).split('/')]
            if len(parts) >= 1:
                vod['vod_area'] = parts[0]
            if len(parts) >= 2:
                vod['vod_year'] = parts[1]

        # 状态
        m = re.search(r'<dt>\s*状态\s*</dt>\s*<dd>(.*?)</dd>', html, re.S)
        if m:
            vod['vod_remarks'] = self._clean(m.group(1))
        if not vod['vod_remarks']:
            m = re.search(r'(更新至[^<>"\']*|全集|完结|HD中字)', html)
            if m:
                vod['vod_remarks'] = m.group(1)

        # 简介（重点补全）
        vod['vod_content'] = self._parse_intro(html)

        # 播放列表
        line_map = {}
        seen = set()
        for href, name in re.findall(
                r'href=["\'](/p/[^"\']*)["\'][^<>]*>([^<>]+)</a>', html):
            m = re.match(r'/p/%s/(\d+)/(\d+)\.html' % re.escape(vid), href)
            if not m or href in seen:
                continue
            seen.add(href)
            ln = m.group(1)
            ep = m.group(2)
            epn = self._clean(name)
            if not epn or epn in ('立即播放', '播放', '点击播放'):
                epn = '第%02d集' % int(ep)
            line_map.setdefault(ln, []).append((int(ep), epn, href))

        froms, urls = [], []
        for ln in sorted(line_map.keys(), key=lambda x: int(x)):
            eps = sorted(line_map[ln], key=lambda x: x[0])
            froms.append('线路%s' % ln)
            urls.append('#'.join('%s$%s' % (e[1], e[2]) for e in eps))
        if froms:
            vod['vod_play_from'] = '$$$'.join(froms)
            vod['vod_play_url'] = '$$$'.join(urls)

        return {'list': [vod]}

    # ------------------------------------------------------------- 搜索
    def searchContent(self, key, quick=False, pg='1'):
        try:
            page = max(1, int(str(pg)))
        except Exception:
            page = 1
        k = str(key or '').strip()
        if not k:
            return {'list': [], 'page': page}
        q = quote(k)
        items = self._parse_list(
            self._get('%s/?s=%s&page=%d' % (self.host, q, page),
                      referer=self.host + '/'))
        if not items:
            items = self._parse_list(
                self._get('%s/search/%s/%s.html' % (self.host, q, page),
                          referer=self.host + '/'))
        if not items:
            items = self._parse_list(
                self._get('%s/search.php?wd=%s&page=%d' % (self.host, q, page),
                          referer=self.host + '/'))
        return {'list': items, 'page': page}

    # ------------------------------------------------------------- 播放
    def playerContent(self, flag, id, vipFlags=None):
        h = {'User-Agent': self.ua}
        pid = str(id or '').strip()
        if not pid:
            return {'parse': 0, 'url': '', 'header': h}
        if not pid.startswith('/p/'):
            return {'parse': 0, 'url': self._abs(pid), 'header': h}

        page = self.host + pid
        html = self._get(page, referer=self.host + '/')
        m = re.search(r'<iframe[^>]*src=["\']([^"\']+)["\']', html or '', re.I)
        if not m:
            return {'parse': 1, 'url': page, 'header': h}

        src = self._fix(m.group(1))
        if not src.startswith('http'):
            src = 'https:' + src if src.startswith('//') else self.host + src

        vm = re.search(r'[?&]v=([^&]+)', src)
        if vm and 'proxy/' not in src:
            d = self._jget('%s/proxy/%s' % (self.proxy, vm.group(1)))
            u = self._fix(str(d.get('url', '') or ''))
            if u:
                return {'parse': 0, 'url': u, 'header': h}
            return {'parse': 1, 'url': src, 'header': h}

        um = re.search(r'[?&]url=([^&]+)', src)
        if um:
            return {'parse': 0, 'url': unquote(self._fix(um.group(1))),
                    'header': h}

        return {'parse': 1, 'url': src, 'header': h}

    def isVideoFormat(self, url):
        u = str(url or '').lower()
        return (any(u.endswith(x) for x in
                    ['.m3u8', '.mp4', '.ts', '.flv', '.mkv'])
                or u.endswith('/'))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, 'text/plain', '']

    def destroy(self):
        pass



# ---- TVBox 本地线路过滤（自动生成，勿改） ----
_TVBOX_DROP_LINES = []

_TVBOX_ZY_ENABLED = True
_TVBOX_ZY_CDN = ["ffzy", "feifei", "yzzy", "cdnlz", "lzzy", "lzcdn", "lz-cdn", "bfzy", "rrcdnbf", "fengbao", "ffvip", "7bbffvip", "modujx", "modudm", "mujizybf", "jisuzy", "jisuzyv", "zuidazy", "wsyzym3u8", "xluuss", "bfvvs", "dytt", "phimgood", "ryiplay", "ryplay", "ruyijx", "gsuus", "guangsuzy", "maowushi", "ukuzi", "niuniuzy", "rstu6", "mzm3u8", "ppqrrs", "qqqrst", "hhuus", "bdzybf", "bfikuncdn", "wlcdn88", "dious", "ly166", "xgplay13", "taopianplay", "kuktxu", "2767.org", "892539"]
_TVBOX_ZY_API = "/api\\.php/(provide|providedown)|/inc/api_mac|provide/vod|providedown/vod"
_TVBOX_ZY_CODES = ["BD", "BF", "FF", "HH", "HN", "IK", "IQY", "JS", "JY", "KC", "LZ", "MT", "MY", "MZ", "NN", "PL", "RY", "SD", "SN", "TK", "UK", "WJ", "WL", "XL", "YZ"]
_TVBOX_ZY_KW = ["量子", "非凡", "暴风", "魔都", "极速", "最大", "蜗牛", "影库", "红牛", "新浪", "光速", "如意", "卧龙", "无界", "人尽", "牛牛", "猫屋", "电影天堂", "天堂", "4K资源", "索尼", "无尽", "魔爪", "猫眼", "快车", "百度", "ikun", "速播", "站外", "西瓜", "淘宝片", "天空", "卧龙", "拍律", "xiguam3u8", "ikm3u8", "tpm3u8", "rym3u8", "taopian"]
_TVBOX_ZY_NEG = ["官方", "自营", "自有", "正版"]

def _tvbox_is_zy_url(url, flag=''):
    import re, urllib.parse
    u = str(url or '')
    f = str(flag or '').strip()
    if re.search(_TVBOX_ZY_API, u, re.I):
        return True
    # 播放地址可能是多集拼接串：'第01集$https://a.com/x.m3u8#第02集$https://b.com/y.m3u8'
    # 必须逐段提取 URL 再取 host，不能对整个串 urlparse（取不到 host）。
    hosts = set()
    for seg in re.split(r'[#$]', u):
        seg = seg.strip()
        if seg.startswith('http://') or seg.startswith('https://'):
            try:
                parsed = urllib.parse.urlparse(seg)
                h = (parsed.hostname or '').lower()
            except Exception:
                h = ''; parsed = None
            # 本地代理型脚本（如 APP影院1）：真实地址藏在 url= 参数里，
            # 需解码后再提取 host，否则只会拿到 127.0.0.1 而漏判。
            if parsed and h in ('127.0.0.1', 'localhost', '::1'):
                qs = urllib.parse.parse_qs(parsed.query)
                real = (qs.get('url') or [''])[0]
                if real.startswith('//'): real = 'https:' + real
                if real.startswith('http://') or real.startswith('https://'):
                    try:
                        rh = (urllib.parse.urlparse(real).hostname or '').lower()
                    except Exception:
                        rh = ''
                    if rh: hosts.add(rh)
            if h:
                hosts.add(h)
            # 中转缓存型：真实 URL 拼在路径里（/cache/https://cdn/...），
            # 取内层 host（如 47电影天堂 dl.gybkw.com/cache/https://c1.7bbffvip.com）。
            im = re.search(r'/(https?://[^/?#]+)', seg)
            if im:
                ih = re.match(r'https?://([^/?]+)', im.group(1))
                if ih:
                    hosts.add(ih.group(1).split(':')[0].lower())
    for h in hosts:
        for p in _TVBOX_ZY_CDN:
            if re.search(r'(^|[.\-_])' + re.escape(p), h, re.I):
                return True
        if re.search(r'(^|[.\-_])lzv\d+', h, re.I):
            return True
    if hosts:
        return False  # 有真实 host 但没命中 CDN → 自有线路，不靠名字
    # 无 host（占位符型脚本，detail 给相对路径/id）：回退到线路名判定。
    # 官方/自营字样优先豁免，避免误伤。
    if any(neg in f for neg in _TVBOX_ZY_NEG):
        return False
    if f.upper() in _TVBOX_ZY_CODES:
        return True
    if any(kw in f for kw in _TVBOX_ZY_KW):
        return True
    if re.search(r'(?i)\b(LZ|FF|BF|HF|HN|YZ|DY|MY|JS|IK|WL|TK|IQY|XL|WJ|BD|DB|SB|SN|MZ|PL)(?:线路|线)', f):
        return True
    return False

_TVBOX_PARSE_ENABLED = True
_TVBOX_PARSE_NAMES = ["腾讯", "腾讯视频", "qq", "爱奇艺", "爱奇艺视频", "iqiyi", "qiyi", "优酷", "优酷视频", "youku", "芒果TV", "芒果", "mgtv", "哔哩哔哩", "B站", "bilibili", "搜狐视频", "乐视视频", "PPTV", "咪咕视频", "央视频", "华数"]
_TVBOX_PARSE_HOSTS = ["v.qq.com", "film.qq.com", "iqiyi.com", "qiyipic.com", "youku.com", "mgtv.com", "bilibili.com", "b23.tv", "sohu.com", "le.com", "pptv.com", "miguvideo.com", "cntv.cn", "wasu.com"]

def _tvbox_is_parse_url(url, flag=''):
    import re
    u = str(url or '')
    f = str(flag or '')
    m = re.match(r'https?://([^/?]+)', u)
    if m:
        h = m.group(1).split(':')[0].lower()
        for p in _TVBOX_PARSE_HOSTS:
            if h == p or h.endswith('.' + p):
                return True
    for n in _TVBOX_PARSE_NAMES:
        if n.lower() in f.lower():
            return True
    return False

def _tvbox_filter_lines(result, drop):
    if not isinstance(result, dict):
        return result
    items = result.get('list')
    if isinstance(items, list):
        for item in items:
            _tvbox_filter_item(item, drop)
    else:
        _tvbox_filter_item(result, drop)
    return result

def _tvbox_filter_item(item, drop):
    froms = item.get('vod_play_from') or ''
    urls = item.get('vod_play_url') or ''
    if not isinstance(froms, str) or not isinstance(urls, str):
        return
    if '$$$' not in froms:
        return
    parts_from = [f.strip() for f in froms.split('$$$')]
    parts_url = urls.split('$$$')
    if len(parts_from) != len(parts_url):
        return
    if _TVBOX_ZY_ENABLED or _TVBOX_PARSE_ENABLED:
        keep = [(f, u) for f, u in zip(parts_from, parts_url)
                if f not in drop
                and not (_TVBOX_ZY_ENABLED and _tvbox_is_zy_url(u, f))
                and not (_TVBOX_PARSE_ENABLED and _tvbox_is_parse_url(u, f))]
    else:
        keep = [(f, u) for f, u in zip(parts_from, parts_url) if f not in drop]
    if not keep:
        # 全部线路均不可播：严格过滤不保留资源站/需解析线路，置空播放列表。
        item['vod_play_from'] = ''
        item['vod_play_url'] = ''
        return
    if len(keep) == len(parts_from):
        return
    item['vod_play_from'] = '$$$'.join(f for f, _ in keep)
    item['vod_play_url'] = '$$$'.join(u for _, u in keep)

def _tvbox_apply(cls):
    fn = getattr(cls, 'detailContent', None)
    if fn is None:
        return
    def wrapper(self, *a, _fn=fn, **k):
        return _tvbox_filter_lines(_fn(self, *a, **k), _TVBOX_DROP_LINES)
    setattr(cls, 'detailContent', wrapper)

_tvbox_apply(Spider)
