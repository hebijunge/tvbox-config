#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
duanjux.py —— 集百（www.duanjux.com）影视壳 py 源
================================================

适配 TVBox / FongMi / 影视仓 等 App 的 Python 源接口。
文件里必须定义 `Spider` 类（App 按 `module.Spider` 加载）。

数据源：
  首页      GET  /
  分类      GET  /vodtype/22.html         分页 /vodtype/22-{pg}.html（沙雕番）
  搜索      POST /vodsearch/-------------.html  字段 wd
  详情      GET  /voddetail/{id}.html
  播放页    GET  /vodplay/{id}-{src}-{ep}.html  （iframe 内嵌第三方直链 mp4/m3u8）

仅用 Python 标准库（urllib / re / json），不依赖 requests、bs4。
"""

import json
import re
import ssl
import urllib.parse
import urllib.request

SITE = "http://www.duanjux.com"

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Linux; Android 11) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"),
    "Referer": SITE + "/",
}

_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE


def _get(url, data=None, timeout=15):
    """抓取页面，自动处理编码，失败返回空字符串。"""
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        if data is not None:
            req.data = urllib.parse.urlencode(data).encode("utf-8")
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
            return raw.decode(charset, "ignore")
    except Exception:
        return ""


def _strip_tags(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()


def _pic(node):
    """从 img 片段里取封面：优先 src，其次 onerror 里的地址。"""
    m = re.search(r'src="([^"]+)"', node)
    if m and m.group(1).startswith("http"):
        return m.group(1)
    m = re.search(r"onerror[^>]*?src=[\"']([^\"']+)[\"']", node)
    if m:
        return m.group(1)
    m = re.search(r'onerror=src=["\']([^"\']+)["\']', node)
    return m.group(1) if m else ""


def _parse_items(html):
    """解析列表页的 .post-item 条目，返回 vod 数组。"""
    vods = []
    if not html or "post-item" not in html:
        return vods
    blocks = html.split('<div class="post-item">')[1:]
    for blk in blocks:
        m = re.search(r'<a[^>]*?href="(/voddetail/(\d+)\.html)"[^>]*?class="post-item-title"[^>]*>(.*?)</a>', blk, re.S)
        if not m:
            # 兼容 class 在前、href 在后的写法
            m = re.search(r'<a[^>]*?class="post-item-title"[^>]*?href="(/voddetail/(\d+)\.html)"[^>]*>(.*?)</a>', blk, re.S)
        if not m:
            continue
        vod_id = m.group(2)
        name = _strip_tags(m.group(3))
        pic = ""
        mp = re.search(r'class="post-item-img"[^>]*>.*?<img[^>]+>', blk, re.S)
        if mp:
            pic = _pic(mp.group(0))
        tags = [_strip_tags(t) for t in re.findall(r'<div class="tag-wrap"[^>]*>(.*?)</div>', blk, re.S)]
        ms = re.search(r'class="post-item-summary"[^>]*>(.*?)</p>', blk, re.S)
        summary = _strip_tags(ms.group(1)) if ms else ""
        vods.append({
            "vod_id": vod_id,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": "·".join([t for t in tags if t]),
        })
    return vods


def _parse_episodes(html):
    """解析详情页，返回 (线路名列表, 各线路集数字符串)。"""
    groups = {}  # src -> [(name, play_id)]
    for m in re.finditer(
            r'<a[^>]*href="/vodplay/(\d+-(\d+)-\d+)\.html"[^>]*>(.*?)</a>', html, re.S):
        play_id, src, text = m.group(1), m.group(2), m.group(3)
        name = _strip_tags(text) or ("第%s集" % play_id.split("-")[-1])
        groups.setdefault(src, []).append((name, play_id))
    if not groups:
        return [], ""
    play_from = "$$$".join("集百·线路%s" % s for s in groups)
    play_url = "$$$".join(
        "#".join("%s$%s" % (n, pid) for n, pid in eps) for eps in groups.values())
    return play_from.split("$$$"), play_url


class Spider(object):
    """影视壳 Python 源标准接口。"""

    def init(self, extend=""):
        return ""

    def homeContent(self, filter):
        result = {
            "class": [
                {"type_id": "home", "type_name": "最近更新"},
                {"type_id": "22", "type_name": "沙雕番"},
            ],
            "filters": {},
        }
        return json.dumps(result, ensure_ascii=False)

    def homeVideoContent(self):
        vods = _parse_items(_get(SITE + "/"))
        return json.dumps({"list": vods}, ensure_ascii=False)

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        if tid == "home":
            url = SITE + "/" if pg <= 1 else "%s/index-%d.html" % (SITE, pg)
        else:
            url = "%s/vodtype/%s.html" % (SITE, tid) if pg <= 1 \
                else "%s/vodtype/%s-%d.html" % (SITE, tid, pg)
        vods = _parse_items(_get(url))
        total = len(vods)
        pagecount = 99  # 站点未暴露总页数，给个大值让 App 靠空页停止
        return json.dumps({
            "list": vods,
            "total": total,
            "page": pg,
            "pagecount": pagecount,
            "limit": total,
        }, ensure_ascii=False)

    def detailContent(self, ids):
        vid = str(ids[0])
        html = _get("%s/voddetail/%s.html" % (SITE, vid))
        if not html:
            return json.dumps({"list": []}, ensure_ascii=False)

        name = ""
        m = re.search(r'<meta property="og:title" content="([^"]*)"', html)
        if m:
            name = m.group(1).strip()
        if not name:
            m = re.search(r"<title>(.*?)</title>", html, re.S)
            if m:
                name = _strip_tags(m.group(1)).split("_")[0]

        pic = ""
        m = re.search(r'<img[^>]+class="[^"]*photo-item-img[^"]*"[^>]*>', html, re.S)
        if m:
            pic = _pic(m.group(0))

        content = ""
        m = re.search(r'<meta name="description" content="([^"]*)"', html)
        if m:
            content = m.group(1).strip()

        year = ""
        m = re.search(r'class="tag-wrap">(\d{4})</div>', html)
        if m:
            year = m.group(1)

        play_from, play_url = _parse_episodes(html)

        vod = {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "type_name": "沙雕番",
            "vod_year": year,
            "vod_area": "中国大陆",
            "vod_lang": "汉语普通话",
            "vod_remarks": "共%d集" % len(re.findall(r"/vodplay/", html) or []) ,
            "vod_content": content,
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": play_url,
        }
        return json.dumps({"list": [vod]}, ensure_ascii=False)

    def searchContent(self, key, quick):
        html = _get("%s/vodsearch/-------------.html" % SITE, data={"wd": key})
        vods = _parse_items(html)
        return json.dumps({"list": vods}, ensure_ascii=False)

    def playerContent(self, flag, id, vipFlags):
        play_id = str(id)  # 形如 465-2-1
        html = _get("%s/vodplay/%s.html" % (SITE, play_id))
        real_url = ""
        m = re.search(r'<iframe[^>]*src="([^"]+)"', html, re.S)
        if m:
            real_url = m.group(1).strip()
        header = {"User-Agent": HEADERS["User-Agent"], "Referer": SITE + "/"}
        result = {
            "parse": 0 if real_url else 1,
            "playUrl": "",
            "url": real_url,
            "header": json.dumps(header, ensure_ascii=False),
        }
        return json.dumps(result, ensure_ascii=False)

    def localProxy(self, param):
        return [200, "text/plain", "", ""]

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass


if __name__ == "__main__":
    # 本地调试：python3 duanjux.py
    s = Spider()
    s.init()
    print("== home ==")
    print(s.homeVideoContent()[:300])
    print("== category ==")
    print(s.categoryContent("22", 1, 0, {})[:300])
    print("== search ==")
    print(s.searchContent("诡界", 0)[:300])
    print("== detail ==")
    print(s.detailContent(["465"])[:600])
    print("== player ==")
    print(s.playerContent("集百·线路2", "465-2-1", 0))
