# -*- coding: utf-8 -*-
# 蜘蛛直播 T4 源 (98r3esmh1.app 体育赛事主播直播)
# 链路: 主站 /config.json 发现真实 API 域名 -> livehouse/index, match/list, livehouse/detail
# 播放: playStreamAddress2 (m3u8) 优先, 退回 playStreamAddress3 / playStreamAddress (flv)

import json
import time

import requests

try:
    from base.spider import Spider
except ImportError:
    class Spider(object):  # 本地测试兜底
        pass


MAIN_HOST = "https://98r3esmh1.app"
API_FALLBACK = "https://ugcaamdqtywxlcnuucb01.k8v4dh4.app"

PAGE_SIZE = 20
CACHE_TTL = 60

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36")


class Spider(Spider):

    def init(self, extend=""):
        self.extend = extend or ""
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
            "Referer": MAIN_HOST + "/pc",
            "Origin": MAIN_HOST,
        })
        self._api_host = None
        self._api_host_ts = 0
        self._cache = {}
        return ""

    def getName(self):
        return "蜘蛛直播"

    # ---------- 基础请求 ----------

    def _api_endpoint(self):
        now = time.time()
        if self._api_host and now - self._api_host_ts < 3600:
            return self._api_host
        host = API_FALLBACK
        try:
            r = self.session.get(MAIN_HOST + "/config.json", timeout=10)
            cfg = r.json()
            ep = str(cfg.get("api-endpoint") or "").strip().rstrip("/")
            if ep.startswith("http") and not cfg.get("same-origin"):
                host = ep
        except Exception:
            pass
        self._api_host = host
        self._api_host_ts = now
        return host

    def _get_json(self, path, params=None):
        url = self._api_endpoint() + path
        r = self.session.get(url, params=params or {}, timeout=15)
        r.raise_for_status()
        data = r.json()
        if data.get("success") is False:
            return {}
        return data.get("data") or {}

    def _cached(self, key, path, params=None):
        hit = self._cache.get(key)
        now = time.time()
        if hit and now - hit[0] < CACHE_TTL:
            return hit[1]
        try:
            data = self._get_json(path, params)
        except Exception:
            return hit[1] if hit else {}
        self._cache[key] = (now, data)
        return data

    # ---------- 数据装配 ----------

    @staticmethod
    def _vod_from_anchor(item):
        house_id = str(item.get("houseId") or "")
        if not house_id:
            return None
        remark = "直播中" if int(item.get("liveStatus") or 0) == 2 else "未开播"
        nick = str(item.get("nickName") or "").strip()
        if nick:
            remark += " · " + nick
        return {
            "vod_id": "h" + house_id,
            "vod_name": str(item.get("houseName") or "").strip() or ("主播" + house_id),
            "vod_pic": str(item.get("houseImage") or item.get("userImage") or ""),
            "vod_remarks": remark,
            "vod_play_from": "蜘蛛直播",
            "vod_play_url": "直播$" + "h" + house_id,
        }

    @staticmethod
    def _match_teams(match):
        home = (match.get("homeTeam") or {}).get("teamName") or ""
        away = (match.get("awayTeam") or {}).get("teamName") or ""
        return home, away

    def _vod_from_match(self, match):
        match_id = str(match.get("matchId") or "")
        if not match_id:
            return None
        home, away = self._match_teams(match)
        comp = match.get("competition") or {}
        comp_inner = comp.get("competition") or comp
        comp_name = comp_inner.get("name") or comp_inner.get("competitionName") or ""
        anchors = match.get("anchorAppointmentVoList") or []
        if int(match.get("matchStatus") or 0) == 2:
            remark = "直播中"
        else:
            remark = "未开播 " + time.strftime("%m-%d %H:%M", time.localtime(int(match.get("matchTime") or 0)))
        if comp_name:
            remark = comp_name + " · " + remark
        pic = str(anchors[0].get("houseImage")) if anchors else ""
        name = (home + " VS " + away).strip()
        if not name:
            name = "赛事 " + match_id
        return {
            "vod_id": "m" + match_id,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": remark,
            "vod_play_from": "蜘蛛直播",
            "vod_play_url": "直播$" + "m" + match_id,
        }

    def _livehouse_index(self):
        return self._cached("index", "/api/c5/business/livehouse/index")

    def _match_list(self):
        return self._cached("match", "/api/c7/business/match/list")

    def _match_by_id(self, match_id):
        for m in self._match_list().get("records") or []:
            if str(m.get("matchId")) == match_id:
                return m
        return None

    @staticmethod
    def _paginate(items, pg):
        total = len(items)
        pagecount = (total + PAGE_SIZE - 1) // PAGE_SIZE or 1
        try:
            pg = int(pg)
        except (TypeError, ValueError):
            pg = 1
        pg = max(1, pg)
        start = (pg - 1) * PAGE_SIZE
        return {
            "page": pg,
            "pagecount": pagecount,
            "limit": PAGE_SIZE,
            "total": total,
            "list": items[start:start + PAGE_SIZE],
        }

    # ---------- 八方法 ----------

    def homeContent(self, filter):
        classes = [
            {"type_id": "hot", "type_name": "热门直播"},
            {"type_id": "anchor", "type_name": "全部主播"},
            {"type_id": "match", "type_name": "全部赛事"},
            {"type_id": "s1", "type_name": "足球"},
            {"type_id": "s2", "type_name": "篮球"},
            {"type_id": "s3", "type_name": "网球"},
            {"type_id": "s5", "type_name": "板球"},
            {"type_id": "s10", "type_name": "排球"},
        ]
        data = self._livehouse_index()
        vods = []
        for item in data.get("ongoingLivestreams") or []:
            vod = self._vod_from_anchor(item)
            if vod:
                vods.append(vod)
        return {"class": classes, "list": vods}

    def homeVideoContent(self):
        data = self._livehouse_index()
        vods = []
        seen = set()
        for key in ("ongoingLivestreams", "streamingAnchorRanking"):
            for item in data.get(key) or []:
                hid = str(item.get("houseId") or "")
                if hid and hid not in seen:
                    seen.add(hid)
                    vod = self._vod_from_anchor(item)
                    if vod:
                        vods.append(vod)
        return {"list": vods}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        tid = str(tid or "")
        if tid in ("hot", "anchor"):
            data = self._livehouse_index()
            key = "ongoingLivestreams" if tid == "hot" else "anchorLivestreams"
            vods = [v for v in (self._vod_from_anchor(i) for i in data.get(key) or []) if v]
            return self._paginate(vods, pg)
        if tid == "match" or (tid.startswith("s") and tid[1:].isdigit()):
            records = list(self._match_list().get("records") or [])
            if tid.startswith("s"):
                sport_id = int(tid[1:])
                records = [m for m in records if int(m.get("sportId") or 0) == sport_id]
            records.sort(key=lambda m: (0 if int(m.get("matchStatus") or 0) == 2 else 1,
                                        int(m.get("matchTime") or 0)))
            vods = [v for v in (self._vod_from_match(m) for m in records) if v]
            return self._paginate(vods, pg)
        return {"list": [], "page": 1, "pagecount": 1, "limit": PAGE_SIZE, "total": 0}

    def detailContent(self, ids):
        raw = str(ids[0]) if ids else ""
        if raw.startswith("h"):
            return self._detail_house(raw[1:])
        if raw.startswith("m"):
            return self._detail_match(raw[1:])
        return {"list": []}

    def _detail_house(self, house_id):
        try:
            data = self._get_json("/api/c3/business/livehouse/detail", {"houseId": house_id})
        except Exception:
            data = {}
        detail = data.get("anchorDetail") or {}
        if not detail:
            return {"list": []}
        vod = self._vod_from_anchor(detail)
        if not vod:
            return {"list": []}
        vod["vod_content"] = str(detail.get("anchorAnnouncement") or "")
        return {"list": [vod]}

    def _detail_match(self, match_id):
        match = self._match_by_id(match_id)
        if not match:
            return {"list": []}
        vod = self._vod_from_match(match)
        if not vod:
            return {"list": []}
        eps = []
        for a in match.get("anchorAppointmentVoList") or []:
            hid = str(a.get("houseId") or "")
            if not hid:
                continue
            label = str(a.get("nickName") or "").strip() or ("主播" + hid)
            eps.append(label + "$h" + hid)
        if eps:
            vod["vod_play_url"] = "#".join(eps)
        return {"list": [vod]}

    def searchContent(self, key, quick=None, pg=1):
        key = str(key or "").strip()
        if not key:
            return {"list": [], "page": 1, "pagecount": 1, "limit": PAGE_SIZE, "total": 0}
        vods = []
        seen = set()
        idx = self._livehouse_index()

        def add_anchor(item):
            hid = str(item.get("houseId") or "")
            if not hid or hid in seen:
                return
            name = str(item.get("houseName") or "")
            nick = str(item.get("nickName") or "")
            if key in name or key in nick:
                seen.add(hid)
                vod = self._vod_from_anchor(item)
                if vod:
                    vods.append(vod)

        for k in ("ongoingLivestreams", "anchorLivestreams", "streamingAnchorRanking"):
            for item in idx.get(k) or []:
                add_anchor(item)
        for m in self._match_list().get("records") or []:
            home, away = self._match_teams(m)
            comp = m.get("competition") or {}
            comp_inner = comp.get("competition") or comp
            comp_name = comp_inner.get("name") or comp_inner.get("competitionName") or ""
            if key in home or key in away or key in comp_name:
                vod = self._vod_from_match(m)
                if vod:
                    vods.append(vod)
        return {
            "list": vods[:PAGE_SIZE],
            "page": 1,
            "pagecount": 1,
            "limit": PAGE_SIZE,
            "total": len(vods),
        }

    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or "")
        house_id = ""
        if raw.startswith("h"):
            house_id = raw[1:]
        elif raw.startswith("m"):
            match = self._match_by_id(raw[1:])
            anchors = (match or {}).get("anchorAppointmentVoList") or []
            if anchors:
                house_id = str(anchors[0].get("houseId") or "")
        if not house_id:
            return {"parse": 0, "url": "", "msg": "该内容暂无可用的直播信号"}
        try:
            data = self._get_json("/api/c3/business/livehouse/detail", {"houseId": house_id})
        except Exception:
            data = {}
        detail = data.get("anchorDetail") or {}
        url = str(detail.get("playStreamAddress2") or "").strip()
        if not url:
            url = str(detail.get("playStreamAddress3") or "").strip()
        if not url:
            url = str(detail.get("playStreamAddress") or "").strip()
        if not url:
            return {"parse": 0, "url": "", "msg": "主播未开播或信号已结束"}
        return {
            "parse": 0,
            "playUrl": url,
            "url": url,
            "header": {"User-Agent": UA, "Referer": MAIN_HOST + "/pc"},
        }
