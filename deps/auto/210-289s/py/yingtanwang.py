# -*- coding: utf-8 -*-
# @version 1.0.0
"""
影探网（m.zhuayong.com）TVBox T4 源 —— 单文件分发版
====================================================
【别人怎么用】这一个文件就是全部，不需要任何配套文件：
  1) 播放器须支持 Python 源（type 4）；
  2) 支持导入本地 py 源的播放器直接选文件；用标准配置的把下面一行
     加进自己配置的 sites（api 路径按实际存放位置改）：
     {"key":"zhuayong","name":"影探网","type":4,"api":"./影探网.py","searchable":1,"quickSearch":1}
  3) 不需要账号、key 或任何设置。

站点画像（2026-11-12 实测）：
    标准 MacCMS + stui 手机模板，数据全在 HTML 里，无签名、无加密接口。
      首页   GET  /
      分类   POST /ytwc/{slug}/        form: page=N（slug 见下方 CATS）
      搜索   POST /yins/               form: wd=关键词&mid=1&page=N
             实测必须带 mid=1，否则中文关键词返回空列表；
             站点按拼音建索引，中文能搜全名，拼音全拼/首字母命中率更高。
      详情   GET  /yind/{id}/
      选集   GET  /play-eps/{id}-{sid}/  → JSON [{"t":"第01集","u":"/play/..."}]
      播放   GET  /play/{id}-{sid}-{n}/  页面内 var videoSrc = "https:\\/\\/...m3u8"
    线路 sid（BF/FF/HN/DB…）由详情页 tab 动态下发，非首屏线路的选集是
    懒加载的，所以详情统一走 /play-eps 取全量选集，不解析首屏 HTML。
    片源是第三方 CDN 的 HLS，部分 AES-128，播放时需带 Referer 头。
"""
import html as html_lib
import json
import re

import requests

from base.spider import Spider as BaseSpider

HOST = "https://m.zhuayong.com"
PAGE_SIZE = 30

# 分类：频道页（电影/电视剧/动漫/综艺）本身不带分页，真正的列表在下面的子分类
# slug 即 /ytwc/{slug}/ 的路径段
CATS = [
    ("电影", [
        ("dongzuopian", "动作片"), ("xijupian", "喜剧片"), ("aiqingpian", "爱情片"),
        ("lunlipian", "伦理片"), ("kehuanpian", "科幻片"), ("kongbupian", "恐怖片"),
        ("juqingpian", "剧情片"), ("zhanzhengpian", "战争片"), ("fanzuipian", "犯罪片"),
        ("guzhuangpian", "古装片"),
    ]),
    ("电视剧", [
        ("guochanju", "国产剧"), ("duanju", "短剧"), ("hanju", "韩剧"),
        ("oumeiju", "欧美剧"), ("riju", "日剧"), ("gangju", "港剧"),
        ("taiju", "泰剧"), ("taiwanju", "台剧"),
    ]),
    ("动漫", [
        ("guochandongman", "国产动漫"), ("rimanhanman", "日韩动漫"),
        ("dongmandianying", "动漫电影"), ("oumeidongman", "欧美动漫"),
        ("jingdiandonghua", "经典动画"),
    ]),
    ("综艺", [
        ("daluzongyi", "大陆综艺"), ("gangtaizongyi", "港台综艺"),
        ("rihanzongyi", "日韩综艺"), ("oumeizongyi", "欧美综艺"),
    ]),
    ("纪录片", [
        ("jilupian", "纪录片"),
    ]),
]


class Spider(BaseSpider):
    def getName(self):
        return "影探网"

    def init(self, extend=""):
        self.host = HOST
        self.headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
                          "AppleWebKit/605.1.15 (KHTML, like Gecko) "
                          "Version/16.6 Mobile/15E148 Safari/604.1",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.host + "/",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        if extend:
            try:
                ext = json.loads(extend) if isinstance(extend, str) else dict(extend)
                if isinstance(ext, dict) and ext.get("proxy"):
                    p = str(ext["proxy"])
                    self.session.proxies = {"http": "http://" + p, "https": "http://" + p}
            except Exception:
                pass

    # ---------------- 基础 ----------------
    def _req(self, path, data=None, retries=2):
        url = path if str(path).startswith("http") else self.host + str(path)
        for _ in range(retries + 1):
            try:
                if data is None:
                    r = self.session.get(url, timeout=20)
                else:
                    r = self.session.post(url, data=data, timeout=20)
                if r.status_code == 200:
                    r.encoding = "utf-8"
                    return r.text
            except Exception:
                continue
        return ""

    @staticmethod
    def _clean(t):
        t = html_lib.unescape(str(t or ""))
        t = re.sub(r"<[^>]+>", "", t)
        return re.sub(r"\s+", " ", t).strip()

    def _abs(self, url):
        url = str(url or "").strip()
        if not url or url.startswith("data:"):
            return ""
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("/"):
            return self.host + url
        return url

    @staticmethod
    def _page_result(page, pagecount, vods, total=None):
        return {"list": vods, "page": page, "pagecount": max(1, pagecount),
                "limit": PAGE_SIZE, "total": total if total is not None else len(vods)}

    # ---------------- HTML 解析 ----------------
    def _list(self, text):
        """从列表页/搜索页/首页里抽影片卡片（只认 /yind/{id}/ 的封面链接）"""
        vods, seen = [], set()
        for tag in re.findall(r"<a\b[^>]*class=\"[^\"]*stui-vodlist__thumb[^\"]*\"[^>]*>", text):
            hm = re.search(r'href="(/yind/(\d+)/)"', tag)
            if not hm:
                continue
            vid = hm.group(2)
            if vid in seen:
                continue
            tm = re.search(r'title="([^"]*)"', tag)
            pm = re.search(r'data-original="([^"]*)"', tag) or re.search(r'src="([^"]*)"', tag)
            pic = self._abs(pm.group(1)) if pm else ""
            if pic.endswith("load.gif"):
                pic = ""
            seen.add(vid)
            vods.append({"vod_id": vid,
                         "vod_name": self._clean(tm.group(1) if tm else ""),
                         "vod_pic": pic,
                         "vod_remarks": ""})
        return vods

    @staticmethod
    def _pagecount(html, fallback=1):
        m = re.search(r"var\s+tot\s*=\s*(\d+)", html)
        if m:
            return int(m.group(1))
        m = re.search(r'searchGoPage\(\s*(\d+)\s*\)">尾页', html)
        if m:
            return int(m.group(1))
        m = re.search(r'catOpenPicker\(this,\s*\d+\s*,\s*(\d+)', html)
        if m:
            return int(m.group(1))
        return fallback

    # ---------------- 分类 ----------------
    def homeContent(self, filter):
        classes = []
        for top, subs in CATS:
            for slug, name in subs:
                classes.append({"type_id": slug,
                                "type_name": top + "·" + name if top != name else name})
        return {"class": classes}

    def homeVideoContent(self):
        return {"list": self._list(self._req("/"))[:60]}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg or 1)
        slug = str(tid or "").strip()
        if slug.isdigit():
            return self._page_result(page, page, [])
        html = self._req("/ytwc/%s/" % slug, {"page": page})
        vods = self._list(html)
        pages = self._pagecount(html, page)
        return self._page_result(page, pages, vods, pages * PAGE_SIZE)

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick, pg="1"):
        page = int(pg or 1)
        html = self._req("/yins/", {"wd": str(key or ""), "mid": 1, "page": page})
        vods = self._list(html)
        pages = self._pagecount(html, page)
        return self._page_result(page, pages, vods, pages * PAGE_SIZE)

    # ---------------- 详情 ----------------
    def detailContent(self, ids):
        result = {"list": []}
        if isinstance(ids, str):
            ids = [ids]
        for vid in ids:
            try:
                item = self._detail(str(vid))
                if item:
                    result["list"].append(item)
            except Exception:
                continue
        return result

    def _detail(self, vid):
        vid = re.sub(r"\D", "", str(vid).rstrip("/").split("/")[-1]) or str(vid)
        html = self._req("/yind/%s/" % vid)
        if not html:
            return {}

        def pick(pattern, src=html):
            m = re.search(pattern, src, re.S)
            return self._clean(m.group(1)) if m else ""

        name = pick(r'<h1 class="title">(.*?)</h1>')
        pic = pick(r'<div class="stui-content__thumb">[\s\S]*?data-original="([^"]+)"')
        if not pic:
            pic = pick(r'<div class="stui-content__thumb">[\s\S]*?src="([^"]+)"')
            if pic.endswith("load.gif"):
                pic = ""
        remarks = pick(r'<span class="pic-text text-right">(.*?)</span>')
        type_name = pick(r"类型：</span>(.*?)<")
        area = pick(r"地区：</span>(.*?)<")
        year = pick(r"年份：</span>(.*?)<")
        actor = pick(r"主演：</span>(.*?)</p>")
        director = pick(r"导演：</span>(.*?)</p>")
        content = pick(r'id="desc"[\s\S]*?<p class="col-pd">([\s\S]*?)</p>')
        if not content:
            content = pick(r'<p class="desc hidden-xs">([\s\S]*?)<a href="#desc">')

        vod = {"vod_id": vid,
               "vod_name": name,
               "vod_pic": self._abs(pic),
               "type_name": type_name,
               "vod_year": year,
               "vod_area": area,
               "vod_actor": actor,
               "vod_director": director,
               "vod_remarks": remarks,
               "vod_content": content}

        # 线路 tab 名称 + 各自 sid（懒加载线路的选集由 play-eps 接口取）
        line_names = {}
        for idx, tname in re.findall(r'switchPlayLine\(\s*(\d+)\s*\)"[^>]*>([^<]+)</a>', html):
            line_names[int(idx)] = self._clean(tname)
        panes = re.findall(r'id="playline(\d+)"[^>]*data-sid="(\d+)"', html)

        play_from, play_url = [], []
        for idx_s, sid in panes:
            idx = int(idx_s)
            eps = self._eps(vid, sid)
            if not eps:
                continue
            eps.sort(key=lambda e: e["_n"])
            play_from.append(line_names.get(idx) or ("线路%s" % (idx + 1)))
            play_url.append("#".join(
                "%s$%s" % (e["t"] or ("第%d集" % (i + 1)), e["u"]) for i, e in enumerate(eps)))
        if play_from:
            vod["vod_play_from"] = "$$$".join(play_from)
            vod["vod_play_url"] = "$$$".join(play_url)
        return vod

    def _eps(self, vid, sid):
        raw = self._req("/play-eps/%s-%s/" % (vid, sid))
        try:
            data = json.loads(raw or "[]")
        except Exception:
            return []
        out = []
        for i, e in enumerate(data if isinstance(data, list) else []):
            if not isinstance(e, dict):
                continue
            u = str(e.get("u") or "")
            if not u:
                continue
            m = re.search(r"-(\d+)/?$", u)
            out.append({"t": self._clean(e.get("t") or ""),
                        "u": self._abs(u),
                        "_n": int(m.group(1)) if m else i})
        return out

    # ---------------- 播放 ----------------
    def playerContent(self, flag, id, vipFlags):
        play_url = self._abs(id)
        html = self._req(play_url)
        url = ""
        m = re.search(r'var\s+videoSrc\s*=\s*["\']([^"\']+)["\']', html)
        if m:
            url = m.group(1).replace("\\/", "/").replace("\\u002F", "/").strip()
        if not url:
            m = re.search(r'https?://[^"\'\\\s]+?\.m3u8[^"\'\\\s]*', html)
            if m:
                url = m.group(0).replace("\\/", "/")
        header = {"User-Agent": self.headers["User-Agent"],
                  "Referer": self.host + "/"}
        if not url:
            return {"parse": 0, "playUrl": "", "url": "", "header": header}
        if not self.isVideoFormat(url):
            return {"parse": 1, "playUrl": "", "url": url, "header": header}
        return {"parse": 0, "playUrl": "", "url": url, "header": header}

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|ts)(\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, "text/plain", b"", {}]
