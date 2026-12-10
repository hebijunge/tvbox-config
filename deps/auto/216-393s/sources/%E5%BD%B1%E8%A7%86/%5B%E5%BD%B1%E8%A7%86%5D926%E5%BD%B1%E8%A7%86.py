# -*- coding: utf-8 -*-
# !/usr/bin/python
import requests
import base64
import random
import re
import json
import sys
import time as _t
import urllib.parse
import ssl
import urllib3
import hashlib
from html import unescape
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.ssl_ import create_urllib3_context
from concurrent.futures import ThreadPoolExecutor, as_completed

urllib3.disable_warnings()
sys.path.append('..')
from base.spider import Spider

# ── 缓存时长（秒）──
HOME_TTL        = 300
FILTER_TTL      = 900
CAT_TTL         = 60
DETAIL_TTL      = 180
SEARCH_TTL      = 60
PLAY_TTL        = 120
URL_CACHE_TTL   = 30
PLAYERCFG_TTL   = 1800
LRC_TTL         = 1800

LRC_URL = 'https://8877.kstore.space/jar/yy/%E4%B8%B0.txt'

# ── 全局后台线程池（懒加载）──
_BG_POOL = None

def _bg_pool():
    global _BG_POOL
    if _BG_POOL is None:
        _BG_POOL = ThreadPoolExecutor(max_workers=3)
    return _BG_POOL


def _bs(html):
    """优先 lxml（快 5-10x），无则回退 html.parser"""
    try:
        return BeautifulSoup(html, 'lxml')
    except Exception:
        return BeautifulSoup(html, 'html.parser')


def _fetch_lrc(url):
    """独立函数，供线程池调用"""
    try:
        r = requests.get(url, timeout=2)
        if r.status_code != 200:
            return None
        txt = (r.text or '').strip()
        if not txt:
            return None
        return base64.b64decode(txt).decode('utf-8')
    except Exception:
        return None


class TLSAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        ciphers = (
            'ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256:'
            'ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384:'
            'ECDHE-ECDSA-CHACHA20-POLY1305:ECDHE-RSA-CHACHA20-POLY1305:'
            'DHE-RSA-AES128-GCM-SHA256:DHE-RSA-AES256-GCM-SHA384'
        )
        context = create_urllib3_context(ciphers=ciphers)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        kwargs['ssl_context'] = context
        return super(TLSAdapter, self).init_poolmanager(*args, **kwargs)


class Spider(Spider):

    def __init__(self):
        super(Spider, self).__init__()
        self.session = requests.Session()
        self.session.verify = False
        self.session.mount('https://', TLSAdapter())
        self.host = "https://www.926dy.com"
        self.timeout = 10
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': f'{self.host}/',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate',
        }
        self._filters_cache = {}
        self._home_cache = {'ts': 0, 'list': []}
        self._url_cache = {}
        self._cat_cache = {}
        self._detail_cache = {}
        self._search_cache = {}
        self._play_cache = {}
        self._playerconfig_cache = {'ts': 0, 'text': ''}
        self._lrc_cache = {'ts': 0, 'text': ''}

    def getName(self):
        return "免费影院"

    def init(self, extend):
        pass

    # ================================================================== #
    # ★ 统一请求入口（带 URL 缓存）
    # ================================================================== #
    def _req(self, url, method='GET', data=None, timeout=None,
             use_cache=True, ttl=URL_CACHE_TTL):
        now = _t.time()
        if use_cache:
            c = self._url_cache.get(url)
            if c and now - c[0] < ttl:
                return c[1]
        try:
            t = timeout or self.timeout
            if method == 'POST':
                r = self.session.post(url, data=data, headers=self.headers, timeout=t)
            else:
                r = self.session.get(url, headers=self.headers, timeout=t)
            if r.status_code != 200:
                return None
            r.encoding = 'utf-8'
            text = r.text
            if use_cache:
                if len(self._url_cache) > 200:
                    old = sorted(self._url_cache.items(), key=lambda x: x[1][0])
                    for k, _ in old[:len(old) // 5]:
                        del self._url_cache[k]
                self._url_cache[url] = (now, text)
            return text
        except Exception as e:
            print(f"[请求] {url} 失败: {e}")
            return None

    # ================================================================== #
    # 首页推荐
    # ================================================================== #
    def homeVideoContent(self):
        now = _t.time()
        if self._home_cache['list'] and now - self._home_cache['ts'] < HOME_TTL:
            return {'list': self._home_cache['list']}

        videos = []
        html = self._req(self.host + '/', timeout=8)
        if html:
            videos = self._parse_items(html)
            print(f"[首页] 共解析 {len(videos)} 条")

        if not videos:
            with ThreadPoolExecutor(max_workers=3) as ex:
                futures = {
                    ex.submit(self._req, f"{self.host}/type/{cid}.html", timeout=6): cid
                    for cid in ('1', '2', '4')
                }
                for fut in as_completed(futures):
                    cid = futures[fut]
                    try:
                        h2 = fut.result()
                        if h2:
                            v2 = self._parse_items(h2)
                            if v2:
                                print(f"[首页] 兜底抓 type/{cid} 得到 {len(v2)} 条")
                                videos = v2
                                break
                    except Exception:
                        continue

        seen = set()
        dedup = []
        for v in videos:
            if v['vod_id'] in seen:
                continue
            seen.add(v['vod_id'])
            dedup.append(v)
        videos = dedup[:60]

        if videos:
            self._home_cache = {'ts': now, 'list': videos}
        return {'list': videos}

    # ================================================================== #
    # 列表项解析
    # ================================================================== #
    def _parse_items(self, html):
        soup = _bs(html)
        videos = []
        seen = set()

        items = soup.select('li.item')
        if not items:
            for sel in (
                'ul.list-unstyled li', '.module-list-item', '.module-item',
                '.public-list-box', '.stui-vodlist__box', '.video-item',
                '.index-list li', '.pic-list li',
            ):
                items = soup.select(sel)
                if items:
                    break

        for item in items:
            a_tag = (
                item.select_one('a.thumb[href]')
                or item.select_one('a[href*="/detail/"]')
                or item.select_one('a[href*="/post/"]')
                or item.select_one('a[href*="/vod/"]')
            )
            if not a_tag:
                a_tag = item.select_one('a[href]')
            if not a_tag:
                continue

            link = a_tag.get('href', '').strip()
            if not link or link in seen:
                continue
            if not re.search(r'/\d+\.html$', link) and \
               not re.search(r'/(detail|post|vod)/', link):
                continue
            seen.add(link)

            pic = ''
            img_tag = item.select_one('img')
            if img_tag:
                for attr in ('data-original', 'data-src', 'data-echo',
                             'data-lazy-src', 'src'):
                    v = (img_tag.get(attr) or '').strip()
                    if v and 'loading' not in v.lower() and 'blank' not in v.lower():
                        pic = v
                        break

            title = ''
            title_tag = (
                item.select_one('.subject a') or item.select_one('.title a')
                or item.select_one('.name a') or item.select_one('h3 a')
                or item.select_one('.vod-name') or item.select_one('a[title]')
            )
            if title_tag:
                title = title_tag.get('title', '') or title_tag.get_text(strip=True)
            if not title:
                title = a_tag.get('title', '') or a_tag.get_text(strip=True)
            title = unescape(title).strip()
            if not title or len(title) > 80:
                continue

            note = ''
            for sel in ('.state', '.note', '.pic-text', '.remarks',
                        '.module-item-note', '.list-item-note'):
                t = item.select_one(sel)
                if t:
                    note = unescape(t.get_text(strip=True))
                    break

            videos.append({
                "vod_id": link, "vod_name": title,
                "vod_pic": pic, "vod_remarks": note,
            })
        return videos

    # ================================================================== #
    # 筛选组解析
    # ================================================================== #
    def _fetch_filters(self, cid):
        if cid in self._filters_cache:
            return self._filters_cache[cid]
        filters = []
        try:
            url = f"{self.host}/type/{cid}.html"
            text = self._req(url, timeout=6, use_cache=True, ttl=FILTER_TTL)
            if not text:
                self._filters_cache[cid] = []
                return []
            soup = _bs(text)
            group_map = {
                'hd-nav-class': ('class', '剧情'),
                'hd-nav-area':  ('area', '地区'),
                'hd-nav-year':  ('year', '年份'),
                'hd-nav-sort':  ('order', '排序'),
            }
            for cls_name, (key, group_name) in group_map.items():
                container = soup.select_one(f'.{cls_name}')
                if not container:
                    continue
                options = []
                seen_vals = set()
                for a in container.select('.nav-tabs a[href]'):
                    name = a.get_text(strip=True)
                    href = a.get('href', '')
                    if not name or not href:
                        continue
                    m = re.search(rf'/sort/{cid}/(.+?)\.html', href)
                    if not m:
                        continue
                    fragment = m.group(1)
                    if fragment in seen_vals:
                        continue
                    seen_vals.add(fragment)
                    options.append({'n': name, 'v': fragment})
                if len(options) >= 2:
                    filters.append({'key': key, 'name': group_name, 'value': options})
        except Exception as e:
            print(f"[筛选] 分类 {cid} 抓取失败: {e}")
        self._filters_cache[cid] = filters
        return filters

    # ================================================================== #
    # 首页
    # ================================================================== #
    def homeContent(self, filter):
        classes = [
            {"type_id": "1", "type_name": "电影"},
            {"type_id": "2", "type_name": "连续剧"},
            {"type_id": "3", "type_name": "综艺"},
            {"type_id": "4", "type_name": "动漫"},
            {"type_id": "34", "type_name": "短剧"},
        ]
        filters = {}
        if filter:
            missing = [c['type_id'] for c in classes
                       if c['type_id'] not in self._filters_cache]
            if missing:
                try:
                    with ThreadPoolExecutor(max_workers=len(missing)) as ex:
                        futures = {ex.submit(self._fetch_filters, tid): tid
                                   for tid in missing}
                        for fut in as_completed(futures):
                            tid = futures[fut]
                            try:
                                filters[tid] = fut.result()
                            except Exception:
                                filters[tid] = []
                except Exception as e:
                    print(f"[筛选] 并发抓取失败: {e}")
                    for tid in missing:
                        filters[tid] = []
            for c in classes:
                tid = c['type_id']
                if tid not in filters:
                    filters[tid] = self._filters_cache.get(tid, [])
        return {"class": classes, "filters": filters}

    # ================================================================== #
    # 分类
    # ================================================================== #
    def categoryContent(self, cid, pg, filter, ext):
        page = int(pg) if pg else 1
        ext = ext or {}
        fragments = []
        for key in ('class', 'area', 'year', 'order'):
            v = ext.get(key, '')
            if v:
                fragments.append(v.strip('/'))

        if fragments:
            path = '/'.join(fragments)
            base_url = f"{self.host}/sort/{cid}/{path}.html"
        else:
            base_url = f"{self.host}/type/{cid}.html" if page == 1 \
                       else f"{self.host}/type/{cid}-{page}.html"

        if page > 1 and fragments:
            url = base_url + (f"&page={page}" if '?' in base_url else f"?page={page}")
        else:
            url = base_url

        cache_key = (str(cid), page, tuple(fragments))
        now = _t.time()
        cached = self._cat_cache.get(cache_key)
        if cached and now - cached[0] < CAT_TTL:
            return cached[1]

        html = self._req(url, timeout=8)
        if not html:
            return {'list': [], 'page': page, 'pagecount': 1, 'limit': 0, 'total': 0}
        videos = self._parse_items(html)
        page_count = self._get_page_count(html, cid)
        result = {
            'list': videos, 'page': page, 'pagecount': page_count,
            'limit': len(videos), 'total': page_count * len(videos),
        }
        if len(self._cat_cache) > 100:
            self._cat_cache.clear()
        self._cat_cache[cache_key] = (now, result)
        return result

    def _get_page_count(self, html, cid):
        soup = _bs(html)
        page_nums = []
        for a in soup.select('a[href*="page="]'):
            m = re.search(r'page=(\d+)', a.get('href', ''))
            if m:
                page_nums.append(int(m.group(1)))
        for a in soup.select('a[href*="/type/"]'):
            m = re.search(rf'/type/{cid}-(\d+)\.html', a.get('href', ''))
            if m:
                page_nums.append(int(m.group(1)))
        if page_nums:
            return max(page_nums)
        matches = re.findall(rf'/type/{cid}-(\d+)\.html', html)
        if matches:
            return max(int(m) for m in matches)
        return 20

    # ================================================================== #
    # ★ 详情（lxml 提速 + 预取第一集）
    # ================================================================== #
    def detailContent(self, ids):
        did = ids[0]
        now = _t.time()
        cached = self._detail_cache.get(did)
        if cached and now - cached[0] < DETAIL_TTL:
            return cached[1]

        url = self.host + did if did.startswith("/") else f"{self.host}/post/{did}.html"
        html = self._req(url, timeout=8)
        if not html:
            return {'list': []}

        # lxml 解析，线路/集数多时比 html.parser 快 5-10x
        soup = _bs(html)

        name, state, actor, director, year, content, area = "", "", "", "", "", "", ""

        title_tag = soup.select_one('h1') or soup.select_one('.subject a')
        if title_tag:
            name = title_tag.text.strip()

        img_tag = soup.select_one('img[data-original]')
        pic = img_tag.get('data-original', '') if img_tag else ''

        info_items = soup.select('.info p, .movie-info p, .detail-info p')
        for p in info_items:
            text = p.text.strip()
            if '导演' in text:
                director = text.replace('导演:', '').replace('导演', '').strip()
            elif '主演' in text:
                actor = text.replace('主演:', '').replace('主演', '').strip()
            elif '年份' in text or '年代' in text:
                year = text.replace('年份:', '').replace('年代:', '').strip()
            elif '地区' in text:
                area = text.replace('地区:', '').strip()

        intro_tag = soup.select_one('.intro, .content, .detail-content')
        if intro_tag:
            content = intro_tag.text.strip()

        # ── 线路解析（lxml 下 select 开销小；每个 box 用 find_all 兜底）──
        play_from, play_url = [], []
        boxes = soup.select('.rb-item')
        for idx, box in enumerate(boxes):
            eps = []
            links = box.select('.episodes-list li a') or box.find_all('a', href=True)
            for a in links:
                href = a.get('href', '')
                title = a.text.strip()
                if href and title:
                    full_url = self.host + href if not href.startswith('http') else href
                    eps.append(f"{title}${full_url}")
            if eps:
                play_from.append(f"{idx + 1}")
                play_url.append('#'.join(eps))

        result = {'list': [{
            "vod_id": did, "vod_name": name, "vod_pic": pic,
            "vod_actor": actor, "vod_director": director,
            "vod_content": content, "vod_remarks": state,
            "vod_year": year, "vod_area": area,
            "vod_play_from": '$$$'.join(play_from),
            "vod_play_url": '$$$'.join(play_url),
        }]}

        if len(self._detail_cache) > 100:
            self._detail_cache.clear()
        self._detail_cache[did] = (now, result)

        # ── 后台预取第一条线路第一集（不阻塞详情返回）──
        if play_url:
            try:
                first_ep = play_url[0].split('#')[0]
                first_url = first_ep.rsplit('$', 1)[-1] if '$' in first_ep else first_ep
                _bg_pool().submit(self._prefetch_first_ep, first_url)
            except Exception:
                pass

        return result

    def _prefetch_first_ep(self, first_url):
        """后台预取第一集播放页，结果写入 _play_cache；出错静默"""
        try:
            now = _t.time()
            c = self._play_cache.get(first_url)
            if c and now - c[0] < PLAY_TTL:
                return
            res = self._do_player('', first_url, None)
            if res and res.get('url'):
                if len(self._play_cache) > 100:
                    self._play_cache.clear()
                self._play_cache[first_url] = (_t.time(), res)
        except Exception:
            pass

    # ================================================================== #
    # ★ 播放（raw_decode + timeout=8 + 缓存）
    # ================================================================== #
    def playerContent(self, flag, id, vipFlags):
        cache_key = str(id)
        now = _t.time()
        cached = self._play_cache.get(cache_key)
        if cached and now - cached[0] < PLAY_TTL:
            return cached[1]

        result = self._do_player(flag, id, vipFlags)
        if result and result.get('url'):
            if len(self._play_cache) > 100:
                self._play_cache.clear()
            self._play_cache[cache_key] = (now, result)
        return result

    def _do_player(self, flag, id, vipFlags):
        try:
            html = self._req(id, timeout=8)
            if not html:
                return {'parse': 0, 'url': ''}

            # ── player_aaaa 用 raw_decode，避免大页面回溯 ──
            player_data = None
            m = re.search(r'player_aaaa\s*=\s*', html)
            if m:
                st = html.find('{', m.end())
                if st >= 0:
                    try:
                        player_data, _ = json.JSONDecoder().raw_decode(html[st:])
                    except Exception:
                        player_data = None
            if not player_data:
                return {'parse': 0, 'url': ''}

            durl = player_data.get('url', '')
            encrypt = player_data.get('encrypt', 0)
            from_flag = player_data.get('from', '')

            if encrypt == 1:
                durl = urllib.parse.unquote(durl)
            elif encrypt == 2:
                durl = urllib.parse.unquote(durl)
                durl = base64.b64decode(durl).decode('utf-8')
                durl = urllib.parse.unquote(durl)

            if durl.startswith('http') and ('.m3u8' in durl or '.mp4' in durl):
                return {'parse': 0, 'url': durl}

            # playerconfig.js 缓存 30min
            cfg = self._playerconfig_cache
            if not cfg['text'] or _t.time() - cfg['ts'] > PLAYERCFG_TTL:
                cfg_text = self._req(f"{self.host}/static/js/playerconfig.js",
                                     timeout=6, use_cache=True, ttl=PLAYERCFG_TTL)
                if cfg_text:
                    self._playerconfig_cache = {'ts': _t.time(), 'text': cfg_text}
                    cfg = self._playerconfig_cache

            parse_api = ""
            if from_flag and cfg['text']:
                mm = re.search(rf'"{re.escape(from_flag)}":\{{[^}}]*"parse":"([^"]+)"', cfg['text'])
                if mm:
                    parse_api = mm.group(1).replace('\\/', '/')
            if not parse_api and cfg['text']:
                mm = re.search(r'"parse":"(http[^"]+)"', cfg['text'])
                if mm:
                    parse_api = mm.group(1).replace('\\/', '/')
            if parse_api:
                return {'parse': 1, 'url': parse_api + durl}
            return {'parse': 1, 'url': durl}
        except Exception as e:
            return {'parse': 1, 'url': id}

    # ================================================================== #
    # 搜索
    # ================================================================== #
    def searchContent(self, key, quick, pg="1"):
        try:
            page = int(pg)
        except:
            page = 1
        cache_key = (str(key), page)
        now = _t.time()
        cached = self._search_cache.get(cache_key)
        if cached and now - cached[0] < SEARCH_TTL:
            return cached[1]

        url = f"{self.host}/search/-------------.html"
        html = self._req(url, method='POST', data={'wd': key}, timeout=8)
        if not html:
            return {'list': [], 'page': page, 'pagecount': 1, 'limit': 0, 'total': 0}
        videos = self._parse_items(html)
        result = {
            'list': videos, 'page': page, 'pagecount': 1,
            'limit': len(videos), 'total': len(videos),
        }
        if len(self._search_cache) > 100:
            self._search_cache.clear()
        self._search_cache[cache_key] = (now, result)
        return result

    # ================================================================== #
    # 解密工具（保留）
    # ================================================================== #
    def js_decrypt1(self, data):
        try:
            key = hashlib.md5(b'test').hexdigest()
            dec1 = base64.b64decode(data)
            code = bytearray([dec1[i] ^ ord(key[i % len(key)]) for i in range(len(dec1))])
            return base64.b64decode(code).decode('utf-8')
        except:
            return data

    def js_decrypt2(self, data):
        staticchars = "PXhw7UT1B0a9kQDKZsjIASmOezxYG4CHo5Jyfg2b8FLpEvRr3WtVnlqMidu6cN"
        try:
            dec = base64.b64decode(data).decode('utf-8', errors='ignore')
            return "".join(
                [staticchars[(staticchars.find(dec[i]) + 59) % 62]
                 if staticchars.find(dec[i]) != -1 else dec[i]
                 for i in range(1, len(dec), 3)])
        except:
            return data

    def js_decrypt3(self, data):
        def fix_b64(s):
            return s + '=' * (4 - len(s) % 4) if len(s) % 4 else s
        try:
            parts = data.split('/')
            if len(parts) >= 3:
                arr1 = json.loads(base64.b64decode(fix_b64(parts[0])).decode('utf-8'))
                arr2 = json.loads(base64.b64decode(fix_b64(parts[1])).decode('utf-8'))
                cipher = base64.b64decode(fix_b64('/'.join(parts[2:]))).decode('utf-8', errors='ignore')
                return "".join([arr1[arr2.index(c)] if c in arr2 else c for c in cipher])
        except:
            pass
        return data

    def localProxy(self, param):
        pass


# ====================================================================== #
# 播放 —— LRC 与播放页并发
# ====================================================================== #
_original = Spider.playerContent


def _with_lrc(self, flag, vid, vip_flags):
    # 1) LRC 已缓存：直接走播放
    now = _t.time()
    c = getattr(self, '_lrc_cache', {'ts': 0, 'text': ''})
    if c.get('text') and now - c['ts'] < LRC_TTL:
        result = _original(self, flag, vid, vip_flags)
        if result and result.get('url'):
            result["lrc"] = c['text']
        return result

    # 2) 未缓存：LRC 与播放页并发启动
    lrc_fut = None
    try:
        lrc_fut = _bg_pool().submit(_fetch_lrc, LRC_URL)
    except Exception:
        pass

    result = _original(self, flag, vid, vip_flags)

    if lrc_fut and result and result.get('url'):
        try:
            text = lrc_fut.result(timeout=2)
            if text:
                self._lrc_cache = {'ts': _t.time(), 'text': text}
                result["lrc"] = text
        except Exception:
            pass
    return result


Spider.playerContent = _with_lrc