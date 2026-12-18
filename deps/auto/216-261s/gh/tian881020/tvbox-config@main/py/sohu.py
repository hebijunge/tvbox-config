# -*- coding: utf-8 -*-
"""
搜狐视频 TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
原定1905电影网: 电影全为300秒试看(duration=300)、正片走vip.1905.com, 不符合免费点播, 改搜狐视频。
实测结构:
- 分类列表 so.tv.sohu.com/search/v1/api/data?categoryId=100/101/115/106/107&fee=0(强制免费)
  &page=N&sort=7&isAlbum=2&source=0, 签名 timeStamp+code=md5(ts+前端盐), 30条/页, pages含总数;
  筛选组 so.tv.sohu.com/search/v1/api/items (typeId/area/year/sort)。
- 详情 api.tv.sohu.com/v4/album/info/{aid}.json + /v4/album/videos/{aid}.json?page=&page_size=50
  (page_size上限50, 多集并发拉页); 只收 video_is_fee=0 的集, 会员集不列、不破解。
- 播放 api.tv.sohu.com/v4/video/info/{vid}.json: fee=0 才给直链;
  download_url=MP4直链(实测206 video/mp4), url_super/high/nor=HLS m3u8(本机网络返回空, 手机待测, 作第二线)。
- 站内搜索接口本机返回空/Forbidden, 搜索先试 v4/search/album, 空则并发扫描各分类前3页按片名匹配。
首页快照秒开+后台刷新; 手机规格: 移动UA Redmi Turbo 3、单请求5s、总时限12s、
失败显示原因不抛错、成功才缓存。
"""
import re, json, time, zlib, base64, hashlib, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3 Build/UKQ1.230804.001) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 Mobile Safari/537.36")
CATS = [("100", "电影"), ("101", "电视剧"), ("115", "动漫"), ("106", "综艺"), ("107", "纪录片")]
SNAP_B64 = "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"


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.headers = {"User-Agent": UA, "Referer": "https://tv.sohu.com/",
                        "Accept-Language": "zh-CN,zh;q=0.9"}
        self._cache = {}
        self._snap = None
        self._lock = threading.Lock()

    def getName(self):
        return "搜狐视频"

    def init(self, extend=""):
        pass

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))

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

    # ---------- 网络: 5s单请求/12s总时限/成功才缓存 ----------
    def _get_json(self, url, params=None, deadline=None, cache_ttl=300):
        if params:
            url = url + "?" + urllib.parse.urlencode(params)
        cache_key = re.sub(r"([?&])(timeStamp|code)=[^&]*&?", r"\1", url).rstrip("?&")
        hit = self._cache.get(cache_key)
        if hit and time.time() - hit[0] < cache_ttl:
            return hit[1]
        last = None
        for _ in range(2):
            remain = (deadline - time.time()) if deadline else 5
            if remain < 0.8:
                break
            timeout = min(5, remain)
            try:
                if requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=timeout)
                    if r.status_code != 200:
                        raise IOError("HTTP %s" % r.status_code)
                    data = r.json()
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        data = json.loads(resp.read().decode("utf-8", "ignore"))
                with self._lock:
                    self._cache[cache_key] = (time.time(), data)
                return data
            except Exception as e:
                last = e
        raise last or IOError("请求超时")

    @staticmethod
    def _sign():
        ts = int(time.time() * 1000)
        code = hashlib.md5(("%dXYumc27odS5*jb21fTnERElY^XJaFdax" % ts).encode()).hexdigest()
        return {"timeStamp": ts, "code": code}

    def _list_page(self, cid, pg, extend, deadline):
        params = self._sign()
        params.update({"categoryId": cid, "fee": 0, "page": pg, "sort": 7,
                       "isAlbum": 2, "source": 0})
        for k in ("typeId", "area", "year", "sort"):
            v = (extend or {}).get(k)
            if v not in (None, ""):
                params[k] = v
        j = self._get_json("https://so.tv.sohu.com/search/v1/api/data", params, deadline)
        if j.get("code") != 200:
            raise IOError("列表接口异常 code=%s" % j.get("code"))
        return j

    @staticmethod
    def _cards(data):
        out, seen = [], set()
        for d in data or []:
            aid = str(d.get("albumId") or d.get("id") or "")
            name = (d.get("name") or "").strip()
            if not aid or not name or aid in seen:
                continue
            seen.add(aid)
            remarks = (d.get("episodeInfo") or "").strip()
            if not remarks:
                remarks = " ".join(x for x in [str(d.get("year") or ""), d.get("type") or ""] if x)
            out.append({"vod_id": aid, "vod_name": name,
                        "vod_pic": (d.get("image") or "").replace("http://", "https://"),
                        "vod_remarks": remarks})
        return out

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"class": [{"type_id": c, "type_name": n} for c, n in CATS],
                              "filters": {}, "list": []}
        return self._snap

    # ---------- 五接口 ----------
    def homeContent(self, filter=None):
        snap = self._snapshot()

        def refresh():
            try:
                j = self._list_page("100", 1, {}, time.time() + 12)
                lst = self._cards(j.get("data"))
                if lst:
                    snap["list"] = lst
            except Exception:
                pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or [], "filters": snap.get("filters") or {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        if isinstance(extend, str):
            try:
                extend = json.loads(extend)
            except Exception:
                extend = {}
        if not isinstance(extend, dict):
            extend = {}
        cid = str(tid) if str(tid) in dict(CATS) else "100"
        try:
            j = self._list_page(cid, pg, extend, time.time() + 12)
            lst = self._cards(j.get("data"))
            pages = j.get("pages") or {}
            return {"list": lst, "page": pg,
                    "pagecount": int(pages.get("totalPageNum") or pg),
                    "limit": len(lst), "total": int(pages.get("total") or len(lst))}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "点分类重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def detailContent(self, ids):
        aid = ids[0] if isinstance(ids, (list, tuple)) else ids
        aid = str(aid or "").strip()
        deadline = time.time() + 12
        try:
            if not aid.isdigit():
                raise IOError("无效专辑ID")
            info = self._get_json(
                "https://api.tv.sohu.com/v4/album/info/%s.json" % aid,
                {"api_key": "cb72b479a42e191c", "site": 1}, deadline).get("data") or {}
            first = self._get_json(
                "https://api.tv.sohu.com/v4/album/videos/%s.json" % aid,
                {"api_key": "cb72b479a42e191c", "site": 1, "page": 1, "page_size": 50},
                deadline).get("data") or {}
            videos = list(first.get("videos") or [])
            count = int(first.get("count") or len(videos))
            npages = min(12, (count + 49) // 50)
            if npages > 1:
                results = {}

                def fetch(p):
                    try:
                        d = self._get_json(
                            "https://api.tv.sohu.com/v4/album/videos/%s.json" % aid,
                            {"api_key": "cb72b479a42e191c", "site": 1,
                             "page": p, "page_size": 50}, deadline).get("data") or {}
                        results[p] = d.get("videos") or []
                    except Exception:
                        results[p] = []
                threads = [threading.Thread(target=fetch, args=(p,), daemon=True)
                           for p in range(2, npages + 1)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join(max(0.1, deadline - time.time()))
                for p in range(2, npages + 1):
                    videos.extend(results.get(p) or [])
            eps, seen = [], set()
            for v in videos:
                if int(v.get("video_is_fee") or 0) != 0:
                    continue  # 会员集不列
                vid = str(v.get("vid") or "")
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                label = str(v.get("albumVideoShowName") or "").strip()
                if label.isdigit():
                    label = "第%s集" % label
                if not label:
                    label = (v.get("video_name") or "播放").strip()
                label = label.replace("$", "").replace("#", "")[:40]
                eps.append((label, vid))
            name = info.get("album_name") or aid
            pic = (info.get("ver_big_pic") or info.get("hor_big_pic") or "").replace(
                "http://", "https://")
            if eps:
                play_url = "#".join("%s$%s" % e for e in eps)
                vod = {"vod_id": aid, "vod_name": name, "vod_pic": pic,
                       "vod_remarks": "免费%d集" % len(eps) if len(eps) > 1 else "免费",
                       "vod_year": str(info.get("year") or ""),
                       "vod_area": info.get("area") or "",
                       "vod_actor": info.get("actor") or "",
                       "vod_director": info.get("director") or "",
                       "vod_content": info.get("album_desc") or "",
                       "vod_play_from": "搜狐MP4$$$搜狐HLS",
                       "vod_play_url": play_url + "$$$" + play_url}
            else:
                vod = {"vod_id": aid, "vod_name": name, "vod_pic": pic,
                       "vod_remarks": "无免费可播集",
                       "vod_content": info.get("album_desc") or "",
                       "vod_play_from": "提示",
                       "vod_play_url": "该专辑无免费集(会员内容不破解)$0"}
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": aid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "搜狐MP4",
                              "vod_play_url": "重试$%s" % aid}]}

    def searchContent(self, key, quick=False, pg="1"):
        key = (key or "").strip()
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        deadline = time.time() + 12
        try:
            if not key:
                raise IOError("关键词为空")
            # 先试官方搜索接口(本机实测常返回空, 手机网络可能可用)
            try:
                j = self._get_json("https://api.tv.sohu.com/v4/search/album.json",
                                   {"api_key": "cb72b479a42e191c", "site": 1, "key": key,
                                    "page": pg, "page_size": 30}, deadline, cache_ttl=60)
                data = (j.get("data") or {})
                albums = data.get("albums") or data.get("list") or []
                lst = []
                for d in albums:
                    if int(d.get("fee") or 0) != 0:
                        continue
                    lst.append({"vod_id": str(d.get("aid") or d.get("id") or ""),
                                "vod_name": d.get("album_name") or d.get("name") or "",
                                "vod_pic": (d.get("ver_big_pic") or d.get("image") or "").replace(
                                    "http://", "https://"),
                                "vod_remarks": "免费"})
                lst = [x for x in lst if x["vod_id"] and x["vod_name"]]
                if lst:
                    return {"list": lst, "page": pg, "pagecount": pg, "limit": len(lst),
                            "total": len(lst)}
            except Exception:
                pass
            # 兜底: 并发扫描各分类免费列表前4页按片名匹配
            found, lock = [], threading.Lock()
            sem = threading.Semaphore(4)
            kw = key.lower()

            def scan(cid, p):
                with sem:
                    _scan(cid, p)

            def _scan(cid, p):
                try:
                    j = self._list_page(cid, p, {}, deadline)
                    for card in self._cards(j.get("data")):
                        if kw in card["vod_name"].lower():
                            with lock:
                                found.append(card)
                except Exception:
                    pass
            threads = [threading.Thread(target=scan, args=(cid, p), daemon=True)
                       for cid, _ in CATS for p in range(1, 4)]
            for t in threads:
                t.start()
            start = time.time()
            while time.time() < deadline:
                if found and time.time() - start > 4:
                    break
                if not any(t.is_alive() for t in threads):
                    break
                time.sleep(0.2)
            out, seen = [], set()
            for c in found:
                if c["vod_id"] not in seen:
                    seen.add(c["vod_id"])
                    out.append(c)
            if not out:
                return {"list": [{"vod_id": "err",
                                  "vod_name": "未搜到免费内容: %s(仅扫描各分类前3页)" % key,
                                  "vod_pic": "", "vod_remarks": "换关键词试试"}],
                        "page": pg, "pagecount": pg, "limit": 1, "total": 1}
            return {"list": out, "page": pg, "pagecount": pg, "limit": len(out),
                    "total": len(out)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def playerContent(self, flag, ids, vipFlags=None):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        vid = str(vid or "").strip()
        try:
            if not vid.isdigit() or vid == "0":
                raise IOError("无免费播放地址")
            info = self._get_json(
                "https://api.tv.sohu.com/v4/video/info/%s.json" % vid,
                {"api_key": "cb72b479a42e191c", "site": 1},
                time.time() + 12, cache_ttl=60).get("data") or {}
            if int(info.get("fee") or 0) != 0 or int(info.get("video_is_fee") or 0) != 0:
                return {"parse": 0, "jx": 0, "playUrl": "", "url": "",
                        "header": {"User-Agent": UA},
                        "msg": "会员内容, 无免费直链"}
            if "HLS" in str(flag or ""):
                url = info.get("url_super") or info.get("url_high") or info.get("url_nor") or ""
                url = url.replace("http://", "https://")
                return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                        "header": {"User-Agent": UA, "Referer": "https://tv.sohu.com/"},
                        "format": "application/x-mpegURL"}
            url = (info.get("download_url") or "").replace("http://", "https://")
            if not url:
                raise IOError("接口未返回MP4直链, 可切搜狐HLS线")
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": "https://tv.sohu.com/"}}
        except Exception as e:
            return {"parse": 0, "jx": 0, "playUrl": "", "url": "",
                    "header": {"User-Agent": UA}, "msg": "播放失败: %s" % e}
