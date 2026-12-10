# -*- coding: utf-8 -*-
# TVBox / 影视仓 / OK影视 Python 标准爬虫（单文件自包含版）
# 站点: app.movie (MacCMS v10)
# 版本: v2.0 修复播放链路，获取地址后自动播放
import sys
import re
import json
import html
import gzip
from urllib.parse import quote, unquote, urljoin, urlparse

sys.path.append('..')
try:
    from base.spider import Spider
except Exception:
    class Spider(object):
        pass


class Spider(Spider):
    def getName(self):
        return 'APP影院'

    def init(self, extend=''):
        self.last_error = ''
        self.load_extend(extend)

    # ============================================================
    # 域名配置（动态探测核心）
    # ============================================================
    host = 'https://app.movie'
    content_hosts = [
        'https://www.appmovie.art',
        'https://app.movie',
    ]
    entry_hosts = [
        'https://app.movie',
        'https://www.appmovie.art',
        'https://appmovie.art',
    ]

    headers = {
        'User-Agent': 'Mozilla/5.0 (Linux; Android 12; Mobile) AppleWebKit/537.36 Chrome/120.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Connection': 'close',
    }

    # ============================================================
    # 分类与筛选器（全部内置，不依赖外部 json）
    # ============================================================
    classes = [
        {'type_name': '电影', 'type_id': '1'},
        {'type_name': '连续剧', 'type_id': '2'},
        {'type_name': '综艺', 'type_id': '3'},
        {'type_name': '动漫', 'type_id': '4'},
        {'type_name': '电影-动作片', 'type_id': '6'},
        {'type_name': '电影-喜剧片', 'type_id': '7'},
        {'type_name': '电影-爱情片', 'type_id': '8'},
        {'type_name': '电影-科幻片', 'type_id': '9'},
        {'type_name': '电影-恐怖片', 'type_id': '10'},
        {'type_name': '电影-剧情片', 'type_id': '11'},
        {'type_name': '电影-战争片', 'type_id': '12'},
        {'type_name': '电影-纪录片', 'type_id': '20'},
        {'type_name': '连续剧-国产剧', 'type_id': '13'},
        {'type_name': '连续剧-港台剧', 'type_id': '14'},
        {'type_name': '连续剧-日韩剧', 'type_id': '15'},
        {'type_name': '连续剧-欧美剧', 'type_id': '16'},
    ]

    filters = {
        '1': [
            {'key': 'class', 'name': '类型', 'value': [
                {'n': '全部', 'v': ''},
                {'n': '动作片', 'v': '6'},
                {'n': '喜剧片', 'v': '7'},
                {'n': '爱情片', 'v': '8'},
                {'n': '科幻片', 'v': '9'},
                {'n': '恐怖片', 'v': '10'},
                {'n': '剧情片', 'v': '11'},
                {'n': '战争片', 'v': '12'},
                {'n': '纪录片', 'v': '20'},
            ]},
            {'key': 'area', 'name': '地区', 'value': [
                {'n': '全部', 'v': ''},
                {'n': '中国大陆', 'v': '%E4%B8%AD%E5%9B%BD%E5%A4%A7%E9%99%86'},
                {'n': '中国香港', 'v': '%E4%B8%AD%E5%9B%BD%E9%A6%99%E6%B8%AF'},
                {'n': '中国台湾', 'v': '%E4%B8%AD%E5%9B%BD%E5%8F%B0%E6%B9%BE'},
                {'n': '美国', 'v': '%E7%BE%8E%E5%9B%BD'},
                {'n': '韩国', 'v': '%E9%9F%A9%E5%9B%BD'},
                {'n': '日本', 'v': '%E6%97%A5%E6%9C%AC'},
                {'n': '泰国', 'v': '%E6%B3%B0%E5%9B%BD'},
                {'n': '英国', 'v': '%E8%8B%B1%E5%9B%BD'},
            ]},
            {'key': 'year', 'name': '年份', 'value': [
                {'n': '全部', 'v': ''},
                {'n': '2026', 'v': '2026'},
                {'n': '2025', 'v': '2025'},
                {'n': '2024', 'v': '2024'},
                {'n': '2023', 'v': '2023'},
                {'n': '2022', 'v': '2022'},
                {'n': '2021', 'v': '2021'},
                {'n': '2020', 'v': '2020'},
                {'n': '2019', 'v': '2019'},
                {'n': '2018', 'v': '2018'},
                {'n': '2017', 'v': '2017'},
            ]},
        ],
        '2': [
            {'key': 'class', 'name': '类型', 'value': [
                {'n': '全部', 'v': ''},
                {'n': '国产剧', 'v': '13'},
                {'n': '港台剧', 'v': '14'},
                {'n': '日韩剧', 'v': '15'},
                {'n': '欧美剧', 'v': '16'},
            ]},
            {'key': 'area', 'name': '地区', 'value': [
                {'n': '全部', 'v': ''},
                {'n': '中国大陆', 'v': '%E4%B8%AD%E5%9B%BD%E5%A4%A7%E9%99%86'},
                {'n': '中国香港', 'v': '%E4%B8%AD%E5%9B%BD%E9%A6%99%E6%B8%AF'},
                {'n': '中国台湾', 'v': '%E4%B8%AD%E5%9B%BD%E5%8F%B0%E6%B9%BE'},
                {'n': '韩国', 'v': '%E9%9F%A9%E5%9B%BD'},
                {'n': '日本', 'v': '%E6%97%A5%E6%9C%AC'},
                {'n': '美国', 'v': '%E7%BE%8E%E5%9B%BD'},
                {'n': '泰国', 'v': '%E6%B3%B0%E5%9B%BD'},
                {'n': '英国', 'v': '%E8%8B%B1%E5%9B%BD'},
            ]},
            {'key': 'year', 'name': '年份', 'value': [
                {'n': '全部', 'v': ''},
                {'n': '2026', 'v': '2026'},
                {'n': '2025', 'v': '2025'},
                {'n': '2024', 'v': '2024'},
                {'n': '2023', 'v': '2023'},
                {'n': '2022', 'v': '2022'},
                {'n': '2021', 'v': '2021'},
                {'n': '2020', 'v': '2020'},
                {'n': '2019', 'v': '2019'},
            ]},
        ],
        '3': [
            {'key': 'area', 'name': '地区', 'value': [
                {'n': '全部', 'v': ''},
                {'n': '中国大陆', 'v': '%E4%B8%AD%E5%9B%BD%E5%A4%A7%E9%99%86'},
                {'n': '中国香港', 'v': '%E4%B8%AD%E5%9B%BD%E9%A6%99%E6%B8%AF'},
                {'n': '中国台湾', 'v': '%E4%B8%AD%E5%9B%BD%E5%8F%B0%E6%B9%BE'},
                {'n': '韩国', 'v': '%E9%9F%A9%E5%9B%BD'},
                {'n': '日本', 'v': '%E6%97%A5%E6%9C%AC'},
                {'n': '美国', 'v': '%E7%BE%8E%E5%9B%BD'},
            ]},
            {'key': 'year', 'name': '年份', 'value': [
                {'n': '全部', 'v': ''},
                {'n': '2026', 'v': '2026'},
                {'n': '2025', 'v': '2025'},
                {'n': '2024', 'v': '2024'},
                {'n': '2023', 'v': '2023'},
                {'n': '2022', 'v': '2022'},
                {'n': '2021', 'v': '2021'},
            ]},
        ],
        '4': [
            {'key': 'area', 'name': '地区', 'value': [
                {'n': '全部', 'v': ''},
                {'n': '中国大陆', 'v': '%E4%B8%AD%E5%9B%BD%E5%A4%A7%E9%99%86'},
                {'n': '日本', 'v': '%E6%97%A5%E6%9C%AC'},
                {'n': '美国', 'v': '%E7%BE%8E%E5%9B%BD'},
                {'n': '韩国', 'v': '%E9%9F%A9%E5%9B%BD'},
            ]},
            {'key': 'year', 'name': '年份', 'value': [
                {'n': '全部', 'v': ''},
                {'n': '2026', 'v': '2026'},
                {'n': '2025', 'v': '2025'},
                {'n': '2024', 'v': '2024'},
                {'n': '2023', 'v': '2023'},
                {'n': '2022', 'v': '2022'},
            ]},
        ],
    }

    # ============================================================
    # TVBox 标准接口
    # ============================================================
    def isVideoFormat(self, url):
        return self.is_video_url(url)

    def manualVideoCheck(self):
        return True

    def destroy(self):
        pass

    def homeContent(self, filter):
        result = {'class': self.classes}
        if filter:
            result['filters'] = self.filters
        return result

    def homeVideoContent(self):
        html_text = self.fetch(self.host + '/')
        vods = self.parse_vod_list(html_text)
        if not vods:
            vods = [self.debug_vod('首页无数据', self.host + '/', html_text)]
        return {'list': vods[:30]}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg or 1)
            url = self.build_category_url(tid, pg, extend)
            html_text = self.fetch(url)
            vods = self.parse_vod_list(html_text)
            total = self.parse_total_page(html_text)
            if (not vods) and pg == 1:
                vods = [self.debug_vod('分类无数据', url, html_text)]
            return {
                'page': pg,
                'pagecount': total if total > 0 else (pg + 1 if vods else pg),
                'limit': 24,
                'total': (total if total > 0 else pg + 1) * 24,
                'list': vods,
            }
        except Exception as e:
            return {'page': 1, 'pagecount': 1, 'limit': 24, 'total': 1, 'list': [self.debug_vod('分类异常', str(e), '')]}

    def detailContent(self, ids):
        vod_id = ids[0]
        if str(vod_id).startswith('debug$'):
            msg = str(vod_id).split('$', 1)[1]
            return {'list': [{
                'vod_id': vod_id, 'vod_name': '诊断信息', 'vod_pic': '', 'type_name': '诊断',
                'vod_year': '', 'vod_area': '', 'vod_remarks': '请把这条内容发给我',
                'vod_actor': '', 'vod_director': '', 'vod_content': msg,
                'vod_play_from': '诊断', 'vod_play_url': '诊断$' + vod_id,
            }]}
        url = self.abs_url('/index.php/vod/detail/id/' + str(vod_id) + '.html')
        html_text = self.fetch(url)
        if not html_text:
            return {'list': [self.debug_vod('详情页无内容', url, '')]}
        return self.parse_detail(html_text, vod_id)

    def searchContent(self, key, quick, pg='1'):
        return self.searchContentPage(key, quick, pg)

    def searchContentPage(self, key, quick, pg):
        pg = int(pg or 1)
        self.ensure_host()
        url = self.host + '/index.php/vod/search.html?wd=' + quote(key) + ('&page=' + str(pg) if pg > 1 else '')
        html_text = self.fetch(url)
        vods = self.parse_vod_list(html_text)
        if not vods and pg == 1:
            vods = [self.debug_vod('搜索无数据', url, html_text)]
        return {'page': pg, 'pagecount': pg + 1 if vods else pg, 'limit': 24, 'total': len(vods), 'list': vods}

    # ============================================================
    # ★ 播放解析（核心修复区域）
    # ============================================================
    def playerContent(self, flag, id, vipFlags=None):
        raw_id = str(id or '').strip()

        # 调试项直接返回
        if raw_id.startswith('debug$'):
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': {}}

        # 兼容部分 TVBox 把 "集数$id" 整串传进来的情况
        play_key = raw_id
        if '$' in raw_id:
            play_key = raw_id.rsplit('$', 1)[-1].strip()

        # 已经是 http 直链
        if re.match(r'^https?://', play_key, re.I):
            if self.is_video_url(play_key):
                return self._make_player_result(play_key, '')
            # 不是视频格式，可能是解析页，交给系统
            return self._make_player_result(play_key, '', parse=1)

        # 解析 video_id@sid@nid
        parts = play_key.split('@')
        video_id = parts[0] if parts and parts[0] else play_key
        sid = parts[1] if len(parts) > 1 else '1'
        nid = parts[2] if len(parts) > 2 else '1'

        play_page_url = self.abs_url(
            '/index.php/vod/play/id/%s/sid/%s/nid/%s.html' % (video_id, sid, nid)
        )
        html_text = self.fetch(play_page_url)
        if not html_text:
            return {
                'parse': 0, 'playUrl': '', 'url': '',
                'header': {
                    'User-Agent': self.headers['User-Agent'],
                    'Referer': play_page_url,
                }
            }

        # ① 从 player_xxxx 变量中提取
        play_url = self._extract_player_url(html_text)
        if play_url:
            play_url = self._normalize_play_url(play_url, play_page_url)
            if play_url:
                print('[APP影院] ✓ 从 player 变量提取: %s' % play_url[:120])
                return self._make_player_result(play_url, play_page_url)

        # ② 从 iframe 中再抓一层
        for iframe_url in self._extract_iframes(html_text, play_page_url):
            iframe_html = self.fetch(iframe_url)
            if not iframe_html:
                continue
            play_url = self._extract_player_url(iframe_html)
            if play_url:
                play_url = self._normalize_play_url(play_url, iframe_url)
                if play_url:
                    print('[APP影院] ✓ 从 iframe 提取: %s' % play_url[:120])
                    return self._make_player_result(play_url, iframe_url)
            # iframe 里暴力提取
            play_url = self._bruteforce_video_url(iframe_html)
            if play_url:
                play_url = self._normalize_play_url(play_url, iframe_url)
                if play_url:
                    print('[APP影院] ✓ iframe 暴力提取: %s' % play_url[:120])
                    return self._make_player_result(play_url, iframe_url)

        # ③ 主页面暴力提取
        play_url = self._bruteforce_video_url(html_text)
        if play_url:
            play_url = self._normalize_play_url(play_url, play_page_url)
            if play_url:
                print('[APP影院] ✓ 暴力提取: %s' % play_url[:120])
                return self._make_player_result(play_url, play_page_url)

        print('[APP影院] 播放失败: id=%s' % raw_id[:100])
        return {
            'parse': 0, 'playUrl': '', 'url': '',
            'header': {
                'User-Agent': self.headers['User-Agent'],
                'Referer': play_page_url,
            }
        }

    def _extract_player_url(self, text):
        """从播放页 HTML 中提取播放 URL，兼容多种 player 变量名"""
        if not text:
            return ''

        # MacCMS 常见变量名
        var_names = ['player_data', 'player_aaaa', 'player_bbbb', 'player_cccc', 'player_dddd']

        for var in var_names:
            m = re.search(r'var\s+' + var + r'\s*=\s*', text)
            if not m:
                # 兼容不带 var 的写法
                m = re.search(r'(?<![A-Za-z0-9_])' + var + r'\s*=\s*', text)
            if not m:
                continue
            brace_start = text.find('{', m.end())
            if brace_start < 0:
                continue
            json_str = self._extract_json_braces(text, brace_start)
            if not json_str:
                continue
            url = self._parse_player_json(json_str)
            if url:
                return url

        # 兜底：直接找 "url":"xxx"（必须包含视频特征）
        for m in re.finditer(r'"url"\s*:\s*"([^"]+)"', text):
            decoded = self._unescape_json_string(m.group(1))
            if decoded and self.is_video_url(decoded):
                return decoded

        return ''

    def _extract_json_braces(self, text, start):
        """从 start 处的 '{' 开始，返回括号平衡的 JSON 字符串（含花括号）"""
        if start < 0 or start >= len(text) or text[start] != '{':
            return ''
        depth = 0
        in_str = False
        escape = False
        for i in range(start, len(text)):
            c = text[i]
            if escape:
                escape = False
                continue
            if c == '\\':
                escape = True
                continue
            if c == '"':
                in_str = not in_str
                continue
            if in_str:
                continue
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    return text[start:i + 1]
        return ''

    def _parse_player_json(self, json_str):
        """解析 player JSON，返回 url（多层兜底）"""
        if not json_str:
            return ''

        # ① 直接 json.loads
        try:
            data = json.loads(json_str)
            if isinstance(data, dict):
                for k in ('url', 'link', 'url_next', 'playurl', 'src'):
                    v = data.get(k)
                    if v and isinstance(v, str):
                        return v
        except Exception:
            pass

        # ② 清洗后再 json.loads
        cleaned = json_str.replace('&quot;', '"').replace('&amp;', '&')
        cleaned = re.sub(r'[\r\n\t]+', ' ', cleaned)
        try:
            data = json.loads(cleaned)
            if isinstance(data, dict):
                for k in ('url', 'link', 'url_next', 'playurl', 'src'):
                    v = data.get(k)
                    if v and isinstance(v, str):
                        return v
        except Exception:
            pass

        # ③ 正则兜底
        m = re.search(r'"url"\s*:\s*"([^"]+)"', json_str)
        if m:
            return self._unescape_json_string(m.group(1))

        return ''

    @staticmethod
    def _unescape_json_string(s):
        """还原 JSON 字符串的转义"""
        if not s:
            return ''
        try:
            return json.loads('"' + s + '"')
        except Exception:
            pass
        s = s.replace('\\/', '/')
        s = s.replace('\\u002F', '/').replace('\\u002f', '/')
        s = s.replace('\\\\', '\\')
        s = s.replace('\\"', '"')
        return s

    @staticmethod
    def _normalize_play_url(url, base):
        """补全相对路径"""
        if not url:
            return ''
        url = url.strip()
        if not url:
            return ''
        if url.startswith('//'):
            return 'https:' + url
        if re.match(r'^https?://', url, re.I):
            return url
        return urljoin(base, url)

    @staticmethod
    def _extract_iframes(text, base):
        """提取页面里的 iframe 地址"""
        if not text:
            return []
        urls = []
        for m in re.finditer(r'<iframe[^>]+src=["\']([^"\']+)["\']', text, re.I):
            u = m.group(1).strip()
            if u:
                urls.append(urljoin(base, u))
        return urls

    @staticmethod
    def _bruteforce_video_url(text):
        """从文本中暴力提取视频地址"""
        if not text:
            return ''
        text = text.replace('\\/', '/')
        patterns = [
            r'https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*',
            r'https?://[^\s"\'<>\\]+\.mp4[^\s"\'<>\\]*',
            r'https?://[^\s"\'<>\\]+\.flv[^\s"\'<>\\]*',
            r'https?://[^\s"\'<>\\]+\.ts[^\s"\'<>\\]*',
        ]
        for pat in patterns:
            m = re.search(pat, text, re.I)
            if m:
                return m.group(0)
        return ''

    @staticmethod
    def is_video_url(url):
        """判断是否为视频直链"""
        return bool(re.search(r'\.(m3u8|mp4|flv|avi|mkv|wmv|ts)(\?|$|#)', url or '', re.I))

    @staticmethod
    def _detect_format(url):
        low = (url or '').lower()
        if '.m3u8' in low:
            return 'application/vnd.apple.mpegurl'
        if '.mp4' in low:
            return 'video/mp4'
        if '.flv' in low:
            return 'video/x-flv'
        if '.ts' in low:
            return 'video/mp2t'
        return ''

    def _make_player_result(self, url, referer, parse=0):
        """构造播放返回：parse=0 直链直出，播放器自动播放"""
        ret = {
            'parse': parse,
            'playUrl': '',
            'url': url,
            'header': {
                'User-Agent': self.headers['User-Agent'],
            }
        }
        if referer:
            ret['header']['Referer'] = referer
        fmt = self._detect_format(url)
        if fmt:
            ret['format'] = fmt
        return ret

    def localProxy(self, params):
        return [404, 'text/plain', '']

    # ============================================================
    # 辅助方法
    # ============================================================
    def load_extend(self, extend):
        try:
            hosts = []
            if isinstance(extend, dict):
                hosts = extend.get('hosts') or extend.get('host') or []
            elif isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    data = json.loads(ext)
                    hosts = data.get('hosts') or data.get('host') or []
                else:
                    hosts = re.split(r'[,，\s]+', ext)
            if isinstance(hosts, str):
                hosts = [hosts]
            for h in hosts:
                h = self.normalize_host(h)
                if h:
                    self.content_hosts.insert(0, h)
            self.content_hosts = self.unique_hosts(self.content_hosts)
        except Exception:
            pass

    def ensure_host(self):
        for h in self.unique_hosts([self.host] + self.content_hosts):
            text, final_url = self.fetch_once(h + '/')
            if self.looks_like_video_page(text):
                self.host = self.normalize_host(final_url) or h
                return self.host
        for h in self.discover_hosts():
            text, final_url = self.fetch_once(h + '/')
            if self.looks_like_video_page(text):
                self.host = self.normalize_host(final_url) or h
                if self.host not in self.content_hosts:
                    self.content_hosts.insert(0, self.host)
                return self.host
        return self.host

    def discover_hosts(self):
        found = []
        seeds = self.unique_hosts([self.host] + self.content_hosts + self.entry_hosts)
        for h in seeds:
            for path in ['/', '/index.php']:
                text, final_url = self.fetch_once(h + path)
                final_host = self.normalize_host(final_url)
                if final_host and (text or final_url != h + path):
                    found.append(final_host)
                for u in re.findall(r'https?://[A-Za-z0-9.-]+', text or ''):
                    uh = self.normalize_host(u)
                    if uh:
                        found.append(uh)
        hosts = self.unique_hosts(found)
        if hosts:
            self.content_hosts = self.unique_hosts(hosts + self.content_hosts)
        return hosts

    def fetch(self, url):
        self.last_error = ''
        self.ensure_host()
        best = ''
        for u in self.candidate_urls(url):
            text, final_url = self.fetch_once(u)
            if not text:
                continue
            if not best:
                best = text
            final_host = self.normalize_host(final_url)
            if final_host and self.looks_like_video_page(text):
                self.host = final_host
            if self.looks_like_video_page(text):
                return text
        return best

    def fetch_once(self, url):
        errors = []
        headers = self.get_headers(url)
        try:
            from urllib.request import Request, urlopen
            headers['Accept-Encoding'] = 'gzip, deflate'
            req = Request(url, headers=headers)
            with urlopen(req, timeout=10) as r:
                data = r.read()
                if r.headers.get('Content-Encoding') == 'gzip':
                    data = gzip.decompress(data)
                return self.to_text(data), getattr(r, 'url', url)
        except Exception as e:
            errors.append('urllib=' + repr(e))
        try:
            import requests
            r = requests.get(url, headers=headers, timeout=10, allow_redirects=True)
            return self.to_text(r.text), getattr(r, 'url', url)
        except Exception as e:
            errors.append('requests=' + repr(e))
        try:
            rsp = super().fetch(url, headers=headers)
            text, final_url = self.response_to_text(rsp, url)
            if text:
                return text, final_url
        except Exception as e:
            errors.append('super=' + repr(e))
        self.last_error = ' ; '.join(errors)[-500:]
        return '', url

    def get_headers(self, url):
        headers = dict(self.headers)
        headers['Referer'] = url
        return headers

    def candidate_urls(self, url):
        url = self.abs_url(url)
        out = []
        for h in self.unique_hosts([self.host] + self.content_hosts):
            parsed = urlparse(url)
            new_url = h + parsed.path + ('?' + parsed.query if parsed.query else '') + ('#' + parsed.fragment if parsed.fragment else '')
            out.append(new_url)
        return out

    def abs_url(self, path):
        if path.startswith('http'):
            return path
        if not path.startswith('/'):
            path = '/' + path
        return self.host + path

    def normalize_host(self, url):
        if not url:
            return ''
        url = url.strip()
        if not url.startswith('http'):
            url = 'https://' + url
        p = urlparse(url)
        if not p.scheme or not p.netloc:
            return ''
        return p.scheme + '://' + p.netloc

    def unique_hosts(self, hosts):
        seen = set()
        out = []
        for h in hosts:
            h = self.normalize_host(h)
            if h and h not in seen:
                seen.add(h)
                out.append(h)
        return out

    def looks_like_video_page(self, text):
        if not text:
            return False
        markers = ['stui-vodlist', 'player_data', 'player_aaaa', 'maccms', 'vod/detail', 'vod/play', 'stui-content__playlist']
        for m in markers:
            if m in text:
                return True
        return False

    def to_text(self, data):
        if isinstance(data, bytes):
            try:
                return data.decode('utf-8')
            except Exception:
                return data.decode('utf-8', 'ignore')
        return str(data)

    def response_to_text(self, rsp, url):
        try:
            if hasattr(rsp, 'text'):
                return rsp.text, getattr(rsp, 'url', url)
            if hasattr(rsp, 'content'):
                return self.to_text(rsp.content), getattr(rsp, 'url', url)
            if hasattr(rsp, 'read'):
                return self.to_text(rsp.read()), getattr(rsp, 'url', url)
        except Exception:
            pass
        return '', url

    # ============================================================
    # URL 构建
    # ============================================================
    def build_category_url(self, tid, pg, extend):
        base = '/index.php/vod/show/id/' + str(tid)
        params = []
        if isinstance(extend, dict):
            if extend.get('class'):
                base = '/index.php/vod/show/id/' + str(extend.get('class'))
            if extend.get('area'):
                params.append('area=' + extend.get('area'))
            if extend.get('year'):
                params.append('year=' + extend.get('year'))
        if pg > 1:
            base += '/page/' + str(pg)
        if params:
            return self.host + base + '.html?' + '&'.join(params)
        return self.host + base + '.html'

    # ============================================================
    # 页面解析
    # ============================================================
    def parse_vod_list(self, html_text):
        vods = []
        if not html_text:
            return vods
        items = re.findall(
            r'<li class="stui-vodlist__item"[^>]*>.*?<a class="stui-vodlist__thumb lazyload"[^>]*href="(/index\.php/vod/detail/id/(\d+)\.html)"[^>]*title="([^"]*)"[^>]*data-original="([^"]*)".*?</li>',
            html_text, re.DOTALL
        )
        for item in items:
            href, vid, title, pic = item
            status = ''
            status_match = re.search(r'<span class="pic-text[^"]*">([^<]*)</span>', html_text[html_text.find(href):html_text.find(href) + 500])
            if status_match:
                status = status_match.group(1).strip()
            vods.append({
                'vod_id': str(vid),
                'vod_name': html.unescape(title).strip(),
                'vod_pic': pic.strip(),
                'vod_remarks': status,
            })
        return vods

    def parse_total_page(self, html_text):
        if not html_text:
            return 0
        pages = re.findall(r'/page/(\d+)\.html', html_text)
        if pages:
            return max(int(p) for p in pages)
        return 0

    def parse_detail(self, html_text, vod_id):
        title = self.search_first(r'<h3 class="title">([^<]+)</h3>', html_text) or '未知标题'
        title = html.unescape(title).strip()
        pic = self.search_first(r'<img class="img-responsive lazyload"[^>]*data-original="([^"]+)"', html_text) or ''
        type_name = ''
        type_match = re.search(r'<span class="text-muted[^"]*">类型：</span><a[^>]*>([^<]+)</a>', html_text)
        if type_match:
            type_name = type_match.group(1).strip()
        area = ''
        area_match = re.search(r'<span class="text-muted[^"]*">地区：</span><a[^>]*>([^<]+)</a>', html_text)
        if area_match:
            area = area_match.group(1).strip()
        year = ''
        year_match = re.search(r'<span class="text-muted[^"]*">年份：</span><a[^>]*>([^<]+)</a>', html_text)
        if year_match:
            year = year_match.group(1).strip()
        status = self.search_first(r'<p class="data"><span>状态：</span>([^<]+)</p>', html_text) or ''
        actor = self.search_first(r'<p class="data"><span>主演：</span>([^<]+)</p>', html_text) or ''
        director = self.search_first(r'<p class="data"><span>导演：</span>([^<]+)</p>', html_text) or ''
        content = ''
        content_match = re.search(r'<div class="stui-content__desc[^"]*">(.*?)</div>', html_text, re.DOTALL)
        if content_match:
            content = re.sub(r'<[^>]+>', '', content_match.group(1))
            content = html.unescape(content).strip()

        play_from = []
        play_url = []
        playlists = list(re.finditer(r'<ul class="stui-content__playlist clearfix">(.*?)</ul>', html_text, re.DOTALL))
        for pl in playlists:
            source_html = pl.group(1)
            before = html_text[:pl.start()]
            h3_match = None
            for m in re.finditer(r'<h3 class="title">\s*([^<]+)\s*</h3>', before):
                h3_match = m
            if not h3_match:
                continue
            source_name = h3_match.group(1).strip()
            if not source_name or '剧情介绍' in source_name or '猜你喜欢' in source_name:
                continue
            episodes = re.findall(
                r'<a href="/index\.php/vod/play/id/(\d+)/sid/(\d+)/nid/(\d+)\.html">([^<]+)</a>',
                source_html
            )
            if not episodes:
                continue
            ep_list = []
            for ep_vid, ep_sid, ep_nid, ep_name in episodes:
                ep_name = html.unescape(ep_name).strip()
                play_id = '%s@%s@%s' % (ep_vid, ep_sid, ep_nid)
                ep_list.append('%s$%s' % (ep_name, play_id))
            if ep_list:
                play_from.append(source_name)
                play_url.append('#'.join(ep_list))

        if not play_from:
            play_from = ['默认线路']
            play_url = ['播放$%s@1@1' % vod_id]

        vod = {
            'vod_id': vod_id,
            'vod_name': title,
            'vod_pic': pic,
            'type_name': type_name,
            'vod_year': year,
            'vod_area': area,
            'vod_remarks': status,
            'vod_actor': actor,
            'vod_director': director,
            'vod_content': content,
            'vod_play_from': '$$$'.join(play_from),
            'vod_play_url': '$$$'.join(play_url),
        }
        return {'list': [vod]}

    def search_first(self, pattern, text):
        if not text:
            return ''
        m = re.search(pattern, text)
        return m.group(1).strip() if m else ''

    def debug_vod(self, title, url, html_text):
        return {
            'vod_id': 'debug$' + title + '|' + url[:200],
            'vod_name': title,
            'vod_pic': '',
            'type_name': '诊断',
            'vod_year': '',
            'vod_area': '',
            'vod_remarks': self.last_error[-100:] or '诊断',
            'vod_actor': '',
            'vod_director': '',
            'vod_content': 'URL: ' + url[:500] + '\nHTML前500: ' + (html_text[:500] if html_text else '空'),
            'vod_play_from': '诊断',
            'vod_play_url': '诊断$debug$' + title,
        }