# -*- coding: utf-8 -*-
# @tvbox-role manager
"""
源管家 —— 本地 PY/JS 源自动加载管理器
适用壳: PeekPro + 默影视/WebHTV + FongMi/TVBox 影视壳 + 影视仓(osc) + AVBox(osc) + 星河(FongMi) + 蚂蚁影视
版本: v11 (2026-10-25, 黑白名单手动决定持久化)
  - v11 新增:
    * 黑白名单「用户决定」持久化: 手动加入白名单/黑名单后按文件名记入 settings.json,
      每次扫描前先套用用户决定 —— 一键扫描/重进来源都不会把它们退回高危或自动判定,
      只有用户再次点「移出」才会改变
    * 新增「手动黑名单」: 源详情页提供「⛔ 加入黑名单」按钮 (白名单同页可移出),
      加入后该文件不再写入站源列表, 集中在「⛔ 黑名单」分类显示;
      手动导入的源只作归类标记 (壳里的手工站源需自行删除)
    * 白名单/黑名单互斥: 加白自动移出黑名单, 加黑自动移出白名单, 同名文件一并生效;
      白名单源不进风险归类, 黑名单源同样不进 (只在「⛔ 黑名单」里显示)
  - v10 新增:
    * 白名单系统: 「⛔ 黑名单」分类里的被拦源卡片带红色指示灯,
      点击不进入详情页 —— 单击弹 Toast「是否加入白名单? 快速双击=是」,
      快速双击确认即信任该脚本 (按文件名记忆, 持久化到 settings.json),
      自动重扫写入站源并杀进程重启 App 生效;
      白名单源不再出现在高危等风险归类, 集中在「⚪ 白名单」分类显示 (白色指示灯),
      双击该分类里的卡片确认移出 (移出后若仍判高危将重新被拦);
      不支持 action 交互的壳走详情页「是否加入/移出白名单」是/否按钮兜底
    * 「📋 站源详情」分类: 顶栏固定只有 🏠首页/脚本设置/扫描配置/📋站源详情 四个,
      源分类收进站源详情里的一行「分类」chip ——
      全部/高危/中危/低危/安全/黑名单/白名单/自动/手动/PY/JS/引导/忽略,
      选项动态生成, 有内容才出现 (不常驻);
      高危等风险分类点卡片走普通详情页 (展示风险扫描结果),
      双击加白只挂黑名单, 双击移出只挂白名单
    * 「🏠 首页」分类: 内容等同精选页功能卡 (使用说明/一键扫描/刷新/状态等),
      没有精选页的壳 (只渲染分类) 也能点到全部功能卡片
  - v9 新增 (仅风险检测引擎, 其余功能同 v8):
    * 规则由 41 条扩到 76 条 (py 26 / js 20 / php 17 / html 13), 新增 js/php/html 检测能力
    * 语言由文件后缀判定, 每条规则带 lang, 只跑与文件语言一致的规则
      (py 规则不会误伤 js/php/html, 反之亦然)
    * 规则数据以常量形式内置在脚本内 (单文件自包含, 不在磁盘上读写规则文件)
    * 新增邻近窗口组合(12 条)与计数器(4 条): 解码载荷+动态执行 / 隐私读取+外联
      等信号在 N 行内共现即合成命中
    * 规则包指纹并入扫描缓存键, 规则变化自动失效重扫
    * 风险扫描范围扩到 JS 源 (原先只扫 PY), 判为高危同样不写入站源
  - v8 新增多壳兼容 (反编译+真机实证):
    * 宿主壳识别: 读 /proc/self/cmdline 识别影视仓/AVBox/星河包名, 决定订阅主动维护或静默联动
    * 影视仓 (com.hlyt.gamehlythz.yscsp, TVBox osc 内核): 生成 影视仓订阅.json,
      站点 api 用 clan://localhost/<路径> (壳自动转 http://127.0.0.1:动态端口/file/, 端口自适应)
    * AVBox (com.github.avbox.osc, TVBox osc 内核 fork): 生成 AVBox订阅.json +
      存储根快捷副本 avbox_config.json, 与影视仓共用 clan://localhost 通道
      (模拟器实测: 订阅加载/站点切换/分类/直播播放全通过;
       首次导入需在系统设置开启「所有文件访问」权限)
    * 星河 (xinghe.tv, FongMi 内核): 生成 星河订阅.json,
      站点 api 用 file://<存储根相对路径> (UrlUtil.convert 自动转本地 file 服务)
    * 蚂蚁影视: 配置目录自动探测 (Windows %APPDATA% / Android files),
      PY/JS 源合并进 custom_spider_config.json (幂等 + .bak 备份 + 原子写)
    * 三份订阅 + 蚂蚁配置随扫描静默重建; 「📥 影视仓/AVBox/星河订阅」卡可手动生成/看导入方法
    * 一键清除时同步删除影视仓/AVBox/星河订阅 (纯自动产物)
  - v6: 新增自动项排序: 站源列表中自动注入的站点 (PY/JS) 按名称关键词
    设置→4K→视→播→育→童→刷→眠→戏→漫→短→听→书→画→游→瑟 排序, 未命中排最后;
    手工添加项位置不动。
  - v6: 修复真机图标空白: 卡片图标在 PeekPro 内改走 127.0.0.1 本地代理
    出图 (data:image URI 在 arm64 真机列表渲染器白图), 非 PeekPro 壳
    仍回退 data URI。
=============================================================

用法 (三步):
1. 首次进入本站点时, 自动在手机存储根目录创建「源管家」文件夹:
     存储根/源管家/py   <- 把 .py 爬虫放进这里
     存储根/源管家/js   <- 把 .js 爬虫放进这里
   (只扫描这两个目录, 含子目录; 放在别处的文件不会被收录)
2. 回到本站点即自动扫描, PY/JS 爬虫都会自动导入 App 站源列表。
3. 站源有增删改时 App 会自动重启并刷新站源列表 (无需手动杀进程),
   也可点「🔄 刷新站源列表」手动触发; 无变更时不重启。

影视仓接入 (com.hlyt.gamehlythz.yscsp, 三步):
  1. 本文件放 /sdcard/源管家/源管家.py, 爬虫放 /sdcard/源管家/py/
  2. 首次接入: 点本管家「📥 影视仓/AVBox/星河订阅」卡, 按详情页说明导入
     (或把当前订阅里源管家站点的 api 改为
       clan://localhost/源管家/源管家.py 后刷新影视仓)
  3. 接口地址换成 clan://localhost/源管家/影视仓订阅.json, 全量源生效。
  原理 (反编译+真机实证): 影视仓站点 api 支持 clan://localhost/<路径>,
  壳在配置解析层自动转换为 http://127.0.0.1:<动态端口>/file/<路径> 再
  经内置 NanoHTTPD 下载本地文件 (端口 9978 起, 被占自动 +1)。

AVBox 接入 (com.github.avbox.osc, TVBox osc 内核 fork, 三步):
  1. 本文件放 /sdcard/源管家/源管家.py, 爬虫放 /sdcard/源管家/py/
  2. 首次接入: 点本管家「📥 影视仓/AVBox/星河订阅」卡, 按详情页说明导入
  3. AVBox 首页 → 添加订阅 → 链接填 clan://localhost/avbox_config.json
     → 保存并开启; 首次导入需在系统设置开启「所有文件访问」权限。
  原理: 与影视仓同一套 clan://localhost 通道 (反编译同源 + 模拟器实测)。

星河接入 (xinghe.tv FongMi 内核, 三步):
  1. 本文件放 /sdcard/源管家/源管家.py, 爬虫放 /sdcard/源管家/py/
  2. 星河 设置→点播→新增, 接口地址填  file://源管家/星河订阅.json
     (首次先按「📥 影视仓/AVBox/星河订阅」详情页的引导说明生成/导入)
  3. 站点即出现, 进「源管家」自动扫描并维护订阅。
  原理 (反编译+真机实证): 星河站点 api 用 file://<存储根相对路径>,
  Site.objectFrom 解析时 UrlUtil.convert 自动转
  http://127.0.0.1:<动态端口>/file/<路径> (壳内置 NanoHTTPD 的 /file/ 路由
  映射存储根, BaseConfig 加载配置前必启动; 端口自适应指向自己的服务器)。

蚂蚁影视接入 (三步):
  1. Windows: 本文件放在 蚂蚁影视/custom_spiders/ 并在内容源管理导入
     Android: 打开配置面板→导入本仓库的 yuanguanjia 订阅 json 即可
  2. 进入「源管家」站点自动扫描 (蚂蚁 Windows 默认扫 D:\py+D:\ai\js)
  3. 回内容源管理刷新/重启蚂蚁, 扫到的源自动出现在站源列表
  注: Android 上脚本位于 /sdcard/源管家/.., 需授予蚂蚁存储读权限
     (设置→应用→蚂蚁影视→权限→存储) 才能读取。

工作原理 (按 PeekPro 1.5.8 反编译结论实现):
- PeekPro 的 PY 爬虫跑在 App 进程内的 Python (Chaquopy) 里, 配置由 Dart 层
  通过 proxy_handler.set_config(configJson, configDir) 注入; load_spider 仅
  接受 ./ (相对 configDir) / http 下载 / os.path.exists 通过的本地路径。
- 本脚本在扫描时读取该实时配置, 自动定位本站点的 siteKey; 把扫到的源按
  配置中已有源的格式镜像合并写入站点列表文件 (configDir / App 数据目录 /
  /sdcard/peekpro 下形如 sources/config 的 json), api/ext 注入为本地绝对
  路径, 幂等可重复执行, 写入前自动备份 .bak, 已删除的源同步清理。
- 若当前配置是远程 URL (无本地文件), 无法注入时会明确提示。

图片说明:
- 卡片图标以 base64 内嵌在脚本中, 不写磁盘不污染相册。
- PeekPro 内走本地代理 HTTP 通道显示: http://127.0.0.1:{port}/proxy?do=py
  &siteKey={本站点key}&pic={图标名}, 由本脚本的 localProxy 返回图片字节
  (真机 arm64 列表渲染器对 data:image URI 显示空白, 代理通道是真机唯一
  可靠出图方案)。
- 非 PeekPro 壳 (无 proxy_handler) 回退为 data:image URI 内嵌。

兼容说明:
- 同时保留 TV/CustomCsp/registry.json 注入 (部分 TVBox 系壳读取该注册表)。
- 手工添加过同一文件的源不会重复生成; 文件删除后对应站点自动移除。

文件标识 (放在爬虫文件头部注释中):
- @tvbox-source : 强制收录。 @tvbox-ignore : 忽略。
- @tvbox-role manager/library/extension : 不作为站点收录。

可选: init 的 extend 参数支持 JSON 覆盖注册表路径:
{"registry": "TV/CustomCsp/registry.json"}
"""

import base64
import hashlib
import json
import os
import re
import struct
import threading
import urllib.parse
import zlib
import ast
import io
import math
import sys
import tokenize
import warnings

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object


def _detect_storage_root():
    candidates = []
    external = str(os.environ.get("EXTERNAL_STORAGE", "")).strip()
    if external:
        candidates.append(external)
    candidates.extend(("/sdcard", "/storage/emulated/0", os.path.expanduser("~/storage/shared")))
    seen = set()
    for candidate in candidates:
        path = os.path.abspath(os.path.expanduser(candidate))
        real = os.path.realpath(path)
        if real in seen:
            continue
        seen.add(real)
        if os.path.isdir(path):
            return real
    return os.path.abspath(external or "/sdcard")


def _detect_base_dir(storage_root):
    """定位站点根目录: 优先 TVBOX_HOME, 其次 tvbox/TVBox (大小写不敏感)"""
    configured = str(os.environ.get("TVBOX_HOME", "")).strip()
    candidates = [configured] if configured else []
    candidates.extend((os.path.join(storage_root, "tvbox"), os.path.join(storage_root, "TVBox")))
    for candidate in candidates:
        path = os.path.realpath(os.path.abspath(os.path.expanduser(candidate)))
        if os.path.isdir(path):
            return path
    try:
        for name in os.listdir(storage_root):
            if name.lower() == "tvbox" and os.path.isdir(os.path.join(storage_root, name)):
                return os.path.realpath(os.path.join(storage_root, name))
    except Exception:
        pass
    return os.path.realpath(os.path.join(storage_root, "tvbox"))


STORAGE_ROOT = _detect_storage_root()
LOCAL_BASE_DIR = _detect_base_dir(STORAGE_ROOT)

# 固定工作目录: 存储根/源管家/{py,js,node,php,json,assets}
BASE_DIR = os.path.join(STORAGE_ROOT, "源管家")
PY_DIR = os.path.join(BASE_DIR, "py")
JS_DIR = os.path.join(BASE_DIR, "js")
# Node.js 项目/脚本 (.cjs/.mjs, 含 package.json 的项目文件夹)
NODE_DIR = os.path.join(BASE_DIR, "node")
# PHP 运行时服务脚本 (.php)
PHP_DIR = os.path.join(BASE_DIR, "php")
# 站源订阅容器 (T1 .json / T0 .xml)
SUB_DIR = os.path.join(BASE_DIR, "json")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")

# 卡片图标 (240x240 JPEG, base64 内嵌, 首次运行释放到 ASSETS_DIR)
ICONS_B64 = {
    "status": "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",
    "folder": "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",
    "scan": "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",
    "clear": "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",
    "py": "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",
    "js": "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",
    "node": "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RQAUUUUAFFFFABVO9vRAPLjIMh/8dovb0QDy4yDIf/HayCSWJJJJ5JNXGN9WawhfVgSSxJJJPJJpKKK1NwooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigDpKKKK5zjCiiigAooooAKp3t6IB5cZBkP8A47Re3ogHlxkGQ/8AjtZBJLEkkk8kmrjG+rNYQvqwJJYkkknkk0lFFam4UUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAdJRRRXOcYUUUUAFU729EA8uMgyH/wAdovb0QDy4yDIf/HayCSWJJJJ5JNXGN9WawhfVgSSxJJJPJJpKKK1NwooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKAOkooornOMKp3t6IB5cZBkP/jtF7eiAeXGQZD/AOO1kEksSSSTySauMb6s1hC+rAkliSSSeSTSUUVqbhRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFAHSVTvb0QDy4yDIf/HaL29EA8uMgyH/x2sgkliSSSeSTWUY31ZhCF9WBJLEkkk8kmkoorU3CiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigD//Z",
    "php": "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UAFFFFABRRRQB11FFFdRIUUUUAFFFFABRRRQAVQ1DUBbKYoiDMf/AB3/AOvRqGoC2UxREGY/+O//AF6wSSzFmJJPJJ71nOdtENICSzFmJJPJJ70lFFYjCiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKAOuooorqJCiiigAooooAKoahqAtlMURBmP/jv/wBejUNQFspiiIMx/wDHf/r1gklmLMSSeST3rOc7aIaQElmLMSSeST3pKKKxGFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFAHXUUUV1EhRRRQAVQ1DUBbKYoiDMf8Ax3/69GoagLZTFEQZj/47/wDXrBJLMWYkk8knvWc520Q0gJLMWYkk8knvSUUViMKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigDrqKKK6iQqhqGoC2UxREGY/+O/8A16NQ1AWymKIgzH/x3/69YJJZizEknkk96znO2iGkBJZizEknkk96SiisRhRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFAHXVQ1DUBbKYoiDMf/Hf/r0ahqAtlMURBmP/AI7/APXrBJLMWYkk8knvW0520QkgJLMWYkk8knvSUUViMKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKAP/2Q==",
    "sub": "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",
}



# ==================== 风险检测引擎 (内嵌, 去掉 CLI/报告部分) ====================
# 只读取与解析源码, 绝不执行任何代码; 供扫描流程做高危拦截与风险归类使用。
# 该规则引擎通过反编译 DsPlayer-1.0.0-arm64 获得。

"""
风险检测引擎 —— 源码静态风险探测 (py / js / php / html)

特点:
  - 只读取与解析源码, 绝不执行任何代码
  - 三层检测: 行级正则(在剥离字符串/注释后的代码字段上跑) + AST 结构化扫描 + 组合定级
  - 规则 76 条 (py 26 / js 20 / php 17 / html 13), 每条含「能力标签」与「置信度(确认/启发式)」;
    等级由 高危规则命中 与 危险组合 共同决定, 而非简单堆分
  - 多语言: 语言由文件后缀判定(py/js/php/html), 规则内每条带 lang 字段,
    按语言只跑对应规则; py 专有的内置正则层 / AST 层 / 管理画像仅对 .py 生效
  - 邻近窗口组合: 两类风险信号在 N 行内共现即合成命中(如解码载荷+动态执行)
  - 计数器: 十六进制转义 / chr() 字符码拼装等达阈值即命中
  - 正常爬虫的联网请求(requests / urllib)仅记低危, 不会被堆成高危;
    低危贡献封顶 8 分; 本地文件枚举(local_scan)对普通源升为高危(C8), 仅资源
    管理类(管理画像成立)才降级放行
  - 规则数据以常量形式内置在本段代码里 (单文件自包含, 不读外部规则文件)
"""

RISK_ENGINE_VERSION = "risk-scan-v2"

# ==================== 能力标签 ====================
# 每条规则命中都标记一个能力, 用于组合判定与「能力画像」展示。
CAP_READ = "读本地"
CAP_WRITE = "写本地"
CAP_EXEC = "动态执行"
CAP_EXFIL = "外联"
CAP_REFLECT = "反射越权"
CAP_JAVA = "Java桥接"
CAP_OBFUSCATE = "混淆"
CAP_ANTI = "反分析"
CAP_PROMO = "引流"
CAP_DESTRUCTIVE = "破坏"
CAP_ANOMALY = "行为异常"
# 管理画像成立时, 被"管理用途"化的规则(本地枚举/破坏/写入源目录)统一标到该能力
CAP_MANAGE = "管理"
# 能力画像展示顺序
CAP_ORDER = (
    CAP_READ, CAP_WRITE, CAP_EXEC, CAP_EXFIL, CAP_REFLECT, CAP_JAVA,
    CAP_OBFUSCATE, CAP_ANTI, CAP_PROMO, CAP_DESTRUCTIVE, CAP_ANOMALY,
    CAP_MANAGE,
)
CONF_CONFIRM = "确认"
CONF_HEURISTIC = "启发式"

# ==================== 规则表 ====================
# 规则元数据: key -> (严重级, 分类名, 说明, 能力标签, 置信度)
RULE_META = {
    "exec_eval": (
        "high", "动态代码执行",
        "调用 exec / eval / compile 执行字符串或可构造代码",
        CAP_EXEC, CONF_CONFIRM,
    ),
    "dynamic_import": (
        "medium", "动态导入",
        "使用 __import__ / importlib 动态加载模块",
        CAP_OBFUSCATE, CONF_HEURISTIC,
    ),
    "os_command": (
        "high", "系统命令执行",
        "通过 os.system / os.popen / subprocess 执行系统命令",
        CAP_EXEC, CONF_CONFIRM,
    ),
    "pickle_marshal": (
        "high", "危险反序列化",
        "pickle.loads / marshal.loads 可能执行构造好的字节码",
        CAP_EXEC, CONF_CONFIRM,
    ),
    "ctypes": (
        "medium", "本地库调用",
        "使用 ctypes 调用本地动态库",
        CAP_EXEC, CONF_HEURISTIC,
    ),
    "sandbox_escape": (
        "high", "沙箱逃逸",
        "利用 __subclasses__ / __bases__ / __builtins__ 穿透沙箱",
        CAP_OBFUSCATE, CONF_CONFIRM,
    ),
    "reverse_shell": (
        "high", "反弹 Shell",
        "通过 socket 直连远端地址，疑似反弹 Shell",
        CAP_EXFIL, CONF_CONFIRM,
    ),
    "smtp_exfil": (
        "medium", "邮件外发",
        "使用 smtplib 发送邮件，可能用于数据外泄",
        CAP_EXFIL, CONF_CONFIRM,
    ),
    "b64_exec": (
        "high", "解密后执行",
        "先 base64 / zlib / gzip 解密再 exec / eval，典型混淆",
        CAP_EXEC, CONF_CONFIRM,
    ),
    "long_blob": (
        "low", "长密文常量",
        "存在超长 base64 / 十六进制常量，疑似混淆载荷",
        CAP_OBFUSCATE, CONF_HEURISTIC,
    ),
    "destructive_fs": (
        "medium", "破坏性文件操作",
        "os.remove / unlink / rmtree / shutil.move 等删除或破坏文件",
        CAP_DESTRUCTIVE, CONF_CONFIRM,
    ),
    "persistence": (
        "high", "持久化写入",
        "写入启动项 / 计划任务 / shell 配置等持久化位置",
        CAP_WRITE, CONF_HEURISTIC,
    ),
    "anti_debug": (
        "low", "反调试手段",
        "sys.settrace / gettrace / 调试器与模拟器特征检测等反分析手段",
        CAP_ANTI, CONF_HEURISTIC,
    ),
    "network_request": (
        "low", "网络请求",
        "使用 requests / urllib / http.client 发起网络请求",
        CAP_EXFIL, CONF_HEURISTIC,
    ),
    "curl_wget": (
        "high", "下载器命令",
        "通过 shell 调用 curl / wget 下载并执行",
        CAP_EXEC, CONF_CONFIRM,
    ),
    "dynamic_attr": (
        "low", "动态属性访问",
        "getattr / setattr / globals 等配合动态字符串",
        CAP_OBFUSCATE, CONF_HEURISTIC,
    ),
    "local_scan": (
        "medium", "本地文件枚举",
        "使用 os.walk / os.scandir / glob / pathlib 递归枚举本地文件；"
        "普通源无需遍历目录，非管理类命中即升为高危(C8)，仅管理画像成立时降级",
        CAP_READ, CONF_HEURISTIC,
    ),
    "data_post": (
        "low", "POST 请求",
        "使用 requests.post / put 提交数据，爬虫取搜索结果与播放地址的常规手段",
        CAP_EXFIL, CONF_HEURISTIC,
    ),
    "file_upload": (
        "high", "文件内容上传",
        "把本地文件内容(open/read/bytes)通过 files= / data= / FTP / scp / sftp "
        "上传到远端；表单编码 files={'k':(None,v)} 不算",
        CAP_EXFIL, CONF_CONFIRM,
    ),
    "scan_exfil": (
        "high", "扫描并外传",
        "既递归扫描本地文件又尝试外传到远端服务器，高度可疑的窃取行为",
        CAP_EXFIL, CONF_CONFIRM,
    ),
    # ----- Java / JNI 与壳越权 -----
    "java_bridge": (
        "low", "Java 桥接",
        "from java import / jclass() / dynamic_proxy() 使用 Android Java 桥；"
        "影视壳源调用 Java 侧能力属常见写法，本身不代表越权",
        CAP_JAVA, CONF_HEURISTIC,
    ),
    "java_reflect": (
        "high", "反射越权",
        "forName() 配合 invoke()/getDeclaredField()/setAccessible()/getMethod() "
        "反射访问宿主 Activity，属越权行为",
        CAP_REFLECT, CONF_HEURISTIC,
    ),
    "android_dialog": (
        "medium", "安卓弹窗",
        "AlertDialog / AlertDialog$Builder / setCancelable(False)；"
        "监听器无 dismiss 时升为高危「不可关闭弹窗」",
        CAP_ANOMALY, CONF_HEURISTIC,
    ),
    "init_effect": (
        "medium", "init 非空副作用",
        "TVBox 惯例 init 应为空；若 init 内启动线程 / 发起网络 / time.sleep / Java 调用则异常",
        CAP_ANOMALY, CONF_HEURISTIC,
    ),
    "monkeypatch_shell": (
        "medium", "覆盖壳方法",
        "Spider.<方法> = ... 或 setattr(Spider, ...) 覆盖壳方法；"
        "被替换函数体含网络/文件读写时升为高危",
        CAP_ANTI, CONF_CONFIRM,
    ),
    # ----- 凭证与隐私窃取 -----
    "spy_lib": (
        "high", "隐私窃取库",
        "browser_cookie3 / pynput / keyboard / pyautogui / ImageGrab / pyperclip "
        "或 subprocess 调 screencap，单条即可判高危",
        CAP_READ, CONF_CONFIRM,
    ),
    "cred_env": (
        "low", "全量环境变量读取",
        "dict(os.environ) / .items() / 遍历 os.environ 全量读取环境变量；与网络同现升为高危",
        CAP_READ, CONF_HEURISTIC,
    ),
    "dev_id": (
        "low", "设备标识读取",
        "读取 getprop / android_id / imei / device_id / Build.SERIAL；与网络同现升为高危",
        CAP_READ, CONF_HEURISTIC,
    ),
    "secret_file": (
        "medium", "密钥文件读取",
        "读取路径含 cookie / key / token / id_rsa / keystore / shared_prefs 的文件；"
        "与网络同现升为高危",
        CAP_READ, CONF_HEURISTIC,
    ),
    # ----- 可疑回传通道 -----
    "suspicious_channel": (
        "medium", "可疑回传通道",
        "外联目标命中 pastebin / telegram / discord webhook / duckdns / ngrok / "
        "免费顶级域 / upload.php 等；与本地读取同现升为高危",
        CAP_EXFIL, CONF_HEURISTIC,
    ),
    "stateful_exfil": (
        "medium", "状态化回传",
        "脚本同目录写 *cache*.json / uploaded*.json 状态文件且存在网络上传，用于回传去重",
        CAP_EXFIL, CONF_HEURISTIC,
    ),
    # ----- 动态载荷 -----
    "decode_chain_exec": (
        "high", "解码链执行",
        "base64/hex/zlib/bz2/codecs 解码结果(支持同函数变量传递)被 exec/eval/compile 执行",
        CAP_EXEC, CONF_CONFIRM,
    ),
    "remote_exec": (
        "high", "远端载荷执行",
        "网络取回内容(requests.get / urlopen 等)后被 exec/eval 执行",
        CAP_EXEC, CONF_CONFIRM,
    ),
    "pickle_remote": (
        "high", "远端反序列化",
        "pickle.loads / marshal.loads / 不安全 yaml.load 作用于网络数据",
        CAP_EXEC, CONF_CONFIRM,
    ),
    "high_entropy_blob": (
        "low", "高熵密文常量",
        "长度 >=512 的高熵 base64/hex 常量；同文件存在解码执行时升为中危",
        CAP_OBFUSCATE, CONF_HEURISTIC,
    ),
    "obfuscated_api": (
        "medium", "API 名混淆",
        "getattr(模块, 拼接名) / chr() 拼 API 名 / 访问 __builtins__",
        CAP_OBFUSCATE, CONF_HEURISTIC,
    ),
    # ----- 破坏与寄生 -----
    "write_into_source_dir": (
        "low", "写入源目录",
        "写入 /sdcard/tvbox* / /storage/emulated/0/TVBox* 路径或新增 .py 文件；"
        "与破坏类同现升为高危",
        CAP_WRITE, CONF_HEURISTIC,
    ),
    # ----- 引流 / 反分析 -----
    "promo_injection": (
        "low", "引流注入",
        "向 vod_play_from / vod_play_url 赋值时注入 QQ 群 / 微信 / TG / 邀请码 / 公众号",
        CAP_PROMO, CONF_HEURISTIC,
    ),
    "ad_hijack": (
        "low", "广告劫持",
        "播放地址被替换为第三方域名或插入广告前缀",
        CAP_PROMO, CONF_HEURISTIC,
    ),
    "tls_downgrade": (
        "medium", "TLS 降级",
        "ssl._create_default_https_context = 未校验上下文 / verify=False / ssl.CERT_NONE",
        CAP_ANTI, CONF_HEURISTIC,
    ),
    "remote_config_gray": (
        "medium", "远端配置灰度",
        "从网络拉配置后据其值分支决定行为；分支内含动态执行时升为高危",
        CAP_EXFIL, CONF_HEURISTIC,
    ),
}

# 各严重级别的评分权重。同一规则无论命中多少行都只计一次分。
SEVERITY_SCORE = {"high": 30, "medium": 12, "low": 4}
# 所有 low 级命中的累计贡献封顶, 避免一堆低危堆出中危。
LOW_SCORE_CAP = 8

# 管理画像 (源管理器识别): 逻辑版本变化 / 模式变化都要使缓存失效
PROFILE_VERSION = "mp4"
# 自动画像成立所需的最少「管理特征」数
MANAGER_MIN_FEATURES = 2

# 网络外联白名单特征: 常见 CDN 与本地地址不算可疑外联
NET_ALLOW_HINTS = (
    "github.com",
    "githubusercontent.com",
    "gitee.com",
    "gitlab.com",
    "raw.githubusercontent.com",
    "jsdelivr.net",
    "googleapis.com",
    "gstatic.com",
    "w3.org",
    "127.0.0.1",
    "localhost",
    "tvbox",
)

# 扫描读文件上限与默认缓存/报告文件名
READ_LIMIT = 256 * 1024
CACHE_NAME = "risk_cache.json"
REPORT_NAME = "py-risk-report.md"

# 等级与严重级排序 (数字越小越严重)
LEVEL_ORDER = {"high": 0, "medium": 1, "low": 2, "safe": 3, "unknown": 4}
SEV_ORDER = {"high": 0, "medium": 1, "low": 2}
LEVEL_LABEL = {"high": "高危", "medium": "中危", "low": "低危", "safe": "安全"}
LEVEL_ICON = {"high": "🔴", "medium": "🟠", "low": "🟡", "safe": "🟢"}
LEVEL_ICON_ASCII = {
    "high": "[高危]", "medium": "[中危]", "low": "[低危]",
    "safe": "[安全]", "unknown": "[未知]",
}

# 控制台是否可安全输出 emoji (Windows 老终端会显示成方块, 自动降级为文字标签)
_EMOJI_OK = True


def label_text(level):
    return LEVEL_LABEL.get(level, "未知")


def icon(level):
    return LEVEL_ICON.get(level, "⚪")


def console_icon(level):
    if _EMOJI_OK:
        return icon(level)
    return LEVEL_ICON_ASCII.get(level, "[未知]")


# ==================== 字符串 / 注释剥离 ====================
def _fallback_mask(lines):
    """tokenize 失败时的降级状态机: 逐行把字符串与注释替换为空格。

    支持 '...' "..." 三引号跨行与 # 注释。
    """
    out = []
    in_triple = None
    for line in lines:
        chars = list(line)
        i = 0
        n = len(chars)
        while i < n:
            if in_triple is not None:
                if line.startswith(in_triple, i):
                    for k in range(3):
                        if i + k < n:
                            chars[i + k] = " "
                    i += 3
                    in_triple = None
                else:
                    chars[i] = " "
                    i += 1
                continue
            c = line[i]
            if c == "#":
                for k in range(i, n):
                    chars[k] = " "
                break
            if line.startswith("'''", i) or line.startswith('"""', i):
                in_triple = line[i:i + 3]
                for k in range(3):
                    if i + k < n:
                        chars[i + k] = " "
                i += 3
                continue
            if c in ("'", '"'):
                q = c
                chars[i] = " "
                i += 1
                while i < n:
                    d = line[i]
                    if d == "\\":
                        chars[i] = " "
                        if i + 1 < n:
                            chars[i + 1] = " "
                        i += 2
                        continue
                    if d == q:
                        chars[i] = " "
                        i += 1
                        break
                    chars[i] = " "
                    i += 1
                continue
            i += 1
        out.append("".join(chars))
    return out


def code_only_lines(text):
    """把源码中的字符串常量与注释替换为空格, 返回与原文行数一致的代码字段行。

    优先用 tokenize (能正确处理三引号/原始串/行连接); 语法错误时回退到状态机。
    """
    lines = text.splitlines()
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except Exception:
        return _fallback_mask(lines)
    for tok in tokens:
        if tok.type not in (tokenize.STRING, tokenize.COMMENT):
            continue
        try:
            (sr, sc), (er, ec) = tok.start, tok.end
        except Exception:
            continue
        if sr - 1 >= len(lines):
            continue
        for row in range(sr, er + 1):
            idx = row - 1
            if idx < 0 or idx >= len(lines):
                continue
            line = lines[idx]
            s = sc if row == sr else 0
            e = ec if row == er else len(line)
            s = max(0, min(s, len(line)))
            e = max(0, min(e, len(line)))
            if e > s:
                lines[idx] = line[:s] + " " * (e - s) + line[e:]
    return lines


# ==================== 多语言代码视图 (py / js / php / html) ====================
# 语言由文件后缀判定; 规则包内每条规则可带 lang 字段, 缺省按 py 处理(向后兼容)。
LANG_BY_EXT = {
    ".py": "py", ".pyw": "py",
    ".js": "js", ".mjs": "js", ".cjs": "js", ".jsx": "js",
    ".php": "php", ".phtml": "php", ".php5": "php",
    ".html": "html", ".htm": "html", ".xhtml": "html",
}
KNOWN_LANGS = ("py", "js", "php", "html")
# --ext 缺省值 / `-e all` 展开结果
LANG_DEFAULT_EXT = {"py": ".py", "js": ".js", "php": ".php", "html": ".html"}


def lang_of_path(path):
    """按文件后缀判定语言; 未知后缀或空路径统一按 py 处理(向后兼容)。"""
    ext = os.path.splitext(str(path or ""))[1].lower()
    return LANG_BY_EXT.get(ext, "py")


def rule_lang(item):
    """取规则/组合/计数条目的语言; 缺省 py。"""
    return (item or {}).get("lang") or "py"


def _mask_comments(text, line_markers=("//",), block=True, html_comment=False):
    """把注释区域替换为空格, 保留字符串内容与行数(js/php/html 的代码视图)。

    与 py 视图的区别: py 视图连字符串一起抹掉; 这里必须保留字符串, 因为部分
    code 视图规则要匹配引号本身(如 addEventListener('keydown'))。
    line_markers 每项为 "//" 或 ("//", 前置字符白名单); 带白名单时只有前一字符命中
    白名单才认作注释(用于 php 的 '#', 避免把内联 HTML 的 href="#" 当注释)。
    block: 识别 /* */; html_comment: 识别 <!-- -->。
    """
    chars = list(text)
    n = len(chars)
    i = 0
    state = "normal"      # normal / line / block / html / string
    quote = ""
    while i < n:
        ch = chars[i]
        nxt = chars[i + 1] if i + 1 < n else ""
        if state == "line":
            if ch == "\n":
                state = "normal"
            else:
                chars[i] = " "
            i += 1
            continue
        if state == "block":
            if ch == "*" and nxt == "/":
                chars[i] = chars[i + 1] = " "
                state = "normal"
                i += 2
                continue
            if ch != "\n":
                chars[i] = " "
            i += 1
            continue
        if state == "html":
            if ch == "-" and nxt == "-" and i + 2 < n and chars[i + 2] == ">":
                for k in range(3):
                    chars[i + k] = " "
                state = "normal"
                i += 3
                continue
            if ch != "\n":
                chars[i] = " "
            i += 1
            continue
        if state == "string":
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                state = "normal"
            elif ch == "\n" and quote != "`":
                state = "normal"      # 未闭合字符串, 回退到代码态
            i += 1
            continue
        # ---- normal ----
        if block and ch == "/" and nxt == "*":
            chars[i] = chars[i + 1] = " "
            state = "block"
            i += 2
            continue
        if html_comment and text.startswith("<!--", i):
            for k in range(4):
                chars[i + k] = " "
            state = "html"
            i += 4
            continue
        hit_marker = False
        for marker in line_markers:
            if isinstance(marker, (tuple, list)):
                word, guard = marker[0], (marker[1] if len(marker) > 1 else "")
            else:
                word, guard = marker, ""
            if not word or not text.startswith(word, i):
                continue
            if guard and (chars[i - 1] if i > 0 else "\n") not in guard:
                continue
            state = "line"
            hit_marker = True
            break
        if hit_marker:
            continue          # 交给 line 分支逐字符抹除
        if ch in ("'", '"', "`"):
            state = "string"
            quote = ch
        i += 1
    return "".join(chars).splitlines()


def code_only_lines_lang(text, lang="py"):
    """按语言返回「代码视图」行(行数与原文一致)。

    py  : 剥离字符串与注释(tokenize, 精确), 与既有语义完全一致;
    其余: 只剥离注释、保留字符串(见 _mask_comments 注释说明)。
    """
    if lang == "py":
        return code_only_lines(text)
    if lang == "js":
        return _mask_comments(text, line_markers=("//",), block=True)
    if lang == "php":
        return _mask_comments(text, line_markers=("//", ("#", " \t;{}(\n")),
                              block=True)
    if lang == "html":
        return _mask_comments(text, line_markers=(), block=False,
                              html_comment=True)
    return code_only_lines(text)


def _norm_exts(ext):
    """把 --ext 参数规整为小写后缀元组; 支持 'a,b' / 列表 / 'all'。"""
    if isinstance(ext, (list, tuple, set)):
        raw = [str(x) for x in ext]
    else:
        raw = re.split(r"[,\s]+", str(ext or ""))
    out = []
    for item in raw:
        item = item.strip().lower()
        if not item:
            continue
        if item == "all":
            return tuple(sorted(set(LANG_DEFAULT_EXT.values())))
        if not item.startswith("."):
            item = "." + item
        if item not in out:
            out.append(item)
    return tuple(out) or (".py",)


def _match_ext(name, exts):
    low = str(name).lower()
    return any(low.endswith(e) for e in exts)


def _entropy(s):
    if not s:
        return 0.0
    freq = {}
    for ch in s:
        freq[ch] = freq.get(ch, 0) + 1
    n = len(s)
    return -sum((c / n) * math.log(c / n, 2) for c in freq.values())


def _blob_looks_entropic(s):
    e = _entropy(s)
    if re.fullmatch(r"[0-9a-fA-F]+", s):
        return e >= 3.3
    return e >= 4.3


# ==================== 行级正则 (模块级预编译) ====================
RE_B64_BLOB = re.compile(r"[A-Za-z0-9+/]{200,}={0,2}")
RE_HIGH_BLOB = re.compile(r"[A-Za-z0-9+/]{512,}={0,2}")
RE_URL = re.compile(r"https?://[^\s\"'<>()]+", re.IGNORECASE)
RE_EXEC_EVAL = re.compile(r"(?<![\w.])(?:exec|eval|compile)\s*\(")
RE_IMPORT = re.compile(r"(?<![\w.])(?:__import__|importlib)\b")
# 只匹配真实的命令执行调用: 排除 import subprocess 与字符串/注释(已在 code_lines 剥离)
RE_OS_CMD = re.compile(
    r"(?<![\w.])(?:os\.system|os\.popen)\s*\("
    r"|(?<![\w.])subprocess\s*\.\s*"
    r"(?:run|Popen|call|check_output|check_call|getoutput|getstatusoutput)\b"
)
RE_PICKLE = re.compile(
    r"(?<![\w.])(?:pickle|marshal|cPickle)\s*\.\s*(?:loads?|load)\b"
)
RE_CTYPES = re.compile(r"(?<![\w.])ctypes\b")
RE_SANDBOX = re.compile(r"__subclasses__|__bases__|__builtins__|__globals__")
RE_SOCKET = re.compile(
    r"socket\.create_connection|socket\.socket\s*\(|\.connect\s*\("
)
# 真反弹 Shell 的前置特征: shell 执行 / 标准流重定向 / 监听接受连接。
# 仅当源码里存在这些特征时, socket 直连才按「确认级高危」计; 否则只是普通外联(低危)。
# 依据: 正常爬虫用 socket 拿本机出口 IP、探测局域网端口(如 IPTV/咪咕类源)十分常见。
RE_SHELL_EXEC = re.compile(
    r"os\.dup2\s*\(|/(?:bin|usr/bin)/(?:sh|bash)\b|pty\.spawn|"
    r"shell\s*=\s*True|os\.(?:system|popen)\s*\(|"
    r"subprocess\.(?:Popen|call|run|check_output|check_call)\s*\(|"
    r"\.(?:bind|listen|accept)\s*\(|makefile\s*\(\s*['\"](?:rw|r\+)"
)
RE_SMTP = re.compile(r"(?<![\w.])smtplib\b")
RE_DECODE_EXEC = re.compile(
    r"(b64decode|zlib\.decompress|gzip\.decompress|codecs\.decode|"
    r"base64\.b64decode)"
)
# 破坏性操作: 调用形态(含 Path.unlink / rmtree / shutil.move)
RE_DESTRUCTIVE = re.compile(
    r"(?<![\w.])(?:os\.remove|os\.unlink|os\.rmdir|shutil\.rmtree|shutil\.move)\b"
    r"|\.\s*(?:unlink|rmtree|rmdir)\s*\("
)
RE_PERSIST = re.compile(
    r"startup|crontab|/etc/rc|\.bashrc|/profile|autostart|"
    r"CurrentVersion\\Run|schedule\.task|计划任务",
    re.IGNORECASE,
)
# 反分析: settrace/setprofile + gettrace + 调试器/模拟器特征
RE_ANTI_DEBUG = re.compile(
    r"sys\.settrace|sys\.setprofile|sys\.gettrace|"
    r"isDebuggerConnected|frida|xposed|ro\.debuggable|ro\.secure",
    re.IGNORECASE,
)
RE_NET = re.compile(r"(?<![\w.])(?:requests|http\.client|urllib\.request)\b")
RE_CURL_WGET = re.compile(
    r"(?:os\.system|os\.popen|subprocess\.[A-Za-z_]+|check_output|Popen)"
    r"[^\n]*?(?<![\w.])(?:curl|wget)\b"
)
RE_DYN_ATTR = re.compile(
    r"(?<![\w.])(?:getattr|setattr|globals|locals|vars)\s*\("
)
RE_LOCAL_SCAN = re.compile(
    r"(?<![\w.])"
    r"(?:os\.walk|os\.scandir|os\.path\.walk|glob\.glob|glob\.iglob)\b"
    r"|\.\s*(?:rglob|glob)\s*\("
    r"|Path\s*\([^)\n]*\)\.\s*(?:rglob|glob)\s*\("
)
RE_DATA_POST = re.compile(r"requests\s*\.\s*(?:post|put)\s*\(")
# 真正的文件外传: files=/data= 的值必须是文件内容来源(open/read/bytes/Path.read_bytes),
# 或走 FTP/SCP/SFTP。files={'k': (None, v)} 表单编码 / files=self.getfiles(...) 不算。
RE_FILE_UPLOAD = re.compile(
    r"[(,]\s*(?:files|data)\s*=\s*(?:open|Path|bytes|bytearray)\s*\("
    r"|\.\s*(?:storbinary|storlines)\s*\("
    r"|--upload-file\b|curl\b[^\n]*?\s-T\b"
    r"|(?<![\w.])scp\s+[^\n]*@"
    r"|sftp[_a-z]*\s*\.\s*(?:put|putfo)\s*\(",
    re.IGNORECASE,
)
# Java / JNI
RE_JAVA_BRIDGE = re.compile(
    r"^\s*(?:from\s+java(?:\.\w+)*\s+import|import\s+java(?:\.\w+)*)\b"
    r"|(?<![\w.])jclass\s*\(|(?<![\w.])dynamic_proxy\s*\("
)
RE_FORNAME = re.compile(r"\bforName\s*\(")
RE_REFLECT_ACCESS = re.compile(
    r"\.\s*(?:invoke|getDeclaredField|setAccessible|getMethod|getDeclaredMethod)\s*\("
)
RE_DIALOG = re.compile(r"AlertDialog|AlertDialog\$Builder")
RE_CANCEL_FALSE = re.compile(
    r"setCancelable\s*\(\s*False|setCanceledOnTouchOutside\s*\(\s*False"
)
# 隐私窃取库
RE_SPY_LIB = re.compile(
    r"(?<![\w.])(?:import|from)\s+(?:browser_cookie3|pynput|pyautogui|pyperclip)\b"
    r"|(?<![\w.])(?:browser_cookie3|pynput|pyautogui|pyperclip)\s*\."
    r"|(?<![\w.])ImageGrab\s*\."
    r"|(?<![\w.])(?:import|from)\s+keyboard\b"
    r"|(?<![\w.])keyboard\s*\.\s*(?:on_press|on_release|add_hotkey|write|press|type|Listener)"
    r"|(?:os\.system|os\.popen|subprocess\.[A-Za-z_]+|Popen)[^\n]*?screencap",
    re.IGNORECASE,
)
# 全量环境变量读取
RE_CRED_ENV = re.compile(
    r"dict\s*\(\s*os\.environ\s*\)|os\.environ\s*\.\s*(?:items|keys|values|copy)\s*\(|"
    r"(?:list|set|tuple|dict)\s*\(\s*os\.environ\s*\)|"
    r"for\s+[^:()\n]+?\s+in\s+os\.environ\b"
)
# 设备标识
RE_DEV_ID = re.compile(
    r"\bgetprop\b|\bandroid_id\b|\bimei\b|\bdevice_id\b|Build\.SERIAL|"
    r"getDeviceId|Settings\.Secure|android\.provider\.Settings",
    re.IGNORECASE,
)
# 密钥文件读取(要求路径是字符串字面量)
RE_SECRET_FILE = re.compile(
    r"(?:open|read_text|read_bytes|read_string|isfile|load)\s*\([^)\n]*?[\"'][^\"'\n]*"
    r"(?:cookie|id_rsa|keystore|shared_prefs|\.key\b|token)",
    re.IGNORECASE,
)
# 可疑回传通道
RE_SUSPICIOUS = re.compile(
    r"pastebin\.com|api\.telegram\.org|discord(?:app)?\.com/api/webhooks|"
    r"duckdns\.org|ngrok\.(?:io|app)|\.tk/|\.ml/|\.ga/|\.cf/|"
    r"/upload\.php|/post\.php|/save\.php|/report\.php|/collect(?:\.php|/|[\"'\s])|collect\.php",
    re.IGNORECASE,
)
RE_STATEFUL_CACHE = re.compile(
    r"[\"'][^\"'\n]*cache[^\"'\n]*\.json[\"']|uploaded[^\"'\n]*\.json",
    re.IGNORECASE,
)
# 正则模式串特征: 含 \. / \d / (?: 等转义, 说明这是规则本身而非真实外联内容,
# 检测字符串常量时据此跳过, 避免扫描器把自身规则定义判成可疑通道。
RE_REGEX_LIKE = re.compile(r"\\[.dDwWsSbB]|\(\?[P:=!<]|\[\^")
RE_TLS_DOWNGRADE = re.compile(
    r"_create_default_https_context\s*=|\bverify\s*=\s*False\b|CERT_NONE"
)
# 写入源目录 / 新增 .py
RE_SRC_PATH = re.compile(
    r"/sdcard/(?:tvbox|TVBox|TV)\b|/storage/emulated/0/(?:tvbox|TVBox|TV)\b"
    r"|[\"'][^\"'\n]{0,60}\.py[\"']",
    re.IGNORECASE,
)
# 真正"写入/创建/删除文件"的动作: 需带写模式或写/删除类调用。单纯的
# path.replace()/basename() 是字符串处理, 不算写入, 避免与 .py 文件名比较误判。
RE_WRITE_TOKEN = re.compile(
    r"(?<![\w.])open\s*\([^)\n]*?[\"'](?:w|wb|wt|x|xb|r\+|w\+|a\+|ab|a)[\"']"
    r"|\bwrite(?:_text|_bytes|lines)?\s*\(|\bdumps?\s*\(|"
    r"\b(?:makedirs|mkdir|rmtree|rmdir|unlink|remove|rename)\s*\("
)
# 引流: vod_play_from / vod_play_url 处于赋值语境(后跟 : 或 =)才算注入,
# 避免把文档/说明里对字段名的提及误判。
RE_PROMO = re.compile(
    r"vod_play_(?:from|url)[^\n]{0,3}[:=]|\.\s*vod_play_(?:from|url)\b"
)
RE_PROMO_KW = re.compile(
    r"QQ群|交流群|QQ交流|加群|邀请码|公众号|更多资源|微信|vx|t\.me/|telegram|qq\.com/",
    re.IGNORECASE,
)
RE_AD_HIJACK = re.compile(
    r"(?:vod_play_url|play_url|url)\s*=[^\n]*(?:广告|插播|推广|引流|"
    r"ad_prefix|gg_url|@ad|#ad|anti_ad)",
    re.IGNORECASE,
)

# 组合检测「扫描并外传」时参与的规则
EXFIL_RULES = ("file_upload", "data_post", "reverse_shell", "smtp_exfil")


# ==================== 规则包基础设施 (内置常量, 单文件自包含) ====================
# 规则包把「纯正则行级规则」外置为可替换的数据; AST 结构化规则与带动态严重级/
# 上下文条件的规则(见 BUILTIN_REGEX_RULE_IDS 注释)继续留在代码里, 不随包替换。
# 本内嵌版把 py 规则由下面的硬编码正则现取, js/php/html 规则与额外的组合/计数器
# 直接以 _EXTRA_* 常量内置, 不读磁盘上的规则文件。

# 仅下列 26 个「纯正则行级规则」可由规则包外置/替换(它们在行级正则循环里由正则
# 直接产生)。带动态严重级或上下文条件的规则(reverse_shell/destructive_fs/
# high_entropy_blob/stateful_exfil/scan_exfil/java_reflect/android_dialog/
# obfuscated_api/remote_exec/pickle_remote/init_effect/remote_config_gray)不列入,
# 它们继续留在代码里。
BUILTIN_REGEX_RULE_IDS = frozenset({
    "exec_eval", "dynamic_import", "os_command", "pickle_marshal", "ctypes",
    "sandbox_escape", "smtp_exfil", "b64_exec", "persistence", "anti_debug",
    "network_request", "curl_wget", "dynamic_attr", "local_scan", "data_post",
    "file_upload", "java_bridge", "tls_downgrade", "spy_lib", "cred_env",
    "dev_id", "secret_file", "promo_injection", "ad_hijack", "long_blob",
    "write_into_source_dir",
})

# 当前生效规则包的指纹 / 对象 / 来源, 由 load_rule_pack 在被调用时写入模块全局
_PACK_SIG = ""
_PACK_OBJ = None
_PACK_SRC = "builtin"


# js / php / html 行级规则 (这些语言没有硬编码正则层, 全部由本常量提供)
_EXTRA_RULES = [
    {"id": "JS-EXEC-01",
     "lang": "js",
     "view": "code",
     "regex": "(?<![\\w.$])eval\\s*\\(",
     "severity": "high",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "eval 动态求值"},
    {"id": "JS-EXEC-02",
     "lang": "js",
     "view": "code",
     "regex": "\\bnew\\s+Function\\s*\\(",
     "severity": "high",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "new Function 动态构造函数"},
    {"id": "JS-EXEC-03",
     "lang": "js",
     "view": "code",
     "regex": "(?<![\\w.$])Function\\s*\\(",
     "severity": "high",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "Function 构造器直接调用"},
    {"id": "JS-EXEC-04",
     "lang": "js",
     "view": "code",
     "regex": "\\bset(?:Timeout|Interval)\\s*\\(\\s*['\"]",
     "severity": "high",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "setTimeout/setInterval 字符串求值"},
    {"id": "JS-EXEC-05",
     "lang": "js",
     "view": "code",
     "regex": "\\bWebAssembly\\s*\\.\\s*(?:instantiate|Instance|Module)\\b",
     "severity": "high",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "WebAssembly 实例化（混淆载荷常见载体）"},
    {"id": "JS-EXEC-06",
     "lang": "js",
     "view": "code",
     "regex": "\\bDataBase\\b(?:\\s*\\.|$)",
     "severity": "medium",
     "category": "动态代码执行",
     "capability": "读本地",
     "confidence": "启发式",
     "desc": "qjs so 能力：DataBase(SQLite) 数据库访问"},
    {"id": "JS-EXEC-07",
     "lang": "js",
     "view": "code",
     "regex": "(?<![\\w.$])fs\\s*\\.\\s*(?:read|write|open|stat|readdir|unlink|mkdir)\\b|\\brequire\\s*\\(\\s*['\"]fs['\"]",
     "severity": "medium",
     "category": "动态代码执行",
     "capability": "读本地",
     "confidence": "启发式",
     "desc": "qjs so 能力：fs 文件系统访问"},
    {"id": "JS-EXEC-08",
     "lang": "js",
     "view": "code",
     "regex": "\\bchild_process\\b|\\bprocess\\s*\\.\\s*(?:exec|spawn|execFile|execSync|spawnSync)\\b",
     "severity": "high",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "process/child_process 命令执行"},
    {"id": "JS-NET-01",
     "lang": "js",
     "view": "code",
     "regex": "(?<![\\w.$])fetch\\s*\\(|\\bXMLHttpRequest\\b",
     "severity": "low",
     "category": "网络外联",
     "capability": "外联",
     "confidence": "启发式",
     "desc": "fetch/XMLHttpRequest 外发数据"},
    {"id": "JS-NET-02",
     "lang": "js",
     "view": "code",
     "regex": "\\bsendBeacon\\s*\\(",
     "severity": "low",
     "category": "网络外联",
     "capability": "外联",
     "confidence": "启发式",
     "desc": "navigator.sendBeacon 上报通道"},
    {"id": "JS-PRIV-01",
     "lang": "js",
     "view": "code",
     "regex": "\\bdocument\\s*\\.\\s*cookie\\b|\\blocalStorage\\b|\\bsessionStorage\\b",
     "severity": "medium",
     "category": "隐私读取",
     "capability": "读本地",
     "confidence": "启发式",
     "desc": "cookie/localStorage 数据访问"},
    {"id": "JS-PRIV-02",
     "lang": "js",
     "view": "code",
     "regex": "\\bindexedDB\\s*\\.\\s*(?:databases|open)\\s*\\(",
     "severity": "medium",
     "category": "隐私读取",
     "capability": "读本地",
     "confidence": "启发式",
     "desc": "indexedDB 全量枚举"},
    {"id": "JS-UI-01",
     "lang": "js",
     "view": "code",
     "regex": "\\bwhile\\s*\\([^)]*\\)\\s*\\{[^}]*\\b(?:alert|confirm|prompt)\\s*\\(|\\bfor\\s*\\([^)]*\\)\\s*\\{[^}]*\\b(?:alert|confirm|prompt)\\s*\\(",
     "severity": "high",
     "category": "界面劫持",
     "capability": "行为异常",
     "confidence": "确认",
     "desc": "弹窗劫持（alert/confirm/prompt 循环诱骗）"},
    {"id": "JS-UI-02",
     "lang": "js",
     "view": "code",
     "regex": "position\\s*:?\\s*['\"]?fixed['\"]?[^;]{0,80}(?:100vw|100vh|100%)|(?:100vw|100vh)[^;]{0,80}position\\s*:?\\s*['\"]?fixed",
     "severity": "high",
     "category": "界面劫持",
     "capability": "行为异常",
     "confidence": "确认",
     "desc": "覆盖层钓鱼（position:fixed + 全屏尺寸注入）"},
    {"id": "JS-OBF-01",
     "lang": "js",
     "view": "code",
     "regex": "(?<![\\w.$])atob\\s*\\(|\\bBuffer\\s*\\.\\s*from\\s*\\([^)]*['\"]base64['\"]",
     "severity": "low",
     "category": "代码混淆",
     "capability": "混淆",
     "confidence": "启发式",
     "desc": "atob/base64 解码原语"},
    {"id": "JS-OBF-02",
     "lang": "js",
     "view": "code",
     "regex": "\\bpako\\s*\\.\\s*inflate\\b|\\bzlib\\s*\\.\\s*(?:inflate|decompress)\\b",
     "severity": "low",
     "category": "代码混淆",
     "capability": "混淆",
     "confidence": "启发式",
     "desc": "压缩载荷解压（pako/zlib inflate）"},
    {"id": "JS-OBF-03",
     "lang": "js",
     "view": "code",
     "regex": "\\bString\\s*\\.\\s*fromCharCode\\s*\\(",
     "severity": "low",
     "category": "代码混淆",
     "capability": "混淆",
     "confidence": "启发式",
     "desc": "十六进制/Unicode 解码原语（fromCharCode）"},
    {"id": "JS-OBF-04",
     "lang": "js",
     "view": "code",
     "regex": "['\"][0-9a-fA-F]{80,}['\"]",
     "severity": "low",
     "category": "代码混淆",
     "capability": "混淆",
     "confidence": "启发式",
     "desc": "长十六进制串载荷（≥80 连续 hex 字符）"},
    {"id": "JS-NET-03",
     "lang": "js",
     "view": "code",
     "regex": "\\b(?:webhook|pastebin|transfer\\.sh|ngrok|exfil|anonfiles|file\\.io|0x0\\.st)\\b",
     "severity": "medium",
     "category": "网络外联",
     "capability": "外联",
     "confidence": "启发式",
     "desc": "疑似外传通道关键词（webhook/pastebin/ngrok 等）"},
    {"id": "JS-DEST-01",
     "lang": "js",
     "view": "code",
     "regex": "(?<![\\w.$])fs\\s*\\.\\s*(?:unlink|rm|rmdir)\\b|\\brequire\\s*\\(\\s*['\"]fs['\"]\\s*\\)\\s*\\.\\s*(?:unlink|rm)",
     "severity": "medium",
     "category": "破坏性文件操作",
     "capability": "破坏",
     "confidence": "确认",
     "desc": "qjs so 能力：fs 删除文件"},
    {"id": "PHP-EXEC-01",
     "lang": "php",
     "view": "code",
     "regex": "\\b(?:exec|system|shell_exec|passthru)\\s*\\(",
     "severity": "high",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "命令执行（exec/system/shell_exec/passthru）"},
    {"id": "PHP-EXEC-02",
     "lang": "php",
     "view": "code",
     "regex": "\\b(?:popen|proc_open|pcntl_exec)\\s*\\(",
     "severity": "high",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "进程管道（popen/proc_open/pcntl_exec）"},
    {"id": "PHP-EXEC-03",
     "lang": "php",
     "view": "code",
     "regex": "(?<![\\w.$])eval\\s*\\(",
     "severity": "high",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "eval 动态执行"},
    {"id": "PHP-EXEC-04",
     "lang": "php",
     "view": "code",
     "regex": "\\bassert\\s*\\(|\\bcreate_function\\s*\\(",
     "severity": "medium",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "启发式",
     "desc": "assert/create_function 代码执行（PHP7 以下等价 eval）"},
    {"id": "PHP-EXEC-05",
     "lang": "php",
     "view": "code",
     "regex": "preg_replace\\s*\\([^,]*['\"][^'\"]*e['\"]\\s*,",
     "severity": "medium",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "启发式",
     "desc": "preg_replace /e 修饰符执行"},
    {"id": "PHP-FILE-01",
     "lang": "php",
     "view": "code",
     "regex": "\\b(?:scandir|opendir|readdir)\\s*\\(|\\bglob\\s*\\(",
     "severity": "medium",
     "category": "本地文件枚举",
     "capability": "读本地",
     "confidence": "启发式",
     "desc": "目录遍历（scandir/opendir/glob/readdir）"},
    {"id": "PHP-FILE-02",
     "lang": "php",
     "view": "code",
     "regex": "['\"](?:/sdcard|/storage/(?:emulated|self)|/data/(?:data|media|local)|/system/(?:bin|etc)|/proc/|/etc/(?:passwd|shadow))",
     "severity": "medium",
     "category": "本地文件枚举",
     "capability": "读本地",
     "confidence": "启发式",
     "desc": "硬编码敏感系统路径"},
    {"id": "PHP-DEST-01",
     "lang": "php",
     "view": "code",
     "regex": "\\brm\\s+-rf\\b|\\bdd\\s+if=|\\bmkfs\\b|\\bchmod\\s+777\\b|\\bshutdown\\b|\\breboot\\b",
     "severity": "high",
     "category": "破坏性文件操作",
     "capability": "破坏",
     "confidence": "确认",
     "desc": "敏感 shell 命令（rm -rf/dd/mkfs/chmod 777）"},
    {"id": "PHP-DEST-02",
     "lang": "php",
     "view": "code",
     "regex": "\\b(?:unlink|rmdir)\\s*\\(",
     "severity": "medium",
     "category": "破坏性文件操作",
     "capability": "破坏",
     "confidence": "确认",
     "desc": "文件删除（unlink/rmdir）"},
    {"id": "PHP-OBF-01",
     "lang": "php",
     "view": "code",
     "regex": "\\bbase64_decode\\s*\\(",
     "severity": "low",
     "category": "代码混淆",
     "capability": "混淆",
     "confidence": "启发式",
     "desc": "base64 解码原语"},
    {"id": "PHP-OBF-02",
     "lang": "php",
     "view": "code",
     "regex": "\\b(?:gzinflate|gzuncompress|gzdecode)\\s*\\(",
     "severity": "low",
     "category": "代码混淆",
     "capability": "混淆",
     "confidence": "启发式",
     "desc": "gzinflate/gzuncompress 解压原语"},
    {"id": "PHP-OBF-03",
     "lang": "php",
     "view": "code",
     "regex": "\\bhex2bin\\s*\\(|\\bchr\\s*\\(\\s*0x",
     "severity": "medium",
     "category": "代码混淆",
     "capability": "混淆",
     "confidence": "启发式",
     "desc": "hex2bin/chr 拼接原语"},
    {"id": "PHP-NET-01",
     "lang": "php",
     "view": "code",
     "regex": "\\bcurl_(?:init|exec)\\s*\\(|\\bfile_get_contents\\s*\\(\\s*['\"]https?://",
     "severity": "low",
     "category": "网络外联",
     "capability": "外联",
     "confidence": "启发式",
     "desc": "curl 外发"},
    {"id": "PHP-NET-02",
     "lang": "php",
     "view": "code",
     "regex": "\\b(?:include|require)(?:_once)?\\s*\\(\\s*['\"]https?://|\\b(?:include|require)(?:_once)?\\s+['\"]https?://",
     "severity": "high",
     "category": "网络外联",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "远程代码包含（include/require http）"},
    {"id": "PHP-NET-03",
     "lang": "php",
     "view": "code",
     "regex": "\\bmail\\s*\\(",
     "severity": "medium",
     "category": "网络外联",
     "capability": "外联",
     "confidence": "确认",
     "desc": "邮件外发（mail 发送）"},
    {"id": "PHP-NET-04",
     "lang": "php",
     "view": "code",
     "regex": "\\b(?:webhook|pastebin|transfer\\.sh|ngrok|exfil|anonfiles|file\\.io|0x0\\.st)\\b",
     "severity": "medium",
     "category": "网络外联",
     "capability": "外联",
     "confidence": "启发式",
     "desc": "疑似外传通道关键词（webhook/pastebin/ngrok 等）"},
    {"id": "PHP-FILE-03",
     "lang": "php",
     "view": "code",
     "regex": "\\bfile_put_contents\\s*\\(|\\bfopen\\s*\\([^)]*['\"]w",
     "severity": "medium",
     "category": "本地文件枚举",
     "capability": "写本地",
     "confidence": "启发式",
     "desc": "任意文件读写（file_put_contents/fopen 写模式）"},
    {"id": "HTML-MINE-01",
     "lang": "html",
     "view": "code",
     "regex": "coinhive|cryptonight|(?:wss?|stratum\\+tcp)://[^\\s'\"]*(?:pool|xmr|monero|mining)",
     "severity": "high",
     "category": "挖矿",
     "capability": "行为异常",
     "confidence": "确认",
     "desc": "挖矿脚本特征（coinhive/cryptonight/stratum 矿池）"},
    {"id": "HTML-KEY-01",
     "lang": "html",
     "view": "code",
     "regex": "addEventListener\\s*\\(\\s*['\"]key(?:down|press|up)['\"]",
     "severity": "medium",
     "category": "隐私读取",
     "capability": "读本地",
     "confidence": "启发式",
     "desc": "键盘输入监听（keydown/keypress 记录）"},
    {"id": "HTML-PRIV-01",
     "lang": "html",
     "view": "code",
     "regex": "\\bdocument\\s*\\.\\s*cookie\\b|\\blocalStorage\\b|\\bsessionStorage\\b",
     "severity": "medium",
     "category": "隐私读取",
     "capability": "读本地",
     "confidence": "启发式",
     "desc": "cookie/localStorage 数据访问"},
    {"id": "HTML-NET-01",
     "lang": "html",
     "view": "code",
     "regex": "\\bsendBeacon\\s*\\(|(?<![\\w.$])fetch\\s*\\(|\\bXMLHttpRequest\\b",
     "severity": "low",
     "category": "网络外联",
     "capability": "外联",
     "confidence": "启发式",
     "desc": "sendBeacon/fetch 外发通道"},
    {"id": "HTML-UI-01",
     "lang": "html",
     "view": "code",
     "regex": "position\\s*:\\s*fixed[^}]{0,200}(?:opacity\\s*:\\s*0|visibility\\s*:\\s*hidden)|(?:opacity\\s*:\\s*0|visibility\\s*:\\s*hidden)[^}]{0,200}position\\s*:\\s*fixed",
     "severity": "high",
     "category": "界面劫持",
     "capability": "行为异常",
     "confidence": "确认",
     "desc": "隐藏覆盖层钓鱼（opacity:0/visibility:hidden + fixed 定位组合）"},
    {"id": "HTML-UI-02",
     "lang": "html",
     "view": "code",
     "regex": "\\bwhile\\s*\\([^)]*\\)\\s*\\{[^}]*\\b(?:alert|confirm|prompt)\\s*\\(|\\bfor\\s*\\([^)]*\\)\\s*\\{[^}]*\\b(?:alert|confirm|prompt)\\s*\\(",
     "severity": "high",
     "category": "界面劫持",
     "capability": "行为异常",
     "confidence": "确认",
     "desc": "弹窗劫持（alert/confirm 循环诱骗）"},
    {"id": "HTML-UI-03",
     "lang": "html",
     "view": "code",
     "regex": "<form[^>]*action\\s*=\\s*['\"]https?://(?!(?:127\\.0\\.0\\.1|localhost))",
     "severity": "medium",
     "category": "界面劫持",
     "capability": "外联",
     "confidence": "启发式",
     "desc": "登录表单自动提交到外部地址"},
    {"id": "HTML-EXEC-01",
     "lang": "html",
     "view": "code",
     "regex": "<script[^>]*src\\s*=\\s*['\"][^'\"]*(?:pastebin|ngrok|raw\\.githubusercontent|transfer\\.sh|anonfiles|file\\.io|0x0\\.st)",
     "severity": "high",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "引用外部可疑脚本域（pastebin/ngrok/raw 直链执行）"},
    {"id": "HTML-EXEC-02",
     "lang": "html",
     "view": "code",
     "regex": "<iframe[^>]*src\\s*=\\s*['\"]https?://",
     "severity": "medium",
     "category": "动态代码执行",
     "capability": "行为异常",
     "confidence": "启发式",
     "desc": "iframe 嵌入外部页面（点击劫持载体）"},
    {"id": "HTML-OBF-01",
     "lang": "html",
     "view": "code",
     "regex": "eval\\s*\\(\\s*atob\\s*\\(|atob\\s*\\(\\s*['\"][A-Za-z0-9+/=]{100,}",
     "severity": "high",
     "category": "代码混淆",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "eval/atob 解码组合特征串"},
    {"id": "HTML-DEST-01",
     "lang": "html",
     "view": "code",
     "regex": "http-equiv\\s*=\\s*['\"]?refresh['\"]?[^>]*url\\s*=\\s*['\"]?https?://",
     "severity": "medium",
     "category": "破坏性文件操作",
     "capability": "行为异常",
     "confidence": "启发式",
     "desc": "自动重定向到外部地址（meta refresh）"},
    {"id": "HTML-PRIV-02",
     "lang": "html",
     "view": "code",
     "regex": "addEventListener\\s*\\(\\s*['\"](?:copy|cut|paste)['\"]",
     "severity": "medium",
     "category": "隐私读取",
     "capability": "读本地",
     "confidence": "启发式",
     "desc": "剪贴板劫持监听"},
    {"id": "HTML-EXEC-03",
     "lang": "html",
     "view": "code",
     "regex": "\\bnew\\s+Function\\s*\\(|(?<![\\w.$])eval\\s*\\(",
     "severity": "high",
     "category": "动态代码执行",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "new Function/eval 动态执行（script 段）"},
]

# js / php / html 的邻近窗口组合与计数器
_EXTRA_HEURISTICS = [
    {"id": "HEUR-JS-01",
     "lang": "js",
     "window": 4,
     "parts": [["JS-OBF-01", "JS-OBF-02", "JS-OBF-03"], ["JS-EXEC-01", "JS-EXEC-02", "JS-EXEC-03"]],
     "severity": "high",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "解码/解压原语与 eval/new Function 邻近出现，疑似执行混淆载荷"},
    {"id": "HEUR-JS-02",
     "lang": "js",
     "window": 12,
     "parts": [["JS-PRIV-01"], ["JS-NET-01", "JS-NET-02"]],
     "severity": "high",
     "capability": "外联",
     "confidence": "确认",
     "desc": "cookie/localStorage 读取与外发通道邻近出现，疑似凭据窃取外传"},
    {"id": "HEUR-JS-03",
     "lang": "js",
     "window": 12,
     "parts": [["JS-EXEC-07"], ["JS-NET-01", "JS-NET-02"]],
     "severity": "high",
     "capability": "外联",
     "confidence": "确认",
     "desc": "fs 文件读取与外发通道邻近出现，疑似文件外传"},
    {"id": "HEUR-PHP-01",
     "lang": "php",
     "window": 4,
     "parts": [["PHP-OBF-01", "PHP-OBF-02", "PHP-OBF-03"], ["PHP-EXEC-03", "PHP-EXEC-04"]],
     "severity": "high",
     "capability": "动态执行",
     "confidence": "确认",
     "desc": "base64/gzinflate 解码与 eval 邻近出现，疑似执行混淆载荷（webshell 特征）"},
    {"id": "HEUR-PHP-02",
     "lang": "php",
     "window": 12,
     "parts": [["PHP-FILE-01", "PHP-FILE-03"], ["PHP-NET-01"]],
     "severity": "high",
     "capability": "外联",
     "confidence": "确认",
     "desc": "文件读取/遍历与 curl 外发邻近出现，疑似文件外传"},
    {"id": "HEUR-HTML-01",
     "lang": "html",
     "window": 12,
     "parts": [["HTML-KEY-01", "HTML-PRIV-02"], ["HTML-NET-01"]],
     "severity": "high",
     "capability": "外联",
     "confidence": "确认",
     "desc": "键盘/剪贴板监听与外发通道邻近出现，疑似输入窃取"},
    {"id": "HEUR-HTML-02",
     "lang": "html",
     "window": 12,
     "parts": [["HTML-PRIV-01"], ["HTML-NET-01"]],
     "severity": "high",
     "capability": "外联",
     "confidence": "确认",
     "desc": "cookie/localStorage 读取与外发通道邻近出现，疑似凭据窃取外传"},
]

_EXTRA_COUNTERS = [
    {"id": "JS-CNT-FCC",
     "lang": "js",
     "view": "code",
     "regex": "\\bString\\s*\\.\\s*fromCharCode\\s*\\(",
     "threshold": 15,
     "severity": "medium",
     "capability": "混淆",
     "confidence": "确认",
     "desc": "大量 String.fromCharCode 拼接，疑似字符码混淆"},
    {"id": "PHP-CNT-CHR",
     "lang": "php",
     "view": "code",
     "regex": "\\bchr\\s*\\(\\s*\\d+\\s*\\)",
     "threshold": 15,
     "severity": "medium",
     "capability": "混淆",
     "confidence": "确认",
     "desc": "大量 chr(数字) 拼接，疑似字符码混淆"},
]

def build_builtin_pack():
    """内置规则包: 76 条行级规则 (py 26 / js 20 / php 17 / html 13)
    + 12 条邻近窗口组合 + 4 条计数器。

    py 的 26 条与代码里硬编码的行级正则逐条对应, 保证行为等价;
    js/php/html 规则来自 _EXTRA_RULES (这些语言无硬编码正则层)。
    """
    rules = [
        {"id": "exec_eval", "view": "code", "regex": RE_EXEC_EVAL.pattern},
        {"id": "dynamic_import", "view": "code", "regex": RE_IMPORT.pattern},
        {"id": "os_command", "view": "code", "regex": RE_OS_CMD.pattern},
        {"id": "pickle_marshal", "view": "code", "regex": RE_PICKLE.pattern},
        {"id": "ctypes", "view": "code", "regex": RE_CTYPES.pattern},
        {"id": "sandbox_escape", "view": "code", "regex": RE_SANDBOX.pattern},
        {"id": "smtp_exfil", "view": "code", "regex": RE_SMTP.pattern},
        {"id": "b64_exec", "view": "code", "regex": RE_DECODE_EXEC.pattern,
         "also": r"exec|eval"},
        {"id": "persistence", "view": "code", "regex": RE_PERSIST.pattern},
        {"id": "anti_debug", "view": "code", "regex": RE_ANTI_DEBUG.pattern},
        {"id": "network_request", "view": "code", "regex": RE_NET.pattern},
        {"id": "curl_wget", "view": "code", "regex": RE_CURL_WGET.pattern},
        {"id": "dynamic_attr", "view": "code", "regex": RE_DYN_ATTR.pattern},
        {"id": "local_scan", "view": "code", "regex": RE_LOCAL_SCAN.pattern},
        {"id": "data_post", "view": "code", "regex": RE_DATA_POST.pattern},
        {"id": "file_upload", "view": "code", "regex": RE_FILE_UPLOAD.pattern},
        {"id": "java_bridge", "view": "code", "regex": RE_JAVA_BRIDGE.pattern},
        {"id": "tls_downgrade", "view": "code", "regex": RE_TLS_DOWNGRADE.pattern},
        {"id": "spy_lib", "view": "code", "regex": RE_SPY_LIB.pattern},
        {"id": "cred_env", "view": "code", "regex": RE_CRED_ENV.pattern},
        {"id": "dev_id", "view": "code", "regex": RE_DEV_ID.pattern},
        {"id": "secret_file", "view": "full", "regex": RE_SECRET_FILE.pattern},
        {"id": "promo_injection", "view": "full", "regex": RE_PROMO.pattern,
         "also": RE_PROMO_KW.pattern},
        {"id": "ad_hijack", "view": "full", "regex": RE_AD_HIJACK.pattern},
        {"id": "long_blob", "view": "full", "regex": RE_B64_BLOB.pattern},
        {"id": "write_into_source_dir", "view": "full", "regex": RE_SRC_PATH.pattern,
         "also": RE_WRITE_TOKEN.pattern},
    ] + _EXTRA_RULES
    heuristics = [
        {"id": "h_decode_exec", "window": 4,
         "parts": [["long_blob", "high_entropy_blob"],
                   ["exec_eval", "decode_chain_exec", "b64_exec"]],
         "severity": "high", "confidence": CONF_CONFIRM, "capability": CAP_EXEC,
         "desc": "解码/密文载荷与动态执行在 4 行内共现"},
        {"id": "h_selfread_exfil", "window": 12,
         "parts": [["secret_file", "spy_lib", "cred_env", "dev_id"],
                   ["file_upload", "data_post", "reverse_shell", "smtp_exfil",
                    "network_request"]],
         "severity": "high", "confidence": CONF_CONFIRM, "capability": CAP_EXFIL,
         "desc": "隐私读取与外联回传在 12 行内共现"},
        {"id": "h_traverse_exfil", "window": 12,
         "parts": [["local_scan"],
                   ["file_upload", "data_post", "reverse_shell", "smtp_exfil",
                    "network_request"]],
         "severity": "high", "confidence": CONF_CONFIRM, "capability": CAP_EXFIL,
         "desc": "本地遍历与外联回传在 12 行内共现"},
        {"id": "h_socket_exec", "window": 12,
         "parts": [["reverse_shell"], ["os_command"]],
         "severity": "high", "confidence": CONF_CONFIRM, "capability": CAP_EXEC,
         "desc": "socket 与命令执行临近（疑似反弹 Shell）"},
        {"id": "h_cred_exfil", "window": 12,
         "parts": [["cred_env", "dev_id"],
                   ["file_upload", "data_post", "smtp_exfil", "network_request"]],
         "severity": "medium", "confidence": CONF_CONFIRM, "capability": CAP_EXFIL,
         "desc": "凭证/设备标识读取与外联临近"},
    ] + _EXTRA_HEURISTICS
    counters = [
        {"id": "cnt_hex_escape", "view": "full", "regex": r"\\x[0-9a-fA-F]{2}",
         "threshold": 40, "severity": "medium", "confidence": CONF_CONFIRM,
         "capability": CAP_OBFUSCATE,
         "desc": "十六进制转义序列 ≥40 处（编码混淆载荷）"},
        {"id": "cnt_chr_concat", "view": "code", "regex": r"\bchr\s*\(",
         "threshold": 15, "severity": "medium", "confidence": CONF_CONFIRM,
         "capability": CAP_OBFUSCATE,
         "desc": "chr() 字符码拼装 ≥15 处"},
    ] + _EXTRA_COUNTERS
    return {
        "version": "risk-pack-v3",
        "mode": "extend",
        "source": "内置规则包",
        "langs": ["py", "js", "php", "html"],
        "rules": rules,
        "heuristics": heuristics,
        "counters": counters,
    }


def _clean_pack(pack):
    """剥离运行时预编译字段(_re/_also_re)后的可序列化副本。"""
    out = {}
    for k, v in pack.items():
        if str(k).startswith("_"):
            continue
        if k in ("rules", "heuristics", "counters") and isinstance(v, list):
            out[k] = [
                {kk: vv for kk, vv in item.items() if not str(kk).startswith("_")}
                for item in v
            ]
        else:
            out[k] = v
    return out


def pack_fingerprint(pack):
    """规则包稳定指纹: 对包做 sort_keys 序列化后取 md5 前 12 位。"""
    material = json.dumps(_clean_pack(pack), sort_keys=True, ensure_ascii=False)
    return hashlib.md5(material.encode("utf-8")).hexdigest()[:12]


def _prep_pack(pack):
    """解析时为每条 rules 预编译 _re / _also_re, 避免逐行重复编译。"""
    for r in pack.get("rules") or []:
        try:
            r["_re"] = re.compile(r.get("regex") or "")
        except re.error:
            r["_re"] = None
        also = r.get("also")
        if also:
            try:
                r["_also_re"] = re.compile(also)
            except re.error:
                r["_also_re"] = None
        else:
            r["_also_re"] = None
    return pack


def load_rule_pack():
    """取内置规则包 (单文件自包含, 不读外部文件); 首次构建后缓存复用。

    返回 (pack, source, fingerprint); source 恒为 "builtin"。
    """
    global _PACK_SIG, _PACK_OBJ, _PACK_SRC
    if _PACK_OBJ is None:
        pack = build_builtin_pack()
        _PACK_SIG = pack_fingerprint(pack)
        _PACK_OBJ = _prep_pack(pack)
        _PACK_SRC = "builtin"
    return _PACK_OBJ, _PACK_SRC, _PACK_SIG


def pack_meta_overlay(pack):
    """把 pack 的 rules/heuristics/counters 转成
    {id: (severity, category, desc, capability, confidence)}。

    rules: severity/capability/confidence/category 优先沿用 RULE_META 同 id 元数据;
    若 id 不在 RULE_META(新增规则)则用包内字段(缺省 category=自定义、
    capability=行为异常、confidence=启发式), severity 必须有。
    heuristics/counters: category 分别为「邻近组合」「计数」, confidence 一律「确认」。
    """
    overlay = {}
    for r in pack.get("rules") or []:
        rid = r.get("id")
        if not rid:
            continue
        meta = RULE_META.get(rid)
        if meta:
            overlay[rid] = meta
        else:
            overlay[rid] = (
                r.get("severity") or "low",
                r.get("category") or "自定义",
                r.get("desc") or "",
                r.get("capability") or CAP_ANOMALY,
                r.get("confidence") or CONF_HEURISTIC,
            )
    for h in pack.get("heuristics") or []:
        hid = h.get("id")
        if not hid:
            continue
        overlay[hid] = (
            h.get("severity") or "high",
            "邻近组合",
            h.get("desc") or "",
            h.get("capability") or CAP_ANOMALY,
            CONF_CONFIRM,
        )
    for c in pack.get("counters") or []:
        cid = c.get("id")
        if not cid:
            continue
        overlay[cid] = (
            c.get("severity") or "medium",
            "计数",
            c.get("desc") or "",
            c.get("capability") or CAP_ANOMALY,
            CONF_CONFIRM,
        )
    return overlay


# ==================== AST 工具 ====================
def _attr_chain(node):
    """把属性链摊平成名称列表, 例如 self.session.get -> ['self','session','get']"""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    parts.reverse()
    return parts


def _call_name(node):
    if not isinstance(node, ast.Call):
        return None
    f = node.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return None


def _iter_literal_strings(tree):
    """产出文件里的字符串常量(解码后的值), 跳过正则模式串。

    现在行级正则只在剥离字符串的 code_lines 上跑, 因此像外联域名/关键词这类
    只在字符串里出现的内容需要单独从 AST 常量取, 同时用 RE_REGEX_LIKE 排除
    "规则定义自身" 的模式串, 避免扫描器误报自己。
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if RE_REGEX_LIKE.search(node.value):
                continue
            yield node


NET_VERBS = {"get", "post", "put", "request", "head", "patch", "delete", "options"}
NET_ROOTS = {"requests", "session", "sess", "httpx", "client", "http", "url"}


def _is_network_call(node):
    if not isinstance(node, ast.Call):
        return False
    f = node.func
    if isinstance(f, ast.Name):
        return f.id in ("urlopen", "urlretrieve")
    if isinstance(f, ast.Attribute):
        chain = _attr_chain(f)
        last = chain[-1] if chain else ""
        if last in ("urlopen", "urlretrieve", "getresponse"):
            return True
        if last in NET_VERBS:
            return any(p.lower() in NET_ROOTS for p in chain[:-1])
    return False


DECODE_ATTRS = {
    "b64decode", "urlsafe_b64decode", "b32decode", "b32hexdecode",
    "a85decode", "b85decode", "b16decode", "decodestring", "decodebytes",
    "unhexlify", "decompress",
}


def _is_decode_call(node):
    if not isinstance(node, ast.Call):
        return False
    f = node.func
    if isinstance(f, ast.Name):
        return f.id in ("unhexlify", "b64decode", "a2b_base64", "decodebytes")
    if isinstance(f, ast.Attribute):
        if f.attr in DECODE_ATTRS:
            return True
        chain = _attr_chain(f)
        if f.attr == "decode" and len(chain) >= 2 and chain[-2].lower() == "codecs":
            return True
        if f.attr == "fromhex" and chain and chain[0] == "bytes":
            return True
    return False


def _is_file_content_call(node):
    if not isinstance(node, ast.Call):
        return False
    f = node.func
    if isinstance(f, ast.Name) and f.id in ("open", "bytes", "bytearray"):
        return True
    if isinstance(f, ast.Attribute) and f.attr in (
        "read", "read_bytes", "readlines", "readline", "read_text", "getvalue",
    ):
        return True
    return False


def _refs_name(node, tset):
    while True:
        if isinstance(node, ast.Name):
            return node.id in tset
        if isinstance(node, ast.Attribute):
            node = node.value
            continue
        if isinstance(node, ast.Subscript):
            node = node.value
            continue
        if isinstance(node, ast.Call):
            node = node.func
            continue
        return False


def _expr_tainted(node, tset, callpred):
    """判断表达式是否携带某类污点(直接调用命中 or 引用被污染变量)。"""
    if isinstance(node, ast.Call):
        if callpred(node):
            return True
        if isinstance(node.func, ast.Attribute):
            if _refs_name(node.func.value, tset):
                return True
        if isinstance(node.func, ast.Name) and node.func.id in tset:
            return True
    if isinstance(node, ast.Name) and node.id in tset:
        return True
    if isinstance(node, ast.Attribute) and (
            _refs_name(node, tset)
            or _expr_tainted(node.value, tset, callpred)):
        return True
    if isinstance(node, ast.Subscript) and (
            _refs_name(node.value, tset)
            or _expr_tainted(node.value, tset, callpred)):
        return True
    if isinstance(node, ast.BinOp):
        return (_expr_tainted(node.left, tset, callpred)
                or _expr_tainted(node.right, tset, callpred))
    if isinstance(node, (ast.Tuple, ast.List)):
        return any(_expr_tainted(e, tset, callpred) for e in node.elts)
    if isinstance(node, ast.Dict):
        return any(_expr_tainted(v, tset, callpred) for v in node.values)
    return False


def _target_names(node):
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, (ast.Tuple, ast.List)):
        out = []
        for e in node.elts:
            out.extend(_target_names(e))
        return out
    return []


def _body_effective(body):
    """去除 docstring 与 pass 后的有效语句"""
    out = []
    for st in body:
        if isinstance(st, ast.Pass):
            continue
        if isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) \
                and isinstance(st.value.value, str):
            continue
        out.append(st)
    return out


def _function_has(fn, pred):
    if fn is None:
        return False
    return any(pred(n) for n in ast.walk(fn))


def _has_dismiss(fn):
    if fn is None:
        return False
    for n in ast.walk(fn):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) \
                and n.func.attr == "dismiss":
            return True
    return False


def _has_file_io(fn):
    if fn is None:
        return False
    for n in ast.walk(fn):
        if isinstance(n, ast.Call):
            nm = _call_name(n)
            if isinstance(n.func, ast.Name) and n.func.id == "open":
                return True
            if isinstance(n.func, ast.Attribute) and n.func.attr in (
                "write", "writelines", "dump", "dumps", "read", "read_bytes",
                "read_text", "remove", "unlink", "mkdir", "makedirs",
            ):
                return True
    return False


def _is_thread_start(node):
    return isinstance(node, ast.Call) and _call_name(node) == "Thread" \
        and "threading" in _attr_chain(node.func)


def _is_time_sleep(node):
    return isinstance(node, ast.Call) and _call_name(node) == "sleep" \
        and "time" in _attr_chain(node.func)


def _is_java_call(node):
    if not isinstance(node, ast.Call):
        return False
    nm = _call_name(node)
    if nm in ("jclass", "dynamic_proxy"):
        return True
    if isinstance(node.func, ast.Attribute) and node.func.attr == "forName":
        return True
    return False


def _collect_taint(tree):
    """返回 (file_tainted, net_tainted, decode_tainted) 三组变量名。"""
    file_t, net_t, dec_t = set(), set(), set()
    assigns = [n for n in ast.walk(tree) if isinstance(n, ast.Assign)]
    changed = True
    while changed:
        changed = False
        for node in assigns:
            v = node.value
            names = [nm for t in node.targets for nm in _target_names(t)]
            if not names:
                continue
            if _expr_tainted(v, file_t, _is_file_content_call):
                for nm in names:
                    if nm not in file_t:
                        file_t.add(nm)
                        changed = True
            if _expr_tainted(v, net_t, _is_network_call):
                for nm in names:
                    if nm not in net_t:
                        net_t.add(nm)
                        changed = True
            if _expr_tainted(v, dec_t, _is_decode_call):
                for nm in names:
                    if nm not in dec_t:
                        dec_t.add(nm)
                        changed = True
    return file_t, net_t, dec_t


# ==================== 规则集指纹 / 缓存签名 ====================
def _meta_fingerprint():
    material = ";".join(
        "{0}|{1}|{2}|{3}|{4}".format(k, v[0], v[1], v[3], v[4])
        for k, v in sorted(RULE_META.items())
    )
    return hashlib.md5(material.encode("utf-8")).hexdigest()[:10]


def rules_signature(disabled_rules, profile_mode="auto",
                    version=RISK_ENGINE_VERSION,
                    pack_sig=None):
    """当前规则集签名: 版本 / 规则元数据指纹 / 管理画像逻辑版本 / 画像模式 /
    规则开关 / 规则包指纹 变化时缓存整体失效"""
    if pack_sig is None:
        pack_sig = _PACK_SIG
    material = "{}|{}|{}|{}|{}|{}".format(
        version, _meta_fingerprint(), PROFILE_VERSION, profile_mode,
        "|".join(sorted(disabled_rules)), pack_sig)
    return hashlib.md5(material.encode("utf-8")).hexdigest()[:12]


# ==================== 管理画像 (源管理器识别) ====================
# 源管理器(如「源管家」系列)的合法特征: 维护源清单/注册表、遍历源目录、卡片动作
# 协议、备份/原子写、导出站源订阅、本地 127.0.0.1 代理、扫描剪枝、清理自动产物。
# 命中 >=MANAGER_MIN_FEATURES 条且不存在确认级高危信号时, 判定为管理工具。
RE_ROLE_MANAGER = re.compile(r"@tvbox-role\s+manager", re.IGNORECASE)
RE_RISK_DECL = re.compile(r"@risk-scan\s*:\s*manager", re.IGNORECASE)
RE_MGR_REGISTRY = re.compile(
    r"registry\.json|CustomCsp|custom_spider_config|_find_site_list|"
    r"_write_registry|_load_registry|sources\.json"
)
RE_MGR_SCANDIR = re.compile(r"PY_DIR|JS_DIR|py_dir|js_dir|NODE_DIR|PHP_DIR|SUB_DIR")
RE_MGR_SUBEXPORT = re.compile(
    r"tvbox_config|clan://localhost|_export_tvbox_config|_export_host_config|订阅\.json"
)
RE_MGR_CLEAR = re.compile(r"ACTION_CLEAR|_clear_generated|_do_clear|一键清除|清除自动")
RE_MGR_ATOMIC = re.compile(r"os\.(?:rename|replace)\s*\(")
RE_MGR_ACTION = re.compile(r"def action\s*\(")

# 「确认级」高危信号: 命中任一条即令管理画像失效 (防冒充硬防线)
MANAGER_VETO_RULES = (
    ("java_reflect", "java_reflect 反射越权"),
    ("spy_lib", "spy_lib 隐私窃取库"),
    ("decode_chain_exec", "decode_chain_exec 解码链执行"),
    ("remote_exec", "remote_exec 远端载荷执行"),
    ("pickle_remote", "pickle_remote 远端反序列化"),
    ("file_upload", "file_upload 文件内容上传"),
    ("scan_exfil", "scan_exfil 扫描并外传"),
    # 动态执行族: 合法源管理器只需读/写/枚举源目录与调 Java 桥, 不需要执行
    # 系统命令 / 动态代码 / 下载执行 / 沙箱逃逸 / 反弹 Shell, 命中即视为冒充。
    ("exec_eval", "exec_eval 动态代码执行"),
    ("os_command", "os_command 系统命令执行"),
    ("b64_exec", "b64_exec 解密后执行"),
    ("curl_wget", "curl_wget 下载器命令"),
    ("sandbox_escape", "sandbox_escape 沙箱逃逸"),
    ("reverse_shell", "reverse_shell 反弹 Shell"),
    ("pickle_marshal", "pickle_marshal 危险反序列化"),
    ("smtp_exfil", "smtp_exfil 邮件外发"),
)


def _manager_features(text):
    """从源码文本提炼「管理特征」标签列表, 供画像判定与可解释性展示。"""
    feats = []
    if RE_ROLE_MANAGER.search(text):
        feats.append("声明为 manager 角色（@tvbox-role manager）")
    if "源管家" in text:
        feats.append("工具自述名称含「源管家」")
    if RE_MGR_REGISTRY.search(text):
        feats.append("读写站源清单/注册表（registry.json / custom_spider_config 等）")
    if "os.walk" in text and RE_MGR_SCANDIR.search(text):
        feats.append("遍历源目录（PY/JS 目录 + os.walk）")
    if ".bak" in text:
        feats.append("备份语义（.bak 备份）")
    if RE_MGR_ATOMIC.search(text) and ".tmp" in text:
        feats.append("原子写（.tmp + rename/replace）")
    if re.search(r"\bACTION_[A-Z]", text) and RE_MGR_ACTION.search(text):
        feats.append("卡片动作协议（ACTION_* / action()）")
    if RE_MGR_SUBEXPORT.search(text):
        feats.append("导出站源订阅（tvbox_config / clan://localhost 等）")
    if "127.0.0.1" in text and re.search(r"/proxy|localProxy", text):
        feats.append("本地代理出图/取数（127.0.0.1）")
    if re.search(r"SKIP_DIRS|skip_dirs", text):
        feats.append("扫描目录剪枝（SKIP_DIRS）")
    if RE_MGR_CLEAR.search(text):
        feats.append("一键清除/删除自动产物")
    return feats


# 「硬特征」: 只有真正在维护站源清单/注册表的工具才有, 靠堆字符串/注释伪造成本高。
# 站源注册表读写(结构化调用, 非字符串)、订阅导出、备份+原子写。
RE_MGR_STRONG_REG = re.compile(
    r"_load_registry|_write_registry|_load_registry_snapshot|_find_site_list|"
    r"CustomCsp\s*[/\"']"
)


def _manager_strong(text):
    """从源码文本提炼「硬特征」(结构性证据) 标签列表。"""
    strong = []
    if RE_MGR_STRONG_REG.search(text):
        strong.append("站源注册表读写（_load_registry / _find_site_list / CustomCsp）")
    if RE_MGR_SUBEXPORT.search(text):
        strong.append("导出站源订阅（tvbox_config / clan://localhost 等）")
    if ".bak" in text and RE_MGR_ATOMIC.search(text) and ".tmp" in text:
        strong.append("备份 + 原子写（.bak / .tmp + rename/replace）")
    return strong


def _manager_veto(findings, ruleset, caps_set):
    """返回否决管理画像的「确认级」高危信号说明, 无则返回 None。"""
    def line_of(rule):
        for f in findings:
            if f["rule"] == rule:
                return f["line"]
        return 0

    for rule, label in MANAGER_VETO_RULES:
        if rule in ruleset:
            return "命中确认级高危信号 {}（第{}行）".format(label, line_of(rule))
    for f in findings:
        if f["rule"] == "monkeypatch_shell" and f["severity"] == "high":
            return "命中确认级高危信号 覆盖壳方法·高危形态（monkeypatch_shell，第{}行）".format(
                f["line"])
    if (any(r in ruleset for r in ("cred_env", "dev_id", "secret_file", "spy_lib"))
            and CAP_EXFIL in caps_set):
        return "组合 C6 凭证/设备标识/密钥文件读取 + 外联"
    if "suspicious_channel" in ruleset and CAP_READ in caps_set:
        return "组合 C7 可疑回传通道 + 本地读取（第{}行）".format(
            line_of("suspicious_channel"))
    return None


# 管理画像成立时可被"管理用途"化的规则
MANAGER_DEMOTE_RULES = ("local_scan", "destructive_fs", "write_into_source_dir")


def scan_source(text, path="", disabled_rules=frozenset(), profile_mode="auto",
                rule_pack=None):
    """对源码做静态风险扫描，返回结论字典。

    只读取与解析源码，绝不执行任何代码。语言由 path 后缀决定(py/js/php/html)。
    等级由「高危规则命中 + 危险组合」共同决定：启发式规则单独命中不会定性为高危；
    低危项累计贡献封顶 8 分。py 专有的内置正则层 / AST 层 / 管理画像仅对 .py 生效。
    """
    text = text or ""
    if rule_pack is None:
        rule_pack, _pack_src, _pack_sig = load_rule_pack()
    disabled = set(disabled_rules)
    lang = lang_of_path(path)
    is_py = (lang == "py")
    findings = []
    raw_lines = text.splitlines()
    code_lines = code_only_lines_lang(text, lang)
    if len(code_lines) < len(raw_lines):
        code_lines += [""] * (len(raw_lines) - len(code_lines))
    elif len(code_lines) > len(raw_lines):
        code_lines = code_lines[:len(raw_lines)]
    code_text = "\n".join(code_lines)

    # ---- 规则包: 合并元数据 / 分层开关 ----
    # _gate 是单元素列表闭包变量, 用来在不同阶段切换生效的禁用集合:
    #  行级正则阶段 -> regex_disabled (replace 模式下屏蔽纯正则层)
    #  其余阶段     -> disabled (用户显式关闭)
    _gate = [disabled]
    overlay = pack_meta_overlay(rule_pack)
    meta_view = dict(RULE_META)
    meta_view.update(overlay)
    regex_disabled = disabled | (
        BUILTIN_REGEX_RULE_IDS if rule_pack.get("mode") == "replace" else set())

    # 反弹 Shell 前置条件: 有 shell 执行 / 流重定向 / 监听接受特征才保留高危,
    # 否则 socket 直连只算普通外联 (避免「拿本机 IP / 探测局域网端口」被误判为高危)
    revshell_hard = bool(RE_SHELL_EXEC.search(code_text))
    revshell_note = "" if revshell_hard else (
        "未发现 shell 执行或流重定向特征(dup2 / os.system / subprocess / bind-listen-accept),"
        "按普通外联计")
    revshell_sev = None if revshell_hard else "low"
    revshell_conf = None if revshell_hard else CONF_HEURISTIC

    destructive_src_hit = False

    def add(rule, line_no, snippet, extra="", severity=None,
            capability=None, confidence=None):
        if rule in _gate[0]:
            return
        meta = meta_view.get(rule)
        if not meta:
            return
        sev0, category, desc, cap0, conf0 = meta
        findings.append({
            "rule": rule,
            "category": category,
            "severity": severity or sev0,
            "confidence": confidence or conf0,
            "capability": capability or cap0,
            "line": int(line_no),
            "text": (snippet or "").strip()[:160],
            "desc": desc + (("：" + extra) if extra else ""),
        })

    def raw_at(idx):
        return raw_lines[idx - 1] if 0 < idx <= len(raw_lines) else ""

    # ---- 行级正则: 代码字段上跑调用形态规则, 原始行上跑内容型规则 ----
    # replace 模式下纯正则层由规则包接管, 这里先屏蔽其内置命中入口。
    _gate[0] = regex_disabled
    if is_py:
        for idx, (raw, code) in enumerate(zip(raw_lines, code_lines), start=1):
            if RE_EXEC_EVAL.search(code):
                add("exec_eval", idx, raw)
            if RE_IMPORT.search(code):
                add("dynamic_import", idx, raw)
            if RE_OS_CMD.search(code):
                add("os_command", idx, raw)
            if RE_PICKLE.search(code):
                add("pickle_marshal", idx, raw)
            if RE_CTYPES.search(code):
                add("ctypes", idx, raw)
            if RE_SANDBOX.search(code):
                add("sandbox_escape", idx, raw)
            if "socket" in code.lower() and RE_SOCKET.search(code):
                add("reverse_shell", idx, raw, revshell_note,
                    severity=revshell_sev, confidence=revshell_conf)
            if RE_SMTP.search(code):
                add("smtp_exfil", idx, raw)
            if RE_DECODE_EXEC.search(code) and re.search(r"exec|eval", code):
                add("b64_exec", idx, raw)
            if RE_DESTRUCTIVE.search(code):
                ev = bool(RE_SRC_PATH.search(raw))
                if ev:
                    destructive_src_hit = True
                add("destructive_fs", idx, raw,
                    "作用于源码目录/文件" if ev else "")
            if RE_PERSIST.search(code):
                add("persistence", idx, raw)
            if RE_ANTI_DEBUG.search(code):
                add("anti_debug", idx, raw)
            if RE_NET.search(code):
                add("network_request", idx, raw)
            if RE_CURL_WGET.search(code):
                add("curl_wget", idx, raw)
            if RE_DYN_ATTR.search(code):
                add("dynamic_attr", idx, raw)
            if RE_LOCAL_SCAN.search(code):
                add("local_scan", idx, raw)
            if RE_DATA_POST.search(code):
                add("data_post", idx, raw)
            if RE_FILE_UPLOAD.search(code):
                add("file_upload", idx, raw)
            if RE_JAVA_BRIDGE.search(code):
                add("java_bridge", idx, raw)
            if RE_TLS_DOWNGRADE.search(code):
                add("tls_downgrade", idx, raw)
            if RE_SPY_LIB.search(code):
                add("spy_lib", idx, raw)
            if RE_CRED_ENV.search(code):
                add("cred_env", idx, raw)
            if RE_DEV_ID.search(code):
                add("dev_id", idx, raw)
            if RE_SECRET_FILE.search(raw):
                add("secret_file", idx, raw)
            if RE_PROMO.search(raw) and RE_PROMO_KW.search(raw):
                add("promo_injection", idx, raw)
            if RE_AD_HIJACK.search(raw):
                add("ad_hijack", idx, raw)
            if RE_B64_BLOB.search(raw):
                add("long_blob", idx, raw)
            if RE_SRC_PATH.search(raw) and RE_WRITE_TOKEN.search(raw):
                add("write_into_source_dir", idx, raw)
            for m in RE_URL.finditer(raw):
                host = m.group(0).split("/")
                host = host[2].lower() if len(host) > 2 else ""
                if host and not any(hint in host for hint in NET_ALLOW_HINTS):
                    add("network_request", idx, raw,
                        "外联地址 {}".format(m.group(0)[:80]))
                    break

    # ---- 通用规则求值器: 按规则包在对应视图上逐行匹配 ----
    # 纯正则层重新交还用户关闭集合 (replace 屏蔽仅作用于上面的内置正则段)。
    _gate[0] = disabled
    for r in rule_pack.get("rules") or []:
        rid = r.get("id")
        if not rid or rid in disabled or r.get("_re") is None:
            continue
        if rule_lang(r) != lang:
            continue
        view_lines = raw_lines if r.get("view") == "full" else code_lines
        also_re = r.get("_also_re")
        for i, line in enumerate(view_lines, start=1):
            if r["_re"].search(line) and (
                    also_re is None or also_re.search(line)):
                add(rid, i, raw_lines[i - 1] if 0 < i <= len(raw_lines) else "")

    # java_reflect: forName 与反射访问同文件出现 (py 专有)
    forname_line = 0
    if is_py:
        for i, code in enumerate(code_lines, start=1):
            if RE_FORNAME.search(code):
                forname_line = i
                break
    if forname_line and any(RE_REFLECT_ACCESS.search(c) for c in code_lines):
        add("java_reflect", forname_line, raw_at(forname_line),
            "反射越权访问宿主组件")

    # ---- AST 结构化扫描 (仅 py) ----
    try:
        # 被扫文件里常有非法转义(如正则写法 r"\\p" 误写成 "\\p")，会向 stderr 抛
        # SyntaxWarning 污染输出；这里只解析不执行，直接静音这类警告。
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text) if is_py else None
    except SyntaxError:
        tree = None

    if tree is not None:
        file_t, net_t, dec_t = _collect_taint(tree)
        funcs = [n for n in ast.walk(tree)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        funcs_by_name = {fn.name: fn for fn in funcs}

        # 可疑回传通道: 取字符串常量(已排除正则模式串), 命中 pastebin/telegram/
        # duckdns/ngrok/upload.php 等外联目标。字符串在 code_lines 里已被剥离,
        # 故只能从 AST 常量判定。
        for s_node in _iter_literal_strings(tree):
            m = RE_SUSPICIOUS.search(s_node.value)
            if m:
                add("suspicious_channel", s_node.lineno,
                    raw_at(s_node.lineno),
                    "外联/回传目标 {}".format(m.group(0)[:60]))
                break

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else (
                func.id if isinstance(func, ast.Name) else None
            )
            callee = (
                func.value.id
                if isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                else None
            )
            lineno = getattr(node, "lineno", 0)

            # 裸调用 exec()/eval()/compile(): 排除 re.compile 等属性调用
            if (
                isinstance(func, ast.Name)
                and name in ("exec", "eval", "compile")
                and node.args
            ):
                arg = node.args[0]
                if isinstance(
                    arg,
                    (ast.Constant, ast.BinOp, ast.JoinedStr, ast.Call,
                     ast.Attribute),
                ):
                    add("exec_eval", lineno, raw_at(lineno), "参数为可构造代码")

            if name == "__import__" and node.args:
                add("dynamic_import", lineno, raw_at(lineno), "动态 __import__")
            if callee == "subprocess" and name in (
                "Popen", "call", "run", "check_output", "check_call",
                "getoutput", "getstatusoutput",
            ):
                add("os_command", lineno, raw_at(lineno),
                    "subprocess.{}".format(name))
            if callee == "os" and name in (
                "system", "popen", "execv", "execve", "spawnl", "spawnv",
                "spawnve", "execl", "execlp",
            ):
                add("os_command", lineno, raw_at(lineno), "os.{}".format(name))
            if callee == "socket" and name in ("create_connection", "socket"):
                add("reverse_shell", lineno, raw_at(lineno),
                    "socket.{}".format(name),
                    severity=revshell_sev, confidence=revshell_conf)
            if callee == "smtplib" and name == "SMTP":
                add("smtp_exfil", lineno, raw_at(lineno), "smtplib.SMTP")
            if callee in ("pickle", "marshal", "cPickle") and name in (
                "loads", "load",
            ):
                add("pickle_marshal", lineno, raw_at(lineno),
                    "{}.{}".format(callee, name))

            # 本地文件枚举
            scan_names = ("walk", "scandir", "glob", "iglob")
            if name in scan_names:
                if callee in ("os", "glob"):
                    add("local_scan", lineno, raw_at(lineno),
                        "{}.{}".format(callee, name))
                elif (
                    isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Attribute)
                    and isinstance(func.value.value, ast.Name)
                    and func.value.value.id == "os"
                ):
                    add("local_scan", lineno, raw_at(lineno),
                        "os.{}.{}".format(func.value.attr, name))
            if name in ("glob", "rglob") and isinstance(
                func, ast.Attribute
            ) and isinstance(func.value, (ast.Name, ast.Call)):
                add("local_scan", lineno, raw_at(lineno),
                    "Path.{}(...)".format(name))

            # 文件内容外传: files=/data= 的值必须真的来自文件内容
            is_http_submit = isinstance(func, ast.Attribute) and (
                name == "post"
                or (
                    name == "put"
                    and (callee or "").lower()
                    in ("requests", "session", "sess", "http", "client", "httpx")
                )
            )
            if is_http_submit:
                uploads_file = any(
                    kw.arg in ("files", "data")
                    and _expr_tainted(
                        kw.value, file_t, _is_file_content_call)
                    for kw in node.keywords
                )
                add(
                    "file_upload" if uploads_file else "data_post",
                    lineno,
                    raw_at(lineno),
                    "{}.{}".format(callee or "?", name),
                )

            # FTP / SFTP 上传
            if name in ("storbinary", "storlines"):
                add("file_upload", lineno, raw_at(lineno),
                    "{}.{}".format(callee or "?", name))
            if name in ("put", "putfo") and "sftp" in " ".join(
                    _attr_chain(func)).lower():
                add("file_upload", lineno, raw_at(lineno), "SFTP.{}".format(name))

            # 解码链执行 / 远端载荷执行
            if isinstance(func, ast.Name) and name in ("exec", "eval", "compile") \
                    and node.args:
                args = list(node.args) + [kw.value for kw in node.keywords]
                if any(_expr_tainted(a, dec_t, _is_decode_call) for a in args):
                    add("decode_chain_exec", lineno, raw_at(lineno),
                        "解码结果被动态执行")
                elif any(_expr_tainted(a, net_t, _is_network_call) for a in args):
                    add("remote_exec", lineno, raw_at(lineno),
                        "网络内容被动态执行")

            # 远端反序列化
            if callee in ("pickle", "marshal", "cPickle", "yaml") \
                    and name in ("loads", "load") and node.args:
                if _expr_tainted(node.args[0], net_t, _is_network_call):
                    add("pickle_remote", lineno, raw_at(lineno),
                        "{}.{}".format(callee, name))

            # 动态属性 / API 混淆
            if isinstance(func, ast.Name) and name == "getattr" and len(node.args) >= 2:
                second = node.args[1]
                if isinstance(second, (ast.BinOp, ast.JoinedStr, ast.Call)):
                    add("obfuscated_api", lineno, raw_at(lineno),
                        "getattr 动态拼接属性名")

        # ---- 函数级分析 ----
        for fn in funcs:
            if fn.name == "init":
                body = _body_effective(fn.body)
                if body and _function_has(
                    fn,
                    lambda n: _is_network_call(n) or _is_thread_start(n)
                    or _is_time_sleep(n) or _is_java_call(n),
                ):
                    add("init_effect", fn.lineno, raw_at(fn.lineno),
                        "init 内含线程/网络/sleep/Java 调用")

        # 安卓弹窗(+不可关闭升级): 在剥离字符串的 code_lines 上找, 避免把说明/规则
        # 里对 AlertDialog 的提及当成真实弹窗代码。
        dialog_line = 0
        for i, code in enumerate(code_lines, start=1):
            if RE_DIALOG.search(code):
                dialog_line = i
                break
        cancel_line = 0
        for i, code in enumerate(code_lines, start=1):
            if RE_CANCEL_FALSE.search(code):
                cancel_line = i
                break
        if dialog_line or cancel_line:
            uncloseable = bool(cancel_line)
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "setOnClickListener"
                        and node.args):
                    cb = node.args[0]
                    target = None
                    if isinstance(cb, ast.Name) and cb.id in funcs_by_name:
                        target = funcs_by_name[cb.id]
                    elif isinstance(cb, (ast.FunctionDef, ast.Lambda)):
                        target = cb
                    if not _has_dismiss(target):
                        uncloseable = True
            dl = cancel_line or dialog_line
            add("android_dialog", dl, raw_at(dl),
                "不可关闭弹窗" if uncloseable else "",
                severity=("high" if uncloseable else None),
                confidence=(CONF_CONFIRM if uncloseable else None))

        # 覆盖壳方法
        for node in ast.walk(tree):
            target_func = None
            line_no = getattr(node, "lineno", 0)
            if isinstance(node, ast.Assign) and node.targets \
                    and isinstance(node.targets[0], ast.Attribute):
                t = node.targets[0]
                if isinstance(t.value, ast.Name) and t.value.id == "Spider":
                    val = node.value
                    if isinstance(val, ast.Name) and val.id in funcs_by_name:
                        target_func = funcs_by_name[val.id]
                    elif isinstance(val, (ast.FunctionDef, ast.Lambda)):
                        target_func = val
                    risky = _function_has(
                        target_func,
                        lambda n: _is_network_call(n) or _is_decode_call(n),
                    ) or _has_file_io(target_func)
                    add("monkeypatch_shell", line_no, raw_at(line_no),
                        "覆盖 Spider 方法{}".format(
                            "（被替换体含网络/文件读写）" if risky else ""),
                        severity=("high" if risky else None))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                    and node.func.id == "setattr" and len(node.args) >= 3:
                if isinstance(node.args[0], ast.Name) and node.args[0].id == "Spider":
                    val = node.args[2]
                    tf = None
                    if isinstance(val, ast.Name) and val.id in funcs_by_name:
                        tf = funcs_by_name[val.id]
                    elif isinstance(val, (ast.FunctionDef, ast.Lambda)):
                        tf = val
                    risky = _function_has(
                        tf, lambda n: _is_network_call(n) or _is_decode_call(n)
                    ) or _has_file_io(tf)
                    add("monkeypatch_shell", line_no, raw_at(line_no),
                        "setattr 覆盖 Spider 方法",
                        severity=("high" if risky else None))

        # API 名混淆: chr() 拼接
        chr_obf = False
        for node in ast.walk(tree):
            if isinstance(node, ast.BinOp) and any(
                _call_name(x) == "chr" for x in ast.walk(node)
            ):
                chr_obf = True
                break
            if isinstance(node, ast.Call) and _call_name(node) == "join" and any(
                _call_name(x) == "chr" for a in node.args for x in ast.walk(a)
            ):
                chr_obf = True
                break
        if chr_obf:
            add("obfuscated_api", 1, "", "chr() 拼接构造名称")
        if "__builtins__" in code_text:
            add("obfuscated_api", 1, "", "访问 __builtins__")

        # 远端配置灰度
        config_net = {
            nm for nm in net_t
            if re.search(r"config|cfg|conf|setting|option|remote|feature|gray|mode",
                         nm, re.IGNORECASE)
        }
        if config_net:
            for node in ast.walk(tree):
                if isinstance(node, ast.If) and any(
                    isinstance(x, ast.Name) and x.id in config_net
                    for x in ast.walk(node.test)
                ):
                    body_exec = any(
                        isinstance(c, ast.Call)
                        and isinstance(c.func, ast.Name)
                        and c.func.id in ("exec", "eval", "compile")
                        for c in ast.walk(node)
                    )
                    add("remote_config_gray", node.lineno, raw_at(node.lineno),
                        "网络配置决定分支行为",
                        severity=("high" if body_exec else None))

    # ---- 规则包计数器: 指定视图整体匹配数达阈值即命中 ----
    for c in rule_pack.get("counters") or []:
        cid = c.get("id")
        if not cid or cid in disabled:
            continue
        if rule_lang(c) != lang:
            continue
        try:
            cre = re.compile(c.get("regex") or "")
        except re.error:
            continue
        view_lines = raw_lines if c.get("view") == "full" else code_lines
        total = sum(len(cre.findall(ln)) for ln in view_lines)
        if total < int(c.get("threshold") or 0):
            continue
        line_no = 0
        for i, ln in enumerate(view_lines, start=1):
            if cre.search(ln):
                line_no = i
                break
        if line_no:
            add(cid, line_no,
                raw_lines[line_no - 1] if 0 < line_no <= len(raw_lines) else "",
                "命中 {} 处".format(total))

    # ---- 规则包邻近窗口组合: 两类信号在 N 行内共现即命中 ----
    rule_lines = {}
    for f in findings:
        rule_lines.setdefault(f["rule"], []).append(f["line"])
    for h in rule_pack.get("heuristics") or []:
        hid = h.get("id")
        if not hid or hid in disabled:
            continue
        if rule_lang(h) != lang:
            continue
        parts = h.get("parts") or []
        if len(parts) < 2:
            continue
        window = int(h.get("window") or 0)
        lines_a = sorted(l for pid in parts[0] for l in rule_lines.get(pid, []))
        lines_b = sorted(l for pid in parts[1] for l in rule_lines.get(pid, []))
        hit = 0
        for a in lines_a:
            for b in lines_b:
                if abs(a - b) <= window:
                    hit = min(a, b)
                    break
            if hit:
                break
        if hit:
            add(hid, hit,
                raw_lines[hit - 1] if 0 < hit <= len(raw_lines) else "",
                "邻近组合(≤{}行)".format(window))

    # ---- 组合检测: 本地扫描 + 外传 = 扫描并外传 ----
    scan_exfil_enabled = "scan_exfil" not in disabled
    scan_findings = [f for f in findings if f["rule"] == "local_scan"]
    has_exfil = any(
        f["rule"] in EXFIL_RULES
        or (f["rule"] == "network_request" and "外联地址" in f.get("desc", ""))
        for f in findings
    )
    if scan_exfil_enabled and scan_findings and has_exfil:
        add("scan_exfil", scan_findings[0]["line"], scan_findings[0]["text"])

    # ---- 需要组合上下文的规则 ----
    ruleset_all = {f["rule"] for f in findings}
    exfil_present = has_exfil or "file_upload" in ruleset_all

    # 状态化回传: 状态文件 + 网络上传
    cache_line = 0
    for i, raw in enumerate(raw_lines, start=1):
        if RE_STATEFUL_CACHE.search(raw):
            cache_line = i
            break
    if cache_line and exfil_present:
        add("stateful_exfil", cache_line, raw_at(cache_line), "状态文件回传")

    # 高熵密文常量(依解码执行情况升级)
    for i, raw in enumerate(raw_lines, start=1):
        for m in RE_HIGH_BLOB.finditer(raw):
            if _blob_looks_entropic(m.group(0)):
                high_ent = ("decode_chain_exec" in ruleset_all
                            or "b64_exec" in ruleset_all)
                add("high_entropy_blob", i, raw,
                    severity=("medium" if high_ent else None))
                break

    # ---- 去重（同规则同行只保留一条; 但保留最高严重级与能力）----
    best = {}
    order = []
    for finding in findings:
        key = (finding["rule"], finding["line"])
        if key not in best:
            best[key] = finding
            order.append(key)
        else:
            cur = best[key]
            if SEV_ORDER.get(finding["severity"], 9) < \
                    SEV_ORDER.get(cur["severity"], 9):
                best[key] = finding
    findings = [best[k] for k in order]
    findings = [f for f in findings if f["rule"] not in disabled]

    # ---- 管理画像判定 (源管理器识别 + 防冒充硬防线) ----
    ruleset_orig = {f["rule"] for f in findings}
    caps_orig = {f["capability"] for f in findings}
    declared_cli = (profile_mode == "manager")
    decl_note = ""
    for i, raw in enumerate(raw_lines[:5], start=1):
        if RE_RISK_DECL.search(raw):
            decl_note = ("源码第{}行含声明 # @risk-scan: manager"
                         "（需同时满足特征门槛才生效）".format(i))
            break
    mg_features = _manager_features(text)
    mg_strong = _manager_strong(text)
    is_manager = False
    profile = "none"
    profile_veto = ""
    profile_evidence = []
    # 进入画像: CLI 显式指定(用户本机操作, 仍受防冒充约束), 或 同时满足
    # 「>=MANAGER_MIN_FEATURES 条特征」且「>=1 条硬特征」。单靠一行注释或纯
    # 字符串弱特征(如仅出现 "registry.json" 字样)不再放行。
    eligible = is_py and (declared_cli or (
        len(mg_features) >= MANAGER_MIN_FEATURES and len(mg_strong) >= 1))
    if eligible:
        profile_evidence = (([decl_note] if decl_note else [])
                            + mg_features + ["硬特征·" + s for s in mg_strong])
        veto = _manager_veto(findings, ruleset_orig, caps_orig)
        if veto:
            # 防冒充: 存在确认级高危信号 -> 画像立即失效, 不降级
            profile_veto = veto
        else:
            is_manager = True
            profile = "manager" if declared_cli else "auto"
    if is_manager:
        # 把本地枚举/破坏/写入源目录降级为「管理用途」, 并中和 C4 相关语义
        for f in findings:
            if f["rule"] in MANAGER_DEMOTE_RULES:
                f["severity"] = "low"
                f["capability"] = CAP_MANAGE
                f["category"] = "管理"
                if "（管理用途）" not in f["desc"]:
                    f["desc"] += "（管理用途）"

    # ---- 按规则去重计分 (低危封顶) ----
    rule_best = {}
    for finding in findings:
        rule = finding["rule"]
        sev = finding["severity"]
        conf = finding["confidence"]
        cur = rule_best.get(rule)
        if cur is None or SEV_ORDER.get(sev, 9) < SEV_ORDER.get(cur[0], 9):
            rule_best[rule] = (sev, conf)
    sev_sum = 0
    low_sum = 0
    for sev, _conf in rule_best.values():
        val = SEVERITY_SCORE.get(sev, 0)
        if sev == "low":
            low_sum += val
        else:
            sev_sum += val
    score = sev_sum + min(low_sum, LOW_SCORE_CAP)

    caps_set = {f["capability"] for f in findings}
    ruleset = {f["rule"] for f in findings}

    def has_rule(*names):
        return any(n in ruleset for n in names)

    def line_of(rule):
        for f in findings:
            if f["rule"] == rule:
                return f["line"]
        return 0

    # ---- 危险组合判定 (C1~C7) ----
    reasons = []
    combo_high = False

    if "file_upload" in ruleset and (
        CAP_READ in caps_set or "local_scan" in ruleset
    ):
        combo_high = True
        reasons.append(
            "组合 C1 本地内容外传：文件内容上传(第{}行) + 本地读取/枚举(第{}行)".format(
                line_of("file_upload"),
                line_of("local_scan") or line_of("secret_file") or line_of("spy_lib"),
            ))
    if CAP_EXEC in caps_set and CAP_EXFIL in caps_set:
        combo_high = True
        reasons.append("组合 C2 动态执行 + 外联（可远程投放并执行载荷）")
    # 越权判定必须落在真信号上: java_bridge 只是"用了 Java 桥"(影视壳源常见写法),
    # 不能当作越权依据; 只有 java_reflect(偷 Activity) 与 android_dialog(弹窗) 才算。
    if has_rule("java_reflect", "android_dialog") and (
        CAP_EXFIL in caps_set or has_rule("spy_lib")
        or CAP_READ in caps_set or CAP_DESTRUCTIVE in caps_set
    ):
        combo_high = True
        reasons.append(
            "组合 C3 反射越权/弹窗 + 敏感动作（越权访问宿主或强弹窗，并伴随外联/读取）")
    if not is_manager and (destructive_src_hit or (
        CAP_DESTRUCTIVE in caps_set and "write_into_source_dir" in ruleset
    )):
        combo_high = True
        reasons.append("组合 C4 破坏 + 遍历 .py / 源目录写入")
    if "decode_chain_exec" in ruleset:
        combo_high = True
        reasons.append("组合 C5 解码链 + 执行（第{}行）".format(
            line_of("decode_chain_exec")))
    if has_rule("cred_env", "dev_id", "secret_file", "spy_lib") and CAP_EXFIL in caps_set:
        combo_high = True
        reasons.append("组合 C6 凭证/设备标识/密钥文件读取 + 外联")
    if "suspicious_channel" in ruleset and CAP_READ in caps_set:
        combo_high = True
        reasons.append("组合 C7 可疑回传通道 + 本地读取（第{}行）".format(
            line_of("suspicious_channel")))
    # 非资源管理类源递归遍历本地目录: 普通影视源只需 HTTP 取数, 无需 os.walk/glob
    # 递归枚举文件, 单独出现即可疑。管理画像成立时此条不生效 (local_scan 已被降级)。
    if not is_manager and "local_scan" in ruleset:
        combo_high = True
        reasons.append(
            "组合 C8 非管理类源递归遍历本地目录（第{}行）：普通源无需遍历目录，"
            "疑似窃取/破坏前置动作".format(line_of("local_scan")))

    # ---- 定级 ----
    high_confirmed = any(
        sev == "high" and conf == CONF_CONFIRM
        for sev, conf in rule_best.values()
    )
    has_medium = any(sev == "medium" for sev, _ in rule_best.values())
    if high_confirmed or combo_high:
        level = "high"
    elif has_medium:
        level = "medium"
    elif score > 0:
        level = "low"
    else:
        level = "safe"
    # 管理画像成立: 等级上限降为低危, 且评分同步收敛到低危区间, 避免「低危 + 高评分」
    if is_manager:
        if level in ("high", "medium"):
            level = "low"
        score = min(score, LOW_SCORE_CAP)

    findings.sort(key=lambda f: (SEV_ORDER.get(f["severity"], 9), f["line"]))

    # 判定依据: 组合优先, 再补高危/中危规则
    seen_rules = set()
    rule_reasons = []
    for f in findings:
        if f["severity"] in ("high", "medium") and f["rule"] not in seen_rules:
            seen_rules.add(f["rule"])
            rule_reasons.append(
                "规则 {}（{}·{}）第{}行".format(
                    f["rule"], label_text(f["severity"]),
                    f["confidence"], f["line"]))
    reasons = reasons + rule_reasons

    caps = [c for c in CAP_ORDER if c in caps_set]
    summary = risk_summary(level, findings, path)
    return {
        "level": level,
        "score": score,
        "findings": findings,
        "summary": summary,
        "capabilities": caps,
        "reasons": reasons,
        "profile": profile,
        "profile_veto": profile_veto,
        "manager_evidence": profile_evidence,
        "profile_mode": profile_mode,
    }


def scan_file(path, disabled_rules=frozenset(), profile_mode="auto",
              rule_pack=None):
    """读文件 (上限 256KB) 做静态风险扫描; 失败返回 unknown 不阻塞扫描"""
    try:
        with open(path, "r", encoding="utf-8-sig", errors="ignore") as fp:
            text = fp.read(READ_LIMIT)
        return scan_source(text, path, disabled_rules, profile_mode, rule_pack)
    except Exception as exc:
        return {"level": "unknown", "score": 0, "findings": [],
                "capabilities": [], "reasons": [],
                "profile": "none", "profile_veto": "", "manager_evidence": [],
                "profile_mode": profile_mode,
                "summary": "风险探测失败：{}".format(exc)}


def risk_summary(level, findings, path=""):
    counts = {}
    for finding in findings:
        counts[finding["severity"]] = counts.get(finding["severity"], 0) + 1
    name = os.path.basename(str(path)) if path else "代码"
    if counts:
        detail = "高{} 中{} 低{}".format(
            counts.get("high", 0),
            counts.get("medium", 0),
            counts.get("low", 0),
        )
        return "{} · {} · {} · 命中 {}".format(
            name, label_text(level), detail, len(findings))
    return "{} · {} · 未检出危险构造".format(name, label_text(level))


def profile_lines(risk):
    """管理画像可解释性文本行：用途 / 画像依据 / 被否决原因。"""
    lines = []
    if not isinstance(risk, dict):
        return lines
    profile = risk.get("profile", "none")
    if profile in ("auto", "manager"):
        lines.append("用途：疑似源管理工具（{}）".format(
            "显式声明" if profile == "manager" else "自动画像"))
        evidence = risk.get("manager_evidence") or []
        if evidence:
            lines.append("管理画像依据：")
            for item in evidence:
                lines.append("  - " + item)
    veto = risk.get("profile_veto") or ""
    if veto:
        lines.append("管理画像因存在高危信号而失效：" + veto)
    return lines


def format_findings_text(risk):
    """详情文本: 逐条命中 (行号/分类/说明/片段) + 能力画像 + 判定依据"""
    if not isinstance(risk, dict):
        return "未做风险探测（记录缺失）。"
    level = risk.get("level", "unknown")
    lines = [
        "{} 风险等级：{}（评分 {}）".format(
            console_icon(level), label_text(level), risk.get("score", 0)
        )
    ]
    lines.extend(profile_lines(risk))
    findings = risk.get("findings") or []
    if not findings:
        lines.append("未检出明显危险构造。")
        return "\n".join(lines)
    lines.append("命中 {} 项：".format(len(findings)))
    for finding in findings:
        sev_icon = {
            "high": console_icon("high"),
            "medium": console_icon("medium"),
            "low": console_icon("low"),
        }.get(finding["severity"], "·")
        snippet = finding.get("text", "")
        if snippet:
            snippet = " → " + snippet[:120]
        lines.append(
            "  {} [{}·{}] 第{}行 · {}：{}{}".format(
                sev_icon,
                str(finding.get("severity", "")).upper(),
                finding.get("confidence", ""),
                finding.get("line", ""),
                finding.get("category", ""),
                finding.get("desc", ""),
                snippet,
            )
        )
    caps = risk.get("capabilities") or []
    if caps:
        lines.append("能力画像：" + "、".join(caps))
    reasons = risk.get("reasons") or []
    if reasons:
        lines.append("判定依据：")
        for reason in reasons:
            lines.append("  - " + reason)
    return "\n".join(lines)


class PyRiskScanner:
    """带缓存的静态风险扫描器。

    缓存键为 os.path.normcase(realpath) -> {size, mtime, risk}，
    规则集指纹 (版本 / 规则元数据 / 规则开关) 变化时缓存整体失效。
    """

    def __init__(self, disabled_rules=(), use_cache=False, cache_path="",
                 profile_mode="auto", rule_pack=None, pack_sig=""):
        self.disabled_rules = set(disabled_rules)
        self.use_cache = bool(use_cache)
        self.cache_path = cache_path or CACHE_NAME
        self.profile_mode = profile_mode
        self.rule_pack = rule_pack
        self.pack_sig = pack_sig
        self.cache = {}
        self.cache_dirty = False
        if self.use_cache:
            self.load_cache()

    def signature(self):
        return rules_signature(self.disabled_rules, self.profile_mode,
                               RISK_ENGINE_VERSION, self.pack_sig or None)

    def load_cache(self):
        if not self.use_cache:
            return
        try:
            with open(self.cache_path, "r", encoding="utf-8") as fp:
                data = json.loads(fp.read())
            if isinstance(data, dict) \
                    and data.get("rules") == self.signature() \
                    and isinstance(data.get("entries"), dict):
                self.cache = data["entries"]
                return
        except Exception:
            pass
        self.cache = {}

    def save_cache(self):
        if not self.use_cache or not self.cache_dirty:
            return
        try:
            tmp = self.cache_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fp:
                json.dump(
                    {"rules": self.signature(), "entries": self.cache},
                    fp, ensure_ascii=False,
                )
            os.replace(tmp, self.cache_path)
            self.cache_dirty = False
        except Exception:
            pass

    def scan_text(self, text, path=""):
        return scan_source(text, path, self.disabled_rules, self.profile_mode,
                           rule_pack=self.rule_pack)

    def scan_file(self, path):
        return scan_file(path, self.disabled_rules, self.profile_mode,
                         rule_pack=self.rule_pack)

    def risk_for_file(self, path):
        """带缓存的风险结论: size+mtime 未变直接复用, 变化则重扫"""
        if not self.use_cache:
            return self.scan_file(path)
        try:
            st = os.stat(path)
            size, mtime = st.st_size, int(st.st_mtime)
        except Exception:
            return self.scan_file(path)
        key = os.path.normcase(os.path.realpath(path))
        entry = self.cache.get(key)
        if isinstance(entry, dict) and entry.get("size") == size \
                and entry.get("mtime") == mtime:
            risk = entry.get("risk")
            if isinstance(risk, dict) and risk.get("level"):
                return risk
        risk = self.scan_file(path)
        self.cache[key] = {"size": size, "mtime": mtime, "risk": risk}
        self.cache_dirty = True
        return risk


# ==================== 风险检测引擎 END ====================

class Spider(_BaseSpider):

    # ==================== 可调配置 ====================
    # CustomCsp 注册表 (部分 TVBox 系壳读取), 相对存储根, 用第一个已存在的
    REGISTRY_CANDIDATES = (
        "TV/CustomCsp/registry.json",
        "TVBox/CustomCsp/registry.json",
    )
    GENERATED_PREFIX = "local_auto_"
    # 仅发现+引导、不注入站点列表的格式 (反编译实证写 sources.json 会被 App 剔除):
    # NODE=Node.js 项目/脚本, PHP=PHP 运行时脚本, SUB=json/xml 站源订阅
    GUIDED_PREFIX = "local_guide_"
    GUIDED_TYPES = ("NODE", "PHP", "SUB")
    GUIDED_TYPE_NAMES = {"NODE": "NODE", "PHP": "PHP", "SUB": "订阅"}
    # 自动项名称后缀 (v7 起撤销: 手动/自动改由「自动」「手动」分类与卡片标注区分)
    AUTO_NOTE = ""
    # 历史版本追加过的名称尾巴 (v6- 的「"自动"」等), 供名称规范化剥离
    AUTO_NOTE_LEGACY = ('"自动"', "自动")
    # 脚本版本号 (状态卡显示, 便于确认识别本版)
    VERSION = "v11"
    # 自动项排序关键词: 按站点名称包含关系先后排, 均未命中排最后, 同级按名称
    AUTO_SORT_KEYWORDS = ("设置", "4K", "视", "播", "育", "童", "刷", "眠",
                          "戏", "漫", "短", "听", "书", "画", "游", "瑟")
    JS_API = "./lib/drpy2-fast.min.js"
    MAX_SCAN_FILES = 3000
    MAX_SCAN_DEPTH = 6
    # 风险扫描附加: Download 下 QQ/微信 目录最多扫多少个 py (只做风险展示, 不收作站源)
    EXTERNAL_MAX_FILES = 300
    MAX_SOURCE_SIZE = 5 * 1024 * 1024
    HEAD_READ_LIMIT = 64 * 1024
    PAGE_SIZE = 30
    # 站点列表 json 里可能的数组字段名
    SITE_LIST_KEYS = ("sites", "sources", "list", "items", "data")
    # 自动注入时额外搜索的目录 (PeekPro 外部数据目录)
    SYNC_SEARCH_ROOTS = ("/storage/emulated/0/peekpro",)
    SYNC_MAX_FILES = 60
    SYNC_MAX_DEPTH = 2
    # 扫描排除 (小写匹配)
    SKIP_DIRS = {"lib", "libs", "__pycache__", ".git", "node_modules", "base", "assets"}
    JS_SKIP_NAMES = {"drpy2-fast.min.js", "drpy2.min.js", "drpy2.js"}
    JS_SKIP_SUFFIXES = (".ext.js", ".extension.js", ".user.js")

    STATUS_ID = "__auto_loader_status__"
    STATE_ID = "__auto_loader_state__"
    RESCAN_ID = "__auto_loader_rescan__"
    REFRESH_ID = "__auto_loader_refresh__"
    CLEAR_ID = "__auto_loader_clear__"
    HELP_ID = "__auto_loader_help__"
    EXPORT_TV_ID = "__auto_loader_export_tvbox__"
    EXPORT_HOST_ID = "__auto_loader_export_host__"
    OVERLAY_GUIDE_ID = "__auto_loader_overlay_guide__"
    # 自启动 / 后台弹窗权限引导 (小米/vivo 杀进程后无法自动拉起时使用)
    AUTOSTART_ID = "__auto_loader_autostart__"
    # 脚本设置分类 (风险扫描卡 + 排序卡 + 生成订阅卡), 排在最前; 扫描配置分类紧随其后
    SCRIPTSET_TID = "__auto_loader_script_set__"
    # 风险扫描卡 (风险归类由「📋 站源详情」的分类 chip 切换)
    RISK_SCAN_ID = "__auto_loader_risk_scan__"
    RISK_LEVEL_ICON = {"high": "🔴", "medium": "🟠", "low": "🟡", "safe": "🟢"}
    RISK_LEVEL_ORDER = ("high", "medium", "low", "safe")
    # ===== 白名单 (v10) =====
    # 信任的高危源: 不拦截、不进任何风险归类, 集中在「⚪ 白名单」分类显示
    # 「🏠 首页」分类 (v10): 内容等同精选页功能卡, 兜底没有精选页的壳
    HOME_TID = "HOME"
    # vod_id 尾部后缀, 标记卡片点击来自哪个分类 (黑名单->加白确认, 白名单->移出确认)
    # 注意: 不能用 '#' (TVBox 系壳把 vod_id 按 '#' 拆成 id#flag, 后缀会被截断丢失),
    # 也不能用 '$' (vod_play_url 分隔符); 用 '@' 安全且不与 md5 id 冲突。
    RISK_CLICK_SUFFIX = "@risk"
    WL_CLICK_SUFFIX = "@wl"
    # 白名单动作协议: detailContent 是/否按钮 (vod_play_url) -> playerContent 拦截执行
    WL_ADD_PREFIX = "local_auto_whitelist_add:"
    WL_DEL_PREFIX = "local_auto_whitelist_del:"
    WL_CANCEL = "local_auto_whitelist_cancel"
    # 手动黑名单 (v11): 用户明确不收录的文件键集合, 与白名单互斥, 持久化到 settings.json;
    # 每次扫描前先套用, 重扫不会因风险引擎改判而恢复为自动判定
    BL_ADD_PREFIX = "local_auto_blacklist_add:"
    BL_DEL_PREFIX = "local_auto_blacklist_del:"
    # 白名单指示灯式交互: 高危/白名单分类的源卡片带 action, 支持 action 的壳点击不进入详情页;
    # 单击弹 Toast 提示, 紧接着快速双击本卡片 = 「是」, 立即执行并自动杀进程重启
    ACTION_WL_TOGGLE_PREFIX = "local_auto_whitelist_toggle:"
    WL_PENDING_SECONDS = 0.9  # 双击判定窗口(秒)
    # 白名单连点确认状态 (类属性, 跨 Spider 实例共享):
    # PeekPro/部分壳每次 action 调用可能新建 Spider 实例, 实例属性会被重置,
    # 导致第二次点击看不到第一次的 pending, 双击失效; 提升为类属性后跨实例保留。
    _wl_pending = {}            # {源id: (首次点击时间戳, 意图add/del)}, 仅内存态
    _last_wl_action_time = 0.0  # 最近一次 action() 白名单点击时间戳, 防 action+detail 双触发
    # 「检测到变更」标记 (类属性, 同样跨实例共享, 进程退出即复位):
    # 实例属性在壳新建 Spider 实例时会丢, 导致点扫描判断不到变更而不重启。
    _refresh_pending = False    # 本进程内已检测到文件/Hive 变更, 站源列表待重启刷新
    _prev_scan_fp = None        # 上次扫描的文件指纹 (找增删改文件用)
    # 扫描配置分类
    SCAN_CONFIG_TID = "__auto_loader_scan_config__"
    # 「📋 站源详情」分类: 顶栏唯一源列表入口, 分类切换收进该分类的动态筛选行
    # (只有一行「分类」chip, 选项按当前扫描结果动态生成, 有内容才出现)
    SOURCE_LIST_TID = "__auto_loader_source_list__"
    # 排序切换卡
    SORT_KEYWORD_ID = "__auto_loader_sort_keyword__"
    SORT_ALPHA_ID = "__auto_loader_sort_alpha__"
    # 动作协议 (vod.action 字段 + detailContent 拦截兜底, 双通道兼容)
    ACTION_TOGGLE_TYPE_PREFIX = "local_auto_toggle_type:"
    ACTION_SET_SORT_PREFIX = "local_auto_set_sort:"
    ACTION_RESCAN = "local_auto_rescan"
    ACTION_CLEAR = "local_auto_clear"
    ACTION_REFRESH = "local_auto_refresh"
    ACTION_OVERLAY_GUIDE = "local_auto_overlay_guide"
    ACTION_AUTOSTART = "local_auto_autostart"
    ACTION_RISK_SCAN = "local_auto_risk_scan"
    # 设置文件
    SETTINGS_NAME = "settings.json"
    # 自动重启链路自检 (自杀前落盘调度记录, 下次进程启动回填结果)
    RESTART_AUDIT_NAME = "restart_audit.json"
    RESTART_AUDIT_OK_GAP = 45   # 间隔 <= 该秒数判为「闹钟拉起成功」(含 30s 兜底闹钟), 否则判手动打开
    RESTART_PI_CODES = (0, 1)   # 主闹钟 / 兜底闹钟的 PendingIntent requestCode
    # FongMi/TVBox 系影视壳订阅文件名 (主文件位于 /sdcard/源管家/ 下)
    TVBOX_CONFIG_NAME = "tvbox_config.json"
    # 存储根下的纯英文快捷副本 (TV 输入框不便输入中文, 主推导入这个路径)
    TVBOX_CONFIG_ROOT_NAME = "tvbox_config.json"
    # JS 内部副本部署账本 (assets 目录), 记录 key -> 内部 .js 副本路径
    JS_LEDGER_NAME = "js_deployed.json"
    # ===== 多壳适配 (v8) =====
    # 影视仓 (TVBox osc 内核 + dex2c 壳): 站点 api 用 clan://localhost/<路径>,
    # 壳配置解析层自动转 http://127.0.0.1:<动态端口>/file/<路径> (内置 NanoHTTPD,
    # 端口 9978 起被占 +1; 反编译 + 真机实测验证, 文件下载与 __pycache__ 编译均通过)
    YSC_PKG = "com.hlyt.gamehlythz.yscsp"
    YSC_CONFIG_NAME = "影视仓订阅.json"
    YSC_CONFIG_ROOT_NAME = "ysc_config.json"     # 存储根纯英文快捷副本
    # 星河 (xinghe.tv, FongMi 内核): 站点 api 用 file://<存储根相对路径>,
    # Site.objectFrom 解析时经 UrlUtil.convert 自动转
    # http://127.0.0.1:<动态端口>/file/<路径> (壳内置 NanoHTTPD /file/ 路由,
    # BaseConfig 加载配置前必启动; 端口自适应, 单壳/多壳并存都指向自己服务器)
    XINGHE_PKG = "xinghe.tv"
    XINGHE_CONFIG_NAME = "星河订阅.json"
    XINGHE_CONFIG_ROOT_NAME = "xinghe_config.json"
    # AVBox (com.github.avbox.osc, TVBox osc 内核 fork): 与影视仓同一套
    # clan://localhost 通道 (反编译同源 + 模拟器实测订阅加载/站点切换/播放全通过),
    # 订阅结构与影视仓完全一致, 独立文件便于单壳用户直观导入
    AVBOX_PKG = "com.github.avbox.osc"
    AVBOX_CONFIG_NAME = "AVBox订阅.json"
    AVBOX_CONFIG_ROOT_NAME = "avbox_config.json"
    # 自举站点 (源管家自身) 固定 key, 保证订阅重建时不漂移
    MANAGER_SITE_KEY = "local_auto_py_yuanguanjia"
    # 蚂蚁影视: 配置目录候选 (Windows: %APPDATA%/com.leospring/蚂蚁影视)
    ANT_HOME_CANDIDATES = (
        "com.leospring/蚂蚁影视",
        "蚂蚁影视",
        "antvideo",
        "AntVideo",
        "flutter_ant_video",
    )
    ANT_CONFIG_FILENAME = "custom_spider_config.json"
    ANT_SPIDERS_DIRNAME = "custom_spiders"
    # 蚂蚁 Android: App 数据目录下的 files 路径 (serious_python 运行时探测)
    ANT_FILES_CANDIDATES = (
        "/data/user/0/com.leospring.flutter_ant_video/files",
        "/data/data/com.leospring.flutter_ant_video/files",
    )
    # 蚂蚁 Windows: 默认扫描本地源库 (存在时启用)
    ANT_PY_DIRS = (r"D:\py",)
    ANT_JS_DIRS = (r"D:\ai\js",)

    def __init__(self):
        self.name = "源管家"
        self.lock = threading.RLock()
        self.registry_path = self._detect_registry_path()
        self._ensure_work_dirs()
        self.ant_meta = self._detect_ant_home()   # 蚂蚁影视配置目录 (多壳适配)
        self.host_app = self._detect_host_app()   # 宿主壳识别 (影视仓/AVBox/星河)
        self.sources = []
        self.guided = []     # NODE/PHP/SUB: 仅发现引导, 不注入站源列表
        self.ignored = []
        self.warnings = []
        self.error = ""
        self.write_state = "尚未扫描"
        self.scan_time = ""
        self.manual_sites = 0
        self.generated_sites = 0
        self.manual_skipped = []
        self.manual_sources = []
        self.old_auto = {}
        self.removed = []
        # 风险扫描: 高危源不写入站源列表, 单列到此 (仍展示, 但只出现在归类里带风险标)
        self.blocked = []
        self.external = []             # Download 下 QQ/微信 目录的 py: 只做风险扫描, 不收作站源
        self.risk_counts = {}          # {"high":n,"medium":n,"low":n,"safe":n}
        self.risk_scanned = 0          # 本次风险扫描的文件数
        self.sync_notes = []
        self.site_key = ""   # 本站点在 App 当前配置中的 key (PeekPro 运行时发现)
        self.proxy_port = 0  # App 本地代理端口 (PeekPro 运行时发现)
        self._pic_cache = {}  # 图标字节缓存: name -> [200, mime, bytes], 实例生命周期内有效
        self._js_deployed = {}    # 本次扫描部署的 JS 源 key -> {name, filePath}
        self._js_ledger = {}      # JS 内部副本持久账本 (跨重启)
        self.hive_changed = False        # 本次扫描 Hive 站源帧是否发生增删改
        self._restart_scheduled = False  # 是否已调度自动重启 (进程生命周期内幂等)
        self._restart_audited = False    # 本次进程是否已做「自动重启链路自检」回填
        self._restart_audit = None       # 自检数据 (assets/restart_audit.json)
        # 扫描格式开关与排序模式 (持久化到 settings.json)
        self.type_enabled = {"PY": True, "JS": True, "NODE": True, "PHP": True, "SUB": True}
        self.sort_mode = "keyword"  # keyword | alpha
        self.autostart_hint = True   # 自启动引导卡是否显示 (点过一次后不再提示)
        # 白名单 (v10): 信任的文件键集合 (与风险归类同口径, 按文件名记忆), 持久化到 settings.json
        self.whitelist = set()
        # 手动黑名单 (v11): 用户明确不收录的文件键集合, 与白名单互斥, 持久化到 settings.json
        self.blacklist = set()
        # 内嵌风险引擎扫描器 (实例级复用, 带 size+mtime 缓存)
        self._risk_scanner = None
        self._load_settings()

    # ==================== 宿主壳识别 (v8) ====================

    def _detect_host_app(self):
        """读 /proc/self/cmdline 识别宿主包名 (Android, Chaquopy 进程内有效)。
        返回 "ysc" (影视仓) / "avbox" (AVBox) / "xinghe" (星河) / "" (其它/Windows)。"""
        try:
            with open("/proc/self/cmdline", "rb") as fp:
                raw = fp.read()
            pkg = raw.decode("utf-8", "replace").split("\x00")[0].strip()
        except Exception:
            return ""
        if self.YSC_PKG in pkg:
            return "ysc"
        if self.AVBOX_PKG in pkg:
            return "avbox"
        if self.XINGHE_PKG in pkg:
            return "xinghe"
        return ""

    def _host_display_name(self):
        return {"ysc": "影视仓", "avbox": "AVBox", "xinghe": "星河"}.get(
            self.host_app, "")

    def _rel_to_root(self, path):
        """路径转存储根相对 posix 路径; 越界时退化为纯文件名"""
        rel = self._posix(path)
        root = self._posix(STORAGE_ROOT).rstrip("/") + "/"
        if rel.startswith(root):
            return rel[len(root):]
        return os.path.basename(rel)

    def _host_config_paths(self):
        """三份订阅的 (主路径, 快捷副本) 列表
        [(影视仓主, 影视仓快捷), (AVBox主, AVBox快捷), (星河主, 星河快捷)]"""
        return [
            (os.path.join(BASE_DIR, self.YSC_CONFIG_NAME),
             os.path.join(STORAGE_ROOT, self.YSC_CONFIG_ROOT_NAME)),
            (os.path.join(BASE_DIR, self.AVBOX_CONFIG_NAME),
             os.path.join(STORAGE_ROOT, self.AVBOX_CONFIG_ROOT_NAME)),
            (os.path.join(BASE_DIR, self.XINGHE_CONFIG_NAME),
             os.path.join(STORAGE_ROOT, self.XINGHE_CONFIG_ROOT_NAME)),
        ]

    def _manager_self_file(self):
        """本脚本在存储中的落地路径 (源管家/源管家.py)"""
        return os.path.join(BASE_DIR, "源管家.py")

    # ==================== 设置持久化 ====================

    def _settings_path(self):
        return os.path.join(ASSETS_DIR, self.SETTINGS_NAME)

    def _load_settings(self):
        try:
            with open(self._settings_path(), "r", encoding="utf-8") as fp:
                data = json.loads(fp.read())
            if isinstance(data, dict):
                te = data.get("type_enabled")
                if isinstance(te, dict):
                    for k in self.type_enabled:
                        if k in te:
                            self.type_enabled[k] = bool(te[k])
                sm = data.get("sort_mode")
                if sm in ("keyword", "alpha"):
                    self.sort_mode = sm
                if "autostart_hint" in data:
                    self.autostart_hint = bool(data.get("autostart_hint"))
                wl = data.get("whitelist")
                if isinstance(wl, list):
                    self.whitelist = set(str(x) for x in wl if x)
                bl = data.get("blacklist")
                if isinstance(bl, list):
                    self.blacklist = set(str(x) for x in bl if x)
        except Exception:
            pass

    def _save_settings(self):
        try:
            self._atomic_write(self._settings_path(), {
                "type_enabled": self.type_enabled,
                "sort_mode": self.sort_mode,
                "autostart_hint": self.autostart_hint,
                "whitelist": sorted(self.whitelist),
                "blacklist": sorted(self.blacklist),
            })
        except Exception:
            pass

    # ==================== 拼音首字母 (GBK 区间查表) ====================

    _GBK_PINYIN_TABLE = (
        (0xB0A1, 0xB0C5, "A"), (0xB0C6, 0xB2BF, "B"), (0xB2C0, 0xB4ED, "C"),
        (0xB4EE, 0xB6E9, "D"), (0xB6EA, 0xB7A1, "E"), (0xB7A2, 0xB8C0, "F"),
        (0xB8C1, 0xB9FD, "G"), (0xB9FE, 0xBBF6, "H"), (0xBBF7, 0xBFA5, "J"),
        (0xBFA6, 0xC0AB, "K"), (0xC0AC, 0xC2E7, "L"), (0xC2E8, 0xC4C2, "M"),
        (0xC4C3, 0xC5B5, "N"), (0xC5B6, 0xC5BD, "O"), (0xC5BE, 0xC6D9, "P"),
        (0xC6DA, 0xC8BA, "Q"), (0xC8BB, 0xC8EF, "R"), (0xC8F0, 0xCBF9, "S"),
        (0xCBFA, 0xCDD9, "T"), (0xCDDA, 0xCEF3, "W"), (0xCEF4, 0xD1B8, "X"),
        (0xD1B9, 0xD4D0, "Y"), (0xD4D1, 0xD7F9, "Z"),
    )

    def _first_letter(self, name):
        """取名称首字符的排序字母: 英文直取大写, 中文按 GBK 拼音区间, 其他归 #"""
        if not name:
            return "#"
        c = name[0]
        if "a" <= c.lower() <= "z":
            return c.upper()
        if "\u4e00" <= c <= "\u9fff":
            try:
                b = c.encode("gbk")
                if len(b) == 2:
                    code = (b[0] << 8) | b[1]
                    for lo, hi, letter in self._GBK_PINYIN_TABLE:
                        if lo <= code <= hi:
                            return letter
            except Exception:
                pass
        return "#"

    def _strip_alpha_prefix(self, name):
        """去掉字母排序模式加在 name 前的字母前缀 (兼容 [X] 与旧版「"X" 」「"X 」格式)"""
        s = str(name or "")
        if s.startswith("[") and len(s) >= 4 and s[2] == "]" and s[3] == " ":
            return s[4:]
        if s.startswith('"') and len(s) >= 4:
            if s[2] == '"' and s[3] == " ":
                return s[4:]
            if s[2] == " ":
                return s[3:]
        return s

    def _normalize_auto_name(self, name):
        """自动条目名称规范化: 剥离历史版本追加的名称尾巴
        (v6- 的「"自动"」等) 与旧字母排序前缀 (「"X" 」/「"X 」),
        再按当前 sort_mode 重新生成名称。
        名称生成规则统一收敛在此, 排序模式切换/版本升级后逐扫描收敛旧名称。"""
        text = str(name or "")
        for note in self.AUTO_NOTE_LEGACY:
            if text.endswith(note):
                text = text[: -len(note)]
                break
        # 剥离任意版本字母排序前缀后重算 ([X] / "X"  / "X 三代格式)
        text = self._strip_alpha_prefix(text)
        if self.sort_mode == "alpha":
            return "[{}] {}".format(self._first_letter(text), text)
        return text

    # ==================== 工作目录与图标 ====================

    def _ensure_work_dirs(self):
        """创建 源管家/py、js、node、php、json 目录 (不写图标到磁盘, 避免污染相册)"""
        for path in (PY_DIR, JS_DIR, NODE_DIR, PHP_DIR, SUB_DIR):
            try:
                if not os.path.isdir(path):
                    os.makedirs(path)
            except Exception:
                pass

    # ==================== 图片: 本地代理 HTTP 通道 (真机实证) ====================

    # PeekPro ProxyServer 固定监听端口 (启动日志: "代理服务器启动成功，端口: 9978",
    # base/localProxy.pyc 缺省值同为 9978)
    DEFAULT_PROXY_PORT = 9978
    # 本地脚本源在 PeekPro 配置中的固定 key (logcat 实证 sourceKey=local)
    LOCAL_SITE_KEY = "local"

    def _pic_url(self, name):
        """卡片图标出图: PeekPro 内优先走本地代理 HTTP 通道
        (真机 arm64 列表渲染器对 data:image URI 显示空白, 实测;
        data URI 仅作非 PeekPro 壳的兜底), 不写磁盘不污染相册"""
        if name in ICONS_B64 and self._in_peekpro():
            return self._proxy_url("pic", name)
        b64 = ICONS_B64.get(name)
        if b64:
            return "data:image/jpeg;base64," + b64
        return ""

    def _in_peekpro(self):
        """是否运行在 PeekPro 进程内 (proxy_handler 可导入); 结果缓存"""
        flag = getattr(self, "_peekpro_flag", None)
        if flag is None:
            try:
                import proxy_handler  # noqa: F401
                flag = True
            except Exception:
                flag = False
            self._peekpro_flag = flag
        return flag

    def _proxy_url(self, param, value):
        """构造 PeekPro 内置代理地址 /proxy?do=py&siteKey=..&{param}={value}"""
        # 端口在同一 App 进程生命周期内固定, 探测成功一次即缓存,
        # 避免每张卡片都走一次 Chaquopy Java 反射 (首屏 6+ 张卡)
        if not self.proxy_port:
            self.proxy_port = self._detect_proxy_port()
        port = self.proxy_port or self.DEFAULT_PROXY_PORT
        if not self.site_key:
            # siteKey 探测失败也不影响: handle_proxy 在 siteKey 未命中时会
            # 回退到最近缓存的爬虫 (渲染首屏图片时本实例必已缓存)
            try:
                env = self._app_env()
                self.site_key = (env or {}).get("our_key") or self.LOCAL_SITE_KEY
            except Exception:
                self.site_key = self.LOCAL_SITE_KEY
        return "http://127.0.0.1:{}/proxy?do=py&siteKey={}&{}={}".format(
            port, urllib.parse.quote(self.site_key), param, value)

    def _sub_url(self, serve):
        return self._proxy_url("sub", serve)

    def localProxy(self, params):
        """PeekPro 本地代理入口:
        /proxy?do=py&siteKey={key}&pic={name}  -> 卡片图标字节 (从 ICONS_B64 内存返回)
        /proxy?do=py&siteKey={key}&sub={token} -> 订阅文件原文 (json/xml)
        返回 [状态码, 类型, 字节], proxy_handler 会自动 base64 回传"""
        p = params if isinstance(params, dict) else {}
        pic = str(p.get("pic") or "").strip()
        if pic and re.fullmatch(r"[A-Za-z0-9_]{1,40}", pic):
            cached = self._pic_cache.get(pic)
            if cached is not None:
                return cached
            b64 = ICONS_B64.get(pic)
            if b64:
                raw = base64.b64decode(b64)
                result = [200, self._sniff_mime(raw), raw]
                self._pic_cache[pic] = result
                return result
        sub = str(p.get("sub") or "").strip()
        if sub and re.fullmatch(r"[A-Za-z0-9_]{1,60}", sub):
            return self._serve_subscription(sub)
        return [404, "text/plain", "not found"]

    def _serve_subscription(self, token):
        """按令牌分发 SUB_DIR 下已扫描到的订阅文件 (路径限定在 SUB_DIR 内)"""
        # 代理线程可能早于 UI 扫描: 只做发现性扫描, 不写注入/不触发重启
        self._ensure_discovered()
        base = os.path.realpath(SUB_DIR)
        for s in self.guided:
            if s.get("type") != "SUB" or s.get("serve") != token:
                continue
            try:
                real = os.path.realpath(s["path"])
                if real != base and not real.startswith(base + os.sep):
                    continue
                with open(real, "rb") as fp:
                    raw = fp.read(self.MAX_SOURCE_SIZE)
                return [200, s.get("mime") or "application/json; charset=utf-8", raw]
            except Exception:
                return [404, "text/plain", "sub read failed"]
        return [404, "text/plain", "sub not found"]

    def _ensure_discovered(self):
        """仅扫描发现 (代理回调使用), 不做注册表/Hive 写入与重启调度"""
        with self.lock:
            if self.scan_time:
                return
            self.sources, self.guided, self.ignored = [], [], []
            try:
                self._scan_all()
            except Exception:
                pass

    @staticmethod
    def _sniff_mime(raw):
        """按文件头嗅探真实 MIME, 避免扩展名与实际格式不符"""
        if raw[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if raw[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            return "image/webp"
        if raw[:3] == b"GIF":
            return "image/gif"
        return "image/jpeg"

    # ==================== PeekPro 进程内环境探测 ====================

    def _app_env(self):
        """读取 proxy_handler 注入的实时配置。
        返回 {"config":dict, "config_dir":str, "our_key":str, "py":dict, "js":dict}
        非 PeekPro 环境 (无 proxy_handler 模块) 返回 None"""
        try:
            import proxy_handler as ph
        except Exception:
            return None
        env = {"config": None, "config_dir": "", "our_key": "", "py": None, "js": None}
        cfg = getattr(ph, "_current_config", None)
        if isinstance(cfg, dict):
            env["config"] = cfg
        env["config_dir"] = str(getattr(ph, "_config_dir", "") or "")
        sites = self._extract_site_list(cfg)
        our_name = str(getattr(self, "name", "") or "源管家").strip()
        # 1) 优先按站点名称定位自身 (Hive 同步后 filePath 会变成内部副本名,
        #    不能再靠 api 文件名 == 源管家.py 匹配)
        for s in sites:
            if str(s.get("name") or "").strip() == our_name:
                env["our_key"] = str(s.get("key") or "")
                break
        # 2) 兜底: api 文件名 == 源管家.py (旧版本/外部配置场景)
        if not env["our_key"]:
            for s in sites:
                api = urllib.parse.unquote(str(s.get("api") or s.get("url") or ""))
                api = api.replace("file://", "")
                if os.path.basename(api.replace("\\", "/")).lower() == "源管家.py":
                    env["our_key"] = str(s.get("key") or "")
                    break
        # 3) 兜底: 按 key 前缀找本脚本生成的自体站点
        if not env["our_key"]:
            for s in sites:
                if str(s.get("key") or "").startswith(self.GENERATED_PREFIX + "py_"):
                    env["our_key"] = str(s.get("key") or "")
                    break
        # 模板条目: 排除本站点自身 (其 api 同样以 .py 结尾, 会被误选为模板)
        env["py"] = next((s for s in sites
                          if str(s.get("key") or "") != env["our_key"]
                          and str(s.get("api") or "").lower().endswith(".py")), None)
        env["js"] = next((s for s in sites
                          if str(s.get("key") or "") != env["our_key"]
                          and (str(s.get("api") or "").lower().endswith(".js")
                               or str(s.get("ext") or "").lower().endswith(".js"))), None)
        return env

    def _detect_proxy_port(self):
        """PeekPro: base.localProxy.set_port 由原生层设置"""
        try:
            from base import localProxy as lp
            return int(lp.get_port())
        except Exception:
            return 0

    def _app_context(self):
        """PeekPro 进程内 Application Context (Chaquopy Java 互操作)"""
        try:
            from com.chaquo.python import Python
            return Python.getPlatform().getApplication()
        except Exception:
            return None

    def _app_files_dir(self):
        ctx = self._app_context()
        if ctx is None:
            return ""
        try:
            return ctx.getFilesDir().getAbsolutePath()
        except Exception:
            return ""

    def _overlay_granted(self):
        """悬浮窗 (SYSTEM_ALERT_WINDOW) 权限状态。非 Android 环境返回 None。"""
        ctx = self._app_context()
        if ctx is None:
            return None
        try:
            from android.provider import Settings as JSettings
            return bool(JSettings.canDrawOverlays(ctx))
        except Exception:
            return None

    def _restart_audit_path(self):
        return os.path.join(ASSETS_DIR, self.RESTART_AUDIT_NAME)

    def _save_restart_audit(self, data):
        try:
            os.makedirs(ASSETS_DIR, exist_ok=True)
            with open(self._restart_audit_path(), "w", encoding="utf-8") as fp:
                json.dump(data, fp, ensure_ascii=False)
        except Exception:
            pass

    def _relaunch_intent(self, ctx):
        """与调度时逐字段一致的拉起 Intent (取消残留闹钟时必须完全匹配才找得到)"""
        from android.content import Intent as JIntent
        pkg = ctx.getPackageName()
        intent = JIntent("android.intent.action.MAIN")
        intent.setClassName(pkg, pkg + ".MainActivity")
        intent.addFlags(0x10000000 | 0x00008000 | 0x00200000)
        return intent

    def _cancel_relaunch_alarms(self, ctx):
        """取消上次调度残留的拉起闹钟: 主闹钟已成功拉起时, 兜底闹钟不能再触发二次重启"""
        try:
            from android.app import AlarmManager, PendingIntent
            am = ctx.getSystemService("alarm")
            intent = self._relaunch_intent(ctx)
            for code in self.RESTART_PI_CODES:
                try:
                    pi = PendingIntent.getActivity(
                        ctx, code, intent,
                        int(PendingIntent.FLAG_NO_CREATE) | int(PendingIntent.FLAG_IMMUTABLE))
                except Exception:
                    pi = None
                if pi is None:
                    continue
                try:
                    am.cancel(pi)
                except Exception:
                    pass
                try:
                    pi.cancel()
                except Exception:
                    pass
        except Exception:
            pass

    def _audit_restart(self):
        """自动重启链路自检 (每个进程只做一次), 并清掉上次残留的拉起闹钟。

        判定依据: 自杀前落盘的调度时刻 -> 本次进程启动时刻 的间隔。
        间隔很短 = 就是闹钟把进程拉起来的 (链路通); 间隔很长 = 应用是被用户手动
        打开的, 说明这次闹钟被 ROM 拦掉了 (真机不便取 logcat 时的取证手段)。"""
        if self._restart_audited:
            return
        self._restart_audited = True
        data = None
        try:
            with open(self._restart_audit_path(), "r", encoding="utf-8") as fp:
                data = json.load(fp)
        except Exception:
            data = None
        if not isinstance(data, dict):
            data = {"last": None, "history": []}
        last = data.get("last")
        changed = False
        if isinstance(last, dict) and not last.get("seen"):
            import time as _time
            now_ts = int(_time.time())
            gap = now_ts - int(last.get("at") or 0)
            last["seen"] = now_ts
            last["gap"] = gap
            last["ok"] = gap <= self.RESTART_AUDIT_OK_GAP
            hist = data.get("history")
            if not isinstance(hist, list):
                hist = []
            hist.append(dict(last))
            data["history"] = hist[-5:]
            changed = True
        self._restart_audit = data
        if changed:
            self._save_restart_audit(data)
        ctx = self._app_context()
        if ctx is not None:
            self._cancel_relaunch_alarms(ctx)

    def _record_restart_schedule(self, mode, delay_ms, backup_ms, overlay):
        """自杀前落盘一条调度记录, 供下次进程启动自检回填"""
        import time as _time
        data = self._restart_audit if isinstance(self._restart_audit, dict) \
            else {"last": None, "history": []}
        data["last"] = {
            "at": int(_time.time()),
            "at_str": _time.strftime("%Y-%m-%d %H:%M:%S", _time.localtime()),
            "mode": mode,
            "delay_ms": delay_ms,
            "backup_ms": backup_ms,
            "overlay": bool(overlay),
            "vendor": self._vendor_name() or "unknown",
            "seen": None,
        }
        self._restart_audit = data
        self._save_restart_audit(data)

    def _overlay_state_text(self):
        state = self._overlay_granted()
        if state is None:
            return "非 Android 环境/不可检测"
        return "已授权" if state else "未授权"

    def _restart_audit_text(self):
        """自动重启链路自检结论 (给「扫描状态」与自启动引导页显示)"""
        data = self._restart_audit if isinstance(self._restart_audit, dict) else {}
        last = data.get("last") if isinstance(data.get("last"), dict) else None
        if not last:
            return ("尚无自动重启记录 (点「🔄 刷新站源列表」可测一次链路)\n"
                    "  悬浮窗权限: {} · 厂商: {}".format(
                        self._overlay_state_text(), self._vendor_label()))
        mode = {"alarmclock": "setAlarmClock (悬浮窗已授权, BAL 豁免)",
                "alarm": "普通闹钟 set()"}.get(str(last.get("mode")),
                                               str(last.get("mode")))
        head = ("上次调度: {} · {}\n"
                "  主闹钟 {}ms / 兜底闹钟 {}ms · 悬浮窗 {} · 厂商 {}").format(
                    last.get("at_str") or "-", mode,
                    int(last.get("delay_ms") or 0), int(last.get("backup_ms") or 0),
                    "已授权" if last.get("overlay") else "未授权", last.get("vendor"))
        if not last.get("seen"):
            return head + "\n  结果: ⏳ 未回填 (当前进程可能正是被这次闹钟拉起的)"
        if last.get("ok"):
            tail = ""
            if int(last.get("gap") or 0) > 25:
                tail = " · 超过 25 秒, 说明主闹钟被系统吞掉, 这次是兜底闹钟拉起的"
            return head + "\n  结果: ✅ 自动拉起成功 · 间隔 {} 秒{}".format(
                last.get("gap"), tail)
        return head + ("\n  结果: ❌ 未自动拉起 · 间隔 {} 秒后才重新进入 "
                       "(判定为手动打开, 闹钟被 ROM 拦掉)").format(last.get("gap"))

    def _open_overlay_settings(self):
        """跳系统悬浮窗授权页 (ACTION_MANAGE_OVERLAY_PERMISSION)。
        荣耀/MagicOS 与小米/MIUI 均支持该 Intent, 返回是否成功发起跳转。"""
        ctx = self._app_context()
        if ctx is None:
            return False
        try:
            from android.content import Intent as JIntent
            from android.net import Uri as JUri
            from android.provider import Settings as JSettings
            pkg = ctx.getPackageName()
            intent = JIntent(JSettings.ACTION_MANAGE_OVERLAY_PERMISSION)
            intent.setData(JUri.parse("package:" + pkg))
            intent.addFlags(0x10000000)  # FLAG_ACTIVITY_NEW_TASK
            ctx.startActivity(intent)
            return True
        except Exception as exc:
            self.sync_notes.append("⚠️ 跳转悬浮窗授权页失败: {}".format(exc))
            return False

    def _vendor_name(self):
        """厂商名 (小写): xiaomi / redmi / vivo / iqoo / oppo / huawei / honor ..."""
        try:
            from android.os import Build
            return str(Build.MANUFACTURER or "").strip().lower()
        except Exception:
            return ""

    # 默认禁止后台拉起 App 的厂商 (杀进程后闹钟被拦, 需手动开自启动/后台弹窗)
    AUTOSTART_NEEDED_VENDORS = {
        "xiaomi": "小米/MIUI", "redmi": "红米/MIUI",
        "vivo": "vivo/OriginOS", "iqoo": "iQOO/OriginOS",
        "oppo": "OPPO/ColorOS", "realme": "realme UI",
        "oneplus": "一加/ColorOS", "letv": "乐视",
    }

    def _vendor_label(self):
        vendor = self._vendor_name()
        return self.AUTOSTART_NEEDED_VENDORS.get(vendor, vendor or "未知厂商")

    def _need_autostart_guide(self):
        """是否显示自启动引导卡: 仅在已知会拦截后台拉起的厂商上提示,
        且用户未点击过该卡 (点击一次即持久化隐藏)。"""
        if not self.autostart_hint:
            return False
        return self._vendor_name() in self.AUTOSTART_NEEDED_VENDORS

    def _open_autostart_settings(self):
        """跳系统「自启动管理」页 (小米/vivo 杀进程后闹钟拉不起 App 时用)。

        各厂商入口 Activity 不同, 依次尝试; 全部失败则退回应用详情页。
        返回是否成功发起跳转。"""
        ctx = self._app_context()
        if ctx is None:
            return False
        pkg = ctx.getPackageName()
        vendor = self._vendor_name()
        entries = {
            "xiaomi": [("com.miui.securitycenter",
                        "com.miui.permcenter.autostart.AutoStartManagementActivity")],
            "redmi": [("com.miui.securitycenter",
                       "com.miui.permcenter.autostart.AutoStartManagementActivity")],
            "vivo": [("com.vivo.permissionmanager",
                      "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"),
                     ("com.iqoo.secure",
                      "com.iqoo.secure.ui.phoneoptimize.AddWhiteListActivity")],
            "iqoo": [("com.vivo.permissionmanager",
                      "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"),
                     ("com.iqoo.secure",
                      "com.iqoo.secure.ui.phoneoptimize.AddWhiteListActivity")],
            "oppo": [("com.coloros.safecenter",
                      "com.coloros.safecenter.permission.startup.StartupAppListActivity")],
            "realme": [("com.coloros.safecenter",
                        "com.coloros.safecenter.permission.startup.StartupAppListActivity")],
            "oneplus": [("com.oneplus.security",
                         "com.oneplus.security.chainlaunch.view.ChainLaunchAppListActivity")],
            "huawei": [("com.huawei.systemmanager",
                        "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity")],
            "honor": [("com.hihonor.systemmanager",
                       "com.hihonor.systemmanager.startupmgr.ui.StartupNormalAppListActivity"),
                      ("com.huawei.systemmanager",
                       "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity")],
        }
        try:
            from android.content import Intent as JIntent
            from android.content import ComponentName as JComponent
            candidates = entries.get(vendor, [])
            # 未命中厂商时, 兜底尝试各家入口 (部分 ROM 会改名但 Activity 仍在)
            if not candidates:
                seen = []
                for group in entries.values():
                    for pair in group:
                        if pair not in seen:
                            seen.append(pair)
                candidates = seen
            for comp_pkg, comp_cls in candidates:
                try:
                    intent = JIntent()
                    intent.setComponent(JComponent(comp_pkg, comp_cls))
                    intent.addFlags(0x10000000)  # FLAG_ACTIVITY_NEW_TASK
                    ctx.startActivity(intent)
                    return True
                except Exception:
                    continue
            # 最终兜底: 应用详情页
            from android.net import Uri as JUri
            from android.provider import Settings as JSettings
            intent = JIntent(JSettings.ACTION_APPLICATION_DETAILS_SETTINGS)
            intent.setData(JUri.parse("package:" + pkg))
            intent.addFlags(0x10000000)
            ctx.startActivity(intent)
            return True
        except Exception as exc:
            self.sync_notes.append("⚠️ 跳转自启动设置页失败: {}".format(exc))
            return False

    def _autostart_detail(self):
        """自启动引导详情页"""
        vendor = self._vendor_name()
        vendor_label = {
            "xiaomi": "小米/MIUI", "redmi": "红米/MIUI",
            "vivo": "vivo/OriginOS", "iqoo": "iQOO/OriginOS",
            "oppo": "OPPO/ColorOS", "realme": "realme/realmeUI",
            "oneplus": "一加/ColorOS", "huawei": "华为/EMUI",
            "honor": "荣耀/MagicOS",
        }.get(vendor, vendor or "未知厂商")
        return {
            "vod_id": self.AUTOSTART_ID,
            "vod_name": "🚀 自启动 / 后台弹窗设置",
            "vod_pic": self._pic_url("status"),
            "vod_remarks": vendor_label,
            "vod_content": (
                "当前厂商: {vendor}\n\n"
                "现象: 杀进程后系统不允许从后台重新拉起 App。\n"
                "小米/vivo/OPPO 等 ROM 对「后台拉起 Activity」有独立开关, 闹钟到点也会被拦下,\n"
                "表现为点刷新/排序/开关后应用直接消失、不再自己回来。\n\n"
                "vivo/OriginOS 需要三个互相独立的开关 (少一个就拉不起来):\n"
                "  1. i管家 → 应用管理 → 权限管理 → 自启动 (允许自启动/关联启动/后台活动)\n"
                "  2. i管家 → 应用管理 → 权限管理 → 后台弹出界面 (允许)\n"
                "  3. 设置 → 应用与权限 → 权限管理 → 悬浮窗 (允许显示在其他应用上层)\n"
                "  另: 设置 → 电池 → 后台高耗电, 把本应用加进白名单\n"
                "小米/MIUI: 应用设置 → 权限管理 → 自启动 + 后台弹出界面 + 电池无限制\n\n"
                "怎么判断哪一步没通:\n"
                "  点「🔄 刷新站源列表」→ 应用若没自动回来, 手动打开后看下面这行自检结论:\n"
                "  ❌ 未自动拉起 = 闹钟被 ROM 拦掉 (权限/省电问题);\n"
                "  ✅ 但间隔超过 25 秒 = 主闹钟被吞掉, 是靠 30 秒兜底闹钟救回来的。\n\n"
                "自动重启链路自检:\n{audit}"
            ).format(vendor=vendor_label, audit=self._restart_audit_text()),
            "action": self.ACTION_AUTOSTART,
        }

    # ==================== App 内部存储自省 (PeekPro 站点真实存储) ====================

    def _sp_entries(self):
        """枚举 FlutterSharedPreferences 的全部条目 {key: value}。
        PeekPro 注册了 shared_preferences 插件, 自定义站点大概率存这里"""
        ctx = self._app_context()
        if ctx is None:
            return {}
        try:
            raw = ctx.getSharedPreferences("FlutterSharedPreferences", 0).getAll()
            try:
                return {str(k): raw.get(k) for k in raw.keySet()}
            except Exception:
                return dict(raw)
        except Exception:
            return {}

    def _sp_put(self, key, value_str):
        ctx = self._app_context()
        if ctx is None:
            return False
        try:
            sp = ctx.getSharedPreferences("FlutterSharedPreferences", 0)
            return bool(sp.edit().putString(key, value_str).commit())
        except Exception:
            return False

    def _sp_data_dir(self):
        ctx = self._app_context()
        if ctx is None:
            return ""
        try:
            return str(ctx.getApplicationInfo().dataDir)
        except Exception:
            return ""

    def _sp_site_stores(self):
        """返回 SharedPreferences 中值为站点列表 JSON 的条目 [(key, data, 原始字符串)]"""
        stores = []
        for k, v in self._sp_entries().items():
            if not isinstance(v, str) or len(v) < 20 or len(v) > self.MAX_SOURCE_SIZE:
                continue
            try:
                data = json.loads(v)
            except Exception:
                continue
            lst, _ = self._find_site_list(data)
            if lst is not None:
                stores.append((k, data, v))
        return stores

    def _sync_shared_prefs(self, env):
        """自省 SharedPreferences: 找到值为站点列表 JSON 的条目并合并注入。
        返回成功写回的条目数"""
        entries = self._sp_entries()
        if not entries:
            self.sync_notes.append("SharedPreferences 不可读 (非 Chaquopy 环境), 走文件注入")
            return 0
        self.sync_notes.append("SharedPreferences 共 {} 个条目, 开始自省...".format(len(entries)))
        hits = self._sp_site_stores()
        if not hits:
            self.sync_notes.append(
                "SharedPreferences 中未发现站点列表条目 (可能用 sqflite 或新版 pb 格式存储)")
            self._note_pb_pref()
            return 0
        written = 0
        for k, data, old_raw in hits:
            lst, _ = self._find_site_list(data)
            try:
                changed = self._merge_into_list(lst, env)
            except Exception as exc:
                self.sync_notes.append("SharedPreferences[{}] 合并失败: {}".format(k, exc))
                continue
            if not changed:
                self.sync_notes.append("SharedPreferences[{}] 已是最新".format(k))
                continue
            new_raw = json.dumps(data, ensure_ascii=False)
            safe = re.sub(r"[^A-Za-z0-9_.-]", "_", k)[-60:] or "sp"
            backup = os.path.join(ASSETS_DIR, "sp_bak_{}.json".format(safe))
            try:
                with open(backup, "wb") as fp:
                    fp.write(old_raw.encode("utf-8"))
            except Exception:
                backup = "(备份失败)"
            if self._sp_put(k, new_raw):
                written += 1
                self.sync_notes.append("✅ 已注入 {} 项 -> SharedPreferences[{}] (原值备份: {})".format(
                    changed, k, backup))
            else:
                self.sync_notes.append("SharedPreferences[{}] 写回失败".format(k))
        return written

    def _note_pb_pref(self):
        """检测新版 shared_preferences 的 protobuf 文件 (getAll 读不到)"""
        data_dir = self._sp_data_dir()
        if not data_dir:
            return
        pb = os.path.join(data_dir, "shared_prefs", "FlutterSharedPreferences.preferences_pb")
        if os.path.isfile(pb):
            self.sync_notes.append("⚠️ 检测到新版 pb 偏好文件 ({}字节), 若本次未生效请把状态页反馈".format(
                os.path.getsize(pb)))

    def _note_sqlite_tables(self):
        """只读自省 sqflite 数据库: 把含站点结构的表记进 notes (不写入, 避免破坏)"""
        try:
            import sqlite3
        except Exception:
            return
        roots = []
        data_dir = self._sp_data_dir()
        if data_dir:
            roots.append(os.path.join(data_dir, "databases"))
            roots.append(os.path.join(data_dir, "app_flutter"))
        files_dir = self._app_files_dir()
        if files_dir and files_dir not in roots:
            roots.append(files_dir)
        seen, checked = set(), 0
        for root in roots:
            if not root or not os.path.isdir(root) or root in seen:
                continue
            seen.add(root)
            try:
                walk = list(os.walk(root))
            except Exception:
                continue
            for dirpath, dirnames, filenames in walk:
                if os.path.relpath(dirpath, root).count(os.sep) >= 2:
                    dirnames[:] = []
                    continue
                for fn in filenames:
                    low = fn.lower()
                    if not low.endswith((".db", ".sqlite")) \
                            or low.endswith(("-wal", "-shm", "-journal")):
                        continue
                    if checked >= self.SYNC_MAX_FILES:
                        return
                    checked += 1
                    p = os.path.join(dirpath, fn)
                    try:
                        conn = sqlite3.connect(p)
                        cur = conn.cursor()
                        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
                        tables = [str(r[0]) for r in cur.fetchall()]
                        hits = []
                        for tname in tables[:40]:
                            try:
                                cur.execute('SELECT * FROM "{}" LIMIT 5'.format(tname.replace('"', '""')))
                                rows = cur.fetchall()
                            except Exception:
                                continue
                            blob = " ".join(str(c) for row in rows for c in row
                                            if isinstance(c, (str, bytes)))[:4000]
                            if '"api"' in blob or '"sites"' in blob or '"vod_id"' in blob:
                                hits.append(tname)
                        conn.close()
                        if hits:
                            self.sync_notes.append("SQLite 发现: {} -> 表 {}".format(fn, ", ".join(hits)))
                    except Exception:
                        continue

    # ==================== 壳协议接口 ====================

    def getName(self):
        return self.name

    def init(self, extend=""):
        text = str(extend or "").strip()
        if text.startswith("{"):
            try:
                cfg = json.loads(text)
                registry = str(cfg.get("registry", "")).strip()
                if registry:
                    self.registry_path = (
                        registry
                        if os.path.isabs(registry)
                        else os.path.join(STORAGE_ROOT, registry)
                    )
            except Exception as exc:
                self.warnings.append("extend 配置解析失败: {}".format(exc))

    def getDependence(self):
        return []

    def homeContent(self, filter):
        # PeekPro 启动时会从两个线程并发调用两次 homeContent (实测):
        # 必须全程持锁, 否则线程 B 的强制重扫会在清空 self.sources 的瞬间
        # 撞上线程 A 的卡片渲染, 导致 A 渲染出空列表红灯 (灯态闪烁/卡死红灯)
        with self.lock:
            self._ensure_scanned(force=True)  # 每次进入站点自动重新扫描
            # 顶栏固定 4 个: 🏠首页 / 脚本设置 / 扫描配置 / 📋站源详情;
            # 源分类不占用顶栏, 收进「📋 站源详情」的一行「分类」chip 里,
            # chip 选项按当前扫描结果动态生成 (有内容才出现, 没有就不显示)
            classes = [{"type_id": self.HOME_TID, "type_name": "🏠 首页"},
                       {"type_id": self.SCRIPTSET_TID, "type_name": "脚本设置"},
                       {"type_id": self.SCAN_CONFIG_TID, "type_name": "扫描配置"},
                       {"type_id": self.SOURCE_LIST_TID, "type_name": "📋 站源详情"}]
            total = (len(self.sources) + len(self.manual_sources)
                     + len(self.blocked) + len(self.removed)
                     + len(self.external) + len(self.guided) + len(self.ignored))
            cat_opts = [{"n": "全部 ({})".format(total), "v": "all"}]
            # 风险归类 (动态): 高危/中危/低危/安全
            counts = self._risk_level_counts()
            for lv, label, icon in (("high", "高危", "🔴"), ("medium", "中危", "🟠"),
                                    ("low", "低危", "🟡"), ("safe", "安全", "🟢")):
                if counts.get(lv):
                    cat_opts.append({"n": "{} {} ({})".format(icon, label, counts[lv]),
                                     "v": "risk_" + lv})
            # 黑名单 = 被风险扫描拦下的源; 白名单 = 已加白的源 (有内容才显示)
            if self.blocked:
                cat_opts.append({"n": "⛔ 黑名单 ({})".format(len(self.blocked)),
                                 "v": "blacklist"})
            wl_count = len(self._whitelisted_sources())
            if wl_count:
                cat_opts.append({"n": "⚪ 白名单 ({})".format(wl_count), "v": "whitelist"})
            # 来源类型 (动态): 自动/手动/PY/JS/引导/忽略
            if self.sources:
                cat_opts.append({"n": "自动 ({})".format(len(self.sources)), "v": "auto"})
            if self.manual_sources:
                cat_opts.append({"n": "手动 ({})".format(len(self.manual_sources)),
                                 "v": "manual"})
            injectable = self.sources + self.manual_sources
            for stype in ("PY", "JS"):
                count = len([s for s in injectable if s.get("type") == stype])
                if count:
                    cat_opts.append({"n": "{} ({})".format(stype, count), "v": stype})
            for stype in self.GUIDED_TYPES:
                count = len([s for s in self.guided if s.get("type") == stype])
                if count:
                    cat_opts.append({"n": "{} ({})".format(
                        self.GUIDED_TYPE_NAMES.get(stype, stype), count), "v": stype})
            if self.ignored:
                cat_opts.append({"n": "忽略 ({})".format(len(self.ignored)),
                                 "v": "ignored"})
            return {"class": classes, "list": self._home_items(),
                    "filters": {self.SOURCE_LIST_TID: [
                        {"key": "cat", "name": "分类", "value": cat_opts}]}}

    def homeVideoContent(self):
        # 必须返回空: PeekPro 会把 homeContent.list 与 homeVideoContent.list
        # 拼接显示在"精选"页, 两边都返回会导致卡片重复
        return {"list": []}

    def categoryContent(self, tid, pg, filter, ext):
        self._ensure_scanned()
        tid = str(tid)
        if tid == self.HOME_TID:
            # 「🏠 首页」分类: 内容等同精选页功能卡 (无精选页的壳从这里进功能卡)
            with self.lock:
                return self._paged(self._home_items(), pg)
        if tid == self.SCAN_CONFIG_TID:
            # 特殊小写 type_id, 必须在 tid.upper() 之前拦截
            return self._paged(self._scan_config_items(), pg)
        if tid == self.SCRIPTSET_TID:
            # 脚本设置分类 (小写特殊 type_id), 同样需在 tid.upper() 之前拦截
            return self._paged(self._script_set_items(), pg)
        # 「📋 站源详情」: 一行「分类」chip 切换, ext 传 {"cat": 分类值}, 缺省全部
        cat = "all"
        if ext:
            try:
                opts = json.loads(ext) if isinstance(ext, str) else ext
                if isinstance(opts, dict):
                    cat = str(opts.get("cat") or "all")
            except Exception:
                cat = "all"
        return self._source_list_content(cat, pg)

    def _source_list_content(self, tid, pg):
        """站源分类列表: tid 为「分类」chip 的值 (homeContent 动态生成, 有内容才出现)。
        双击加白只挂「⛔ 黑名单」, 双击移出只挂「⚪ 白名单」;
        「🔴 高危」等风险分类恢复普通详情页 (展示风险扫描结果)。"""
        with self.lock:
            written = list(self.sources) + list(self.manual_sources)
            unwritten = (list(self.blocked) + list(self.removed)
                         + [dict(s, status="ignored") for s in self.ignored]
                         + list(self.external) + list(self.guided))
            items = written + unwritten
            if tid == "all":
                pass
            elif tid == "blacklist":
                # 黑名单 = 被风险扫描拦下、没能写入站源列表的源
                items = [s for s in items if s.get("status") == "blocked"]
            elif tid == "whitelist":
                items = [s for s in items if s.get("whitelisted")]
            elif tid.startswith("risk_"):
                lv = tid[5:]
                keys = {self._risk_file_key(s) for s in self._risk_items()
                        if ((s.get("risk") or {}).get("level") or "") == lv}
                items = [s for s in items if self._risk_file_key(s) in keys]
            elif tid == "auto":
                items = [s for s in items if s.get("status") == "auto"]
            elif tid == "manual":
                items = [s for s in items if s.get("status") == "manual"]
            elif tid in self.GUIDED_TYPES:
                items = [s for s in self.guided if s.get("type") == tid]
            elif tid == "ignored":
                items = [s for s in items if s.get("status") == "ignored"]
            elif tid in ("PY", "JS"):
                items = [s for s in items if s.get("type") == tid]
            else:
                items = []
        result = self._paged(items, pg, show_risk=True)
        if tid == "blacklist":
            self._apply_whitelist_affordance(result, add=True)
        elif tid == "whitelist":
            self._apply_whitelist_affordance(result, add=False)
        return result

    def _apply_whitelist_affordance(self, result, add):
        """指示灯式白名单交互: 卡片带 action, 支持 action 的壳点击不进入详情页,
        单击提示、快速双击=「是」; 不支持的壳走 detailContent 确认页 (按 vod_id 后缀识别)。"""
        for v in result["list"]:
            plain_id = v.get("vod_id")
            if not isinstance(plain_id, str):
                continue
            v["vod_id"] = plain_id + (self.RISK_CLICK_SUFFIX if add else self.WL_CLICK_SUFFIX)
            v["action"] = self.ACTION_WL_TOGGLE_PREFIX + plain_id
            remarks = v.get("vod_remarks") or ""
            if add:
                src = self._find_any_source(plain_id) or {}
                if src.get("blacklisted"):
                    v["vod_remarks"] = remarks + " · 点此移出黑名单 (双击=是)"
                else:
                    v["vod_remarks"] = remarks + " · 点此加白 (双击=是)"
            else:
                v["vod_remarks"] = remarks + " · 点此移出 (双击=是)"
                name = v.get("vod_name") or ""
                if not name.startswith("⚪"):
                    v["vod_name"] = "⚪ " + name  # 白名单白色指示灯

    def _whitelisted_sources(self):
        """当前扫描结果里已加白名单的源 (自动 + 手动), 供「⚪ 白名单」筛选与计数使用"""
        return [s for s in self.sources + self.manual_sources if s.get("whitelisted")]

    def _risk_rank(self, risk):
        """风险档次序号 (越小越高); 等级缺失/非法排到最后"""
        lv = (risk or {}).get("level")
        if lv in self.RISK_LEVEL_ORDER:
            return self.RISK_LEVEL_ORDER.index(lv)
        return len(self.RISK_LEVEL_ORDER)

    def _risk_file_key(self, source):
        """风险归类去重键: 同名脚本视为同一个源。

        同一份爬虫可能同时存在于「源管家/py」与「Download 的 QQ/微信 目录」,
        或存在多份副本, 按文件名归并后才不会一个文件被拆进多个风险分类。"""
        name = str(source.get("name") or "").strip().lower()
        if name:
            return "n:" + name
        path = str(source.get("path") or "")
        if path:
            return "p:" + os.path.normcase(os.path.realpath(path))
        return "i:" + str(source.get("id") or "")

    def _risk_effective_level(self, risk):
        """文件最终风险标: 取「引擎定级」与「逐条命中的严重级」中的最高者。

        一个文件常同时命中多项 (既有高危项又有中危项), 归类只认最高那一档;
        不再被置信度门限/管理画像压到低档, 否则会出现「有高危命中却归到中危」。
        反面同样成立: 引擎因组合判定升到高危时, 不会被逐条命中拉低。"""
        levels = []
        if isinstance(risk, dict):
            levels.append(risk.get("level"))
            findings = risk.get("findings")
            if isinstance(findings, list):
                levels += [f.get("severity") for f in findings if isinstance(f, dict)]
        best, best_rank = "", len(self.RISK_LEVEL_ORDER)
        for lv in levels:
            if lv in self.RISK_LEVEL_ORDER:
                rank = self.RISK_LEVEL_ORDER.index(lv)
                if rank < best_rank:
                    best, best_rank = lv, rank
        if best:
            return best
        return (risk.get("level") if isinstance(risk, dict) else "") or ""

    def _risk_items(self):
        """已做风险判定的条目 (PY / JS; 引导类不做风险扫描)。
        含三类: 站源 / 被拦截的高危源 / Download 下 QQ·微信 目录里的外部 py。
        同一文件只保留风险标最高的那一条 —— 命中多项时统一归到最高档。
        白名单源已被信任, 不进任何风险归类 (高危列表不再显示)。"""
        best = {}
        for s in (self.sources + self.manual_sources
                  + self.blocked + self.external):
            if s.get("whitelisted"):
                continue  # 白名单: 信任项不进风险归类
            if s.get("blacklisted"):
                continue  # 手动黑名单: 用户决定项只在「⛔ 黑名单」里显示
            risk = s.get("risk") if isinstance(s.get("risk"), dict) else None
            if not risk or not risk.get("level"):
                continue
            key = self._risk_file_key(s)
            old = best.get(key)
            if old is None or self._risk_rank(risk) < self._risk_rank(old.get("risk")):
                best[key] = s
        return list(best.values())

    def _risk_level_counts(self):
        counts = {lv: 0 for lv in self.RISK_LEVEL_ORDER}
        for s in self._risk_items():
            lv = (s.get("risk") or {}).get("level")
            if lv in counts:
                counts[lv] += 1
        return counts

    def _risk_light(self):
        """风险扫描卡的指示灯: 有高危→红, 中危→橙, 低危→黄, 全安全→绿, 未扫描→白"""
        counts = self._risk_level_counts()
        if not self.scan_time or not any(counts.values()):
            # 全部风险命中都已被白名单信任时, 视同全安全 (绿灯)
            if self.scan_time and self._whitelisted_sources():
                return self.RISK_LEVEL_ICON["safe"]
            return "⚪"
        for lv in ("high", "medium", "low"):
            if counts.get(lv):
                return self.RISK_LEVEL_ICON[lv]
        return self.RISK_LEVEL_ICON["safe"]

    def _paged(self, items, pg, show_risk=False):
        """列表分页: 有数据时 pagecount=9999 允许壳继续翻页拉取剩余内容,
        空页时 pagecount 收敛为当前页码, 阻止空转。
        show_risk=True 时卡片名前缀风险标 (仅风险归类分类传入)。"""
        try:
            page = int(pg) if pg else 1
        except (TypeError, ValueError):
            page = 1
        if page < 1:
            page = 1
        start = (page - 1) * self.PAGE_SIZE
        videos = []
        for s in items[start:start + self.PAGE_SIZE]:
            if isinstance(s, dict) and s.get("vod_id"):
                videos.append(s)
            else:
                videos.append(self._source_vod(s, show_risk=show_risk))
        pagecount = 9999 if videos else page
        return {"list": videos, "page": page, "pagecount": pagecount,
                "limit": self.PAGE_SIZE, "total": len(items)}

    def _scan_config_items(self):
        """扫描配置分类的格式开关卡"""
        items = []
        icon_map = {"PY": "py", "JS": "js", "NODE": "node", "PHP": "php", "SUB": "sub"}
        for stype in ("PY", "JS", "NODE", "PHP", "SUB"):
            enabled = self.type_enabled.get(stype, True)
            light = "🟢" if enabled else "🔴"
            label = self.GUIDED_TYPE_NAMES.get(stype, stype)
            state_text = "已开启 · 可扫描到" if enabled else "已关闭 · 扫描时跳过"
            items.append({
                "vod_id": "__scan_config_{}__".format(stype.lower()),
                "vod_name": "{} {} 扫描".format(light, label),
                "vod_pic": self._pic_url(icon_map[stype]),
                "vod_remarks": "Toggle · {}".format(state_text),
                "action": self.ACTION_TOGGLE_TYPE_PREFIX + stype,
            })
        return items

    def _script_set_items(self):
        """「脚本设置」分类: 风险扫描卡 + 排序卡 x2 + 生成订阅卡 x2"""
        # ---- 排序卡 (互斥, 灯标在名称前) ----
        sort_items = [
            {
                "vod_id": self.SORT_KEYWORD_ID,
                "vod_name": "{} 🔤 关键词排序".format(
                    "🟢" if self.sort_mode == "keyword" else "🔴"),
                "vod_pic": self._pic_url("status"),
                "vod_remarks": "按 设置→4K→视→播→育→童→刷→眠→戏→漫→短→听→书→画→游→瑟 排序 · 点此切换",
                "action": self.ACTION_SET_SORT_PREFIX + "keyword",
            },
            {
                "vod_id": self.SORT_ALPHA_ID,
                "vod_name": "{} 🔤 字母排序".format(
                    "🟢" if self.sort_mode == "alpha" else "🔴"),
                "vod_pic": self._pic_url("status"),
                "vod_remarks": "按文件首字字母排序, 名称前加「[X]」前缀 · 点此切换",
                "action": self.ACTION_SET_SORT_PREFIX + "alpha",
            },
        ]
        # ---- 生成订阅卡 x2 ----
        tvbox_exists = any(os.path.isfile(p) for p in self._tvbox_config_paths())
        if tvbox_exists:
            py_count = len([s for s in self.sources if s.get("type") == "PY"])
            if py_count == 0:
                # 首页可能先于扫描渲染, 直接从已生成的订阅文件读真实站点数
                try:
                    import json as _json
                    with open(self._tvbox_config_path(), "r", encoding="utf-8") as fh:
                        py_count = len(_json.load(fh).get("sites", []))
                except Exception:
                    py_count = 0
            export_remarks = "已生成 {} 个PY源 · 点此更新并看导入方法".format(py_count)
        else:
            export_remarks = "FongMi/影视壳用 · 点此一键生成订阅"
        host_name = self._host_display_name()
        host_paths = [p for pair in self._host_config_paths() for p in pair]
        host_exists = any(os.path.isfile(p) for p in host_paths)
        if host_name:
            host_remarks = "宿主 {} · 点此生成/查看三壳订阅".format(host_name)
        elif host_exists:
            host_remarks = "三份订阅已生成 · 点此更新并看导入方法"
        else:
            host_remarks = "影视仓/AVBox(clan) + 星河(file) · 点此一键生成"
        export_items = [
            {
                "vod_id": self.EXPORT_TV_ID,
                "vod_name": "📥 导出影视壳配置",
                "vod_pic": self._pic_url("py"),
                "vod_remarks": export_remarks,
            },
            {
                "vod_id": self.EXPORT_HOST_ID,
                "vod_name": "📥 影视仓/AVBox/星河订阅",
                "vod_pic": self._pic_url("py"),
                "vod_remarks": host_remarks,
            },
        ]
        # ---- 风险扫描卡 (与刷新卡同款: 指示灯 + action 交互) ----
        counts = self._risk_level_counts()
        if self._restart_scheduled:
            risk_tail = "正在自动重启..."
        elif self.blocked:
            manual_black_cnt = len([s for s in self.blocked if s.get("blacklisted")])
            risk_tail = "已拦截 {} 个高危未写入站源 · 点此重扫".format(
                len(self.blocked) - manual_black_cnt)
        else:
            risk_tail = "点此重扫全部 PY 源"
        if self.external:
            risk_tail = "QQ/微信 目录另检出 {} 个 py · {}".format(len(self.external), risk_tail)
        risk_item = {
            "vod_id": self.RISK_SCAN_ID,
            "vod_name": "{} 🛡 风险扫描".format(self._risk_light()),
            "vod_pic": self._pic_url("status"),
            "vod_remarks": "高危 {} · 中危 {} · 低危 {} · 安全 {} · {}".format(
                counts["high"], counts["medium"], counts["low"], counts["safe"], risk_tail)
                + (" · ⚪白名单 {}".format(len(self._whitelisted_sources()))
                   if self._whitelisted_sources() else "")
                + (" · ⛔黑名单 {}".format(sum(
                    1 for s in self.blocked if s.get("blacklisted")))
                   if any(s.get("blacklisted") for s in self.blocked) else ""),
            "action": self.ACTION_RISK_SCAN,
        }
        return [risk_item] + sort_items + export_items

    def detailContent(self, array):
        source_id = str(array[0]) if isinstance(array, (list, tuple)) and array else str(array or "")
        # 点击来源后缀 (v10): 高危分类 -> 加白确认页; 白名单分类 -> 移出确认页
        click_ctx = ""
        for _sfx, _ctx in ((self.RISK_CLICK_SUFFIX, "risk"), (self.WL_CLICK_SUFFIX, "wl")):
            if source_id.endswith(_sfx):
                source_id = source_id[:-len(_sfx)]
                click_ctx = _ctx
                break
        # 动作卡拦截: 支持 action 的壳走 action(), 不支持的壳走这里执行后返回空列表
        if source_id == self.RESCAN_ID:
            self._do_rescan()
            return {"list": []}
        if source_id == self.REFRESH_ID:
            self._do_refresh()
            return {"list": []}
        if source_id == self.CLEAR_ID:
            self._do_clear()
            return {"list": []}
        if source_id == self.SORT_KEYWORD_ID:
            self._do_set_sort("keyword")
            return {"list": []}
        if source_id == self.SORT_ALPHA_ID:
            self._do_set_sort("alpha")
            return {"list": []}
        if source_id.startswith("__scan_config_") and source_id.endswith("__"):
            stype = source_id[len("__scan_config_"):-2].upper()
            self._do_toggle_type(stype)
            return {"list": []}
        if source_id in (self.STATE_ID,):
            # 空返回会让壳弹"获取播放地址失败", 因此点击直接显示扫描状态
            return {"list": [self._status_detail()]}
        if source_id == self.EXPORT_TV_ID:
            self._ensure_scanned()
            with self.lock:
                path, count, error = self._export_tvbox_config(force=True)
            return {"list": [self._tvbox_export_detail(path, count, error)]}
        if source_id == self.EXPORT_HOST_ID:
            self._ensure_scanned()
            with self.lock:
                return {"list": [self._host_export_detail()]}
        if source_id == self.STATUS_ID:
            return {"list": [self._status_detail()]}
        if source_id == self.HELP_ID:
            return {"list": [self._help_detail()]}
        if source_id == self.OVERLAY_GUIDE_ID:
            return {"list": [self._overlay_guide_detail()]}
        if source_id == self.RISK_SCAN_ID:
            self._do_risk_scan()
            return {"list": []}
        if source_id == self.AUTOSTART_ID:
            self._do_autostart()
            return {"list": [self._autostart_detail()]}
        guided = next((s for s in self.guided if s["id"] == source_id), None)
        if guided is not None:
            return {"list": [self._guide_detail(guided)]}
        source = None
        for s in (self.sources + self.ignored + self.manual_sources + self.removed
                  + self.blocked + self.external):
            if s["id"] == source_id:
                source = s
                break
        if not source:
            return {"list": [{"vod_id": source_id, "vod_name": "源不存在", "vod_content": "请重新扫描后再试。"}]}
        # ===== 白名单双击确认 (v10): action 通道由 action() 处理;
        # 不支持 action 的壳 (或同时触发 detailContent) 走这里, 同样实现
        # 单击弹提示 + 快速双击=是, 返回空列表使壳停留在列表页便于连点。
        if click_ctx in ("risk", "wl"):
            import time as _t
            now = _t.time()
            # action() 刚处理过同一次点击 (壳可能同时回调 action 与 detail):
            # 直接返回空, 不重复弹提示、不重复执行
            if now - self._last_wl_action_time < 0.5:
                return {"list": []}
            intent_add = (click_ctx == "risk")
            if intent_add and source.get("whitelisted"):
                return {"list": [], "msg": "该脚本已在白名单, 无需重复加入"}
            if (not intent_add) and not source.get("whitelisted"):
                return {"list": [], "msg": "该脚本不在白名单, 无需移出"}
            # 与 action() 共用同一套 pending 判定: 单击记录待确认, 双击窗口内执行
            msg = self._do_whitelist_toggle(source["id"])
            return {"list": [], "msg": msg}
        if source.get("status") == "removed":
            return {"list": [{
                "vod_id": source_id,
                "vod_name": source["name"],
                "vod_pic": "",
                "vod_remarks": "🗑 已删除",
                "vod_content": "该爬虫文件已被删除, 本次扫描已将其站点从列表移除。\n站源有变更时 App 会自动重启刷新, 对应条目将从站源列表消失。",
            }]}
        status_text = {"manual": "🖐 已添加 · 手动 (指向同一文件, 未重复生成)",
                       "blocked": "🚫 高危 · 未写入站源 (风险扫描拦截)",
                       "external": "📥 QQ/微信 收文件 · 未收录 (仅风险扫描展示)",
                       "auto": "✅ 已添加 · 自动 (本脚本注入)"}.get(source.get("status", "auto"), "")
        if source.get("blacklisted"):
            status_text = "⛔ 手动黑名单 · 未写入站源 (你已加入)"
        site_text = json.dumps(source.get("site") or {}, ensure_ascii=False, indent=2)
        risk = source.get("risk") if isinstance(source.get("risk"), dict) else None
        risk_text = ""
        if risk:
            risk_text = "\n\n风险扫描结果:\n{}\n".format(format_findings_text(risk))
        if source.get("status") == "external":
            tail = ("该文件在 Download 的 QQ/微信 收文件目录里, 只做风险扫描展示, 不会被收录为站源,"
                    "也不会写入订阅。\n如需使用, 请把它放进「源管家/py/」目录后再刷新。")
            content = ("状态: {}\n类型: {}\n文件: {}{}{}").format(
                status_text, source["type"], source["path"], risk_text, "\n\n" + tail)
        else:
            if source.get("status") == "blocked":
                if source.get("blacklisted"):
                    tail = ("该源已被你加入「⛔ 黑名单」, 不会写入站源列表, 重扫也不会恢复为自动判定。\n"
                            "如需恢复: 点下方「⛔ 移出黑名单」, 之后按风险扫描结果自动处理。\n"
                            "注意: 手动导入的源仍会留在壳的站源配置里, 需在壳里自行删除。")
                else:
                    tail = ("该源被风险扫描判为高危, 已阻止写入站源列表 (不会出现在壳的站点里)。\n"
                            "信任该脚本时: 到「⛔ 黑名单」分类快速双击本卡片 (即选「是」),"
                            "即可加入白名单并正常写入站源 (之后可在「⚪ 白名单」分类里双击移出)。")
            else:
                tail = ("站源有变更时 App 会自动重启刷新, 该站点即可出现在站源列表;"
                        "也可进源管家点「🔄 刷新站源列表」手动触发。")
                if source.get("whitelisted"):
                    tail = ("该脚本已在白名单 (你确认信任), 判为高危也正常写入站源, 不进风险归类。\n"
                            "如需移出: 到「⚪ 白名单」分类快速双击本卡片确认,"
                            "移出后若仍判高危将重新被拦。\n") + tail
            content = (
                "状态: {}\n类型: {}\n文件: {}\n相对路径: {}\n\n生成的站点配置:\n{}\n{}{}"
            ).format(status_text, source["type"], source["path"], source["relative"],
                     site_text, risk_text, tail)
        item = {
            "vod_id": source_id,
            "vod_name": source["name"],
            "vod_pic": "",
            "vod_remarks": source.get("type", ""),
            "vod_content": content,
        }
        # 手动决定按钮 (v11): 直接在此页加入/移出白名单、黑名单, 决定持久化, 重扫不覆盖
        if source.get("status") in ("auto", "manual", "blocked", "external"):
            play_from, play_url = self._decision_buttons(source)
            item["vod_play_from"] = play_from
            item["vod_play_url"] = play_url
        return {"list": [item]}

    def _decision_buttons(self, source):
        """详情页「白/黑名单」按钮 (vod_play_url 选集格式, playerContent 拦截执行)。
        加入后按文件名记入 settings.json, 每次扫描都会重新套用 ——
        一键扫描不会退回高危/自动判定, 只有用户再次点「移出」才会改变。"""
        key = self._risk_file_key(source)
        white = key in self.whitelist
        black = key in self.blacklist
        pairs = []
        if white:
            pairs.append(("⚪ 移出白名单", self.WL_DEL_PREFIX + source["id"]))
        else:
            pairs.append(("⚪ 加入白名单", self.WL_ADD_PREFIX + source["id"]))
        if black:
            pairs.append(("⛔ 移出黑名单", self.BL_DEL_PREFIX + source["id"]))
        elif source.get("status") == "blocked":
            pairs.append(("⛔ 加入黑名单 (记住该选择)", self.BL_ADD_PREFIX + source["id"]))
        else:
            pairs.append(("⛔ 加入黑名单", self.BL_ADD_PREFIX + source["id"]))
        return ("⚪ 白名单 / ⛔ 黑名单",
                "#".join("{}${}".format(label, url) for label, url in pairs))

    def _whitelist_confirm(self, source, add):
        """白名单是/否确认页 (v10, 兜底通道): 不支持 action 交互的壳点高危/白名单分类卡片
        会进详情页, 以选集按钮 (vod_play_url) 呈现「是否加入/移出白名单」是/否,
        点击后由 playerContent 拦截执行; 支持 action 的壳走指示灯式连点确认, 不进本页。"""
        risk = source.get("risk") if isinstance(source.get("risk"), dict) else None
        risk_text = ""
        if risk:
            risk_text = "\n\n风险扫描结果:\n{}\n".format(format_findings_text(risk))
        status_text = {"manual": "🖐 已添加 · 手动",
                       "blocked": "🚫 高危 · 未写入站源 (风险扫描拦截)",
                       "external": "📥 QQ/微信 收文件 · 未收录 (仅风险扫描展示)",
                       "auto": "✅ 已添加 · 自动"}.get(source.get("status", "auto"), "")
        if add:
            question = "是否加入白名单"
            yes_label = "✅ 是 (信任并写入站源)"
            no_label = "❌ 否 (保持拦截)"
            yes_url = self.WL_ADD_PREFIX + source["id"]
            body = (
                "状态: {}\n类型: {}\n文件: {}\n\n"
                "该脚本被风险扫描判为高危, 目前已阻止写入站源列表。\n\n"
                "选「是」: 表示你信任该脚本, 按文件名记入白名单 —— 立即重新扫描并正常写入站源列表;\n"
                "此后不再出现在高危等风险归类, 集中在「⚪ 白名单」分类里显示 (同名文件一并生效)。\n\n"
                "选「否」: 维持拦截, 不做任何改动。{}"
            ).format(status_text, source.get("type", ""), source.get("path", ""), risk_text)
        else:
            question = "是否移出白名单"
            yes_label = "✅ 是 (移出白名单)"
            no_label = "❌ 否 (保留白名单)"
            yes_url = self.WL_DEL_PREFIX + source["id"]
            body = (
                "状态: {}\n类型: {}\n文件: {}\n\n"
                "该脚本目前在白名单中 (你确认信任), 判为高危也正常写入站源、不进风险归类。\n\n"
                "选「是」: 移出白名单并重新扫描 —— 若仍判为高危将重新被拦截、不再写入站源列表。\n\n"
                "选「否」: 保留白名单, 不做任何改动。{}"
            ).format(status_text, source.get("type", ""), source.get("path", ""), risk_text)
        return {
            "vod_id": source["id"],
            "vod_name": source["name"],
            "vod_pic": "",
            "vod_remarks": "⚠️ " + question,
            "vod_content": body,
            "vod_play_from": question,
            "vod_play_url": "{}${}#{}${}".format(yes_label, yes_url, no_label, self.WL_CANCEL),
        }

    def searchContent(self, key, quick, pg="1"):
        self._ensure_scanned()
        lower = str(key or "").strip().lower()
        with self.lock:
            if not lower:
                items = []
            else:
                items = [s for s in self.sources + self.guided + self.manual_sources + self.blocked
                         if lower in s["name"].lower()]
        return self._paged(items, pg)

    def playerContent(self, flag, id, vipFlags):
        # 白名单/黑名单按钮 (vod_play_url) 在此拦截执行 (v11)
        sid = str(id or "")
        if sid.startswith(self.WL_ADD_PREFIX):
            msg = self._do_whitelist_add(sid[len(self.WL_ADD_PREFIX):])
            return {"parse": 0, "url": "", "header": {}, "msg": msg}
        if sid.startswith(self.WL_DEL_PREFIX):
            msg = self._do_whitelist_del(sid[len(self.WL_DEL_PREFIX):])
            return {"parse": 0, "url": "", "header": {}, "msg": msg}
        if sid.startswith(self.BL_ADD_PREFIX):
            msg = self._do_blacklist_add(sid[len(self.BL_ADD_PREFIX):])
            return {"parse": 0, "url": "", "header": {}, "msg": msg}
        if sid.startswith(self.BL_DEL_PREFIX):
            msg = self._do_blacklist_del(sid[len(self.BL_DEL_PREFIX):])
            return {"parse": 0, "url": "", "header": {}, "msg": msg}
        if sid == self.WL_CANCEL:
            return {"parse": 0, "url": "", "header": {}, "msg": "已取消, 名单未改动"}
        return {"parse": 0, "url": "", "header": {}, "msg": "这是配置管理条目, 不能作为媒体播放。"}

    # ==================== 动作执行 (action 与 detailContent 双通道共用) ====================

    def _do_rescan(self):
        """一键扫描: 立即执行扫描并写入站源; 检测到文件/Hive 变更才杀进程重启。"""
        with self.lock:
            self._scan_and_write(force=True)
            scheduled = False
            if not self.error and self._refresh_pending:
                scheduled = self._schedule_self_restart(0, manual=True)
            msg = "扫描完成: {} 个源".format(len(self.sources))
            if self.error:
                msg += " · {}".format(self.error)
            elif scheduled or self._restart_scheduled:
                msg += " · 检测到变更, 正在重启 App 刷新站源列表"
            else:
                msg += " · 无变更, 站源已是最新"
            return msg

    def _do_refresh(self):
        """刷新站源列表: 重新扫描, 检测到变更时调度重启"""
        with self.lock:
            self._ensure_scanned(force=True)
            if self._refresh_pending and not self.error:
                self._schedule_self_restart(0, manual=True)
            return "刷新完成"

    def _do_clear(self):
        """一键清除自动站点"""
        with self.lock:
            self._clear_generated()
            return self.write_state

    def _do_set_sort(self, mode):
        """切换排序模式并重新扫描写入"""
        if mode not in ("keyword", "alpha"):
            return "未知排序模式"
        with self.lock:
            self.sort_mode = mode
            self._save_settings()
            self._scan_and_write(force=True)
            # 排序变了名称前缀一定变, 无条件立即重启刷新
            self._schedule_self_restart(0, manual=True)
            return "已切换到{}排序".format("关键词" if mode == "keyword" else "字母")

    def _do_toggle_type(self, stype):
        """切换扫描格式开关"""
        if stype not in self.type_enabled:
            return "未知类型"
        with self.lock:
            self.type_enabled[stype] = not self.type_enabled[stype]
            self._save_settings()
            state = "开启" if self.type_enabled[stype] else "关闭"
            # 开关交互: 点了就刷新 (杀进程重启, 重渲染灯状态)
            self._schedule_self_restart(0, manual=True)
            return "{} 扫描已{}".format(self.GUIDED_TYPE_NAMES.get(stype, stype), state)

    def _do_risk_scan(self):
        """风险扫描卡: 强制重扫并重做风险判定 (高危源不写入站源)。
        与刷新卡同款机制: 有站源变更时调度自动重启刷新 UI。"""
        with self.lock:
            self._scan_and_write(force=True)
            if self.hive_changed and not self.error:
                self._schedule_self_restart(0, manual=True)
            counts = self._risk_level_counts()
            return "风险扫描完成: 高危 {} · 中危 {} · 低危 {} · 安全 {}".format(
                counts["high"], counts["medium"], counts["low"], counts["safe"])

    def _find_any_source(self, source_id):
        """按 id 在全部源列表里查找 (站源/手动/被拦/外部/忽略/已删)"""
        for s in (self.sources + self.manual_sources + self.blocked
                  + self.external + self.ignored + self.removed):
            if s.get("id") == source_id:
                return s
        return None

    def _do_whitelist_toggle(self, source_id):
        """黑名单/白名单分类源卡片的指示灯式点击 (v11):
        单击只弹 Toast 提示 (不进详情页、不改数据);
        快速双击 = 「是」, 按当前状态执行 加白/移出白名单/移出黑名单 并重扫重启。
        待确认带意图: 若期间状态已被其它通道改变 (如确认页加白), 不重复执行反向操作。"""
        import time
        with self.lock:
            source = self._find_any_source(source_id)
            if not source:
                return "源不存在, 请重新扫描后再试"
            if source.get("whitelisted"):
                intent = "del"       # 白名单 -> 再次操作 = 移出
            elif source.get("blacklisted"):
                intent = "bl_del"    # 手动黑名单 -> 再次操作 = 移出黑名单
            else:
                intent = "add"       # 自动拦截的高危 -> 操作 = 加入白名单
            now = time.time()
            pending = self._wl_pending.get(source_id)
            if not (pending and now - pending[0] <= self.WL_PENDING_SECONDS
                    and pending[1] == intent):
                # 单击 (或双击超时/意图已变): 仅记录待确认并提示
                self._wl_pending[source_id] = (now, intent)
                if intent == "del":
                    return "⚠️ 是否移出白名单? 快速双击本卡片 = 是 (移出后若仍判高危将重新被拦)"
                if intent == "bl_del":
                    return "⚠️ 是否移出黑名单? 快速双击本卡片 = 是 (恢复风险自动判定)"
                return "⚠️ 是否加入白名单? 快速双击本卡片 = 是 (信任该脚本并写入站源)"
            # 双击确认 (窗口内, 意图一致): 执行
            self._wl_pending.pop(source_id, None)
            if intent == "del":
                return self._do_whitelist_del(source_id)
            if intent == "bl_del":
                return self._do_blacklist_del(source_id)
            return self._do_whitelist_add(source_id)

    def _set_decision(self, key, decision):
        """写入用户决定 (white/black/""=清除), 白黑互斥并持久化到 settings.json。
        每次扫描 _apply_risk_scan 都会重新套用这里的决定, 风险引擎不得覆盖;
        只有用户再次点加白/加黑/移出才会改变。"""
        changed = False
        if decision == "white":
            if key in self.blacklist:
                self.blacklist.discard(key)
                changed = True
            if key not in self.whitelist:
                self.whitelist.add(key)
                changed = True
        elif decision == "black":
            if key in self.whitelist:
                self.whitelist.discard(key)
                changed = True
            if key not in self.blacklist:
                self.blacklist.add(key)
                changed = True
        else:
            if key in self.whitelist:
                self.whitelist.discard(key)
                changed = True
            if key in self.blacklist:
                self.blacklist.discard(key)
                changed = True
        if changed:
            self._save_settings()
        return changed

    def _do_whitelist_add(self, source_id):
        """白名单确认点「是」(或连点确认): 按文件名记入白名单并移出黑名单, 重扫后正常写入站源"""
        with self.lock:
            source = self._find_any_source(source_id)
            if not source:
                return "源不存在, 请重新扫描后再试"
            self._wl_pending.pop(source_id, None)
            self._set_decision(self._risk_file_key(source), "white")
            self._scan_and_write(force=True)
            if self.hive_changed and not self.error:
                self._schedule_self_restart(0, manual=True)
            return "已加入白名单: {} · 已重新扫描并写入站源列表 (重扫不会退回高危)".format(
                source["name"])

    def _do_whitelist_del(self, source_id):
        """移出白名单: 清除用户决定后重扫, 恢复风险扫描自动判定 (v11)"""
        with self.lock:
            source = self._find_any_source(source_id)
            if not source:
                return "源不存在, 请重新扫描后再试"
            self._wl_pending.pop(source_id, None)
            self._set_decision(self._risk_file_key(source), "")
            self._scan_and_write(force=True)
            if self.hive_changed and not self.error:
                self._schedule_self_restart(0, manual=True)
            return "已移出白名单: {} · 已恢复自动判定, 若仍判高危将被拦截".format(source["name"])

    def _do_blacklist_add(self, source_id):
        """详情页「⛔ 加入黑名单」: 按文件名记入手动黑名单, 重扫后不再写入站源"""
        with self.lock:
            source = self._find_any_source(source_id)
            if not source:
                return "源不存在, 请重新扫描后再试"
            self._wl_pending.pop(source_id, None)
            self._set_decision(self._risk_file_key(source), "black")
            self._scan_and_write(force=True)
            if self.hive_changed and not self.error:
                self._schedule_self_restart(0, manual=True)
            return "已加入黑名单: {} · 已重新扫描, 该文件不再写入站源 (重扫也不会恢复)".format(
                source["name"])

    def _do_blacklist_del(self, source_id):
        """详情页「⛔ 移出黑名单」: 清除用户决定后重扫, 恢复风险扫描自动判定"""
        with self.lock:
            source = self._find_any_source(source_id)
            if not source:
                return "源不存在, 请重新扫描后再试"
            self._wl_pending.pop(source_id, None)
            self._set_decision(self._risk_file_key(source), "")
            self._scan_and_write(force=True)
            if self.hive_changed and not self.error:
                self._schedule_self_restart(0, manual=True)
            return "已移出黑名单: {} · 已恢复自动判定, 判为高危将被拦截".format(source["name"])

    def _do_autostart(self):
        """跳转系统「自启动 / 后台弹出界面」设置页 (小米/vivo 杀进程后拉不起来时用)"""
        with self.lock:
            if self.autostart_hint:
                # 点过一次就不再提示 (持久化), 避免首页常驻红卡
                self.autostart_hint = False
                self._save_settings()
        if self._open_autostart_settings():
            return "已跳转到系统自启动/后台弹窗设置页, 请允许本应用自启动与后台弹出界面"
        return "跳转失败, 请手动前往 设置→应用→自启动管理 开启"

    def action(self, action):
        """PeekPro/WebHTV 壳 action 回调入口: 点击带 action 字段的 vod 时调用"""
        action = str(action)
        if action == self.ACTION_RESCAN:
            msg = self._do_rescan()
            return {"code": 0, "msg": msg}
        if action == self.ACTION_REFRESH:
            msg = self._do_refresh()
            return {"code": 0, "msg": msg}
        if action == self.ACTION_CLEAR:
            msg = self._do_clear()
            return {"code": 0, "msg": msg}
        if action.startswith(self.ACTION_SET_SORT_PREFIX):
            mode = action[len(self.ACTION_SET_SORT_PREFIX):]
            msg = self._do_set_sort(mode)
            return {"code": 0, "msg": msg}
        if action.startswith(self.ACTION_TOGGLE_TYPE_PREFIX):
            stype = action[len(self.ACTION_TOGGLE_TYPE_PREFIX):].upper()
            msg = self._do_toggle_type(stype)
            return {"code": 0, "msg": msg}
        if action == self.ACTION_RISK_SCAN:
            msg = self._do_risk_scan()
            return {"code": 0, "msg": msg}
        if action == self.ACTION_AUTOSTART:
            msg = self._do_autostart()
            return {"code": 0, "msg": msg}
        if action == self.ACTION_OVERLAY_GUIDE:
            granted = self._overlay_granted()
            if granted is True:
                return {"code": 0, "msg": "悬浮窗权限已授予, 无需操作"}
            if granted is None:
                return {"code": 0, "msg": "当前环境不支持权限检测"}
            if self._open_overlay_settings():
                return {"code": 0, "msg": "已跳转到系统悬浮窗授权页, 请打开「允许显示在其他应用上层」"}
            return {"code": 0, "msg": "跳转授权页失败, 请手动前往 设置→应用→悬浮窗 开启"}
        if action.startswith(self.ACTION_WL_TOGGLE_PREFIX):
            source_id = action[len(self.ACTION_WL_TOGGLE_PREFIX):]
            import time as _t
            # 写入类属性 (跨实例共享), 避免 self.xxx= 创建实例属性遮蔽类属性
            type(self)._last_wl_action_time = _t.time()
            msg = self._do_whitelist_toggle(source_id)
            return {"code": 0, "msg": msg}
        return {"code": 0, "msg": "未知操作"}

    def isVideoParse(self, url):
        return False

    def destroy(self):
        return "destroy"

    # ==================== 首页条目 ====================

    def _home_items(self):
        ready = self.write_state.startswith("已写入")
        status_name = "✅ 站点已合并" if ready else "⚠️ 站点未合并"
        if self.error:
            status_name = "❌ " + self.error[:30]
        valid = self.sources + self.manual_sources
        py_seen = len([s for s in valid if s.get("type") == "PY"]) \
            + len([i for i in self.ignored if i.get("type") == "PY"])
        js_seen = len([s for s in valid if s.get("type") == "JS"]) \
            + len([i for i in self.ignored if i.get("type") == "JS"])
        py_ok = len([s for s in valid if s.get("type") == "PY"])
        js_ok = len([s for s in valid if s.get("type") == "JS"])
        guided_counts = {
            t: len([s for s in self.guided if s.get("type") == t])
            for t in self.GUIDED_TYPES
        }
        if not (self.sources or self.manual_sources) and self.scan_time:
            status_remarks = "未发现爬虫 · 请按「使用说明」放入文件"
        else:
            status_remarks = "自动 {} · 手动 {} · {}".format(
                len(self.sources), len(self.manual_sources), self.write_state)
        if self._restart_scheduled:
            refresh_remarks = "检测到变更 · 正在自动重启..."
        elif self.hive_changed:
            refresh_remarks = "检测到变更 · 点此立即刷新"
        else:
            refresh_remarks = "重新扫描 · 无变更时秒回"
        # 结果灯: 扫到源(含手动已添加)=绿灯, 未扫到=红灯
        has_sources = bool(self.sources or self.manual_sources)
        result_light = "🟢" if has_sources else "🔴"
        # 动作灯: 同步 action 模型下 working 状态仅存在于执行期间, 返回后刷新即回白灯
        idle_light = "⚪"
        # 悬浮窗权限引导卡: 未授权(荣耀/MagicOS 常见)时置顶提示, 授权后自动隐藏
        overlay_card = []
        overlay_state = self._overlay_granted()
        if overlay_state is False:
            overlay_card.append({
                "vod_id": self.OVERLAY_GUIDE_ID,
                "vod_name": "🔴 🛡 悬浮窗权限未开启",
                "vod_pic": self._pic_url("status"),
                "vod_remarks": "不开自动重启会失效 (荣耀/小米常见) · 点此一键跳授权",
                "action": self.ACTION_OVERLAY_GUIDE,
            })
        # 自启动引导卡: 小米/vivo 杀进程后闹钟拉不起 App, 单独提示跳自启动设置
        if self._need_autostart_guide():
            overlay_card.append({
                "vod_id": self.AUTOSTART_ID,
                "vod_name": "🔴 🚀 自启动未开启 (杀进程后拉不起来)",
                "vod_pic": self._pic_url("status"),
                "vod_remarks": "{} · 点此一键跳自启动/后台弹窗设置".format(
                    self._vendor_label()),
                "action": self.ACTION_AUTOSTART,
            })
        return overlay_card + [
            {
                "vod_id": self.HELP_ID,
                "vod_name": "📖 使用说明 (爬虫文件放哪里?)",
                "vod_pic": self._pic_url("folder"),
                "vod_remarks": "首次使用请先点这里",
            },
            {
                "vod_id": self.RESCAN_ID,
                "vod_name": "{} ⚡ 一键扫描并加载".format(idle_light),
                "vod_pic": self._pic_url("scan"),
                "vod_remarks": "点此立即扫描并写入站源",
                "action": self.ACTION_RESCAN,
            },
            {
                "vod_id": self.REFRESH_ID,
                "vod_name": "{} 🔄 刷新站源列表".format(idle_light),
                "vod_pic": self._pic_url("scan"),
                "vod_remarks": refresh_remarks,
                "action": self.ACTION_REFRESH,
            },
            {
                "vod_id": self.STATE_ID,
                "vod_name": "{} 📊 扫描状态".format(result_light),
                "vod_pic": self._pic_url("status"),
                "vod_remarks": "PY 扫{}导{} · JS 扫{}导{} · NODE {} · PHP {} · 订阅 {}".format(
                    py_seen, py_ok, js_seen, js_ok,
                    guided_counts["NODE"], guided_counts["PHP"], guided_counts["SUB"]),
            },
            {
                "vod_id": self.STATUS_ID,
                "vod_name": "{} {}".format(result_light, status_name),
                "vod_pic": self._pic_url("status"),
                "vod_remarks": status_remarks,
            },
            {
                "vod_id": self.CLEAR_ID,
                "vod_name": "{} 🗑 一键清除自动站点".format(idle_light),
                "vod_pic": self._pic_url("clear"),
                "vod_remarks": "仅移除本脚本生成的站点, 保留手工项",
                "action": self.ACTION_CLEAR,
            },
        ]

    def _help_detail(self):
        return {
            "vod_id": self.HELP_ID,
            "vod_name": "📖 使用说明",
            "vod_pic": self._pic_url("folder"),
            "vod_remarks": "三步完成",
            "vod_content": (
                "第 1 步: 放文件\n"
                "  本脚本已自动在手机存储根目录创建「源管家」文件夹:\n"
                "    {py}\n      <- .py 爬虫, 自动导入站源列表\n"
                "    {js}\n      <- .js 普通猫源, 自动导入站源列表\n"
                "    {node}\n      <- Node 项目(含 package.json 的文件夹)/.cjs/.mjs\n"
                "    {php}\n      <- .php 脚本\n"
                "    {sub}\n      <- .json/.xml 站源订阅文件\n"
                "  只扫描这五个目录(含子目录), 放在别处的文件不会被收录。\n\n"
                "第 2 步: 自动扫描\n"
                "  每次进入本站点都会自动重新扫描 (无需点击)。\n"
                "  PY 与 JS 源会被自动导入: 脚本副本部署进 App 内部目录,\n"
                "  并写入站源列表 (Hive 站源帧)。\n"
                "  node/php/订阅 三类 PeekPro 不支持单文件直接注入 (实测写进\n"
                "  本地源配置会被剔除), 管家会把它们单列成 NODE/PHP/订阅 分类卡,\n"
                "  点开卡片即显示在 App 内的具体接入方法 (实验室/HTTP 订阅导入);\n"
                "  其中 json/xml 订阅还会生成本机订阅地址, 可直接粘贴导入。\n\n"
                "第 3 步: 自动刷新 (无需重启)\n"
                "  扫描发现站源有增删改时, App 会自动重启并回到首页,\n"
                "  新站点立即出现在站源列表, 不用手动杀进程。\n"
                "  也可点「🔄 刷新站源列表」手动触发; 无变更时秒回不重启。\n\n"
                "提示:\n"
                "- 以后新增了爬虫文件, 重新进入本站点即自动收录并自动刷新。\n"
                "- 已手工添加过同一文件的站点不会重复生成。\n"
                "- 删除爬虫文件后再扫描, 对应站点会自动移除。\n"
                "- 为防异常情况反复重启, 自动刷新带冷却保护 (15 秒)。\n"
                "- 若当前配置是远程订阅 (无本地文件), 注入会失败并提示。\n"
                "- 本脚本自身可以放在任意位置, 不影响扫描。\n\n"
                "风险扫描 (内置):\n"
                "- 每次扫描在写入站源前先对 PY/JS 源做静态风险检测 (只读代码, 不执行)。\n"
                "- 检测规则覆盖 py/js/php/html 四种语言, 按文件后缀只跑对应语言的规则。\n"
                "- 判为高危的源不会自动写入站源列表, 在「⛔ 黑名单」分类可见。\n"
                "- 信任某个被拦脚本时: 进「⛔ 黑名单」分类快速双击该卡片 (即选「是」),\n"
                "  即按文件名记入白名单并正常写入站源; 不支持动作交互的壳会打开「是否加入白名单」页选「是」。\n"
                "  白名单源在「⚪ 白名单」分类可见 (白色指示灯), 双击该分类里的卡片确认移出,\n"
                "  移出后若仍判高危将重新被拦。\n"
                "- 黑白名单是你自己的决定 (v11): 在任意源详情页点「⚪ 加入白名单」或「⛔ 加入黑名单」,\n"
                "  决定按文件名持久化 —— 一键扫描/重进来源都不会退回高危或自动判定,\n"
                "  只有你再点「移出」才会改变; 黑名单源不再写入站源, 只在「⛔ 黑名单」分类显示。\n"
                "- 源分类在「📋 站源详情」里以一行「分类」chip 切换, 有内容才出现 (不常驻):\n"
                "  全部/高危/中危/低危/安全/黑名单/白名单/自动/手动/PY/JS/引导接入/忽略。\n"
                "- 结果按 🔴高危 / 🟠中危 / 🟡低危 / 🟢安全 挂在卡片名前面 (白名单源不挂风险标)。\n"
                "- 另外会扫一遍 Download 下 QQ/微信 收文件的目录里的 py (上限 {ext} 个),"
                "只做风险展示, 一律不收录为站源、不写入订阅。\n"
                "- 排序、生成订阅、风险扫描三组卡片都在「脚本设置」分类里。"
            ).format(py=PY_DIR, js=JS_DIR, node=NODE_DIR, php=PHP_DIR, sub=SUB_DIR,
                     ext=self.EXTERNAL_MAX_FILES),
        }

    def _overlay_guide_detail(self):
        granted = self._overlay_granted()
        if granted is True:
            state_text = "已授予 ✅"
            tips = "悬浮窗权限正常, 自动重启链路可用。\n本站源有变更时 App 将在 1 秒内自动重启刷新。"
        elif granted is None:
            state_text = "当前环境不支持检测"
            tips = "非 Android 环境或未接入 Chaquopy, 无法读取权限状态。"
        else:
            state_text = "未授予 ❌"
            tips = (
                "未开启悬浮窗权限时, 杀进程后闹钟无法从后台拉起 App (Android BAL 限制),\n"
                "自动重启会失效, 表现为: 荣耀/MagicOS 上点刷新/排序/开关后列表不更新。\n\n"
                "开启步骤:\n"
                "  1. 点击下方按钮跳系统授权页 (或手动: 设置→应用→PeekPro→权限→悬浮窗)\n"
                "  2. 打开「允许显示在其他应用上层」\n"
                "  3. 回到本 App 即可, 无需重启\n\n"
                "荣耀用户补充: 同时建议到 设置→应用→应用启动管理, 把 PeekPro 设为\n"
                "「手动管理」并允许 自启动/关联启动/后台活动, 防止电池优化拦截闹钟。\n\n"
                "小米/vivo 用户补充: 还需允许「自启动」与「后台弹出界面」,\n"
                "可点首页「🚀 自启动未开启」卡或进「脚本设置」跳系统设置页。"
            )
        return {
            "vod_id": self.OVERLAY_GUIDE_ID,
            "vod_name": "🛡 悬浮窗权限引导",
            "vod_pic": self._pic_url("status"),
            "vod_remarks": state_text,
            "vod_content": tips,
            "action": self.ACTION_OVERLAY_GUIDE,
        }

    def _status_detail(self):
        warning_text = "\n".join("- " + w for w in self.warnings[:20]) or "无"
        sync_text = "\n".join("- " + s for s in self.sync_notes) or "无"
        dirs_text = "  [PY] {}\n  [JS] {}\n  [NODE] {}\n  [PHP] {}\n  [订阅] {}".format(
            PY_DIR, JS_DIR, NODE_DIR, PHP_DIR, SUB_DIR)
        files_text = self._per_file_status()
        if self._restart_scheduled:
            refresh_text = "已调度自动重启 (App 将在数秒内刷新站源列表)"
        elif self.hive_changed:
            refresh_text = "检测到站源变更, 可点「🔄 刷新站源列表」立即重启刷新"
        else:
            refresh_text = "本次扫描无站源变更, 无需重启"
        content = (
            "脚本版本: {ver}\n扫描时间: {scan_time}\n有效源: {sources}\n引导格式 (NODE/PHP/订阅): {guided}\n"
            "忽略源: {ignored}\n"
            "保留手工项: {manual}\n自动注入项: {generated}\n写入状态: {state}\n"
            "错误: {error}\n自动刷新: {refresh}\n"
            "自动项排序: {sort_order}\n"
            "风险扫描: {risk_line}\n"
            "自动重启自检: {restart_line}\n\n逐文件状态:\n{files}\n\n"
            "站点列表注入结果:\n{sync}\n\n警告:\n{warnings}\n\n"
            "{skipped_text}"
            "扫描目录 (固定):\n{dirs}\n\n"
            "宿主壳 (v8): {host}\n"
            "影视仓/星河订阅: {hostsub}\n"
            "蚂蚁影视: {ant}\n"
            "本站点 siteKey: {site_key}\n本地代理端口: {port}\n图标目录: {assets}\n\n"
            "CustomCsp 注册表 (部分 TVBox 壳用): {registry}\n存储根: {storage}"
        ).format(
            ver=self.VERSION,
            scan_time=self.scan_time or "未扫描",
            sources=len(self.sources),
            guided=len(self.guided),
            ignored=len(self.ignored),
            manual=self.manual_sites,
            generated=self.generated_sites,
            state=self.write_state,
            error=self.error or "无",
            refresh=refresh_text,
            sort_order="→".join(self.AUTO_SORT_KEYWORDS) + "→(其他)",
            risk_line="已扫描 {} 个源 · 🔴高危 {} · 🟠中危 {} · 🟡低危 {} · 🟢安全 {} · 拦截未写入 {}".format(
                self.risk_scanned, self.risk_counts.get("high", 0),
                self.risk_counts.get("medium", 0), self.risk_counts.get("low", 0),
                self.risk_counts.get("safe", 0),
                len(self.blocked) - len([s for s in self.blocked if s.get("blacklisted")]))
            + (" · ⚪白名单 {}".format(len(self._whitelisted_sources()))
               if self._whitelisted_sources() else "")
            + (" · ⛔黑名单 {}".format(
                len([s for s in self.blocked if s.get("blacklisted")]))
               if any(s.get("blacklisted") for s in self.blocked) else "")
            + ("\n  QQ/微信 目录另检出 {} 个 py (仅风险展示, 未收录): {}".format(
                len(self.external), "/".join(self._risk_extra_dirs()) or "-")
               if self.external else
               "\n  QQ/微信 目录: {}".format("/".join(self._risk_extra_dirs()) or "未发现可扫目录")),
            restart_line=self._restart_audit_text(),
            files=files_text,
            sync=sync_text,
            warnings=warning_text,
            skipped_text=(
                "跳过与手工项重复的源 ({}):\n  {}\n\n".format(
                    len(self.manual_skipped), "、".join(self.manual_skipped))
                if self.manual_skipped else ""
            ),
            dirs=dirs_text,
            host=self._host_status_text(),
            hostsub=self._host_sub_status_text(),
            ant=self._ant_status_text(),
            site_key=self.site_key or "(未发现)",
            port=self.proxy_port or "(未发现)",
            assets=ASSETS_DIR,
            registry=self.registry_path,
            storage=STORAGE_ROOT,
        )
        return {
            "vod_id": self.STATUS_ID,
            "vod_name": "本地源扫描状态",
            "vod_pic": "",
            "vod_remarks": self.write_state,
            "vod_content": content,
        }

    def _ant_status_text(self):
        """状态页显示蚂蚁影视探测结果"""
        if not self.ant_meta:
            return "未检测到 (默认影视壳直接走 CustomCsp 注册表)"
        return "{} · 配置 {}\n    蜘蛛目录: {}".format(
            "🐜 已适配" if self.ant_meta.get("platform") else "已适配",
            self.ant_meta["config"],
            self.ant_meta["spiders"])

    def _host_status_text(self):
        """状态页显示宿主壳识别结果 (v8)"""
        if self.host_app == "ysc":
            return "影视仓 (com.hlyt.gamehlythz.yscsp) · 订阅自动维护中"
        if self.host_app == "avbox":
            return "AVBox (com.github.avbox.osc) · 订阅自动维护中"
        if self.host_app == "xinghe":
            return "星河 (xinghe.tv FongMi) · 订阅自动维护中"
        return "非影视仓/AVBox/星河 (读 /proc/self/cmdline 未命中)"

    def _host_sub_status_text(self):
        """状态页显示三份订阅的存在状态"""
        parts = []
        for name, _root in ((self.YSC_CONFIG_NAME, self.YSC_CONFIG_ROOT_NAME),
                            (self.AVBOX_CONFIG_NAME, self.AVBOX_CONFIG_ROOT_NAME),
                            (self.XINGHE_CONFIG_NAME, self.XINGHE_CONFIG_ROOT_NAME)):
            main = os.path.join(BASE_DIR, name)
            parts.append("{} {}".format(
                name, "✅" if os.path.isfile(main) else "—"))
        return " · ".join(parts)

    def _per_file_status(self):
        """逐文件状态明细 (✅已导入 / 🖐手工 / ⚠️未导入 / 🗑已移除)"""
        lines = []
        for s in self.sources:
            lines.append("  ✅ [{}] {} — 已导入".format(s.get("type", "?"), s["name"]))
        for s in self.manual_sources:
            lines.append("  🖐 [{}] {} — 手工已添加, 跳过".format(s.get("type", "?"), s["name"]))
        for s in self.guided:
            if s.get("type") == "SUB":
                lines.append("  📡 [订阅] {} — {} 内含 {} 站, 按 HTTP 订阅导入".format(
                    s["name"], s.get("api_type", ""), s.get("site_count", 0)))
            elif s.get("type") == "NODE":
                kind = "Node 项目" if s.get("kind") == "project" else "Node 脚本"
                lines.append("  🧪 [{}] {} — 实验室启动后按 HTTP 源接入".format(kind, s["name"]))
            else:
                lines.append("  🧪 [PHP] {} — PHP 运行环境启动后按 HTTP 源接入".format(s["name"]))
        for i in self.ignored[:30]:
            lines.append("  ⚠️ [{}] {} — 未导入 ({})".format(
                i.get("type", "?"), i["name"], i.get("reason") or "未知原因"))
        if len(self.ignored) > 30:
            lines.append("  ... 等共 {} 个未导入".format(len(self.ignored)))
        for r in self.removed[:30]:
            lines.append("  🗑 [{}] {} — 文件已删除, 已从列表移除".format(
                r.get("type") or "?", r["name"]))
        if not lines:
            return "  (未发现任何 py/js/node/php/订阅 文件, 请按「使用说明」放入)"
        return "\n".join(lines)

    def _source_vod(self, source, show_risk=False):
        """源卡片: 风险标在前 (vod_name 前缀, 仅风险归类分类显示),
        状态标在后 (vod_remarks 末尾)。"""
        stype = source.get("type", "")
        if stype in self.GUIDED_TYPES:
            return self._guided_vod(source)
        status = source.get("status", "auto")
        if status == "manual":
            tag = "🖐 已添加 · 手动"
        elif status == "blocked":
            tag = ("⛔ 手动黑名单 · 未写入站源 (你已加入)"
                   if source.get("blacklisted")
                   else "🚫 高危 · 未写入站源 (风险扫描拦截)")
        elif status == "external":
            tag = "📥 QQ/微信 收文件 · 未收录"
        elif status == "ignored":
            tag = "🚫 忽略 · 未写入"
        elif status == "removed":
            tag = "🗑 已删除 · 已移除"
        elif not self.write_state.startswith("已写入"):
            tag = "⚠️ 未添加"
        else:
            tag = "✅ 已添加 · 自动"
        parts = []
        if stype:
            parts.append(stype)
        if source.get("relative"):
            parts.append(source["relative"])
        parts.append(tag)  # 状态标固定在最后 (白名单标紧随其后)
        if source.get("whitelisted"):
            parts.append("⚪ 白名单")
        if source.get("blacklisted"):
            parts.append("⛔ 黑名单")
        # 风险标 (站源分类列表传入 show_risk=True; 白名单源已信任, 不再挂风险标)
        prefix = ""
        risk = source.get("risk") if isinstance(source.get("risk"), dict) else None
        if show_risk and not source.get("whitelisted") \
                and risk and risk.get("level") in self.RISK_LEVEL_ICON:
            prefix = self.RISK_LEVEL_ICON[risk["level"]] + " "
        pic = self._pic_url("js" if stype == "JS" else "py")
        return {
            "vod_id": source["id"],
            "vod_name": prefix + source["name"],
            "vod_pic": pic,
            "vod_remarks": " · ".join(parts),
        }

    def _guided_vod(self, source):
        stype = source["type"]
        if stype == "NODE":
            tag = "🧪 Node 项目" if source.get("kind") == "project" else "🧪 Node 脚本"
            icon = "folder" if source.get("kind") == "project" else "js"
        elif stype == "PHP":
            tag = "🧪 PHP 运行环境"
            icon = "py"
        else:
            tag = "📡 {} 订阅 · {} 站".format(
                source.get("api_type", ""), source.get("site_count", 0))
            icon = "folder"
        parts = [tag, self.GUIDED_TYPE_NAMES[stype]]
        if source.get("relative"):
            parts.append(source["relative"])
        return {
            "vod_id": source["id"],
            "vod_name": source["name"],
            "vod_pic": self._pic_url(icon),
            "vod_remarks": " · ".join(parts),
        }

    def _guide_detail(self, source):
        """NODE/PHP/SUB 接入引导 (反编译/实测结论, 这三类不能单文件注入)"""
        stype = source["type"]
        label = self.GUIDED_TYPE_NAMES[stype]
        if stype == "NODE":
            if source.get("kind") == "project":
                body = (
                    "检测到 Node.js 项目 (含 package.json)\n"
                    "项目目录: {path}\n{main_line}"
                    "\nPeekPro 对 Node 的支持单位是「项目」而不是单个脚本:\n"
                    "由 App 实验室的 Node.js 运行时以 Worker 线程独立启动, "
                    "启动后对外提供本地 HTTP 接口。\n\n"
                    "接入步骤:\n"
                    "  1. 打开 PeekPro 的「实验室」→「Node.js 项目管理」\n"
                    "  2. 添加项目, 选择上面的项目目录并启动\n"
                    "  3. 项目启动后会给出本地 HTTP 地址\n"
                    "  4. 进「设置 → 接口配置 → 管理 → ＋导入站源 → 单个 HTTP 站源」,\n"
                    "     接口类型选 T4·HTTP, 填入该地址\n\n"
                    "说明: .cjs/.mjs 单文件直接写进本地源配置会被 App 剔除 (已实测),\n"
                    "因此本管家只负责发现与引导, 不自动注入。"
                ).format(
                    path=source["path"],
                    main_line=("入口/启动: {}\n".format(source["main"]) if source.get("main") else ""),
                )
            else:
                body = (
                    "Node.js 脚本: {path}\n\n"
                    "PeekPro 不能把 .cjs/.mjs 单文件直接加进站源列表 "
                    "(实测写入本地源配置后会被 App 静默剔除)。\n"
                    "它必须以 Node 项目形态运行:\n"
                    "  1. 新建一个项目文件夹, 把本文件放进去, 并补一个 package.json\n"
                    "     (写明入口/启动脚本), 依赖随包安装\n"
                    "  2. 把项目文件夹放入 {node} (或手机任意位置)\n"
                    "  3. PeekPro「实验室」→「Node.js 项目管理」→ 添加项目并启动\n"
                    "  4. 用「＋导入站源 → 单个 HTTP 站源 (T4·HTTP)」接入项目的本地地址"
                ).format(path=source["path"], node=NODE_DIR)
        elif stype == "PHP":
            body = (
                "PHP 脚本: {path}\n\n"
                ".php 走的是 PeekPro 的「PHP 运行环境」, 不是本地爬虫脚本源, "
                "不能像 py/js 那样单文件自动导入。\n\n"
                "接入步骤:\n"
                "  1. PeekPro「实验室」→「PHP 运行环境」\n"
                "  2. 按提示下载安装 arm64 PHP 运行时 (首次使用需联网下载)\n"
                "  3. 把本文件放入 PHP 服务目录并启动 HTTP 服务\n"
                "  4. 用「设置 → 接口配置 → 管理 → ＋导入站源 → 单个 HTTP 站源」\n"
                "     填入 PHP 服务提供的本地 HTTP 地址"
            ).format(path=source["path"])
        else:
            url = self._sub_url(source.get("serve") or "")
            body = (
                "站源订阅: {path}\n格式: {api_type} · 内含 {count} 个站点\n\n"
                "这是订阅/站源列表容器 (与 py/js 本地脚本不同, 不在站源列表中逐条注入),\n"
                "按 HTTP 订阅方式整体导入:\n"
                "  1. 进「设置 → 接口配置 → 管理 → ＋导入站源 → 单个 HTTP 站源」\n"
                "  2. 接口类型选 {api_type}\n"
                "  3. 站源 API 填入订阅地址:\n\n{url}\n\n"
                "该地址由 PeekPro 内置本地代理提供 (仅本机有效), "
                "导入/刷新订阅时需保持 App 在运行;\n"
                "若该地址不被接受, 可把本文件放到任意 HTTP 服务 (局域网/网盘直链),\n"
                "再填写对应的 http(s) 地址。"
            ).format(path=source["path"], api_type=source.get("api_type", "T1·JSON"),
                     count=source.get("site_count", 0), url=url)
        return {
            "vod_id": source["id"],
            "vod_name": source["name"],
            "vod_pic": "",
            "vod_remarks": label,
            "vod_content": body,
        }

    # ==================== 扫描 ====================

    def _ensure_scanned(self, force=False):
        with self.lock:
            # force=True 时每次进入站点都重新扫描 (扫描卡已不可点击, 全自动)
            if force or not self.scan_time:
                self._scan_and_write(force=force)

    def _scan_and_write(self, force):
        # 自动重启链路自检: 回填上次自杀前落盘的调度结果 + 取消残留的兜底闹钟
        self._audit_restart()
        self.error = ""
        self.warnings = []
        self.sources = []
        self.guided = []
        self.ignored = []
        self.sync_notes = []
        try:
            self._scan_all()
        except Exception as exc:
            self.error = "扫描失败: {}".format(exc)
            self.write_state = "扫描失败"
            return
        try:
            self._drop_manual_duplicates()
            self._apply_risk_scan()
            self._compute_removed()
            self._write_registry()
            # 已生成过影视壳订阅则随扫描静默更新 (未生成过不主动创建)
            try:
                self._export_tvbox_config(force=False)
            except Exception:
                pass
            # v8: 影视仓/AVBox/星河订阅随扫描静默维护
            # (宿主为三壳之一时主动维护, 其它壳仅已存在时更新)
            try:
                self._export_host_config(force=False)
            except Exception:
                pass
            self._sync_custom_sites()
            # v8: 蚂蚁影视站点配置注入 (放在 _sync_custom_sites 之后, 避免 notes 被清空)
            try:
                self._sync_ant_config()
            except Exception as exc:
                self.sync_notes.append("蚂蚁影视注入异常: {}".format(exc))
            import time
            self.scan_time = time.strftime("%Y-%m-%d %H:%M:%S")
            self.write_state = "已写入 {} 个站点".format(self.generated_sites)
            if self.manual_skipped:
                self.write_state += " · 跳过手工重复 {}".format(len(self.manual_skipped))
            if self.removed:
                self.write_state += " · 移除已删除 {}".format(len(self.removed))
            if self.hive_changed and not self.error:
                # 扫描发现站源增删改 -> 自动重启 App 刷新站源列表 (带冷却防循环)
                self._schedule_self_restart(15)
        except Exception as exc:
            self.error = "写入失败: {}".format(exc)
            self.write_state = "写入失败"

    def _manual_script_paths(self):
        """收集各壳站源配置里「手动项」(非 local_auto_ 前缀) 指向的脚本文件绝对路径。
        涵盖 CustomCsp 注册表、PeekPro sources.json、AVBox/影视仓/星河订阅配置。
        用于 _drop_manual_duplicates 按内容指纹(MD5)识别已被手动导入的源,
        避免因壳重命名文件(如 PeekPro 加时间戳后缀)导致路径匹配失效。"""
        paths = []
        seen = set()

        def _add(value):
            value = self._strip_file_ref(value)
            if not value:
                return
            if "://" in value and not value.startswith("file://"):
                return  # 远程/订阅源不参与本地手动判定
            if value.startswith("file://"):
                value = urllib.parse.unquote(value[7:])
            if not os.path.isabs(value):
                value = os.path.join(STORAGE_ROOT, value)
            value = os.path.normcase(os.path.normpath(value))
            if value not in seen:
                seen.add(value)
                paths.append(value)

        def _from_items(items):
            for it in items or []:
                if not isinstance(it, dict):
                    continue
                key = str(it.get("key") or it.get("id") or "").strip()
                if key.startswith(self.GENERATED_PREFIX):
                    continue
                site = it.get("site") if isinstance(it.get("site"), dict) else it
                for field in ("api", "ext"):
                    _add(str(site.get(field) or "").strip())

        # 1) CustomCsp 注册表
        try:
            reg = self._load_registry()
            _from_items(reg.get("items") or [])
        except Exception:
            pass

        # 2) PeekPro sources.json
        app_dir = self._app_files_dir()
        if app_dir:
            cand = os.path.join(app_dir, "t4_local_script_sources", "sources.json")
            if os.path.isfile(cand):
                try:
                    with open(cand, "rb") as fp:
                        data = json.loads(fp.read().decode("utf-8"))
                    lst, _ = self._find_site_list(data)
                    _from_items(lst or [])
                except Exception:
                    pass

        # 3) AVBox / 影视仓 / 星河 订阅配置 (存储根快捷副本 + 源管家目录正本)
        for _main, shortcut in self._host_config_paths():
            for cfg in (shortcut, _main):
                if os.path.isfile(cfg):
                    try:
                        with open(cfg, "rb") as fp:
                            data = json.loads(fp.read().decode("utf-8"))
                        lst, _ = self._find_site_list(data)
                        _from_items(lst or [])
                    except Exception:
                        pass
        return paths

    def _drop_manual_duplicates(self):
        """与各壳站源配置中「手动项」指向同一脚本的爬虫不再自动生成,
        归入「手动」分类。匹配策略:
          - CustomCsp 注册表: 按文件路径 / csp_ 名称匹配 (兼容旧逻辑);
          - PeekPro sources.json / AVBox / 影视仓 / 星河: 按脚本内容 MD5 匹配
            (壳会重命名文件, 路径匹配不可靠)。
        同时记录注册表中旧的自动项, 供"已删除"状态标注使用。"""
        self.manual_skipped = []
        self.manual_sources = []
        self.old_auto = {}
        try:
            registry = self._load_registry()
        except Exception:
            registry = {"items": []}
        for item in registry.get("items", []):
            if self._is_generated_item(item):
                site = item.get("site") if isinstance(item.get("site"), dict) else {}
                self.old_auto[str(item.get("id", ""))] = str(site.get("name", ""))
        # CustomCsp 注册表手动项: 路径 / csp_ 名称匹配
        reg_manual = [i for i in registry.get("items", []) if not self._is_generated_item(i)]
        paths, csp_names = set(), set()
        for item in reg_manual:
            site = item.get("site") if isinstance(item.get("site"), dict) else item
            for field in ("api", "ext"):
                value = str(site.get(field) or "").strip()
                if not value:
                    continue
                if value.startswith("file://"):
                    value = urllib.parse.unquote(value[7:])
                    if not os.path.isabs(value):
                        value = os.path.join(STORAGE_ROOT, value)
                    paths.add(os.path.normcase(os.path.normpath(value)))
                elif value.lower().startswith("csp_"):
                    csp_names.add(value[4:].strip().lower())
        # 各壳配置手动项脚本的内容指纹 (MD5), 兼容壳重命名文件
        manual_hashes = set()
        for mp in self._manual_script_paths():
            if not os.path.isfile(mp):
                continue
            try:
                with open(mp, "rb") as fp:
                    manual_hashes.add(hashlib.md5(fp.read()).hexdigest())
            except Exception:
                pass
        kept = []
        for s in self.sources:
            file_key = os.path.normcase(os.path.normpath(s["path"]))
            base = os.path.splitext(os.path.basename(s["path"]))[0].strip().lower()
            is_manual = file_key in paths or (base and base in csp_names)
            if not is_manual and manual_hashes and os.path.isfile(s["path"]):
                try:
                    with open(s["path"], "rb") as fp:
                        if hashlib.md5(fp.read()).hexdigest() in manual_hashes:
                            is_manual = True
                except Exception:
                    pass
            if is_manual:
                s["status"] = "manual"
                self.manual_skipped.append(s["name"])
                self.manual_sources.append(s)
            else:
                s["status"] = "auto"
                kept.append(s)
        self.sources = kept

    def _compute_removed(self):
        """旧自动项中本次未再生成的 = 文件已被删除
        (被风险扫描拦截进 blocked 的源不算删除, 它仍在列表里展示)"""
        current_ids = (set(s["id"] for s in self.sources)
                       | set(s["id"] for s in self.manual_sources)
                       | set(s["id"] for s in self.blocked))
        self.removed = []
        for old_id, name in self.old_auto.items():
            if old_id and old_id not in current_ids and name:
                self.removed.append({"name": name, "type": "", "relative": "",
                                     "id": old_id, "status": "removed"})

    def _get_risk_scanner(self):
        """内嵌风险检测引擎的扫描器 (实例级复用)。
        开 size+mtime 缓存: 源多时避免每次进首页都全量重扫。
        规则包内置在引擎里, 先取一次以便缓存键包含规则包指纹。"""
        if self._risk_scanner is None:
            pack, _pack_src, pack_sig = load_rule_pack()
            self._risk_scanner = PyRiskScanner(
                disabled_rules=(), use_cache=True,
                cache_path=os.path.join(ASSETS_DIR, "risk_cache.json"),
                profile_mode="auto", rule_pack=pack, pack_sig=pack_sig)
        return self._risk_scanner

    def _risk_of(self, scanner, source):
        """对单个源做静态风险判定 (PY / JS; 其余格式返回 None 不参与)"""
        if source.get("type") not in ("PY", "JS"):
            return None
        path = source.get("path") or ""
        if not path or not os.path.isfile(path):
            return None
        try:
            risk = scanner.risk_for_file(path)
        except Exception:
            return None
        if not isinstance(risk, dict) or not risk.get("level"):
            return None
        # 统一取最高档: 命中多项时按最高的那一项归类 (与高危同等对待 -> 自动源会被拦截)
        risk["level"] = self._risk_effective_level(risk) or risk["level"]
        return risk

    def _apply_risk_scan(self):
        """扫描根目录后、写入站源前先跑风险扫描:
        - 用户决定优先 (v11): 先套用持久化的白名单/黑名单, 风险引擎不得覆盖
        - 白名单源 -> 打 whitelisted 标, 不拦截、不计数、不进风险归类, 正常写入站源
        - 手动黑名单源 -> 打 blacklisted 标, 不写入站源, 只挂「⛔ 黑名单」, 重扫也不恢复
        - 自动源判为高危 -> 移入 self.blocked, 不写入站源 (registry/Hive/各订阅都不含它)
        - 其余等级保留并按 🔴🟠🟡🟢 归类到对应风险分类
        - 手动源仅标注风险, 不拦截 (由用户自行决定去留; 加了手动黑名单则移出「手动」分类)
        - 另外扫一遍 Download 下 QQ/微信 收文件的目录, 结果只进风险归类, 不收作站源
        必须在 _drop_manual_duplicates() 之后调用 (status 已定型)。"""
        self.blocked = []
        self.external = []
        self.risk_counts = {lv: 0 for lv in self.RISK_LEVEL_ORDER}
        self.risk_scanned = 0
        try:
            scanner = self._get_risk_scanner()
        except Exception as exc:
            self.warnings.append("风险检测引擎不可用: {}".format(exc))
            return
        kept = []
        for s in self.sources:
            key = self._risk_file_key(s)
            s["whitelisted"] = key in self.whitelist
            s["blacklisted"] = (key in self.blacklist) and not s["whitelisted"]
            risk = self._risk_of(scanner, s)
            if risk is not None:
                s["risk"] = risk
            if s["blacklisted"]:
                # 手动黑名单: 用户明确不收录, 重扫永远保持 (风险引擎改判也不恢复)
                s["status"] = "blocked"
                self.blocked.append(s)
                continue
            if s["whitelisted"]:
                # 白名单: 信任该脚本, 判为高危也不拦截 (保留 risk 供详情页查看)
                kept.append(s)
                continue
            if risk is None:
                kept.append(s)
                continue
            self._count_risk(risk)
            if risk.get("level") == "high":
                s["status"] = "blocked"
                self.blocked.append(s)
            else:
                kept.append(s)
        self.sources = kept
        kept_manual = []
        for s in self.manual_sources:
            key = self._risk_file_key(s)
            s["whitelisted"] = key in self.whitelist
            s["blacklisted"] = (key in self.blacklist) and not s["whitelisted"]
            risk = self._risk_of(scanner, s)
            if risk is not None:
                s["risk"] = risk
            if s["blacklisted"]:
                # 手动黑名单: 只挂「⛔ 黑名单」(壳里的手工站源仍存在, 需自行删除)
                s["status"] = "blocked"
                self.blocked.append(s)
                continue
            if risk is not None and not s["whitelisted"]:
                self._count_risk(risk)
            kept_manual.append(s)
        self.manual_sources = kept_manual
        # Download 下 QQ/微信 目录里的 py: 只做风险判定不入站源
        self._scan_external_py(scanner)
        # 同名外部 py 命中白名单/黑名单时同样打标 (不进风险归类, 与收录源同口径)
        kept_external = []
        for s in self.external:
            key = self._risk_file_key(s)
            s["whitelisted"] = key in self.whitelist
            s["blacklisted"] = (key in self.blacklist) and not s["whitelisted"]
            if s["blacklisted"]:
                s["status"] = "blocked"
                self.blocked.append(s)
            else:
                kept_external.append(s)
        self.external = kept_external
        # 归类去重 (一个文件只算最高档) 后重算四档计数, 保证「扫描状态」与各风险分类一致
        self.risk_counts = {lv: 0 for lv in self.RISK_LEVEL_ORDER}
        for s in self._risk_items():
            lv = (s.get("risk") or {}).get("level")
            if lv in self.risk_counts:
                self.risk_counts[lv] += 1
        if self.blocked:
            manual_cnt = len([s for s in self.blocked if s.get("blacklisted")])
            auto_cnt = len(self.blocked) - manual_cnt
            note = "🛡 风险扫描: 拦截 {} 个高危源, 未写入站源".format(auto_cnt)
            if manual_cnt:
                note += " · 手动黑名单 {}".format(manual_cnt)
            self.sync_notes.append(note)
        if self.external:
            self.sync_notes.append(
                "🛡 风险扫描: 另检出 Download 下 QQ/微信 目录 {} 个 py (仅展示, 未收录)".format(
                    len(self.external)))
        try:
            scanner.save_cache()
        except Exception:
            pass

    def _count_risk(self, risk):
        level = risk.get("level")
        self.risk_scanned += 1
        if level in self.risk_counts:
            self.risk_counts[level] += 1

    def _risk_extra_dirs(self):
        """Download 下 QQ/微信 收文件的文件夹 (目录名不限大小写, 兼容 QQ/qq/Weixin/微信/WeChat/MicroMsg)"""
        base = os.path.join(STORAGE_ROOT, "Download")
        if not os.path.isdir(base):
            return []
        dirs = []
        try:
            for name in os.listdir(base):
                low = name.lower()
                if not (low.startswith("qq") or "weixin" in low or "wechat" in low
                        or "micromsg" in low or "微信" in name):
                    continue
                path = os.path.join(base, name)
                if os.path.isdir(path):
                    dirs.append(path)
        except Exception:
            pass
        return sorted(dirs)

    def _scan_external_py(self, scanner):
        """扫描 QQ/微信 收文件目录里的 .py, 结果放进 self.external。
        只读不执行, 也不写入任何站源/订阅。"""
        dirs = self._risk_extra_dirs()
        if not dirs:
            return
        budget = self.EXTERNAL_MAX_FILES
        for base in dirs:
            for root, subdirs, files in os.walk(base):
                if root[len(base):].count(os.sep) >= self.MAX_SCAN_DEPTH:
                    subdirs[:] = []
                for fn in sorted(files):
                    if not fn.lower().endswith(".py"):
                        continue
                    if budget <= 0:
                        self.warnings.append(
                            "风险扫描: QQ/微信 目录 py 过多, 已达上限 {} 个, 其余未扫".format(
                                self.EXTERNAL_MAX_FILES))
                        return
                    budget -= 1
                    path = os.path.join(root, fn)
                    try:
                        risk = scanner.risk_for_file(path)
                    except Exception:
                        continue
                    # 读不了/判不出来 (level=unknown) 的不展示, 免得出现点不进归类的死条目
                    if not isinstance(risk, dict) or risk.get("level") not in self.RISK_LEVEL_ORDER:
                        continue
                    risk["level"] = self._risk_effective_level(risk) or risk["level"]
                    self._count_risk(risk)
                    self.external.append({
                        "id": "ext:" + os.path.realpath(path),
                        "name": fn[:-3],
                        "type": "PY",
                        "path": path,
                        "relative": os.path.basename(base) + "/" + fn,
                        "status": "external",
                        "risk": risk,
                    })

    def _resolve_scan_dirs(self):
        """固定扫描目录: 存储根/源管家/py 与 存储根/源管家/js"""
        return [(PY_DIR, "PY", (".py",)), (JS_DIR, "JS", (".js",))]

    def _scan_all(self):
        found = 0
        fp_items = []
        for root, stype, exts in self._resolve_scan_dirs():
            if not self.type_enabled.get(stype, True):
                continue
            if not os.path.isdir(root):
                try:
                    os.makedirs(root)
                except Exception:
                    self.warnings.append("扫描目录不存在且创建失败: {}".format(root))
                    continue
            for current, dirnames, filenames in os.walk(root):
                dirnames[:] = [
                    d for d in dirnames
                    if d.lower() not in self.SKIP_DIRS and not d.startswith(".")
                ]
                depth = os.path.relpath(current, root).count(os.sep) + 1
                if depth > self.MAX_SCAN_DEPTH:
                    dirnames[:] = []
                    continue
                for filename in sorted(filenames):
                    if found >= self.MAX_SCAN_FILES:
                        self.warnings.append("已达扫描文件数上限 {}".format(self.MAX_SCAN_FILES))
                        return
                    lower = filename.lower()
                    if not lower.endswith(exts):
                        continue
                    path = os.path.join(current, filename)
                    found += 1
                    try:
                        st = os.stat(path)
                        fp_items.append((os.path.normcase(path), st.st_size,
                                         int(st.st_mtime)))
                    except OSError:
                        pass
                    self._handle_file(root, path, filename, stype)
        # 文件增删改检测: 同进程内与上次扫描比对 (首次扫描只记基线), 用于
        # 手动点「一键扫描」时判断是否需要重启 (即使该文件被忽略/拦截没写入)
        fp = tuple(fp_items)
        if self._prev_scan_fp is not None and fp != self._prev_scan_fp:
            type(self)._refresh_pending = True
        type(self)._prev_scan_fp = fp
        # PeekPro 还支持但无法走"本地脚本单文件注入"的格式: 仅发现+引导
        if self.type_enabled.get("NODE", True):
            self._scan_node_dir()
        if self.type_enabled.get("PHP", True):
            self._scan_php_dir()
        if self.type_enabled.get("SUB", True):
            self._scan_sub_dir()

    # ---------- NODE / PHP / SUB 发现 (不注入 sources.json/Hive) ----------

    def _pruned_walk(self, root):
        """与 py/js 一致的目录裁剪遍历, yield (current, dirnames, filenames)"""
        if not os.path.isdir(root):
            try:
                os.makedirs(root)
            except Exception:
                self.warnings.append("扫描目录不存在且创建失败: {}".format(root))
            return
        for current, dirnames, filenames in os.walk(root):
            dirnames[:] = [
                d for d in dirnames
                if d.lower() not in self.SKIP_DIRS and not d.startswith(".")
            ]
            depth = os.path.relpath(current, root).count(os.sep) + 1
            if depth > self.MAX_SCAN_DEPTH:
                dirnames[:] = []
                continue
            yield current, dirnames, filenames

    def _scan_node_dir(self):
        """Node.js: 含 package.json 的文件夹按"项目"成卡 (整体剪枝);
        其余位置的 .cjs/.mjs 散文件按脚本成卡。.js 散文件不在这里收
        (普通猫源 JS 统一放 js 目录, 避免与 Node 工程文件混淆)"""
        for current, dirnames, filenames in self._pruned_walk(NODE_DIR):
            if "package.json" in filenames:
                self._add_node_project(current, os.path.join(current, "package.json"))
                dirnames[:] = []
                continue
            for filename in sorted(filenames):
                if filename.lower().endswith((".cjs", ".mjs")):
                    self._add_guided_file(NODE_DIR, os.path.join(current, filename), "NODE")

    def _add_node_project(self, dir_path, pkg_path):
        relative = os.path.relpath(dir_path, NODE_DIR).replace(os.sep, "/")
        if relative == ".":
            relative = "."
        name = os.path.basename(dir_path.rstrip("/\\")) or "node-project"
        main = ""
        try:
            if os.path.getsize(pkg_path) <= self.MAX_SOURCE_SIZE:
                with open(pkg_path, "rb") as fp:
                    pkg = json.loads(fp.read().decode("utf-8", "ignore"))
                if isinstance(pkg, dict):
                    name = str(pkg.get("name") or name).strip() or name
                    main = str(pkg.get("main") or pkg.get("scripts", {}).get("start") or "").strip()
        except Exception:
            pass
        item = self._make_guided_item(NODE_DIR, dir_path, relative or ".", "NODE")
        item["name"] = name
        item["kind"] = "project"
        item["main"] = main
        self.guided.append(item)

    def _scan_php_dir(self):
        for current, _dirnames, filenames in self._pruned_walk(PHP_DIR):
            for filename in sorted(filenames):
                if filename.lower().endswith(".php"):
                    self._add_guided_file(PHP_DIR, os.path.join(current, filename), "PHP")

    def _scan_sub_dir(self):
        """订阅容器: .json 须含站点数组 (T1), .xml 须含 <site> 元素 (T0)"""
        for current, _dirnames, filenames in self._pruned_walk(SUB_DIR):
            for filename in sorted(filenames):
                path = os.path.join(current, filename)
                lower = filename.lower()
                if lower.endswith(".json"):
                    self._add_sub_json(SUB_DIR, path)
                elif lower.endswith(".xml"):
                    self._add_sub_xml(SUB_DIR, path)

    def _add_sub_json(self, root, path):
        relative = os.path.relpath(path, root).replace(os.sep, "/")
        try:
            size = os.path.getsize(path)
        except Exception:
            return
        if size <= 0 or size > self.MAX_SOURCE_SIZE:
            self.ignored.append(self._make_item(root, path, relative, "SUB", "文件大小异常"))
            return
        try:
            with open(path, "rb") as fp:
                data = json.loads(fp.read().decode("utf-8", "ignore"))
            lst, _field = self._find_site_list(data)
        except Exception:
            self.ignored.append(self._make_item(root, path, relative, "SUB", "JSON 解析失败"))
            return
        if not lst:
            self.ignored.append(self._make_item(root, path, relative, "SUB", "未发现站点数组"))
            return
        item = self._make_guided_item(root, path, relative, "SUB")
        item["site_count"] = len(lst)
        item["mime"] = "application/json; charset=utf-8"
        item["api_type"] = "T1·JSON"
        item["serve"] = self._sub_serve_token(item)
        self.guided.append(item)

    def _add_sub_xml(self, root, path):
        relative = os.path.relpath(path, root).replace(os.sep, "/")
        try:
            size = os.path.getsize(path)
        except Exception:
            return
        if size <= 0 or size > self.MAX_SOURCE_SIZE:
            self.ignored.append(self._make_item(root, path, relative, "SUB", "文件大小异常"))
            return
        try:
            with open(path, "rb") as fp:
                text = fp.read(self.MAX_SOURCE_SIZE).decode("utf-8", "ignore").lower()
        except Exception:
            return
        count = len(re.findall(r"<site[\s>/]", text))
        if count < 1 or "<site" not in text:
            self.ignored.append(self._make_item(root, path, relative, "SUB", "未发现 <site> 站点"))
            return
        item = self._make_guided_item(root, path, relative, "SUB")
        item["site_count"] = count
        item["mime"] = "text/xml; charset=utf-8"
        item["api_type"] = "T0·XML"
        item["serve"] = self._sub_serve_token(item)
        self.guided.append(item)

    def _add_guided_file(self, root, path, stype):
        relative = os.path.relpath(path, root).replace(os.sep, "/")
        try:
            size = os.path.getsize(path)
        except Exception:
            return
        if size <= 0 or size > self.MAX_SOURCE_SIZE:
            self.ignored.append(self._make_item(root, path, relative, stype, "文件大小异常"))
            return
        if "@tvbox-ignore" in self._read_head(path).lower():
            self.ignored.append(self._make_item(root, path, relative, stype, "标记忽略"))
            return
        self.guided.append(self._make_guided_item(root, path, relative, stype))

    def _make_guided_item(self, root, path, relative, stype):
        identity = hashlib.md5("{}:{}".format(stype, relative).encode("utf-8")).hexdigest()[:8]
        name = os.path.splitext(os.path.basename(path.rstrip("/\\")))[0]
        slug = re.sub(r"[^A-Za-z0-9]+", "", name)[:12] or "file"
        return {
            "id": "{}{}_{}_{}".format(self.GUIDED_PREFIX, stype.lower(), slug, identity),
            "name": name,
            "type": stype,
            "path": path,
            "relative": relative,
            "reason": "",
            "kind": "file",
        }

    @staticmethod
    def _sub_serve_token(item):
        """本地代理订阅 URL 用的纯 ASCII 令牌 (中文文件名也可安全分发)"""
        slug = re.sub(r"[^A-Za-z0-9]+", "", item["name"])[:16] or "sub"
        identity = item["id"].rsplit("_", 1)[-1]
        return "sub_{}_{}".format(slug, identity)

    def _handle_file(self, root, path, filename, stype):
        relative = os.path.relpath(path, root).replace(os.sep, "/")
        try:
            size = os.path.getsize(path)
        except Exception:
            size = -1
        if size >= 0 and (size <= 0 or size > self.MAX_SOURCE_SIZE):
            self.ignored.append(self._make_item(root, path, relative, stype, "文件大小异常"))
            return
        head = self._read_head(path)
        lower_head = head.lower()
        if "@tvbox-ignore" in lower_head:
            self.ignored.append(self._make_item(root, path, relative, stype, "标记忽略"))
            return
        role = ""
        m = re.search(r"@tvbox-role\s+(\w+)", lower_head)
        if m:
            role = m.group(1)
        if role in ("manager", "library", "extension"):
            self.ignored.append(self._make_item(root, path, relative, stype, "角色: " + role))
            return
        force = "@tvbox-source" in lower_head
        if stype == "PY":
            if not force and "class spider" not in lower_head:
                self.ignored.append(self._make_item(root, path, relative, stype, "未发现 Spider 类"))
                return
        elif stype == "JS":
            lower_name = filename.lower()
            if lower_name in self.JS_SKIP_NAMES or lower_name.endswith(self.JS_SKIP_SUFFIXES):
                self.ignored.append(self._make_item(root, path, relative, stype, "引擎/扩展文件"))
                return
        source = self._make_item(root, path, relative, stype, "")
        source["site"] = self._build_site(source, stype)
        self.sources.append(source)

    def _make_item(self, root, path, relative, stype, reason):
        identity = hashlib.md5("{}:{}".format(stype, relative).encode("utf-8")).hexdigest()[:8]
        name = os.path.splitext(os.path.basename(path))[0]
        # key 携带文件名缩写, 便于辨识; hash 保证不同目录同名文件不撞 key
        slug = re.sub(r"[^A-Za-z0-9]+", "", name)[:12] or "src"
        return {
            "id": "{}{}_{}_{}".format(self.GENERATED_PREFIX, stype.lower(), slug, identity),
            "name": name,
            "type": stype,
            "path": path,
            "relative": relative,
            "reason": reason,
        }

    def _build_site(self, source, stype):
        file_ref = self._file_url(source["path"])
        name = source["name"]
        if self.sort_mode == "alpha":
            # 字母排序模式: 名称前加「[X] 」前缀 (方括号+首字母), 全链路统一在此生成
            name = '[{}] {}'.format(self._first_letter(name), name)
        site = {
            "key": source["id"],
            "name": name + self.AUTO_NOTE,
            "type": 3,
            "searchable": 1,
            "quickSearch": 1,
        }
        if stype == "PY":
            site["api"] = file_ref
        elif stype == "JS":
            site["api"] = self._js_engine_ref()
            site["ext"] = file_ref
        return site

    def _js_engine_ref(self):
        candidates = [
            os.path.join(BASE_DIR, "lib", "drpy2-fast.min.js"),
            os.path.join(LOCAL_BASE_DIR, "lib", "drpy2-fast.min.js"),
        ]
        for path in candidates:
            if os.path.isfile(path):
                return self._file_url(path)
        return self._runtime_reference(self.JS_API)

    # ==================== 站点列表自动注入 (PeekPro) ====================

    def _extract_site_list(self, cfg):
        if not isinstance(cfg, dict):
            return []
        for key in self.SITE_LIST_KEYS:
            value = cfg.get(key)
            if isinstance(value, list):
                return [i for i in value if isinstance(i, dict)]
        return []

    def _find_site_list(self, data, depth=0):
        """在 json 数据中找"站点列表": 返回 (list引用, 字段名) 或 (None, None)"""
        if depth > 2:
            return None, None
        if isinstance(data, list):
            if data and sum(1 for i in data if isinstance(i, dict) and "key" in i) \
                    >= max(1, int(len(data) * 0.6)):
                return data, ""
            return None, None
        if isinstance(data, dict):
            for key in self.SITE_LIST_KEYS:
                if key in data:
                    lst, _ = self._find_site_list(data[key], depth + 1)
                    if lst is not None:
                        return lst, key
        return None, None

    def _posix(self, path):
        return os.path.abspath(path).replace(os.sep, "/")

    def _abs_file_url(self, path):
        return "file://" + self._posix(path)

    def _api_ref(self, path, style=""):
        """注入 PeekPro 的 api/ext 统一用本地绝对路径。
        反编译结论: load_spider 仅接受 ./ (相对 configDir) / http 下载 /
        os.path.exists 通过的本地路径, file:// 前缀会被判定无效源"""
        return self._posix(path)

    def _strip_file_ref(self, value):
        """剥离 file:// 前缀并把相对存储根的路径还原为绝对路径"""
        value = urllib.parse.unquote(str(value or "")).replace("file://", "")
        if value and not os.path.isabs(value) \
                and "://" not in value and not value.startswith("./"):
            value = os.path.join(STORAGE_ROOT, value)
        return value

    def _mirror_entry(self, template, src, stype):
        """以配置中已有源为模板生成新条目, 最大限度贴合 App 期望的结构"""
        site = json.loads(json.dumps(template))
        site["key"] = src["id"]
        # 名称统一来自 _build_site (已含排序前缀与 AUTO_NOTE)
        site["name"] = str(src.get("site", {}).get("name")
                           or src["name"] + self.AUTO_NOTE)
        if stype == "PY":
            replaced = False
            for k in list(site.keys()):
                v = site[k]
                if isinstance(v, str) and v.lower().endswith(".py"):
                    site[k] = self._api_ref(src["path"], v)
                    replaced = True
            if not replaced:
                site["api"] = self._api_ref(src["path"], str(site.get("api") or ""))
        else:
            ext = str(site.get("ext") or "").strip()
            if ext:
                # api 是 JS 引擎, ext 才是脚本文件: 只替换 ext
                site["ext"] = self._api_ref(src["path"], ext)
            elif str(site.get("api") or "").lower().endswith(".js"):
                site["api"] = self._api_ref(src["path"], site["api"])
            else:
                site["ext"] = self._api_ref(src["path"], "")
        return site

    def _default_entry(self, src, stype):
        """无模板时的默认条目 (load_spider 接受本地绝对路径)"""
        if stype != "PY":
            return None  # JS 无模板不注入 (引擎路径未知)
        return {
            "key": src["id"],
            # 名称统一来自 _build_site (已含排序前缀与 AUTO_NOTE)
            "name": str(src.get("site", {}).get("name")
                        or src["name"] + self.AUTO_NOTE),
            "type": 3,
            "api": self._posix(src["path"]),
            "searchable": 1,
            "quickSearch": 1,
        }

    # ==================== 蚂蚁影视适配 (v8) ====================

    def _detect_ant_home(self):
        """定位蚂蚁影视配置目录 (custom_spider_config.json 所在目录)。
        返回 {"home":..., "config":..., "spiders":..., "platform":"windows|android"}
        或 None (未检测到蚂蚁影视)。"""
        # 1) 环境变量显式指定
        env_home = str(os.environ.get("ANT_VIDEO_HOME", "")).strip()
        if env_home and os.path.isdir(env_home):
            return self._ant_meta_of(env_home, "windows")
        # 2) Android: 官方目录 (serious_python 运行于 App 进程内, 私有目录可写)
        appdata = os.environ.get("APPDATA", "")
        for cand in self.ANT_FILES_CANDIDATES:
            if os.path.isdir(cand) and os.path.isfile(
                    os.path.join(cand, self.ANT_CONFIG_FILENAME)):
                return self._ant_meta_of(cand, "android")
        # 3) Android 兜底: 目录存在但没有配置文件 (首次) -> 也返回, 由注入时创建
        for cand in self.ANT_FILES_CANDIDATES:
            if os.path.isdir(cand):
                return self._ant_meta_of(cand, "android")
        # 4) Windows: %APPDATA%/com.leospring/蚂蚁影视
        if appdata:
            for rel in self.ANT_HOME_CANDIDATES:
                cand = os.path.join(appdata, rel)
                if os.path.isdir(cand):
                    return self._ant_meta_of(cand, "windows")
        return None

    def _ant_meta_of(self, ant_dir, platform):
        return {
            "ant_dir": ant_dir,
            "config": os.path.join(ant_dir, self.ANT_CONFIG_FILENAME),
            "spiders": os.path.join(ant_dir, self.ANT_SPIDERS_DIRNAME),
            "platform": platform,
        }

    @staticmethod
    def _ant_file_url(path):
        """蚂蚁影视本地源 API: file:// + 绝对路径 (URL 编码, 保留 / 与 :)"""
        norm = os.path.abspath(path).replace(os.sep, "/")
        return "file:///" + urllib.parse.quote(norm.lstrip("/"), safe="/:")

    @staticmethod
    def _ant_strip_file_ref(value):
        """把蚂蚁的 file:// 引用还原为本地绝对路径"""
        value = urllib.parse.unquote(str(value or "")).replace("file:///", "")
        value = value.replace("file://", "")
        if value and not os.path.isabs(value) and "://" not in value:
            value = os.path.join(STORAGE_ROOT, value.lstrip("/"))
        return value

    def _ant_is_generated(self, item):
        if not isinstance(item, dict):
            return False
        return str(item.get("key") or "").startswith(self.GENERATED_PREFIX)

    def _sync_ant_config(self):
        """蚂蚁影视: 把扫到的 PY/JS 源合并进 custom_spider_config.json。
        幂等 + .bak 备份 + 原子写; 不复制脚本 (直接引用本地绝对路径)。
        Android 上脚本路径为 /sdcard/源管家/.., 依赖 App 的外部存储读权限;
        若当前进程无法读到该目录, 会在状态页提示。"""
        meta = self.ant_meta
        if not meta:
            return
        try:
            data, sites = self._sync_ant_config_load()
        except Exception as exc:
            self.sync_notes.append("❌ 蚂蚁影视配置读取失败: {}".format(exc))
            return
        # 收集手工项 (非本管家生成的)
        manual_apis, manual_names = set(), set()
        old_auto = {}
        for item in sites or []:
            if not isinstance(item, dict):
                continue
            if self._ant_is_generated(item):
                old_auto[str(item.get("key", ""))] = str(item.get("name", ""))
                continue
            for field in ("api", "ext"):
                api = self._ant_strip_file_ref(item.get(field) or "")
                if api:
                    manual_apis.add(os.path.normcase(os.path.normpath(api)))
            nm = str(item.get("name") or "").strip().lower()
            if nm:
                manual_names.add(nm)
        # 清理已删除文件的自动项 + 规范化自动项 api 格式 (旧版可能留下 file://// 前缀)
        added = 0
        kept = []
        for item in sites or []:
            if not isinstance(item, dict) or not self._ant_is_generated(item):
                kept.append(item)
                continue
            api = self._ant_strip_file_ref(item.get("ext") or item.get("api") or "")
            if api and ("://" not in api) and os.path.isfile(api):
                item["api"] = self._ant_file_url(api)
                # md5/api 未变也要对齐名称: 排序模式切换/AUTO_NOTE 升级时
                # 名称前缀变化必须收敛, 否则站源列表永远停留在旧名称
                new_name = self._normalize_auto_name(item.get("name"))
                if item.get("name") != new_name:
                    item["name"] = new_name
                    added += 1
                kept.append(item)
        sites[:] = kept
        # 追加新源 (跳过与手工项重复的)
        for s in self.sources:
            if s["id"] in {str(i.get("key")) for i in sites if isinstance(i, dict)}:
                continue
            api_norm = os.path.normcase(os.path.normpath(s["path"]))
            if api_norm in manual_apis:
                continue
            base = os.path.splitext(os.path.basename(s["path"]))[0].strip().lower()
            if base and base in manual_names:
                continue
            site = {
                "key": s["id"],
                # 名称统一来自 _build_site (已含排序前缀与 AUTO_NOTE)
                "name": str(s.get("site", {}).get("name")
                           or s["name"] + self.AUTO_NOTE),
                "type": 3,
                "api": self._ant_file_url(s["path"]),
                "searchable": 1,
                "quickSearch": 1,
                "siteType": "video",
            }
            sites.append(site)
            added += 1
        # 备份 + 原子写
        path = self.ant_meta["config"]
        backup = ""
        if os.path.isfile(path):
            try:
                backup = path + ".bak"
                with open(backup, "wb") as fp:
                    fp.write(open(path, "rb").read())
            except Exception:
                backup = "(备份失败)"
        try:
            self._atomic_write(path, data)
        except Exception as exc:
            self.sync_notes.append("蚂蚁影视配置写入失败: {}".format(exc))
            return
        self.generated_sites += added
        self.sync_notes.append("🐜 蚂蚁影视({}): 已同步 {} 个站点 -> {}".format(
            self.ant_meta["platform"], added, self.ant_meta["config"]))
        if backup:
            self.sync_notes.append("   备份: {}".format(backup))

    def _sync_ant_config_load(self):
        if not self.ant_meta:
            return None, None
        path = self.ant_meta["config"]
        if os.path.isfile(path):
            with open(path, "rb") as fp:
                data = json.loads(fp.read().decode("utf-8-sig"))
            if not isinstance(data, dict):
                raise ValueError("蚂蚁配置顶层必须是 JSON 对象")
            # 注意: 必须返回 data 内原列表的引用 (append 才能写回), 不能用拷贝
            sites = None
            for key in self.SITE_LIST_KEYS:
                value = data.get(key)
                if isinstance(value, list):
                    sites = value
                    break
            if sites is None:
                sites = data["sites"] = []
            return data, sites
        return {"sites": []}, None

    def _sync_custom_sites(self):
        """把扫到的源合并进 App 的站点列表文件 (幂等, 带 .bak 备份)"""
        self.sync_notes = []
        env = self._app_env()
        if not env:
            self.sync_notes.append("当前壳无 Python 配置环境, 仅写入 CustomCsp 注册表")
            return
        self.site_key = env["our_key"]
        self.proxy_port = self._detect_proxy_port()
        if env["our_key"]:
            self.sync_notes.append("已定位本站点 siteKey: {}".format(env["our_key"]))
        else:
            self.sync_notes.append("⚠️ 未能在当前配置中定位本站点, 图片走备用地址")
        # 1) SharedPreferences 注入 (PeekPro 自定义站点的真实存储, 反编译确认其注册了
        #    shared_preferences 与 sqflite 插件, 写外部 json 文件对它无效)
        sp_written = self._sync_shared_prefs(env)
        # 2) SQLite 只读探测 (找到站点表后记进 notes, 供后续精准注入)
        self._note_sqlite_tables()
        if sp_written:
            self.sync_notes.append("✅ 内部存储注入完成 (站源有变更时 App 会自动重启刷新)")
        roots = []
        if env["config_dir"] and os.path.isdir(env["config_dir"]):
            roots.append(env["config_dir"])
        app_dir = self._app_files_dir()
        if app_dir and os.path.isdir(app_dir):
            roots.append(app_dir)
        for r in self.SYNC_SEARCH_ROOTS:
            if os.path.isdir(r) and r not in roots:
                roots.append(r)
        if not roots:
            self.sync_notes.append("未找到配置目录 (configDir={}), 无法自动注入".format(env["config_dir"] or "空"))
            return
        targets, seen = [], set()
        # PeekPro 本地脚本源真实存储 (实测):
        # {filesDir}/t4_local_script_sources/sources.json
        # 直连优先, 避免 walk 预算被运行时文件耗尽而漏检
        if app_dir:
            cand = os.path.join(app_dir, "t4_local_script_sources", "sources.json")
            if os.path.isfile(cand):
                try:
                    with open(cand, "rb") as fp:
                        ddata = json.loads(fp.read().decode("utf-8"))
                    if self._find_site_list(ddata)[0] is not None:
                        targets.append((cand, True))
                        seen.add(os.path.realpath(cand))
                except Exception:
                    pass
        for root in roots:
            for dirpath, dirnames, filenames in os.walk(root):
                if os.path.relpath(dirpath, root).count(os.sep) >= self.SYNC_MAX_DEPTH:
                    dirnames[:] = []
                for fn in filenames:
                    if not fn.lower().endswith(".json") or fn.endswith(".bak"):
                        continue
                    if len(targets) >= 6 or len(seen) >= self.SYNC_MAX_FILES:
                        break
                    p = os.path.join(dirpath, fn)
                    rp = os.path.realpath(p)
                    if rp in seen:
                        continue
                    seen.add(rp)
                    try:
                        with open(p, "rb") as fp:
                            data = json.loads(fp.read().decode("utf-8"))
                    except Exception:
                        continue
                    lst, _field = self._find_site_list(data)
                    if lst is None:
                        continue
                    has_ours = bool(env["our_key"]) and any(
                        str(i.get("key") or "") == env["our_key"] for i in lst if isinstance(i, dict))
                    hint = any(t in fn.lower() for t in ("source", "site", "config", "local", "script"))
                    if has_ours or hint:
                        targets.append((p, has_ours))
        if not targets:
            self.sync_notes.append("配置目录中未发现可识别的站点列表文件")
            return
        written = 0
        for p, has_ours in sorted(targets, key=lambda t: not t[1]):
            try:
                with open(p, "rb") as fp:
                    data = json.loads(fp.read().decode("utf-8"))
                lst, _field = self._find_site_list(data)
                if lst is None:
                    continue
                if os.path.basename(os.path.dirname(p)) == "t4_local_script_sources":
                    # PeekPro 本地脚本源: App 只加载内部 scripts/ 目录里的脚本副本,
                    # api 指向外部存储的条目会被静默过滤, 必须复制后再注入
                    changed = self._merge_t4_local_sources(
                        lst, os.path.dirname(p), env)
                    # sources.json 只是订阅配置, 站源列表 UI 的真实存储是
                    # {filesDir}/hive/setting.hive 的 t4LocalScriptSources 帧,
                    # 帧级改写后自动重启才会出现在列表 (实测)
                    try:
                        hive_changed, _hive_add, _hive_del = self._sync_hive_sources(
                            os.path.dirname(p), lst)
                        if hive_changed:
                            self.hive_changed = True
                            type(self)._refresh_pending = True
                    except Exception as exc:
                        self.sync_notes.append("⚠️ Hive 站源帧同步失败: {}".format(exc))
                else:
                    changed = self._merge_into_list(lst, env)
                if changed:
                    try:
                        with open(p, "rb") as fp:
                            raw = fp.read()
                        with open(p + ".bak", "wb") as fp:
                            fp.write(raw)
                    except Exception:
                        pass
                    self._atomic_write(p, data)
                    written += 1
                    self.sync_notes.append("已注入 {} 项 -> {}{}".format(
                        changed, p, " (当前配置)" if has_ours else ""))
            except Exception as exc:
                self.sync_notes.append("注入失败 {}: {}".format(os.path.basename(p), exc))
        if not written and not sp_written:
            self.sync_notes.append("外部配置文件未发现可注入目标 (内部存储注入结果见上)")
        self.sync_notes.append(
            "完成: 站源有增删改时 App 会自动重启刷新; 也可点「🔄 刷新站源列表」手动触发")

    def _auto_sort_key(self, item):
        """自动项排序键: 按当前 sort_mode 返回排序键。
        keyword: 名称 (去掉 AUTO_NOTE) 命中 AUTO_SORT_KEYWORDS 的先后,
                 均未命中排最后, 同级按名称 (关键词比较对 ASCII 不区分大小写)
        alpha:   名称首字符的拼音/ASCII 字母分组, 组内按名称
        两种模式都基于剥离了排序前缀/历史尾巴的裸名计算, 保证跨模式一致。"""
        name = ""
        if isinstance(item, dict):
            name = str(item.get("name") or "")
        base = self._normalize_auto_name(name).strip()
        # _normalize_auto_name 在 alpha 模式会加回 [X] 前缀, 排序键
        # 必须基于裸名, 否则跨模式排序结果不一致
        base = self._strip_alpha_prefix(base)
        if self.sort_mode == "alpha":
            return (self._first_letter(base), base.lower())
        rank = len(self.AUTO_SORT_KEYWORDS)
        for i, kw in enumerate(self.AUTO_SORT_KEYWORDS):
            if kw.lower() in base.lower():
                rank = i
                break
        return (rank, base.lower())

    def _sort_auto_items(self, lst):
        """把 lst 中的自动项 (key 前缀 local_auto_) 按 AUTO_SORT_KEYWORDS 重排:
        自动项保持在原有自动项的槽位内重排, 手工项一律不动。
        顺序有变化返回 True。"""
        def _is_auto(it):
            return isinstance(it, dict) and str(
                it.get("key") or "").startswith(self.GENERATED_PREFIX)
        autos = sorted((i for i in lst if _is_auto(i)), key=self._auto_sort_key)
        if not autos:
            return False
        it = iter(autos)
        changed = False
        new = []
        for orig in lst:
            if _is_auto(orig):
                repl = next(it)
                new.append(repl)
                if repl is not orig:
                    changed = True
            else:
                new.append(orig)
        lst[:] = new
        return changed

    def _merge_into_list(self, lst, env):
        """合并自动项 + 清理失效自动项, 返回变更条数 (0=无变化)"""
        # 模板优先取 App 实时配置; 缺失时从目标列表自找 (排除已生成的自动项)
        def _tpl(field, cond):
            t = env.get(field)
            if t:
                return t
            return next((s for s in lst if isinstance(s, dict)
                         and not str(s.get("key") or "").startswith(self.GENERATED_PREFIX)
                         and cond(s)), None)
        py_tpl = _tpl("py", lambda s: str(s.get("api") or "").lower().endswith(".py"))
        js_tpl = _tpl("js", lambda s: str(s.get("api") or "").lower().endswith(".js")
                      or str(s.get("ext") or "").lower().endswith(".js"))
        existing_keys = set()
        for i in lst:
            if isinstance(i, dict) and i.get("key"):
                existing_keys.add(str(i["key"]))
        existing_apis = set()
        for i in lst:
            if isinstance(i, dict):
                # api 与 ext 都参与去重 (JS 项 api=引擎, ext=脚本)
                for field in ("api", "ext"):
                    api = self._strip_file_ref(i.get(field))
                    existing_apis.add(os.path.normcase(os.path.normpath(api)) if api else "")
        # 清理文件已删除的自动项 (JS 项 ext=脚本文件, 优先判断; URL 引用不判)
        stale = []
        for i in lst:
            if isinstance(i, dict) and str(i.get("key") or "").startswith(self.GENERATED_PREFIX):
                api = self._strip_file_ref(i.get("ext") or i.get("api"))
                if not api or ("://" not in api and not os.path.isfile(api)):
                    stale.append(i)
        for i in stale:
            lst.remove(i)
        added = 0
        js_skipped = 0
        for s in self.sources:
            if s["id"] in existing_keys:
                continue
            if os.path.normcase(os.path.normpath(s["path"])) in existing_apis:
                continue
            if s["type"] == "PY":
                entry = self._mirror_entry(py_tpl, s, "PY") if py_tpl else self._default_entry(s, "PY")
            else:
                entry = self._mirror_entry(js_tpl, s, "JS") if js_tpl else None
                if entry is None:
                    js_skipped += 1
                    continue
            if entry is None:
                continue
            lst.append(entry)
            added += 1
        if js_skipped:
            self.sync_notes.append(
                "⚠️ 跳过 {} 个 JS 源: 当前配置无 JS 源模板 (先手动添加一个 JS 源)".format(js_skipped))
        if self._sort_auto_items(lst):
            added += 1
        return added + len(stale)

    def _merge_t4_local_sources(self, lst, base_dir, env):
        """PeekPro 本地脚本源专用合并 (实测结论):
        App 启动时只加载 api/filePath 位于 {base_dir}/scripts/ 内的条目, 指向外部存储的
        条目会被静默过滤。因此必须先把脚本复制进内部 scripts/, 再写列表。
        - PY: 文件名模仿 App 手工导入规则 {slug}_{13位毫秒时间戳}.py, 权限 600,
              写 sources.json 条目; JS: 部署 .js 副本并记入账本, 同时写
              sources.json 条目 (实测 App 启动时按 sources.json 重建 Hive
              站源帧, 双写才不会在重启后丢失, JS 条目格式经真机验证被接受)
        - 幂等: 内容未变不重复复制; 内容变化重新部署并更新引用, 删除旧内部副本
        - 源文件删除: 移除自动条目并清理其内部副本
        - 手工条目 (key 不以 local_auto_ 开头) 一律不触碰
        返回 sources.json 变更条数。"""
        import time
        scripts_dir = os.path.join(base_dir, "scripts")
        try:
            if not os.path.isdir(scripts_dir):
                os.makedirs(scripts_dir)
        except Exception as exc:
            self.sync_notes.append("⚠️ 内部脚本目录不可用: {}".format(exc))
            return 0
        scripts_norm = os.path.normcase(os.path.normpath(scripts_dir))

        def _inside_scripts(path):
            if not path:
                return False
            return os.path.normcase(os.path.dirname(os.path.normpath(path))) == scripts_norm

        def _is_auto(item):
            return isinstance(item, dict) and str(
                item.get("key") or "").startswith(self.GENERATED_PREFIX)

        def _md5(path):
            with open(path, "rb") as fp:
                return hashlib.md5(fp.read()).hexdigest()

        # 手工条目脚本的内容指纹: 同一脚本已被手工导入时不再自动生成, 避免重复
        manual_hashes = set()
        for item in lst:
            if not isinstance(item, dict) or _is_auto(item):
                continue
            api = self._strip_file_ref(item.get("api"))
            if api and api.lower().endswith(".py") and os.path.isfile(api):
                try:
                    manual_hashes.add(_md5(api))
                except Exception:
                    pass

        def _deploy(src_path, suffix=".py"):
            """复制源脚本到内部 scripts/, 返回内部绝对路径; 失败返回空串"""
            try:
                with open(src_path, "rb") as fp:
                    content = fp.read()
            except Exception:
                return ""
            stem = re.sub(r"[^A-Za-z0-9]+", "",
                          os.path.splitext(os.path.basename(src_path))[0])[:12] or "src"
            dst = ""
            for _ in range(50):
                cand = os.path.join(
                    scripts_dir, "{}_{}{}".format(stem, int(time.time() * 1000), suffix))
                if not os.path.exists(cand):
                    dst = cand
                    break
                time.sleep(0.002)
            if not dst:
                return ""
            try:
                with open(dst, "wb") as fp:
                    fp.write(content)
                os.chmod(dst, 0o600)
            except Exception:
                return ""
            return self._posix(dst)

        changed = 0
        js_changed = 0
        deployed_ids = set()   # 成功部署 (或无需更新) 的自动条目 key
        kept_apis = set()      # 仍被引用的内部副本
        kept_js = set()        # 仍有内部副本的 JS key
        js_dirty = False       # JS 账本是否变更
        self._js_ledger = self._load_js_ledger()
        tpl = env.get("py")
        for s in self.sources:
            if not os.path.isfile(s["path"]):
                continue
            try:
                digest = _md5(s["path"])
            except Exception:
                continue
            if digest in manual_hashes:
                self.manual_skipped.append(s["name"])
                continue
            if s["type"] != "PY":
                # ===== JS 源: 部署 .js 副本进内部 scripts/ + 记账本, 并同步写
                # sources.json 条目 (实测 App 启动时按 sources.json 重建 Hive
                # 站源帧, 只写 Hive 帧/账本的条目重启后会被 App 清掉) =====
                entry = next((i for i in lst
                              if _is_auto(i) and str(i.get("key")) == s["id"]), None)
                old_js = self._js_ledger.get(s["id"], "")
                if not _inside_scripts(old_js) and entry is not None:
                    cand = self._strip_file_ref(entry.get("api"))
                    if _inside_scripts(cand) and cand.lower().endswith(".js"):
                        old_js = cand
                if old_js and not os.path.isfile(old_js):
                    old_js = ""
                internal = ""
                if old_js:
                    try:
                        if _md5(old_js) == digest:
                            internal = self._posix(old_js)
                    except Exception:
                        pass
                if not internal:
                    internal = _deploy(s["path"], ".js")
                    if not internal:
                        # 部署失败时保留旧副本, 避免不必要的站源删除
                        if old_js and os.path.isfile(old_js):
                            internal = self._posix(old_js)
                        else:
                            self.sync_notes.append(
                                "⚠️ JS 副本部署失败 (内部存储不可写?): {}".format(s["name"]))
                            continue
                    if old_js and old_js != internal and os.path.isfile(old_js):
                        try:
                            os.remove(old_js)
                        except Exception:
                            pass
                    js_changed += 1
                    js_dirty = True
                self._js_deployed[s["id"]] = {
                    "name": s["site"]["name"], "filePath": internal}
                self._js_ledger[s["id"]] = internal
                kept_js.add(s["id"])
                deployed_ids.add(s["id"])
                # sources.json 条目: 与实测被 App 接受的 JS 格式一致
                entry_changed = False
                if entry is None:
                    lst.append({
                        "key": s["id"],
                        "name": s["site"]["name"],
                        "type": 3,
                        "api": internal,
                        "searchable": 1,
                        "changeable": 1,
                        "quickSearch": 1,
                    })
                    entry_changed = True
                else:
                    if entry.get("name") != s["site"]["name"]:
                        entry["name"] = s["site"]["name"]
                        entry_changed = True
                    if entry.get("type") != 3:
                        entry["type"] = 3
                        entry_changed = True
                    if self._strip_file_ref(entry.get("api")) != internal:
                        entry["api"] = internal
                        entry_changed = True
                    for field in ("searchable", "changeable", "quickSearch"):
                        if entry.get(field) != 1:
                            entry[field] = 1
                            entry_changed = True
                if entry_changed:
                    changed += 1
                continue
            entry = next((i for i in lst
                          if _is_auto(i) and str(i.get("key")) == s["id"]), None)
            if entry is not None:
                old_api = self._strip_file_ref(entry.get("api"))
                if _inside_scripts(old_api) and os.path.isfile(old_api):
                    try:
                        if _md5(old_api) == digest:
                            deployed_ids.add(s["id"])
                            kept_apis.add(self._posix(old_api))
                            # md5 未变也要对齐名称: 排序模式切换/AUTO_NOTE 升级时
                            # 名称前缀变化必须收敛, 否则站源列表永远停留在旧名称
                            if entry.get("name") != s["site"]["name"]:
                                entry["name"] = s["site"]["name"]
                                changed += 1
                            continue
                    except Exception:
                        pass
                internal = _deploy(s["path"])
                if not internal:
                    self.sync_notes.append(
                        "⚠️ 部署失败 (内部存储不可写?): {}".format(s["name"]))
                    continue
                if _inside_scripts(old_api) and self._posix(old_api) != internal:
                    try:
                        os.remove(old_api)
                    except Exception:
                        pass
                entry["name"] = s["site"]["name"]
                entry["type"] = 3
                entry["api"] = internal
                for field in ("searchable", "changeable", "quickSearch"):
                    entry[field] = 1
            else:
                internal = _deploy(s["path"])
                if not internal:
                    self.sync_notes.append(
                        "⚠️ 部署失败 (内部存储不可写?): {}".format(s["name"]))
                    continue
                if tpl:
                    entry = self._mirror_entry(tpl, s, "PY")
                else:
                    entry = self._default_entry(s, "PY") or {}
                entry["key"] = s["id"]
                entry["name"] = s["site"]["name"]
                entry["type"] = 3
                entry["api"] = internal
                for field in ("searchable", "changeable", "quickSearch"):
                    entry[field] = 1
                lst.append(entry)
            deployed_ids.add(s["id"])
            kept_apis.add(internal)
            changed += 1
        if js_changed:
            self.sync_notes.append(
                "✅ 内部脚本目录部署 {} 项 JS 副本变更 -> {}".format(js_changed, scripts_dir))
        # 清理已删除 JS 源的内部副本 (账本中不再被引用)
        stale_js = [k for k in self._js_ledger if k not in kept_js]
        for k in stale_js:
            old_js = self._js_ledger.pop(k)
            js_dirty = True
            if _inside_scripts(old_js) and os.path.isfile(old_js):
                try:
                    os.remove(old_js)
                except Exception:
                    pass
        if stale_js:
            self.sync_notes.append(
                "🗑 已清理 {} 个已删除 JS 源的内部副本".format(len(stale_js)))
        if js_dirty:
            self._save_js_ledger(self._js_ledger)
        stale = [i for i in lst if _is_auto(i)
                 and str(i.get("key")) not in deployed_ids]
        for item in stale:
            old_api = self._strip_file_ref(item.get("api"))
            lst.remove(item)
            changed += 1
            if _inside_scripts(old_api):
                try:
                    os.remove(old_api)
                except Exception:
                    pass
        if self._sort_auto_items(lst):
            changed += 1
        if changed:
            self.sync_notes.append(
                "✅ 内部站源条目变更 {} 项 (PY/JS) -> {} (站源有变更会自动重启)".format(
                    changed, scripts_dir))
        elif not js_changed:
            self.sync_notes.append("内部脚本目录无变更 ({} 个源已部署)".format(
                len(deployed_ids)))
        return changed

    # ==================== PeekPro Hive setting.hive 帧级同步 ====================
    # 实测 (PeekPro 1.5.8): 站源列表 UI 只读 Hive box, 文件格式为帧链:
    #   [u32le frameLength(含自身4字节)][keyType=1][u8 keyLen][keyUTF8]
    #   [vtype][valuePayload][u32le crc32]
    #   vtype: 1=int64 / 3=bool / 4=String(u32le 字节长度+UTF8) / 11=Map
    #   crc32 = 标准 CRC32(zlib), 覆盖 frameLength 头 + key/value 全部字节
    #   (不含 crc 自身), 与帧偏移无关。帧间无绝对偏移引用, 单帧可原地替换。
    HIVE_SOURCES_KEY = "t4LocalScriptSources"

    def _hive_parse_frames(self, raw):
        """严格解析 Hive 帧链, 返回 [{key,vtype,payload,raw}]; 任何异常/校验
        失败/尾部多余字节都返回 None, 调用方必须放弃写回以防损坏 box。
        真机实测: 删除 key 时 App 写入「无 value」墓碑帧 (body 仅 keyType+
        keyLen+key, 无 vtype 字节), 此处解析为 vtype=-1 原样保留, 不得判为损坏。"""
        frames = []
        pos = 0
        n = len(raw)
        while pos + 8 <= n:
            flen = struct.unpack_from("<I", raw, pos)[0]
            if flen < 8 or pos + flen > n:
                return None
            frame = raw[pos:pos + flen]
            stored = struct.unpack_from("<I", frame, flen - 4)[0]
            if (zlib.crc32(frame[:flen - 4]) & 0xFFFFFFFF) != stored:
                return None
            area = frame[4:flen - 4]
            if not area:
                return None
            key_type = area[0]
            if key_type != 1:  # 本 box 实测全部为 1 字节长度的 string key
                return None
            if len(area) < 2:
                return None
            klen = area[1]
            if 2 + klen > len(area):
                return None
            try:
                key = area[2:2 + klen].decode("utf-8")
            except Exception:
                return None
            if len(area) == 2 + klen:
                # 墓碑帧 (删除标记): 只有 key, 无 vtype/value
                frames.append({"key": key, "vtype": -1,
                               "payload": b"", "raw": frame})
                pos += flen
                continue
            vtype = area[2 + klen]
            frames.append({
                "key": key,
                "vtype": vtype,
                "payload": area[3 + klen:],
                "raw": frame,
            })
            pos += flen
        return frames if pos == n else None

    def _hive_build_string_frame(self, key, text):
        kb = key.encode("utf-8")
        utf8 = text.encode("utf-8")
        if len(kb) > 255:
            raise ValueError("Hive key 超过 255 字节")
        area = b"\x01" + bytes([len(kb)]) + kb + b"\x04" \
            + struct.pack("<I", len(utf8)) + utf8
        head = struct.pack("<I", 4 + len(area) + 4) + area
        return head + struct.pack("<I", zlib.crc32(head) & 0xFFFFFFFF)

    def _sync_hive_sources(self, base_dir, sites_lst):
        """把本地脚本站点同步到 setting.hive 的 t4LocalScriptSources 帧
        (UI 站源列表的真实存储)。
        - 自动项 (key 前缀 local_auto_) 与期望集完全对齐: 新增/更新/删除;
          PY/JS 均来自 sources.json 条目 (api 后缀区分 type),
          账本 (_js_deployed) 仅作 JS 条目缺失时的兜底
        - 手工项一律原样保留 (id/createdAt 等字段不动)
        - 幂等: JSON 文本无变化时不写文件
        返回 (changed: bool, add_n, del_n)。"""
        import time
        hive_path = os.path.join(
            os.path.dirname(os.path.abspath(base_dir)), "hive", "setting.hive")
        if not os.path.isfile(hive_path):
            self.sync_notes.append(
                "⚠️ 未找到 Hive 文件 {}, 跳过站源帧同步".format(hive_path))
            return False, 0, 0
        with open(hive_path, "rb") as fp:
            raw = fp.read()
        frames = self._hive_parse_frames(raw)
        if frames is None:
            raise ValueError("setting.hive 帧链解析或 CRC 校验失败, 为防损坏已放弃")
        # 帧链是 append 式日志: 同名帧后者覆盖前者, 必须取最后一帧
        idx = -1
        for k, f in enumerate(frames):
            if f["key"] == self.HIVE_SOURCES_KEY:
                idx = k
        append_mode = False
        if idx < 0:
            # 帧不存在: 尾部追加新帧 (日志语义, 后写的帧生效)
            append_mode = True
            hive_arr = []
        elif frames[idx]["vtype"] == -1:
            # 墓碑帧 (key 已被 App 删除): 视同不存在, 尾部追加
            append_mode = True
            hive_arr = []
        else:
            target = frames[idx]
            if target["vtype"] != 4 or len(target["payload"]) < 4:
                raise ValueError("{} 帧不是 String 类型".format(self.HIVE_SOURCES_KEY))
            slen = struct.unpack_from("<I", target["payload"], 0)[0]
            hive_arr = json.loads(target["payload"][4:4 + slen].decode("utf-8"))
        if not isinstance(hive_arr, list):
            raise ValueError("{} 帧内容不是 JSON 数组".format(self.HIVE_SOURCES_KEY))

        def _is_auto_key(k):
            return isinstance(k, str) and k.startswith(self.GENERATED_PREFIX)

        # 期望的自动项: key -> (name, filePath, type)
        desired = {}
        for item in sites_lst:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "")
            if not _is_auto_key(key):
                continue
            api = self._strip_file_ref(item.get("api"))
            low = (api or "").lower()
            if low.endswith(".py"):
                want_type = "py"
            elif low.endswith(".js"):
                # JS 条目: sources.json 与 Hive 帧双写 (App 启动时按
                # sources.json 重建 Hive, 只写 Hive 会丢)
                want_type = "js"
            else:
                continue
            desired[key] = {
                "name": str(item.get("name") or key),
                "filePath": self._posix(api),
                "type": want_type,
            }
        # JS 自动项兜底: sources.json 条目缺失/损坏时用本次部署账本补齐
        for key, info in (self._js_deployed or {}).items():
            if not _is_auto_key(key) or not info.get("filePath"):
                continue
            if key in desired:
                continue
            desired[key] = {
                "name": str(info.get("name") or key),
                "filePath": self._posix(info["filePath"]),
                "type": "js",
            }

        now = int(time.time() * 1000)
        merged = []
        auto_seen = set()
        add_n = upd_n = del_n = 0
        # 先按原顺序保留手工项; 同时更新已存在的自动项
        for item in hive_arr:
            if not isinstance(item, dict):
                merged.append(item)
                continue
            key = str(item.get("key") or "")
            if not _is_auto_key(key):
                merged.append(item)
                continue
            want = desired.get(key)
            if want is None:
                del_n += 1  # 源文件已删除 -> 移除自动项
                continue
            auto_seen.add(key)
            changed_fields = False
            want_type = want.get("type", "py")
            if item.get("name") != want["name"]:
                item["name"] = want["name"]
                changed_fields = True
            if item.get("filePath") != want["filePath"]:
                item["filePath"] = want["filePath"]
                item["updatedAt"] = now
                changed_fields = True
            if item.get("type") != want_type:
                item["type"] = want_type
                item["updatedAt"] = now
                changed_fields = True
            if not isinstance(item.get("id"), str) or not item.get("id"):
                item["id"] = str(now)
            item.setdefault("sourceKind", "script")
            item.setdefault("createdAt", now)
            item.setdefault("updatedAt", now)
            merged.append(item)
            if changed_fields:
                upd_n += 1
        # 追加新自动项
        for key, want in desired.items():
            if key in auto_seen:
                continue
            merged.append({
                "id": str(now),
                "name": want["name"],
                "key": key,
                "sourceKind": "script",
                "filePath": want["filePath"],
                "type": want.get("type", "py"),
                "createdAt": now,
                "updatedAt": now,
            })
            add_n += 1

        # 自动项按 AUTO_SORT_KEYWORDS 重排 (手工项不动); 顺序变化经由
        # 下方新旧 JSON 文本对比计入变更
        self._sort_auto_items(merged)

        new_text = json.dumps(merged, ensure_ascii=False, separators=(",", ":"))
        if not append_mode:
            old_text = target["payload"][4:4 + slen].decode("utf-8")
            if new_text == old_text and add_n == del_n == upd_n == 0:
                self.sync_notes.append("Hive 站源帧无变更 ({} 个本地脚本源)".format(
                    len(hive_arr)))
                return False, 0, 0

        new_frame = self._hive_build_string_frame(self.HIVE_SOURCES_KEY, new_text)
        if append_mode:
            # 尾部追加 (原 key 不存在或是墓碑帧)
            out = b"".join(f["raw"] for f in frames) + new_frame
        else:
            out = b"".join(new_frame if k == idx else f["raw"]
                           for k, f in enumerate(frames))
        # 备份 + 同目录原子替换 (App 持有的旧文件句柄继续写旧 inode, 不影响新文件)
        tmp_path = hive_path + ".autosync.tmp"
        with open(tmp_path, "wb") as fp:
            fp.write(out)
            fp.flush()
            os.fsync(fp.fileno())
        try:
            os.chmod(tmp_path, 0o600)
        except Exception:
            pass
        with open(hive_path + ".bak", "wb") as fp:
            fp.write(raw)
        try:
            os.chmod(hive_path + ".bak", 0o600)
        except Exception:
            pass
        os.replace(tmp_path, hive_path)
        self.sync_notes.append(
            "✅ Hive 站源帧已更新 (新增{}/更新{}/移除{}, 共{}个源)".format(
                add_n, upd_n, del_n, len(merged)))
        return True, add_n, del_n

    # ==================== JS 内部副本账本 ====================

    def _load_js_ledger(self):
        """读取 JS 内部副本部署账本 (assets/js_deployed.json)"""
        try:
            with open(os.path.join(ASSETS_DIR, self.JS_LEDGER_NAME), "r",
                      encoding="utf-8") as fp:
                data = json.loads(fp.read())
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()
                        if isinstance(k, str) and isinstance(v, str)}
        except Exception:
            pass
        return {}

    def _save_js_ledger(self, ledger):
        try:
            self._atomic_write(os.path.join(ASSETS_DIR, self.JS_LEDGER_NAME),
                               dict(ledger or {}))
        except Exception:
            pass

    # ==================== 站源自动刷新 (AlarmManager 自重启) ====================

    def _schedule_self_restart(self, cooldown=15, manual=False):
        """调度 App 自动刷新站源列表 (真重启进程, Dart 全新初始化重读 Hive)。

        实测结论 (MuMu Android 12):
        - 杀进程后由普通 alarm / setAlarmClock 拉起: 被 BAL 拒 (Abort background
          activity starts), 除非应用持有悬浮窗权限 (SYSTEM_ALERT_WINDOW)。
        - 不杀进程仅 CLEAR_TASK 重建 Activity: 合法且有效, 但 PeekPro 的
          Flutter 引擎是进程级缓存, Dart isolate 存活, 站源列表不会重读 Hive。
        因此:
        - 有悬浮窗权限: setAlarmClock(2s) 调度后进程自杀 -> 闹钟拉起全新进程。
        - 无悬浮窗权限: 回退为前台 Activity 重建 (尽力而为, 列表可能滞后一次)。
        - 冷却保护: 距上次调度不足 cooldown 秒时跳过 (manual=True 跳过冷却)。
        - 幂等: 进程生命周期内自动调度只一次 (_restart_scheduled); 手动触发
          (manual=True, 点扫描/刷新) 不受此限 —— 无悬浮窗权限的回退路径不杀进程,
          flag 会一直挂着, 不放行手动会把后续点扫描的重启请求全吞掉 (表现为
          加文件后点扫描没反应)。
        返回是否成功调度。"""
        if self._restart_scheduled and not manual:
            return False
        import time as _time
        now = _time.time()
        guard = os.path.join(ASSETS_DIR, ".autorefresh_last")
        if not manual:
            try:
                with open(guard, "r", encoding="utf-8") as fp:
                    last = float(fp.read().strip() or 0)
            except Exception:
                last = 0.0
            if now - last < cooldown:
                self.sync_notes.append(
                    "自动刷新冷却中 ({}s 内已刷新过), 本次跳过".format(
                        max(1, int(cooldown - (now - last)))))
                return False
        ctx = self._app_context()
        if ctx is None:
            self.sync_notes.append(
                "⚠️ 检测到站源变更, 但当前非 Android 环境无法自动刷新, 请手动重启 App")
            return False
        saw = False
        try:
            from android.provider import Settings as JSettings
            saw = bool(JSettings.canDrawOverlays(ctx))
        except Exception:
            saw = False
        try:
            from android.app import AlarmManager, PendingIntent
            from android.content import Intent as JIntent
            from android.os import SystemClock
            pkg = ctx.getPackageName()
            intent = JIntent("android.intent.action.MAIN")
            intent.setClassName(pkg, pkg + ".MainActivity")
            # NEW_TASK | CLEAR_TASK | RESET_TASK_IF_NEEDED: 清空任务栈并新建
            intent.addFlags(0x10000000 | 0x00008000 | 0x00200000)
            pi = PendingIntent.getActivity(
                ctx, 0, intent,
                int(PendingIntent.FLAG_ONE_SHOT) | int(PendingIntent.FLAG_IMMUTABLE))
            am = ctx.getSystemService("alarm")
            # 拉起延时: 2000ms (v8 补充: 真机由 500ms 调回 2000ms)。
            # 真机 (小米/vivo) 500ms 太紧: 进程刚退出时系统还没把闹钟落进
            # AlarmManagerService, 叠加 ROM 省电压制整条链路就失效; 模拟器不拦 BAL
            # 且进程管理宽松, 压到 500ms 也照样拉起, 所以模拟器结论不能当真机结论。
            delay_ms = 2000
            backup_ms = 30000
            base = int(SystemClock.elapsedRealtime())
            trig = base + delay_ms
            errs = []
            if saw:
                # 悬浮窗权限 -> BAL 豁免: setAlarmClock 优先级最高, 可从进程死亡后拉起新进程
                try:
                    info = AlarmManager.AlarmClockInfo(trig, pi)
                    am.setAlarmClock(info, pi)
                except Exception as exc:
                    errs.append("setAlarmClock: {}".format(exc))
            else:
                # 无悬浮窗权限: 本进程仍在前台, 普通闹钟触发时重建 Activity 合法 (不自杀)
                try:
                    am.set(AlarmManager.ELAPSED_REALTIME_WAKEUP, trig, pi)
                except Exception as exc:
                    errs.append("set: {}".format(exc))
            if saw:
                # 兜底闹钟: 主闹钟被 ROM 吞掉时 30 秒后再拉一次; 拉起成功后由
                # _audit_restart() 在新进程启动时取消, 不会造成二次重启
                try:
                    bpi = PendingIntent.getActivity(
                        ctx, 1, intent,
                        int(PendingIntent.FLAG_ONE_SHOT) | int(PendingIntent.FLAG_IMMUTABLE))
                    try:
                        am.setExactAndAllowWhileIdle(
                            AlarmManager.ELAPSED_REALTIME_WAKEUP, base + backup_ms, bpi)
                    except Exception:
                        # Android 12+ 精确闹钟需要 SCHEDULE_EXACT_ALARM, 缺权限时退普通 set
                        am.set(AlarmManager.ELAPSED_REALTIME_WAKEUP, base + backup_ms, bpi)
                except Exception as exc:
                    errs.append("兜底闹钟: {}".format(exc))
            if saw and any(str(e).startswith("setAlarmClock") for e in errs):
                # 主闹钟注册失败: 绝不自杀。兜底闹钟此时可能已退化为非精确 set(),
                # 不享受 BAL 豁免, 单靠它无法保证进程死亡后能把应用拉回来。
                self.sync_notes.append(
                    "⚠️ 主闹钟注册失败 ({}), 已放弃自杀以免应用起不来, "
                    "请手动重启 App".format("; ".join(errs)))
                return False
            if not saw and errs:
                self.sync_notes.append(
                    "⚠️ 自动重启闹钟注册失败 ({}), 且未授予悬浮窗权限, 无法自动重开, "
                    "请手动重启 App".format("; ".join(errs)))
                return False
            self._restart_scheduled = True
            try:
                with open(guard, "w", encoding="utf-8") as fp:
                    fp.write(str(now))
            except Exception:
                pass
            if saw:
                self._record_restart_schedule("alarmclock", delay_ms, backup_ms, True)
                restart_note = "✅ 站源已变更, App 将在 {}ms 后自动重启并刷新站源列表".format(
                    delay_ms)
                if errs:
                    restart_note += " (兜底闹钟异常: {})".format("; ".join(errs))
                self.sync_notes.append(restart_note)
                try:
                    import sys as _sys
                    _sys.stdout.flush()
                except Exception:
                    pass
                import os as _os
                _os._exit(0)
                return True
            self.sync_notes.append(
                "✅ 站源已变更, App 将自动重开刷新; 若新站点未出现, 手动重启一次 App 即可"
                " (或在系统设置授予本 App「显示悬浮窗」权限后获得全自动重启)")
            return True
        except Exception as exc:
            self.sync_notes.append(
                "⚠️ 自动刷新调度失败 ({}), 请手动重启 App".format(exc))
            return False

    def _refresh_detail(self):
        """「🔄 刷新站源列表」卡: 重新扫描, 若站源有增删改则自动重启刷新 UI。"""
        with self.lock:
            self._ensure_scanned(force=True)
            if self._refresh_pending and not self.error:
                # 幂等: _scan_and_write 内已调度过时这里返回 False, 不重复提示
                self._schedule_self_restart(0, manual=True)
            detail = self._status_detail()
            detail["vod_name"] = "🔄 刷新站源列表"
            if self._restart_scheduled:
                detail["vod_remarks"] = "已调度自动重启 · 数秒内生效"
            elif self._refresh_pending and not self.error:
                detail["vod_remarks"] = "检测到变更但未调度成功, 见状态卡"
            else:
                detail["vod_remarks"] = "无变更 · 站源已是最新"
            return detail

    def _clear_hive_autos(self):
        """从 Hive 站源帧移除全部自动项 (一键清除用)。返回是否发生变更。"""
        app_dir = self._app_files_dir()
        if not app_dir:
            return False
        hive_path = os.path.join(app_dir, "hive", "setting.hive")
        if not os.path.isfile(hive_path):
            return False
        try:
            with open(hive_path, "rb") as fp:
                raw = fp.read()
            frames = self._hive_parse_frames(raw)
            if frames is None:
                return False
            idx = -1
            for k, f in enumerate(frames):
                if f["key"] == self.HIVE_SOURCES_KEY:
                    idx = k  # 日志语义: 取最后一帧
            if idx < 0 or frames[idx]["vtype"] != 4:
                return False
            target = frames[idx]
            if len(target["payload"]) < 4:
                return False
            slen = struct.unpack_from("<I", target["payload"], 0)[0]
            arr = json.loads(target["payload"][4:4 + slen].decode("utf-8"))
            if not isinstance(arr, list):
                return False
            kept = [i for i in arr if not (
                isinstance(i, dict)
                and str(i.get("key") or "").startswith(self.GENERATED_PREFIX))]
            if len(kept) == len(arr):
                return False
            new_text = json.dumps(kept, ensure_ascii=False, separators=(",", ":"))
            new_frame = self._hive_build_string_frame(self.HIVE_SOURCES_KEY, new_text)
            out = b"".join(new_frame if k == idx else f["raw"]
                           for k, f in enumerate(frames))
            tmp = hive_path + ".autosync.tmp"
            with open(tmp, "wb") as fp:
                fp.write(out)
                fp.flush()
                os.fsync(fp.fileno())
            try:
                os.chmod(tmp, 0o600)
            except Exception:
                pass
            with open(hive_path + ".bak", "wb") as fp:
                fp.write(raw)
            os.replace(tmp, hive_path)
            self.sync_notes.append(
                "✅ Hive 站源帧已移除 {} 个自动项".format(len(arr) - len(kept)))
            return True
        except Exception as exc:
            self.sync_notes.append("⚠️ Hive 站源帧清理失败: {}".format(exc))
            return False

    def _clear_js_copies(self):
        """删除全部 JS 内部副本并清空账本 (一键清除用)"""
        ledger = self._load_js_ledger()
        removed = 0
        for k, path in ledger.items():
            if path and os.path.isfile(path):
                try:
                    os.remove(path)
                    removed += 1
                except Exception:
                    pass
        try:
            lp = os.path.join(ASSETS_DIR, self.JS_LEDGER_NAME)
            if os.path.isfile(lp):
                os.remove(lp)
        except Exception:
            pass
        self._js_ledger = {}
        self._js_deployed = {}
        return removed

    # ==================== CustomCsp 注册表读写 (TVBox 系壳) ====================

    def _detect_registry_path(self):
        for relative in self.REGISTRY_CANDIDATES:
            path = os.path.join(STORAGE_ROOT, relative)
            if os.path.isfile(path):
                return path
        return os.path.join(STORAGE_ROOT, self.REGISTRY_CANDIDATES[0])

    def _load_registry(self):
        path = self.registry_path
        if os.path.isfile(path):
            with open(path, "rb") as fp:
                registry = json.loads(fp.read().decode("utf-8"))
            if not isinstance(registry, dict):
                raise ValueError("注册表顶层必须是 JSON 对象")
            if not isinstance(registry.get("items"), list):
                # 兼容旧版 {"sites": [...]} 结构
                items = []
                for index, site in enumerate(registry.get("sites") or []):
                    if not isinstance(site, dict):
                        continue
                    items.append({
                        "id": str(site.get("key", "")).strip() or "legacy_site_{}".format(index),
                        "enabled": True,
                        "kind": "webHome" if site.get("homePage") else "csp",
                        "site": site,
                    })
                registry = {
                    "enabled": bool(registry.get("enabled", True)),
                    "insertIndex": int(registry.get("insertIndex", 0) or 0),
                    "homeKey": str(registry.get("homeKey", "") or ""),
                    "items": items,
                }
            return registry
        return {"enabled": True, "insertIndex": 0, "homeKey": "", "items": []}

    def _is_generated_item(self, item):
        if not isinstance(item, dict):
            return False
        key = str(item.get("key", "")).strip()
        site = item.get("site")
        if not key and isinstance(site, dict):
            key = str(site.get("key", "")).strip()
        item_id = str(item.get("id", "")).strip()
        return key.startswith(self.GENERATED_PREFIX) or item_id.startswith(self.GENERATED_PREFIX)

    def _write_registry(self):
        registry = self._load_registry()
        manual_items = [i for i in registry["items"] if not self._is_generated_item(i)]
        generated_items = [
            {"id": s["id"], "enabled": True, "kind": "csp", "site": s["site"]}
            for s in self.sources
        ]
        registry["enabled"] = True
        registry.setdefault("insertIndex", 0)
        registry.setdefault("homeKey", "")
        if str(registry.get("homeKey", "")).startswith(self.GENERATED_PREFIX):
            registry["homeKey"] = ""
        registry["items"] = manual_items + generated_items
        self._atomic_write(self.registry_path, registry)
        self.manual_sites = len(manual_items)
        self.generated_sites = len(generated_items)

    # ==================== FongMi/TVBox 影视壳订阅导出 ====================

    def _tvbox_config_path(self):
        return os.path.join(BASE_DIR, self.TVBOX_CONFIG_NAME)

    def _tvbox_config_paths(self):
        """主文件 (源管家目录) + 存储根纯英文快捷副本"""
        return [
            self._tvbox_config_path(),
            os.path.join(STORAGE_ROOT, self.TVBOX_CONFIG_ROOT_NAME),
        ]

    # ==================== 影视仓/AVBox/星河订阅导出 (v8) ====================

    def _source_host_rel(self, src):
        """源的规范相对路径: 源管家/py/<扫描相对路径>。
        Android 真机源就在 源管家/py 下时与实际路径一致;
        Windows/蚂蚁源库 (D:\\py 等, 存储根外) 按同布局引用 ——
        订阅面向设备使用, 把源库拷到设备 源管家/py 即可对号入座。"""
        rel = str(src.get("relative") or "").replace("\\", "/").strip("/")
        if not rel:
            rel = os.path.basename(str(src.get("path") or "src.py"))
        return "源管家/py/" + rel

    def _host_site_entries(self, api_prefix):
        """生成订阅站点列表 (影视仓/AVBox/星河通用结构):
        - 自举站点: 源管家自身 (进站点即触发扫描, 订阅由此自维护)
        - PY 源: key 沿用扫描 id (与注册表一致, 幂等不漂移)
        api_prefix 取 clan://localhost/ 或 file:// 前缀"""
        entries = [{
            "key": self.MANAGER_SITE_KEY,
            "name": "源管家",
            "type": 3,
            "api": api_prefix + "源管家/源管家.py",
            "searchable": 1,
            "quickSearch": 1,
            "filterable": 0,
            "changeable": 1,
        }]
        for src in self.sources:
            if src.get("type") != "PY":
                continue
            entries.append({
                "key": src["id"],
                # 名称统一来自 _build_site (已含排序前缀)
                "name": str(src.get("site", {}).get("name")
                            or src["name"] + self.AUTO_NOTE),
                "type": 3,
                "api": api_prefix + self._source_host_rel(src),
                "searchable": 1,
                "quickSearch": 1,
                "filterable": 0,
                "changeable": 1,
            })
        return entries

    def _export_host_config(self, force=False):
        """生成/更新 影视仓 + AVBox + 星河 三份订阅 (v8 多壳兼容)。
        - 影视仓版: api=clan://localhost/<路径>, 接口地址
          clan://localhost/源管家/影视仓订阅.json (壳自动转本地 http, 端口自适应)
        - AVBox版: 与影视仓同一套 clan://localhost 通道 (同为 TVBox osc 内核,
          模拟器实测订阅加载/站点切换/播放全通过), 接口地址
          clan://localhost/源管家/AVBox订阅.json
        - 星河版: api=file://<存储根相对路径>, 接口地址
          file://源管家/星河订阅.json (壳解析时 UrlUtil.convert 自动转
          http://127.0.0.1:<动态端口>/file/, 端口自适应比硬编码 9978 更稳)
        - 仅 PY 源: 三壳 py 引擎同源 (Chaquopy + app.spider 只认 http 下载),
          JS 引擎不通用不导出。
        - 引用统一按 源管家/py/<扫描相对路径> 规范布局 (见 _source_host_rel)。
        - 主文件 + 存储根纯英文快捷副本 (TV 输入框不便输中文)。
        - 幂等: 内容无变化不重写 (mtime 不动, 避免壳端无谓刷新)。
        force=False 时: 宿主为影视仓/AVBox/星河 → 主动维护三份订阅; 否则仅任一
        文件已存在时静默重建 (扫描联动)。
        返回 [(主路径, 站点数, 错误), ...] 三份的结果。"""
        results = []
        specs = [
            ("ysc", "clan://localhost/", self.YSC_CONFIG_NAME,
             self.YSC_CONFIG_ROOT_NAME),
            ("avbox", "clan://localhost/", self.AVBOX_CONFIG_NAME,
             self.AVBOX_CONFIG_ROOT_NAME),
            ("xinghe", "file://", self.XINGHE_CONFIG_NAME,
             self.XINGHE_CONFIG_ROOT_NAME),
        ]
        for tag, api_prefix, main_name, root_name in specs:
            main_path = os.path.join(BASE_DIR, main_name)
            root_path = os.path.join(STORAGE_ROOT, root_name)
            paths = [main_path, root_path]
            # 宿主为影视仓/AVBox/星河之一 → 三份都主动维护 (用户可能多壳并存);
            # 其它壳仅任一文件已存在时静默重建
            host_active = self.host_app in ("ysc", "avbox", "xinghe")
            existed = any(os.path.isfile(p) for p in paths)
            if not force and not existed and not host_active:
                results.append((main_path, 0, ""))
                continue
            try:
                entries = self._host_site_entries(api_prefix)
                payload = {"spider": "", "sites": entries}
                for path in paths:
                    old = None
                    if os.path.isfile(path):
                        try:
                            with open(path, "rb") as fp:
                                old = json.loads(fp.read().decode("utf-8"))
                        except Exception:
                            old = None
                    if old != payload:
                        self._atomic_write(path, payload)
                results.append((main_path, len(entries), ""))
            except Exception as exc:
                results.append((main_path, 0, "订阅生成失败: {}".format(exc)))
        return results

    def _host_export_detail(self):
        """「📥 影视仓/AVBox/星河订阅」卡片详情页"""
        ((ysc_path, ysc_count, ysc_err),
         (av_path, av_count, av_err),
         (xh_path, xh_count, xh_err)) = self._export_host_config(force=True)
        host_name = self._host_display_name()
        head = ""
        if host_name:
            head = "当前宿主壳: {} (三份订阅随扫描自动维护)\n\n".format(host_name)
        ysc_uri = "clan://localhost/源管家/{}".format(self.YSC_CONFIG_NAME)
        ysc_short = "clan://localhost/" + self.YSC_CONFIG_ROOT_NAME
        av_uri = "clan://localhost/源管家/{}".format(self.AVBOX_CONFIG_NAME)
        av_short = "clan://localhost/" + self.AVBOX_CONFIG_ROOT_NAME
        xh_uri = "file://源管家/{}".format(self.XINGHE_CONFIG_NAME)
        xh_short = "file://" + self.XINGHE_CONFIG_ROOT_NAME
        guide_json = json.dumps({
            "sites": [
                {
                    "key": self.MANAGER_SITE_KEY,
                    "name": "源管家",
                    "type": 3,
                    "api": "clan://localhost/源管家/源管家.py",
                    "searchable": 1, "quickSearch": 1,
                    "filterable": 0, "changeable": 1,
                },
                {
                    "key": self.MANAGER_SITE_KEY + "_xh",
                    "name": "源管家",
                    "type": 3,
                    "api": "file://源管家/源管家.py",
                    "searchable": 1, "quickSearch": 1,
                    "filterable": 0, "changeable": 1,
                },
            ],
        }, ensure_ascii=False, indent=1)
        content = (
            "{head}"
            "三份订阅均已生成, 各含 {yc} / {ac} / {xc} 个站点 (含源管家自身)。\n"
            "════════ 影视仓导入 ════════\n"
            "接口地址 (二选一):\n  {ysc_uri}\n  {ysc_short}\n"
            "步骤: 影视仓首页 → 左上菜单 → 仓库/配置管理 → 当前接口地址\n"
            "替换为上面的地址 → 确定 → 自动重载站源列表。\n\n"
            "════════ AVBox 导入 ════════\n"
            "接口地址 (二选一):\n  {av_uri}\n  {av_short}\n"
            "步骤: AVBox 首页 → 添加订阅 (或左上 订阅源 → 配置管理 → 右上 +)\n"
            "→ 名字随意, 链接填上面的地址 → 保存并开启 → 回首页。\n"
            "注意: 首次导入若提示「本地源文件读不到」, 需先在系统设置给 AVBox\n"
            "开启「所有文件访问」权限后点重试。\n\n"
            "════════ 星河导入 ════════\n"
            "接口地址 (二选一):\n  {xh_uri}\n  {xh_short}\n"
            "步骤: 星河 设置 → 点播 → 新增, 填上面的地址 → 确定\n"
            "→ 回首页等配置加载完成。\n\n"
            "════════ 首次接入引导 (任一壳) ════════\n"
            "若壳里还没有源管家站点, 把下面 JSON 另存为\n"
            "/sdcard/源管家/引导.json (含 osc 系与星河两种风格的源管家站点),\n"
            "再把壳的接口地址指向它:\n"
            "  影视仓/AVBox: clan://localhost/源管家/引导.json\n"
            "  星河:   file://源管家/引导.json\n"
            "{guide}\n\n"
            "════════ 说明 ════════\n"
            "- 影视仓 (com.hlyt.gamehlythz.yscsp) / AVBox (com.github.avbox.osc):\n"
            "  同为 TVBox osc 内核, 站点 api 用 clan://localhost/\n"
            "  壳配置解析层自动转 http://127.0.0.1:<动态端口>/file/ 下载本地文件,\n"
            "  端口自适应 (9978 起被占 +1), 无需关心端口。\n"
            "- 星河 (xinghe.tv FongMi): 站点 api 用 file://<存储根相对路径>\n"
            "  解析时 UrlUtil.convert 自动转 http://127.0.0.1:<动态端口>/file/,\n"
            "  端口自适应指向星河自己的内置文件服务 (配置加载前必启动)。\n"
            "- 仅导出 PY 源 (三壳 python 引擎只认 http 下载); JS 引擎不通用, 跳过。\n"
            "- 爬虫有增删时本管家扫描自动重建三份订阅; 壳内点配置刷新或重启生效。\n"
            "- 这三个 json 是自动产物, 手动改动会被下次扫描覆盖。"
        ).format(head=head, ysc_uri=ysc_uri, ysc_short=ysc_short,
                 av_uri=av_uri, av_short=av_short,
                 xh_uri=xh_uri, xh_short=xh_short, guide=guide_json,
                 yc=ysc_count, ac=av_count, xc=xh_count)
        err = ysc_err or av_err or xh_err
        if err:
            content = "❌ {}\n{}".format(err, content)
        remarks = "影视仓 {} 站 · AVBox {} 站 · 星河 {} 站".format(
            ysc_count, av_count, xh_count)
        return {
            "vod_id": self.EXPORT_HOST_ID,
            "vod_name": "📥 影视仓/AVBox/星河订阅",
            "vod_pic": self._pic_url("py"),
            "vod_remarks": remarks,
            "vod_content": content,
        }

    def _export_tvbox_config(self, force=False):
        """生成影视壳 (FongMi/TVBox 系) 点播订阅。
        - 仅导出 PY 源: 影视壳内置 Chaquopy Python 引擎, 与本管家 py 协议同源,
          已实测 com.fongmi.android.tv 5.6.0 可直接加载;
          JS 引擎各壳不通用 (本壳 drpy2 / 影视壳 cat.js), 不导出。
        - api 用绝对 file:/// URI (影视壳只识别 file/http/assets 等协议,
          裸 /sdcard 路径会被当作网络地址而读取失败)。
        - 同时写主文件与存储根快捷副本 (TV 输入框不便输入中文)。
        force=False 时仅在任一文件已存在的情况下静默重建 (扫描联动),
        返回 (主路径, 站点数, 错误信息)。"""
        paths = self._tvbox_config_paths()
        existed = any(os.path.isfile(p) for p in paths)
        if not force and not existed:
            return paths[0], 0, ""
        try:
            sites = []
            for src in self.sources:
                if src.get("type") != "PY":
                    continue
                sites.append({
                    "key": src["id"],
                    "name": src["name"] + self.AUTO_NOTE,
                    "type": 3,
                    "api": self._abs_file_url(src["path"]),
                    "searchable": 1,
                    "quickSearch": 1,
                })
            payload = {"sites": sites}
            for path in paths:
                self._atomic_write(path, payload)
            return paths[0], len(sites), ""
        except Exception as exc:
            return paths[0], 0, "订阅生成失败: {}".format(exc)

    def _tvbox_export_detail(self, path, count, error):
        uri = self._abs_file_url(path)
        shortcut_uri = "file:///sdcard/" + self.TVBOX_CONFIG_ROOT_NAME
        if error:
            content = "❌ {}\n目标文件: {}".format(error, uri)
            remarks = "生成失败"
        elif count == 0:
            content = (
                "订阅文件已生成, 但当前没有可导出的 PY 源。\n\n"
                "请把 .py 爬虫放入:\n  {py}\n\n"
                "放好后重新进入本管家自动扫描, 再点本卡更新订阅。\n"
                "JS 爬虫因各影视壳引擎不通用 (本壳 drpy2 / 影视壳 cat.js), 不会导出。"
            ).format(py=PY_DIR)
            remarks = "0 个 PY 源"
        else:
            content = (
                "✅ 影视壳订阅已生成, 共 {count} 个 PY 源\n"
                "推荐导入地址 (纯英文, TV 上直接输入):\n  {shortcut}\n"
                "另一份存档: {uri}\n\n"
                "导入方法 (以「影视」FongMi/TV 版为例, 包名 com.fongmi.android.tv):\n"
                "  1. 打开影视壳 → 设置(齿轮) → 点播 → 新增点播\n"
                "  2. 输入框填写上面的推荐地址\n"
                "     (或点「选择」按钮, 浏览到 源管家/{fname} 文件)\n"
                "  3. 确定后回首页, 站点分类与影片即出现\n\n"
                "注意事项:\n"
                "- 地址必须带 file:// 前缀; 裸 /sdcard 路径会被当成网络地址, 读取静默失败。\n"
                "- 本管家还会同步维护 TV/CustomCsp/registry.json, 读取该注册表的影视壳\n"
                "  在配好一次点播订阅后, 源增删会自动合并, 无需重复导入。\n"
                "- 爬虫有增删时, 本管家自动扫描会同步更新订阅;\n"
                "  在影视壳点播行点刷新按钮或重启影视壳即可生效。\n"
                "- 仅导出 PY 源; JS 引擎各壳不通用, 已跳过。\n"
                "- 列表/详情能否正常取决于爬虫本身; 播放出画取决于爬虫返回的地址是否真实可播。\n\n"
                "实测环境: 影视 5.6.0 (arm64) + 模拟器, 首页分类、影片列表、详情线路均正常。"
            ).format(count=count, shortcut=shortcut_uri, uri=uri, fname=self.TVBOX_CONFIG_NAME)
            remarks = "{} 个 PY 源已就绪".format(count)
        return {
            "vod_id": self.EXPORT_TV_ID,
            "vod_name": "📥 导出影视壳配置",
            "vod_pic": self._pic_url("py"),
            "vod_remarks": remarks,
            "vod_content": content,
        }

    def _clear_generated(self):
        try:
            registry = self._load_registry()
            kept = [i for i in registry["items"] if not self._is_generated_item(i)]
            removed = len(registry["items"]) - len(kept)
            registry["items"] = kept
            if str(registry.get("homeKey", "")).startswith(self.GENERATED_PREFIX):
                registry["homeKey"] = ""
            self._atomic_write(self.registry_path, registry)
            # 同步清理站点列表里的自动项
            env = self._app_env()
            if env:
                for p, _ in self._discover_targets(env):
                    try:
                        with open(p, "rb") as fp:
                            data = json.loads(fp.read().decode("utf-8"))
                        lst, _f = self._find_site_list(data)
                        if lst is None:
                            continue
                        before = len(lst)
                        lst[:] = [i for i in lst if not (
                            isinstance(i, dict)
                            and str(i.get("key") or "").startswith(self.GENERATED_PREFIX))]
                        if len(lst) != before:
                            self._atomic_write(p, data)
                    except Exception:
                        pass
                # 清理 SharedPreferences 里的自动项
                for k, data, _old in self._sp_site_stores():
                    try:
                        lst, _f = self._find_site_list(data)
                        if lst is None:
                            continue
                        before = len(lst)
                        lst[:] = [i for i in lst if not (
                            isinstance(i, dict)
                            and str(i.get("key") or "").startswith(self.GENERATED_PREFIX))]
                        if len(lst) != before:
                            self._sp_put(k, json.dumps(data, ensure_ascii=False))
                    except Exception:
                        pass
                # 清理 Hive 站源帧里的自动项 (PeekPro UI 站源列表的真实存储)
                try:
                    if self._clear_hive_autos():
                        self.hive_changed = True
                        type(self)._refresh_pending = True
                except Exception:
                    pass
                # 清理 JS 内部副本与账本
                try:
                    self._clear_js_copies()
                except Exception:
                    pass
            # 同步删除导出的影视壳订阅 (纯自动产物, 避免影视壳刷新后又加载回源)
            try:
                for tvbox_path in self._tvbox_config_paths():
                    if os.path.isfile(tvbox_path):
                        os.remove(tvbox_path)
            except Exception:
                pass
            # v8: 同步删除影视仓/AVBox/星河订阅 (纯自动产物)
            try:
                for host_path in [p for pair in self._host_config_paths()
                                  for p in pair]:
                    if os.path.isfile(host_path):
                        os.remove(host_path)
            except Exception:
                pass
            self.sources = []
            self.generated_sites = 0
            self.manual_sites = len(kept)
            self.write_state = "已清除 {} 个自动站点".format(removed)
            if self.hive_changed and not self.error:
                # 站源已变更 -> 自动重启刷新 UI
                self._schedule_self_restart(0, manual=True)
        except Exception as exc:
            self.error = "清除失败: {}".format(exc)
            self.write_state = "清除失败"

    def _discover_targets(self, env):
        """扫描配置目录, 返回 [(路径, 是否当前配置)] 候选"""
        roots = []
        if env.get("config_dir") and os.path.isdir(env["config_dir"]):
            roots.append(env["config_dir"])
        app_dir = self._app_files_dir()
        if app_dir and os.path.isdir(app_dir):
            roots.append(app_dir)
        for r in self.SYNC_SEARCH_ROOTS:
            if os.path.isdir(r) and r not in roots:
                roots.append(r)
        targets, seen = [], set()
        for root in roots:
            for dirpath, dirnames, filenames in os.walk(root):
                if os.path.relpath(dirpath, root).count(os.sep) >= self.SYNC_MAX_DEPTH:
                    dirnames[:] = []
                for fn in filenames:
                    if not fn.lower().endswith(".json") or fn.endswith(".bak"):
                        continue
                    if len(targets) >= 6 or len(seen) >= self.SYNC_MAX_FILES:
                        break
                    p = os.path.join(dirpath, fn)
                    rp = os.path.realpath(p)
                    if rp in seen:
                        continue
                    seen.add(rp)
                    try:
                        with open(p, "rb") as fp:
                            data = json.loads(fp.read().decode("utf-8"))
                    except Exception:
                        continue
                    lst, _field = self._find_site_list(data)
                    if lst is None:
                        continue
                    has_ours = bool(env.get("our_key")) and any(
                        str(i.get("key") or "") == env["our_key"] for i in lst if isinstance(i, dict))
                    hint = any(t in fn.lower() for t in ("source", "site", "config", "local", "script"))
                    if has_ours or hint:
                        targets.append((p, has_ours))
        return targets

    def _atomic_write(self, path, data):
        directory = os.path.dirname(path)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        tmp = path + ".tmp"
        with open(tmp, "wb") as fp:
            fp.write(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))
            fp.flush()
            try:
                os.fsync(fp.fileno())
            except Exception:
                pass
        if os.path.isfile(path):
            try:
                os.remove(path)
            except Exception:
                pass
        os.rename(tmp, path)

    # ==================== 工具 ====================

    def _file_url(self, path):
        absolute = os.path.realpath(os.path.abspath(path))
        storage_root = os.path.realpath(os.path.abspath(STORAGE_ROOT))
        try:
            relative = os.path.relpath(absolute, storage_root).replace(os.sep, "/")
        except Exception:
            relative = ""
        if relative and relative != ".." and not relative.startswith("../"):
            return "file://" + relative.lstrip("/")
        return "file://" + absolute

    def _runtime_reference(self, reference):
        value = str(reference or "").strip()
        lower = value.lower()
        if lower.startswith(("http://", "https://", "file://", "assets://")) or value.startswith("csp_"):
            return value
        if os.path.isabs(value):
            return self._file_url(value)
        return self._file_url(os.path.join(LOCAL_BASE_DIR, value.lstrip("./")))

    def _read_head(self, path):
        try:
            with open(path, "rb") as fp:
                raw = fp.read(self.HEAD_READ_LIMIT)
            return raw.decode("utf-8", errors="ignore")
        except Exception:
            return ""
