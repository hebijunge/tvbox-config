# -*- coding: utf-8 -*-
"""
酷客影院 (www.199dy.com) Python Spider  —— 线路重做 + 播放提速版

兼容 FongMi/TV (T3) 与 WebHomeTV / PeekPro (T4)

本版改动:
1. 线路名按"真实采集源"重写
   站方标签页名是假名(优酷视频/奇异视频/芒果视频/搜狐视频)，实际采集源却是
   电影天堂(dytt)/飞飞影视(ff)/乐视(lz)/聚合(jpys)/站方直连(art)……
   现以"真实 CDN 域名"为准命名(站方自称的 type 也不准，如 type=youku 实际是
   量子资源)，同源多条自动加域名后缀区分。
2. 线路与剧集严格绑定
   旧版用 tab 下标猜 sid(对不上就整片串线)；新版按 <div id="downN"> 容器
   精确取该容器内的 /gov-{vid}-{sid}-{ep}.html，sid 与线路一一对应。
3. 失效线路自动后置
   qq/doubao/migu 这类线路站方本身就是 var vid="解析失败"，标记 (失效) 并排到最后。
4. 去掉"自动换线"
   旧版当前线路失败会自动改用别的线路播放(用户选的线和播出来的不是一回事)。
   现默认不再偷换，线坏了直接交回壳子嗅探，由用户自己选线。
5. 播放提速
   - 播放页 470KB -> Range 只取前 12KB(iframe 在 5.8KB 处)，省 ~450KB 与大半秒
   - 不再深度探测(m3u8->子流->首分片 串行 3~6 次请求)，改为一次轻量校验
   - master playlist 按分辨率/带宽选最优子流，不再盲取最后一条
   - 详情页两轮并发探测各线路(线程池)：先取 type，再按需补域名
   - 播放页/播放器页/播放地址全部带缓存，二次播放 0 耗时
6. 去掉外部强依赖
   官方源 AES-CBC 解密改为纯 Python 实现(NIST 向量自测通过)，宿主没装
   pycryptodome 也能用；没有 base.spider 时用标准库 urllib 兜底，不依赖 requests。
7. 线路命名探测可关闭
   想要极致加载速度时，把 PROBE_LINES 改成 False，线路名退回站方原名，
   详情页不再有并发探测开销。

2026-08-22 修复:
1. 详情页标题"未知"    -> h1 class 为 line1，改为通用 h1 提取
2. 剧集混入"观看更多视频" -> 仅保留 /gov-{id}-{sid}-{ep}.html 剧集链接
3. 父分类只有一页       -> 真实分页 /list/{tid}_{pg}.html，页数取"尾页"链接
4. 排序筛选无内容       -> 真实参数 ?order=hit|time（旧 vodshow 格式全 404）
5. 线路一/三播放不稳    -> 播放页为 iframe 嵌套，直接提取 m3u8 直链
                          + master playlist 自动解析子 m3u8 + 预校验可用性
"""
import sys
import json
import re
import base64
import time
import threading
from urllib.parse import quote, unquote, urljoin
from html import unescape as _html_unescape

sys.path.append('..')

try:
    from base.spider import Spider
except ImportError:
    # 没有 base.spider 时用标准库 urllib 兜底，不额外依赖 requests
    import urllib.request as _ur
    import urllib.parse as _up
    import urllib.error as _ue
    import ssl as _ssl

    class _Resp:
        def __init__(self, url, code, body):
            self.url = url
            self.status_code = code
            self.content = body
            try:
                self.text = body.decode('utf-8')
            except Exception:
                self.text = body.decode('gbk', 'ignore')

    class Spider:
        def _opener(self):
            ctx = _ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = _ssl.CERT_NONE
            op = _ur.build_opener(_ur.ProxyHandler({}),
                                  _ur.HTTPSHandler(context=ctx))
            return op

        def _do(self, url, headers=None, data=None, timeout=15):
            h = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                               'AppleWebKit/537.36 (KHTML, like Gecko) '
                               'Chrome/120.0.0.0 Safari/537.36'}
            if headers:
                h.update(headers)
            req = _ur.Request(url, data=data, headers=h,
                              method='POST' if data is not None else 'GET')
            try:
                with self._opener().open(req, timeout=timeout) as r:
                    return _Resp(url, r.status, r.read())
            except _ue.HTTPError as e:
                return _Resp(url, e.code, e.read())
            except Exception as e:
                return _Resp(url, 0, str(e).encode())

        def fetch(self, url, headers=None, **kw):
            timeout = kw.pop('timeout', 15)
            kw.pop('verify', None)
            kw.pop('allow_redirects', None)
            kw.pop('session', None)
            return self._do(url, headers=headers, timeout=timeout)

        def post(self, url, headers=None, data=None, **kw):
            timeout = kw.pop('timeout', 15)
            if isinstance(data, dict):
                data = _up.urlencode(data).encode()
            return self._do(url, headers=headers, data=data, timeout=timeout)


# ===================== 采集源识别表 =====================
# iframe 的 type= 参数 -> 真实采集源
_TYPE_NAME = {
    "dyttm3u8": "电影天堂",
    "dytt": "电影天堂",
    "ffm3u8": "飞飞影视",
    "ff": "飞飞影视",
    "bfzym3u8": "风暴影视",
    "bfzy": "风暴影视",
    "lzm3u8": "乐视",
    "lz": "乐视",
    "jpys": "聚合影视",
    "art": "站方直连",
    "m3u8": "通用直链",
    "qq": "腾讯视频",
    "doubao": "抖音",
    "migu": "咪咕",
    "mgtv": "芒果TV",
    "iqiyi": "爱奇艺",
    "youku": "优酷",
    "sohu": "搜狐视频",
    "bilibili": "哔哩哔哩",
    "pptv": "PPTV",
    "letv": "乐视",
}

# 站方自带的解析器常拿不到地址的源（要额外核实存活）
_SUSPECT_TYPES = ("qq", "doubao", "migu", "migu2", "youku", "iqiyi", "sohu",
                  "bilibili", "pptv", "letv", "tv", "wenku", "m3u8")

# 真实 CDN 域名 -> 采集源（type 缺失时兜底）
_HOST_NAME = (
    ("dytt", "电影天堂"),
    ("ffzy", "飞飞影视"),
    ("feifei", "飞飞影视"),
    ("fengbao", "风暴影视"),
    ("lzcdn", "乐视"),
    ("lz-cdn", "乐视"),
    ("cdnlz", "乐视"),
    ("kqgfbs", "聚合影视"),
    ("blbtgg", "聚合影视"),
    ("kukedy", "站方直连"),
    ("okzy", "通用直链"),
    ("603ee", "通用直链"),
    ("mgtv", "芒果TV"),
    ("youku", "优酷"),
    ("iqiyi", "爱奇艺"),
    ("migu", "咪咕"),
    ("bilibili", "哔哩哔哩"),
    ("sohu", "搜狐视频"),
    ("qq.com", "腾讯视频"),
    ("69mzf", "量子资源"),
    ("haozuida", "好资源"),
    ("zuyida", "最大资源"),
    ("kuyun", "酷云"),
    ("dbzy", "大boys影视"),
    ("jisupor", "极速资源"),
    ("tuzanm", "兔子资源"),
    ("gimy", "积美影视"),
    ("pianku", "片库网"),
)


class Spider(Spider):
    HOST = 'https://www.199dy.com'
    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

    # ---- 进程内缓存（跨调用共享，避免重复请求）----
    _CACHE_LOCK = threading.Lock()
    _CACHE_DETAIL = {}   # vid -> 详情页 html
    _CACHE_LINE = {}     # vid -> 各线路探测结果
    _CACHE_PLAY = {}     # 播放页 url -> 可用播放地址
    _CACHE_GOV = {}      # 播放页 url -> 播放页 html(只取头部)
    _CACHE_IFR = {}      # iframe url -> 播放器页 html
    DETAIL_TTL = 300     # 详情页 5 分钟
    LINE_TTL = 900       # 线路探测 15 分钟
    PLAY_TTL = 600       # 播放地址 10 分钟
    PROBE_LINES = True   # 是否在详情页并发探测真实采集源

    def getName(self):
        return "酷客影院(线路优化版)"

    def init(self, extend=""):
        self.host = self.HOST
        self.header = {
            'User-Agent': self.UA,
            'Referer': self.host + '/',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        }
        # 站点导航: 电影/电视剧/动漫/综艺（伦理等违规栏目不收录）
        self.classes = [
            {"type_id": "1", "type_name": "电影"},
            {"type_id": "2", "type_name": "电视剧"},
            {"type_id": "3", "type_name": "动漫"},
            {"type_id": "4", "type_name": "综艺"},
        ]
        # 站点仅有 按时间/按人气 两种排序: ?order=time / ?order=hit
        by_vals = [{"n": "按时间", "v": "time"}, {"n": "按人气", "v": "hit"}]
        self.filters = {
            str(c["type_id"]): [{"key": "by", "name": "排序", "value": by_vals}]
            for c in self.classes
        }

    # ================= 缓存 =================
    def _cg(self, cache, key, ttl):
        with self._CACHE_LOCK:
            item = cache.get(key)
            if not item:
                return None
            ts, val = item
            if time.time() - ts > ttl:
                cache.pop(key, None)
                return None
            return val

    def _cs(self, cache, key, val):
        with self._CACHE_LOCK:
            cache[key] = (time.time(), val)
        return val

    # ================= 工具 =================
    def _clean_text(self, s):
        if not s:
            return ""
        for _ in range(3):
            s = _html_unescape(s)
        return s.replace("\xa0", "").replace("&nbsp;", "").strip()

    def _clean_title(self, raw):
        raw = self._clean_text(raw)
        for marker in ("高清版", "预告片", "HD国语", "TC中字", "TC国语", "HD国语|粤语",
                       "_线上看", "| 酷客", "酷客影院"):
            raw = raw.replace(marker, "")
        raw = re.sub(r'(更新至)?(第?\d+[集话]|全集|已完结)\s*$', '', raw)
        return raw.strip()

    def _fetch(self, url, headers=None, timeout=15):
        try:
            return self.fetch(url, headers=headers or self.header, timeout=timeout)
        except Exception:
            return None

    def _fetch_part(self, url, size=16384, timeout=10, referer=None):
        """只取前 size 字节（Range 206）。
        播放页整页 470KB，而 iframe 在 6KB 处 —— 只取头部可省 ~450KB 与大半秒。"""
        hdr = dict(self.header)
        if referer:
            hdr['Referer'] = referer
        hdr['Range'] = 'bytes=0-%d' % (size - 1)
        rsp = self._fetch(url, headers=hdr, timeout=timeout)
        if rsp is None:
            return ""
        try:
            code = rsp.status_code
        except Exception:
            code = 0
        text = rsp.text or ""
        if code != 206 and len(text) > size:
            text = text[:size]
        return text

    def _abs(self, u):
        u = (u or "").strip()
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.host + u
        return u

    def _encode_url(self, url):
        """仅编码非 ASCII 字符（如中文文件名），避免双重编码"""
        if not url:
            return url
        return re.sub(r'[^\x00-\x7f]+', lambda m: quote(m.group(0)), url)

    def _origin(self, url):
        m = re.match(r'(https?://[^/]+)', url or "")
        return m.group(1) + "/" if m else ""

    def _is_direct_media(self, url):
        url = (url or "").lower()
        return ".m3u8" in url or ".mp4" in url or ".flv" in url or ".mkv" in url

    def _is_official_source(self, url):
        url = (url or "").lower()
        keys = ("mgtv.com", "youku.com", "iqiyi.com", "qiyi.com", "v.qq.com", "qq.com",
                "bilibili.com", "le.com", "sohu.com", "pptv.com", "1905.com")
        return any(k in url for k in keys) and not self._is_direct_media(url)

    def _host_tag(self, host):
        """取 CDN 主机名的可读标签，用于区分同源不同镜像"""
        if not host:
            return ""
        parts = host.lower().split('.')
        if len(parts) < 2:
            return parts[0]
        tag = parts[-2]
        if (tag in ("www", "cdn", "m", "v", "vip", "s", "t", "tv", "api") or len(tag) < 2) and len(parts) >= 3:
            tag = parts[-3]
        return tag

    def _provider_name(self, tp, host):
        """域名优先: 站方给的 type/线路名都是自称, 真实 CDN 域名才靠谱"""
        h = (host or "").lower()
        for k, v in _HOST_NAME:
            if h and k in h:
                return v
        name = _TYPE_NAME.get((tp or "").strip().lower(), "")
        if not name:
            name = "自建源" if host else "未知源"
        return name


    # ================= 首页 =================
    def homeContent(self, filter):
        return {'class': self.classes, 'filters': self.filters}

    def homeVideoContent(self):
        rsp = self._fetch(self.host)
        if rsp and rsp.status_code == 200:
            return {"list": self._parse_stui_cards(rsp.text)[:72]}
        return {"list": []}

    # ================= 分类列表 =================
    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        ext = {}
        if extend:
            if isinstance(extend, dict):
                ext = extend
            elif isinstance(extend, str):
                try:
                    ext = json.loads(extend)
                except Exception:
                    ext = {}
        order = ext.get('by') or ext.get('order') or ''

        # 真实分页: /list/{tid}_{pg}.html  排序: ?order=hit|time
        url = f"{self.host}/list/{tid}.html" if pg <= 1 else f"{self.host}/list/{tid}_{pg}.html"
        if order:
            url += "?order=" + quote(str(order), safe='')

        rsp = self._fetch(url)
        if not rsp or rsp.status_code != 200 or len(rsp.text) < 500:
            return {'list': [], 'page': pg, 'pagecount': 1, 'limit': 30, 'total': 0}

        videos = self._parse_stui_cards(rsp.text)
        pagecount = self._page_count(rsp.text, tid)
        return {"list": videos, "page": pg, "pagecount": pagecount,
                "limit": 30, "total": pagecount * 30}

    def _page_count(self, html, tid):
        # 尾页: <a href="/list/1_836.html?order=hit">尾页</a> (排序时带query后缀)
        m = re.search(rf'href="/list/{tid}_(\d+)\.html[^"]*"[^>]*>\s*尾页', html)
        if m:
            return int(m.group(1))
        pages = [int(x) for x in re.findall(rf'href="/list/{tid}_(\d+)\.html', html)]
        return max(pages) if pages else 1

    def _parse_stui_cards(self, html):
        videos = []
        seen = set()
        for m in re.finditer(r'<a\b([^>]*stui-vodlist__thumb[^>]*)>', html):
            attrs = m.group(1)
            href_m = re.search(r'href="([^"]*?/edu-(\d+)\.html[^"]*)"', attrs)
            if not href_m:
                continue
            vid = href_m.group(2)
            if vid in seen:
                continue

            title = ""
            tm = re.search(r'title="([^"]+)"', attrs)
            if tm:
                title = self._clean_title(tm.group(1))
            if not title:
                fwd = html[m.end():m.end() + 800]
                tm2 = re.search(r'class="[^"]*title[^"]*"[^>]*>([^<]+)<', fwd)
                if tm2:
                    title = self._clean_title(tm2.group(1))
            if not title or "酷客" in title:
                continue

            pic = ""
            pm = re.search(r'style="[^"]*background:\s*url\(([^)]+)\)', attrs)
            if not pm:
                pm = re.search(r'data-original="([^"]+)"', attrs)
            if not pm:
                pm = re.search(r'src="([^"]+)"', attrs)
            if pm:
                pic = pm.group(1).strip().strip('"\'')
                if pic.startswith("//"):
                    pic = "https:" + pic
                elif pic.startswith("/"):
                    pic = self.host + pic

            remarks = ""
            rm = re.search(r'class="[^"]*pic-text[^"]*"[^>]*>([^<]+)<', html[m.end():m.end() + 500])
            if rm:
                remarks = self._clean_text(rm.group(1))

            seen.add(vid)
            videos.append({"vod_id": vid, "vod_name": title,
                           "vod_pic": pic, "vod_remarks": remarks})
        return videos

    # ================= 详情 =================
    def _detail_html(self, vod_id):
        cached = self._cg(self._CACHE_DETAIL, vod_id, self.DETAIL_TTL)
        if cached:
            return cached
        rsp = self._fetch(f"{self.host}/edu-{vod_id}.html")
        if not rsp or rsp.status_code != 200:
            return ""
        self._cs(self._CACHE_DETAIL, vod_id, rsp.text)
        return rsp.text

    def detailContent(self, ids):
        if isinstance(ids, str):
            ids = [ids]
        vod_id = ids[0]
        html = self._detail_html(vod_id)
        if not html:
            return {"list": []}

        # 标题: <h1 class="line1">怒之杀</h1> -> 通用 h1 提取
        title = ""
        t_m = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
        if t_m:
            title = self._clean_title(re.sub(r'<[^>]+>', '', t_m.group(1)))
        if not title:
            t_m = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', html, re.I)
            if not t_m:
                t_m = re.search(r'<meta[^>]+content="([^"]+)"[^>]+property="og:title"', html, re.I)
            if t_m:
                title = self._clean_title(t_m.group(1))
        if not title:
            t_m = re.search(r'<title>([^<]+)</title>', html)
            if t_m:
                title = self._clean_title(re.sub(r'[-_|].*$', '', t_m.group(1)))
        title = title or vod_id

        pic = ""
        pic_m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html, re.I)
        if not pic_m:
            pic_m = re.search(r'data-original="([^"]+)"', html)
        if pic_m:
            pic = pic_m.group(1).strip()
            if pic.startswith("//"):
                pic = "https:" + pic
            elif pic.startswith("/"):
                pic = self.host + pic

        content = ""
        c_m = re.search(r'<span[^>]*class="[^"]*detail-content[^"]*"[^>]*>(.*?)</span>', html, re.S | re.I)
        if not c_m:
            c_m = re.search(r'<div[^>]*class="[^"]*stui-content__desc[^"]*"[^>]*>(.*?)</div>', html, re.S | re.I)
        if c_m:
            content = self._clean_text(re.sub(r'<[^>]+>', '', c_m.group(1)))
        if not content:
            c_m = re.search(r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']', html, re.I)
            if c_m:
                content = self._clean_text(c_m.group(1))

        actor = self._extract_meta(html, "主演")
        director = self._extract_meta(html, "导演")
        type_name = self._extract_meta(html, "类型")
        area = self._extract_meta(html, "地区")
        year = self._extract_meta(html, "年份")

        lines = self._parse_lines(html, vod_id)
        lines = self._decorate_lines(vod_id, lines)

        play_from = [l['name'] for l in lines] or ["默认线路"]
        play_url = ["#".join(f"{nm}${self.host}{lk}" for nm, lk in l['eps']) for l in lines]

        vod = {
            "vod_id": vod_id, "vod_name": title, "vod_pic": pic, "type_name": type_name,
            "vod_year": year, "vod_area": area, "vod_remarks": "",
            "vod_actor": actor, "vod_director": director,
            "vod_content": content[:500] if content else "",
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod]}

    def _extract_meta(self, html, label):
        # 结构: <span class="text-muted">类型：</span><a href=...>电视剧</a>
        m = re.search(rf'<span[^>]*>\s*{label}\s*[：:]\s*</span>\s*(.*?)(?=<span[^>]*class="text-muted"|</p>|<p)', html, re.S)
        if m:
            frag = m.group(1)
            a_m = re.search(r'<a[^>]*>([^<]+)</a>', frag)
            if a_m:
                return self._clean_text(a_m.group(1))
            txt = re.sub(r'<[^>]+>', '', frag)
            txt = self._clean_text(txt)
            # 截断混入的其他标签文本（如 "电视剧  地区：大陆"）
            for nxt in ("地区", "年份", "主演", "导演", "类型"):
                cut = re.search(rf'{nxt}\s*[：:]', txt)
                if cut and nxt != label:
                    txt = txt[:cut.start()].strip()
            return txt.replace('/', ' / ').strip()
        return ""

    # ================= 线路解析 =================
    def _parse_lines(self, html, vod_id):
        """按线路容器精确解析: sid 与线路名一一对应（不再用 tab 下标猜 sid）"""
        if not html:
            return []
        vid = str(vod_id)

        # 1) 标签页名: <a data-toggle="tab" href="#down1">优酷视频</a>
        tab_names = {}
        for m in re.finditer(r'<a\b[^>]*href="#(down|play)(\d+)"[^>]*>(.*?)</a>', html, re.S):
            num = int(m.group(2))
            nm = self._clean_text(re.sub(r'<[^>]+>', '', m.group(3)))
            if nm and not any(k in nm for k in ("搜索", "下载", "播放入口")):
                tab_names[num] = nm

        # 2) 线路容器: <div class="tab-pane ..." id="downN"> ... </div>
        #    容器里的 /gov-{vid}-{sid}-{ep}.html 就是这条线路的剧集
        starts = [(m.start(), m.end(), int(m.group(1)))
                  for m in re.finditer(r'<div[^>]*\bid="(?:down|play)(\d+)"[^>]*>', html)]
        lines = []
        for i, (_s, e, pane_no) in enumerate(starts):
            end = starts[i + 1][0] if i + 1 < len(starts) else self._pane_tail(html, e)
            seg = html[e:end]
            eps = self._parse_eps(seg, vid)
            if not eps:
                continue
            sid = eps[0][1]
            lines.append({
                "sid": sid,
                "name": tab_names.get(pane_no, f"线路{pane_no}"),
                "eps": [(e[2], e[3]) for e in eps],
            })

        # 兜底: 页面结构变了就按全文 gov 链接的 sid 分组
        if not lines:
            buckets = {}
            for m in re.finditer(r'<a\b([^>]*?)href="(/gov-(\d+)-(\d+)-(\d+)\.html[^"]*)"([^>]*)>(.*?)</a>', html, re.S):
                pre, link, v, sid, ep, post, inner = m.groups()
                if v != vid:
                    continue
                name = self._clean_text(re.sub(r'<[^>]+>', '', inner))
                bucket = buckets.setdefault(int(sid), {})
                if int(ep) not in bucket or (name and not bucket[int(ep)][0]):
                    bucket[int(ep)] = (name, link)
            for sid in sorted(buckets):
                items = sorted(buckets[sid].items())
                lines.append({
                    "sid": sid,
                    "name": tab_names.get(sid + 1, f"线路{sid + 1}"),
                    "eps": [(nm or f"第{ep + 1}集", lk) for ep, (nm, lk) in items],
                })
        return lines

    def _pane_tail(self, html, start):
        """最后一个线路容器的结束位置：截到下一个 stui-pannel 区块（简介/推荐）之前"""
        m = re.search(r'<div[^>]*class="[^"]*stui-pannel', html[start:])
        if m:
            return start + m.start()
        return len(html)

    def _parse_eps(self, seg, vid):
        """从一段 html 里取本片的剧集: [(集号, sid, 集名, 链接), ...]"""
        eps = {}
        for m in re.finditer(r'<a\b([^>]*?)href="(/gov-(\d+)-(\d+)-(\d+)\.html[^"]*)"([^>]*)>(.*?)</a>', seg, re.S):
            pre, link, v, sid, ep, post, inner = m.groups()
            if v != vid:
                continue
            sid_i, ep_i = int(sid), int(ep)
            name = self._clean_text(re.sub(r'<[^>]+>', '', inner))
            title_m = re.search(r'title="([^"]+)"', pre + " " + post)
            title_txt = self._clean_text(title_m.group(1)) if title_m else ""
            # 正式集名（第N集/高清版等）优先；按钮（"立即播放"/纯剧名）仅作兜底
            is_ep_name = bool(name) and bool(re.search(
                r'第?\d+|[集话]|HD|TC|高清|中字|国语|粤语|正片|预告|备用', name, re.I))
            if not name and title_txt:
                name = title_txt
            old = eps.get(ep_i)
            if old is None or (is_ep_name and not old[4]):
                eps[ep_i] = (ep_i, sid_i, name or f"第{ep_i + 1}集", link, is_ep_name)
        out = []
        for ep_i in sorted(eps):
            _e, sid_i, nm, lk, _flag = eps[ep_i]
            out.append((ep_i, sid_i, nm, lk))
        return out


    # ================= 线路真实源探测 =================
    def _decorate_lines(self, vid, lines):
        """给线路换成真实采集源名；失效线路标记并后置"""
        if not lines:
            return lines
        probe = None
        if self.PROBE_LINES and len(lines) <= 8:
            probe = self._probe_lines(vid, lines)
        if not probe:
            return lines

        counts = {}
        for l in lines:
            info = probe.get(l['sid'])
            if not info:
                l['alive'] = True              # 没探到不等于坏, 保持原位原名
                continue
            provider = self._provider_name(info.get('type'), info.get('host'))
            l['provider'] = provider
            l['alive'] = info.get('alive', True)
            l['host'] = info.get('host') or ""
            counts[provider] = counts.get(provider, 0) + 1

        for l in lines:
            if not l.get('provider'):
                continue                       # 没探到的线保持原名原样
            provider = l.get('provider')
            name = provider
            if counts.get(provider, 0) > 1:
                tag = self._host_tag(l.get('host'))
                if tag:
                    name = f"{provider}·{tag}"
            if not l.get('alive'):
                name = f"{name}(失效)"
            l['name'] = name

        # 有效线路在前（保持站方相对顺序），失效线路后置
        alive = [l for l in lines if l.get('alive')]
        dead = [l for l in lines if not l.get('alive')]
        return alive + dead

    def _probe_lines(self, vid, lines):
        """两轮并发探测各线路的真实采集源（把详情页的额外耗时压到 1~2 次往返）
        轮次1: 各线路播放页头部(12KB) -> iframe 地址 + type（一次请求拿到采集源）
        轮次2: 只给"缺 type / 同源重复 / 疑似失效"的线路补真实域名与存活状态
        """
        cached = self._cg(self._CACHE_LINE, vid, self.LINE_TTL)
        if cached is not None:
            return cached
        try:
            from concurrent.futures import ThreadPoolExecutor
        except ImportError:
            return None

        sids = [l['sid'] for l in lines]

        def work_gov(sid):
            try:
                return sid, self._probe_gov(vid, sid)
            except Exception:
                return sid, None

        out = {}
        try:
            with ThreadPoolExecutor(max_workers=min(8, len(sids) or 1)) as ex:
                for sid, info in ex.map(work_gov, sids):
                    if info:
                        out[sid] = info
        except Exception:
            return None
        if not out:
            return None

        # 先按 type 命名，再看哪些线路还需要真实域名
        cnt = {}
        for sid, info in out.items():
            p = self._provider_name(info.get('type'), "")
            cnt[p] = cnt.get(p, 0) + 1

        need = []
        for sid, info in out.items():
            t = info.get('type') or ""
            p = self._provider_name(t, "")
            if (not t or t not in _TYPE_NAME or t in _SUSPECT_TYPES
                    or cnt.get(p, 0) > 1):
                need.append(sid)

        if need:
            def work_ifr(sid):
                try:
                    return sid, self._probe_iframe(out[sid])
                except Exception:
                    return sid, None

            try:
                with ThreadPoolExecutor(max_workers=min(8, len(need))) as ex:
                    for sid, info in ex.map(work_ifr, need):
                        if info:
                            out[sid] = info
            except Exception:
                pass

        for sid, info in out.items():
            info.setdefault('host', '')
            info.setdefault('alive', True)
            info['provider'] = self._provider_name(info.get('type'), info.get('host'))
        self._cs(self._CACHE_LINE, vid, out)
        return out

    def _probe_gov(self, vid, sid, ep=0):
        """取该线路第 0 集播放页的头部 -> iframe 地址 + type"""
        gov = f"{self.host}/gov-{vid}-{sid}-{ep}.html"
        html = self._fetch_part(gov, 12000, timeout=8)
        if not html:
            html = self._fetch_part(gov, 40000, timeout=8)
        if not html:
            return None
        ifr = re.search(r'<iframe[^>]+src=["\']([^"\']+)["\']', html, re.I)
        if not ifr:
            return None
        ifr_url = self._abs(ifr.group(1))
        tp_m = re.search(r'[?&]type=([^&"\']+)', ifr_url)
        tp = tp_m.group(1).strip().lower() if tp_m else ""
        self._cs(self._CACHE_GOV, gov, html)
        return {"type": tp, "iframe": ifr_url, "gov": gov, "host": "", "alive": True}

    def _probe_iframe(self, info):
        """取播放器页 -> 真实播放地址与域名（用于命名同源线路、判定失效线路）"""
        ifr_url = info.get('iframe') or ""
        gov = info.get('gov') or ""
        if not ifr_url:
            return None
        sub_html = self._cg(self._CACHE_IFR, ifr_url, self.LINE_TTL)
        if not sub_html:
            sub = self._fetch(ifr_url, headers={**self.header, "Referer": gov}, timeout=8)
            if sub and sub.status_code == 200:
                sub_html = sub.text
                self._cs(self._CACHE_IFR, ifr_url, sub_html)
        real = ""
        if sub_html:
            real = self._extract_player_url(sub_html) or self._extract_player_aaaa(sub_html)
        host = ""
        if real:
            host = re.sub(r'^https?://', '', real).split('/')[0]
        out = dict(info)
        out['host'] = host
        out['alive'] = bool(real)
        out['m3u8'] = real
        return out

    # ================= 搜索 =================
    def searchContent(self, key, quick, pg="1"):
        try:
            rsp = self.post(f"{self.host}/search.php", headers=self.header,
                            data={"searchword": key}, timeout=15)
            videos = self._parse_stui_cards(rsp.text) if rsp and rsp.status_code == 200 else []
            if not videos:
                rsp = self._fetch(f"{self.host}/search.php?searchword={quote(key, safe='')}")
                videos = self._parse_stui_cards(rsp.text) if rsp and rsp.status_code == 200 else []
            return {"list": videos, "page": 1, "pagecount": 1, "limit": 30, "total": len(videos)}
        except Exception:
            return {"list": []}

    # ================= 播放 =================
    def _extract_player_url(self, html):
        """从 iframe 内嵌页提取真实播放地址 (Artplayer/DPlayer/通用)"""
        if not html:
            return ""
        # Artplayer: id: "https://.../xx.m3u8"
        m = re.search(r'id:\s*["\'](https?://[^"\']+)["\']', html)
        if m:
            return m.group(1).replace("\\/", "/")
        # DPlayer: var vid = "https://...m3u8?auth_key=..."
        m = re.search(r'var\s+vid\s*=\s*["\'](https?://[^"\']+)["\']', html)
        if m:
            return m.group(1).replace("\\/", "/")
        # 通用: 页面里首个 m3u8/mp4 直链
        m = re.search(r'["\'](https?://[^"\']+\.(?:m3u8|mp4)[^"\']*)["\']', html, re.I)
        if m:
            return m.group(1).replace("\\/", "/")
        return ""

    def _extract_player_aaaa(self, html):
        """player_aaaa 变量兜底"""
        if not html:
            return ""
        m = re.search(r'var\s+player_aaaa\s*=\s*(\{.*?\});', html, re.S)
        if not m:
            return ""
        try:
            data = json.loads(m.group(1))
            raw = data.get("url", "")
            enc = data.get("encrypt", 0)
            if enc == 2 and raw:
                try:
                    raw = unquote(base64.b64decode(raw).decode('utf-8'))
                except Exception:
                    pass
            elif enc == 1 and raw:
                try:
                    raw = base64.b64decode(raw).decode('utf-8')
                except Exception:
                    pass
            return (raw or "").replace("\\/", "/")
        except Exception:
            return ""

    def _parse_variants(self, text, base):
        """解析 master playlist 的子流"""
        out = []
        lines = text.splitlines()
        for i, l in enumerate(lines):
            if not l.startswith('#EXT-X-STREAM-INF'):
                continue
            bw = 0
            m = re.search(r'BANDWIDTH=(\d+)', l)
            if m:
                bw = int(m.group(1))
            res = (0, 0)
            m = re.search(r'RESOLUTION=(\d+)x(\d+)', l)
            if m:
                res = (int(m.group(1)), int(m.group(2)))
            u = ""
            for j in range(i + 1, min(i + 6, len(lines))):
                t = lines[j].strip()
                if t and not t.startswith('#'):
                    u = t
                    break
            if u:
                if not u.startswith('http'):
                    u = urljoin(base, u)
                out.append({"url": u, "bw": bw, "res": res})
        return out

    def _choose_variant(self, variants):
        """选最优子流: 1080p 及以下里分辨率最高、码率最高的"""
        def h(v):
            return v['res'][1] if v['res'] else 0

        cand = [v for v in variants if 0 < h(v) <= 1080]
        if not cand:
            cand = [v for v in variants if h(v) > 1080]
        if not cand:
            cand = variants
        if len(cand) > 1:
            top = max(h(v) for v in cand)
            cand = [v for v in cand if h(v) == top]
        return max(cand, key=lambda v: v['bw'])

    def _pick_media(self, url, src_page):
        """轻量校验 + master 选最优子流。
        返回 (播放地址, 是否可用, 播放请求头)；
        403/404 一律放行给播放器（多为 IP 绑定签名或防盗链，不是死链）。"""
        no_ref = {"User-Agent": self.UA}
        with_ref = {"User-Agent": self.UA, "Referer": self._origin(src_page) or self.host + "/"}

        headers = with_ref
        text = ""
        for hdr in (no_ref, with_ref):
            rsp = self._fetch(url, headers={**hdr, "Range": "bytes=0-2047"}, timeout=10)
            if rsp is None:
                continue
            try:
                code = rsp.status_code
            except Exception:
                code = 0
            text = rsp.text or ""
            if "#EXTM3U" in text:
                headers = hdr
                break
            if code != 200:
                return url, True, hdr

        if "#EXTM3U" not in text:
            return url, False, headers

        if "#EXT-X-STREAM-INF" in text:
            variants = self._parse_variants(text, url)
            if variants:
                best = self._choose_variant(variants)
                return best['url'], True, headers
        return url, True, headers

    def playerContent(self, flag, id, vipFlags):
        url = id if str(id).startswith("http") else self.host + id
        try:
            cached = self._cg(self._CACHE_PLAY, url, self.PLAY_TTL)
            if cached:
                return {"parse": 0, "playUrl": "", "url": cached["url"],
                        "header": cached.get("header") or {"User-Agent": self.UA},
                        "format": "application/x-mpegURL"}

            html = self._cg(self._CACHE_GOV, url, self.LINE_TTL)
            if not html:
                html = self._fetch_part(url, 20000, timeout=10)
                if html:
                    self._cs(self._CACHE_GOV, url, html)
            if not html:
                return {"parse": 1, "playUrl": "", "url": url, "header": self.header}

            real = ""
            src_page = url
            ifr = re.search(r'<iframe[^>]+src=["\']([^"\']+)["\']', html, re.I)
            if ifr:
                ifr_url = self._abs(ifr.group(1))
                sub_html = self._cg(self._CACHE_IFR, ifr_url, self.LINE_TTL)
                if not sub_html:
                    sub = self._fetch(ifr_url, headers={**self.header, "Referer": url}, timeout=10)
                    if sub and sub.status_code == 200:
                        sub_html = sub.text
                        self._cs(self._CACHE_IFR, ifr_url, sub_html)
                if sub_html:
                    src_page = ifr_url
                    real = self._extract_player_url(sub_html)
                    if not real:
                        real = self._extract_player_aaaa(sub_html)
            if not real:
                real = self._extract_player_aaaa(html)
            if not real:
                return {"parse": 1, "playUrl": "", "url": url, "header": self.header}

            real = self._encode_url(real)
            if self._is_official_source(real):
                resolved = self._resolve_official_to_media(real)
                if not resolved:
                    return {"parse": 1, "playUrl": "", "url": url, "header": self.header}
                real = self._encode_url(resolved)

            ok_url, ok, headers = self._pick_media(real, src_page)
            if ok:
                self._cs(self._CACHE_PLAY, url, {"url": ok_url, "header": headers})
                return {
                    "parse": 0, "playUrl": "", "url": ok_url,
                    "header": headers if headers else {"User-Agent": self.UA},
                    "format": "application/x-mpegURL" if ".m3u8" in ok_url else "",
                }

            # 该线路确实不可用：交回播放页让壳子嗅探（不偷换别的线路，避免串线）
            return {"parse": 1, "playUrl": "", "url": url, "header": self.header}
        except Exception:
            return {"parse": 1, "playUrl": "", "url": url, "header": self.header}

    # ================= 官方源解析（无 Crypto 依赖） =================
    def _resolve_official_to_media(self, src_url):
        """bfq.txnp.cn 官方源解析: 密文 -> AES-128-CBC -> json -> 播放地址"""
        try:
            page_url = "https://bfq.txnp.cn/player?url=" + quote(src_url, safe="")
            referer = "https://bfq.txnp.cn/excessive?url=" + quote(src_url, safe="")
            rsp = self._fetch(page_url, headers={"User-Agent": self.UA, "Referer": referer})
            result_m = re.search(r'let\s+result\s*=\s*"([^"]+)"', (rsp.text or ""), re.S)
            if not result_m:
                return ""
            cipher = result_m.group(1)
            key = cipher[-32:-16].encode("utf-8")
            iv = cipher[-16:].encode("utf-8")
            raw = _aes_cbc_decrypt(key, iv, base64.b64decode(cipher[:-32]))
            if not raw:
                return ""
            pad = raw[-1] if raw else 0
            if 0 < pad <= 16:
                raw = raw[:-pad]
            data = json.loads(raw.decode("utf-8", "ignore"))
            media = (((data.get("video_info") or {}).get("video") or {}).get("url") or "").replace("\\/", "/")
            if media and self._is_direct_media(media):
                return media
        except Exception:
            pass
        return ""

    def destroy(self):
        pass


# ================= 纯 Python AES-128-CBC 解密 =================
def _gf_mul(a, b):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x1B
        b >>= 1
    return r


def _make_sbox():
    inv = [0] * 256
    for i in range(1, 256):
        for j in range(1, 256):
            if _gf_mul(i, j) == 1:
                inv[i] = j
                break
    sbox = [0] * 256
    for i in range(256):
        s = inv[i]
        x = s
        for _ in range(4):
            x = ((x << 1) | (x >> 7)) & 0xFF
            s ^= x
        sbox[i] = s ^ 0x63
    return sbox


_SBOX = _make_sbox()
_ISBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _ISBOX[_v] = _i
_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]


def _xtime(a):
    a <<= 1
    if a & 0x100:
        a = (a ^ 0x1B) & 0xFF
    return a


def _mul(a, b):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        b >>= 1
        a = _xtime(a)
    return r & 0xFF


def _expand_key(key):
    """AES key expansion -> 轮密钥"""
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[x] for x in t]
            t[0] ^= _RCON[i // nk - 1]
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[x] for x in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return w, nr


def _add_round_key(st, rk, rnd):
    for c in range(4):
        for r in range(4):
            st[r][c] ^= rk[rnd * 4 + c][r]


def _inv_shift_rows(st):
    for r in range(1, 4):
        st[r] = st[r][-r:] + st[r][:-r]


def _inv_sub_bytes(st):
    for r in range(4):
        for c in range(4):
            st[r][c] = _ISBOX[st[r][c]]


def _inv_mix_columns(st):
    for c in range(4):
        a = [st[r][c] for r in range(4)]
        st[0][c] = _mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9)
        st[1][c] = _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13)
        st[2][c] = _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11)
        st[3][c] = _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)


def _aes_cbc_decrypt(key, iv, data):
    """AES-CBC 解密（纯 Python，宿主没装 pycryptodome 也能用）"""
    if not key or len(key) not in (16, 24, 32) or not iv or len(iv) != 16:
        return b""
    w, nr = _expand_key(key)
    out = bytearray()
    prev = list(iv)
    for off in range(0, len(data) - 15, 16):
        blk = list(data[off:off + 16])
        st = [[blk[r + 4 * c] for c in range(4)] for r in range(4)]
        _add_round_key(st, w, nr)
        for rnd in range(nr - 1, 0, -1):
            _inv_shift_rows(st)
            _inv_sub_bytes(st)
            _add_round_key(st, w, rnd)
            _inv_mix_columns(st)
        _inv_shift_rows(st)
        _inv_sub_bytes(st)
        _add_round_key(st, w, 0)
        plain = bytearray()
        for c in range(4):
            for r in range(4):
                plain.append(st[r][c] ^ prev[r + 4 * c])
        out += plain
        prev = blk
    return bytes(out)

