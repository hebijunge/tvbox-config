# -*- coding: utf-8 -*-
"""
视频在线解析下载器 (影视壳 v2界面 + v3多平台解析版)
======================
结合了 v2 版本的高颜值 WebView 弹窗界面
结合了 v3 版本的多平台解析通道（抖音、快手、小红书等）
"""

import os
import re
import json
import time
import threading
import urllib.parse
from html import unescape

import requests
from base.spider import Spider

# ============================================================
# 基础配置
# ============================================================
MOBILE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1"

MEDIA_HOST_HINTS = (
    "douyinstatic.com", "douyinpic.com", "douyin.com",
    "iesdouyin.com", "byteimg.com", "bytecdn.com", "snssdk.com",
    "tiktokcdn.com", "kuaishou.com", "kwaicdn.com", "xhscdn.com",
    "xiaohongshu.com", "weibo.com", "sinaimg.cn", "biliapi.net",
    "bilivideo.com", "bilibili.com", "akamaized.net", "ppio.com",
    "ixigua.com", "ixiguavideo.com", "toutiao.com",
)
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif")
VID_EXT = (".mp4", ".m3u8", ".mov", ".webm")
AUD_EXT = (".mp3", ".m4a", ".aac", ".flac", ".wav")

_parse_lock = threading.Lock()

# ============================================================
# 工具函数
# ============================================================
def _extract_url(text):
    if not text:
        return ""
    text = text.strip()
    if text.lower().startswith(("http://", "https://")):
        return re.sub(r"[），。、；：\]】\s]+$", "", text)
    m = re.search(r"https?://[^\s，。；、\]】\"'<>]+", text)
    if m:
        u = m.group(0)
        return re.sub(r"[.,;:!?]+$", "", u)
    return ""

def _resolve_share_url(raw_input):
    url = _extract_url(raw_input)
    if not url:
        return "", ""
    final_url = url
    try:
        resp = requests.get(url, allow_redirects=True, timeout=12,
            headers={"User-Agent": MOBILE_UA, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                     "Accept-Language": "zh-CN,zh;q=0.9"})
        if resp and resp.url:
            final_url = resp.url
    except Exception:
        pass
    aweme_id = ""
    for pat in (r"/video/(\d+)", r"aweme_id=(\d+)", r"modal_id=(\d+)", r"/note/(\d+)", r"/share/video/(\d+)", r"item_ids=(\d+)"):
        m = re.search(pat, final_url)
        if m:
            aweme_id = m.group(1)
            break
    return final_url, aweme_id

def _normalize_media_url(url):
    if not url:
        return ""
    u = url.strip()
    u = u.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    return u

def _media_type_from_url(url):
    u = url.lower()
    if "music" in u or "/ies-music/" in u or any(x in u for x in AUD_EXT):
        return "audio"
    if any(x in u for x in VID_EXT):
        return "video"
    if any(x in u for x in IMG_EXT) or "douyinpic" in u or "image" in u:
        return "image"
    return "other"

def _is_real_media(url):
    if not url:
        return False
    if url.startswith("/") and not url.startswith("//"):
        return False
    if "xtdowner.com" in url:
        return False
    host = urllib.parse.urlparse(url).netloc.lower()
    if not host:
        return False
    return any(h in host for h in MEDIA_HOST_HINTS)

def _sanitize_filename(name, max_len=60):
    if not name:
        return ""
    name = name.strip()
    name = re.sub(r"[\\/:*?\"<>|\r\n\t]+", "", name)
    name = name.replace("xtdowner.com", "")
    for kw in ("更多在线视频解析工具推荐", "查看图片", "查看视频", "播放音乐", "下载图片",
               "下载视频", "下载音乐", "图集图片", "一键下载全部图片", "小天多媒体下载工具",
               "全部链接", "图集文案", "音乐标题", "音乐地址", "备用链接", "视频链接"):
        name = name.replace(kw, "")
    name = re.sub(r"\s{2,}", " ", name)
    name = re.sub(r"^\s*\d+\s+", "", name)
    name = name.strip(" #|-_·,，。. ")
    name = re.sub(r"\s*#\s*", " ", name).strip()
    return name[:max_len] if name else ""

def _find_key_recursive(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            return obj
        for v in obj.values():
            r = _find_key_recursive(v, key)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_key_recursive(v, key)
            if r:
                return r
    return None

def _dedup(items):
    seen = set(); out = []
    for it in items:
        u = it.get("url", "")
        if not u or u in seen:
            continue
        seen.add(u); out.append(it)
    return out

def _extract_media_from_html(html):
    raw_items = []; seen_urls = set()

    def _add_item(url, name=""):
        url = _normalize_media_url(url)
        if not url or url in seen_urls or not _is_real_media(url):
            return
        seen_urls.add(url); raw_items.append({"url": url, "name": _sanitize_filename(name)})

    for m in re.finditer(r"downLoadAjaxEvt\s*\(\s*this\s*,\s*'([^']+)'\s*(?:,\s*'([^']*)'\s*)?\)", html):
        _add_item(m.group(1), m.group(2) or "")
    for m in re.finditer(r'href="(https?://[^"]+)"', html):
        u = m.group(1)
        if _is_real_media(u) and _media_type_from_url(u) != "other":
            _add_item(u, "")
    for m in re.finditer(r'(https?://[^\s"\'<>]+(?:\.mp4|\.mp3|\.m4a|\.jpeg|\.jpg|\.png|\.webp|\.m3u8)[^\s"\'<>]*)', html):
        u = m.group(1)
        if _is_real_media(u):
            _add_item(u, "")

    m_title = re.search(r'<h1[^>]*>(.*?)</h1>|<h2[^>]*>(.*?)</h2>|class="[^"]*(?:card-title|title|desc)[^"]*"[^>]*>(.*?)<', html, re.S)
    page_title = ""
    if m_title:
        page_title = re.sub(r"<[^>]+>", "", m_title.group(1) or m_title.group(2) or m_title.group(3) or "").strip()

    m_author = re.search(r'@([\w\u4e00-\u9fa5]+)', html)
    author = m_author.group(1) if m_author else ""

    music, images, videos = [], [], []
    for it in raw_items:
        typ = _media_type_from_url(it["url"])
        if typ == "audio":
            music.append(it)
        elif typ == "image":
            ul = it["url"].lower()
            if any(k in ul for k in ("sc=cover", "cover", "avatar", "music", "tplv-av", "head")):
                continue
            images.append(it)
        elif typ == "video":
            videos.append(it)
    music = _dedup(music); images = _dedup(images); videos = _dedup(videos)

    all_items = music + images + videos
    title = page_title or ""
    if (not title) or any(k in title for k in ("更多在线", "常见问题", "点击这里", "推荐", "Copyright", "本站")):
        for it in all_items:
            bt = _sanitize_filename(it.get("name", ""))
            if bt and len(bt) >= 2:
                title = bt; break
    title = _sanitize_filename(title)
    if not title and author:
        title = "@" + author
    for arr, ext in ((images, ".jpg"), (videos, ".mp4"), (music, ".mp3")):
        for it in arr:
            if not it.get("name"):
                it["name"] = (title or "作品") + ext
            if not re.search(r"\.[a-z0-9]{2,5}$", it["name"], re.I):
                it["name"] = it["name"] + ext
    total = len(music) + len(images) + len(videos)
    if total == 0:
        return None, "解析无结果"
    return {
        "type": "image" if images else ("video" if videos else "audio"),
        "title": title, "author": author,
        "music": music, "images": images, "videos": videos,
    }, "解析成功"

# ============================================================
# 解析核心调度 (v3 通道)
# ============================================================
def _parse_via_iesdouyin(aweme_id):
    if not aweme_id:
        return False, None, "未提取到视频ID"
    api_url = f"https://www.iesdouyin.com/web/api/v2/aweme/iteminfo/?item_ids={aweme_id}"
    headers = {"User-Agent": MOBILE_UA, "Referer": f"https://www.iesdouyin.com/share/video/{aweme_id}/",
               "Accept": "application/json, text/plain, */*"}
    try:
        resp = requests.get(api_url, headers=headers, timeout=15)
        if resp.status_code != 200:
            return False, None, f"iesdouyin接口返回 {resp.status_code}"
        data = resp.json()
        item_list = data.get("item_list") or []
        if not item_list:
            return False, None, "iesdouyin接口无数据"
        item = item_list[0]
        desc = (item.get("desc") or "").strip()
        author = ((item.get("author") or {}).get("nickname") or "").strip()
        videos, images, music = [], [], []
        video = item.get("video") or {}
        play_list = ((video.get("play_addr") or {}).get("url_list")) or []
        if not play_list:
            play_list = ((video.get("play_addr_lowbr") or {}).get("url_list")) or []
        for u in play_list:
            u2 = u.replace("http://", "https://").replace("/playwm/", "/play/").replace("playwm", "play")
            u2 = re.sub(r"&ratio=\d+", "", u2)
            videos.append({"url": u2, "name": "视频.mp4"}); break
        for idx, img in enumerate(item.get("images") or []):
            ul = (img.get("url_list") or [])
            if not ul: continue
            u3 = ul[0].replace("http://", "https://")
            images.append({"url": u3, "name": f"图{idx + 1}.jpg"})
        mus = item.get("music") or {}
        mus_list = ((mus.get("play_url") or {}).get("url_list")) or []
        for u in mus_list:
            music.append({"url": u.replace("http://", "https://"),
                          "name": ((mus.get("title") or "背景音乐").strip() + ".mp3")}); break
        total = len(videos) + len(images) + len(music)
        if total == 0:
            return False, None, "未找到媒体链接"
        title = _sanitize_filename(desc or (("@" + author) if author else "作品"))
        return True, {
            "type": "image" if images else ("video" if videos else "audio"),
            "title": title, "author": author,
            "music": music, "images": images, "videos": videos,
        }, "解析成功"
    except Exception as e:
        return False, None, f"iesdouyin解析异常: {str(e)}"

def _parse_via_douyin_ssr(raw_input):
    url = _extract_url(raw_input)
    if not url:
        return False, None, "未识别到有效链接"
    def _try_once():
        s = requests.Session()
        s.headers.update({"User-Agent": MOBILE_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8", "Referer": "https://www.iesdouyin.com/"})
        try:
            r0 = s.get(url, allow_redirects=True, timeout=20)
        except Exception:
            return None, "短链跳转失败"
        final = r0.url
        m = re.search(r"/(?:video|note)/(\d{15,})", final)
        if not m:
            return None, "未能从跳转地址提取作品ID"
        aid = m.group(1)
        kind = "note" if "/note/" in final else "video"
        try:
            r1 = s.get(f"https://www.iesdouyin.com/share/{kind}/{aid}/", timeout=20)
        except Exception:
            return None, "分享页请求失败"
        html = r1.text
        marker = "window._ROUTER_DATA = "
        start = html.find(marker)
        if start < 0:
            return None, "分享页缺少 _ROUTER_DATA"
        start += len(marker)
        end = html.find("</script>", start)
        if end < 0:
            return None, "分享页数据不完整"
        raw = html[start:end].strip().rstrip(";")
        try:
            data = json.loads(unescape(raw))
        except Exception:
            try:
                data = json.loads(raw)
            except Exception:
                return None, "_ROUTER_DATA 解析失败"
        page = _find_key_recursive(data, "videoInfoRes")
        if not page:
            return None, "分享页无视频数据"
        items = (page.get("videoInfoRes") or {}).get("item_list") or []
        if not items:
            return None, "分享页无作品数据"
        item = items[0]
        if not isinstance(item, dict):
            return None, "作品数据格式异常"
        desc = (item.get("desc") or "").strip()
        author = ((item.get("author") or {}).get("nickname") or "").strip()
        videos, images, music = [], [], []
        video = item.get("video") or {}
        uri = ((video.get("play_addr") or {}).get("uri") or "").strip()
        if uri and "://" not in uri and not uri.startswith("http"):
            for ratio in ("1080p", "720p", "540p"):
                pv = ("https://aweme.snssdk.com/aweme/v1/play/?video_id=" + urllib.parse.quote(uri) + "&ratio=" + ratio + "&line=0")
                videos.append({"url": pv, "name": "视频_" + ratio + ".mp4"})
            for u in ((video.get("play_addr") or {}).get("url_list") or []):
                u2 = _normalize_media_url(str(u))
                if u2 and "playwm" in u2:
                    videos.append({"url": u2, "name": "视频_带水印.mp4"}); break
        for idx, img in enumerate(item.get("images") or []):
            ul = (img.get("url_list") or [])
            if not ul: continue
            images.append({"url": _normalize_media_url(str(ul[0])), "name": "图" + str(idx + 1) + ".jpg"})
        mus = item.get("music") or {}
        mus_title = (mus.get("title") or "背景音乐").strip()
        music_found = False
        for u in ((mus.get("play_url") or {}).get("url_list") or []):
            music.append({"url": _normalize_media_url(str(u)), "name": mus_title + ".mp3"}); music_found = True; break
        if not music_found:
            if uri and ("http://" in uri or "https://" in uri) and (".mp3" in uri or "ies-music" in uri or "/music" in uri):
                music.append({"url": _normalize_media_url(uri), "name": mus_title + ".mp3"})
        total = len(videos) + len(images) + len(music)
        if total == 0:
            return None, "作品数据中未找到媒体链接"
        title = desc or (("@" + author) if author else "作品")
        title = _sanitize_filename(title)
        if images and title:
            for i, it in enumerate(images):
                it["name"] = title + "_" + str(i + 1) + ".jpg"
        return {
            "type": "image" if images else ("video" if videos else "audio"),
            "title": title, "author": author,
            "music": music, "images": images, "videos": videos,
        }, ""
    last_msg = ""
    for i in range(2):
        res, msg = _try_once()
        if res:
            return True, res, "解析成功"
        last_msg = msg
        if i < 1:
            time.sleep(1)
    return False, None, last_msg or "抖音SSR解析失败"

def _parse_via_xtdowner(raw_input):
    url = _extract_url(raw_input)
    if not url:
        return False, None, "未识别到有效链接"
    final_url, _aweme_id = _resolve_share_url(raw_input)
    submit_text = final_url if final_url else url
    headers = {
        "User-Agent": MOBILE_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Content-Type": "application/x-www-form-urlencoded",
        "Origin": "https://www.xtdowner.com",
        "Referer": "https://www.xtdowner.com/video/",
    }
    try:
        session = requests.Session(); session.headers.update(headers)
        def _get_form_token():
            try:
                hr = session.get("https://www.xtdowner.com/video/", timeout=15)
                csrf = re.search(r'name="csrfmiddlewaretoken"[^>]*value="([^"]+)"', hr.text)
                dyid = re.search(r'name="dyid"[^>]*value="([^"]*)"', hr.text)
                return (csrf.group(1) if csrf else ""), (dyid.group(1) if dyid else "")
            except Exception:
                return "", ""
        csrf_token, dyid_token = _get_form_token()
        parse_urls = ["https://www.xtdowner.com/video/", "https://www.xtdowner.com/parse", "https://api.xtdowner.com/v1/parse"]
        for parse_url in parse_urls:
            for attempt in range(2):
                try:
                    data = {"csrfmiddlewaretoken": csrf_token, "dyid": dyid_token, "detail": submit_text, "submit": "解析"}
                    resp = session.post(parse_url, data=data, timeout=20, allow_redirects=True)
                    if resp.status_code == 200:
                        html = resp.text
                        if "downLoadAjaxEvt" in html:
                            result, msg = _extract_media_from_html(html)
                            if result:
                                return True, result, msg
                        if "打赏" in html or "form_download" in html:
                            if attempt < 1:
                                time.sleep(10)
                                csrf_token, dyid_token = _get_form_token()
                                continue
                        elif "https://" in html:
                            result, msg = _extract_media_from_html(html)
                            if result:
                                return True, result, msg
                except Exception:
                    pass
                time.sleep(0.5)
        return False, None, "xtdowner 网页解析失败"
    except Exception as e:
        return False, None, f"xtdowner解析异常: {str(e)}"

def _parse_via_third_party_api(raw_input):
    url = _extract_url(raw_input)
    if not url:
        return False, None, "未识别到有效链接"
    apis = [
        {"url": "https://www.iesdouyin.com/web/api/v2/aweme/iteminfo/", "method": "GET", "params": {"item_ids": url.split("/")[-1]}},
        {"url": "https://api.anoyi.com/api/douyin", "method": "GET", "params": {"url": url}}
    ]
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36", "Accept": "application/json"}
    for api in apis:
        try:
            if api["method"] == "GET":
                resp = requests.get(api["url"], params=api["params"], headers=headers, timeout=15)
            else:
                resp = requests.post(api["url"], json=api["params"], headers=headers, timeout=15)
            if resp.status_code == 200:
                data = resp.json()
                videos, images, music = [], [], []
                if "item_list" in data and data["item_list"]:
                    item = data["item_list"][0]
                    desc = (item.get("desc") or "").strip()
                    author = ((item.get("author") or {}).get("nickname") or "").strip()
                    vd = item.get("video") or {}
                    pl = ((vd.get("play_addr") or {}).get("url_list")) or []
                    for u in pl:
                        u2 = u.replace("http://", "https://").replace("/playwm/", "/play/")
                        videos.append({"url": u2, "name": "视频.mp4"}); break
                    for idx, img in enumerate(item.get("images") or []):
                        ul = (img.get("url_list") or [])
                        if ul:
                            images.append({"url": ul[0].replace("http://", "https://"), "name": f"图{idx + 1}.jpg"})
                    mus = item.get("music") or {}
                    for u in ((mus.get("play_url") or {}).get("url_list") or []):
                        music.append({"url": u.replace("http://", "https://"),
                                      "name": ((mus.get("title") or "背景音乐").strip() + ".mp3")}); break
                    if videos or images or music:
                        title = _sanitize_filename(desc or ("@" + author if author else "作品"))
                        return True, {
                            "type": "image" if images else ("video" if videos else "audio"),
                            "title": title, "author": author,
                            "music": music, "images": images, "videos": videos,
                        }, "解析成功"
        except:
            continue
    return False, None, "第三方API解析失败"

def _parse_media(raw_input):
    url = _extract_url(raw_input)
    if not url:
        return {"ok": False, "msg": "未识别到有效链接，请粘贴完整的视频分享链接或口令"}
    
    with _parse_lock:
        # 1. 优先尝试抖音官方接口 (若链接是抖音)
        _f, aweme_id = _resolve_share_url(raw_input)
        if aweme_id:
            ok, data, msg = _parse_via_iesdouyin(aweme_id)
            if ok:
                return {"ok": True, "data": data, "msg": msg}

        # 2. 尝试抖音 SSR 网页解析
        ok_ssr, data_ssr, msg_ssr = _parse_via_douyin_ssr(raw_input)
        if ok_ssr:
            return {"ok": True, "data": data_ssr, "msg": msg_ssr}
            
        # 3. 尝试第三方网页解析 (支持多平台)
        ok_xt, data_xt, msg_xt = _parse_via_xtdowner(raw_input)
        if ok_xt:
            return {"ok": True, "data": data_xt, "msg": msg_xt}
            
        # 4. 尝试备用第三方 API
        ok_api, data_api, msg_api = _parse_via_third_party_api(raw_input)
        if ok_api:
            return {"ok": True, "data": data_api, "msg": msg_api}
            
    return {"ok": False, "msg": f"所有通道解析失败 ({msg_ssr}; {msg_xt}; {msg_api})"}


# ============================================================
# 默影视 Spider 标准类 (带 v2 漂亮的 WebView 弹窗)
# ============================================================
class Spider(Spider):
    IS_WEB_SHOWING = False
    WEB_LOCK_TIMEOUT = 60
    _web_lock_time = 0

    CMD_DOWNLOAD = "douyin::download"
    DEFAULT_DIR = "/sdcard/download/视频下载/"

    @classmethod
    def _acquire_web_lock(cls):
        now = time.time()
        if cls.IS_WEB_SHOWING and (now - cls._web_lock_time < cls.WEB_LOCK_TIMEOUT):
            return False
        cls.IS_WEB_SHOWING = True
        cls._web_lock_time = now
        return True

    @classmethod
    def _release_web_lock(cls):
        cls.IS_WEB_SHOWING = False
        cls._web_lock_time = 0

    def getName(self):
        return "视频在线解析下载器 (多平台)"

    def init(self, extend=""):
        self.cached_activity = self._activity()
        self.save_dir = self.DEFAULT_DIR
        self._media_files = []
        self._last_parsed_url = ""
        self._dialog_keepalive = []

    def homeContent(self, filter):
        return {"class": [{"type_id": "douyin_tools", "type_name": "在线解析"}], "filters": {}}

    def categoryContent(self, tid, pg, filter, extend):
        if tid == "douyin_tools":
            return {
                "list": [{
                    "vod_id": self.CMD_DOWNLOAD,
                    "vod_name": "视频解析下载",
                    "vod_remarks": "支持多平台，勾选下载",
                    "action": self.CMD_DOWNLOAD,
                    "style": {"type": "list", "ratio": 1.1},
                }],
                "page": 1, "pagecount": 1, "limit": 1, "total": 1,
            }
        return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}

    def action(self, action_str):
        if action_str != self.CMD_DOWNLOAD:
            return {}
        if not self._acquire_web_lock():
            return {"msg": "busy - 有界面正在显示"}
        self._open_download_dialog()
        return {}

    def detailContent(self, ids):
        return {"list": []}

    def playerContent(self, flag, id, vipFlags):
        return {"parse": 0, "playUrl": "", "url": "about:blank", "header": {}}

    def searchContent(self, key, quick, pg="1"):
        return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}

    # ====================== 下载弹窗 HTML ======================
    def _dialog_html(self):
        html = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
* { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
body { background: rgba(0,0,0,0); display: flex; justify-content: center; align-items: center; min-height: 100vh; padding: 16px; }
.card { background: #ffffff; border-radius: 16px; padding: 22px; width: 92%; max-width: 500px; box-shadow: 0 10px 30px rgba(0,0,0,0.3); max-height: 92vh; display: flex; flex-direction: column; }
.title { font-size: 18px; font-weight: bold; color: #1a73e8; margin-bottom: 14px; }
.label { font-size: 12px; font-weight: bold; color: #333; margin-bottom: 6px; display: block; }
input[type="text"] { width: 100%; padding: 12px; border: 1.5px solid #e0e0e0; border-radius: 10px; font-size: 13px; outline: none; background: #f8f9fa; margin-bottom: 12px; }
input:focus { border-color: #1a73e8; background: #fff; }
.list-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
.mini-btn { padding: 4px 10px; border: 1px solid #d7e3f5; border-radius: 6px; background: #eef4fd; color: #1a73e8; font-size: 11px; font-weight: bold; }
#fileList { min-height: 100px; max-height: 210px; overflow-y: auto; border: 1.5px solid #e0e0e0; border-radius: 10px; padding: 6px 10px; margin-bottom: 12px; background: #f8f9fa; font-size: 12px; color: #888; }
.file-row { display: flex; gap: 8px; align-items: flex-start; padding: 6px 0; border-bottom: 1px solid #eeeeee; }
.file-row:last-child { border-bottom: none; }
.file-check { margin-top: 2px; flex: 0 0 auto; }
.file-name { flex: 1; word-break: break-all; color: #333; line-height: 1.4; }
.file-size { color: #999; white-space: nowrap; }
#log { flex: 1; min-height: 110px; overflow-y: auto; background: #111; color: #7ee787; font-family: monospace; font-size: 11px; line-height: 1.5; padding: 10px; border-radius: 10px; white-space: pre-wrap; word-break: break-all; }
.btn-group { display: flex; gap: 10px; margin-top: 14px; }
.btn { flex: 1; padding: 12px 6px; border: none; border-radius: 8px; font-weight: bold; cursor: pointer; font-size: 13px; }
.btn-primary { background: #1a73e8; color: white; }
.btn-primary:disabled { background: #9db9dd; }
.btn-secondary { background: #f1f3f4; color: #5f6368; }
.list-main { width: 100%; margin-bottom: 12px; }
</style></head>
<body>
    <div class="card">
        <div class="title">视频在线解析下载器</div>
        <span class="label">分享网址:</span>
        <input type="text" id="urlInput" placeholder="支持抖音、快手、西瓜视频等平台链接...">
        <span class="label">下载位置:</span>
        <input type="text" id="pathInput" value="__DEFAULT_DIR__">
        <button class="btn btn-primary list-main" id="listBtn" onclick="getList()">解析列表</button>
        <div class="list-head">
            <span class="label" style="margin-bottom:0;">文件列表:</span>
            <span>
                <button class="mini-btn" onclick="setAll(true)">全选</button>
                <button class="mini-btn" onclick="setAll(false)">全不选</button>
            </span>
        </div>
        <div id="fileList">输入网址后点「解析列表」</div>
        <span class="label">日志:</span>
        <div id="log"></div>
        <div class="btn-group">
            <button class="btn btn-secondary" onclick="closeUI()">关闭</button>
            <button class="btn btn-primary" id="dlBtn" onclick="startDownload()">下载选中</button>
        </div>
    </div>
    <script>
        window.RESULT_DATA = null;
        function busy(on, text) {
            var lb = document.getElementById('listBtn');
            var db = document.getElementById('dlBtn');
            lb.disabled = on; db.disabled = on;
            lb.textContent = on ? text : '解析列表';
            db.textContent = '下载选中';
        }
        function getList() {
            var u = document.getElementById('urlInput').value.trim();
            var p = document.getElementById('pathInput').value.trim();
            if (!u) { alert('请输入分享网址！'); return; }
            if (!p) { alert('下载位置不能为空！'); return; }
            busy(true, '解析中...');
            document.getElementById('fileList').textContent = '正在解析...';
            window.RESULT_DATA = JSON.stringify({cmd: 'list', url: u, path: p});
        }
        function startDownload() {
            var u = document.getElementById('urlInput').value.trim();
            var p = document.getElementById('pathInput').value.trim();
            if (!p) { alert('下载位置不能为空！'); return; }
            var checks = document.querySelectorAll('.file-check:checked');
            if (!checks.length) { alert('请先解析并勾选文件！'); return; }
            var idx = [];
            for (var i = 0; i < checks.length; i++) idx.push(parseInt(checks[i].value, 10));
            busy(true, '下载中...');
            window.RESULT_DATA = JSON.stringify({cmd: 'download', url: u, path: p, indices: idx});
        }
        function renderFiles(files) {
            var box = document.getElementById('fileList');
            box.innerHTML = '';
            if (!files || !files.length) { box.textContent = '没有找到文件'; return; }
            for (var i = 0; i < files.length; i++) {
                var f = files[i];
                var row = document.createElement('label');
                row.className = 'file-row';
                var cb = document.createElement('input');
                cb.type = 'checkbox'; cb.className = 'file-check'; cb.value = f.i; cb.checked = true;
                var nm = document.createElement('span');
                nm.className = 'file-name'; nm.textContent = f.path;
                var sz = document.createElement('span');
                sz.className = 'file-size'; sz.textContent = f.size;
                row.appendChild(cb); row.appendChild(nm); row.appendChild(sz);
                box.appendChild(row);
            }
        }
        function showListMessage(t) { document.getElementById('fileList').textContent = t; }
        function setAll(v) {
            var checks = document.querySelectorAll('.file-check');
            for (var i = 0; i < checks.length; i++) checks[i].checked = v;
        }
        function appendLog(t) {
            var c = document.getElementById('log');
            c.textContent += t;
            c.scrollTop = c.scrollHeight;
        }
        function finishTask() { busy(false, ''); window.RESULT_DATA = null; }
        function closeUI() { window.RESULT_DATA = "__CLOSE__"; }
    </script>
</body></html>"""
        return html.replace("__DEFAULT_DIR__", self.save_dir)

    # ====================== WebView 交互核心 (保持不变) ======================
    def _open_download_dialog(self):
        try:
            from java import jclass, dynamic_proxy
            from java.lang import Runnable

            act = self.cached_activity or self._activity()
            if not act:
                self._release_web_lock()
                self._show_toast("无法获取 Activity，操作已取消。")
                return

            WebView = jclass("android.webkit.WebView")
            FrameLayout = jclass("android.widget.FrameLayout")
            Color = jclass("android.graphics.Color")
            ValueCallback = jclass("android.webkit.ValueCallback")
            spider_self = self
            keepalive = spider_self._dialog_keepalive
            keepalive.clear()
            log_entries = []
            log_lock = threading.Lock()
            sent_ref = [0]
            started_ref = [False]
            closed_ref = [False]
            web_ref = [None]

            def logfn(msg):
                print(msg)
                with log_lock:
                    log_entries.append(str(msg) + "\n")

            class CreateDialog(dynamic_proxy(Runnable)):
                def run(self):
                    try:
                        decor_view = act.getWindow().getDecorView()
                        wrapper = FrameLayout(act)
                        web = WebView(act)
                        web_ref[0] = web
                        web.setBackgroundColor(Color.TRANSPARENT)
                        settings = web.getSettings()
                        settings.setJavaScriptEnabled(True)
                        settings.setDomStorageEnabled(True)
                        web.loadDataWithBaseURL(None, spider_self._dialog_html(), "text/html", "utf-8", None)
                        match_parent = FrameLayout.LayoutParams.MATCH_PARENT
                        wrapper.addView(web, FrameLayout.LayoutParams(match_parent, match_parent))
                        decor_view.addView(wrapper, FrameLayout.LayoutParams(match_parent, match_parent))
                        keepalive.append(web)
                        keepalive.append(wrapper)

                        def teardown():
                            if closed_ref[0]:
                                return False
                            closed_ref[0] = True
                            try:
                                decor_view.removeView(wrapper)
                            except Exception:
                                pass
                            try:
                                web.destroy()
                            except Exception:
                                pass
                            spider_self._release_web_lock()
                            keepalive.clear()
                            return True

                        def _flush_now():
                            with log_lock:
                                if sent_ref[0] >= len(log_entries):
                                    return
                                batch = "".join(log_entries[sent_ref[0]:])
                                sent_ref[0] = len(log_entries)
                            try:
                                web.evaluateJavascript("appendLog(%s)" % json.dumps(batch), None)
                            except Exception:
                                pass

                        payload_ref = [[]]
                        msg_ref = [""]

                        class FinishRun(dynamic_proxy(Runnable)):
                            def run(self):
                                try:
                                    web.evaluateJavascript("finishTask()", None)
                                except Exception:
                                    pass

                        class RenderRun(dynamic_proxy(Runnable)):
                            def run(self):
                                try:
                                    web.evaluateJavascript("renderFiles(%s)" % json.dumps(payload_ref[0]), None)
                                except Exception:
                                    pass

                        class MsgRun(dynamic_proxy(Runnable)):
                            def run(self):
                                try:
                                    web.evaluateJavascript("showListMessage(%s)" % json.dumps(msg_ref[0]), None)
                                except Exception:
                                    pass

                        class FlushRun(dynamic_proxy(Runnable)):
                            def run(self):
                                if not closed_ref[0]:
                                    _flush_now()

                        finish_runnable = FinishRun()
                        render_runnable = RenderRun()
                        msg_runnable = MsgRun()
                        flush_runnable = FlushRun()
                        keepalive.extend([finish_runnable, render_runnable, msg_runnable, flush_runnable])

                        def render_payload(payload):
                            payload_ref[0] = payload
                            act.runOnUiThread(render_runnable)

                        def show_message(msg):
                            msg_ref[0] = msg
                            act.runOnUiThread(msg_runnable)

                        def flush_log():
                            try:
                                act.runOnUiThread(flush_runnable)
                            except Exception:
                                pass

                        def finish():
                            flush_log()
                            started_ref[0] = False
                            try:
                                act.runOnUiThread(finish_runnable)
                            except Exception:
                                pass

                        def worker_list(url):
                            try:
                                payload = spider_self._list_files(url, logfn)
                                flush_log()
                                if payload:
                                    render_payload(payload)
                                else:
                                    show_message("没有找到文件")
                            except Exception as e:
                                logfn("[ERROR] %s" % e)
                                show_message("解析失败：%s" % str(e)[:160])
                            finish()

                        def worker_download(path, indices):
                            try:
                                spider_self._download_selected(path, indices, logfn)
                            except Exception as e:
                                logfn("[ERROR] %s" % e)
                            finish()

                        def refresher():
                            while not closed_ref[0]:
                                time.sleep(0.3)
                                if started_ref[0]:
                                    try:
                                        act.runOnUiThread(flush_runnable)
                                    except Exception:
                                        pass

                        threading.Thread(target=refresher, daemon=True).start()

                        runnable_ref = [None]

                        class JSCallback(dynamic_proxy(ValueCallback)):
                            def onReceiveValue(self, value):
                                if closed_ref[0]:
                                    return
                                try:
                                    val_str = str(value) if value is not None else ""
                                    if val_str.startswith('"') and val_str.endswith('"'):
                                        val_str = json.loads(val_str)
                                    if val_str == "__CLOSE__":
                                        teardown()
                                        return
                                    if val_str and val_str != "null" and val_str != '""' and not started_ref[0]:
                                        data = json.loads(val_str)
                                        cmd = data.get("cmd") or ""
                                        url = (data.get("url") or "").strip()
                                        path = (data.get("path") or "").strip()
                                        if not os.path.isabs(path):
                                            logfn("[!] 下载位置需为绝对路径")
                                            act.runOnUiThread(finish_runnable)
                                        elif cmd == "list" and url:
                                            started_ref[0] = True
                                            spider_self.save_dir = path
                                            threading.Thread(target=worker_list, args=(url,), daemon=True).start()
                                        elif cmd == "download":
                                            if not spider_self._media_files or url != spider_self._last_parsed_url:
                                                logfn("[!] 请先点「解析列表」")
                                                act.runOnUiThread(finish_runnable)
                                            else:
                                                started_ref[0] = True
                                                spider_self.save_dir = path
                                                indices = data.get("indices") or []
                                                threading.Thread(target=worker_download, args=(path, indices), daemon=True).start()
                                except Exception as e:
                                    logfn("[!] 解析输入异常：%s" % e)
                                    started_ref[0] = False
                                    try:
                                        act.runOnUiThread(finish_runnable)
                                    except Exception:
                                        pass
                                act.getWindow().getDecorView().postDelayed(runnable_ref[0], 150)

                        js_callback_instance = JSCallback()
                        keepalive.append(js_callback_instance)

                        class CheckStatus(dynamic_proxy(Runnable)):
                            def run(self):
                                if closed_ref[0]:
                                    return
                                try:
                                    web.evaluateJavascript("window.RESULT_DATA", js_callback_instance)
                                except Exception:
                                    pass

                        runnable_ref[0] = CheckStatus()
                        keepalive.append(runnable_ref[0])
                        act.getWindow().getDecorView().postDelayed(runnable_ref[0], 120)
                    except Exception as e:
                        spider_self._release_web_lock()
                        print("打开下载弹窗异常：%s" % e)

            create_dialog = CreateDialog()
            keepalive.append(create_dialog)
            act.runOnUiThread(create_dialog)
        except Exception as e:
            self._release_web_lock()
            print("唤起弹窗失败：%s" % e)

    # ====================== 后台任务 (集成 v3 多平台支持) ======================
    def _list_files(self, url, logfn):
        logfn("正在解析，请稍候...")
        res = _parse_media(url)
        if not res.get("ok"):
            raise RuntimeError(res.get("msg", "解析失败"))
        
        data = res.get("data", {})
        
        title = data.get("title", "").strip()
        if not title:
            author = data.get("author", "").strip()
            title = f"@{author}" if author else "未知作品"
            
        safe_title = _sanitize_filename(title)
        if not safe_title:
            safe_title = "未知作品"

        logfn("解析成功！标题: %s" % safe_title)
        if data.get("author"):
            logfn("作者: %s" % data.get("author"))
        
        self._media_files = []
        self._last_parsed_url = url
        
        for v in data.get("videos", []):
            fname = v.get("name", "video.mp4")
            if not fname.startswith(safe_title):
                fname = f"{safe_title}_{fname}"
            self._media_files.append({"url": v["url"], "name": fname})
            
        for img in data.get("images", []):
            fname = img.get("name", "image.jpg")
            if not fname.startswith(safe_title):
                fname = f"{safe_title}_{fname}"
            self._media_files.append({"url": img["url"], "name": fname})
            
        for m in data.get("music", []):
            fname = m.get("name", "music.mp3")
            if not fname.startswith(safe_title):
                fname = f"{safe_title}_{fname}"
            self._media_files.append({"url": m["url"], "name": fname})
            
        if not self._media_files:
            raise RuntimeError("未解析到任何媒体文件")
            
        logfn("共解析出 %d 个文件，勾选后点「下载选中」" % len(self._media_files))
        return [{"i": i, "path": f["name"], "size": "未知"} for i, f in enumerate(self._media_files)]

    def _download_selected(self, out_dir, indices, logfn):
        files = [self._media_files[i] for i in indices if isinstance(i, int) and 0 <= i < len(self._media_files)]
        if not files:
            logfn("[!] 没有选中文件")
            return
        logfn("\n开始下载选中 %d 个文件..." % len(files))
        out_root = os.path.abspath(out_dir)
        ok = fail = 0
        for i, e in enumerate(files, 1):
            logfn("\n[%d/%d] %s" % (i, len(files), e["name"]))
            dest = os.path.join(out_root, _sanitize_filename(e["name"]))
            if self._download_file(e["url"], dest, logfn):
                ok += 1
            else:
                fail += 1
        logfn("\n结果：成功 %d，失败 %d，输出目录 %s" % (ok, fail, out_root))

    def _download_file(self, url, dest, logfn):
        headers = {
            "User-Agent": MOBILE_UA,
            "Accept": "*/*",
            "Accept-Encoding": "identity",
            "Referer": "https://www.douyin.com/"
        }
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with requests.get(url, stream=True, timeout=30, headers=headers, allow_redirects=True) as resp:
                if resp.status_code != 200:
                    logfn(f"  [!] 链接响应异常，状态码: {resp.status_code}")
                    return False
                
                content_type = resp.headers.get("Content-Type", "").lower()
                if "text/html" in content_type:
                    logfn("  [!] 下载失败：服务器返回了 HTML 网页(可能触发防盗链风控)")
                    return False
                
                total_size = int(resp.headers.get('content-length', 0))
                downloaded = 0
                with open(dest, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=128 * 1024):
                        if chunk:
                            f.write(chunk)
                            downloaded += len(chunk)
                
                if os.path.exists(dest) and os.path.getsize(dest) > 0:
                    logfn(f"  [OK] 下载成功: {dest}")
                    return True
                else:
                    logfn("  [!] 文件写入完成但文件大小为 0")
                    return False
        except Exception as e:
            logfn(f"  [!] 请求直链失败: {str(e)}")
            return False

    # ====================== 基础工具 ======================
    def _show_toast(self, msg):
        try:
            from java import jclass, dynamic_proxy
            from java.lang import Runnable
            act = self.cached_activity or self._activity()
            if act:
                Toast = jclass("android.widget.Toast")

                class ShowT(dynamic_proxy(Runnable)):
                    run = lambda s: Toast.makeText(act, msg, 0).show()

                act.runOnUiThread(ShowT())
        except Exception:
            pass

    def _activity(self):
        try:
            from java import jclass
            JClass = jclass("java.lang.Class")
            AT = JClass.forName("android.app.ActivityThread")
            cur = AT.getMethod("currentActivityThread").invoke(None)
            f = AT.getDeclaredField("mActivities")
            f.setAccessible(True)
            for r in f.get(cur).values().toArray():
                rc = r.getClass()
                pf = rc.getDeclaredField("paused")
                pf.setAccessible(True)
                if not pf.getBoolean(r):
                    af = rc.getDeclaredField("activity")
                    af.setAccessible(True)
                    return af.get(r)
        except Exception:
            pass
        return None

    def destroy(self):
        pass