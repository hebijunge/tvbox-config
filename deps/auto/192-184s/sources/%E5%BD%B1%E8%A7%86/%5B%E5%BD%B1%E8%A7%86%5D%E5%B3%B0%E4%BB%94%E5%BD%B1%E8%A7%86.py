# -*- coding: utf-8 -*-
# 峰仔短剧网 · TVBox 爬虫
# 目标站: https://m.zjfengzai.com

import re
import json
import base64
import html as html_module
import threading

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider:
        pass

import requests


# ============================================================
#  配置
# ============================================================
CONFIG = {
    "name": "峰仔短剧网",
    "host": "https://m.zjfengzai.com",
    "headers": {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    },
    "classes": [
        {"type_id": "dianying", "type_name": "电影"},
        {"type_id": "dianshi",  "type_name": "电视剧"},
        {"type_id": "duanju",   "type_name": "短剧"},
        {"type_id": "zongyi",   "type_name": "综艺"},
        {"type_id": "dongman",  "type_name": "动漫"},
    ],
    "filter_defaults": {"type": "0", "plot": "0", "area": "0",
                        "year": "0", "lang": "0", "sort": "0"},
}


# ============================================================
#  工具函数
# ============================================================
def clean_text(raw):
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", "", str(raw))
    text = html_module.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def fix_pic(url):
    if not url:
        return ""
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return CONFIG["host"] + url
    return url


def parse_list(html):
    """列表页解析"""
    videos = []
    pattern = re.compile(
        r'<a[^>]*class="stui-vodlist__thumb[^"]*"[^>]*'
        r'href="([^"]+)"[^>]*'
        r'title="([^"]*)"[^>]*'
        r'(?:data-original|src)="([^"]*)"[^>]*>(.*?)</a>',
        re.S | re.I
    )
    for m in pattern.finditer(html):
        href, title, pic, tail = m.group(1), m.group(2), m.group(3), m.group(4)

        remark_m = re.search(
            r'<span[^>]*class="pic-text(?:\s[^"]*)?"[^>]*>\s*<b>([^<]*)</b>',
            tail, re.S | re.I
        )
        remark = clean_text(remark_m.group(1)) if remark_m else ""

        type_m = re.search(
            r'<span[^>]*class="pic-text1(?:\s[^"]*)?"[^>]*>\s*<b>([^<]*)</b>',
            tail, re.S | re.I
        )
        vod_type = clean_text(type_m.group(1)) if type_m else ""

        id_m = re.search(r'/new/(\d+)\.html', href) or re.search(r'/(?:vod)?(\d+)', href)
        vod_id = id_m.group(1) if id_m else href

        videos.append({
            "vod_id": vod_id,
            "vod_name": clean_text(title),
            "vod_pic": fix_pic(pic),
            "vod_remarks": remark or vod_type,
        })
    return videos


def parse_pagecount(html, cur):
    for kw in ("末页", "下一页"):
        m = re.search(
            r'<a[^>]*href="[^"]*?/(\d+)\.html"[^>]*>\s*' + kw + r'\s*</a>',
            html, re.S
        )
        if m:
            try:
                return max(int(m.group(1)), cur)
            except ValueError:
                pass
    return cur


# ============================================================
#  播放地址提取
# ============================================================
def _normalize_url(u):
    if not u:
        return ""
    u = u.replace("\\/", "/").strip()
    if u.startswith("//"):
        u = "https:" + u
    return u


def _try_base64(u):
    try:
        if re.match(r'^[A-Za-z0-9+/=]+$', u) and len(u) > 16:
            dec = base64.b64decode(u + "=" * (-len(u) % 4)).decode("utf-8", "ignore")
            if dec.startswith("http"):
                return dec
    except Exception:
        pass
    return ""


def _parse_player_json(html):
    for m in re.finditer(r'\bplayer_\w+\s*=\s*(\{.*?\})\s*[;<]', html, re.S):
        raw = m.group(1)
        try:
            data = json.loads(raw)
        except Exception:
            try:
                data = json.loads(raw.replace("'", '"'))
            except Exception:
                continue

        u = _normalize_url(data.get("url") or "")
        if not u.startswith("http") and data.get("encrypt"):
            u = _try_base64(u) or u

        if u.startswith("http") and any(
            x in u.lower() for x in (".m3u8", ".mp4", ".flv", ".ts")
        ):
            return u
    return ""


def extract_play_url(html):
    u = _parse_player_json(html)
    if u:
        return u

    for m in re.finditer(r'<iframe[^>]*src=["\']([^"\']+)["\']', html, re.I):
        u = _normalize_url(m.group(1))
        if u.startswith("http") and any(
            x in u.lower() for x in (".m3u8", ".mp4", "player", "parse", "jx")
        ):
            return u

    for pat in (
        r'<video[^>]*src=["\']([^"\']+)["\']',
        r'<source[^>]*src=["\']([^"\']+)["\']',
    ):
        m = re.search(pat, html, re.S | re.I)
        if m:
            u = _normalize_url(m.group(1))
            if u.startswith("http"):
                return u

    for pat in (
        r'(https?://[^\s"\'<>\\]+?\.m3u8[^\s"\'<>\\]*)',
        r'(https?://[^\s"\'<>\\]+?\.mp4[^\s"\'<>\\]*)',
    ):
        m = re.search(pat, html, re.S | re.I)
        if m:
            return _normalize_url(m.group(1))

    for pat in (
        r'"url"\s*:\s*"([^"]+)"',
        r'playurl\s*[:=]\s*["\']([^"\']+)["\']',
        r'chapterurl\s*[:=]\s*["\']([^"\']+)["\']',
    ):
        m = re.search(pat, html, re.S | re.I)
        if m:
            u = _normalize_url(m.group(1))
            if u.startswith("http"):
                return u

    return None


# ============================================================
#  主类
# ============================================================
class Spider(BaseSpider):

    def __init__(self):
        super().__init__()
        self.host = CONFIG["host"]
        self.headers = dict(CONFIG["headers"])
        self.headers["Referer"] = self.host + "/"
        self._local = threading.local()

    def _session(self):
        if not hasattr(self._local, "s"):
            s = requests.Session()
            s.headers.update(self.headers)
            self._local.s = s
        return self._local.s

    def _get(self, url, **kw):
        try:
            return self._session().get(url, timeout=15, allow_redirects=True, **kw)
        except Exception:
            return None

    def _post(self, url, data=None, **kw):
        try:
            return self._session().post(url, data=data, timeout=15, **kw)
        except Exception:
            return None

    # ---------- TVBox 接口 ----------
    def init(self, extend=""):
        pass

    def getName(self):
        return CONFIG["name"]

    def isVideoFormat(self, url):
        return any(x in url.lower() for x in [".m3u8", ".mp4", ".flv", ".ts"])

    def manualVideoCheck(self):
        return False

    def homeContent(self, filter=False):
        filters = {}
        for c in CONFIG["classes"]:
            cid = c["type_id"]
            filters[cid] = [
                {"key": "type", "name": "类型", "value": self._type_filter(cid)},
                {"key": "area", "name": "地区", "value": self._area_filter()},
                {"key": "year", "name": "年份", "value": self._year_filter()},
                {"key": "sort", "name": "排序", "value": self._sort_filter()},
            ]
        return {"class": CONFIG["classes"], "filters": filters}

    def _type_filter(self, cid):
        data = {
            "dianying": [
                ("全部", "0"), ("动作片", "1"), ("喜剧片", "2"), ("爱情片", "3"),
                ("科幻片", "4"), ("恐怖片", "5"), ("剧情片", "6"), ("战争片", "7"),
                ("纪录片", "8"), ("动画片", "9"), ("4K电影", "10"), ("邵氏电影", "11"),
            ],
            "dianshi": [
                ("全部", "0"), ("国产剧", "1"), ("欧美剧", "2"), ("韩剧", "3"),
                ("日剧", "4"), ("港剧", "5"), ("台剧", "6"), ("泰剧", "7"), ("海外剧", "8"),
            ],
            "duanju": [
                ("全部", "0"), ("有声动漫", "1"), ("女频恋爱", "2"), ("反转爽剧", "3"),
                ("古装仙侠", "4"), ("年代穿越", "5"), ("脑洞悬疑", "6"), ("现代都市", "7"),
                ("漫剧", "8"), ("其它", "9"),
            ],
            "zongyi": [
                ("全部", "0"), ("大陆综艺", "1"), ("日韩综艺", "2"), ("港台综艺", "3"),
                ("欧美综艺", "4"), ("演唱会", "5"),
            ],
            "dongman": [
                ("全部", "0"), ("国产动漫", "1"), ("日韩动漫", "2"), ("欧美动漫", "3"),
                ("港台动漫", "4"), ("海外动漫", "5"),
            ],
        }
        return [{"n": n, "v": v} for n, v in data.get(cid, [("全部", "0")])]

    def _area_filter(self):
        data = [("全部", "0"), ("大陆", "1"), ("美国", "3"), ("韩国", "5"),
                ("日本", "6"), ("香港", "9"), ("台湾", "11"), ("泰国", "15"),
                ("英国", "17"), ("其它", "8")]
        return [{"n": n, "v": v} for n, v in data]

    def _year_filter(self):
        result = [{"n": "全部", "v": "0"}]
        result += [{"n": str(y), "v": str(y)} for y in range(2026, 2008, -1)]
        result += [{"n": "其它", "v": "99"}]
        return result

    def _sort_filter(self):
        return [{"n": "时间", "v": "0"}, {"n": "人气", "v": "1"}, {"n": "评分", "v": "2"}]

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg or 1)
            ext = dict(CONFIG["filter_defaults"])
            if extend and isinstance(extend, dict):
                for k, v in extend.items():
                    if v and str(v) != "0":
                        ext[k] = str(v)

            # 9 段结构：host / tid / type / plot / area / year / lang / sort / pg.html
            url = "{}/{}/{}/{}/{}/{}/{}/{}/{}.html".format(
                self.host, tid,
                ext["type"], ext["plot"], ext["area"],
                ext["year"], ext["lang"], ext["sort"],
                pg,
            )

            r = self._get(url)
            if not r:
                return {"list": [], "page": pg, "pagecount": 1}

            videos = parse_list(r.text)
            pagecount = parse_pagecount(r.text, pg)
            return {
                "list": videos,
                "page": pg,
                "pagecount": pagecount,
                "limit": len(videos),
                "total": 999999,
            }
        except Exception as e:
            print(f"[category] {e}")
            return {"list": [], "page": int(pg or 1), "pagecount": 1}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        try:
            vod_id = ids[0] if isinstance(ids, list) else ids
            if not vod_id:
                return {"list": []}

            r = self._get(f"{self.host}/new/{vod_id}.html")
            if not r:
                return {"list": []}
            html = r.text

            title_m = re.search(r'<h1[^>]*class="[^"]*title[^"]*"[^>]*>([^<]+)</h1>', html) \
                      or re.search(r'<h1[^>]*>([^<]+)</h1>', html)
            title = clean_text(title_m.group(1)) if title_m else ""

            pic_m = re.search(
                r'<a[^>]*class="pic"[^>]*>\s*<img[^>]*(?:data-original|src)="([^"]+)"',
                html, re.S
            )
            pic = fix_pic(pic_m.group(1)) if pic_m else ""

            desc_m = re.search(
                r'<div[^>]*class="stui-vodlist__head"[^>]*>.*?<p>(.*?)</p>',
                html, re.S
            )
            desc = clean_text(desc_m.group(1)) if desc_m else ""
            if not desc:
                meta_m = re.search(
                    r'<meta[^>]*name="description"[^>]*content="([^"]*)"', html, re.I
                )
                if meta_m:
                    desc = meta_m.group(1).strip()

            play_from, play_url = [], []
            for pm in re.finditer(
                r'<div[^>]*id="playlist(\d+)"[^>]*>(.*?)</ul>', html, re.S
            ):
                src_idx = pm.group(1)
                links = re.findall(
                    r'<a[^>]*href="([^"]+)"[^>]*>([^<]+)</a>', pm.group(2)
                )
                eps = [f"{n.strip()}${h.strip()}" for h, n in links
                       if re.search(r'/(?:vod)?\d+/\d+/\d+\.html', h)]
                if eps:
                    play_from.append(f"线路{src_idx}")
                    play_url.append("#".join(eps))

            return {"list": [{
                "vod_id": str(vod_id),
                "vod_name": title,
                "vod_pic": pic,
                "vod_content": desc,
                "vod_play_from": "$$$".join(play_from) if play_from else "默认",
                "vod_play_url": "$$$".join(play_url) if play_url else "",
            }]}
        except Exception as e:
            print(f"[detail] {e}")
            return {"list": []}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        try:
            if not id:
                return {"parse": 0, "url": "", "header": {}}

            url = id if id.startswith("http") else self.host + id

            if self.isVideoFormat(url):
                return {"parse": 0, "url": url, "header": {"Referer": self.host + "/"}}

            r = self._get(url)
            if not r:
                return {"parse": 1, "url": url, "header": {"Referer": self.host + "/"}}

            real_url = extract_play_url(r.text)
            if real_url:
                if self.isVideoFormat(real_url):
                    return {"parse": 0, "url": real_url,
                            "header": {"Referer": self.host + "/"}}
                return {"parse": 1, "url": real_url,
                        "header": {"Referer": self.host + "/"}}

            return {"parse": 1, "url": url, "header": {"Referer": self.host + "/"}}
        except Exception as e:
            print(f"[play] {e}")
            return {"parse": 1, "url": id, "header": {}}

    # ---------- 搜索（★ 自动过验证码） ----------
    def searchContent(self, key, quick, pg="1"):
        try:
            key = (key or "").strip()
            if not key:
                return {"list": [], "page": 1, "pagecount": 1}

            submit_url = f"{self.host}/search"
            headers = {
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": self.host + "/",
            }

            # 1) 首次 POST
            r = self._post(
                submit_url,
                data={"keyword": key, "submit": ""},
                headers=headers,
            )
            if not r:
                return {"list": [], "page": 1, "pagecount": 1}

            # 2) 遇到验证码页 → 提取 → 二次提交（最多 3 轮）
            for _ in range(3):
                if "captcha-display" not in r.text and "请输入验证码" not in r.text:
                    break

                m = re.search(
                    r'class="captcha-display"[^>]*>\s*([^<\s]+)',
                    r.text, re.S | re.I
                )
                if not m:
                    break
                captcha = m.group(1).strip()
                print(f"[search] 自动识别验证码: {captcha}")

                r = self._post(
                    submit_url,
                    data={
                        "keyword": key,
                        "verify":  "1",
                        "captcha": captcha,
                        "submit":  "",
                    },
                    headers=headers,
                )
                if not r:
                    return {"list": [], "page": 1, "pagecount": 1}

            # 3) 解析
            videos = parse_list(r.text)
            print(f"[search] '{key}' → {len(videos)} 条")
            return {
                "list": videos,
                "page": int(pg or 1),
                "pagecount": 1,
            }
        except Exception as e:
            print(f"[search] {e}")
            return {"list": [], "page": 1, "pagecount": 1}

    # ---------- 首页推荐 ----------
    def homeVideoContent(self):
        r = self._get(f"{self.host}/dianying/0/0/0/0/0/0/1.html")
        return {"list": parse_list(r.text) if r else []}


# ============================================================
#  TVBox 入口
# ============================================================
def get_spider():
    return Spider()