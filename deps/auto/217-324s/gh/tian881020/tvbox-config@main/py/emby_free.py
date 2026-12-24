# -*- coding: utf-8 -*-
"""[影视]Emby免扫4K TVBox 源 (2026-12-20 自写实测)
Emby共享服免扫: Views/Items/Seasons/Episodes/SearchTerm + PlaybackInfo(DeviceProfile)取DirectStreamUrl; ext可覆盖host|user|token。
规格: 单文件 Spider 五接口+契约方法; 首页快照(base64+zlib)秒开+后台刷新;
移动UA; 单请求5s/总时限12s; 失败显示原因不空白; parse=0 直链。
"""
import base64, html as _html, json, re, threading, time, urllib.parse, urllib.request, zlib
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
_BAN = ("\u672a\u6210\u5e74", "\u5077\u62cd", "\u4e71\u4f26", "\u5e7c\u9f7f", "\u513f\u7ae5\u8272\u60c5", "\u604b\u7ae5")
def _clean(v):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", _html.unescape(str(v if v is not None else "")))).strip()
def _bad(name):
    return any(w in str(name or "") for w in _BAN)
class Spider(_Base):
    SNAPSHOT = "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"
    CLASSES = []
    def __init__(self):
        self._deadline = 0; self._snap = None; self._refreshing = False
    def getName(self):
        return self.NAME
    def init(self, extend=""):
        self._extend = extend or ""
        self._on_init(self._extend)
    def _on_init(self, extend):
        pass
    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|mkv|flv|ts)(\?|$)", str(url or ""), re.I))
    def manualVideoCheck(self):
        return False
    def _timeout(self):
        if self._deadline:
            left = self._deadline - time.time()
            if left <= 0.3:
                raise RuntimeError("总时限12s已到")
            return min(5.0, left)
        return 5.0
    def _req(self, url, headers=None, data=None, method=None):
        h = {"User-Agent": UA, "Accept": "*/*"}
        if headers: h.update(headers)
        body = None
        if data is not None:
            body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode("utf-8")
            h.setdefault("Content-Type", "application/json; charset=utf-8")
        timeout = self._timeout()
        if requests is not None:
            try:
                r = requests.request(method or ("POST" if body else "GET"), url, headers=h, data=body, timeout=timeout)
                if r.status_code >= 400:
                    raise RuntimeError("HTTP %s" % r.status_code)
                return r.content.decode("utf-8", "ignore")
            except RuntimeError:
                raise
            except Exception as e1:
                timeout = self._timeout()
                try:
                    req = urllib.request.Request(url, data=body, headers=h, method=method or ("POST" if body else "GET"))
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        return resp.read().decode("utf-8", "ignore")
                except Exception as e2:
                    raise RuntimeError(str(e2)[:80] or str(e1)[:80])
        req = urllib.request.Request(url, data=body, headers=h, method=method or ("POST" if body else "GET"))
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", "ignore")
    def _json(self, url, headers=None, data=None, method=None):
        return json.loads(self._req(url, headers=headers, data=data, method=method))
    def _fail(self, reason):
        return [{"vod_id": "fail", "vod_name": "加载失败:" + str(reason)[:60], "vod_pic": "", "vod_remarks": "点返回重试"}]
    def _item(self, vid, name, pic="", remarks=""):
        return {"vod_id": str(vid), "vod_name": _clean(name), "vod_pic": pic or "", "vod_remarks": _clean(remarks)}
    def _classes(self):
        return [{"type_id": str(i), "type_name": n} for i, n in self.CLASSES]
    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(self.SNAPSHOT)).decode("utf-8"))
            except Exception:
                self._snap = {"class": self._classes(), "list": []}
        return self._snap
    def _refresh(self):
        if self._refreshing: return
        self._refreshing = True
        def run():
            try:
                self._deadline = time.time() + 12
                data = self._home_data()
                if data.get("list"): self._snap = data
            except Exception:
                pass
            self._refreshing = False; self._deadline = 0
        threading.Thread(target=run, daemon=True).start()
    def homeContent(self, filter=False):
        snap = self._snapshot()
        if snap.get("list"):
            self._refresh()
            return {"class": snap.get("class") or self._classes(), "list": snap["list"]}
        self._deadline = time.time() + 12
        try:
            data = self._home_data()
            if data.get("list"):
                self._snap = data; return data
            return {"class": self._classes(), "list": self._fail("首页无数据")}
        except Exception as e:
            return {"class": self._classes(), "list": self._fail(e)}
        finally:
            self._deadline = 0
    def homeVideoContent(self):
        return {"list": self.homeContent(False).get("list", [])}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._deadline = time.time() + 12
        try:
            lst = self._category(str(tid), max(1, int(pg or 1)))
            if not lst: lst = self._fail("分类无数据")
            return {"list": lst, "page": int(pg or 1), "pagecount": 999, "limit": len(lst), "total": 9999}
        except Exception as e:
            return {"list": self._fail(e), "page": int(pg or 1), "pagecount": 1, "limit": 1, "total": 1}
        finally:
            self._deadline = 0
    def detailContent(self, ids):
        self._deadline = time.time() + 12
        try:
            vid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
            return {"list": [self._detail(vid)]}
        except Exception as e:
            return {"list": [{"vod_id": "fail", "vod_name": "加载失败:" + str(e)[:60], "vod_pic": "", "vod_play_from": "线路", "vod_play_url": "重试$fail"}]}
        finally:
            self._deadline = 0
    def searchContent(self, key, quick=False, pg="1"):
        self._deadline = time.time() + 12
        try:
            lst = self._search(str(key), max(1, int(pg or 1)))
            if not lst: lst = self._fail("搜索无结果")
            return {"list": lst, "page": int(pg or 1), "pagecount": 999, "limit": len(lst), "total": 9999}
        except Exception as e:
            return {"list": self._fail(e), "page": 1, "pagecount": 1, "limit": 1, "total": 1}
        finally:
            self._deadline = 0
    def playerContent(self, flag, id, vipFlags=None):
        self._deadline = time.time() + 12
        try:
            url, headers = self._play(str(flag or ""), str(id))
            if not url: raise RuntimeError("未解析出播放地址")
            return {"parse": 0, "url": url, "header": headers or {"User-Agent": UA}}
        except Exception as e:
            return {"parse": 0, "url": "", "header": {"User-Agent": UA}, "error": "加载失败:" + str(e)[:60]}
        finally:
            self._deadline = 0

    NAME = "[影视]Emby免扫4K"
    HOST = "https://link01.okemby.org:8443"
    TOKEN = "305755a70cda4c1abc6b10fae4b0810c"
    USER = "0cf258acffe14ff69c85a3181ce0dc32"
    CLASSES = [("4416", "[影视]动画电影"), ("11740", "[影视]儿童节目"), ("8770", "[影视]国产电视剧"), ("11371", "[影视]国产动画片"), ("4", "[影视]海外电影"), ("7283", "[影视]华语电影"), ("12072", "[影视]纪录片"), ("8165", "[影视]欧美电视剧"), ("10558", "[影视]日番"), ("9528", "[影视]日韩电视剧")]
    def _on_init(self, extend):
        # ext 可覆盖: host|user|token
        parts = str(extend or "").split("|")
        if len(parts) == 3 and parts[0].startswith("http"):
            self.HOST, self.USER, self.TOKEN = parts[0].rstrip("/"), parts[1], parts[2]
    def _api(self, path, params=None, data=None):
        q = dict(params or {}); q["X-Emby-Token"] = self.TOKEN
        url = self.HOST + path + "?" + urllib.parse.urlencode(q)
        return self._json(url, headers={"Referer": self.HOST + "/"}, data=data)
    def _pic(self, it):
        tag = (it.get("ImageTags") or {}).get("Primary")
        if tag:
            return "%s/emby/Items/%s/Images/Primary?maxWidth=400&tag=%s&quality=90" % (self.HOST, it.get("Id"), tag)
        return ""
    def _list(self, rows):
        out = []
        for it in rows or []:
            if _bad(it.get("Name")): continue
            out.append(self._item(it.get("Id"), it.get("Name"), self._pic(it), it.get("ProductionYear") or it.get("Type") or ""))
        return out
    def _home_data(self):
        classes = self._classes()
        try:
            views = self._api("/emby/Users/%s/Views" % self.USER)
            got = [{"type_id": str(x["Id"]), "type_name": "[影视]" + _clean(x.get("Name"))}
                   for x in views.get("Items", []) if x.get("CollectionType") in ("movies", "tvshows")]
            if got: classes = got
        except Exception:
            pass
        data = self._api("/emby/Users/%s/Items" % self.USER,
                         {"SortBy": "DateLastContentAdded,SortName", "SortOrder": "Descending",
                          "IncludeItemTypes": "Movie,Series", "Recursive": "true", "Limit": 36})
        return {"class": classes, "list": self._list(data.get("Items"))}
    def _category(self, tid, pg):
        data = self._api("/emby/Users/%s/Items" % self.USER,
                         {"ParentId": tid, "Recursive": "true", "IncludeItemTypes": "Movie,Series",
                          "SortBy": "SortName", "SortOrder": "Ascending",
                          "StartIndex": (pg - 1) * 36, "Limit": 36})
        return self._list(data.get("Items"))
    def _detail(self, vid):
        info = self._api("/emby/Users/%s/Items/%s" % (self.USER, urllib.parse.quote(vid)))
        if not info.get("Id"): raise RuntimeError("详情无数据")
        eps = []
        if info.get("Type") == "Series":
            seasons = self._api("/emby/Shows/%s/Seasons" % vid, {"UserId": self.USER})
            for season in seasons.get("Items", []):
                if time.time() > (self._deadline or 0) - 1 and eps: break
                data = self._api("/emby/Shows/%s/Episodes" % vid,
                                 {"SeasonId": season.get("Id"), "UserId": self.USER, "Limit": 1000})
                for ep in data.get("Items", []):
                    eps.append("%s$%s" % (_clean(ep.get("Name")) or ("第%s集" % ep.get("IndexNumber")), ep.get("Id")))
        if not eps:
            eps = ["正片$" + str(info["Id"])]
        return {"vod_id": str(info["Id"]), "vod_name": _clean(info.get("Name")),
                "vod_pic": self._pic(info), "vod_remarks": _clean(info.get("ProductionYear")),
                "vod_year": _clean(info.get("ProductionYear")),
                "vod_actor": ",".join(_clean(p.get("Name")) for p in (info.get("People") or [])[:8]),
                "vod_content": _clean(info.get("Overview")),
                "vod_play_from": "Emby直连", "vod_play_url": "#".join(eps)}
    def _search(self, key, pg):
        data = self._api("/emby/Users/%s/Items" % self.USER,
                         {"SearchTerm": key, "Recursive": "true", "IncludeItemTypes": "Movie,Series",
                          "StartIndex": (pg - 1) * 36, "Limit": 36})
        return self._list(data.get("Items"))
    def _play(self, flag, pid):
        body = {"DeviceProfile": {"DirectPlayProfiles": [{"Container": "mp4,m4v,mkv,hls,webm", "Type": "Video"}],
                                  "TranscodingProfiles": [{"Container": "ts", "Type": "Video", "Protocol": "hls"}]}}
        data = self._api("/emby/Items/%s/PlaybackInfo" % urllib.parse.quote(pid),
                         {"UserId": self.USER, "IsPlayback": "false", "AutoOpenLiveStream": "false",
                          "StartTimeTicks": 0, "MaxStreamingBitrate": 7000000}, data=body)
        sources = data.get("MediaSources") or []
        if not sources: raise RuntimeError("无媒体源(可能需扫码登录)")
        ms = sources[0]
        if ms.get("DirectStreamUrl"):
            return self.HOST + ms["DirectStreamUrl"], {"User-Agent": UA, "Referer": self.HOST + "/"}
        if ms.get("TranscodingUrl"):
            return self.HOST + ms["TranscodingUrl"], {"User-Agent": UA, "Referer": self.HOST + "/"}
        if ms.get("Protocol") == "Http" and str(ms.get("Path", "")).startswith("http"):
            return ms["Path"], {"User-Agent": UA}
        raise RuntimeError("无直连地址")
