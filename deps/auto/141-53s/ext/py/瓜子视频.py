#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
瓜子影视 (GuaZi / gz.app) 站源解析 + App 视频接口客户端 (已打通，免抓包)
====================================================================
一、官网/下载站源（保留原功能）
  - 主域名 gz.app，镜像域名 20+ 个；配置在 https://{host}/settings/{host}.key.and.js 的
    window.confView='<CryptoJS AES>' 中，口令 d9673e13-c68b-4016-8d2c-9c8212445344
  - 解出 CDN1 / loadSource / pccdn / windowsclient / iosclient 等 -> APK 与 PC/Mac 直链

二、App 视频接口（对官方 macOS 客户端 App.framework 的 Dart AOT 快照逆向所得）
  - 接口基地址： https://api.bp7kprw.com/Pc   （备用 https://api.yamkxn4.com/Pc 、http://sdapi.cfxyr5z.com/Pc）
      注意：前缀是 /Pc（平台），不是 /api；api.8kxv29.com 是体育比分模块，与视频无关
  - 公共请求头： content-type: application/json
                 app-ver: 1.0.5.0   api-ver: 1.0.5.0   code: QZ001
                 token: <登录后拿到的 token>        （有则带）
  - 免登录即可拿 token 的"设备号登录"：
       POST /Authentication/Device/signIn   {"phone_type":12,"uid":"<16位十六进制设备号>"}
       · 新设备直接返回 data.token / data.app_user_id
       · 若返回 403 用户不存在 -> POST /Authentication/Device/signUp 同 body，同样返回 token
  - 视频链路：
       POST /Index/CategoryList   {"pid":1}                          -> 分类/推荐 vod_id
       POST /Resource/GetVodInfo  {"vod_id":"162561"}                -> 影片详情
       POST /Resource/GetOnePlayList {"vod_id":"162561","pageSize":4000,"page":1}
                                                                     -> urls[].vurl_id
       POST /Resource/vurlDetail  {"vurl_id":5494836}                -> 带签名的 m3u8 播放地址
       POST /Search/GetConditionList {"keywords":"吞噬","page":1,"pageSize":20} -> 搜索

用法一（TVBox / AVBox / 影视壳的 py 源，直接导入本文件即可，ext 留空）：
    文件内含 class Spider：homeContent / homeVideoContent / categoryContent /
    detailContent / searchContent / playerContent，播放头已内置（App UA、无 Referer）

用法二（命令行，pip install requests pycryptodome）：
    python guazi_source.py info                       # 官网配置 -> APK/PC/Mac 直链
    python guazi_source.py mirrors                    # 批量探测镜像域名
    python guazi_source.py resolve / download -o .    # APK 直链 / 下载
    python guazi_source.py login                      # 生成设备号并登录，保存 guazi_auth.json
    python guazi_source.py cat [--pid 1]              # 分类/推荐列表
    python guazi_source.py search 吞噬风暴              # 搜索
    python guazi_source.py detail 162561              # 影片详情
    python guazi_source.py playlist 162561            # 播放列表(各线路/清晰度)
    python guazi_source.py play 162561                # 一步到位：给出最终 m3u8 直链
    python guazi_source.py api Resource/GetVodInfo --data '{"vod_id":"162561"}'
    python guazi_source.py endpoints                  # 列出全部已知接口路径
"""
import argparse
import base64
import hashlib
import json
import os
import platform
import re
import sys
import tempfile
import time
import uuid

try:
    import requests
except ImportError:  # pragma: no cover
    sys.exit("缺少依赖：pip install requests pycryptodome")

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import unpad
except ImportError:  # 回退到 cryptography
    AES = None
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# --------------------------------------------------------------------------
# 常量
# --------------------------------------------------------------------------
CONF_PASSPHRASE = b"d9673e13-c68b-4016-8d2c-9c8212445344"  # 落地页配置的 CryptoJS 口令
UA_ANDROID = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36")

# 已验证可解析出配置的镜像域名 -> 渠道
MIRRORS = {
    "gz.app": "GZ0369",
    "gz1.co": "GZ0369",
    "gz1.io": "GZ0006",
    "gz111.one": "TWGZ0998",
    "gz125.fun": "NGZ025",
    "gz2.app": "BGZ0885",
    "gz2.co": "GZ0003",
    "gz44.app": "GZ0051",
    "gz5.xyz": "GZ0011",
    "gz88.tv": "GZ0022",
    "gz886.com": "BGZ0666",
    "gz99.app": "GZ0996",
    "gz996.com": "BGZ0876",
    "gztv.one": "GZ0604",
    "gztv.ph": "GZ0605",
    "gztv22.com": "BGZ0801",
    "gztv23.com": "BGZ0802",
    "gzys.cc": "GZ0001",
    "gzys.pro": "GZ0609",
    "gzys.win": "GZ0608",
    "gzys1.vip": "GZ0018",
    "qingshan8.app": "GZ0001",
    "guacaizi.com": "GZ0035",
}

# App 真实视频接口（逆向自官方 macOS 客户端 Dart 快照，已实测可用）
API_HOSTS = [
    "https://api.bp7kprw.com/Pc",     # Akamai
    "https://sdapi.cfxyr5z.com/Pc",   # 非 Akamai 备用（大陆网络更稳）
    "http://sdapi.cfxyr5z.com/Pc",    # 备用主机的 HTTP 兜底
    "https://api.yamkxn4.com/Pc",     # Akamai 备用
]
# 播放地址防盗链：CDN 会校验 UA，浏览器 UA 会被 302 到失效占位页；
# 必须用 App 的 UA（Dart/3.11 或 okhttp/4.12.0）取 m3u8
PLAYER_UA = "Dart/3.11 (dart:io)"
API_HOST = API_HOSTS[0]
API_PREFIX = ""            # 已包含在 API_HOST 的 /Pc 里
APP_VER = "1.0.5.0"
API_VER = "1.0.5.0"
APP_CODE = "QZ001"
PHONE_TYPE = 12            # "phone_type"：桌面端固定 12
UA_APP = "Dart/3.11 (dart:io)"
def _auth_paths():
    """登录态可能落盘的位置（AVBox/电视壳每次运行目录不同，取第一个存在的；保存时逐个尝试）。"""
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [
        os.path.join(here, "guazi_auth.json"),
        os.path.join(os.getcwd(), "guazi_auth.json"),
        os.path.join(tempfile.gettempdir(), "guazi_auth.json"),
        "/sdcard/guazi_auth.json",
        "/storage/emulated/0/guazi_auth.json",
        os.path.expanduser("~/guazi_auth.json"),
    ]
    out = []
    for c in cands:
        if c and c not in out:
            out.append(c)
    return out


AUTH_FILE = _auth_paths()[0]

# Dart 快照中出现的全部接口路径
ENDPOINTS = [
    # 首页 / 分类
    "/Index/CategoryList", "/Index/indexPid",
    "/Category/GetModuleList", "/Category/GetChoiceList",
    "/Discover/GetIndex", "/Discover/GetList", "/Discover/GetSubCateList",
    # 资源（影片）详情 / 播放
    "/Resource/GetVodInfo", "/Resource/GetOnePlayList", "/Resource/vurlDetail",
    "/Resource/VodComment", "/Resource/VodComment/add",
    "/Resource/VurlDetail/showOne",
    "/Resource/BannerInfo/ShowOnes", "/Resource/ShortDramaChannel/showList",
    "/Resource/AppUser/bindParentCoder", "/Resource/AppUser/inviteInfo",
    "/Resource/AppUser/inviteRecord", "/Resource/UserVod/editOrAddOne",
    # 搜索
    "/Search/GetCondition", "/Search/GetConditionList", "/Search/ShowHots",
    # 用户 / 设备
    "/Authentication/Device/signUp", "/Authentication/Device/signIn",
    "/UserCollect/addr", "/UserCollect/delete", "/UserCollect/newIndex",
    "/UserHistory/addr", "/UserHistory/delete", "/UserHistory/index",
    "/UserInfo/getUserSys", "/AppUser/showOner",
    "/AppUserReport/add", "/AppUserReport/vodType",
    "/Mobile/generater", "/Mobile/signIn",
    # 配置 / 其它
    "/Config/GetList", "/Config/getCopyright", "/Config/getPcPermanentUrl",
    "/Config/getPcSportAppGuideUrl", "/Config/getUserConfig", "/Config/setUserConfig",
    "/Ad/activityInfor", "/Ad/barsPlayAdInfo", "/Ad/playAdInfo", "/Ad/videoSideInfo",
    "/FeedInfo/addInfo", "/FeedInfo/feedHistory", "/FeedInfo/feedTag", "/FeedInfo/uploadr",
    "/Micro/GetList", "/Sensor/pushEvent", "/VersionInfo/newIndex",
]


# --------------------------------------------------------------------------
# 落地页配置解密（等价于 CryptoJS.AES.decrypt(ciphertext, passphrase)）
# --------------------------------------------------------------------------
def _evp_bytes_to_key(passphrase: bytes, salt: bytes):
    """OpenSSL/CryptoJS 的 EVP_BytesToKey(MD5, 1 轮) 派生：d1=md5(p+s), d2=md5(d1+p+s), d3=md5(d2+p+s)."""
    d1 = hashlib.md5(passphrase + salt).digest()
    d2 = hashlib.md5(d1 + passphrase + salt).digest()
    d3 = hashlib.md5(d2 + passphrase + salt).digest()
    return d1 + d2, d3  # 32 字节 key, 16 字节 iv


def decrypt_conf(b64_text: str, passphrase: bytes = CONF_PASSPHRASE) -> dict:
    data = base64.b64decode(b64_text)
    if data[:8] != b"Salted__":
        raise ValueError("不是 CryptoJS OpenSSL 格式密文")
    salt, ct = data[8:16], data[16:]
    key, iv = _evp_bytes_to_key(passphrase, salt)
    if AES is not None:
        pt = AES.new(key, AES.MODE_CBC, iv).decrypt(ct)
        pt = unpad(pt, 16)
    else:
        dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        pt = dec.update(ct) + dec.finalize()
        pt = pt[:-pt[-1]]
    return json.loads(pt.decode("utf-8"))


# --------------------------------------------------------------------------
# 官网配置
# --------------------------------------------------------------------------
def fetch_site_config(domain: str, platform: str = "android", timeout: float = 15.0) -> dict:
    domain = domain.strip().lower().replace("https://", "").replace("http://", "").strip("/")
    key = "and" if platform.startswith("and") else "ios"
    url = f"https://{domain}/settings/{domain}.key.{key}.js"
    r = requests.get(url, headers={"User-Agent": UA_ANDROID}, timeout=timeout)
    r.raise_for_status()
    m = re.search(r"confView='([^']+)'", r.text)
    if not m:
        raise ValueError(f"{url} 中未找到 confView 密文")
    cfg = decrypt_conf(m.group(1))
    cfg["_domain"] = domain
    cfg["_config_url"] = url
    return cfg


def cdn_list(cfg: dict):
    return [x.strip() for x in (cfg.get("CDN1") or "").split(",") if x.strip()]


def resolve_download_urls(cfg: dict):
    """把 @CDN/... 或 @pccdn/... 解析成完整下载直链列表。"""
    src = cfg.get("loadSource") or ""
    out = []
    if src.startswith("@CDN/"):
        rel = src[len("@CDN/"):].lstrip("/")
        out = [f"{c.rstrip('/')}/{rel}" for c in cdn_list(cfg)]
    elif src.startswith("@pccdn/"):
        rel = src[len("@pccdn/"):].lstrip("/")
        out = [f"{(cfg.get('pccdn') or '').rstrip('/')}/{rel}"]
    elif src.startswith("http"):
        out = [src]

    def _expand(field):
        val = cfg.get(field) or ""
        if not val:
            return []
        if val.startswith("@pccdn/"):
            rel = val[len("@pccdn/"):].lstrip("/")
            return [f"{(cfg.get('pccdn') or '').rstrip('/')}/{rel}"]
        if val.startswith("@CDN/"):
            rel = val[len("@CDN/"):].lstrip("/")
            return [f"{c.rstrip('/')}/{rel}" for c in cdn_list(cfg)]
        return [val] if val.startswith("http") else []

    return {
        "apk": out,
        "windows": _expand("windowsclient"),
        "macos": _expand("iosclient"),
    }


def prefer_ipv4():
    """手机网络/VPN 下 IPv6 经常不通，让 DNS 解析结果里 IPv4 排前面。"""
    try:
        import socket
        _orig = socket.getaddrinfo

        def _gai(host, port, family=0, type=0, proto=0, flags=0):
            res = _orig(host, port, family, type, proto, flags)
            if family == 0:
                res.sort(key=lambda x: 0 if x[0] == socket.AF_INET else 1)
            return res
        socket.getaddrinfo = _gai
    except Exception:
        pass


prefer_ipv4()


# --------------------------------------------------------------------------
# App API 客户端（已打通：设备号登录 + /Pc 前缀 + 公共头 + token）
# --------------------------------------------------------------------------
class GuaziApi:
    def __init__(self, token: str = "", uid: str = "", app_user_id: str = "",
                 hosts=None, timeout: float = 8.0, retries: int = 2):
        self.hosts = [h.rstrip("/") for h in (hosts or API_HOSTS)]
        self.timeout = timeout
        self.retries = retries
        self.uid = uid
        self.app_user_id = app_user_id
        self.token = token
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": UA_APP, "Accept": "*/*"})

    # ---------- HTTP ----------
    def _headers(self, with_token=True):
        h = {
            "content-type": "application/json",
            "app-ver": APP_VER,
            "api-ver": API_VER,
            "code": APP_CODE,
        }
        if with_token and self.token:
            h["token"] = self.token
        return h

    def _post_raw(self, path, data=None, with_token=True):
        """带多主机/重试的 POST；返回 dict（含 code/msg/data）。"""
        if not path.startswith("/"):
            path = "/" + path
        payload = {} if data is None else data
        last = None
        for base in self.hosts:
            for _ in range(self.retries):
                try:
                    r = self.session.post(base + path, json=payload,
                                          headers=self._headers(with_token), timeout=self.timeout)
                    try:
                        return r.json()
                    except ValueError:
                        last = {"code": -1, "message": "非 JSON 响应", "raw": r.text[:300], "_http": r.status_code}
                except Exception as e:  # 网络超时/断开 -> 换主机重试
                    last = {"code": -1, "message": f"网络错误: {type(e).__name__}: {e}"}
            # 换下一台主机
        return last or {"code": -1, "message": "请求失败"}

    # ---------- 设备号登录 ----------
    @staticmethod
    def new_device_uid() -> str:
        return uuid.uuid4().hex[:16]

    @staticmethod
    def stable_device_uid() -> str:
        """同一台设备始终得到同一个 16 位设备号（登录态文件丢了也不会重复注册）。"""
        parts = [os.environ.get(k, "") for k in ("ANDROID_ID", "DEVICE_ID", "SERIAL", "GZ_UID")]
        node = platform.node() or ""
        if node and node.lower() not in ("localhost", "localhost.localdomain"):
            parts.append(node)
        parts += [platform.machine() or "", str(uuid.getnode())]
        seed = "guazi-avbox|" + "|".join(x for x in parts if x)
        return hashlib.md5(seed.encode("utf-8")).hexdigest()[:16]

    @staticmethod
    def read_auth():
        """从任一候选路径读取本地登录态。"""
        for path in _auth_paths():
            try:
                if os.path.exists(path):
                    d = json.load(open(path, encoding="utf-8"))
                    if isinstance(d, dict) and (d.get("token") or d.get("uid")):
                        return d
            except Exception:
                continue
        return {}

    def login(self, uid: str = ""):
        """设备号登录：老设备号直接 signIn；只有确实没注册过才 signUp。
        如果 signUp 被限流("注册过于频繁")，稍等后用同一设备号再 signIn 重试，绝不换新设备号刷注册。"""
        if not uid:
            uid = self.uid or str(self.read_auth().get("uid") or "") or self.stable_device_uid()
        body = {"phone_type": PHONE_TYPE, "uid": uid}
        j = self._post_raw("/Authentication/Device/signIn", body, with_token=False)
        data = (j or {}).get("data") or {}
        err = ""
        if not (j.get("code") == 200 and data.get("token")):
            err = f'{j.get("code")}:{j.get("msg")}'
            # 没注册过 -> 注册一次
            j2 = self._post_raw("/Authentication/Device/signUp", body, with_token=False)
            data = (j2 or {}).get("data") or {}
            if not data.get("token"):
                # 可能已在别处注册成功 / 注册被限流：等 2 秒再用同一 uid 登录（不换 uid）
                time.sleep(2.0)
                j3 = self._post_raw("/Authentication/Device/signIn", body, with_token=False)
                data = (j3 or {}).get("data") or {}
                j = j3 or j2
            else:
                j = j2
        if not data.get("token"):
            raise RuntimeError(f'设备登录失败: {json.dumps(j, ensure_ascii=False)[:300]}')
        self.uid = uid
        self.token = data["token"]
        self.app_user_id = str(data.get("app_user_id") or "")
        self.save_auth()
        return {"uid": self.uid, "app_user_id": self.app_user_id, "token": self.token}

    def save_auth(self, path: str = ""):
        payload = json.dumps({"uid": self.uid, "app_user_id": self.app_user_id, "token": self.token},
                             ensure_ascii=False, indent=2)
        paths = [path] if path else _auth_paths()
        for pth in paths:
            try:
                with open(pth, "w", encoding="utf-8") as f:
                    f.write(payload)
                if not path:
                    break  # 写成功一个就够
            except Exception:
                continue

    @classmethod
    def load(cls, path: str = "", **kw):
        """读本地缓存的登录态；没有则用固定的设备号登录（同一设备不会重复注册）。"""
        auth = {}
        if path:
            try:
                if os.path.exists(path):
                    auth = json.load(open(path, encoding="utf-8"))
            except Exception:
                auth = {}
        else:
            auth = cls.read_auth()
        api = cls(token=auth.get("token", ""), uid=str(auth.get("uid", "") or ""),
                  app_user_id=str(auth.get("app_user_id", "")), **kw)
        if not api.token or not api.uid:
            api.login(api.uid)
        return api

    # ---------- 业务调用 ----------
    def call(self, path: str, data=None, auto_reauth: bool = True):
        j = self._post_raw(path, data)
        # 登录态失效（code 401 / 请先登录）-> 用同一设备号重新 signIn 再试一次
        if auto_reauth and isinstance(j, dict) and (j.get("code") == 401 or "请先登录" in str(j.get("msg", ""))):
            try:
                self.login(self.uid)
                j = self._post_raw(path, data)
            except Exception:
                pass
        return j

    # ---------- 视频接口封装 ----------
    def category_list(self, pid: int = 1):
        return self.call("/Index/CategoryList", {"pid": pid})

    def search(self, keywords: str, page: int = 1, page_size: int = 20):
        body = {"keywords": keywords, "area": "", "year": "", "column": "", "sort": "",
                "lang": "", "class": "", "page": page, "pageSize": page_size}
        return self.call("/Search/GetConditionList", body)

    def vod_info(self, vod_id):
        return self.call("/Resource/GetVodInfo", {"vod_id": str(vod_id)})

    def playlist(self, vod_id, page: int = 1, page_size: int = 4000):
        return self.call("/Resource/GetOnePlayList",
                         {"vod_id": str(vod_id), "pageSize": page_size, "page": page})

    def vurl_detail(self, vurl_id):
        return self.call("/Resource/vurlDetail", {"vurl_id": int(vurl_id)})

    def play_urls(self, vod_id, resolution: str = "", all_episodes: bool = False):
        """完整链路：GetOnePlayList -> vurlDetail，返回 [{name,resolution,m3u8,...}]。"""
        pl = self.playlist(vod_id)
        urls = (pl.get("data") or {}).get("urls") or []
        out = []
        if not urls:
            return out, pl
        want = re.sub(r"\D", "", str(resolution)) if resolution else ""
        for u in urls:
            d = self.vurl_detail(u.get("vurl_id"))
            for item in (d.get("data") or []):
                res = item.get("resolution") or u.get("resolution")
                if want and re.sub(r"\D", "", str(res)) != want:
                    continue
                out.append({
                    "episode": u.get("name"),
                    "resolution": res,
                    "quality": item.get("name"),
                    "m3u8": item.get("url"),
                    "segment_index_url": item.get("segment_index_url"),
                    "resource_key": item.get("resource_key"),
                    "app_user_id": self.app_user_id,
                })
            if not all_episodes:
                break  # 默认只取第一条线路，避免刷接口；需要全部请用 --all-episodes
        return out, pl




# --------------------------------------------------------------------------
# TVBox / AVBox / 影视壳 "py 爬虫" 入口
#   AVBox 导入 .py 后会找 class Spider，并调用：
#     init(extend) / homeContent(filter) / homeVideoContent()
#     categoryContent(tid, pg, filter, extend) / detailContent(ids)
#     searchContent(key, quick, pg) / playerContent(flag, id, vipFlags)
# --------------------------------------------------------------------------
try:  # 壳子运行时注入的基类；本地/其它环境没有就用空类兜底
    from base.spider import Spider as _BaseSpider  # type: ignore
except Exception:  # pragma: no cover
    class _BaseSpider(object):
        pass

import math as _math
import re as _re

_EMOJI_RE = _re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3]+.*$"
)


_ONLY_EMOJI_RE = _re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3\u2190-\u21FF\u2300-\u23FF]"
)


def _clean_name(name):
    name = str(name or "").strip()
    return _EMOJI_RE.sub("", name).strip() or name


def _strip_emoji(text):
    """只删除图标/emoji 字符本身，保留其后的文字（如 '🔥 推荐' -> '推荐'）。"""
    return _re.sub(r"\s{2,}", " ", _ONLY_EMOJI_RE.sub("", str(text or ""))).strip()


def _fix_pic(url):
    """把已失效/被墙的图片域名换成可用的官方 CDN（实测 200）。
      images.jjawa.com/admin/xxx        -> img.ms39pn.com/cdn-cgi/image/quality=80,height=261/admin/xxx
      images.67c6c7a.com/upload/xxx     -> img2.ms39pn.com/upload/xxx
      images.jjawa.com/upload/xxx       -> img2.ms39pn.com/upload/xxx
    """
    u = str(url or "").strip()
    if not u:
        return ""
    if u.startswith("//"):
        u = "https:" + u
    if u.startswith("http://"):
        u = "https://" + u[len("http://"):]
    if "images.jjawa.com/" in u:
        rest = u.split("images.jjawa.com/", 1)[1]
        if rest.startswith("admin/"):
            return "https://img.ms39pn.com/cdn-cgi/image/quality=80,height=261/" + rest
        return "https://img2.ms39pn.com/" + rest
    if "images.67c6c7a.com/" in u:
        rest = u.split("images.67c6c7a.com/", 1)[1]
        return "https://img2.ms39pn.com/" + rest
    return u


def _video_from_item(it):
    """把接口里的影片条目映射成 TVBox 的 vod 结构。"""
    if not isinstance(it, dict):
        return None
    vid = it.get("vod_id")
    if vid in (None, ""):
        return None
    name = _clean_name(it.get("vod_name") or it.get("c_name") or it.get("vod_title") or "")
    pic = _fix_pic(it.get("vod_pic") or it.get("c_pic") or it.get("pic") or it.get("vod_picthumb") or "")
    remarks = (it.get("vod_continu") or it.get("new_continue") or it.get("vod_remarks")
               or it.get("vod_title") or "")
    year = str(it.get("vod_year") or (it.get("vod_filmtime") or "")[:4] or "")
    return {
        "vod_id": str(vid),
        "vod_name": name,
        "vod_pic": pic,
        "vod_remarks": str(remarks),
        "vod_year": year,
        "vod_area": str(it.get("vod_area") or ""),
        "vod_actor": str(it.get("vod_actor") or ""),
        "vod_director": str(it.get("vod_directed") or it.get("vod_directed") or it.get("vod_director") or ""),
        "vod_content": str(it.get("vod_use_content") or it.get("vod_content") or ""),
        "vod_score": str(it.get("vod_scroe") or it.get("vod_douban_score") or ""),
    }


class Spider(_BaseSpider):
    """瓜子影视 - TVBox/AVBox py 源。"""

    def __init__(self, *args, **kwargs):
        try:
            super().__init__(*args, **kwargs)
        except Exception:
            pass

    # ---------- 壳子生命周期 ----------
    def init(self, extend=""):
        self.name = "瓜子影视"
        try:
            self.api = GuaziApi.load(timeout=8.0, retries=2)
        except Exception as e:
            self.api = None
            self.last_error = str(e)

    def getName(self):
        return self.name

    def isVideoFormat(self, url):
        return any(str(url or "").lower().split("?")[0].endswith(x)
                   for x in (".m3u8", ".mp4", ".mpd", ".flv", ".mkv"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def localProxy(self, param):
        return None

    # ---------- 首页 ----------
    def _home_items(self):
        j = self.api.category_list(1)
        d = (j or {}).get("data") or {}
        vods, seen = [], set()
        for grp in d.get("list") or []:
            for it in grp.get("list") or []:
                v = _video_from_item(it)
                if v and v["vod_id"] not in seen:
                    seen.add(v["vod_id"])
                    vods.append(v)
        return vods, d

    def homeContent(self, filter=False):
        classes, seen = [], set()

        def add(tid, name):
            name = _strip_emoji(name)
            if tid not in seen and name:
                seen.add(tid)
                classes.append({"type_id": tid, "type_name": name})

        add("home", "推荐")
        try:
            ip = (self.api.call("/Index/indexPid", {}) or {}).get("data") or []
            for x in ip:
                if isinstance(x, dict) and x.get("type") == "video" and x.get("pid"):
                    add("pid_%s" % x["pid"], x.get("name") or "")
        except Exception:
            pass
        try:
            _, d = self._home_items()
            for grp in d.get("list") or []:
                if grp.get("show_id"):
                    add("show_%s_%s" % (grp["show_id"], grp.get("show_pid") or grp.get("pid") or ""),
                        grp.get("type") or "")
        except Exception:
            pass
        res = {"class": classes, "filters": {}}
        if not filter:
            res["list"] = self._safe_home_list()
        return res

    def _safe_home_list(self):
        try:
            vods, _ = self._home_items()
            return vods
        except Exception:
            return []

    def homeVideoContent(self):
        return {"list": self._safe_home_list()}

    # ---------- 分类 ----------
    def _category_from_groups(self, pid, pg=1, page_size=20):
        """用 CategoryList(pid) 的分组内容拼出分类列表（漫剧等分类走这里）。"""
        vods, seen = [], set()
        try:
            c = self.api.category_list(pid)
            for grp in ((c or {}).get("data") or {}).get("list") or []:
                for it in grp.get("list") or []:
                    v = _video_from_item(it)
                    if v and v["vod_id"] not in seen:
                        seen.add(v["vod_id"])
                        vods.append(v)
        except Exception:
            pass
        return {"list": vods if int(pg or 1) == 1 else [], "page": 1,
                "pagecount": 1, "limit": len(vods) or page_size, "total": len(vods)}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        extend = extend if isinstance(extend, dict) else {}
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        page_size = 20
        vods, total = [], 0
        try:
            tid = str(tid)
            if tid == "home":
                vods, _ = self._home_items()
                # 推荐页没有分页：只在第 1 页返回
                if pg > 1:
                    vods = []
                total = len(vods)
                return {"list": vods[:page_size] if pg == 1 else [], "page": 1,
                        "pagecount": 1, "limit": page_size, "total": total}
            if tid.startswith("show_"):
                parts = tid.split("_")
                show_id = parts[1] if len(parts) > 1 else ""
                show_pid = parts[2] if len(parts) > 2 else ""
                j = self.api.call("/Category/GetModuleList",
                                  {"show_id": show_id, "show_pid": show_pid, "page": pg, "pageSize": page_size})
            else:
                pid = tid[4:] if tid.startswith("pid_") else tid
                j = self.api.call("/Category/GetChoiceList",
                                  {"pid": pid, "page": pg, "pageSize": page_size})
                d = (j or {}).get("data") or {}
                # 漫剧(62344) 这类分类 GetChoiceList 返回空，内容在 CategoryList(pid) 的分组里
                if not (d.get("list") or []) and not int(d.get("total") or 0):
                    return self._category_from_groups(pid, pg, page_size)
            d = (j or {}).get("data") or {}
            lst = d.get("list") or []
            total = int(d.get("total") or len(lst) or 0)
            try:
                page_size = int(d.get("pageSize") or page_size)
            except Exception:
                pass
            for it in lst:
                v = _video_from_item(it)
                if v:
                    vods.append(v)
        except Exception:
            pass
        pagecount = max(1, _math.ceil(total / page_size)) if total else 1
        return {"list": vods, "page": pg, "pagecount": pagecount,
                "limit": page_size, "total": total or len(vods)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vod_id = str(ids[0]) if ids else ""
        else:
            vod_id = str(ids or "")
        try:
            j = self.api.vod_info(vod_id)
            vi = ((j or {}).get("data") or {}).get("vodInfo") or {}
            if not vi:
                return {"list": []}
            vod = {
                "vod_id": str(vi.get("vod_id") or vod_id),
                "vod_name": _clean_name(vi.get("vod_name") or ""),
                "vod_pic": _fix_pic(vi.get("pic") or vi.get("vod_pic") or vi.get("pre_video_pic") or ""),
                "vod_year": str(vi.get("vod_year") or ""),
                "vod_area": str(vi.get("vod_area") or ""),
                "vod_actor": str(vi.get("vod_actor") or ""),
                "vod_director": str(vi.get("vod_director") or ""),
                "vod_remarks": str(vi.get("vod_continu") or vi.get("vod_title") or ""),
                "vod_content": str(vi.get("vod_use_content") or ""),
                "vod_score": str(vi.get("vod_scroe") or ""),
                "type_name": " / ".join(vi.get("videoTag") or []) if isinstance(vi.get("videoTag"), list) else str(vi.get("videoTag") or ""),
            }
            # 播放列表：GetOnePlayList -> 每集一个 vurl_id
            pl = self.api.playlist(vod_id, page=1, page_size=4000)
            urls = ((pl or {}).get("data") or {}).get("urls") or []
            eps = []
            for idx, u in enumerate(urls):
                vid = u.get("vurl_id")
                if vid in (None, ""):
                    continue
                ep_name = str(u.get("name") or ("第%d集" % (idx + 1))).replace("$", " ").replace("#", " ")
                eps.append("%s$vurl:%s" % (ep_name, vid))
            if eps:
                vod["vod_play_from"] = "瓜子影视"
                vod["vod_play_url"] = "#".join(eps)
            else:
                vod["vod_play_from"] = ""
                vod["vod_play_url"] = ""
            return {"list": [vod]}
        except Exception as e:
            return {"list": [], "msg": "详情获取失败: %s" % e}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        vods, total = [], 0
        try:
            j = self.api.search(str(key or ""), page=pg, page_size=20)
            d = (j or {}).get("data") or {}
            lst = d.get("list") or []
            total = int(d.get("total") or len(lst) or 0)
            for it in lst:
                v = _video_from_item(it)
                if v:
                    # 搜索里的 vod_name 是正名，vod_title 是当前集标题
                    if it.get("vod_name"):
                        v["vod_name"] = _clean_name(it.get("vod_name"))
                    if it.get("new_continue"):
                        v["vod_remarks"] = str(it.get("new_continue"))
                    vods.append(v)
        except Exception:
            pass
        pagecount = max(1, _math.ceil(total / 20)) if total else 1
        return {"list": vods, "page": pg, "pagecount": pagecount, "limit": 20, "total": total or len(vods)}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        try:
            sid = str(id or "")
            vurl_id = sid.split("vurl:", 1)[1] if "vurl:" in sid else sid
            vurl_id = int(_re.sub(r"\D", "", vurl_id))
            j = self.api.vurl_detail(vurl_id)
            data = (j or {}).get("data") or []
            if not data:
                return {"parse": 0, "url": "", "msg": "未取到播放地址"}
            # 选清晰度最高的那一条（1080 > 720 > ...）
            def _res(x):
                return int(_re.sub(r"\D", "", str(x.get("resolution") or "0")) or 0)
            best = sorted(data, key=_res, reverse=True)[0]
            url = best.get("url") or ""
            # 注意：千万不要带 Referer，带上会被 CDN 302 到失效占位页；只用 App UA 即可
            headers = {
                "User-Agent": PLAYER_UA,
                "Accept": "*/*",
            }
            return {"parse": 0, "jx": 0, "url": url, "header": headers,
                    "flag": flag or "瓜子影视", "format": "application/vnd.apple.mpegurl"}
        except Exception as e:
            return {"parse": 0, "url": "", "msg": "播放地址获取失败: %s" % e}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def _print(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def cmd_info(args):
    cfg = fetch_site_config(args.domain, args.platform)
    urls = resolve_download_urls(cfg)
    print(f"[站源] 域名     : {cfg['_domain']}")
    print(f"[配置地址]      : {cfg['_config_url']}")
    print(f"[品牌]          : {cfg.get('brand')}")
    print(f"[接口站源]      : {API_HOST}   (备用: {', '.join(API_HOSTS[1:])})")
    print(f"[APK 渠道]      : {cfg.get('loadSource')}")
    print(f"[CDN1]          : {', '.join(cdn_list(cfg))}")
    print(f"[PC 下载 CDN]   : {cfg.get('pccdn')}")
    print(f"[SEO 标题]      : {cfg.get('seoTitle')}")
    print(f"[联系方式]      : QQ群 {cfg.get('qqgroup')} / TG {cfg.get('tgUsername')} / 邮箱 {cfg.get('email')}")
    print("[APK 直链]")
    for u in urls["apk"]:
        print("  " + u)
    for k in ("windows", "macos"):
        for u in urls[k]:
            print(f"[{k}] {u}")
    if args.raw:
        print(json.dumps({k: v for k, v in cfg.items() if not k.startswith("_")}, ensure_ascii=False, indent=2))


def cmd_mirrors(args):
    rows = []
    for d in MIRRORS:
        try:
            cfg = fetch_site_config(d, timeout=args.timeout)
            ch = os.path.basename(cfg.get("loadSource") or "").replace("guaziyingshi_", "").replace(".apk", "")
            rows.append((d, ch or MIRRORS[d], cfg.get("loadSource")))
            print(f"[OK]   {d:<16} {ch:<10} {cfg.get('loadSource')}")
        except Exception as e:  # noqa
            print(f"[FAIL] {d:<16} {type(e).__name__}: {e}")
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))


def cmd_resolve(args):
    cfg = fetch_site_config(args.domain, args.platform)
    for u in resolve_download_urls(cfg)["apk"]:
        print(u)


def cmd_download(args):
    cfg = fetch_site_config(args.domain, args.platform)
    urls = resolve_download_urls(cfg)["apk"]
    if not urls:
        sys.exit("该域名配置里没有 APK 下载地址")
    out_name = args.output or urls[0].rsplit("/", 1)[-1]
    if os.path.isdir(out_name):
        out_name = os.path.join(out_name, urls[0].rsplit("/", 1)[-1])
    for u in urls:
        try:
            print(f"尝试: {u}")
            with requests.get(u, headers={"User-Agent": UA_ANDROID}, stream=True, timeout=60) as r:
                r.raise_for_status()
                total = int(r.headers.get("Content-Length") or 0)
                done = 0
                with open(out_name, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
                        done += len(chunk)
                        if total:
                            print(f"\r  {done/1048576:.1f}/{total/1048576:.1f} MB", end="")
                print(f"\n已保存: {out_name}  ({os.path.getsize(out_name)} bytes)")
                return
        except Exception as e:  # noqa
            print(f"  失败: {e}")
    sys.exit("所有 CDN 均下载失败")


def _api_from_args(args):
    if getattr(args, "token", None):
        return GuaziApi(token=args.token, uid=os.environ.get("UID", ""))
    return GuaziApi.load()


def cmd_login(args):
    api = GuaziApi(hosts=args.host or None, timeout=args.timeout)
    info = api.login(uid=args.uid or "")
    print(f"[设备号 uid]   : {info['uid']}")
    print(f"[app_user_id]  : {info['app_user_id']}")
    print(f"[token]        : {info['token'][:60]}...{info['token'][-12:]}")
    print(f"[已保存]       : {AUTH_FILE}")
    me = api.call("/AppUser/showOne", {})
    print(f"[showOne 校验] : code={me.get('code')} msg={me.get('msg')}")
    if me.get("data"):
        print(f"  昵称={me['data'].get('username')} 会员到期={me['data'].get('vip_datetime')}")


def cmd_cat(args):
    api = _api_from_args(args)
    j = api.category_list(args.pid)
    if args.json:
        _print(j)
        return
    print(f"code={j.get('code')} msg={j.get('msg')}")
    d = j.get("data") or {}
    for b in d.get("banner") or []:
        if b.get("vod_id"):
            print(f"[Banner] {b.get('title')} -> vod_id={b.get('vod_id')}")
    for grp in d.get("list") or []:
        print(f"\n== {grp.get('type')} (pid={grp.get('pid')}, 子项 {len(grp.get('list') or [])})")
        for it in (grp.get("list") or []):
            print(f"  vod_id={it.get('vod_id'):<8} {it.get('vod_name') or it.get('c_name') or ''}")


def cmd_search(args):
    api = _api_from_args(args)
    j = api.search(args.keyword, page=args.page)
    if args.json:
        _print(j)
        return
    print(f"code={j.get('code')} msg={j.get('msg')}")
    d = j.get("data") or {}
    lst = d.get("data") or d.get("list") or d.get("vodList") or []
    if isinstance(lst, dict):
        lst = lst.get("data") or []
    for it in lst:
        print(f"  vod_id={it.get('vod_id'):<8} {it.get('vod_name') or it.get('vod_title') or ''}  {it.get('vod_remarks') or ''}")
    if not lst:
        print("  (未解析到列表，原始返回前 500 字：", json.dumps(d, ensure_ascii=False)[:500], ")")


def cmd_detail(args):
    api = _api_from_args(args)
    j = api.vod_info(args.vod_id)
    _print(j if args.json else (j.get("data") or j))


def cmd_playlist(args):
    api = _api_from_args(args)
    j = api.playlist(args.vod_id, page=args.page)
    if args.json:
        _print(j)
        return
    d = j.get("data") or {}
    print(f"code={j.get('code')} 共 {d.get('total_vod_vurl')} 个播放源")
    for u in d.get("urls") or []:
        print(f"  [{u.get('name')}] vurl_id={u.get('vurl_id')} {u.get('resolution')}P  {u.get('url')}")


def cmd_play(args):
    api = _api_from_args(args)
    out, pl = api.play_urls(args.vod_id, resolution=args.resolution or "", all_episodes=args.all_episodes)
    print(f"code={pl.get('code')} 共 {((pl.get('data') or {}).get('total_vod_vurl'))} 个播放源")
    for x in out:
        print(f"\n[{x['quality']} {x['resolution']}P] 线路={x['episode']}  app_user_id={x['app_user_id']}")
        print(x["m3u8"])
    if out:
        print(f"\n提示：播放器请把 User-Agent 设为 {PLAYER_UA}（或 okhttp/4.12.0），否则 CDN 会 302 到失效页。")
    if not out:
        print("未取到播放地址:", json.dumps(pl, ensure_ascii=False)[:300])


def cmd_doctor(args):
    """在当前网络环境逐项体检：DNS、各接口主机、CDN 播放地址 UA 规则。"""
    import socket
    print("== 1) DNS 解析 ==")
    for base in API_HOSTS:
        host = base.split("//", 1)[1].split("/", 1)[0]
        try:
            infos = socket.getaddrinfo(host, 443 if base.startswith("https") else 80, proto=socket.IPPROTO_TCP)
            ips = sorted({i[4][0] for i in infos})
            print(f"  {host:<22} -> {', '.join(ips[:6])}")
        except Exception as e:
            print(f"  {host:<22} -> DNS 失败: {e}")
    print("\n== 2) 接口主机连通性 (POST /Index/CategoryList) ==")
    ok = []
    h = {"content-type": "application/json", "app-ver": APP_VER, "api-ver": API_VER, "code": APP_CODE}
    for base in API_HOSTS:
        t0 = time.time()
        try:
            r = requests.post(base + "/Index/CategoryList", json={"pid": 1}, headers=h, timeout=args.timeout)
            j = r.json()
            good = j.get("code") == 200
            print(f"  {'OK ' if good else 'BAD'} {base:<34} http={r.status_code} code={j.get('code')} {time.time()-t0:.2f}s")
            if good:
                ok.append(base)
        except Exception as e:
            print(f"  BAD {base:<34} {type(e).__name__}: {str(e)[:60]}")
    print("\n== 3) 设备登录与取流 ==")
    if ok:
        api = GuaziApi(hosts=ok, timeout=args.timeout)
        try:
            info = api.login()
            print(f"  login OK uid={info['uid']} app_user_id={info['app_user_id']}")
            out, pl = api.play_urls("162561")
            if out:
                u = out[0]["m3u8"]
                r2 = requests.get(u, headers={"User-Agent": PLAYER_UA}, timeout=args.timeout)
                ok_m3u8 = r2.status_code == 200 and "#EXTM3U" in r2.text[:50]
                print(f"  m3u8 抓取({'OK' if ok_m3u8 else 'BAD'}) http={r2.status_code} bytes={len(r2.content)}")
                if not ok_m3u8:
                    print(f"  (若用浏览器 UA 会 302 到失效域名：{r2.headers.get('location')})")
            else:
                print("  未取到播放地址:", json.dumps(pl, ensure_ascii=False)[:200])
        except Exception as e:
            print("  登录/取流失败:", type(e).__name__, str(e)[:120])
    else:
        print("  所有接口主机都不可达：请检查手机网络 / 关闭或切换 VPN / 换 Wi-Fi 再试")
    print("\n结论：若上面全 OK，说明脚本侧可用，问题在使用它的 App/播放器（需允许联网、播放器 UA 设为 Dart/3.11 或 okhttp/4.12.0）")


def cmd_api(args):
    api = _api_from_args(args)
    data = json.loads(args.data) if args.data else {}
    res = api.call(args.path, data)
    _print(res)


def main():
    p = argparse.ArgumentParser(description="瓜子影视(gz.app) 站源解析 / App 视频接口客户端")
    sub = p.add_subparsers(dest="cmd")

    p_info = sub.add_parser("info", help="解析并打印某个官网域名的配置（默认 gz.app）")
    p_info.add_argument("--domain", default="gz.app")
    p_info.add_argument("--platform", default="android", choices=["android", "ios"])
    p_info.add_argument("--raw", action="store_true", help="输出完整解密 JSON")
    p_info.set_defaults(func=cmd_info)

    p_m = sub.add_parser("mirrors", help="批量探测已知镜像域名")
    p_m.add_argument("--timeout", type=float, default=10.0)
    p_m.add_argument("--json", action="store_true")
    p_m.set_defaults(func=cmd_mirrors)

    p_r = sub.add_parser("resolve", help="只输出 APK 直链")
    p_r.add_argument("--domain", default="gz.app")
    p_r.add_argument("--platform", default="android")
    p_r.set_defaults(func=cmd_resolve)

    p_d = sub.add_parser("download", help="下载当前渠道的 APK")
    p_d.add_argument("--domain", default="gz.app")
    p_d.add_argument("--platform", default="android")
    p_d.add_argument("-o", "--output", default=None)
    p_d.set_defaults(func=cmd_download)

    p_l = sub.add_parser("login", help="生成随机设备号并登录，保存本地登录态")
    p_l.add_argument("--uid", default=None, help="指定 16 位十六进制设备号（默认随机）")
    p_l.add_argument("--host", action="append", default=None, help="自定义接口主机（可多次）")
    p_l.add_argument("--timeout", type=float, default=15.0)
    p_l.set_defaults(func=cmd_login)

    p_c = sub.add_parser("cat", help="分类/推荐列表（默认 pid=1 热门推荐）")
    p_c.add_argument("--pid", type=int, default=1)
    p_c.add_argument("--json", action="store_true")
    p_c.add_argument("--token", default=None)
    p_c.set_defaults(func=cmd_cat)

    p_s = sub.add_parser("search", help="按关键词搜索")
    p_s.add_argument("keyword")
    p_s.add_argument("--page", type=int, default=1)
    p_s.add_argument("--json", action="store_true")
    p_s.add_argument("--token", default=None)
    p_s.set_defaults(func=cmd_search)

    p_dt = sub.add_parser("detail", help="影片详情")
    p_dt.add_argument("vod_id")
    p_dt.add_argument("--json", action="store_true")
    p_dt.add_argument("--token", default=None)
    p_dt.set_defaults(func=cmd_detail)

    p_pl = sub.add_parser("playlist", help="播放列表（vurl_id + 清晰度）")
    p_pl.add_argument("vod_id")
    p_pl.add_argument("--page", type=int, default=1)
    p_pl.add_argument("--json", action="store_true")
    p_pl.add_argument("--token", default=None)
    p_pl.set_defaults(func=cmd_playlist)

    p_p = sub.add_parser("play", help="一步拿最终 m3u8 播放直链")
    p_p.add_argument("vod_id")
    p_p.add_argument("--resolution", default=None, help="只取指定清晰度，如 1080 / 720")
    p_p.add_argument("--all-episodes", action="store_true", help="遍历所有线路/剧集（默认只取第 1 条线路）")
    p_p.add_argument("--token", default=None)
    p_p.set_defaults(func=cmd_play)

    p_a = sub.add_parser("api", help=f"调用任意 App 接口（基地址 {API_HOST}）")
    p_a.add_argument("path", help="例如 Resource/GetVodInfo")
    p_a.add_argument("--data", default=None, help="POST 的 JSON 字符串")
    p_a.add_argument("--token", default=None)
    p_a.set_defaults(func=cmd_api)

    p_doc = sub.add_parser("doctor", help="当前网络环境体检：DNS/接口主机/登录/取 m3u8")
    p_doc.add_argument("--timeout", type=float, default=8.0)
    p_doc.set_defaults(func=cmd_doctor)

    p_e = sub.add_parser("endpoints", help="列出已知全部接口路径")
    p_e.set_defaults(func=lambda a: print("\n".join(ENDPOINTS)))

    args = p.parse_args()
    if not getattr(args, "cmd", None):
        p.print_help()
        return
    try:
        args.func(args)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
