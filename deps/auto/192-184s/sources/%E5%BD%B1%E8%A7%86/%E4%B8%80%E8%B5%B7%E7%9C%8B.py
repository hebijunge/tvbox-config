# -*- coding: utf-8 -*-
# 一起影视 AppYQK TVBox/Drpy 源 (type 3)
# 站点: yqk.app APP 1.4.0 (versionCode 1110)
# 接口域名不固定: 先 config.json, 再由 basic/init 下发 apiConfigDomains(cf.json)
import hashlib, json, random, ssl, string, time, uuid
from collections import OrderedDict
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider:
        pass


class Spider(BaseSpider):
    APP = "d6d520ea90904f1ba680ed6c9c9f9007"
    KEY = "70af67d2b6cf47679b397ea4c1886877"

    # APP 动态域名入口
    CONF = [
        "https://cofyz1006.jnwaph.com/config.json",
        "https://cofyz1006.trdxeo.com/config.json",
        "https://bbp-1484462759.cos.ap-nanjing.myqcloud.com/config.json",
    ]
    CF = [
        "https://yz1018.iau3paojt.com/cf.json",
        "https://yz1018.qet6z7bfy.com/cf.json",
    ]
    # 兜底节点 (实测可用的官方线路)
    FALLBACK = [
        "https://yz260324.z2g1uoqy.com",
        "https://yz250907.4izruflf.com",
        "https://yz260324.c628uthq.com",
        "https://yz260324.nv153kfl.com",
        "https://yz260605.jpknq5ju.com",
        "https://cfvip.z5e8i2mx.com",
        "https://yzy0916.q8nsderug.com",
    ]

    # 首页分类 (channelId -> 分类名)
    CH = [("2", "电影"), ("3", "电视剧"), ("8", "动漫"),
          ("10", "综艺"), ("56", "高清韩剧"), ("65", "奈飞Netflix")]

    _pool = {"hosts": [], "host": ""}

    def init(self, extend=""):
        pass

    def getName(self):
        return "一起影视"

    # ── 传输层 ────────────────────────────────
    # 手机端 Python 常缺 CA 证书, 因此忽略证书校验; 再退回 urllib / 明文 http
    def _http(self, url, body=None, timeout=8):
        head = {"User-Agent": "Dart/3.1 (dart:io)", "Content-Type": "application/json"}
        try:
            import warnings, requests
            warnings.simplefilter("ignore")
            try:
                import urllib3
                urllib3.disable_warnings()
            except Exception:
                pass
            if body is None:
                return requests.get(url, headers=head, timeout=timeout, verify=False).text
            return requests.post(url, data=body, headers=head, timeout=timeout, verify=False).text
        except Exception:
            pass
        ctx = ssl._create_unverified_context()
        try:
            req = urllib.request.Request(url, data=body, headers=head,
                                         method="POST" if body is not None else "GET")
            return urllib.request.urlopen(req, timeout=timeout, context=ctx).read().decode("utf-8", "replace")
        except Exception:
            if not url.startswith("https://"):
                raise
            # 部分网络封锁 443, 走明文
            req = urllib.request.Request("http://" + url[8:], data=body, headers=head,
                                         method="POST" if body is not None else "GET")
            return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "replace")

    def _json_get(self, url, timeout=6):
        try:
            return json.loads(self._http(url, None, timeout))
        except Exception:
            return None

    def _post_json(self, url, body):
        return json.loads(self._http(url, body, 10))

    # ── 签名 POST ─────────────────────────────
    def _sign(self, extra):
        # 新版 APP 先加入接口参数, 再补齐公共参数, 签名按键名升序
        x = OrderedDict((k, v) for k, v in extra.items() if v is not None)
        for k, v in [
            ("appId", self.APP),
            ("requestId", "".join(random.choice(string.ascii_letters + string.digits) for _ in range(32))),
            ("udid", str(uuid.uuid4()) + "-" + format(int(time.time() * 1000), "016x")),
            ("bundlerId", "com.solvarinmedia.ts"),
            ("version", "1.4.0"),
            ("versionCode", 1110),
            ("patchNumber", 0),
            ("osInfo", "14"),
            ("deviceInfo", "sdk_gphone64_arm64"),
            ("source", "1001_default"),
            ("cus1tom", "cus3tom"),
            ("otherParam", "1"),
        ]:
            x[k] = v
        raw = "&".join("%s=%s" % (k, x[k]) for k in sorted(x)) + "&appKey=" + self.KEY
        x["sign"] = hashlib.md5(raw.encode()).hexdigest()
        return json.dumps(x, separators=(",", ":")).encode()

    # 汇总 config.json 与 cf.json 的域名, 追加兜底节点 (并发拉取, 避免逐个超时)
    def _hosts(self):
        if self._pool["hosts"]:
            return self._pool["hosts"]
        urls = self.CONF + self.CF
        got = {}
        try:
            from concurrent.futures import ThreadPoolExecutor
            ex = ThreadPoolExecutor(max_workers=len(urls))
            futs = [(u, ex.submit(self._json_get, u, 5)) for u in urls]
            for u, f in futs:
                try:
                    got[u] = f.result(timeout=7)
                except Exception:
                    pass
            ex.shutdown(wait=False)
        except Exception:
            for u in urls:
                got[u] = self._json_get(u, 5)
        out = []
        for u in urls:
            d = got.get(u)
            if isinstance(d, list):
                for x in d:
                    if isinstance(x, str) and x.startswith("http"):
                        h = x.rstrip("/")
                        if h not in out:
                            out.append(h)
        for h in self.FALLBACK:
            if h not in out:
                out.append(h)
        self._pool["hosts"] = out
        return out

    # 首次并发探测, 取最先成功的节点并缓存
    def _race(self, path, body):
        cand = (self._pool["hosts"] or self._hosts())[:9]
        try:
            from concurrent.futures import ThreadPoolExecutor, as_completed
            ex = ThreadPoolExecutor(max_workers=len(cand))
        except Exception:
            for h in cand:
                try:
                    d = self._post_json(h + path, body)
                    if isinstance(d, dict) and d.get("result") is not False:
                        self._pool["host"] = h
                        return d
                except Exception:
                    pass
            return {}
        try:
            fs = {ex.submit(self._post_json, h + path, body): h for h in cand}
            for f in as_completed(fs, timeout=16):
                try:
                    d = f.result()
                except Exception:
                    continue
                if isinstance(d, dict) and d.get("result") is not False:
                    self._pool["host"] = fs[f]
                    return d
        except Exception as e:
            print("yqk race failed: %r" % e)
        finally:
            ex.shutdown(wait=False)
        return {}

    def _req(self, path, extra):
        body = self._sign(extra)
        h = self._pool["host"]
        if h:
            try:
                d = self._post_json(h + path, body)
                if isinstance(d, dict):
                    return d
            except Exception as e:
                print("yqk host down: %s %r" % (h, e))
                self._pool["host"] = ""
        d = self._race(path, body)
        if not d:
            print("yqk all hosts failed: %s" % path)
        return d

    @staticmethod
    def _card(x):
        return {
            "vod_id": str(x.get("vodId", x.get("id", ""))),
            "vod_name": x.get("vodName", x.get("title", "")),
            "vod_pic": x.get("coverImg", x.get("appCoverUrl", "")),
            "vod_remarks": x.get("remark", x.get("updateRemark", "")) or "",
        }

    # ── 接口 ──────────────────────────────────
    def homeContent(self, filter):
        return {"class": [{"type_id": a, "type_name": b} for a, b in self.CH],
                "list": []}

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        x = self._req("/v2/api/channel/topicListView", {"channelId": int(tid)})
        out, seen = [], set()
        for t in ((x.get("data") or {}).get("topicList") or []):
            for v in (t.get("vodList") or []):
                c = self._card(v)
                if c["vod_id"] and c["vod_id"] not in seen:
                    seen.add(c["vod_id"])
                    out.append(c)
        return {"list": out, "page": 1, "pagecount": 1,
                "limit": len(out) or 1, "total": len(out)}

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, list) else ids).split(",")[0]
        d = (self._req("/v2/api/vodInfo/index", {"vodId": vid}).get("data") or {})
        fs, us = [], []
        for pl in (d.get("playerList") or []):
            eps = []
            for ep in (pl.get("epList") or []):
                eps.append("%s$%s|%s|%s" % (
                    ep.get("epName", "正片"), ep.get("epId"),
                    d.get("vodName", ""), len(eps)))
            if eps:
                fs.append(pl.get("playerName", "线路"))
                us.append("#".join(eps))
        if not fs:
            return {"list": []}
        return {"list": [{
            "vod_id": vid,
            "vod_name": d.get("vodName", vid),
            "vod_pic": d.get("coverImg", ""),
            "vod_year": str(d.get("year", "")),
            "vod_area": d.get("areaName", ""),
            "vod_actor": "",
            "vod_content": d.get("intro", ""),
            "vod_play_from": "$$$".join(fs),
            "vod_play_url": "$$$".join(us),
        }]}

    def playerContent(self, flag, id, vipFlags):
        # id 格式: epId|vodName|epIndex
        ep = str(id).split("|")[0]
        # 1) 先查可播清晰度 (APP: /vodInfo/epDetail 过滤 canPlay)
        x = self._req("/v2/api/vodInfo/epDetail", {"vodEpId": ep})
        res = ""
        for r in ((x.get("data") or []) if isinstance(x.get("data"), list) else []):
            if str(r.get("canPlay", "")).lower() == "true":
                res = str(r.get("vodResolution", ""))
                break
        # 2) 取播放地址
        p = {"epId": ep}
        if res:
            p["vodResolution"] = res
        y = self._req("/v2/api/vodInfo/playUrl", p)
        data = y.get("data") or {}
        u = data.get("playUrl", "") if isinstance(data, dict) else ""
        return {"parse": 0 if u.startswith("http") else 1,
                "playUrl": "", "url": u or id, "jx": 0,
                "header": {"Referer": "https://yqk.app/", "User-Agent": "Dart/3.1 (dart:io)"}}

    def searchContent(self, key, quick, pg):
        x = self._req("/v1/api/search/search", {"keyword": key, "nextCount": "15"})
        out = []
        for v in ((x.get("data") or {}).get("items") or []):
            if "短剧" not in (v.get("flags") or ""):
                out.append(self._card(v))
        return {"list": out, "page": 1, "pagecount": 1,
                "limit": len(out) or 1, "total": len(out)}

    def isVideoFormat(self, url):
        return any(s in str(url).lower() for s in (".m3u8", ".mp4"))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return ""
