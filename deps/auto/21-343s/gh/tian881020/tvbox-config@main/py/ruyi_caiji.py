# -*- coding: utf-8 -*-
"""如意资源 ruyi_caiji.py 自己实现: MacCMS采集API https://cj.rycjapi.com/api.php/provide/vod (ac=detail带封面/播放, wd搜索);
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
NAME = "如意资源"
API_URL = "https://cj.rycjapi.com/api.php/provide/vod"
DROP_TYPES = {'34'}
ADULT_NAME = re.compile(r"伦理|三级|两性|写真|擦边|理论片|情色|成人")
CATS = [('new', '[影视]最新'), ('7', '[影视]喜剧片'), ('6', '[影视]动作片'), ('8', '[影视]爱情片'), ('9', '[影视]科幻片'), ('10', '[影视]恐怖片'), ('11', '[影视]剧情片'), ('12', '[影视]战争片'), ('13', '[影视]国产剧'), ('14', '[影视]香港剧'), ('15', '[影视]韩国剧'), ('16', '[影视]欧美剧'), ('21', '[影视]台湾剧'), ('22', '[影视]日本剧'), ('24', '[影视]泰国剧'), ('25', '[影视]大陆综艺'), ('26', '[影视]港台综艺'), ('27', '[影视]日韩综艺'), ('28', '[影视]欧美综艺'), ('29', '[动漫]国产动漫'), ('30', '[动漫]日韩动漫'), ('31', '[动漫]欧美动漫'), ('32', '[动漫]港台动漫'), ('33', '[动漫]海外动漫')]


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

