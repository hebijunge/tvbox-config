# -*- coding: utf-8 -*-
"""
极速追剧 - jisuzhuiju.com
自定义 PHP 站（nginx，非 MacCMS），服务端渲染 + 单独的播放解析接口，无签名。

关键结论（已实测验证）：
1. 首页 / ：卡片 .vod-card，内 <a href="/detail/{id}.html"> + <img src="封面" alt="片名封面图片">
   + p.vod-title 片名 + p.vod-subtitle 主演。
2. 分类 /type/{slug}.html（slug：dianying 电影 / dianshiju 电视剧 / dongman 动漫 / zongyi 综艺）。
   分类页为若干「榜单板块」（如电视剧页含 最热国产剧/最热日韩剧/最热欧美剧/最热港台剧，
   共约 48~96 张卡片），**站点无传统翻页参数**（?page= 无效），一次性渲染。
3. 详情 /detail/{id}.html ：
   - 结构化数据 <script type="application/ld+json"> 的 @graph 内 @type=Movie/TVSeries，
     含 name/description/image/datePublished(年份)/genre/actor/director/countryOfOrigin。
   - HTML 侧：h1.detail-title、span.tag-pill(类型)、div.meta-item>span.meta-label+span.meta-value
     （别名/主演/导演/地区/年份）。
   - 线路：button.source-tab[data-target=source-N]>线路名；对应
     div.source-panel#source-N 内 div.episode-grid > a.episode-btn[href=/vodplay/{id}-{playFrom}-{index}.html]
     （playFrom 为线路代码，index 从 1 开始；同一 panel 内 playFrom 一致）。
4. 播放（核心）：**服务端解析接口**（前端不持有原始地址）
   GET /api/play-url?vodId={id}&playFrom={code}&index={n}
   → JSON {"mode":"native","code":200,"url":"https://.../index.m3u8"}；url 即真实直链，
   实测 200 application/vnd.apple.mpegurl，可直连播放（mode 也可能为 iframe，此时 url 为网页）。
5. 搜索 /search?keyword={关键词}（**参数名是 keyword**；传 wd/name 无效）。
   搜索页卡片为 .search-item 形态（poster 锚 + 标题锚），与首页 .vod-card 不同，
   但 _parse_video_list 按 /detail/{id} 锚解析，两处通用。

T4 检修（相对原稿的改动点）：
- 原稿顶层 import requests + requests.Session：Jython 2.7 无 requests，加载即死；
  改 urllib 双路 opener（cookie 保持），桌面 UA 头每请求必带（本站无 UA 回 nginx 403）。
- 原稿 super().__init__() 零参：py2 下 TypeError，改 super(Spider, self) 守卫调用。
- 原稿 from urllib.parse import quote 单路：py2 的 quote 在 urllib 里，改双路 _q 助手。
- 原稿全部中文字面量为字节串：py2 下字节中文 in unicode 正文抛错、join 混拼抛错，
  一律 u"" 前缀；_is_bad_page 的中文判据与 alt.replace("封面图片") 是盒端整站空的真凶。
- 原稿 re.findall 带分组取集数：真 Jython 下含 emoji 正文会整体错位，改 finditer。
- 原稿 homeContent 只返分类无 list：补 list（首页卡片）；searchContent pagecount 9999/total 999999
  是假分页，改 pagecount 1/total 为实数；manualVideoCheck 改回 0；localProxy 改标准三元组空实现。
- 原稿 playerContent 取不到地址回 parse=0+空 url（闪退点）：改 parse=1+播放页/主站。
- 原稿播放串无分段：多集剧按线每线 ≤1900B（utf-8 字节）分段、同名重复。
- 原稿 ld+json 的 actor/genre 可能是 list/dict：不归一会在 _clean_html 处抛错致详情整体失败，
  改 _name_list 归一；演员写可点标签。原稿只认 @type=Movie，但本站剧集用 TVSeries，
  致剧集详情 ld+json 整体失配（类型备注恒空），改认 Movie/TVSeries/VideoObject，类型再以
  tag-pill 兜底。
- 原稿 _log 直接 print 中文：Jython 下 stdout 为 ASCII 时抛 UnicodeEncodeError，若发生在
  except 分支里会二次抛出、整个接口崩掉，改永不抛错的 _log。
- 原稿双路导入误从 urlparse 取 quote：py2 的 quote 在 urllib 里，真 Jython 下 AttributeError，
  改按版本取 quote。
- 原稿 CATEGORY_NAMES dict 迭代：py2 dict 不保序，分类顺序会乱，改 class_name/class_url 有序对。
"""
import re
import json
import time

try:
    import urllib.parse as _urlparse
    import urllib.request as _urlreq
    import http.cookiejar as _cookiejar
    from io import BytesIO as _BytesIO
    import gzip as _gzip
    _quote = _urlparse.quote
except ImportError:
    # py2 的 urlparse 没有 quote（在 urllib 里），不要从 urlparse 取 quote
    import urllib as _urllib
    import urllib2 as _urlreq
    import cookielib as _cookiejar
    from StringIO import StringIO as _BytesIO
    import gzip as _gzip
    _quote = _urllib.quote

try:
    from base.spider import Spider
except ImportError:
    class Spider:
        def __init__(self):
            pass


def _txt(s):
    if s is None:
        return u""
    if isinstance(s, str):
        try:
            return s.decode("utf-8")
        except Exception:
            return s
    if isinstance(s, (int, float)):
        return u"%s" % s
    try:
        return u"%s" % s
    except Exception:
        return u""


def _blen(s):
    if isinstance(s, bytes):
        return len(s)
    try:
        return len(s.encode("utf-8"))
    except Exception:
        return len(s)


def _q(s):
    if s is None:
        return ""
    if isinstance(s, bytes):
        return _quote(s)
    try:
        return _quote(s.encode("utf-8"))
    except Exception:
        return _quote(s)


def _decode(raw):
    if raw is None:
        return u""
    if isinstance(raw, bytes):
        try:
            return raw.decode("utf-8")
        except Exception:
            try:
                return raw.decode("gbk")
            except Exception:
                return raw.decode("utf-8", "ignore")
    return raw


def _gunzip(raw):
    try:
        gz = _gzip.GzipFile(fileobj=_BytesIO(raw))
        return gz.read()
    except Exception:
        pass
    try:
        import zlib
        d = zlib.decompressobj(31)
        return d.decompress(raw)
    except Exception:
        return raw


def _name_list(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        res = []
        for it in v:
            if isinstance(it, dict):
                n = _txt(it.get("name", ""))
                if n:
                    res.append(n)
            elif it:
                res.append(_txt(it))
        return res
    if isinstance(v, dict):
        n = _txt(v.get("name", ""))
        return [n] if n else []
    s = _txt(v)
    if not s:
        return []
    parts = re.split(u"[,，、]", s)
    return [p.strip() for p in parts if p.strip()]


def _tags(names):
    return u",".join(u'[a=cr:{"name":"%s"}/]%s[/a]' % (n, n) for n in names)


class Spider(Spider):
    # ==================== 基础配置 ====================
    name = u"极速追剧"
    base_url = "https://jisuzhuiju.com"
    site_url = "https://jisuzhuiju.com"

    searchable = 1
    quickSearch = 1
    filterable = 1
    changeable = 1

    class_name = [u"电影", u"电视剧", u"动漫", u"综艺"]
    class_url = ["dianying", "dianshiju", "dongman", "zongyi"]
    CATEGORY_NAMES = {
        "dianying": u"电影",
        "dianshiju": u"电视剧",
        "dongman": u"动漫",
        "zongyi": u"综艺",
    }

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": "https://jisuzhuiju.com/",
        "Connection": "keep-alive",
    }

    play_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://jisuzhuiju.com/",
        "Accept": "*/*",
    }

    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self._opener = _urlreq.build_opener(
            _urlreq.HTTPCookieProcessor(_cookiejar.CookieJar()))
        self._play_cache = {}
        self._cache_ttl = 1800
        self._last_req_time = 0
        self._min_req_interval = 0.8

    # ==================== 工具方法 ====================
    def _log(self, msg):
        # _log 绝不能抛错：Jython 下 stdout 为 ASCII 时 print 中文 unicode 会抛
        # UnicodeEncodeError，若发生在 except 分支里会二次抛出、整个接口崩掉。
        try:
            text = u"[%s] %s" % (self.name, _txt(msg))
        except Exception:
            return
        try:
            print(text)
        except Exception:
            try:
                import sys
                sys.stdout.write(text.encode("utf-8") + b"\n")
            except Exception:
                pass

    def _clean_html(self, text):
        if not text:
            return u""
        text = _txt(text)
        text = re.sub(u"<br\\s*/?>", u" ", text)
        text = re.sub(u"<[^>]+>", u"", text)
        text = text.replace(u"&nbsp;", u" ").replace(u"&amp;", u"&")
        text = text.replace(u"&quot;", u'"').replace(u"&#39;", u"'")
        text = text.replace(u"&lt;", u"<").replace(u"&gt;", u">")
        text = re.sub(u"\\s+", u" ", text).strip()
        return text

    def _fix_pic(self, pic):
        if not pic:
            return u""
        pic = _txt(pic).strip()
        if pic.startswith(u"//"):
            return u"https:" + pic
        if pic.startswith(u"/"):
            return self.base_url + pic
        return pic

    # ==================== 请求基础 ====================
    def _apply_req_delay(self):
        now = time.time()
        elapsed = now - self._last_req_time
        if 0 < elapsed < self._min_req_interval:
            time.sleep(self._min_req_interval - elapsed)
        self._last_req_time = time.time()

    def _http_get(self, url, headers=None, timeout=12):
        """返回 (status, raw_bytes)；失败返回 (0, b"")。HTTPError 也带回 body。"""
        self._apply_req_delay()
        req = _urlreq.Request(url)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            resp = self._opener.open(req, timeout=timeout)
            raw = resp.read()
            status = 200
            try:
                status = resp.getcode()
            except Exception:
                pass
        except Exception as e:
            try:
                raw = e.read()
            except Exception:
                raw = getattr(e, "partial", b"") or b""
            status = getattr(e, "code", 0) or 0
            if not raw:
                return 0, b""
        if isinstance(raw, bytes) and raw[:2] == b"\x1f\x8b":
            raw = _gunzip(raw)
        return status, raw

    def _is_bad_page(self, html):
        if not html:
            return True
        if u"404 - 页面没找到" in html or u"System Error" in html:
            return True
        return False

    def _get(self, url, max_retry=2, timeout=12):
        for attempt in range(max_retry):
            status, raw = self._http_get(url, headers=self.headers, timeout=timeout)
            if status == 0 or not raw:
                self._log(u"请求失败(%s)，重试 %s" % (status, url))
                if attempt < max_retry - 1:
                    time.sleep(1 + attempt)
                    continue
                return u""
            html = _decode(raw)
            if self._is_bad_page(html):
                self._log(u"页面异常(%s)，重试 %s" % (status, url))
                if attempt < max_retry - 1:
                    time.sleep(1 + attempt)
                    continue
                return u""
            return html
        return u""

    # ==================== 列表解析 ====================
    def _parse_video_list(self, html):
        """解析 /detail/{id} 锚卡片（首页 .vod-card / 搜索 .search-item 通用）"""
        videos = []
        if not html:
            return videos
        for m in re.finditer(u'<a[^>]*href="(/detail/(\\d+)\\.html)"[^>]*>(.*?)</a>', html, re.DOTALL):
            vod_id = m.group(2)
            block = m.group(3)
            im = re.search(u'<img[^>]*src="([^"]+)"[^>]*alt="([^"]*)"', block)
            if not im:
                im = re.search(u'<img[^>]*alt="([^"]*)"[^>]*src="([^"]+)"', block)
                if im:
                    alt, pic = im.group(1), im.group(2)
                else:
                    continue
            else:
                pic, alt = im.group(1), im.group(2)
            title = alt.replace(u"封面图片", u"").strip()
            tm = re.search(u'class="vod-title[^"]*"[^>]*>([^<]*)<', block)
            if tm and tm.group(1).strip():
                title = tm.group(1).strip()
            sm = re.search(u'class="vod-subtitle[^"]*"[^>]*>([^<]*)<', block)
            note = sm.group(1).strip() if sm else u""
            if not title:
                continue
            videos.append({
                "vod_id": vod_id,
                "vod_name": title,
                "vod_pic": self._fix_pic(pic),
                "vod_remarks": note,
            })
        # 去重（同一 id 多板块出现）
        seen = set()
        dedup = []
        for v in videos:
            if v["vod_id"] in seen:
                continue
            seen.add(v["vod_id"])
            dedup.append(v)
        return dedup

    # ==================== 播放源解析（详情页） ====================
    def _parse_play_sources(self, html, vod_id):
        """线路 source-tab / source-panel 一一对应；集数 a.episode-btn"""
        sources = []
        if not html:
            return sources
        # 线路名按 data-target 顺序
        tab_map = {}
        for m in re.finditer(u'data-target="(source-\\d+)"[^>]*>([^<]*)<', html):
            tab_map[m.group(1)] = self._clean_html(m.group(2))
        pos_list = [(m.start(), m.group(1)) for m in
                    re.finditer(u'<div[^>]*class="source-panel"[^>]*id="(source-\\d+)"', html)]
        positions = pos_list
        for k, (pos, pid) in enumerate(positions):
            end = positions[k + 1][0] if k + 1 < len(positions) else len(html)
            body = html[pos:end]
            eps = []
            for em in re.finditer(
                    u'href="/vodplay/%s-([A-Za-z0-9]+)-(\\d+)\\.html"[^>]*>([^<]*)</a>' % re.escape(_txt(vod_id)),
                    body, re.DOTALL):
                eps.append((em.group(1), em.group(2), em.group(3)))
            if not eps:
                continue
            play_from = eps[0][0]
            name = tab_map.get(pid, u"线路%s" % (k + 1))
            ep_list = []
            for _pf, index, title in sorted(eps, key=lambda x: int(x[1])):
                ep_name = self._clean_html(title) or (u"第%s集" % index)
                ep_list.append({"name": ep_name, "link": "%s-%s-%s" % (vod_id, play_from, index)})
            if ep_list:
                sources.append({"source_name": name, "episodes": ep_list})
        return sources

    def _split_play(self, from_name, ep_pairs):
        """播放串按线每线 ≤1900B（utf-8 字节）分段、同名重复。"""
        lines = []
        cur = []
        cur_len = 0
        for name, link in ep_pairs:
            seg = u"%s$%s" % (name, link)
            seg_len = _blen(seg) + (1 if cur else 0)
            if cur and cur_len + seg_len > 1900:
                lines.append(u"#".join(cur))
                cur = [seg]
                cur_len = _blen(seg)
            else:
                cur.append(seg)
                cur_len += seg_len
        if cur:
            lines.append(u"#".join(cur))
        return [(from_name, l) for l in lines]

    # ==================== 播放地址解析 ====================
    def _get_play_url(self, vod_id, play_from, index):
        cache_key = "%s-%s-%s" % (vod_id, play_from, index)
        now = time.time()
        if cache_key in self._play_cache:
            url, ts = self._play_cache[cache_key]
            if now - ts < self._cache_ttl:
                return url
        api = "%s/api/play-url?vodId=%s&playFrom=%s&index=%s" % (
            self.base_url, _q(str(vod_id)), _q(str(play_from)), _q(str(index)))
        try:
            status, raw = self._http_get(api, headers=self.headers, timeout=12)
            if status == 0 or not raw:
                return ""
            data = json.loads(_decode(raw))
            url = _txt(data.get("url") or "").strip()
            if url:
                self._log(u"播放直链: %s" % url[:90])
                self._play_cache[cache_key] = (url, now)
                return url
            self._log(u"接口无播放地址: %s" % _txt(data)[:120])
        except Exception as e:
            self._log(u"获取播放地址异常: %s" % e)
        return ""

    # ==================== TVBox 核心方法 ====================
    def init(self, extend=''):
        self._log(u"初始化完成")

    def homeContent(self, filter=None):
        classes = [{"type_id": tid, "type_name": name}
                   for tid, name in zip(self.class_url, self.class_name)]
        lst = []
        try:
            lst = self.homeVideoContent().get("list", [])
        except Exception as e:
            self._log(u"homeVideoContent异常: %s" % e)
            lst = []
        return {"class": classes, "list": lst, "filters": {}}

    def homeVideoContent(self):
        try:
            html = self._get(self.base_url, max_retry=2)
            if not html:
                return {"list": []}
            videos = self._parse_video_list(html)
            return {"list": videos[:30]}
        except Exception as e:
            self._log(u"homeVideoContent异常: %s" % e)
            return {"list": []}

    def categoryContent(self, tid, pg, filter=False, content=None):
        try:
            pg = max(1, int(pg or 1))
            if str(tid) not in self.CATEGORY_NAMES:
                return {"list": [], "page": pg, "pagecount": 1, "limit": 60, "total": 0}
            # 站点无翻页参数，仅在首页返回数据
            if pg > 1:
                return {"list": [], "page": pg, "pagecount": 1, "limit": 60, "total": 0}
            url = "%s/type/%s.html" % (self.base_url, tid)
            self._log(u"分类请求: " + url)
            html = self._get(url)
            if not html:
                return {"list": [], "page": pg, "pagecount": 1, "limit": 60, "total": 0}
            videos = self._parse_video_list(html)
            return {
                "list": videos,
                "page": pg,
                "pagecount": 1,
                "limit": 60,
                "total": len(videos),
            }
        except Exception as e:
            self._log(u"categoryContent异常: %s" % e)
            return {"list": [], "page": pg, "pagecount": 1, "limit": 60, "total": 0}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            try:
                pg = max(1, int(pg or 1))
            except (TypeError, ValueError):
                pg = 1
            keyword = _txt(key or "").strip()
            if not keyword:
                return {"page": pg, "pagecount": 1, "limit": 0, "total": 0, "list": []}
            url = "%s/search?keyword=%s" % (self.base_url, _q(keyword))
            self._log(u"搜索请求: %s quick=%s" % (url, quick))
            html = self._get(url)
            if not html:
                return {"list": [], "page": pg, "pagecount": 1, "limit": 30, "total": 0}
            videos = self._parse_video_list(html)
            if not quick:
                key_lower = keyword.lower()

                def _score(v):
                    name = v.get('vod_name', '').lower()
                    if name == key_lower:
                        return 0
                    if name.startswith(key_lower):
                        return 1
                    if key_lower in name:
                        return 2
                    return 3
                videos = sorted(videos, key=_score)
            return {
                "list": videos,
                "page": pg,
                "pagecount": 1,
                "limit": 30,
                "total": len(videos),
            }
        except Exception as e:
            self._log(u"searchContent异常: %s" % e)
            return {"list": [], "page": pg, "pagecount": 1, "limit": 30, "total": 0}

    def detailContent(self, ids):
        try:
            if isinstance(ids, dict):
                vod_id = _txt(ids.get("vod_id") or ids.get("id") or "")
            elif isinstance(ids, (list, tuple)):
                vod_id = _txt(ids[0]) if ids else u""
            else:
                vod_id = _txt(ids)
            if not vod_id:
                return {"list": []}
            url = "%s/detail/%s.html" % (self.base_url, vod_id)
            self._log(u"详情请求: " + url)
            html = self._get(url)
            if not html:
                return {"list": []}

            vod_name = u""
            vod_pic = u""
            vod_year = vod_area = vod_actor = vod_director = vod_content = u""
            vod_remarks = u""

            # ld+json @graph 内的 Movie
            m = re.search(u'<script type="application/ld\\+json">(.*?)</script>', html, re.DOTALL)
            if m:
                try:
                    data = json.loads(m.group(1).strip())
                    graph = data.get("@graph", []) if isinstance(data, dict) else []
                    movie = None
                    for obj in graph:
                        if isinstance(obj, dict) and obj.get("@type") in ("Movie", "TVSeries", "VideoObject"):
                            movie = obj
                            break
                    if not movie and isinstance(data, dict) and data.get("@type") in ("Movie", "TVSeries", "VideoObject"):
                        movie = data
                    if movie:
                        vod_name = _txt(movie.get("name", ""))
                        vod_pic = self._fix_pic(movie.get("image", ""))
                        vod_year = _txt(movie.get("datePublished", ""))[:4]
                        actor_names = _name_list(movie.get("actor", ""))
                        vod_actor = _tags(actor_names)
                        vod_director = u"，".join(_name_list(movie.get("director", "")))
                        genre_names = _name_list(movie.get("genre", ""))
                        vod_remarks = u"，".join(genre_names)
                        vod_content = self._clean_html(movie.get("description", ""))
                        coo = movie.get("countryOfOrigin", {})
                        if isinstance(coo, dict):
                            vod_area = _txt(coo.get("name", ""))
                        elif coo:
                            vod_area = _txt(coo)
                except Exception as e:
                    self._log(u"ld+json 解析失败: %s" % e)

            # HTML 侧兜底
            if not vod_name:
                tm = re.search(u'<h1[^>]*class="[^"]*detail-title[^"]*"[^>]*>([^<]*)<', html)
                if tm:
                    vod_name = self._clean_html(tm.group(1))
            if not vod_name:
                tm = re.search(u'<title>《?([^》<]*)》?', html)
                if tm:
                    vod_name = self._clean_html(tm.group(1))
            if not vod_pic:
                pm = re.search(u'<img[^>]*src="([^"]+)"[^>]*alt="[^"]*封面', html)
                if pm:
                    vod_pic = self._fix_pic(pm.group(1))

            def _meta(label):
                mm = re.search(u'<span class="meta-label">\\s*%s\\s*</span>\\s*<span class="meta-value">(.*?)</span>' % re.escape(label), html, re.DOTALL)
                return self._clean_html(mm.group(1)) if mm else u""
            vod_actor = vod_actor or _tags(_name_list(_meta(u"主演：")))
            vod_director = vod_director or _meta(u"导演：")
            if not vod_remarks:
                pills = [self._clean_html(t) for t in
                         re.findall(u'<span[^>]*class="[^"]*tag-pill[^"]*"[^>]*>([^<]*)</span>', html)]
                pills = [p for p in pills if p]
                if pills:
                    vod_remarks = u"，".join(pills)
            vod_year = vod_year or _meta(u"年份：")
            vod_area = vod_area or _meta(u"地区：")
            if not vod_content:
                dm = re.search(u'<meta name="description" content="([^"]*)"', html)
                if dm:
                    vod_content = self._clean_html(dm.group(1))

            sources = self._parse_play_sources(html, vod_id)
            if not sources:
                self._log(u"未能解析到播放源")
                return {"list": []}

            from_list = []
            url_list = []
            for src in sources:
                ep_pairs = [(ep["name"], ep["link"]) for ep in src["episodes"]]
                for from_name, line in self._split_play(src["source_name"], ep_pairs):
                    from_list.append(from_name)
                    url_list.append(line)

            video = {
                "vod_id": vod_id,
                "vod_name": vod_name or u"未知",
                "vod_pic": vod_pic,
                "vod_year": vod_year,
                "vod_area": vod_area,
                "vod_actor": vod_actor,
                "vod_director": vod_director,
                "vod_content": vod_content,
                "vod_remarks": vod_remarks,
                "vod_play_from": "$$$".join(from_list),
                "vod_play_url": "$$$".join(url_list),
            }
            self._log(u"详情解析成功: %s 线路: %s" % (video["vod_name"], "$$$".join(from_list)))
            return {"list": [video]}
        except Exception as e:
            self._log(u"detailContent异常: %s" % e)
            return {"list": []}

    def playerContent(self, flag, id, vipFlags=None):
        try:
            raw = id
            if isinstance(raw, dict):
                raw = raw.get("url") or raw.get("id") or ""
            elif isinstance(raw, (list, tuple)):
                raw = raw[0] if raw else ""
            s = _txt(raw).strip()
            if u"$" in s:
                s = s.rsplit(u"$", 1)[1].strip()
            parts = s.split("-")
            if len(parts) < 3:
                return {"parse": 1, "url": self.base_url, "header": ""}
            vod_id, play_from, index = parts[0], parts[1], parts[2]
            play_url = self._get_play_url(vod_id, play_from, index)
            if not play_url:
                return {"parse": 1, "url": "%s/vodplay/%s-%s-%s.html" % (self.base_url, vod_id, play_from, index), "header": ""}
            is_direct = bool(re.search(u"\\.(m3u8|mp4|flv|ts|mkv)([?#&]|$)", play_url, re.I))
            if is_direct:
                return {"parse": 0, "url": play_url, "header": dict(self.play_headers)}
            # 非直链（如 iframe 网页）
            return {"parse": 1, "url": play_url, "header": ""}
        except Exception as e:
            self._log(u"playerContent异常: %s" % e)
            return {"parse": 1, "url": self.base_url, "header": ""}

    def getName(self):
        return self.name

    def isVideoFormat(self, url):
        try:
            return bool(re.search(u"\\.(m3u8|mp4|flv|ts|mkv)([?#&]|$)", _txt(url), re.I))
        except Exception:
            return False

    def manualVideoCheck(self):
        return 0

    def destroy(self):
        pass

    def localProxy(self, param):
        return [200, "text/plain", ""]
