# -*- coding: utf-8 -*-
"""抖音短剧 TVBox 源 (2026-12-18 自写实测)
amemv series API: 热榜/分类feed/剧库条件筛选/媒介搜索/选集目录; 加密集不列。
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
CATS = [('hot', '[短剧]官方热榜'), ('discover', '[短剧]分类短剧'), ('catalog', '[短剧]筛选剧库'), ('latest', '[短剧]最新上新'), ('manga', '[短剧]动漫漫剧')]
FILTERS = {'discover': [{'key': 'ctype', 'name': '分类', 'init': '', 'value': [{'n': '推荐', 'v': ''}, {'n': '爱情', 'v': '1940'}, {'n': '剧情', 'v': '1957'}, {'n': '逆袭', 'v': '1944'}, {'n': '反转', 'v': '2092'}, {'n': '亲情', 'v': '1941'}, {'n': '恩怨', 'v': '2091'}, {'n': '玄幻', 'v': '1946'}, {'n': '奇幻', 'v': '1945'}, {'n': '古装', 'v': '1958'}, {'n': '悬疑', 'v': '1950'}, {'n': '友情', 'v': '1942'}, {'n': '喜剧', 'v': '1956'}, {'n': '犯罪', 'v': '2088'}, {'n': '惊悚', 'v': '1951'}, {'n': '青春', 'v': '1943'}, {'n': '科幻', 'v': '1947'}, {'n': '仙侠', 'v': '1948'}, {'n': '其他', 'v': '1959'}]}], 'catalog': [{'key': 'form', 'name': '体裁', 'init': '0', 'value': [{'n': '全部', 'v': '0'}, {'n': '短剧', 'v': '601'}, {'n': '漫剧', 'v': '602'}]}, {'key': 'sort', 'name': '排序', 'init': '1', 'value': [{'n': '热度', 'v': '1'}, {'n': '最新', 'v': '2'}]}], 'manga': [{'key': 'form', 'name': '体裁', 'init': '602', 'value': [{'n': '漫剧', 'v': '602'}, {'n': '短剧', 'v': '601'}]}], 'latest': [{'key': 'sort', 'name': '排序', 'init': '2', 'value': [{'n': '最新', 'v': '2'}, {'n': '热度', 'v': '1'}]}]}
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
    NAME = "抖音短剧"
    HOST = "https://www.douyin.com"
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

    # 抖音短剧 series API: 热榜/分类feed/剧库筛选/搜索/选集目录
    _HOSTS = ["api5-normal-c-lf.amemv.com", "api5-normal-c-hl.amemv.com",
              "api5-normal-lf.amemv.com"]
    _CLIENT = {"aid": 568863, "app_name": "douyin_select", "version_code": 400900,
               "version_name": "40.9.0", "device_platform": "android",
               "os": "android", "resolution": "1080*2138", "dpi": 440,
               "device_type": "sdk_gphone64_arm64", "device_brand": "google",
               "os_api": 33, "os_version": "13", "cpu_support64": "true",
               "host_abi": "arm64-v8a", "update_version_code": 40909900,
               "manifest_version_code": 400901,
               "package": "com.ss.android.yumme.video"}
    _api_host = ""
    _dir_cache = {}

    def _api(self, path, params, deadline, catalog=False):
        query = dict(params)
        client = dict(self._CLIENT)
        if catalog:
            client.update({"aid": 1128, "app_name": "aweme",
                           "package": "com.ss.android.ugc.aweme"})
        for key, value in client.items():
            query.setdefault(key, value)
        hosts = [self._api_host] if self._api_host else list(self._HOSTS)
        last = None
        for host in hosts:
            if time.time() > deadline - 0.8:
                break
            url = "https://%s%s?%s" % (host, path, urllib.parse.urlencode(query))
            try:
                raw = self._request("GET", url, deadline=deadline, headers={
                    "User-Agent": "Mozilla/5.0", "Referer": "https://www.douyin.com/"})
                data = json.loads(raw.decode("utf-8", "ignore"))
                if not isinstance(data, dict) or data.get("status_code") not in (0, None):
                    raise IOError("抖音接口 status_code=%s" % data.get("status_code"))
                self._api_host = host
                return data
            except Exception as e:
                last = e
                self._api_host = ""
        raise IOError("抖音接口不可达:%s" % last)

    @staticmethod
    def _pic_of(img):
        for url in (img or {}).get("url_list") or []:
            if isinstance(url, str) and url.startswith("https://"):
                return url
        return ""

    def _cards(self, infos):
        items = []
        for info in infos or []:
            if not isinstance(info, dict):
                continue
            sid = str(info.get("series_id") or "")
            name = _clean(info.get("series_name"))
            name = re.sub(r"^(合集|短剧)\s*[·：:]\s*", "", name).strip("《》")
            stats = info.get("stats") or {}
            total = int(stats.get("total_episode") or 0)
            updated = int(stats.get("updated_to_episode") or 0)
            remarks = ("全%s集" % total if total and updated >= total
                       else "更新至%s集" % updated if updated else "")
            card = self._card(sid, name, self._pic_of(info.get("cover_url")),
                              remarks, 0.67)
            if card:
                items.append(card)
        return items

    def _walk(self, page, fetch, deadline):
        offset = 0
        for cur in range(1, min(page, 20) + 1):
            items, more, next_offset = fetch(offset)
            if cur == page:
                return items
            if not more or not isinstance(next_offset, int) or next_offset <= offset:
                return []
            offset = next_offset
        return []

    def _hot(self, offset, deadline):
        data = self._api("/aweme/v1/series/billboard/",
                         {"billboard_type": 1001, "count": 15, "offset": offset}, deadline)
        return (self._cards(data.get("series_infos")),
                bool(data.get("has_more")), data.get("offset"))

    def _feed(self, ctype, offset, deadline):
        params = {"offset": offset, "count": 16}
        if ctype:
            params["content_type"] = ctype
        data = self._api("/aweme/v1/series/card/feed/", params, deadline)
        infos = [row["series"] for row in data.get("card_list") or []
                 if isinstance(row, dict) and row.get("series")]
        return self._cards(infos), bool(data.get("has_more")), data.get("offset")

    def _catalog(self, tid, extend, page, deadline):
        form = str(extend.get("form") or ("602" if tid == "manga" else "0"))
        sort = str(extend.get("sort") or ("2" if tid == "latest" else "1"))
        cond = {"content_type": 0, "charge_type": 0,
                "form_type": int(form) if form.isdigit() else 0,
                "billboard_type": int(sort) if sort.isdigit() else 1}
        seen, offset, items = set(), 0, []
        for cur in range(1, min(page, 20) + 1):
            items = []
            for _ in range(6):
                data = self._api("/aweme/v1/series/card/feed/", {
                    "offset": offset, "count": 16, "content_type": 0,
                    "conditions": json.dumps(cond, separators=(",", ":")),
                    "scene": "use_mfs_data_scene", "request_scene": 4,
                    "request_type": 2}, deadline, catalog=True)
                infos = [row["series"] for row in data.get("card_list") or []
                         if isinstance(row, dict) and row.get("series")]
                for card in self._cards(infos):
                    if card["vod_id"] not in seen:
                        seen.add(card["vod_id"])
                        items.append(card)
                offset = data.get("offset")
                if items or not data.get("has_more"):
                    break
            if cur == page or not items:
                return items
        return items

    def _refresh_list(self, deadline):
        return self._feed("", 0, deadline)[0]

    def _category(self, tid, page, extend, deadline):
        if tid == "hot":
            items = self._walk(page, lambda off: self._hot(off, deadline), deadline)
        elif tid in ("manga", "latest", "catalog"):
            items = self._catalog(tid, extend, page, deadline)
        else:
            ctype = str(extend.get("ctype") or "")
            items = self._walk(page, lambda off: self._feed(ctype, off, deadline), deadline)
        if not items:
            raise IOError("该分类暂无内容")
        return self._result(items, page)

    def _search(self, keyword, page, deadline):
        if re.match(r"^\d{1,24}$", keyword):
            info = self._series_info(keyword, deadline)
            return self._result(self._cards([info]), page, pagecount=page)
        # medium 搜索已不返回 play_source_list, 改扫热榜+推荐feed按片名匹配
        found, seen = [], set()
        scans = [lambda off: self._hot(off, deadline),
                 lambda off: self._feed("", off, deadline)]
        for fetch in scans:
            offset = 0
            for _ in range(4):
                if time.time() > deadline - 1:
                    break
                try:
                    items, more, next_offset = fetch(offset)
                except Exception:
                    break
                for item in items:
                    if keyword in item["vod_name"] and item["vod_id"] not in seen:
                        seen.add(item["vod_id"])
                        found.append(item)
                if not more or not isinstance(next_offset, int) or next_offset <= offset:
                    break
                offset = next_offset
        if not found:
            raise IOError("热榜/推荐中未搜到《%s》" % keyword)
        return self._result(found, page, pagecount=page)

    def _series_info(self, sid, deadline):
        data = self._api("/aweme/v1/series/detail/",
                         {"series_id": sid, "source": "playlet"}, deadline)
        info = data.get("series_info") or {}
        if str(info.get("series_id")) != str(sid):
            raise IOError("短剧不存在")
        return info

    @staticmethod
    def _play_url(video):
        best, best_key = "", (-1, -1)
        for gear in (video or {}).get("bit_rate") or []:
            if not isinstance(gear, dict):
                continue
            urls = ((gear.get("play_addr") or {}).get("url_list")) or []
            url = next((u for u in urls if isinstance(u, str)
                        and u.startswith("https://")), "")
            if not url:
                continue
            m = re.search(r"_(\d{3,4})_", str(gear.get("gear_name") or ""))
            key = (int(m.group(1)) if m else 0, int(gear.get("bit_rate") or 0))
            if key > best_key:
                best, best_key = url, key
        if best:
            return best
        for field in ("play_addr", "play_addr_h264", "play_addr_265"):
            for url in (((video or {}).get(field) or {}).get("url_list")) or []:
                if isinstance(url, str) and url.startswith("https://"):
                    return url
        return ""

    def _directory(self, sid, deadline):
        if sid in self._dir_cache:
            return self._dir_cache[sid]
        info = self._series_info(sid, deadline)
        episodes, cursor = {}, 0
        for _ in range(30):
            data = self._api("/aweme/v1/series/aweme/", {
                "series_id": sid, "cursor": cursor, "count": 100,
                "pull_type": 2, "scene": "default", "source": "playlet"}, deadline)
            rows = data.get("aweme_list") or []
            if not rows:
                break
            for row in rows:
                if not isinstance(row, dict):
                    continue
                ep = (row.get("series_play_info") or {}).get("series_aweme_index")
                encrypted = bool((row.get("ent_video_detail") or {})
                                 .get("is_ent_encrypt_video"))
                if isinstance(ep, int) and ep >= 1 and not encrypted:
                    url = self._play_url(row.get("video") or {})
                    if url:
                        episodes[ep] = url
            if not data.get("has_more"):
                break
            nxt = data.get("max_cursor")
            if not isinstance(nxt, int) or nxt <= cursor:
                break
            cursor = nxt
        result = (info, episodes)
        if episodes:
            self._dir_cache[sid] = result
        return result

    def _detail(self, vid, deadline):
        if not re.match(r"^\d{1,24}$", vid or ""):
            raise IOError("短剧ID无效")
        info, episodes = self._directory(vid, deadline)
        if not episodes:
            raise IOError("暂无可播放集数(可能为加密/付费集)")
        card = self._cards([info])
        name = card[0]["vod_name"] if card else vid
        pic = card[0]["vod_pic"] if card else ""
        parts = ["第%s集$%s@@%s" % (ep, vid, ep) for ep in sorted(episodes)]
        return self._vod(vid, name, pic, "%s集" % len(parts),
                         info.get("desc") or "", "抖音短剧",
                         "#".join(parts), type_name="短剧")

    def _player(self, flag, pid, deadline):
        sid, _, ep_text = pid.partition("@@")
        if not sid or not ep_text.isdigit():
            raise IOError("播放参数无效")
        _, episodes = self._directory(sid, deadline)
        url = episodes.get(int(ep_text))
        if not url:
            raise IOError("该集暂不可播放")
        return self._play(url, "https://www.douyin.com/")
