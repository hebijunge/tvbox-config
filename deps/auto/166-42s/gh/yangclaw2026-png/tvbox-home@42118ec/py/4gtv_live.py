# -*- coding: utf-8 -*-
# py_4gtv8 — 台湾 4GTV 官方 API 直播(自刷新token)
# 只收录从大陆网络实测可解析可播放的频道(2026-12-15验证)
import base64
import datetime
import hashlib
import json
import ssl
import urllib.request

try:
    from base.spider import Spider
except Exception:
    class Spider:
        def __init__(self):
            pass


class Spider(Spider):
    API = 'https://api2.4gtv.tv/TV/GetChannelUrl'
    KEY = '7F3DD6981A72707B12A8C0CC80A3C96B75B9057AD55F1AE1'
    UA = 'Dalvik/2.1.0 (Linux; U; Android 13; Android TV Build/TP1A.220624.014)'

    # (fnID, asset, 名称, 分组)
    CHANNELS = [
        (31, 'litv-ftv13',    '民视新闻台',   '新闻'),
        (462, '4gtv-live157', '半岛国际新闻', '新闻'),
        (3,   '4gtv-4gtv002', '民视',        '民视系列'),
        (2,   '4gtv-4gtv001', '民视台湾台',   '民视系列'),
        (1,   '4gtv-4gtv003', '民视第一台',   '民视系列'),
        (16,  '4gtv-4gtv004', '民视综艺台',   '民视系列'),
        (61,  'litv-ftv07',   '民视旅游台',   '民视系列'),
        (24,  'litv-ftv09',   '民视影剧台',   '民视系列'),
        (476, 'fast-live199', 'TVBS综艺台',  'TVBS系列'),
        (477, 'fast-live200', 'TVBS台剧台',  'TVBS系列'),
    ]
    # 三立iNEWS走yiwo中继(大陆可达,已实测)
    YIWO = 'http://live.yiwo.uk:50002/index.m3u8?pid=iNEWS&sd=1080&proxy=true&token=yiwo'

    def getName(self):
        return 'py_4gtv8'

    def init(self, extend=''):
        return None

    def destroy(self):
        pass

    def isVideoFormat(self, url):
        return True

    def manualVideoCheck(self):
        return False

    def _auth(self):
        day = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d')
        raw = (day + self.KEY).encode('utf-8')
        return base64.b64encode(hashlib.sha512(raw).digest()).decode('ascii')

    def _resolve(self, cid, asset):
        payload = {'fnCHANNEL_ID': int(cid), 'fsASSET_ID': asset,
                    'fsDEVICE_TYPE': 'tv', 'clsAPP_IDENTITY_VALIDATE_ARUS': {'fsVALUE': ''}}
        headers = {'Host': 'api2.4gtv.tv', 'User-Agent': self.UA, 'fsDEVICE': 'TV',
                   'fsVERSION': '1.5.4', '4GTV_AUTH': self._auth(),
                   'Content-Type': 'application/json'}
        ctx = ssl._create_unverified_context()
        req = urllib.request.Request(self.API, data=json.dumps(payload).encode(),
                                      headers=headers, method='POST')
        j = json.loads(urllib.request.urlopen(req, context=ctx, timeout=15).read())
        urls = (j.get('Data') or {}).get('flstURLs') or []
        for u in urls:
            if isinstance(u, str) and ('hinet' in u or 'mozai' in u):
                return u
        return urls[0] if urls else ''

    def _vod(self, idx, name, group):
        return {'vod_id': str(idx), 'vod_name': name,
                'vod_pic': '', 'vod_remarks': group}

    def homeContent(self, filter):
        groups = []
        for _, _, _, g in self.CHANNELS:
            if g not in groups:
                groups.append(g)
        return {'class': [{'type_name': g, 'type_id': g} for g in groups]}

    def categoryContent(self, tid, pg, filter, extend):
        rows = [c for c in self.CHANNELS if c[3] == str(tid)]
        out = [self._vod(i + 1, c[2], c[3]) for i, c in enumerate(rows)]
        if str(tid) == '新闻':
            out.append({'vod_id': 'iNEWS', 'vod_name': '三立新闻iNEWS',
                        'vod_pic': '', 'vod_remarks': '新闻'})
        return {'list': out, 'page': 1, 'pagecount': 1,
                'limit': len(out), 'total': len(out)}

    def homeVideoContent(self):
        return {'list': [self._vod(i + 1, c[2], c[3]) for i, c in enumerate(self.CHANNELS)]}

    def searchContent(self, key, quick, pg='1'):
        wd = str(key or '').strip()
        rows = [c for c in self.CHANNELS if wd and wd in c[2]]
        return {'list': [self._vod(i + 1, c[2], c[3]) for i, c in enumerate(rows)],
                'page': 1, 'pagecount': 1, 'limit': len(rows), 'total': len(rows)}

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, list) else ids)
        rows = self.CHANNELS + [('iNEWS', '', '三立新闻iNEWS', '新闻')]
        ch = None
        try:
            ch = rows[int(vid) - 1]
        except Exception:
            ch = None
        name = ch[2] if ch else '4GTV直播'
        return {'list': [{'vod_id': vid, 'vod_name': name, 'vod_pic': '',
                          'vod_remarks': '直播',
                          'vod_content': '4GTV台湾直播',
                          'vod_play_from': '4gtv',
                          'vod_play_url': '直播$' + vid}]}

    def playerContent(self, flag, id, vipFlags):
        vid = str(id or '')
        header = {'User-Agent': self.UA, 'Referer': 'https://www.4gtv.tv/'}
        if vid == 'iNEWS':
            return {'parse': 0, 'jx': 0, 'url': self.YIWO, 'header': header}
        try:
            idx = int(vid) - 1
            cid, asset, name, _ = self.CHANNELS[idx]
        except Exception:
            return {'parse': 0, 'jx': 0, 'url': ''}
        try:
            url = self._resolve(cid, asset)
        except Exception:
            url = ''
        return {'parse': 0, 'jx': 0, 'url': url, 'header': header if url else {}}
