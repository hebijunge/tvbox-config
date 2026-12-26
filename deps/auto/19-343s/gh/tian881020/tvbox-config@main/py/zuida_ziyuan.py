# -*- coding: utf-8 -*-
"""最大资源 TVBox 源 (2026-12-18 自写实测)
MacCMS provide/vod 采集接口; 采集站无关键词搜索, 搜索扫描最近更新匹配。
规格: 单文件 Spider 五接口+契约方法; 首页快照(base64+zlib)秒开+后台刷新;
Redmi Turbo 3 移动UA; 单请求5s/总时限12s; 失败显示原因不空白; 成功才缓存。
"""
import base64
import html as _html
import json
import re
import threading
import time
import urllib.parse
import urllib.request
import zlib

try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from spider import Spider as _Base
    except Exception:
        try:
            from base import Spider as _Base
        except Exception:
            class _Base(object):
                pass

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3 Build/UKQ1.230804.001) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 Mobile Safari/537.36")
SNAP_B64 = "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"
CATS = [('6', '[影视]动作片'), ('7', '[影视]喜剧片'), ('8', '[影视]爱情片'), ('9', '[影视]科幻片'), ('10', '[影视]恐怖片'), ('11', '[影视]剧情片'), ('12', '[影视]战争片'), ('13', '[影视]国产剧'), ('14', '[影视]欧美剧'), ('15', '[影视]韩剧'), ('16', '[影视]日剧'), ('17', '[影视]港剧'), ('18', '[影视]台剧'), ('19', '[影视]泰剧'), ('20', '[影视]纪录片'), ('23', '[影视]海外剧'), ('25', '[影视]大陆综艺'), ('26', '[影视]日韩综艺'), ('27', '[影视]港台综艺'), ('28', '[影视]欧美综艺'), ('29', '[动漫]国产动漫'), ('30', '[动漫]日韩动漫'), ('31', '[动漫]欧美动漫'), ('39', '[动漫]动画片'), ('44', '[动漫]港台动漫'), ('45', '[动漫]海外动漫'), ('47', '[影视]演唱会'), ('48', '[影视]体育赛事'), ('49', '[影视]篮球'), ('50', '[影视]足球'), ('51', '[影视]预告片'), ('52', '[影视]斯诺克'), ('53', '[影视]影视解说'), ('54', '[短剧]爽文短剧'), ('55', '[瑟]伦理'), ('56', '[瑟]港台三级'), ('57', '[瑟]韩国伦理'), ('58', '[瑟]西方伦理'), ('59', '[瑟]日本伦理'), ('60', '[瑟]两性课堂'), ('61', '[瑟]写真热舞'), ('62', '[影视]4K电影'), ('63', '[动漫]有声动漫'), ('64', '[短剧]女频恋爱'), ('65', '[短剧]反转爽剧'), ('66', '[短剧]古装仙侠'), ('67', '[短剧]年代穿越'), ('68', '[短剧]脑洞悬疑'), ('69', '[短剧]现代都市'), ('70', '[影视]邵氏电影'), ('71', '[影视]Netflix电影'), ('72', '[影视]Netflix自制剧'), ('73', '[短剧]擦边短剧'), ('74', '[影视]科普学习'), ('75', '[短剧]漫剧')]
FILTERS = {}
_BAN = ("未成年", "偷拍", "乱伦", "幼齿", "儿童色情", "恋童")


def _clean(value):
    text = _html.unescape(str(value if value is not None else ""))
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _banned(name):
    return any(w in str(name or "") for w in _BAN)


def _page_num(pg):
    try:
        return max(1, int(pg))
    except Exception:
        return 1


class Spider(_Base):
    NAME = "最大资源"
    HOST = "https://api.zuidapi.com"
    PAGE_SIZE = 20

    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = self.HOST
        self._cache = {}
        self._lock = threading.Lock()
        self._snap = None
        self._meta = {}

    # ---- 契约方法 ----
    def getName(self):
        return self.NAME

    def init(self, extend=""):
        host = ""
        if isinstance(extend, dict):
            host = str(extend.get("host") or "")
        elif isinstance(extend, str) and extend.strip():
            text = extend.strip()
            if text.startswith("http"):
                host = text
            else:
                try:
                    obj = json.loads(text)
                    if isinstance(obj, dict):
                        host = str(obj.get("host") or "")
                except Exception:
                    host = ""
        if host.startswith("http"):
            self.host = host.rstrip("/")
        return None

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv|mpd|mp3|m4a|aac|ogg)(\?|#|$)",
                              str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def destroy(self):
        self._cache.clear()
        return None

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self, url=""):
        return ""

    def localProxy(self, param):
        return [404, "text/plain; charset=utf-8", b"", {}]

    def proxy(self, params):
        return [404, "text/plain; charset=utf-8", b"", {}]

    # ---- 网络: 单请求5s, 总时限由 deadline 控制, urllib 兜底 ----
    def _request(self, method, url, headers=None, data=None, json_body=None,
                 params=None, deadline=None):
        last = None
        for attempt in range(2):
            try:
                return self._request_once(method, url, headers, data,
                                          json_body, params, deadline)
            except IOError:
                raise
            except Exception as e:
                last = e
                if deadline and deadline - time.time() < 2.0:
                    break
        raise IOError("网络请求失败:%s" % str(last)[:60])

    def _request_once(self, method, url, headers=None, data=None, json_body=None,
                      params=None, deadline=None):
        if params:
            url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        remain = (deadline - time.time()) if deadline else 5.0
        if remain < 0.6:
            raise IOError("请求超时(总时限12s)")
        timeout = min(5.0, remain)
        hdrs = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
        if headers:
            hdrs.update(headers)
        if requests is not None:
            resp = requests.request(method, url, headers=hdrs, data=data,
                                    json=json_body, timeout=timeout)
            if resp.status_code < 200 or resp.status_code >= 300:
                raise IOError("HTTP %s" % resp.status_code)
            return resp.content
        body = data
        if json_body is not None:
            body = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        if isinstance(body, str):
            body = body.encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            raise IOError("HTTP %s" % e.code)

    def _get_bytes(self, url, headers=None, deadline=None, cache_ttl=300):
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < cache_ttl:
            return hit[1]
        raw = self._request("GET", url, headers=headers, deadline=deadline)
        with self._lock:
            if len(self._cache) > 200:
                self._cache.clear()
            self._cache[url] = (time.time(), raw)
        return raw

    def _get_text(self, url, headers=None, deadline=None, cache_ttl=300):
        return self._get_bytes(url, headers, deadline, cache_ttl).decode("utf-8", "ignore")

    def _get_json(self, url, headers=None, deadline=None, cache_ttl=300):
        text = self._get_text(url, headers, deadline, cache_ttl)
        try:
            return json.loads(text)
        except Exception:
            raise IOError("接口返回非JSON")

    def _post_json(self, url, headers=None, data=None, json_body=None, deadline=None):
        raw = self._request("POST", url, headers=headers, data=data,
                            json_body=json_body, deadline=deadline)
        try:
            return json.loads(raw.decode("utf-8", "ignore"))
        except Exception:
            raise IOError("接口返回非JSON")

    # ---- 通用结果组装 ----
    def _card(self, vid, name, pic="", remarks="", ratio=None):
        name = _clean(name)
        if not vid or not name or _banned(name):
            return None
        item = {"vod_id": str(vid), "vod_name": name,
                "vod_pic": str(pic or ""), "vod_remarks": _clean(remarks)}
        if ratio:
            item["style"] = {"type": "rect", "ratio": ratio}
        return item

    @staticmethod
    def _dedupe(items):
        out, seen = [], set()
        for it in items or []:
            if it and it["vod_id"] not in seen:
                seen.add(it["vod_id"])
                out.append(it)
        return out

    def _result(self, items, page, pagecount=None, total=0):
        items = self._dedupe(items)
        if pagecount is None:
            pagecount = page + 1 if len(items) >= self.PAGE_SIZE else page
        return {"list": items, "page": page, "pagecount": max(page, pagecount),
                "limit": self.PAGE_SIZE, "total": total or len(items)}

    def _fail(self, exc, page=1):
        msg = _clean(str(exc))[:80] or "未知错误"
        item = {"vod_id": "fail", "vod_name": "加载失败:" + msg,
                "vod_pic": "", "vod_remarks": "请稍后重试"}
        return {"list": [item], "page": page, "pagecount": page,
                "limit": self.PAGE_SIZE, "total": 1}

    @staticmethod
    def _extend_dict(extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                obj = json.loads(extend)
                return obj if isinstance(obj, dict) else {}
            except Exception:
                return {}
        return {}

    # ---- 首页快照秒开 + 后台刷新 ----
    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(
                    zlib.decompress(base64.b64decode(SNAP_B64)).decode("utf-8"))
            except Exception:
                self._snap = {}
            if not self._snap.get("class"):
                self._snap["class"] = [{"type_id": t, "type_name": n} for t, n in CATS]
            self._snap.setdefault("filters", FILTERS)
            self._snap.setdefault("list", [])
        return self._snap

    def homeContent(self, filter=None):
        snap = self._snapshot()

        def refresh():
            try:
                items = self._refresh_list(time.time() + 12)
                if items:
                    snap["list"] = items[:30]
            except Exception:
                pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or [], "filters": snap.get("filters") or {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        snap = self._snapshot()
        if snap.get("list"):
            return {"list": snap["list"]}
        try:
            return {"list": self._refresh_list(time.time() + 12)[:30]}
        except Exception as e:
            return {"list": self._fail(e)["list"]}

    # ---- 五接口外壳: 失败显示原因 ----
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        page = _page_num(pg)
        try:
            return self._category(str(tid or ""), page,
                                  self._extend_dict(extend), time.time() + 12)
        except Exception as e:
            return self._fail(e, page)

    def searchContent(self, key, quick=False, pg="1"):
        page = _page_num(pg)
        keyword = _clean(key)
        if not keyword:
            return self._fail("搜索词为空", page)
        try:
            return self._search(keyword, page, time.time() + 12)
        except Exception as e:
            return self._fail(e, page)

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        if not vid or vid == "fail":
            return {"list": self._fail("条目无效")["list"]}
        try:
            return {"list": [self._detail(vid, time.time() + 12)]}
        except Exception as e:
            return {"list": self._fail(e)["list"]}

    def playerContent(self, flag, id, vipFlags=None):
        pid = id[0] if isinstance(id, (list, tuple)) and id else id
        try:
            result = self._player(str(flag or ""), str(pid or ""), time.time() + 12)
            if not result.get("url"):
                raise IOError(result.get("msg") or "未取得播放地址")
            result.setdefault("parse", 0)
            result.setdefault("jx", 0)
            if not isinstance(result.get("header"), dict):
                result["header"] = {}
            return result
        except Exception as e:
            return {"parse": 0, "jx": 0, "url": "", "header": {},
                    "msg": "加载失败:" + (_clean(str(e))[:80] or "未知错误")}

    def _play(self, url, referer=""):
        url = str(url or "")
        if url.startswith("http://"):
            url = "https://" + url[7:]
        header = {"User-Agent": UA}
        if referer:
            header["Referer"] = referer
        result = {"parse": 0, "jx": 0, "url": url, "header": header}
        if ".m3u8" in url.lower():
            result["format"] = "application/x-mpegURL"
        return result

    def _vod(self, vid, name, pic, remarks, content, play_from, play_url,
             actor="", director="", year="", area="", type_name=""):
        return {"vod_id": str(vid), "vod_name": _clean(name), "vod_pic": str(pic or ""),
                "vod_remarks": _clean(remarks), "vod_content": _clean(content),
                "vod_actor": _clean(actor), "vod_director": _clean(director),
                "vod_year": str(year or ""), "vod_area": _clean(area),
                "type_name": type_name, "vod_play_from": play_from,
                "vod_play_url": play_url}

    # MacCMS provide/vod 采集接口: ac=list/videolist, ids 取详情
    def _api(self, params, deadline, cache_ttl=180):
        url = self.host + "/api.php/provide/vod/?" + urllib.parse.urlencode(params)
        data = self._get_json(url, headers={"Referer": self.host + "/",
                                            "Accept": "application/json"},
                              deadline=deadline, cache_ttl=cache_ttl)
        if not isinstance(data, dict) or str(data.get("code")) not in ("1", "None"):
            raise IOError("采集接口异常 code=%s" % (data.get("code") if isinstance(data, dict) else "?"))
        return data

    def _cards(self, rows):
        items = []
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            remarks = row.get("vod_remarks") or " ".join(
                str(x) for x in (row.get("vod_year"), row.get("vod_class")) if x)
            card = self._card(row.get("vod_id"), row.get("vod_name"),
                              row.get("vod_pic"), remarks, 0.75)
            if card:
                items.append(card)
        return items

    def _refresh_list(self, deadline):
        return self._cards(self._api({"ac": "videolist", "pg": 1}, deadline).get("list"))

    def _category(self, tid, page, extend, deadline):
        params = {"ac": "videolist", "pg": page}
        if tid and tid != "0":
            params["t"] = tid
        data = self._api(params, deadline)
        items = self._cards(data.get("list"))
        if not items:
            raise IOError("该分类暂无内容")
        try:
            pagecount = int(data.get("pagecount") or page)
            total = int(data.get("total") or 0)
        except Exception:
            pagecount, total = page, 0
        return self._result(items, page, pagecount=pagecount, total=total)

    def _search(self, keyword, page, deadline):
        # 采集接口不支持关键词搜索(wd 被忽略/拦截), 扫描最近更新页匹配片名
        found = []
        for pg in range(1, 7):
            if time.time() > deadline - 1:
                break
            try:
                rows = self._api({"ac": "videolist", "pg": pg}, deadline).get("list")
            except Exception:
                break
            for card in self._cards(rows):
                if keyword in card["vod_name"]:
                    found.append(card)
            if found and pg >= 3:
                break
        if not found:
            raise IOError("最近更新中未搜到《%s》(采集站无搜索接口)" % keyword)
        return self._result(found, page, pagecount=page)

    @staticmethod
    def _lines(row):
        play_url = str(row.get("vod_play_url") or "")
        play_from = str(row.get("vod_play_from") or "")
        lines = []
        for i, chunk in enumerate(play_url.split("$$$")):
            eps = []
            for seg in chunk.split("#"):
                if "$" in seg:
                    name, url = seg.split("$", 1)
                else:
                    name, url = "", seg
                url = url.strip()
                if url.startswith("http"):
                    eps.append((_clean(name) or "第%s集" % (len(eps) + 1), url))
            if eps:
                names = play_from.split("$$$")
                lines.append((names[i] if i < len(names) and names[i] else "线路%s" % (i + 1), eps))
        return lines

    def _detail(self, vid, deadline):
        data = self._api({"ac": "videolist", "ids": vid}, deadline, cache_ttl=600)
        rows = data.get("list") or []
        if not rows:
            raise IOError("未找到该影片")
        row = rows[0]
        lines = self._lines(row)
        if not lines:
            raise IOError("该影片暂无播放线路")
        play_from = "$$$".join(name for name, _ in lines)
        play_url = "$$$".join("#".join("%s$%s" % (n, u) for n, u in eps)
                               for _, eps in lines)
        return self._vod(vid, row.get("vod_name"), row.get("vod_pic"),
                         row.get("vod_remarks"), row.get("vod_content"),
                         play_from, play_url, actor=row.get("vod_actor"),
                         director=row.get("vod_director"), year=row.get("vod_year"),
                         area=row.get("vod_area"), type_name=row.get("type_name") or "")

    def _player(self, flag, pid, deadline):
        if not pid.startswith("http"):
            raise IOError("播放参数无效")
        return self._play(pid, self.host + "/")
