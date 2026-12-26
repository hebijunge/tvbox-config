# -*- coding: utf-8 -*-
# 色花堂/98堂 TVBox Python 源 v2 2026-12-25（探针先行写法重写，自己探自己写）
# 探针定性（我方网络 2026-12-25 复核）: sehuatang.net 403、98tang.com 403、
#   sehuatang.xyz 403 blocked；www.sehuatang.net/.org/.com、sehuatang.org/.com、
#   98tang.net 断连；sehuatang.me 超时；sehuatang.cc 跳无关站；
#   sehuatang.live 无盾 Discuz 本体，游客可看版块/标题/详情正文与帖内图，
#   附件与磁力/ed2k 游客不可见（登录墙，不绕登录、不带登录态）；
#   站内搜索游客 403、?mod= 回首页，可用路由 forum-<fid>-<页>.html /
#   thread-<tid>-1-1.html。
# 栏目（全站 27 版块探清，收 12）：新作区159/字幕分享121/自译字幕146/
#   自提字幕145/亚洲性爱48/欧美性爱49/卡通动漫117/套图165/TXT小说139/
#   原创小说154/激情都市136/武侠虚幻138。整块不收：华人街拍50（偷拍风险）、
#   转贴自拍125/原创自拍155（自拍流出风险）、乱伦人妻135、青春校园137、
#   AI专区166/AI短剧172/AI交流174（deepfake），及综合讨论/投诉/资源出售/
#   网友原创/转帖交流/求片悬赏/投稿送邀请码等非内容版块。标题敏感词
#   （幼态/师生/校生/偷拍/流出/强奸/乱伦/迷奸等）过滤，过滤保证不了整站
#   干净，壳里验收为准。
# 播放四级：中继第一（MissAV 服务端直提 m3u8，主720/备480，分片验真
#   #EXTM3U+首分片）；外站直连第二（123AV 番号现查，探不到直链如实报
#   原因不伪造）；磁力第三（游客详情可见才给，不可见说明登录墙）；
#   诊断第四（失败说清卡在哪）。无番号帖给外站关键词/诊断。
# 骨架：base.spider 三级导入、homeContent 带 list、移动 UA、单请求5秒/
#   总时限12秒、失败条目带原因、失败不缓存、真分页、vod_id 只存 tid、
#   gzip、extend 镜像注入、header dict、localProxy 四项。只 GET 公开内容。
import sys, re, json, time, gzip, zlib, html as _html
import urllib.request, urllib.parse, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'loli|preteen|underage|schoolgirl|student|teacher|incest|rape|'
                 r'voyeur|hidden.?cam|leaked|萝莉|幼女|幼态|幼態|未成年|师生|師生|'
                 r'校生|学生|學生|偷拍|流出|强奸|強姦|乱伦|亂倫|近亲|近親|迷奸|下药', re.I)


class Spider(_BaseSpider):
    HOSTS = ['https://sehuatang.live', 'https://sehuatang.net',
             'https://sehuatang.org', 'https://sehuatang.com']
    CLASSES = [
        {'type_id': '159', 'type_name': '新作区'},
        {'type_id': '121', 'type_name': '字幕分享'},
        {'type_id': '146', 'type_name': '自译字幕'},
        {'type_id': '145', 'type_name': '自提字幕'},
        {'type_id': '48', 'type_name': '亚洲性爱'},
        {'type_id': '49', 'type_name': '欧美性爱'},
        {'type_id': '117', 'type_name': '卡通动漫'},
        {'type_id': '165', 'type_name': '套图'},
        {'type_id': '139', 'type_name': 'TXT小说'},
        {'type_id': '154', 'type_name': '原创小说'},
        {'type_id': '136', 'type_name': '激情都市'},
        {'type_id': '138', 'type_name': '武侠虚幻'},
    ]
    MISSAV_HOSTS = ['https://missav.media', 'https://missav.fans']
    CODE_RE = re.compile(r'\b(?:FC2[- ]?PPV[- ]?\d{3,}|[A-Za-z]{2,10}[- ]\d{2,6}|[A-Za-z]{2,10}\d{3,6})\b', re.I)
    _Q_MAIN = ('720p', '480p', '360p', '240p', '1080p')
    _Q_ALT = ('480p', '360p', '240p', '720p', '1080p')

    def __init__(self):
        self.hosts = list(self.HOSTS)
        self.host = self.hosts[0]
        self._bad_until = {}
        self._meta = {}
        self._pics = {}
        self._last_err = ''

    def getDependence(self): return []
    def getName(self): return '色花堂'
    def destroy(self): return None
    def action(self, action): return {}

    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict):
                extend = json.dumps(extend)
            if isinstance(extend, (list, tuple)):
                extend = json.dumps({'hosts': list(extend)})
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'):
                        extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'):
                    extra += [h.strip() for h in re.split(r'[,#]', ext)
                              if h.strip().startswith('http')]
            norm = []
            for h in extra:
                p = urllib.parse.urlparse(h)
                if p.scheme in ('http', 'https') and p.netloc:
                    norm.append('%s://%s' % (p.scheme, p.netloc))
            if norm:
                self.hosts = norm + [h for h in self.hosts if h not in norm]
                self.host = self.hosts[0]
        except Exception:
            pass

    # ---------- 通用 ----------
    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(
            re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()

    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:30] or '播放'

    def _abs(self, u):
        u = _html.unescape(str(u or '')).strip()
        if u.startswith('//'):
            return 'https:' + u
        if u.startswith('http'):
            return u
        return urllib.parse.urljoin(self.host + '/', u)

    def _code_of(self, text):
        m = self.CODE_RE.search(str(text or ''))
        if not m:
            return ''
        code = re.sub(r'\s+', '-', m.group(0).strip()).upper()
        code = re.sub(r'^(FC2)-?(PPV)-?(\d+)$', r'\1-\2-\3', code)
        if '-' not in code:
            code = re.sub(r'^([A-Z]+)(\d+)$', r'\1-\2', code)
        return code

    def _fail(self, why=''):
        return {'vod_id': 'fail',
                'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '',
                'vod_remarks': '下拉刷新重试，或在 extend 填可用镜像域名'}

    def _get(self, path, deadline=None):
        deadline = deadline or time.time() + 12
        hosts = sorted(self.hosts,
                       key=lambda h: self._bad_until.get(h, 0) > time.time())
        errs = []
        for host in hosts:
            left = deadline - time.time()
            if left <= 0.5:
                break
            req = urllib.request.Request(host + path, headers={
                'User-Agent': UA, 'Accept-Encoding': 'gzip',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Referer': host + '/forum.php'})
            try:
                with urllib.request.urlopen(req, timeout=min(5, left)) as r:
                    raw = r.read(2 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc or raw[:2] == b'\x1f\x8b':
                        raw = gzip.decompress(raw)
                    elif 'deflate' in enc:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    page = raw.decode('utf-8', 'ignore')
            except urllib.error.HTTPError as e:
                errs.append('%s HTTP %s' % (urllib.parse.urlparse(host).netloc, e.code))
                self._bad_until[host] = time.time() + 600
                continue
            except Exception as e:
                errs.append('%s %s' % (urllib.parse.urlparse(host).netloc,
                                       type(e).__name__))
                self._bad_until[host] = time.time() + 600
                continue
            if 'Just a moment' in page or 'cf_chl' in page:
                errs.append('%s CF拦截' % urllib.parse.urlparse(host).netloc)
                self._bad_until[host] = time.time() + 600
                continue
            if 'Discuz' not in page and 'normalthread_' not in page \
                    and 't_f' not in page:
                errs.append('%s 非论坛页' % urllib.parse.urlparse(host).netloc)
                continue
            self.host = host
            return page
        self._last_err = '；'.join(errs[:3]) or '超时'
        return ''

    # ---------- 列表 ----------
    def _parse_list(self, page, fid):
        out, seen = [], set()
        for tid, row in re.findall(r'<tbody id="normalthread_(\d+)">(.*?)</tbody>',
                                   page or '', re.S):
            if tid in seen:
                continue
            m = re.search(r'class="s xst"[^>]*>([^<]+)<', row)
            if not m:
                continue
            title = self._clean(m.group(1))
            code = self._code_of(title)
            if BAD.search(title):
                continue
            seen.add(tid)
            em = re.search(r'<em>\[(?:<a[^>]*>)?([^\]<]+)', row)
            typ = self._clean(em.group(1)) if em else ''
            nums = re.findall(r'<td class="num">.*?<a[^>]*>(\d+)</a>.*?/(\d+)', row, re.S)
            remarks = (code or typ or '帖子') + ((' · ' + typ) if code and typ else '')
            if nums:
                remarks += ' · 回复%s/查看%s' % nums[0]
            vod = {'vod_id': tid, 'vod_name': title,
                   'vod_pic': self._pics.get(tid, ''), 'vod_remarks': remarks}
            out.append(vod)
            self._meta[tid] = dict(vod, type_name=typ, fid=str(fid))
        return out

    def _pagecount(self, page, pg):
        m = re.search(r'共\s*(\d+)\s*页', page or '')
        if m:
            return max(int(m.group(1)), pg)
        pages = [int(x) for x in re.findall(r'forum-\d+-(\d+)\.html', page or '')]
        return max(pages + [pg])

    def _detail_imgs(self, page):
        imgs = []
        for u in re.findall(r'zoomfile="([^"]+)"', page or ''):
            u = self._abs(u)
            if u not in imgs and 'static/image' not in u:
                imgs.append(u)
        if not imgs:
            for u in re.findall(r'<img[^>]+(?:file|src)="(https?://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"',
                                page or '', re.I):
                u = self._abs(u)
                if u not in imgs and 'avatar' not in u and 'static/image' not in u:
                    imgs.append(u)
        return imgs[:30]

    def _fill_covers(self, vods, deadline):
        need = [v for v in vods if not v.get('vod_pic')][:20]
        if not need or time.time() >= deadline:
            return

        def one(vod):
            # 直连无盾本体取首图，不走 _get 的坏域名标记（并发失败会误标本体）
            left = deadline - time.time()
            if left <= 0.5:
                return vod, ''
            req = urllib.request.Request(
                self.hosts[0] + '/thread-%s-1-1.html' % vod['vod_id'],
                headers={'User-Agent': UA, 'Accept-Encoding': 'gzip',
                         'Referer': self.hosts[0] + '/forum.php'})
            try:
                with urllib.request.urlopen(req, timeout=min(5, left)) as r:
                    raw = r.read(512 * 1024)
                    if 'gzip' in (r.headers.get('Content-Encoding') or '') \
                            or raw[:2] == b'\x1f\x8b':
                        raw = gzip.decompress(raw)
                imgs = self._detail_imgs(raw.decode('utf-8', 'ignore'))
            except Exception:
                imgs = []
            return vod, (imgs[0] if imgs else '')

        try:
            with ThreadPoolExecutor(max_workers=12) as ex:
                futs = [ex.submit(one, v) for v in need]
                try:
                    for fut in as_completed(
                            futs, timeout=max(1, deadline - time.time())):
                        try:
                            vod, pic = fut.result()
                        except Exception:
                            continue
                        if pic:
                            vod['vod_pic'] = pic
                            self._pics[vod['vod_id']] = pic
                            if vod['vod_id'] in self._meta:
                                self._meta[vod['vod_id']]['vod_pic'] = pic
                except Exception:
                    pass  # 超时保留已回填的封面，不整批丢弃
        except Exception:
            pass

    def _board(self, fid, pg, deadline):
        page = self._get('/forum-%s-%s.html' % (fid, pg), deadline)
        if not page:
            return None, 1
        return self._parse_list(page, fid), self._pagecount(page, pg)

    # ---------- 接口 ----------
    def homeContent(self, filter=None):
        deadline = time.time() + 12
        lst = []
        try:
            vods, _ = self._board('121', 1, deadline)
            if vods:
                self._fill_covers(vods, deadline)
                lst = vods[:20]
        except Exception as e:
            self._last_err = type(e).__name__
        if not lst:
            lst = [self._fail()]
        return {'class': self.CLASSES, 'filters': {}, 'list': lst}

    def homeVideoContent(self):
        return {'list': self.homeContent().get('list') or [self._fail()]}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        deadline = time.time() + 12
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        fid = str(tid or '121')
        if fid not in {c['type_id'] for c in self.CLASSES}:
            fid = '121'
        try:
            vods, pc = self._board(fid, pg, deadline)
        except Exception as e:
            vods, pc = None, pg
            self._last_err = type(e).__name__
        if vods is None:
            return {'list': [self._fail()], 'page': pg, 'pagecount': pg,
                    'limit': 30, 'total': 0}
        self._fill_covers(vods, deadline)
        return {'list': vods, 'page': pg, 'pagecount': pc,
                'limit': max(len(vods), 1), 'total': pc * max(len(vods), 1)}

    def searchContent(self, key, quick=False, pg='1'):
        # 站内搜索游客不可用：番号四版块首页标题扫描 + 番号合成条目
        deadline = time.time() + 12
        key = self._clean(key)
        if not key or BAD.search(key):
            return {'list': [], 'page': 1, 'pagecount': 1, 'limit': 30, 'total': 0}
        code = self._code_of(key)
        norm = self._norm_code(code) if code else ''
        out, seen = [], set()

        def scan(cls):
            vods, _ = self._board(cls['type_id'], 1, deadline)
            return vods or []

        try:
            with ThreadPoolExecutor(max_workers=4) as ex:
                for vods in ex.map(scan, self.CLASSES[:4],
                                   timeout=max(1, deadline - time.time())):
                    for v in vods:
                        hit = (norm and self._norm_code(
                            self._code_of(v['vod_name'])) == norm) or \
                            key.lower() in v['vod_name'].lower()
                        if hit and v['vod_id'] not in seen:
                            seen.add(v['vod_id'])
                            out.append(v)
        except Exception:
            pass
        if code and not out:
            vod = {'vod_id': 'code:' + code, 'vod_name': code + '（番号现查）',
                   'vod_pic': '', 'vod_remarks': '站内未扫到，播放走 MissAV 现查'}
            self._meta[vod['vod_id']] = dict(vod)
            out.append(vod)
        self._fill_covers(out, deadline)
        return {'list': out, 'page': 1, 'pagecount': 1,
                'limit': max(len(out), 1), 'total': len(out)}

    def detailContent(self, ids):
        deadline = time.time() + 12
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ''
        else:
            vid = str(ids or '')
        meta = self._meta.get(vid) or {}
        title = meta.get('vod_name', '')
        pic = meta.get('vod_pic', '') or self._pics.get(vid, '')
        content = ''
        imgs = []
        magnets = []
        if vid.isdigit():
            page = self._get('/thread-%s-1-1.html' % vid, deadline)
            if page:
                m = re.search(r'<title>([^<]+)</title>', page, re.S)
                if m:
                    t = self._clean(m.group(1))
                    t = re.sub(r'\s*-\s*Powered by Discuz!?\s*$', '', t)
                    parts = t.rsplit(' - ', 2)  # 标题 - 版块 - 98堂[原色花堂]
                    if len(parts) == 3 and '98堂' in parts[2]:
                        t = parts[0]
                    if t and self._code_of(t):
                        title = t
                body = re.search(r'class="t_f"[^>]*>(.*?)</td>', page, re.S)
                if body:
                    content = self._clean(body.group(1))[:500]
                imgs = self._detail_imgs(page)
                magnets = re.findall(r'magnet:\?xt=urn:btih:[A-Za-z0-9]+[^\s"<]*', page)[:5]
                if imgs:
                    pic = pic or imgs[0]
                    self._pics[vid] = pic
        if not title and vid.startswith('code:'):
            title = vid[5:]
        if BAD.search(title):
            return {'list': [dict(self._fail('该帖标题含敏感词，已过滤'),
                                  vod_play_from='色花堂',
                                  vod_play_url='诊断$diag:bad')]}
        code = self._code_of(title) or (vid[5:] if vid.startswith('code:') else '')
        froms, urls = [], []
        if code:
            froms.append('番号中继')
            urls.append('%s 主线720$code:%s#%s 备线480$code2:%s'
                        % (self._ep(code), code, self._ep(code), code))
            froms.append('外站直连')
            urls.append('123AV现查$ext123:%s' % code)
        else:
            froms.append('番号中继')
            urls.append('无番号无法中继$diag:nocode')
            froms.append('外站直连')
            urls.append('无番号无法现查$diag:nocode')
        froms.append('磁力')
        if magnets:
            urls.append('#'.join('磁力%d$%s' % (i + 1, m)
                                 for i, m in enumerate(magnets)))
        else:
            urls.append('磁力需登录不可见$diag:magnet')
        if imgs:
            froms.append('剧照')
            urls.append('剧照%d张$pics://%s' % (len(imgs), '&&'.join(imgs)))
        froms.append('诊断')
        urls.append('播放说明$diag:info')
        vod = {'vod_id': vid, 'vod_name': title or ('帖子 ' + vid),
               'vod_pic': pic, 'vod_remarks': code,
               'vod_content': content or '附件/磁力需登录，本源不绕登录，播放靠番号现查。',
               'type_name': meta.get('type_name', ''),
               'vod_year': '', 'vod_area': '', 'vod_actor': '',
               'vod_director': '',
               'vod_play_from': '$$$'.join(froms),
               'vod_play_url': '$$$'.join(urls)}
        return {'list': [vod]}

    # ---------- MissAV 番号现查 ----------
    def _norm_code(self, s):
        t = re.sub(r'[^A-Za-z0-9]', '', str(s or '')).upper()
        m = re.match(r'^([A-Z]+)0*(\d+)$', t)
        return (m.group(1) + m.group(2)) if m else t

    def _code_variants(self, code):
        cands = [code]
        m = re.match(r'^(.*?)-(\d+)$', code)
        if m:
            pre, num = m.group(1), m.group(2)
            cands.append(pre + '-' + (num.lstrip('0') or '0'))
            cands.append(pre + '-' + num.zfill(5))
            cands.append(pre + '-' + num.zfill(3))
        out = []
        for c in cands:
            if c and c not in out:
                out.append(c)
        return out[:4]

    def _missav_get(self, host, path, deadline):
        req = urllib.request.Request(host + path, headers={
            'User-Agent': UA, 'Accept-Encoding': 'gzip',
            'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': host + '/cn'})
        with urllib.request.urlopen(
                req, timeout=min(5, max(1, deadline - time.time()))) as r:
            raw = r.read(2 * 1024 * 1024)
            enc = (r.headers.get('Content-Encoding') or '').lower()
            if 'gzip' in enc:
                raw = gzip.decompress(raw)
            elif 'deflate' in enc:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
            return raw.decode('utf-8', 'ignore')

    @staticmethod
    def _unpack(payload, radix, count, words):
        digs = '0123456789abcdefghijklmnopqrstuvwxyz'

        def tb(n):
            if n == 0:
                return '0'
            out = ''
            while n:
                out = digs[n % radix] + out
                n //= radix
            return out

        table = {tb(i): (words[i] if i < len(words) and words[i] else tb(i))
                 for i in range(count)}
        return re.sub(r'\b\w+\b', lambda m: table.get(m.group(0), m.group(0)),
                      payload)

    def _quality_rank(self, url, pref):
        m = re.search(r'(?:x|/)(\d{3,4})p?(?:/|$)', str(url or '').lower())
        height = int(m.group(1)) if m else 0
        for i, q in enumerate(pref):
            if height == int(q[:-1]):
                return i
        return len(pref)

    def _missav_sources(self, page):
        found = []
        m = re.search(
            r"""eval\(function\(p,a,c,k,e,d\).*?\}\s*\(\s*(['"])((?:\\.|(?!\1).)*)\1\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(['"])((?:\\.|(?!\5).)*)\5\s*\.split\(\s*(['"])\|\7\s*\)""",
            page or '', re.S)
        texts = []
        if m:
            try:
                texts.append(self._unpack(
                    m.group(2).replace("\\'", "'"), int(m.group(3)),
                    int(m.group(4)),
                    m.group(6).replace("\\'", "'").split('|')))
            except Exception:
                pass
        texts.append(page or '')
        for src in texts:
            src = src.replace('\\/', '/')
            for mm in re.finditer(r"https?://[^\s\"'<>]+?\.m3u8(?:\?[^\s\"'<>]*)?",
                                  src):
                u = _html.unescape(mm.group(0))
                if u not in found and not re.search(r'preview|trailer|/ads?/',
                                                    u, re.I):
                    found.append(u)
            if found:
                break
        if not found:
            mm = re.search(r'surrit[^\s\"\']*?/([0-9a-f-]{36})/', page or '')
            if mm:
                found.append('https://surrit.mrstcdn.store/%s/playlist.m3u8'
                             % mm.group(1))
        return found

    def _fetch_text(self, url, deadline, referer=None, limit=262144):
        left = 4.0
        if deadline:
            left = min(4.0, deadline - time.time())
            if left <= 0.3:
                return '', ''
        headers = {'User-Agent': UA}
        if referer:
            headers['Referer'] = referer
        try:
            with urllib.request.urlopen(
                    urllib.request.Request(url, headers=headers),
                    timeout=left) as r:
                return r.geturl(), r.read(limit).decode('utf-8', 'ignore')
        except Exception:
            return '', ''

    def _expand_sources(self, sources, deadline, referer, pref):
        out = []
        have_pref = any(self._quality_rank(u, pref) == 0 for u in sources)
        for u in sources:
            if self._quality_rank(u, pref) < len(pref):
                if u not in out:
                    out.append(u)
                continue
            if have_pref:
                if u not in out:
                    out.append(u)
                continue
            final, txt = self._fetch_text(u, deadline, referer)
            if '#EXTM3U' in txt:
                for line in txt.splitlines():
                    line = line.strip()
                    if line and not line.startswith('#'):
                        v = urllib.parse.urljoin(final or u, line)
                        if '.m3u8' in v and v not in out:
                            out.append(v)
            if u not in out:
                out.append(u)
        out.sort(key=lambda u: self._quality_rank(u, pref))
        return out

    def _probe(self, url, deadline=None, referer=None):
        final, txt = self._fetch_text(url, deadline, referer)
        if '#EXTM3U' not in txt:
            return False
        entries = [l.strip() for l in txt.splitlines()
                   if l.strip() and not l.startswith('#')]
        if not entries:
            return False
        first = urllib.parse.urljoin(final or url, entries[0])
        if '.m3u8' in first:
            variants = sorted(
                (urllib.parse.urljoin(final or url, e) for e in entries),
                key=lambda u: self._quality_rank(u, self._Q_MAIN))
            return self._probe(variants[0], deadline, referer)
        left = 4.0
        if deadline:
            left = min(4.0, deadline - time.time())
            if left <= 0.3:
                return False
        headers = {'User-Agent': UA, 'Range': 'bytes=0-1023'}
        if referer:
            headers['Referer'] = referer
        try:
            with urllib.request.urlopen(
                    urllib.request.Request(first, headers=headers),
                    timeout=left) as r:
                return r.status in (200, 206) and len(r.read(1024)) > 0
        except Exception:
            return False

    _MISSAV_NAV = {'vip', 'chinese-subtitle', 'new', 'release', 'uncensored-leak',
                   'actresses', 'genres', 'makers', 'today-hot', 'weekly-hot',
                   'monthly-hot', 'saved', 'playlists', 'history', 'contact',
                   'ads', 'terms', 'upload', 'articles', 'search', 'login',
                   'register', 'fc2', 'heyzo', 'tokyohot', '1pondo',
                   'caribbeancom', 'caribbeancompr', '10musume', 'pacopacomama',
                   'gachinco', 'xxxav', 'marriedslash', 'madou', 'twav',
                   'furuke', 'klive', 'clive'}

    def _missav_slugs(self, sp):
        slugs = []
        for x, alt in re.findall(r'href="[^"]*/cn/([a-z0-9][a-z0-9-]*)"\s+alt="([^"]*)"', sp):
            if x == alt and x not in slugs and x not in self._MISSAV_NAV \
                    and not BAD.search(x):
                slugs.append(x)
        if not slugs:
            for x in re.findall(r'href="[^"]*/cn/([a-z0-9][a-z0-9-]*)"', sp):
                if '-' not in x or x in slugs or x in self._MISSAV_NAV \
                        or BAD.search(x):
                    continue
                slugs.append(x)
        return slugs

    def _slug_matches_code(self, slug, norm):
        if self._norm_code(slug) == norm:
            return True
        parts = str(slug or '').split('-')
        return len(parts) > 2 and self._norm_code('-'.join(parts[:2])) == norm

    def _play_by_code(self, code, alt=False):
        code = self._code_of(code) or str(code or '').strip().upper()
        deadline = time.time() + 12
        errs = []
        if not code or BAD.search(code):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                    'header': {'User-Agent': UA}, 'format': '',
                    'msg': '无番号，无法现查播放直链'}
        norm = self._norm_code(code)
        variants = self._code_variants(code)
        pref = self._Q_ALT if alt else self._Q_MAIN

        def try_page(host, slug, page):
            flat = re.sub(r'[^A-Za-z0-9]', '', page[:200000]).upper()
            if norm not in flat and not any(
                    re.sub(r'[^A-Za-z0-9]', '', v).upper() in flat
                    for v in variants):
                return None
            for u in self._expand_sources(self._missav_sources(page), deadline,
                                          host + '/cn/' + slug, pref):
                if time.time() < deadline and \
                        self._probe(u, deadline, host + '/cn/' + slug):
                    return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': u,
                            'header': {'User-Agent': UA,
                                       'Referer': host + '/cn/' + slug},
                            'format': 'application/x-mpegURL'}
            return False

        hosts = list(reversed(self.MISSAV_HOSTS)) if alt else self.MISSAV_HOSTS
        for host in hosts:
            if time.time() >= deadline:
                break
            netloc = urllib.parse.urlparse(host).netloc
            host_ok = False
            for var in variants:
                if time.time() >= deadline:
                    break
                slug = var.lower()
                try:
                    page = self._missav_get(host, '/cn/' + urllib.parse.quote(slug),
                                            deadline)
                except urllib.error.HTTPError as e:
                    host_ok = True
                    if e.code != 404:
                        errs.append('%s HTTP %s' % (netloc, e.code))
                    continue
                except Exception as e:
                    errs.append('%s %s' % (netloc, type(e).__name__))
                    break
                host_ok = True
                r = try_page(host, slug, page)
                if r:
                    return r
                if r is False:
                    errs.append('%s %s 未抽到可播直链' % (netloc, var))
            if host_ok and time.time() < deadline:
                for var in variants:
                    if time.time() >= deadline:
                        break
                    try:
                        sp = self._missav_get(
                            host, '/cn/search/' + urllib.parse.quote(var), deadline)
                    except Exception as e:
                        errs.append('%s %s' % (netloc, type(e).__name__))
                        break
                    cand = [x for x in self._missav_slugs(sp)
                            if self._slug_matches_code(x, norm)]
                    if not cand:
                        continue
                    try:
                        page = self._missav_get(host, '/cn/' + cand[0], deadline)
                    except Exception:
                        continue
                    r = try_page(host, cand[0], page)
                    if r:
                        return r
                    if r is False:
                        errs.append('%s %s 未抽到可播直链' % (netloc, cand[0]))
                    break
                else:
                    errs.append('%s 搜索无番号匹配' % netloc)
            if host_ok:
                break
        return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                'header': {'User-Agent': UA}, 'format': '',
                'msg': '番号 %s 现查失败: %s' % (code, '；'.join(errs[:3]) or '超时')}

    def _play_123av(self, code):
        # 外站直连第二级：123AV 公开页现查，抽不到直链如实降级不伪造
        deadline = time.time() + 12
        slug = str(code or '').strip().lower()
        errs = []
        for path in ('/en/v/' + slug, '/en/search?keyword=' + slug):
            if time.time() >= deadline:
                break
            try:
                _, page = self._fetch_text('https://123av.com' + path, deadline,
                                           'https://123av.com/')
            except Exception as e:
                errs.append('%s %s' % (path, type(e).__name__))
                continue
            for u in re.findall(r'https?://[^\s"\'\\]+\.m3u8[^\s"\'\\]*', page):
                if self._probe(u, deadline, 'https://123av.com/'):
                    return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': u,
                            'header': {'User-Agent': UA,
                                       'Referer': 'https://123av.com/'},
                            'format': 'application/x-mpegURL'}
            errs.append('%s 页面无公开直链(播放器走站内接口/验证)' % path)
        return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                'header': {'User-Agent': UA}, 'format': '',
                'msg': '123AV 现查 %s 无直链: %s，请用番号中继线'
                       % (code, '；'.join(errs[:2]))}

    def playerContent(self, flag, id, vipFlags=None):
        try:
            eid = str(id or '')
            header = {'User-Agent': UA, 'Referer': self.host + '/'}
            if eid.startswith('code2:'):
                return self._play_by_code(eid[6:], alt=True)
            if eid.startswith('code:'):
                return self._play_by_code(eid[5:])
            if eid.startswith('ext123:'):
                return self._play_123av(eid[7:])
            if eid.startswith('magnet:'):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': eid,
                        'header': header, 'format': ''}
            if eid.startswith('diag:'):
                msgs = {'nocode': '该帖标题无番号，中继/外站现查无从下手；可看剧照或换番号帖',
                        'magnet': '磁力/附件在登录墙内，游客不可见，本源不绕登录',
                        'info': '四级：番号中继(MissAV主720/备480)>外站直连(123AV)>磁力(需登录)>诊断；中继失败多为该番号未收录或流域名不可达，换备线或换帖',
                        'bad': '该帖标题含敏感词，已过滤'}
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                        'header': header, 'format': '',
                        'msg': msgs.get(eid[5:], '无法播放: ' + eid[5:])}
            if eid.startswith('pics://'):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': eid,
                        'header': header, 'format': ''}
            code = self._code_of(eid)
            if code:
                return self._play_by_code(code)
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                    'header': header, 'format': '',
                    'msg': '播放地址无法解析: ' + eid[:60]}
        except Exception as e:
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                    'header': {'User-Agent': UA}, 'format': '',
                    'msg': '播放现查失败: ' + type(e).__name__}

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|mkv|avi|mov|flv|ts)(\?|$)',
                              str(url or ''), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, 'text/plain', b'not found', {}]
