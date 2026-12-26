# -*- coding: utf-8 -*-
"""金鹰资源 jinying_caiji.py 自己实现: MacCMS采集API https://jyzyapi.com/provide/vod/from/jinyingm3u8/at/json (ac=detail带封面/播放, wd搜索);
成人/伦理/擦边分类不设栏, 违规标题过滤, 播放只保留m3u8/mp4直链线路(parse=0)。
首页快照秒开+后台刷新; 移动UA; 单请求5s/总12s; 失败显示原因不缓存失败。"""
import sys, re, json, time, zlib, base64, html, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        sys.path.append("..")
        from base.spider import Spider as _Base
    except Exception:
        try:
            from spider import Spider as _Base
        except Exception:
            class _Base(object):
                pass

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"未成年|偷拍|乱伦|萝莉|少女|幼女|强奸|迷奸|incest|voyeur|"
                 r"upskirt|hidden.?cam|underage|loli|preteen|rape|伦理|三级|擦边", re.I)
SNAP_B64 = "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"
NAME = "金鹰资源"
API_URL = "https://jyzyapi.com/provide/vod/from/jinyingm3u8/at/json"
DROP_TYPES = {'8', '47'}
ADULT_NAME = re.compile(r"伦理|三级|两性|写真|擦边|理论片|情色|成人")
CATS = [('new', '[影视]最新'), ('3', '[影视]欧美剧'), ('4', '[影视]香港剧'), ('5', '[影视]韩剧'), ('6', '[影视]日剧'), ('7', '[影视]马泰剧'), ('9', '[影视]动作片'), ('10', '[影视]爱情片'), ('11', '[影视]喜剧片'), ('12', '[影视]科幻片'), ('13', '[影视]恐怖片'), ('14', '[影视]剧情片'), ('15', '[影视]战争片'), ('20', '[影视]内地剧'), ('24', '[动漫]中国动漫'), ('25', '[动漫]日本动漫'), ('26', '[动漫]欧美动漫'), ('28', '[影视]台湾剧'), ('36', '[影视]大陆综艺'), ('37', '[影视]日韩综艺'), ('38', '[影视]港台综艺'), ('39', '[影视]欧美综艺'), ('40', '[短剧]古装仙侠'), ('41', '[短剧]现代都市'), ('42', '[短剧]穿越年代'), ('43', '[短剧]言情总裁'), ('44', '[短剧]重生民国'), ('45', '[短剧]反转爽剧'), ('46', '[短剧]脑洞悬疑'), ('48', '[动漫]AI漫剧')]


class Spider(_Base):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        p = urllib.parse.urlparse(API_URL)
        self.host = p.scheme + "://" + p.netloc
        self.headers = {"User-Agent": UA, "Referer": self.host + "/",
                        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}
        self._cache = {}
        self._snap = None
        self._live_home = None

    def getName(self):
        return NAME

    def init(self, extend=""):
        pass

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|mp3|m4a|flv)(\?|$|/)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def localProxy(self, param):
        return None

    def action(self, action):
        return None

    def destroy(self):
        pass

    # ---------- http: single 5s, caller deadline 12s, success-only cache ----------
    def _req(self, url, deadline=None):
        if deadline and time.time() > deadline:
            raise IOError("超时")
        if requests is not None:
            r = requests.get(url, headers=self.headers, timeout=5, verify=False)
            if r.status_code != 200:
                raise IOError("HTTP %s" % r.status_code)
            return r.text
        req = urllib.request.Request(url, headers=self.headers, method="GET")
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status != 200:
                raise IOError("HTTP %s" % resp.status)
            return resp.read().decode("utf-8", "ignore")

    def _text(self, url, deadline=None):
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        last = None
        for _ in range(2):
            try:
                t = self._req(url, deadline=deadline)
                json.loads(t)  # 非JSON(域名停放/拦截页)视为失败,不缓存
                self._cache[url] = (time.time(), t)
                return t
            except Exception as e:
                last = e
                if deadline and time.time() > deadline:
                    break
        raise last or IOError("请求失败")

    def _err(self, e):
        msg = str(e)[:80] or e.__class__.__name__
        return {"list": [{"vod_id": "err", "vod_name": "加载失败:" + msg,
                          "vod_pic": "", "vod_remarks": "点开重试"}],
                "page": 1, "pagecount": 1, "limit": 1, "total": 1}

    def _clean(self, s):
        return html.unescape(re.sub(r"<[^>]+>", "", str(s or ""))).strip()

    def _ok(self, name):
        return bool(name) and not BAD.search(name)

    # ---------- home: snapshot instant + background refresh ----------
    def _snapshot(self):
        if self._snap is None and SNAP_B64 and not SNAP_B64.startswith("__"):
            try:
                self._snap = json.loads(zlib.decompress(
                    base64.b64decode(SNAP_B64)).decode("utf-8"))
            except Exception:
                self._snap = {}
        return self._snap or {}

    def _fetch_home(self):
        deadline = time.time() + 12
        return {"class": self._classes(),
                "list": self._home_list(deadline)}

    def homeContent(self, filter=False):
        if self._live_home:
            return self._live_home
        snap = self._snapshot()
        if snap.get("list"):
            def refresh():
                try:
                    h = self._fetch_home()
                    if h.get("list"):
                        self._live_home = h
                except Exception:
                    pass
            threading.Thread(target=refresh, daemon=True).start()
            return snap
        try:
            h = self._fetch_home()
            if not h.get("list"):
                raise IOError("首页为空")
            self._live_home = h
            return h
        except Exception as e:
            r = self._err(e)
            r["class"] = self._classes()
            return r

    def homeVideoContent(self):
        return {"list": self.homeContent(False).get("list", [])}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            lst, pagecount = self._category(str(tid), int(pg or 1),
                                            time.time() + 12)
            if not lst:
                raise IOError("分类为空")
            return {"list": lst, "page": int(pg or 1),
                    "pagecount": pagecount or int(pg or 1),
                    "limit": len(lst), "total": len(lst) * (pagecount or 1)}
        except Exception as e:
            return self._err(e)

    def searchContent(self, key, quick=False, pg="1"):
        if BAD.search(key or ""):
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}
        try:
            lst = self._search(key, int(pg or 1), time.time() + 12)
            return {"list": lst, "page": int(pg or 1), "pagecount": 1,
                    "limit": len(lst), "total": len(lst)}
        except Exception as e:
            return self._err(e)

    def detailContent(self, ids):
        try:
            lst = self._detail([str(i) for i in (ids or [])], time.time() + 12)
            if not lst:
                raise IOError("详情为空/无直链")
            return {"list": lst}
        except Exception as e:
            return self._err(e)

    def playerContent(self, flag, id, vipFlags=None):
        try:
            url, headers = self._player(flag or "", str(id), time.time() + 12)
            if not url:
                raise IOError("未解析出播放地址")
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": headers or {"User-Agent": UA,
                                           "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 0, "playUrl": "", "url": "",
                    "msg": "加载失败:" + str(e)[:80]}

    # ---------- MacCMS provide API ----------
    def _api(self, params, deadline):
        q = urllib.parse.urlencode(params)
        sep = "&" if "?" in API_URL else "?"
        d = json.loads(self._text(API_URL + sep + q, deadline=deadline))
        return d if isinstance(d, dict) else {}

    def _cards(self, items):
        out, seen = [], set()
        for v in items or []:
            vid = str(v.get("vod_id") or "")
            name = self._clean(v.get("vod_name") or "")
            if not vid or vid in seen or not self._ok(name):
                continue
            if str(v.get("type_id")) in DROP_TYPES:
                continue
            if ADULT_NAME.search(str(v.get("type_name") or "")):
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": v.get("vod_pic") or "",
                        "vod_remarks": v.get("vod_remarks") or ""})
        return out

    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _home_list(self, deadline):
        d = self._api({"ac": "detail", "pg": 1}, deadline)
        return self._cards(d.get("list"))[:36]

    def _category(self, tid, pg, deadline):
        if tid in DROP_TYPES:
            return [], 1
        p = {"ac": "detail", "pg": pg}
        if tid not in ("new", "0", ""):
            p["t"] = tid
        d = self._api(p, deadline)
        return self._cards(d.get("list")), int(d.get("pagecount") or 1)

    def _search(self, key, pg, deadline):
        try:
            d = self._api({"ac": "detail", "wd": key, "pg": pg}, deadline)
        except Exception:
            return []  # 部分采集站搜索返回纯文本"暂不支持搜索"
        if not d.get("list"):
            return []  # 如茅台 code=1002 forbids keyword search
        return self._cards(d.get("list"))

    def _play_lines(self, v):
        """只保留m3u8/mp4直链线路; /play/xxx 补 /index.m3u8; share页丢弃。"""
        froms = str(v.get("vod_play_from") or "播放").split("$$$")
        urls = str(v.get("vod_play_url") or "").split("$$$")
        keep_from, keep_url = [], []
        for i, block in enumerate(urls):
            eps = []
            for ep in block.split("#"):
                if "$" not in ep:
                    continue
                ep_name, ep_url = ep.split("$", 1)
                ep_url = ep_url.strip()
                if re.search(r"/play/[^/]+$", ep_url):
                    ep_url = ep_url + "/index.m3u8"
                if not re.search(r"\.(m3u8|mp4)(\?|$)", ep_url, re.I):
                    continue
                eps.append(self._clean(ep_name).replace("$", " ").replace("#", " ")[:30]
                           + "$" + ep_url)
            if eps and "#".join(eps) not in keep_url:
                keep_from.append(froms[i] if i < len(froms) else "线路%d" % (i + 1))
                keep_url.append("#".join(eps))
        return "$$$".join(keep_from), "$$$".join(keep_url)

    def _detail(self, ids, deadline):
        d = self._api({"ac": "detail", "ids": ",".join(ids)}, deadline)
        out = []
        for v in d.get("list") or []:
            name = self._clean(v.get("vod_name") or "")
            if not self._ok(name):
                continue
            if str(v.get("type_id")) in DROP_TYPES:
                continue
            if ADULT_NAME.search(str(v.get("type_name") or "")):
                continue
            play_from, play_url = self._play_lines(v)
            if not play_url:
                continue
            out.append({
                "vod_id": str(v.get("vod_id")), "vod_name": name,
                "vod_pic": v.get("vod_pic") or "",
                "vod_remarks": v.get("vod_remarks") or "",
                "vod_year": str(v.get("vod_year") or ""),
                "vod_area": v.get("vod_area") or "",
                "vod_actor": v.get("vod_actor") or "",
                "vod_director": v.get("vod_director") or "",
                "vod_content": self._clean(v.get("vod_content") or ""),
                "vod_play_from": play_from,
                "vod_play_url": play_url})
        return out

    def _player(self, flag, id, deadline):
        if id.startswith("http"):
            if re.search(r"/play/[^/]+$", id):
                id = id + "/index.m3u8"
            return id, None
        raise IOError("播放地址无效")

