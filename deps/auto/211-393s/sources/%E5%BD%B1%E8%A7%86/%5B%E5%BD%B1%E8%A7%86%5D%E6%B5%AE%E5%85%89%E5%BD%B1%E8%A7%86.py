# coding=utf-8
"""
目标站: 浮光影视 (juyifan.com)
模板: 影视 HTML 静态解析
站点类型: 综合影视内容站（多线路播放，token 藏在 data-video-token / data-player-token）
优化:
  1. 优先解析 data-video-token（真实 m3u8），避免拿到 iframe 代理页
  2. 从 data-player-token 的 url= 参数兜底提取真实 m3u8
  3. Referer 使用 CDN 白名单域名 jisuzyjx.com，提高命中率
  4. 详情页并发解析所有集的真实 m3u8，播放时零等待
  5. 两级缓存（内存 + 播放页 URL 映射），失败重试
"""

import sys
import re
import base64
import json
import urllib.parse
import concurrent.futures
import time

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):
    def init(self, extend=""):
        self.site_url = "https://juyifan.com"
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                          '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,'
                      'image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': self.site_url + '/',
        }
        self.default_pic = 'https://pic.rmb.bdstatic.com/bjh/user/default.png'

        # CDN 白名单（播放请求必须带这个 Referer，否则 403）
        self.cdn_referer = 'https://jisuzyjx.com/'

        # 播放缓存：play_page_url -> final_m3u8
        self._play_cache = {}
        # 反向缓存：m3u8 -> True（避免重复包裹）
        self._url_cache = {}
        # 并发线程数
        self._max_workers = 10
        # 播放页解析超时
        self._play_timeout = 10

        # 分类
        self.categories = {
            'dianyingad': '电影',
            'dianshig': '电视剧',
            'zongyig': '综艺',
            'dongmang': '动漫',
            'juchangg': 'AI剧场',
            'duanjug': '短剧',
            'yingshih': '影视解说',
        }
        self.filters = {
            'dianyingad': [
                {'key': 'genre', 'name': '类型', 'value': [
                    {'n': '全部', 'v': ''},
                    {'n': '动作片', 'v': 'dongzuog'}, {'n': '喜剧片', 'v': 'xijug'},
                    {'n': '爱情片', 'v': 'aiqingg'}, {'n': '科幻片', 'v': 'kehuang'},
                    {'n': '恐怖片', 'v': 'kongbug'}, {'n': '剧情片', 'v': 'juqingq'},
                    {'n': '战争片', 'v': 'zhanzhengg'}, {'n': '悬疑片', 'v': 'xuanyig'},
                    {'n': '犯罪片', 'v': 'fanzuig'}, {'n': '惊悚片', 'v': 'jingsongg'},
                    {'n': '奇幻片', 'v': 'qihuang'}, {'n': '冒险片', 'v': 'maoxiang'},
                    {'n': '灾难片', 'v': 'zainang'}, {'n': '武侠片', 'v': 'wuxiag'},
                    {'n': '古装片', 'v': 'guzhuangn'}, {'n': '动画电影', 'v': 'donghuan'},
                    {'n': '动画片', 'v': 'donghuao'}, {'n': '纪录片', 'v': 'jilug'},
                    {'n': '短片', 'v': 'duanpiang'}, {'n': '西部片', 'v': 'xibug'},
                    {'n': '历史片', 'v': 'lishig'}, {'n': '家庭片', 'v': 'jiatingg'},
                    {'n': '邵氏电影', 'v': 'shaoshig'}, {'n': '4K电影', 'v': 'dianyingae'},
                    {'n': 'Netflix电影', 'v': 'dianyingaf'}, {'n': '伦理片', 'v': 'lunlin'},
                ]},
            ],
            'dianshig': [
                {'key': 'genre', 'name': '地区', 'value': [
                    {'n': '全部', 'v': ''},
                    {'n': '国产剧', 'v': 'guochann'}, {'n': '香港剧', 'v': 'xianggangg'},
                    {'n': '台湾剧', 'v': 'taiwang'}, {'n': '韩国剧', 'v': 'hanguoo'},
                    {'n': '日本剧', 'v': 'ribenv'}, {'n': '欧美剧', 'v': 'oumeiu'},
                    {'n': '泰国剧', 'v': 'taiguog'}, {'n': '海外剧', 'v': 'haiwain'},
                    {'n': 'Netflix自制剧', 'v': 'zizhig'},
                ]},
            ],
            'zongyig': [
                {'key': 'genre', 'name': '地区', 'value': [
                    {'n': '全部', 'v': ''},
                    {'n': '大陆综艺', 'v': 'dalug'}, {'n': '港台综艺', 'v': 'gangtaiv'},
                    {'n': '日韩综艺', 'v': 'rihang'}, {'n': '欧美综艺', 'v': 'oumeiv'},
                ]},
            ],
            'dongmang': [
                {'key': 'genre', 'name': '地区', 'value': [
                    {'n': '全部', 'v': ''},
                    {'n': '国产动漫', 'v': 'guochano'}, {'n': '日本动漫', 'v': 'ribenw'},
                    {'n': '欧美动漫', 'v': 'oumeiw'}, {'n': '港台动漫', 'v': 'gangtaiw'},
                    {'n': '海外动漫', 'v': 'haiwaio'}, {'n': '里番动漫', 'v': 'lifang'},
                ]},
            ],
            'juchangg': [
                {'key': 'genre', 'name': '类型', 'value': [
                    {'n': '全部', 'v': ''},
                    {'n': '有声动漫', 'v': 'youshengg'}, {'n': '漫剧', 'v': 'manjun'},
                    {'n': 'AI漫剧', 'v': 'manjuo'},
                ]},
            ],
            'duanjug': [
                {'key': 'genre', 'name': '类型', 'value': [
                    {'n': '全部', 'v': ''},
                    {'n': '现代都市', 'v': 'xiandaig'}, {'n': '女频恋爱', 'v': 'nvping'},
                    {'n': '反转爽剧', 'v': 'fanzhuang'}, {'n': '古装仙侠', 'v': 'guzhuango'},
                    {'n': '年代穿越', 'v': 'niandaig'}, {'n': '脑洞悬疑', 'v': 'naodongg'},
                    {'n': '成长逆袭', 'v': 'chengzhangh'}, {'n': '战神', 'v': 'zhanshenh'},
                    {'n': '豪门', 'v': 'haomenh'}, {'n': '擦边短剧', 'v': 'cabianh'},
                ]},
            ],
            'yingshih': [
                {'key': 'genre', 'name': '类型', 'value': [
                    {'n': '全部', 'v': ''},
                    {'n': '电影解说', 'v': 'dianyingag'}, {'n': '预告解说', 'v': 'yugaor'},
                    {'n': '预告片', 'v': 'yugaos'}, {'n': '剧情介绍', 'v': 'juqingr'},
                ]},
            ],
        }

    # ==================================================================
    # 基础工具
    # ==================================================================
    def _fetch(self, url, timeout=None, referer=None):
        if timeout is None:
            timeout = 10
        headers = dict(self.headers)
        if referer:
            headers['Referer'] = referer
        resp = None
        try:
            resp = self.fetch(url, headers=headers, timeout=timeout)
        except TypeError:
            try:
                resp = self.fetch(url, headers=headers)
            except Exception:
                return ''
        except Exception:
            return ''

        if resp is None:
            return ''
        if isinstance(resp, str):
            return resp
        if isinstance(resp, bytes):
            return resp.decode('utf-8', errors='ignore')
        if hasattr(resp, 'text'):
            return resp.text
        return str(resp)

    def _parse_extend(self, extend):
        if extend is None:
            return {}
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str):
            extend = extend.strip()
            if not extend:
                return {}
            try:
                return json.loads(extend)
            except Exception:
                return {}
        return {}

    def _normalize_tid(self, tid):
        tid = str(tid).strip() if tid else ''
        if tid in self.categories.values():
            for k, v in self.categories.items():
                if v == tid:
                    return k
        return tid

    def _parse_cards(self, html):
        videos = []
        if not html:
            return videos
        cards = re.findall(
            r'<article\b[^>]*class="wu-poster-card"[^>]*>(.*?)</article>',
            html, re.DOTALL
        )
        for card in cards:
            m_id = re.search(r'href="/watch/([^"/]+)\.html"', card)
            if not m_id:
                continue
            vid = m_id.group(1)
            if any(v['vod_id'] == vid for v in videos):
                continue
            m_name = re.search(r'<h3[^>]*>.*?<a[^>]*>(.*?)</a>.*?</h3>', card, re.DOTALL)
            name = re.sub(r'<[^>]+>', '', m_name.group(1)).strip() if m_name else ''
            pic = ''
            m_pic = re.search(r'data-cover-src="(/cdn-uploads/[^"]+)"', card)
            if m_pic:
                pic = self.site_url + m_pic.group(1)
            else:
                m_pic2 = re.search(r'src="(/cdn-uploads/[^"]+)"', card)
                if m_pic2:
                    pic = self.site_url + m_pic2.group(1)
            m_remark = re.search(r'<p>(.*?)</p>', card, re.DOTALL)
            remark = re.sub(r'<[^>]+>', '', m_remark.group(1)).strip() if m_remark else ''
            videos.append({
                'vod_id': vid,
                'vod_name': name,
                'vod_pic': pic if pic else self.default_pic,
                'vod_remarks': remark,
            })
        return videos

    # ==================================================================
    # 首页 / 分类 / 搜索
    # ==================================================================
    def homeContent(self, filter):
        html = self._fetch(self.site_url + '/')
        videos = self._parse_cards(html)[:30]
        classes = [{'type_id': k, 'type_name': v} for k, v in self.categories.items()]
        filters = {k: v for k, v in self.filters.items()}
        return {'class': classes, 'list': videos, 'filters': filters}

    def homeVideoContent(self):
        html = self._fetch(self.site_url + '/')
        return {'list': self._parse_cards(html)[:30]}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = int(float(pg)) if pg else 1
        except Exception:
            page = 1
        page = max(1, page)

        tid = self._normalize_tid(tid)
        ext = self._parse_extend(extend)
        genre = ext.get('genre', '') or ext.get('class', '')
        if genre and isinstance(genre, str):
            genre = genre.strip()

        path = '/watch/' + tid
        if genre:
            path += '/' + genre
        if page > 1:
            path += '?page=' + str(page)

        html = self._fetch(self.site_url + path)
        videos = self._parse_cards(html)

        has_next = False
        pag_match = re.search(r'<nav[^>]*class="pagination"[^>]*>(.*?)</nav>',
                              html, re.DOTALL | re.I)
        if pag_match:
            if re.search(r'<a[^>]*href="([^"]*)"[^>]*>下一页</a>', pag_match.group(1)):
                has_next = True

        pagecount = page + 1 if has_next else page
        return {
            'list': videos, 'page': page, 'pagecount': pagecount,
            'limit': 24, 'total': page * 24 + (1 if has_next else 0),
        }

    def searchContent(self, key, quick, pg='1'):
        try:
            page = int(float(pg)) if pg else 1
        except Exception:
            page = 1
        page = max(1, page)

        url = self.site_url + '/watch/search=' + urllib.parse.quote(key)
        if page > 1:
            url += '?page=' + str(page)
        html = self._fetch(url)
        videos = self._parse_cards(html)

        has_next = False
        pag_match = re.search(r'<nav[^>]*class="pagination"[^>]*>(.*?)</nav>',
                              html, re.DOTALL | re.I)
        if pag_match:
            if re.search(r'<a[^>]*href="([^"]*)"[^>]*>下一页</a>', pag_match.group(1)):
                has_next = True

        pagecount = page + 1 if has_next else page
        return {
            'list': videos, 'page': page, 'pagecount': pagecount,
            'limit': 24, 'total': page * 24 + (1 if has_next else 0),
        }

    # ==================================================================
    # Base64 / m3u8 提取核心（★ 修复重点 ★）
    # ==================================================================
    def _b64_decode(self, s):
        """尝试多种 Base64 解码，返回解码文本或 None"""
        if not s or not isinstance(s, str):
            return None
        s = s.strip()
        if len(s) < 8:
            return None
        # 标准 Base64
        try:
            pad = s + '=' * (-len(s) % 4)
            txt = base64.b64decode(pad).decode('utf-8', errors='ignore').strip()
            if txt:
                return txt
        except Exception:
            pass
        # URL-safe Base64
        try:
            pad = s + '=' * (-len(s) % 4)
            txt = base64.urlsafe_b64decode(pad).decode('utf-8', errors='ignore').strip()
            if txt:
                return txt
        except Exception:
            pass
        return None

    def _extract_m3u8_from_token(self, token):
        """
        从单个 token 提取真实 m3u8：
        1) Base64 解码后若直接是 m3u8 → 返回
        2) 若是 iframe 代理 URL（含 url= 参数）→ 解码参数取真实 m3u8
        """
        if not token:
            return None
        decoded = self._b64_decode(token)
        if not decoded:
            return None

        # 情况 A：直接是 m3u8/mp4
        if re.search(r'\.(m3u8|mp4|mkv|flv|ts)(\?|#|$)', decoded, re.I):
            return decoded

        # 情况 B：是代理 URL，从 url= 参数里解出真实地址
        # 例：https://jisuzyjx.com/play/?url=https%3A%2F%2Fvv.jisuzyv.com%2Fplay%2Fxxx%2Findex.m3u8
        m = re.search(r'[?&]url=([^&"\']+)', decoded)
        if m:
            inner = urllib.parse.unquote(m.group(1))
            if re.search(r'\.(m3u8|mp4|mkv|flv|ts)(\?|#|$)', inner, re.I):
                return inner
        return None

    def _extract_play_url(self, html):
        """
        ★ 核心修复：优先 data-video-token（真实 m3u8），
          fallback data-player-token（从 url= 参数提取）
          最后兜底直接正则抓 m3u8
        """
        if not html:
            return None

        # 1) 优先 video-token（真实 m3u8）
        video_tokens = re.findall(
            r'data-video-token\s*=\s*["\']([^"\']+)["\']',
            html, re.I
        )
        for tok in video_tokens:
            real = self._extract_m3u8_from_token(tok)
            if real:
                return real

        # 2) 再试 player-token（从 url= 参数里提取）
        player_tokens = re.findall(
            r'data-player-token\s*=\s*["\']([^"\']+)["\']',
            html, re.I
        )
        for tok in player_tokens:
            real = self._extract_m3u8_from_token(tok)
            if real:
                return real

        # 3) 兜底：HTML 里直接出现的 m3u8
        m = re.search(r'["\']((?:https?:)?//[^"\']+?\.m3u8[^"\']*)["\']', html, re.I)
        if m:
            return m.group(1)

        return None

    def _play_headers(self):
        """
        ★ CDN 防盗链：Referer 必须用 jisuzyjx.com（代理域名），
          Origin 同理，否则 vv.jisuzyv.com 会 403
        """
        return {
            'User-Agent': self.headers['User-Agent'],
            'Referer': self.cdn_referer,
            'Origin': self.cdn_referer.rstrip('/'),
        }

    # ==================================================================
    # 播放页解析（带缓存 + 重试）
    # ==================================================================
    def _resolve_play_page(self, href, retry=1):
        """访问 /play/xxx.html 提取真实 m3u8（带缓存）"""
        if not href:
            return None
        if href.startswith('http'):
            play_url = href
        elif href.startswith('/'):
            play_url = self.site_url + href
        else:
            return None

        if play_url in self._play_cache:
            return self._play_cache[play_url]

        final = None
        for attempt in range(retry + 1):
            html = self._fetch(play_url, timeout=self._play_timeout)
            final = self._extract_play_url(html)
            if final:
                break
            if attempt < retry:
                time.sleep(0.3)

        self._play_cache[play_url] = final
        return final

    # ==================================================================
    # 详情：并发解析所有集的 m3u8
    # ==================================================================
    def detailContent(self, ids):
        if not ids:
            return {'list': []}
        vid = ids[0]
        url = self.site_url + '/watch/' + vid + '.html'
        html = self._fetch(url)
        if not html:
            return {'list': []}

        # ---------- 元数据 ----------
        m_title = re.search(r'<h1[^>]*itemprop="name"[^>]*>(.*?)</h1>', html, re.DOTALL)
        if not m_title:
            m_title = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.DOTALL)
        title = re.sub(r'<[^>]+>', '', m_title.group(1)).strip() if m_title else ''

        pic = ''
        m_pic = re.search(r'<img class="wu-detail-backdrop" src="(/cdn-uploads/[^"]+)"', html)
        if m_pic:
            pic = self.site_url + m_pic.group(1)
        else:
            m_pic = re.search(r'data-cover-src="(/cdn-uploads/[^"]+)"', html)
            if m_pic:
                pic = self.site_url + m_pic.group(1)

        meta_lines = re.findall(r'<p class="wu-detail-meta"[^>]*>(.*?)</p>', html, re.DOTALL)
        type_name = year = area = director = actor = content = ''
        for line in meta_lines:
            txt = re.sub(r'<[^>]+>', '', line).strip()
            if txt.startswith('导演：'):
                director = txt.replace('导演：', '').strip()
            elif txt.startswith('主演：'):
                actor = txt.replace('主演：', '').strip()
            elif '　/　' in txt or ' / ' in txt:
                parts = [p.strip() for p in re.split(r'[/／]', txt)]
                if len(parts) >= 3:
                    type_name, year, area = parts[0], parts[1], parts[2]

        m_summary = re.search(r'<p class="wu-detail-summary"[^>]*>(.*?)</p>', html, re.DOTALL)
        if m_summary:
            content = re.sub(r'<[^>]+>', '', m_summary.group(1)).strip()

        # ---------- 选集 ----------
        ep_infos = []
        m_ep_div = re.search(r'<div class="wu-episode-list"[^>]*>(.*?)</div>', html, re.DOTALL)
        if m_ep_div:
            eps = re.findall(r'<a[^>]*href="(/play/[^"]+)"[^>]*>(.*?)</a>',
                             m_ep_div.group(1), re.DOTALL)
            for href, txt in eps:
                ep_name = re.sub(r'<[^>]+>', '', txt).strip()
                if ep_name and href:
                    ep_infos.append((ep_name, href))

        if not ep_infos:
            m_play = re.search(r'<a[^>]*href="(/play/[^"]+)"[^>]*>(立即播放|正片)</a>',
                               html, re.DOTALL)
            if m_play:
                ep_infos.append(('正片', m_play.group(1)))

        # ★ 关键修复：并发解析的是 /play/xxx.html，不是详情页
        resolved = [None] * len(ep_infos)
        if ep_infos:
            workers = min(self._max_workers, max(2, len(ep_infos)))
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
                futs = {
                    ex.submit(self._resolve_play_page, href, 1): idx
                    for idx, (_, href) in enumerate(ep_infos)
                }
                for fut in concurrent.futures.as_completed(futs):
                    idx = futs[fut]
                    try:
                        resolved[idx] = fut.result()
                    except Exception:
                        resolved[idx] = None

        # ---------- 组装 vod_play_url ----------
        ep_list = []
        for idx, (ep_name, href) in enumerate(ep_infos):
            real = resolved[idx]
            if real:
                # 直链 → 播放时零等待
                ep_list.append(f'{ep_name}${real}')
            else:
                # 回退到播放页 URL，playerContent 现场再解析
                ep_list.append(f'{ep_name}${href}')

        if not ep_list:
            ep_list.append('正片$' + url)

        result = [{
            'vod_id': vid,
            'vod_name': title,
            'vod_pic': pic if pic else self.default_pic,
            'vod_content': content,
            'vod_actor': actor,
            'vod_director': director,
            'vod_year': year,
            'vod_area': area,
            'vod_type': type_name,
            'vod_play_from': '浮光影视',
            'vod_play_url': '#'.join(ep_list),
        }]
        return {'list': result}

    # ==================================================================
    # 播放
    # ==================================================================
    def playerContent(self, flag, id, vipFlags):
        try:
            if not id:
                return {'parse': 1, 'url': '', 'header': self.headers}
            raw_id = id.strip()

            # 1) 已是 m3u8/mp4 直链（detail 并发解析后的正常路径）
            if raw_id.startswith('http') and re.search(
                    r'\.(m3u8|mp4|mkv|flv|ts)(\?|#|$)', raw_id, re.I):
                return {
                    'parse': 0, 'url': raw_id,
                    'header': self._play_headers(), 'playUrl': ''
                }

            # 2) 纯 Base64 token
            if not raw_id.startswith('http') and not raw_id.startswith('/'):
                decoded = self._extract_m3u8_from_token(raw_id)
                if decoded:
                    return {
                        'parse': 0, 'url': decoded,
                        'header': self._play_headers(), 'playUrl': ''
                    }

            # 3) 播放页 URL → 缓存 → 现场解析
            if raw_id.startswith('http'):
                play_url = raw_id
            elif raw_id.startswith('/'):
                play_url = self.site_url + raw_id
            else:
                play_url = self.site_url + '/play/' + raw_id

            if play_url in self._play_cache:
                cached = self._play_cache[play_url]
                if cached:
                    return {
                        'parse': 0, 'url': cached,
                        'header': self._play_headers(), 'playUrl': ''
                    }

            html = self._fetch(play_url, timeout=self._play_timeout)
            final = self._extract_play_url(html)
            if final:
                self._play_cache[play_url] = final
                return {
                    'parse': 0, 'url': final,
                    'header': self._play_headers(), 'playUrl': ''
                }

            # 4) 兜底：交给内核嗅探
            return {'parse': 1, 'url': play_url, 'header': self.headers, 'playUrl': ''}
        except Exception as e:
            print(f"playerContent error: {e}")
            return {'parse': 1, 'url': id, 'header': self.headers}