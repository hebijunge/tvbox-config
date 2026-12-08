# -*- coding: utf-8 -*-
# 天外精品 https://lns-wewd-50y.po18avok-w8s101.cc  (MacCMS zmn 系模板, URL 重写版)
# 2026-10-07 实测:
# - 卡片 <ul class="thumbnail-group clearfix"><li><a class="thumbnail" href="/voddetail/{id}/">
#   <img src="封面" alt="标题"> + <div class="video-info"><h5><a>标题</a></h5>
# - 分类 /vodtype/{id}/, p2+ /vodtype/{id}-{pg}/, 24条/页
# - 搜索 /vodsearch/{key}-------------.html, p2+ /vodsearch/{key}----------{pg}---.html, 16条/页
# - 详情 /voddetail/{id}/ -> 播放 /vodplay/{id}-1-1/
# - 播放页 var player_aaaa={"url":"https://...m3u8","encrypt":0} 直链, 无需多跳
import re
import json
import html
import requests
from urllib.parse import quote
from base.spider import Spider as BaseSpider


class Spider(BaseSpider):
    def getName(self):
        return '天外精品'

    def init(self, extend=''):
        self.host = 'https://lns-wewd-50y.po18avok-w8s101.cc'
        self.UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) '
                   'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1')
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': self.UA, 'Referer': self.host + '/'})
        self.cats = [
            {'type_id': '45', 'type_name': '精品视频'}, {'type_id': '49', 'type_name': '国产情色'},
            {'type_id': '50', 'type_name': '日本无码'}, {'type_id': '51', 'type_name': '日本有码'},
            {'type_id': '52', 'type_name': '中文字幕'}, {'type_id': '53', 'type_name': '各国美女'},
            {'type_id': '54', 'type_name': '动漫精品'}, {'type_id': '55', 'type_name': '强奸乱伦'},
            {'type_id': '56', 'type_name': '变态另类'}, {'type_id': '46', 'type_name': '特色视频'},
            {'type_id': '65', 'type_name': '国产主播'}, {'type_id': '64', 'type_name': '主播秀色'},
            {'type_id': '63', 'type_name': '丝袜OL'}, {'type_id': '61', 'type_name': '抖阴视频'},
            {'type_id': '62', 'type_name': '三级伦理'}, {'type_id': '57', 'type_name': '自拍偷拍'},
            {'type_id': '58', 'type_name': 'cosplay'}, {'type_id': '59', 'type_name': '童颜巨乳'},
            {'type_id': '47', 'type_name': '热播视频'}, {'type_id': '72', 'type_name': '传媒剧情'},
            {'type_id': '71', 'type_name': '网红黑料'}, {'type_id': '73', 'type_name': '少女萝莉'},
            {'type_id': '70', 'type_name': '性感人妻'}, {'type_id': '69', 'type_name': '明星换脸'},
            {'type_id': '68', 'type_name': '剧情介绍'}, {'type_id': '67', 'type_name': '网曝吃瓜'},
            {'type_id': '66', 'type_name': '探花约炮'},
            {'type_id': '202', 'type_name': '麻豆传媒'}, {'type_id': '205', 'type_name': '天美传媒'},
            {'type_id': '206', 'type_name': '果冻传媒'}, {'type_id': '207', 'type_name': '91制片厂'},
            {'type_id': '208', 'type_name': '蜜桃传媒'}, {'type_id': '209', 'type_name': '精东影业'},
            {'type_id': '210', 'type_name': '皇家华人'}, {'type_id': '223', 'type_name': '星空传媒'},
            {'type_id': '401', 'type_name': '夢乃愛華'}, {'type_id': '402', 'type_name': '波多野结衣'},
            {'type_id': '404', 'type_name': '河北彩花'}, {'type_id': '409', 'type_name': '桃乃木香奈'},
            {'type_id': '412', 'type_name': '相澤南'}, {'type_id': '414', 'type_name': 'Miru'},
            {'type_id': '419', 'type_name': '木下日葵'}, {'type_id': '429', 'type_name': '明里紬'},
            {'type_id': '301', 'type_name': '200GANA'}, {'type_id': '302', 'type_name': '300MIUM'},
            {'type_id': '308', 'type_name': '300MAAN'}, {'type_id': '309', 'type_name': '300NTK'},
            {'type_id': '313', 'type_name': '336KNB'}, {'type_id': '329', 'type_name': 'AARM'},
            {'type_id': '345', 'type_name': 'DVAJ'}, {'type_id': '326', 'type_name': 'MUDR'},
            {'type_id': '501', 'type_name': '91沈先生'}, {'type_id': '502', 'type_name': '文轩探花'},
            {'type_id': '503', 'type_name': '千人斩'}, {'type_id': '509', 'type_name': '李寻欢探花'},
            {'type_id': '513', 'type_name': '酒店'}, {'type_id': '514', 'type_name': '小宝寻花'},
            {'type_id': '515', 'type_name': '午夜寻花'}, {'type_id': '516', 'type_name': '91系列'},
        ]

    def destroy(self):
        pass

    def isVideoFormat(self, url):
        u = url.split('?')[0].lower()
        return u.endswith('.m3u8') or u.endswith('.mp4')

    def _fetch(self, url, retries=3):
        for _ in range(retries):
            try:
                r = self.session.get(url, timeout=15)
                if r.status_code == 200 and r.content:
                    return r.content.decode('utf-8', errors='ignore')
            except Exception:
                pass
        return ''

    def _abs(self, u):
        if not u:
            return ''
        if u.startswith('http'):
            return u
        if u.startswith('//'):
            return 'https:' + u
        return self.host + u if u.startswith('/') else self.host + '/' + u

    def _pick_pic(self, block):
        for attr in ['data-original', 'data-src', 'src']:
            m = re.search(r'<img[^>]*?\b' + attr + r'\s*=\s*"([^"]+)"', block)
            if not m:
                continue
            u = html.unescape(m.group(1).strip())
            if not u or u.startswith('data:image'):
                continue
            low = u.lower()
            if any(k in low for k in ['loading', 'placeholder', 'blank', 'yandex', 'metrika', 'hm.baidu', 'cnzz', '51.la']):
                continue
            return self._abs(u)
        return ''

    def _parse_vod_list(self, h):
        """分类和搜索共用"""
        lst, seen = [], set()
        for m in re.finditer(r'<li[\s>](.*?)</li>', h, re.S):
            block = m.group(1)
            um = re.search(r'href="(/voddetail/(\d+)/)"', block)
            if not um:
                continue
            vid = um.group(2)
            if vid in seen:
                continue
            seen.add(vid)
            nm = re.search(r'<h5>\s*<a[^>]*>([^<]+)</a>', block)
            name = html.unescape(nm.group(1).strip()) if nm else ''
            if not name:
                am = re.search(r'alt="([^"]+)"', block)
                name = html.unescape(am.group(1).strip()) if am else ''
            if not name:
                continue
            lst.append({
                'vod_id': vid,
                'vod_name': name,
                'vod_pic': self._pick_pic(block),
                'vod_remarks': '',
                'style': {'type': 'rect', 'ratio': 1.78},
            })
        return lst

    def homeContent(self, filter=False):
        try:
            return {'class': self.cats}
        except Exception:
            return {'class': []}

    def homeVideoContent(self):
        return {'list': []}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            pg = int(pg) if str(pg).isdigit() else 1
            if pg <= 1:
                url = '{}/vodtype/{}/'.format(self.host, tid)
            else:
                url = '{}/vodtype/{}-{}/'.format(self.host, tid, pg)
            lst = self._parse_vod_list(self._fetch(url))
            pagecount = pg + 1 if len(lst) >= 24 else pg
            return {'list': lst, 'page': pg, 'pagecount': pagecount, 'limit': 24, 'total': 9999}
        except Exception:
            return {'list': [], 'page': 1, 'pagecount': 1, 'limit': 24, 'total': 0}

    def detailContent(self, ids):
        try:
            vid = ids[0]
            h = self._fetch('{}/voddetail/{}/'.format(self.host, vid))
            t = re.search(r'<h1[^>]*>([^<]+)</h1>', h)
            name = html.unescape(re.sub(r'<[^>]+>', '', t.group(1)).strip()) if t else ''
            if not name:
                t = re.search(r'<title>([^<]+)</title>', h)
                name = html.unescape(t.group(1).split('_')[0].strip()) if t else ''
            plays, seen_url = [], set()
            for m in re.finditer(r'href="(/vodplay/\d+-\d+-\d+/)"[^>]*>([^<]{1,40})</a>', h):
                n = html.unescape(m.group(2).strip())
                u = self._abs(m.group(1))
                if n and u and u not in seen_url and 'thumbnail' not in h[max(0, m.start() - 300):m.start()].lower():
                    seen_url.add(u)
                    plays.append('{}${}'.format(n, u))
            if not plays:
                plays.append('正片${}/vodplay/{}-1-1/'.format(self.host, vid))
            vod = {
                'vod_id': vid,
                'vod_name': name,
                'vod_pic': self._pick_pic(h),
                'vod_content': '',
                'vod_play_from': '天外精品',
                'vod_play_url': '#'.join(plays),
            }
            return {'list': [vod]}
        except Exception:
            return {'list': []}

    def searchContent(self, key, quick=None, pg='1'):
        try:
            pg = int(pg) if str(pg).isdigit() else 1
            key = quote(key, safe='')
            if pg <= 1:
                url = '{}/vodsearch/{}-------------.html'.format(self.host, key)
            else:
                url = '{}/vodsearch/{}----------{}---.html'.format(self.host, key, pg)
            lst = self._parse_vod_list(self._fetch(url))
            pagecount = pg + 1 if len(lst) >= 16 else pg
            return {'list': lst, 'page': pg, 'pagecount': pagecount, 'limit': 16, 'total': 9999}
        except Exception:
            return {'list': [], 'page': 1, 'pagecount': 1, 'limit': 16, 'total': 0}

    def _parse_player_json(self, h, varname):
        m = re.search(r'var\s+' + varname + r'\s*=\s*', h)
        if not m:
            return None
        seg = h[m.end():m.end() + 12000]
        start = seg.find('{')
        if start < 0:
            return None
        depth, i = 0, start
        while i < len(seg):
            c = seg[i]
            if c == '\\':
                i += 2
                continue
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(seg[start:i + 1])
                    except Exception:
                        return None
            i += 1
        return None

    def _decode_url(self, url, encrypt):
        if not url:
            return ''
        try:
            from urllib.parse import unquote
            if encrypt == 1:
                return unquote(url)
            if encrypt == 2:
                import base64
                return unquote(base64.b64decode(unquote(url)).decode('utf-8', errors='ignore'))
        except Exception:
            pass
        return url

    def playerContent(self, flag, id, vipFlags=None):
        try:
            if id.startswith('/'):
                id = self._abs(id)
            h = self._fetch(id)
            url = ''
            data = self._parse_player_json(h, 'player_aaaa') or self._parse_player_json(h, 'player_data')
            if data and data.get('url'):
                url = self._decode_url(data['url'].replace('\\/', '/'), data.get('encrypt', 0))
                if url and not url.startswith('http'):
                    url = self._abs(url)
            if url and self.isVideoFormat(url):
                return {'parse': 0, 'url': url,
                        'header': json.dumps({'User-Agent': self.UA, 'Referer': id})}
            return {'parse': 1, 'url': id}
        except Exception:
            return {'parse': 1, 'url': id}

    def localProxy(self, param):
        return [200, 'text/plain; charset=utf-8', '']

    def action(self, action):
        return {}

    def liveContent(self):
        return {}

    def manualVideoCheck(self):
        return False


if __name__ == '__main__':
    sp = Spider()
    sp.init()
    print('== home ==', len(sp.homeContent(True)['class']), '分类')
    print('== category p1/p2 ==')
    c1 = sp.categoryContent('70', '1', True, {})
    c2 = sp.categoryContent('70', '2', True, {})
    id1 = {x['vod_id'] for x in c1['list']}
    id2 = {x['vod_id'] for x in c2['list']}
    print('p1:', len(c1['list']), 'p2:', len(c2['list']), '重叠:', len(id1 & id2), 'pagecount:', c1['pagecount'])
    print('首条:', c1['list'][0]['vod_name'][:30] if c1['list'] else None)
    print('== search p1/p2 ==')
    s1 = sp.searchContent('自慰', pg='1')
    s2 = sp.searchContent('自慰', pg='2')
    print('p1:', len(s1['list']), 'p2:', len(s2['list']))
    print('== detail/player ==')
    d = sp.detailContent([c1['list'][0]['vod_id']])['list'][0]
    print('标题:', d['vod_name'][:30], '| 播放源:', len(d['vod_play_url'].split('#')))
    p = sp.playerContent('', d['vod_play_url'].split('#')[0].split('$')[1])
    print('parse:', p['parse'], '| m3u8:', p['url'].split('?')[0].endswith('.m3u8'), '|', p['url'][:60])
    print('ALL DONE')
