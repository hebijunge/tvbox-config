#!/usr/bin/env python
# -*- coding: utf-8 -*-
# 骚火电影（shdy2.com）T4 检修版
# 检修范围：转 T4 契约 + 修 bug + 展示文字转简体 + 加载提速 + 分类补全。
# 在线取证（2026-10-27）确认：
#   分类 /list/1.html 电影、/list/2.html 电视剧、/list/3.html 综艺、/list/4.html 动漫，
#   /top.html 排行榜、/new.html 最近更新，翻页 ?page=N；
#   列表 li：(div.v_img>a[title]>img[data-original]) + div.v_note + p.v_title>a；
#   详情：section.v_info_box>p “地区 / 年份 / 类型 / 导演:x / 主演:x,y”，
#         div.play_from>ul.from_list 为线路名，ul.play_list 内 a[href=/play/..] 为剧集；
#         p.p_txt 为剧情简介（已剔除站点推广尾句）；
#   播放：播放页内嵌 iframe 指向外部播放器，须读 window.__HHJX_BOOTSTRAP__
#         （url/t/key）后 POST {播放器域}/api/parse 换取直链（m3u8 或 mp4）。
# Jython 2.7 兼容：无 f-string/类型注解，顶层仅标准库；网络走 opener。

import re
import json
import time
import gzip

try:
    import urllib.request as _urlreq
    import http.cookiejar as _cookiejar
    from urllib.parse import quote as _quote_raw
    from urllib.parse import urljoin as _urljoin
except ImportError:
    import urllib2 as _urlreq
    import cookielib as _cookiejar
    from urllib import quote as _quote_raw
    from urlparse import urljoin as _urljoin

try:
    import html as _html_mod

    def _unescape(s):
        try:
            return _html_mod.unescape(s)
        except Exception:
            return s
except ImportError:
    try:
        import HTMLParser as _hp_mod
        _hp = _hp_mod.HTMLParser()

        def _unescape(s):
            try:
                return _hp.unescape(s)
            except Exception:
                return s
    except Exception:
        def _unescape(s):
            return s

try:
    from base.spider import BaseSpider as _BaseSpider
except ImportError:
    try:
        from base.spider import Spider as _BaseSpider
    except ImportError:
        try:
            from t4.base.spider import BaseSpider as _BaseSpider
        except ImportError:
            try:
                from t4.base.spider import Spider as _BaseSpider
            except ImportError:
                class _BaseSpider(object):
                    pass

try:
    _STR = basestring
    _UNICODE = unicode
except NameError:
    _STR = str
    _UNICODE = str


def _txt(s):
    if s is None:
        return u''
    if isinstance(s, _STR):
        return s
    return str(s)


def _uni(s):
    if s is None:
        return u''
    if isinstance(s, _UNICODE):
        return s
    try:
        return s.decode('utf-8')
    except Exception:
        return s


def _to_bytes(s):
    if s is None:
        return b''
    if isinstance(s, _UNICODE):
        try:
            return s.encode('utf-8')
        except Exception:
            return s
    return s


def _quote(s):
    try:
        return _quote_raw(_to_bytes(_txt(s)))
    except Exception:
        return _quote_raw(_txt(s))


def _gunzip(raw):
    try:
        return gzip.decompress(raw)
    except AttributeError:
        try:
            import io
            return gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
        except Exception:
            return raw
    except Exception:
        return raw


def _inflate(raw):
    try:
        import zlib
        try:
            return zlib.decompress(raw)
        except Exception:
            return zlib.decompress(raw, -zlib.MAX_WBITS)
    except Exception:
        return raw


# 展示文字繁转简（仅显示用，站点原始 id/链接保持原值）
_T2S_MAP = {
    u'國': u'国', u'無': u'无', u'碼': u'码', u'學': u'学', u'歐': u'欧',
    u'亂': u'乱', u'絲': u'丝', u'長': u'长', u'純': u'纯', u'愛': u'爱',
    u'獨': u'独', u'薦': u'荐', u'專': u'专', u'區': u'区', u'歡': u'欢',
    u'戀': u'恋', u'內': u'内', u'視': u'视', u'虛': u'虚', u'擬': u'拟',
    u'實': u'实', u'師': u'师', u'辦': u'办', u'顏': u'颜', u'號': u'号',
    u'職': u'职', u'業': u'业', u'時': u'时', u'間': u'间', u'輯': u'辑',
    u'夢': u'梦', u'宮': u'宫', u'橋': u'桥', u'藍': u'蓝', u'親': u'亲',
    u'婦': u'妇', u'護': u'护', u'態': u'态', u'麼': u'么', u'亞': u'亚',
    u'熱': u'热', u'門': u'门', u'動': u'动', u'畫': u'画', u'劇': u'剧',
    u'類': u'类', u'產': u'产', u'韓': u'韩', u'圖': u'图', u'網': u'网',
    u'與': u'与', u'為': u'为', u'這': u'这', u'個': u'个', u'們': u'们',
    u'來': u'来', u'對': u'对', u'開': u'开', u'關': u'关', u'會': u'会',
    u'後': u'后', u'發': u'发', u'經': u'经', u'過': u'过', u'現': u'现',
    u'種': u'种', u'樣': u'样', u'聲': u'声', u'將': u'将', u'記': u'记',
    u'見': u'见', u'語': u'语', u'讀': u'读', u'書': u'书', u'風': u'风',
    u'雲': u'云', u'馬': u'马', u'鳥': u'鸟', u'魚': u'鱼', u'龍': u'龙',
    u'車': u'车', u'際': u'际', u'蘇': u'苏', u'廣': u'广', u'東': u'东',
    u'陽': u'阳', u'陰': u'阴', u'銀': u'银', u'鐵': u'铁', u'銅': u'铜',
    u'觀': u'观', u'覺': u'觉', u'爭': u'争', u'節': u'节', u'條': u'条',
    u'線': u'线', u'級': u'级', u'統': u'统', u'訊': u'讯', u'蹤': u'踪',
    u'變': u'变', u'邊': u'边', u'達': u'达', u'運': u'运', u'選': u'选',
    u'鄧': u'邓', u'陸': u'陆', u'寫': u'写', u'題': u'题', u'緊': u'紧',
    u'離': u'离', u'麗': u'丽', u'寶': u'宝', u'劍': u'剑', u'詩': u'诗',
    u'叢': u'丛', u'樂': u'乐', u'總': u'总', u'鑑': u'鉴', u'騙': u'骗',
    u'體': u'体', u'電': u'电', u'話': u'话', u'綜': u'综', u'藝': u'艺',
}


def _simp(s):
    t = _uni(s)
    for k in _T2S_MAP:
        if k in t:
            t = t.replace(k, _T2S_MAP[k])
    return t


def _img_url(s):
    u = _txt(s).strip()
    if not u or u.startswith(u'data:') or u.startswith(u'about:') or u.startswith(u'javascript:'):
        return u''
    return u


def _tag(name):
    n = _txt(name).strip()
    if not n:
        return u''
    esc = n.replace(u'\\', u'\\\\').replace(u'"', u'\\"')
    return u'[a=cr:{"name":"' + esc + u'"/}]' + n + u'[/a]'


_HOST = u'https://shdy2.com'
_UA = (u'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
       u'(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

# 分类补全：补上原脚本缺失的综艺(3)/动漫(4)，与站点导航一致
_CLASSES = [
    {u'type_id': u'1', u'type_name': u'电影'},
    {u'type_id': u'2', u'type_name': u'电视剧'},
    {u'type_id': u'3', u'type_name': u'综艺'},
    {u'type_id': u'4', u'type_name': u'动漫'},
    {u'type_id': u'top', u'type_name': u'排行榜'},
    {u'type_id': u'new', u'type_name': u'最近更新'},
]

_RE_LI_BLOCK = re.compile(r'<li\b[^>]*>[\s\S]*?</li>', re.I)
_RE_ALT_BLOCK = re.compile(
    r'<(?:div|dd)\b[^>]*class="[^"]*(?:v_list|text_list|vodlist|stui-vodlist|myui-vodlist|module|grid)[^"]*"[\s\S]*?</(?:div|dd)>',
    re.I)
_RE_A_BLOCK = re.compile(r'<a\b[^>]*href="[^"]*?/(?:movie|detail|voddetail|show|vodshow)/(\d+)\.html"[\s\S]*?</a>',
                         re.I)
_RE_HREF_ID = re.compile(r'href="([^"]*?/(?:movie|detail|voddetail|show|vodshow)/(\d+)\.html)"', re.I)
_RE_HREF_ID2 = re.compile(r'href="([^"]*?/(\d+)\.html)"', re.I)
_RE_TITLE_ATTR = re.compile(r'title="([^"]{1,90})"', re.I)
_RE_TITLE_P = re.compile(r'<p\b[^>]*class="[^"]*v_title[^"]*"[^>]*>[\s\S]*?<a\b[^>]*>([\s\S]*?)</a>', re.I)
_RE_TITLE_H = re.compile(r'<h[1-6]\b[^>]*>[\s\S]*?<a\b[^>]*>([\s\S]*?)</a>', re.I)
_RE_TITLE_A = re.compile(r'<a\b[^>]*>([\s\S]*?)</a>', re.I)
# 站点封面形如 .../260?imageView2/2/w/320/h/446（无图片后缀），故懒加载属性不校验后缀
_RE_PIC_DATA = re.compile(r'(?:data-original|data-src|data-echo|data-lazy)="([^"]+)"', re.I)
_RE_PIC_SRC = re.compile(r'src="([^"]+?\.(?:jpg|jpeg|png|webp|gif|avif)[^"]*)"', re.I)
_RE_BG = re.compile(r'background-image\s*:\s*url\(\s*[\'"]?([^\'")]+)', re.I)
_RE_NOTE = re.compile(r'<(?:div|span|em|p)\b[^>]*class="[^"]*(?:v_note|pic-text|note|remarks|score)[^"]*"[^>]*>([\s\S]*?)</(?:div|span|em|p)>',
                      re.I)
_RE_PLAY_A = re.compile(r'<a\b[^>]*href="([^"]*(?:/play/|/vodplay/)[^"]*)"[^>]*>([\s\S]*?)</a>', re.I)
_RE_BOOTSTRAP = re.compile(r'__HHJX_BOOTSTRAP__\s*=\s*(\{[\s\S]*?\})\s*;')

_OPENER_CACHE = {u'o': None}


def _get_opener():
    o = _OPENER_CACHE.get(u'o')
    if o is not None:
        return o
    handlers = []
    try:
        handlers.append(_urlreq.HTTPCookieProcessor(_cookiejar.CookieJar()))
    except Exception:
        pass
    try:
        import ssl as _ssl
        ctx = _ssl._create_unverified_context()
        handlers.append(_urlreq.HTTPSHandler(context=ctx))
    except Exception:
        pass
    try:
        o = _urlreq.build_opener(*handlers)
    except Exception:
        o = _urlreq.build_opener()
    _OPENER_CACHE[u'o'] = o
    return o


class Spider(_BaseSpider):

    _HOME_CACHE = {u'html': u'', u'ts': 0.0}

    def __init__(self):
        self.host = _HOST
        self.ua = _UA

    def getName(self):
        return u'骚火电影'

    def getDependence(self):
        return []

    def init(self, extend=''):
        self.host = _HOST
        self.ua = _UA
        ext = _txt(extend).strip()
        if ext:
            try:
                if ext.startswith('{'):
                    obj = json.loads(ext)
                    if isinstance(obj, dict):
                        h = _txt(obj.get('host')).strip()
                        if h:
                            self.host = self._origin(h)
                elif ext.startswith('http'):
                    self.host = self._origin(ext)
            except Exception:
                pass
        return True

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(?:m3u8|mp4|flv|mkv|ts)(?:\?|$)', _txt(url), re.I))

    def manualVideoCheck(self):
        return 0

    def action(self, action):
        return None

    def destroy(self):
        pass

    def liveContent(self, url):
        return {u'list': []}

    def localProxy(self, param):
        return []

    def log(self, msg):
        try:
            print(u'[骚火电影] ' + _txt(msg))
        except Exception:
            pass

    # ------------------------------------------------------------------
    # 网络层：单 opener 复用 + gzip/deflate + 主页缓存（加载提速）
    # ------------------------------------------------------------------
    def _origin(self, url):
        u = _txt(url).strip()
        if not u.startswith('http'):
            u = u'https://' + u
        try:
            idx = u.index('/', 8)
            if idx > 8:
                u = u[:idx]
        except Exception:
            pass
        return u

    def _ensure_state(self):
        if not getattr(self, 'host', None):
            self.host = _HOST
        if not getattr(self, 'ua', None):
            self.ua = _UA

    def _fetch(self, url, referer=None, timeout=10, retry=1):
        if not url:
            return u''
        headers = {
            u'User-Agent': self.ua,
            u'Referer': referer or (self.host + u'/'),
            u'Accept': u'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            u'Accept-Language': u'zh-CN,zh;q=0.9',
            u'Accept-Encoding': u'gzip, deflate',
            u'Connection': u'keep-alive',
        }
        opener = _get_opener()
        for _ in range(retry + 1):
            try:
                req = _urlreq.Request(url, headers=headers)
                resp = opener.open(req, timeout=timeout)
                raw = resp.read()
                enc = u''
                try:
                    enc = _txt(resp.info().get('Content-Encoding')).lower()
                except Exception:
                    enc = u''
                try:
                    resp.close()
                except Exception:
                    pass
                if u'gzip' in enc:
                    raw = _gunzip(raw)
                elif u'deflate' in enc:
                    raw = _inflate(raw)
                return raw.decode('utf-8', 'ignore')
            except Exception as e:
                self.log(u'请求失败 %s %s' % (url, e))
        return u''

    def _home_html(self):
        c = type(self)._HOME_CACHE
        now = time.time()
        if c.get(u'html') and now - (c.get(u'ts') or 0) < 600:
            return c[u'html']
        html = self._fetch(self.host + u'/', referer=self.host + u'/')
        if html:
            type(self)._HOME_CACHE = {u'html': html, u'ts': now}
        return html

    def _fix(self, u):
        u = _txt(u).replace(u'\\/', u'/').strip()
        if not u:
            return u''
        return _urljoin(self.host + u'/', u)

    def _clean(self, s):
        t = _unescape(_txt(s))
        t = re.sub(r'<script[\s\S]*?</script>|<style[\s\S]*?</style>', u' ', t, flags=re.I)
        t = re.sub(r'<[^>]+>', u' ', t)
        t = t.replace(u'&nbsp;', u' ').replace(u'\xa0', u' ')
        return re.sub(r'\s+', u' ', t).strip()

    def _page_int(self, pg):
        try:
            n = int(str(pg).strip())
            return n if n > 0 else 1
        except Exception:
            return 1

    def _pic_from(self, block):
        m = _RE_PIC_DATA.search(block)
        if m:
            u = _img_url(m.group(1))
            if u:
                return self._fix(u)
        m = _RE_PIC_SRC.search(block)
        if m:
            u = _img_url(m.group(1))
            if u:
                return self._fix(u)
        return u''

    # ------------------------------------------------------------------
    # 列表解析（统一 v_list / text_list，修原分支 bug）
    # ------------------------------------------------------------------
    def _parse_list(self, html):
        out = []
        seen = set()
        if not html:
            return out
        blocks = _RE_LI_BLOCK.findall(html)
        if not blocks:
            blocks = _RE_ALT_BLOCK.findall(html)
        if not blocks:
            blocks = _RE_A_BLOCK.findall(html)
        for b in blocks:
            try:
                hm = _RE_HREF_ID.search(b) or _RE_HREF_ID2.search(b)
                if not hm:
                    continue
                vid = _txt(hm.group(2))
                if not vid or vid in seen:
                    continue
                tm = _RE_TITLE_ATTR.search(b) or _RE_TITLE_P.search(b) or _RE_TITLE_H.search(b) or _RE_TITLE_A.search(b)
                name = self._clean(tm.group(1)) if tm else u''
                if not name:
                    continue
                pm = self._pic_from(b)
                rm = _RE_NOTE.search(b)
                seen.add(vid)
                out.append({
                    u'vod_id': vid,
                    u'vod_name': _simp(name),
                    u'vod_pic': pm,
                    u'vod_remarks': _simp(self._clean(rm.group(1))) if rm else u'',
                })
            except Exception:
                continue
        return out

    # ------------------------------------------------------------------
    # 详情解析
    # ------------------------------------------------------------------
    def _lines(self, html):
        names = []
        fm = None
        for pat in (r'<ul\b[^>]*class="[^"]*(?:from_list|play_source|play_from)[^"]*"[^>]*>([\s\S]*?)</ul>',
                    r'<div\b[^>]*class="[^"]*from_list[^"]*"[^>]*>([\s\S]*?)</div>',
                    r'<div\b[^>]*class="[^"]*play_from[^"]*"[^>]*>([\s\S]*?)</div>'):
            fm = re.search(pat, html, re.I)
            if fm:
                blk = fm.group(1)
                got = re.findall(r'<li\b[^>]*>([\s\S]*?)</li>', blk, re.I)
                if not got:
                    got = re.findall(r'<a\b[^>]*>([\s\S]*?)</a>', blk, re.I)
                names = [self._clean(x) for x in got if self._clean(x)]
                if names:
                    break
        blocks = re.findall(r'<ul\b[^>]*class="[^"]*play_list[^"]*"[^>]*>([\s\S]*?)</ul>', html, re.I)
        if not blocks:
            blocks = re.findall(r'<div\b[^>]*class="[^"]*play_list[^"]*"[^>]*>([\s\S]*?)</div>', html, re.I)
        chunks = []
        if not blocks:
            chunks = [html]
        elif len(blocks) == 1 and len(names) > 1:
            lis = re.findall(r'<li\b[^>]*>([\s\S]*?)</li>', blocks[0], re.I)
            if len(lis) == len(names):
                chunks = lis
            else:
                chunks = blocks
        else:
            chunks = blocks
        lines, plays = [], []
        for ch in chunks:
            eps = []
            for hm in _RE_PLAY_A.finditer(ch):
                link = self._fix(hm.group(1))
                if not link:
                    continue
                label = self._clean(hm.group(2))
                item = (label, link)
                if item not in eps:
                    eps.append(item)
            if not eps:
                continue
            if all(re.match(u'^\\d+$', e[0]) for e in eps) and len(eps) > 1:
                eps.sort(key=lambda x: int(x[0]))
            if len(eps) == 1:
                labels = [u'正片']
            else:
                labels = [re.sub(u'^(\\d+)$', u'第\\1集', e[0]) or (u'第%d集' % (i + 1))
                          for i, e in enumerate(eps)]
            i = len(lines)
            nm = names[i] if i < len(names) and names[i] else (u'线路%d' % (i + 1))
            if re.search(r'网盘|云盘|夸克|百度|UC|PikPak|阿里', nm, re.I):
                continue
            lines.append(_simp(nm))
            plays.append(u'#'.join([labels[k] + u'$' + eps[k][1] for k in range(len(eps))]))
        if not plays:
            eps = []
            for hm in _RE_PLAY_A.finditer(html):
                link = self._fix(hm.group(1))
                if not link:
                    continue
                label = self._clean(hm.group(2))
                item = (label, link)
                if item not in eps:
                    eps.append(item)
            if eps:
                lines = [u'默认']
                plays = [u'#'.join([(u'正片' if len(eps) == 1 else (re.sub(u'^(\\d+)$', u'第\\1集', e[0]) or (u'第%d集' % (i + 1))))
                                    + u'$' + e[1] for i, e in enumerate(eps)])]
        if len(lines) != len(plays):
            while len(lines) < len(plays):
                lines.append(u'线路%d' % (len(lines) + 1))
            lines = lines[:len(plays)]
        return lines, plays

    def _meta(self, html):
        area = year = cat = director = actor = u''
        m = (re.search(r'<section\b[^>]*class="[^"]*v_info_box[^"]*"[\s\S]*?<p\b[^>]*>([\s\S]*?)</p>', html, re.I)
             or re.search(r'<div\b[^>]*class="[^"]*v_info\b[^"]*"[^>]*>[\s\S]*?<p\b[^>]*>([\s\S]*?)</p>', html, re.I))
        if m:
            inner = re.sub(r'<a\b[^>]*>[\s\S]*?</a>', u' ', m.group(1), flags=re.I)
            plain = self._clean(inner)
            positional = []
            for p in re.split(u'/', plain):
                p = p.strip()
                if not p:
                    continue
                mm = re.match(u'([^：:]{1,4})[：:]\\s*(.*)$', p)
                lab = mm.group(1).strip() if mm else u''
                val = mm.group(2).strip() if mm else p
                if lab == u'导演':
                    director = val
                elif lab in (u'主演', u'演员'):
                    actor = val
                elif lab == u'类型':
                    cat = val
                elif lab == u'地区':
                    area = val
                elif lab in (u'年份', u'年代'):
                    year = val
                else:
                    positional.append(val)
            if not area and len(positional) > 0:
                area = positional[0]
            if not year and len(positional) > 1:
                year = positional[1]
            if not cat and len(positional) > 2:
                cat = positional[2]
        if not (cat or actor):
            seg = re.sub(r'<script[\s\S]*?</script>|<style[\s\S]*?</style>', u' ', html[:20000], flags=re.I)
            fp = self._clean(seg)
            labels = u'类型|主演|地区|年份|语言|导演|更新时间|简介|剧情|状态|别名|片长|分类'

            def get(label):
                mm = re.search(label + u'[：:]\\s*(.{1,60}?)(?=(?:' + labels + u')[：:]|$)', fp)
                return mm.group(1).strip(u'，,、;；/ ') if mm else u''
            cat = cat or get(u'类型')
            actor = actor or get(u'主演')
            area = area or get(u'地区')
            year = year or get(u'年份')
            director = director or get(u'导演')
        if not year:
            mm = re.search(u'(19|20)\\d{2}', html[:20000])
            if mm:
                year = mm.group(0)
        return cat, actor, area, year, director

    def _desc(self, html):
        m = (re.search(r'<p\b[^>]*class="[^"]*p_txt[^"]*"[^>]*>([\s\S]*?)</p>', html, re.I)
             or re.search(r'(?:剧情简介|剧情介绍|简介)[：:]\s*([\s\S]{5,600}?)(?:<br|</p|</div)', html, re.I))
        if not m:
            return u''
        inner = re.sub(r'<a\b[^>]*>[\s\S]*?</a>', u' ', m.group(1), flags=re.I)
        d = self._clean(inner)
        d = re.split(u'手机在线观看|由[^，。]{0,12}友情提供|友情提供|请分享|本站所有', d)[0]
        return d.strip(u'，,、;； ')

    def _pic(self, html):
        m = re.search(r'class="[^"]*m_background[^"]*"[^>]*style="[^"]*' + _RE_BG.pattern, html, re.I)
        if m:
            u = _img_url(m.group(1))
            if u:
                return self._fix(u)
        sec = html.find(u'v_info')
        if sec > 0:
            seg = html[sec:sec + 3000]
            m = _RE_BG.search(seg)
            if m:
                u = _img_url(m.group(1))
                if u:
                    return self._fix(u)
            u = self._pic_from(seg)
            if u:
                return u
        m = re.search(r'<meta\b[^>]*property="og:image"[^>]*content="([^"]+)"', html, re.I)
        if m:
            return self._fix(m.group(1))
        return self._pic_from(html)

    # ------------------------------------------------------------------
    # 播放解析：播放页 iframe → 播放器 bootstrap → /api/parse 换直链
    # ------------------------------------------------------------------
    def _extract_media(self, html, base=u''):
        if not html:
            return u''
        m = re.search(r'(?:var\s+player_\w+|\$?player_data|playerConfig)\s*=\s*(\{[\s\S]*?\})\s*<', html)
        if m:
            try:
                data = json.loads(m.group(1))
                u = _txt(data.get('url') or data.get('playUrl') or data.get('file') or data.get('video'))
                if u:
                    return self._fix(u)
            except Exception:
                pass
        for pat in (r'(https?:\\?/\\?/[^\s"\'<>]+?\.m3u8[^\s"\'<>]*)',
                    r'(https?:\\?/\\?/[^\s"\'<>]+?\.mp4[^\s"\'<>]*)'):
            mm = re.search(pat, html, re.I)
            if mm:
                return self._fix(mm.group(1))
        for pat in (r'["\'](https?://[^"\']+\.(?:m3u8|mp4)[^"\']*)',
                    r'var\s+now\s*=\s*["\']([^"\']+)',
                    r'["\']url["\']\s*:\s*["\']([^"\']+)'):
            mm = re.search(pat, html, re.I)
            if mm:
                u = self._fix(mm.group(1))
                if self.isVideoFormat(u):
                    return u
        return u''

    def _bootstrap(self, html):
        m = _RE_BOOTSTRAP.search(html)
        if not m:
            return None
        try:
            b = json.loads(m.group(1))
        except Exception:
            return None
        if isinstance(b, dict) and b.get('url') and b.get('t') and b.get('key'):
            return b
        return None

    def _api_parse(self, origin, boot):
        if not origin or not boot:
            return u''
        origin = origin.rstrip(u'/')
        payload = {u'url': boot.get('url'), u't': boot.get('t'), u'key': boot.get('key')}
        try:
            body = _to_bytes(json.dumps(payload))
            headers = {
                u'Content-Type': u'application/json',
                u'User-Agent': self.ua,
                u'Referer': origin + u'/',
                u'Origin': origin,
                u'Accept': u'application/json, text/plain, */*',
            }
            resp = _get_opener().open(_urlreq.Request(origin + u'/api/parse', data=body, headers=headers), timeout=15)
            obj = json.loads(resp.read().decode('utf-8', 'ignore'))
            if _txt(obj.get('code')) == u'200':
                u_ = _txt(obj.get('url'))
                if self.isVideoFormat(u_):
                    return u_
        except Exception as e:
            self.log(u'解析接口失败 %s' % e)
        return u''

    def _probe_media(self, url):
        low = _txt(url).lower()
        if u'.m3u8' in low:
            body = self._fetch(url, referer=self.host + u'/', timeout=8, retry=0)
            return bool(body) and (u'#EXTM3U' in body or u'#EXTINF' in body)
        return True

    # ------------------------------------------------------------------
    # 六接口
    # ------------------------------------------------------------------
    def homeContent(self, filter=False):
        self._ensure_state()
        try:
            vlist = self.homeVideoContent().get(u'list', [])
        except Exception:
            vlist = []
        return {u'class': _CLASSES, u'filters': {}, u'list': vlist}

    def homeVideoContent(self):
        self._ensure_state()
        return {u'list': self._parse_list(self._home_html())[:30]}

    def _cate_url(self, tid, page):
        tid = _txt(tid)
        if tid == u'new':
            return self.host + u'/new.html'
        if tid == u'top':
            return self.host + u'/top.html'
        if page and page > 1:
            return self.host + u'/list/' + tid + u'.html?page=' + str(page)
        return self.host + u'/list/' + tid + u'.html'

    def categoryContent(self, tid, pg, filter, extend):
        self._ensure_state()
        tid = _txt(tid)
        page = self._page_int(pg)
        vods = self._parse_list(self._fetch(self._cate_url(tid, page), referer=self.host + u'/'))
        if tid in (u'new', u'top'):
            pagecount = page
        else:
            pagecount = page + 1 if len(vods) >= 20 else page
        return {u'list': vods, u'page': page, u'pagecount': pagecount, u'limit': len(vods), u'total': len(vods)}

    def detailContent(self, ids):
        self._ensure_state()
        vid = ids[0] if isinstance(ids, list) and ids else ids
        vid = _txt(vid).strip()
        if not vid:
            return {u'list': []}
        url = vid if vid.startswith('http') else (self.host + u'/movie/' + vid + u'.html')
        html = self._fetch(url, referer=self.host + u'/')
        if not html:
            return {u'list': []}
        m = re.search(r'/(\d+)\.html', url)
        raw_id = m.group(1) if m else vid
        tm = (re.search(r'<h1\b[^>]*class="[^"]*v_title[^"]*"[^>]*>[\s\S]*?<a\b[^>]*>([\s\S]*?)</a>', html, re.I)
              or re.search(r'<h1\b[^>]*>([\s\S]*?)</h1>', html, re.I)
              or re.search(r'<title>([\s\S]*?)</title>', html, re.I))
        name = self._clean(tm.group(1)) if tm else raw_id
        name = re.split(u'[-_|]', name)[0].strip() if name else raw_id
        cat, actor, area, year, director = self._meta(html)
        desc = self._desc(html)
        lines, plays = self._lines(html)
        if not plays:
            media = self._extract_media(html, url)
            if media:
                lines = [u'默认']
                plays = [u'正片$' + media]
        total_eps = sum(len(p.split(u'#')) for p in plays)
        remarks = u'共%d集' % total_eps if total_eps > 1 else u'高清'
        content_lines = []
        if desc:
            content_lines.append(desc)
        type_tags = [_tag(t) for t in re.split(u'[,，、/\\s]+', _simp(cat)) if t]
        actor_tags = [_tag(a) for a in re.split(u'[,，、/\\s]+', _simp(actor)) if a]
        if type_tags:
            content_lines.append(u'分类：' + u' '.join(type_tags))
        if actor_tags:
            content_lines.append(u'主演：' + u' '.join(actor_tags))
        vod = {
            u'vod_id': raw_id,
            u'vod_name': _simp(name),
            u'vod_pic': self._pic(html),
            u'vod_remarks': remarks,
            u'vod_year': _simp(year),
            u'vod_area': _simp(area),
            u'vod_content': u'\n'.join(content_lines),
            u'vod_play_from': u'$$$'.join(lines),
            u'vod_play_url': u'$$$'.join(plays),
        }
        if type_tags:
            vod[u'type_name'] = _simp(cat)
        if actor_tags:
            vod[u'vod_actor'] = u' '.join(actor_tags)
        if director:
            vod[u'vod_director'] = _simp(director)
        return {u'list': [vod]}

    def searchContent(self, key, quick, pg='1'):
        self._ensure_state()
        wd = _txt(key).strip()
        if not wd:
            return {u'list': [], u'page': 1}
        page = self._page_int(pg)
        url = self.host + u'/s----------.html?wd=' + _quote(wd)
        if page > 1:
            url += u'&page=' + str(page)
        vods = self._parse_list(self._fetch(url, referer=self.host + u'/'))
        pagecount = page + 1 if len(vods) >= 20 else page
        return {u'list': vods, u'page': page, u'pagecount': pagecount, u'limit': len(vods), u'total': len(vods)}

    def playerContent(self, flag, id, vipFlags=None):
        self._ensure_state()
        pid = _txt(id).strip()
        header = {u'User-Agent': self.ua, u'Referer': self.host + u'/'}
        if self.isVideoFormat(pid):
            return {u'parse': 0, u'url': pid, u'header': header}
        # 兼容壳端只回传剧集 id（如 50368-1-1）的情况
        if re.match(u'^\\d+-\\d+-\\d+$', pid):
            pid = u'/play/' + pid + u'.html'
        url = pid if pid.startswith('http') else self._fix(pid)
        if not url:
            return {u'parse': 1, u'url': pid, u'header': header}
        html = self._fetch(url, referer=self.host + u'/')
        media = self._extract_media(html, url)
        if media and self._probe_media(media):
            return {u'parse': 0, u'url': media, u'header': header}
        ifr = u''
        if html:
            m = re.search(r'<iframe\b[^>]*src="([^"]+)"', html, re.I)
            if m:
                ifr = m.group(1).strip()
                if ifr.startswith('//'):
                    ifr = u'https:' + ifr
                if not ifr.startswith('http'):
                    ifr = self._fix(ifr)
        if ifr:
            inner = self._fetch(ifr, referer=url)
            boot = self._bootstrap(inner) if inner else None
            if boot:
                origin = re.match(r'(https?://[^/]+)', ifr)
                direct = self._api_parse(origin.group(1) if origin else u'', boot)
                if direct and self._probe_media(direct):
                    return {u'parse': 0, u'url': direct, u'header': header}
            if inner:
                inline = self._extract_media(inner, ifr)
                if inline and self._probe_media(inline):
                    return {u'parse': 0, u'url': inline, u'header': header}
            return {u'parse': 1, u'url': ifr, u'header': header}
        return {u'parse': 1, u'url': url, u'header': header}


spider = Spider()