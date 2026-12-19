# coding=utf-8
"""
目标站: 52vod.cc (苹果CMS网页版)
模板: 影视聚合搜索 / 网页解析
站点类型: 综合影视
核心逻辑: 正则解析HTML
支持: 首页, 分类(含二级筛选), 搜索, 详情, 播放(播放页取 player_aaaa 直链 parse=0, 取不到才嗅探)
T4 契约: class Spider(BaseSpider) 三级兜底、六接口驼峰、纯 dict 返回、header 直传
Jython 2.7 兼容: 无顶层 py3 导入、无 f-string、中文 u"" 前缀、字符串走 _txt
"""

import re

try:
    from urllib.parse import quote as _quote
except ImportError:
    from urllib import quote as _quote

try:
    from urllib.request import Request as _Request
    from urllib.request import urlopen as _urlopen
except ImportError:
    from urllib2 import Request as _Request
    from urllib2 import urlopen as _urlopen

try:
    _STR = basestring
except NameError:
    _STR = str


def _txt(v):
    """安全转文本: bytes 解 utf-8, None 转空串, py2/py3 通用"""
    if v is None:
        return u''
    if isinstance(v, bytes):
        try:
            return v.decode('utf-8')
        except Exception:
            return v.decode('utf-8', 'ignore')
    if isinstance(v, _STR):
        return v
    try:
        return unicode(v)
    except NameError:
        return str(v)
    except Exception:
        return u''


try:
    from base.spider import BaseSpider
except Exception:
    try:
        from base.spider import Spider as BaseSpider
    except Exception:
        # 第三级兜底: 本地最小 BaseSpider, 仅提供 fetch(壳外/CPython 自测用)
        class BaseSpider(object):
            def fetch(self, url, headers=None):
                req = _Request(url, headers=headers or {})
                resp = _urlopen(req, timeout=12)
                try:
                    data = resp.read()
                finally:
                    try:
                        resp.close()
                    except Exception:
                        pass
                if isinstance(data, bytes):
                    data = data.decode('utf-8', 'ignore')

                class _Resp(object):
                    pass

                r = _Resp()
                r.text = data
                return r


class Spider(BaseSpider):
    def init(self, extend=""):
        self.site_url = u"https://52vod.cc"
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': self.site_url + '/',
        }
        self.default_pic = 'https://pic.rmb.bdstatic.com/bjh/user/default.png'

        # 主分类(对应URL路径), 与原稿一致
        self.categories = {
            'dianying': u'电影',
            'dianshiju': u'电视剧',
            'zongyi': u'综艺',
            'dongman': u'动漫',
            'duanju': u'短剧',
            'yingshijieshuo': u'影视解说',
        }

        # 二级筛选(类型), 与原稿一致; 站内导航实测无原稿之外的隐藏分类, 不编造
        self.filters = {
            'dianying': [
                {'key': 'type', 'name': u'类型', 'value': [
                    {'n': u'全部', 'v': ''},
                    {'n': u'动作片', 'v': 'dongzuopian'},
                    {'n': u'喜剧片', 'v': 'xijupian'},
                    {'n': u'爱情片', 'v': 'aiqingpian'},
                    {'n': u'科幻片', 'v': 'kehuanpian'},
                    {'n': u'恐怖片', 'v': 'kongbupian'},
                    {'n': u'剧情片', 'v': 'juqingpian'},
                    {'n': u'战争片', 'v': 'zhanzhengpian'},
                    {'n': u'纪录片', 'v': 'jilupian'},
                ]},
            ],
            'dianshiju': [
                {'key': 'type', 'name': u'类型', 'value': [
                    {'n': u'全部', 'v': ''},
                    {'n': u'国产剧', 'v': 'guochanju'},
                    {'n': u'港台剧', 'v': 'gangtaiju'},
                    {'n': u'日韩剧', 'v': 'rihanju'},
                    {'n': u'欧美剧', 'v': 'oumeiju'},
                    {'n': u'海外剧', 'v': 'haiwaiju'},
                ]},
            ],
            'zongyi': [
                {'key': 'type', 'name': u'类型', 'value': [
                    {'n': u'全部', 'v': ''},
                    {'n': u'大陆综艺', 'v': 'daluzongyi'},
                    {'n': u'日韩综艺', 'v': 'rihanzongyi'},
                    {'n': u'港台综艺', 'v': 'gangtaizongyi'},
                    {'n': u'欧美综艺', 'v': 'oumeizongyi'},
                ]},
            ],
            'dongman': [
                {'key': 'type', 'name': u'类型', 'value': [
                    {'n': u'全部', 'v': ''},
                    {'n': u'国产动漫', 'v': 'guochandongman'},
                    {'n': u'日韩动漫', 'v': 'rihandongman'},
                    {'n': u'港台动漫', 'v': 'gangtaidongman'},
                    {'n': u'欧美动漫', 'v': 'oumeidongman'},
                    {'n': u'海外动漫', 'v': 'haiwaidongman'},
                    {'n': u'动画片', 'v': 'donghuapian'},
                ]},
            ],
            'duanju': [
                {'key': 'type', 'name': u'类型', 'value': [
                    {'n': u'全部', 'v': ''},
                    {'n': u'女频恋爱', 'v': 'nvpinlianai'},
                    {'n': u'反转爽剧', 'v': 'fanzhuanshuangju'},
                    {'n': u'古装仙侠', 'v': 'guzhuangxianxia'},
                    {'n': u'年代穿越', 'v': 'niandaichuanyue'},
                    {'n': u'脑洞悬疑', 'v': 'naodongxuanyi'},
                    {'n': u'现代都市', 'v': 'xiandaidushi'},
                ]},
            ],
            'yingshijieshuo': [],
        }
        # 二级 slug 集合, 供 tid 本身就是二级 slug 时兼容
        self._subtypes = set()
        for _opts in self.filters.values():
            for _f in _opts:
                for _o in _f['value']:
                    if _o['v']:
                        self._subtypes.add(_o['v'])

    def _fetch(self, url):
        """统一请求: 优先壳内 fetch, 异常时 urllib 直连兜底(12s 读取超时)"""
        text = u''
        try:
            resp = self.fetch(url, headers=self.headers)
        except TypeError:
            try:
                resp = self.fetch(url)
            except Exception:
                resp = None
        except Exception:
            resp = None
        if resp is not None:
            if isinstance(resp, _STR) or isinstance(resp, bytes):
                text = _txt(resp)
            else:
                text = _txt(getattr(resp, 'text', u''))
                if not text:
                    text = _txt(getattr(resp, 'content', u''))
            if text:
                return text
            # 壳内 fetch 返回空串视为本站无内容, 不再二次请求(原稿行为)
            if isinstance(resp, _STR) or getattr(resp, 'text', None) is not None:
                return u''
        try:
            req = _Request(url, headers=self.headers)
            r = _urlopen(req, timeout=12)
            try:
                data = r.read()
            finally:
                try:
                    r.close()
                except Exception:
                    pass
            return _txt(data)
        except Exception:
            return u''

    def _fix_pic(self, pic):
        """补全图片地址"""
        pic = _txt(pic).strip()
        if not pic:
            return self.default_pic
        if pic.startswith('//'):
            return 'https:' + pic
        if pic.startswith('/'):
            return self.site_url + pic
        if pic.startswith('http'):
            return pic
        return self.default_pic

    def _parse_list(self, html):
        """从HTML解析视频列表, 兼容首页/分类/搜索"""
        videos = []
        seen = set()
        if not html:
            return videos

        # 先判断是否是搜索页(有 result_list 结构)
        if 'result_list' in html:
            return self._parse_search_list(html)

        # 首页/分类页结构: 匹配每个视频卡片
        pattern = r'<a[^>]*href=["\']?/52kan/(\d+)/["\']?[^>]*class=["\']tcl-img["\'][^>]*title=["\']([^"\']*)["\'][^>]*>[\s\S]*?<div[^>]*class=["\'][^"\']*tc_img[^"\']*["\'][^>]*data-original=["\']([^"\']*)["\'][^>]*>[\s\S]*?<p[^>]*class=["\']tc_wz["\'][^>]*>([^<]*)</p>'

        for vid, name, pic, remark in re.findall(pattern, html):
            if vid in seen:
                continue
            seen.add(vid)
            videos.append({
                'vod_id': vid,
                'vod_name': _txt(name).strip(),
                'vod_pic': self._fix_pic(pic.strip()),
                'vod_remarks': _txt(remark).strip(),
            })

        # 兜底: 宽松匹配(仅限主内容区, 避免匹配侧边栏推荐)
        if not videos:
            content_area = html
            for side_marker in ['v_right', 'sidebar', 'side-bar', 'hot-list', 'guess-like']:
                idx = content_area.find(side_marker)
                if idx != -1:
                    content_area = content_area[:idx]
                    break

            pattern2 = r'<a[^>]*href=["\']?/52kan/(\d+)/["\']?[^>]*title=["\']([^"\']*)["\'][^>]*>'
            for vid, name in re.findall(pattern2, content_area):
                if vid in seen:
                    continue
                seen.add(vid)
                block_start = content_area.find('/52kan/' + vid + '/')
                block = content_area[block_start:block_start + 800]
                pic_m = re.search(r'data-original=["\']([^"\']*)["\']', block)
                pic = pic_m.group(1) if pic_m else ''
                remark_m = re.search(r'tc_wz["\'][^>]*>([^<]*)</p>', block)
                remark = remark_m.group(1) if remark_m else ''
                videos.append({
                    'vod_id': vid,
                    'vod_name': _txt(name).strip(),
                    'vod_pic': self._fix_pic(pic.strip()),
                    'vod_remarks': _txt(remark).strip(),
                })

        return videos

    def _parse_search_list(self, html):
        """解析搜索页的结果列表"""
        videos = []
        seen = set()

        # 搜索页结构:
        # <div class="result_list">
        #   <a href="/52kan/ID/" class="pic"><div class="img_wrapper lazyload" data-original="PIC"></div></a>
        #   <div class="search-info">
        #     <div class="result_title"><a href="/52kan/ID/">NAME</a></div>
        #   </div>
        # </div>

        result_starts = [m.start() for m in re.finditer(r'<div[^>]*class=["\']result_list["\'][^>]*>', html)]

        for start in result_starts:
            block = html[start:start + 3000]

            title_m = re.search(
                r'<div[^>]*class=["\']result_title["\'][^>]*>[\s\S]*?<a[^>]*href=["\']?/52kan/(\d+)/["\']?[^>]*>([^<]+)</a>',
                block)
            if not title_m:
                continue
            vid = title_m.group(1)
            name = title_m.group(2).strip()

            if vid in seen:
                continue
            seen.add(vid)

            pic_m = re.search(r'data-original=["\']([^"\']+)["\']', block)
            pic = pic_m.group(1) if pic_m else ''

            # 备注: 优先状态 span(实测为 状态:<span>全集</span>, 原稿 [^<]+ 够不到 span)
            remark = ''
            status_m = re.search(r'状态[：:]\s*<span[^>]*>([^<]+)</span>', block)
            if status_m:
                remark = status_m.group(1).strip()
            else:
                status_m = re.search(r'<li[^>]*>状态[：:]\s*([^<]+)</li>', block)
                if status_m:
                    remark = status_m.group(1).strip()
                else:
                    type_m = re.search(r'\[([^\]]+)\]', block)
                    if type_m:
                        remark = type_m.group(1)

            videos.append({
                'vod_id': vid,
                'vod_name': _txt(name),
                'vod_pic': self._fix_pic(pic),
                'vod_remarks': _txt(remark),
            })

        return videos

    def _parse_detail_meta(self, html):
        """解析详情页基本信息(全部取站内自带字段)"""
        info = {
            'name': u'', 'pic': u'', 'content': u'', 'actor': [],
            'director': u'', 'year': u'', 'area': u'', 'type_name': u'',
            'remarks': u'',
        }
        if not html:
            return info

        # 标题: 原稿 <h1[^>]*>([^<]+)</h1> 够不到内层 <a><span>, 会回退到 title 全串
        m = re.search(r'<h1[^>]*>[\s\S]*?<span[^>]*>([^<]+)</span>', html)
        if m:
            info['name'] = _txt(m.group(1)).strip()
        else:
            m = re.search(r'《([^》]+)》', html)
            if m:
                info['name'] = _txt(m.group(1)).strip()
            else:
                m = re.search(r'<title>([^<]+)</title>', html)
                if m:
                    info['name'] = _txt(m.group(1)).split(u'_')[0].strip()

        # 图片: 原稿 <img src> 回退会命中二维码图; 实测海报在 leftimg div 的 data-original
        m = re.search(r'leftimg[\s\S]{0,400}?data-original=["\']([^"\']+)["\']', html)
        if not m:
            m = re.search(r'detail-info-imgbg[^>]*style=["\'][^"\']*url\(([^)]+)\)', html)
        if not m:
            m = re.search(r'data-original=["\']([^"\']+)["\']', html)
        if m:
            info['pic'] = self._fix_pic(m.group(1))

        # 简介: 优先 meta description 全文(站内自带), 其次 yplx_c3; 原稿回退会误取播放提示 <p>
        m = re.search(r'<meta[^>]*name=["\']description["\'][^>]*content=["\']([^"\']+)["\']', html)
        if not m:
            m = re.search(r'<meta[^>]*property=["\']og:description["\'][^>]*content=["\']([^"\']+)["\']', html)
        if m:
            text = _txt(m.group(1)).strip()
            text = re.sub(r'^《[^》]*》讲述的是[：:]?\s*', u'', text)
            text = re.sub(r'^《[^》]*》剧情[：:]?\s*', u'', text)
            info['content'] = text.strip()
        if not info['content']:
            m = re.search(r'yplx_c3[\s\S]*?<span[^>]*>([\s\S]*?)</span>', html)
            if m:
                text = re.sub(r'<[^>]+>', u'', m.group(1)).strip()
                info['content'] = text.strip(u'　 ')

        # 演员: 实测在 <p class="zy"> 内层 <a> 列表, 不在 <i class="col"> 里(原稿 actor 恒空)
        m = re.search(r'<p[^>]*class=["\']zy["\'][^>]*>([\s\S]*?)</p>', html)
        if m:
            names = re.findall(r'<a[^>]*>([^<]+)</a>', m.group(1))
            info['actor'] = [_txt(n).strip() for n in names if _txt(n).strip()]
        if not info['actor']:
            m = re.search(r'<meta[^>]*property=["\']og:video:actor["\'][^>]*content=["\']([^"\']+)["\']', html)
            if m:
                info['actor'] = [_txt(n).strip() for n in m.group(1).split(u',') if _txt(n).strip()]

        # 导演/年份/地区/类型/状态: <i class="col"> 结构实测有效, 保留原稿路, 类型空白归一
        info_items = re.findall(r'<i[^>]*class=["\'][^"\']*col\d+[^"\']*["\'][^>]*>([\s\S]*?)</i>', html)
        for item in info_items:
            text = re.sub(r'<[^>]+>', u' ', item).strip()
            text = u' '.join(text.split())
            if u'导演' in item:
                mm = re.search(u'导演[：:]\\s*([^\\n]+)', text)
                if mm:
                    info['director'] = mm.group(1).strip()
            elif u'类型' in item:
                mm = re.search(u'类型[：:]\\s*([^\\n]+)', text)
                if mm:
                    info['type_name'] = mm.group(1).strip()
            elif u'地区' in item:
                mm = re.search(u'地区[：:]\\s*([^\\n]+)', text)
                if mm:
                    info['area'] = mm.group(1).strip()
            elif u'年份' in item:
                mm = re.search(r'(\d{4})', text)
                if mm:
                    info['year'] = mm.group(1)
            elif u'状态' in item:
                mm = re.search(u'状态[：:]\\s*([^\\n]+)', text)
                if mm:
                    info['remarks'] = mm.group(1).strip()
        if not info['director']:
            m = re.search(r'<meta[^>]*property=["\']og:video:director["\'][^>]*content=["\']([^"\']+)["\']', html)
            if m:
                info['director'] = _txt(m.group(1)).strip()
        if not info['year']:
            m = re.search(u'年份[：:]\\s*(\\d{4})', html)
            if m:
                info['year'] = m.group(1)

        return info

    def _parse_detail_play(self, html, vid):
        """解析详情页播放线路和集数; 集数标记用 vid-sid-nid 极短码, 防 2048 截断"""
        lines = []
        if not html or not vid:
            return [], []

        # 提取线路名: tab-switch li 中的 a 标签文本
        line_pattern = r'<li[^>]*class=["\'][^"\']*tab-switch[^"\']*["\'][^>]*switch=["\'](tab_con_playlist_\d+)["\'][^>]*>\s*<a[^>]*>([^<]+)</a>'
        tab_lines = re.findall(line_pattern, html)

        if not tab_lines:
            return [], []

        for tab_id, line_name in tab_lines:
            line_name = _txt(line_name).strip()
            if not line_name:
                continue

            # 精确定位 tab-content 块
            tab_pattern = r'<div[^>]*id=["\']' + re.escape(tab_id) + r'["\'][^>]*>([\s\S]*?)</div>\s*(?=<div[^>]*id=["\']tab_con_playlist_|</div>\s*</div>\s*<div class="con_juji_bg")'
            tab_match = re.search(tab_pattern, html)

            if not tab_match:
                # 备用: 手动找闭合div
                tab_start = html.find('id="' + tab_id + '"')
                if tab_start == -1:
                    tab_start = html.find("id='" + tab_id + "'")
                if tab_start == -1:
                    continue
                tab_html = html[tab_start:]
                depth = 0
                pos = tab_html.find('>')
                if pos == -1:
                    continue
                pos += 1
                depth = 1
                while pos < len(tab_html) and depth > 0:
                    next_open = tab_html.find('<div', pos)
                    next_close = tab_html.find('</div>', pos)
                    if next_close == -1:
                        break
                    if next_open != -1 and next_open < next_close:
                        depth += 1
                        pos = next_open + 4
                    else:
                        depth -= 1
                        pos = next_close + 6
                tab_html = tab_html[:pos]
            else:
                tab_html = tab_match.group(1)

            # 提取集数链接
            ep_pattern = r'<a[^>]*href=["\'](/52tv/\d+-\d+-\d+/)["\'][^>]*>([^<]+)</a>'
            episodes = re.findall(ep_pattern, tab_html)

            if not episodes:
                continue

            ep_list = []
            seen_ep = set()
            for ep_url, ep_name in episodes:
                ep_name = _txt(ep_name).strip()
                if not ep_name or u'报错' in ep_name or 'javascript' in ep_url:
                    continue
                mm = re.match(r'/52tv/(\d+)-(\d+)-(\d+)/', ep_url)
                if mm:
                    code = '%s-%s-%s' % (mm.group(1), mm.group(2), mm.group(3))
                else:
                    code = self.site_url + ep_url
                if code in seen_ep:
                    continue
                seen_ep.add(code)
                ep_list.append([ep_name, code])

            if ep_list:
                lines.append([line_name, ep_list])

        # 集数多时标记极短: 全片集数 >60 则各集只留序号(约 15 字节/集), 否则保留原集名
        total_eps = sum(len(ep_list) for _name, ep_list in lines)
        play_from = []
        play_url = []
        for line_name, ep_list in lines:
            if total_eps > 60:
                parts = []
                for idx, (_label, code) in enumerate(ep_list):
                    parts.append('%d$%s' % (idx + 1, code))
            else:
                parts = ['%s$%s' % (label, code) for label, code in ep_list]
            play_from.append(line_name)
            play_url.append('#'.join(parts))

        return play_from, play_url

    def _home_videos(self):
        """首页视频: 首页为空时取首分类第一页补(壳子首页要求 list 非空)"""
        videos = []
        seen = set()
        html = self._fetch(self.site_url + '/')
        for v in self._parse_list(html):
            if v['vod_id'] not in seen:
                seen.add(v['vod_id'])
                videos.append(v)
        if not videos:
            html = self._fetch(self.site_url + '/52vod/dianying/')
            for v in self._parse_list(html):
                if v['vod_id'] not in seen:
                    seen.add(v['vod_id'])
                    videos.append(v)
        return videos

    def homeContent(self, filter):
        """首页内容"""
        categories = [{'type_id': k, 'type_name': v} for k, v in self.categories.items()]
        videos = self._home_videos()
        filters = {k: v for k, v in self.filters.items() if k in self.categories}
        return {'class': categories, 'list': videos[:30], 'filters': filters}

    def homeVideoContent(self):
        """首页视频推荐"""
        videos = self._home_videos()
        return {'list': videos[:30]}

    def categoryContent(self, tid, pg, filter, extend):
        """分类内容
        实测分页规律: 主分类页是着陆页, 翻页返回同一页(无真实分页);
        二级分类页分页为 /52vod/{slug}-{页}/, 第 2/3 页标题含"第N页"且条目不同.
        """
        page = int(pg) if pg else 1
        tid = _txt(tid)

        sub_type = ''
        if isinstance(extend, dict):
            sub_type = _txt(extend.get('type', ''))
        if not sub_type and tid in self._subtypes:
            sub_type = tid

        if sub_type:
            if page > 1:
                url = self.site_url + '/52vod/{0}-{1}/'.format(sub_type, page)
            else:
                url = self.site_url + '/52vod/{0}/'.format(sub_type)
            html = self._fetch(url)
            videos = self._parse_list(html)
            has_more = len(videos) >= 18
            pagecount = page + 1 if has_more else page
            return {
                'list': videos,
                'page': page,
                'pagecount': pagecount,
                'limit': 30,
                'total': (page - 1) * 30 + len(videos) if not has_more else page * 30,
            }

        # 主分类: 只有第 1 页有意义, 翻页站方返回同一着陆页, 不谎报下一页
        if page > 1:
            return {'list': [], 'page': page, 'pagecount': page, 'limit': 30, 'total': 0}
        html = self._fetch(self.site_url + '/52vod/{0}/'.format(tid))
        videos = self._parse_list(html)
        return {
            'list': videos,
            'page': page,
            'pagecount': page,
            'limit': 30,
            'total': len(videos),
        }

    def searchContent(self, key, quick, pg='1'):
        """搜索内容"""
        page = int(pg) if pg else 1
        encoded = _quote(_txt(key))

        # 苹果CMS搜索分页格式: /52vodso/{keyword}-{page}---/
        if page > 1:
            url = '{0}/52vodso/{1}-{2}---/'.format(self.site_url, encoded, page)
        else:
            url = '{0}/52vodso/----/?wd={1}'.format(self.site_url, encoded)

        html = self._fetch(url)
        videos = self._parse_list(html)

        # 搜索结果分页判断: 满 10 条认为有下一页(搜索页每页 10 条, 实测第 2 页条目不同)
        has_more = len(videos) >= 10
        pagecount = page + 1 if has_more else page

        return {
            'list': videos,
            'page': page,
            'pagecount': pagecount,
            'limit': 30,
            'total': (page - 1) * 30 + len(videos) if not has_more else page * 30,
        }

    def detailContent(self, ids):
        """详情内容"""
        if not ids:
            return {'list': []}
        vid = _txt(ids[0])
        url = '{0}/52kan/{1}/'.format(self.site_url, vid)
        html = self._fetch(url)

        if not html:
            return {'list': []}

        meta = self._parse_detail_meta(html)
        play_from, play_url = self._parse_detail_play(html, vid)

        if not play_from:
            play_from = [u'默认线路']
            play_url = [u'正片$' + url]

        actor_tags = ''
        if meta['actor']:
            actor_tags = ' '.join('[a=cr:{"name":"%s"}/]%s[/a]' % (a, a) for a in meta['actor'])

        result = [{
            'vod_id': vid,
            'vod_name': meta['name'],
            'vod_pic': meta['pic'] or self.default_pic,
            'vod_content': meta['content'],
            'vod_actor': actor_tags,
            'vod_director': meta['director'],
            'vod_year': meta['year'],
            'vod_area': meta['area'],
            'vod_type': meta['type_name'],
            'vod_remarks': meta['remarks'],
            'vod_play_from': '$$$'.join(play_from),
            'vod_play_url': '$$$'.join(play_url),
        }]
        return {'list': result}

    def _extract_stream(self, html):
        """从播放页 player_aaaa JSON 取直链(m3u8/mp4), 并解开斜杠转义"""
        if not html:
            return ''
        m = re.search(r'var player_aaaa=\{([\s\S]*?)\}</script>', html)
        if m:
            um = re.search(r'"url":"(https?:[^"]+)"', m.group(1))
            if um:
                return um.group(1).replace('\\/', '/')
        m = re.search(r'(https?:[^\s"\'<>]+\.(?:m3u8|mp4)[^\s"\'<>]*)', html)
        if m:
            return m.group(1).replace('\\/', '/')
        return ''

    def playerContent(self, flag, id, vipFlags):
        """播放处理: 播放页实时取直链 parse=0; 取不到才返回播放页纯嗅探 parse=1(不混写 jx)"""
        if not id:
            return {'parse': 1, 'url': '', 'header': self.headers}

        raw = _txt(id).strip()
        if '$' in raw:
            raw = raw.split('$')[-1].strip()

        if not raw:
            return {'parse': 1, 'url': id, 'header': self.headers}

        # 直链直接播放
        if raw.startswith('http') and any(ext in raw.lower() for ext in ['.m3u8', '.mp4', '.flv', '.ts']):
            return {
                'parse': 0,
                'url': raw,
                'header': {
                    'User-Agent': self.headers['User-Agent'],
                    'Referer': self.site_url + '/',
                }
            }

        # 播放页三种形态统一成绝对播放页地址: 极短码 vid-sid-nid / 相对路径 / 绝对地址
        play_url = ''
        if re.match(r'^\d+-\d+-\d+$', raw):
            play_url = self.site_url + '/52tv/{0}/'.format(raw)
        elif raw.startswith('/52tv/'):
            play_url = self.site_url + raw
        elif raw.startswith('http') and '/52tv/' in raw:
            play_url = raw

        if play_url:
            stream = self._extract_stream(self._fetch(play_url))
            if stream:
                return {
                    'parse': 0,
                    'url': stream,
                    'header': {
                        'User-Agent': self.headers['User-Agent'],
                        'Referer': self.site_url + '/',
                    }
                }
            # 取不到直链才嗅探, 纯 parse=1, 不混写 jx
            return {'parse': 1, 'url': play_url, 'header': self.headers}

        return {
            'parse': 1,
            'url': raw,
            'header': self.headers,
        }

    def localProxy(self, params):
        """T4 空实现: 本源不走代理线路"""
        return [200, 'text/plain', '', '']
