# -*- coding: utf-8 -*-
# TVBox Python Spider: XJJ (xjj.51sec.org)
# NetSec 开源小姐姐短视频播放器（GitHub 51sec/xjj2，MIT），纯前端播放器，
# 内容来自其内置的 12 个视频源。本源收录其中 10 个可用源：
# 8 个随机视频 API + 2 个站内静态播放列表（纯标准库，FongMi 可用）。
#
# 实测结论（2026-11-23，沙箱直连）：
# - 8 个 API 每次请求返回一个随机 mp4，无列表/搜索/标题/封面：
#   CunShao Web（XJJ 默认源）/ CunShao PC / YuJN / NRZJ Video /
#   NRZJ TikTok / NRZJ Video 2 / NRZJ TikTok 2 均为 302 跳转到 mp4 直链；
#   PF129 响应体即一行 mp4 URL 纯文本（144B）。8 个 API 抽查全部实拉
#   200 + ftyp 魔数正确；NRZJ 两条 Video 线 content-type 是
#   application/octet-stream，但内容是真 mp4。
# - 2 个静态列表：videos.txt 82 条（3 行 # 注释需跳过），videos.json
#   131KB、结构为 [[url,...]] 双层数组、内层 852 条，零重复，与 TXT
#   零重叠。注意静态列表死链率较高（TXT 约 30%、JSON 约 43%，2020 年
#   老视频陆续删链，站方数据问题）：抽查直链部分 404，点到死链单条
#   播不出，不影响其他条；8 个 API 分类不受影响。
# - 2 个源已死，不收录：WPON Girl（代理 502，上游超时）、Jiejie UK
#   （404，jiejie.uk 已改成英国年假计算器站）。
# - mp4 直链用普通 UA 即可拉取，无需 Referer。
#
# 源设计（快手沉浸速刷模式，2026-11-23 用户改需求）：
# - 10 个分类（8 API + TXT/JSON），每分类只返回 1 个条目“🔥沉浸连刷”，
#   vod_id 为 feed@@<源标识>，点开即一个多集连续播放列表，播放器内
#   上下滑切换视频。
# - API 类源详情不预取视频（每次请求只返回 1 个随机视频，预取 60 集要
#   60 次请求太慢）：40 集的集 URL 全编同一个 API 地址
#   （$feed_fetch@@<base64url(API地址)>），每集点开时 playerContent
#   才实时请求 API，各集返回的都是不同的随机视频，正好符合连刷。
# - 列表类源详情拉一次播放列表，用真实 mp4 直链建集
#   （$feed_fetch@@<base64url(mp4直链)>），上限 60 集（JSON 只取前 60 条）。
# - playerContent 解码后：若是已知 API 地址则实时解析（302 跟随取最终
#   mp4；PF129 取响应体文本），否则本身就是 mp4 直链，直接 parse=0。
# - 随机 API 无搜索：searchContent 诚实返回空，不编造结果。
import base64
import json
import time
import urllib.error
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            def init(self, extend=""):
                pass

_UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")
_API_EPISODES = 40   # API 类源每 feed 集数（30-60 之间）
_LIST_EPISODES = 60  # 列表类源每 feed 集数上限

# 8 个随机视频 API：(type_id, XJJ 原名, URL, 解析方式)
# redirect = 302 跳转到 mp4 直链；body = 响应体即 mp4 URL 纯文本
_APIS = [
    ("cunshao_web", "CunShao Web",
     "https://www.cunshao.com/666666/api/web.php", "redirect"),
    ("cunshao_pc", "CunShao PC",
     "https://www.cunshao.com/666666/api/pc.php", "redirect"),
    ("yujn", "YuJN",
     "http://api.yujn.cn/api/zzxjj.php", "redirect"),
    ("nrzj_video", "NRZJ Video",
     "http://v.nrzj.vip/video.php", "redirect"),
    ("nrzj_tiktok", "NRZJ TikTok",
     "http://v.nrzj.vip/tiktok/video.php", "redirect"),
    ("nrzj_video2", "NRZJ Video 2",
     "http://video.nrzj.vip/video.php", "redirect"),
    ("nrzj_tiktok2", "NRZJ TikTok 2",
     "http://video.nrzj.vip/tiktok/video.php", "redirect"),
    ("pf129", "PF129",
     "https://netsec.alwaysdata.net/proxy.php"
     "?src=https%3A%2F%2Fpf129.com%2Fxjj%2Fget%2Fget1.php", "body"),
]
_API_MAP = {k: (name, url, mode) for k, name, url, mode in _APIS}
_API_URL_MODE = {url: mode for _, _, url, mode in _APIS}

# 2 个静态播放列表：(type_id, XJJ 原名, URL, 格式)
_LISTS = {
    "txt": ("Local TXT", "https://xjj.51sec.org/videos.txt", "txt"),
    "json": ("Local JSON", "https://xjj.51sec.org/videos.json", "json"),
}

_DEFAULT_API = "cunshao_web"  # XJJ 默认源（DEFAULT_SOURCE_ID=4）


def _b64e(s):
    return base64.urlsafe_b64encode(s.encode("utf-8")).decode()


def _b64d(s):
    return base64.urlsafe_b64decode(s.encode()).decode("utf-8")


class Spider(BaseSpider):
    def init(self, extend=""):
        # init 零网络；播放列表按需拉取后缓存在内存里
        self._cache = {}

    # ---------- API 解析：实时请求，取一个随机视频的 mp4 直链 ----------
    def _resolve_url(self, url, mode):
        """解析一个随机视频 API 地址，返回 mp4 直链；失败返回空串。"""
        for _ in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": _UA})
                if mode == "body":
                    # PF129：响应体即一行 mp4 URL 纯文本
                    with urllib.request.urlopen(req, timeout=20) as r:
                        body = r.read().decode("utf-8", "ignore").strip()
                    return body if body.startswith("http") else ""
                # 302 模式：只取最终 URL，不读正文
                r = urllib.request.urlopen(req, timeout=20)
                try:
                    return r.geturl()
                finally:
                    r.close()
            except (urllib.error.URLError, TimeoutError, ConnectionError,
                    OSError, ValueError):
                time.sleep(0.5)
        return ""

    # ---------- 静态播放列表：拉取后缓存 ----------
    def _fetch_list(self, key):
        """拉取 TXT/JSON 播放列表，返回 mp4 URL 列表；失败返回空列表。"""
        if key in self._cache:
            return self._cache[key]
        entry = _LISTS.get(key)
        if not entry:
            return []
        _, url, fmt = entry
        try:
            req = urllib.request.Request(url, headers={"User-Agent": _UA})
            with urllib.request.urlopen(req, timeout=25) as r:
                raw = r.read().decode("utf-8", "ignore")
            if fmt == "txt":
                items = [l.strip() for l in raw.splitlines()
                         if l.strip() and not l.strip().startswith("#")]
            else:
                data = json.loads(raw)
                inner = data[0] if isinstance(data, list) and data else []
                items = [u for u in inner
                         if isinstance(u, str) and u.startswith("http")]
            self._cache[key] = items
            return items
        except Exception:
            return []

    # ---------- 沉浸连刷入口条目 ----------
    @staticmethod
    def _feed_entry(tid, name):
        return {
            "vod_id": "feed@@%s" % tid,
            "vod_name": "🔥沉浸连刷 · %s" % name,
            "vod_pic": "",
            "vod_remarks": "点开连刷",
        }

    @staticmethod
    def _episode(target):
        """连刷列表的一集：$feed_fetch@@<base64url(API地址或mp4直链)>。"""
        return "$feed_fetch@@%s" % _b64e(target)

    # ---------- T4 七方法 ----------
    def homeContent(self, filter):
        classes = [{"type_id": k, "type_name": name}
                   for k, name, _, _ in _APIS]
        classes += [{"type_id": k, "type_name": v[0]}
                    for k, v in _LISTS.items()]
        return {"class": classes, "filters": {}}

    def homeVideoContent(self):
        # 首页：默认源（CunShao Web）的沉浸连刷入口
        return {"list": [self._feed_entry(
            _DEFAULT_API, _API_MAP[_DEFAULT_API][0])]}

    def categoryContent(self, tid, pg, filter, extend):
        # 每分类只返回 1 个沉浸连刷入口条目
        if tid in _API_MAP:
            item = self._feed_entry(tid, _API_MAP[tid][0])
        elif tid in _LISTS:
            item = self._feed_entry(tid, _LISTS[tid][0])
        else:
            return {"list": [], "page": 1, "pagecount": 1,
                    "limit": 1, "total": 0}
        return {"list": [item], "page": 1, "pagecount": 1,
                "limit": 1, "total": 1}

    def detailContent(self, ids):
        vid = str(ids[0]) if ids else ""
        if not vid.startswith("feed@@"):
            return {"list": []}
        tid = vid[len("feed@@"):]
        if tid in _API_MAP:
            # API 类源：不预取，40 集全编同一个 API 地址，播放时实时解析，
            # 每集都是不同的随机视频
            name, url, _ = _API_MAP[tid]
            episodes = [self._episode(url) for _ in range(_API_EPISODES)]
            remarks = "%s · 每次播放都是新随机视频" % name
        elif tid in _LISTS:
            # 列表类源：拉一次播放列表，用真实 mp4 直链建集，上限 60 集
            name = _LISTS[tid][0]
            items = self._fetch_list(tid)[:_LIST_EPISODES]
            if not items:
                return {"list": []}
            episodes = [self._episode(u) for u in items]
            remarks = "%s · %d 集" % (name, len(episodes))
        else:
            return {"list": []}
        return {"list": [{
            "vod_id": vid,
            "vod_name": "🔥沉浸连刷 · %s" % name,
            "vod_pic": "",
            "vod_remarks": remarks,
            "vod_play_from": "XJJ",
            "vod_play_url": "#".join(episodes),
        }]}

    def searchContent(self, key, quick, pg="1"):
        # 随机视频 API 无搜索接口（每次请求只返回一个随机视频，无标题
        # 索引），静态列表也无标题可搜，故返回空，不编造结果。
        return {"list": []}

    def playerContent(self, flag, id, vipFlags):
        raw = (id or "").strip()
        if raw.startswith("feed_fetch@@"):
            # 连刷列表的一集：解出内嵌的 API 地址或 mp4 直链
            try:
                target = _b64d(raw[len("feed_fetch@@"):])
            except Exception:
                return {"parse": 0, "url": "", "header": ""}
            mode = _API_URL_MODE.get(target)
            if mode is not None:
                # API 地址：实时请求，取一个新随机视频
                url = self._resolve_url(target, mode)
                return {"parse": 0, "url": url, "header": ""}
            # 本身就是 mp4 直链
            return {"parse": 0, "url": target, "header": ""}
        return {"parse": 0, "url": raw, "header": ""}

    def localProxy(self, param):
        # 视频均为 mp4 直链，无需代理
        return [404, "text/plain", "", ""]
