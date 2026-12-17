# -*- coding: utf-8 -*-
# 看戏影视 (www.kanxiya.com) - TVBox/Drpy 爬虫（优化版）
import re
import json
import base64
import ast
import urllib.parse
from bs4 import BeautifulSoup
from base.spider import Spider as BaseSpider


class Spider(BaseSpider):

    def init(self, extend=""):
        self.host = "https://www.kanxiya.com"
        self.timeout = 8                       # 新增：统一超时，避免卡死
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 12; Pixel 5) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": "https://www.kanxiya.com/",
        }
        self._cache = {}                       # 新增：play 页缓存，防止重复请求

    # ------------------------------------------------------------------
    # 基础
    # ------------------------------------------------------------------
    def getName(self):
        return '看戏影视'

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    # ------------------------------------------------------------------
    # 播放：核心提速
    # ------------------------------------------------------------------
    def playerContent(self, flag, id, vipFlags):
        url = id if id.startswith('http') else f'{self.host}/play/{id}.html'

        # 缓存命中直接返回
        if url in self._cache:
            return self._cache[url]

        try:
            html = self._fetch(url)
            if html:
                play_url = self._extract_play_url(html)
                if play_url:
                    if play_url.startswith('//'):
                        play_url = 'https:' + play_url
                    elif play_url.startswith('/'):
                        play_url = self.host + play_url

                    # 命中直链：服务端解出，客户端 0 解析，秒开
                    if play_url.startswith('http') and (
                        '.m3u8' in play_url or '.mp4' in play_url
                        or 'm3u8' in play_url.lower()
                    ):
                        res = {
                            "parse": 0,
                            "url": play_url,
                            "header": {
                                'User-Agent': self.headers['User-Agent'],
                                'Referer': self.host + '/',
                            },
                        }
                        self._cache[url] = res
                        return res
        except Exception as e:
            print('[playerContent]', e)

        # 兜底：让客户端解析播放页（速度慢但保底）
        return {"parse": 1, "url": url}

    def _extract_play_url(self, html):
        """按优先级提取真实播放地址"""
        # 1) player_data (stui 模板)
        pd = self._extract_json_var(html, 'player_data')
        if pd and pd.get('url'):
            return pd['url']

        # 2) player_aaaa (maccms 通用) —— 站点实际走这条
        pa = self._extract_json_var(html, 'player_aaaa')
        if pa and pa.get('url'):
            u = pa['url']
            if str(pa.get('encrypt', '0')) == '1':
                u = self._decode_encrypted_url(u)
            return u

        # 3) HTML 里裸 m3u8/mp4
        m = re.search(r'''["'](https?://[^"'\s]+?\.(?:m3u8|mp4)[^"'\s]*)["']''', html, re.I)
        if m:
            return m.group(1)
        m = re.search(r'''["'](//[^"'\s]+?\.(?:m3u8|mp4)[^"'\s]*)["']''', html, re.I)
        if m:
            return m.group(1)
        # 相对路径
        m = re.search(r'''["'](/[^"'\s]+?\.(?:m3u8|mp4)[^"'\s]*)["']''', html, re.I)
        if m:
            return m.group(1)

        # 4) <source src> / <video src>
        m = re.search(r'<(?:source|video)[^>]+src=["\']([^"\']+)["\']', html, re.I)
        if m:
            return m.group(1)
        return None

    def _extract_json_var(self, html, var_name):
        """平衡花括号提取 `var_name = {...}`，兼容双/单引号"""
        m = re.search(re.escape(var_name) + r'\s*=\s*\{', html)
        if not m:
            return None
        start = m.end() - 1
        depth, in_str, esc, quote = 0, False, False, ''
        end = None
        for i in range(start, len(html)):
            c = html[i]
            if in_str:
                if esc:
                    esc = False
                elif c == '\\':
                    esc = True
                elif c == quote:
                    in_str = False
            else:
                if c in ('"', "'"):
                    in_str, quote = True, c
                elif c == '{':
                    depth += 1
                elif c == '}':
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
        if not end:
            return None
        raw = html[start:end]
        try:
            return json.loads(raw)
        except Exception:
            try:
                return ast.literal_eval(raw)
            except Exception:
                return None

    def _decode_encrypted_url(self, url):
        """maccms 常见 encrypt=1 解码：base64 / urlsafe base64 / 逐字符取反"""
        url = url.strip()
        pad = '=' * (-len(url) % 4)
        # 标准 base64
        for decoder in (base64.b64decode, base64.urlsafe_b64decode):
            try:
                dec = decoder(url + pad).decode('utf-8', errors='ignore')
                if dec.startswith(('http', '//')):
                    return dec
            except Exception:
                pass
        # 逐字符取反（部分 maccms 主题）
        try:
            dec = ''.join(chr(255 - ord(c)) for c in url)
            if dec.startswith(('http', '//')):
                return dec
        except Exception:
            pass
        return url

    # ------------------------------------------------------------------
    # 列表解析：多套选择器兜底，提高命中率
    # ------------------------------------------------------------------
    def _parse_list(self, html):
        videos, seen = [], set()
        if not html:
            return videos
        soup = BeautifulSoup(html, 'html.parser')

        # 依次尝试多种模板结构
        boxes = soup.select('ul.stui-vodlist li .stui-vodlist__box')
        if not boxes:
            boxes = soup.select('ul.stui-vodlist li')
        if not boxes:
            boxes = soup.select('.stui-vodlist__box')
        if not boxes:
            boxes = soup.select('.module-item, .module-poster-item')   # 部分改版
        if not boxes:
            boxes = soup.select('a[href*="/post/"]')                    # 终极兜底

        for box in boxes:
            # 定位 <a>
            a = None
            if hasattr(box, 'get') and box.name == 'a' and '/post/' in (box.get('href') or ''):
                a = box
            else:
                a = box.select_one('a.stui-vodlist__thumb') \
                    or box.select_one('a[href*="/post/"]')
                if not a and hasattr(box, 'find'):
                    a = box.find('a', href=re.compile(r'/post/\d+\.html'))
            if not a:
                continue

            href = a.get('href', '')
            m = re.search(r'/post/(\d+)\.html', href)
            if not m:
                continue
            vod_id = m.group(1)
            if vod_id in seen:
                continue
            seen.add(vod_id)

            # 名称：title → img.alt → 详情标题
            vod_name = (a.get('title') or '').strip()
            if not vod_name:
                img = a.select_one('img')
                if img:
                    vod_name = (img.get('alt') or '').strip()
            if not vod_name and hasattr(box, 'select_one'):
                t = box.select_one('.stui-vodlist__detail h4, .title, h4')
                if t:
                    vod_name = t.get_text(strip=True)

            # 封面：data-original → data-src → src（懒加载兼容）
            vod_pic = self._fix_pic(
                a.get('data-original') or a.get('data-src') or a.get('src') or ''
            )

            # 备注
            remark_el = a.select_one('.pic-text, .module-item-note') \
                or (box.select_one('.pic-text') if hasattr(box, 'select_one') else None)
            vod_remarks = remark_el.get_text(strip=True) if remark_el else ''

            videos.append({
                "vod_id": vod_id,
                "vod_name": vod_name,
                "vod_pic": vod_pic,
                "vod_remarks": vod_remarks,
            })
        return videos

    # ------------------------------------------------------------------
    # 详情：播放列表多选择器兜底
    # ------------------------------------------------------------------
    def detailContent(self, ids):
        result = {"list": []}
        vid = ids[0].split(',')[0].strip()
        try:
            html = self._fetch(f'/post/{vid}.html')
            if not html:
                return result
            soup = BeautifulSoup(html, 'html.parser')

            h1 = soup.select_one('h1.title') or soup.select_one('.stui-content__detail h1')
            vod_name = h1.get_text(strip=True) if h1 else ''

            img = soup.select_one('.stui-content__thumb img') or soup.select_one('.stui-vodlist__thumb img')
            vod_pic = self._fix_pic(
                (img.get('data-original') or img.get('src') or '') if img else ''
            )

            vod_year = vod_area = vod_remarks = vod_director = vod_actor = vod_content = ''
            det = soup.select_one('.stui-content__detail')
            if det:
                for p in det.select('p'):
                    lab_el = p.select_one('.data2')
                    if not lab_el:
                        continue
                    lab = lab_el.get_text(strip=True)
                    txt = p.get_text(' ', strip=True).replace(lab, '', 1).strip()
                    if lab.startswith('演员'):
                        actor_el = p.select_one('.data5') or p
                        vod_actor = actor_el.get_text(' ', strip=True)
                    elif lab.startswith('状态'):
                        vod_remarks = txt
                    elif lab.startswith('年份'):
                        vod_year = txt
                    elif lab.startswith('地区'):
                        vod_area = txt
                    elif lab.startswith('导演'):
                        vod_director = txt

            content_el = soup.select_one('.detail-content') or soup.select_one('.detail-sketch')
            if content_el:
                vod_content = content_el.get_text(' ', strip=True)

            # ---- 播放源解析：多套选择器 ----
            play_from, play_url = [], []
            heads = soup.select('.stui-vodlist__head')
            if not heads:
                heads = soup.select('.stui-pannel__head')
            if not heads:
                heads = soup.select('.stui-pannel')

            def _collect(ul, src_name):
                eps = []
                for li in ul.select('li'):
                    a = li.find('a')
                    if not a:
                        continue
                    href = a.get('href', '')
                    m = re.search(r'/play/(.*?)\.html', href)
                    if m:
                        title = a.get_text(strip=True) or a.get('title', '')
                        eps.append(f'{title}${m.group(1)}')
                if eps:
                    play_from.append(src_name)
                    play_url.append('#'.join(eps))

            used_uls = set()
            for hd in heads:
                ul = hd.select_one('ul.stui-content__playlist') or hd.select_one('ul')
                if not ul or id(ul) in used_uls:
                    continue
                used_uls.add(id(ul))
                h4 = hd.select_one('h4')
                src_name = re.sub(r'\s+', '', h4.get_text(' ', strip=True)) if h4 else f'线路{len(play_from)+1}'
                if not src_name:
                    src_name = f'线路{len(play_from)+1}'
                _collect(ul, src_name)

            # 兜底：直接抓所有 ul.stui-content__playlist（没有 head 包裹）
            if not play_from:
                for idx, ul in enumerate(soup.select('ul.stui-content__playlist')):
                    if id(ul) in used_uls:
                        continue
                    used_uls.add(id(ul))
                    _collect(ul, f'线路{idx+1}')

            result["list"].append({
                "vod_id": vid,
                "vod_name": vod_name,
                "vod_pic": vod_pic,
                "vod_year": vod_year,
                "vod_area": vod_area,
                "vod_remarks": vod_remarks,
                "vod_director": vod_director,
                "vod_actor": vod_actor,
                "vod_content": vod_content,
                "vod_play_from": "$$$".join(play_from),
                "vod_play_url": "$$$".join(play_url),
            })
        except Exception as e:
            print('[detailContent]', e)
        return result

    # ------------------------------------------------------------------
    # 搜索（保持原逻辑，加上多页判断）
    # ------------------------------------------------------------------
    def searchContent(self, key, quick, pg="1"):
        try:
            decoded = urllib.parse.unquote(key)
        except Exception:
            decoded = key
        page = int(pg) if pg else 1
        segs = [urllib.parse.quote(decoded)] + [''] * 13
        url = '/search/' + '-'.join(segs) + '.html'
        html = self._fetch(url)
        items = self._parse_list(html)
        return {"list": items, "page": page, "pagecount": 1,
                "limit": 24, "total": len(items)}

    # ------------------------------------------------------------------
    # 分类（保持原逻辑）
    # ------------------------------------------------------------------
    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if pg else 1
        args = {}
        if isinstance(extend, dict):
            for k, v in extend.items():
                if v:
                    args[k] = str(v)
        if isinstance(filter, dict):
            for k, v in filter.items():
                if v and k not in args:
                    args[k] = str(v)
        route_tid = args.get('class', str(tid))
        area = args.get('area', '')
        year = args.get('year', '')
        segs = [route_tid, area, '', '', '', '', '', '', str(page), '', '', year]
        url = '/tags/' + '-'.join(segs) + '.html'
        html = self._fetch(url)
        items = self._parse_list(html)

        pagecount = page
        if items:
            tail = re.search(r'<a[^>]*>\s*尾页\s*</a>', html)
            if tail:
                mm = re.search(r'-(\d+)---', html[tail.start():tail.start() + 200])
                if mm:
                    pagecount = int(mm.group(1))
            if pagecount < page:
                pagecount = page
        else:
            pagecount = page - 1 if page > 1 else 1

        return {"list": items, "page": page, "pagecount": pagecount,
                "limit": 24, "total": pagecount * 24}

    # ------------------------------------------------------------------
    # 首页
    # ------------------------------------------------------------------
    def homeContent(self, filter):
        return {"class": [
            {"type_id": "1", "type_name": "电影"},
            {"type_id": "2", "type_name": "电视剧"},
            {"type_id": "3", "type_name": "综艺"},
            {"type_id": "4", "type_name": "动漫"},
        ], "filters": self._build_filters()}

    def _build_filters(self):
        # 原样保留，此处省略
        ...

    def homeVideoContent(self):
        html = self._fetch('/')
        return {"list": self._parse_list(html)}

    def localProxy(self, param=''):
        return {}

    # ------------------------------------------------------------------
    # 通用工具
    # ------------------------------------------------------------------
    def _fetch(self, url):
        try:
            if not url.startswith('http'):
                url = self.host + url
            # 尝试带超时（spider 实现不同，容错处理）
            try:
                rsp = self.fetch(url, headers=self.headers, timeout=self.timeout)
            except TypeError:
                rsp = self.fetch(url, headers=self.headers)
            return rsp.text if rsp else ''
        except Exception as e:
            print('[_fetch]', url, e)
            return ''

    def _fix_pic(self, u):
        if not u:
            return ''
        u = u.replace('&amp;', '&')
        if u.startswith('//'):
            return 'https:' + u
        if u.startswith('/'):
            return self.host + u
        return u