# Beeg FongMi 爬虫 v1.1.0（Kavi，2026-12-03）
import re
import json

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

SITE_URL = "https://beeg.com"
STORE_HOST = "https://store.externulls.com"
THUMBS_HOST = "https://thumbs.externulls.com"
VIDEO_HOST = "https://video.beeg.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
PAGE_SIZE = 48
MAX_PAGE = 101
TIMEOUT_MS = 8000
BRAND = "影视"
BRAND_ACTOR = "TG群: @channel"
BRAND_DIRECTOR = "影视"
PLAY_FROM = "默认线路"

CATS = [
    ("index", "推荐"),
    ("comatozze", "科马托泽"),
    ("sweetiefox", "斯维蒂·福克斯"),
    ("dianarider", "黛安娜·莱德"),
    ("candylove", "坎迪·洛夫"),
    ("evaelfie", "伊娃·艾尔菲"),
    ("juliejess", "朱莉·杰斯"),
    ("anastangel", "安娜斯塔·安吉尔"),
    ("annywalker", "安妮·沃克"),
    ("lanarhoades", "拉娜·罗兹"),
    ("ruthlee", "露丝·李"),
    ("shinaryen", "希娜·严"),
    ("jennykitty", "珍妮·基蒂"),
    ("angelx", "天使X"),
    ("fantasybabe", "幻想宝贝"),
    ("syndicete", "辛迪塞特"),
    ("miu", "美优"),
    ("emiliabunny", "艾米莉亚·邦尼"),
    ("404hotfound", "404热辣"),
    ("gattouz0", "加图佐"),
    ("hottiestwo", "辣妹二人组"),
    ("sybil", "西比尔"),
    ("pinkloving", "粉红恋人"),
    ("abelladanger", "阿贝拉·丹杰"),
    ("rileyreid", "莱利·瑞德"),
    ("martinpaola", "马丁与宝拉"),
    ("lilkarina", "小卡琳娜"),
    ("emilywillis", "艾米莉·威利斯"),
    ("reislin", "蕾丝琳"),
    ("angelawhite", "安吉拉·怀特"),
    ("bonnieblaze", "邦妮·布雷兹"),
    ("brattysis", "淘气继妹"),
    ("wowgirls", "哇哦女孩"),
    ("nubilesporn", "嫩模"),
    ("adulttime", "成人时代"),
    ("ultrafilms", "超级影业"),
    ("familyxxx", "家庭禁忌"),
    ("blacked", "黑白配"),
    ("familystrokes", "家庭抚摸"),
    ("letsdoeit", "就这么干"),
    ("vixenplus", "妖精"),
    ("newsensations", "新感觉"),
    ("nubilefilms", "少女电影"),
    ("stepsiblingscaught", "继兄妹被抓"),
    ("tiny4k", "娇小4K"),
    ("momsteachsex", "妈妈教性爱"),
    ("anal", "肛交"),
    ("japanese", "日本"),
    ("bigtits", "巨乳"),
    ("teengirl", "少女"),
    ("bigass", "翘臀"),
    ("aigenerated", "AI生成"),
    ("creampie", "内射"),
    ("mom", "妈妈"),
    ("pov", "第一视角"),
    ("lesbian", "女同"),
    ("russian", "俄罗斯"),
    ("younggirl", "年轻女孩"),
    ("squirting", "潮吹"),
    ("milf", "熟女"),
    ("blowjob", "口交"),
]
NAME_ZH = dict(CATS)


def _brand_block():
    lines = [
        "影视官方交流群：@channel",
        "当前主站：" + SITE_URL,
        "".join("━" for _ in range(28)),
        "".join("━" for _ in range(7)),
    ]
    return "\n".join(lines)


class Spider(BaseSpider):
    def init(self, extend=""):
        return None

    def _fetch(self, url):
        headers = {
            "User-Agent": UA,
        }
        last = None
        for attempt in range(3):
            try:
                response = self.net.req(
                    url,
                    {
                        "headers": headers,
                        "timeout": TIMEOUT_MS,
                        "buffer": 3,
                    },
                )
            except Exception as exc:
                last = exc
                if attempt < 2:
                    self.net.sleep(500)
                continue
            if response.get("error"):
                last = RuntimeError(str(response.get("error")))
                if attempt < 2:
                    self.net.sleep(500)
                continue
            raw = response.get("content", b"")
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            return int(response.get("code", 0)), bytes(raw)
        raise last

    def _get_json(self, url):
        status, body = self._fetch(url)
        if status != 200:
            raise Exception("HTTP %s %s" % (status, url))
        return json.loads(body.decode("utf-8"))

    def _fmt_duration(self, sec):
        try:
            sec = int(sec)
        except Exception:
            sec = 0
        h = sec // 3600
        m = (sec % 3600) // 60
        s = sec % 60
        if h > 0:
            return "%d:%02d:%02d" % (h, m, s)
        return "%d:%02d" % (m, s)

    @staticmethod
    def _safe_label(value):
        return str(value or "").replace("$", "＄").replace("#", "＃").strip()

    def _poster_url(self, file, facts):
        if not facts or not facts.get("fc_thumbs"):
            return ""
        w = file.get("fl_width")
        h = file.get("fl_height")
        if not w or not h:
            return ""
        offs = facts["fc_thumbs"]
        mid = offs[len(offs) // 2]
        ph = round(480 * h / w)
        if not ph or ph < 1:
            ph = 270
        return "%s/videos/%s/%s.webp?size=480x%s" % (
            THUMBS_HOST,
            file["id"],
            mid,
            ph,
        )

    def _ratio(self, file):
        w = file.get("fl_width")
        h = file.get("fl_height")
        if not w or not h:
            return 1.78
        return round(w / h, 2)

    def _title(self, file):
        for row in file.get("data") or []:
            if row and row.get("cd_column") == "sf_name":
                return (row.get("cd_value") or "").strip()
        return ""

    def _remarks(self, file, facts):
        disp = file.get("_display_on_thumb") or ""
        meta = (disp + " " if disp else "") + self._fmt_duration(
            file.get("fl_duration") or 0
        )
        meta = re.sub(r"[\r\n\t]+", " ", str(meta)).strip()
        if meta:
            return "%s | %s" % (BRAND, meta)
        return BRAND

    def _card(self, item):
        if not item or not item.get("file"):
            return None
        file = item["file"]
        facts = None
        fl = item.get("fc_facts") or []
        if fl:
            facts = fl[0]
        title = self._title(file)
        if not title:
            return None
        card = {
            "vod_id": "vod/" + str(file["id"]),
            "vod_name": title,
            "vod_pic": self._poster_url(file, facts),
            "vod_remarks": self._remarks(file, facts),
            "style": {
                "type": "rect",
                "ratio": self._ratio(file),
            },
        }
        return card

    def _feed(self, slug, page):
        offset = (page - 1) * PAGE_SIZE
        url = "%s/tag/videos/%s?limit=%s&offset=%s" % (
            STORE_HOST,
            slug,
            PAGE_SIZE,
            offset,
        )
        data = self._get_json(url)
        items = []
        if isinstance(data, list):
            for it in data:
                card = self._card(it)
                if card:
                    items.append(card)
        return items

    def _page(self, items, page):
        if not items:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": PAGE_SIZE,
                "total": 0,
            }
        if len(items) >= PAGE_SIZE:
            pagecount = page + 1
        else:
            pagecount = page
        return {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": PAGE_SIZE,
            "total": 0,
        }

    def _page_num(self, pg):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        return page

    def homeContent(self, filter):
        classes = []
        for slug, name in CATS:
            classes.append(
                {
                    "type_id": slug,
                    "type_name": name,
                }
            )
        return {"class": classes}

    def homeVideoContent(self):
        try:
            items = self._feed("index", 1)
        except Exception as exc:
            return {
                "list": [],
                "msg": "首页读取失败：%s" % exc,
            }
        return {"list": items}

    def categoryContent(self, tid, pg, filter, extend):
        page = self._page_num(pg)
        if page > MAX_PAGE:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": PAGE_SIZE,
                "total": 0,
            }
        try:
            items = self._feed(tid, page)
        except Exception as exc:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": PAGE_SIZE,
                "total": 0,
                "msg": "分类读取失败：%s" % exc,
            }
        return self._page(items, page)

    def searchContent(self, key, quick, pg="1"):
        page = self._page_num(pg)
        return {
            "list": [],
            "page": page,
            "pagecount": 1,
            "limit": PAGE_SIZE,
            "total": 0,
        }

    def _detail(self, video_id):
        ident = str(video_id or "").replace("vod/", "", 1)
        if not ident or not ident.isdigit():
            return {
                "list": [],
                "msg": "未找到该影片",
            }
        url = "%s/facts/file/%s" % (STORE_HOST, ident)
        status, body = self._fetch(url)
        if status in (400, 404):
            return {
                "list": [],
                "msg": "未找到该影片",
            }
        if status != 200:
            raise Exception("HTTP %s %s" % (status, url))
        det = json.loads(body.decode("utf-8"))
        file = det.get("file") or {}
        facts = None
        fl = det.get("fc_facts") or []
        if fl:
            facts = fl[0]
        card = self._card(det)
        if not card:
            return {
                "list": [],
                "msg": "未找到该影片",
            }
        tags = det.get("tags") or []
        genres = []
        actors = []
        for t in tags:
            name = (t.get("tg_name") or "").replace("{", "").replace("}", "").strip()
            if not name:
                continue
            slug = (t.get("tg_slug") or "").lower()
            zh = NAME_ZH.get(slug) or name
            if zh not in genres:
                genres.append(zh)
            if t.get("is_person") and zh not in actors:
                actors.append(zh)
        poster = self._poster_url(file, facts)
        title = self._title(file)
        content = _brand_block() + "\n" + "\n".join(
            [
                "标题：" + title,
                "分类：" + "、".join(genres),
                "片源：beeg.com",
                "编号：" + str(file.get("id", ident)),
            ]
        )
        if actors:
            actor = "、".join(actors) + " " + BRAND_ACTOR
        else:
            actor = BRAND_ACTOR
        card.update(
            {
                "vod_pic": poster,
                "vod_bg": poster,
                "vod_background": poster,
                "vod_banner": poster,
                "type_name": "、".join(genres),
                "vod_director": BRAND_DIRECTOR,
                "vod_actor": actor,
                "vod_content": content,
                "vod_play_from": PLAY_FROM,
                "vod_play_url": "%s$%s"
                % (
                    self._safe_label("正片"),
                    str(file.get("id", ident)),
                ),
            }
        )
        return {"list": [card]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        try:
            responses = [self._detail(video_id) for video_id in ids]
        except Exception as exc:
            return {
                "list": [],
                "msg": str(exc) or "详情读取失败",
            }
        for response in responses:
            if not response.get("list"):
                return {
                    "list": [],
                    "msg": response.get("msg") or "未找到该影片",
                }
        merged = []
        for response in responses:
            for item in response["list"]:
                merged.append(item)
        return {"list": merged}

    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        fid = str(id or "").strip()
        if not fid:
            return {
                "parse": 0,
                "msg": "无效的播放标识",
            }
        try:
            status, body = self._fetch("%s/video/play_url/%s" % (STORE_HOST, fid))
        except Exception:
            return {
                "parse": 0,
                "msg": "播放解析失败：网络错误",
            }
        if status != 200:
            return {
                "parse": 0,
                "msg": "播放解析失败：HTTP %s" % status,
            }
        path = body.decode("utf-8").strip()
        if not path:
            return {
                "parse": 0,
                "msg": "播放解析失败：空播放地址",
            }
        url = VIDEO_HOST + "/" + path
        title = ""
        poster = ""
        try:
            det = self._get_json("%s/facts/file/%s" % (STORE_HOST, fid))
            file = det.get("file") or {}
            facts = None
            fl = det.get("fc_facts") or []
            if fl:
                facts = fl[0]
            title = self._title(file)
            poster = self._poster_url(file, facts)
        except Exception:
            pass
        desc = "%s・%s" % (title, "正片") if title else "正片"
        result = {
            "parse": 0,
            "url": url,
            "header": {
                "User-Agent": UA,
                "Referer": SITE_URL + "/-0" + fid,
            },
            "artwork": poster,
            "desc": desc,
        }
        if ".m3u8" not in url.lower() and ".mp4" not in url.lower():
            result["format"] = "hls"
        return result

    def action(self, action):
        return {"msg": "Beeg"}

    def liveContent(self, url=""):
        return "[]"

    def proxy(self, params):
        return [
            404,
            "text/plain",
            "",
            {},
        ]

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        low = str(url or "").lower()
        for suf in (".m3u8", ".mpd", ".mp4", ".mkv", ".flv", ".mp3", ".m4a", ".aac"):
            if suf in low:
                return True
        return False

    def destroy(self):
        return None

