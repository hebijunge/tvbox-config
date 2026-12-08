# 链接导入 — 把视频链接粘贴进来，在 Yingxia 里直接播
#
# 用法：打开这个源，在搜索框粘贴链接后搜索
#   * 视频直链：https://.../xxx.m3u8、.mp4（也支持 .mkv/.mov/.mpd/.flv/.avi/.webm，
#     以及不带后缀的 /hls/、/stream/ 地址）
#   * SubPlayer 链接：subplayer://x-callback-url/play?url=<编码后的视频地址>
#     会自动取出里面的视频地址，在 Yingxia 里播，不用跳去 SubPlayer
#
# 只播你粘贴的链接，不猜地址；播不了就是源头或格式的问题。
from base.spider import Spider
from urllib.parse import urlparse, parse_qs, unquote


class Spider(Spider):
    def getName(self):
        return "链接导入"

    def init(self, extend=""):
        pass

    def homeContent(self, filter):
        return {"class": [{"type_id": "import", "type_name": "导入链接"}]}

    def homeVideoContent(self):
        return {"list": [self._help_item()]}

    def categoryContent(self, tid, pg, filter, extend):
        return {"list": [self._help_item()], "page": 1, "pagecount": 1, "limit": 20, "total": 1}

    def detailContent(self, ids):
        vid = ids[0] if ids else ""
        if vid == "help":
            item = self._help_item()
            item["vod_play_from"] = ""
            item["vod_play_url"] = ""
            return {"list": [item]}
        url = self._extract(vid)
        return {"list": [{
            "vod_id": vid,
            "vod_name": self._show_name(url),
            "vod_pic": "",
            "vod_year": "",
            "vod_area": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_remarks": urlparse(url).netloc,
            "vod_content": url,
            "vod_play_from": "直链",
            "vod_play_url": "直链播放$" + url,
        }]}

    def searchContentPage(self, wd, page):
        url = self._extract((wd or "").strip())
        if not url.startswith(("http://", "https://")):
            return {"list": [], "page": 1, "pagecount": 0, "limit": 20, "total": 0}
        item = {
            "vod_id": url,
            "vod_name": self._show_name(url),
            "vod_pic": "",
            "vod_year": "",
            "vod_area": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_remarks": urlparse(url).netloc,
            "vod_content": url,
        }
        return {"list": [item], "page": 1, "pagecount": 1, "limit": 20, "total": 1}

    def searchContent(self, key, quick):
        return self.searchContentPage(key, 1)

    def playerContent(self, flag, id, vipFlags):
        url = self._extract(id)
        return {"parse": 0, "playUrl": "", "url": url, "header": ""}

    # ---------- helpers ----------

    def _extract(self, s):
        # SubPlayer 链接取里面的视频地址；直链原样返回
        s = (s or "").strip()
        if s.startswith("subplayer://"):
            q = parse_qs(urlparse(s).query)
            inner = (q.get("url") or [""])[0]
            for _ in range(2):
                t = unquote(inner)
                if t == inner:
                    break
                inner = t
            return inner.strip()
        return s

    def _show_name(self, url):
        # 播单里只显示链接尾巴，太长就截掉前面
        if len(url) <= 50:
            return url
        return "..." + url[-47:]

    def _help_item(self):
        return {
            "vod_id": "help",
            "vod_name": "使用方法：搜索框粘贴链接",
            "vod_pic": "",
            "vod_year": "",
            "vod_area": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_remarks": "m3u8 / mp4 / subplayer://",
            "vod_content": "在搜索框粘贴视频直链（m3u8、mp4、mkv、mov、mpd 等）或 SubPlayer 链接（subplayer://x-callback-url/play?url=...），搜索后点开就能在 Yingxia 里直接播。",
        }
