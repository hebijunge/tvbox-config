# coding=utf-8
import re
import json
import random
import string
import requests
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from base.spider import Spider

class Spider(Spider):
    R_IFRAME = re.compile(r'src=["\'](https?://(?:[^"\'/]*(?:d000d|doood|myvidplay)\.[a-z]+)/e/[a-zA-Z0-9]+)', re.I)
    R_MD5 = re.compile(r"/pass_md5/[^'\"]+")
    R_EXT = re.compile(r"\.(mp4|flv|m3u8)(\?|$)", re.I)

    def init(self, extend=""):
        self.host = 'https://vintagepornfun.com'
        self.session = requests.Session()
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': self.host, 'Origin': self.host, 'Connection': 'keep-alive'
        }
        self.session.headers.update(self.headers)
        
        self.sort_conf = {"key": "order", "name": "排序", "value": [
            {"n": "默认", "v": ""},
            {"n": "最新", "v": "date"},
            {"n": "随机", "v": "rand"},
            {"n": "标题", "v": "title"},
            {"n": "热度", "v": "comment_count"}
        ]}

        self.tag_conf = {"key": "tag", "name": "标签", "value": [
            {"n": "全部", "v": ""},
            {"n": "70年代", "v": "70s-porn"},
            {"n": "80年代", "v": "80s-porn"},
            {"n": "90年代", "v": "90s-porn"},
            {"n": "肛交", "v": "anal-sex"},
            {"n": "亚洲", "v": "asian"},
            {"n": "大胸", "v": "big-boobs"},
            {"n": "金发", "v": "blonde"},
            {"n": "经典", "v": "classic"},
            {"n": "喜剧", "v": "comedy"},
            {"n": "绿帽", "v": "cuckold"},
            {"n": "黑人", "v": "ebony"},
            {"n": "欧洲", "v": "european"},
            {"n": "法国", "v": "french"},
            {"n": "德国", "v": "german"},
            {"n": "群交", "v": "group-sex"},
            {"n": "多毛", "v": "hairy-porn"},
            {"n": "跨种族", "v": "interracial"},
            {"n": "意大利", "v": "italian"},
            {"n": "女同", "v": "lesbian"},
            {"n": "熟女", "v": "milf"},
            {"n": "乱交", "v": "orgy"},
            {"n": "户外", "v": "public-sex"},
            {"n": "复古", "v": "retro"},
            {"n": "少女", "v": "teen-sex"},
            {"n": "3P", "v": "threesome"},
            {"n": "老片", "v": "vintage-porn"},
            {"n": "偷窥", "v": "voyeur"}
        ]}

    def getName(self): return "复古片"
    def isVideoFormat(self, url): return bool(url) and ('.m3u8' in url or self.R_EXT.search(url))

    def _fetch(self, url, headers=None):
        try:
            r = self.session.get(url, headers=headers or self.headers, timeout=15)
            r.raise_for_status()
            return BeautifulSoup(r.text, "html.parser")
        except: return None

    def _resolve_myvidplay(self, url):
        try:
            embed = url.replace("/d/", "/e/")
            for d in ['d000d.com', 'doood.com']: 
                if d in embed: embed = embed.replace(d, 'myvidplay.com')
            
            host = f"{urlparse(embed).scheme}://{urlparse(embed).netloc}"
            h_req = {"User-Agent": self.headers['User-Agent'], "Referer": self.host}
            
            if not (r := self.session.get(embed, headers=h_req, timeout=15)) or not (m := self.R_MD5.search(r.text)):
                return {'parse': 1, 'url': url, 'header': h_req}
            
            h_req["Referer"] = embed
            prefix = self.session.get(host + m.group(0), headers=h_req, timeout=15).text.strip()
            
            if not prefix.startswith("http"): return {'parse': 1, 'url': url, 'header': h_req}
            
            token = m.group(0).split("/")[-1]
            rnd = ''.join(random.choices(string.ascii_letters + string.digits, k=10))
            return {
                'parse': 0, 'url': f"{prefix}{rnd}?token={token}",
                'header': {'User-Agent': self.headers['User-Agent'], 'Referer': f"{host}/", 'Connection': 'keep-alive'}
            }
        except: return {'parse': 1, 'url': url, 'header': self.headers}

    def homeContent(self, filter):
        classes = [
            {"type_name": "最新更新", "type_id": "latest"},
            {"type_name": "70年代", "type_id": "70s-porn"},
            {"type_name": "80年代", "type_id": "80s-porn"},
            {"type_name": "亚洲经典", "type_id": "asian-vintage-porn"},
            {"type_name": "欧洲经典", "type_id": "euro-porn-movies"},
            {"type_name": "日本经典", "type_id": "japanese-vintage-porn"},
            {"type_name": "法国经典", "type_id": "french-vintage-porn"},
            {"type_name": "德国经典", "type_id": "german-vintage-porn"},
            {"type_name": "意大利经典", "type_id": "italian-vintage-porn"},
            {"type_name": "经典影片", "type_id": "classic-porn-movies"}
        ]
        
        filters = {item['type_id']: [self.sort_conf, self.tag_conf] for item in classes}
        return {"class": classes, "filters": filters}

    def homeVideoContent(self): 
        return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        if tid == "latest":
            url = self.host if pg == "1" else f"{self.host}/page/{pg}/"
        else:
            base = f"{self.host}/category/{tid}"
            url = f"{base}/" if pg == "1" else f"{base}/page/{pg}/"
        
        query_parts = []
        if 'order' in extend and extend['order']:
            query_parts.append(f"orderby={extend['order']}")
        if 'tag' in extend and extend['tag']:
            query_parts.append(f"tag={extend['tag']}")
            
        if query_parts:
            sep = '&' if '?' in url else '?'
            url += sep + '&'.join(query_parts)

        return self._get_list(url, int(pg))

    def _get_list(self, url, page=1):
        videos = []
        if soup := self._fetch(url):
            for item in soup.select('article'):
                if not (a := item.select_one('a[href]')): continue
                
                img = item.select_one('img')
                pic = img.get('data-src') or img.get('src') or ""
                if pic and not pic.startswith('http'): pic = urljoin(self.host, pic)
                
                head = item.select_one('.entry-header')
                rem = item.select_one('.rating-bar')
                
                videos.append({
                    "vod_id": a['href'],
                    "vod_name": head.get_text(strip=True) if head else a.get('title', ''),
                    "vod_pic": pic,
                    "vod_remarks": rem.get_text(strip=True) if rem else ""
                })
        
        return {
            "list": videos, 
            "page": page, 
            "pagecount": page + 1 if videos else page, 
            "limit": 20, 
            "total": 999
        }

    def detailContent(self, ids):
        if not (soup := self._fetch(ids[0])): return {'list': []}
        
        meta_img = soup.find('meta', property='og:image')
        meta_desc = soup.find('meta', property='og:description')
        
        play_url = ""
        if m := self.R_IFRAME.search(str(soup)): play_url = m.group(1)
        elif iframe := soup.select_one('iframe[src*="/e/"]'): play_url = iframe['src']

        return {"list": [{
            "vod_id": ids[0],
            "vod_name": soup.select_one('h1').get_text(strip=True) if soup.select_one('h1') else "",
            "vod_pic": meta_img['content'] if meta_img else "",
            "vod_content": meta_desc['content'] if meta_desc else "",
            "vod_play_from": "文艺复兴",
            "vod_play_url": f"HD${play_url}" if play_url else "无资源$#"
        }]}

    def searchContent(self, key, quick, pg="1"):
        return self._get_list(f"{self.host}/page/{pg}/?s={requests.utils.quote(key)}", int(pg))

    def playerContent(self, flag, id, vipFlags):
        if flag == 'myvidplay' or any(x in id for x in ['myvidplay', 'd000d', 'doood']):
            return self._resolve_myvidplay(id)
        return {'parse': 1, 'url': id, 'header': self.headers}

    def localProxy(self, params): pass


# ---- TVBox 本地线路过滤（自动生成，勿改） ----
_TVBOX_DROP_LINES = []

_TVBOX_ZY_ENABLED = True
_TVBOX_ZY_CDN = ["ffzy", "feifei", "yzzy", "cdnlz", "lzzy", "lzcdn", "lz-cdn", "bfzy", "rrcdnbf", "fengbao", "ffvip", "7bbffvip", "modujx", "modudm", "mujizybf", "jisuzy", "jisuzyv", "zuidazy", "wsyzym3u8", "xluuss", "bfvvs", "dytt", "phimgood", "ryiplay", "ryplay", "ruyijx", "gsuus", "guangsuzy", "maowushi", "ukuzi", "niuniuzy", "rstu6", "mzm3u8", "ppqrrs", "qqqrst", "hhuus", "bdzybf", "bfikuncdn", "wlcdn88", "dious", "ly166", "xgplay13", "taopianplay", "kuktxu", "2767.org", "892539"]
_TVBOX_ZY_API = "/api\\.php/(provide|providedown)|/inc/api_mac|provide/vod|providedown/vod"
_TVBOX_ZY_CODES = ["BD", "BF", "FF", "HH", "HN", "IK", "IQY", "JS", "JY", "KC", "LZ", "MT", "MY", "MZ", "NN", "PL", "RY", "SD", "SN", "TK", "UK", "WJ", "WL", "XL", "YZ"]
_TVBOX_ZY_KW = ["量子", "非凡", "暴风", "魔都", "极速", "最大", "蜗牛", "影库", "红牛", "新浪", "光速", "如意", "卧龙", "无界", "人尽", "牛牛", "猫屋", "电影天堂", "天堂", "4K资源", "索尼", "无尽", "魔爪", "猫眼", "快车", "百度", "ikun", "速播", "站外", "西瓜", "淘宝片", "天空", "卧龙", "拍律", "xiguam3u8", "ikm3u8", "tpm3u8", "rym3u8", "taopian"]
_TVBOX_ZY_NEG = ["官方", "自营", "自有", "正版"]

def _tvbox_is_zy_url(url, flag=''):
    import re, urllib.parse
    u = str(url or '')
    f = str(flag or '').strip()
    if re.search(_TVBOX_ZY_API, u, re.I):
        return True
    # 播放地址可能是多集拼接串：'第01集$https://a.com/x.m3u8#第02集$https://b.com/y.m3u8'
    # 必须逐段提取 URL 再取 host，不能对整个串 urlparse（取不到 host）。
    hosts = set()
    for seg in re.split(r'[#$]', u):
        seg = seg.strip()
        if seg.startswith('http://') or seg.startswith('https://'):
            try:
                parsed = urllib.parse.urlparse(seg)
                h = (parsed.hostname or '').lower()
            except Exception:
                h = ''; parsed = None
            # 本地代理型脚本（如 APP影院1）：真实地址藏在 url= 参数里，
            # 需解码后再提取 host，否则只会拿到 127.0.0.1 而漏判。
            if parsed and h in ('127.0.0.1', 'localhost', '::1'):
                qs = urllib.parse.parse_qs(parsed.query)
                real = (qs.get('url') or [''])[0]
                if real.startswith('//'): real = 'https:' + real
                if real.startswith('http://') or real.startswith('https://'):
                    try:
                        rh = (urllib.parse.urlparse(real).hostname or '').lower()
                    except Exception:
                        rh = ''
                    if rh: hosts.add(rh)
            if h:
                hosts.add(h)
            # 中转缓存型：真实 URL 拼在路径里（/cache/https://cdn/...），
            # 取内层 host（如 47电影天堂 dl.gybkw.com/cache/https://c1.7bbffvip.com）。
            im = re.search(r'/(https?://[^/?#]+)', seg)
            if im:
                ih = re.match(r'https?://([^/?]+)', im.group(1))
                if ih:
                    hosts.add(ih.group(1).split(':')[0].lower())
    for h in hosts:
        for p in _TVBOX_ZY_CDN:
            if re.search(r'(^|[.\-_])' + re.escape(p), h, re.I):
                return True
        if re.search(r'(^|[.\-_])lzv\d+', h, re.I):
            return True
    if hosts:
        return False  # 有真实 host 但没命中 CDN → 自有线路，不靠名字
    # 无 host（占位符型脚本，detail 给相对路径/id）：回退到线路名判定。
    # 官方/自营字样优先豁免，避免误伤。
    if any(neg in f for neg in _TVBOX_ZY_NEG):
        return False
    if f.upper() in _TVBOX_ZY_CODES:
        return True
    if any(kw in f for kw in _TVBOX_ZY_KW):
        return True
    if re.search(r'(?i)\b(LZ|FF|BF|HF|HN|YZ|DY|MY|JS|IK|WL|TK|IQY|XL|WJ|BD|DB|SB|SN|MZ|PL)(?:线路|线)', f):
        return True
    return False

_TVBOX_PARSE_ENABLED = True
_TVBOX_PARSE_NAMES = ["腾讯", "腾讯视频", "qq", "爱奇艺", "爱奇艺视频", "iqiyi", "qiyi", "优酷", "优酷视频", "youku", "芒果TV", "芒果", "mgtv", "哔哩哔哩", "B站", "bilibili", "搜狐视频", "乐视视频", "PPTV", "咪咕视频", "央视频", "华数"]
_TVBOX_PARSE_HOSTS = ["v.qq.com", "film.qq.com", "iqiyi.com", "qiyipic.com", "youku.com", "mgtv.com", "bilibili.com", "b23.tv", "sohu.com", "le.com", "pptv.com", "miguvideo.com", "cntv.cn", "wasu.com"]

def _tvbox_is_parse_url(url, flag=''):
    import re
    u = str(url or '')
    f = str(flag or '')
    m = re.match(r'https?://([^/?]+)', u)
    if m:
        h = m.group(1).split(':')[0].lower()
        for p in _TVBOX_PARSE_HOSTS:
            if h == p or h.endswith('.' + p):
                return True
    for n in _TVBOX_PARSE_NAMES:
        if n.lower() in f.lower():
            return True
    return False

def _tvbox_filter_lines(result, drop):
    if not isinstance(result, dict):
        return result
    items = result.get('list')
    if isinstance(items, list):
        for item in items:
            _tvbox_filter_item(item, drop)
    else:
        _tvbox_filter_item(result, drop)
    return result

def _tvbox_filter_item(item, drop):
    froms = item.get('vod_play_from') or ''
    urls = item.get('vod_play_url') or ''
    if not isinstance(froms, str) or not isinstance(urls, str):
        return
    if '$$$' not in froms:
        return
    parts_from = [f.strip() for f in froms.split('$$$')]
    parts_url = urls.split('$$$')
    if len(parts_from) != len(parts_url):
        return
    if _TVBOX_ZY_ENABLED or _TVBOX_PARSE_ENABLED:
        keep = [(f, u) for f, u in zip(parts_from, parts_url)
                if f not in drop
                and not (_TVBOX_ZY_ENABLED and _tvbox_is_zy_url(u, f))
                and not (_TVBOX_PARSE_ENABLED and _tvbox_is_parse_url(u, f))]
    else:
        keep = [(f, u) for f, u in zip(parts_from, parts_url) if f not in drop]
    if not keep:
        # 全部线路均不可播：严格过滤不保留资源站/需解析线路，置空播放列表。
        item['vod_play_from'] = ''
        item['vod_play_url'] = ''
        return
    if len(keep) == len(parts_from):
        return
    item['vod_play_from'] = '$$$'.join(f for f, _ in keep)
    item['vod_play_url'] = '$$$'.join(u for _, u in keep)

def _tvbox_apply(cls):
    fn = getattr(cls, 'detailContent', None)
    if fn is None:
        return
    def wrapper(self, *a, _fn=fn, **k):
        return _tvbox_filter_lines(_fn(self, *a, **k), _TVBOX_DROP_LINES)
    setattr(cls, 'detailContent', wrapper)

_tvbox_apply(Spider)
