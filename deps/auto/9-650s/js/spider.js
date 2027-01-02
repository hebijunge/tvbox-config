/*
 * 网盘影视 · TVBox JS Spider（多用户自动分配版）
 * ------------------------------------------------------------------
 * 每个设备自动领取自己的 token：
 *   1) ext 里显式写 token  → 用它（兼容旧配置，一人一 token）
 *   2) ext 不写 / 写 auto  → 优先用设备本地存储记住的 token；
 *      没有则向服务端 /api/device/token 领一个并记住
 *      本地存储不可用时 → 服务端按 IP+UA 派生一个稳定 token（同一网络会共用）
 * 绑定页只绑当前设备 token，因此多人各扫各的夸克，互不覆盖。
 *
 * compat: 源码中的 __jsEvalReturn 字样是给 TVBox OSC(6.x) 的标记 —— 它据此走
 * 单线程执行器（cat 模式），避免其 init 在调用线程解析 ext 导致 QuickJS 线程异常。
 * 本模块不导出该成员，仍走 export default 正常路径。
 *
 * ext: {"api":"https://mzrjk.top/tvbox-js"}   ← 公共配置，无需 token
 */

var DEF_API = "https://mzrjk.top/tvbox-js";

export default function createSpider(site) {
  var opt = {api: DEF_API, token: ""};
  var _tk = "";

  function init(ext) {
    var o = ext;
    if (typeof o === "string") {
      try { o = JSON.parse(o); } catch (e) { o = null; }
    }
    if (!o || typeof o !== "object") o = {};
    /* cat 模式（TVBox OSC）会把 ext 包成 {stype, skey, ext} 再传进来 */
    if (o.ext != null && o.api == null && o.token == null) {
      var inner = o.ext;
      if (typeof inner === "string") {
        try { inner = JSON.parse(inner); } catch (e) {
          if (/^https?:\/\//i.test(inner)) inner = {api: inner};
        }
      }
      if (inner && typeof inner === "object") o = inner;
    }
    if (o.api) opt.api = String(o.api).replace(/\/+$/, "");
    if (o.token) opt.token = String(o.token);
    _tk = "";
  }

  function base() { return opt.api || DEF_API; }

  /* TVBox OSC(SpiderFm) 会把各方法返回值强转 String 再按 JSON 解析；
   * 直接返回对象会被当成 Promise 挂起（then 不存在 → 永不完成 → 超时）。
   * 所有对外接口一律返回 JSON 字符串。 */
  function J(v) {
    try { return JSON.stringify(v); } catch (e) { return "{}"; }
  }

  /* ---------------- 本地持久化 ----------------
   * 本壳（TVBox OSC / Fongmi QuickJS）的 local 是：
   *   local.get(ns, key)      ← 恰好 2 个参数，少传会抛 Java 异常且 JS 无法 catch
   *   local.set(ns, key, val) ← 恰好 3 个参数
   * 物理键 "jsRuntime_" + ns + "_" + key。禁止再尝试单参数 local.get(k) 回退。
   * 仅当没有 local 对象时才退回 localStorage。 */
  function storeGet(k) {
    try {
      if (typeof local !== "undefined" && local && typeof local.get === "function") {
        var v = local.get("tvbox_pan", String(k));
        return (typeof v === "string" && v) ? v : "";
      }
    } catch (e) {}
    try {
      if (typeof localStorage !== "undefined" && localStorage && localStorage.getItem) {
        var v3 = localStorage.getItem(String(k));
        if (v3 != null && v3 !== "") return String(v3);
      }
    } catch (e) {}
    return "";
  }

  function storeSet(k, v) {
    try {
      if (typeof local !== "undefined" && local && typeof local.set === "function") {
        local.set("tvbox_pan", String(k), String(v));
        return true;
      }
    } catch (e) {}
    try {
      if (typeof localStorage !== "undefined" && localStorage && localStorage.setItem) {
        localStorage.setItem(String(k), String(v));
        return true;
      }
    } catch (e) {}
    return false;
  }

  function storeOk() {
    try {
      return storeSet("probe", "1") && storeGet("probe") === "1";
    } catch (e) { return false; }
  }

  /* ------------------------------------------------------- 同步 HTTP
   * 该壳 QuickJS 注入的是全局 req(url, opts)（同步，返回 {code, headers, content}），
   * 不是 net.req；这里优先全局 req，再兼容 net.req / net.http。
   * ms 可选：搜索接口要先判活链接（解密 + panchek），单次可等十几秒，传更大的超时。 */
  function httpGet(url, ms) {
    var tm = (ms && ms > 0) ? ms : 20000;
    var r = null;
    try {
      if (typeof req === "function") r = req(url, {timeout: tm});
    } catch (e) { r = null; }
    if (r && typeof r.then === "function") r = null;   /* 异步实现不适用，换下一个 */
    if (!r) {
      try {
        if (typeof net !== "undefined" && net && typeof net.req === "function") {
          r = net.req(url, {timeout: tm, callTimeout: tm});
        }
      } catch (e) { r = null; }
    }
    if (!r) {
      try {
        if (typeof net !== "undefined" && net && typeof net.http === "function") {
          var r2 = net.http(url, {timeout: tm, callTimeout: tm});
          if (r2 && typeof r2.then !== "function") r = r2;
        }
      } catch (e) { r = null; }
    }
    return r || {code: 0, content: ""};
  }

  function getJson(path, ms) {
    var r = httpGet(base() + path, ms);
    if (!r) return null;
    var body;
    if (typeof r === "string") body = r;
    else if (r.content != null) body = r.content;
    else if (r.body != null) body = r.body;
    else return null;
    if (body == null) return null;
    if (typeof body !== "string") {
      try { body = String(body); } catch (e) { return null; }
    }
    if (!body) return null;
    try { return JSON.parse(body); } catch (e) { return null; }
  }

  /* --------------------------------------------------------- token */
  function token() {
    if (_tk) return _tk;
    var t = opt.token;
    if (t && t !== "auto" && t !== "AUTO") { _tk = String(t); return _tk; }
    var saved = storeGet("tk");
    if (saved && /^[A-Za-z0-9_-]{4,64}$/.test(saved)) { _tk = saved; return _tk; }
    var canSave = storeOk();
    var d = getJson("/api/device/token?persist=" + (canSave ? "1" : "0"));
    if (d && d.token) {
      _tk = String(d.token);
      if (canSave) storeSet("tk", _tk);
      return _tk;
    }
    return "auto";                   /* 领号失败时不缓存，下次重试 */
  }

  function apiPath(query) {
    return "/tvbox/" + encodeURIComponent(token()) + "/api.php/provide/vod/?" + query;
  }

  /* --------------------------------------------------------- 绑定态 */
  /* 夸克、UC、百度各绑各的，互不影响 */
  function bindState() {
    var d = getJson("/api/ck/status?token=" + encodeURIComponent(token()));
    if (d && typeof d.bound === "boolean") {
      try {
        storeSet("bound", d.bound ? "1" : "0");
        storeSet("bound_uc", d.uc_bound ? "1" : "0");
        storeSet("bound_baidu", d.baidu_bound ? "1" : "0");
      } catch (e) {}
      return {quark: !!d.bound, uc: !!d.uc_bound, baidu: !!d.baidu_bound};
    }
    /* 状态查询失败时：读上次已知状态；未知则按「未绑定」处理（宁可多显示一张绑定卡）。
     * 不能默认 true —— 否则一次网络抖动就会让未绑定用户看不到扫码入口。 */
    return {quark: storeGet("bound") === "1",
            uc: storeGet("bound_uc") === "1",
            baidu: storeGet("bound_baidu") === "1"};
  }

  function isBound(pan) {
    var s = bindState();
    if (pan === "uc") return s.uc;
    if (pan === "baidu") return s.baidu;
    return s.quark;
  }

  /* vod_id 以 u 开头的是 UC 资源、以 b 开头的是百度资源 */
  function panOfVid(vid) {
    var c = String(vid == null ? "" : vid).charAt(0);
    if (c === "u") return "uc";
    if (c === "b") return "baidu";
    return "quark";
  }

  /* 按片源名字判断网盘（夸克原画/百度原画/UC原画），拿不准再看 vod_id 前缀 */
  function panOfFlag(flag, vid) {
    var f = String(flag || "").toUpperCase();
    if (f.indexOf("\u767E\u5EA6") >= 0 || f.indexOf("BAIDU") >= 0) return "baidu";
    if (f.indexOf("UC") >= 0) return "uc";
    if (f.indexOf("\u5938\u514B") >= 0 || f.indexOf("QUARK") >= 0) return "quark";
    return panOfVid(vid);
  }

  function panCn(pan) {
    return pan === "uc" ? "UC 网盘" : (pan === "baidu" ? "百度网盘" : "夸克");
  }

  function bindUrl() {
    return base() + "/bind?token=" + encodeURIComponent(token());
  }

  /* --------------------------------------------------------- 卡片层 */
  function normCard(v) {
    return {
      vod_id: String(v.vod_id == null ? "" : v.vod_id),
      vod_name: v.vod_name || "",
      vod_pic: v.vod_pic || "",
      vod_remarks: v.vod_remarks || "",
      vod_year: v.vod_year || "",
      type_id: v.type_id || ""
    };
  }

  function toCards(list, style) {
    var out = [];
    var arr = list || [];
    for (var i = 0; i < arr.length; i++) {
      var c = normCard(arr[i] || {});
      c.style = style;
      out.push(c);
    }
    return out;
  }

  /* 二维码内容：
   * bind     = 手机绑定页（带 token 时页面默认「手动输入 Cookie」）
   * cookie   = 手机页强制「手动输入 Cookie」tab（夸克）
   * uccookie = 手机页强制「UC Cookie」输入页
   * bdcookie = 手机页强制「百度 Cookie」输入页
   * app      = 夸克 APP 一扫授权短链（服务端 302 官方登录码 + 后台自动落库）
   * uc       = UC APP 一扫授权短链（服务端 302 UC 官方确认码 + 后台自动落库）
   * bd       = 百度网盘 APP 一扫授权短链（服务端 302 百度 passport 登录码） */
  function qrDataUrl(mode) {
    var tk = encodeURIComponent(token());
    if (mode === "cookie") return bindUrl() + "&mode=cookie";
    if (mode === "uccookie") return bindUrl() + "&mode=cookie&pan=uc";
    if (mode === "bdcookie") return bindUrl() + "&mode=cookie&pan=baidu";
    if (mode === "app") return base() + "/qrlogin?token=" + tk;
    if (mode === "uc") return base() + "/qrlogin?token=" + tk + "&pan=uc";
    if (mode === "bd") return base() + "/qrlogin?token=" + tk + "&pan=baidu";
    return bindUrl();
  }

  function bindVidUrl(mode) {
    var m = (!mode || mode === "bind") ? "bind" : String(mode);
    /* 服务端若开启 OSS 托管，返回国内直链；未开启/失败时退回本服务地址 */
    try {
      var d = getJson("/api/bindvid?token=" + encodeURIComponent(token()) + "&mode=" + encodeURIComponent(m), 9000);
      if (d && d.url) return String(d.url);
    } catch (e) {}
    var suffix = (m === "bind") ? "" : ("_" + m);
    return base() + "/bindvid/" + encodeURIComponent(token()) + suffix + ".mp4";
  }

  function bindDetail(vid, title, mode) {
    /* 未绑定时的「详情页 = 扫码绑定页」：
     * - 第①条播放地址指向本机专属的「二维码引导片」(H.264 MP4，服务端按 token+mode 生成)。
     *   本壳详情页默认开启预览播放器，会自动播放第一条 → 点击资源后二维码横幅自动弹出；
     *   点剧集①则进入全屏播放，二维码更大。片内含提示语 + 本机专属二维码。
     * - 第②条是本片的真实播放地址：扫码绑定成功后，不离开本页直接点它就能播放。
     * - vod_pic 仍放二维码海报（未开预览 / 列表卡片时同样能看到二维码）。 */
    mode = mode || "bind";
    var tk = encodeURIComponent(token());
    var qb = !!bindState().quark;
    var qok = qb ? "\u2705 本机夸克已登录，可直接去选片观看；如需换号，再扫下面二维码重新授权。\n" : "";
    var pus = "① 点我放大二维码 · 全屏$" + bindVidUrl(mode);
    if (vid && vid.indexOf("cfg:") !== 0 && vid.indexOf("action:") !== 0) {
      pus += "#② 已扫码 · 点我直接观看$" + base() + "/play/" + tk + "/" +
        encodeURIComponent(vid) + "/0.mp4";
    }
    var tips;
    if (mode === "cookie") {
      tips = (qb ? "\u2705 本机夸克已登录；如需换号，重新粘贴 Cookie 保存即可。\n" : "") +
        "用手机或电脑扫左侧二维码（或打开下方链接），页面会直接给出「手动输入 Cookie」输入框。\n" +
        "在电脑浏览器登录 pan.quark.cn 后按 F12 → Network → 任一请求复制整段 Cookie，粘贴保存即可。\n" +
        "token 已自动填好，绑定的是这台电视；保存成功后回首页点任意资源即可观看。\n" +
        "手机/电脑输入页：" + qrDataUrl(mode);
    } else if (mode === "app") {
      tips = qok +
        "用手机「夸克 APP / 夸克网盘」扫一扫左侧二维码，手机上会直接弹出「确认登录」，点一下即完成授权（自动获取夸克 CK，不用手动输入）。\n" +
        "手机上显示「\u2705 扫码成功」后，回到电视按【返回】键回到配置页，再点进任意资源即可播放（本机备注不会自己刷新）；一人一码，各扫各的，互不影响。\n" +
        "二维码约 5 分钟有效，过期后重新点开本卡会自动刷新；点「①」可全屏放大二维码。\n" +
        "备用链接（手机浏览器打开）：" + qrDataUrl(mode);
    } else {
      tips = qok +
        "请用手机夸克 APP 扫一扫左侧二维码完成绑定（一人一码，各人扫各人的，互不影响）。\n" +
        "手机上显示「\u2705 扫码成功」后，回到电视按【返回】键回到配置页，再点进任意资源即可观看（本机备注不会自己刷新）；点「①」可全屏放大二维码。\n" +
        "绑定一次长期有效。手机/电脑也可以打开下面的链接绑定：\n" + bindUrl();
    }
    return {
      vod_id: vid || "cfg:bind",
      vod_name: title || "扫码绑定夸克后观看",
      vod_remarks: mode === "cookie"
        ? (qb ? "已登录 · 可重新粘贴 Cookie" : "手机/电脑打开后粘贴 Cookie")
        : (qb ? "已登录 · 扫码可重新授权" : "用夸克 APP 扫一扫二维码绑定本机"),
      vod_pic: qrPic("poster", mode),
      vod_content: tips,
      vod_play_from: "夸克网盘",
      vod_play_url: pus
    };
  }

  function ucBindDetail(vid, title, nm, mode) {
    /* UC 未绑定：与夸克一致，详情页即「UC APP 扫码授权」页（海报二维码 + 说明）。
     * 第①条是 UC 专属二维码引导片（橙色横幅 + 大二维码）：详情页预览/全屏都能看到二维码，
     * 不再报「获取播放信息错误」；第②条是真实播放地址，授权完成后不离开本页直接点它就能播放。
     * mode = "uc"（默认，UC APP 扫一扫自动授权）| "cookie"（手动粘贴 UC Cookie 备用） */
    mode = (mode === "cookie") ? "cookie" : "uc";
    var isCookie = (mode === "cookie");
    var tk = encodeURIComponent(token());
    var ub = !!bindState().uc;
    var tips;
    if (isCookie) {
      tips = (nm ? ("片名：" + nm + "\n") : "") +
        (ub ? "\u2705 本机 UC 已登录；如需换号，重新粘贴 UC Cookie 保存即可。\n" : "") +
        "用手机或电脑扫左侧二维码（或打开下方链接），页面会直接给出「UC Cookie」输入框。\n" +
        "在电脑浏览器登录 drive.uc.cn（UC 网盘网页版）后按 F12 → Network → 任一请求，复制整段 Cookie（含 __pus=... 等），粘贴保存即可。\n" +
        "token 已自动填好，绑定的是这台电视；保存成功后回首页点任意资源即可观看。\n" +
        "手机/电脑输入页：" + ucQrDataUrl("cookie");
    } else {
      tips = (nm ? ("片名：" + nm + "\n") : "") +
        (ub ? "\u2705 本机 UC 已登录，可直接去选片观看；如需换号，再扫下面二维码重新授权。\n"
            : "这条资源在 UC 网盘，本机还没绑定 UC。\n") +
        "用手机「UC 网盘 APP / UC 浏览器」扫一扫左侧二维码，手机上会弹出「web登录确认」，点确认即完成授权（自动获取 UC CK，不用手动输入）。\n" +
        "手机上显示「\u2705 扫码成功」后，回到电视按【返回】键回到配置页，再点进任意资源即可播放（本机备注不会自己刷新）；一人一码，各扫各的，互不影响。\n" +
        "二维码约 5 分钟有效，过期后重新点开本卡会自动刷新；点「①」可全屏放大二维码。\n" +
        "备用链接（手机浏览器打开）：" + ucQrDataUrl("uc") +
        "\n扫不动/不方便扫码：回首页进「\u2699\ufe0f 配置」→「设置UC Cookie」手动粘贴。";
    }
    var vidMode = isCookie ? "uccookie" : "uc";
    var pus = "① 点我放大二维码 · 全屏$" + bindVidUrl(vidMode);
    if (vid && vid.indexOf("cfg:") !== 0 && vid.indexOf("action:") !== 0) {
      pus += (isCookie ? "#② 已绑定 UC · 点我直接观看$" : "#② 已扫码 · 点我直接观看$") +
        base() + "/play/" + tk + "/" + encodeURIComponent(vid) + "/0.mp4";
    }
    return {
      vod_id: vid || "cfg:uc",
      vod_name: title || (isCookie ? "手动输入 UC Cookie" : "UC 未绑定 · 用 UC APP 扫码授权"),
      vod_remarks: isCookie
        ? (ub ? "已登录 · 可重新粘贴 UC Cookie" : "手机/电脑打开后粘贴 UC Cookie")
        : (ub ? "已登录 · 扫码可重新授权" : "用 UC APP 扫一扫二维码授权本机"),
      vod_pic: qrPic("poster", isCookie ? "uccookie" : "uc"),
      vod_content: tips,
      vod_play_from: "UC网盘",
      vod_play_url: pus
    };
  }

  function ucQrDataUrl(mode) {
    var tk = encodeURIComponent(token());
    if (mode === "cookie") return bindUrl() + "&mode=cookie&pan=uc";
    return base() + "/qrlogin?token=" + tk + "&pan=uc";
  }

  function baiduBindDetail(vid, title, nm, mode) {
    /* 百度未绑定：详情页即「百度网盘 APP 扫码授权」页（海报二维码 + 说明）。
     * mode = "bd"（默认，扫码自动授权）| "cookie"（手动粘贴百度 Cookie 备用） */
    mode = (mode === "cookie") ? "cookie" : "bd";
    var isCookie = (mode === "cookie");
    var tk = encodeURIComponent(token());
    var bb = !!bindState().baidu;
    var tips;
    if (isCookie) {
      tips = (nm ? ("片名：" + nm + "\n") : "") +
        (bb ? "\u2705 本机百度网盘已登录；如需换号，重新粘贴百度 Cookie 保存即可。\n" : "") +
        "用手机或电脑扫左侧二维码（或打开下方链接），页面会直接给出「百度 Cookie」输入框。\n" +
        "在电脑浏览器登录 pan.baidu.com（百度网盘网页版）后按 F12 → Network → 任一请求，复制整段 Cookie（含 BDUSS=... 等），粘贴保存即可。\n" +
        "token 已自动填好，绑定的是这台电视；保存成功后回首页点任意资源即可观看。\n" +
        "手机/电脑输入页：" + baiduQrDataUrl("cookie");
    } else {
      tips = (nm ? ("片名：" + nm + "\n") : "") +
        (bb ? "\u2705 本机百度网盘已登录，可直接去选片观看；如需换号，再扫下面二维码重新授权。\n"
            : "这条资源在百度网盘，本机还没绑定百度网盘。\n") +
        "用手机「百度网盘 APP」扫一扫左侧二维码，手机上弹出「确认登录」后点确认，即完成授权（自动获取百度 CK，不用手动输入）。\n" +
        "手机上显示「\u2705 扫码成功」后，回到电视按【返回】键回到配置页，再点进任意资源即可播放（本机备注不会自己刷新）；一人一码，各扫各的，互不影响。\n" +
        "二维码约 5 分钟有效，过期后重新点开本卡会自动刷新；点「①」可全屏放大二维码。\n" +
        "备用链接（手机浏览器打开）：" + baiduQrDataUrl("bd") +
        "\n扫不动/不方便扫码：回首页进「\u2699\ufe0f 配置」→「设置百度Cookie」手动粘贴。";
    }
    var vidMode = isCookie ? "bdcookie" : "bd";
    var pus = "① 点我放大二维码 · 全屏$" + bindVidUrl(vidMode);
    if (vid && vid.indexOf("cfg:") !== 0 && vid.indexOf("action:") !== 0) {
      pus += (isCookie ? "#② 已绑定百度 · 点我直接观看$" : "#② 已扫码 · 点我直接观看$") +
        base() + "/play/" + tk + "/" + encodeURIComponent(vid) + "/0.mp4";
    }
    return {
      vod_id: vid || "cfg:bd",
      vod_name: title || (isCookie ? "手动输入百度 Cookie" : "百度未绑定 · 用百度网盘 APP 扫码授权"),
      vod_remarks: isCookie
        ? (bb ? "已登录 · 可重新粘贴百度 Cookie" : "手机/电脑打开后粘贴百度 Cookie")
        : (bb ? "已登录 · 扫码可重新授权" : "用百度网盘 APP 扫一扫二维码授权本机"),
      vod_pic: qrPic("poster", isCookie ? "bdcookie" : "bd"),
      vod_content: tips,
      vod_play_from: "百度网盘",
      vod_play_url: pus
    };
  }

  function baiduQrDataUrl(mode) {
    var tk = encodeURIComponent(token());
    if (mode === "cookie") return bindUrl() + "&mode=cookie&pan=baidu";
    return base() + "/qrlogin?token=" + tk + "&pan=baidu";
  }

  /* 本机专属绑定二维码图片地址（扫码内容就是 bind?token=<本机token>）
   * poster：3:4 竖图，适配首页/分类大图卡片；其它：宽图，适配详情页海报位。 */
  function qrPic(kind, mode) {
    if (mode === "app" || mode === "uc" || mode === "bd") {
      var tkp = encodeURIComponent(token());
      var pn = (mode === "uc") ? "&pan=uc" : ((mode === "bd") ? "&pan=baidu" : "");
      if (kind === "poster") {
        return base() + "/qr.png?apptk=" + tkp + pn + "&cw=600&ch=800&qs=520&ox=40&oy=20";
      }
      return base() + "/qr.png?apptk=" + tkp + pn + "&cw=800&ch=548&qs=474&ox=163&oy=37";
    }
    var d = encodeURIComponent(qrDataUrl(mode));
    if (kind === "poster") {
      return base() + "/qr.png?cw=600&ch=800&qs=520&ox=40&oy=20&d=" + d;
    }
    return base() + "/qr.png?cw=800&ch=548&qs=474&ox=163&oy=37&d=" + d;
  }

  function cfgPic(kind) {
    return base() + "/cfg.png?p=" + encodeURIComponent(kind) + "&v=20270101b";
  }

  function cfgCards() {
    var st = bindState();
    var qb = !!st.quark, ub = !!st.uc, bb = !!st.baidu;
    var Q = cfgPic("quark"), U = cfgPic("uc"), B = cfgPic("baidu"), S = cfgPic("sys");
    function c(id, name, rem, pic) {
      return {vod_id: id, vod_name: name, vod_remarks: rem, vod_pic: pic,
              style: {type: "list"}};
    }
    /* 布局对齐肥猫宝贝配置中心：每家网盘 = 状态 → 扫码授权 → 清除 → 手动粘贴(备用) */
    return [
      c("cfg:qinfo", "夸克云盘", qb ? "当前状态:已登录" : "当前状态:未登录", Q),
      c("cfg:app", "夸克APP扫码授权", qb ? "已登录 · 点击重新扫码" : "未登录 · 点击直接扫码授权", Q),
      c("cfg:qclear", "清除夸克Cookie", qb ? "点击清除" : "未登录", Q),
      c("cfg:input", "设置夸克Cookie", qb ? "已登录 · 手动重新设置" : "手动粘贴（备用）", Q),
      c("cfg:ucinfo", "UC云盘", ub ? "当前状态:已登录" : "当前状态:未登录", U),
      c("cfg:uc", "UC扫码授权", ub ? "已登录 · 点击重新扫码" : "未登录 · 点击直接扫码授权", U),
      c("cfg:ucclear", "清除UC Cookie", ub ? "点击清除" : "未登录", U),
      c("cfg:ucinput", "设置UC Cookie", ub ? "已登录 · 手动重新设置" : "手动粘贴（备用）", U),
      c("cfg:uchelp", "UC云盘帮助", "点击查看", U),
      c("cfg:bdinfo", "百度云盘", bb ? "当前状态:已登录" : "当前状态:未登录", B),
      c("cfg:bd", "百度扫码授权", bb ? "已登录 · 点击重新扫码" : "未登录 · 点击直接扫码授权", B),
      c("cfg:bdclear", "清除百度Cookie", bb ? "点击清除" : "未登录", B),
      c("cfg:bdinput", "设置百度Cookie", bb ? "已登录 · 手动重新设置" : "手动粘贴（备用）", B),
      c("cfg:bdhelp", "百度云盘帮助", "点击查看", B),
      c("cfg:status", "查询绑定状态", "点击查看", S),
      c("cfg:clear", "清除本机绑定", "点击清除", S)
    ];
  }

  function pageOf(list, page, pagecount, total) {
    return {
      list: list,
      page: page || 1,
      pagecount: pagecount || 1,
      limit: 20,
      total: total == null ? list.length : total
    };
  }

  /* ------------------------------------------------------------ 接口 */
  function home(filter) {
    return J({
      class: [
        {type_id: "cfg", type_name: "⚙️ 配置"},
        {type_id: "1", type_name: "\uD83D\uDD25 最新"},
        {type_id: "2", type_name: "\uD83D\uDCC8 排行"},
        {type_id: "3", type_name: "\uD83D\uDCE6 夸克网盘"},
        {type_id: "4", type_name: "\uD83D\uDCE6 百度网盘"},
        {type_id: "6", type_name: "\uD83D\uDCE6 UC网盘"}
      ]
    });
  }

  function homeVod() {
    return J({list: []});
  }

  function category(tid, pg, filter, extend) {
    var t = String(tid == null ? "" : tid);
    if (t === "cfg") {
      var cards = cfgCards();
      return J(pageOf(cards, 1, 1, cards.length));
    }
    var p = parseInt(pg, 10) || 1;
    var d = getJson(apiPath("ac=detail&t=" + encodeURIComponent(t) + "&pg=" + p));
    var list = toCards(d && d.list, {type: "rect", ratio: 0.75});
    var pc = d && parseInt(d.pagecount, 10) ? parseInt(d.pagecount, 10) : 1;
    return J(pageOf(list, p, pc, d && d.total ? d.total : list.length));
  }

  /* 搜索本地缓存：壳的搜索页左侧线路按「谁先返回结果谁排前」，本地命中可毫秒级返回，
   * 让「网盘影视」稳定排到第一位。只缓存非空结果，30 分钟过期，最多保留最近 20 个关键词。 */
  var SC_TTL = 1800000, SC_MAX = 20;
  function scKey(kw) {
    var s = String(kw).toLowerCase(), h1 = 5381, h2 = 52711, i, c;
    for (i = 0; i < s.length; i++) {
      c = s.charCodeAt(i);
      h1 = ((h1 * 33) ^ c) >>> 0;
      h2 = ((h2 * 31) + c) >>> 0;
    }
    return "sc_" + h1.toString(36) + "_" + h2.toString(36) + "_" + s.length.toString(36);
  }
  function scGet(kw) {
    try {
      var raw = storeGet(scKey(kw));
      if (!raw) return null;
      var o = JSON.parse(raw);
      if (!o || !o.list || !o.list.length) return null;
      if (typeof o.t !== "number" || (Date.now() - o.t) > SC_TTL) return null;
      return o.list;
    } catch (e) { return null; }
  }
  function scSet(kw, list) {
    try {
      if (!list || !list.length) return;
      var k = scKey(kw), now = Date.now();
      storeSet(k, JSON.stringify({t: now, list: list}));
      var idx = [];
      try { idx = JSON.parse(storeGet("sc_idx") || "[]") || []; } catch (e2) { idx = []; }
      var out = [], i, it;
      for (i = 0; i < idx.length; i++) {
        it = idx[i];
        if (!it || it.k === k) continue;
        if (!it.t || (now - it.t) > SC_TTL) {
          try { storeSet(it.k, ""); } catch (e3) {}
          continue;
        }
        out.push(it);
      }
      out.push({k: k, t: now});
      while (out.length > SC_MAX) {
        it = out.shift();
        try { storeSet(it.k, ""); } catch (e4) {}
      }
      storeSet("sc_idx", JSON.stringify(out));
    } catch (e) {}
  }

  function search(key, quick, pg) {
    var kw = String(key == null ? "" : key).trim();
    if (!kw) return J(pageOf([], 1, 1, 0));
    var hit = scGet(kw);
    if (hit) return J(pageOf(hit, 1, 1, hit.length));
    var d = getJson(apiPath("wd=" + encodeURIComponent(kw) + "&ac=detail"), 35000);
    var list = toCards(d && d.list, {type: "list"});
    if (list && list.length) scSet(kw, list);
    return J(pageOf(list, 1, 1, list.length));
  }

  function detail(id) {
    var vid = String(id == null ? "" : id);
    if (vid === "cfg:bind") {
      return J({list: [bindDetail(vid, "扫码绑定夸克")]});
    }
    if (vid === "cfg:app") {
      return J({list: [bindDetail(vid, "夸克APP一扫授权", "app")]});
    }
    if (vid === "cfg:input") {
      return J({list: [bindDetail(vid, "手动输入 Cookie 绑定", "cookie")]});
    }
    if (vid === "cfg:uc") {
      return J({list: [ucBindDetail(vid, "UC扫码授权（UC APP 一扫自动登录）", "", "uc")]});
    }
    if (vid === "cfg:ucinput") {
      return J({list: [ucBindDetail(vid, "手动输入 UC Cookie", "", "cookie")]});
    }
    if (vid === "cfg:qinfo") {
      return J({list: [{vod_id: vid, vod_name: "夸克云盘 · 当前状态",
        vod_pic: cfgPic("quark"), vod_remarks: "夸克网盘", vod_content: panInfoMsg("quark")}]});
    }
    if (vid === "cfg:ucinfo") {
      return J({list: [{vod_id: vid, vod_name: "UC云盘 · 当前状态",
        vod_pic: cfgPic("uc"), vod_remarks: "UC网盘", vod_content: panInfoMsg("uc")}]});
    }
    if (vid === "cfg:uchelp") {
      return J({list: [{vod_id: vid, vod_name: "UC云盘帮助",
        vod_pic: cfgPic("uc"), vod_remarks: "UC网盘绑定帮助", vod_content: ucHelpMsg()}]});
    }
    if (vid === "cfg:bd") {
      return J({list: [baiduBindDetail(vid, "百度扫码授权（百度网盘 APP 一扫自动登录）", "", "bd")]});
    }
    if (vid === "cfg:bdinput") {
      return J({list: [baiduBindDetail(vid, "手动输入百度 Cookie", "", "cookie")]});
    }
    if (vid === "cfg:bdinfo") {
      return J({list: [{vod_id: vid, vod_name: "百度云盘 · 当前状态",
        vod_pic: cfgPic("baidu"), vod_remarks: "百度网盘", vod_content: panInfoMsg("baidu")}]});
    }
    if (vid === "cfg:bdhelp") {
      return J({list: [{vod_id: vid, vod_name: "百度云盘帮助",
        vod_pic: cfgPic("baidu"), vod_remarks: "百度网盘绑定帮助", vod_content: baiduHelpMsg()}]});
    }
    if (vid === "cfg:qclear") {
      return J({list: [{vod_id: vid, vod_name: "清除夸克Cookie",
        vod_pic: cfgPic("quark"), vod_remarks: "夸克网盘",
        vod_content: clearPanMsg("quark") + "。\n需要重新绑定时：回首页进「⚙️ 配置」→「夸克APP扫码授权」或「设置夸克Cookie」。"}]});
    }
    if (vid === "cfg:ucclear") {
      return J({list: [{vod_id: vid, vod_name: "清除UC Cookie",
        vod_pic: cfgPic("uc"), vod_remarks: "UC网盘",
        vod_content: clearPanMsg("uc") + "。\n需要重新绑定时：回首页进「⚙️ 配置」→「UC扫码授权」或「设置UC Cookie」。"}]});
    }
    if (vid === "cfg:bdclear") {
      return J({list: [{vod_id: vid, vod_name: "清除百度Cookie",
        vod_pic: cfgPic("baidu"), vod_remarks: "百度网盘",
        vod_content: clearPanMsg("baidu") + "。\n需要重新绑定时：回首页进「⚙️ 配置」→「百度扫码授权」或「设置百度Cookie」。"}]});
    }
    if (vid === "cfg:status") {
      return J({list: [{vod_id: vid, vod_name: "本机绑定状态",
        vod_pic: cfgPic("sys"), vod_remarks: "本机绑定状态", vod_content: statusMsg()}]});
    }
    if (vid === "cfg:clear") {
      return J({list: [{vod_id: vid, vod_name: "清除本机绑定",
        vod_pic: cfgPic("sys"), vod_remarks: "夸克 + UC + 百度", vod_content: clearMsg()}]});
    }
    if (vid.indexOf("action:") === 0) {
      return J({list: [], msg: "这是操作项，请直接点击卡片"});
    }
    /* 详情页展示「原画/预览」片源；对应网盘未绑定时在最前面加一条「本机扫码授权」引导片，
     * 详情预览会自动播放第一条 → 直接看到大二维码；点真实片源时 play() 仍会实时拦截未绑定。 */
    var d = getJson(apiPath("ac=detail&ids=" + encodeURIComponent(vid)));
    var v = d && d.list && d.list.length ? d.list[0] : null;
    if (!v) return J({list: [], msg: "详情获取失败，请稍后重试"});
    var item = {
      vod_id: v.vod_id,
      vod_name: v.vod_name || "未知",
      vod_pic: v.vod_pic || "",
      vod_remarks: v.vod_remarks || "",
      vod_year: v.vod_year || "",
      vod_area: v.vod_area || "",
      vod_actor: v.vod_actor || "",
      vod_director: v.vod_director || "",
      vod_content: v.vod_content || ""
    };
    var out = {list: [item]};
    if (v.vod_play_url) {
      var fromS = v.vod_play_from || "网盘";
      var urlS = v.vod_play_url;
      /* 未绑定该网盘时：把「本机扫码授权」引导片排到第一个片源 ——
       * 详情页预览默认自动播放第一条 → 点开资源直接看到本机大二维码；
       * 手机扫完不用退出本页，切回原画/预览点一集即可播放（play() 会实时判定已绑定）。 */
      var pan = panOfFlag(fromS, vid);
      if (urlS.indexOf("pv1-") >= 0 && !isBound(pan)) {
        var btag = (pan === "uc") ? "uc" : ((pan === "baidu") ? "bd" : "app");
        fromS = "本机扫码授权$$$" + fromS;
        urlS = bindVidUrl(btag) + "$$$" + urlS;
      }
      item.vod_play_from = fromS;
      item.vod_play_url = urlS;
    } else {
      out.msg = (v.vod_remarks || "暂无播放地址") +
        " · 若未绑定，请回首页进「⚙️ 配置」→「夸克APP扫码授权 / UC扫码授权 / 百度扫码授权」";
    }
    return J(out);
  }

  function play(flag, id, vipFlags) {
    var url = String(id == null ? "" : id);
    if (url.indexOf("push://") === 0) {
      return J({parse: 0, msg: "请先用夸克 / UC / 百度网盘 APP 扫一扫屏幕上的二维码绑定本机，绑定成功后返回即可观看"});
    }
    var uf = String(flag || "").toUpperCase();
    /* 不透明播放令牌 pv1-<vod>-<idx>-<o|p>：o=原画直链，p=预览转码流 */
    var tk = /^pv1-([^-]+)-(\d+)-([op])$/i.exec(url);
    if (tk) {
      var tvod = tk[1], tidx = tk[2], tmode = tk[3].toLowerCase();
      var tpan = (uf.indexOf("百度") >= 0 || uf.indexOf("BAIDU") >= 0 ||
                  panOfVid(tvod) === "baidu") ? "baidu" :
                 ((uf.indexOf("UC") >= 0 || panOfVid(tvod) === "uc") ? "uc" : "quark");
      if (!isBound(tpan)) {
        var tg = tpan === "uc" ? "uc" : (tpan === "baidu" ? "bd" : "app");
        return J({parse: 0, url: bindVidUrl(tg), header: {}});
      }
      try {
        var pi = getJson("/api/playinfo?token=" + encodeURIComponent(token()) +
                         "&vod=" + encodeURIComponent(tvod) +
                         "&n=" + encodeURIComponent(tidx) +
                         "&m=" + encodeURIComponent(tmode));
        if (pi && pi.code === 0 && pi.url) {
          return J({parse: 0, url: pi.url, header: pi.header || {}});
        }
      } catch (e) {}
      return J({parse: 0, url: base() + "/play/" + encodeURIComponent(token()) + "/" +
        encodeURIComponent(tvod) + "/" + encodeURIComponent(tidx) + ".mp4", header: {}});
    }
    if (!/^https?:\/\//i.test(url)) return J({parse: 0, msg: "无效的播放地址"});
    /* 本机专属「扫码绑定引导片」：未绑定也要能播（它就是二维码横幅本身） */
    if (url.indexOf("/bindvid/") >= 0) return J({parse: 0, url: url, header: {}});
    var pm = /\/play\/([^\/?#]+)\/([^\/?#]+)\/(\d+)/.exec(url);
    var pan = "quark";
    if (pm) {
      var pc0 = String(pm[2]).charAt(0);
      pan = pc0 === "u" ? "uc" : (pc0 === "b" ? "baidu" : "quark");
    }
    if (uf.indexOf("UC") >= 0) pan = "uc";
    else if (uf.indexOf("百度") >= 0 || uf.indexOf("BAIDU") >= 0) pan = "baidu";
    if (!isBound(pan)) {
      var pg = pan === "uc" ? "uc" : (pan === "baidu" ? "bd" : "app");
      if (url.indexOf("/play/") >= 0) return J({parse: 0, url: bindVidUrl(pg), header: {}});
      if (pan === "uc") {
        return J({parse: 0, msg: "还未绑定 UC 网盘：请回首页进「⚙️ 配置」→「UC扫码授权」用 UC APP 扫一扫，或「设置UC Cookie」手动绑定后再播放"});
      }
      if (pan === "baidu") {
        return J({parse: 0, msg: "还未绑定百度网盘：请回首页进「⚙️ 配置」→「百度扫码授权」用百度网盘 APP 扫一扫，或「设置百度Cookie」手动绑定后再播放"});
      }
      return J({parse: 0, msg: "还没扫码绑定：请用手机夸克 APP 扫一扫屏幕上的二维码，绑定后点「② 已扫码 · 点我直接观看」"});
    }
    /* 绑定态：优先向服务器要「夸克/UC CDN 直链 + 请求头」，播放器带 Cookie 直连 CDN。
     * 服务器中转（/play → /proxy）在香港→大陆只有 ~40KB/s，直连才能流畅。 */
    if (pm) {
      try {
        var pi = getJson("/api/playinfo?token=" + encodeURIComponent(pm[1]) +
                         "&vod=" + encodeURIComponent(pm[2]) +
                         "&n=" + encodeURIComponent(pm[3]));
        if (pi && pi.code === 0 && pi.url) {
          return J({parse: 0, url: pi.url, header: pi.header || {}});
        }
      } catch (e) {}
    }
    return J({parse: 0, url: url, header: {}});
  }

  function statusMsg() {
    var d = getJson("/api/ck/status?token=" + encodeURIComponent(token()));
    if (!d) return "状态查询失败，请检查网络或接口地址";
    var q = d.bound
      ? ("✅ 夸克：已登录" + (d.at ? " · " + new Date(d.at * 1000).toLocaleString() : ""))
      : "⚠️ 夸克：未登录（⚙️ 配置 → 夸克APP扫码授权 / 设置夸克Cookie）";
    var u = d.uc_bound
      ? ("✅ UC：已登录" + (d.uc_at ? " · " + new Date(d.uc_at * 1000).toLocaleString() : ""))
      : "⚠️ UC：未登录（⚙️ 配置 → UC扫码授权 / 设置UC Cookie）";
    var b = d.baidu_bound
      ? ("✅ 百度：已登录" + (d.baidu_at ? " · " + new Date(d.baidu_at * 1000).toLocaleString() : ""))
      : "⚠️ 百度：未登录（⚙️ 配置 → 百度扫码授权 / 设置百度Cookie）";
    return q + "\n" + u + "\n" + b + "\n本机绑定码：" + token();
  }

  function panInfoMsg(pan) {
    var d = getJson("/api/ck/status?token=" + encodeURIComponent(token()));
    if (!d) return "状态查询失败，请检查网络或接口地址";
    if (pan === "uc") {
      var u = d.uc_bound
        ? ("✅ UC 当前状态：已登录" +
           (d.uc_at ? "（绑定时间 " + new Date(d.uc_at * 1000).toLocaleString() + "）" : ""))
        : ("⚠️ UC 当前状态：未登录（未绑定 UC Cookie）\n" +
           "请返回点「UC扫码授权」：用手机 UC 网盘 APP 扫一扫二维码，点确认自动绑定；\n" +
           "也可点「设置UC Cookie」手动粘贴 Cookie。");
      return u + "。\n本机绑定码：" + token() +
        "\n说明：UC、夸克、百度各绑各的、互不影响；只看夸克资源可以不绑 UC/百度。";
    }
    if (pan === "baidu") {
      var b = d.baidu_bound
        ? ("✅ 百度当前状态：已登录" +
           (d.baidu_at ? "（绑定时间 " + new Date(d.baidu_at * 1000).toLocaleString() + "）" : ""))
        : ("⚠️ 百度当前状态：未登录（未绑定百度 Cookie）\n" +
           "请返回点「百度扫码授权」：用手机百度网盘 APP 扫一扫二维码，点确认自动绑定；\n" +
           "也可点「设置百度Cookie」手动粘贴 Cookie。");
      return b + "。\n本机绑定码：" + token() +
        "\n说明：百度、夸克、UC 各绑各的、互不影响；只看夸克资源可以不绑百度。";
    }
    var q = d.bound
      ? ("✅ 夸克当前状态：已登录" +
         (d.at ? "（绑定时间 " + new Date(d.at * 1000).toLocaleString() + "）" : ""))
      : ("⚠️ 夸克当前状态：未登录（未绑定夸克 Cookie）\n" +
         "请返回点「夸克APP扫码授权」：用手机夸克 APP 扫一扫二维码，点「确认登录」自动绑定；\n" +
         "也可点「设置夸克Cookie」手动粘贴 Cookie。");
    return q + "。\n本机绑定码：" + token();
  }

  function ucHelpMsg() {
    return "UC 网盘绑定步骤（推荐 APP 扫码一键授权）：\n" +
      "1. 点「UC扫码授权」，详情页/预览片里会显示二维码；\n" +
      "2. 用手机「UC 网盘 APP / UC 浏览器」扫一扫，手机上弹出「web登录确认」后点确认，自动获取并保存 UC CK；\n" +
      "3. 手机上会显示「\u2705 扫码成功」；请回到电视，按【返回】键再重新点开本片即可观看（电视端不会自动刷新）。\n\n" +
      "扫不动或没有 UC APP 的备用方式：点「设置UC Cookie」，扫码打开页面（或电脑直接打开链接），\n" +
      "在电脑浏览器登录 drive.uc.cn，按 F12 → Network → 任选一个请求 → 复制整行 Cookie（含 __pus=... 等字段），\n" +
      "粘贴到绑定页输入框并点保存即可。\n\n" +
      "说明：UC 与夸克 Cookie 分开保存、互不影响；不绑 UC 不影响夸克资源正常观看。\n" +
      "点开 UC 资源时若提示「UC 未绑定」，说明还没完成上面步骤。";
  }

  function baiduHelpMsg() {
    return "百度网盘绑定步骤（推荐 APP 扫码一键授权）：\n" +
      "1. 点「百度扫码授权」，详情页/预览片里会显示二维码；\n" +
      "2. 用手机「百度网盘 APP」扫一扫，手机上弹出「网页登录确认」后点确认，自动获取并保存百度 Cookie（含 BDUSS）；\n" +
      "3. 手机上会显示「\u2705 扫码成功」；请回到电视，按【返回】键再重新点开本片即可观看（电视端不会自动刷新）。\n\n" +
      "说明：百度非会员也能播。首次播放某集会先自动把它转存到「我的网盘 / TVBox」再取播放直链（约几秒），\n" +
      "转存过的集数再次播放秒开；播放速度受百度对非会员的限速影响。\n\n" +
      "扫不动或没有百度网盘 APP 的备用方式：点「设置百度Cookie」，扫码打开页面（或电脑直接打开链接），\n" +
      "在电脑浏览器登录 pan.baidu.com，按 F12 → Network → 任选一个请求 → 复制整行 Cookie（含 BDUSS=... 等字段），\n" +
      "粘贴到绑定页输入框并点保存即可。\n\n" +
      "说明：百度 Cookie 与夸克、UC 分开保存、互不影响；不绑百度不影响其它网盘资源观看。\n" +
      "点开百度资源时若提示「百度未绑定」，说明还没完成上面步骤。";
  }

  function clearPanMsg(pan) {
    var q = "/api/cookie?token=" + encodeURIComponent(token()) + "&cookie=";
    if (pan === "uc" || pan === "baidu") q += "&pan=" + pan;
    var r = getJson(q);
    if (r && r.msg) return String(r.msg);
    return pan === "uc" ? "已清除 UC 绑定" :
      (pan === "baidu" ? "已清除百度绑定" : "已清除夸克绑定");
  }

  function clearMsg() {
    var base = "/api/cookie?token=" + encodeURIComponent(token()) + "&cookie=";
    var r = getJson(base);
    var r2 = getJson(base.replace("&cookie=", "&pan=uc&cookie="));
    var r3 = getJson(base.replace("&cookie=", "&pan=baidu&cookie="));
    var m = (r && r.msg) ? String(r.msg) : "已清除夸克绑定";
    var m2 = (r2 && r2.msg) ? String(r2.msg) : "";
    var m3 = (r3 && r3.msg) ? String(r3.msg) : "";
    return m + (m2 ? "；" + m2 : "") + (m3 ? "；" + m3 : "");
  }

  function action(value) {
    var v = String(value == null ? "" : value);
    if (v === "bind") {
      return J({web: {url: bindUrl(), mode: "view"}});
    }
    if (v === "status") {
      return J({msg: statusMsg()});
    }
    if (v === "clear") {
      return J({msg: clearMsg()});
    }
    return J({msg: "未知操作：" + v});
  }

  function live(url) { return J([]); }

  function destroy() {}

  return {
    init: init,
    home: home,
    homeVod: homeVod,
    category: category,
    detail: detail,
    search: search,
    play: play,
    action: action,
    live: live,
    destroy: destroy
  };
}
