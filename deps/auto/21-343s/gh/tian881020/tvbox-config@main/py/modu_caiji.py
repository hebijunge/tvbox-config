# -*- coding: utf-8 -*-
"""[影视]魔都资源 modu_caiji.py 自写源(哈基米索引100): MacCMS采集/T4接口 https://www.mdzyapi.com/api.php/provide/vod
规格: 单文件Spider五接口+契约方法, 首页快照秒开+后台刷新, 移动UA,
单请求5s/总12s, 失败显示原因不缓存失败, 播放parse=0只保留m3u8/mp4直链,
成人/伦理/里番等分类不设栏且标题过滤违规词, 分类统一[影视]前缀。"""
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
BAD = re.compile(r"未成年|偷拍|乱伦|萝莉|幼女|强奸|迷奸|incest|voyeur|"
                 r"upskirt|hidden.?cam|underage|loli|preteen|rape", re.I)
ADULT_NAME = re.compile(r"伦理|理论|情色|成人|三级|两性|写真|擦边|里番|福利|激情|黄色|色情")
NAME = "[影视]魔都资源"
API_URL = "https://www.mdzyapi.com/api.php/provide/vod"
SNAP_B64 = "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"
FALLBACK_CATS = [('new', '[影视]最新'), ('1', '[影视]国产动漫'), ('2', '[影视]日韩动漫'), ('3', '[影视]欧美动漫'), ('4', '[影视]港台动漫'), ('5', '[影视]动漫电影'), ('10', '[影视]动作片'), ('11', '[影视]喜剧片'), ('12', '[影视]爱情片'), ('13', '[影视]科幻片'), ('14', '[影视]恐怖片'), ('15', '[影视]剧情片'), ('16', '[影视]战争片'), ('17', '[影视]惊悚片'), ('18', '[影视]家庭片'), ('19', '[影视]古装片'), ('20', '[影视]历史片'), ('21', '[影视]悬疑片'), ('22', '[影视]犯罪片'), ('23', '[影视]灾难片'), ('24', '[影视]记录片'), ('25', '[影视]短片'), ('26', '[影视]国产剧'), ('27', '[影视]香港剧'), ('28', '[影视]韩国剧'), ('29', '[影视]欧美剧'), ('30', '[影视]台湾剧'), ('31', '[影视]日本剧'), ('32', '[影视]海外剧'), ('33', '[影视]泰国剧'), ('34', '[影视]大陆综艺'), ('35', '[影视]港台综艺'), ('36', '[影视]日韩综艺'), ('37', '[影视]欧美综艺'), ('38', '[影视]短剧'), ('41', '[影视]足球'), ('42', '[影视]AI漫剧')]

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
        self._cats = None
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
        return [404, "text/plain", b"", {}]
    def action(self, action):
        return None
    def destroy(self):
        pass
    def _req(self, url, deadline=None):
        if deadline and time.time() > deadline:
            raise IOError("超时(总时限12s)")
        _to = min(5.0, max(0.5, deadline - time.time())) if deadline else 5
        if requests is not None:
            r = requests.get(url, headers=self.headers, timeout=_to, verify=False)
            if r.status_code != 200:
                raise IOError("HTTP %s" % r.status_code)
            return r.text
        req = urllib.request.Request(url, headers=self.headers, method="GET")
        with urllib.request.urlopen(req, timeout=_to) as resp:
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
                json.loads(t)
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
    def _snapshot(self):
        if self._snap is None and SNAP_B64:
            try:
                self._snap = json.loads(zlib.decompress(
                    base64.b64decode(SNAP_B64)).decode("utf-8"))
            except Exception:
                self._snap = {}
        return self._snap or {}
    def _classes_live(self, deadline):
        d = self._api({"ac": "list"}, deadline)
        cats = [("new", "[影视]最新")]
        cls = d.get("class") or []
        parents = {str(c.get("type_pid")) for c in cls if str(c.get("type_pid") or "0") != "0"}
        for c in cls:
            tid, tn = str(c.get("type_id") or ""), self._clean(c.get("type_name"))
            if tid in parents:
                continue
            if tid and tn and not ADULT_NAME.search(tn):
                cats.append((tid, "[影视]" + tn))
        return cats if len(cats) > 1 else FALLBACK_CATS
    def _classes(self):
        cats = self._cats or FALLBACK_CATS
        return [{"type_id": k, "type_name": v} for k, v in cats]
    def _fetch_home(self):
        deadline = time.time() + 12
        try:
            self._cats = self._classes_live(deadline)
        except Exception:
            self._cats = FALLBACK_CATS
        return {"class": self._classes(),
                "list": self._cards(self._api({"ac": "detail", "pg": 1}, deadline).get("list"))[:36]}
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
    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        try:
            p = {"ac": "detail", "pg": int(pg or 1)}
            if str(tid) not in ("new", "0", ""):
                p["t"] = str(tid)
            d = self._api(p, time.time() + 12)
            lst = self._cards(d.get("list"))
            if not lst:
                raise IOError("分类为空")
            pc = int(d.get("pagecount") or pg or 1)
            return {"list": lst, "page": int(pg or 1), "pagecount": pc,
                    "limit": len(lst), "total": int(d.get("total") or len(lst) * pc)}
        except Exception as e:
            return self._err(e)
    def searchContent(self, key, quick=False, pg="1"):
        if BAD.search(key or ""):
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}
        try:
            d = self._api({"ac": "detail", "wd": key, "pg": int(pg or 1)},
                          time.time() + 12)
            lst = self._cards(d.get("list"))
            return {"list": lst, "page": int(pg or 1), "pagecount": 1,
                    "limit": len(lst), "total": len(lst)}
        except Exception as e:
            if "暂不支持" in str(e) or "1002" in str(e):
                return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}
            return self._err(e)
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            ids = [str(i) for i in ids]
        else:
            ids = [str(ids)]
        try:
            d = self._api({"ac": "detail", "ids": ",".join(ids)}, time.time() + 12)
            out = []
            for v in d.get("list") or []:
                name = self._clean(v.get("vod_name"))
                if not self._ok(name) or ADULT_NAME.search(str(v.get("type_name") or "")):
                    continue
                play_from, play_url = self._play_lines(v)
                if not play_url:
                    continue
                out.append({"vod_id": str(v.get("vod_id")), "vod_name": name,
                            "vod_pic": v.get("vod_pic") or "",
                            "vod_remarks": v.get("vod_remarks") or "",
                            "vod_year": str(v.get("vod_year") or ""),
                            "vod_area": v.get("vod_area") or "",
                            "vod_actor": v.get("vod_actor") or "",
                            "vod_director": v.get("vod_director") or "",
                            "vod_content": self._clean(v.get("vod_content")),
                            "vod_play_from": play_from, "vod_play_url": play_url})
            if not out:
                raise IOError("详情为空/无直链")
            return {"list": out}
        except Exception as e:
            return self._err(e)
    def playerContent(self, flag, id, vipFlags=None):
        if isinstance(id, (list, tuple)):
            id = str(id[0]) if id else ""
        url = str(id or "")
        if re.search(r"/play/[^/]+$", url):
            url += "/index.m3u8"
        if url.startswith("http") and re.search(r"\.(m3u8|mp4)(\?|$)", url, re.I):
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        return {"parse": 0, "jx": 0, "playUrl": "", "url": "",
                "msg": "加载失败:播放地址无效"}
    def _api(self, params, deadline):
        sep = "&" if "?" in API_URL else "?"
        d = json.loads(self._text(API_URL + sep + urllib.parse.urlencode(params),
                                  deadline=deadline))
        if isinstance(d, dict) and d.get("code") not in (1, "1", 200, None) and not d.get("list"):
            raise IOError("接口code=%s %s" % (d.get("code"), str(d.get("msg"))[:40]))
        return d if isinstance(d, dict) else {}
    def _cards(self, items):
        out, seen = [], set()
        for v in items or []:
            vid = str(v.get("vod_id") or "")
            name = self._clean(v.get("vod_name"))
            if not vid or vid in seen or not self._ok(name):
                continue
            if ADULT_NAME.search(str(v.get("type_name") or "")):
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": v.get("vod_pic") or "",
                        "vod_remarks": v.get("vod_remarks") or ""})
        return out
    def _play_lines(self, v):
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
                    ep_url += "/index.m3u8"
                if not re.search(r"\.(m3u8|mp4)(\?|$)", ep_url, re.I):
                    continue
                eps.append(self._clean(ep_name).replace("$", " ").replace("#", " ")[:30]
                           + "$" + ep_url)
            if eps and "#".join(eps) not in keep_url:
                keep_from.append(froms[i] if i < len(froms) else "线路%d" % (i + 1))
                keep_url.append("#".join(eps))
        return "$$$".join(keep_from), "$$$".join(keep_url)
