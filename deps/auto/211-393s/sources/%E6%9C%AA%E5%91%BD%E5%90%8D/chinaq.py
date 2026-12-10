# -*- coding: utf-8 -*-
# ChinaQ 中國人線上看 FongMi 蜘蛛 v1.0.0
# 站点: https://chinaq.net  (MacCMS 内核 / chinaq 自定义主题)
#
# 结构要点（实测 2026-12-06）:
#   分类      /vodtype/{tid}.html          假分页（-N.html 与 p1 完全相同的 ID 集合）
#   全量      /label/all.html              1570 条真全量，单页无分页
#   最近更新  /label/new.html              200 条
#   熱播榜    /label/hot.html              500 条
#   详情      /voddetail/{id}.html         无封面图，元数据在 div.intro
#   播放      /video/{vid}-{nid}.html      片源切换靠 Cookie sid=N（非 URL 参数）
#   搜索      /vodsearch/{kw}----------1---.html   单页，第 2 页起无结果
#
# 重大坑位:
#   1) 详情页片源小节 href 的 #sid= 与 onclick changeSid('N') 常常不一致
#      （如 片源1 写成 href="...#sid=2" 而 onclick="changeSid('1')"），
#      必须以 onclick 的 sid 为准，href 的 sid 不可信。
#   2) 片源切换依赖 Cookie sid=N 并 reload，URL 参数无效。
#   3) 分类分页是假的，pagecount 固定 1。
#   4) div.drama 出现两种形态：div.drama（带封面卡片）与 a.drama（纯文字列表），
#      必须按块内是否含 imgflat/background-image 区分。

import sys
import re
import json

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


class Spider(BaseSpider):
    HOST = "https://chinaq.net"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36")
    TIMEOUT = 15

    CATEGORIES = [
        ("13", "陸劇"),
        ("15", "韓劇"),
        ("14", "台劇"),
        ("20", "日劇"),
        ("21", "泰劇"),
        ("22", "港劇"),
        ("3", "綜藝"),
        ("all", "全部影片"),
        ("new", "最近更新"),
        ("hot", "熱播榜"),
    ]

    LABEL_KEYS = ("all", "new", "hot")

    AREA_WORDS = ("陸劇", "韓劇", "台劇", "日劇", "泰劇", "港劇", "綜藝", "美劇", "動漫")

    def __init__(self):
        self.sess = None

    # ---------------- 基础设施 ----------------

    def getName(self):
        return "ChinaQ"

    def init(self, extend=""):
        return

    def _headers(self, referer=None):
        h = {
            "User-Agent": self.UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
        }
        if referer:
            h["Referer"] = referer
        return h

    def _get(self, url, referer=None, cookie=None):
        h = self._headers(referer)
        if cookie:
            h["Cookie"] = cookie
        last = ""
        for _ in range(2):
            try:
                try:
                    r = self.fetch(url, headers=h, timeout=self.TIMEOUT)
                except TypeError:
                    r = self.fetch(url, h)
                code = getattr(r, "status_code", 0)
                raw = getattr(r, "content", b"") or b""
                if (not code or code == 200) and raw:
                    return self._decode(raw, r)
                last = "http %s" % code
            except Exception as e:
                last = str(e)
        self.log("chinaq fetch fail %s -> %s" % (url, last))
        return ""

    def _decode(self, raw, resp=None):
        enc = ""
        try:
            enc = (getattr(resp, "headers", {}) or {}).get("Content-Encoding", "") or ""
        except Exception:
            enc = ""
        data = self._decompress(raw, enc)
        for c in ("utf-8", "gb18030", "big5"):
            try:
                return data.decode(c)
            except Exception:
                continue
        return data.decode("utf-8", "ignore")

    def _decompress(self, raw, enc=""):
        """只看魔术头判断是否需要解压；解不开原样返回，绝不抛异常。"""
        if not raw:
            return b""
        try:
            if raw[:2] == b"\x1f\x8b":
                import zlib
                for wb in (16 + zlib.MAX_WBITS, zlib.MAX_WBITS):
                    try:
                        return zlib.decompress(raw, wb)
                    except Exception:
                        continue
                return raw
            if len(raw) > 2 and raw[0] == 0x78 and raw[1] in (0x01, 0x5E, 0x9C, 0xDA):
                import zlib
                for wb in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
                    try:
                        return zlib.decompress(raw, wb)
                    except Exception:
                        continue
                return raw
            if enc and "gzip" in enc.lower() and raw[:1] != b"<":
                import zlib
                try:
                    return zlib.decompress(raw, 16 + zlib.MAX_WBITS)
                except Exception:
                    return raw
        except Exception:
            pass
        return raw

    def _clean(self, s):
        if not s:
            return ""
        s = re.sub(r"<[^>]+>", "", s)
        s = s.replace("&nbsp;", " ").replace("&amp;", "&")
        s = s.replace("&qu" + "ot;", '"').replace("&#39;", "'")
        s = s.replace("&lt;", "<").replace("&gt;", ">")
        s = s.replace("\u3000", " ")
        s = re.sub(r"[ \t\r\n]+", " ", s)
        return s.strip()

    def _abs(self, u):
        if not u:
            return ""
        u = u.strip().strip('"').strip("'")
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.HOST + u
        if u.startswith("http"):
            return u
        return self.HOST + "/" + u.lstrip("./")

    def _pic(self, u):
        u = self._abs(u)
        if not u:
            return ""
        fn = getattr(self, "proxyUrl", None)
        if callable(fn):
            try:
                p = fn(u)
                if p:
                    return p
            except Exception:
                pass
        return u

    # ---------------- 列表解析 ----------------

    def _parse_thumb(self, html):
        """解析带封面的 div.drama 卡片（首页 / vodtype 分类页）。"""
        out = []
        if not html:
            return out
        mark = '<div class="thumb sizing clearfix">'
        i = html.find(mark)
        seg = html[i:] if i >= 0 else html
        j = seg.find('<div class="sidebar')
        if j > 0:
            seg = seg[:j]
        j = seg.find('<div class="list-title sizing">')
        if j > 0:
            seg = seg[:j]

        blocks = re.split(r'<div class="drama sizing">', seg)
        seen = set()
        for b in blocks[1:]:
            b = b[:3000]
            m = re.search(r'href="/voddetail/(\d+)\.html"', b)
            if not m:
                continue
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)

            name = ""
            for t in re.findall(r'<div class="title sizing">(.*?)</div>', b, re.S):
                tt = self._clean(t)
                if tt:
                    name = tt
                    break
            if not name:
                name = "影片" + vid

            pic = ""
            pm = re.search(r'background-image:\s*url\(([^)]+)\)', b)
            if pm:
                pic = pm.group(1).strip()

            remark = ""
            rm = re.search(r'carousel-caption"><p>(.*?)</p>', b, re.S)
            if rm:
                remark = self._clean(rm.group(1))
            if not remark:
                am = re.search(r'icon-region">(.*?)</span>', b, re.S)
                if am:
                    remark = self._clean(am.group(1))

            out.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._pic(pic),
                "vod_remarks": remark,
            })
        return out

    def _parse_label(self, html):
        """解析 a.drama 纯文字列表（label/all|new|hot 页）。"""
        out = []
        if not html:
            return out
        mark = '<div class="content sizing center">'
        i = html.find(mark)
        if i < 0:
            i = html.find('<div class="content sizing">')
        seg = html[i:] if i >= 0 else html
        j = seg.find('<div class="sidebar')
        if j > 0:
            seg = seg[:j]
        j = seg.find('<div class="list-title sizing">熱門')
        if j > 0:
            seg = seg[:j]

        seen = set()
        for m in re.finditer(
                r'<li><a[^>]*href="/voddetail/(\d+)\.html"[^>]*>(.*?)</a></li>',
                seg, re.S):
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            raw = self._clean(m.group(2))
            name, remark = self._split_label(raw)
            out.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": "",
                "vod_remarks": remark,
            })
        return out

    def _split_label(self, raw):
        """把 '微醺大飯店1980s ( 台劇 ) 放映中，更新至02集' 拆成 (片名, 备注)。"""
        if not raw:
            return ("", "")
        s = raw
        remark = ""
        # 先剥掉末尾的更新备注
        m = re.search(
            r'(?:放映中[，,]\s*)?((?:更新更新至|更新至|全|第)\s*\d+\s*(?:集|期)?[^\s]*|完结|連載中.*)$',
            s)
        if m:
            remark = m.group(1).strip()
            s = s[:m.start()].strip()
        # 再剥掉 "( 陸劇 )" 这类分类括注
        area_pat = r'\s*\(\s*(?:' + "|".join(self.AREA_WORDS) + r')\s*\)\s*$'
        am = re.search(area_pat, s)
        if am:
            if not remark:
                remark = am.group(0).strip(" ()")
            s = s[:am.start()].strip()
        # 形如 "第29集已完结" 的纯备注行
        if not s and remark:
            s, remark = remark, ""
        return (s or raw, remark)

    # ---------------- 详情解析 ----------------

    def _parse_detail(self, html, vid):
        v = {
            "vod_id": vid,
            "vod_name": "",
            "vod_pic": "",
            "vod_year": "",
            "vod_area": "",
            "vod_remarks": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": "",
            "type_name": "",
            "vod_play_from": "",
            "vod_play_url": "",
        }
        if not html:
            return v

        # 标题: <div class="title sizing"><h1>兄妹<font ...>（日劇）</font></div></h1>
        m = re.search(r'<div class="title sizing">\s*<h1>(.*?)</h1>', html, re.S)
        if not m:
            m = re.search(r'<div class="title sizing"><h1>(.*?)</div>', html, re.S)
        if m:
            head = m.group(1)
            am = re.search(r'（\s*([^）]{1,8})\s*）', head)
            if am:
                v["type_name"] = am.group(1).strip()
                v["vod_area"] = v["type_name"]
            v["vod_name"] = self._clean(re.sub(r'（[^）]*）', '', head))
        if not v["vod_name"]:
            tm = re.search(r'<title>([^<]*)</title>', html)
            if tm:
                v["vod_name"] = self._clean(tm.group(1).split("-")[0])

        # intro 元数据
        k = html.find('intro sizing')
        intro = html[k:k + 20000] if k >= 0 else ""
        if intro:
            def field(tag):
                fm = re.search(r'【' + tag + r'】(.*?)<br', intro, re.S)
                return self._clean(fm.group(1)) if fm else ""
            v["vod_actor"] = field("主演")
            v["vod_director"] = field("导演")
            if not v["vod_director"]:
                v["vod_director"] = field("導演")
            if not v["vod_actor"]:
                v["vod_actor"] = field("演員")
            year = field("首播")
            ym = re.search(r'(\d{4})', year)
            v["vod_year"] = ym.group(1) if ym else ""
            if not v["type_name"]:
                v["type_name"] = field("类型") or field("類型")
            v["vod_remarks"] = field("集數") or field("集数")
            sm = re.search(r'【簡介】(.*?)</div>', intro, re.S)
            if not sm:
                sm = re.search(r'【簡介】(.*?)$', intro, re.S)
            if sm:
                v["vod_content"] = self._clean(sm.group(1))
        if not v["vod_content"]:
            dm = re.search(r'<pre>(.*?)</pre>', html, re.S)
            if dm:
                v["vod_content"] = self._clean(dm.group(1))
        if not v["vod_remarks"]:
            pm = re.search(r'<pre>.*?<\/pre>', html, re.S)
            v["vod_remarks"] = ""

        # 片源 / 集数
        froms, urls, first_sid = self._parse_playlist(html, vid)
        v["vod_play_from"] = "$$$".join(froms)
        v["vod_play_url"] = "$$$".join(urls)

        # 封面：详情页本身没有海报，从播放页 thumbnailUrl 取（尽力而为）
        if first_sid:
            v["vod_pic"] = self._fetch_pic(vid, first_sid)
        return v

    def _parse_playlist(self, html, vid):
        froms = []
        urls = []
        first_sid = ""
        i = html.find('items sizing')
        if i < 0:
            return froms, urls, first_sid
        j = html.find('intro sizing', i)
        seg = html[i:j] if j > 0 else html[i:i + 30000]

        blocks = re.split(r'<font size="1"><div class="title[^>]*><b>', seg)
        for b in blocks[1:]:
            nm = re.search(r'^\s*(.*?)</div>', b, re.S)
            line = self._clean(nm.group(1)) if nm else ""
            line = line.replace(" ", " ").strip()
            if not line:
                continue

            eps = []
            for em in re.finditer(r'<li>\s*<a([^>]*)>(.*?)</a>', b[:20000], re.S):
                attrs = em.group(1)
                hm = re.search(r'href="(/video/(\d+)-(\d+)\.html)(?:#sid=(\d+))?"', attrs)
                if not hm:
                    continue
                nid = hm.group(3)
                href_sid = hm.group(4) or ""
                om = re.search(r"changeSid\(\s*'(\d+)'\s*\)", attrs)
                onclick_sid = om.group(1) if om else ""
                # 站点 bug：href 的 #sid= 常与 onclick 的 changeSid 不一致，
                # 实测以 onclick 为准（服务端真正据此设置 Cookie 并选源）。
                sid = onclick_sid or href_sid or "1"
                epname = self._clean(em.group(2)) or ("第%s集" % nid)
                if not first_sid:
                    first_sid = sid
                key = "%s-%s-%s" % (vid, nid, sid)
                if any(e[1] == key for e in eps):
                    continue
                eps.append((epname, key))
            if not eps:
                continue
            if line in froms:
                line = "%s-%d" % (line, len(froms) + 1)
            froms.append(line)
            urls.append("#".join("%s$%s" % (n, k) for n, k in eps))
        return froms, urls, first_sid

    def _fetch_pic(self, vid, sid):
        url = "%s/video/%s-1.html" % (self.HOST, vid)
        try:
            html = self._get(url, referer="%s/voddetail/%s.html" % (self.HOST, vid),
                             cookie="sid=%s" % sid)
            m = re.search(r'itemprop="thumbnailUrl"\s+content="([^"]+)"', html)
            if m:
                return self._pic(m.group(1))
            m = re.search(r'"thumbnailUrl"\s*:\s*"([^"]+)"', html)
            if m:
                return self._pic(m.group(1))
        except Exception:
            pass
        return ""

    # ---------------- 播放页 ----------------

    def _player_json(self, html):
        key = "var player_aaaa="
        i = html.find(key)
        if i < 0:
            i = html.find("var player_aaaa =")
            if i < 0:
                return None
            key = "var player_aaaa ="
        i += len(key)
        depth = 0
        start = -1
        for j in range(i, len(html)):
            c = html[j]
            if c == '{':
                if depth == 0:
                    start = j
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0 and start >= 0:
                    try:
                        return json.loads(html[start:j + 1])
                    except Exception:
                        return None
        return None

    # ---------------- 对外接口 ----------------

    def homeContent(self, filter):
        result = {"class": [], "filters": {}}
        for tid, name in self.CATEGORIES:
            result["class"].append({"type_id": tid, "type_name": name})
        return result

    def homeVideoContent(self):
        html = self._get(self.HOST + "/")
        vlist = self._parse_thumb(html)
        if not vlist:
            html = self._get(self.HOST + "/label/hot.html")
            vlist = self._parse_label(html)
        return {"list": vlist}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = int(pg)
        except Exception:
            page = 1
        tid = str(tid or "").strip()
        if page > 1:
            # 全站分类/搜索均为假分页或单页，翻页直接给空，避免重复内容
            return {"list": [], "page": page, "pagecount": 1,
                    "limit": 0, "total": 0}
        if tid in self.LABEL_KEYS:
            url = "%s/label/%s.html" % (self.HOST, tid)
            html = self._get(url)
            vlist = self._parse_label(html)
        else:
            url = "%s/vodtype/%s.html" % (self.HOST, tid)
            html = self._get(url)
            vlist = self._parse_thumb(html)
            if not vlist:
                vlist = self._parse_label(html)
        n = len(vlist)
        return {"list": vlist, "page": 1, "pagecount": 1,
                "limit": n, "total": n}

    def searchContent(self, key, quick, pg="1"):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page > 1:
            return {"list": [], "page": page, "pagecount": 1,
                    "limit": 0, "total": 0}
        try:
            from urllib.parse import quote
        except Exception:
            from urllib import quote
        kw = quote(str(key or "").strip(), safe="")
        url = "%s/vodsearch/%s----------1---.html" % (self.HOST, kw)
        html = self._get(url, referer=self.HOST + "/")
        vlist = self._parse_thumb(html)
        if not vlist:
            vlist = self._parse_label(html)
        n = len(vlist)
        return {"list": vlist, "page": 1, "pagecount": 1,
                "limit": n, "total": n}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        vid = str(ids[0] or "").strip()
        m = re.search(r'(\d+)', vid)
        if m:
            vid = m.group(1)
        url = "%s/voddetail/%s.html" % (self.HOST, vid)
        html = self._get(url, referer=self.HOST + "/")
        v = self._parse_detail(html, vid)
        return {"list": [v]}

    def playerContent(self, flag, pid, vipFlags):
        pid = str(pid or "").strip()
        parts = pid.split("-")
        if len(parts) < 2:
            return {"parse": 1, "url": pid, "header": ""}
        vid = parts[0]
        nid = parts[1]
        sid = parts[2] if len(parts) > 2 else "1"

        play_url = "%s/video/%s-%s.html" % (self.HOST, vid, nid)
        detail_url = "%s/voddetail/%s.html" % (self.HOST, vid)
        html = self._get(play_url, referer=detail_url, cookie="sid=%s" % sid)

        info = self._player_json(html)
        if not info:
            # 后台未认到 Cookie 时退回 URL 里的 sid 提示
            return {"parse": 1, "url": play_url, "header": ""}

        u = info.get("url") or ""
        u = u.replace("\\/", "/")
        if u.startswith("//"):
            u = "https:" + u
        hdr = {
            "User-Agent": self.UA,
            "Referer": self.HOST + "/",
        }
        return {
            "parse": 0,
            "jx": 0,
            "url": u,
            "header": json.dumps(hdr, ensure_ascii=False),
            "format": "application/vnd.apple.mpegurl",
        }
