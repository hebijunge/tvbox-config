# -*- coding: utf-8 -*-
"""
牛牛28短剧 (28dj01.com / 鼎诚28短剧) - T4 检修版
就地修复自原稿(422行),保留原稿结构与线路逻辑,主要修正:
- 顶层 urllib.parse/requests/bs4 会在 Jython 2.7 盒端加载死 -> 全部改 urllib 正则解析
- 详情解析跟不上现模板:简介不在 module-info-introduction,而在
  video-info-content vod_content 的 <span> 里;剧集不在 module-tab-content,
  而在 module-player-list 的 glist 块里(原稿详情恒空/线路错)
- player_aaaa 正则 [^}]+ 会被内层 vod_data 的 } 截断,url 恒取不到
  -> 改按 } 后接 script 结束标签兜底整段取 JSON
- 中文搜索不 quote,在 py2 下直接报 ascii 编码错 -> 先转 utf-8 字节再 quote
- 分类 pagecount 原稿恒 pg+1(幽灵下一页) -> 改取"尾页"链接,无尾页才取最大页码
- 多集按 <=1900B 分段,防 vod_play_url 整串 2048 截断
- 搜索/vodshow 站方有验证码门禁(实测任何访客都返"系统安全验证"页):
  搜索命中门禁返回空列表不崩;筛选走 vodshow 命中门禁时回退到无筛选
  vodtype 列表,保证筛选页不空白(筛选本身不生效,属站方门禁所致)
- 正常卡图:本次只说检修,没说用大图,不加任何 style 大图
本版(播放修复)追加:
- 盒端 OK影视/Jython 2.7 的 urllib2 不接受 unicode 的 URL 与请求头(抛
  TypeError 并被 except 吞掉),表现为首页能显示、分类/详情/播放却取不到内容。
  已新增 _b() helper,在 _fetch 这个请求唯一收口把 URL 与头名/头值 encode 成
  bytes(py3 下 no-op)。这是本次"播放不了"的核心修复。
- parse:0 直链增加媒体门禁 _probe_media():实测首个 4KB 是否 #EXTM3U / ftyp /
  视频 Content-Type,通过才返回直链。站点部分老片挂在已失效 CDN 域名上,
  探活不过不冒充直链,回退 parse=1 让壳子嗅探播放页。
- isVideoFormat 直链判定容忍 ?query/#fragment;无代理时 localProxy 返回 []。
"""
import re
import json

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def getName(self):
            return ""
        def init(self, extend=""):
            pass
        def homeContent(self, filter=None):
            return {}
        def homeVideoContent(self):
            return {}
        def categoryContent(self, tid, pg, filter=None, extend=None):
            return {}
        def detailContent(self, ids):
            return {}
        def searchContent(self, key, quick=False, pg="1"):
            return {}
        def playerContent(self, flag, id, vipFlags=None):
            return {}
        def localProxy(self, param):
            return [404, "text/plain", ""]

try:
    import urllib2 as _urlmod
    import urllib as _quotemod
    _PY2 = True
except Exception:
    import urllib.request as _urlmod
    import urllib.parse as _quotemod
    _PY2 = False

try:
    from html import unescape as _html_unescape
except Exception:
    _html_unescape = None
try:
    from HTMLParser import HTMLParser as _HP
except Exception:
    try:
        from html.parser import HTMLParser as _HP
    except Exception:
        _HP = None

try:
    _STR = basestring
except Exception:
    _STR = str

try:
    _UNI = unicode
except Exception:
    _UNI = str


def _b(x):
    # 盒端 Jython 2.7 的 urllib2 只接受 bytes 的 URL 与请求头:
    # 传 unicode 会抛 TypeError(cannot make memory view...)并被调用处
    # 的 except 吞掉,表现为分类/详情/播放页全部取不到内容、点播即失败。
    # py3 下本函数是 no-op。
    if not _PY2:
        return x
    try:
        if isinstance(x, _UNI):
            return x.encode("utf-8")
    except Exception:
        pass
    return x


def _txt(x):
    if x is None:
        return ""
    if isinstance(x, _STR):
        try:
            return unicode(x) if _PY2 else x
        except Exception:
            pass
        try:
            return x.decode("utf-8") if _PY2 else x
        except Exception:
            return ""
    try:
        return unicode(str(x), "utf-8") if _PY2 else str(x)
    except Exception:
        return ""


def _unescape_once(s):
    # 单次解码,禁止双重解码(双重解码是简介乱码的常见来源):
    # &amp;lt; 只能解成 &lt;,不能再解成 < ;逐个实体单遍替换,新生成的
    # 实体不再参与本轮替换。py3 优先用 html.unescape(本身就是单遍)。
    s = _txt(s)
    if not s:
        return ""
    if _html_unescape is not None:
        try:
            return _html_unescape(s)
        except Exception:
            pass
    if _HP is not None:
        try:
            return _HP().unescape(s)
        except Exception:
            pass
    _ent = {"amp": "&", "lt": "<", "gt": ">", "quot": '"',
            "apos": "'", "nbsp": " "}

    def _repl(m):
        body = m.group(1)
        if body in _ent:
            return _ent[body]
        if body.startswith("#x") or body.startswith("#X"):
            try:
                return unichr(int(body[2:], 16)) if _PY2 else chr(int(body[2:], 16))
            except Exception:
                return m.group(0)
        if body.startswith("#"):
            try:
                return unichr(int(body[1:])) if _PY2 else chr(int(body[1:]))
            except Exception:
                return m.group(0)
        return m.group(0)

    return re.sub(r"&(#x[0-9a-fA-F]+|#\d+|[a-zA-Z]+);", _repl, s)


def _clean_text(raw):
    # 先 strip 标签,再单次 unescape,最后压空白
    s = _txt(raw)
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    s = _unescape_once(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


# 繁 -> 简对照(站内标题多为繁体,展示一律简体;每对恰好 2 字,缺失的原样保留)
_TRAD_SIMP_PAIRS = (
    u"誰谁 與与 爭争 鋒锋 窮穷 兒儿 襲袭 隱隐 龍龙 讓让 淵渊 無无 雙双 記记 "
    u"極极 養养 開开 局局 億亿 錢钱 飛飞 藍蓝 著着 鑽钻 門门 親亲 黑黑 暗暗 "
    u"風风 婿婿 替替 誘诱 惑惑 後后 歸归 當当 閃闪 換换 嬌娇 欺欺 夜夜 訪访 "
    u"聽听 說说 慘惨 這这 殺杀 豬猪 請请 真真 股股 漫漫 萌萌 寶宝 線线 裁裁 "
    u"裝装 錯错 付付 啟启 壇坛 健健 將将 騰腾 離离 預预 剛刚 學学 竟竟 冰冰 "
    u"刷刷 還还 污污 蔑蔑 離离 簽签 聖圣 發发 現现 魔魔 帝帝 醫医 在在 君君 "
    u"諸诸 赴赴 死死 版版 至至 尊尊 武武 聖圣 蒼苍 來来 混混 沌沌 劍剑 囚囚 "
    u"島岛 強强 湮湮 萬万 道道 殿殿 練练 氣气 期期 傳传 絕绝 現现 代代 皇皇 "
    u"復复 穿穿 網网 購购 后后 重重 零零 深深 救救 蘇苏 踢踢 鋒锋 靈灵 龜龟 "
    u"狀状 考考 舉举 朕朕 傻傻 民民 間间 筆笔 仙仙 致致 富富 帶带 種种 黃黄 "
    u"金金 橘橘 歲岁 勝胜 者者 為为 八八 建建 商商 業业 判判 官官 都都 抓抓 "
    u"詭诡 獎奖 拯拯 農农 空空 間间 歲岁 絕绝 係系 麼么 點点 頭头 會会 學学 "
    u"對对 過过 還还 邊边 進进 遠远 還还 辦办 辦办 讓让 證证 劇剧 來来 學学 "
    u"個个 們们 樣样 麼么 過过 對对 還还 邊边 進进 遠远 讓让 會会 頭头 點点"
)
_TRAD2SIMP = {}
for _pair in _TRAD_SIMP_PAIRS.split():
    if len(_pair) == 2:
        _TRAD2SIMP[_pair[0]] = _pair[1]


def _simp(s):
    s = _txt(s)
    if not s:
        return ""
    try:
        return u"".join(_TRAD2SIMP.get(ch, ch) for ch in s)
    except Exception:
        return s


def _quote(s):
    s = _txt(s)
    if _PY2:
        try:
            return _quotemod.quote(s.encode("utf-8"))
        except Exception:
            return _quotemod.quote(s)
    return _quotemod.quote(s)


def _tag(name):
    name = _simp(_txt(name)).strip()
    if not name or name in (u"未知",):
        return ""
    return u'[a=cr:{"name":"' + name + u'"}/]' + name + u"[/a]"


class Spider(BaseSpider):
    def __init__(self):
        self.host = "https://28dj01.com"
        self.base_url = "https://28dj01.com"
        self.ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/120.0.0.0 Safari/537.36")
        self.headers = {
            "User-Agent": self.ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": "https://28dj01.com/",
        }
        # 原稿 6 分类与站内导航逐项一致;vodtype 6~19/21+ 实测均为
        # "您没有权限访问此数据"页,无隐藏分类可补,不凭空编造
        self.CLASS_MAP = {
            "1": u"穿越重生",
            "2": u"都市情爱",
            "3": u"复仇爽剧",
            "4": u"玄幻武侠",
            "5": u"奇幻恐怖",
            "20": u"其它短剧",
        }

    def getName(self):
        return u"牛牛28短剧"

    def init(self, extend=""):
        # 壳端可能以字符串/字典/JSON 传 extend;本站点无需额外参数,
        # 这里只做规范化留存,不发请求,保持 init 轻量。
        try:
            if extend is None:
                self.extend = ""
            elif isinstance(extend, _STR):
                self.extend = _txt(extend)
            elif isinstance(extend, dict):
                self.extend = json.dumps(extend, ensure_ascii=False)
            else:
                self.extend = _txt(str(extend))
        except Exception:
            self.extend = ""

    def _fetch(self, url):
        try:
            # 请求唯一收口:URL 与请求头统一转 bytes(盒端 Jython 硬约束)
            headers = {}
            for _hk, _hv in self.headers.items():
                headers[_b(_hk)] = _b(_hv)
            req = _urlmod.Request(_b(url), headers=headers)
            resp = _urlmod.urlopen(req, timeout=12)
            try:
                raw = resp.read()
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
            if isinstance(raw, bytes):
                try:
                    return raw.decode("utf-8")
                except Exception:
                    return raw.decode("utf-8", "ignore")
            return raw
        except Exception:
            return ""

    def _is_verify_page(self, html):
        return (not html) or (u"系统安全验证" in html) or (u"verify_check" in html)

    def _fix_pic(self, url):
        url = _txt(url).strip()
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("http"):
            return url
        if url.startswith("/"):
            return self.base_url + url
        return self.base_url + "/" + url

    def _is_direct_url(self, url):
        # 直链判定:先去掉 ?query / #fragment 再比扩展名,
        # 防止 m3u8/mp4 后面挂了参数时被误判成非直链而回退 parse=1
        u = _txt(url).strip()
        if not u:
            return False
        u = u.split("#", 1)[0].split("?", 1)[0].lower()
        return u.endswith(".m3u8") or u.endswith(".mp4")

    def _probe_media(self, url):
        # parse:0 媒体门禁:实测首个 4KB,确认为 HLS 清单或视频流才允许直链播放。
        # 站点部分老片挂在已失效的 CDN 域名上,不加这道门禁会把死链冒充直链交给壳子。
        u = _txt(url).strip()
        if not u.startswith("http://") and not u.startswith("https://"):
            return ""
        try:
            hd = {}
            for _hk, _hv in self.headers.items():
                hd[_b(_hk)] = _b(_hv)
            hd[_b("Range")] = _b("bytes=0-4095")
            req = _urlmod.Request(_b(u), headers=hd)
            resp = _urlmod.urlopen(req, timeout=10)
            try:
                data = resp.read(4096)
                ctype = ""
                try:
                    ctype = (resp.headers.get("Content-Type") or "").lower()
                except Exception:
                    ctype = ""
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
            if b"#EXTM3U" in data or b"ftyp" in data[:32]:
                return u
            for kw in ("mpegurl", "vnd.apple", "video/", "x-flv", "mpegts", "mp2t"):
                if kw in ctype:
                    return u
            return ""
        except Exception:
            return ""

    def _parse_cards(self, html):
        # 正则解析,替代原稿 bs4:以 /voddetail/{id}/ 链接为锚点去重
        cards = []
        seen = set()
        if not html:
            return cards
        for m in re.finditer(r'<a[^>]*?href="/voddetail/(\d+)/"[^>]*?>', html):
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            seg = html[m.start():m.start() + 3000]
            tm = re.search(r'title="([^"]+)"', html[m.start():m.start() + 200])
            title = _simp(_unescape_once(tm.group(1))) if tm else ""
            if not title:
                nm = re.search(r'<a[^>]*?href="/voddetail/' + vid + r'/"[^>]*?>([^<]+)</a>', seg)
                title = _simp(_clean_text(nm.group(1))) if nm else ""
            pic = ""
            im = re.search(r'<img[^>]*?\sdata-src="([^"]+)"', seg)
            if im:
                pic = self._fix_pic(im.group(1))
            if not pic:
                im2 = re.search(r'<img[^>]*?\ssrc="(https?://[^"]+)"', seg)
                if im2 and "zanwupic" not in im2.group(1):
                    pic = im2.group(1)
            rm = re.search(r'<div class="module-item-text">([^<]*)</div>', seg)
            remarks = _simp(_clean_text(rm.group(1))) if rm else ""
            if title:
                cards.append({"vod_id": vid, "vod_name": title,
                              "vod_pic": pic, "vod_remarks": remarks})
        return cards

    def _filters(self):
        area = [{"n": u"全部", "v": ""}, {"n": u"内地", "v": u"内地"}]
        year = [{"n": u"全部", "v": ""}, {"n": u"2025", "v": "2025"},
                {"n": u"2024", "v": "2024"}]
        out = {}
        for tid in self.CLASS_MAP:
            out[tid] = [{"key": "area", "name": u"地区", "value": area},
                        {"key": "year", "name": u"年份", "value": year}]
        return out

    def homeContent(self, filter=None):
        result = {"class": [], "list": [], "filters": self._filters()}
        for cid in ["1", "2", "3", "4", "5", "20"]:
            result["class"].append({"type_id": cid, "type_name": self.CLASS_MAP[cid]})
        html = self._fetch(self.base_url + "/")
        if html and not self._is_verify_page(html):
            result["list"] = self._parse_cards(html)[:30]
        if not result["list"]:
            # 首页不阻塞:首个分类第一页补推荐
            cat = self.categoryContent("1", "1")
            result["list"] = cat.get("list", [])[:30]
        return result

    def homeVideoContent(self):
        return self.homeContent()

    def _pagecount(self, html, tid, pg):
        # 先取"尾页"链接(最准),无尾页取最大页码,都没有则返回当前页(不造幽灵下一页)
        # 注意:Jython 下含中文的正则必须用 unicode 模式,否则与 unicode 正文拼接报 ascii 解码错
        if not html:
            return pg
        tid = _txt(tid)
        tail = re.search(u'href="/vodtype/' + tid + u'-(\\d+)/"[^>]*title="尾页"', html)
        if tail:
            try:
                return max(pg, int(tail.group(1)))
            except Exception:
                pass
        nums = []
        for mm in re.finditer(u'/vodtype/' + tid + u'-(\\d+)/', html):
            try:
                nums.append(int(mm.group(1)))
            except Exception:
                pass
        if nums:
            return max(pg, max(nums))
        return pg

    def categoryContent(self, tid, pg, filter=None, extend=None):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        tid = _txt(tid).strip()
        result = {"list": [], "page": pg, "pagecount": pg, "limit": 20, "total": 0}
        ext = None
        if isinstance(extend, dict):
            ext = extend
        elif isinstance(filter, dict):
            ext = filter
        area = ""
        year = ""
        if ext:
            area = _txt(ext.get("area", "")).strip() if ext.get("area") else ""
            year = _txt(ext.get("year", "")).strip() if ext.get("year") else ""
        html = ""
        if area or year:
            # vodshow 12 段:tid-area-空*9-year,站方实测有验证码门禁
            parts = [tid, _quote(area) if area else "", "", "", "", "",
                     "", "", "", "", "", year]
            url = self.base_url + "/vodshow/" + "-".join(parts) + "/"
            html = self._fetch(url)
            if self._is_verify_page(html):
                # 门禁时回退无筛选列表,筛选页不空白(筛选不生效属站方门禁)
                html = ""
        if not html:
            html = self._fetch(self.base_url + "/vodtype/" + tid + "-" + str(pg) + "/")
        if not html or self._is_verify_page(html):
            return result
        items = self._parse_cards(html)
        result["list"] = items
        result["pagecount"] = self._pagecount(html, tid, pg)
        result["limit"] = len(items) if items else 20
        result["total"] = len(items) * result["pagecount"] if result["pagecount"] > 1 else len(items)
        return result

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            raw = ids[0] if ids else ""
        else:
            raw = ids
        m = re.search(r"(\d+)", _txt(raw))
        if not m:
            return {"list": []}
        vod_id = m.group(1)
        result = {"list": []}
        html = self._fetch(self.base_url + "/voddetail/" + vod_id + "/")
        if not html or self._is_verify_page(html):
            return result

        tm = re.search(r'<h1 class="page-title">([^<]+)</h1>', html)
        title = _simp(_clean_text(tm.group(1))) if tm else ""

        pic = ""
        pm = re.search(r'<div class="module-item-pic">(.*?)</div>\s*</div>', html, re.S)
        if pm:
            im = re.search(r'<img[^>]*?\sdata-src="([^"]+)"', pm.group(1))
            if im:
                pic = self._fix_pic(im.group(1))
        if not pic:
            og = re.search(r'<meta[^>]*?property="og:image"[^>]*?content="([^"]+)"', html)
            if og:
                pic = self._fix_pic(og.group(1))

        # 简介:先取 vod_content 的 <span> 原文,再 strip 标签、单次 unescape
        content = ""
        cm = re.search(r'vod_content">\s*<span>(.*?)</span>', html, re.S)
        if cm:
            content = _simp(_clean_text(cm.group(1)))
        if content in (u"收起",):
            content = ""

        # 元数据:video-info-items 块,标题与值成对出现
        actor_names = []
        director_names = []
        year = ""
        remarks = ""
        for block in re.finditer(r'<div class="video-info-items">(.*?)</div>\s*</div>', html, re.S):
            seg = block.group(1)
            kt = re.search(r'video-info-itemtitle">([^<]+)</span>', seg)
            if not kt:
                continue
            key = _clean_text(kt.group(1))
            names = [_simp(_clean_text(x)) for x in re.findall(r'<a[^>]*?>([^<]+)</a>', seg)]
            names = [x for x in names if x and x != u"未知"]
            plain = _simp(_clean_text(re.sub(r"<[^>]+>", " ", seg)))
            if u"导演" in key:
                director_names = names
            elif u"主演" in key:
                actor_names = names
            elif u"上映" in key:
                ym = re.search(r"(\d{4})", plain)
                year = ym.group(1) if ym else ""
            elif u"备注" in key:
                # plain 含"备注:已完结",取冒号后一段
                if u"：" in plain:
                    remarks = plain.split(u"：", 1)[1].strip()
                elif ":" in plain:
                    remarks = plain.split(":", 1)[1].strip()

        # 类型/地区:video-info-aux 里的 tag-link
        type_name = ""
        area = ""
        aux = re.search(r'video-info-aux scroll-content">(.*?)</div>\s*</div>', html, re.S)
        if aux:
            tm2 = re.search(r'href="/vodtype/\d+/"[^>]*?title="([^"]+)"', aux.group(1))
            if tm2:
                type_name = _simp(_clean_text(tm2.group(1)))
            am = re.findall(r'href="/vodshow/\d+-[^"]*"[^>]*?>([^<]+)</a>', aux.group(1))
            am = [_simp(_clean_text(x)) for x in am if _clean_text(x)]
            if am:
                area = am[-1]

        # 剧集:按 glist 块分线路,块内 <a href="/vodplay/..."><span>第xxx集</span>
        play_from = []
        play_url = []
        line_names = re.findall(r'data-dropdown-value="([^"]+)"', html)
        line_names = [_simp(_clean_text(x)) for x in line_names if _clean_text(x)]
        glist_parts = re.split(r'<div class="module-list module-player-list[^>]*?id="glist-\d+">', html)
        ep_groups = []
        if len(glist_parts) > 1:
            for seg in glist_parts[1:]:
                # 截到下一个 glist 或模块尾,避免把"猜你喜欢"的 vodplay 误算进来
                cut = re.split(r'<div class="module-list module-player-list', seg, maxsplit=1)[0]
                eps = []
                seen_href = set()
                for em in re.finditer(r'<a[^>]*?href="(/vodplay/\d+-\d+-\d+/)"[^>]*?>\s*<span>([^<]+)</span>', cut):
                    href = em.group(1)
                    if href in seen_href:
                        continue
                    seen_href.add(href)
                    eps.append(_simp(_clean_text(em.group(2))) + u"$" + href)
                if eps:
                    ep_groups.append(eps)
        if not ep_groups:
            eps = []
            seen_href = set()
            for em in re.finditer(r'<a[^>]*?href="(/vodplay/\d+-\d+-\d+/)"[^>]*?>\s*<span>([^<]+)</span>', html):
                href = em.group(1)
                if href in seen_href:
                    continue
                seen_href.add(href)
                eps.append(_simp(_clean_text(em.group(2))) + u"$" + href)
            if eps:
                ep_groups.append(eps)
        for idx, eps in enumerate(ep_groups):
            line = line_names[idx] if idx < len(line_names) else (u"线路%d" % (idx + 1))
            # 按 <=1900B 分段,同名线路重复出线
            chunk = []
            chunk_len = 0
            for ep in eps:
                blen = len(ep.encode("utf-8")) + 1
                if chunk and chunk_len + blen > 1900:
                    play_from.append(line)
                    play_url.append("#".join(chunk))
                    chunk = []
                    chunk_len = 0
                chunk.append(ep)
                chunk_len += blen
            if chunk:
                play_from.append(line)
                play_url.append("#".join(chunk))

        actor_tags = [_tag(x) for x in actor_names]
        actor_tags = [x for x in actor_tags if x]
        vod = {
            "vod_id": vod_id,
            "vod_name": title,
            "vod_pic": pic,
            "vod_content": content,
            "vod_actor": " ".join(actor_tags),
            "vod_director": " ".join([_tag(x) for x in director_names if _tag(x)]),
            "vod_type": type_name,
            "vod_year": year,
            "vod_area": area,
            "vod_remarks": remarks,
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        result["list"].append(vod)
        return result

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        result = {"list": [], "page": pg, "pagecount": pg, "limit": 20, "total": 0}
        key = _txt(key).strip()
        if not key:
            return result
        q = _quote(key)
        if pg == 1:
            url = self.base_url + "/vodsearch/" + q + "-------------/"
        else:
            url = self.base_url + "/vodsearch/" + q + "----------" + str(pg) + "---.html"
        html = self._fetch(url)
        if not html or self._is_verify_page(html):
            # 站方搜索验证码门禁:返回空列表,不崩
            return result
        items = self._parse_cards(html)
        result["list"] = items
        result["total"] = len(items)
        result["limit"] = len(items) if items else 20
        return result

    def playerContent(self, flag, id, vipFlags=None):
        url = _txt(id).strip()
        if url.startswith("http") and self._is_direct_url(url):
            # 已是直链:过媒体门禁,通过才给 parse=0,否则回退嗅探
            md = self._probe_media(url)
            if md:
                return {"parse": 0, "playUrl": "", "url": md,
                        "header": {"User-Agent": self.ua, "Referer": self.base_url + "/"}}
            return {"parse": 1, "playUrl": "", "url": url,
                    "header": {"User-Agent": self.ua, "Referer": self.base_url + "/"}}
        if url.startswith("http"):
            play_page_url = url
        else:
            if not url.startswith("/"):
                url = "/" + url
            play_page_url = self.base_url + url
        fallback = {"parse": 1, "playUrl": "", "url": play_page_url,
                    "header": {"User-Agent": self.ua, "Referer": self.base_url + "/"}}
        html = self._fetch(play_page_url)
        if not html or self._is_verify_page(html):
            return fallback
        # 整段取 player_aaaa JSON(内层 vod_data 含 },不能用 [^}]+ 截断)
        pm = re.search(r"var player_aaaa\s*=\s*(\{.*?\})\s*</script>", html, re.S)
        if not pm:
            return fallback
        try:
            data = json.loads(pm.group(1))
        except Exception:
            return fallback
        video_url = _txt(data.get("url", "")).strip()
        if not video_url:
            return fallback
        if self._is_direct_url(video_url):
            # 直链先过媒体门禁:站点部分老片指向已失效 CDN,探活不过不冒充直链
            md = self._probe_media(video_url)
            if md:
                return {"parse": 0, "playUrl": "", "url": md,
                        "header": {"User-Agent": self.ua, "Referer": self.base_url + "/"}}
        # 非直链地址/探活未过:不套 jx.jsonplayer 解析页 + parse=0
        # (壳子按直连播 HTML 页必挂),回退 parse=1 让壳子嗅探播放页
        return fallback

    def isVideoFormat(self, url):
        return self._is_direct_url(url)

    def manualVideoCheck(self):
        return 0

    def close(self):
        # 壳端退出/切源时的收尾钩子;当前无长连接资源,兜底不抛
        try:
            self.destroy()
        except Exception:
            pass

    def localProxy(self, param):
        # 无本地代理:契约要求返回空列表
        return []
