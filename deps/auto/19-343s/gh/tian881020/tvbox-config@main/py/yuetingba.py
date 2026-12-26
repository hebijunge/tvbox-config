# -*- coding: utf-8 -*-
"""悦听吧 TVBox 源 (2026-12-18 自写实测)
HTML 书目/章节列表 + /api/app/docs-listen/{章节}/audio-url 取音频直链; 付费章节不列。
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
CATS = [('1', '[听书]玄幻'), ('4', '[听书]都市'), ('2', '[听书]历史'), ('6', '[听书]名著'), ('7', '[听书]女频'), ('5', '[听书]科幻'), ('3', '[听书]武侠'), ('a', '[听书]评书'), ('8', '[听书]社科')]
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
    NAME = "悦听吧"
    HOST = "http://www.yuetingba.cn"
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

    # 悦听吧 HTML 书目/章节 + audio-url 接口取音频直链
    def _books(self, page_html):
        items, seen = [], set()
        blocks = re.split(r'section-box-list-item', page_html or "")
        for block in blocks[1:]:
            m = re.search(r'href=["\']/book/detail/([^/"\']+)/\d+["\']', block)
            t = re.search(r'box-list-item-text-title[^>]*>\s*<a[^>]*>([\s\S]*?)</a>', block)
            if not m or not t or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            img = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', block)
            pic = urllib.parse.urljoin(self.host + "/", img.group(1)) if img else ""
            spans = [_clean(x) for x in
                     re.findall(r'<span[^>]+title=["\']([^"\']+)["\']', block)]
            card = self._card(m.group(1), t.group(1), pic,
                              " / ".join([s for s in spans if s][:2]), 1.0)
            if card:
                items.append(card)
        return items

    def _refresh_list(self, deadline):
        return self._books(self._get_text(self.host + "/", deadline=deadline))[:30]

    def _category(self, tid, page, extend, deadline):
        url = "%s/book/%s/%s" % (self.host, urllib.parse.quote(tid or "1"), page)
        items = self._books(self._get_text(url, deadline=deadline, cache_ttl=120))
        if not items:
            raise IOError("该分类暂无书目")
        return self._result(items, page)

    def _search(self, keyword, page, deadline):
        url = "%s/Search?type=1&name=%s&pageIndex=%s" % (
            self.host, urllib.parse.quote(keyword), page)
        items = self._books(self._get_text(url, deadline=deadline, cache_ttl=120))
        if not items:
            raise IOError("未搜到《%s》" % keyword)
        return self._result(items, page)

    @staticmethod
    def _episodes(page_html):
        eps = []
        for m in re.finditer(r'<div id="item_([0-9a-f-]{36})"[^>]*>([\s\S]*?)</div>\s*</div>',
                             page_html or "", re.I):
            titles = re.findall(r'<a[^>]+title="([^"]+)"', m.group(2))
            name = _clean(titles[-1]) if titles else ""
            if name and not re.search(r"付费|会员|VIP", name):
                eps.append((m.group(1), name.replace("$", "_").replace("#", "_")))
        return eps

    @staticmethod
    def _field(page_html, label):
        m = re.search(r'text-desc-title[^>]*>\s*' + label +
                      r'：?\s*</span>\s*<span[^>]*text-desc-content[^>]*>([\s\S]*?)</span>',
                      page_html or "")
        return _clean(m.group(1)) if m else ""

    def _detail(self, vid, deadline):
        bid = vid.strip()
        first = self._get_text("%s/book/detail/%s/0" % (self.host, bid),
                               deadline=deadline, cache_ttl=600)
        title_m = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", first)
        title = _clean(title_m.group(1)) if title_m else bid
        eps, seen = [], set()
        for eid, name in self._episodes(first):
            if eid not in seen:
                seen.add(eid)
                eps.append((eid, name))
        offsets = sorted({int(x) for x in
                          re.findall(r"/book/detail/" + re.escape(bid) + r"/(\d+)", first)})
        for off in [o for o in offsets if o][:8]:
            if time.time() > deadline - 1.5 or len(eps) >= 1600:
                break
            try:
                page_html = self._get_text(
                    "%s/book/detail/%s/%s" % (self.host, bid, off),
                    deadline=deadline, cache_ttl=600)
            except Exception:
                break
            for eid, name in self._episodes(page_html):
                if eid not in seen:
                    seen.add(eid)
                    eps.append((eid, name))
        if not eps:
            raise IOError("这本书暂无可播章节")
        pic_m = re.search(r'books-detail-img">[\s\S]*?<img[^>]+src=["\']([^"\']+)["\']', first)
        pic = urllib.parse.urljoin(self.host + "/", pic_m.group(1)) if pic_m else ""
        desc_m = re.search(r'内容简介：</h4>[\s\S]*?text-desc-content[^>]*>\s*<p>([\s\S]*?)</p>', first)
        parts = ["%s$%s" % (name, eid) for eid, name in eps]
        return self._vod(bid, title, pic, self._field(first, r"状\s*态"),
                         _clean(desc_m.group(1)) if desc_m else "",
                         "悦听吧", "#".join(parts),
                         actor=self._field(first, r"演\s*播"),
                         director=self._field(first, r"作\s*者"),
                         type_name="听书")

    def _player(self, flag, pid, deadline):
        if not re.match(r"^[0-9a-f-]{36}$", pid or "", re.I):
            raise IOError("章节参数无效")
        url = "%s/api/app/docs-listen/%s/audio-url" % (self.host, pid)
        text = self._request("GET", url, deadline=deadline, headers={
            "Referer": "%s/book/ting/%s" % (self.host, pid)}).decode("utf-8", "ignore").strip()
        if not text.startswith("http"):
            raise IOError("未取得音频地址(可能为付费章节)")
        result = self._play(text, self.host + "/")
        result["url"] = text
        return result
