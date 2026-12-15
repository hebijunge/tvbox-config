# -*- coding: utf-8 -*-
# 啪啪啦（papalah.com）源，OK影视/Py影视 type=3
# 播放地址在详情页混淆数组里：片段按序重组 -> decodeURIComponent -> 去掉随机后缀标记
# 手机优化 v3（2026-12-15 深查：CDN 上中文文件名仍是旧版缓存，修复版没到手机；
#   改英文文件名 papala.py 换新地址绕开缓存。另：首页恢复带列表（v2 首页 list 为空，
#   手机上看着就是没内容）、分类 id 改数字、vod_id 改纯数字、强制 gzip 防 brotli 解码问题、
#   备用域名 papalah.pw / pplah.com 入轮换）：
# 手机优化（2026-12-15 修复，Avery 手机不能用）：
#   单请求超时 15 秒降到 5 秒，首页/分类/搜索/详情/播放 12 秒总时限，不再引擎超时；
#   首页分类立即返回不抓站；失败显示「加载失败」和具体原因，不再空白/抛错；
#   只缓存成功结果，失败不缓存、下次重试（详情页成功缓存，点播放免二次请求）；
#   base.spider 三级导入兜底；移动 UA；www/裸域名双候选自动切换；
#   排行榜 /top 是期号列表，改取最新一期视频页；搜索卡片补封面/时长；
#   详情直接解出直链放进播放地址，播放不再二次请求详情页。
import gzip
import html as _html
import json
import re
import ssl
import time
import urllib.parse
import urllib.request

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        import sys
        sys.path.append("..")
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            def getProxyUrl(self):
                return ""

BAD = re.compile(
    r"萝莉|幼女|未成年|少女|学生|女子高生|スク水|loli|teen|stepmom|stepsister",
    re.I)


class Spider(BaseSpider):
    HOSTS = ["https://www.papalah.com", "https://papalah.com",
             "https://www.papalah.pw", "https://www.pplah.com",
             "http://www.papalah.com"]
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    # tid: 最新/热门/排行榜/人气收藏为特殊页，其余为 tag 名
    CLASSES = [("最新", "最新"), ("热门", "热门"), ("排行榜", "排行榜"),
               ("人气收藏", "人气收藏"), ("自拍", "自拍"), ("做愛", "做爱"),
               ("台灣", "台湾"), ("內射", "内射"), ("顏射", "颜射"),
               ("熟女", "熟女"), ("人妻", "人妻"), ("OL", "OL"),
               ("女朋友", "女朋友"), ("長腿", "长腿"), ("大奶", "大奶"),
               ("明星", "明星"), ("老師", "老师"), ("同事", "同事")]
    SPECIAL = {"最新": "/", "热门": "/hot", "人气收藏": "/favorite"}

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.hosts = list(self.HOSTS)
        self.host = self.hosts[0]
        self._sess = None
        if requests is not None:
            try:
                self._sess = requests.Session()
            except Exception:
                self._sess = None
        self._cache = {}      # path -> (时间戳, 正文)，只存成功结果
        self._deadline = 0

    def init(self, extend=""):
        if extend and isinstance(extend, str) and extend.startswith("http"):
            host = extend.rstrip("/")
            if host not in self.hosts:
                self.hosts.insert(0, host)
            self.host = host
        return None

    def getName(self):
        return "啪啪啦"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def getDependence(self):
        return []

    def localProxy(self, param):
        return [404, "text/plain", b"", {}]

    def action(self, action=""):
        return ""

    # ---- 请求层: 单请求5秒, 总时限12秒, 双域名切换, 失败不缓存 ----
    def _begin(self):
        self._deadline = time.time() + 12

    def _get(self, path, allow404=False):
        if path.startswith("http"):
            u = urllib.parse.urlparse(path)
            path = u.path + (("?" + u.query) if u.query else "")
        if not path.startswith("/"):
            path = "/" + path
        hit = self._cache.get(path)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        headers = {"User-Agent": self.UA,
                   "Accept": "text/html,application/xhtml+xml",
                   "Accept-Language": "zh-CN,zh;q=0.9",
                   "Accept-Encoding": "gzip, deflate",
                   "Referer": self.host + "/"}
        last_err = "未知错误"
        for host in self.hosts:
            for _ in range(2):
                remain = self._deadline - time.time()
                if remain <= 0:
                    raise TimeoutError("超过12秒总时限: " + last_err)
                url = host + path
                try:
                    if self._sess is not None:
                        r = self._sess.get(url, headers=headers,
                                           timeout=min(5, remain),
                                           verify=False)
                        status, body = r.status_code, r.content
                    else:
                        req = urllib.request.Request(url, headers=headers)
                        ctx = ssl._create_unverified_context()
                        with urllib.request.urlopen(
                                req, timeout=min(5, remain),
                                context=ctx) as resp:
                            status, body = resp.status, resp.read()
                            if resp.headers.get("Content-Encoding") == "gzip":
                                body = gzip.decompress(body)
                    # 搜索页返回 404 状态但页面体有结果卡片
                    ok = status == 200 or (allow404 and len(body) > 2000)
                    text = _html.unescape(body.decode("utf-8", "ignore"))
                    if ok and len(text) > 2000 and (
                            "papalah" in text or "v-thumb" in text or "/v/" in text
                            or "og:title" in text):
                        self.host = host
                        if len(self._cache) >= 30:
                            self._cache.pop(next(iter(self._cache)), None)
                        self._cache[path] = (time.time(), text)
                        return text
                    last_err = "HTTP %s" % status
                    break  # 状态码问题重试无用，换下一个域名
                except Exception as e:
                    last_err = "%s: %s" % (type(e).__name__, e)
        raise RuntimeError(last_err)

    def _err_list(self, err):
        return [{"vod_id": "error",
                 "vod_name": "加载失败: " + str(err)[:80],
                 "vod_pic": "", "vod_remarks": "点返回重试"}]

    def _cards(self, text):
        out, seen = [], set()
        anchors = list(re.finditer(
            r'<a\b[^>]*href="(?:https?://[^"/]+)?/?(v/\d+/[^"]+)"[^>]*>',
            text))
        for i, m in enumerate(anchors):
            href = m.group(1)
            if href in seen:
                continue
            end = anchors[i + 1].start() if i + 1 < len(anchors) \
                else m.start() + 1500
            block = text[m.start():min(end, m.start() + 1500)]
            name = ""
            for pat in (r'data-name="([^"]*)"', r'<a\b[^>]*title="([^"]*)"',
                        r'<img\b[^>]*alt="([^"]*)"',
                        r'<img\b[^>]*title="([^"]*)"'):
                mm = re.search(pat, block)
                if mm and mm.group(1).strip():
                    name = mm.group(1).strip()
                    break
            if not name or BAD.search(name):
                continue
            pic = ""
            for pat in (r'data-thumb="([^"]*)"', r'data-src="([^"]*)"',
                        r'<img\b[^>]*src="(https?://[^"]*)"',
                        r'(?:data-)?srcset="([^"\s]+)'):
                mm = re.search(pat, block)
                if mm and "loading.gif" not in mm.group(1):
                    pic = mm.group(1)
                    break
            dur = re.search(r'data-duration="([^"]*)"', block) or \
                re.search(r'v-duration">\s*([\d:]+)', block)
            seen.add(href)
            out.append({"vod_id": href.split("/")[1], "vod_name": name,
                        "vod_pic": pic,
                        "vod_remarks": dur.group(1) if dur else ""})
        return out

    def homeContent(self, filter=None):
        # 首页必须带列表：list 为空时碎光首页看着就是没内容（v2 的坑）
        self._begin()
        try:
            lst = self._cards(self._get("/"))
            if not lst:
                lst = self._err_list("首页无视频（站点可能改版）")
        except Exception as e:
            lst = self._err_list(e)
        return {"class": [{"type_id": str(i + 1), "type_name": v}
                          for i, (k, v) in enumerate(self.CLASSES)],
                "filters": {}, "list": lst}

    def homeVideoContent(self):
        # 部分壳用这个填首页；与 homeContent 共用缓存，不重复抓站
        self._begin()
        try:
            lst = self._cards(self._get("/"))
            return {"list": lst or self._err_list("首页无视频")}
        except Exception as e:
            return {"list": self._err_list(e)}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        tid = str(tid)
        if tid.isdigit() and 1 <= int(tid) <= len(self.CLASSES):
            tid = self.CLASSES[int(tid) - 1][0]
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            if tid == "排行榜":
                # /top 是期号列表，取第 pg 期（最新在前）的视频页
                index = self._get("/top")
                dates = []
                for d in re.findall(r'/top/(\d{4}-\d{2}-\d{2})', index):
                    if d not in dates:
                        dates.append(d)
                if not dates:
                    raise RuntimeError("排行榜期号为空")
                if pg > len(dates):
                    return {"list": [], "page": pg,
                            "pagecount": len(dates), "limit": 0, "total": 0}
                lst = self._cards(self._get("/top/" + dates[pg - 1]))
                if not lst:
                    raise RuntimeError("排行榜本期无视频")
                return {"list": lst, "page": pg,
                        "pagecount": len(dates), "limit": len(lst),
                        "total": 999999}
            if tid in self.SPECIAL:
                path = self.SPECIAL[tid]
            else:
                path = "/tag/" + urllib.parse.quote(tid)
            if pg > 1:
                path += "?page=%d" % pg
            lst = self._cards(self._get(path))
            if not lst:
                raise RuntimeError("分类无视频（站点可能改版）")
            return {"list": lst, "page": pg, "pagecount": pg + 1,
                    "limit": len(lst), "total": 999999}
        except Exception as e:
            return {"list": self._err_list(e), "page": pg,
                    "pagecount": pg, "limit": 1, "total": 1}

    def _detail_path(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = vid.strip().lstrip("/")
        if vid.startswith("http"):
            vid = urllib.parse.urlparse(vid).path.lstrip("/")
        if vid.isdigit():
            return "/v/" + vid
        return "/" + vid

    def detailContent(self, ids):
        self._begin()
        path = self._detail_path(ids)
        try:
            text = self._get(path)
            m = re.search(r'property="og:title" content="([^"]*)"', text) or \
                re.search(r"<title>(.*?)</title>", text, re.S)
            name = re.split(r"[-_|]", m.group(1))[0].strip() if m else path
            p = re.search(r'property="og:image" content="([^"]*)"', text) or \
                re.search(r'poster="([^"]+)"', text)
            # 详情页直接解直链，点播放免二次请求；解不出退回详情路径
            play = self._decode_play(text)
            vod = {"vod_id": path.lstrip("/"), "vod_name": name,
                   "vod_pic": p.group(1) if p else "",
                   "vod_play_from": "在线播放",
                   "vod_play_url": "播放$" + (play or path),
                   "vod_content": "", "vod_remarks": ""}
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": path.lstrip("/") or "error",
                              "vod_name": "加载失败: " + str(e)[:80],
                              "vod_pic": "", "vod_play_from": "在线播放",
                              "vod_play_url": "重试$" + path,
                              "vod_content": "", "vod_remarks": "点播放重试"}]}

    def searchContent(self, key, quick=False, pg="1"):
        self._begin()
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            path = "/search/" + urllib.parse.quote(str(key))
            if pg > 1:
                path += "?page=%d" % pg
            lst = self._cards(self._get(path, allow404=True))
            if not lst:
                lst = [{"vod_id": "error",
                        "vod_name": "无搜索结果: " + str(key),
                        "vod_pic": "", "vod_remarks": ""}]
                return {"list": lst, "page": pg, "pagecount": pg,
                        "limit": 1, "total": 1}
            return {"list": lst, "page": pg, "pagecount": pg + 1,
                    "limit": len(lst), "total": 999999}
        except Exception as e:
            return {"list": self._err_list(e), "page": pg,
                    "pagecount": pg, "limit": 1, "total": 1}

    def _decode_play(self, text):
        # const _xxxx = ["片段",...]; const _yyyy = [序,...];
        # 拼接顺序: frag[order.indexOf(i)]，再 decodeURIComponent 并去掉 _xxxxxx 标记
        m = re.search(r"const\s+(_\w+)\s*=\s*(\[.*?\]);\s*const\s+(_\w+)\s*=\s*(\[.*?\]);",
                      text, re.S)
        if not m:
            return ""
        try:
            frags = json.loads(m.group(2))
            order = json.loads(m.group(4))
            pos = {v: i for i, v in enumerate(order)}
            joined = "".join(frags[pos[i]] for i in range(len(order)))
            url = urllib.parse.unquote(joined)
            url = re.sub(r"_[0-9a-f]{6}(?=\.|$)", "", url)
            url = re.sub(r"_[0-9a-f]{6}", "", url)
            return url if url.startswith("http") else ""
        except Exception:
            return ""

    def playerContent(self, flag, ids, vipFlags=None):
        self._begin()
        if isinstance(ids, (list, tuple)):
            url = str(ids[0]) if ids else ""
        else:
            url = str(ids or "")
        header = {"User-Agent": self.UA, "Referer": self.host + "/"}
        if re.search(r"\.(m3u8|mp4)(\?|$)", url):
            return {"parse": 0, "jx": 0, "url": url, "header": header}
        try:
            text = self._get(self._detail_path(url))
        except Exception as e:
            return {"parse": 0, "jx": 0, "url": "", "header": header,
                    "msg": "加载失败: " + str(e)[:80]}
        play = self._decode_play(text)
        if not play:
            mm = re.findall(r'https?://[^\s"\'<>\\]+\.(?:m3u8|mp4)[^\s"\'<>\\]*',
                            text.replace("\\/", "/"))
            mm = [u for u in mm if "banner" not in u]
            play = mm[0] if mm else ""
        if play:
            return {"parse": 0, "jx": 0, "url": play, "header": header}
        # 页面拿到但解不出直链：交壳嗅探详情页，不空白
        return {"parse": 1, "jx": 0,
                "url": self.host + self._detail_path(url),
                "header": header, "msg": "未解出直链，交壳嗅探"}
