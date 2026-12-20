# -*- coding: utf-8 -*-
"""茅台资源 maotai_caiji.py 自己实现: MacCMS采集API https://caiji.maotaizy.cc/api.php/provide/vod (ac=detail带封面/播放, wd搜索);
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
NAME = "茅台资源"
API_URL = "https://caiji.maotaizy.cc/api.php/provide/vod"
DROP_TYPES = {'55', '34'}
ADULT_NAME = re.compile(r"伦理|三级|两性|写真|擦边|理论片|情色|成人")
CATS = [('new', '[影视]最新'), ('6', '[影视]动作片'), ('7', '[影视]爱情片'), ('8', '[影视]喜剧片'), ('9', '[影视]科幻片'), ('10', '[影视]恐怖片'), ('11', '[影视]剧情片'), ('12', '[影视]战争片'), ('13', '[影视]国产剧'), ('14', '[影视]香港剧'), ('15', '[影视]欧美剧'), ('16', '[影视]韩剧'), ('21', '[影视]泰国剧'), ('22', '[影视]日本剧'), ('23', '[影视]台湾剧'), ('25', '[影视]大陆综艺'), ('26', '[影视]日韩综艺'), ('27', '[影视]港台综艺'), ('28', '[影视]欧美综艺'), ('30', '[动漫]国产动漫'), ('31', '[动漫]日本动漫'), ('32', '[动漫]欧美动漫'), ('33', '[动漫]海外动漫'), ('43', '[短剧]重生民国'), ('44', '[短剧]穿越现代'), ('45', '[短剧]反转爽剧'), ('46', '[短剧]言情总裁'), ('47', '[短剧]现代都市'), ('48', '[短剧]古装仙侠'), ('49', '[短剧]悬疑烧脑')]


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

