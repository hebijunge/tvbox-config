# -*- coding: utf-8 -*-
"""星星短剧 TVBox 源 (2026-12-18 自写实测)
duodutek read API 区域资源 + 章节短剧直链; payFlag 付费集不列。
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
CATS = [('1287', '[短剧]甜宠'), ('1288', '[短剧]逆袭'), ('1289', '[短剧]热血'), ('1290', '[短剧]现代'), ('1291', '[短剧]古代')]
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
    NAME = "星星短剧"
    HOST = "http://read.api.duodutek.com"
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

    # 星星短剧 duodutek read API: 区域资源列表 + 章节短剧直链
    _PARAMS = {"productId": "2a8c14d1-72e7-498b-af23-381028eb47c0",
               "vestId": "2be070e0-c824-4d0e-a67a-8f688890cadb",
               "channel": "oppo19", "osType": "android", "version": "20",
               "token": "202509271001001446030204698626"}

    def _api(self, path, extra, deadline):
        params = dict(self._PARAMS)
        params.update(extra)
        url = self.host + path + "?" + urllib.parse.urlencode(params)
        data = self._get_json(url, headers={"Accept": "application/json"},
                              deadline=deadline, cache_ttl=180)
        if str(data.get("code")) != "0":
            raise IOError("接口异常:%s" % (data.get("msg") or data.get("code")))
        return data.get("data")

    def _list(self, area, page, deadline):
        data = self._api("/novel-api/app/pageModel/getResourceById",
                         {"resourceId": area, "pageNum": page, "pageSize": 20}, deadline)
        items = []
        for row in (data or {}).get("datalist") or []:
            if not isinstance(row, dict) or row.get("id") is None:
                continue
            heat = row.get("heat")
            remarks = "%s万播" % heat if heat else ""
            if row.get("chapterCount"):
                remarks = (remarks + " · %s集" % row["chapterCount"]).strip(" ·")
            card = self._card(row["id"], row.get("name"), row.get("icon"),
                              remarks, 0.56)
            if card:
                self._meta[str(row["id"])] = {
                    "title": card["vod_name"], "pic": card["vod_pic"],
                    "desc": _clean(row.get("introduction"))}
                items.append(card)
        return items

    def _refresh_list(self, deadline):
        return self._list("1287", 1, deadline)

    def _category(self, tid, page, extend, deadline):
        items = self._list(tid or "1287", page, deadline)
        if not items:
            raise IOError("该分类暂无内容")
        return self._result(items, page)

    def _search(self, keyword, page, deadline):
        found = []
        for area in ("1287", "1288", "1289", "1290", "1291"):
            if time.time() > deadline - 1:
                break
            try:
                for item in self._list(area, 1, deadline):
                    if keyword in item["vod_name"]:
                        found.append(item)
            except Exception:
                pass
        if not found:
            raise IOError("榜单中未搜到《%s》" % keyword)
        return self._result(found, page, pagecount=page)

    def _detail(self, vid, deadline):
        chapters = self._api("/novel-api/basedata/book/getChapterList",
                             {"bookId": vid}, deadline)
        parts = []
        for ch in chapters or []:
            if not isinstance(ch, dict) or ch.get("payFlag"):
                continue
            url = ""
            try:
                url = ch["shortPlayList"][0]["chapterShortPlayVoList"][0]["shortPlayUrl"]
            except Exception:
                url = ""
            if url:
                parts.append("第%s集$%s" % (len(parts) + 1, url))
        if not parts:
            raise IOError("暂无免费可播放集数")
        meta = self._meta.get(str(vid)) or {}
        return self._vod(vid, meta.get("title") or vid, meta.get("pic") or "",
                         "%s集" % len(parts), meta.get("desc") or "",
                         "星星短剧", "#".join(parts), type_name="短剧")

    def _player(self, flag, pid, deadline):
        if not pid.startswith("http"):
            raise IOError("播放参数无效")
        result = self._play(pid)
        result["url"] = pid
        return result
