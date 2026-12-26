# -*- coding: utf-8 -*-
# 百度资源 TVBox Python 源（优化版，2026-12-17 联网实测）
#
# 站点形态：MacCMS 资源站公开 JSON 接口（只 GET）
#   https://api.apibdzy.com/api.php/provide/vod/
#   ac=list 只有简字段（无封面）但带 class 分类表；ac=detail 字段全
#   （封面/演员/导演/年份/地区/简介/vod_play_url），故列表/分类/
#   搜索/详情统一走 ac=detail，分类表从 ac=list 的 class 动态取。
#   分类 t=<type_id>&pg=N，搜索 wd=<词>&pg=N，详情 ids=<数字id>，
#   pagecount/total/limit 用接口真实值，不伪造分页。
#   父类容器（电影/电视剧/综艺/动漫等，t 查询实测为空）按名称过滤，
#   只留可点叶子分类；各备用接口父类 id 不同，按名称过滤才不串站。
# 备用接口：百度不可达时轮试魔都/量子/暴风（均 https，2026-12-17
#   实测 ac=detail code=1 有数据）。各站片库与分类 id 不同：
#   vod_id/type_id/集id 都带 host 标记（h<序号>:），分类/详情/播放
#   按标记钉住原接口查，不拿别站的同号 id 串站。
# 播放：vod_play_from/vod_play_url 按 $$$ 分线路、# 分集解析；
#   直链线路（m3u8/mp4）排前面，解析页线路保留兜底不丢。
#   集 id 只存 host标记+vod_id+线路序号+集序号，不塞直链；
#   playerContent 现查详情取地址（防签名/地址轮换过期），
#   直链经 _probe_media 实测媒体头通过才 parse=0，验不过降 parse=1。
# 骨架（库内升级版）：移动 UA、单请求 5 秒/接口总时限 12 秒、gzip、
#   快照类目+首页列表秒出、失败条目不空白、只缓存成功非空结果、
#   缓存有上限、敏感分类与标题过滤、init 不改全局 HOSTS。
# extend 可传 JSON {"host": "https://..."} / {"hosts": [...]} /
#   逗号分隔域名串指定首选接口（只接受 https，http 自动升 https）。
# 只返回直链给壳子播，不下载落盘。
import sys
import re
import json
import time
import gzip
import zlib
import base64
import html as _html
import urllib.request
import urllib.error
import urllib.parse
from collections import OrderedDict

sys.path.append('..')
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        from base.spider import BaseSpider as _BaseSpider
    except Exception:
        _BaseSpider = object

# 候选接口（全 https，无明文 http）；序号即 host 标记 h<序号>，勿乱序
HOSTS = ('https://api.apibdzy.com', 'https://caiji.moduapi.cc',
         'https://cj.lziapi.com', 'https://bfzyapi.com')
API_PATH = '/api.php/provide/vod/'
UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36')
REQ_TIMEOUT = 5        # 单请求上限（秒）
TOTAL_TIMEOUT = 12     # 单接口总时限（秒）
CACHE_TTL = 120
CACHE_MAX = 64         # 接口缓存条数上限
META_MAX = 256         # 列表 meta 缓存上限
# 父类容器名：t 查询为空，只留叶子分类（各接口父类 id 不同，按名过滤）
PARENT_NAMES = {'电影', '电视剧', '综艺', '动漫', '电影片', '连续剧',
                '综艺片', '动漫片'}
# 敏感分类/标题词：动态分类、兜底分类、列表标题、详情统一过滤
SENSITIVE_WORDS = ('伦理', '三级', '两性课堂', '写真热舞', '里番',
                   '成人', '情色', '色情', '偷拍', '流出', '无码',
                   '有码', '福利姬', '性爱', '做爱', '自慰', '催情',
                   '春药', '肉欲', '欲女', '淫乱', '激情视频')
# 类目快照（2026-12-17 百度接口实测 class，剔父类与敏感类，带 h0 标记）
SNAPSHOT_CATEGORIES = [{'type_id': 'h0:6', 'type_name': '动作片'},
 {'type_id': 'h0:7', 'type_name': '喜剧片'},
 {'type_id': 'h0:8', 'type_name': '爱情片'},
 {'type_id': 'h0:9', 'type_name': '科幻片'},
 {'type_id': 'h0:10', 'type_name': '恐怖片'},
 {'type_id': 'h0:11', 'type_name': '剧情片'},
 {'type_id': 'h0:12', 'type_name': '战争片'},
 {'type_id': 'h0:13', 'type_name': '大陆剧'},
 {'type_id': 'h0:14', 'type_name': '欧美剧'},
 {'type_id': 'h0:15', 'type_name': '韩剧'},
 {'type_id': 'h0:16', 'type_name': '日剧'},
 {'type_id': 'h0:17', 'type_name': '港澳剧'},
 {'type_id': 'h0:18', 'type_name': '台湾剧'},
 {'type_id': 'h0:19', 'type_name': '泰剧'},
 {'type_id': 'h0:20', 'type_name': '纪录片'},
 {'type_id': 'h0:23', 'type_name': '其他剧'},
 {'type_id': 'h0:25', 'type_name': '大陆综艺'},
 {'type_id': 'h0:26', 'type_name': '日韩综艺'},
 {'type_id': 'h0:27', 'type_name': '港台综艺'},
 {'type_id': 'h0:28', 'type_name': '欧美综艺'},
 {'type_id': 'h0:29', 'type_name': '国产动漫'},
 {'type_id': 'h0:30', 'type_name': '日韩动漫'},
 {'type_id': 'h0:31', 'type_name': '欧美动漫'},
 {'type_id': 'h0:39', 'type_name': '动画电影'},
 {'type_id': 'h0:44', 'type_name': '港台动漫'},
 {'type_id': 'h0:45', 'type_name': '海外动漫'},
 {'type_id': 'h0:47', 'type_name': '演唱会'},
 {'type_id': 'h0:48', 'type_name': '体育赛事'},
 {'type_id': 'h0:49', 'type_name': '篮球'},
 {'type_id': 'h0:50', 'type_name': '足球'},
 {'type_id': 'h0:51', 'type_name': '预告片'},
 {'type_id': 'h0:52', 'type_name': '斯诺克'},
 {'type_id': 'h0:53', 'type_name': '影视解说'},
 {'type_id': 'h0:54', 'type_name': 'ai短剧'},
 {'type_id': 'h0:62', 'type_name': '4K电影'},
 {'type_id': 'h0:63', 'type_name': '有声动漫'},
 {'type_id': 'h0:64', 'type_name': '女频恋爱'},
 {'type_id': 'h0:65', 'type_name': '反转爽剧'},
 {'type_id': 'h0:66', 'type_name': '古装仙侠'},
 {'type_id': 'h0:67', 'type_name': '年代穿越'},
 {'type_id': 'h0:68', 'type_name': '脑洞悬疑'},
 {'type_id': 'h0:69', 'type_name': '现代都市'},
 {'type_id': 'h0:70', 'type_name': '邵氏电影'}]
# 首页列表快照（2026-12-17 百度接口 ac=detail pg=1 实测，封面非空）
SNAPSHOT_HOME = [{'vod_id': 'h0:52814',
  'vod_name': '广州风云',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/cdb9afc8327774f9c87acb7faf1f9300.jpg',
  'vod_remarks': '更新第06集',
  'type_name': '大陆剧'},
 {'vod_id': 'h0:52483',
  'vod_name': '“NO-CLUE”TRIP',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/06706e298fa5adbd50cb0fe87eace486.jpg',
  'vod_remarks': '更新第05集',
  'type_name': '日韩综艺'},
 {'vod_id': 'h0:122',
  'vod_name': '食尚玩家',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/0159086001b24cbc3e726773f187e670.jpg',
  'vod_remarks': '更新20261216',
  'type_name': '港台综艺'},
 {'vod_id': 'h0:52841',
  'vod_name': '咩咩黑羊',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/1d382bc56d96eb07dfdb817a2db7b940.jpg',
  'vod_remarks': '更新HD',
  'type_name': '喜剧片'},
 {'vod_id': 'h0:52840',
  'vod_name': '无始无终2026',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/38ef57cff7e4c87155784fabfbf520ef.jpg',
  'vod_remarks': '更新HD',
  'type_name': '剧情片'},
 {'vod_id': 'h0:52468',
  'vod_name': '女子奇袭队',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/8e85eb6e8d2e237b7d34b55cc3e692df.jpg',
  'vod_remarks': '更新第36集',
  'type_name': '大陆剧'},
 {'vod_id': 'h0:52839',
  'vod_name': '谜藏真相',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/b4bf7881221c3490e1575099a03ec1f5.jpg',
  'vod_remarks': '更新第07集',
  'type_name': '其他剧'},
 {'vod_id': 'h0:1485',
  'vod_name': '小姐不熙娣',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/fc8a5f70df3383f071300dfa80a3e1db.jpg',
  'vod_remarks': '更新20261216',
  'type_name': '港台综艺'},
 {'vod_id': 'h0:50825',
  'vod_name': '诛仙第四季',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/9d9bda3b8b438f96c3ec321cbde9a4ce.jpg',
  'vod_remarks': '更新第20集',
  'type_name': '国产动漫'},
 {'vod_id': 'h0:52823',
  'vod_name': '雪中悍刀行动画',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/3c72d8d5f29bd1812ab1c686e6861cf3.jpg',
  'vod_remarks': '更新第04集',
  'type_name': '国产动漫'},
 {'vod_id': 'h0:52838',
  'vod_name': '地理补习课',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/d0927abe829f55e9062c8297e9f07e3a.jpg',
  'vod_remarks': '更新HD',
  'type_name': '喜剧片'},
 {'vod_id': 'h0:116',
  'vod_name': 'WTO姐妹会',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/a0ba3d2b3908b041909bae92addd57f2.jpg',
  'vod_remarks': '更新20261216',
  'type_name': '港台综艺'},
 {'vod_id': 'h0:52172',
  'vod_name': '米斯蒂·格林',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/f1499b5f821ca4fe43259ad733be26d7.jpg',
  'vod_remarks': '更新HD',
  'type_name': '剧情片'},
 {'vod_id': 'h0:117',
  'vod_name': '全民星攻略',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/48d3122bdea2781064dd04cb01c5786b.jpg',
  'vod_remarks': '更新20261216',
  'type_name': '港台综艺'},
 {'vod_id': 'h0:1522',
  'vod_name': '姊妹靓起来',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/dae122af0484fc920aec7e80137ba6b9.jpg',
  'vod_remarks': '更新202509111',
  'type_name': '港台综艺'},
 {'vod_id': 'h0:52837',
  'vod_name': '国民Quiz',
  'vod_pic': 'https://img.bdzyimg1.com/upload/vod/20261217-1/e8bb0be279259a9194b641c1edf3c0ce.jpg',
  'vod_remarks': '更新第08集',
  'type_name': '韩剧'}]

_WORKING_HOST = [HOSTS[0]]  # 模块级记住上次通的接口，新建实例不重踩
_API_CACHE = OrderedDict()  # host?参数 -> (过期时间, dict)，只存成功非空


class Spider(_BaseSpider):
    def __init__(self):
        self.hosts = list(HOSTS)          # 实例候选表，init 只改这里
        self.host = _WORKING_HOST[0]
        self.siteUrl = self.host
        self._bad_until = {}
        self._meta = OrderedDict()
        self._deadline = 0
        self._last_err = ''

    # ---------- 契约补齐 ----------
    def getDependence(self):
        return []

    def getName(self):
        return '百度资源'

    def action(self, action=None):
        return {}

    def destroy(self):
        self._meta.clear()
        self._bad_until.clear()
        return None

    def init(self, extend=''):
        # 解析 extend 注入首选接口；只改实例表，绝不改全局 HOSTS
        try:
            raw_hosts = []
            if isinstance(extend, dict):
                raw_hosts = extend.get('hosts') or [extend.get('host', '')]
            elif isinstance(extend, (list, tuple)):
                raw_hosts = list(extend)
            elif extend:
                text = str(extend).strip()
                try:
                    obj = json.loads(text)
                    if isinstance(obj, dict):
                        raw_hosts = obj.get('hosts') or [obj.get('host', '')]
                    elif isinstance(obj, list):
                        raw_hosts = obj
                    else:
                        raw_hosts = [str(obj)]
                except Exception:
                    raw_hosts = re.split(r'[,;，；\s]+', text)
            custom = []
            for h in raw_hosts:
                h = self._norm_host(h)
                if h and h not in custom:
                    custom.append(h)
            if custom:
                self.hosts = custom + [h for h in HOSTS if h not in custom]
                self.host = custom[0]
                self.siteUrl = self.host
        except Exception:
            pass

    @staticmethod
    def _norm_host(h):
        h = str(h or '').strip().rstrip('/')
        if not h:
            return ''
        if not re.match(r'https?://', h, re.I):
            h = 'https://' + h
        try:
            p = urllib.parse.urlparse(h)
        except Exception:
            return ''
        if not p.netloc or p.username or p.password:
            return ''
        # 只留 scheme+netloc，http 明文一律升 https
        return 'https://' + p.netloc

    # ---------- host 标记：防串站 ----------
    @staticmethod
    def _host_tag(host):
        if host in HOSTS:
            return 'h%d:' % HOSTS.index(host)
        # extend 自定义接口：base64url 编码 host 进标记，仍可钉回原站
        enc = base64.urlsafe_b64encode(
            str(host).encode('utf-8')).decode('ascii').rstrip('=')
        return 'hc%s:' % enc

    @staticmethod
    def _split_tag(raw):
        """'h0:123' -> (host, '123')；无标记 -> (None, 原串)。"""
        m = re.match(r'(h\d+|hc[A-Za-z0-9_-]+):(.*)$', str(raw or ''),
                     re.S)
        if not m:
            return None, str(raw or '')
        tag, rest = m.group(1), m.group(2)
        if tag.startswith('hc'):
            try:
                pad = '=' * (-len(tag[2:]) % 4)
                host = base64.urlsafe_b64decode(
                    tag[2:] + pad).decode('utf-8')
                host = Spider._norm_host(host)
                return (host or None), rest
            except Exception:
                return None, rest
        idx = int(tag[1:])
        if 0 <= idx < len(HOSTS):
            return HOSTS[idx], rest
        return None, rest

    # ---------- 网络：候选轮试 + 校验 + 冷却 + 缓存 + 总时限 ----------
    def _begin(self):
        self._deadline = time.time() + TOTAL_TIMEOUT
        self._last_err = ''

    def _remain(self):
        return self._deadline - time.time()

    @staticmethod
    def _valid(data):
        return isinstance(data, dict) and str(data.get('code')) == '1'

    def _fetch(self, host, params):
        url = host + API_PATH + '?' + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={
            'User-Agent': UA, 'Referer': host + '/',
            'Accept': 'application/json,text/plain,*/*',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Accept-Encoding': 'gzip'})
        timeout = max(0.5, min(REQ_TIMEOUT, self._remain()))
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(8 * 1024 * 1024 + 1)
            enc = (r.headers.get('Content-Encoding') or '').lower()
        if enc == 'gzip' or raw[:2] == b'\x1f\x8b':
            raw = gzip.decompress(raw)
        elif enc == 'deflate':
            raw = zlib.decompress(raw)
        return json.loads(raw.decode('utf-8', 'ignore'))

    def _api(self, params, hosts=None, require_class=False, force=False):
        """成功返回 dict，失败返回 {} 并记 _last_err。
        hosts 给定则只查这些（钉站防串）；否则按实例候选表轮试。
        只缓存成功且非空（有 list 或 class）的结果，空结果不缓存。"""
        key = urllib.parse.urlencode(sorted(params.items()))
        now = time.time()
        if hosts:
            order = list(hosts)
        else:
            order = [self.host] + [h for h in self.hosts
                                   if h != self.host]
            fresh = [h for h in order
                     if self._bad_until.get(h, 0) <= now]
            order = fresh or order
        errs = []
        for host in order:
            if self._remain() <= 0.3:
                errs.append('总时限%d秒已到' % TOTAL_TIMEOUT)
                break
            ckey = host + '?' + key
            if not force:
                hit = _API_CACHE.get(ckey)
                if hit and hit[0] > now:
                    _API_CACHE.move_to_end(ckey)
                    self.host = host
                    self.siteUrl = host
                    if host in HOSTS:
                        _WORKING_HOST[0] = host
                    return hit[1]
            # 钉站单查不吃冷却（用户重试要真查）；轮试跳过冷却中的
            if not hosts and self._bad_until.get(host, 0) > now:
                continue
            try:
                data = self._fetch(host, params)
            except Exception as e:
                data = None
                errs.append('%s %s' % (urllib.parse.urlparse(host).netloc,
                                       type(e).__name__))
            if self._valid(data) and not (require_class
                                          and not data.get('class')):
                self.host = host
                self.siteUrl = host
                if host in HOSTS:
                    _WORKING_HOST[0] = host
                if data.get('list') or data.get('class'):
                    _API_CACHE[ckey] = (time.time() + CACHE_TTL, data)
                    _API_CACHE.move_to_end(ckey)
                    while len(_API_CACHE) > CACHE_MAX:
                        _API_CACHE.popitem(last=False)
                return data
            if data is not None:
                errs.append('%s 返回异常' %
                            urllib.parse.urlparse(host).netloc)
            self._bad_until[host] = time.time() + 600
        self._last_err = '；'.join(errs[:3]) or '接口无响应'
        return {}

    # ---------- 清洗与过滤 ----------
    @staticmethod
    def _clean(s):
        s = re.sub(r'<[^>]+>', ' ', str(s or ''))
        s = _html.unescape(s).replace('\xa0', ' ')
        return re.sub(r'\s+', ' ', s).strip()

    @staticmethod
    def _sensitive(*texts):
        blob = ' '.join(str(t or '') for t in texts)
        return any(w in blob for w in SENSITIVE_WORDS)

    @staticmethod
    def _pic(u):
        u = str(u or '').strip()
        if u.startswith('//'):
            u = 'https:' + u
        elif u.startswith('http://'):
            u = 'https://' + u[len('http://'):]
        return u

    def _fail_item(self):
        reason = self._clean(self._last_err)[:80] or '接口无响应'
        return {'vod_id': 'err:retry',
                'vod_name': '加载失败: ' + reason,
                'vod_pic': '', 'vod_remarks': '重新进入或下拉刷新重试'}

    # ---------- 列表 ----------
    def _item(self, v, host):
        item = {
            'vod_id': self._host_tag(host) + str(v.get('vod_id', '')),
            'vod_name': self._clean(v.get('vod_name')),
            'vod_pic': self._pic(v.get('vod_pic')),
            'vod_remarks': self._clean(v.get('vod_remarks')),
            'type_name': self._clean(v.get('type_name')),
            'vod_year': self._clean(v.get('vod_year')),
            'vod_area': self._clean(v.get('vod_area')),
        }
        self._meta[item['vod_id']] = dict(item)
        self._meta.move_to_end(item['vod_id'])
        while len(self._meta) > META_MAX:
            self._meta.popitem(last=False)
        return item

    def _list_result(self, data, pg, host):
        items, seen = [], set()
        for v in (data.get('list') or []):
            if self._sensitive(v.get('vod_name'), v.get('type_name'),
                               v.get('vod_class')):
                continue
            item = self._item(v, host)
            if not item['vod_id'].split(':')[-1] \
                    or item['vod_id'] in seen or not item['vod_name']:
                continue
            seen.add(item['vod_id'])
            items.append(item)
        def _int(val, default):
            try:
                return int(val)
            except Exception:
                return default
        pagecount = _int(data.get('pagecount'), int(pg))
        total = _int(data.get('total'), len(items))
        limit = _int(data.get('limit'), 20) or 20
        return {'list': items, 'page': int(pg),
                'pagecount': max(pagecount, int(pg)) if items
                else pagecount,
                'limit': limit, 'total': total}

    def _categories(self):
        data = self._api({'ac': 'list', 'pg': 1}, require_class=True)
        cats = []
        for c in (data.get('class') or []):
            try:
                tid = int(c.get('type_id'))
            except Exception:
                continue
            name = self._clean(c.get('type_name'))
            if not name or name in PARENT_NAMES or self._sensitive(name):
                continue
            cats.append({'type_id': self._host_tag(self.host) + str(tid),
                         'type_name': name})
        if len(cats) >= 5:
            return cats
        # 快照兜底：自带 h0 标记，点进去仍钉百度接口，不串站
        return [dict(c) for c in SNAPSHOT_CATEGORIES]

    def _home_list(self):
        data = self._api({'ac': 'detail', 'pg': 1})
        if data:
            items = self._list_result(data, 1, self.host)['list']
            if items:
                return items
        # 接口拉不到用真实快照（带 h0 标记可点详情），首页不空白
        return [dict(i) for i in SNAPSHOT_HOME]

    # ---------- TVBox 协议 ----------
    def homeContent(self, filter=None):
        self._begin()
        try:
            cats = self._categories()
            items = self._home_list()
        except Exception as e:
            self._last_err = type(e).__name__
            cats = [dict(c) for c in SNAPSHOT_CATEGORIES]
            items = [dict(i) for i in SNAPSHOT_HOME]
        return {'class': cats, 'filters': {}, 'list': items}

    def homeVideoContent(self):
        self._begin()
        try:
            return {'list': self._home_list()}
        except Exception:
            return {'list': [dict(i) for i in SNAPSHOT_HOME]}

    @staticmethod
    def _pg(pg):
        try:
            return max(1, int(pg))
        except Exception:
            return 1

    def categoryContent(self, tid='', pg=1, filter=None, extend=None):
        self._begin()
        pg = self._pg(pg)
        host, raw_tid = self._split_tag(tid)
        m = re.search(r'\d+', raw_tid or '')
        if not m:
            self._last_err = '分类 id 无效'
            return {'list': [self._fail_item()], 'page': pg,
                    'pagecount': pg, 'limit': 20, 'total': 0}
        # 带标记钉原接口；无标记只查当前接口，都不拿别站同号分类串
        data = self._api({'ac': 'detail', 't': m.group(0), 'pg': pg},
                         hosts=[host or self.host])
        if not data:
            return {'list': [self._fail_item()], 'page': pg,
                    'pagecount': pg, 'limit': 20, 'total': 0}
        return self._list_result(data, pg, self.host)

    def searchContent(self, key='', quick=False, pg='1'):
        self._begin()
        pg = self._pg(pg)
        key = self._clean(key)
        if not key:
            return {'list': [], 'page': pg, 'pagecount': pg,
                    'limit': 20, 'total': 0}
        data = self._api({'ac': 'detail', 'wd': key, 'pg': pg})
        if not data:
            return {'list': [self._fail_item()], 'page': pg,
                    'pagecount': pg, 'limit': 20, 'total': 0}
        return self._list_result(data, pg, self.host)

    # ---------- 详情与播放线路 ----------
    @staticmethod
    def _parse_play(v):
        """-> [{'flag','eps':[(集名,地址)],'direct':bool}]，
        直链线路排前（稳定序），解析页线路保留兜底不丢。"""
        froms = str(v.get('vod_play_from') or '').split('$$$')
        urls = str(v.get('vod_play_url') or '').split('$$$')
        lines = []
        for i, chunk in enumerate(urls):
            eps = []
            for ep in chunk.split('#'):
                ep = ep.strip()
                if not ep:
                    continue
                if '$' in ep:
                    name, addr = ep.split('$', 1)
                else:
                    name, addr = '播放', ep
                name = Spider._clean(name).replace('$', '').replace('#', '')
                addr = addr.strip()
                if addr:
                    eps.append(((name or '播放')[:30], addr))
            if not eps:
                continue
            flag = Spider._clean(froms[i]) if i < len(froms) else ''
            direct = any(re.search(r'\.(m3u8|mp4|flv|mkv|ts)(\?|#|$)',
                                   a, re.I) for _, a in eps)
            lines.append({'flag': flag or '线路%d' % (i + 1),
                          'eps': eps, 'direct': direct})
        lines.sort(key=lambda ln: 0 if ln['direct'] else 1)
        return lines

    def _detail_vod(self, host, vid, force=False):
        """现查详情原始 dict；失败返回 None。钉 host 不串站。"""
        data = self._api({'ac': 'detail', 'ids': vid},
                         hosts=[host], force=force)
        lst = data.get('list') or []
        if not lst and force:
            # 现查失败时退回未过期缓存，别让播放直接断
            data = self._api({'ac': 'detail', 'ids': vid}, hosts=[host])
            lst = data.get('list') or []
        return lst[0] if lst else None

    def detailContent(self, ids=''):
        self._begin()
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        host, rest = self._split_tag(raw)
        host = host or self.host
        m = re.search(r'\d+', str(rest or ''))
        vid = m.group(0) if m else ''
        v = self._detail_vod(host, vid) if vid else None
        tag = self._host_tag(host)
        if not v:
            meta = self._meta.get(tag + vid) or {}
            reason = self._clean(self._last_err)[:60] or '接口无响应'
            return {'list': [{
                'vod_id': tag + vid,
                'vod_name': meta.get('vod_name') or ('加载失败: ' + reason),
                'vod_pic': meta.get('vod_pic', ''),
                'vod_remarks': meta.get('vod_remarks', ''),
                'vod_year': meta.get('vod_year', ''),
                'vod_area': meta.get('vod_area', ''),
                'vod_actor': '', 'vod_director': '', 'vod_class': '',
                'vod_content': '详情加载失败（%s），点播放将重试现查。'
                               % reason,
                'type_name': meta.get('type_name', ''),
                'vod_play_from': '重试',
                # 集 id 只存站内定位，播放时现查
                'vod_play_url': '播放$%s%s:0:0' % (tag, vid)}]}
        if self._sensitive(v.get('vod_name'), v.get('type_name'),
                           v.get('vod_class')):
            return {'list': [{
                'vod_id': tag + str(v.get('vod_id') or vid),
                'vod_name': '内容已过滤', 'vod_pic': '',
                'vod_remarks': '', 'vod_year': '', 'vod_area': '',
                'vod_actor': '', 'vod_director': '', 'vod_class': '',
                'vod_content': '', 'type_name': '',
                'vod_play_from': '', 'vod_play_url': ''}]}
        real_id = str(v.get('vod_id') or vid)
        lines = self._parse_play(v)
        if not lines:
            lines = [{'flag': '播放', 'eps': [('播放', '')],
                      'direct': False}]
        flags, play_urls = [], []
        for li, line in enumerate(lines):
            flags.append(line['flag'])
            # 集 id = host标记+vod_id+线路序号+集序号，不塞直链
            play_urls.append('#'.join(
                '%s$%s%s:%d:%d' % (name, tag, real_id, li, ei)
                for ei, (name, _addr) in enumerate(line['eps'])))
        vod = {
            'vod_id': tag + real_id,
            'vod_name': self._clean(v.get('vod_name')),
            'vod_pic': self._pic(v.get('vod_pic')),
            'vod_remarks': self._clean(v.get('vod_remarks')),
            'vod_year': self._clean(v.get('vod_year')),
            'vod_area': self._clean(v.get('vod_area')),
            'vod_actor': self._clean(v.get('vod_actor')),
            'vod_director': self._clean(v.get('vod_director')),
            'vod_class': self._clean(v.get('vod_class')),
            'vod_content': self._clean(
                v.get('vod_content') or v.get('vod_blurb')),
            'type_name': self._clean(v.get('type_name')),
            'vod_play_from': '$$$'.join(flags),
            'vod_play_url': '$$$'.join(play_urls),
        }
        return {'list': [vod]}

    # ---------- 播放：现查详情 + 真直链门禁 ----------
    def _probe_media(self, url, referer):
        """实测媒体头：m3u8 验 #EXTM3U，mp4 验 ftyp 等魔数，
        HTML/错误页冒充直链判假。探活失败降 parse=1 不空白。"""
        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': UA, 'Referer': referer,
                'Range': 'bytes=0-8191', 'Accept-Encoding': 'identity',
                'Accept': '*/*'})
            timeout = max(0.5, min(REQ_TIMEOUT, self._remain()))
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if r.status not in (200, 206):
                    return False
                ctype = (r.headers.get('Content-Type') or '').lower()
                head = r.read(8192)
            if 'text/html' in ctype or head[:64].lstrip().lower() \
                    .startswith((b'<!doctype', b'<html')):
                return False
            low = url.lower().split('?')[0]
            if low.endswith('.m3u8'):
                return b'#EXTM3U' in head[:1024] or 'mpegurl' in ctype
            if low.endswith('.mp4'):
                return head[4:8] == b'ftyp' or ctype.startswith('video/')
            if low.endswith('.flv'):
                return head[:3] == b'FLV' or ctype.startswith('video/')
            if low.endswith('.mkv'):
                return head[:4] == b'\x1aE\xdf\xa3' \
                    or ctype.startswith('video/')
            if low.endswith('.ts'):
                return head[:1] == b'\x47' or ctype.startswith('video/')
            return ctype.startswith('video/') or 'mpegurl' in ctype
        except Exception:
            return False

    @staticmethod
    def _format_of(url):
        low = str(url or '').lower().split('?')[0]
        if low.endswith('.m3u8'):
            return 'application/x-mpegURL'
        if low.endswith('.mp4'):
            return 'video/mp4'
        if low.endswith('.flv'):
            return 'video/x-flv'
        if low.endswith('.mkv'):
            return 'video/x-matroska'
        if low.endswith('.ts'):
            return 'video/mp2t'
        return ''

    def playerContent(self, flag='', id='', vipFlags=None):
        self._begin()
        raw = str(id or '').strip()
        host, url, candidates = self.host, '', []
        m = re.match(r'(h\d+|hc[A-Za-z0-9_-]+):(\d+):(\d+):(\d+)$', raw)
        m2 = re.match(r'(h\d+|hc[A-Za-z0-9_-]+):(\d+)$', raw)
        if m or m2 or raw.isdigit():
            if m:
                host, _ = self._split_tag(m.group(1) + ':x')
                vid, li, ei = m.group(2), int(m.group(3)), int(m.group(4))
            elif m2:
                host, _ = self._split_tag(m2.group(1) + ':x')
                vid, li, ei = m2.group(2), 0, 0
            else:
                vid, li, ei = raw, 0, 0
            host = host or self.host
            # 现查详情（绕缓存）取当前地址，不用详情页塞的旧直链
            v = self._detail_vod(host, vid, force=True)
            if v:
                lines = self._parse_play(v)
                line = None
                if 0 <= li < len(lines):
                    line = lines[li]
                elif flag:
                    for ln in lines:
                        if ln['flag'] == flag:
                            line = ln
                            break
                if line is None and lines:
                    line = lines[0]
                if line:
                    eps = line['eps']
                    url = eps[ei][1] if 0 <= ei < len(eps) else eps[0][1]
                    # 同集其他线路作候选：所选直链探活不过时自动
                    # 换同集其他直链/解析页线路，不让用户手动切线
                    candidates = [url]
                    for ln in lines:
                        if ln is line or ei >= len(ln['eps']):
                            continue
                        addr = ln['eps'][ei][1]
                        if addr and addr not in candidates:
                            candidates.append(addr)
        elif raw.startswith('http'):
            url = raw  # 旧版收藏里塞的直链/解析页，兼容直给
            candidates = [url]
        header = {'User-Agent': UA, 'Referer': host + '/'}
        for cand in candidates:
            if cand and self.isVideoFormat(cand) \
                    and self._probe_media(cand, host + '/'):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': cand,
                        'header': header, 'format': self._format_of(cand)}
            if self._remain() <= 0.3:
                break
        # 直链全探活不过：优先给同集解析页线路嗅探，其次原地址
        fallback = next((c for c in candidates
                         if c and not self.isVideoFormat(c)), url)
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': fallback,
                'header': header, 'format': self._format_of(fallback)}

    def isVideoFormat(self, url=''):
        return bool(re.search(r'\.(m3u8|mp4|flv|mkv|ts)(\?|#|$)',
                              str(url or ''), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param=None):
        # 四项契约：[状态码, MIME, body(bytes), header dict]，错误也四项
        return [404, 'text/plain; charset=utf-8', b'not found', {}]
