# -*- coding: utf-8 -*-
import sys, re, json, base64, time, threading
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests

sys.path.append('..')
try:
    from base.spider import Spider
except ImportError:
    class Spider:
        def fetch(self, url, headers=None, **kw):
            kw.pop('timeout', None)
            r = requests.get(url, headers=headers or {}, timeout=15, **kw)
            r.encoding = 'utf-8'
            return r

APP_HOST = 'http://23.224.111.70:7788'
APP_HDR = {
    'user-agent': 'Dart/3.13 (dart:io)', 'version': '2.1.6',
    'version-number': '2108', 'pk-id': 'com.okbyrk.zjdr.dre',
    'build-time': '1789369676921', 'platform': 'android',
    'platform-version': 'PJZ110_16.0.10.501(CN01)',
    'content-type': 'text/plain', 'accept-encoding': 'gzip',
}
UA = ('Mozilla/5.0 (Linux; Android 13; PJZ110 Build/TP1A) '
      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36')

TYPES = [('2', '剧集'), ('1', '电影'), ('4', '动漫'), ('3', '综艺'),
         ('27', '纪录'), ('28', '短剧'), ('29', '少儿')]

CAT_T = {
    '2': '13%2C14%2C15%2C16%2C21%2C22%2C23%2C24',
    '1': '6%2C7%2C8%2C9%2C10%2C11%2C12%2C45',
    '4': '29%2C30%2C31%2C32%2C33',
    '3': '25%2C26%2C27%2C28',
    '27': '20', '28': '46', '29': '49',
}

S_CAT = 'https://cj.lziapi.com/api.php/provide/vod/at/json/?ac=detail&t=%s&pg=%s'
S_CAT2 = 'https://cj.ffzyapi.com/api.php/provide/vod/at/json/?ac=detail&t=%s&pg=%s'
PARSER = 'http://49.233.180.127:880'
TAG_PARSER = {'k4': PARSER + '/4kys.php?url='}

S_LZ = 'https://cj.lziapi.com/api.php/provide/vod/at/json/?ac=detail&wd='
S_FF = 'https://cj.ffzyapi.com/api.php/provide/vod/at/json/?ac=detail&wd='
S_ZUI = 'https://api.zuidapi.com/api.php/provide/vod/at/json/?ac=detail&wd='
S_JS = 'https://jszyapi.com/api.php/provide/vod/at/json/?ac=detail&wd='
S_HN = 'https://www.hongniuzy2.com/api.php/provide/vod/at/json/?ac=detail&wd='
S_MD = 'https://caiji.moduapi.cc/api.php/provide/vod/at/json/?ac=detail&wd='
S_YZ = 'https://api.yzzyapi.com/api.php/provide/vod/?ac=detail&wd='
S_YZI = 'https://api.yzzyapi.com/api.php/provide/vod/?ac=videolist&ids='
S_K4 = 'https://www.4kvm.top'

LINES = [
    ('追剧1', 'lz', S_LZ), ('专线·飞速', 'ff', S_FF), ('专线·最大', 'zui', S_ZUI),
    ('专线·极速', 'js', S_JS), ('专线·红牛', 'hn', S_HN), ('专线·魔都', 'md', S_MD),
    ('专线·宇宙', 'yz', S_YZ), ('专线·4K', 'k4', S_K4),
]

VIDEO_EXTS = 'm3u8|mp4|flv|mkv|avi|ts'
SITE_KEY = 'zhuijudaren'
TO = (3, 6)          # (连接超时, 读取超时) —— 取代原来的 10s 整体超时
DETAIL_TTL = 600     # 详情缓存 10 分钟
MAX_DETAIL_WAIT = 12 # detailContent 整体等待上限


class Spider(Spider):
    def init(self, extend=''):
        self.base = APP_HOST
        self.ua = UA
        self._c = {}
        self.s = requests.Session()
        self.s.headers.update({'user-agent': UA})
        # 只预热分类接口，去掉原来无效的 `u+'x'` 请求
        threading.Thread(target=self._warm, daemon=True).start()

    def _warm(self):
        for tid, _ in TYPES:
            t = CAT_T.get(tid)
            if t:
                try:
                    self._catlist(S_CAT % (t, 1))
                except Exception:
                    pass

    # ================= 网络层 =================
    def _rq(self, url, headers=None, timeout=TO):
        """GET 请求，单次尝试 + 短超时，避免拖垮详情页"""
        try:
            return self.s.get(url, headers=headers or None, timeout=timeout)
        except Exception:
            return None

    # ================= APP 接口缓存 =================
    def _app(self, path):
        if path in self._c:
            return self._c[path]
        r = self._rq(self.base + path, APP_HDR)
        d = None
        if r is not None and r.status_code == 200:
            try:
                d = r.json()
            except Exception:
                d = None
        # ★ 只缓存有效结果，不缓存 None
        if d is not None:
            self._c[path] = d
        return d

    def _applist(self, pg=1, limit=50):
        j = self._app('/index.php/ajax/data?mid=1&page=%d&limit=%d' % (pg, limit))
        return (j.get('list') or []) if isinstance(j, dict) else []

    # ================= ID 编解码 =================
    def _wid(self, s):
        return 'z' + base64.urlsafe_b64encode((s or '').encode('utf-8')).decode().rstrip('=')

    def _unid(self, s):
        s = re.sub(r'^[zw]', '', str(s or ''))
        try:
            return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4)).decode('utf-8', 'ignore')
        except Exception:
            return ''

    # ================= 名称匹配（分级打分，替代简单 contains）=================
    def _norm(self, s):
        return re.sub(r'[^\u4e00-\u9fa5A-Za-z0-9]', '', s or '')

    def _match_score(self, want, got):
        """0=不匹配  1=包含  2=强匹配(前缀/季集后缀)  3=完全一致"""
        a, b = self._norm(want), self._norm(got)
        if not a or not b:
            return 0
        if a == b:
            return 3
        # 前缀匹配需处理“遮天” vs “遮天记” → 检查尾部是否只含季/集/部/数字
        if b.startswith(a) or a.startswith(b):
            core = a if b.startswith(a) else b
            tail = (b if b.startswith(a) else a)[len(core):]
            if min(len(a), len(b)) >= 4 or re.match(r'^[第季集部上下终0-9]+$', tail):
                return 2
            # 短名 + 非季集后缀 → 视为误匹配
            if len(core) <= 3:
                return 0
        if a in b or b in a:
            return 1
        return 0

    def _match(self, want, got):
        return self._match_score(want, got) > 0

    # ================= 列表项 =================
    def _item(self, name, pic='', remark='', year=''):
        return {
            'vod_id': self._wid(name), 'vod_name': name or '',
            'vod_pic': pic or '', 'vod_remarks': remark or '',
            'vod_year': year or '',
        }

    def _items(self, lst):
        return [
            self._item(v.get('vod_name'), v.get('vod_pic'),
                       v.get('vod_remarks'), v.get('vod_year'))
            for v in lst if v.get('vod_name')
        ]

    # ================= 首页 =================
    def homeContent(self, filter=False):
        return {
            'class': [{'type_id': k, 'type_name': v} for k, v in TYPES],
            'list': self._items(self._applist(1, 20)[:20]),
        }

    def homeVideoContent(self):
        return {'list': self._items(self._applist(1, 20)[:20])}

    # ================= 分类 =================
    def _catfetch(self, url):
        try:
            # ★ 复用 Session（原来的 requests.get 丢连接池）
            r = self.s.get(url, timeout=(4, 8))
            if r.status_code != 200:
                return [], 9999
            j = r.json()
            L = j.get('list') or []
            return (
                [self._item(v.get('vod_name'), v.get('vod_pic'),
                            v.get('vod_remarks'), v.get('vod_year'))
                 for v in L if v.get('vod_name')],
                int(j.get('pagecount') or 9999)
            )
        except Exception:
            return [], 9999

    def _catlist(self, url):
        key = 'c:' + url
        if key in self._c:
            return self._c[key]
        ex = ThreadPoolExecutor(max_workers=1)
        fu = ex.submit(self._catfetch, url)
        try:
            out, pc = fu.result(timeout=10)
        except Exception:
            out, pc = [], 9999
        ex.shutdown(wait=False)
        if out:
            self._c[key] = (out, pc)
        return out, pc

    def categoryContent(self, tid, pg=1, filter=False, extend=''):
        pn = max(int(str(pg) or 1), 1)
        t = CAT_T.get(str(tid))
        if not t:
            return {'list': [], 'page': pn, 'pagecount': 9999, 'limit': 20, 'total': 0}
        out, pc = self._catlist(S_CAT % (t, pn))
        if not out:
            alt = '36' if t == '46' else t
            o2, pc2 = self._catlist(S_CAT2 % (alt, pn))
            if o2:
                out, pc = o2, pc2
        return {'list': out, 'page': pn, 'pagecount': pc, 'limit': 20, 'total': 999999}

    # ================= 搜索 =================
    def searchContent(self, key, quick=False, pg='1'):
        out = []
        j = self._app('/index.php/ajax/suggest?mid=1&wd=' + quote(key or ''))
        for v in ((j or {}).get('list') or []):
            out.append(self._item(v.get('name'), v.get('pic')))
        if not out:
            for v in self._applist(1, 50):
                if key and self._match(key, v.get('vod_name') or ''):
                    out.append(self._item(v.get('vod_name'), v.get('vod_pic'),
                                          v.get('vod_remarks'), v.get('vod_year')))
        return {'list': out}

    # ================= 封面 =================
    def _pic(self, name):
        r = self._rq(S_LZ + quote(name), None, TO)
        if r is None or r.status_code != 200:
            return ''
        try:
            best = ''
            for v in (r.json().get('list') or []):
                if self._match_score(name, v.get('vod_name')) >= 2 and v.get('vod_pic'):
                    return v.get('vod_pic')
                if not best and v.get('vod_pic'):
                    best = v.get('vod_pic')
            return best
        except Exception:
            return ''

    # ================= 分组挑选（打分选最优源）=================
    def _pick_group(self, groups):
        """对每个源组打分，选 m3u8 最多、无 /share/ 的组"""
        best, best_score = '', -1
        for g in groups:
            urls = re.findall(r'\$((?:https?:)?//[^#\s]+)', g)
            if not urls:
                continue
            score = 0
            for u in urls:
                if '.m3u8' in u:
                    score += 20
                elif '.mp4' in u:
                    score += 5
                if '/share/' in u:
                    score -= 30
            score += min(len(urls), 20)
            if score > best_score:
                best_score, best = score, g
        return best

    # ================= 采集：JSON 类 =================
    def _eps_from_playurl(self, play_url, tag):
        """将 vod_play_url 字符串解析为 [(集名, 'tag|url'), ...]"""
        groups = [g for g in (play_url or '').split('$$$') if '$' in g]
        pick = self._pick_group(groups)
        if not pick:
            return []
        eps = []
        seen = set()
        for seg in pick.split('#'):
            if '$' not in seg:
                continue
            nm, u = seg.split('$', 1)
            u = u.strip()
            if not (u.startswith('http') or u.startswith('//')):
                continue
            if u in seen:
                continue
            seen.add(u)
            nm = re.sub(r'[#$|]', '', nm).strip() or ('第%d集' % (len(eps) + 1))
            eps.append((nm, '%s|%s' % (tag, u)))
        return eps

    def _ep_from_json(self, tag, host_url, want=''):
        r = self._rq(host_url, None, TO)
        if r is None or r.status_code != 200:
            return []
        try:
            L = (r.json().get('list') or [])
        except Exception:
            return []

        # ★ 按名称匹配质量排序候选，优先精确匹配
        cands = []
        for v in L:
            name = v.get('vod_name') or ''
            pu = v.get('vod_play_url') or ''
            if not pu:
                continue
            if want:
                sc = self._match_score(want, name)
                if sc == 0:
                    continue
            else:
                sc = 1
            cands.append((sc, v))
        cands.sort(key=lambda x: -x[0])

        # ★ 遍历所有候选，取第一个有有效剧集的结果
        for sc, v in cands:
            eps = self._eps_from_playurl(v.get('vod_play_url') or '', tag)
            if eps:
                return eps
        return []

    # ================= 采集：宇宙 XML 类 =================
    def _ep_yz(self, tag, name):
        r = self._rq(S_YZ + quote(name), None, TO)
        if r is None or r.status_code != 200:
            return []
        cands = []
        for blk in re.findall(r'<video>(.*?)</video>', r.text, re.S):
            mm = re.search(r'<name>(.*?)</name>', blk, re.S)
            nmv = re.sub(r'<!\[CDATA\[|\]\]>', '', mm.group(1)).strip() if mm else ''
            mi = re.search(r'<id>(\d+)</id>', blk)
            if not mi:
                continue
            if name:
                sc = self._match_score(name, nmv)
                if sc == 0:
                    continue
            else:
                sc = 1
            cands.append((sc, mi.group(1)))
        cands.sort(key=lambda x: -x[0])

        # ★ 遍历所有候选（原来只取前 2 个）
        for _, vid in cands:
            r2 = self._rq(S_YZI + vid, None, TO)
            if r2 is None or r2.status_code != 200:
                continue
            grp = [m.group(1) for m in re.finditer(r'<dd flag="[^"]*">(.*?)</dd>', r2.text, re.S)]
            if not grp:
                mu = re.search(r'<play_url>(.*?)</play_url>', r2.text, re.S)
                grp = [mu.group(1)] if mu else []
            grp = [re.sub(r'<!\[CDATA\[|\]\]>', '', g) for g in grp]
            pick = self._pick_group(grp)
            if not pick:
                continue
            eps = []
            seen = set()
            for seg in pick.split('#'):
                if '$' not in seg:
                    continue
                nm, u = seg.split('$', 1)
                u = re.sub(r'<!\[CDATA\[|\]\]>', '', u).strip()
                if not (u.startswith('http') or u.startswith('//')):
                    continue
                if u in seen:
                    continue
                seen.add(u)
                nm = re.sub(r'[#$|]', '', nm).strip() or ('第%d集' % (len(eps) + 1))
                eps.append((nm, '%s|%s' % (tag, u)))
            if eps:
                return eps
        return []

    # ================= 采集：4KVM =================
    def _ep_4kvm(self, name):
        r = self._rq(S_K4 + '/search?q=' + quote(name), None, TO)
        if r is None or r.status_code != 200:
            return []
        hits = []
        for m in re.finditer(r'href="(/play/[a-z0-9\-]+)"[^>]*>(.{0,200}?)</a>', r.text, re.S):
            title = re.sub(r'<[^>]+>', '', m.group(2))
            if name:
                sc = self._match_score(name, title)
                if sc > 0:
                    hits.append((sc, m.group(1)))
            else:
                hits.append((1, m.group(1)))
        if not hits:
            m = re.search(r'href="(/play/[a-z0-9\-]+)"', r.text)
            if m:
                hits = [(1, m.group(1))]
        if not hits:
            return []
        hits.sort(key=lambda x: -x[0])
        hit = hits[0][1]

        r2 = self._rq(S_K4 + hit, None, TO)
        if r2 is None or r2.status_code != 200:
            return []

        tm = re.search(r'<title>(.*?)</title>', r2.text, re.S)
        if name and tm:
            if self._match_score(name, re.sub(r'<[^>]+>', '', tm.group(1))) == 0:
                return []

        # ★ 用完整 /play/ 前缀 + 剧集 ID 匹配，避免 hit[:7] 脆弱切片
        base_m = re.match(r'/play/([a-z0-9\-]+)', hit)
        base = base_m.group(1) if base_m else ''
        seq, seen = [], set()
        for m in re.finditer(r'href="(/play/([a-z0-9\-]+))"', r2.text):
            pid = m.group(2)
            if pid in seen:
                continue
            # 同一部剧：共享前缀（至少 base 前 80% 长度）
            prefix = base[:max(3, int(len(base) * 0.8))] if base else ''
            if prefix and (pid.startswith(prefix) or base.startswith(pid[:len(prefix)])):
                seen.add(pid)
                seq.append(m.group(1))
        if len(seq) == 1:
            return [('第01集', 'k4|' + S_K4 + seq[0])]
        if len(seq) < 2:
            return []
        return [('第%02d集' % i, 'k4|' + S_K4 + s) for i, s in enumerate(seq, 1)]

    # ================= 单线路调度 =================
    def _line_eps(self, tag, src, name):
        try:
            if tag == 'k4':
                return self._ep_4kvm(name)
            if tag == 'yz':
                return self._ep_yz(tag, name)
            return self._ep_from_json(tag, src + quote(name), name)
        except Exception:
            return []

    # ================= 详情页 =================
    def detailContent(self, ids, quick='1'):
        vid = str(ids[0] if isinstance(ids, list) else ids or '')
        name = self._unid(vid)
        if not name:
            return {'list': [{'vod_id': vid, 'vod_name': ''}]}

        # ★ 详情缓存加 TTL，避免采集失败被永久缓存
        key = 'd:' + name
        entry = self._c.get(key)
        if entry:
            ts, val = entry
            if time.time() - ts < DETAIL_TTL:
                return val

        ex = ThreadPoolExecutor(max_workers=8)
        fus = {ex.submit(self._line_eps, tag, src, name): i
               for i, (_, tag, src) in enumerate(LINES)}

        got = {}
        try:
            for fu in as_completed(fus, timeout=MAX_DETAIL_WAIT):
                i = fus[fu]
                try:
                    eps = fu.result()
                except Exception:
                    eps = []
                if eps:
                    got[i] = eps
        except Exception:
            # TimeoutError：部分线路完成也能用
            pass
        ex.shutdown(wait=False)

        # 组装（保持线路原顺序）
        lines = [(LINES[i][0], got[i]) for i in range(len(LINES)) if i in got]

        # 封面
        pic = ''
        j = self._app('/index.php/ajax/suggest?mid=1&wd=' + quote(name))
        for v in ((j or {}).get('list') or []):
            if (v.get('name') or '').strip() == name:
                pic = v.get('pic') or ''
                break
        if not pic:
            pic = self._pic(name)

        d = {
            'vod_id': vid, 'vod_name': name, 'vod_pic': pic,
            'vod_content': name, 'vod_remarks': '',
        }
        if lines:
            d['vod_play_from'] = '$$$'.join(x[0] for x in lines)
            d['vod_play_url'] = '$$$'.join(
                '#'.join('%s$%s' % (n, u) for n, u in x[1]) for x in lines
            )
        r = {'list': [d]}
        # ★ 只有拿到线路才缓存（避免空结果锁死）
        if lines:
            self._c[key] = (time.time(), r)
        return r

    # ================= 播放 =================
    def _via_parser(self, url):
        r = self._rq(PARSER + '/ff.php?url=' + quote(url, safe=''),
                     {'user-agent': 'okhttp/3.12.0', 'accept-encoding': 'gzip'}, 10)
        if r is None:
            return ''
        try:
            j = r.json()
            if str(j.get('code')) == '200' and j.get('url'):
                return j.get('url')
        except Exception:
            pass
        return ''

    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or '')

        # ★ 修复：无 '|' 时不应清空 real
        if '|' in raw:
            tag, _, payload = raw.partition('|')
            real = payload.strip()
        else:
            tag, real = '', raw.strip()

        pre = TAG_PARSER.get(tag)
        if pre and real.startswith('http'):
            r = self._rq(pre + quote(real, safe=''),
                         {'user-agent': 'okhttp/3.12.0', 'accept-encoding': 'gzip'}, 12)
            if r is not None:
                try:
                    j = r.json()
                    if str(j.get('code')) == '200' and j.get('url'):
                        real = j.get('url')
                except Exception:
                    m = re.search(r'https?://[^\s"\'<>\\]+\.(?:m3u8|mp4)[^\s"\'<>\\]*', r.text or '')
                    if m:
                        real = m.group(0)

        if real.startswith('//'):
            real = 'https:' + real

        # 直链可用性检测（失败则走解析器）
        if real.startswith('http') and '49.233.180.127' not in real:
            r = self._rq(real, {'user-agent': UA}, 6)
            if r is None or r.status_code != 200 or len(r.content) < 16:
                alt = self._via_parser(real)
                if alt:
                    real = alt

        return {
            'parse': 0, 'playUrl': '', 'url': real,
            'header': {'User-Agent': UA},
        }

    # ================= 其它 =================
    def isVideoFormat(self, url):
        return bool(url) and bool(re.search(r'\.(?:%s)(?:\?|$)' % VIDEO_EXTS, url, re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return ''

    def destroy(self):
        try:
            self._c.clear()
        except Exception:
            pass

    def progressVideo(self, speed, time, end):
        return False

    def setVideoFlags(self, siteKey, flags):
        return None

    def localProxy(self, param):
        return None