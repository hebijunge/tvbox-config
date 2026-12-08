# -*- coding: utf-8 -*-
# 浪妹视频 https://10394.gktss.cn/ (2026-10-10)
# Vue 单页应用，数据走 AES-256-CBC 加密 API：
#   API: https://api.gktss.cn/lm-api/?a={action}
#   key = [202,211,221,188,...] XOR 0x5A (32字节)，IV=密文前16字节，PKCS7
#   types=分类树(10大类109分类) list=列表 detail=详情 search=搜索
# 播放：detail.sources[].episodes[].url 是相对路径，has_token=1 时
#   GET {site}/get/play.php?id={id}&sid={sid}&nid={nid} 拿带 token 的 m3u8
# m3u8 为标准 AES-128 HLS 加密，播放器自动处理

import base64
import json
import time
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


class Spider(BaseSpider):
    # _LM_KM XOR _LM_MASK(0x5A) = AES-256 key
    _KM = [202, 211, 221, 188, 52, 127, 180, 22, 13, 100, 241, 190, 183, 127, 26, 100,
           80, 225, 133, 206, 147, 145, 255, 149, 243, 36, 96, 155, 231, 163, 179, 26]
    _MASK = 0x5A

    def init(self, extend=""):
        self.site_url = "https://10394.gktss.cn"
        self.api_base = "https://api.gktss.cn/lm-api/"
        self.headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        self._key = None
        try:
            if extend:
                ex = json.loads(extend) if isinstance(extend, str) else extend
                if isinstance(ex, dict):
                    if ex.get("host"):
                        self.site_url = ex["host"].rstrip("/")
                    if ex.get("api"):
                        self.api_base = ex["api"].rstrip("/") + "/"
        except Exception:
            pass

    def getName(self):
        return "浪妹视频"

    def isVideoFormat(self, url):
        u = (url or "").lower()
        return u.endswith(".m3u8") or ".m3u8?" in u or u.endswith(".mp4")

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    # ============ AES-256-CBC 解密 ============
    def _aes_key(self):
        if self._key is None:
            self._key = bytes(b ^ self._MASK for b in self._KM)
        return self._key

    def _decrypt(self, b64):
        allb = base64.b64decode(b64.strip())
        iv, cipher = allb[:16], allb[16:]
        key = self._aes_key()
        # 1. Jython/Java (App 环境)
        try:
            from javax.crypto import Cipher
            from javax.crypto.spec import SecretKeySpec, IvParameterSpec
            c = Cipher.getInstance("AES/CBC/PKCS5Padding")
            c.init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), IvParameterSpec(iv))
            pt = bytes(bytearray(c.doFinal(cipher)))
            return json.loads(pt.decode("utf-8"))
        except Exception:
            pass
        # 2. pycryptodome (CPython)
        try:
            from Crypto.Cipher import AES
            pt = AES.new(key, AES.MODE_CBC, iv).decrypt(cipher)
            pad = pt[-1]
            if pad < 1 or pad > 16:
                raise ValueError("bad pad")
            return json.loads(pt[:-pad].decode("utf-8"))
        except Exception as e:
            raise RuntimeError("AES解密无可用后端: %s" % e)

    # ============ 网络 ============
    def _api(self, action, params=None):
        qs = "a=" + urllib.parse.quote(action)
        if params:
            for k, v in params.items():
                qs += "&%s=%s" % (urllib.parse.quote(str(k)), urllib.parse.quote(str(v)))
        url = self.api_base + "?" + qs
        last_err = ""
        for _ in range(2):
            try:
                req = urllib.request.Request(url, headers=self.headers)
                raw = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "ignore")
                return self._decrypt(raw)
            except Exception as e:
                last_err = str(e)
                time.sleep(0.5)
        return {"code": -1, "error": last_err}

    def _play_url(self, vid, sid=0, nid=1):
        url = "%s/get/play.php?id=%s&sid=%s&nid=%s" % (self.site_url, vid, sid, nid)
        try:
            req = urllib.request.Request(url, headers=self.headers)
            d = json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8"))
            return d.get("url") or ""
        except Exception:
            return ""

    # ============ TVBox 接口 ============
    def homeContent(self, filter):
        return {"class": [
                        {"type_id": "1", "type_name": "首推"},
                        {"type_id": "1092", "type_name": "吃瓜图文"},
                        {"type_id": "7", "type_name": "精选国产"},
                        {"type_id": "8", "type_name": "萝莉"},
                        {"type_id": "9", "type_name": "黑料"},
                        {"type_id": "3", "type_name": "日本"},
                        {"type_id": "2", "type_name": "华语原创"},
                        {"type_id": "4", "type_name": "欧美"},
                        {"type_id": "5", "type_name": "韩国"},
                        {"type_id": "6", "type_name": "网黄精选"},
        ], "filters": {}}

    _types_cache = None

    def _types(self):
        if Spider._types_cache is None:
            d = self._api("types")
            cats = []
            for t in d.get("types", []):
                cats.append({"type_id": str(t["type_id"]), "type_name": t["type_name"]})
                for c in t.get("children", []):
                    cats.append({"type_id": str(c["type_id"]), "type_name": c["type_name"]})
            Spider._types_cache = cats
        return Spider._types_cache

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        d = self._api("list", {"type_id": tid, "page": pg, "limit": 24})
        vods = d.get("vods", [])
        total = d.get("total", 0)
        result = []
        for v in vods:
            result.append({
                "vod_id": str(v["id"]),
                "vod_name": v.get("name", ""),
                "vod_pic": v.get("pic", ""),
                "vod_remarks": v.get("remarks", "") or v.get("duration", ""),
            })
        pgcount = (total + 23) // 24 if total else (pg + 1 if len(vods) >= 24 else pg)
        return {"list": result, "page": pg, "pagecount": pgcount, "limit": 24, "total": total}

    def detailContent(self, ids):
        vid = ids[0]
        d = self._api("detail", {"id": vid})
        vod = d.get("vod", {})
        if not vod:
            return {"list": []}
        play_urls = []
        for si, src in enumerate(vod.get("sources", [])):
            eps = []
            for ni, ep in enumerate(src.get("episodes", [])):
                eps.append("%s$%s@%s@%s" % (ep.get("name", "正片"), vid, si, ni))
            if eps:
                play_urls.append("#".join(eps))
        return {"list": [{
            "vod_id": str(vod.get("id", vid)),
            "vod_name": vod.get("name", ""),
            "vod_pic": vod.get("pic", ""),
            "vod_year": vod.get("year", ""),
            "vod_area": vod.get("area", ""),
            "vod_remarks": vod.get("remarks", ""),
            "vod_content": vod.get("content", ""),
            "vod_play_from": "###".join([s.get("from", "正片") for s in vod.get("sources", [])]),
            "vod_play_url": "###".join(play_urls),
        }]}

    def playerContent(self, flag, id, vipFlags):
        # id 格式: vid@sid@nid
        try:
            parts = str(id).split("@")
            vid, sid, nid = parts[0], int(parts[1]) if len(parts) > 1 else 0, int(parts[2]) if len(parts) > 2 else 1
            url = self._play_url(vid, sid, nid)
            if url:
                return {"parse": 0, "playUrl": "", "url": url,
                        "header": {"User-Agent": self.headers["User-Agent"],
                                   "Referer": self.site_url + "/"}}
        except Exception:
            pass
        return {"parse": 0, "playUrl": "", "url": id}

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg or 1)
        d = self._api("search", {"wd": key, "page": pg, "limit": 24})
        vods = d.get("vods", [])
        total = d.get("total", 0)
        result = []
        for v in vods:
            result.append({
                "vod_id": str(v["id"]),
                "vod_name": v.get("name", ""),
                "vod_pic": v.get("pic", ""),
                "vod_remarks": v.get("remarks", ""),
            })
        pgcount = (total + 23) // 24 if total else (pg + 1 if len(vods) >= 24 else pg)
        return {"list": result, "page": pg, "pagecount": pgcount, "limit": 24, "total": total}

    def localProxy(self, params):
        return [200, "text/plain; charset=utf-8", b""]


if __name__ == "__main__":
    sp = Spider()
    sp.init()
    # 1. 解密
    d = sp._api("types")
    assert d.get("code") == 0, "types 解密失败"
    cats = sp._types()
    print("分类总数: %d (PASS)" % len(cats))
    # 2. 列表
    c = sp.categoryContent(cats[0]["type_id"], 1, None, None)
    assert len(c["list"]) > 0, "列表空"
    print("列表: %s %d条 total=%s (PASS)" % (cats[0]["type_name"], len(c["list"]), c["total"]))
    # 3. 详情
    det = sp.detailContent([c["list"][0]["vod_id"]])
    assert det["list"] and det["list"][0]["vod_play_url"], "详情无播放地址"
    print("详情: %s (PASS)" % det["list"][0]["vod_name"][:30])
    # 4. 播放
    ep = det["list"][0]["vod_play_url"].split("#")[0].split("$")[1]
    p = sp.playerContent("正片", ep, "")
    assert p["url"].startswith("http") and ".m3u8" in p["url"], "播放地址无效: %s" % p["url"][:60]
    print("播放: %s (PASS)" % p["url"][:80])
    # 5. 搜索
    s = sp.searchContent("探花", False, "1")
    assert len(s["list"]) > 0, "搜索空"
    print("搜索: %d条 (PASS)" % len(s["list"]))
    print("ALL PASS")
