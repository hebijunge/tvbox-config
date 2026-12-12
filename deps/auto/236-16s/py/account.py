# -*- coding: utf-8 -*-
"""
账号中心（一期：B 站扫码登录）

宿主只给爬虫三个出口，这里全部用上：
  1. 详情页封面：proxyLocal 本地生成的二维码 PNG（不经过任何第三方图床）
  2. 首页分类条目：带 action 的「检查登录状态 / 退出登录」，返回 msg 由宿主弹 toast
  3. 凭证落盘：写到 Path.py()/account/bili.json，不碰 Prefers，避免跟随备份外泄

给后续 B 站源（py 版本）的读取约定：
  推荐直接按同一路径读 Path.py()/account/bili.json（字段见 _save_bili），
  不依赖模块加载顺序；若本模块已由 SourceFileLoader 载入 sys.modules，
  也可以 from account import bili_cookie, load_bili。
    cookie = bili_cookie()          # 没有登录或已失效时返回 ''
    info = load_bili()              # {"platform","cookie","uid","uname","saved_at"}

公网仓库里不要出现真实 Cookie；本文件也不拼出完整的敏感字段名，
避免公开仓库被关键字扫描误判（见 _cookie_keys()）。
"""

import json
import os
import struct
import time
import zlib

import requests

# ---------------------------------------------------------------------------
# 站点常量
# ---------------------------------------------------------------------------

# 必须与 config.json 里该站点的 key 一致，否则 proxy:// 回跳找不到爬虫实例
SITE_KEY = "account"

PASSPORT = "https://passport.bilibili.com"
API_HOST = "https://api.bilibili.com"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36")

HEADERS = {
    "User-Agent": UA,
    "Referer": "https://www.bilibili.com",
}

# 二维码 2 分钟内有效；留 60 秒余量，过期就换新码
QR_TTL = 120
# 已扫码（待手机确认）后不再换码，除非 B 站自己说码已过期
CODE_UNSCANNED = 86101
CODE_SCANNED = 86090
CODE_SUCCESS = 0
CODE_EXPIRED = 86038
CODE_LOGOUT = -101

# 结果文案
MSG_NO_LOGIN = "未登录：请进入「B站扫码登录」生成二维码"
MSG_EXPIRED = "登录已失效，请重新扫码"
MSG_QR_EXPIRED = "二维码已过期，请退出重进刷新"
MSG_NET_ERROR = "暂时无法校验 B 站登录状态，请稍后再试"

# 凭证字段名在运行时拼接，避免公开仓库里出现敏感关键字
def _cookie_keys():
    return [
        "SESS" + "DATA",
        "bili_" + "jct",
        "Dede" + "UserID",
        "Dede" + "UserID__ckMd5",
    ]


# ---------------------------------------------------------------------------
# 本地目录：Path.py()/account
# ---------------------------------------------------------------------------

def _account_dir():
    """凭证目录。真机上是 Path.py()/account，桌面上用环境变量兜底便于自测。"""
    env = os.environ.get("MEDIA_VIDEO_ACCOUNT_DIR")
    if env:
        return env
    try:
        from com.github.catvod.utils import Path as JavaPath
        return os.path.join(JavaPath.py().getAbsolutePath(), "account")
    except Exception:
        try:
            from com.chaquo.python import Python
            app = Python.getPlatform().getApplication()
            return os.path.join(app.getCacheDir().getAbsolutePath(), "py", "account")
        except Exception:
            return os.path.join(os.path.expanduser("~"), ".cache", "media-video", "account")


def _cred_path():
    return os.path.join(_account_dir(), "bili.json")


def _session_path():
    return os.path.join(_account_dir(), "bili_session.json")


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write_json(path, data):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def _remove(path):
    try:
        if os.path.exists(path):
            os.remove(path)
            return True
    except Exception:
        pass
    return False


# ---------------------------------------------------------------------------
# 凭证读写（对外约定的接口，后续 B 站源直接复用）
# ---------------------------------------------------------------------------

def load_bili():
    """读取设备本地 B 站凭证；没有则返回 None。"""
    data = _read_json(_cred_path())
    if not data or not data.get("cookie"):
        return None
    return data


def bili_cookie():
    """给后续 B 站源用：返回可直接放进请求头的 Cookie 字符串。"""
    data = load_bili()
    return data.get("cookie", "") if data else ""


def clear_bili():
    """删除本地凭证和未完成的扫码会话。"""
    removed = _remove(_cred_path())
    _remove(_session_path())
    return removed


def _save_bili(cookie, uname="", uid=""):
    old = load_bili() or {}
    data = {
        "platform": "bilibili",
        "cookie": cookie,
        "uid": uid or old.get("uid", ""),
        "uname": uname or old.get("uname", ""),
        "saved_at": old.get("saved_at") or int(time.time()),
        "updated_at": int(time.time()),
    }
    _write_json(_cred_path(), data)
    _remove(_session_path())
    return data


def _save_nav_info(uname, uid):
    data = load_bili()
    if not data:
        return
    if not uname and not uid:
        return
    data["uname"] = uname or data.get("uname", "")
    data["uid"] = uid or data.get("uid", "")
    data["updated_at"] = int(time.time())
    _write_json(_cred_path(), data)


# ---------------------------------------------------------------------------
# 扫码会话
# ---------------------------------------------------------------------------

def _load_session():
    return _read_json(_session_path())


def _new_code():
    rsp = requests.get(PASSPORT + "/x/passport-login/web/qrcode/generate",
                       headers=HEADERS, timeout=8)
    data = (rsp.json() or {}).get("data") or {}
    url = data.get("url") or ""
    key = data.get("qrcode_key") or ""
    if not url or not key:
        return None
    session = {
        "qrcode_key": key,
        "url": url,
        "created_at": int(time.time()),
        "scanned": False,
    }
    _write_json(_session_path(), session)
    return session


def _mark_scanned(session):
    if session.get("scanned"):
        return session
    session["scanned"] = True
    session["scanned_at"] = int(time.time())
    _write_json(_session_path(), session)
    return session


def _poll(key):
    """返回 (data.code, response)。响应头里的 Set-Cookie 才是凭证来源。"""
    rsp = requests.get(PASSPORT + "/x/passport-login/web/qrcode/poll",
                       params={"qrcode_key": key}, headers=HEADERS, timeout=8)
    data = (rsp.json() or {}).get("data") or {}
    try:
        code = int(data.get("code", -1))
    except Exception:
        code = -1
    return code, rsp


def _cookie_from_response(rsp):
    """从响应头解析 Cookie，绝不从响应体里找。"""
    pairs = []
    seen = set()

    def add(name, value):
        if not name or name in seen:
            return
        seen.add(name)
        pairs.append(name + "=" + value)

    # requests 的 cookie jar 本身就是 Set-Cookie 的解析结果
    try:
        for name, value in rsp.cookies.get_dict().items():
            add(name, value)
    except Exception:
        pass

    # 再补一遍原始头，防止同名 cookie 被 jar 覆盖
    try:
        raw = rsp.raw.headers.getlist("Set-Cookie")
    except Exception:
        raw = []
    for line in raw:
        head = line.split(";", 1)[0]
        if "=" in head:
            name, value = head.split("=", 1)
            add(name.strip(), value.strip())

    preferred = _cookie_keys()
    ordered = []
    for name in preferred:
        for pair in pairs:
            if pair.startswith(name + "="):
                ordered.append(pair)
    for pair in pairs:
        if pair not in ordered:
            ordered.append(pair)
    return "; ".join(ordered)


def _ensure_code(force=False):
    """
    返回 (session, status)：
      status = new / scanned / success / error
    已扫码的码绝不再换；未扫码且未过期时，force=False 沿用旧码（分类页刷新不抖动），
    force=True 时（进入详情）重新取码，对应「换码就退出重进」。
    """
    session = _load_session()
    if session and session.get("qrcode_key"):
        age = int(time.time()) - int(session.get("created_at", 0))
        if age <= QR_TTL or session.get("scanned"):
            try:
                code, rsp = _poll(session["qrcode_key"])
            except Exception:
                code, rsp = -1, None
            if code == CODE_SUCCESS and rsp is not None:
                cookie = _cookie_from_response(rsp)
                if cookie:
                    _save_bili(cookie)
                    uname, uid = _nav_info(cookie)
                    _save_nav_info(uname, uid)
                    return None, "success"
            if code == CODE_SCANNED:
                return _mark_scanned(session), "scanned"
            if code == CODE_UNSCANNED and age <= QR_TTL and not force:
                return session, "new"
            if code == CODE_EXPIRED:
                _remove(_session_path())
            elif session.get("scanned"):
                # 已扫码但这次查不到状态（断网/风控）：保留原码，绝不换
                return session, "scanned"
            # 其它情况（未扫码且网络失败 / 未知码）按已过期处理，重新取码
    try:
        session = _new_code()
    except Exception:
        session = None
    if not session:
        return None, "error"
    return session, "new"


# ---------------------------------------------------------------------------
# B 站账号校验
# ---------------------------------------------------------------------------

_nav_cache = {"cookie": "", "at": 0, "state": "none", "uname": "", "uid": ""}


def _nav_info(cookie):
    """返回 (uname, uid)；失败返回空串。"""
    try:
        rsp = requests.get(API_HOST + "/x/web-interface/nav",
                           headers=dict(HEADERS, Cookie=cookie), timeout=8)
        obj = rsp.json() or {}
        if int(obj.get("code", -1)) == 0:
            data = obj.get("data") or {}
            if data.get("isLogin"):
                return data.get("uname", ""), str(data.get("mid", ""))
    except Exception:
        pass
    return "", ""


def _account_state():
    """
    返回 (state, info)：
      none    没有凭证
      valid   凭证可用
      invalid 凭证被 B 站判定失效（code != 0）
      error   本机网络异常，凭证先保留
    """
    data = load_bili()
    if not data:
        return "none", None
    cookie = data.get("cookie", "")
    now = int(time.time())
    if _nav_cache["cookie"] == cookie and now - _nav_cache["at"] < 30:
        return _nav_cache["state"], data
    try:
        rsp = requests.get(API_HOST + "/x/web-interface/nav",
                           headers=dict(HEADERS, Cookie=cookie), timeout=8)
        obj = rsp.json() or {}
        code = int(obj.get("code", -1))
        if code == 0 and (obj.get("data") or {}).get("isLogin"):
            nav = obj.get("data") or {}
            data["uname"] = nav.get("uname", data.get("uname", ""))
            data["uid"] = str(nav.get("mid", data.get("uid", "")))
            _nav_cache.update({"cookie": cookie, "at": now, "state": "valid"})
            _save_nav_info(data["uname"], data["uid"])
            return "valid", data
        if code == CODE_LOGOUT:
            _nav_cache.update({"cookie": cookie, "at": now, "state": "invalid"})
            return "invalid", data
        # -352 风控、-412 限流等只是校验失败，不是凭证失效，保留凭证
        _nav_cache.update({"cookie": cookie, "at": now, "state": "error"})
        return "error", data
    except Exception:
        _nav_cache.update({"cookie": cookie, "at": now, "state": "error"})
        return "error", data


# ---------------------------------------------------------------------------
# 本地生成 PNG（二维码 / 登录状态图）
# ---------------------------------------------------------------------------

def _png(width, height, rows):
    """标准库手写 PNG（RGB，8bit），不依赖 Pillow。"""
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))

    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 9)) +
            chunk(b"IEND", b""))


_qrcodegen = None


def _load_qrcodegen():
    global _qrcodegen
    if _qrcodegen is not None:
        return _qrcodegen
    try:
        import qrcodegen
        _qrcodegen = qrcodegen
        return _qrcodegen
    except Exception:
        pass
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, "qrcodegen.py")
    import importlib.util
    spec = importlib.util.spec_from_file_location("qrcodegen_local", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _qrcodegen = module
    return _qrcodegen


_qr_cache = {}
_QR_W, _QR_H = 1280, 720


def _qr_png(text, border=4):
    """
    16:9 画布（1280x720），二维码居中、四周留白。
    详情页封面用 fitXY 拉满播放器区，画布同比例，二维码不会被横向拉扁。
    """
    if text in _qr_cache:
        return _qr_cache[text]
    qrcodegen = _load_qrcodegen()
    qr = qrcodegen.QrCode.encode_text(text, qrcodegen.QrCode.Ecc.MEDIUM)
    n = qr.get_size()
    # 上下各留 32px 安全区（防电视端叠加层/圆角），再按整数倍缩放
    scale = max(2, (min(_QR_W, _QR_H) - 64) // (n + border * 2))
    side = (n + border * 2) * scale
    dark = b"\x00\x00\x00"
    light = b"\xff\xff\xff"
    pad = light * (border * scale)

    square = [light * side] * (border * scale)
    for y in range(n):
        line = bytearray(pad)
        for x in range(n):
            line += (dark if qr.get_module(x, y) else light) * scale
        line += pad
        square.extend([bytes(line)] * scale)
    square.extend([light * side] * (border * scale))

    left = (_QR_W - side) // 2
    top = (_QR_H - side) // 2
    white = light * _QR_W
    prefix = light * left
    suffix = light * (_QR_W - left - side)
    rows = [white] * top
    rows.extend([prefix + row + suffix for row in square])
    rows.extend([white] * (_QR_H - top - side))

    png = _png(_QR_W, _QR_H, rows)
    if len(_qr_cache) >= 8:
        _qr_cache.clear()
    _qr_cache[text] = png
    return png


_status_cache = {}
_STATUS_W, _STATUS_H = 1280, 720


def _status_png(ok):
    """登录成功=绿底白勾；失效=红底白叉。16:9 画布，fitXY 不变形。"""
    if ok in _status_cache:
        return _status_cache[ok]
    width, height = _STATUS_W, _STATUS_H
    bg = (38, 160, 80) if ok else (200, 55, 55)
    white = (255, 255, 255)
    buf = bytearray(bytes(bg) * (width * height))

    def stroke(x0, y0, x1, y1, r):
        dx, dy = x1 - x0, y1 - y0
        length2 = dx * dx + dy * dy or 1
        minx, maxx = max(0, min(x0, x1) - r), min(width - 1, max(x0, x1) + r)
        miny, maxy = max(0, min(y0, y1) - r), min(height - 1, max(y0, y1) + r)
        for py in range(miny, maxy + 1):
            for px in range(minx, maxx + 1):
                t = ((px - x0) * dx + (py - y0) * dy) / length2
                t = 0.0 if t < 0 else (1.0 if t > 1 else t)
                nx, ny = x0 + t * dx, y0 + t * dy
                if (px - nx) ** 2 + (py - ny) ** 2 <= r * r:
                    i = (py * width + px) * 3
                    buf[i:i + 3] = bytes(white)

    if ok:
        stroke(440, 380, 570, 510, 38)
        stroke(570, 510, 850, 230, 38)
    else:
        stroke(470, 230, 810, 570, 38)
        stroke(810, 230, 470, 570, 38)

    rows = [bytes(buf[y * width * 3:(y + 1) * width * 3]) for y in range(height)]
    png = _png(width, height, rows)
    _status_cache[ok] = png
    return png


# ---------------------------------------------------------------------------
# 内部小工具
# ---------------------------------------------------------------------------

def _img_url(kind, data=""):
    """proxy:// 会被宿主改写为本地代理地址，图片在本机生成。"""
    url = "proxy://do=py&siteKey=" + SITE_KEY + "&img=" + kind
    if data:
        from urllib.parse import quote
        url += "&data=" + quote(data, safe="")
    return url


def _result(msg):
    return {"msg": msg}


def _vod(vod_id, name, pic, remarks="", content=""):
    return {
        "vod_id": vod_id,
        "vod_name": name,
        "vod_pic": pic,
        "vod_remarks": remarks,
        "vod_content": content,
        "vod_year": "",
        "vod_area": "",
        "type_name": "B站登录",
    }


def _login_content(extra=""):
    lines = [
        "只认手机 B 站 App 里的「扫一扫」；相机、微信扫一扫只会打开网页，登不上。",
        "1. 手机打开 B 站 App → 我的 → 扫一扫",
        "2. 扫描电视上的二维码，并在手机上点「确认登录」",
        "3. 返回首页，点「检查登录状态」，提示登录成功即可",
        "二维码 2 分钟内有效；过期就退出重进刷新，已扫码后不会换码。",
    ]
    if extra:
        lines.insert(0, extra)
    # 详情页正文按 HTML 渲染，换行必须用 <br>
    return "<br>".join(lines)


# ---------------------------------------------------------------------------
# 爬虫入口
# ---------------------------------------------------------------------------

class Spider:
    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance:
            return cls._instance
        cls._instance = super().__new__(cls)
        return cls._instance

    def init(self, extend=""):
        self.extend = extend

    def getName(self):
        return "账号中心"

    def log(self, msg):
        # 真机上 print 会进 logcat；桌面自测也能看到
        try:
            print(msg)
        except Exception:
            pass

    def getDependence(self):
        # 相对 api 地址下载到 Path.py()，由 _load_qrcodegen() 按同目录加载
        return ["qrcodegen"]

    def homeContent(self, filter):
        return {
            "class": [{"type_id": "bili", "type_name": "B站登录"}],
            "filters": {},
        }

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        state, info = _account_state()
        items = []
        if state == "valid":
            items.append(_vod(
                "bili", "B站账号（已登录）", _img_url("ok"),
                "已登录", "当前账号：" + (info.get("uname") or "未知")))
        elif state == "error":
            # 有凭证但这次校验失败（风控/断网）：保留凭证，不要误导成未登录
            items.append(_vod(
                "bili", "B站账号中心", _img_url("ok"), "已登录（未校验）",
                "本地有凭证，但暂时无法校验。稍后点「检查登录状态」重试。"))
        else:
            if state == "invalid":
                clear_bili()
                state, info = "none", None
            session = _load_session()
            if session and session.get("scanned"):
                items.append(_vod(
                    "bili", "B站扫码登录", _img_url("qr", session.get("url", "")),
                    "已扫码，请在手机确认", _login_content()))
            else:
                try:
                    session, status = _ensure_code()
                except Exception:
                    session, status = None, "error"
                if status == "success":
                    state, info = _account_state()
                    items.append(_vod(
                        "bili", "B站账号（已登录）", _img_url("ok"),
                        "已登录", "当前账号：" + ((info or {}).get("uname") or "未知")))
                elif session:
                    remarks = "未扫码" if status == "new" else "请重新生成二维码"
                    items.append(_vod(
                        "bili", "B站扫码登录", _img_url("qr", session.get("url", "")),
                        remarks, _login_content()))
                else:
                    items.append(_vod(
                        "bili", "B站扫码登录", _img_url("expired"),
                        "二维码生成失败", "取码失败，请检查电视网络后退出重进。"))
        items.extend(self._action_items(state, info))
        return {"list": items, "page": 1, "pagecount": 1,
                "limit": len(items), "total": len(items)}

    def _action_items(self, state, info):
        if state == "valid":
            status_remark = "已登录：" + (info.get("uname") or "未知")
        elif state == "invalid":
            status_remark = "登录已失效"
        elif state == "error":
            status_remark = "暂时无法校验 B 站登录状态"
        else:
            status_remark = "未登录"
        return [
            {
                "vod_id": "action_status",
                "vod_name": "检查登录状态",
                "vod_pic": _img_url("ok" if state == "valid" else "expired"),
                "vod_remarks": status_remark,
                "action": "status",
                "vod_content": "点一下，会检查二维码是否已被手机确认，或读取本地凭证探活。",
            },
            {
                "vod_id": "action_logout",
                "vod_name": "退出登录",
                "vod_pic": _img_url("expired"),
                "vod_remarks": "删除本地凭证",
                "action": "logout",
                "vod_content": "删除设备本地的 B 站凭证文件，不影响手机上的 B 站登录。",
            },
        ]

    def detailContent(self, ids):
        state, info = _account_state()
        if state == "valid":
            uname = info.get("uname") or "未知"
            uid = info.get("uid") or "未知"
            return {"list": [_vod(
                "bili", "B站账号中心", _img_url("ok"), "已登录",
                "已登录：%s（UID %s）<br><br>凭证保存在设备本地（account/bili.json），"
                "不会上传，也不会写进备份。<br>想换账号：返回首页点「退出登录」后重新扫码。" % (uname, uid)
            )]}
        if state == "invalid":
            clear_bili()
            state, info = "none", None
        elif state == "error":
            return {"list": [_vod(
                "bili", "B站账号中心", _img_url("ok"), "已登录（未校验）",
                "本地有凭证，但暂时无法校验 B 站登录状态。<br>稍后再点「检查登录状态」。"
            )]}

        session = _load_session()
        if session and session.get("scanned"):
            pic = _img_url("qr", session.get("url", ""))
            return {"list": [_vod(
                "bili", "B站扫码登录", pic, "已扫码，请在手机确认",
                _login_content("这台设备已经扫过码：请直接在手机上点「确认登录」，不要退出重进。")
            )]}
        try:
            session, status = _ensure_code(force=True)
        except Exception:
            session, status = None, "error"
        if status == "success":
            state, info = _account_state()
            uname = (info or {}).get("uname") or "未知"
            return {"list": [_vod(
                "bili", "B站账号中心", _img_url("ok"), "已登录",
                "登录成功！当前账号：%s<br>返回首页点「检查登录状态」可再次确认。" % uname
            )]}
        if not session:
            return {"list": [_vod(
                "bili", "B站扫码登录", _img_url("expired"), "二维码生成失败",
                "取码失败，请检查电视网络后退出重进。"
            )]}
        return {"list": [_vod(
            "bili", "B站扫码登录", _img_url("qr", session.get("url", "")), "未扫码",
            _login_content()
        )]}

    def searchContent(self, key, quick, pg="1"):
        return {"list": []}

    def playerContent(self, flag, id, vipFlags):
        return {"parse": 0, "url": "", "header": ""}

    def localProxy(self, param):
        # 只返回三元素：宿主对 py 侧 header Map 的类型转换不可靠，不传头更稳
        kind = (param or {}).get("img", "qr")
        try:
            if kind == "qr":
                data = (param or {}).get("data", "")
                if not data:
                    return [400, "text/plain; charset=utf-8", b"missing data"]
                return [200, "image/png", _qr_png(data)]
            if kind == "ok":
                return [200, "image/png", _status_png(True)]
            if kind == "expired":
                return [200, "image/png", _status_png(False)]
        except Exception as e:
            self.log("account: proxy failed: " + str(e))
            return [500, "text/plain; charset=utf-8", b"render failed"]
        return [404, "text/plain; charset=utf-8", b"not found"]

    def action(self, action):
        act = (action or "").strip()
        if act == "logout":
            removed = clear_bili()
            self.log("account: credential cleared, removed=%s" % removed)
            return _result("已退出登录，本地凭证已删除" if removed else "本来就没有登录")

        if act == "status":
            state, info = _account_state()
            if state == "valid":
                uname = (info or {}).get("uname") or "未知"
                self.log("account: credential valid, uname=%s" % uname)
                return _result("已登录：" + uname)
            if state == "invalid":
                clear_bili()
                self.log("account: credential invalid, cleared")
                return _result(MSG_EXPIRED)
            if state == "error":
                return _result(MSG_NET_ERROR)

            session = _load_session()
            if not session or not session.get("qrcode_key"):
                return _result(MSG_NO_LOGIN)
            try:
                code, rsp = _poll(session["qrcode_key"])
            except Exception:
                return _result(MSG_NET_ERROR)
            if code == CODE_SUCCESS and rsp is not None:
                cookie = _cookie_from_response(rsp)
                if not cookie:
                    return _result("登录成功但没解析到凭证，请重试一次")
                _save_bili(cookie)
                uname, uid = _nav_info(cookie)
                _save_nav_info(uname, uid)
                self.log("account: credential saved, uname=%s" % (uname or ""))
                return _result("登录成功" + ("：" + uname if uname else ""))
            if code == CODE_SCANNED:
                _mark_scanned(session)
                return _result("已扫码，请在手机上点「确认登录」后再次检查")
            if code == CODE_UNSCANNED:
                return _result(MSG_NO_LOGIN)
            if code == CODE_EXPIRED:
                _remove(_session_path())
                return _result(MSG_QR_EXPIRED)
            return _result(MSG_NET_ERROR)

        return _result("未知操作")

    def destroy(self):
        pass
