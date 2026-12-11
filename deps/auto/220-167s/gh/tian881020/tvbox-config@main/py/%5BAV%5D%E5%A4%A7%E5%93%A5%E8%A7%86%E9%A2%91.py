# 大哥视频 FongMi 爬虫 v1.0.0（Rio，2026-12-03）
import base64
import gzip
import json
import re
import urllib.parse
import zlib

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

TIMEOUT_MS = 8000
RECT = 1.25
BRAND = "影视"
TG = "TG群: @channel"
DIRECTOR = "影视"
PLAY_FROM = "默认线路"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
DEFAULT_HOST = "https://dage.one"
NAV_URLS = [
    "https://x99dh.net",
    "https://x99dh.lat"
]
CACHE_KEY = "dage_live_host"
ORDERED_KEYS = [
    "z_gaoqing",
    "z_jisu",
    "z_san",
    "z_si"
]


def format_remarks(brand="影视", meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (brand, clean_meta)
    return brand


def clean_ep_name(name):
    return re.sub(r"[\$#]", "", str(name or "").strip())


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.targetSiteName = "大哥视频"
        self.baseHost = DEFAULT_HOST
        self.host_ready = False
        self.options = {}
        self.zone_matrix = {
            "z_gaoqing": {
                "name": "高清一区",
                "default_sub": "56",
                "subs": [
                    {
                        "n": "亚洲有码",
                        "v": "56"
                    },
                    {
                        "n": "亚洲无码",
                        "v": "57"
                    },
                    {
                        "n": "亚洲主播",
                        "v": "58"
                    },
                    {
                        "n": "韩国高清",
                        "v": "59"
                    },
                    {
                        "n": "大陆高清",
                        "v": "60"
                    },
                    {
                        "n": "欧美高清",
                        "v": "61"
                    },
                    {
                        "n": "H动漫",
                        "v": "62"
                    },
                    {
                        "n": "三级伦理",
                        "v": "63"
                    }
                ]
            },
            "z_jisu": {
                "name": "极速二区",
                "default_sub": "102",
                "subs": [
                    {
                        "n": "中文字幕",
                        "v": "102"
                    },
                    {
                        "n": "日韩无码",
                        "v": "101"
                    },
                    {
                        "n": "国产自制",
                        "v": "103"
                    },
                    {
                        "n": "约炮偷拍",
                        "v": "104"
                    },
                    {
                        "n": "传媒剧情",
                        "v": "105"
                    },
                    {
                        "n": "强制乱伦",
                        "v": "106"
                    },
                    {
                        "n": "SM调教",
                        "v": "107"
                    },
                    {
                        "n": "剧情动漫",
                        "v": "108"
                    }
                ]
            },
            "z_san": {
                "name": "视频三区",
                "default_sub": "83",
                "subs": [
                    {
                        "n": "国产制片",
                        "v": "83"
                    },
                    {
                        "n": "日本无码",
                        "v": "84"
                    },
                    {
                        "n": "中文字幕",
                        "v": "85"
                    },
                    {
                        "n": "AV剧情",
                        "v": "86"
                    },
                    {
                        "n": "长腿丝袜",
                        "v": "87"
                    },
                    {
                        "n": "邻家人妻",
                        "v": "88"
                    },
                    {
                        "n": "网红主播",
                        "v": "89"
                    },
                    {
                        "n": "国模私拍",
                        "v": "90"
                    }
                ]
            },
            "z_si": {
                "name": "视频四区",
                "default_sub": "92",
                "subs": [
                    {
                        "n": "抖阴视频",
                        "v": "92"
                    },
                    {
                        "n": "网红头条",
                        "v": "93"
                    },
                    {
                        "n": "AV解说",
                        "v": "94"
                    },
                    {
                        "n": "制服诱惑",
                        "v": "95"
                    },
                    {
                        "n": "明星换脸",
                        "v": "96"
                    },
                    {
                        "n": "SM调教",
                        "v": "97"
                    },
                    {
                        "n": "女同性恋",
                        "v": "98"
                    },
                    {
                        "n": "VR视角",
                        "v": "99"
                    }
                ]
            }
        }

    def init(self, extend=""):
        if isinstance(extend, dict):
            self.options = extend
        elif extend:
            try:
                self.options = json.loads(extend)
            except Exception:
                self.options = {}
        return None

    def isVideoFormat(self, url):
        low = (url or "").lower()
        return any(k in low for k in (".m3u8", ".mp4", ".flv", ".mkv", ".avi", ".ts", ".mpd", "index.png"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self.options = {}

    def _cache_get(self, key):
        try:
            return self.local.get(key)
        except Exception:
            return None

    def _cache_set(self, key, value):
        try:
            self.local.set(key, value)
        except Exception:
            pass

    def _cache_del(self, key):
        try:
            self.local.delete(key)
        except Exception:
            pass

    def _decompress(self, raw, enc=""):
        if not raw:
            return b""
        if raw.startswith(b"\x1f\x8b") or enc == "gzip":
            try:
                return gzip.decompress(raw)
            except Exception:
                pass
        elif enc == "deflate":
            try:
                return zlib.decompress(raw)
            except Exception:
                try:
                    return zlib.decompress(raw, -zlib.MAX_WBITS)
                except Exception:
                    pass
        return raw

    def _raw_get(self, url, headers):
        try:
            resp = self.net.req(
                url,
                {
                    "headers": headers,
                    "timeout": TIMEOUT_MS,
                    "buffer": 3
                }
            )
        except Exception:
            return -1, b"", ""
        if resp.get("error"):
            return -1, b"", ""
        code = resp.get("code", 0)
        raw = resp.get("content", b"")
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        headers_out = resp.get("headers") or {}
        enc = ""
        if isinstance(headers_out, dict):
            enc = headers_out.get("Content-Encoding", "") or ""
            if not enc:
                enc = headers_out.get("content-encoding", "") or ""
            if isinstance(enc, list):
                enc = enc[0] if enc else ""
        return code, raw, enc

    def _decode_text(self, raw, enc=""):
        decomp = self._decompress(raw, enc)
        try:
            return decomp.decode("utf-8"), decomp
        except Exception:
            return decomp.decode("latin1", errors="ignore"), decomp

    def _refresh_site_url_from_nav(self):
        headers = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate",
            "Cache-Control": "max-age=0",
            "Connection": "close",
            "Sec-Ch-Ua": '"Chromium";v="128", "Not;A=Brand";v="24", "Google Chrome";v="128"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1"
        }
        for nav in NAV_URLS:
            code, raw, enc = self._raw_get(nav, headers)
            if not raw:
                continue
            html_text, _ = self._decode_text(raw, enc)
            if not html_text:
                continue
            b64_blocks = re.findall(r'["\']([A-Za-z0-9+/=]{100,})["\']', html_text)
            for b in b64_blocks:
                try:
                    dec = base64.b64decode(b).decode("utf-8", errors="ignore")
                    unq = urllib.parse.unquote(dec)
                    if "[" in unq and "{" in unq and (self.targetSiteName in unq or "dage" in unq.lower()):
                        site_list = json.loads(unq)
                        if isinstance(site_list, list):
                            for item in site_list:
                                item_name = str(item.get("name", "")).strip()
                                item_url = str(item.get("url", "")).strip().lower()
                                if item_name == self.targetSiteName or "dage" in item_url:
                                    direct_target_url = item.get("url", "").strip()
                                    if direct_target_url:
                                        parsed = urllib.parse.urlparse(direct_target_url)
                                        base_host = "%s://%s" % (parsed.scheme, parsed.netloc)
                                        self.baseHost = base_host
                                        self._cache_set(CACHE_KEY, base_host)
                                        return True
                except Exception:
                    continue
        cached_host = self._cache_get(CACHE_KEY)
        if cached_host and str(cached_host).startswith("http"):
            self.baseHost = str(cached_host).strip().rstrip("/")
            return True
        self.baseHost = DEFAULT_HOST
        return False

    def _ensure_host(self):
        if isinstance(self.options, dict):
            override = self.options.get("host") or self.options.get("siteUrl") or self.options.get("web_url") or self.options.get("request_url") or ""
            if override:
                self.baseHost = str(override).strip().rstrip("/")
                self.host_ready = True
                return
        if not self.host_ready:
            cached_host = self._cache_get(CACHE_KEY)
            if cached_host and str(cached_host).startswith("http"):
                self.baseHost = str(cached_host).strip().rstrip("/")
            else:
                self._refresh_site_url_from_nav()
            self.host_ready = True

    def _fetch(self, target_url, referer="", check_host=True):
        if not target_url:
            return {
                "code": 0,
                "text": "",
                "bytes": b"",
                "err": "",
                "final_url": ""
            }
        self._ensure_host()
        if target_url.startswith("//"):
            target_url = "https:" + target_url
        elif target_url.startswith("/"):
            target_url = self.baseHost + target_url
        headers = {
            "User-Agent": UA,
            "Referer": referer if referer else (self.baseHost + "/list/102.html"),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive"
        }
        last_err = ""
        for attempt in range(2):
            code, raw, enc = self._raw_get(target_url, headers)
            if code == -1:
                last_err = "network error"
                if check_host and attempt == 0:
                    self._cache_del(CACHE_KEY)
                    if self._refresh_site_url_from_nav():
                        target_url = re.sub(r'https?://[^/]+', self.baseHost, target_url)
                        continue
                if attempt == 0:
                    continue
                return {
                    "code": -1,
                    "text": "",
                    "bytes": b"",
                    "err": last_err,
                    "final_url": target_url
                }
            text, decomp = self._decode_text(raw, enc)
            if 200 <= code < 300:
                return {
                    "code": code,
                    "text": text,
                    "bytes": decomp,
                    "err": "",
                    "final_url": target_url
                }
            last_err = "HTTP %s" % code
            if code in (404, 451, 502, 503) and check_host and attempt == 0:
                self._cache_del(CACHE_KEY)
                if self._refresh_site_url_from_nav():
                    target_url = re.sub(r'https?://[^/]+', self.baseHost, target_url)
                    continue
            if code in (451, 403, 429) and attempt == 0:
                continue
            return {
                "code": code,
                "text": text,
                "bytes": b"",
                "err": last_err,
                "final_url": target_url
            }
        return {
            "code": -1,
            "text": "",
            "bytes": b"",
            "err": last_err,
            "final_url": target_url
        }

    def _decrypt_payload(self, enc_str):
        if not enc_str or not isinstance(enc_str, str):
            return {}
        try:
            s = enc_str.replace("/", "0").replace("@", "/").replace(".", "+")[::-1]
            mod = len(s) % 4
            if mod != 0:
                s += "=" * (4 - mod)
            raw = base64.b64decode(s).decode("utf-8", errors="ignore")
            return json.loads(raw)
        except Exception:
            return {}

    def _clean_stream_url(self, raw_url):
        if not raw_url:
            return ""
        match_inner = re.search(r'url-(https?://[^\s\'"<>]+)', raw_url)
        if match_inner:
            return match_inner.group(1).strip()
        pos = raw_url.rfind("http://")
        if pos == -1:
            pos = raw_url.rfind("https://")
        if pos > 0:
            return raw_url[pos:].strip()
        return raw_url.strip()

    def _cards(self, items):
        vod_list = []
        for it in items:
            v_id = str(it.get("vod_id") or "")
            title = it.get("title", "")
            pic = it.get("img", "")
            duration = it.get("duration", "")
            if v_id and title:
                vod_list.append(
                    {
                        "vod_id": v_id,
                        "vod_name": title,
                        "vod_pic": pic,
                        "vod_actor": TG,
                        "vod_remarks": format_remarks(BRAND, duration),
                        "style": {
                            "type": "rect",
                            "ratio": RECT
                        }
                    }
                )
        return vod_list

    def _list_data(self, target_path):
        res = self._fetch(target_path)
        if res.get("code") != 200:
            return {}, []
        try:
            outer = json.loads(res.get("text", "{}"))
            data = self._decrypt_payload(outer.get("data", ""))
            items = data.get("items", [])
            if not isinstance(items, list):
                items = []
            return data, items
        except Exception:
            return {}, []

    def homeContent(self, filter):
        classes = []
        for k in ORDERED_KEYS:
            classes.append(
                {
                    "type_name": self.zone_matrix[k]["name"],
                    "type_id": k
                }
            )
        result = {
            "class": classes
        }
        if filter:
            filters = {}
            for k in ORDERED_KEYS:
                filters[k] = [
                    {
                        "key": "sub_id",
                        "name": "分类",
                        "init": self.zone_matrix[k]["default_sub"],
                        "value": self.zone_matrix[k]["subs"]
                    }
                ]
            result["filters"] = filters
        return result

    def homeVideoContent(self):
        data, items = self._list_data("/api/lists/56/1/24.json")
        return {
            "list": self._cards(items)
        }

    def categoryContent(self, tid, pg, filter, extend):
        zone_slug = str(tid).strip("/")
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        limit = 24
        sub_id = ""
        if isinstance(extend, dict):
            sub_id = extend.get("sub_id", "")
        if not sub_id:
            zone_info = self.zone_matrix.get(zone_slug)
            sub_id = zone_info["default_sub"] if zone_info else zone_slug
        target_path = "/api/lists/%s/%s/%s.json" % (sub_id, page, limit)
        data, items = self._list_data(target_path)
        vod_list = self._cards(items)
        total_count = 0
        try:
            total_count = int(data.get("page", {}).get("count", 0))
        except Exception:
            total_count = 0
        if not vod_list:
            return {
                "page": page,
                "pagecount": 1,
                "limit": limit,
                "total": 0,
                "list": []
            }
        if total_count > 0:
            page_count = (total_count // limit) + (1 if total_count % limit != 0 else 0)
            if page_count <= 0:
                page_count = 1
            total = total_count
        else:
            page_count = page + 1 if len(vod_list) >= limit else page
            total = 0
        return {
            "page": page,
            "pagecount": page_count,
            "limit": limit,
            "total": total,
            "list": vod_list
        }

    def _play_url_from_data(self, data):
        players = data.get("player", [])
        if isinstance(players, list) and players:
            first = players[0]
            if isinstance(first, dict):
                play_url = self._clean_stream_url(first.get("play", ""))
                if play_url:
                    return play_url
        raw_play = data.get("url") or data.get("play_url") or data.get("m3u8") or ""
        return self._clean_stream_url(raw_play)

    def _detail(self, video_id):
        clean_id = str(video_id).strip()
        if not clean_id:
            return {
                "list": [],
                "msg": "找不到该影片"
            }
        res = self._fetch("/api/play/%s.json" % clean_id)
        if res.get("code") != 200:
            return {
                "list": [],
                "msg": "找不到该影片"
            }
        try:
            outer = json.loads(res.get("text", "{}"))
            data = self._decrypt_payload(outer.get("data", ""))
        except Exception:
            data = {}
        if not data:
            return {
                "list": [],
                "msg": "找不到该影片"
            }
        title = data.get("title") or data.get("name") or "视频详情"
        pic = data.get("img") or data.get("pic") or ""
        desc = data.get("content") or data.get("desc") or ""
        cname = data.get("cname") or ""
        actors = data.get("actors") or []
        related = data.get("items") or []
        if not isinstance(related, list):
            related = []
        play_url = self._play_url_from_data(data)
        if not play_url:
            return {
                "list": [],
                "msg": "未找到播放地址"
            }
        episodes = [
            "正片$%s" % play_url
        ]
        related_titles = []
        for rel in related:
            if not isinstance(rel, dict):
                continue
            rel_id = str(rel.get("id") or "")
            rel_title = str(rel.get("title") or "")
            if not rel_id or not rel_title:
                continue
            related_titles.append(rel_title)
            label = clean_ep_name(rel_title) or ("推荐" + rel_id)
            episodes.append("%s$%s@@@%s" % (label, rel_id, clean_ep_name(rel_title)))
        clean_title = clean_ep_name(title) or "视频详情"
        brand_lines = [
            "影视官方交流群：@channel",
            "当前主站：" + self.baseHost,
            "━" * 28,
            "━" * 7
        ]
        desc_text = str(desc).strip()
        if desc_text and desc_text != "暂无简介":
            body = desc_text.replace("导演", "")
        else:
            body_lines = [
                "标题：" + clean_title,
                "分类：" + str(cname),
                "片源：" + PLAY_FROM,
                "编号：" + clean_id,
                "相关推荐：" + "、".join(related_titles[:6])
            ]
            body = "\n".join(body_lines)
        full_desc = "\n".join(brand_lines) + "\n" + body
        escaped_desc = full_desc.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        actor_text = TG
        if isinstance(actors, list) and actors:
            names = []
            for name in actors[:3]:
                name = str(name).strip()
                if name:
                    names.append(name)
            if names:
                actor_text = "、".join(names) + " " + TG
        vod = {
            "vod_id": clean_id,
            "vod_name": clean_title,
            "vod_pic": pic,
            "vod_bg": pic,
            "vod_background": pic,
            "vod_banner": pic,
            "vod_actor": actor_text,
            "vod_director": DIRECTOR,
            "vod_remarks": format_remarks(BRAND, cname),
            "vod_content": escaped_desc,
            "vod_play_from": PLAY_FROM,
            "vod_play_url": "#".join(episodes)
        }
        return {
            "list": [
                vod
            ]
        }

    def detailContent(self, ids):
        if not ids:
            return {
                "list": []
            }
        try:
            responses = [
                self._detail(video_id)
                for video_id in ids
            ]
        except Exception as e:
            return {
                "list": [],
                "msg": str(e)
            }
        for response in responses:
            if not response.get("list"):
                return {
                    "list": [],
                    "msg": response.get("msg") or "找不到该影片"
                }
        merged = []
        for response in responses:
            for item in response["list"]:
                merged.append(item)
        return {
            "list": merged
        }

    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        raw = str(id or "").strip()
        if not raw:
            return {
                "parse": 0,
                "msg": "缺少播放标识"
            }
        if "@@@" in raw:
            rel_id = raw.split("@@@", 1)[0].strip()
            if not rel_id:
                return {
                    "parse": 0,
                    "msg": "缺少播放标识"
                }
            res = self._fetch("/api/play/%s.json" % rel_id)
            if res.get("code") != 200:
                return {
                    "parse": 0,
                    "msg": "未找到播放地址"
                }
            try:
                outer = json.loads(res.get("text", "{}"))
                data = self._decrypt_payload(outer.get("data", ""))
            except Exception:
                data = {}
            raw = self._play_url_from_data(data)
            if not raw:
                return {
                    "parse": 0,
                    "msg": "未找到播放地址"
                }
        stream_url = self._clean_stream_url(raw)
        if not stream_url.startswith("http"):
            return {
                "parse": 0,
                "msg": "未找到播放地址"
            }
        result = {
            "parse": 0,
            "playUrl": "",
            "url": stream_url,
            "header": {
                "User-Agent": UA,
                "Referer": "https://vostrely.com/"
            }
        }
        if ".m3u8" not in stream_url.lower():
            result["format"] = "hls"
        return result

    def searchContent(self, key, quick, pg="1"):
        try:
            page_int = int(pg)
        except Exception:
            page_int = 1
        if page_int < 1:
            page_int = 1
        key_text = str(key or "").strip()
        if not key_text:
            return {
                "page": page_int,
                "pagecount": 1,
                "limit": 20,
                "total": 0,
                "list": []
            }
        data, items = self._list_data("/api/lists/102/1/50.json")
        matched = []
        for it in items:
            title = it.get("title", "")
            if key_text.lower() in title.lower():
                matched.append(it)
        v_list = self._cards(matched)
        if not v_list:
            return {
                "page": page_int,
                "pagecount": 1,
                "limit": 20,
                "total": 0,
                "list": []
            }
        return {
            "page": page_int,
            "pagecount": 1,
            "limit": len(v_list),
            "total": len(v_list),
            "list": v_list
        }

    def action(self, action):
        return {
            "msg": "大哥视频自愈蜘蛛运行正常"
        }

    def liveContent(self, url=""):
        return ""

    def proxy(self, params):
        return [
            404,
            "text/plain; charset=utf-8",
            "Proxy not configured",
            {}
        ]

