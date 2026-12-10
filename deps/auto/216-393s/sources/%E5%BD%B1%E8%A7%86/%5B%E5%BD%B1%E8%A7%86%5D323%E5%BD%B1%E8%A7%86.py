# -*- coding: utf-8 -*-
"""
目标站: 323影视 / 多多影视
版本: V5.0
修改日期: 2026-11-01
修改内容: 修复播放链路，获取到地址后自动播放
"""

import re
import sys
import json
import time
import hashlib
import urllib.parse
import urllib.request

sys.path.append('..')
from base.spider import Spider as SpiderBase


class Spider(SpiderBase):
    name = "323影视"

    SITE_HOSTS = [
        "https://323433ssdfd.top",
        "https://www.duoduozhuiju.com",
        "https://duoduozhuiju.com",
        "https://www.dduotv01.top",
        "https://dduotv01.top",
    ]

    # 所有线路的中文别名
    RENAME_MAP = {
        "PO": "PO蓝光",
        "PO4K": "PO4K",
        "BBA": "BB蓝光",
        "co": "CO蓝光",
        "CO4K": "4K专线",
        "YYNB": "YY蓝光",
        "NBY": "NB蓝光",
        "qsvip": "青山蓝光",
        "站外": "站外线路",
        "zw": "站外线路",
        "wj": "站外线路",
        "wjjs": "站外极速",
        "wjjx": "站外极速",
        "外部": "站外线路",
        "外链": "站外线路",
        "out": "站外线路",
        "link": "站外线路",
    }

    # 站外线路代码前缀（用于模糊匹配）
    ZW_CODES = ("站外", "zw", "wj", "外部", "外链", "out", "link")

    # 线路优先级（越靠前越优先展示，含站外）
    LINE_PRIORITY = [
        "PO", "PO4K", "BBA",
        "站外", "zw", "wj", "wjjs", "wjjx",
        "co", "CO4K", "YYNB", "NBY", "qsvip",
    ]

    BLOCK_CODES = set()  # 不屏蔽任何线路

    def init(self, extend=""):
        try:
            super().init(extend)
        except Exception:
            pass
        self.extend = extend
        self.timeout = 20
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                          '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'X-Client': '8f3d2a1c7b6e5d4c9a0b1f2e3d4c5b6a',
            'web-sign': 'ddtvf65f3a83d6d9ad6f',
        }
        self._finger = "WF-2c064bc5b3400788f31b848849bc3a60f835423ba2dfe69d7ea93974c216e4f2"
        self._app_id = "com.web.player"
        self._app_sk = "WEB-50a8e9c84a1dc05669a692ded99a2dac46527229e607a7be15db88dbc59059d1"
        self._app_v = "1"
        self._nonce = "00000000000000000000000000000000"

        self._host_index = 0
        self.site_url = self.SITE_HOSTS[0]
        self.api_base = self.site_url + "/api.php/web"
        self.headers['Referer'] = self.site_url + '/'

        self.categories = [
            {"type_id": "1", "type_name": "电影"},
            {"type_id": "2", "type_name": "剧集"},
            {"type_id": "3", "type_name": "动漫"},
            {"type_id": "4", "type_name": "综艺"},
        ]

    def getName(self):
        return self.name

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|avi|mkv|wmv|ts)(\?|$)', url or "", re.I))

    def manualVideoCheck(self):
        return True

    def _is_blocked(self, from_code, show_name=""):
        if not self.BLOCK_CODES:
            return False
        return (from_code or "").strip().upper() in self.BLOCK_CODES

    # ---------- Protobuf ----------
    @staticmethod
    def _encode_varint(value):
        result = bytearray()
        value = int(value)
        while value > 0x7f:
            result.append((value & 0x7f) | 0x80)
            value >>= 7
        result.append(value & 0x7f)
        return bytes(result)

    @classmethod
    def _encode_string_field(cls, field_num, value):
        encoded = value.encode('utf-8') if isinstance(value, str) else value
        tag = (field_num << 3) | 2
        return cls._encode_varint(tag) + cls._encode_varint(len(encoded)) + encoded

    @classmethod
    def _encode_varint_field(cls, field_num, value):
        tag = (field_num << 3) | 0
        return cls._encode_varint(tag) + cls._encode_varint(value)

    @staticmethod
    def _parse_protobuf(data):
        offset = 0
        fields = {}
        total = len(data)
        while offset < total:
            tag = 0
            shift = 0
            while offset < total and data[offset] & 0x80:
                tag |= (data[offset] & 0x7f) << shift
                shift += 7
                offset += 1
            if offset >= total:
                break
            tag |= data[offset] << shift
            offset += 1

            field_num = tag >> 3
            wire_type = tag & 0x07

            if wire_type == 0:
                value = 0
                shift = 0
                while offset < total and data[offset] & 0x80:
                    value |= (data[offset] & 0x7f) << shift
                    shift += 7
                    offset += 1
                if offset < total:
                    value |= data[offset] << shift
                    offset += 1
                fields[field_num] = value
            elif wire_type == 2:
                field_len = 0
                shift = 0
                while offset < total and data[offset] & 0x80:
                    field_len |= (data[offset] & 0x7f) << shift
                    shift += 7
                    offset += 1
                if offset < total:
                    field_len |= data[offset] << shift
                    offset += 1
                raw = data[offset:offset + field_len]
                offset += field_len
                try:
                    fields[field_num] = raw.decode('utf-8')
                except Exception:
                    fields[field_num] = raw
            elif wire_type == 1:
                offset += 8
            elif wire_type == 5:
                offset += 4
            else:
                break
        return fields

    # ---------- 签名 ----------
    def _generate_signature(self, timestamp_ms):
        sign_str = "finger={}&id={}&nonce={}&sk={}&time={}&v={}".format(
            self._finger, self._app_id, self._nonce, self._app_sk, timestamp_ms, self._app_v
        )
        return hashlib.sha256(sign_str.encode('utf-8')).hexdigest().upper()

    def _build_decode_request(self, play_url, from_str):
        timestamp_ms = int(time.time() * 1000)
        signature = self._generate_signature(timestamp_ms)
        proto = b""
        proto += self._encode_string_field(1, play_url)
        proto += self._encode_string_field(2, from_str)
        proto += self._encode_varint_field(3, timestamp_ms)
        proto += self._encode_string_field(4, self._nonce)
        proto += self._encode_string_field(5, signature)
        proto += self._encode_string_field(6, self._app_id)
        proto += self._encode_varint_field(7, int(self._app_v))
        return proto

    # ---------- HTTP ----------
    def _host_candidates(self):
        idx = self._host_index % len(self.SITE_HOSTS)
        return self.SITE_HOSTS[idx:] + self.SITE_HOSTS[:idx]

    def _switch_host(self, host):
        try:
            self._host_index = self.SITE_HOSTS.index(host)
            self.site_url = host
            self.api_base = host + "/api.php/web"
            self.headers['Referer'] = host + '/'
        except ValueError:
            pass

    def _api_get(self, path, params=None):
        for host in self._host_candidates():
            url = host + "/api.php/web" + path
            if params:
                url += "?" + urllib.parse.urlencode(params)
            try:
                req = urllib.request.Request(url, headers=self.headers)
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    text = resp.read().decode('utf-8', errors='replace')
                    if not text:
                        continue
                    data = json.loads(text)
                    self._switch_host(host)
                    return data
            except Exception:
                continue
        return None

    def _http_post_binary(self, url, data, headers=None):
        try:
            req = urllib.request.Request(url, data=data, headers=headers or {}, method='POST')
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.read()
        except Exception as e:
            print("[{}] POST 失败: {}".format(self.name, e))
        return None

    # ---------- URL 暴力提取 ----------
    @staticmethod
    def _extract_url_bruteforce(raw):
        if raw is None:
            return None
        if isinstance(raw, bytes):
            try:
                text = raw.decode('utf-8', errors='replace')
            except Exception:
                text = str(raw)
        else:
            text = str(raw)

        for pat in [
            r'https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*',
            r'https?://[^\s"\'<>\\]+\.mp4[^\s"\'<>\\]*',
            r'https?://[^\s"\'<>\\]+\.flv[^\s"\'<>\\]*',
            r'https?://[^\s"\'<>\\]+\.ts[^\s"\'<>\\]*',
        ]:
            m = re.search(pat, text, re.I)
            if m:
                return m.group(0)

        for m in re.finditer(r'https?://[^\s"\'<>\\]+', text):
            u = m.group(0)
            if 'api.php' in u:
                continue
            if any(u.endswith(ext) for ext in ('.js', '.css', '.png', '.jpg', '.svg', '.ico')):
                continue
            return u
        return None

    def _normalize_url(self, raw):
        if raw is None:
            return None
        if isinstance(raw, bytes):
            raw = raw.decode('utf-8', errors='replace')
        if not isinstance(raw, str):
            if isinstance(raw, dict):
                for k in ("url", "data", "play_url", "src", "link", "playUrl"):
                    if k in raw:
                        r = self._normalize_url(raw[k])
                        if r:
                            return r
                return self._extract_url_bruteforce(json.dumps(raw))
            elif isinstance(raw, list) and raw:
                return self._normalize_url(raw[0])
            else:
                return None

        raw = raw.strip()
        if not raw:
            return None

        if raw.startswith("blob:"):
            raw = raw[5:]

        if raw.startswith("{") or raw.startswith("["):
            try:
                j = json.loads(raw)
                r = self._normalize_url(j)
                if r:
                    return r
            except Exception:
                pass

        for _ in range(3):
            if re.match(r'^https?://', raw, re.I):
                break
            try:
                new = urllib.parse.unquote(raw)
                if new == raw:
                    break
                raw = new
            except Exception:
                break

        if re.match(r'^https?://', raw, re.I):
            return raw

        if raw.startswith("//"):
            return "https:" + raw

        # 相对路径补全
        if raw.startswith("/"):
            return self.site_url + raw

        return self._extract_url_bruteforce(raw)

    # ---------- 解码 ----------
    def _try_decode_once(self, play_url, from_str):
        """多 host 轮询解码，成功即切换 host，Referer/Origin 同步"""
        proto = self._build_decode_request(play_url, from_str)
        for host in self._host_candidates():
            decode_url = host + "/api.php/web/decode/url"
            decode_headers = {
                'Content-Type': 'application/x-protobuf',
                'Accept': 'application/x-protobuf, application/json, */*',
                'Accept-Encoding': 'identity',
                'X-Client': self.headers['X-Client'],
                'web-sign': self.headers['web-sign'],
                'User-Agent': self.headers['User-Agent'],
                'Referer': host + '/',
                'Origin': host,
            }
            resp_data = self._http_post_binary(decode_url, proto, decode_headers)
            if not resp_data:
                continue

            # 成功才切换 host（同步 Referer/Origin）
            self._switch_host(host)

            try:
                preview = resp_data[:200]
                if isinstance(preview, bytes):
                    preview = preview.decode('utf-8', errors='replace')
                print("[{}] 解码响应: {}".format(self.name, preview))
            except Exception:
                pass

            direct = self._extract_url_bruteforce(resp_data)
            if direct:
                return direct

            head = resp_data.lstrip()[:1]
            if head in (b'{', b'['):
                try:
                    j = json.loads(resp_data.decode('utf-8', errors='replace'))
                    if isinstance(j, dict):
                        code = j.get("code")
                        if code in (1, 200, "1", "200", None):
                            r = j.get("data") or j.get("url") or j.get("play_url") or ""
                            if r:
                                return r
                    if isinstance(j, list) and j:
                        return j[0]
                except Exception:
                    pass

            fields = self._parse_protobuf(resp_data)
            code = fields.get(1)
            data_field = fields.get(3)
            if code in (1, 200, "1", "200") and data_field:
                if isinstance(data_field, bytes):
                    try:
                        data_field = data_field.decode('utf-8', errors='replace')
                    except Exception:
                        continue
                return data_field
        return None

    def _decode_url(self, play_url, from_str):
        if not play_url:
            return None

        # 已是 http(s) 直链则直接返回
        if re.match(r'^https?://', play_url, re.I):
            if self.isVideoFormat(play_url):
                return play_url

        if not from_str:
            return None

        current = play_url
        for attempt in range(2):
            try:
                result = self._try_decode_once(current, from_str)
            except Exception as e:
                print("[{}] 解码异常: {}".format(self.name, e))
                return None

            if not result:
                return None

            normalized = self._normalize_url(result)
            if normalized:
                return normalized

            result_str = result if isinstance(result, str) else str(result)
            if attempt == 0 and re.match(r'^[A-Za-z0-9+/=_:.\-]{16,}$', result_str.strip()):
                current = result_str.strip()
                continue
            return None
        return None

    # ---------- 工具 ----------
    @staticmethod
    def _clean_html(text):
        if not text:
            return ""
        text = re.sub(r'<[^>]+>', '', text)
        text = re.sub(r'&[a-z]+;', ' ', text)
        return text.strip()

    @staticmethod
    def _format_area(vod_area):
        if not vod_area:
            return ""
        if isinstance(vod_area, list):
            return ",".join(str(a) for a in vod_area)
        return str(vod_area)

    @staticmethod
    def _format_class(vod_class):
        if not vod_class:
            return ""
        if isinstance(vod_class, list):
            return ",".join(str(c) for c in vod_class)
        return str(vod_class)

    @staticmethod
    def _normalize_play_group(group):
        if not group:
            return ""
        group = group.strip()
        if "$" in group and "#" in group:
            return group
        if re.match(r'^https?://', group):
            return "第01集$" + group
        return group

    @staticmethod
    def _format_video_list(items):
        videos = []
        for item in items:
            vod_id = str(item.get("vod_id", ""))
            if not vod_id:
                continue
            videos.append({
                "vod_id": vod_id,
                "vod_name": item.get("vod_name", ""),
                "vod_pic": item.get("vod_pic", ""),
                "vod_remarks": item.get("vod_remarks", ""),
                "vod_year": str(item.get("vod_year", "")),
                "vod_area": Spider._format_area(item.get("vod_area")),
                "vod_actor": item.get("vod_actor", ""),
                "vod_director": item.get("vod_director", ""),
                "vod_type": Spider._format_class(item.get("vod_class")),
                "vod_score": str(item.get("vod_douban_score", "")),
            })
        return videos

    # ---------- TVBox 接口 ----------
    def homeContent(self, filter=False):
        result = {"class": self.categories, "list": [], "filters": {}}
        data = self._api_get("/index/home")
        if not data:
            return result
        home_data = data.get("data", {}) or {}
        cats = home_data.get("categories", []) or []
        if cats:
            self.categories = [
                {"type_id": str(c["type_id"]), "type_name": c["type_name"]}
                for c in cats
            ]
            result["class"] = self.categories
        videos = []
        seen = set()
        for cat in cats:
            for v in cat.get("videos", []) or []:
                vid = str(v.get("vod_id", ""))
                if vid and vid not in seen:
                    seen.add(vid)
                    videos.append({
                        "vod_id": vid,
                        "vod_name": v.get("vod_name", ""),
                        "vod_pic": v.get("vod_pic", ""),
                        "vod_remarks": v.get("vod_remarks", ""),
                    })
        result["list"] = videos[:30]
        return result

    def homeVideoContent(self):
        return self.homeContent(False)

    def categoryContent(self, tid, pg, filter=False, extend=None):
        page = int(pg) if pg else 1
        type_name = ""
        for c in self.categories:
            if str(c["type_id"]) == str(tid):
                type_name = c["type_name"]
                break
        empty_result = {"list": [], "page": page, "pagecount": 1, "limit": 20, "total": 0}
        if not type_name:
            return empty_result

        params = {"type_name": type_name, "page": page, "sort": "hits"}
        if extend:
            if extend.get("class"):
                params["class"] = extend["class"]
            if extend.get("area"):
                params["area"] = extend["area"]
            if extend.get("year"):
                params["year"] = extend["year"]

        data = self._api_get("/filter/vod", params)
        if not data:
            return empty_result
        items = data.get("data", [])
        if not isinstance(items, list):
            return empty_result
        videos = self._format_video_list(items)
        has_more = len(items) >= 18
        return {
            "list": videos,
            "page": page,
            "pagecount": page + 1 if has_more else page,
            "limit": len(videos),
            "total": len(videos),
        }

    def _line_sort_key(self, line):
        code = line["from_code"]
        try:
            priority = self.LINE_PRIORITY.index(code)
        except ValueError:
            priority = 999
            for i, kw in enumerate(self.LINE_PRIORITY):
                if kw in code:
                    priority = i
                    break
        return (
            line["decode_status"] != "1",
            priority,
            -line["sort"],
        )

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, list) else ids
        if not vid:
            return {"list": []}
        data = self._api_get("/vod/get_detail", {"vod_id": str(vid)})
        if not data:
            return {"list": []}
        items = data.get("data", [])
        if not items or not isinstance(items, list):
            return {"list": []}

        vod = items[0]
        vodplayer = data.get("vodplayer", []) or []
        play_from_raw = vod.get("vod_play_from", "") or ""
        play_url_raw = vod.get("vod_play_url", "") or ""

        player_info = {}
        if isinstance(vodplayer, list):
            for p in vodplayer:
                from_code = p.get("from", "")
                if from_code:
                    player_info[from_code] = {
                        "show": p.get("show", "") or from_code,
                        "decode_status": str(p.get("decode_status", "1")),
                        "sort": float(p.get("sort", "0")) if p.get("sort") else 0,
                    }

        from_codes_raw = [c.strip() for c in play_from_raw.split("$$$")] if play_from_raw else []
        url_groups_raw = play_url_raw.split("$$$") if play_url_raw else []

        if not from_codes_raw and player_info:
            from_codes_raw = list(player_info.keys())

        n = max(len(from_codes_raw), len(url_groups_raw))
        if n == 0:
            return {"list": []}
        from_codes_raw += [""] * (n - len(from_codes_raw))
        url_groups_raw += [""] * (n - len(url_groups_raw))

        enabled_lines = []
        for i, from_code in enumerate(from_codes_raw):
            if not from_code:
                continue
            if self._is_blocked(from_code):
                continue
            info = player_info.get(from_code, {})
            url_group = url_groups_raw[i] if i < len(url_groups_raw) else ""
            url_group = self._normalize_play_group(url_group)
            if not url_group:
                continue
            enabled_lines.append({
                "from_code": from_code,
                "show": info.get("show", from_code),
                "decode_status": info.get("decode_status", "1"),
                "sort": info.get("sort", 0),
                "url_group": url_group,
            })
            print("[{}] 采集线路: from={}, show={}, status={}, sort={}".format(
                self.name, from_code, info.get("show", from_code),
                info.get("decode_status", "1"), info.get("sort", 0)))

        enabled_lines.sort(key=self._line_sort_key)

        if not enabled_lines:
            print("[{}] 无可用线路: vid={}".format(self.name, vid))
            return {"list": []}

        display_parts = []
        url_parts = []
        for line in enabled_lines:
            show_name = self.RENAME_MAP.get(line["from_code"]) or \
                        self.RENAME_MAP.get(line["show"]) or line["show"]
            if not show_name:
                show_name = line["from_code"]
            display_parts.append(show_name)
            url_parts.append(line["url_group"])

        vod_play_from = "$$$".join(display_parts)
        vod_play_url = "$$$".join(url_parts)
        content = self._clean_html(vod.get("vod_content", ""))

        result_vod = {
            "vod_id": str(vod.get("vod_id", vid)),
            "vod_name": vod.get("vod_name", ""),
            "vod_pic": vod.get("vod_pic", ""),
            "vod_content": content,
            "vod_year": str(vod.get("vod_year", "")),
            "vod_area": self._format_area(vod.get("vod_area")),
            "vod_actor": vod.get("vod_actor", ""),
            "vod_director": vod.get("vod_director", ""),
            "vod_remarks": vod.get("vod_remarks", ""),
            "vod_class": self._format_class(vod.get("vod_class")),
            "vod_play_from": vod_play_from,
            "vod_play_url": vod_play_url,
        }
        return {"list": [result_vod]}

    def searchContent(self, key, quick=False, pg="1"):
        page = int(pg) if pg else 1
        data = self._api_get("/search/index", {"wd": key, "page": page, "limit": 15})
        if not data:
            return {"list": [], "page": page, "pagecount": 1}
        items = data.get("data", [])
        if not isinstance(items, list):
            return {"list": [], "page": page, "pagecount": 1}
        videos = self._format_video_list(items)
        pagecount = page + 1 if len(items) >= 15 else page
        return {"list": videos, "page": page, "pagecount": pagecount}

    def _resolve_from_code(self, flag):
        if not flag:
            return ""
        flag = flag.strip()
        if "@@" in flag:
            flag = flag.split("@@")[-1].strip()

        if flag in self.RENAME_MAP:
            return flag

        for code, name in self.RENAME_MAP.items():
            if flag == name:
                return code

        for kw in self.ZW_CODES:
            if kw in flag:
                return kw

        return flag

    @staticmethod
    def _detect_format(url):
        low = url.lower()
        if ".m3u8" in low:
            return "application/vnd.apple.mpegurl"
        if ".mp4" in low:
            return "video/mp4"
        if ".flv" in low:
            return "video/x-flv"
        if ".ts" in low:
            return "video/mp2t"
        return ""

    def _make_player_result(self, url):
        """精简 header，parse=0 直链直出，播放器自动播放"""
        fmt = self._detect_format(url)
        ret = {
            "parse": 0,
            "url": url,
            "header": {
                "User-Agent": self.headers["User-Agent"],
            }
        }
        # 仅保留必要的 Referer（此时 site_url 已与解码成功的 host 同步）
        if self.site_url:
            ret["header"]["Referer"] = self.site_url + '/'
        if fmt:
            ret["format"] = fmt
        return ret

    def playerContent(self, flag, id, vipFlags=None):
        raw_id = (id or "").strip()
        from_code = self._resolve_from_code(flag)

        if self._is_blocked(from_code, flag):
            return {"parse": 0, "url": "", "header": {}}

        # TVBox 可能传入 "集数$地址"，从中提取 http URL
        if "$" in raw_id:
            for part in reversed(raw_id.split("$")):
                part = part.strip()
                if re.match(r'^https?://', part, re.I):
                    raw_id = part
                    break

        # id 即直链
        if raw_id and re.match(r'^https?://', raw_id, re.I):
            print("[{}] id 即直链: {}".format(self.name, raw_id[:120]))
            return self._make_player_result(raw_id)

        # 从 id 里暴力提取可能的媒体地址
        if raw_id:
            extracted = self._extract_url_bruteforce(raw_id)
            if extracted and self.isVideoFormat(extracted):
                print("[{}] 从 id 提取直链: {}".format(self.name, extracted[:120]))
                return self._make_player_result(extracted)

        print("[{}] 播放: flag={}, from_code={}".format(self.name, flag, from_code))

        candidates = []
        for c in (from_code, flag, "PO", "站外", "zw", "wj", "BBA", "co"):
            if c and c not in candidates:
                candidates.append(c)

        if raw_id:
            for try_code in candidates:
                print("[{}] 尝试 from_code={}".format(self.name, try_code))
                decoded = self._decode_url(raw_id, try_code)
                if decoded:
                    print("[{}] ✓ 解码成功 ({}): {}".format(self.name, try_code, decoded[:120]))
                    return self._make_player_result(decoded)

        fallback = self._normalize_url(raw_id)
        if fallback:
            return self._make_player_result(fallback)

        print("[{}] 播放失败: flag={}, id={}".format(self.name, flag, raw_id[:80]))
        return {
            "parse": 0,
            "url": "",
            "header": {
                "User-Agent": self.headers["User-Agent"],
                "Referer": self.headers["Referer"],
            }
        }

    def localProxy(self, param):
        return None