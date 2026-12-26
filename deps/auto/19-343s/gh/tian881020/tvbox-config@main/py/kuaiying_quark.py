#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 快映免登录夸克（自写，2026-12-20 实测）
# 站点为 MacCMS 网盘分享站：列表/搜索/详情页含夸克等分享链接；
# 本源只走夸克免登录链：分享 token -> 目录遍历 -> 预览直链，parse=0。
# 预算：单请求 <=5s，单次调用总 <=12s；首页为内置快照秒开；失败显示原因不空白。
import html as _html
import json
import re
import sys
import threading
import time
from urllib.parse import quote, unquote

import requests

sys.path.append("..")
try:
    from base.spider import Spider as _Base
except Exception:
    class _Base(object):
        def init(self, extend=""):
            pass

MOBILE_UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")
GUEST_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
NAME = "快映免登录夸克"
KEY = "kuaiying"
MIRRORS = ['http://xsayang.fun', 'http://38.76.197.172:12521']
CLASSES = [('1', '梅·电影'), ('2', '兰·剧集'), ('3', '竹'), ('4', '菊'), ('5', '精'), ('6', '短')]
SNAPSHOT = [{'vod_id': '508302', 'vod_name': '切尔西侦探 第三季', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=img.picbf.com/upload/vod/20260804-1/324e27a504699472eb98a9e6bb638282.webp', 'vod_remarks': '完结'}, {'vod_id': '507041', 'vod_name': '少侠逆袭攻略', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=img.picbf.com/upload/vod/20260708-1/340e03e07e1161f02e2f124f32ce3c13.webp', 'vod_remarks': '更新至第26集'}, {'vod_id': '508380', 'vod_name': '奥莉佛是狗，（天哪！！）这家伙 续篇', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=img.bfzypic.com/upload/vod/20230424-2/d83afa1b576b16f31119c99bea875f13.jpg', 'vod_remarks': '已完结'}, {'vod_id': '508379', 'vod_name': '奥莉佛是狗，（天哪！！）这家伙', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=pic3.yzzyimg.online/upload/vod/2022-10-01/16646297161.jpg', 'vod_remarks': '全3集'}, {'vod_id': '488979', 'vod_name': '双夭记', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=img.picbf.com/upload/vod/20230424-33/df15bf797f3d8f3a8423c0bcf98fbc6c.jpg', 'vod_remarks': '完结'}, {'vod_id': '472301', 'vod_name': '宝莲灯前传', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=img.picbf.com/upload/vod/20230424-3/808e5212717fd7d275f293879d89925c.jpg', 'vod_remarks': '完结'}, {'vod_id': '466631', 'vod_name': '白日提灯', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=img.picbf.com/upload/vod/20260328-1/b92d53931b3c8f4620c92a7dc8cc18bd.webp', 'vod_remarks': '全40集'}, {'vod_id': '507763', 'vod_name': '凤池生春', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=img.picbf.com/upload/vod/20260724-1/82209c8825c4c4e5f3f0faac76f112dd.webp', 'vod_remarks': '全24集'}, {'vod_id': '508377', 'vod_name': '波兰家族 第一季', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=img.picbf.com/upload/vod/20260328-1/3a3c3051505dc2d889ad65bf78860510.jpg', 'vod_remarks': '完结'}, {'vod_id': '477814', 'vod_name': '波兰家族 第二季 1670', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=xl.xltupian.com/cover/7f538a2a6877984c16a663af38fb84d3.jpg', 'vod_remarks': '第8集完结'}, {'vod_id': '477811', 'vod_name': '波兰家族', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=img.picbf.com/upload/vod/20231214-1/6eaee29559c28accdef35227eb57e08a.jpg', 'vod_remarks': '全8集'}, {'vod_id': '507912', 'vod_name': '忘川花未央', 'vod_pic': 'https://gimg0.baidu.com/gimg/app=2001&n=0&g=0n&fmt=jpeg&src=img.picbf.com/upload/vod/20260727-1/82aba19399991c5a215e0dfadceb8afa.png', 'vod_remarks': '完结'}]  # 2026-12-20 首页快照，秒开用；分类/搜索仍实时抓
VIDEO_EXT = (".mp4", ".mkv", ".ts", ".m2ts", ".avi", ".mov", ".rmvb", ".wmv",
             ".flv", ".m4v", ".mpg", ".mpeg", ".iso", ".webm", ".3gp", ".f4v")
PAN_KINDS = [("夸克", r"pan\.quark\.cn/s/"), ("UC", r"drive\.uc\.cn/s/"),
             ("百度", r"pan\.baidu\.com/s/"), ("迅雷", r"pan\.xunlei\.com/s/"),
             ("阿里", r"(?:alipan|aliyundrive)\.com/s/"), ("天翼", r"cloud\.189\.cn"),
             ("123", r"123(?:pan|684|865)\.(?:com|cn)/s/")]
QUARK_RE = re.compile(r"https?://pan\.quark\.cn/s/([0-9A-Za-z]+)(?:\?pwd=([0-9A-Za-z]+))?")


class _Budget(object):
    """总时长预算：deadline 内单请求最多 5 秒。"""
    def __init__(self, total=12.0):
        self.end = time.time() + total

    def timeout(self):
        left = self.end - time.time()
        if left < 0.8:
            return 0
        return min(5.0, left)

    def alive(self):
        return self.timeout() > 0


def _clean(text):
    return _html.unescape(re.sub(r"<[^>]+>", " ", text or "")).strip()


def _err_vod(reason):
    return {"vod_id": "err", "vod_name": "⚠️ " + reason, "vod_pic": "",
            "vod_remarks": "点开看原因，返回重试"}


class Spider(_Base):
    def __init__(self):
        self.mirrors = list(MIRRORS)
        self._stoken = {}

    # ---------- 基础 ----------
    def getName(self):
        return NAME

    def getDependence(self):
        return []

    def init(self, extend=""):
        try:
            ext = json.loads(extend) if isinstance(extend, str) and extend.strip() else extend
        except Exception:
            ext = {}
        sites = []
        if isinstance(ext, dict):
            sites = ext.get("site") or ext.get("sites") or []
        elif isinstance(ext, list):
            sites = ext
        elif isinstance(ext, str) and ext.startswith("http"):
            sites = [x.strip() for x in ext.split(",") if x.strip()]
        if sites:
            self.mirrors = [str(x).rstrip("/") for x in sites]
        return None

    def isVideoFormat(self, url):
        return (url or "").lower().split("?")[0].endswith(VIDEO_EXT)

    def manualVideoCheck(self):
        return False

    def localProxy(self, params):
        return []

    # ---------- 站点抓取 ----------
    def _fetch(self, path, budget):
        """镜像并行竞速，首个 200 胜出；返回 (html, 错误说明)。"""
        results, errors = [], []
        lock = threading.Lock()

        def one(base, delay=0):
            if delay:
                time.sleep(delay)
                if results:
                    return
            t = budget.timeout()
            if not t:
                return
            try:
                r = requests.get(base.rstrip("/") + path,
                                 headers={"User-Agent": MOBILE_UA,
                                          "Referer": base.rstrip("/") + "/"},
                                 timeout=t)
                r.encoding = "utf-8"
                with lock:
                    if r.status_code == 200 and len(r.text) > 2000:
                        results.append(r.text)
                    else:
                        errors.append("%s HTTP %s" % (base, r.status_code))
            except Exception as e:
                with lock:
                    errors.append("%s %s" % (base, type(e).__name__))

        threads = [threading.Thread(target=one, args=(b, i * 1.2), daemon=True)
                   for i, b in enumerate(self.mirrors)]
        for th in threads:
            th.start()
        deadline = time.time() + max(0.1, budget.end - time.time())
        for th in threads:
            th.join(max(0.05, deadline - time.time()))
            if results:
                break
        if results:
            return results[0], ""
        return "", "；".join(errors) or "站点无响应/超时"

    @staticmethod
    def _parse_items(page):
        out, seen = [], set()
        chunks = re.split(r'class="module-(?:search-)?item"', page or "")[1:]
        for chunk in chunks:
            m = re.search(r'vod/detail/id/(\d+)\.html"\s+title="([^"]+)"', chunk)
            if not m:  # 搜索页标题在 h3 里
                m = re.search(r'<h3>\s*<a href="[^"]*vod/detail/id/(\d+)\.html"'
                              r'[^>]*title="([^"]+)"', chunk)
            if not m or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            pic = re.search(r'data-src="([^"]+)"', chunk)
            rem = re.search(r'class="module-item-text">\s*([^<]*?)\s*<', chunk)
            if not rem:
                rem = re.search(r'class="video-serial"[^>]*>([^<]+)<', chunk)
            out.append({"vod_id": m.group(1),
                        "vod_name": re.sub(r"^立刻播放", "", _html.unescape(m.group(2)).strip()),
                        "vod_pic": _html.unescape(pic.group(1)) if pic else "",
                        "vod_remarks": rem.group(1).strip() if rem else ""})
        return out

    # ---------- 首页 / 分类 / 搜索 ----------
    def homeContent(self, filter):
        return {"class": [{"type_id": tid, "type_name": tn} for tid, tn in CLASSES],
                "list": [dict(x) for x in SNAPSHOT]}

    def homeVideoContent(self):
        return {"list": [dict(x) for x in SNAPSHOT]}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        budget = _Budget()
        page, err = self._fetch("/index.php/vod/show/id/%s/page/%d.html" % (tid, pg), budget)
        vods = self._parse_items(page) if page else []
        if not vods:
            vods = [_err_vod("分类加载失败：" + (err or "页面无影片，可能分类不存在"))]
        return {"list": vods, "page": pg, "pagecount": 999, "limit": 90, "total": 999999}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        budget = _Budget()
        page, err = self._fetch("/index.php/vod/search/page/%d/wd/%s.html"
                                % (pg, quote(str(key))), budget)
        vods = self._parse_items(page) if page else []
        if not vods:
            vods = [_err_vod("搜索无结果或失败：" + (err or "未找到「%s」" % key))]
        return {"list": vods, "page": pg, "pagecount": 999, "limit": 90, "total": 999999}

    # ---------- 夸克免登录 ----------
    def _q_session(self):
        s = requests.Session()
        s.headers.update({"User-Agent": GUEST_UA, "Referer": "https://pan.quark.cn/",
                          "Accept": "application/json, text/plain, */*"})
        return s

    def _q_token(self, sess, pwd_id, passcode, budget):
        ck = pwd_id + "|" + (passcode or "")
        if ck in self._stoken:
            return self._stoken[ck], ""
        t = budget.timeout()
        if not t:
            return "", "超时预算用完"
        try:
            r = sess.post("https://drive-pc.quark.cn/1/clouddrive/share/sharepage/token"
                          "?__t=%d" % int(time.time() * 1000),
                          json={"pwd_id": pwd_id, "passcode": passcode or ""}, timeout=t)
            data = r.json()
        except Exception as e:
            return "", "夸克 token 请求失败 %s" % type(e).__name__
        if data.get("code") != 0:
            return "", "夸克分享不可用：%s" % (data.get("message") or data.get("code"))
        stoken = (data.get("data") or {}).get("stoken", "")
        if stoken:
            self._stoken[ck] = stoken
        return stoken, "" if stoken else "夸克未返回 stoken"

    def _q_list(self, pwd_id, passcode, budget, limit=300):
        """遍历分享目录收集视频文件，返回 (files, 错误说明)。"""
        sess = self._q_session()
        stoken, err = self._q_token(sess, pwd_id, passcode, budget)
        if not stoken:
            return [], err
        files = []
        nodes = [0]

        def walk(pdir_fid, pdir_token, depth):
            if depth > 6 or len(files) >= limit:
                return
            page_no = 1
            while len(files) < limit and nodes[0] < 40:
                t = budget.timeout()
                if not t:
                    return
                nodes[0] += 1
                try:
                    r = sess.get("https://drive-pc.quark.cn/1/clouddrive/share/sharepage/detail",
                                 params={"pr": "ucpro", "fr": "pc", "pwd_id": pwd_id,
                                         "stoken": stoken, "pdir_fid": pdir_fid, "force": 0,
                                         "_fetch_banner": 0, "_fetch_share": 0,
                                         "_fetch_total": 1,
                                         "_sort": "file_type:asc,file_name:asc",
                                         "share_fid_token": pdir_token,
                                         "_page": page_no, "_size": 50},
                                 timeout=t)
                    data = r.json()
                except Exception:
                    return
                if data.get("code") != 0:
                    return
                rows = (data.get("data") or {}).get("list") or []
                if not rows:
                    return
                for row in rows:
                    if row.get("dir") or row.get("file_type") == 0:
                        walk(row.get("fid", "0"), row.get("share_fid_token", "") or "",
                             depth + 1)
                    else:
                        fname = row.get("file_name", "") or ""
                        if row.get("category") in (1, 2) or fname.lower().endswith(VIDEO_EXT):
                            files.append({"fid": row.get("fid", ""),
                                          "name": fname,
                                          "size": row.get("size", 0) or 0,
                                          "token": row.get("share_fid_token", "") or ""})
                    if len(files) >= limit:
                        return
                meta = data.get("metadata") or {}
                if page_no * 50 >= int(meta.get("_total") or len(rows)):
                    return
                page_no += 1

        walk("0", "", 0)
        return files, "" if files else "夸克分享里没有视频文件（可能已失效或只有字幕/图片）"

    def _q_direct(self, pwd_id, passcode, fid, fid_token, budget):
        """免登录取直链：富文本预览 -> 视频预览 -> 文件下载接口。"""
        sess = self._q_session()
        stoken, err = self._q_token(sess, pwd_id, passcode, budget)
        if not stoken:
            return "", err
        base_params = {"fid": fid, "fid_token": fid_token, "pr": "ucpro",
                       "pwd_id": pwd_id, "stoken": stoken}
        # 1) 富文本预览（原文件直链）
        t = budget.timeout()
        if t:
            try:
                r = sess.get("https://drive.quark.cn/1/clouddrive/share/sharepage/"
                             "rich_text/preview",
                             params=dict(base_params, fr="h5"),
                             headers={"Referer": "https://vt.quark.cn/",
                                      "Origin": "https://vt.quark.cn",
                                      "x-clouddrive-st": "null"}, timeout=t)
                url = (r.json().get("data") or {}).get("download_url") or ""
                if url:
                    return url, ""
            except Exception:
                pass
        # 2) 视频预览（转码/原画地址，优先非 m3u8）
        t = budget.timeout()
        if t:
            try:
                r = sess.get("https://drive.quark.cn/1/clouddrive/share/sharepage/"
                             "video/preview",
                             params=dict(base_params, fr="h5",
                                         resolution="low,normal,high,super,2k,4k",
                                         supports="fmp4,m3u8,dolby_vision"),
                             headers={"Referer": "https://vt.quark.cn/",
                                      "Origin": "https://vt.quark.cn",
                                      "x-clouddrive-st": "null"}, timeout=t)
                urls = re.findall(r'https?://[^"\\ ]+', r.text)
                urls = [u for u in urls if "quark.cn" in u]
                for u in urls:
                    if ".m3u8" not in u.lower():
                        return u, ""
                if urls:
                    return urls[0], ""
            except Exception:
                pass
        # 3) 文件下载接口（匿名尝试）
        t = budget.timeout()
        if t:
            try:
                r = sess.post("https://drive-pc.quark.cn/1/clouddrive/file/download"
                              "?pr=pc&fr=pc",
                              json={"fids": [fid], "fids_token": [fid_token],
                                    "pwd_id": pwd_id, "stoken": stoken}, timeout=t)
                rows = r.json().get("data") or []
                if rows and rows[0].get("download_url"):
                    return rows[0]["download_url"], ""
            except Exception:
                pass
        return "", "夸克直链获取失败（分享可能失效/限流），请重试或换一集"

    # ---------- 详情 ----------
    @staticmethod
    def _ep_label(fname, size):
        label = re.sub(r"\.(mp4|mkv|ts|m2ts|avi|mov|rmvb|wmv|flv|m4v|mpg|mpeg|iso|webm)$",
                       "", fname or "", flags=re.I)
        label = re.sub(r"[$#~|]", " ", label).strip()[:70] or "播放"
        try:
            size = int(size or 0)
        except Exception:
            size = 0
        if size >= 1073741824:
            label += " · %.1fG" % (size / 1073741824.0)
        elif size > 0:
            label += " · %dM" % (size / 1048576)
        return label

    def detailContent(self, array):
        vod_id = str(array[0]) if array else ""
        if not vod_id or vod_id == "err":
            return {"list": [{"vod_id": "err", "vod_name": "加载失败",
                              "vod_pic": "", "vod_content": "上一页加载失败，请返回重试；"
                              "若多次失败，可能是站点镜像暂时不可用。",
                              "vod_play_from": "提示",
                              "vod_play_url": "返回重试$none"}]}
        budget = _Budget()
        page, err = self._fetch("/index.php/vod/detail/id/%s.html" % vod_id, budget)
        if not page:
            return {"list": [{"vod_id": vod_id, "vod_name": "详情加载失败", "vod_pic": "",
                              "vod_content": "详情页抓取失败：" + err,
                              "vod_play_from": "提示",
                              "vod_play_url": "详情失败，返回重试$none"}]}
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
        title = _clean(h1.group(1)) if h1 else NAME
        pic_m = (re.search(r'property="og:image"\s+content="([^"]+)"', page)
                 or re.search(r'module-item-pic">.*?<img[^>]*data-src="([^"]+)"', page, re.S))
        pic = _html.unescape(pic_m.group(1)) if pic_m else ""
        desc_m = re.search(r'name="description"\s+content="([^"]*)"', page)
        content = _html.unescape(desc_m.group(1)).strip() if desc_m else ""
        # 分享链接：复制按钮优先，全文兜底
        clips = re.findall(r'data-clipboard-text="([^"]+)"', page)
        quark, seen = [], set()
        for text in clips + [page]:
            for m in QUARK_RE.finditer(text):
                if m.group(1) not in seen:
                    seen.add(m.group(1))
                    quark.append((m.group(1), m.group(2) or ""))
        other_kinds = [k for k, pat in PAN_KINDS[1:] if re.search(pat, page)]
        lines, notes = [], []
        share_results = [None] * len(quark[:3])

        def resolve_share(idx, pwd_id, passcode):
            share_results[idx] = self._q_list(pwd_id, passcode, budget)

        workers = [threading.Thread(target=resolve_share, args=(i, p, c), daemon=True)
                   for i, (p, c) in enumerate(quark[:3])]
        for w in workers:
            w.start()
        for w in workers:
            w.join(max(0.05, budget.end - time.time()))
        for i, (pwd_id, passcode) in enumerate(quark[:3]):
            if share_results[i] is None:
                notes.append("夸克分享解析超时")
                continue
            files, ferr = share_results[i]
            if not files:
                notes.append(ferr)
                continue
            eps = []
            for f in files:
                play_id = "~".join(["q", pwd_id, passcode, f["fid"],
                                    quote(f["token"], safe="")])
                eps.append("%s$%s" % (self._ep_label(f["name"], f["size"]), play_id))
            lines.append((len(eps), "#".join(eps)))
        if lines:
            lines.sort(key=lambda x: -x[0])
            play_from = "$$$".join("夸克免登%d集·%d" % (n, i + 1)
                                    for i, (n, _) in enumerate(lines))
            play_url = "$$$".join(u for _, u in lines)
        else:
            if quark:
                reason = "夸克分享解析失败：" + ("；".join(notes) or "未知原因")
            elif other_kinds:
                reason = ("本片只有%s分享，没有夸克分享，免登录线播不了，请换一片"
                          % "/".join(other_kinds))
            else:
                reason = "详情页未找到任何网盘分享链接"
            play_from, play_url = "提示", reason + "$none"
            content = (content + "\n" + reason).strip()
        if notes and lines:
            content = (content + "\n注：" + "；".join(notes)).strip()
        return {"list": [{"vod_id": vod_id, "vod_name": title, "vod_pic": pic,
                          "vod_content": content, "vod_play_from": play_from,
                          "vod_play_url": play_url}]}

    # ---------- 播放 ----------
    def playerContent(self, flag, play_id, vipFlags):
        play_id = str(play_id or "")
        if play_id == "none" or not play_id:
            return {"parse": 0, "msg": "该线路不可用，原因见详情页提示，请返回换片/换集"}
        if play_id.startswith("http"):
            m = QUARK_RE.search(play_id)
            if not m:
                return {"parse": 0, "msg": "仅支持夸克分享免登录播放"}
            budget = _Budget()
            files, err = self._q_list(m.group(1), m.group(2) or "", budget, limit=1)
            if not files:
                return {"parse": 0, "msg": err or "夸克分享解析失败"}
            f = files[0]
            url, err = self._q_direct(m.group(1), m.group(2) or "", f["fid"],
                                      f["token"], budget)
            if not url:
                return {"parse": 0, "msg": err}
            return {"parse": 0, "url": url,
                    "header": {"User-Agent": GUEST_UA, "Accept-Encoding": "identity"}}
        parts = play_id.split("~")
        if len(parts) == 5 and parts[0] == "q":
            _, pwd_id, passcode, fid, fid_token = parts
            url, err = self._q_direct(pwd_id, passcode, fid, unquote(fid_token), _Budget())
            if not url:
                return {"parse": 0, "msg": err}
            return {"parse": 0, "url": url,
                    "header": {"User-Agent": GUEST_UA, "Accept-Encoding": "identity"}}
        return {"parse": 0, "msg": "无法识别的播放地址，请返回详情页重新进入"}
