# [影视]迅雷吧 自写源: 首页快照, 移动UA, 5s列表/12s详情超时, 失败显示原因
import re, html
from urllib.parse import quote, urljoin
try:
    import requests
except Exception:
    requests = None
UA = "Mozilla/5.0 (Linux; Android 13; Redmi) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"
HOST = "https://xunlei8.me"
class Spider:
    def __init__(self): self._home = None
    def getName(self): return "[影视]迅雷吧"
    def init(self, extend=""): pass
    def getDependence(self): return []
    def isVideoFormat(self, url): return bool(re.search(r'\.(m3u8|mp4)(\?|$)', url or ""))
    def manualVideoCheck(self): return False
    def destroy(self): pass
    def action(self, action=""): return ""
    def localProxy(self, param=None): return [404, "text/plain", b"", {}]
    def _get(self, url, timeout=5):
        if requests is None: raise RuntimeError("缺少requests")
        r = requests.get(url, headers={"User-Agent": UA, "Referer": HOST + "/"}, timeout=timeout)
        if r.status_code != 200: raise RuntimeError(f"HTTP {r.status_code}")
        r.encoding = "utf-8"; return r.text
    def _cards(self, t):
        out, seen = [], set()
        for m in re.finditer(r'href="(/movie/\d+\.html)"\s+title="([^"]+)"(.*?)</a>', t, re.S):
            href, title, body = m.group(1), html.unescape(m.group(2)).strip(), m.group(3)
            if href in seen: continue
            seen.add(href)
            img = re.search(r'<img[^>]+src="([^"]+)"', body)
            remark = re.search(r'<span[^>]*>(\d{4}-\d{2}-\d{2})</span>', body)
            out.append({"vod_id": href, "vod_name": title.split()[0] if title else href,
                        "vod_pic": img.group(1) if img else "", "vod_remarks": remark.group(1) if remark else ""})
        if not out:  # 搜索页卡片无title属性, 用img alt
            for m in re.finditer(r'href="(/movie/\d+\.html)"><img[^>]+alt="([^"]+)"[^>]+src="([^"]+)"', t):
                if m.group(1) in seen: continue
                seen.add(m.group(1))
                out.append({"vod_id": m.group(1), "vod_name": html.unescape(m.group(2)),
                            "vod_pic": m.group(3), "vod_remarks": ""})
        return out
    def _fail(self, e):
        return {"list": [{"vod_id": "err", "vod_name": f"加载失败:{e}", "vod_pic": "", "vod_remarks": "稍后重试"}],
                "page": 1, "pagecount": 1, "limit": 1, "total": 1}
    def homeContent(self, filter=None):
        # 首页快照: 只拉一次首页, 分类固定
        if self._home is None:
            try: self._home = self._cards(self._get(HOST + "/", 5))[:30]
            except Exception as e: self._home = self._fail(e)["list"]
        return {"class": [{"type_id": "movie", "type_name": "电影"}, {"type_id": "tv", "type_name": "电视剧"}],
                "filters": {}, "list": self._home}
    def homeVideoContent(self): return {"list": []}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1))
        try:
            if tid == "tv":
                url = HOST + "/tv.html" if pg == 1 else f"{HOST}/tv-{pg}.html"
            else:
                url = f"{HOST}/list-0-0-0-date-{pg}-30.html"
            lst = self._cards(self._get(url, 5))
            if not lst: raise RuntimeError("列表为空")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 9999}
        except Exception as e: return self._fail(e)
    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        try:
            t = self._get(urljoin(HOST, vid), 12)
            name = re.search(r'<h1[^>]*>(.*?)</h1>', t, re.S)
            name = re.sub(r'<[^>]+>', '', name.group(1)).strip() if name else vid
            img = re.search(r'https://[^"\']+\.(?:jpg|png|webp)', t)
            magnets = list(dict.fromkeys(re.findall(r'magnet:\?xt=urn:btih:[A-Za-z0-9]+', t)))
            if not magnets: raise RuntimeError("详情无磁力链接")
            eps = "#".join(f"磁力{i+1}${m}" for i, m in enumerate(magnets))
            return {"list": [{"vod_id": vid, "vod_name": name, "vod_pic": img.group(0) if img else "",
                    "vod_remarks": "磁力需壳支持", "vod_content": "", "vod_play_from": "磁力", "vod_play_url": eps}]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": f"加载失败:{e}", "vod_pic": "", "vod_remarks": "",
                    "vod_play_from": "磁力", "vod_play_url": "失败$err"}]}
    def searchContent(self, key, quick=False, pg="1"):
        try:
            lst = self._cards(self._get(f"{HOST}/s/{quote(str(key))}.html", 5))
            return {"list": lst, "page": 1, "pagecount": 1, "limit": len(lst), "total": len(lst)}
        except Exception as e: return self._fail(e)
    def playerContent(self, flag, ids, vipFlags=None):
        url = ids[0] if isinstance(ids, (list, tuple)) else str(ids)
        if url.startswith("magnet:"):
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url, "header": {"User-Agent": UA}}
        return {"parse": 0, "jx": 0, "playUrl": "", "url": "", "header": {}, "msg": f"无可播地址:{url}"}
