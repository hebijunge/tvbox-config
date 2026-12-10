# -*- coding: utf-8 -*-
# 遮天法 v3.1+ · 天龙影院 (125mao.com) 独立爬虫源
# 站点类型：苹果CMS v10 · 采集聚合站
# 精简版：6 个主分类 · 分类走 HTML + 图片从 <a> 标签提取
# 增强：地址发布页域名自愈 · 电影分类 mvlist 区正则修复

import sys
sys.path.append('..')
import re
import json
from urllib.parse import quote

# ── 兼容本地 Python + TVBox 环境 ──
try:
    from base.spider import Spider
except ImportError:
    import requests as _requests

    class Spider:
        def __init__(self):
            self._local_session = None

        def fetch(self, url, headers=None, **kwargs):
            if self._local_session is None:
                self._local_session = _requests.Session()
            r = self._local_session.get(url, headers=headers or {}, timeout=15)
            r.encoding = r.apparent_encoding or 'utf-8'
            return r


# ==================== 道基 ====================
BASE_URL = "https://www.125mao.com"
PUBLISH_PAGE = "http://113276.xyz"      # 地址发布页（主域名失效时从这取候选域名）


class Spider(Spider):
    # ==================== 铭刻道印 ====================
    def init(self, extend=""):
        self.name = "天龙影院_125mao"
        self.header = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": BASE_URL + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        self._session = None
        self._domain_resolved = False       # 域名是否已探测（懒加载，只探一次）

    def getName(self):
        return "天龙影院_125mao"

    def isVideoFormat(self, url):
        video_exts = ['.m3u8', '.mp4', '.flv', '.mkv', '.avi', '.ts', '.mpg']
        return any(ext in url.lower() for ext in video_exts)

    # ==================== 地址发布页 · 域名自愈 ====================
    def _ensure_domain(self):
        """懒加载：首次网络请求前做一次域名探测，之后不再重复"""
        if getattr(self, '_domain_resolved', False):
            return
        self._domain_resolved = True
        try:
            self._resolve_domain()
        except Exception as e:
            print(f"[DEBUG] 域名解析异常: {e}")

    def _resolve_domain(self):
        """主域名 -> 发布页 -> 候选域名 逐个探测"""
        global BASE_URL

        # 1) 主域名可用直接返回
        if self._probe(BASE_URL):
            print(f"[INFO] 主域名可用: {BASE_URL}")
            return

        print(f"[INFO] 主域名不可用，读取发布页: {PUBLISH_PAGE}")
        candidates = []
        html = self._simple_get(PUBLISH_PAGE, timeout=10)
        if html:
            candidates = self._extract_domains(html)

        # 2) 原域名也纳入候选（发布页可能列出它），循环里会跳过已测过的
        if BASE_URL not in candidates:
            candidates.insert(0, BASE_URL)

        # 3) 逐个探测，最多测 6 个，避免启动过慢
        for cand in candidates[:6]:
            cand = cand.rstrip('/')
            if cand == BASE_URL.rstrip('/'):
                continue
            if self._probe(cand):
                print(f"[INFO] 发布页解析到可用域名: {cand}")
                BASE_URL = cand
                self.header["Referer"] = BASE_URL + "/"
                self._session = None    # 重置 session，让新 header 生效
                return

        print("[WARN] 发布页未找到可用域名，保持原域名")

    def _probe(self, base):
        """探测域名是否是天龙影院站点：状态正常 + 内容特征命中"""
        html = self._simple_get(base + "/", timeout=8)
        if not html or len(html) < 300:
            return False
        markers = ['天龙', '125mao', '/Movie/', 'mvlist', 'vodlist', 'MacPlayer']
        return any(m in html for m in markers)

    def _extract_domains(self, html):
        """从发布页 HTML 提取候选域名（保留原协议/端口，排除 CDN/统计/发布页自身）"""
        publish_host = re.sub(r'^https?://', '', PUBLISH_PAGE).split('/')[0].split(':')[0].lower()
        blacklist = ('qq.com', 'baidu.com', 'google', 'gstatic', 'jsdelivr', 'cloudflare',
                     'alicdn', 'bootstrap', 'jquery', 'font', 'w3.org', 'cnzz',
                     '51.la', 'umeng', 'gtimg', 'beian', 'miit', 'gov.cn')
        seen, out = set(), []
        for m in re.finditer(r'(https?)://([a-zA-Z0-9][a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}(?::\d+)?)', html):
            scheme, host = m.group(1).lower(), m.group(2).lower()
            if host.split(':')[0] == publish_host:
                continue
            if any(b in host for b in blacklist):
                continue
            url = f"{scheme}://{host}"
            if url in seen:
                continue
            seen.add(url)
            out.append(url)
        return out

    def _simple_get(self, url, timeout=10):
        """发布页/探测用裸请求：不改动 session，Referer 跟随目标域名"""
        try:
            import requests
            headers = dict(self.header)
            headers["Referer"] = url.rstrip('/').split('?')[0].rstrip('/') + '/'
            r = requests.get(url, headers=headers, timeout=timeout)
            r.encoding = r.apparent_encoding or 'utf-8'
            return r.text
        except Exception as e:
            print(f"[DEBUG] simple_get 失败 {url}: {e}")
            return ""

    # ==================== 采集源代号 → 中文名 ====================
    _SOURCE_MAP = {
        "bfzym3u8": "暴风资源", "bfzy": "暴风资源",
        "ffm3u8": "非凡资源", "ffzy": "非凡资源",
        "hnm3u8": "海牛资源", "hnzy": "海牛资源",
        "gsm3u8": "光速资源", "gszy": "光速资源",
        "hym3u8": "红鹰资源", "hyzy": "红鹰资源",
        "xlm3u8": "新浪资源", "xlzy": "新浪资源",
        "dyttym3u8": "电影天堂", "dytty": "电影天堂",
        "jinyingm3u8": "金鹰资源", "jinying": "金鹰资源",
        "subm3u8": "Sub资源", "sub": "Sub资源",
        "jsm3u8": "JS资源", "jszy": "JS资源",
        "1080zykm3u8": "1080资源", "1080zyk": "1080资源",
        "ukm3u8": "UK资源", "ukzy": "UK资源",
        "snm3u8": "SN资源", "snzy": "SN资源",
        "wjm3u8": "WJ资源", "wjzy": "WJ资源",
        "sdm3u8": "SD资源", "sdzy": "SD资源",
        "nmm3u8": "NM资源", "nmzy": "NM资源",
        "yym3u8": "YY资源", "yyzy": "YY资源",
        "tym3u8": "TY资源", "tyzy": "TY资源",
        "bdm3u8": "BD资源", "bdzy": "BD资源",
        "kcm3u8": "快车资源", "kczy": "快车资源",
        "okm3u8": "OK资源", "okzy": "OK资源",
        "zuidam3u8": "最大资源", "zuidazy": "最大资源",
        "dbm3u8": "DB资源", "dbzy": "DB资源",
        "mtm3u8": "MT资源", "mtzy": "MT资源",
        "lzm3u8": "量子资源", "lzzy": "量子资源",
        "wolongm3u8": "卧龙资源", "wolongzy": "卧龙资源",
        "tkm3u8": "天空资源", "tkzy": "天空资源",
        "fsm3u8": "飞速资源", "fszy": "飞速资源",
    }

    def _clean_play_from(self, raw_name, index):
        key = raw_name.strip().lower()
        if key in self._SOURCE_MAP:
            return self._SOURCE_MAP[key]
        for k, v in self._SOURCE_MAP.items():
            if key.startswith(k) or k.startswith(key):
                return v
        return f"线路{index}"

    # ==================== 破妄之眼 ====================
    def _fetch_html(self, url):
        self._ensure_domain()
        try:
            import requests
            if self._session is None:
                self._session = requests.Session()
                self._session.headers.update(self.header)
                try:
                    self._session.get(BASE_URL + '/', timeout=10)
                except Exception:
                    pass
            r = self._session.get(url, timeout=15)
            r.encoding = r.apparent_encoding or 'utf-8'
            if r.status_code == 200 and len(r.text) > 300:
                return r.text
        except Exception as e:
            print(f"[DEBUG] requests 失败: {e}")
        try:
            rsp = self.fetch(url, headers=self.header)
            return rsp.text if hasattr(rsp, 'text') else str(rsp)
        except Exception as e:
            print(f"[DEBUG] fetch 失败: {e}")
            return ""

    def _fetch_json(self, url):
        self._ensure_domain()
        try:
            import requests
            if self._session is None:
                self._session = requests.Session()
                self._session.headers.update(self.header)
                try:
                    self._session.get(BASE_URL + '/', timeout=10)
                except Exception:
                    pass
            r = self._session.get(url, timeout=15)
            r.encoding = r.apparent_encoding or 'utf-8'
            return r.json()
        except Exception as e:
            print(f"[DEBUG] JSON 请求失败: {e}")
            return None

    def _clean_html(self, html):
        html = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
        html = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL | re.IGNORECASE)
        html = re.sub(r'<[^>]+>', '', html)
        return html.strip()

    def _clean_title(self, raw):
        if not raw:
            return ""
        t = raw.strip()
        m = re.search(r'《([^》]+)》', t)
        if m:
            return m.group(1).strip()
        for prefix in ['动画片', '动漫', '电视剧', '电影', '综艺片', '综艺',
                       '动作片', '喜剧片', '爱情片', '科幻片', '恐怖片', '剧情片',
                       '国产剧', '香港剧', '韩国剧', '日本剧', '欧美剧',
                       '短剧', '漫剧', '纪录片', '战争片', '微电影']:
            if t.startswith(prefix):
                t = t[len(prefix):].strip()
                break
        t = re.sub(r'[-\s|]*(连载到\d+集|更新到\d+集|第\d+集|已?完结|正片|高清|HD|TC).*$', '', t)
        t = re.sub(r'[-\s|]+.*$', '', t)
        return t.strip() or raw.strip()

    # ==================== 第二秘：斗字秘（首页分类）====================
    def homeContent(self, filter):
        result = {}
        cate = {
            "电影": "17",
            "电视剧": "18",
            "综艺": "20",
            "动漫": "48",
            "短剧": "53",
            "经典": "16",
        }
        result['class'] = [{'type_name': k, 'type_id': v} for k, v in cate.items()]
        return result

    # ==================== 第三秘：皆字秘（列表解析 · 修复图片）====================
    def _parse_videos(self, html):
        """
        【关键修复】图片从 <a> 标签自身提取：
        苹果CMS 的 data-original 是 <a> 标签的属性，不在 <a> 外面。
        结构：<a class="vodlist_thumb lazyload" href="/Movie/xxx.html"
              title="标题" data-original="图片URL">
        """
        videos = []
        seen = set()
        if not html:
            return videos

        # ── 优先提取 mvlist 区域（真正分类列表，避开推荐区） ──
        # 【修复点 1】兼容 class="mvlist" / "mvlist list1" / "xxx mvlist" 等变体
        mvlist_match = re.search(
            r'<div[^>]*class="[^"]*\bmvlist\b[^"]*"[^>]*>(.*?)<div[^>]*class="[^"]*\bclear\b[^"]*"',
            html, re.DOTALL | re.IGNORECASE
        )
        if not mvlist_match:
            mvlist_match = re.search(
                r'<div[^>]*class="[^"]*\bmvlist\b[^"]*"[^>]*>(.*?)<div[^>]*id="foot"',
                html, re.DOTALL | re.IGNORECASE
            )
        # 【修复点 2】新增分页兜底，避免无 <div class="clear"> 时误取整页
        if not mvlist_match:
            mvlist_match = re.search(
                r'<div[^>]*class="[^"]*\bmvlist\b[^"]*"[^>]*>(.*?)<div[^>]*class="[^"]*(?:page|paged|pagination|pagebox)[^"]*"',
                html, re.DOTALL | re.IGNORECASE
            )
        if not mvlist_match:
            mvlist_match = re.search(
                r'<div[^>]*class="[^"]*mainbox_list2[^"]*"[^>]*>(.*?)(?:<div[^>]*class="pagebox|<div[^>]*class="comm_list3|<div[^>]*class="footer)',
                html, re.DOTALL | re.IGNORECASE
            )
        target_html = mvlist_match.group(1) if mvlist_match else html

        for m in re.finditer(r'<a\s+[^>]*href="(/Movie/(\d+)\.html)"[^>]*>', target_html, re.IGNORECASE):
            href, vid = m.group(1), m.group(2)
            if vid in seen:
                continue
            tag = m.group(0)  # 整个 <a> 标签，包含 data-original 等属性
            ctx = target_html[m.end():m.end() + 800]  # <a> 标签后的上下文

            # ── 标题 ──
            title = ""
            tm = re.search(r'title="([^"]*)"', tag)
            if tm:
                title = tm.group(1).strip()

            # ── 【核心修复】图片：优先从 <a> 标签的 data-* 属性找 ──
            pic = ""
            for attr in ['data-original', 'data-src', 'data-echo', 'data-lazy']:
                pm = re.search(rf'{attr}="([^"]+)"', tag, re.IGNORECASE)
                if pm and pm.group(1).strip():
                    pic = pm.group(1).strip()
                    break
            # 兜底：从上下文找 <img>
            if not pic:
                for attr in ['data-original', 'data-src', 'data-echo', 'data-lazy']:
                    pm = re.search(rf'{attr}="([^"]+)"', ctx, re.IGNORECASE)
                    if pm and pm.group(1).strip():
                        pic = pm.group(1).strip()
                        break
            if not pic:
                pm = re.search(r'<img[^>]+src="([^"]+)"', ctx, re.IGNORECASE)
                if pm and pm.group(1).strip():
                    pic = pm.group(1).strip()

            # 补全协议
            if pic:
                if pic.startswith('//'):
                    pic = 'https:' + pic
                elif pic.startswith('/'):
                    pic = BASE_URL + pic

            # ── 备注 ──
            remark = ""
            rm = re.search(r'状态：([^<]+)', ctx)
            if rm:
                remark = rm.group(1).strip()
            if not remark:
                rm = re.search(r'<p[^>]*>([^<]+)</p>', ctx)
                if rm:
                    remark = rm.group(1).strip()
            if not remark:
                rm = re.search(r'class="[^"]*(?:note|text|remark)[^"]*"[^>]*>([^<]+)<', ctx)
                if rm:
                    remark = rm.group(1).strip()

            # 标题兜底
            if not title:
                tm = re.search(r'title="([^"]{2,80})"', ctx)
                if tm:
                    title = tm.group(1).strip()
            if not title:
                tm = re.search(r'>([^<]{2,50})<', ctx)
                if tm:
                    title = tm.group(1).strip()

            if vid and title:
                seen.add(vid)
                videos.append({
                    "vod_id": vid,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": remark,
                })

        return videos

    # ==================== 第四秘：行字秘（首页推荐）====================
    def homeVideoContent(self):
        try:
            api_url = BASE_URL + '/api.php/provide/vod/?ac=list&pg=1'
            data = self._fetch_json(api_url)
            if data and data.get('list'):
                videos = []
                for item in data['list'][:20]:
                    videos.append({
                        "vod_id": str(item.get('vod_id', '')),
                        "vod_name": item.get('vod_name', ''),
                        "vod_pic": item.get('vod_pic', ''),
                        "vod_remarks": item.get('vod_remarks', ''),
                    })
                print(f"[INFO] homeVideoContent 从 API 获取 {len(videos)} 条推荐")
                return {'list': videos}
        except Exception as e:
            print(f"[DEBUG] homeVideoContent API 失败: {e}")
        try:
            html = self._fetch_html(BASE_URL + '/')
            return {'list': self._parse_videos(html)}
        except Exception as e:
            print("homeVideoContent 出错:", e)
            return {'list': []}

    # ==================== 第五秘：破界秘（分类 · 走 HTML）====================
    def categoryContent(self, tid, pg, filter, extend):
        """HTML 解析（API 参数不可靠，弃用）"""
        try:
            if str(pg) == '1':
                url = f"{BASE_URL}/List1/{tid}.html"
            else:
                url = f"{BASE_URL}/List1/{tid}-{pg}.html"
            print(f"[DEBUG] categoryContent URL: {url}")

            html = self._fetch_html(url)
            vlist = self._parse_videos(html)

            # 翻页兜底
            if not vlist and str(pg) != '1':
                fallback = f"{BASE_URL}/List1/{tid}/page/{pg}.html"
                print(f"[DEBUG] 二次回退: {fallback}")
                vlist = self._parse_videos(self._fetch_html(fallback))

            print(f"[DEBUG] 解析到 {len(vlist)} 条")
            return {
                'list': vlist,
                'page': int(pg),
                'pagecount': 9999,
                'limit': 30,
                'total': 999999,
            }
        except Exception as e:
            print("categoryContent 出错:", e)
            return {'list': []}

    # ==================== 苹果CMS 详情 API ====================
    def _fetch_maccms_api(self, vod_id):
        self._ensure_domain()
        api_paths = [
            '/api.php/provide/vod/?ac=detail&ids={id}',
            '/api.php/provide/vod/at/json/?ac=detail&ids={id}',
            '/api.php/provide/vod/at/xml/?ac=detail&ids={id}',
        ]
        for path_tpl in api_paths:
            api_url = BASE_URL + path_tpl.replace('{id}', str(vod_id))
            try:
                import requests
                if self._session is None:
                    self._session = requests.Session()
                    self._session.headers.update(self.header)
                r = self._session.get(api_url, timeout=15)
                r.encoding = r.apparent_encoding or 'utf-8'
                text = r.text.strip()
                if not text or len(text) < 30:
                    continue
                if text.startswith('{'):
                    try:
                        data = json.loads(text)
                        if data.get('code') in (1, '1', 200) and data.get('list'):
                            item = data['list'][0]
                            pf = item.get('vod_play_from', '')
                            pu = item.get('vod_play_url', '')
                            if pf and pu:
                                return pf, pu
                    except json.JSONDecodeError:
                        pass
                if text.startswith('<?xml') or text.startswith('<rss'):
                    m_from = re.search(r'<vod_play_from><!\[CDATA\[([^\]]+)\]\]></vod_play_from>', text)
                    m_url = re.search(r'<vod_play_url><!\[CDATA\[([^\]]+)\]\]></vod_play_url>', text)
                    if m_from and m_url:
                        return m_from.group(1), m_url.group(1)
            except Exception as e:
                print(f"[DEBUG] API 请求异常: {e}")
                continue
        return None, None

    # ==================== 第六秘：兵字秘（详情）====================
    def detailContent(self, array):
        try:
            tid = array[0]
            api_pf, api_pu = self._fetch_maccms_api(tid)

            url = BASE_URL + '/Movie/' + tid + '.html'
            html = self._fetch_html(url)

            title = ""
            if html:
                h1 = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.DOTALL)
                if h1:
                    title = self._clean_title(self._clean_html(h1.group(1)))
                if not title:
                    og = re.search(r'<meta[^>]*property="og:title"[^>]*content="([^"]+)"', html, re.I)
                    if og:
                        title = self._clean_title(og.group(1))
                if not title:
                    t_m = re.search(r'<title>([^<]+)</title>', html)
                    if t_m:
                        title = self._clean_title(t_m.group(1))

            pic = ""
            if html:
                pm = (re.search(r'<img[^>]*data-original="([^"]+)"', html)
                      or re.search(r'<img[^>]*class="[^"]*(?:pic|poster|thumb|cover)[^"]*"[^>]*src="([^"]+)"', html, re.I)
                      or re.search(r'<meta[^>]*property="og:image"[^>]*content="([^"]+)"', html, re.I))
                if pm:
                    pic = pm.group(1).strip()
                    if pic.startswith('//'):
                        pic = 'https:' + pic

            desc = ""
            if html:
                m = re.search(
                    r'<div[^>]*class="[^"]*(?:desc|content|detail-content|vod_content|vod-content)[^"]*"[^>]*>(.*?)</div>',
                    html, re.DOTALL | re.I
                )
                if m:
                    desc = self._clean_html(m.group(1))
                if not desc:
                    m = re.search(r'<meta[^>]*name="description"[^>]*content="([^"]*)"', html, re.I)
                    if m:
                        desc = m.group(1).strip()

            play_from, play_url = [], []

            if api_pf and api_pu:
                raw_from_list = api_pf.split('$$$')
                play_from = [self._clean_play_from(n, i) for i, n in enumerate(raw_from_list, 1)]
                play_url = api_pu.split('$$$')
                total_eps = sum(len(x.split('#')) for x in play_url)
                print(f"[INFO] detailContent 使用 API, 线路={len(play_from)}, 总集数={total_eps}")
            else:
                sources = {}
                if html:
                    for href, vid, src_idx, ep_idx, ep_name in re.findall(
                        r'<a[^>]*href="(/play/(\d+)-(\d+)-(\d+)\.html)"[^>]*>([^<]+)</a>', html
                    ):
                        key = "线路" + src_idx
                        sources.setdefault(key, [])
                        ep_name = self._clean_html(ep_name) or f"第{ep_idx}集"
                        if not any(ep_name == e.split('$')[0] for e in sources[key]):
                            sources[key].append(f"{ep_name}${href}")

                    if not sources:
                        for href, ep_name in re.findall(r'<a[^>]*href="(/play/[^"]+\.html)"[^>]*>([^<]+)</a>', html):
                            sid_m = re.search(r'/play/\d+-(\d+)-\d+\.html', href)
                            key = "线路" + (sid_m.group(1) if sid_m else "1")
                            sources.setdefault(key, [])
                            ep_name = self._clean_html(ep_name) or "正片"
                            sources[key].append(f"{ep_name}${href}")

                if not sources:
                    sources["默认"] = [f"正片$/Movie/{tid}.html"]

                for src_name, eps in sources.items():
                    play_from.append(src_name)
                    play_url.append('#'.join(eps))

            vod = {
                "vod_id": tid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_content": desc,
                "vod_play_from": '$$$'.join(play_from),
                "vod_play_url": '$$$'.join(play_url),
            }
            return {'list': [vod]}
        except Exception as e:
            print("detailContent 出错:", e)
            return {'list': []}

    # ==================== 第七秘：探查秘（搜索）====================
    def searchContent(self, key, quick, pg="1"):
        self._ensure_domain()
        try:
            html = ""
            try:
                import requests
                if self._session is None:
                    self._session = requests.Session()
                    self._session.headers.update(self.header)
                    try:
                        self._session.get(BASE_URL + '/', timeout=10)
                    except Exception:
                        pass
                post_url = BASE_URL + '/Search/-------------.html'
                r = self._session.post(post_url, data={'wd': key}, timeout=15)
                r.encoding = r.apparent_encoding or 'utf-8'
                html = r.text
            except Exception as e:
                print(f"[DEBUG] search POST 失败: {e}")

            if not html or len(html) < 500:
                html = self._fetch_html(BASE_URL + '/Search/' + quote(key) + '/-------------.html')

            vlist = self._parse_videos(html)
            print(f"[DEBUG] searchContent 解析到 {len(vlist)} 条")
            return {'list': vlist, 'page': int(pg), 'pagecount': 1}
        except Exception as e:
            print("searchContent 出错:", e)
            return {'list': []}

    # ==================== 第八秘：破阵秘（播放）====================
    def playerContent(self, flag, id, vipFlags):
        try:
            if id and (id.endswith('.m3u8') or id.endswith('.mp4')):
                return {"parse": 0, "url": id, "header": self.header}

            if id and '/Movie/' in id and not id.startswith('http'):
                detail_html = self._fetch_html(BASE_URL + id)
                play_m = re.search(r'href="(/play/[^"]+\.html)"', detail_html)
                if play_m:
                    id = play_m.group(1)
                else:
                    return {"parse": 1, "url": BASE_URL + id, "header": self.header}

            url = id if id.startswith('http') else BASE_URL + id
            html = self._fetch_html(url)

            if not html:
                return {"parse": 1, "url": url, "header": self.header}

            m = re.search(r'var\s+player_aaaa\s*=\s*(\{.*?\})\s*;', html, re.S)
            if m:
                try:
                    data = json.loads(m.group(1))
                    encrypt = data.get('encrypt', 0)
                    raw_url = data.get('url', '')
                    if encrypt == 1 and raw_url:
                        raw_url = self._decode_maccms_url(raw_url)
                    real = raw_url.replace('\\/', '/')
                    if real.startswith('//'):
                        real = 'https:' + real
                    elif real.startswith('/'):
                        real = BASE_URL + real
                    if any(x in real.lower() for x in ['.m3u8', '.mp4', '.flv', '.mkv', '.ts']):
                        return {"parse": 0, "url": real, "header": self.header}
                    if real and real.startswith('http'):
                        return {"parse": 1, "url": real, "header": self.header}
                except json.JSONDecodeError:
                    pass

            m = re.search(r'MacPlayer\.PlayUrl\s*=\s*["\']([^"\']+)["\']', html)
            if m:
                real = m.group(1).replace('\\/', '/')
                if real.startswith('//'):
                    real = 'https:' + real
                pf = 0 if any(x in real.lower() for x in ['.m3u8', '.mp4', '.flv']) else 1
                return {"parse": pf, "url": real, "header": self.header}

            iframe = re.search(r'<iframe[^>]*src="([^"]*)"', html)
            if iframe:
                real = iframe.group(1)
                if real.startswith('//'):
                    real = 'https:' + real
                pf = 0 if any(x in real.lower() for x in ['.m3u8', '.mp4', '.flv']) else 1
                return {"parse": pf, "url": real, "header": self.header}

            for pat in [r'["\'](https?:\\?/\\?/[^"\']+\.m3u8[^"\']*)["\']',
                        r'["\'](https?:\\?/\\?/[^"\']+\.mp4[^"\']*)["\']']:
                m = re.search(pat, html)
                if m:
                    real = m.group(1).replace('\\/', '/')
                    return {"parse": 0, "url": real, "header": self.header}

            return {"parse": 1, "url": url, "header": self.header}
        except Exception as e:
            print("playerContent 出错:", e)
            return {"parse": 1, "url": id, "header": self.header}

    def _decode_maccms_url(self, raw):
        import base64
        try:
            pad = 4 - len(raw) % 4
            if pad != 4:
                raw += '=' * pad
            decoded = base64.b64decode(raw).decode('utf-8', 'ignore')
            if 'http' in decoded:
                return decoded
        except Exception:
            pass
        try:
            decoded = bytes.fromhex(raw).decode('utf-8', 'ignore')
            if 'http' in decoded:
                return decoded
        except Exception:
            pass
        return raw

    config = {"player": {}, "filter": {}}