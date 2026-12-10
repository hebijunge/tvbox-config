# -*- coding: utf-8 -*-
# 追影(zhuiying3.cc) · 极速版爬虫源
# 特性：二级分类筛选、精准搜索、直连播放源、Session 复用 + 缓存加速
# TVBox 标准入口：get_spider()

import sys
sys.path.append('..')
from base.spider import Spider
import re
import json
import hashlib
import time
import base64
from urllib.parse import quote

# ==================== 基础配置 ====================
BASE_URL = "https://zhuiying3.cc"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

CATEGORY_MAP = {
    "电影": "dianying",
    "电视剧": "dianshiju",
    "动漫": "dongman",
    "综艺": "zongyi",
    "短剧": "duanju",
}

FILTER_CONFIG = {
    "dianying": {
        "类型": ["全部", "科幻", "剧情", "惊悚", "爱情", "古装", "动作", "悬疑", "犯罪",
                 "谍战", "历史", "喜剧", "奇幻", "家庭", "青春", "冒险", "纪录", "动画",
                 "人物", "文化", "其他"],
        "地区": ["全部", "中国大陆", "中国香港", "中国台湾", "美国", "日本", "韩国",
                 "泰国", "英国", "法国", "德国", "意大利", "印度", "马来西亚"],
        "年份": ["全部", "2026", "2025", "2024", "2023", "2022", "2021", "2020",
                 "2019", "2018", "2017", "2016", "2015", "2014", "2013", "2012",
                 "2011", "2010", "2009", "2008"],
        "排序": ["综合排序", "热度最高", "最新上线", "最好评"],
    },
    "dianshiju": {
        "类型": ["全部", "国产", "欧美", "日本", "韩国", "港台", "其他", "剧情", "爱情",
                 "古装", "喜剧", "动作", "悬疑", "犯罪", "奇幻", "科幻", "家庭"],
        "地区": ["全部", "中国大陆", "中国香港", "中国台湾", "美国", "日本", "韩国",
                 "泰国", "英国"],
        "年份": ["全部", "2026", "2025", "2024", "2023", "2022", "2021", "2020",
                 "2019", "2018", "2017", "2016", "2015"],
        "排序": ["综合排序", "热度最高", "最新上线", "最好评"],
    },
    "dongman": {
        "类型": ["全部", "日本动漫", "国产动漫", "欧美动漫", "其他动漫"],
        "地区": ["全部", "日本", "中国大陆", "美国", "韩国"],
        "年份": ["全部", "2026", "2025", "2024", "2023", "2022", "2021", "2020"],
        "排序": ["综合排序", "热度最高", "最新上线", "最好评"],
    },
    "zongyi": {
        "类型": ["全部", "国产综艺", "日韩综艺", "欧美综艺", "港台综艺"],
        "地区": ["全部", "中国大陆", "韩国", "日本", "中国台湾", "中国香港", "美国"],
        "年份": ["全部", "2026", "2025", "2024", "2023", "2022", "2021", "2020"],
        "排序": ["综合排序", "热度最高", "最新上线", "最好评"],
    },
    "duanju": {
        "类型": ["全部", "甜宠", "古装", "都市", "悬疑", "逆袭", "穿越", "其他"],
        "地区": ["全部", "中国大陆"],
        "年份": ["全部", "2026", "2025", "2024", "2023"],
        "排序": ["综合排序", "热度最高", "最新上线", "最好评"],
    },
}

SORT_MAP = {
    "综合排序": "",
    "热度最高": "hits_week",
    "最新上线": "id",
    "最好评": "douban_score",
}

VIDEO_EXTS = ('.m3u8', '.mp4', '.flv', '.mkv', '.avi', '.ts', '.mpg', '.m3u')


class SimpleCache:
    def __init__(self, max_size=50, ttl=300):
        self.cache = {}
        self.max_size = max_size
        self.ttl = ttl

    def get(self, key):
        if key in self.cache:
            entry = self.cache[key]
            if time.time() - entry['time'] < self.ttl:
                return entry['data']
            else:
                del self.cache[key]
        return None

    def set(self, key, data):
        if len(self.cache) >= self.max_size:
            oldest_key = min(self.cache.keys(), key=lambda k: self.cache[k]['time'])
            del self.cache[oldest_key]
        self.cache[key] = {'data': data, 'time': time.time()}


def _strip_html(text):
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


class Spider(Spider):
    _play_cache = SimpleCache(max_size=150, ttl=900)

    def init(self, extend=""):
        self.name = "追影_极速版"
        self.header = {
            "User-Agent": USER_AGENT,
            "Referer": BASE_URL + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        self._session = None
        self._has_requests = None

    def getName(self):
        return "追影_极速版"

    def isVideoFormat(self, url):
        return any(ext in url.lower() for ext in VIDEO_EXTS)

    # ==================== HTTP ====================
    def _has_requests_lib(self):
        if self._has_requests is None:
            try:
                import requests  # noqa
                self._has_requests = True
            except ImportError:
                self._has_requests = False
        return self._has_requests

    def _get_session(self):
        if self._session is None:
            import requests
            from requests.adapters import HTTPAdapter
            s = requests.Session()
            adapter = HTTPAdapter(pool_connections=4, pool_maxsize=8, max_retries=0)
            s.mount('http://', adapter)
            s.mount('https://', adapter)
            self._session = s
        return self._session

    def _http_get(self, url, headers=None, timeout=8):
        merged = dict(self.header)
        if headers:
            merged.update(headers)
        if self._has_requests_lib():
            try:
                s = self._get_session()
                r = s.get(url, headers=merged, timeout=timeout)
                if r.status_code == 200:
                    return r.text
            except Exception:
                pass
        try:
            rsp = self.fetch(url, headers=merged, timeout=timeout)
            return rsp.text
        except Exception:
            return None

    def _http_post(self, url, data, headers=None, timeout=6):
        merged = dict(self.header)
        if headers:
            merged.update(headers)
        merged["Content-Type"] = "application/x-www-form-urlencoded"
        # ★修复7：requests 传 bytes 更保险，避免部分版本 str→latin1 编码报错
        body = data.encode('utf-8') if isinstance(data, str) else data
        if self._has_requests_lib():
            try:
                s = self._get_session()
                r = s.post(url, data=body, headers=merged, timeout=timeout)
                if r.status_code == 200:
                    return r.text
            except Exception:
                pass
        try:
            rsp = self.fetch(url, headers=merged, post_data=body, timeout=timeout)
            return rsp.text
        except TypeError:
            try:
                rsp = self.fetch(url, headers=merged, data=body, timeout=timeout)
                return rsp.text
            except Exception:
                pass
        except Exception:
            pass
        return None

    def _post(self, url, data, headers=None):
        r = self._http_post(url, data, headers, timeout=6)
        if r is None:
            raise Exception("无法发送POST请求")
        return r

    # ==================== 构建筛选URL ====================
    def _build_filter_url(self, category, type_name="", region="", year="", sort=""):
        params = [""] * 11
        params[0] = region if region and region != "全部" else ""
        params[1] = SORT_MAP.get(sort, "") if sort and sort != "综合排序" else ""
        params[2] = type_name if type_name and type_name != "全部" else ""
        params[10] = year if year and year != "全部" else ""
        url_path = "/vodshow/" + category + "-" + "-".join(params) + ".html"
        return BASE_URL + url_path

    # ==================== 列表/搜索解析 ====================
    def _parse_video_cards(self, html):
        videos = []
        pattern = (
            r'<a[^>]*href="/video/([^"]+)\.html"[^>]*class="card js-card-item"[^>]*>'
            r'.*?<img[^>]*src="([^"]*)"[^>]*alt="([^"]*)"[^>]*>'
            r'.*?<span[^>]*class="card-status"[^>]*>([^<]*)</span>'
            r'.*?<div[^>]*class="card-title"[^>]*>([^<]*)</div>'
        )
        items = re.findall(pattern, html, re.DOTALL)
        seen = set()
        for vid, pic, alt_title, status, title in items:
            if vid in seen:
                continue
            seen.add(vid)
            title = title.strip() if title.strip() else alt_title.strip()
            if not title:
                continue
            if pic and not pic.startswith('http'):
                pic = BASE_URL + pic
            videos.append({
                "vod_id": vid, "vod_name": title, "vod_pic": pic,
                "vod_remarks": status.strip() if status else "",
            })
        return videos

    def _parse_search_results(self, html):
        videos = []
        pattern = (
            r'<div[^>]*class="search-list-card[^"]*"[^>]*>'
            r'.*?<a[^>]*href="/video/([^"]+)\.html"[^>]*title="([^"]*)"[^>]*>'
            r'.*?<img[^>]*src="([^"]*)"[^>]*>'
            r'.*?<span[^>]*class="list-thumb-remark"[^>]*>([^<]*)</span>'
        )
        items = re.findall(pattern, html, re.DOTALL)
        seen = set()
        for vid, title, pic, remark in items:
            if vid in seen:
                continue
            seen.add(vid)
            title = title.strip()
            if not title:
                continue
            if pic and not pic.startswith('http'):
                pic = BASE_URL + pic
            videos.append({
                "vod_id": vid, "vod_name": title, "vod_pic": pic,
                "vod_remarks": remark.strip() if remark else "",
            })
        return videos

    # ==================== 首页 ====================
    def homeContent(self, filter):
        result = {}
        classes = [{'type_name': n, 'type_id': k} for n, k in CATEGORY_MAP.items()]
        result['class'] = classes
        if filter:
            result['filters'] = self._build_filters()
        return result

    def _build_filters(self):
        filters = {}
        key_map = {"类型": "type", "地区": "area", "年份": "year", "排序": "sort"}
        for cat_key, cat_filters in FILTER_CONFIG.items():
            filter_list = []
            for filter_name, filter_values in cat_filters.items():
                key = key_map.get(filter_name, filter_name)
                values = [{"n": v, "v": v} for v in filter_values]
                filter_list.append({"key": key, "name": filter_name, "value": values})
            filters[cat_key] = filter_list
        return filters

    def homeVideoContent(self):
        try:
            html = self._http_get(BASE_URL + "/", timeout=6)
            if not html:
                return {'list': []}
            vlist = self._parse_video_cards(html)
            return {'list': vlist[:30]}
        except Exception as e:
            print("首页获取出错:", e)
            return {'list': []}

    # ==================== 分类 ====================
    def categoryContent(self, tid, pg, filter, extend):
        try:
            category = tid
            type_name = extend.get('type', '') if extend else ''
            region = extend.get('area', '') if extend else ''
            year = extend.get('year', '') if extend else ''
            sort = extend.get('sort', '') if extend else ''
            url = self._build_filter_url(category, type_name, region, year, sort)
            html = self._http_get(url, timeout=6)
            if not html:
                return {'list': []}
            vlist = self._parse_video_cards(html)
            total = len(vlist)
            pagecount = max(1, (total + 35) // 36) if total > 0 else 999
            return {'list': vlist, 'page': pg, 'pagecount': pagecount,
                    'limit': len(vlist), 'total': total}
        except Exception as e:
            print("分类获取出错:", e)
            return {'list': []}

    # ==================== 详情 ====================
    def detailContent(self, array):
        try:
            vid = array[0]
            url = BASE_URL + '/video/' + vid + '.html'
            html = self._http_get(url, timeout=8)
            if not html:
                return {'list': []}

            title = ""
            m = re.search(r'<h1[^>]*class="[^"]*detail-title[^"]*"[^>]*>(.*?)</h1>', html, re.DOTALL)
            if m:
                title = _strip_html(m.group(1))
            if not title:
                m = re.search(r'<title>([^<]+)</title>', html)
                if m:
                    title = m.group(1).strip().split('-')[0].strip()

            pic = ""
            m = re.search(r'<img[^>]*class="[^"]*detail-cover[^"]*"[^>]*src="([^"]*)"', html)
            if not m:
                m = re.search(r'class="detail-hero-bg"[^>]*style="[^"]*url\(([^)]+)\)', html)
            if m:
                pic = m.group(1).strip()
                if pic and not pic.startswith('http'):
                    pic = BASE_URL + pic

            year = ""
            m = re.search(r'class="[^"]*detail-year[^"]*"[^>]*>([^<]+)<', html)
            if m:
                year = m.group(1).strip().strip('()')

            area = ""
            vod_type = ""
            for item in re.findall(r'class="matrix-item[^"]*"[^>]*>(.*?)</div>', html, re.DOTALL):
                text = _strip_html(item)
                if text and '类型' not in text and '国家' not in text and '地区' not in text:
                    if not vod_type and text in ['电影', '电视剧', '动漫', '综艺', '短剧']:
                        vod_type = text
                    elif not area and len(text) <= 10:
                        area = text

            desc = ""
            desc_idx = html.find('剧情简介')
            if desc_idx > 0:
                chunk = html[desc_idx:desc_idx + 2000]
                m = re.search(r'剧情简介.*?<[^>]+>\s*(.*?)\s*</', chunk, re.DOTALL)
                if m:
                    desc = _strip_html(m.group(1))
            if not desc:
                m = re.search(r'<meta[^>]*name="description"[^>]*content="([^"]*)"', html, re.I)
                if m:
                    desc = m.group(1).strip()

            play_from, play_url = [], []
            source_tabs = re.findall(
                r'<div[^>]*class="source-tab[^"]*"[^>]*data-target="([^"]*)"[^>]*>'
                r'.*?<span[^>]*class="tab-name"[^>]*>([^<]+)</span>',
                html, re.DOTALL
            )
            for target_id, tab_name in source_tabs:
                tab_name = tab_name.strip()
                ep_match = re.search(
                    rf'<div[^>]*class="ep-square-list"[^>]*id="{re.escape(target_id)}"[^>]*>(.*?)</div>',
                    html, re.DOTALL)
                if not ep_match:
                    ep_match = re.search(rf'id="{re.escape(target_id)}"[^>]*>(.*?)</div>', html, re.DOTALL)
                if ep_match:
                    ep_html = ep_match.group(1)
                    ep_items = re.findall(
                        r'<a[^>]*href="(/play/[^"]+\.html)"[^>]*'
                        r'(?:class="ep-item-square"[^>]*)?'
                        r'data-name="([^"]*)"[^>]*>', ep_html, re.DOTALL)
                    if not ep_items:
                        ep_items = re.findall(r'<a[^>]*href="(/play/[^"]+\.html)"[^>]*>([^<]+)</a>', ep_html, re.DOTALL)
                    eps, seen_eps = [], set()
                    for ep_href, ep_name in ep_items:
                        ep_clean = _strip_html(ep_name)
                        if not ep_clean or '全集' in ep_clean or '播放' in ep_clean:
                            continue
                        if ep_href in seen_eps:
                            continue
                        seen_eps.add(ep_href)
                        eps.append(ep_clean + '$' + ep_href)
                    if eps:
                        play_from.append(tab_name)
                        play_url.append('#'.join(eps))

            if not play_from:
                all_links = re.findall(r'<a[^>]*href="(/play/[^"]+\.html)"[^>]*>([^<]+)</a>', html)
                if all_links:
                    eps, seen_eps = [], set()
                    for href, ep_name in all_links:
                        ep_clean = _strip_html(ep_name)
                        if not ep_clean or '全集' in ep_clean or '播放' in ep_clean:
                            continue
                        if href in seen_eps:
                            continue
                        seen_eps.add(href)
                        eps.append(ep_clean + '$' + href)
                    if eps:
                        play_from.append("默认线路")
                        play_url.append('#'.join(eps))

            if not play_from:
                play_from = ["默认线路"]
                play_url = [""]

            vod = {
                "vod_id": vid, "vod_name": title, "vod_pic": pic,
                "vod_year": year, "vod_area": area, "vod_content": desc,
                "vod_play_from": '$$$'.join(play_from),
                "vod_play_url": '$$$'.join(play_url),
            }
            return {'list': [vod]}
        except Exception as e:
            print("详情解析出错:", e)
            return {'list': []}

    # ==================== 搜索 ====================
    def searchContent(self, key, quick, pg="1"):
        try:
            url = BASE_URL + '/index.php/vod/search/wd/' + quote(key) + '.html'
            html = self._http_get(url, timeout=6)
            if not html:
                return {'list': []}
            videos = self._parse_search_results(html)
            if not videos:
                videos = self._parse_video_cards(html)
            if not videos:
                items = re.findall(r'<a[^>]*href="/video/([^"]+)\.html"[^>]*title="([^"]*)"[^>]*>', html, re.DOTALL)
                seen = set()
                for vid, title in items:
                    if vid in seen:
                        continue
                    seen.add(vid)
                    videos.append({"vod_id": vid, "vod_name": title.strip(),
                                   "vod_pic": "", "vod_remarks": ""})
            return {'list': videos}
        except Exception as e:
            print("搜索出错:", e)
            return {'list': []}

    # ==================== ★★★ 播放（核心修复） ====================
    def playerContent(self, flag, id, vipFlags=None):
        # ★修复6：vipFlags 默认值，兼容只传 3 参数的环境
        play_url = ""
        try:
            if not id:
                return {"parse": 1, "url": ""}

            # ★修复5：直链精确判断，只看 path 是否以扩展名结尾
            if id.startswith(('http://', 'https://')):
                path = id.split('?')[0].split('#')[0].lower()
                if path.endswith(VIDEO_EXTS):
                    return {"parse": 0, "url": id,
                            "header": self._play_headers(BASE_URL + '/')}
                play_url = id
            elif id.startswith('/'):
                play_url = BASE_URL + id
            else:
                play_url = BASE_URL + '/play/' + id + '.html'

            # 缓存命中
            cached = self._play_cache.get(play_url)
            if cached:
                # ★修复4：缓存命中也要返回 header
                return {"parse": 0, "url": cached,
                        "header": self._play_headers(play_url)}

            html = self._http_get(play_url, timeout=8)
            if not html:
                return {"parse": 1, "url": play_url}

            # ★修复1：用括号计数提取 MAC_PLAY_CONFIG，避免非贪婪截断
            config = self._extract_play_config(html)
            if not config:
                return {"parse": 1, "url": play_url}

            baseKey = config.get('baseKey', '')
            requestUrl = config.get('requestUrl', '')
            if not baseKey or not requestUrl:
                return {"parse": 1, "url": play_url}

            video_url = self._decrypt_player_api(baseKey, requestUrl, play_url)
            if video_url and video_url.startswith(('http://', 'https://')):
                self._play_cache.set(play_url, video_url)
                # ★修复4：带 Referer/UA 返回，m3u8 分片不再 403
                return {"parse": 0, "url": video_url,
                        "header": self._play_headers(play_url)}

            return {"parse": 1, "url": play_url}
        except Exception as e:
            print("播放解析出错:", e)
            if play_url:
                return {"parse": 1, "url": play_url}
            return {"parse": 1, "url": id or ""}

    def _play_headers(self, referer):
        return {
            "User-Agent": USER_AGENT,
            "Referer": referer or (BASE_URL + '/'),
            "Origin": BASE_URL,
        }

    # -------- ★修复1：稳健提取 MAC_PLAY_CONFIG --------
    def _extract_play_config(self, html):
        if not html:
            return None
        m = re.search(r'MAC_PLAY_CONFIG\s*=\s*', html)
        if m:
            start = m.end()
            brace_start = html.find('{', start)
            if brace_start >= 0:
                obj_str = self._match_brace(html, brace_start)
                if obj_str:
                    cfg = self._loose_json(obj_str)
                    if isinstance(cfg, dict) and cfg.get('baseKey') and cfg.get('requestUrl'):
                        return cfg
        # fallback：直接在 HTML 里抓赋值
        m_base = re.search(r'baseKey\s*[:=]\s*["\']([^"\']+)["\']', html)
        m_url = re.search(r'requestUrl\s*[:=]\s*["\']([^"\']+)["\']', html)
        if m_base and m_url:
            return {'baseKey': m_base.group(1), 'requestUrl': m_url.group(1)}
        return None

    def _match_brace(self, s, start):
        """从 start 处的 { 开始括号计数，找到匹配的 }，期间正确处理字符串/转义"""
        depth = 0
        in_str = False
        str_char = ''
        escape = False
        for i in range(start, len(s)):
            c = s[i]
            if in_str:
                if escape:
                    escape = False
                elif c == '\\':
                    escape = True
                elif c == str_char:
                    in_str = False
            else:
                if c in ('"', "'"):
                    in_str = True
                    str_char = c
                elif c == '{':
                    depth += 1
                elif c == '}':
                    depth -= 1
                    if depth == 0:
                        return s[start:i + 1]
        return None

    def _loose_json(self, s):
        """宽松 JSON：兼容单引号 / 尾逗号"""
        try:
            return json.loads(s)
        except Exception:
            pass
        try:
            s2 = re.sub(r"(?<!\\)'([^'\\]*(?:\\.[^'\\]*)*)'", r'"\1"', s)
            s2 = re.sub(r',\s*([}\]])', r'\1', s2)
            return json.loads(s2)
        except Exception:
            return None

    # -------- ★修复2/3：稳健调用解密 API --------
    def _decrypt_player_api(self, baseKey, requestUrl, referer):
        try:
            ts = str(int(time.time()))
            token = hashlib.md5((baseKey + ts + USER_AGENT).encode()).hexdigest()

            api_url = BASE_URL + '/player_api.php'
            post_data = "url=%s&timestamp=%s&token=%s" % (
                quote(requestUrl, safe=''), ts, token)
            headers = {
                "X-Requested-With": "XMLHttpRequest",
                "Referer": referer,
                "Origin": BASE_URL,
                "Accept": "application/json, text/javascript, */*; q=0.01",
            }
            resp_text = self._http_post(api_url, post_data, headers, timeout=8)
            if not resp_text:
                return None

            result = json.loads(resp_text)
            if not isinstance(result, dict) or result.get('error') or 'data' not in result:
                return None
            return self._decode_play_data(result['data'])
        except Exception as e:
            print("播放API解密出错:", e)
            return None

    def _decode_play_data(self, data):
        """反转 + base64 + json，挖出真实视频地址（多编码/urlsafe/补 padding 全兼容）"""
        if not isinstance(data, str) or not data:
            return None
        for s in (data[::-1], data):
            s2 = s.strip()
            if not s2:
                continue
            if s2.startswith(('http://', 'https://')):
                return s2
            b = s2.replace('-', '+').replace('_', '/')
            pad = (-len(b)) % 4
            if pad:
                b += '=' * pad
            try:
                raw = base64.b64decode(b, validate=False)
            except Exception:
                continue
            text = None
            for enc in ('utf-8', 'latin1', 'gbk', 'big5'):
                try:
                    text = raw.decode(enc)
                    break
                except Exception:
                    continue
            if not text:
                continue
            obj = None
            try:
                obj = json.loads(text)
            except Exception:
                pass
            url = self._pick_url(obj if obj is not None else text)
            if url:
                return url
        return None

    def _pick_url(self, obj, depth=0):
        if depth > 5 or obj is None:
            return None
        if isinstance(obj, str):
            s = obj.strip()
            if s.startswith(('http://', 'https://')):
                return s
            if s.startswith(('{', '[')):
                try:
                    return self._pick_url(json.loads(s), depth + 1)
                except Exception:
                    return None
            return None
        if isinstance(obj, dict):
            for k in ('jmurl', 'url', 'play_url', 'm3u8', 'video_url',
                      'playUrl', 'src', 'link'):
                v = obj.get(k)
                if v:
                    r = self._pick_url(v, depth + 1)
                    if r:
                        return r
            for k in ('data', 'result', 'play', 'info', 'content'):
                v = obj.get(k)
                if v:
                    r = self._pick_url(v, depth + 1)
                    if r:
                        return r
            return None
        if isinstance(obj, list):
            for it in obj:
                r = self._pick_url(it, depth + 1)
                if r:
                    return r
        return None

    # ==================== 兼容 ====================
    def _extract_js_str(self, js_obj, key):
        pattern = rf'{key}\s*:\s*["\']([^"\']+)["\']'
        m = re.search(pattern, js_obj)
        return m.group(1) if m else ""

    config = {"player": {}, "filter": {}}

    def _init_config_filters(self):
        if not self.config.get('filter'):
            self.config['filter'] = self._build_filters()


def get_spider():
    spider = Spider()
    spider._init_config_filters()
    return spider