# -*- coding: utf-8 -*-
import base64
import json
import re
import sys
from urllib.parse import quote, unquote

import requests

sys.path.append('..')
from base.spider import Spider as BaseSpider

BRAND_NAME = "蝴蝶影视"
BRAND_ACTOR = "🦋 TG群: @tvshare23"
BRAND_DIRECTOR = "🦋 蝴蝶影视"
TG_GROUP = "https://t.me/tvshare23"
SYNOPSIS_GROUP = "🦋 蝴蝶影视官方交流群：@tvshare23"
DIVIDER_THIN = "────────────────────"
DIVIDER_THICK = "━━━━━━━━━━━━━━"
MARKER = "〔影片简介〕"
LINE_NAME = "🦋 蝴蝶专线"
NODE_LINE = "当前节点：https://bg.girigirilove.com"
HOST = "https://bg.girigirilove.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
GENRES = ["剧情", "动作", "冒险", "喜剧", "爱情", "科幻", "奇幻", "恐怖", "悬疑", "战争", "日常", "机甲", "校园", "热血", "后宫", "百合", "乙女", "异世界", "魔法少女", "运动", "音乐", "职场", "萌", "爱抖露"]
MONTHS = ["一月", "四月", "七月", "十月"]
LANGS = ["国语", "日语"]


class Spider(BaseSpider):
    def getName(self):
        return "girigiri愛動漫"

    def init(self, extend=""):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": UA, "Referer": HOST + "/"})
        self.classes = [
            {"type_id": "2", "type_name": "日番"},
            {"type_id": "3", "type_name": "美番"},
            {"type_id": "21", "type_name": "劇場版"},
            {"type_id": "20", "type_name": "真人番劇"},
            {"type_id": "24", "type_name": "BD副音軌"},
        ]
        self.filters = {}
        for c in self.classes:
            tid = c["type_id"]
            self.filters[tid] = [
                {"key": "month", "name": "月份", "value": [{"n": "全部", "v": ""}] + [{"n": x, "v": x} for x in MONTHS]},
                {"key": "genre", "name": "类型", "value": [{"n": "全部", "v": ""}] + [{"n": x, "v": x} for x in GENRES]},
                {"key": "lang", "name": "语言", "value": [{"n": "全部", "v": ""}] + [{"n": x, "v": x} for x in LANGS]},
            ]

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        return ".m3u8" in url or ".mp4" in url

    def destroy(self):
        pass

    def _fetch(self, url, params=None):
        last = None
        for _ in range(3):
            try:
                r = self.session.get(url, params=params, timeout=30)
                if r.status_code == 200 and r.text:
                    return r.text
                last = r.status_code
            except Exception as e:
                last = e
        raise RuntimeError(str(last))

    def _abs(self, url):
        if not url:
            return ""
        if url.startswith("http"):
            return url
        return HOST + (url if url.startswith("/") else "/" + url)

    def _cards(self, html_text):
        videos = []
        seen = set()
        pattern = re.compile(r'class="public-list-exp" href="/GV(\d+)/" title="([^"]*)"><img[^>]*data-src="([^"]+)"[^>]*>(.*?)</a>', re.S)
        for m in pattern.finditer(html_text):
            vid, name, pic, inner = m.groups()
            if vid in seen:
                continue
            seen.add(vid)
            rm = re.search(r'public-list-prb[^>]*>([^<]*)<', inner)
            remarks = (rm.group(1).strip() if rm else "")
            videos.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._abs(pic),
                "vod_remarks": remarks,
            })
        return videos

    def _show_url(self, tid, pg, extend):
        extend = extend or {}
        segs = [str(tid), extend.get("month", ""), "", extend.get("genre", ""), extend.get("lang", ""), "", "", "", str(pg), "", "", ""]
        return HOST + "/show/" + "-".join(segs) + "/"

    def homeContent(self, filter):
        result = {"class": self.classes}
        if filter:
            result["filters"] = self.filters
        return result

    def homeVideoContent(self):
        html_text = self._fetch(HOST + "/")
        return {"list": self._cards(html_text)[:48]}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg)
        html_text = self._fetch(self._show_url(tid, pg, extend))
        videos = self._cards(html_text)
        pm = re.search(r'(\d+)\s*/\s*(\d+)页', html_text)
        pagecount = int(pm.group(2)) if pm else pg
        return {"list": videos, "page": pg, "pagecount": pagecount, "limit": 48, "total": pagecount * 48}

    def _text(self, html_text):
        t = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', html_text, flags=re.S)
        t = re.sub(r'<[^>]+>', ' ', t)
        t = t.replace('&nbsp;', ' ')
        return re.sub(r'\s+', ' ', t).strip()

    def detailContent(self, ids):
        did = ids[0]
        html_text = self._fetch(HOST + f"/GV{did}/")
        tm = re.search(r'<title>([^_<]+)', html_text)
        name = tm.group(1).strip() if tm else ""
        pm = re.search(r'class="detail-pic"><img[^>]*data-src="([^"]+)"', html_text)
        pic = self._abs(pm.group(1)) if pm else ""
        text = self._text(html_text)

        def grab(pat):
            m = re.search(pat, text)
            return m.group(1).strip() if m else ""

        status = grab(r'状态：\s*(.*?)\s*主演：')
        actor_raw = grab(r'主演：\s*(.*?)\s*导演')
        director = grab(r'导演\s*[:：]\s*(.*?)\s*<')
        if not director:
            director = grab(r'导演\s*[:：]\s*(\S+)')
        year = grab(r'年份：\s*(\d{4})')
        area = grab(r'地区：\s*(\S+)')
        genre = grab(r'类型：\s*(.*?)\s*(?:年份|地区|状态|主演|$)')
        intro = ""
        im = re.search(r'简介\s*角色(.*?)(?:展开|角色表)', text)
        if im:
            intro = re.sub(r'#\S+', '', im.group(1)).strip()
        eps_by_sid = {}
        order = []
        for m in re.finditer(r'href="/playGV(\d+)-(\d+)-(\d+)/"[^>]*>([^<]*)</a>', html_text):
            vid2, sid, nid, label = m.groups()
            if vid2 != str(did):
                continue
            if sid not in eps_by_sid:
                eps_by_sid[sid] = []
                order.append(sid)
            label = label.strip()
            if not label or label.isdigit():
                label = f"第{int(nid):02d}集"
            eps_by_sid[sid].append((int(nid), label))
        labels = re.findall(r'swiper-slide"[^>]*>\s*(?:<i[^>]*></i>)?\s*(?:&nbsp;)?\s*([^<]+?)\s*<span class="badge">(\d+)</span>', html_text)
        label_map = {}
        counts = {sid: len(eps_by_sid[sid]) for sid in order}
        used = set()
        for lab, cnt in labels:
            for sid in order:
                if sid not in used and counts.get(sid) == int(cnt):
                    label_map[sid] = lab.strip()
                    used.add(sid)
                    break
        if len(label_map) < len(order) and len(labels) == len(order):
            for sid, (lab, cnt) in zip(order, labels):
                if sid not in label_map:
                    label_map[sid] = lab.strip()
        froms = []
        urls = []
        for sid in order:
            eps = sorted(eps_by_sid[sid])
            lab = label_map.get(sid) or f"线路{sid}"
            froms.append(f"{LINE_NAME}-{lab}")
            urls.append("#".join(f"{label2}${did}-{sid}-{nid}" for nid, label2 in eps))
        content = "\n".join([
            DIVIDER_THICK,
            f"🦋 品牌：{BRAND_NAME}",
            NODE_LINE,
            f"📡 线路：{LINE_NAME}",
            f"👥 交流群：{SYNOPSIS_GROUP}",
            DIVIDER_THIN,
            MARKER,
            intro,
        ])
        actors = actor_raw.replace(',', ' ').split() if actor_raw else []
        vod = {
            "vod_id": str(did),
            "vod_name": name,
            "vod_pic": pic,
            "vod_year": year,
            "vod_area": area,
            "vod_remarks": status,
            "vod_actor": " ".join(actors) if actors else BRAND_ACTOR,
            "vod_director": director or BRAND_DIRECTOR,
            "vod_content": content,
            "type_name": genre,
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        data = json.loads(self._fetch(HOST + "/index.php/ajax/suggest", {"mid": 1, "wd": key, "limit": 50}))
        videos = []
        for item in data.get("list") or []:
            videos.append({
                "vod_id": str(item.get("id")),
                "vod_name": item.get("name") or "",
                "vod_pic": self._abs(item.get("pic") or ""),
                "vod_remarks": "",
            })
        return {"list": videos, "page": int(pg), "pagecount": 1, "limit": len(videos), "total": int(data.get("total") or len(videos))}

    def playerContent(self, flag, id, vipFlags):
        html_text = self._fetch(HOST + f"/playGV{id}/")
        m = re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*</script>', html_text, re.S)
        header = {"User-Agent": UA, "Referer": HOST + "/"}
        url = ""
        if m:
            try:
                data = json.loads(m.group(1))
                raw = data.get("url") or ""
                enc = int(data.get("encrypt") or 0)
                if enc == 2:
                    raw += "=" * (-len(raw) % 4)
                    url = unquote(base64.b64decode(raw).decode("utf-8", "ignore"))
                elif enc == 1:
                    url = unquote(raw)
                else:
                    url = raw
            except Exception:
                url = ""
        if url and (".m3u8" in url or ".mp4" in url):
            return {"parse": 0, "playUrl": "", "url": url, "header": header}
        if url:
            return {"parse": 1, "playUrl": "", "url": url, "header": header}
        return {"parse": 1, "playUrl": "", "url": HOST + f"/playGV{id}/", "header": header}

    def localProxy(self, param):
        return None

    def liveContent(self, url):
        return {"list": []}

    def manualVideoCheck(self):
        return False
