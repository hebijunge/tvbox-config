# -*- coding: utf-8 -*-
# by @6666
# 修改说明：
# 1. 分类filter补全：硬编码JS中的付费类型/排序/年代三个筛选条件，确保所有分类筛选一致
# 2. 正片花絮分离：通过isIntact字段区分正片(isIntact=="1")和花絮(isIntact!="1")，分别放在两个播放源
# 3. 网络请求容错：self.fetch优先(壳子内置TLS指纹好)，失败用requests库兜底，兼容各种壳子环境
# 4. 全方法try-except保护 + pg类型转换 + extend类型保护，避免壳子传参差异导致崩溃
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
sys.path.append('..')
from base.spider import Spider

class Spider(Spider):

    def init(self, extend=""):
        pass

    def getName(self):
        pass

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def destroy(self):
        pass

    rhost='https://www.mgtv.com'

    host='https://pianku.api.mgtv.com'

    vhost='https://pcweb.api.mgtv.com'

    mhost='https://dc.bz.mgtv.com'

    shost='https://mobileso.bz.mgtv.com'

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; ) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.6478.61 Chrome/126.0.6478.61 Not/A)Brand/8  Safari/537.36',
        'origin': rhost,
        'referer': f'{rhost}/'
    }

    def _fetch_json(self, url, params=None):
        """统一的网络请求方法，带fallback机制
        策略: self.fetch优先(壳子内置HTTP客户端，TLS指纹好)，失败再用requests兜底
        关键: 芒果API需要带User-Agent和Referer，否则可能被风控
        兼容说明:
          - 你的壳子self.fetch正常 → 直接用self.fetch，不依赖requests
          - 别人壳子self.fetch忽略headers/异常 → fallback到requests
        """
        # 确保headers一定包含UA和Referer(防止壳子的self.fetch忽略headers)
        safe_headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; ) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.6478.61 Chrome/126.0.6478.61 Not/A)Brand/8  Safari/537.36',
            'origin': self.rhost,
            'referer': f'{self.rhost}/'
        }
        # 第一优先级: 用框架的self.fetch方法(壳子内置，TLS指纹好，不易被风控)
        try:
            if params:
                resp = self.fetch(url, params=params, headers=safe_headers)
            else:
                resp = self.fetch(url, headers=safe_headers)
            data = resp.json()
            if data:
                return data
        except:
            pass
        # 第二优先级: 用requests库兜底(当self.fetch失败/被风控时)
        try:
            import requests as req
            resp = req.get(url, params=params, headers=safe_headers, timeout=15)
            if resp.status_code == 200:
                return resp.json()
        except:
            pass
        return {}

    def homeContent(self, filter):
        result = {}
        try:
            # 分类与JS完全对齐: 电视剧/电影/综艺/动漫/纪录片/教育/少儿
            cateManual = {
                "电视剧4K": "2",
                "电影4K": "3",
                "综艺4K": "1",
                "动漫4K": "50",
                "纪录片4K": "51",
                "教育4K": "115",
                "少儿4K": "10"
            }
            classes = []
            for k in cateManual:
                classes.append({
                    'type_name': k,
                    'type_id': cateManual[k]
                })
            # filter硬编码，与JS完全一致，确保每个分类都有完整的筛选条件
            result['class'] = classes
            result['filters'] = self.getFilters()
        except:
            pass
        return result

    def getFilters(self):
        # ========== 可修改的筛选条件配置（与JS完全一致）==========
        # 付费类型筛选
        chargeInfo_filter = {
            "key": "chargeInfo",
            "name": "付费类型",
            "value": [
                {"n": "全部", "v": "all"},
                {"n": "免费", "v": "b1"},
                {"n": "vip", "v": "b2"},
                {"n": "VIP用券", "v": "b3"},
                {"n": "付费点播", "v": "b4"}
            ]
        }
        # 排序筛选
        sort_filter = {
            "key": "sort",
            "name": "排序",
            "value": [
                {"n": "最新", "v": "c1"},
                {"n": "最热", "v": "c2"},
                {"n": "知乎高分", "v": "c4"}
            ]
        }
        # 年代筛选
        year_filter = {
            "key": "year",
            "name": "年代",
            "value": [
                {"n": "全部", "v": "all"},
                {"n": "2026", "v": "2026"},
                {"n": "2025", "v": "2025"},
                {"n": "2024", "v": "2024"},
                {"n": "2023", "v": "2023"},
                {"n": "2022", "v": "2022"},
                {"n": "2021", "v": "2021"},
                {"n": "2020", "v": "2020"},
                {"n": "2019", "v": "2019"},
                {"n": "2018", "v": "2018"},
                {"n": "2017", "v": "2017"},
                {"n": "2016", "v": "2016"},
                {"n": "2015", "v": "2015"},
                {"n": "2014", "v": "2014"},
                {"n": "2013", "v": "2013"},
                {"n": "2012", "v": "2012"},
                {"n": "2011", "v": "2011"},
                {"n": "2010", "v": "2010"},
                {"n": "2009", "v": "2009"},
                {"n": "2008", "v": "2008"},
                {"n": "2007", "v": "2007"},
                {"n": "2006", "v": "2006"},
                {"n": "2005", "v": "2005"},
                {"n": "2004", "v": "2004"}
            ]
        }
        # JS中分类 1, 2, 3, 50, 51, 115 都有这三个filter，分类10(少儿)无filter
        filters = {}
        for cid in ['1', '2', '3', '50', '51', '115']:
            # 深拷贝避免引用冲突
            filters[cid] = [
                {"key": "chargeInfo", "name": "付费类型", "value": [dict(v) for v in chargeInfo_filter["value"]]},
                {"key": "sort", "name": "排序", "value": [dict(v) for v in sort_filter["value"]]},
                {"key": "year", "name": "年代", "value": [dict(v) for v in year_filter["value"]]}
            ]
        return filters

    def homeVideoContent(self):
        videoList = []
        try:
            data = self._fetch_json(f'{self.mhost}/dynamic/v1/channel/index/0/0/0/1000000/0/0/17/1354?type=17&version=5.0&t={str(int(time.time()*1000))}&_support=10000000')
            for i in data.get('data', []):
                if i.get('DSLList') and len(i['DSLList']):
                    for j in i['DSLList']:
                        if j.get('data') and j['data'].get('items') and len(j['data']['items']):
                            for k in j['data']['items']:
                                videoList.append({
                                    'vod_id': k["videoId"],
                                    'vod_name': k['videoName'],
                                    'vod_pic': k['img'],
                                    'vod_year': k.get('cornerTitle'),
                                    'vod_remarks': k.get('time') or k.get('desc'),
                                })
        except:
            pass
        return {'list': videoList}

    def categoryContent(self, tid, pg, filter, extend):
        videoList = []
        pagecount = 9999
        try:
            # TVBox传入的extend可能是None/空字符串/JSON字符串，统一处理为字典
            if not isinstance(extend, dict):
                extend = {}
            # TVBox传入的pg可能是字符串，统一转为整数
            try:
                pg = int(pg)
            except:
                pg = 1

            body={
                'allowedRC': '1',
                'platform': 'pcweb',
                'channelId': tid,
                'pn': str(pg),
                'pc': '80',
                'hudong': '1',
                '_support': '10000000',
                # 默认筛选参数（与JS一致），用户选择后extend会覆盖
                'kind': 'a1',
                'area': 'a1',
                'year': extend.get('year', 'all'),
                'sort': extend.get('sort', 'all'),
                'chargeInfo': extend.get('chargeInfo', 'all')
            }
            data = self._fetch_json(f'{self.host}/rider/list/pcweb/v3', params=body)
            for i in data.get('data', {}).get('hitDocs', []):
                videoList.append({
                    'vod_id': i["playPartId"],
                    'vod_name': i['title'],
                    'vod_pic': i['img'],
                    'vod_year': (i.get('rightCorner',{}) or {}).get('text') or i.get('year'),
                    'vod_remarks': i.get('updateInfo', '')
                })
        except:
            pass

        result = {}
        result['list'] = videoList
        result['page'] = pg if isinstance(pg, int) else 1
        result['pagecount'] = pagecount
        result['limit'] = 90
        result['total'] = 999999
        return result

    def detailContent(self, ids):
        vod = {'vod_play_from': '正片', 'vod_play_url': ''}
        try:
            vbody={'allowedRC': '1', 'vid': ids[0], 'type': 'b', '_support': '10000000'}
            vdata = self._fetch_json(f'{self.vhost}/video/info', params=vbody)
            d = vdata.get('data', {}).get('info', {}).get('detail', {})
            vod = {
                'vod_name': vdata.get('data', {}).get('info', {}).get('title', ''),
                'type_name': d.get('kind', ''),
                'vod_year': d.get('releaseTime', ''),
                'vod_area': d.get('area', ''),
                'vod_lang': d.get('language', ''),
                'vod_remarks': d.get('updateInfo', ''),
                'vod_actor': d.get('leader', ''),
                'vod_director': d.get('director', ''),
                'vod_content': d.get('story', ''),
                'vod_play_from': '正片',
                'vod_play_url': ''
            }
            # ========== 正片花絮分离逻辑 ==========
            # isIntact=="1" 为正片，其余为花絮/看点/番外等
            data, pdata, edata = self.fetch_page_data('1', ids[0], True)
            pagecount = data.get('data', {}).get('total_page') or 1
            if int(pagecount) > 1:
                pages = list(range(2, int(pagecount) + 1))
                page_results = {}
                with ThreadPoolExecutor(max_workers=10) as executor:
                    future_to_page = {
                        executor.submit(self.fetch_page_data, page, ids[0]): page
                        for page in pages
                    }
                    for future in as_completed(future_to_page):
                        page = future_to_page[future]
                        try:
                            result = future.result()
                            page_results[page] = result
                        except:
                            pass
                for page in sorted(page_results.keys()):
                    main, extra = page_results[page]
                    pdata.extend(main)
                    edata.extend(extra)
            # 正片和花絮分别放入不同播放源，用$$$分隔
            if edata:
                vod['vod_play_from'] = '正片$$$花絮'
                vod['vod_play_url'] = '#'.join(pdata) + '$$$' + '#'.join(edata)
            else:
                vod['vod_play_from'] = '正片'
                vod['vod_play_url'] = '#'.join(pdata)
        except:
            pass
        return {'list': [vod]}

    def searchContent(self, key, quick, pg="1"):
        videoList = []
        try:
            data = self._fetch_json(f'{self.shost}/applet/search/v1?channelCode=mobile-wxap&q={key}&pn={pg}&pc=10&_support=10000000')
            for i in data.get('data', {}).get('contents', []):
                if i.get('data') and len(i['data']):
                    k = i['data'][0]
                    if k.get('vid') and k.get('img'):
                        try:
                            videoList.append({
                                'vod_id': k['vid'],
                                'vod_name': k['title'],
                                'vod_pic': k['img'],
                                'vod_year': (i.get('rightTopCorner',{}) or {}).get('text') or i.get('year'),
                                'vod_remarks': '/'.join(i.get('desc',[])),
                            })
                        except:
                            pass
        except:
            pass
        return {'list': videoList, 'page': pg}

    def playerContent(self, flag, id, vipFlags):
        try:
            id = f'{self.rhost}{id}'
        except:
            pass
        return {'jx': 1, 'parse': 1, 'url': id, 'header': ''}

    def localProxy(self, param):
        pass

    def fetch_page_data(self, page, id, b=False):
        body = {'version': '5.5.35', 'video_id': id, 'page': page, 'size': '30',
                'platform': '4', 'src': 'mgtv', 'allowedRC': '1', '_support': '10000000'}
        data = self._fetch_json(f'{self.vhost}/episode/list', params=body)
        # ========== 正片花絮分离 ==========
        # isIntact=="1" 为正片，其余(isIntact=3/7/12等)为花絮/看点/番外
        lst = data.get('data', {}).get('list', [])
        main_data = [f'{i["t3"]}${i["url"]}' for i in lst if str(i.get('isIntact', '0')) == '1']
        extra_data = [f'{i["t3"]}${i["url"]}' for i in lst if str(i.get('isIntact', '0')) != '1']
        if b:
            return data, main_data, extra_data
        else:
            return main_data, extra_data
