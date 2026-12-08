# -*- coding: utf-8 -*-
"""
Kuaipa / 云老婆 - py 源（按用户要求从零写）
入口：https://kuaipa.net/
实测结论（只读结构探查，未登录、未付费、未播放媒体）：
- kuaipa.net 页面内所有导航、列表、详情链接实际都指向 yunlaopo.com，
  故本源以 https://yunlaopo.com/ 为主域名，kuaipa.net 仅作入口别名。
- 分类（已验证路径）：最新 /latest-updates/、推荐 /top-rated/、
  热点 /most-popular/；合集 /playlists/ 未作视频列表入口。
- 列表卡片（用户给的部分源码实测）：绝对地址
  https://yunlaopo.com/video/{数字ID}/{第二段}/，以第一段数字 ID 为主键，
  第二段可能是数字，也可能是标题拼音 slug，不要依赖它；
  卡片为 <div class="item"><a href=... title=...><div class="img">
  <img class="thumb lazy-load" src="占位 gif" data-original="真封面"/>
  </div><strong class="title">标题</strong><div class="duration">时长</div>，
  故解析必须用绝对地址正则 + data-original + strong.title，
  旧版只写相对地址正则正是没内容的原因。
- 分页：{列表路径}{页码}/，第 1 页为不带页码的裸路径，
  如 /latest-updates/、/latest-updates/2/；专用列表页每页 24 张。
- 详情：标题为 h1；封面可按
  /contents/videos_screenshots/{ID按千取整}/{ID}/preview_720p.mp4.jpg 推导。
- 播放：浏览器可读 DOM 中未见 video/source/iframe 或 m3u8/mp4 直链，
  播放区为自定义播放器容器；详情页“下载 MP4 720p”在抽查样本中
  是 VIP 提示弹窗，并非直链，不得当作可播地址。
  因此详情只给详情页本身作播放入口，playerContent 先全量扫描
  详情 HTML 中的 mp4/m3u8，扫到可播直链才 parse=0，否则
  parse=1 交给壳内嗅探，是否能播出需真机复核，本文不编造直链。
- 搜索：未验证。源码中搜索表单为 action="https://yunlaopo.com/search/"
  method="get"、输入名 q、data-url="https://yunlaopo.com/search/%QUERY%/"，
  但匿名 GET /search/{词}/ 仍会重定向到登录页，无尾斜杠返回 404.php，
  /videos/search/{词}/ 也是 404，故 searchContent 目前仍返回空，
  不写一条假装能搜的搜索路由；要启用搜索需先核实登录后或 JS 提交的
  真实搜索请求。
- 年龄验证弹窗：页面有 18 岁确认弹窗，但列表与详情内容在弹窗后方
  仍可读取，纯 Python 请求按 HTML 抓取即可忽略它，不要模拟点击。
- 未验证：top-rated / most-popular 的翻页（仅按 latest-updates 的
  同型分页推断，未逐一打开）、点击播放后的实际可播性、
  搜索的真实表单 action 与字段名。
"""
import re
import sys
import gzip
import urllib.request
import urllib.parse
import urllib.error
import http.cookiejar

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider:
        def __init__(self):
            pass


class Spider(BaseSpider):
    def getName(self):
        return '云老婆'

    def init(self, extend=''):
        self.host = 'https://yunlaopo.com'
        self.ua = ('Mozilla/5.0 (Linux; Android 13; Redmi K70) '
                   'AppleWebKit/537.36 (KHTML, like Gecko) '
                   'Chrome/120.0 Mobile Safari/537.36')
        self.headers = {'User-Agent': self.ua, 'Referer': self.host + '/'}
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj))

    # ---------- 基础工具 ----------
    def _unescape(self, s):
        if not s:
            return ''
        s = (s.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
             .replace('&quot;', '"').replace('&#039;', "'").replace('&apos;', "'")
             .replace('&nbsp;', ' '))
        return re.sub(r'&#(\d+);', lambda m: chr(int(m.group(1))), s)

    def _clean(self, s):
        s = self._unescape(s or '')
        s = re.sub(r'<[^>]+>', '', s)
        return re.sub(r'\s+', ' ', s).strip()

    def _abs(self, url):
        if not url:
            return ''
        url = self._unescape(url.strip())
        if url.startswith('//'):
            return 'https:' + url
        return urllib.parse.urljoin(self.host + '/', url)

    def fetch(self, url, retry=2):
        last = ''
        for _ in range(max(1, retry + 1)):
            try:
                req = urllib.request.Request(url, headers=self.headers)
                with self.opener.open(req, timeout=15) as r:
                    data = r.read()
                if data[:2] == b'\x1f\x8b':
                    try:
                        data = gzip.decompress(data)
                    except Exception:
                        pass
                return data.decode('utf-8', 'ignore')
            except Exception:
                continue
        return last

    def _cover(self, vid):
        try:
            n = int(vid)
        except Exception:
            return ''
        base = (n // 1000) * 1000
        return '%s/contents/videos_screenshots/%d/%d/preview_720p.mp4.jpg' % (
            self.host, base, n)

    # ---------- 列表解析 ----------
    # 修正（用户给的部分源码实测）：卡片链接是绝对地址，不是相对地址，
    # 旧正则 href="/video/... 根本匹配不到，这是上一版没内容的直接原因。
    # 真实卡片结构：<div class="item"><a href="https://yunlaopo.com/video/{ID}/{slug}/"
    # title="..."><div class="img"><img class="thumb lazy-load"
    # src="data:image/gif..." data-original="{封面}"/></div>
    # <strong class="title">标题</strong><div class="wrap">
    # <div class="duration">时长</div>...</div></a></div>
    def _parse_list(self, html):
        videos = []
        seen = set()
        if not html:
            return videos
        pat = re.compile(
            r'href=["\'](?:https?://yunlaopo\.com)?/video/(\d+)/([^/"\']+)/["\']')
        for m in pat.finditer(html):
            vid, slug = m.group(1), m.group(2)
            if vid in seen:
                continue
            seen.add(vid)
            end = html.find('</a>', m.end())
            tail = html[m.end():end if end > 0 else m.end() + 2500]
            # 封面：优先 data-original（lazy-load 真图），再试 data-src / src，
            # src 是占位 gif 时跳过；浏览器复核也建议三属性同读
            pic = ''
            pm = re.search(r'data-original=["\']([^"\']+)["\']', tail)
            if pm:
                pic = self._abs(pm.group(1))
            if not pic:
                pm = re.search(r'data-src=["\']([^"\']+)["\']', tail)
                if pm:
                    pic = self._abs(pm.group(1))
            if not pic:
                pm2 = re.search(r'src=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', tail)
                if pm2 and 'data:image' not in pm2.group(1):
                    pic = self._abs(pm2.group(1))
            if not pic:
                pic = self._cover(vid)
            # 标题：优先 <strong class="title">，其次 a 标签的 title 属性
            name = ''
            tm = re.search(r'<strong class="title">(.*?)</strong>', tail, re.S)
            if tm:
                name = self._clean(tm.group(1))
            if not name:
                # a 标签起始处找 title 属性
                a_start = html.rfind('<a ', 0, m.start())
                a_tag = html[a_start:m.end()] if a_start >= 0 else ''
                am = re.search(r'title=["\']([^"\']+)["\']', a_tag)
                if am:
                    name = self._clean(am.group(1))
            if not name:
                continue
            remarks = ''
            rm = re.search(r'<div class="duration">(.*?)</div>', tail, re.S)
            if rm:
                remarks = self._clean(rm.group(1))
            videos.append({
                'vod_id': '%s/%s' % (vid, slug),
                'vod_name': name,
                'vod_pic': pic,
                'vod_remarks': remarks,
            })
        return videos

    # ---------- 接口 ----------
    def homeContent(self, filter):
        result = {'class': [
            {'type_id': 'latest-updates', 'type_name': '最新'},
            {'type_id': 'top-rated', 'type_name': '推荐'},
            {'type_id': 'most-popular', 'type_name': '热点'},
        ]}
        html = self.fetch(self.host + '/latest-updates/')
        result['list'] = self._parse_list(html)
        return result

    def homeVideoContent(self):
        html = self.fetch(self.host + '/latest-updates/')
        return {'list': self._parse_list(html)}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg <= 1:
            url = '%s/%s/' % (self.host, tid)
        else:
            url = '%s/%s/%d/' % (self.host, tid, pg)
        videos = self._parse_list(self.fetch(url))
        pagecount = pg + 1 if len(videos) >= 24 else pg
        return {'list': videos, 'page': pg, 'pagecount': pagecount,
                'limit': 24, 'total': pagecount * 24}

    def detailContent(self, ids):
        vid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        url = '%s/video/%s/' % (self.host, vid.strip('/'))
        html = self.fetch(url)
        if not html:
            return {'list': []}
        name = ''
        hm = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
        if hm:
            name = self._clean(hm.group(1))
        if not name:
            tm = re.search(r'<title>(.*?)</title>', html, re.S)
            if tm:
                name = self._clean(tm.group(1))
        num = vid.split('/')[0]
        pic = self._cover(num)
        om = re.search(r'og:image["\']?\s+content=["\']([^"\']+)["\']', html)
        if om:
            pic = self._abs(om.group(1))
        vod = {
            'vod_id': vid,
            'vod_name': name,
            'vod_pic': pic,
            'vod_play_from': '默认',
            # 播放入口即详情页本身；直链与否由 playerContent 再判定，
            # 未扫到直链时 parse=1 交壳内嗅探，不编造 mp4/m3u8。
            'vod_play_url': '正片$%s' % url,
        }
        return {'list': [vod]}

    def searchContent(self, key, quick, pg='1'):
        # 未验证：匿名 GET 搜索会重定向到登录页或返回 404，
        # 不写假搜索路由，返回空并在文件头标注原因。
        return {'list': []}

    def playerContent(self, flag, id, vipFlags):
        page_url = str(id)
        html = self.fetch(page_url) if page_url.startswith('http') else ''
        # 全量扫描详情 HTML 中的 mp4/m3u8，排除 preview / sample / trailer / thumb
        if html:
            for m in re.finditer(r'https?://[^\s"\'<>]+\.(?:mp4|m3u8)(?:\?[^\s"\'<>]*)?', html):
                cand = m.group(0)
                low = cand.lower()
                if any(x in low for x in ('preview', 'sample', 'trailer', 'thumb')):
                    continue
                return {'parse': 0, 'jx': 0, 'url': cand,
                        'header': {'User-Agent': self.ua,
                                   'Referer': page_url}}
            # 脚本配置中的 video_url / video_alt_url 形态也一并尝试
            for m in re.finditer(r'video(?:_alt)?_url["\']?\s*[:=]\s*["\']([^"\']+)["\']', html):
                cand = self._abs(m.group(1))
                if cand.endswith('.mp4') or '.m3u8' in cand:
                    return {'parse': 0, 'jx': 0, 'url': cand,
                            'header': {'User-Agent': self.ua,
                                       'Referer': page_url}}
        # 未扫到直链：交给壳内嗅探，不返回假直链
        return {'parse': 1, 'jx': 1, 'url': page_url,
                'header': {'User-Agent': self.ua, 'Referer': self.host + '/'}}

    def localProxy(self, param):
        return [200, 'video/MP2T', '', '']

    def isVideoFormat(self, url):
        return False
