# -*- coding: utf-8 -*-
"""好看短剧 TVBox 源 (2026-12-18 自写实测)
百度好看 playlet 标签 feed + rec/detail 选集 + appui relate 取清晰度直链; 会员集不播。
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
CATS = [('1', '[短剧]热播剧'), ('5', '[短剧]漫剧'), ('2', '[短剧]新剧'), ('1001', '[短剧]战神'), ('2001', '[短剧]神豪'), ('1002', '[短剧]神医'), ('1007', '[短剧]甜宠'), ('1003', '[短剧]赘婿'), ('2004', '[短剧]穿越重生'), ('2005', '[短剧]异能'), ('1006', '[短剧]虐恋'), ('2006', '[短剧]宫斗宅斗'), ('2009', '[短剧]玄幻'), ('1005', '[短剧]穿越')]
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
    NAME = "好看短剧"
    HOST = "https://sv.baidu.com"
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

    # 百度好看短剧 appui 接口: 标签 feed / 剧集详情 / 单集播放
    _HDRS = {"Talos-Module-Name": "shortDrama", "Talos-Module-Version": "1.0.71.1",
             "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
             "X-Requested-With": "XMLHttpRequest"}

    def _api(self, path, body, deadline):
        return self._post_json(self.host + path, headers=self._HDRS,
                               data=body.encode("utf-8"), deadline=deadline)

    def _tag_page(self, tag_id, page, deadline):
        body = "tag_id=%s&rn=20&pn=%s" % (tag_id, page)
        data = self._api("/haokan/ui-feed/playletTagsFeed?osbranch=a0", body, deadline)
        rows = (data.get("data") or {}).get("list") or []
        items = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            pid = str(row.get("playlet_id") or "")
            pvid = str(row.get("progress_vid") or "")
            card = self._card(pid + "@@" + pvid, row.get("playlet_title"),
                              row.get("playlet_poster"),
                              row.get("episodes_num_text") or "", 0.75)
            if card:
                self._meta[pid] = {"title": card["vod_name"],
                                   "pic": card["vod_pic"],
                                   "desc": _clean(row.get("description"))}
                items.append(card)
        return items

    def _refresh_list(self, deadline):
        return self._tag_page("1", 1, deadline)

    def _category(self, tid, page, extend, deadline):
        items = self._tag_page(tid or "1", page, deadline)
        if not items:
            raise IOError("该分类暂无内容")
        return self._result(items, page)

    def _search(self, keyword, page, deadline):
        found = []
        for tag in ("1", "2", "5"):
            for pg in (1, 2):
                if time.time() > deadline - 1:
                    break
                try:
                    for item in self._tag_page(tag, pg, deadline):
                        if keyword in item["vod_name"]:
                            found.append(item)
                except Exception:
                    pass
        if not found:
            raise IOError("热门榜单中未搜到《%s》" % keyword)
        return self._result(found, page, pagecount=page)

    def _detail(self, vid, deadline):
        pid, _, pvid = vid.partition("@@")
        if not pid or not pvid:
            raise IOError("剧集参数缺失,请从列表重新进入")
        data = self._api("/haokan/ui-video/playlet/rec/detail?osbranch=a0",
                         "vid=%s&playlet_id=%s" % (pvid, pid), deadline)
        info = data.get("data") or {}
        vids = [str(v) for v in (info.get("vid_list") or []) if v]
        if not vids:
            raise IOError("暂无可播放集数")
        meta = self._meta.get(pid) or {}
        parts = ["第%s集$%s@@%s" % (i + 1, pid, v) for i, v in enumerate(vids)]
        return self._vod(pid, info.get("playlet_title") or meta.get("title") or pid,
                         info.get("playlet_poster") or meta.get("pic") or "",
                         "%s集" % len(vids),
                         info.get("description") or meta.get("desc") or "",
                         "好看短剧", "#".join(parts), type_name="短剧")

    def _player(self, flag, pid, deadline):
        playlet_id, _, vid = pid.partition("@@")
        if not playlet_id or not vid:
            raise IOError("播放参数无效")
        inner = ("method=post&vid=%s&immersive_mode=v4_5&tplname=feed_small_video"
                 "&tag=playlet_talos&tab=detail&external_from=&is_dp_video=0"
                 "&immersive_square_type=3&video_set_id=%s&play_screen_type=1"
                 "&play_volume_type=2&play_external_device_type=1" % (vid, playlet_id))
        body = "video/relate=" + urllib.parse.quote(inner, safe="")
        data = self._api("/appui/api?osbranch=a0", body, deadline)
        cur = (((data.get("video/relate") or {}).get("data") or {})
               .get("cur_video") or {})
        if cur.get("vip"):
            raise IOError("该集为会员内容,不提供播放")
        best, best_rank = "", -1
        for row in cur.get("clarityUrl") or []:
            if isinstance(row, dict) and row.get("url"):
                rank = row.get("rank") or 0
                if rank > best_rank:
                    best, best_rank = str(row["url"]), rank
        if not best:
            vlist = cur.get("video_list") or {}
            if isinstance(vlist, dict):
                for key in ("1080p", "sc", "sd"):
                    if vlist.get(key):
                        best = str(vlist[key])
                        break
        if not best:
            best = str(cur.get("video_src") or "")
        if not best:
            raise IOError("未取得播放地址")
        return self._play(best, "https://haokan.baidu.com/")
