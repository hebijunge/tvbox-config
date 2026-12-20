# -*- coding: utf-8 -*-

import base64
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote

import requests
from base.spider import Spider

class Spider(Spider):
    def init(self, extend=""):
        self.dynew_url = "https://test-1322954197.cos.ap-chongqing.myqcloud.com/dynew.json"
        self.api_txt_url = "https://ning88.oss-cn-qingdao.aliyuncs.com/api.txt"
        self.api = self.detail_api = self.parse_config = ""
        self.parsers = {}
        self.parser_pool = []
        self.salt = "yingyuege666"
        self.headers = {"Accept-Encoding": "gzip"}
        self.parse_headers = {"User-Agent": "Dart/3.1 (dart:io)", "Accept-Encoding": "gzip", "Accept": "*/*"}
        self.play_headers = {"User-Agent": "Dart/3.1 (dart:io)"}
        for item in requests.get(self.dynew_url, headers=self.parse_headers, timeout=10).json().get("apiyuan") or []:
            if isinstance(item, dict) and item.get("name") == "官链|Mac":
                self.api = str(item.get("searchurl") or "").split("?", 1)[0]
                self.detail_api = str(item.get("detailurl") or "")
                self.headers["User-Agent"] = str(item.get("searchua") or "")
                break
        base = requests.get(self.api_txt_url, headers=self.parse_headers, timeout=10).text.strip()
        self.parse_config = base64.b64decode(base).decode("utf-8").rstrip("/") + "/api.php?id=jiexinew"

    def _get(self, url):
        try:
            response = requests.get(url, headers=self.headers, timeout=25)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError):
            return {}

    @staticmethod
    def _vod(vod):
        return {
            "vod_id": str(vod.get("vod_id") or ""),
            "vod_name": vod.get("vod_name") or "",
            "vod_pic": vod.get("vod_pic") or "",
            "vod_remarks": vod.get("vod_remarks") or "",
        }

    def _items(self, data):
        return [self._vod(v) for v in data.get("list") or [] if isinstance(v, dict) and v.get("vod_id")]

    def _result(self, data, page):
        items = self._items(data)
        return {
            "page": int(data.get("page") or page),
            "pagecount": int(data.get("pagecount") or page),
            "limit": int(data.get("limit") or len(items) or 40),
            "total": int(data.get("total") or len(items)),
            "list": items,
        }

    def homeContent(self, filter):
        classes = [
            {"type_id": str(c["type_id"]), "type_name": c["type_name"]}
            for c in self._get(self.api + "?ac=list&pg=1").get("class") or []
            if c.get("type_id") and c.get("type_name")
        ]
        return {"class": classes, "list": self._items(self._get(self.api + "?ac=detail&pg=1")), "filters": {}}

    def homeVideoContent(self):
        return {"list": self._items(self._get(self.api + "?ac=detail&pg=1"))}

    def categoryContent(self, tid, pg, filter, extend):
        page = max(1, int(pg or 1))
        data = self._get(self.api + "?ac=detail&t=" + quote(str(tid), safe="") + "&pg=" + str(page))
        return self._result(data, page)

    def detailContent(self, ids):
        ids = [str(i).strip() for i in ids if str(i).strip()]
        if not ids:
            return {"list": []}
        result = []
        for vod in self._get(self.detail_api + quote(",".join(ids), safe=",")).get("list") or []:
            if not isinstance(vod, dict) or not vod.get("vod_id"):
                continue
            item = self._vod(vod)
            item.update({k: (str(vod.get(k) or "") if k == "vod_year" else vod.get(k) or "") for k in (
                "type_name", "vod_year", "vod_area", "vod_lang", "vod_actor",
                "vod_director", "vod_content", "vod_play_from", "vod_play_url",
            )})
            result.append(item)
        return {"list": result}

    def searchContent(self, key, quick, pg="1"):
        page = max(1, int(pg or 1))
        key = str(key).strip()
        if not key:
            return self._result({}, page)
        url = self.api + "?ac=detail&wd=" + quote(key, safe="")
        if page > 1:
            url += "&pg=" + str(page)
        return self._result(self._get(url), page)

    def _load_parsers(self):
        try:
            response = requests.get(self.parse_config, headers=self.parse_headers, timeout=25)
            response.raise_for_status()
        except requests.RequestException:
            return
        text = response.text.strip()
        try:
            data = json.loads(text)
        except ValueError:
            try:
                data = json.loads(base64.b64decode(text).decode("utf-8"))
            except ValueError:
                return
        if not isinstance(data, list):
            return
        for item in data:
            if not isinstance(item, dict):
                continue
            urls = [u for u in (item.get("parse"), item.get("parse2"))
                    if isinstance(u, str) and u.startswith(("http://", "https://"))]
            name = item.get("name")
            if not (name and urls):
                continue
            line = self.parsers.setdefault(str(name), [])
            for url in urls:
                if url not in line:
                    line.append(url)
                if url not in self.parser_pool:
                    self.parser_pool.append(url)

    def _request_parse(self, parse_api, play_url):
        token = hashlib.md5((play_url + self.salt).encode("utf-8")).hexdigest()
        try:
            data = requests.get(parse_api + quote(play_url, safe=":/?&=%") + "&token=" + token,
                                headers=self.parse_headers, timeout=25).json()
            if isinstance(data, dict) and data.get("code") == 200:
                return data.get("url") or ""
        except (requests.RequestException, ValueError):
            pass
        return ""

    def _parse_url(self, flag, play_url):
        if not self.parsers:
            self._load_parsers()
        parsers = self.parsers.get(flag) or self.parser_pool
        if not parsers:
            return ""
        executor = ThreadPoolExecutor(max_workers=len(parsers))
        futures = [executor.submit(self._request_parse, p, play_url) for p in parsers]
        try:
            for future in as_completed(futures):
                url = future.result()
                if url and url != play_url:
                    for pending in futures:
                        pending.cancel()
                    return url
        finally:
            executor.shutdown(wait=False)
        return ""

    def playerContent(self, flag, id, vipFlags):
        play_url = str(id).strip()
        if play_url and not re.search(r"\.(?:m3u8|mp4)(?:$|[?#])", play_url, re.I):
            play_url = self._parse_url(flag, play_url)
        return {
            "parse": 0,
            "url": play_url,
            "header": json.dumps(self.play_headers, ensure_ascii=False),
        }
