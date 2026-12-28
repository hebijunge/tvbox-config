# -*- coding: utf-8 -*-
"""lenient_config.py — TVBox 上游宽松 JSON 解析兜底（stdlib only）。

严格 json.loads 与 strict=False 都失败时才调用；处理社区上游常见的非标准写法：
  - UTF-8 BOM / 前导空白 / 注释（`//`、`/* */`，不误伤字符串内双斜杠）
  - 尾随逗号
  - 单引号字符串
  - 裸 key（`key:` / `name:` 等无引号键名）
  - 截断/尾部残字（定位最后一个完整 `}` 或 `]`）

不解码混淆壳（见 config_decode.py），不改写 URL、不删 emoji、不排序；
解析出的对象仍须过 fetch_merge 既有的最小字节/站点数/成人门禁。
"""
import json
import re

_JSON_KEYS = (
    "key", "name", "type", "api", "ext", "jar", "spider", "searchable",
    "quickSearch", "filterable", "changeable", "group", "url", "urls",
    "sourceName", "sourceUrl", "storeHouse", "sites", "lives", "parses",
    "categories", "headers", "play", "from", "to", "id", "msg", "code",
)
_BARE_KEY_RE = re.compile(r"(?<=[{,])\s*([A-Za-z_][A-Za-z0-9_]*)\s*:")


def strip_comments(text):
    """去 BOM、行注释与块注释，状态机保护字符串内的 `//` 与 `/*`。"""
    text = text.lstrip("\ufeff")
    out = []
    i, n = 0, len(text)
    in_str = False
    quote = ""
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == quote:
                in_str = False
            i += 1
            continue
        if c in ('"', "'"):
            in_str = True
            quote = c
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(c)
        i += 1
    cleaned = "".join(out)
    return re.sub(r",\s*([}\]])", r"\1", cleaned)


def _single_to_double(text):
    """仅把单引号字符串换成双引号；字符串内部的引号用 JSON 转义。"""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            # 双引号串原样保留（含转义）
            out.append(c)
            i += 1
            while i < n:
                ch = text[i]
                out.append(ch)
                if ch == "\\" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
                i += 1
                if ch == '"':
                    break
            continue
        if c == "'":
            out.append('"')
            i += 1
            while i < n:
                ch = text[i]
                if ch == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    if nxt == "'":
                        out.append("'")
                    else:
                        out.append("\\" + nxt)
                    i += 2
                    continue
                if ch == "'":
                    out.append('"')
                    i += 1
                    break
                if ch == '"':
                    out.append('\\"')
                else:
                    out.append(ch)
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def normalize(text):
    """把宽松 JSON 规整为标准 JSON 文本；失败抛 ValueError。"""
    if not isinstance(text, str):
        text = text.decode("utf-8", "replace")
    cleaned = strip_comments(text).strip()
    if not cleaned:
        raise ValueError("empty config")
    # 无引号 key 先补引号（不会碰已带引号的键，因为前面是 " 或 '）
    cleaned = _BARE_KEY_RE.sub(lambda m: '"%s":' % m.group(1), cleaned)
    cleaned = _single_to_double(cleaned)
    return cleaned


def loads_lenient(text):
    """宽松解析；仍失败时截断到最后一个完整闭合位置再试一次。"""
    cleaned = normalize(text)
    try:
        return json.loads(cleaned, strict=False)
    except json.JSONDecodeError:
        pass
    # 上游偶有尾随截断残字：找到顶层对象/数组的最后一个闭合括号
    best = max(cleaned.rfind("}"), cleaned.rfind("]"))
    if best > 0:
        try:
            return json.loads(cleaned[:best + 1], strict=False)
        except json.JSONDecodeError:
            pass
    raise ValueError("lenient json decode failed")
