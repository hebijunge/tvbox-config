# -*- coding: utf-8 -*-
# Fikfapcams（zh.fikfapcams.com）— TVBox py 源（直播 cam 站，与 Stripchat 同 doppiocdn 后端）
# 实测 2026-10-30:
#   列表: GET /api/front/models?limit=60&offset={n}&primaryTag={girls|men|couples|trans}
#         标签过滤加 &filterGroupTags=[["<tagId>"]]（URL 编码）；filteredCount 为过滤后总数（站方上限 1000）
#   注意: 站方对请求头敏感，无完整浏览器 Accept 头直接 406 空回包，必须带全套头
#   卡片: username / previewUrlThumbSmall（真图）/ viewersCount / country / status
#   详情: 免抓——vod_id 打包 username|streamName|pic
#   播放: 主清单 https://edge-hls.doppiocdn.media/hls/{streamName}/master/{streamName}_auto.m3u8
#         → 取变体 → 变体 URL 追加 &pkey=<播放器常量> 才是真直播媒体清单；
#         不带 pkey 时 CDN 只回 24 秒广告环（#EXT-X-MOUFLON-ADVERT + ENDLIST），
#         源内按「含 #EXTM3U 且无 ADVERT/ENDLIST」验真流，假流不下发。
#         pkey 从房间页配置 mmpVersion → mmp.doppiocdn.com/player/mmp/{版本}/main.js 现取，
#         版本轮换时自动刷新（当前 v2.14.0）。
#   搜索: search= 参数被站方忽略，源内在四分区各取前 90 热门按用户名本地过滤（pagecount=1）

import re
import ssl
import time
import json
import gzip
import urllib.request
import urllib.parse
from http.cookiejar import CookieJar

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


class Spider(BaseSpider):

    # (type_id, 名称)：g:=分区（primaryTag），t:=标签（filterGroupTags，primaryTag 固定 girls）
    CATS = [
        ('g:girls', '女生'), ('g:couples', '情侣'), ('g:men', '男生'), ('g:trans', '跨性别'),
        ('t:tagLanguageChinese', '中文主播'), ('t:autoTagNew', '新主播'),
        ('t:ethnicityAsian', '亚洲'), ('t:ethnicityLatino', '拉丁'),
        ('t:ethnicityEbony', '黑人'), ('t:ethnicityWhite', '白人'),
        ('t:ageTeen', '青年18+'), ('t:ageYoung', '年轻'), ('t:ageMilf', '熟女'),
        ('t:ageMature', '成熟'),
        ('t:bodyTypePetite', '娇小'), ('t:bodyTypeAthletic', '运动型'),
        ('t:bodyTypeCurvy', '丰满'), ('t:bodyTypeBBW', '大码'),
        ('t:specificsBigTits', '巨乳'), ('t:specificsBigAss', '巨臀'),
        ('t:subcultureBdsm', 'BDSM'), ('t:autoTagVr', 'VR直播'),
        ('t:mobile', '手机播'), ('t:interactiveToys', '互动玩具'),
    ]

    PAGE_SIZE = 60
    _PKEY = None  # 运行时现取，失效自动刷新

    def __init__(self):
        self.site_url = 'https://zh.fikfapcams.com'
        self.api = 'https://zh.fikfapcams.com/api/front/models'
        self.headers = {
            'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                           'AppleWebKit/537.36 (KHTML, like Gecko) '
                           'Chrome/120.0.0.0 Safari/537.36'),
            'Accept': ('text/html,application/xhtml+xml,application/xml;q=0.9,'
                       'image/avif,image/webp,*/*;q=0.8'),
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Connection': 'keep-alive',
        }
        self.cookie_jar = CookieJar()
        self.opener = self._build_opener()
        self._throttle = 0.4
        self._last_req = 0.0

    def _build_opener(self):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ctx),
            urllib.request.HTTPCookieProcessor(self.cookie_jar))

    def init(self, extend=''):
        return True

    def getName(self):
        return 'Fikfapcams'

    # ---------- 网络层 ----------
    # 本站对 Python urllib 直接发包会掐连接（IncompleteRead），优先走基类 self.fetch
    #（App 自带 requests 栈，实测 200 正常），自带 opener 仅作兜底。
    def _fetch(self, url, referer=None, timeout=15, accept_json=False):
        headers = dict(self.headers)
        if accept_json:
            headers['Accept'] = 'application/json, text/plain, */*'
            headers['X-Requested-With'] = 'XMLHttpRequest'
        if referer:
            headers['Referer'] = referer
        gap = time.time() - self._last_req
        if gap < self._throttle:
            time.sleep(self._throttle - gap)
        self._last_req = time.time()
        # 1) 基类 fetch（App 自带栈）
        try:
            fn = getattr(self, 'fetch', None)
            if callable(fn):
                r = fn(url, headers=headers)
                txt = getattr(r, 'text', '') or ''
                if len(txt) > 100:
                    return txt
        except Exception:
            pass
        # 2) 自带 opener 兜底
        for _ in range(3):
            try:
                req = urllib.request.Request(url, headers=headers)
                with self.opener.open(req, timeout=timeout) as resp:
                    raw = resp.read()
                    if (resp.headers.get('Content-Encoding') or '') == 'gzip':
                        try:
                            raw = gzip.decompress(raw)
                        except Exception:
                            pass
                    if not raw:
                        raise IOError('empty')
                    return raw.decode('utf-8', errors='ignore')
            except Exception:
                time.sleep(0.5)
        return ''

    def _api(self, params):
        qs = urllib.parse.urlencode(params)
        txt = self._fetch(self.api + '?' + qs, referer=self.site_url + '/',
                          accept_json=True)
        try:
            return json.loads(txt) if txt else {}
        except Exception:
            return {}

    # ---------- 列表 ----------
    def _models(self, tid, page):
        if tid.startswith('t:'):
            params = {'limit': self.PAGE_SIZE,
                      'offset': (page - 1) * self.PAGE_SIZE,
                      'primaryTag': 'girls',
                      'filterGroupTags': json.dumps([[tid[2:]]], separators=(',', ':'))}
        else:
            params = {'limit': self.PAGE_SIZE,
                      'offset': (page - 1) * self.PAGE_SIZE,
                      'primaryTag': tid[2:]}
        d = self._api(params)
        models = d.get('models') or []
        total = d.get('filteredCount') or d.get('totalCount') or 0
        try:
            total = int(total)
        except Exception:
            total = 0
        return models, total

    def _card(self, m):
        username = m.get('username') or ''
        sid = str(m.get('streamName') or m.get('id') or '')
        pic = m.get('previewUrlThumbSmall') or m.get('avatarUrl') or ''
        viewers = m.get('viewersCount')
        country = (m.get('country') or '').upper()
        status = m.get('status') or ''
        remarks = []
        if country:
            remarks.append(country)
        if isinstance(viewers, int) and viewers >= 0:
            remarks.append('%d在看' % viewers)
        if status and status != 'public':
            remarks.append(status)
        return {'vod_id': '%s|%s|%s' % (username, sid, pic),
                'vod_name': username,
                'vod_pic': pic,
                'vod_remarks': ' '.join(remarks)}

    def _pagecount(self, total, page):
        if total and total > 0:
            pc = (min(total, 1000) + self.PAGE_SIZE - 1) // self.PAGE_SIZE
            return max(pc, 1)
        return page + 1

    # ---------- 接口 ----------
    def homeContent(self, filter):
        classes = [{'type_id': tid, 'type_name': name} for tid, name in self.CATS]
        result = {'class': classes, 'filters': {}}
        try:
            models, _ = self._models('g:girls', 1)
            result['list'] = [self._card(m) for m in models[:20]]
        except Exception:
            result['list'] = []
        return result

    def homeVideoContent(self):
        return {'list': self.homeContent(False).get('list', [])}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg or 1)
        try:
            models, total = self._models(tid, page)
            lst = [self._card(m) for m in models]
        except Exception:
            lst, total = [], 0
        pc = self._pagecount(total, page)
        return {'list': lst, 'page': page, 'pagecount': pc,
                'limit': self.PAGE_SIZE, 'total': min(total or pc * self.PAGE_SIZE, 1000)}

    def detailContent(self, ids):
        parts = str(ids[0]).split('|')
        username = parts[0] if len(parts) > 0 else ''
        sid = parts[1] if len(parts) > 1 else ''
        pic = parts[2] if len(parts) > 2 else ''
        vod = {'vod_id': ids[0], 'vod_name': username, 'vod_pic': pic,
               'vod_play_from': 'Fikfapcams直播',
               'vod_play_url': '直播$%s|%s' % (username, sid)}
        return {'list': [vod]}

    def searchContent(self, key, quick, pg='1'):
        # search= 被站方忽略：四分区各取前 90 热门，本地按用户名过滤
        kw = (key or '').strip().lower()
        seen, out = set(), []
        try:
            for tid, _ in self.CATS[:4]:
                d = self._api({'limit': 90, 'offset': 0, 'primaryTag': tid[2:]})
                for m in d.get('models') or []:
                    un = (m.get('username') or '')
                    if kw and kw not in un.lower():
                        continue
                    if un in seen:
                        continue
                    seen.add(un)
                    out.append(self._card(m))
                if len(out) >= 200:
                    break
        except Exception:
            pass
        return {'list': out, 'page': 1, 'pagecount': 1,
                'limit': len(out), 'total': len(out)}

    # ---------- 播放 ----------
    def _get_pkey(self, username=''):
        if self._PKEY:
            return self._PKEY
        ver = ''
        try:
            if username:
                html = self._fetch('%s/%s' % (self.site_url, username),
                                   referer=self.site_url + '/')
                m = re.search(r'"mmpVersion"\s*:\s*"([^"]+)"', html)
                if m:
                    ver = m.group(1)
        except Exception:
            pass
        ver = ver or 'v2.14.0'
        try:
            js = self._fetch(
                'https://mmp.doppiocdn.com/player/mmp/%s/main.js' % ver,
                referer=self.site_url + '/')
            m = re.search(r'searchParams\.set\(\s*"pkey"\s*,\s*"([A-Za-z0-9]{8,64})"\s*\)', js)
            if m:
                self._PKEY = m.group(1)
        except Exception:
            pass
        return self._PKEY or ''

    @staticmethod
    def _is_real_stream(txt):
        return bool(txt) and '#EXTM3U' in txt and \
            'ADVERT' not in txt.upper() and 'ENDLIST' not in txt

    def _with_pkey(self, url, pkey):
        sep = '&' if '?' in url else '?'
        return '%s%spkey=%s' % (url, sep, pkey)

    def playerContent(self, flag, id, vipFlags):
        parts = str(id).split('|')
        username = parts[0] if parts else ''
        sid = parts[1] if len(parts) > 1 else ''
        headers = dict(self.headers)
        headers['Referer'] = '%s/%s' % (self.site_url, username) if username else self.site_url + '/'
        room_url = '%s/%s' % (self.site_url, username) if username else self.site_url + '/'

        def try_variants(pkey):
            master = ('https://edge-hls.doppiocdn.media/hls/%s/master/%s_auto.m3u8'
                      % (sid, sid))
            txt = self._fetch(master, referer=headers['Referer'])
            if not txt or '#EXTM3U' not in txt:
                return None
            variants = []
            lines = txt.splitlines()
            for i, ln in enumerate(lines):
                if ln.startswith('#EXT-X-STREAM-INF') and i + 1 < len(lines):
                    u = lines[i + 1].strip()
                    if u and not u.startswith('#'):
                        variants.append(u)
            for vurl in variants:
                real = self._with_pkey(vurl, pkey)
                media = self._fetch(real, referer=headers['Referer'])
                if self._is_real_stream(media):
                    return real
            return None

        if sid:
            pkey = self._get_pkey(username)
            if pkey:
                hit = try_variants(pkey)
                if hit:
                    return {'parse': 0, 'url': hit, 'header': headers}
            # pkey 可能轮换：清掉重取再试一次
            self._PKEY = None
            pkey = self._get_pkey(username)
            if pkey:
                hit = try_variants(pkey)
                if hit:
                    return {'parse': 0, 'url': hit, 'header': headers}
        # 兜底：交壳内嗅探房间页
        return {'parse': 1, 'url': room_url, 'header': headers}

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def localProxy(self, params):
        return [200, 'text/plain', '']

    def destroy(self):
        pass
