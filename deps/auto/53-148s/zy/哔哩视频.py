# -*- coding: utf-8 -*-
# 哔哩影视 TVBox PY爬虫 (对标B站官网多级分类版)
# 由哔哩视频.js改写，不依赖drpy框架，直接被壳子调用
# 调用配置:
# {
#   "key": "bilibili",
#   "name": "哔哩影视",
#   "type": 3,
#   "api": "http://你的IP/路径/哔哩视频.py",
#   "searchable": 1,
#   "quickSearch": 0,
#   "filterable": 1
# }
#
# 修改说明：
# 1. 对标B站官网的多级分类筛选(地区/风格/年份/付费/排序等)，每个分类都有完整的筛选项
# 2. 支持无限翻页(向下滑动加载下一页)，用has_next判断是否有下一页
# 3. 正片花絮分离：正片放在"正片"源，番外/花絮(section)放在"花絮"源
# 4. 从JS改写为PY，不依赖drpy2.min.js等框架文件，解决部分壳子(如绿豆)无法调用的问题
# 5. 全方法try-except容错 + requests库fallback，兼容各种壳子环境
#
# ========== 可配置参数 ==========
# VMID: 追番/追剧功能需要你的B站用户mid
#   获取方法: 登录后访问 https://api.bilibili.com/x/web-interface/nav, 搜索mid就是
# COOKIE: 需要登录的接口(追番/追剧)需要cookie, 填写 bili_jct,DedeUserID,SESSDATA参数
import sys
import re
import time
import hashlib
import json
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

    host = 'https://api.bilibili.com'

    # ========== 可修改的配置参数 ==========
    # 追番/追剧需要的用户mid（登录后访问 https://api.bilibili.com/x/web-interface/nav 获取mid）
    VMID = ''
    # B站cookie（追番/追剧需要，格式: bili_jct=xxx; DedeUserID=xxx; SESSDATA=xxx）
    COOKIE = ''

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36 Edg/134.0.0.0',
        'Referer': 'https://www.bilibili.com',
        'Cookie': COOKIE
    }

    _mixinKey = None
    _mixinKey_time = 0

    def _fetch_json(self, url, params=None):
        """统一的网络请求方法，带fallback机制
        优先使用self.fetch(base.spider)，失败时用requests库兜底
        关键: B站API需要带User-Agent和Referer，否则返回412风控
        确保在各类壳子环境下都能正常请求
        """
        # 确保headers一定包含UA和Referer(防止壳子的self.fetch忽略headers)
        safe_headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36',
            'Referer': 'https://www.bilibili.com',
            'Cookie': self.COOKIE
        }
        data = {}
        # 第一优先级: 用requests库直接请求(最可靠，确保带UA/Referer)
        try:
            import requests as req
            resp = req.get(url, params=params, headers=safe_headers, timeout=15)
            if resp.status_code == 200:
                data = resp.json()
                if data.get('code') == 0 or data.get('result') or data.get('data'):
                    return data
        except:
            pass
        # 第二优先级: 用框架的self.fetch方法(某些壳子只支持这个)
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
        return data if data else {}

    def homeContent(self, filter):
        result = {}
        try:
            # 一级分类，对标B站官网
            cateManual = {
                "番剧4K": "1",
                "国创4K": "4",
                "电影4K": "2",
                "电视剧4K": "5",
                "纪录片4K": "3",
                "综艺4K": "7",
                "追番": "追番",
                "追剧": "追剧",
                "时间表": "时间表"
            }
            classes = []
            for k in cateManual:
                classes.append({
                    'type_name': k,
                    'type_id': cateManual[k]
                })
            result['class'] = classes
            result['filters'] = self.getFilters()
        except:
            pass
        return result

    def getFilters(self):
        # ========== 对标B站官网的多级分类筛选 ==========
        # 数据来源: B站 /pgc/season/index/condition 接口 + 官网页面
        # TVBox的filter是并行的多级筛选(用户可同时选多个筛选项)，每个key对应一个筛选项
        filters = {}

        # --- 番剧 (season_type=1) ---
        filters['1'] = [
            {"key": "order", "name": "排序", "value": [
                {"n": "播放数量", "v": "2"}, {"n": "更新时间", "v": "0"},
                {"n": "最高评分", "v": "4"}, {"n": "开播时间", "v": "5"}, {"n": "追番人数", "v": "3"}
            ]},
            {"key": "season_version", "name": "类型", "value": [
                {"n": "全部", "v": "-1"}, {"n": "正片", "v": "1"},
                {"n": "电影", "v": "2"}, {"n": "其他", "v": "3"}
            ]},
            {"key": "spoken_language_type", "name": "配音", "value": [
                {"n": "全部", "v": "-1"}, {"n": "原声", "v": "1"}, {"n": "中文配音", "v": "2"}
            ]},
            {"key": "area", "name": "地区", "value": [
                {"n": "全部", "v": "-1"}, {"n": "日本", "v": "2"}, {"n": "美国", "v": "3"}, {"n": "其他", "v": "1,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63,64,65,66,67,68,69,70"}
            ]},
            {"key": "is_finish", "name": "状态", "value": [
                {"n": "全部", "v": "-1"}, {"n": "完结", "v": "1"}, {"n": "连载", "v": "0"}
            ]},
            {"key": "copyright", "name": "版权", "value": [
                {"n": "全部", "v": "-1"}, {"n": "独家", "v": "3"}, {"n": "其他", "v": "1,2,4"}
            ]},
            {"key": "season_status", "name": "付费", "value": [
                {"n": "全部", "v": "-1"}, {"n": "免费", "v": "1"},
                {"n": "付费", "v": "2,6"}, {"n": "大会员", "v": "4,6"}
            ]},
            {"key": "season_month", "name": "季度", "value": [
                {"n": "全部", "v": "-1"}, {"n": "1月", "v": "1"},
                {"n": "4月", "v": "4"}, {"n": "7月", "v": "7"}, {"n": "10月", "v": "10"}
            ]},
            {"key": "year", "name": "年份", "value": self._year_filter('year')},
            {"key": "style_id", "name": "风格", "value": [
                {"n": "全部", "v": "-1"}, {"n": "原创", "v": "10010"}, {"n": "漫画改", "v": "10011"},
                {"n": "小说改", "v": "10012"}, {"n": "游戏改", "v": "10013"}, {"n": "特摄", "v": "10102"},
                {"n": "布袋戏", "v": "10015"}, {"n": "热血", "v": "10016"}, {"n": "穿越", "v": "10017"},
                {"n": "奇幻", "v": "10018"}, {"n": "战斗", "v": "10020"}, {"n": "搞笑", "v": "10021"},
                {"n": "日常", "v": "10022"}, {"n": "科幻", "v": "10023"}, {"n": "萌系", "v": "10024"},
                {"n": "治愈", "v": "10025"}, {"n": "校园", "v": "10026"}, {"n": "少儿", "v": "10027"},
                {"n": "泡面", "v": "10028"}, {"n": "恋爱", "v": "10029"}, {"n": "少女", "v": "10030"},
                {"n": "魔法", "v": "10031"}, {"n": "冒险", "v": "10032"}, {"n": "历史", "v": "10033"},
                {"n": "架空", "v": "10034"}, {"n": "机战", "v": "10035"}, {"n": "神魔", "v": "10036"},
                {"n": "声控", "v": "10037"}, {"n": "运动", "v": "10038"}, {"n": "励志", "v": "10039"},
                {"n": "音乐", "v": "10040"}, {"n": "推理", "v": "10041"}, {"n": "社团", "v": "10042"},
                {"n": "智斗", "v": "10043"}, {"n": "催泪", "v": "10044"}, {"n": "美食", "v": "10045"},
                {"n": "偶像", "v": "10046"}, {"n": "乙女", "v": "10047"}, {"n": "职场", "v": "10048"}
            ]}
        ]

        # --- 国创 (season_type=4) ---
        filters['4'] = [
            {"key": "order", "name": "排序", "value": [
                {"n": "播放数量", "v": "2"}, {"n": "更新时间", "v": "0"},
                {"n": "最高评分", "v": "4"}, {"n": "开播时间", "v": "5"}, {"n": "追番人数", "v": "3"}
            ]},
            {"key": "season_version", "name": "类型", "value": [
                {"n": "全部", "v": "-1"}, {"n": "正片", "v": "1"},
                {"n": "电影", "v": "2"}, {"n": "其他", "v": "3"}
            ]},
            {"key": "is_finish", "name": "状态", "value": [
                {"n": "全部", "v": "-1"}, {"n": "完结", "v": "1"}, {"n": "连载", "v": "0"}
            ]},
            {"key": "copyright", "name": "版权", "value": [
                {"n": "全部", "v": "-1"}, {"n": "独家", "v": "3"}, {"n": "其他", "v": "1,2,4"}
            ]},
            {"key": "season_status", "name": "付费", "value": [
                {"n": "全部", "v": "-1"}, {"n": "免费", "v": "1"},
                {"n": "付费", "v": "2,6"}, {"n": "大会员", "v": "4,6"}
            ]},
            {"key": "year", "name": "年份", "value": self._year_filter('year')},
            {"key": "style_id", "name": "风格", "value": [
                {"n": "全部", "v": "-1"}, {"n": "原创", "v": "10010"}, {"n": "漫画改", "v": "10011"},
                {"n": "小说改", "v": "10012"}, {"n": "游戏改", "v": "10013"}, {"n": "动态漫", "v": "10014"},
                {"n": "布袋戏", "v": "10015"}, {"n": "热血", "v": "10016"}, {"n": "奇幻", "v": "10018"},
                {"n": "玄幻", "v": "10019"}, {"n": "战斗", "v": "10020"}, {"n": "搞笑", "v": "10021"},
                {"n": "武侠", "v": "10078"}, {"n": "日常", "v": "10022"}, {"n": "科幻", "v": "10023"},
                {"n": "萌系", "v": "10024"}, {"n": "治愈", "v": "10025"}, {"n": "悬疑", "v": "10057"},
                {"n": "校园", "v": "10026"}, {"n": "少儿", "v": "10027"}, {"n": "泡面", "v": "10028"},
                {"n": "恋爱", "v": "10029"}, {"n": "少女", "v": "10030"}, {"n": "魔法", "v": "10031"},
                {"n": "历史", "v": "10033"}, {"n": "机战", "v": "10035"}, {"n": "神魔", "v": "10036"},
                {"n": "声控", "v": "10037"}, {"n": "运动", "v": "10038"}, {"n": "励志", "v": "10039"},
                {"n": "音乐", "v": "10040"}, {"n": "推理", "v": "10041"}, {"n": "社团", "v": "10042"},
                {"n": "智斗", "v": "10043"}, {"n": "催泪", "v": "10044"}, {"n": "美食", "v": "10045"},
                {"n": "偶像", "v": "10046"}, {"n": "乙女", "v": "10047"}, {"n": "职场", "v": "10048"},
                {"n": "古风", "v": "10049"}, {"n": "漫剧", "v": "50112"}
            ]}
        ]

        # --- 电影 (season_type=2) ---
        filters['2'] = [
            {"key": "order", "name": "排序", "value": [
                {"n": "播放数量", "v": "2"}, {"n": "更新时间", "v": "0"},
                {"n": "上映时间", "v": "6"}, {"n": "最高评分", "v": "4"}
            ]},
            {"key": "area", "name": "地区", "value": [
                {"n": "全部", "v": "-1"}, {"n": "中国大陆", "v": "1"}, {"n": "中国港台", "v": "6,7"},
                {"n": "美国", "v": "3"}, {"n": "日本", "v": "2"}, {"n": "韩国", "v": "8"},
                {"n": "法国", "v": "9"}, {"n": "英国", "v": "4"}, {"n": "德国", "v": "15"},
                {"n": "泰国", "v": "10"}, {"n": "意大利", "v": "35"}, {"n": "西班牙", "v": "13"},
                {"n": "其他", "v": "5,11,12,14,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63,64,65,66,67,68,69,70"}
            ]},
            {"key": "style_id", "name": "风格", "value": [
                {"n": "全部", "v": "-1"}, {"n": "短片", "v": "10104"}, {"n": "剧情", "v": "10050"},
                {"n": "喜剧", "v": "10051"}, {"n": "爱情", "v": "10052"}, {"n": "动作", "v": "10053"},
                {"n": "恐怖", "v": "10054"}, {"n": "科幻", "v": "10023"}, {"n": "犯罪", "v": "10055"},
                {"n": "惊悚", "v": "10056"}, {"n": "悬疑", "v": "10057"}, {"n": "奇幻", "v": "10018"},
                {"n": "战争", "v": "10058"}, {"n": "动画", "v": "10059"}, {"n": "传记", "v": "10060"},
                {"n": "家庭", "v": "10061"}, {"n": "歌舞", "v": "10062"}, {"n": "历史", "v": "10033"},
                {"n": "冒险", "v": "10032"}, {"n": "纪实", "v": "10063"}, {"n": "灾难", "v": "10064"},
                {"n": "漫画改", "v": "10011"}, {"n": "小说改", "v": "10012"}
            ]},
            {"key": "release_date", "name": "年份", "value": self._year_filter('release_date')},
            {"key": "season_status", "name": "付费", "value": [
                {"n": "全部", "v": "-1"}, {"n": "免费", "v": "1"},
                {"n": "付费", "v": "2,6"}, {"n": "大会员", "v": "4,6"}
            ]}
        ]

        # --- 电视剧 (season_type=5) ---
        filters['5'] = [
            {"key": "order", "name": "排序", "value": [
                {"n": "播放数量", "v": "2"}, {"n": "更新时间", "v": "0"},
                {"n": "弹幕数量", "v": "1"}, {"n": "最高评分", "v": "4"}, {"n": "追剧人数", "v": "3"}
            ]},
            {"key": "area", "name": "地区", "value": [
                {"n": "全部", "v": "-1"}, {"n": "中国", "v": "1,6,7"}, {"n": "日本", "v": "2"},
                {"n": "美国", "v": "3"}, {"n": "英国", "v": "4"},
                {"n": "其他", "v": "5,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63,64,65,66,67,68,69,70"}
            ]},
            {"key": "style_id", "name": "风格", "value": [
                {"n": "全部", "v": "-1"}, {"n": "剧情", "v": "10050"}, {"n": "情感", "v": "10084"},
                {"n": "搞笑", "v": "10021"}, {"n": "悬疑", "v": "10057"}, {"n": "都市", "v": "10080"},
                {"n": "家庭", "v": "10061"}, {"n": "古装", "v": "10081"}, {"n": "历史", "v": "10033"},
                {"n": "奇幻", "v": "10018"}, {"n": "青春", "v": "10079"}, {"n": "战争", "v": "10058"},
                {"n": "武侠", "v": "10078"}, {"n": "励志", "v": "10039"}, {"n": "短剧", "v": "10103"},
                {"n": "科幻", "v": "10023"}, {"n": "其他", "v": "10086,10088,10089,10017,10083,10082,10087,10085"}
            ]},
            {"key": "release_date", "name": "年份", "value": self._year_filter('release_date')},
            {"key": "season_status", "name": "付费", "value": [
                {"n": "全部", "v": "-1"}, {"n": "免费", "v": "1"}, {"n": "大会员", "v": "4,6"}
            ]}
        ]

        # --- 纪录片 (season_type=3) ---
        filters['3'] = [
            {"key": "order", "name": "排序", "value": [
                {"n": "播放数量", "v": "2"}, {"n": "最高评分", "v": "4"},
                {"n": "更新时间", "v": "0"}, {"n": "上映时间", "v": "6"}, {"n": "弹幕数量", "v": "1"}
            ]},
            {"key": "style_id", "name": "风格", "value": [
                {"n": "全部", "v": "-1"}, {"n": "历史", "v": "10033"}, {"n": "美食", "v": "10045"},
                {"n": "人文", "v": "10065"}, {"n": "科技", "v": "10066"}, {"n": "探险", "v": "10067"},
                {"n": "宇宙", "v": "10068"}, {"n": "萌宠", "v": "10069"}, {"n": "社会", "v": "10070"},
                {"n": "动物", "v": "10071"}, {"n": "自然", "v": "10072"}, {"n": "医疗", "v": "10073"},
                {"n": "军事", "v": "10074"}, {"n": "灾难", "v": "10064"}, {"n": "罪案", "v": "10075"},
                {"n": "神秘", "v": "10076"}, {"n": "旅行", "v": "10077"}, {"n": "运动", "v": "10038"},
                {"n": "电影", "v": "-10"}
            ]},
            {"key": "producer_id", "name": "出品", "value": [
                {"n": "全部", "v": "-1"}, {"n": "央视", "v": "4"}, {"n": "BBC", "v": "1"},
                {"n": "探索频道", "v": "7"}, {"n": "国家地理", "v": "14"}, {"n": "NHK", "v": "2"},
                {"n": "历史频道", "v": "6"}, {"n": "卫视", "v": "8"}, {"n": "自制", "v": "9"},
                {"n": "ITV", "v": "5"}, {"n": "SKY", "v": "3"}, {"n": "ZDF", "v": "10"},
                {"n": "合作机构", "v": "11"}, {"n": "国内其他", "v": "12"}, {"n": "国外其他", "v": "13"},
                {"n": "索尼", "v": "15"}, {"n": "环球", "v": "16"}, {"n": "迪士尼", "v": "19"}
            ]},
            {"key": "release_date", "name": "年份", "value": self._year_filter('release_date')},
            {"key": "season_status", "name": "付费", "value": [
                {"n": "全部", "v": "-1"}, {"n": "免费", "v": "1"}, {"n": "大会员", "v": "4,6"}
            ]}
        ]

        # --- 综艺 (season_type=7) ---
        filters['7'] = [
            {"key": "order", "name": "排序", "value": [
                {"n": "最多播放", "v": "2"}, {"n": "最近更新", "v": "0"},
                {"n": "最新上映", "v": "6"}, {"n": "最高评分", "v": "4"}, {"n": "弹幕数量", "v": "1"}
            ]},
            {"key": "style_id", "name": "风格", "value": [
                {"n": "全部", "v": "-1"}, {"n": "音乐", "v": "10040"}, {"n": "访谈", "v": "10090"},
                {"n": "脱口秀", "v": "10091"}, {"n": "真人秀", "v": "10092"}, {"n": "选秀", "v": "10094"},
                {"n": "美食", "v": "10045"}, {"n": "旅游", "v": "10095"}, {"n": "晚会", "v": "10098"},
                {"n": "演唱会", "v": "10096"}, {"n": "情感", "v": "10084"}, {"n": "喜剧", "v": "10051"},
                {"n": "亲子", "v": "10097"}, {"n": "文化", "v": "10100"}, {"n": "职场", "v": "10048"},
                {"n": "萌宠", "v": "10069"}, {"n": "养成", "v": "10099"}
            ]},
            {"key": "season_status", "name": "付费", "value": [
                {"n": "全部", "v": "-1"}, {"n": "免费", "v": "1"}, {"n": "大会员", "v": "4,6"}
            ]}
        ]

        # --- 时间表 ---
        filters['时间表'] = [
            {"key": "tid", "name": "分类", "value": [
                {"n": "番剧", "v": "1"}, {"n": "国创", "v": "4"}
            ]}
        ]

        return filters

    def _year_filter(self, field):
        """生成年份筛选项，番剧/国创用year字段，电影/电视剧/纪录片用release_date字段"""
        if field == 'year':
            return [
                {"n": "全部", "v": "-1"}, {"n": "2026", "v": "[2026,2027)"},
                {"n": "2025", "v": "[2025,2026)"}, {"n": "2024", "v": "[2024,2025)"},
                {"n": "2023", "v": "[2023,2024)"}, {"n": "2022", "v": "[2022,2023)"},
                {"n": "2021", "v": "[2021,2022)"}, {"n": "2020", "v": "[2020,2021)"},
                {"n": "2019", "v": "[2019,2020)"}, {"n": "2018", "v": "[2018,2019)"},
                {"n": "2017", "v": "[2017,2018)"}, {"n": "2016", "v": "[2016,2017)"},
                {"n": "2015-2010", "v": "[2010,2015)"}, {"n": "2009-2005", "v": "[2005,2010)"},
                {"n": "2004-2000", "v": "[2000,2005)"}, {"n": "90年代", "v": "[1990,2000)"},
                {"n": "80年代", "v": "[1980,1990)"}, {"n": "更早", "v": "[,1980)"}
            ]
        else:
            return [
                {"n": "全部", "v": "-1"}, {"n": "2026", "v": "[2026-01-01 00:00:00,2027-01-01 00:00:00)"},
                {"n": "2025", "v": "[2025-01-01 00:00:00,2026-01-01 00:00:00)"}, {"n": "2024", "v": "[2024-01-01 00:00:00,2025-01-01 00:00:00)"},
                {"n": "2023", "v": "[2023-01-01 00:00:00,2024-01-01 00:00:00)"}, {"n": "2022", "v": "[2022-01-01 00:00:00,2023-01-01 00:00:00)"},
                {"n": "2021", "v": "[2021-01-01 00:00:00,2022-01-01 00:00:00)"}, {"n": "2020", "v": "[2020-01-01 00:00:00,2021-01-01 00:00:00)"},
                {"n": "2019", "v": "[2019-01-01 00:00:00,2020-01-01 00:00:00)"}, {"n": "2018", "v": "[2018-01-01 00:00:00,2019-01-01 00:00:00)"},
                {"n": "2017", "v": "[2017-01-01 00:00:00,2018-01-01 00:00:00)"}, {"n": "2016", "v": "[2016-01-01 00:00:00,2017-01-01 00:00:00)"},
                {"n": "2015-2010", "v": "[2010-01-01 00:00:00,2016-01-01 00:00:00)"}, {"n": "2009-2005", "v": "[2005-01-01 00:00:00,2010-01-01 00:00:00)"},
                {"n": "2004-2000", "v": "[2000-01-01 00:00:00,2005-01-01 00:00:00)"}, {"n": "90年代", "v": "[1990-01-01 00:00:00,2000-01-01 00:00:00)"},
                {"n": "80年代", "v": "[1980-01-01 00:00:00,1990-01-01 00:00:00)"}, {"n": "更早", "v": "[,1980-01-01 00:00:00)"}
            ]

    def homeVideoContent(self):
        videoList = []
        try:
            for stype in ['1', '4', '2', '5', '3']:
                try:
                    url = f'{self.host}/pgc/web/rank/list?season_type={stype}&pagesize=5&page=1&day=3'
                    data = self._fetch_json(url)
                    if data.get('code') == 0:
                        for vod in data.get('result', {}).get('list', []):
                            title = vod.get('title', '').strip()
                            remark = vod.get('new_ep', {}).get('index_show', '') if vod.get('new_ep') else vod.get('index_show', '')
                            if '预告' not in title:
                                videoList.append({
                                    'vod_id': vod['season_id'],
                                    'vod_name': title,
                                    'vod_pic': vod.get('cover', ''),
                                    'vod_remarks': remark
                                })
                except:
                    pass
        except:
            pass
        return {'list': videoList}

    def categoryContent(self, tid, pg, filter, extend):
        videoList = []
        pagecount = 1
        try:
            # TVBox传入的extend可能是None/空字符串/JSON字符串，统一处理为字典
            if not isinstance(extend, dict):
                extend = {}
            # TVBox传入的pg可能是字符串，统一转为整数避免 pg+1 报TypeError
            try:
                pg = int(pg)
            except:
                pg = 1

            if tid in ['1', '2', '3', '4', '5', '7']:
                # ========== 六大主分类：用get_all接口支持多级筛选+翻页 ==========
                videoList, total, has_next = self.get_all_filtered(tid, pg, extend)
                pagecount = pg + 1 if has_next else pg
            elif tid == '追番':
                videoList = self.get_zhui(pg, '1')
                pagecount = pg + 1 if videoList else pg
            elif tid == '追剧':
                videoList = self.get_zhui(pg, '2')
                pagecount = pg + 1 if videoList else pg
            elif tid == '时间表':
                stid = extend.get('tid', '1')
                videoList = self.get_timeline(stid, pg)
                pagecount = 1
        except:
            pass

        result = {
            'list': videoList,
            'page': pg if isinstance(pg, int) else 1,
            'pagecount': pagecount,
            'limit': 20,
            'total': len(videoList)
        }
        return result

    def get_all_filtered(self, tid, pg, extend):
        """用get_all接口获取分类列表，支持多级筛选和翻页"""
        # 默认参数
        order = extend.get('order', '2')
        season_status = extend.get('season_status', '-1')
        # 构建API参数
        params = {
            'order': order,
            'pagesize': '20',
            'type': '1',
            'season_type': tid,
            'page': str(pg),
            'season_status': season_status
        }
        # 添加可选筛选参数（只有用户选择了才传，-1表示全部不传）
        for key in ['area', 'style_id', 'season_version', 'spoken_language_type',
                     'is_finish', 'copyright', 'season_month', 'producer_id']:
            val = extend.get(key, '-1')
            if val and val != '-1':
                params[key] = val
        # 年份参数：番剧/国创用year，电影/电视剧/纪录片用release_date
        if tid in ['1', '4']:
            year_val = extend.get('year', '-1')
            if year_val and year_val != '-1':
                params['year'] = year_val
        else:
            rd_val = extend.get('release_date', '-1')
            if rd_val and rd_val != '-1':
                params['release_date'] = rd_val

        url = f'{self.host}/pgc/season/index/result'
        data = self._fetch_json(url, params)
        videoList = []
        total = 0
        has_next = 0
        if data.get('code') == 0:
            d = data.get('data', {})
            total = d.get('total', 0)
            has_next = d.get('has_next', 0)
            for vod in d.get('list', []):
                title = vod.get('title', '').strip()
                remark = vod.get('index_show', '')
                if '预告' not in title and '预告' not in remark:
                    videoList.append({
                        'vod_id': vod['season_id'],
                        'vod_name': title,
                        'vod_pic': vod.get('cover', ''),
                        'vod_remarks': remark
                    })
        return videoList, total, has_next

    def detailContent(self, ids):
        vod = {}
        try:
            sid = ids[0]
            url = f'{self.host}/pgc/view/web/season?season_id={sid}'
            data = self._fetch_json(url)
            result = data.get('result', {})

            def zh(num):
                try:
                    n = float(num)
                    if n > 1e8: return f'{n/1e8:.2f}亿'
                    elif n > 1e4: return f'{n/1e4:.2f}万'
                except:
                    pass
                return str(num)

            stat = result.get('stat', {})
            status = f"弹幕: {zh(stat.get('danmakus', 0))}　点赞: {zh(stat.get('likes', 0))}　投币: {zh(stat.get('coins', 0))}　追番追剧: {zh(stat.get('favorites', 0))}"
            rating = result.get('rating', {})
            score = f"评分: {rating.get('score', '暂无评分')}　{result.get('subtitle', '')}" if rating else f"暂无评分　{result.get('subtitle', '')}"
            areas = result.get('areas', [{}])
            pub_time = result.get('publish', {}).get('pub_time', '')

            vod = {
                'vod_name': result.get('title', ''),
                'vod_pic': result.get('cover', ''),
                'type_name': result.get('share_sub_title', ''),
                'vod_year': pub_time[:4] if pub_time else '',
                'vod_area': areas[0].get('name', '') if areas else '',
                'vod_remarks': result.get('new_ep', {}).get('desc', ''),
                'vod_actor': status,
                'vod_director': score,
                'vod_content': result.get('evaluate', ''),
            }

            # ========== 正片花絮分离 ==========
            eps = result.get('episodes', [])
            main_eps = [ep for ep in eps if '预告' not in ep.get('title', '') and '预告' not in (ep.get('badge') or '')]
            main_data = []
            for ep in main_eps:
                part = f'{ep["title"].replace("#", "-")} {ep.get("long_title", "")}[{ep.get("badge", "")}]'
                main_data.append(f'{part}${ep["link"]}')

            extra_data = []
            for section in result.get('section', []):
                for ep in section.get('episodes', []):
                    part = f'{ep["title"].replace("#", "-")} {ep.get("long_title", "")}[{ep.get("badge", "")}]'
                    extra_data.append(f'{part}${ep["link"]}')

            if extra_data:
                vod['vod_play_from'] = '正片$$$花絮'
                vod['vod_play_url'] = '#'.join(main_data) + '$$$' + '#'.join(extra_data)
            else:
                vod['vod_play_from'] = '正片'
                vod['vod_play_url'] = '#'.join(main_data)
        except:
            pass
        return {'list': [vod]}

    def searchContent(self, key, quick, pg="1"):
        videoList = []
        try:
            mixinKey = self.get_mixin_key()
            wts = int(time.time())
            params = {'keyword': key, 'page': str(pg), 'page_size': '20', 'platform': 'pc', 'wts': wts}
            keys = sorted(params.keys())
            queryArr = []
            for k in keys:
                v = str(params[k]).replace('!', '').replace("'", '').replace('(', '').replace(')', '').replace('*', '')
                queryArr.append(f'{k}={v}')
            queryStr = '&'.join(queryArr)
            w_rid = hashlib.md5((queryStr + mixinKey).encode()).hexdigest()
            url = f'{self.host}/x/web-interface/wbi/search/all/v2?{queryStr}&w_rid={w_rid}'
            data = self._fetch_json(url)

            if data.get('code') == 0 and data.get('data', {}).get('result'):
                for cat in data['data']['result']:
                    if cat.get('result_type') in ('media_bangumi', 'media_ft'):
                        for vod in cat.get('data', []):
                            title = self.clean_html(vod.get('title', '')).strip()
                            remark = self.clean_html(vod.get('index_show', '')).strip()
                            if '预告' not in title and '预告' not in remark:
                                videoList.append({
                                    'vod_id': vod.get('season_id'),
                                    'vod_name': title,
                                    'vod_pic': vod.get('cover', ''),
                                    'vod_remarks': remark
                                })
        except:
            pass
        return {'list': videoList, 'page': pg}

    def playerContent(self, flag, id, vipFlags):
        try:
            if str(id).startswith('http'):
                url = id
            else:
                eid = str(id).split('_')[0] if '_' in str(id) else str(id)
                url = f'https://www.bilibili.com/bangumi/play/ep{eid}'
        except:
            url = str(id)
        header = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36 Edg/134.0.0.0',
            'Referer': 'https://www.bilibili.com',
            'Cookie': self.COOKIE
        }
        return {'jx': 1, 'parse': 1, 'url': url, 'header': header}

    def localProxy(self, param):
        pass

    # ========== 辅助方法 ==========

    def clean_html(self, text):
        if not text:
            return ''
        text = re.sub(r'<[^>]+>', '', text)
        return text.replace('&quot;', '"').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')

    def get_mixin_key(self):
        if self._mixinKey and time.time() - self._mixinKey_time < 3600:
            return self._mixinKey
        nav = self._fetch_json(f'{self.host}/x/web-interface/nav')
        img_url = nav['data']['wbi_img']['img_url']
        sub_url = nav['data']['wbi_img']['sub_url']
        img_key = img_url.rsplit('/', 1)[-1].rsplit('.', 1)[0]
        sub_key = sub_url.rsplit('/', 1)[-1].rsplit('.', 1)[0]
        orig = img_key + sub_key
        tab = [46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52]
        self._mixinKey = ''.join(orig[i] for i in tab[:32])
        self._mixinKey_time = time.time()
        return self._mixinKey

    def get_zhui(self, pg, mode):
        if not self.VMID:
            return []
        url = f'{self.host}/x/space/bangumi/follow/list?type={mode}&follow_status=0&pn={pg}&ps=10&vmid={self.VMID}'
        data = self._fetch_json(url)
        videoList = []
        if data.get('code') == 0:
            for vod in data.get('data', {}).get('list', []):
                title = vod.get('title', '').strip()
                remark = vod.get('new_ep', {}).get('index_show', '') if vod.get('new_ep') else vod.get('index_show', '')
                if '预告' not in title and '预告' not in remark:
                    videoList.append({
                        'vod_id': vod['season_id'],
                        'vod_name': title,
                        'vod_pic': vod.get('cover', ''),
                        'vod_remarks': remark
                    })
        return videoList

    def get_timeline(self, tid, pg):
        url = f'{self.host}/pgc/web/timeline/v2?season_type={tid}&day_before=2&day_after=4'
        data = self._fetch_json(url)
        videoList = []
        if data.get('code') == 0:
            result = data.get('result', {})
            for vod in result.get('latest', []):
                title = vod.get('title', '').strip()
                remark = f'{vod.get("pub_index", "")}　{vod.get("follows", "").replace("系列", "")}'
                if '预告' not in title and '预告' not in remark:
                    videoList.append({
                        'vod_id': vod['season_id'],
                        'vod_name': title,
                        'vod_pic': vod.get('cover', ''),
                        'vod_remarks': remark
                    })
            for day in result.get('timeline', []):
                for vod in day.get('episodes', []):
                    if str(vod.get('published', '')) == '0' and '预告' not in vod.get('title', ''):
                        date = vod.get('pub_ts', '')
                        remark = f'{date}   {vod.get("pub_index", "")}'
                        videoList.append({
                            'vod_id': vod['season_id'],
                            'vod_name': vod.get('title', '').strip(),
                            'vod_pic': vod.get('cover', ''),
                            'vod_remarks': remark
                        })
        return videoList
