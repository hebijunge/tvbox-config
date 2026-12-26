# -*- coding: utf-8 -*-
# [短剧]红牛短剧 - 红牛资源公开CMS API (hongniuzy2.com) 短剧分类
# 栏目: 言情总裁/现代都市/古装仙侠/穿越年代/重生民国/反转爽剧/脑洞悬疑/AI漫剧
# 播放: hn.bfvvs.com m3u8 直链 parse=0; 多数全集完结合并一条, 部分按集段分集
# 规范: 首页快照秒开+后台刷新 / 移动UA / 5s单请求 12s总时限 / 失败显示原因且不缓存
import json
import re
import sys
import threading
import time
from urllib.parse import quote

sys.path.append("../../")
try:
    from base.spider import Spider as _Base
except Exception:
    class _Base(object):
        pass

try:
    import requests
except Exception:
    requests = None

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
API = "https://www.hongniuzy2.com/api.php/provide/vod/"
CATS = [
    ("46", "言情总裁"), ("44", "现代都市"), ("43", "古装仙侠"),
    ("45", "穿越年代"), ("47", "重生民国"), ("48", "反转爽剧"),
    ("49", "脑洞悬疑"), ("51", "AI漫剧"),
]
CAT_IDS = set(c[0] for c in CATS)
SNAPSHOT = [{"vod_id": "202811", "vod_name": "表面草包千金，背地里顶级黑客", "vod_pic": "https://hongniuzyimage.com/cover/0ccf465def15b542609530f51f044e3d.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202765", "vod_name": "云途有你", "vod_pic": "https://hongniuzyimage.com/cover/dcd9056f39afcfd2f028984e3f20b6e6.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202746", "vod_name": "八零锦妻：纨绔老公别太心动", "vod_pic": "https://hongniuzyimage.com/cover/9270ed65887df039e9270acf3e6d083a.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202686", "vod_name": "沉海余音", "vod_pic": "https://hongniuzyimage.com/cover/624faa5b11b769238490746cbc110de0.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202685", "vod_name": "古法小仙女专治不服", "vod_pic": "https://hongniuzyimage.com/cover/9f4ff82b413d2f13174701212b89cbe2.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202684", "vod_name": "大小姐嫁到，通通闪开", "vod_pic": "https://hongniuzyimage.com/cover/6b4daa147f24a5b2889976d775fd4164.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202680", "vod_name": "顾先生的天降小萌妻", "vod_pic": "https://hongniuzyimage.com/cover/abd2857a16d0a15057cdd087d8d36d8f.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202607", "vod_name": "爱在第二十五小时", "vod_pic": "https://hongniuzyimage.com/cover/ba03dc20a78e0282e686a1a39265cdd2.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202846", "vod_name": "我来急诊科报道，只带一张床", "vod_pic": "https://hongniuzyimage.com/cover/15f48799d2fc7a70db6d74d6eb0627f0.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202868", "vod_name": "慢热", "vod_pic": "https://hongniuzyimage.com/cover/3fa2860c877c8413e19e27d1d719b3c2.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202867", "vod_name": "南风知我意", "vod_pic": "https://hongniuzyimage.com/cover/97ae692139e6d0332082ff509bf9dafc.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202866", "vod_name": "他从未走远", "vod_pic": "https://hongniuzyimage.com/cover/379177ed7ab7acea59a8b5d8dcf0e710.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202863", "vod_name": "神瞳守迹：护好千年文脉", "vod_pic": "https://hongniuzyimage.com/cover/b8f0bd9a040067228b060429f761cd2f.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202859", "vod_name": "我的东北老公有点甜", "vod_pic": "https://hongniuzyimage.com/cover/0506d436df8fe81b1dea8cf4bff8890e.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202856", "vod_name": "斩孽缘，我带弟弟赴青云", "vod_pic": "https://hongniuzyimage.com/cover/f2574b6942b4ca3495db4f55a4f8d71e.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202849", "vod_name": "别再对我客气了老公", "vod_pic": "https://hongniuzyimage.com/cover/5441c27675c29f3432a4e2ec2a8e3fa0.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202869", "vod_name": "别惹，王妃她有乌鸦嘴", "vod_pic": "https://hongniuzyimage.com/cover/722be23cdddf56d7e587caa31f98c9cb.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202864", "vod_name": "无敌大师姐整顿宗门", "vod_pic": "https://hongniuzyimage.com/cover/926012d9ee846afa14cbbbb94eb3acc1.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202861", "vod_name": "千岁无双，权谋天下", "vod_pic": "https://hongniuzyimage.com/cover/07fdc849b9161daed2bb66c9f2e32776.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202855", "vod_name": "我竟成为女帝替身", "vod_pic": "https://hongniuzyimage.com/cover/ca52546a5ec42f71e1c8ca8a2834198a.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202850", "vod_name": "古代荒年带瘦弱老婆过上好日子", "vod_pic": "https://hongniuzyimage.com/cover/e0fbcf051a52ed984fb50edca1df9dfd.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202747", "vod_name": "臣妻", "vod_pic": "https://hongniuzyimage.com/cover/a10bf158bd72fc032e9461982f9d2a38.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202689", "vod_name": "大婚前状元悔婚，我改嫁摄政王扶摇直上", "vod_pic": "https://hongniuzyimage.com/cover/ef5fe64188da70e969a04c9a1e39849a.jpg", "vod_remarks": "全集完结"}, {"vod_id": "202677", "vod_name": "穿成满级皇帝，我反手整顿朝堂", "vod_pic": "https://hongniuzyimage.com/cover/7eacf15a564b9073d7ffe5b4a2f7d98e.jpg", "vod_remarks": "全集完结"}]


class Spider(_Base):
    def __init__(self):
        self._cache = {}
        self._home = None
        self._refreshing = False

    def getName(self):
        return "红牛短剧"

    def init(self, extend=""):
        self._bg_refresh()

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return

    # ---------- 网络: 5s单请求 / 12s总时限 / 成功才缓存 ----------
    def _get_json(self, url, deadline):
        now = time.time()
        hit = self._cache.get(url)
        if hit and now - hit[0] < 300:
            return hit[1]
        remain = deadline - now
        if remain <= 0.3:
            raise RuntimeError("请求超时(总时限12s)")
        timeout = max(1.0, min(5.0, remain))
        headers = {"User-Agent": UA, "Accept": "application/json",
                   "Accept-Language": "zh-CN,zh;q=0.9",
                   "Referer": "https://www.hongniuzy2.com/"}
        if requests is not None:
            r = requests.get(url, headers=headers, timeout=timeout)
            if r.status_code != 200:
                raise RuntimeError("HTTP %s" % r.status_code)
            data = r.json()
        else:
            import gzip
            from urllib import request as _rq
            h = dict(headers)
            h["Accept-Encoding"] = "gzip"
            req = _rq.Request(url, headers=h)
            with _rq.urlopen(req, timeout=timeout) as resp:
                raw = resp.read(4000000)
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
            data = json.loads(raw.decode("utf-8", "ignore"))
        if not isinstance(data, dict) or "list" not in data:
            raise RuntimeError("接口返回异常")
        self._cache[url] = (time.time(), data)
        return data

    @staticmethod
    def _fail(reason):
        return {"vod_id": "fail", "vod_name": "加载失败:%s" % reason,
                "vod_pic": "", "vod_remarks": "点分类或下拉重试"}

    @staticmethod
    def _vod(v):
        return {"vod_id": str(v.get("vod_id") or ""),
                "vod_name": str(v.get("vod_name") or ""),
                "vod_pic": str(v.get("vod_pic") or ""),
                "vod_remarks": str(v.get("vod_remarks") or v.get("type_name") or "")}

    def _bg_refresh(self):
        if self._refreshing:
            return
        self._refreshing = True

        def work():
            try:
                deadline = time.time() + 12
                items = []
                for tid in ("46", "44", "43"):
                    d = self._get_json("%s?ac=detail&t=%s&pg=1" % (API, tid), deadline)
                    items += [self._vod(v) for v in (d.get("list") or [])[:8]]
                if items:
                    self._home = items
            except Exception:
                pass
            finally:
                self._refreshing = False

        try:
            threading.Thread(target=work, daemon=True).start()
        except Exception:
            self._refreshing = False

    # ---------- 五接口 ----------
    def homeContent(self, filter=False):
        self._bg_refresh()
        return {"class": [{"type_id": t, "type_name": n} for t, n in CATS],
                "list": list(self._home or SNAPSHOT)}

    def homeVideoContent(self):
        self._bg_refresh()
        return {"list": list(self._home or SNAPSHOT)}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        pg = int(pg or 1)
        if str(tid) not in CAT_IDS:
            tid = "46"
        try:
            d = self._get_json("%s?ac=detail&t=%s&pg=%d" % (API, tid, pg),
                               time.time() + 12)
            lst = [self._vod(v) for v in (d.get("list") or [])]
            if not lst:
                lst = [self._fail("该分类暂无内容")]
            return {"list": lst, "page": pg,
                    "pagecount": int(d.get("pagecount") or pg),
                    "limit": int(d.get("limit") or 20),
                    "total": int(d.get("total") or len(lst))}
        except Exception as e:
            return {"list": [self._fail(str(e)[:60])], "page": pg,
                    "pagecount": pg, "limit": 20, "total": 1}

    def detailContent(self, ids):
        vid = str((ids or [""])[0])
        if not vid or vid == "fail":
            return {"list": [dict(self._fail("无效条目"), vod_play_from="",
                                  vod_play_url="")]}
        try:
            d = self._get_json("%s?ac=detail&ids=%s" % (API, quote(vid)),
                               time.time() + 12)
            rows = d.get("list") or []
            if not rows:
                raise RuntimeError("详情为空")
            v = rows[0]
            froms = str(v.get("vod_play_from") or "").split("$$$")
            urls = str(v.get("vod_play_url") or "").split("$$$")
            lines, names = [], []
            order = sorted(range(len(urls)), key=lambda i: 0 if (i < len(froms) and 'm3u8' in froms[i]) else 1)
            for i in order:
                u = urls[i]
                eps = []
                for ep in u.split("#"):
                    if "$" not in ep:
                        continue
                    name, link = ep.split("$", 1)
                    link = link.strip()
                    if "hn.bfvvs.com/play/" in link and ".m3u8" not in link:
                        link = link.rstrip("/") + "/index.m3u8"
                    if link.startswith("http"):
                        eps.append("%s$%s" % (name.strip() or "全集", link))
                if eps and "#".join(eps) not in lines:
                    lines.append("#".join(eps))
                    src = froms[i] if i < len(froms) else ""
                    names.append("红牛直链" if "m3u8" in src else "红牛线路%d" % (len(names) + 1))
            if not lines:
                raise RuntimeError("无播放地址")
            content = re.sub(r"<[^>]+>", "", str(v.get("vod_content") or ""))
            vod = self._vod(v)
            vod.update({
                "vod_actor": str(v.get("vod_actor") or ""),
                "vod_director": str(v.get("vod_director") or ""),
                "vod_year": str(v.get("vod_year") or ""),
                "vod_area": str(v.get("vod_area") or ""),
                "vod_lang": str(v.get("vod_lang") or ""),
                "type_name": str(v.get("type_name") or ""),
                "vod_content": content.strip(),
                "vod_play_from": "$$$".join(names),
                "vod_play_url": "$$$".join(lines),
            })
            return {"list": [vod]}
        except Exception as e:
            return {"list": [dict(self._fail(str(e)[:60]), vod_play_from="",
                                  vod_play_url="")]}

    def searchContent(self, key, quick=False, pg=1):
        pg = int(pg or 1)
        key = str(key or "").strip()
        if not key:
            return {"list": [], "page": pg, "pagecount": pg, "limit": 20, "total": 0}
        try:
            deadline = time.time() + 12
            d = self._get_json("%s?ac=detail&wd=%s&pg=%d" % (API, quote(key), pg),
                               deadline)
            rows = [v for v in (d.get("list") or [])
                    if str(v.get("type_id")) in CAT_IDS]
            if pg == 1 and len(rows) < 5 and int(d.get("pagecount") or 1) > 1:
                try:
                    d2 = self._get_json(
                        "%s?ac=detail&wd=%s&pg=2" % (API, quote(key)), deadline)
                    rows += [v for v in (d2.get("list") or [])
                             if str(v.get("type_id")) in CAT_IDS]
                except Exception:
                    pass
            lst = [self._vod(v) for v in rows]
            if not lst:
                lst = [self._fail("未找到短剧:%s" % key[:20])]
            return {"list": lst, "page": pg,
                    "pagecount": int(d.get("pagecount") or pg),
                    "limit": 20, "total": int(d.get("total") or len(lst))}
        except Exception as e:
            return {"list": [self._fail(str(e)[:60])], "page": pg,
                    "pagecount": pg, "limit": 20, "total": 1}

    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or "")
        if "hn.bfvvs.com/play/" in url and ".m3u8" not in url:
            url = url.rstrip("/") + "/index.m3u8"
        return {"parse": 0, "playUrl": "", "url": url,
                "header": {"User-Agent": UA,
                           "Referer": "https://www.hongniuzy2.com/"}}
