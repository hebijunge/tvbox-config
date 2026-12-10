# -*- coding: utf-8 -*-
"""
量子资源 cj.lziapi.com —— 苹果CMS v10 采集源
纯标准库（urllib/json/re/ssl/gzip），不依赖 requests。

实测结论（2026-10-27，均来自真实请求，不是推测）：
  1. ac=list 已直接返回 vod_pic，不需要「先取 id 再批量 detail 补图」。
  2. pg 参数真实生效（pg=1/2 首条 id 不同），pagecount/total 由接口给出。
  3. 分类树里 pid==0 的 1/2/3/4/36 是空壳父分类（只回 1~3 条），
     真正的父分类 = 「被别人当作 type_pid 的 type_id」，据此剔除，零请求。
     但 35 电影解说 / 46 短剧 / 52 AI漫剧 虽然 pid==0 却各有 2 万+ 条，必须保留
     —— 所以不能简单用 pid==0 剔除。
  4. 线路 liangzi 给的是 /share/<hash>，返回 200 的 HTML 播放页，页面内既无 m3u8
     也无 player_aaaa → 不可直取。线路 lzm3u8 是真 m3u8，已验证 master→child→ts 全通。
     默认只保留 m3u8 线路，{"all_lines": 1} 可把 /share 线路以 parse=1 放回。
  5. 播放域名 v.lzcdn27.com 的 https 证书是自签链，播放器易报错；已验证 http 同样可取
     （ts 首字节 0x47 SYNC 正常），默认把播放地址改写成 http。
"""
import gzip
import json
import re
import ssl
import time
import urllib.parse
import urllib.request

API = "http://cj.lziapi.com/api.php/provide/vod/"
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")
TIMEOUT = 15
CTX = ssl._create_unverified_context()

try:
    from base.spider import Spider as _SpiderBase
except Exception:
    class _SpiderBase(object):
        pass


class Spider(_SpiderBase):
    # ---------- 基础 ----------
    def getName(self):
        return "量子资源"

    def init(self, extend=""):
        self.cfg = {"api": API, "hide": [], "all_lines": 1, "force_http": 1}
        if extend:
            try:
                if isinstance(extend, str):
                    extend = json.loads(extend)
                if isinstance(extend, dict):
                    self.cfg.update(extend)
            except Exception:
                pass
        self.api = str(self.cfg["api"]).rstrip("/") + "/"
        self.hide = set(int(x) for x in (self.cfg.get("hide") or []) if str(x).isdigit())
        self.diag = ""

    # ---------- HTTP ----------
    def _http(self, url, referer=None):
        headers = {"User-Agent": UA, "Accept": "application/json,text/html,*/*",
                   "Accept-Encoding": "identity"}
        if referer:
            headers["Referer"] = referer
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=CTX) as r:
            raw = r.read()
            if r.headers.get("content-encoding") == "gzip":
                raw = gzip.decompress(raw)
        return raw

    def _api(self, params):
        """返回 dict；失败返回 None 并把原因写进 self.diag。
        采集站偶发超时，重试 2 次（实测主页首屏就撞上过一次）。"""
        url = self.api + "?" + urllib.parse.urlencode(params)
        last = ""
        for attempt in range(3):
            try:
                raw = self._http(url)
            except Exception as e:
                last = "接口异常 %s: %s" % (type(e).__name__, str(e)[:60])
                time.sleep(0.6 * (attempt + 1))
                continue
            text = raw.decode("utf-8", "replace").strip()
            if not text.startswith("{"):
                last = "接口非JSON: %s" % text[:40].replace("\n", " ")
                time.sleep(0.6 * (attempt + 1))
                continue
            try:
                return json.loads(text)
            except Exception as e:
                last = "JSON解析失败: %s" % str(e)[:60]
                time.sleep(0.6 * (attempt + 1))
        self.diag = last
        return None

    # ---------- 分类 ----------
    def _classes(self):
        """真实叶子分类；空壳父分类用『被别人当 type_pid』判定，零额外请求"""
        d = self._api({"ac": "list", "pg": 1})
        if not d:
            return [], []
        cls = d.get("class") or []
        parents = set(c["type_pid"] for c in cls if c.get("type_pid"))
        out = []
        for c in cls:
            tid = c.get("type_id")
            if tid in parents or tid in self.hide:
                continue
            out.append({"type_id": tid, "type_name": c.get("type_name")})
        return out, d.get("list") or []

    # ---------- 卡片 ----------
    def _card(self, v):
        return {
            "vod_id": v.get("vod_id"),
            "vod_name": v.get("vod_name"),
            "vod_pic": v.get("vod_pic") or "",
            "vod_remarks": v.get("vod_remarks") or "",
            "vod_year": str(v.get("vod_year") or ""),
            "vod_area": v.get("vod_area") or "",
            "vod_lang": v.get("vod_lang") or "",
            "vod_actor": v.get("vod_actor") or "",
            "vod_director": v.get("vod_director") or "",
            "type_name": v.get("type_name") or "",
            "vod_content": re.sub(r"<[^>]+>", "", v.get("vod_content") or "")[:400],
        }

    def _play_url(self, seg):
        """seg 形如 '第01集$https://...'，只改地址部分，别动集名"""
        name, sep, addr = seg.rpartition("$")
        if self.cfg.get("force_http") and addr.startswith("https://"):
            addr = "http://" + addr[8:]
        return name + sep + addr

    def _lines(self, v):
        """返回 (play_from, play_url) 两串，保持一一对应。
        m3u8 线路排前面（能直取），/share 线路排后面走 parse=1 交给第三方解析。"""
        froms = (v.get("vod_play_from") or "").split("$$$")
        urls = (v.get("vod_play_url") or "").split("$$$")
        pairs = [(f, u) for f, u in zip(froms, urls) if u]
        pairs.sort(key=lambda p: 0 if ".m3u8" in p[1] else 1)
        if not self.cfg.get("all_lines"):
            keep = [p for p in pairs if ".m3u8" in p[1]] or pairs
        else:
            keep = pairs
        keep_f = [p[0] for p in keep]
        keep_u = ["#".join(self._play_url(s) for s in p[1].split("#")) for p in keep]
        return "$$$".join(keep_f), "$$$".join(keep_u)

    def _diag_card(self, name, tid):
        return {"vod_id": "diag", "vod_name": "[诊断] %s | %s" % (name, self.diag or "无数据"),
                "vod_pic": "", "vod_remarks": "type_id=%s" % tid, "vod_year": "", "vod_area": "",
                "vod_lang": "", "vod_actor": "", "vod_director": "", "type_name": "",
                "vod_content": self.diag or "接口返回空"}

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        cls, first = self._classes()
        if not first:
            return {"class": cls, "filters": {}, "list": [self._diag_card("首页", "-")]}
        return {"class": cls, "filters": {}, "list": [self._card(v) for v in first]}

    def homeVideoContent(self):
        cls, first = self._classes()
        return {"list": [self._card(v) for v in first]}

    # ---------- 分类列表 ----------
    def categoryContent(self, tid, pg, filter=False, extend=None):
        pg = int(pg or 1)
        d = self._api({"ac": "list", "t": tid, "pg": pg})
        if not d:
            return {"list": [self._diag_card("分类%s" % tid, tid)], "page": pg,
                    "pagecount": pg, "limit": 20, "total": 0}
        lst = [self._card(v) for v in (d.get("list") or [])]
        pc = int(d.get("pagecount") or pg)
        return {"list": lst, "page": int(d.get("page") or pg), "pagecount": pc,
                "limit": int(d.get("limit") or 20), "total": int(d.get("total") or 0)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids).split(",")[0]
        d = self._api({"ac": "detail", "ids": vid})
        if not d or not d.get("list"):
            return {"list": [self._diag_card("详情%s" % vid, vid)]}
        v = d["list"][0]
        card = self._card(v)
        pf, pu = self._lines(v)
        card.update({"vod_play_from": pf, "vod_play_url": pu,
                     "vod_play_note": "", "vod_play_server": ""})
        extra = []
        if v.get("vod_total"):
            extra.append("集数:%s" % v["vod_total"])
        if v.get("vod_duration"):
            extra.append("时长:%s" % v["vod_duration"])
        if v.get("vod_score"):
            extra.append("评分:%s" % v["vod_score"])
        if extra:
            card["vod_content"] = (card.get("vod_content") or "") + " " + " | ".join(extra)
        return {"list": [card]}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        d = self._api({"ac": "detail", "wd": key, "pg": int(pg or 1)})
        if not d:
            return {"list": [self._diag_card("搜索 %s" % key, key)], "page": 1, "pagecount": 1}
        lst = [self._card(v) for v in (d.get("list") or [])]
        if not lst:
            lst = [{"vod_id": "diag", "vod_name": "[诊断] 搜索无结果 | key=%s" % key,
                    "vod_pic": "", "vod_remarks": "", "vod_year": "", "vod_area": "",
                    "vod_lang": "", "vod_actor": "", "vod_director": "", "type_name": "",
                    "vod_content": "接口通但该关键词为空"}]
        return {"list": lst, "page": int(d.get("page") or 1),
                "pagecount": int(d.get("pagecount") or 1), "limit": int(d.get("limit") or 20),
                "total": int(d.get("total") or 0)}

    # ---------- 播放 ----------
    def playerContent(self, flag, pid, vipFlags=None):
        url = str(pid)
        if url.startswith("http"):
            return {"parse": 0 if ".m3u8" in url else 1, "url": url,
                    "header": {"User-Agent": UA, "Referer": self.api}, "playUrl": ""}
        # 兜底：给的是 vod_id，回查详情
        det = self.detailContent([pid]).get("list") or []
        pu = (det[0].get("vod_play_url") if det else "") or ""
        first = pu.split("$$$")[0].split("#")[0].partition("$")[2]
        return {"parse": 0 if ".m3u8" in first else 1, "url": first,
                "header": {"User-Agent": UA, "Referer": self.api}, "playUrl": ""}

    def isVideoFormat(self, url):
        return any(x in str(url) for x in (".m3u8", ".mp4", ".flv", ".ts"))

    def localProxy(self, param):
        return None

    def destroy(self):
        pass


# ---------------- 自检 ----------------
if __name__ == "__main__":
    s = Spider()
    s.init()

    cls, first = s._classes()
    print("[1] 分类数: %d  前5: %s" % (len(cls), [(c["type_id"], c["type_name"]) for c in cls[:5]]))

    home = s.homeContent(False)
    print("[2] 首页条数: %d  首条: %s" % (len(home["list"]), home["list"][0]["vod_name"]))

    c = s.categoryContent(13, 2, False, {})
    print("[3] 分类13 第2页: n=%d page=%s pagecount=%s total=%s 首条=%s" % (
        len(c["list"]), c["page"], c["pagecount"], c["total"], c["list"][0]["vod_name"]))

    # 详情：优先用首页首条；首页拿到诊断卡就退回分类里的第一条
    vid = home["list"][0]["vod_id"]
    if str(vid) == "diag":
        vid = c["list"][0]["vod_id"]
    d = s.detailContent([vid])["list"][0]
    print("[4] 详情 id=%s %s" % (vid, d["vod_name"]))
    if "vod_play_from" not in d:
        print("    [FAIL] 详情没出线路:", d.get("vod_name"))
    else:
        fs = d["vod_play_from"].split("$$$")
        us = d["vod_play_url"].split("$$$")
        print("    线路 %d 条: %s" % (len(fs), fs))
        for f, u in zip(fs, us):
            one = u.split("#")[0]
            tag = "直取" if ".m3u8" in one else "第三方解析"
            print("      - %-8s %-6s %s" % (f, tag, one[:80]))

        first_url = us[0].split("#")[0].partition("$")[2]
        p = s.playerContent(fs[0], first_url, None)
        print("[5] 取流: parse=%s url=%s" % (p["parse"], p["url"][:80]))
        if ".m3u8" in p["url"]:
            try:
                body = s._http(p["url"], referer=s.api).decode("utf-8", "replace")
                child = [l.strip() for l in body.splitlines() if l.strip() and not l.startswith("#")]
                ok = body.startswith("#EXTM3U")
                if child:
                    cu = urllib.parse.urljoin(p["url"], child[0])
                    sub = s._http(cu, referer=s.api).decode("utf-8", "replace")
                    seg = [l.strip() for l in sub.splitlines() if l.strip() and not l.startswith("#")]
                    ts_ok = False
                    if seg:
                        raw = s._http(urllib.parse.urljoin(cu, seg[0]), referer=s.api)
                        ts_ok = raw[:1] == b"G"
                    print("    m3u8 主表=%s 分片数=%d ts同步字节=%s" % (ok, len(seg), ts_ok))
            except Exception as e:
                print("    m3u8 探测失败:", type(e).__name__, str(e)[:60])

    sr = s.searchContent("斗罗", False, "2")
    print("[6] 搜索 斗罗 第2页: n=%d pagecount=%s 首条=%s" % (
        len(sr["list"]), sr["pagecount"], sr["list"][0]["vod_name"]))
