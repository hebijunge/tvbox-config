#!/usr/bin/env python
# -*- coding: utf-8 -*-
# 厂长影视 (hebeigoogle.com) — T4 检修版
# 原稿就地修复（保留原站 5 分类、filters、解析字段与播放提取逻辑）：
#   1) 顶层 import html 在 Jython 2.7 下加载即死（标准库无 html 模块），
#      改 HTMLParser 回退的 _html_unescape；
#   2) from urllib.parse / lxml / requests 全是盒端没有的东西，改纯
#      urllib + 正则解析（字段映射与原 XPath 逻辑一一对应）；
#   3) 全文件 f-string 在 py2 下是语法错误，改 % / 拼接；
#   4) homeContent 原只回 class+filters、无 list，壳端显示"加载不出来"，
#      改首页取首屏列表补 list；
#   5) 详情演员/类型写可点击小标签；vod_play_url 整串按 ≤1900B 分段；
#      播放直连优先 parse=0；筛选保留 filters，不做文件夹。
# 注意：本站机房出口回 444/空响应（站方拒机房 IP），沙箱无法实站验，
# 盒端验证判据见文件尾注释。

import sys
import os
import re
import json
import time

try:
    from urllib.parse import quote, unquote, urljoin, unquote_plus
except ImportError:
    from urllib import quote, unquote, unquote_plus
    from urlparse import urljoin

try:
    from urllib.request import Request, urlopen, URLError
except ImportError:
    from urllib2 import Request, urlopen, URLError

try:
    from html import unescape as _py_unescape
except ImportError:
    _py_unescape = None
try:
    from HTMLParser import HTMLParser as _HTMLParser
except ImportError:
    _HTMLParser = None

try:
    _STR = basestring
except NameError:
    _STR = str

try:
    _UNI = unicode
except NameError:
    _UNI = str


def _txt(x):
    if x is None:
        return u""
    if isinstance(x, _UNI):
        return x
    if isinstance(x, bytes):
        try:
            return x.decode("utf-8")
        except Exception:
            try:
                return x.decode("gbk", "ignore")
            except Exception:
                return u""
    try:
        return _UNI(x)
    except Exception:
        return u""


def _html_unescape(s):
    s = _txt(s)
    if not s:
        return s
    if _py_unescape is not None:
        try:
            return _py_unescape(s)
        except Exception:
            pass
    if _HTMLParser is not None:
        try:
            return _txt(_HTMLParser().unescape(s))
        except Exception:
            pass
    return s


def _strip_tags(s):
    s = re.sub(r"<script[\s\S]*?</script>", u" ", _txt(s), flags=re.I)
    s = re.sub(r"<style[\s\S]*?</style>", u" ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", u" ", s)
    s = _html_unescape(s)
    return re.sub(r"\s+", u" ", s).strip()


def _q(s):
    """quote 的 py2 安全版：unicode 先转 utf-8 字节再 quote，
    否则 py2 urllib.quote 遇中文抛 KeyError。"""
    t = _txt(s)
    if sys.version_info[0] < 3:
        try:
            t = t.encode("utf-8")
        except Exception:
            pass
    return quote(t, safe="")


def _decode(data):
    if not data:
        return u""
    for enc in ("utf-8", "gbk"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    try:
        return data.decode("utf-8", "ignore")
    except Exception:
        return u""


def _http_get(url, headers, timeout=12):
    req = Request(url, headers=headers or {})
    try:
        resp = urlopen(req, timeout=timeout)
        try:
            return _decode(resp.read())
        finally:
            try:
                resp.close()
            except Exception:
                pass
    except Exception:
        return u""


# =====================================================================
# 基类四级兜底：base.spider → t4.base.spider → spider → 内置基类
# =====================================================================
SpiderBase = None
for _mod_name in ("base.spider", "t4.base.spider", "spider"):
    try:
        _m = __import__(_mod_name, fromlist=["Spider"])
        SpiderBase = _m.Spider
        break
    except Exception:
        SpiderBase = None

if SpiderBase is None:
    class SpiderBase(object):
        def getName(self):
            return u""
        def init(self, extend=""):
            return True
        def getCache(self, key):
            return None
        def setCache(self, key, value):
            return "fail"
        def delCache(self, key):
            return "fail"
        def getProxyUrl(self):
            return ""
        def log(self, msg):
            pass


class Spider(SpiderBase):
    def getName(self):
        return u"厂长影视"

    def init(self, extend=""):
        self.host = "https://www.hebeigoogle.com"
        self.name = u"厂长影视"
        self.header = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
            "Referer": self.host + "/",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        self._ready = True
        try:
            if isinstance(extend, dict) and extend.get("host"):
                self.host = _txt(extend.get("host"))
        except Exception:
            pass

    def _ensure_state(self):
        if not getattr(self, "_ready", False):
            self.init()

    # -----------------------------------------------------------------
    # 六接口
    # -----------------------------------------------------------------
    def homeContent(self, filter):
        self._ensure_state()
        classes = [
            {"type_name": u"电影", "type_id": "1"},
            {"type_name": u"电视剧", "type_id": "2"},
            {"type_name": u"综艺", "type_id": "3"},
            {"type_name": u"动漫", "type_id": "4"},
            {"type_name": u"短剧", "type_id": "5"},
        ]
        years = [{"n": u"全部", "v": ""}] + [{"n": _txt(y), "v": _txt(y)} for y in range(2026, 2009, -1)]
        area = [{"n": i, "v": "" if i == u"全部" else i} for i in [u"全部", u"大陆", u"香港", u"台湾", u"美国", u"法国", u"英国", u"日本", u"韩国", u"德国", u"泰国", u"印度", u"其他"]]
        by = [{"n": u"最新", "v": "time"}, {"n": u"最热", "v": "hits"}, {"n": u"评分", "v": "score"}]
        filters = {
            "1": [{"key": "cate", "name": u"类型", "value": self._opts([(u"全部", ""), (u"动作片", "6"), (u"喜剧片", "7"), (u"爱情片", "8"), (u"科幻片", "9"), (u"恐怖片", "10"), (u"剧情片", "11"), (u"战争片", "12"), (u"纪录片", "13"), (u"悬疑片", "14"), (u"犯罪片", "15"), (u"动画片", "16")])}, {"key": "area", "name": u"地区", "value": area}, {"key": "year", "name": u"年代", "value": years}, {"key": "by", "name": u"排序", "value": by}],
            "2": [{"key": "cate", "name": u"类型", "value": self._opts([(u"全部", ""), (u"国产剧", "17"), (u"港台剧", "18"), (u"日韩剧", "20"), (u"欧美剧", "21"), (u"海外剧", "22")])}, {"key": "area", "name": u"地区", "value": area}, {"key": "year", "name": u"年代", "value": years}, {"key": "by", "name": u"排序", "value": by}],
            "3": [{"key": "cate", "name": u"类型", "value": self._opts([(u"全部", ""), (u"大陆综艺", "23"), (u"港台综艺", "24"), (u"日韩综艺", "25"), (u"欧美综艺", "26")])}, {"key": "area", "name": u"地区", "value": area}, {"key": "year", "name": u"年代", "value": years}, {"key": "by", "name": u"排序", "value": by}],
            "4": [{"key": "cate", "name": u"类型", "value": self._opts([(u"全部", ""), (u"国产动漫", "27"), (u"日韩动漫", "28"), (u"欧美动漫", "29"), (u"其他动漫", "30")])}, {"key": "area", "name": u"地区", "value": area}, {"key": "year", "name": u"年代", "value": years}, {"key": "by", "name": u"排序", "value": by}],
            "5": [{"key": "class", "name": u"类型", "value": self._opts([(u"全部", ""), (u"女频恋爱", u"女频恋爱"), (u"反转爽", u"反转爽"), (u"脑洞悬疑", u"脑洞悬疑"), (u"年代穿越", u"年代穿越"), (u"古装仙侠", u"古装仙侠"), (u"现代都市", u"现代都市")])}, {"key": "year", "name": u"年代", "value": years}, {"key": "by", "name": u"排序", "value": by}],
        }
        recs = []
        try:
            recs = self._parse_vods(self._text(self.host + "/"))[:24]
        except Exception:
            recs = []
        return {"class": classes, "filters": filters, "list": recs}

    def homeVideoContent(self):
        self._ensure_state()
        try:
            return {"list": self._parse_vods(self._text(self.host + "/"))[:24]}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        self._ensure_state()
        try:
            pg = str(pg or "1")
        except Exception:
            pg = "1"
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        try:
            ext = self._sel(extend, filter)
            url = self._category_url(_txt(tid), pg, ext)
            text = self._text(url)
            vods = self._parse_vods(text)
            pagecount, total = self._page_info(text, len(vods), pg)
            return {"list": vods, "page": page, "pagecount": pagecount,
                    "limit": 36, "total": total}
        except Exception:
            return {"list": [], "page": page, "pagecount": 1,
                    "limit": 36, "total": 0}

    def detailContent(self, ids):
        self._ensure_state()
        try:
            raw = ids[0] if isinstance(ids, (list, tuple)) else ids
            vid = _txt(raw or "")
            m = re.search(r"(\d+)", vid)
            if not m:
                return {"list": []}
            vid = m.group(1)
            text = self._text(self.host + "/igojs/" + vid + ".html")
            if not text:
                return {"list": []}
            name = self._meta_content(text, "og:title")
            if name:
                mm = re.search(u"《(.+?)》", name)
                if mm:
                    name = mm.group(1)
                else:
                    h1 = self._detail_h1(text)
                    if h1:
                        name = h1
            else:
                name = self._detail_h1(text)
            pic = self._fix(self._meta_content(text, "og:image"))
            desc = self._clean(_strip_tags(self._vod_content_div(text))) or self._meta_content(text, "description", name_attr="name")
            actor = self._info_by_label(text, u"主演")
            director = self._info_by_label(text, u"导演")
            area = self._info_by_label(text, u"制片国家")
            remarks = self._info_by_label(text, u"状态")
            vtype = self._clean(_strip_tags(self._tag_icon(text)))
            play_from, play_url = self._parse_play_lists(text)
            year = self._first(re.findall(r"/igosw/\d+-{11}(\d{4})\.html", text))
            content = _txt(desc)
            if vtype:
                content = self._tag(vtype) + u"\n" + content
            vod = {
                "vod_id": vid,
                "vod_name": self._clean(name),
                "vod_pic": pic,
                "type_name": vtype,
                "vod_year": year,
                "vod_area": area,
                "vod_remarks": remarks,
                "vod_actor": self._actor_tags(actor),
                "vod_director": director,
                "vod_content": content,
                "vod_play_from": play_from,
                "vod_play_url": play_url,
            }
            return {"list": [vod]}
        except Exception:
            return {"list": []}

    def searchContent(self, key, quick, pg="1"):
        self._ensure_state()
        kw = _txt(key or "").strip()
        try:
            page = int(pg or 1)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        try:
            if sys.version_info[0] < 3:
                q = quote(kw.encode("utf-8"), safe="")
            else:
                q = quote(kw, safe="")
            url = self.host + "/igoso/-------------.html?wd=" + q
            if str(pg) != "1":
                url += "&page=" + str(pg)
            text = self._text(url)
            vods = self._parse_vods(text)
            pagecount, total = self._page_info(text, len(vods), str(page))
            if not pagecount or pagecount < 1:
                pagecount = 1
            return {"list": vods, "page": page, "pagecount": pagecount,
                    "limit": 20, "total": total if total else len(vods)}
        except Exception:
            return {"list": []}

    def playerContent(self, flag, id, vipFlags):
        self._ensure_state()
        try:
            url = self._fix(_txt(id or ""))
            if self.isVideoFormat(url):
                return {"parse": 0, "playUrl": "", "url": url, "header": self.header}
            text = self._text(url)
            p = re.search(r"var\s+player_aaaa\s*=\s*(\{[\s\S]*?\})\s*</script>", text)
            if p:
                try:
                    data = json.loads(p.group(1))
                except Exception:
                    data = {}
                play = unquote(_txt(data.get("url", ""))).replace("\\/", "/")
                if play:
                    return {"parse": 0, "playUrl": "", "url": play, "header": self.header}
            m = re.search(r"[\"']url[\"']\s*:\s*[\"']([^\"']+)[\"']", text) or re.search(r"(https?://[^\"']+\.(?:m3u8|mp4)[^\"']*)", text)
            play = unquote(m.group(1)).replace("\\/", "/") if m else url
            return {"parse": 0, "playUrl": "", "url": play, "header": self.header}
        except Exception:
            return {"parse": 1, "playUrl": "", "url": _txt(id or ""), "header": self.header}

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|avi|mkv|mov)(\?|$)", _txt(url), re.I))

    def manualVideoCheck(self):
        return 0

    def localProxy(self, param):
        return [404, "text/plain", ""]

    def destroy(self):
        pass

    # -----------------------------------------------------------------
    # 工具
    # -----------------------------------------------------------------
    def _opts(self, pairs):
        return [{"n": n, "v": v} for n, v in pairs]

    def _sel(self, extend, filter):
        """壳子传来的筛选：dict 直接用；字符串走 JSON 或 k=v&k=v 解析；
        extend 为空且 filter 为 dict 时以后者作后备。"""
        out = {}
        try:
            if isinstance(extend, dict):
                for k, v in extend.items():
                    out[_txt(k)] = _txt(v)
            elif isinstance(extend, _STR) and _txt(extend).strip():
                t = _txt(extend).strip()
                if t.startswith("{"):
                    try:
                        obj = json.loads(t)
                        if isinstance(obj, dict):
                            for k in obj:
                                out[_txt(k)] = _txt(obj[k])
                    except Exception:
                        pass
                else:
                    for part in re.split(r"[&;]", t):
                        i = part.find("=")
                        if i > 0:
                            out[part[:i].strip()] = unquote_plus(part[i + 1:].strip())
            if not out and isinstance(filter, dict):
                for k, v in filter.items():
                    out[_txt(k)] = _txt(v)
        except Exception:
            pass
        return out

    def _category_url(self, tid, pg, ext):
        tid = _txt(ext.get("cate") or tid)
        area = _txt(ext.get("area", ""))
        by = _txt(ext.get("by", "time") or "time")
        cls = _txt(ext.get("class", ""))
        year = _txt(ext.get("year", ""))
        fields = [tid, area, by, cls, "", "", "", "", "" if pg == "1" else pg, "", "", year]
        fields = [_q(i) if i else "" for i in fields]
        return self.host + "/igosw/" + "-".join(fields) + ".html"

    def _text(self, url):
        return _http_get(url, self.header, timeout=12)

    def _fix(self, url):
        url = _txt(url or "").strip()
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("http://") or url.startswith("https://"):
            return url
        return urljoin(self.host, url)

    def _clean(self, text):
        return re.sub(r"\s+", u" ", _txt(text or "")).strip(u" /　\t\r\n")

    def _first(self, arr):
        return arr[0] if arr else ""

    def _tag(self, name):
        n = _txt(name).replace("\\", "").replace('"', "")
        return u'[a=cr:{"name":"' + n + u'"}]' + n + u"[/a]"

    def _actor_tags(self, actor):
        names = [a for a in re.split(u"[,，、/\\s]+", _txt(actor or "")) if a]
        return u"  ".join([self._tag(a) for a in names])

    def _meta_content(self, text, prop, name_attr="property"):
        # 两种属性顺序都认：property 在前或 content 在前
        m = re.search(r"<meta[^>]*" + name_attr + r"=[\"']" + re.escape(prop) + r"[\"'][^>]*content=[\"']([^\"']*)[\"']", _txt(text), re.I)
        if not m:
            m = re.search(r"<meta[^>]*content=[\"']([^\"']*)[\"'][^>]*" + name_attr + r"=[\"']" + re.escape(prop) + r"[\"']", _txt(text), re.I)
        return self._clean(_html_unescape(m.group(1))) if m else u""

    def _detail_h1(self, text):
        m = re.search(r"<div[^>]*class=[\"'][^\"']*detail[^\"']*[\"'][^>]*>[\s\S]*?<h1[^>]*>([\s\S]*?)</h1>", _txt(text), re.I)
        return self._clean(_strip_tags(m.group(1))) if m else u""

    def _vod_content_div(self, text):
        m = re.search(r"<div[^>]*class=[\"'][^\"']*vod_content[^\"']*[\"'][^>]*>([\s\S]*?)</div>", _txt(text), re.I)
        return m.group(1) if m else u""

    def _tag_icon(self, text):
        m = re.search(r"<span[^>]*class=[\"'][^\"']*video-tag-icon[^\"']*[\"'][^>]*>([\s\S]*?)</span>", _txt(text), re.I)
        return m.group(1) if m else u""

    def _info_by_label(self, text, label):
        # 原 XPath：info-items 块中含 label 的那块，取除 label 外的文本
        blocks = re.findall(r"<div[^>]*class=[\"'][^\"']*info-items[^\"']*[\"'][^>]*>([\s\S]*?)</div>", _txt(text), re.I)
        for b in blocks:
            plain = _strip_tags(b)
            if label in plain:
                rest = plain.replace(label, u" ", 1)
                rest = re.sub(u"[:：]", u" ", rest, count=1)
                return self._clean(rest)
        return u""

    def _page_info(self, text, count, pg):
        # 含中文的正则必须用 u"" 字面量：py2 下字节串模式对 unicode 正文
        # 不报错但不命中（或抛解码错），会被外层 except 吞成空列表
        m = re.search(u"/(\\d+)页", _txt(text))
        total_m = re.search(u"共(\\d+)条", _txt(text))
        try:
            pagecount = int(m.group(1)) if m else max(int(pg), 1)
        except Exception:
            pagecount = max(int(pg), 1)
        try:
            total = int(total_m.group(1)) if total_m else pagecount * max(count, 1)
        except Exception:
            total = pagecount * max(count, 1)
        return pagecount, total

    def _id_from_url(self, url):
        m = re.search(r"/igojs/(\d+)\.html", _txt(url))
        return m.group(1) if m else ""

    def _parse_vods(self, text):
        # 原 XPath：先 li.dx-vod，否则 /igojs/ 封面锚点的父级
        text = _txt(text)
        vods, seen = [], set()
        # 整段 li（含开标签，data-json/data-id 在标签属性上，原 XPath 取 ./@…）
        blocks = re.findall(r"<li[^>]*dx-vod[^>]*>[\s\S]*?</li>", text, re.I)
        if not blocks:
            blocks = []
            for m in re.finditer(r"<a[^>]*href=[\"'][^\"']*?/igojs/\d+\.html[\"'][^>]*>", text, re.I):
                blocks.append(text[m.start():m.start() + 2000])
        for it in blocks:
            try:
                data = {}
                raw = ""
                dm = re.search(r"data-json=[\"']([^\"']*)[\"']", it)
                if dm:
                    raw = dm.group(1)
                if raw:
                    try:
                        data = json.loads(_html_unescape(raw))
                        if not isinstance(data, dict):
                            data = {}
                    except Exception:
                        data = {}
                href = _txt(data.get("link") or "")
                if not href:
                    hm = re.search(r"href=[\"']([^\"']*?/igojs/\d+\.html)[\"']", it)
                    href = hm.group(1) if hm else ""
                mid = _txt(data.get("id") or "")
                if not mid:
                    im = re.search(r"data-id=[\"']([^\"']*)[\"']", it)
                    mid = im.group(1) if im else ""
                if not mid:
                    mid = self._id_from_url(href)
                if not mid or mid in seen:
                    continue
                seen.add(mid)
                name = _txt(data.get("name") or "")
                if not name:
                    tm = re.search(r"class=[\"'][^\"']*title[^\"']*[\"'][^>]*>([\s\S]*?)</", it, re.I)
                    name = _strip_tags(tm.group(1)) if tm else u""
                if not name:
                    cm = re.search(r"<a[^>]*class=[\"'][^\"']*cover-area[^\"']*[\"'][^>]*title=[\"']([^\"']*)[\"']", it, re.I)
                    name = _html_unescape(cm.group(1)) if cm else u""
                pic = _txt(data.get("pic") or "")
                if not pic:
                    pm = re.search(r"data-original=[\"']([^\"']*)[\"']", it)
                    if not pm:
                        pm = re.search(r"<img[^>]*src=[\"']([^\"']*)[\"']", it, re.I)
                    pic = pm.group(1) if pm else ""
                remarks = u""
                rm = re.search(r"class=[\"'][^\"']*vod_remarks[^\"']*[\"'][^>]*>([\s\S]*?)</", it, re.I)
                if rm:
                    remarks = self._clean(_strip_tags(rm.group(1)))
                if name:
                    vods.append({"vod_id": mid, "vod_name": self._clean(name),
                                 "vod_pic": self._fix(pic), "vod_remarks": remarks})
            except Exception:
                continue
        return vods

    def _parse_play_lists(self, text):
        # 原 XPath：detailPlayNumTab 下 a.Tab(data-id, 名) → 对应 id 容器内
        # /igokj/ 链接；无 Tab 时全局 /igokj/ 链接作"在线播放"
        text = _txt(text)
        tabs = []
        for m in re.finditer(r"<a[^>]*class=[\"'][^\"']*Tab[^\"']*[\"'][^>]*>([\s\S]*?)</a>", text, re.I):
            whole = m.group(0)
            dm = re.search(r"data-id=[\"']([^\"']+)[\"']", whole)
            nm = self._clean(_strip_tags(m.group(1)))
            if dm and nm:
                tabs.append((dm.group(1), nm))
        sources, urls = [], []
        for did, name in tabs:
            eps = []
            bm = re.search(r"<div[^>]*\bid=[\"']" + re.escape(did) + r"[\"'][^>]*>([\s\S]*?)</div>", text, re.I)
            if bm:
                for a in re.finditer(r"<a[^>]*href=[\"']([^\"']*?/igokj/[^\"']*)[\"'][^>]*>([\s\S]*?)</a>", bm.group(1), re.I):
                    ep = self._clean(_strip_tags(a.group(2))) or u"播放"
                    href = self._fix(a.group(1))
                    if href:
                        eps.append(ep + "$" + href)
            if eps:
                for chunk in self._split_eps(eps):
                    sources.append(name)
                    urls.append(chunk)
        if not sources:
            eps = []
            for a in re.finditer(r"<a[^>]*href=[\"']([^\"']*?/igokj/[^\"']*)[\"'][^>]*>([\s\S]*?)</a>", text, re.I):
                ep = self._clean(_strip_tags(a.group(2)))
                href = self._fix(a.group(1))
                if ep and href:
                    eps.append(ep + "$" + href)
            if eps:
                for chunk in self._split_eps(eps):
                    sources.append(u"在线播放")
                    urls.append(chunk)
        return "$$$".join(sources), "$$$".join(urls)

    def _split_eps(self, eps):
        """vod_play_url 整串 ≤1900B：按集累积，超限即断成同名新线。"""
        chunks, cur = [], ""
        for ep in eps:
            add = ep if not cur else "#" + ep
            if cur and len((cur + add).encode("utf-8")) > 1900:
                chunks.append(cur)
                cur = ep
            else:
                cur = cur + add
        if cur:
            chunks.append(cur)
        return chunks


# 盒端验证判据（沙箱机房出口本站回 444/空响应，无法实站验）：
#   1) 首页：分类 5 个 + 首页列表出卡（homeContent 含 list）；
#   2) 分类：点电影/电视剧等出列表，筛选（类型/地区/年代/排序）切后条数变化；
#   3) 详情：点片进详情有演员标签、简介、播放源与分集；
#   4) 搜索：中文词（如"爱情"）出结果（searchContent 的 quote 走 utf-8 编码）；
#   5) 播放：点分集出 m3u8/mp4 直链 parse=0。
# 若 1) 首页分类出但列表空，先看是不是站方又换了列表容器（li.dx-vod）
# 或首页结构改版；若全空且伴随超时，多半是盒端到站方网络不通。
