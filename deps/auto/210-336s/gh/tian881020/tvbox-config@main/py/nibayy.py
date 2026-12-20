# -*- coding: utf-8 -*-
"""[影视]泥巴影院 (www.nibayy.com) TVBox/Py影视 py 源, type=3。

站点形态 (2026-12-17 实测): MacCMS + stui 模板 SSR, 游客可播。
  首页   GET /
  分类   GET /tags/{tid}-{area}-------{pg}---{year}.html  (12 槽, 页码第 9 槽, 年份第 12 槽)
         子分类是独立 tid (电影 5-11 / 电视剧 12-16 / 短剧 22-31), 筛选 sub 覆盖 tid
  搜索   GET /search/{wd}----------{pg}---.html          (14 槽, 页码第 11 槽)
  详情   GET /post/{id}.html   线路组 stui-vodlist__head + stui-content__playlist
  播放   GET /play/{id}-{sid}-{nid}.html  player_data JSON, encrypt=0, url 为 m3u8 直链
         实测红牛云(hnm3u8)直链 200 可播; 部分线路 CDN 对境外 IP 回 403 region denied,
         手机国内网络以真机为准, 线路保持站点顺序(红牛云在前)。

规矩: 首页快照秒开 + 后台线程刷新; 移动 UA(Redmi Turbo 3); 单请求 5s / 单接口总时限 12s;
失败返回「加载失败:原因」占位条目不空白; 失败响应不缓存(成功缓存 5 分钟)。
"""
import base64
import html as _html
import json
import re
import sys
import threading
import time
from urllib.parse import quote, unquote, urljoin

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    import requests as _rq

    class BaseSpider(object):
        def fetch(self, url, params=None, cookies=None, headers=None, timeout=5,
                  verify=True, stream=False, allow_redirects=True):
            rsp = _rq.get(url, params=params, cookies=cookies, headers=headers,
                          timeout=timeout, verify=verify, stream=stream,
                          allow_redirects=allow_redirects)
            rsp.encoding = 'utf-8'
            return rsp

        def log(self, *args):
            pass

HOST = 'https://www.nibayy.com'
UA = ('Mozilla/5.0 (Linux; Android 14; 24069RA21C Build/UKQ1.230804.001) '
      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 '
      'Mobile Safari/537.36')  # Redmi Turbo 3
REQ_TIMEOUT = 5      # 单请求秒
TOTAL_LIMIT = 12     # 单接口总时限秒
CACHE_TTL = 300

CLASSES = [('1', '电影'), ('2', '电视剧'), ('3', '综艺'), ('4', '动漫'),
           ('21', '短剧'), ('6', '最近更新')]
SUBS = {
    '1': [('5', '动作片'), ('6', '喜剧片'), ('7', '爱情片'), ('8', '科幻片'),
          ('9', '恐怖片'), ('10', '剧情片'), ('11', '战争片')],
    '2': [('12', '国产剧'), ('13', '港台剧'), ('14', '欧美剧'), ('15', '日韩剧'),
          ('16', '海外剧')],
    '21': [('22', '古装剧'), ('23', '都市剧'), ('24', '穿越剧'), ('25', '总裁剧'),
           ('26', '民国剧'), ('27', '反转剧'), ('28', '悬疑剧'), ('29', '女恋剧'),
           ('30', '擦边剧'), ('31', 'AI漫剧')],
}
AREAS = {
    '1': ['大陆', '香港', '台湾', '美国', '法国', '英国', '日本', '韩国', '泰国',
          '印度', '西班牙', '加拿大', '俄罗斯', '新加坡', '其它'],
    '2': ['大陆', '香港', '台湾', '美国', '法国', '英国', '日本', '韩国', '泰国',
          '印度', '西班牙', '加拿大', '俄罗斯', '新加坡', '其它'],
    '3': ['大陆', '香港', '美国', '台湾', '韩国', '日本'],
    '4': ['大陆', '香港', '美国', '台湾', '韩国', '日本'],
    '21': ['大陆', '香港', '美国', '台湾', '韩国', '日本'],
}
YEARS = [str(y) for y in range(2026, 2009, -1)]

# 首页快照 (2026-12-17 抓取): 秒开用, 后台刷新成功后替换
SNAPSHOT = [{"vod_id": "584967", "vod_name": "不为人知的故事", "vod_pic": "https://www.nibayy.com/upload/vod/20261203-1/589a896b6e85f5510131b8a3c2c7e27e.jpg", "vod_remarks": "全21集"}, {"vod_id": "587882", "vod_name": "复仇者联盟5", "vod_pic": "https://img.dytt-tupian.com/upload/vod/20261216-1/ec43a793e76ba477b0ddfe5509f45298.jpg", "vod_remarks": "更新TC"}, {"vod_id": "587884", "vod_name": "公元元年", "vod_pic": "https://img.dytt-tupian.com/upload/vod/20261216-1/ce4bfe4654015d7ebc9129d3e577ad79.jpg", "vod_remarks": "更新TC"}, {"vod_id": "587000", "vod_name": "胜意昭华", "vod_pic": "https://pic.youkupic.com/upload/vod/20261210-1/b4c2232ef952250c0b75914d0e95b7a5.jpg", "vod_remarks": "更新16集"}, {"vod_id": "587568", "vod_name": "大事件2026", "vod_pic": "https://pic.youkupic.com/upload/vod/20261214-1/7436b2e8a28caf49a5c02505f80e80b3.jpg", "vod_remarks": "更新18集"}, {"vod_id": "587685", "vod_name": "厨娘·雪见问情", "vod_pic": "https://p.bfp261211.com/upload/pub2-media/upload/vod/20261215-1/e6386447297790e05a4f91adada9b3a2.png", "vod_remarks": "更新20集"}, {"vod_id": "587688", "vod_name": "桂北十九日·绝境归队", "vod_pic": "https://shandianpic.vip/upload/vod/20261215-1/c3ddd3756c1d5a1b0ee5ef4554be3ba4.jpg", "vod_remarks": "更新09集"}, {"vod_id": "587564", "vod_name": "我的大小姐", "vod_pic": "https://p.bfp261211.com/upload/pub2-media/upload/vod/20261214-1/10cda14023c9668ac834d5ffa6e308ad.webp", "vod_remarks": "更新16集"}, {"vod_id": "587113", "vod_name": "北派笔记第二季", "vod_pic": "https://hongniuzyimage.com/cover/e90313c91aaa61e44a385a1679557177.jpg", "vod_remarks": "更新23集"}, {"vod_id": "491947", "vod_name": "欲望的陷阱", "vod_pic": "https://img.picbf.com/upload/vod/20260811-1/dace71234257cc3c1a442db7e4f09984.webp", "vod_remarks": "更新80集"}, {"vod_id": "494699", "vod_name": "相棒第25季", "vod_pic": "https://p.bfvp26.com/upload/vod/20261025-1/7dec4c5d6fdbce8a04391d0eaefa680d.webp", "vod_remarks": "更新07集"}, {"vod_id": "466279", "vod_name": "奇遇", "vod_pic": "https://vod.dyttimage.com/upload/vod/20250819-1/876ecd2951634b119482e49b28d9ab72.jpg", "vod_remarks": "更新BD"}, {"vod_id": "492184", "vod_name": "欢迎来龙餐馆", "vod_pic": "https://hongniuzyimage.com/cover/12c1ec2f762e0fd6ab5ccffd27ba8465.jpg", "vod_remarks": "BD"}, {"vod_id": "465875", "vod_name": "长安的荔枝", "vod_pic": "https://hongniuzyimage.com/cover/ed5eecb2dcefeff8d100bfc1a5ea644b.jpg", "vod_remarks": "BD"}, {"vod_id": "494194", "vod_name": "什么意思夫妇", "vod_pic": "https://hongniuzyimage.com/cover/c3101780f81c15ad09ad901e98c68fc4.jpg", "vod_remarks": "BD"}, {"vod_id": "494364", "vod_name": "鲸口脱险", "vod_pic": "https://p.bfvp26.com/upload/vod/20261016-1/175ead1c3e8e2b05a2c4dc60efafa563.webp", "vod_remarks": "BD"}, {"vod_id": "479167", "vod_name": "镖人：风起大漠", "vod_pic": "https://hongniuzyimage.com/cover/23050b6f7c682f27f2355d4c78165b76.jpg", "vod_remarks": "BD"}, {"vod_id": "492839", "vod_name": "空枪", "vod_pic": "https://hongniuzyimage.com/cover/2bbec421fcd12da5388b64aad63ee0a2.jpg", "vod_remarks": "BD"}, {"vod_id": "494632", "vod_name": "泥面人", "vod_pic": "https://hongniuzyimage.com/cover/bd97a8a3eeacdf7f7ecc108a63e3749a.jpg", "vod_remarks": "BD"}, {"vod_id": "585718", "vod_name": "夜行司机", "vod_pic": "https://p.bfp261112.com/upload/pub2-media/upload/vod/20261201-1/7a621256bebbbc0440822de931c5b1e2.webp", "vod_remarks": "更新BD"}, {"vod_id": "493499", "vod_name": "OK老板娘2", "vod_pic": "https://img.picbf.com/upload/vod/20260925-fix/d8f7688bf4f765d027376246936318cf.jpg", "vod_remarks": "BD"}, {"vod_id": "489490", "vod_name": "功夫女足", "vod_pic": "https://hongniuzyimage.com/cover/9875c52ef5d540a78c772457ee1cc70b.jpg", "vod_remarks": "BD"}, {"vod_id": "494339", "vod_name": "街头霸王2026", "vod_pic": "https://img.dytt-tupian.com/upload/vod/20261015-1/b5d256738c12722b8d5393c904d3d70f.jpg", "vod_remarks": "BD"}, {"vod_id": "583376", "vod_name": "多喜一家人", "vod_pic": "https://hongniuzyimage.com/cover/e710549329cbc30d8cfa23cdd4b97f2f.jpg", "vod_remarks": "全34集"}]


def _clean(s):
    s = re.sub(r'<[^>]+>', ' ', str(s or ''))
    return re.sub(r'\s+', ' ', _html.unescape(s)).strip()


def _safe(s):
    return str(s or '').replace('$', '＄').replace('#', '＃').strip()


class Spider(BaseSpider):
    def __init__(self, *args, **kwargs):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self._cache = {}          # url -> (ts, text) 只存成功
        self._lock = threading.Lock()
        self._home_list = None    # 后台刷新后的首页
        self._refreshing = False

    def init(self, extend=''):
        pass

    def getName(self):
        return '[影视]泥巴影院'

    def getDependence(self):
        return []

    def destroy(self):
        self._cache = {}

    # ---------------- 请求层 ----------------
    def _headers(self, referer=None):
        return {'User-Agent': UA, 'Referer': referer or (HOST + '/'),
                'Accept': 'text/html,application/xhtml+xml,*/*'}

    def _get(self, url, deadline):
        """成功返回 text; 失败抛 RuntimeError(原因). 失败不缓存."""
        with self._lock:
            hit = self._cache.get(url)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return hit[1]
        last = '未知错误'
        while True:
            remain = deadline - time.time()
            if remain <= 0.3:
                raise RuntimeError(last)
            try:
                rsp = self.fetch(url, headers=self._headers(),
                                 timeout=min(REQ_TIMEOUT, remain))
                status = getattr(rsp, 'status_code', 0)
                text = getattr(rsp, 'text', '') or ''
                if status == 200 and len(text) > 500:
                    with self._lock:
                        self._cache[url] = (time.time(), text)
                    return text
                last = 'HTTP %s' % status if status else '空响应'
                if status in (403, 404):
                    raise RuntimeError(last)
            except RuntimeError:
                raise
            except Exception as e:
                name = type(e).__name__
                last = '超时' if 'Timeout' in name else '连接失败(%s)' % name
            if deadline - time.time() <= 0.3:
                raise RuntimeError(last)
            time.sleep(0.3)

    def _deadline(self):
        return time.time() + TOTAL_LIMIT

    # ---------------- 解析 ----------------
    def _cards(self, text):
        out, seen = [], set()
        for m in re.finditer(
                r'href="/post/(\d+)\.html" title="([^"]*)" data-original="([^"]*)"',
                text or ''):
            vid, title, pic = m.group(1), _clean(m.group(2)), m.group(3)
            if vid in seen or not title:
                continue
            seen.add(vid)
            tail = text[m.end():m.end() + 600]
            r = (re.search(r'pic-text[^>]*>([^<]+)<', tail) or
                 re.search(r'class="score pull-right">([^<]+)<', tail))
            out.append({'vod_id': vid, 'vod_name': title,
                        'vod_pic': urljoin(HOST + '/', pic),
                        'vod_remarks': _clean(r.group(1)) if r else ''})
        return out

    @staticmethod
    def _fail_item(reason):
        return {'vod_id': 'error', 'vod_name': '加载失败:%s' % reason,
                'vod_pic': '', 'vod_remarks': '点返回重试'}

    @staticmethod
    def _page(pg):
        try:
            return max(int(str(pg)), 1)
        except Exception:
            return 1

    @staticmethod
    def _extend(extend):
        if isinstance(extend, dict):
            return extend
        if isinstance(extend, str) and extend.strip().startswith('{'):
            try:
                d = json.loads(extend)
                return d if isinstance(d, dict) else {}
            except Exception:
                return {}
        return {}

    # ---------------- 首页: 快照秒开 + 后台刷新 ----------------
    def _refresh_home_bg(self):
        with self._lock:
            if self._refreshing:
                return
            self._refreshing = True

        def run():
            try:
                text = self._get(HOST + '/', self._deadline())
                cards = self._cards(text)
                if cards:
                    with self._lock:
                        self._home_list = cards[:48]
            except Exception:
                pass  # 刷新失败保留快照, 不缓存失败
            finally:
                with self._lock:
                    self._refreshing = False
        threading.Thread(target=run, daemon=True).start()

    def _filters(self):
        filters = {}
        for tid, _name in CLASSES:
            groups = []
            if tid in SUBS:
                groups.append({'key': 'sub', 'name': '类型', 'value':
                               [{'n': '全部', 'v': ''}] +
                               [{'n': n, 'v': v} for v, n in SUBS[tid]]})
            if tid in AREAS:
                groups.append({'key': 'area', 'name': '地区', 'value':
                               [{'n': '全部', 'v': ''}] +
                               [{'n': a, 'v': a} for a in AREAS[tid]]})
                groups.append({'key': 'year', 'name': '年份', 'value':
                               [{'n': '全部', 'v': ''}] +
                               [{'n': y, 'v': y} for y in YEARS]})
            filters[tid] = groups
        return filters

    def homeContent(self, filter=None):
        self._refresh_home_bg()
        with self._lock:
            lst = self._home_list or [dict(x) for x in SNAPSHOT]
        return {'class': [{'type_id': t, 'type_name': n} for t, n in CLASSES],
                'filters': self._filters(), 'list': lst}

    def homeVideoContent(self):
        self._refresh_home_bg()
        with self._lock:
            lst = self._home_list or [dict(x) for x in SNAPSHOT]
        return {'list': lst}

    # ---------------- 分类 / 搜索 ----------------
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        page = self._page(pg)
        tid = str(tid or '1')
        ext = self._extend(extend)
        try:
            if tid == '6':  # 最近更新: /list/6.html 单页
                if page > 1:
                    return {'list': [], 'page': page, 'pagecount': 1,
                            'limit': 48, 'total': 48}
                text = self._get(HOST + '/list/6.html', self._deadline())
                cards = self._cards(text)
                if not cards:
                    raise RuntimeError('无数据')
                return {'list': cards, 'page': 1, 'pagecount': 1,
                        'limit': len(cards), 'total': len(cards)}
            real_tid = str(ext.get('sub') or tid)
            slots = [real_tid, quote(str(ext.get('area') or '')),
                     '', '', '', '', '', '', str(page), '', '',
                     str(ext.get('year') or '')]
            url = HOST + '/tags/' + '-'.join(slots) + '.html'
            cards = self._cards(self._get(url, self._deadline()))
            if not cards:
                raise RuntimeError('无数据(该筛选下暂无影片)' if page == 1
                                   else '已到最后一页')
            return {'list': cards, 'page': page,
                    'pagecount': page + 1 if len(cards) >= 24 else page,
                    'limit': 24, 'total': page * 24}
        except Exception as e:
            return {'list': [self._fail_item(str(e))], 'page': page,
                    'pagecount': page, 'limit': 24, 'total': 24}

    def searchContent(self, key, quick=False, pg='1'):
        page = self._page(pg)
        wd = str(key or '').strip()
        if not wd:
            return {'list': [self._fail_item('关键词为空')], 'page': page,
                    'pagecount': page, 'limit': 24, 'total': 0}
        try:
            slots = [quote(wd)] + [''] * 9 + [str(page)] + [''] * 3
            url = HOST + '/search/' + '-'.join(slots) + '.html'
            cards = self._cards(self._get(url, self._deadline()))
            if not cards:
                raise RuntimeError('未搜到「%s」' % wd if page == 1
                                   else '已到最后一页')
            return {'list': cards, 'page': page,
                    'pagecount': page + 1 if len(cards) >= 24 else page,
                    'limit': 24, 'total': page * 24}
        except Exception as e:
            return {'list': [self._fail_item(str(e))], 'page': page,
                    'pagecount': page, 'limit': 24, 'total': 0}

    # ---------------- 详情 ----------------
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ''
        m = re.search(r'(\d+)', str(ids or ''))
        vid = m.group(1) if m else ''
        if not vid or vid == 'error':
            return {'list': [{'vod_id': 'error', 'vod_name': '加载失败:无效ID',
                              'vod_pic': '', 'vod_play_from': '提示',
                              'vod_play_url': '加载失败:无效ID$error'}]}
        try:
            text = self._get('%s/post/%s.html' % (HOST, vid), self._deadline())
        except Exception as e:
            return {'list': [{'vod_id': vid,
                              'vod_name': '加载失败:%s' % e, 'vod_pic': '',
                              'vod_play_from': '提示',
                              'vod_play_url': '加载失败:%s$error' % e}]}
        title = ''
        mt = re.search(r'stui-content__detail">\s*<h1[^>]*>(.*?)</h1>', text, re.S)
        if mt:
            title = _clean(mt.group(1))
        pic = ''
        mp = re.search(r'data-original="([^"]+)"[^>]*>\s*</a>\s*</div>\s*'
                       r'<div class="stui-content__detail">', text)
        if not mp:
            mp = re.search(r'data-original="([^"]+)"', text)
        if mp:
            pic = urljoin(HOST + '/', mp.group(1))

        def field(label):
            mm = re.search(label + r'：</span>(.*?)</p>', text, re.S)
            return _clean(mm.group(1)) if mm else ''
        content = ''
        mc = re.search(r'detail-content"[^>]*>(.*?)</span>', text, re.S)
        if mc:
            content = _clean(mc.group(1))
        lines, segs = [], []
        for g in re.finditer(
                r'stui-vodlist__head">.*?<h4>(.*?)</h4>\s*'
                r'<ul class="stui-content__playlist[^"]*">(.*?)</ul>',
                text, re.S):
            name = _safe(_clean(g.group(1))) or '线路'
            eps = []
            for a in re.finditer(
                    r'href="/play/(\d+-\d+-\d+)\.html"[^>]*>(.*?)</a>',
                    g.group(2), re.S):
                ep_name = _safe(_clean(a.group(2))) or '播放'
                eps.append('%s$%s' % (ep_name, a.group(1)))
            if eps:
                if name in lines:
                    name = '%s%d' % (name, len(lines) + 1)
                lines.append(name)
                segs.append('#'.join(eps))
        vod = {'vod_id': vid, 'vod_name': title or ('影片' + vid),
               'vod_pic': pic, 'type_name': field('类型'),
               'vod_year': field('年份'), 'vod_area': field('地区'),
               'vod_remarks': field('状态'), 'vod_actor': field('演员'),
               'vod_director': field('导演'), 'vod_content': content,
               'vod_play_from': '$$$'.join(lines) if lines else '提示',
               'vod_play_url': '$$$'.join(segs) if segs
               else '加载失败:详情页无播放线路$error'}
        return {'list': [vod]}

    # ---------------- 播放 ----------------
    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or '').strip()
        m = re.search(r'(\d+-\d+-\d+)', raw)
        play_id = m.group(1) if m else ''
        play_page = ('%s/play/%s.html' % (HOST, play_id)) if play_id else HOST + '/'
        header = {'User-Agent': UA, 'Referer': HOST + '/'}
        if not play_id:
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': play_page,
                    'header': header, 'msg': '加载失败:无效播放ID'}
        try:
            text = self._get(play_page, self._deadline())
            url = self._extract_url(text)
            if url and re.search(r'\.(m3u8|mp4|flv|webm)(\?|$)', url, re.I):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                        'header': header,
                        'format': 'application/x-mpegURL'
                        if '.m3u8' in url else ''}
            if url:
                return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url,
                        'header': header}
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': play_page,
                    'header': header, 'msg': '加载失败:播放页无直链,交壳嗅探'}
        except Exception as e:
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': play_page,
                    'header': header, 'msg': '加载失败:%s,交壳嗅探' % e}

    @staticmethod
    def _extract_url(text):
        m = re.search(r'player_data\s*=\s*(\{.*?\})\s*</script>', text or '', re.S)
        if m:
            try:
                d = json.loads(m.group(1))
                url = str(d.get('url') or '')
                enc = str(d.get('encrypt') or '0')
                if url and enc in ('1', '2'):
                    try:
                        url = base64.b64decode(url).decode('utf-8', 'replace')
                        if enc == '2':
                            url = unquote(url)
                    except Exception:
                        pass
                if url.startswith('http'):
                    return url
            except Exception:
                pass
        m = re.search(r'https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*', text or '')
        return m.group(0) if m else ''

    # ---------------- 可选接口 ----------------
    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|webm|ts)(\?|$)',
                              str(url or ''), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, 'text/plain', b'', {}]

    def action(self, action):
        return ''
