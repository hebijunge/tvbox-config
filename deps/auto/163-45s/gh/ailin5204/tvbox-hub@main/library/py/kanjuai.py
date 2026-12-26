# -*- coding: utf-8 -*-
"""
@header({
  searchable: 1,
  filterable: 1,
  quickSearch: 1,
  title: '看剧AI',
  lang: 'hipy'
})
"""
"""
看剧AI (kanju.ai) - 催壳可用源
- 栏目完整（电影/电视剧/动漫/综艺/短剧/最近更新）
- 详情页信息与原站一致，播放线路按清晰度优先（4K优先）
- 详情页相关推荐跳转接通：列表A -> 详情B -> 相关推荐C，返回到B再返回到A
- 自动切换域名
"""
import json
import time
import hmac
import hashlib
import secrets
import re
from urllib.parse import quote, urlencode

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def init(self, extend=''):
            pass

try:
    import requests
except Exception:
    requests = None


class Spider(BaseSpider):
    def getName(self):
        return "看剧AI"

    def init(self, extend=""):
        self.site = "https://kanju.ai"
        self.domains = [
            "https://kanju.ai",
            "https://www.kanju.ai",
            "https://kanju93.com",
            "https://www.kanju93.com",
            "https://kanju1.com",
            "https://main.kanju13.com",
        ]
        self.secret = "557d0e4ae929f438da6bd84412374e6086b8af09b3fed54bf22601d5bf8c54a0"
        self.ua = (
            "Mozilla/5.0 (Linux; Android 12; Mobile) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
        )
        self.timeout = 15
        self.session = requests.Session() if requests else None
        self._anon_ok = False
        self._classes = [
            {"type_name": "最近更新", "type_id": "updates"},
            {"type_name": "电影", "type_id": "movie"},
            {"type_name": "电视剧", "type_id": "series"},
            {"type_name": "动漫", "type_id": "anime"},
            {"type_name": "综艺", "type_id": "variety"},
            {"type_name": "短剧", "type_id": "short_drama"},
        ]
        self._filter_cache = None
        self._load_extend(extend)

    def _load_extend(self, extend):
        if not extend:
            return
        cfg = None
        if isinstance(extend, dict):
            cfg = extend
        elif isinstance(extend, str):
            s = extend.strip()
            if s.startswith("http://") or s.startswith("https://"):
                self._set_site(s)
                return
            try:
                cfg = json.loads(s)
            except Exception:
                cfg = None
        if not isinstance(cfg, dict):
            return
        domains = cfg.get("domains") or cfg.get("hosts") or cfg.get("site")
        if isinstance(domains, str):
            domains = [x.strip() for x in re.split(r"[,|\s]+", domains) if x.strip()]
        if isinstance(domains, list):
            ds = []
            for d in domains:
                d = str(d or "").strip().rstrip("/")
                if d.startswith("http://") or d.startswith("https://"):
                    ds.append(d)
            if ds:
                self.domains = ds + [x for x in self.domains if x not in ds]
                self.site = self.domains[0]
        host = cfg.get("host")
        if isinstance(host, str) and host.startswith("http"):
            self._set_site(host)
        sec = cfg.get("secret")
        if isinstance(sec, str) and len(sec) >= 16:
            self.secret = sec.strip()

    def _set_site(self, url):
        u = str(url or "").strip().rstrip("/")
        if not u:
            return
        self.site = u
        if u not in self.domains:
            self.domains = [u] + self.domains

    # ---------------- sign / request ----------------
    def _sign_headers(self, method, path, base=None):
        base = (base or self.site).rstrip("/")
        host = re.sub(r"^https?://", "", base)
        ts = str(int(time.time() * 1000))
        nonce = secrets.token_hex(16)
        msg = "{}\n{}\n{}\n{}".format(method.upper(), path, ts, nonce)
        sig = hmac.new(self.secret.encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()
        return {
            "Accept": "application/json, text/plain, */*",
            "User-Agent": self.ua,
            "X-AI-Movie-Site-Host": host,
            "x-ai-movie-timestamp": ts,
            "x-ai-movie-nonce": nonce,
            "x-ai-movie-signature": sig,
            "Origin": base,
            "Referer": base + "/",
        }

    def _abs_url(self, url):
        u = str(url or "").strip()
        if not u:
            return ""
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("http://") or u.startswith("https://"):
            return u
        if u.startswith("/"):
            return self.site.rstrip("/") + u
        return self.site.rstrip("/") + "/" + u

    def _request(self, method, path, params=None, data=None, retry=2, allow_anon=True):
        if not requests:
            return None, "requests unavailable"
        last_err = "request failed"
        domains = [self.site] + [d for d in self.domains if d != self.site]
        for domain in domains:
            base = domain.rstrip("/")
            full_path = path
            if params:
                qs = urlencode(params, doseq=True)
                full_path = path + ("&" if "?" in path else "?") + qs
            url = base + full_path
            for _ in range(max(1, retry)):
                try:
                    headers = self._sign_headers(method, full_path, base)
                    if data is not None:
                        headers["Content-Type"] = "application/json"
                    resp = self.session.request(
                        method=method.upper(),
                        url=url,
                        headers=headers,
                        json=data if data is not None else None,
                        timeout=self.timeout,
                        allow_redirects=True,
                    )
                    # 命中可用域名则记住
                    if resp.status_code < 500:
                        self._set_site(base)
                    if resp.status_code == 401 and allow_anon:
                        # 尝试匿名会话后重试一次
                        if self._ensure_anon(force=True):
                            headers = self._sign_headers(method, full_path, base)
                            if data is not None:
                                headers["Content-Type"] = "application/json"
                            resp = self.session.request(
                                method=method.upper(), url=url, headers=headers,
                                json=data if data is not None else None,
                                timeout=self.timeout, allow_redirects=True,
                            )
                    if resp.status_code >= 200 and resp.status_code < 300:
                        try:
                            return resp.json(), None
                        except Exception:
                            return None, "json parse error"
                    last_err = "http %s" % resp.status_code
                    # 404/400 不换重试同域多次，但可换域
                    if resp.status_code in (400, 401, 403, 404):
                        break
                except Exception as e:
                    last_err = str(e)
                    continue
        return None, last_err

    def _get(self, path, params=None, **kw):
        return self._request("GET", path, params=params, data=None, **kw)

    def _post(self, path, data=None, **kw):
        return self._request("POST", path, params=None, data=data, **kw)

    def _ensure_anon(self, force=False):
        if self._anon_ok and not force:
            return True
        if not self.session:
            return False
        # 清理旧会话再拿新匿名会话
        try:
            self.session.cookies.clear()
        except Exception:
            pass
        data, err = self._post("/v1/users/anonymous", data={}, allow_anon=False)
        if data and isinstance(data, dict) and data.get("object") == "user.session":
            self._anon_ok = True
            return True
        self._anon_ok = False
        return False

    # ---------------- helpers ----------------
    def _txt(self, v):
        if v is None:
            return ""
        if isinstance(v, (list, tuple)):
            return " ".join([self._txt(x) for x in v if self._txt(x)]).strip()
        return str(v).strip()

    def _pick_poster(self, item):
        for k in ("poster_url", "carousel_url", "backdrop_url", "vod_pic", "pic"):
            v = self._txt(item.get(k))
            if v:
                return self._abs_url(v)
        return ""

    def _remarks(self, item):
        for k in ("episode_progress_text", "remarks", "remark", "vod_remarks"):
            v = self._txt(item.get(k))
            if v:
                return v
        ep = item.get("episode_count") or item.get("available_episode_count")
        if ep:
            return "共%s集" % ep
        return ""

    def _build_vod(self, item):
        vid = self._txt(item.get("id") or item.get("variant_id") or item.get("vod_id"))
        name = self._txt(item.get("title") or item.get("name") or item.get("vod_name")) or "未命名"
        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": self._pick_poster(item),
            "vod_remarks": self._remarks(item),
            "vod_year": self._txt(item.get("year") or item.get("vod_year")),
            "vod_content": self._txt(item.get("description") or item.get("vod_content")),
        }

    def _line_score(self, line):
        text = " ".join([
            self._txt(line.get("label")),
            self._txt(line.get("display_label")),
            self._txt(line.get("provider_name")),
            self._txt(line.get("play_from")),
            self._txt(line.get("url_kind")),
        ]).lower()
        score = 0
        if "4k" in text:
            score += 400
        if "2160" in text:
            score += 380
        if "1080" in text:
            score += 260
        if "720" in text:
            score += 180
        if "官方" in text:
            score += 40
        if "m3u8" in text:
            score += 20
        if "mp4" in text:
            score += 15
        # 默认优先级
        try:
            score += int(float(line.get("preference_weight") or 0)) // 10
        except Exception:
            pass
        if line.get("default_priority"):
            score += 30
        return score

    # ---------------- category/home ----------------
    def homeContent(self, filter):
        classes = list(self._classes)
        filters = {}
        data, _ = self._get("/v1/runtime/bootstrap")
        try:
            cat_ui = (data or {}).get("catalog_ui") or {}
            chs = cat_ui.get("channels") or []
            if isinstance(chs, list) and chs:
                # 保留已知顺序，补齐缺失
                known = {c["type_id"]: c for c in classes}
                ordered = []
                for ch in chs:
                    key = self._txt(ch.get("key"))
                    label = self._txt(ch.get("label"))
                    if not key:
                        continue
                    if key == "recommend":
                        # 推荐页不是标准列表接口，跳过
                        continue
                    if key in known:
                        known[key]["type_name"] = label or known[key]["type_name"]
                        ordered.append(known[key])
                        del known[key]
                for c in classes:
                    if c["type_id"] in known:
                        ordered.append(known[c["type_id"]])
                if ordered:
                    classes = ordered
            catalogs = cat_ui.get("catalogs") or []
            if isinstance(catalogs, list):
                for cat in catalogs:
                    kind = self._txt(cat.get("kind"))
                    if not kind:
                        continue
                    rows = cat.get("rows") or []
                    frows = []
                    for row in rows:
                        key = self._txt(row.get("key"))
                        name = self._txt(row.get("label") or row.get("name") or key)
                        opts = row.get("options") or []
                        values = [{"n": "全部", "v": ""}]
                        for opt in opts:
                            if not isinstance(opt, dict):
                                continue
                            if opt.get("enabled") is False:
                                continue
                            oname = self._txt(opt.get("label") or opt.get("key"))
                            params = opt.get("params") or {}
                            # 只取该key对应参数，避免冲突
                            val = ""
                            if isinstance(params, dict):
                                if key in params:
                                    val = self._txt(params.get(key))
                                elif key == "year":
                                    # year 可能是 year/year_gte/year_lte 组合，编码传递
                                    # 保持原样 json
                                    val = json.dumps(params, ensure_ascii=False)
                                else:
                                    # 兜底取第一个
                                    for _, vv in params.items():
                                        val = self._txt(vv)
                                        if val:
                                            break
                            if oname:
                                values.append({"n": oname, "v": val})
                        if key and len(values) > 1:
                            frows.append({"key": key, "name": name, "value": values})
                    if frows:
                        filters[kind] = frows
        except Exception:
            pass
        self._filter_cache = filters
        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        data, err = self._get("/v1/feed/home", params={"platform": "web"})
        videos = []
        try:
            for sec in (data or {}).get("sections") or []:
                for card in sec.get("cards") or []:
                    v = self._build_vod(card)
                    if v.get("vod_id"):
                        videos.append(v)
        except Exception:
            pass
        # 去重
        seen = set()
        uniq = []
        for v in videos:
            if v["vod_id"] in seen:
                continue
            seen.add(v["vod_id"])
            uniq.append(v)
        return {"list": uniq}

    def categoryContent(self, tid, pg, filter, extend):
        tid = self._txt(tid) or "movie"
        pg = int(pg or 1)
        ext = extend or {}
        if not isinstance(ext, dict):
            ext = {}

        limit = 24
        params = {"page": pg, "limit": limit}

        # 最近更新：走首页feed聚合
        if tid == "updates":
            data, err = self._get("/v1/feed/home", params={"platform": "web"})
            cards = []
            for sec in (data or {}).get("sections") or []:
                for card in sec.get("cards") or []:
                    cards.append(card)
            # 简单分页
            start = (pg - 1) * limit
            end = start + limit
            page_cards = cards[start:end]
            videos = [self._build_vod(c) for c in page_cards if self._txt(c.get("id"))]
            return {"list": videos, "page": pg, "pagecount": 9999, "limit": limit, "total": 999999}

        params["kind"] = tid
        params["intent"] = "catalog_search"
        # 默认排序
        sort = self._txt(ext.get("sort")) or "heat_desc"
        params["sort"] = sort

        # 处理筛选
        for k in ("genre", "area", "language", "year", "sort"):
            val = ext.get(k)
            if val is None:
                continue
            if isinstance(val, str) and not val.strip():
                continue
            if k == "year" and isinstance(val, str) and val.strip().startswith("{"):
                try:
                    obj = json.loads(val)
                    if isinstance(obj, dict):
                        for yk, yv in obj.items():
                            params[yk] = yv
                        continue
                except Exception:
                    pass
            params[k] = val

        data, err = self._get("/v1/browse/catalog", params=params)
        cards = []
        if isinstance(data, dict):
            if isinstance(data.get("cards"), list):
                cards = data.get("cards")
            elif isinstance(data.get("items"), list):
                cards = data.get("items")
            elif isinstance(data.get("list"), list):
                cards = data.get("list")
        videos = [self._build_vod(c) for c in cards if self._txt(c.get("id") or c.get("variant_id"))]
        return {"list": videos, "page": pg, "pagecount": 9999, "limit": limit, "total": 999999}

    # ---------------- detail ----------------
    def _parse_rel_id(self, vid):
        raw = self._txt(vid)
        if raw.startswith("rel:"):
            return raw[4:].strip()
        return raw

    def _get_detail_data(self, vid):
        vid = self._parse_rel_id(vid)
        data, err = self._get("/v1/catalog/%s" % quote(vid, safe=""))
        if isinstance(data, dict) and data.get("id"):
            return data
        return None

    def _get_play_entry(self, variant_id, episode_token):
        params = {"episode_token": episode_token}
        data, err = self._get("/v1/playback/entry/%s" % quote(variant_id, safe=""), params=params)
        if isinstance(data, dict) and data.get("object") == "playback.entry":
            return data
        return None

    def _resolve_line(self, variant_id, episode_token, line):
        ticket_url = self._txt(line.get("url"))
        ticket = ticket_url
        if ticket.startswith("resolve://"):
            ticket = ticket[len("resolve://"):]
        body = {
            "ticket": ticket,
            "line_id": self._txt(line.get("id") or line.get("playback_source_id")),
            "variant_id": variant_id,
            "episode_token": episode_token,
        }
        data, err = self._post("/v1/playback/resolve-line", data=body)
        if isinstance(data, dict):
            line2 = data.get("line") or {}
            url = self._txt(line2.get("url"))
            if url.startswith("http://") or url.startswith("https://"):
                return url
        return ""

    def _pick_best_line(self, lines):
        if not isinstance(lines, list) or not lines:
            return None
        scored = []
        for i, line in enumerate(lines):
            if not isinstance(line, dict):
                continue
            scored.append((self._line_score(line), -i, line))
        if not scored:
            return lines[0]
        scored.sort(reverse=True)
        return scored[0][2]

    def _build_play_from_url(self, detail, variant_id):
        episodes = detail.get("episodes") or []
        # 选一个用于探测线路的集：优先第一集
        probe_ep = episodes[0] if episodes else None
        line_options = []
        ep_lines_map = {}  # episode_token -> lines
        entry = None
        if probe_ep and probe_ep.get("token"):
            entry = self._get_play_entry(variant_id, self._txt(probe_ep.get("token")))
        if entry:
            line_options = entry.get("line_options") or []
            # entry 里 episodes 也带 lines（当前页）
            for ep in entry.get("episodes") or []:
                tok = self._txt(ep.get("token"))
                if tok:
                    ep_lines_map[tok] = ep.get("lines") or []

        # 没有 line_options 时从 detail 兜底（少见）
        if not line_options:
            groups = detail.get("playback_groups") or []
            for g in groups:
                gid = self._txt(g.get("id"))
                if not gid:
                    continue
                line_options.append({
                    "id": gid,
                    "label": self._txt(g.get("label") or gid),
                    "display_label": self._txt(g.get("label") or gid),
                    "provider_name": self._txt(g.get("label") or gid),
                    "play_from": gid,
                    "url_kind": self._txt(g.get("type") or ""),
                    "preference_weight": 0,
                })

        # 按分数降序（4K优先）
        decorated = []
        for idx, line in enumerate(line_options):
            if not isinstance(line, dict):
                continue
            decorated.append((self._line_score(line), -idx, line))
        decorated.sort(reverse=True)
        ordered_lines = [x[2] for x in decorated] if decorated else []

        # 如果没有拿到 episodes（某些情况），至少保留一个占位
        if not episodes:
            episodes = []

        play_froms = []
        play_urls = []

        for line in ordered_lines:
            line_id = self._txt(line.get("id") or line.get("playback_source_id") or line.get("play_from"))
            line_name = self._txt(line.get("display_label") or line.get("label") or line.get("provider_name") or line_id)
            if not line_id:
                continue
            # 标记4K
            show_name = line_name
            low = line_name.lower()
            if ("4k" in low or "2160" in low) and "4K" not in show_name:
                show_name = "4K-" + show_name
            ep_parts = []
            for ep in episodes:
                ep_name = self._txt(ep.get("title") or ep.get("display_name") or ep.get("key")) or ("第%s集" % (ep.get("number") or ""))
                ep_token = self._txt(ep.get("token"))
                if not ep_token:
                    continue
                # 编码播放ID: kj|variant|episode_token|line_id
                play_id = "kj|%s|%s|%s" % (variant_id, ep_token, line_id)
                ep_parts.append("%s$%s" % (ep_name.replace("$", "＄").replace("#", "＃"), play_id))
            if ep_parts:
                play_froms.append(show_name)
                play_urls.append("#".join(ep_parts))

        # 没有探测到线路但有剧集，给一个默认线路
        if not play_froms and episodes:
            ep_parts = []
            for ep in episodes:
                ep_name = self._txt(ep.get("title") or ep.get("display_name")) or ("第%s集" % (ep.get("number") or ""))
                ep_token = self._txt(ep.get("token"))
                if not ep_token:
                    continue
                play_id = "kj|%s|%s|%s" % (variant_id, ep_token, "default")
                ep_parts.append("%s$%s" % (ep_name.replace("$", "＄").replace("#", "＃"), play_id))
            if ep_parts:
                play_froms.append("默认线路")
                play_urls.append("#".join(ep_parts))

        # 相关推荐（C返回B返回A）：放在详情页的一个播放源里，点击后 playerContent 解析并返回目标视频可播地址
        rel_cards = detail.get("related_cards") or detail.get("related") or []
        # 有些接口没有 related_cards，尝试用同类热榜做相关推荐兜底
        if not rel_cards:
            kind = self._txt(detail.get("content_kind") or detail.get("kind") or "movie")
            rel_data, _ = self._get("/v1/browse/catalog", params={"kind": kind, "sort": "heat_desc", "limit": 12, "page": 1})
            rel_cards = (rel_data or {}).get("cards") or []
        rel_eps = []
        cur_id = self._txt(detail.get("id") or variant_id)
        for card in rel_cards:
            rid = self._txt(card.get("id") or card.get("variant_id"))
            if not rid or rid == cur_id:
                continue
            rname = self._txt(card.get("title") or card.get("name")) or ("相关推荐-" + rid[-6:])
            rname = rname.replace("$", "＄").replace("#", "＃")
            rel_eps.append("%s$rel:%s" % (rname, rid))
            if len(rel_eps) >= 12:
                break
        if rel_eps:
            play_froms.append("相关推荐")
            play_urls.append("#".join(rel_eps))

        return play_froms, play_urls

    def detailContent(self, ids):
        try:
            if isinstance(ids, (list, tuple)):
                vid = ids[0] if ids else ""
            else:
                vid = ids
            vid = self._txt(vid)
            if not vid:
                return {"list": []}
            # 相关推荐点击可能传 rel:
            detail = self._get_detail_data(vid)
            if not detail:
                return {"list": [], "msg": "未获取到详情"}

            variant_id = self._txt(detail.get("variant_id") or detail.get("id") or vid)
            play_froms, play_urls = self._build_play_from_url(detail, variant_id)

            desc = self._txt(detail.get("description") or detail.get("intro") or detail.get("vod_content"))
            score = detail.get("score")
            if score not in (None, "", 0, "0"):
                desc = ("评分：%s\n%s" % (score, desc)).strip()

            vod = {
                "vod_id": self._parse_rel_id(vid),
                "vod_name": self._txt(detail.get("title") or detail.get("name")) or "未命名",
                "vod_pic": self._pick_poster(detail),
                "type_name": " ".join([self._txt(x) for x in (detail.get("genres") or []) if self._txt(x)]) or self._txt(detail.get("content_kind")),
                "vod_year": self._txt(detail.get("year")),
                "vod_area": self._txt(detail.get("area")),
                "vod_remarks": self._remarks(detail),
                "vod_actor": " ".join([self._txt(x) for x in (detail.get("actors") or []) if self._txt(x)]),
                "vod_director": " ".join([self._txt(x) for x in (detail.get("directors") or []) if self._txt(x)]),
                "vod_content": desc,
                "vod_play_from": "$$$".join(play_froms) if play_froms else "看剧AI",
                "vod_play_url": "$$$".join(play_urls) if play_urls else "暂无播放$" + self.site,
            }
            return {"list": [vod]}
        except Exception as e:
            return {"list": [], "msg": str(e)}

    # ---------------- search ----------------
    def searchContent(self, key, quick, pg="1"):
        key = self._txt(key)
        if not key:
            return {"list": []}
        pg = int(pg or 1)
        # 优先用 suggest 拿精确 kind，再走 browse/catalog
        kind = ""
        sug, _ = self._get("/v1/suggest", params={"q": key})
        try:
            sugs = (sug or {}).get("suggestions") or []
            if sugs:
                plan = sugs[0].get("plan") or {}
                kind = self._txt(plan.get("kind"))
        except Exception:
            pass

        params = {"page": pg, "limit": 24, "intent": "catalog_search", "q": key}
        data, err = self._get("/v1/browse/catalog", params=params)
        cards = (data or {}).get("cards") or []
        # 带上 suggest 识别的类型再做一次精确检索（仅当结果偏少时）
        if kind and len(cards) < 8:
            p2 = dict(params)
            p2["kind"] = kind
            d2, _ = self._get("/v1/browse/catalog", params=p2)
            c2 = (d2 or {}).get("cards") or []
            if c2:
                cards = c2

        result = []
        for card in cards:
            v = self._build_vod(card)
            if v.get("vod_id"):
                result.append(v)
        # 去重
        seen=set(); uniq=[]
        for v in result:
            if v["vod_id"] in seen: continue
            seen.add(v["vod_id"]); uniq.append(v)
        return {"list": uniq, "page": pg}

    # ---------------- play ----------------
    def _parse_play_id(self, pid):
        raw = self._txt(pid)
        if raw.startswith("kj|"):
            parts = raw.split("|", 3)
            if len(parts) == 4:
                return {"variant_id": parts[1], "episode_token": parts[2], "line_id": parts[3]}
        if raw.startswith("rel:"):
            return {"rel": raw[4:].strip()}
        # 兼容直接给url
        return {"url": raw}

    def _resolve_episode_best(self, variant_id, episode_token, prefer_line_id=""):
        if not self._ensure_anon(False):
            self._ensure_anon(True)
        entry = self._get_play_entry(variant_id, episode_token)
        if not entry:
            # 再尝试强制匿名
            self._ensure_anon(True)
            entry = self._get_play_entry(variant_id, episode_token)
        if not entry:
            return ""

        lines = entry.get("line_options") or []
        if not lines:
            # 兜底：episodes里找当前集
            for ep in entry.get("episodes") or []:
                if self._txt(ep.get("token")) == episode_token:
                    lines = ep.get("lines") or []
                    break
        if not lines:
            return ""

        # 先按偏好 line_id
        chosen = None
        if prefer_line_id and prefer_line_id != "default":
            for line in lines:
                lid = self._txt(line.get("id") or line.get("playback_source_id"))
                if lid == prefer_line_id:
                    chosen = line
                    break
        if not chosen:
            # 4K优先
            chosen = self._pick_best_line(lines)

        # 如果已是直链
        url = self._txt(chosen.get("url"))
        uk = self._txt(chosen.get("url_kind"))
        if url.startswith("http://") or url.startswith("https://"):
            if uk != "resolve_ticket":
                return url

        # 需要解析 ticket
        if url.startswith("resolve://") or uk == "resolve_ticket" or chosen.get("resolve_required"):
            resolved = self._resolve_line(variant_id, episode_token, chosen)
            if resolved:
                return resolved

        # 兜底尝试其他线路（按优先级）
        sorted_lines = sorted(lines, key=lambda x: self._line_score(x) if isinstance(x, dict) else -1, reverse=True)
        for line in sorted_lines:
            if not isinstance(line, dict):
                continue
            u = self._txt(line.get("url"))
            k = self._txt(line.get("url_kind"))
            if u.startswith("http") and k != "resolve_ticket":
                return u
            if u.startswith("resolve://") or k == "resolve_ticket" or line.get("resolve_required"):
                resolved = self._resolve_line(variant_id, episode_token, line)
                if resolved:
                    return resolved
        return ""

    def playerContent(self, flag, id, vipFlags):
        try:
            info = self._parse_play_id(id)

            # 相关推荐：解析目标视频第一集最佳线路
            if info.get("rel"):
                rid = info["rel"]
                detail = self._get_detail_data(rid)
                if not detail:
                    return {"parse": 0, "url": self.site, "header": {"User-Agent": self.ua}}
                variant_id = self._txt(detail.get("variant_id") or detail.get("id") or rid)
                eps = detail.get("episodes") or []
                if not eps:
                    return {"parse": 0, "url": self.site, "header": {"User-Agent": self.ua}}
                ep_token = self._txt(eps[0].get("token"))
                play_url = self._resolve_episode_best(variant_id, ep_token, "")
                if play_url:
                    return {"parse": 0, "url": play_url, "header": {"User-Agent": self.ua, "Referer": self.site + "/"}}
                return {"parse": 0, "url": self.site, "header": {"User-Agent": self.ua}}

            # 直接URL
            if info.get("url") and (info["url"].startswith("http://") or info["url"].startswith("https://")):
                return {"parse": 0, "url": info["url"], "header": {"User-Agent": self.ua, "Referer": self.site + "/"}}

            variant_id = info.get("variant_id", "")
            episode_token = info.get("episode_token", "")
            line_id = info.get("line_id", "")
            if not variant_id or not episode_token:
                return {"parse": 0, "url": self.site, "header": {"User-Agent": self.ua}}

            play_url = self._resolve_episode_best(variant_id, episode_token, line_id)
            if not play_url:
                # 兜底：回站内页（至少不崩）
                return {"parse": 0, "url": self.site, "header": {"User-Agent": self.ua}}
            return {"parse": 0, "url": play_url, "header": {"User-Agent": self.ua, "Referer": self.site + "/"}}
        except Exception as e:
            return {"parse": 0, "url": self.site, "header": {"User-Agent": self.ua}, "msg": str(e)}

    def localProxy(self, param):
        return None
