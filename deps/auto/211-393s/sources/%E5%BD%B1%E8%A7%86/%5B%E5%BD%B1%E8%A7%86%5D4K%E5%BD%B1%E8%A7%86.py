# coding=utf-8
#!/usr/bin/python
import sys
sys.path.append('..')
from base.spider import Spider
import re
import requests
import urllib.parse
import ssl
import base64

ssl._create_default_https_context = ssl._create_unverified_context

try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass


class Spider(Spider):
    def getName(self):
        return "4k影视"

    def init(self, extend=""):
        print("============{0}============".format(extend))
        pass

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    # ---------------- 首页 ----------------
    def homeContent(self, filter):
        result = {}
        cateManual = {
            "电视剧": "tv",
            "电影": "movie",
            "动漫": "anime",
        }
        classes = []
        for k, v in cateManual.items():
            classes.append({'type_name': k, 'type_id': v})
        result['class'] = classes
        if filter:
            result['filters'] = self.config['filter']
        return result

    def homeVideoContent(self):
        return self.categoryContent('tv', '1', False, {})

    # ---------------- 列表 ----------------
    def _parsePage(self, html):
        videos = []
        vod_ids = re.findall(r'data-vod-id="([^"]+)"', html)
        for vid in vod_ids:
            pos = html.find('data-vod-id="%s"' % vid)
            if pos == -1:
                continue
            block = html[pos:pos + 3000]

            title = ''
            tm = re.search(r'<h3[^>]*class="[^"]*truncate[^"]*"[^>]*>([^<]+)</h3>', block)
            if tm:
                title = tm.group(1).strip()

            pic = ''
            pm = re.search(r'data-src="([^"]+)"', block)
            if pm:
                pic = pm.group(1).replace('&amp;', '&')

            remarks = ''
            rm = re.search(r'<span[^>]*class="[^"]*absolute bottom-0[^"]*"[^>]*>([^<]+)</span>', block)
            if rm:
                remarks = rm.group(1).strip()

            if title and vid:
                vid_str = "%s###%s###%s###%s" % (vid, title, pic, remarks)
                videos.append({
                    "vod_id": vid_str,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": remarks
                })
        return videos

    def categoryContent(self, tid, pg, filter, extend):
        result = {}
        videos = []
        try:
            url = 'https://www.4kvm.top/%s' % tid
            if int(pg) > 1:
                url = 'https://www.4kvm.top/%s/page/%s' % (tid, pg)

            rsp = requests.get(url, headers=self.header, timeout=15, verify=False)
            videos = self._parsePage(rsp.text)

            has_next = ('/page/%d' % (int(pg) + 1)) in rsp.text

            limit = len(videos)
            result['page'] = int(pg)
            result['pagecount'] = int(pg) + 1 if has_next else int(pg)
            result['limit'] = limit
            result['total'] = result['pagecount'] * limit if limit > 0 else 0
        except Exception as e:
            print("分类获取失败:", e)

        result['list'] = videos
        return result

    # ---------------- 详情 ----------------
    def detailContent(self, array):
        result = {}
        try:
            parts = array[0].split('###')
            vod_id = parts[0]
            title = parts[1] if len(parts) > 1 else ''
            pic = parts[2] if len(parts) > 2 else ''
            remarks = parts[3] if len(parts) > 3 else ''

            url = 'https://www.4kvm.top/play/%s' % vod_id
            print("获取详情页: %s" % url)
            html = self._get_html(url)

            content = ''
            dm = re.search(r'<meta name="description" content="([^"]*)"', html)
            if dm:
                content = dm.group(1)

            year = ''
            ym = re.search(r'<meta[^>]*keywords="[^"]*,(\d{4}),', html)
            if ym:
                year = ym.group(1)

            type_name = ''
            tm = re.search(r'<meta[^>]*keywords="[^"]*,([^,]+),[^,]*,[^,]*,[^"]*"', html)
            if tm:
                type_name = tm.group(1)

            episodes = self._parseEpisodes(html)
            print("解析到剧集数量: %d" % len(episodes))

            if episodes and len(episodes) > 1:
                play_urls = []
                for ep in episodes:
                    play_urls.append("%s$https://www.4kvm.top%s" % (ep['name'], ep['url']))
                play_url = '#'.join(play_urls)
            elif episodes and len(episodes) == 1:
                play_url = episodes[0]['name'] + '$https://www.4kvm.top' + episodes[0]['url']
            else:
                play_url = title + '$https://www.4kvm.top/play/%s' % vod_id

            vod = {
                "vod_id": array[0],
                "vod_name": title,
                "vod_pic": pic,
                "type_name": type_name,
                "vod_year": year,
                "vod_area": "",
                "vod_remarks": remarks,
                "vod_actor": "",
                "vod_director": "",
                "vod_content": content,
                "vod_play_from": '影视秒播',
                "vod_play_url": play_url,
            }
            result = {'list': [vod]}
        except Exception as e:
            print("详情获取失败:", e)
            import traceback
            traceback.print_exc()
            result = {'list': []}
        return result

    def _parseEpisodes(self, html):
        episodes = []
        try:
            # 方法1：data-episode 属性
            m = re.findall(r'<a[^>]*href="(/play/[^"]+)"[^>]*data-episode="(\d+)"[^>]*>', html, re.I)
            if m:
                for u, n in m:
                    episodes.append({'url': u, 'name': '第%s集' % n})
                episodes.sort(key=lambda x: int(re.search(r'(\d+)', x['name']).group(1)))
                return episodes

            # 方法2：episodeCount + 链接上下文
            ecm = re.search(r'episodeCount:\s*(\d+)', html)
            if ecm:
                play_links = re.findall(r'href="(/play/[^"]+)"[^>]*>', html)
                seen = set()
                for link in play_links:
                    if link in seen:
                        continue
                    pos = html.find('href="%s"' % link)
                    if pos > 0:
                        ctx = html[pos:pos + 200]
                        nums = re.findall(r'(\d+)', ctx)
                        if nums:
                            seen.add(link)
                            episodes.append({'url': link, 'name': '第%s集' % nums[0]})
                if episodes:
                    episodes.sort(key=lambda x: int(re.search(r'(\d+)', x['name']).group(1)))
                    return episodes

            # 方法3：episode-link 类
            m = re.findall(r'<a[^>]*class="[^"]*episode-link[^"]*"[^>]*href="(/play/[^"]+)"[^>]*>.*?(\d+).*?</a>', html, re.I | re.S)
            if m:
                for u, n in m:
                    episodes.append({'url': u, 'name': '第%s集' % n})
                episodes.sort(key=lambda x: int(re.search(r'(\d+)', x['name']).group(1)))
                return episodes

            # 方法4：通用 /play/xxx>数字</a>
            m = re.findall(r'href="(/play/[a-zA-Z0-9]+)"[^>]*>(\d+)</a>', html)
            if m:
                seen = set()
                for u, n in m:
                    if u in seen:
                        continue
                    seen.add(u)
                    episodes.append({'url': u, 'name': '第%s集' % n})
                episodes.sort(key=lambda x: int(re.search(r'(\d+)', x['name']).group(1)))
                return episodes

            # 方法5：苹果CMS /vodplay/xxx-1-1.html
            m = re.findall(r'href="(/vodplay/[^"]+?-(\d+)-\d+\.html)"[^>]*>([^<]*)</a>', html)
            if m:
                for u, n, name in m:
                    episodes.append({'url': u, 'name': name.strip() or ('第%s集' % n)})
                return episodes

            print("未找到任何剧集")
        except Exception as e:
            print("解析剧集失败:", e)
            import traceback
            traceback.print_exc()

        return episodes

    # ---------------- 搜索 ----------------
    def searchContent(self, key, quick, pg=1, category=""):
        result = {'list': [], 'page': 1, 'pagecount': 1, 'limit': 0, 'total': 0}
        key = (key or '').strip()
        if not key:
            return result

        try:
            pg_int = int(pg)
        except Exception:
            pg_int = 1
        result['page'] = pg_int

        q = urllib.parse.quote(key)
        url = 'https://www.4kvm.top/search?q=%s&page=%d' % (q, pg_int)

        try:
            html = self._get_html(url)
        except Exception as e:
            print("搜索请求失败:", e)
            return result

        videos = self._parsePage(html)
        if not videos:
            videos = self._fallback_parse_search(html)

        result['list'] = videos
        result['limit'] = len(videos)
        result['total'] = len(videos)

        has_next = ('/search?q=%s&page=%d' % (q, pg_int + 1) in html) or \
                   ('page=%d' % (pg_int + 1) in html and 'search' in html)
        result['pagecount'] = pg_int + 1 if has_next else pg_int
        return result

    def _fallback_parse_search(self, html):
        videos = []
        for m in re.finditer(r'<a[^>]*href="(/play/[^"]+)"[^>]*>(.*?)</a>', html, re.S):
            play_path = m.group(1)
            inner = m.group(2)

            title = ''
            tm = re.search(r'<h[23][^>]*>(.*?)</h[23]>', inner, re.S) or \
                 re.search(r'title="([^"]+)"', m.group(0))
            if tm:
                title = re.sub(r'<[^>]+>', '', tm.group(1)).strip()

            pic = ''
            pm = re.search(r'data-src="([^"]+)"', inner) or \
                 re.search(r'<img[^>]*src="([^"]+)"', inner)
            if pm:
                pic = pm.group(1).replace('&amp;', '&')

            remark = ''
            rm = re.search(r'<span[^>]*>([^<]{1,20})</span>', inner)
            if rm:
                remark = rm.group(1).strip()

            if title and play_path:
                vid = play_path.split('/')[-1].split('.')[0]
                vid_str = "%s###%s###%s###%s" % (vid, title, pic, remark)
                videos.append({
                    "vod_id": vid_str,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": remark,
                })
            if len(videos) >= 40:
                break
        return videos

    # ---------------- 播放（精修） ----------------
    def playerContent(self, flag, id, vipFlags):
        try:
            raw = (id or '').strip()
            # detailContent 生成的是 "名称$url"，必须拆出来
            if '$' in raw:
                head, tail = raw.rsplit('$', 1)
                url = tail.strip() or head.strip()
            else:
                url = raw

            if not url:
                return self._makeResult('', 1, '')

            # 1) 本身是直链：立即播放（parse=0 自动起播）
            if self._isVideoUrl(url):
                print("直链播放: %s" % url)
                return self._makeResult(url, 0, url)

            # 2) 请求播放页，解析直链
            html = ''
            if url.startswith(('http://', 'https://')):
                try:
                    html = self._get_html(url)
                except Exception as e:
                    print("播放页请求失败:", e)

            vurl = self._parsePlayUrl(html)
            if vurl:
                print("解析到播放地址: %s" % vurl)
                return self._makeResult(vurl, 0, url)

            # 3) 兜底嗅探
            print("未解析到直链，降级嗅探: %s" % url)
            return self._makeResult(url, 1, url)
        except Exception as e:
            print("playerContent异常:", e)
            return self._makeResult(id or '', 1, '')

    def _makeResult(self, url, parse, referer=''):
        """统一返回结构：parse=0 直链 → 播放器立即自动播放；auto=1 兼容支持自动连播的播放器"""
        return {
            'parse': parse,
            'playUrl': '',
            'url': url,
            'header': self.playHeader(referer),
            'auto': '1',
        }

    def playHeader(self, referer=''):
        """按 referer 域名动态生成 Header，精确绕过防盗链"""
        h = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                          'AppleWebKit/537.36 (KHTML, like Gecko) '
                          'Chrome/117.0.0.0 Safari/537.36',
            'Accept': '*/*',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'identity;q=1, gzip;q=0.5, *;q=0',
        }
        if referer:
            h['Referer'] = referer
            try:
                p = urllib.parse.urlparse(referer)
                h['Origin'] = '%s://%s' % (p.scheme, p.netloc) if p.scheme else 'https://www.4kvm.top'
            except Exception:
                h['Origin'] = 'https://www.4kvm.top'
        else:
            h['Referer'] = 'https://www.4kvm.top/'
            h['Origin'] = 'https://www.4kvm.top'
        return h

    def _isVideoUrl(self, u):
        return bool(u) and bool(re.search(r'\.(m3u8|mp4|flv|ts|mkv)(\?|#|&|$)', u, re.I))

    def _absUrl(self, u, base='https://www.4kvm.top'):
        if not u:
            return ''
        u = u.replace('\\/', '/').replace('&amp;', '&').replace('\\u0026', '&').strip()
        if not u or u.lower().startswith(('javascript:', 'about:', 'data:', 'blob:')):
            return ''
        if u.startswith('//'):
            return 'https:' + u
        if u.lower().startswith(('http://', 'https://')):
            return u
        if u.startswith('/'):
            return base + u
        return base + '/' + u

    def _parsePlayUrl(self, html, depth=0):
        """从播放页解析真实视频直链，多种策略；失败返回空"""
        if not html or depth > 2:
            return ''
        text = html.replace('\\/', '/').replace('\\u0026', '&')

        # 策略1：苹果CMS player_aaaa / player_xxx 配置
        for m in re.finditer(r'player_[a-zA-Z0-9_]+\s*=\s*(\{[^}]+\})', text, re.S):
            block = m.group(1)
            um = re.search(r'["\']url["\']\s*:\s*["\']([^"\']+)["\']', block)
            if um:
                u = self._absUrl(um.group(1))
                if self._isVideoUrl(u):
                    return u

        # 策略2：通用直链
        pats = [
            r'["\']((?:https?:)?//[^"\']+?\.m3u8[^"\']*)["\']',
            r'["\']((?:https?:)?//[^"\']+?\.mp4[^"\']*)["\']',
            r'["\']((?:https?:)?//[^"\']+?\.flv[^"\']*)["\']',
            r'["\']((?:https?:)?//[^"\']+?\.m3u8\?[^"\']*)["\']',
            r'url\s*[:=]\s*["\']([^"\']+)["\']',
            r'<source[^>]+src=["\']([^"\']+)["\']',
            r'<video[^>]+src=["\']([^"\']+)["\']',
        ]
        for p in pats:
            for mm in re.finditer(p, text, re.I):
                u = self._absUrl(mm.group(1))
                if self._isVideoUrl(u):
                    return u

        # 策略3：base64 编码的地址
        for b in re.finditer(r'["\']([A-Za-z0-9+/=]{40,})["\']', text):
            try:
                d = base64.b64decode(b.group(1)).decode('utf-8', 'ignore')
                if d.startswith('http') and self._isVideoUrl(d):
                    return d
            except Exception:
                pass

        # 策略4：iframe 深入一层
        im = re.search(r'<iframe[^>]+src=["\']([^"\']+)["\']', text, re.I)
        if im:
            iu = self._absUrl(im.group(1))
            if iu:
                try:
                    r2 = requests.get(iu, headers=self.header, timeout=15, verify=False)
                    r2.encoding = r2.apparent_encoding or 'utf-8'
                    return self._parsePlayUrl(r2.text, depth + 1)
                except Exception as e:
                    print("iframe 请求失败:", e)

        return ''

    # ---------------- 工具 ----------------
    def _get_html(self, url):
        """带简单缓存的 GET，避免连续换集重复请求"""
        if not hasattr(self, '_page_cache'):
            self._page_cache = {}
        if url in self._page_cache:
            return self._page_cache[url]

        rsp = requests.get(url, headers=self.header, timeout=15, verify=False)
        rsp.encoding = rsp.apparent_encoding or 'utf-8'
        html = rsp.text or ''
        self._page_cache[url] = html
        if len(self._page_cache) > 60:
            for k in list(self._page_cache.keys())[:30]:
                del self._page_cache[k]
        return html

    config = {
        "player": {},
        "filter": {"tv": [], "movie": [], "anime": []}
    }

    header = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Safari/537.36 Edg/117.0.0.0',
        'Referer': 'https://www.4kvm.top/',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    }

    def localProxy(self, param):
        return [200, "video/MP2T", "", ""]