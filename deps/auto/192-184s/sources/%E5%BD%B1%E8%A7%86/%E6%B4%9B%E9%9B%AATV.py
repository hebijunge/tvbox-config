#!/usr/bin/python
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urljoin, urlparse, urlunparse

import requests
from base.spider import Spider

UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
TMDB_IMG = "https://image.tmdb.org/t/p/w342"
TMDB_DETAIL_IMG = "https://image.tmdb.org/t/p/w500"
SRC_NAMES = {
    "qilin": "官采蓝光",
    "mj": "4K60帧",
    "jl": "自营",
    "360zy": "360资源",
    "dytt": "电影天堂",
    "ik": "ikun",
    "md": "魔都",
    "fy": "官方源",
}
SRC_ORDER = ("qilin", "mj", "jl", "360zy", "dytt", "ik", "md", "fy")
DIRECT_SRCS = ("mj", "jl", "360zy", "dytt", "ik", "md")
PLATFORM_NAMES = {"qq": "腾讯", "qiyi": "爱奇艺", "youku": "优酷", "mgtv": "芒果", "bilibili": "哔哩"}
BAD_RE = re.compile(r"(解说|预告|花絮|幕后|特辑|片段|混剪|盘点|影评|速看|彩蛋|抢先|枪版|衍生|番外|特别篇)")
BAD_SUFFIX_RE = re.compile(r"^[·\-—:：\s]*(之|20\d{2}|19\d{2}|\d)")
SEP_RE = re.compile(r"^[·•・:：\-—/|（(【\[《\s]+")
VERSION_RE = re.compile(r"^(?:tc|ts|hd|bd|dvd|web|4k|1080p|720p|中字|中文字幕|双语|国语|粤语|英语|日语|韩语|原声|高清|超清|蓝光|完整版|未删减版?|加长版|导演剪辑版|剧场版|电影版|电视剧?版|动画版|真人版|水田版|新版|旧版|重制版|修复版|抢先版|正片|精华版|特别版|纪念版)+$", re.I)
CN_NUM = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "六": "6", "七": "7", "八": "8", "九": "9", "十": "10"}
GENRES_MOVIE = (("全部", ""), ("动作", "28"), ("喜剧", "35"), ("爱情", "10749"), ("悬疑", "9648"), ("科幻", "878"), ("恐怖", "27"), ("动画", "16"), ("犯罪", "80"), ("冒险", "12"), ("奇幻", "14"), ("战争", "10752"), ("纪录片", "99"))
GENRES_TV = (("全部", ""), ("动作冒险", "10759"), ("喜剧", "35"), ("悬疑", "9648"), ("犯罪", "80"), ("科幻奇幻", "10765"), ("动画", "16"), ("纪录片", "99"), ("剧情", "18"), ("爱情", "10749"), ("家庭", "10751"))
REGIONS = (("全部", ""), ("国产", "cn"), ("欧美", "en"), ("日韩", "jpkr"), ("港澳台", "hktw"))
TV_REGIONS = (("全部", ""), ("国产", "cn"), ("韩剧", "kr"), ("日剧", "jp"), ("欧美", "en"))
ANIME_REGIONS = (("全部", ""), ("国漫", "cn"), ("日漫", "jp"), ("欧美", "en"))


class Spider(Spider):
    def getName(self):
        return "洛雪TV"

    def init(self, extend=""):
        self.host = "https://tv.lxyy.club"
        if isinstance(extend, str) and extend.strip():
            s = extend.strip()
            try:
                if s.startswith("{"):
                    cfg = json.loads(s)
                    h = str(cfg.get("host") or cfg.get("url") or "").strip()
                    if h:
                        self.host = h if "://" in h else "https://" + h
                elif "://" in s:
                    self.host = s.strip()
            except Exception:
                pass
        self.host = self.host.rstrip("/")
        self.headers = {
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
            "Referer": self.host + "/",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self._cache = {}
        self._cfg_cache = None

    def _quote_url(self, url):
        try:
            u = urlparse(url)
            if not u.scheme or not u.netloc:
                return url
            path = quote(u.path, safe="/%:@!$&'()*+,;=-._~")
            query = quote(u.query, safe="=&%/:?+,;@!$'()*[]-._~")
            return urlunparse((u.scheme, u.netloc, path, u.params, query, u.fragment))
        except Exception:
            return url

    def _fix(self, url):
        u = str(url or "").strip()
        if not u:
            return ""
        if u.startswith("//"):
            u = "https:" + u
        if not re.match(r"^https?://", u, re.I):
            u = urljoin(self.host + "/", u)
        return self._quote_url(u)

    def _get_json(self, url, params, ttl, timeout):
        key = url + "?" + json.dumps(params or {}, sort_keys=True, ensure_ascii=False)
        now = time.time()
        hit = self._cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
        try:
            r = self.session.get(url, params=params or {}, headers=self.headers, timeout=timeout, verify=False)
            d = r.json()
            if isinstance(d, dict) and d.get("success") is not False:
                if len(self._cache) > 400:
                    self._cache.clear()
                self._cache[key] = (now, d)
                return d
        except Exception:
            pass
        return hit[1] if hit else {}

    def _tmdb(self, path, params=None, ttl=120):
        q = {"path": path, "language": "zh-CN"}
        q.update(params or {})
        return self._get_json(self.host + "/api/tmdb.php", q, ttl, 20)

    def _proxy(self, params, ttl=300, timeout=20):
        return self._get_json(self.host + "/api/proxy.php", params, ttl, timeout)

    def _cfg(self):
        if self._cfg_cache is None:
            d = self._proxy({"action": "config"}, 600, 15)
            self._cfg_cache = d if isinstance(d, dict) and isinstance(d.get("sources"), dict) else {}
        return self._cfg_cache

    def _src_names(self):
        names = dict(SRC_NAMES)
        for k, v in (self._cfg().get("sources") or {}).items():
            if isinstance(v, dict) and v.get("name"):
                nm = str(v["name"]).replace("🔥", "").strip()
                if nm:
                    names[str(k)] = nm
        return names

    def _src_order(self):
        order = {}
        for i, k in enumerate(SRC_ORDER):
            order[k] = i + 10
        for k, v in (self._cfg().get("sources") or {}).items():
            if isinstance(v, dict) and v.get("order") is not None:
                try:
                    order[str(k)] = int(v["order"])
                except Exception:
                    pass
        return order

    def _extend(self, extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip():
            try:
                d = json.loads(extend)
                return d if isinstance(d, dict) else {}
            except Exception:
                return {}
        return {}

    def _page(self, items, pg, pc, total):
        if pc < 1:
            pc = 1
        return {"page": pg, "pagecount": pc, "limit": len(items) or 20, "total": total, "list": items}

    def _is_media(self, url):
        u = urlparse(url or "")
        if u.scheme not in ("http", "https") or not u.netloc:
            return False
        if re.search(r"\.(?:m3u8|mp4|flv|mkv)(?:$|[?#])", u.path, re.I):
            return True
        return "m3u8" in (u.path + u.query).lower()

    def _probe_media(self, url):
        if not self._is_media(url):
            return ""
        try:
            r = self.session.get(
                url,
                headers={**self.headers, "Range": "bytes=0-2047"},
                timeout=8,
                verify=False,
                stream=True,
            )
            try:
                data = next(r.iter_content(2048), b"")
                ctype = (r.headers.get("Content-Type") or "").lower()
                if r.ok and (
                    b"#EXTM3U" in data
                    or "mpegurl" in ctype
                    or b"ftyp" in data[:32]
                    or "video/" in ctype
                    or b"FLV" in data[:16]
                ):
                    return r.url or url
            finally:
                r.close()
        except Exception:
            pass
        return ""

    def _tmdb_item(self, it, mt_default="movie"):
        mt = str(it.get("media_type") or mt_default)
        if mt not in ("movie", "tv"):
            mt = "movie"
        date = str(it.get("release_date") or it.get("first_air_date") or "")
        year = date[:4] if len(date) >= 4 else ""
        remarks = year
        score = it.get("vote_average")
        try:
            if score and float(score) > 0:
                remarks = ("%s · %.1f" % (year, float(score))) if year else ("%.1f分" % float(score))
        except Exception:
            pass
        poster = it.get("poster_path")
        return {
            "vod_id": "tmdb:%s:%s" % (mt, it.get("id")),
            "vod_name": str(it.get("title") or it.get("name") or it.get("original_title") or it.get("original_name") or ""),
            "vod_pic": (TMDB_IMG + str(poster)) if poster else "",
            "vod_remarks": remarks,
        }

    def homeContent(self, filter):
        classes = [
            {"type_id": "movie", "type_name": "电影"},
            {"type_id": "tv", "type_name": "剧集"},
            {"type_id": "anime", "type_name": "动漫"},
            {"type_id": "rank", "type_name": "热榜"},
        ]

        def opts(pairs):
            return [{"n": n, "v": v} for n, v in pairs]

        sorts = opts([("热门", "hot"), ("最新", "new"), ("高分", "rate")])
        filters = {
            "movie": [
                {"key": "sort", "name": "排序", "value": sorts},
                {"key": "genre", "name": "类型", "value": opts(GENRES_MOVIE)},
                {"key": "region", "name": "地区", "value": opts(REGIONS)},
            ],
            "tv": [
                {"key": "sort", "name": "排序", "value": sorts},
                {"key": "genre", "name": "类型", "value": opts(GENRES_TV)},
                {"key": "region", "name": "地区", "value": opts(TV_REGIONS)},
            ],
            "anime": [
                {"key": "sort", "name": "排序", "value": sorts},
                {"key": "region", "name": "地区", "value": opts(ANIME_REGIONS)},
            ],
            "rank": [
                {"key": "type", "name": "类型", "value": opts([("全部", ""), ("电影", "movie"), ("剧集", "tv")])},
            ],
        }
        return {"class": classes, "list": [], "filters": filters}

    def homeVideoContent(self):
        d = self._tmdb("trending/all/day", {"page": 1}, 300)
        items = []
        for x in d.get("results") or []:
            if isinstance(x, dict) and x.get("media_type") in ("movie", "tv") and x.get("id"):
                items.append(self._tmdb_item(x))
        return {"list": items}

    def _discover_params(self, tid, ext):
        sort = str(ext.get("sort") or "hot")
        genre = str(ext.get("genre") or "").strip()
        region = str(ext.get("region") or "").strip()
        params = {"include_adult": "false"}
        if tid == "movie":
            params["include_video"] = "false"
            if sort == "new":
                params["sort_by"] = "primary_release_date.desc"
                params["primary_release_date.lte"] = "today"
            elif sort == "rate":
                params["sort_by"] = "vote_average.desc"
                params["vote_count.gte"] = "200"
            else:
                params["sort_by"] = "popularity.desc"
        else:
            params["include_null_first_air_dates"] = "false"
            if tid == "anime":
                genre = ""
                params["with_genres"] = "16"
            if sort == "new":
                params["sort_by"] = "first_air_date.desc"
                params["first_air_date.lte"] = "today"
            elif sort == "rate":
                params["sort_by"] = "vote_average.desc"
                params["vote_count.gte"] = "200"
            else:
                params["sort_by"] = "popularity.desc"
            if genre and genre != "16":
                params["without_genres"] = "16"
        if genre:
            params["with_genres"] = genre
        if region == "cn":
            params["with_original_language"] = "zh"
            params["with_origin_country"] = "CN"
        elif region == "en":
            params["with_original_language"] = "en"
        elif region == "jpkr":
            params["with_origin_country"] = "JP|KR"
        elif region == "hktw":
            params["with_origin_country"] = "HK|TW|MO"
        elif region in ("kr", "jp"):
            params["with_origin_country"] = region.upper()
        return params

    def _category_rank(self, pg, ext):
        d = self._get_json(self.host + "/api/ranking.php", {}, 600, 15)
        rows = d.get("items") if isinstance(d, dict) else []
        rows = [x for x in (rows or []) if isinstance(x, dict) and x.get("tmdbId")]
        mt = str(ext.get("type") or "").strip()
        if mt in ("movie", "tv"):
            rows = [x for x in rows if str(x.get("mediaType")) == mt]
        size = 30
        total = len(rows)
        pc = (total + size - 1) // size
        chunk = rows[(pg - 1) * size: pg * size]
        items = []
        for x in chunk:
            people = x.get("people")
            poster = x.get("posterPath")
            items.append({
                "vod_id": "tmdb:%s:%s" % (x.get("mediaType") or "movie", x.get("tmdbId")),
                "vod_name": str(x.get("title") or ""),
                "vod_pic": (TMDB_IMG + str(poster)) if poster else "",
                "vod_remarks": ("热度 %s" % people) if people else "",
            })
        return self._page(items, pg, pc, total)

    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or "").strip()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        ext = self._extend(extend)
        if tid == "rank":
            return self._category_rank(pg, ext)
        if tid not in ("movie", "tv", "anime"):
            return self._page([], pg, 1, 0)
        mt = "movie" if tid == "movie" else "tv"
        params = self._discover_params(tid, ext)
        params["page"] = pg
        d = self._tmdb("discover/" + mt, params, 120)
        items = []
        for x in d.get("results") or []:
            if isinstance(x, dict) and x.get("id"):
                items.append(self._tmdb_item(x, mt))
        pc = int(d.get("total_pages") or 0)
        return self._page(items, pg, pc, int(d.get("total_results") or 0))

    def _light(self, t):
        t = re.sub(r"[\s\u3000]+", "", str(t or "").lower())
        t = re.sub(r"(?:第?[一二三四五六七八九十百0-9]+季|season[0-9]+)", "", t, flags=re.I)
        return t

    def _season(self, t):
        t = str(t or "")
        m = re.search(r"第\s*([一二三四五六七八九十0-9]+)\s*季", t)
        if m:
            return CN_NUM.get(m.group(1), m.group(1))
        m = re.search(r"season\s*([0-9]+)", t, re.I)
        return m.group(1) if m else ""

    def _score(self, name, wanted, year=""):
        a, b = self._light(name), self._light(wanted)
        if not a or not b:
            return 99
        if a == b:
            return 0
        if a.startswith(b):
            suf = a[len(b):]
            m = re.match(r"^[·•・:：\-—/|（(【\[《\s]*(20\d{2}|19\d{2})$", suf)
            if m:
                if year and abs(int(m.group(1)) - int(year)) <= 1:
                    return 0
                return 99
            rest = SEP_RE.sub("", suf)
            if rest and rest != suf:
                if BAD_RE.search(rest) or BAD_SUFFIX_RE.match(rest):
                    return 99
                return 1
            if VERSION_RE.match(suf) and not BAD_RE.search(suf):
                return 1
            return 99
        if b.startswith(a):
            if BAD_RE.search(a):
                return 99
            return 2
        return 99

    def _type_ok(self, t, mt):
        t = str(t or "").strip()
        if not t:
            return True
        if mt == "movie":
            if "综艺" in t or "短剧" in t or "连续剧" in t or "剧集" in t:
                return False
            if t.endswith("剧"):
                return False
            return True
        if t == "电影" or (t.endswith("片") and t != "纪录片"):
            return False
        return True

    def _candidates(self, rows, title, year, mt="movie"):
        best = {}
        w_season = self._season(title)
        for idx, row in enumerate(rows or []):
            if not isinstance(row, dict):
                continue
            src = str(row.get("source") or "")
            rid = str(row.get("id") or "")
            if not src or not rid:
                continue
            if not self._type_ok(row.get("type"), mt):
                continue
            r_season = self._season(row.get("name"))
            if w_season and r_season and w_season != r_season:
                continue
            sc = self._score(row.get("name"), title, year)
            if sc >= 99:
                continue
            ry = str(row.get("year") or "")[:4]
            if year and ry.isdigit() and abs(int(ry) - int(year)) > 1:
                continue
            val = sc + (-0.2 if (year and ry == year) else 0)
            cur = best.get(src)
            if cur is None or val < cur[0] or (val == cur[0] and idx < cur[1]):
                best[src] = (val, idx, row)
        order = self._src_order()
        items = sorted(best.items(), key=lambda kv: (order.get(kv[0], 99), kv[1][0], kv[1][1]))
        return [kv[1][2] for kv in items]

    def _split_groups(self, det, base):
        parsed = []
        for g in det.get("episodes") or []:
            if not isinstance(g, dict):
                continue
            eps = []
            for ep in g.get("episodes") or []:
                if not isinstance(ep, dict):
                    continue
                url = str(ep.get("url") or "").strip()
                if not url:
                    continue
                name = str(ep.get("name") or "").strip().replace("$", " ").replace("#", " ") or str(len(eps) + 1)
                eps.append("%s$%s" % (name, self._fix(url)))
            if eps:
                parsed.append((str(g.get("group") or "").strip(), eps))
        direct, official = [], []
        for grp, eps in parsed:
            target = direct if self._is_media(eps[0].split("$", 1)[1]) else official
            target.append((grp, eps))

        def build(items, official_side):
            out = []
            multi = len(items) > 1
            for grp, eps in items:
                if not multi:
                    nm = base
                elif official_side:
                    nm = base + "·" + PLATFORM_NAMES.get(grp, grp or "线路")
                else:
                    nm = base + "·" + (grp or "线路")
                out.append((nm, "#".join(eps)))
            return out

        return build(direct, False), build(official, True)

    def _lines_from_rows(self, rows, want_direct):
        if not rows:
            return []

        def fetch(row):
            try:
                return self._proxy({"action": "detail", "source": row.get("source"), "id": row.get("id")}, 600, 9)
            except Exception:
                return {}

        with ThreadPoolExecutor(max_workers=6) as ex:
            results = list(ex.map(fetch, rows))
        names = self._src_names()
        lines = []
        for row, d in zip(rows, results):
            src = str(row.get("source") or "")
            base = names.get(src, src)
            dets = d.get("details") if isinstance(d, dict) else None
            if not dets or not isinstance(dets[0], dict):
                continue
            direct, official = self._split_groups(dets[0], base)
            if want_direct:
                lines.extend(direct)
            else:
                lines.extend(direct or official)
        return lines

    def _find_lines(self, title, year, mt="movie"):
        sr = self._proxy({"action": "search", "wd": title, "page": "1"}, 300, 25)
        rows = sr.get("results") if isinstance(sr, dict) else []
        cands = self._candidates(rows, title, year, mt)
        direct_srcs = [r for r in cands if str(r.get("source")) in DIRECT_SRCS]
        official_srcs = [r for r in cands if str(r.get("source")) not in DIRECT_SRCS]
        lines = self._lines_from_rows(direct_srcs, True)
        if not lines:
            lines = self._lines_from_rows(official_srcs, False)
        return lines

    def _detail_tmdb(self, vid):
        parts = vid.split(":")
        if len(parts) < 3:
            return None
        mt, tid = parts[1], parts[2]
        if mt not in ("movie", "tv"):
            return None
        d = self._tmdb("%s/%s" % (mt, tid), {"append_to_response": "credits"}, 300)
        if not isinstance(d, dict) or not d.get("id") or d.get("success") is False:
            return None
        title = str(d.get("title") or d.get("name") or "").strip()
        date = str(d.get("release_date") or d.get("first_air_date") or "")
        year = date[:4] if len(date) >= 4 else ""
        genres = [str(g.get("name")) for g in (d.get("genres") or []) if isinstance(g, dict) and g.get("name")]
        credits = d.get("credits") or {}
        cast = [str(c.get("name")) for c in (credits.get("cast") or []) if isinstance(c, dict) and c.get("name")][:12]
        crew = [str(c.get("name")) for c in (credits.get("crew") or []) if isinstance(c, dict) and c.get("job") == "Director" and c.get("name")]
        if not crew:
            crew = [str(c.get("name")) for c in (d.get("created_by") or []) if isinstance(c, dict) and c.get("name")]
        score = d.get("vote_average")
        poster = d.get("poster_path")
        remarks = year
        try:
            if score and float(score) > 0:
                remarks = ("%s · %.1f" % (year, float(score))) if year else ("%.1f分" % float(score))
        except Exception:
            pass
        content = str(d.get("overview") or "").strip()
        if genres:
            content = ("类型：" + " / ".join(genres) + "\n" + content).strip()
        lines = self._find_lines(title, year, mt)
        return {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": (TMDB_DETAIL_IMG + str(poster)) if poster else "",
            "vod_year": year,
            "vod_remarks": remarks,
            "vod_actor": ",".join(cast),
            "vod_director": ",".join(crew[:3]),
            "vod_content": content,
            "vod_play_from": "$$$".join(n for n, _ in lines),
            "vod_play_url": "$$$".join(u for _, u in lines),
        }

    def _detail_src(self, vid):
        parts = vid.split(":", 2)
        if len(parts) < 3:
            return None
        src, sid = parts[1], parts[2]
        d = self._proxy({"action": "detail", "source": src, "id": sid}, 600, 15)
        dets = d.get("details") if isinstance(d, dict) else None
        if not dets or not isinstance(dets[0], dict):
            return None
        det = dets[0]
        base = self._src_names().get(src, src)
        direct, official = self._split_groups(det, base)
        lines = direct or official
        pic = str(det.get("pic") or "").strip()
        if pic.startswith("http://"):
            pic = "https://" + pic[7:]
        return {
            "vod_id": vid,
            "vod_name": str(det.get("name") or ""),
            "vod_pic": pic,
            "vod_year": str(det.get("year") or ""),
            "vod_area": str(det.get("area") or ""),
            "vod_lang": str(det.get("lang") or ""),
            "vod_remarks": str(det.get("remarks") or ""),
            "vod_actor": str(det.get("actor") or ""),
            "vod_director": str(det.get("director") or ""),
            "vod_content": str(det.get("content") or "").strip(),
            "vod_play_from": "$$$".join(n for n, _ in lines),
            "vod_play_url": "$$$".join(u for _, u in lines),
        }

    def detailContent(self, ids):
        ids = ids if isinstance(ids, list) else [ids]
        out = []
        for raw in ids:
            vid = str(raw or "").strip()
            item = None
            if vid.startswith("tmdb:"):
                item = self._detail_tmdb(vid)
            elif vid.startswith("src:"):
                item = self._detail_src(vid)
            if item:
                out.append(item)
        return {"list": out}

    def _search_rows(self, rows):
        order = self._src_order()
        clean = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            if not str(row.get("source") or "") or not str(row.get("id") or ""):
                continue
            clean.append(row)
        clean.sort(key=lambda r: (0 if str(r.get("source")) in DIRECT_SRCS else 1, order.get(str(r.get("source")), 99)))
        miss = [r for r in clean if not r.get("pic") and str(r.get("source")) in DIRECT_SRCS][:40]
        picmap = {}
        for i in range(0, len(miss), 20):
            batch = [{"source": r.get("source"), "id": r.get("id")} for r in miss[i:i + 20]]
            d = self._proxy({"action": "posters", "items": json.dumps(batch, ensure_ascii=False)}, 600, 12)
            for it in d.get("items") or []:
                if isinstance(it, dict) and it.get("pic"):
                    picmap[(str(it.get("source")), str(it.get("id")))] = str(it.get("pic"))
        items = []
        for r in clean:
            src = str(r.get("source"))
            rid = str(r.get("id"))
            pic = str(r.get("pic") or "").strip() or picmap.get((src, rid), "")
            if pic.startswith("http://"):
                pic = "https://" + pic[7:]
            remarks = str(r.get("remarks") or "").strip() or str(r.get("year") or "").strip() or str(r.get("type") or "").strip()
            items.append({
                "vod_id": "src:%s:%s" % (src, rid),
                "vod_name": str(r.get("name") or ""),
                "vod_pic": pic,
                "vod_remarks": remarks,
                "vod_year": str(r.get("year") or ""),
            })
        return self._page(items, 1, 1, len(items))

    def searchContent(self, key, quick, pg="1"):
        key = str(key or "").strip()
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        if not key:
            return self._page([], pg, 1, 0)
        sr = self._proxy({"action": "search", "wd": key, "page": "1"}, 180, 30)
        rows = sr.get("results") if isinstance(sr, dict) else None
        if rows:
            if pg > 1:
                return self._page([], pg, 1, len(rows))
            return self._search_rows(rows)
        d = self._tmdb("search/multi", {"query": key, "include_adult": "false", "page": pg}, 180)
        items = []
        for x in d.get("results") or []:
            if isinstance(x, dict) and x.get("media_type") in ("movie", "tv") and x.get("id"):
                items.append(self._tmdb_item(x))
        pc = int(d.get("total_pages") or 0)
        return self._page(items, pg, pc, int(d.get("total_results") or 0))

    def playerContent(self, flag, id, vipFlags):
        url = self._fix(id)
        if not url:
            return {"parse": 1, "url": "", "header": json.dumps(self.headers)}
        if self._is_media(url):
            probe = self._probe_media(url)
            return {"parse": 0, "url": probe or url, "header": json.dumps(self.headers)}
        return {"parse": 1, "url": url, "header": json.dumps(self.headers)}
