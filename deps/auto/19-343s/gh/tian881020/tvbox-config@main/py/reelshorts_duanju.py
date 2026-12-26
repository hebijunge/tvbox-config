# -*- coding: utf-8 -*-
# [短剧]Reel短剧库 - reelshorts.app (Huangguo) 竖屏短剧, 约4491部
# 栏目: 全部/言情/奇幻/总裁豪门/悬疑/科幻系统/动作/吸血鬼/AI漫剧/AI魔改/狼人/复仇千金
# 接口: /api/catalog?lang=zh&view=drama&playable=1 (+genre=/collection=/q=) JSON
# 详情: /title/{id}?lang=zh SSR页内嵌全部分集mp4 (RSC episode对象 number/title/url)
# 播放: mp4直链 parse=0; huangguo.chat 改 media.huangguodrama.ai 镜像(实测更快)
# 规范: 首页快照秒开+后台刷新 / 移动UA / 5s单请求 12s总时限 / 失败显示原因且不缓存
import html as _html
import json
import re
import sys
import threading
import time
from urllib.parse import quote

sys.path.append("../../")
try:
    from base.spider import Spider as _Base
except Exception:
    class _Base(object):
        pass

try:
    import requests
except Exception:
    requests = None

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
HOST = "https://reelshorts.app"
# (type_id, 名称, api附加参数)
CATS = [
    ("all", "全部短剧", ""),
    ("genre:romance", "言情", "&genre=romance"),
    ("genre:fantasy", "奇幻", "&genre=fantasy"),
    ("genre:billionaire", "总裁豪门", "&genre=billionaire"),
    ("genre:thriller", "悬疑惊悚", "&genre=thriller"),
    ("genre:scifi", "科幻系统", "&genre=scifi"),
    ("genre:action", "动作逆袭", "&genre=action"),
    ("genre:vampire", "吸血鬼", "&genre=vampire"),
    ("col:ai-manju", "AI漫剧", "&collection=ai-manju"),
    ("col:ai-mogai", "AI魔改", "&collection=ai-mogai"),
    ("col:werewolf-alpha-short-dramas", "狼人Alpha", "&collection=werewolf-alpha-short-dramas"),
    ("col:revenge-heiress-comeback", "复仇千金", "&collection=revenge-heiress-comeback"),
]
CAT_PARAM = {c[0]: c[2] for c in CATS}
SNAPSHOT = [{"vod_id": "23332", "vod_name": "I Got Three Girlfriends From the System｜好感度越高，武器越猛", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/7bbde6c7c173331c2da43d941231f3d30ee0e8b6abfe4977a5e9d7e2ca50457b.webp", "vod_remarks": "10集"}, {"vod_id": "5234", "vod_name": "The Merman King's Sacrificial Bride｜人鱼王的祭品新娘", "vod_pic": "https://huangguodrama.ai/covers/l/113015-zh-f76d9bc6fb25.webp", "vod_remarks": "60集"}, {"vod_id": "5550", "vod_name": "霍家少奶奶的双面人生｜The Double Life of the Huo Family's Young Madam", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/206ae6b07b2e6795b3d62f5f15f30eb28c15382d657784c1338056cab429469b.webp", "vod_remarks": "79集"}, {"vod_id": "5236", "vod_name": "His Body Craves Me, His Heart Follows｜他的身体先爱上我", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/1e95fd3034d09ba49ef746590fe4f2801525b7603e4da9f56ccaab8f7160eb89.webp", "vod_remarks": "38集"}, {"vod_id": "10672", "vod_name": "我爸爸是王储", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/da6fffbd14749dc676ac996ff07e04c01c5de56161ed5f7abf2f0bdeb597a3c6.webp", "vod_remarks": "14集"}, {"vod_id": "5235", "vod_name": "I Wed the Wolf Lord in My Sister's Place｜我代替妹妹嫁给狼王", "vod_pic": "https://huangguodrama.ai/covers/l/113014-zh-7c26d7cbd9a5.webp", "vod_remarks": "52集"}, {"vod_id": "5238", "vod_name": "That Beggar Girl Reigns｜乞丐女孩称霸记", "vod_pic": "https://huangguodrama.ai/covers/l/113011-zh-062d916d656d.webp", "vod_remarks": "73集"}, {"vod_id": "5239", "vod_name": "Forensic Bride: Married to My Ex's Uncle｜法医新娘：嫁给前男友的叔叔", "vod_pic": "https://huangguodrama.ai/covers/l/113010-zh-94d6f17cf416.webp", "vod_remarks": "92集"}, {"vod_id": "5240", "vod_name": "The Governor's Plus-Size Daughter｜总督家的胖千金", "vod_pic": "https://huangguodrama.ai/covers/l/113009-zh-d973707a8680.webp", "vod_remarks": "80集"}, {"vod_id": "5247", "vod_name": "My Accidental Billionaire Husband｜闪婚亿万富豪老公", "vod_pic": "https://huangguodrama.ai/covers/l/113002-zh-f48a6018141a.webp", "vod_remarks": "79集"}, {"vod_id": "5593", "vod_name": "Touch My Sister, Face the Mafia King｜动我妹妹面对黑帮王", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/b68c624215ca541497e726b5e744cbdf039cccf7a5be62fcfb18f86e5feebd9d.webp", "vod_remarks": "13集"}, {"vod_id": "5642", "vod_name": "The Alpha and His Nanny Luna｜阿尔法与他的保姆月伴", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/1ab3dfd4a5d2f23d7ebe271bd57bb829cf82a7fb43bb8e65484551269b7d5405.webp", "vod_remarks": "10集"}, {"vod_id": "5571", "vod_name": "The Slave Who Became Dragon King｜奴隶逆袭成龙王", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/58ec5661b3abe42626c4d05f502ff31c2a7645fbedc5ce68b2774a2e6523eedc.webp", "vod_remarks": "7集"}, {"vod_id": "23117", "vod_name": "The Outlaw's Hostage: Cuffed to My Ex's Stepfather｜亡命徒的人质：铐在前男友继父身边", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/8e18f7421d2dc43f94c93be90ead92fa8bf4e5536ff69ef7f48e5cfd524e94ff.webp", "vod_remarks": "10集"}, {"vod_id": "13660", "vod_name": "The Maid for the CEO｜总裁的女佣", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/8a7f6c52d13603bfaa08af459d45bb8f2a449e52b8e01b1b364731ca12e1af0f.webp", "vod_remarks": "8集"}, {"vod_id": "10676", "vod_name": "致命吸引", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/89f9279532226b27d97fc3f5f6c3c89ad183d7e1b3714c70412b870e2376d502.webp", "vod_remarks": "12集"}, {"vod_id": "5306", "vod_name": "废柴杂役", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/e8517732d4c8942db4929e3612a797ed0d0ab2a502ea8f9063dffa5999842777.webp", "vod_remarks": "10集"}, {"vod_id": "5333", "vod_name": "琼明神女录", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/967c8bfc444de8268e0966b21a22f99820a991cfe6348e47290a523234a8817d.webp", "vod_remarks": "10集"}, {"vod_id": "6443", "vod_name": "The Triplets' Final Regret｜三胞胎最后的悔恨", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/662950c36b0b8ada2752a6fc068d5bb2046f58b8a6bc0e4a4f273ed550919f63.webp", "vod_remarks": "10集"}, {"vod_id": "6538", "vod_name": "八零甜妻灿若明野｜Sweet Wife of the Eighties", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/9020b99662c7d0474c26040fe1fdbb9f620679c0cc16407b579e56a836052e66.webp", "vod_remarks": "79集"}, {"vod_id": "6452", "vod_name": "CEO, Your Wife Is a Secret Boss｜总裁，你的妻子是隐藏大佬", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/67234cdafe18e112eb0d03c0f6df6cb84613755429bfb106d05d4ece0f0d6bf4.webp", "vod_remarks": "79集"}, {"vod_id": "5243", "vod_name": "Triplets: Matchmaking for Mommy｜三胞胎为妈妈牵红线", "vod_pic": "https://huangguodrama.ai/covers/l/113006-zh-6737e04e3a17.webp", "vod_remarks": "75集"}, {"vod_id": "6454", "vod_name": "Mafia's Tender Torture｜黑手党的温柔折磨", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/b870256518b3cd1779eea2f6df5b7f2d33ad31a039eb3d27bc7dfd1960f5c230.webp", "vod_remarks": "70集"}, {"vod_id": "6509", "vod_name": "闪婚成宠：首富大佬爱上我｜Flash Marriage Darling: The Tycoon Falls for Me", "vod_pic": "https://media.huangguodrama.ai/motion/localized-covers/526f39571f236103ad5ccfcc473e5f62fd617f2d63a60baabba1170f09ac8ef1.webp", "vod_remarks": "63集"}]


def _mirror(url):
    return str(url or "").replace("https://huangguo.chat/", "https://media.huangguodrama.ai/")


def _clean(s):
    s = _html.unescape(str(s or ""))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


class Spider(_Base):
    def __init__(self):
        self._cache = {}
        self._home = None
        self._refreshing = False

    def getName(self):
        return "Reel短剧库"

    def init(self, extend=""):
        self._bg_refresh()

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return

    # ---------- 网络: 5s单请求 / 12s总时限 / 成功才缓存 ----------
    def _fetch(self, url, deadline, as_json):
        now = time.time()
        hit = self._cache.get(url)
        if hit and now - hit[0] < 300:
            return hit[1]
        remain = deadline - now
        if remain <= 0.3:
            raise RuntimeError("请求超时(总时限12s)")
        timeout = max(1.0, min(5.0, remain))
        headers = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9",
                   "Referer": HOST + "/"}
        last = None
        # 单请求5s, 失败在总时限内重试1次
        for _ in range(2):
            try:
                if requests is not None:
                    r = requests.get(url, headers=headers, timeout=timeout)
                    if r.status_code != 200:
                        raise RuntimeError("HTTP %s" % r.status_code)
                    data = r.json() if as_json else r.text
                else:
                    import gzip
                    from urllib import request as _rq
                    h = dict(headers); h["Accept-Encoding"] = "gzip"
                    req = _rq.Request(url, headers=h)
                    with _rq.urlopen(req, timeout=timeout) as resp:
                        raw = resp.read()
                        if resp.headers.get("Content-Encoding") == "gzip":
                            raw = gzip.decompress(raw)
                    text = raw.decode("utf-8", "ignore")
                    data = json.loads(text) if as_json else text
                self._cache[url] = (time.time(), data)
                return data
            except Exception as e:
                last = e
                if time.time() >= deadline - 0.5:
                    break
        raise RuntimeError(str(last)[:120] or "网络失败")

    def _catalog_url(self, page, extra="", q=""):
        return ("%s/api/catalog?lang=zh&view=drama&playable=1&sort=editorial"
                "&limit=24&page=%d&q=%s%s" % (HOST, int(page), quote(q), extra))

    def _items(self, data):
        out = []
        for it in (data or {}).get("items") or []:
            if not it.get("id") or not it.get("title"):
                continue
            n = it.get("episodeCount") or 1
            out.append({"vod_id": str(it["id"]), "vod_name": _clean(it["title"]),
                        "vod_pic": _mirror(it.get("cover")),
                        "vod_remarks": "%s集" % n,
                        "vod_content": _clean(it.get("description"))})
        return out

    def _fail_list(self, reason):
        return [{"vod_id": "__fail__", "vod_name": "加载失败: %s" % reason,
                 "vod_pic": "", "vod_remarks": "下拉刷新重试"}]

    # ---------- 首页: 快照秒开 + 后台刷新 ----------
    def _bg_refresh(self):
        if self._refreshing:
            return
        self._refreshing = True
        def run():
            try:
                data = self._fetch(self._catalog_url(1), time.time() + 12, True)
                items = self._items(data)
                if items:
                    self._home = items
            except Exception:
                pass
            finally:
                self._refreshing = False
        threading.Thread(target=run, daemon=True).start()

    def homeContent(self, filter):
        if self._home:
            lst = self._home
        else:
            lst = SNAPSHOT
            self._bg_refresh()
        return {"class": [{"type_id": c[0], "type_name": c[1]} for c in CATS],
                "list": lst}

    def homeVideoContent(self):
        return {"list": self._home or SNAPSHOT}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        extra = CAT_PARAM.get(str(tid), "")
        try:
            data = self._fetch(self._catalog_url(pg, extra), time.time() + 12, True)
            lst = self._items(data)
            if not lst:
                lst = self._fail_list("该栏目暂无可播剧集")
            return {"list": lst, "page": pg,
                    "pagecount": int(data.get("pages") or pg),
                    "limit": 24, "total": int(data.get("total") or len(lst))}
        except Exception as e:
            return {"list": self._fail_list(str(e)), "page": pg,
                    "pagecount": pg, "limit": 24, "total": 0}

    # ---------- 详情: SSR页解析全部分集 ----------
    def detailContent(self, ids):
        vid = str(ids[0]) if ids else ""
        if vid == "__fail__" or not vid:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: 无效条目, 返回重试",
                              "vod_pic": "", "vod_play_from": "Reel",
                              "vod_play_url": "重试$__fail__"}]}
        try:
            page = self._fetch("%s/title/%s?lang=zh" % (HOST, quote(vid)),
                               time.time() + 12, False)
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_play_from": "Reel",
                              "vod_play_url": "重试$__fail__"}]}
        text = page.replace('\\"', '"')
        eps = {}
        for chunk in re.split(r'\{"id":"\d+","number":"', text)[1:]:
            m = re.match(r'(\d+)".*?"title":"([^"]+)".*?"url":"(https://[^"]+\.mp4)"',
                         chunk, re.S)
            if m:
                num = int(m.group(1))
                if num not in eps:
                    eps[num] = (_clean(m.group(2)), _mirror(m.group(3)))
        if not eps:
            # 兜底: 页面内任意mp4按序分集
            urls = []
            for u in re.findall(r'https://[^"\'\\ ]+\.mp4', text):
                u = _mirror(u)
                if u not in urls:
                    urls.append(u)
            eps = {i + 1: ("第%d集" % (i + 1), u) for i, u in enumerate(urls)}
        title = ""
        m = re.search(r"<title>《([^》]+)》", page)
        if m:
            title = _clean(m.group(1))
        if not title:
            m = re.search(r'property="og:title" content="([^"]+)"', page)
            title = _clean(m.group(1)) if m else vid
        pic = ""
        m = re.search(r'property="og:image" content="([^"]+)"', page)
        if m:
            pic = _mirror(m.group(1))
        desc = ""
        m = re.search(r'property="og:description" content="([^"]+)"', page)
        if m:
            desc = _clean(m.group(1))
        if not eps:
            return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": pic,
                              "vod_content": desc, "vod_remarks": "暂无可播集数",
                              "vod_play_from": "Reel",
                              "vod_play_url": "暂无可播集数$__fail__"}]}
        play = "#".join("%s$%s" % (eps[n][0].replace("#", " ").replace("$", " "),
                                    eps[n][1]) for n in sorted(eps))
        return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": pic,
                          "vod_content": desc,
                          "vod_remarks": "%d集可播" % len(eps),
                          "vod_play_from": "Reel", "vod_play_url": play}]}

    # ---------- 播放: mp4直链 ----------
    def playerContent(self, flag, id, vipFlags):
        url = str(id or "")
        if url == "__fail__" or not url.startswith("http"):
            return {"parse": 0, "playUrl": "", "url": "",
                    "header": {"User-Agent": UA, "Referer": HOST + "/"}}
        return {"parse": 0, "playUrl": "", "url": _mirror(url),
                "header": {"User-Agent": UA, "Referer": HOST + "/"}}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        pg = int(pg or 1)
        try:
            data = self._fetch(self._catalog_url(pg, q=str(key or "")),
                               time.time() + 12, True)
            lst = self._items(data)
            if not lst:
                lst = self._fail_list("未搜到「%s」" % key)
            return {"list": lst, "page": pg,
                    "pagecount": int(data.get("pages") or pg),
                    "limit": 24, "total": int(data.get("total") or len(lst))}
        except Exception as e:
            return {"list": self._fail_list(str(e)), "page": pg,
                    "pagecount": pg, "limit": 24, "total": 0}
