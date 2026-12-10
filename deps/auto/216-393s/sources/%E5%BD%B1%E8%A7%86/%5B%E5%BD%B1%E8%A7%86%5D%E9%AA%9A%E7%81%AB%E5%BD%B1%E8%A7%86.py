# -*- coding: utf-8 -*-

import re
import sys
from urllib.parse import urlparse, quote
import base64
from pyquery import PyQuery as pq
sys.path.append('..')
from base.spider import Spider


class Spider(Spider):

    headers = {
        'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'sec-ch-ua': '"Not/A)Brand";v="8", "Chromium";v="130", "Google Chrome";v="130"',
        'sec-ch-ua-platform': '"Android"',
        'user-agent': 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
    }

    # ---------- 生命周期 ----------

    def init(self, extend=""):
        self._host = None
        self.host = self.gethost()
        self.headers.update({'referer': f'{self.host}/'})

    def getName(self):
        return "骚火影视"

    def isVideoFormat(self, url):
        return bool(url and ('.m3u8' in url or '.mp4' in url))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self._host = None

    # ---------- 首页 ----------

    def homeContent(self, filter):
        data = self.getpq()
        result = {}
        classes = []
        filters = {
            "1": {"name": "类型", "key": "tid", "value": [
                {"n": "喜剧", "v": 6}, {"n": "爱情", "v": 7}, {"n": "恐怖", "v": 8},
                {"n": "动作", "v": 9}, {"n": "科幻", "v": 10}, {"n": "战争", "v": 11},
                {"n": "犯罪", "v": 12}, {"n": "动画", "v": 13}, {"n": "奇幻", "v": 14},
                {"n": "剧情", "v": 15}, {"n": "冒险", "v": 16}, {"n": "悬疑", "v": 17},
                {"n": "惊悚", "v": 18}, {"n": "其它", "v": 19}]},
            "2": {"name": "类型", "key": "tid", "value": [
                {"n": "大陆剧", "v": 20}, {"n": "港剧", "v": 21}, {"n": "韩剧", "v": 22},
                {"n": "美剧", "v": 23}, {"n": "日剧", "v": 24}, {"n": "英剧", "v": 25},
                {"n": "台剧", "v": 26}, {"n": "其它", "v": 27}]}
        }
        for k in data('.top_bar.clearfix a').items():
            j = k.attr('href')
            if j and 'list' in j:
                m = re.search(r'\d+', j)
                if m:
                    classes.append({
                        'type_name': k.text(),
                        'type_id': m.group(0)
                    })
        result['class'] = classes
        result['filters'] = filters
        result['list'] = self.getlist(data('.grid_box ul li'))
        return result

    def homeVideoContent(self):
        pass

    # ---------- 分类 ----------

    def categoryContent(self, tid, pg, filter, extend):
        tid2 = tid
        if extend:
            tid2 = extend.get('tid', tid) or tid
        data = self.getpq(f"/list/{tid2}-{pg}.html")
        result = {
            'list': self.getlist(data('.grid_box ul li')),
            'page': pg,
            'pagecount': 9999,
            'limit': 90,
            'total': 999999,
        }
        return result

    # ---------- 详情 ----------

    def detailContent(self, ids):
        data = self.getpq(ids[0])
        vod = {
            'vod_id': ids[0],
            'vod_name': data('h1.v_title a').text() or data('h1').text(),
            'vod_remarks': data('.grid_box.v_info_box p').text(),
            'vod_content': data('.p_txt.show_part').text().split('\n')[0],
        }

        n = list(data('.play_from ul li').items())
        p = list(data('ul.play_list li').items())

        ns, ps = [], []
        for i, j in enumerate(n):
            if i >= len(p):
                break
            ns.append(j.text())
            eps = list(p[i]('a').items())
            if not eps:
                continue
            # 智能判断是否需要倒序：仅当首集号大于末集号时才反转
            if len(eps) > 1:
                try:
                    first_num = int(re.search(r'\d+', eps[0].text()).group(0))
                    last_num = int(re.search(r'\d+', eps[-1].text()).group(0))
                    if first_num > last_num:
                        eps = eps[::-1]
                except Exception:
                    pass
            ps.append('#'.join([
                f"{k.text()}${k.attr('href')}" for k in eps if k.attr('href')
            ]))

        if ns and ps:
            vod['vod_play_from'] = '$$$'.join(ns)
            vod['vod_play_url'] = '$$$'.join(ps)
        return {'list': [vod]}

    # ---------- 搜索 ----------

    def searchContent(self, key, quick, pg="1"):
        path = f"/s----------.html?wd={quote(key)}"
        if str(pg) != "1":
            path += f"&page={pg}"
        data = self.getpq(path)
        return {'list': self.getlist(data('.grid_box ul li'))}

    # ---------- 播放 ----------

    def playerContent(self, flag, id, vipFlags):
        phd = {
            'User-Agent': 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
            'sec-ch-ua-platform': '"Android"',
            'sec-ch-ua': '"Not/A)Brand";v="8", "Chromium";v="130", "Google Chrome";v="130"',
            'sec-fetch-dest': 'video',
            'referer': f'{self.host}/',
            'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
        }

        play_url = id if id.startswith('http') else f"{self.host}{id}"

        try:
            # 1. 拉取骚火播放页
            data = self.getpq(id)

            # 2. 定位 iframe（多选择器兜底）
            el = data('section[style*="padding-top"] iframe')
            if not el:
                el = data('iframe[src]')
            surl = el.eq(0).attr('src')
            if not surl:
                raise Exception('iframe not found')

            # 3. 补全协议（// 开头；/ 开头；相对路径）
            surl = self._abspath(surl, play_url)

            # 4. 请求 iframe 页面 —— 关键：referer 设为骚火播放页
            ifr_headers = dict(self.headers)
            ifr_headers['referer'] = play_url
            ifr_headers['sec-fetch-dest'] = 'iframe'
            ifr_headers['sec-fetch-mode'] = 'navigate'
            ifr_headers['sec-fetch-site'] = 'cross-site'

            resp = self.fetch(surl, headers=ifr_headers, timeout=10)
            html = resp.text
            if isinstance(html, bytes):
                html = html.decode('utf-8', errors='ignore')

            parsed_url = urlparse(surl)
            durl = f"{parsed_url.scheme}://{parsed_url.netloc}"

            # 5. 兜底：页面里若已直接出现 m3u8 就返回
            m = re.search(r'https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*', html)
            if m:
                return {'parse': 0, 'url': m.group(0), 'header': phd}

            # 6. 拼接所有 script（新播放器参数分散在多个 script 中）
            doc = pq(html)
            scripts = doc('body script')
            if not scripts:
                scripts = doc('script')
            sd = '\n'.join([(s.html() or '') for s in scripts.items()])
            if not sd:
                raise Exception('script empty')

            jdata = self.extract_values(sd)
            if not jdata.get('url') or not jdata.get('key'):
                raise Exception(f'extract failed: {jdata}')
            jdata['key'] = self.hhh(jdata['key'])

            # 7. 调用 api.php —— referer 必须是 iframe 页
            api_headers = {
                'accept': 'application/json, text/javascript, */*; q=0.01',
                'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'cache-control': 'no-cache',
                'content-type': 'application/x-www-form-urlencoded; charset=UTF-8',
                'dnt': '1',
                'origin': durl,
                'pragma': 'no-cache',
                'referer': surl,
                'sec-ch-ua': '"Not/A)Brand";v="8", "Chromium";v="130", "Google Chrome";v="130"',
                'sec-ch-ua-mobile': '?1',
                'sec-ch-ua-platform': '"Android"',
                'sec-fetch-dest': 'empty',
                'sec-fetch-mode': 'cors',
                'sec-fetch-site': 'same-origin',
                'user-agent': 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
                'x-requested-with': 'XMLHttpRequest',
            }
            jjb = self.post(f"{durl}/api.php", headers=api_headers, data=jdata, timeout=10).json()

            # 8. 兼容多种返回结构
            url = None
            if isinstance(jjb, dict):
                if isinstance(jjb.get('url'), str):
                    url = jjb.get('url')
                elif isinstance(jjb.get('data'), str):
                    url = jjb.get('data')
                elif isinstance(jjb.get('data'), dict):
                    url = jjb['data'].get('url')
            if not url:
                raise Exception(f'api empty: {jjb}')

            return {'parse': 0, 'url': url, 'header': phd}

        except Exception as e:
            try:
                self.log(f"hhplayer 解析失败: {e}")
            except Exception:
                pass
            # 回退：交给系统嗅探器
            return {'parse': 1, 'url': play_url, 'header': phd}

    def localProxy(self, param):
        pass

    def liveContent(self, url):
        pass

    # ---------- 内部工具 ----------

    def gethost(self):
        """获取可用域名，带缓存"""
        if self._host:
            return self._host
        try:
            data = pq(self.fetch("http://shapp.us", headers=self.headers, timeout=10).text)
            hosts = []
            for i in data('.content-top ul li').items():
                h = i('a').attr('href')
                if h:
                    hosts.append(h.rstrip('/'))
            for h in hosts:
                try:
                    r = self.fetch(h, headers=self.headers, timeout=5)
                    if r.status_code == 200:
                        self._host = h
                        return h
                except Exception:
                    continue
            if hosts:
                self._host = hosts[0]
                return self._host
        except Exception as e:
            try:
                self.log(f"gethost error: {e}")
            except Exception:
                pass
        return ""

    @staticmethod
    def _abspath(url, base):
        """把相对地址补全为绝对地址"""
        if not url:
            return url
        if url.startswith('http://') or url.startswith('https://'):
            return url
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('/'):
            p = urlparse(base)
            return f"{p.scheme}://{p.netloc}{url}"
        return base.rstrip('/') + '/' + url

    def extract_values(self, text):
        """提取播放器脚本中的变量（兼容单双引号）"""
        def find(pattern):
            m = re.search(pattern, text)
            return m.group(1) if m else None

        return {
            "url":  find(r'var\s+url\s*=\s*["\']([^"\']+)["\']'),
            "t":    find(r'var\s+t\s*=\s*["\']([^"\']+)["\']'),
            "key":  find(r'var\s+key\s*=\s*hhh\(\s*["\']([^"\']+)["\']\s*\)'),
            "act":  find(r'var\s+act\s*=\s*["\']([^"\']+)["\']'),
            "play": find(r'var\s+play\s*=\s*["\']([^"\']+)["\']'),
        }

    def getlist(self, data):
        videos = []
        for i in data.items():
            a = i('a')
            href = a.attr('href')
            if not href:
                continue
            img = i('a img')
            if not img:
                continue
            name = a.attr('title') or a.text()
            if not name:
                continue
            videos.append({
                'vod_id': href,
                'vod_name': name,
                'vod_pic': img.attr('data-original') or img.attr('src') or '',
                'vod_remarks': i('.v_note').text(),
            })
        return videos

    def getpq(self, path=''):
        url = f"{self.host}{path}" if path else self.host
        try:
            resp = self.fetch(url, headers=self.headers, timeout=10)
            text = resp.text
            if isinstance(text, bytes):
                text = text.decode('utf-8', errors='ignore')
            return pq(text)
        except Exception as e:
            try:
                self.log(f"getpq error: {url} {e}")
            except Exception:
                print(f"getpq error: {url} {e}")
            return pq("<html></html>")

    def hhh(self, t):
        """key 解码（base64 + 词表替换）"""
        ee = {
            "0Oo0o0O0": "a", "1O0bO001": "b", "2OoCcO2": "c", "3O0dO0O3": "d",
            "4OoEeO4": "e", "5O0fO0O5": "f", "6OoGgO6": "g", "7O0hO0O7": "h",
            "8OoIiO8": "i", "9O0jO0O9": "j", "0OoKkO0": "k", "1O0lO0O1": "l",
            "2OoMmO2": "m", "3O0nO0O3": "n", "4OoOoO4": "o", "5O0pO0O5": "p",
            "6OoQqO6": "q", "7O0rO0O7": "r", "8OoSsO8": "s", "9O0tO0O9": "t",
            "0OoUuO0": "u", "1O0vO0O1": "v", "2OoWwO2": "w", "3O0xO0O3": "x",
            "4OoYyO4": "y", "5O0zO0O5": "z", "0OoAAO0": "A", "1O0BBO1": "B",
            "2OoCCO2": "C", "3O0DDO3": "D", "4OoEEO4": "E", "5O0FFO5": "F",
            "6OoGGO6": "G", "7O0HHO7": "H", "8OoIIO8": "I", "9O0JJO9": "J",
            "0OoKKO0": "K", "1O0LLO1": "L", "2OoMMO2": "M", "3O0NNO3": "N",
            "4OoOOO4": "O", "5O0PPO5": "P", "6OoQQO6": "Q", "7O0RRO7": "R",
            "8OoSSO8": "S", "9O0TTO9": "T", "0OoUO0": "U", "1O0VVO1": "V",
            "2OoWWO2": "W", "3O0XXO3": "X", "4OoYYO4": "Y", "5O0ZZO5": "Z"
        }
        n = ""
        try:
            o = base64.b64decode(t).decode('utf-8', errors='replace')
        except Exception:
            return t

        i = 0
        # 按 key 长度倒序匹配，避免短 key 抢占长 key 的前缀
        keys_sorted = sorted(ee.keys(), key=len, reverse=True)
        L = len(o)
        while i < L:
            matched = False
            for key in keys_sorted:
                kl = len(key)
                if o[i:i + kl] == key:
                    n += ee[key]
                    i += kl
                    matched = True
                    break
            if not matched:
                n += o[i]
                i += 1
        return n