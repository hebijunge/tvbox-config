# -*- coding: utf-8 -*-
# ============================================================
# 采集之王聚合 Spider
# 版本    : 2.5.1（💎聚合短剧 + 海报修复 + 剧情双路筛选 + 线路命中加速）
# 创建日期: 2026-10-20
# 修改日期: 2026-10-26
# ============================================================
import re
import os
import json
import time
import tempfile
import requests
import warnings
from urllib.parse import quote, unquote, parse_qs, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from collections import Counter, OrderedDict

__VERSION__  = '2.5.1'
__CREATED__  = '2026-10-20'
__MODIFIED__ = '2026-10-26'

try:
    warnings.filterwarnings('ignore')
    requests.packages.urllib3.disable_warnings()
except Exception:
    pass

from base.spider import Spider

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'

# ==================== 参数常量 ====================
SPEED_TIMEOUT = 3
SPEED_WORKERS = 35
SPEED_CACHE_TTL = 3600
SPEED_FAST = 0.6
SPEED_MEDIUM = 1.5

SEARCH_RESULT_LIMIT = 200
SEARCH_MAX_WORKERS = 100
SEARCH_PER_SOURCE_LIMIT = 80
SEARCH_REQUEST_TIMEOUT = 3.0
SEARCH_CONNECT_TIMEOUT = 1.5
SEARCH_FAST_DEADLINE = 3.0
SEARCH_FAST_THRESHOLD = 25
SEARCH_MEDIUM_DEADLINE = 5.0
SEARCH_MEDIUM_THRESHOLD = 15
SEARCH_HARD_DEADLINE = 10
SEARCH_CACHE_MAX = 60
SEARCH_CACHE_VERSION = 3

AGG_CAT_THRESHOLDS_FIRST = [(1.0, 15), (2.0, 30), (3.5, 999)]
AGG_CAT_THRESHOLDS_PAGE = [(2.0, 20), (4.0, 999)]
AGG_CAT_WORKERS = 100
AGG_CAT_HTTP_TIMEOUT = 3.0
AGG_CAT_CACHE_TTL = 120
AGG_CAT_CACHE_PAGE_TTL = 60
AGG_CAT_CACHE_MAX = 60
AGG_CAT_DISK_TTL = 600
AGG_CAT_DISK_MAX = 100
AGG_CAT_SOURCE_LIMIT_FILTERED = 999
AGG_CAT_SOURCE_LIMIT_ALL = 999
AGG_PREWARM_WORKERS = 12
AGG_CLASS_PREFETCH_TIMEOUT = 1.5

HOME_FAST_SOURCES = 6
HOME_MEDIUM_SOURCES = 4
HOME_DEADLINE = 1.5
HOME_MIN_ITEMS = 8
HOME_CACHE_TTL = 300
HOME_REFRESH_GAP = 60
HOME_SINGLE_TRY = 3

MULTI_TID_LIMIT = 8
DETAIL_MAX_WORKERS = 120
DETAIL_DEADLINE = 25
DETAIL_PER_SOURCE_TIMEOUT = 6.0
DETAIL_CACHE_MAX = 300
DETAIL_ADULT_TOTAL_DEADLINE = 75
DETAIL_NORMAL_TOTAL_DEADLINE = 25

BG_LINE_WORKERS = 40
BG_LINE_TIMEOUT = 15
BG_LINE_ADULT_TIMEOUT = 25
BG_LINE_VIDEO_WORKERS = 8
BG_LINE_VIDEO_BATCH = 100
SAVE_DEBOUNCE_SEC = 4.0
META_MEM_MAX = 8000
AGG_LINES_MEM_MAX = 5000
PIC_REFRESH_MIN_GAP = 1.0
PIC_FIRST_BATCH = 10
PIC_FIRST_DEADLINE = 0.5
PIC_PAGE2_BATCH = 10
PIC_PAGE2_DEADLINE = 0.4
SEARCH_PIC_FIRST_BATCH = 10
HOME_PIC_FIRST_BATCH = 8
HOME_PIC_FIRST_DEADLINE = 0.6
AGG_PAGE_FULL = 20
KW_SEARCH_TOP_N = 8
PLAY_URL_CACHE_MAX = 500

_VIDEO_EXTS = (
    '.m3u8', '.mp4', '.flv', '.mkv', '.mov', '.webm',
    '.ts', '.avi', '.wmv', '.m4v', '.rmvb', '.rm', '.3gp',
    '.m3u', '.f4v', '.m2ts', '.mpg', '.mpeg', '.ogv',
)

# ==================== 筛选项 ====================
AGG_FILTERS = {
    'source': ['全部', '🛡普通', '㊙️资源'],
    'cate': ['全部', '电影', '电视剧', '动漫', '综艺', '短剧', '纪录', '伦理', '三级', '福利'],
    'area': ['全部', '国产', '大陆', '香港', '台湾', '港台', '美国', '欧美', '日本', '韩国', '日韩',
             '泰国', '英国', '法国', '其他'],
    'year': ['全部', '2026', '2025', '2024', '2023', '2022', '2021', '2020', '2019', '2018',
         '2017', '2016', '2015', '2014', '2013', '2012', '2011', '2010', '2009', '2008',
         '2007', '2006', '2005', '2004', '2003', '2002', '2001', '2000', '更早'],
    'sort': ['默认', '🆕最新', '🔥最热'],
}

AGG_SUB_FILTERS = [
    '全部',
    '动作', '喜剧', '爱情', '科幻', '恐怖', '剧情', '战争', '犯罪',
    '悬疑', '奇幻', '冒险', '灾难', '武侠', '家庭', '青春', '历史',
    '文艺', '纪录', '古装', '都市', '伦理', '惊悚', '偶像', '谍战',
    '穿越', '仙侠', '玄幻', '真人秀', '脱口秀', '军事', '警匪', '公路',
    '西部', '歌舞', '福利', '三级', '厕拍', '偷拍', '主播', '探花', '换妻',
    '熟女', '乱伦', '同性', '亚洲', '无码', '有码', '吃瓜', '黑料', '传媒',
    '人妻', '群交', '自拍', '强奸', 'AV解说', '中文字幕', '重口', '人兽',
]

AGG_RANK_OPTIONS = [
    {'n': '全部', 'v': ''},
    {'n': '🆕最新榜', 'v': 'new'},
    {'n': '🔥热播榜', 'v': 'hot'},
    {'n': '⭐评分榜', 'v': 'score'},
]

# ★ 短剧：剧情筛选（系统、马甲、闪婚等常见短剧剧情）
DUANJU_PLOT_FILTERS = [
    '全部', '系统', '马甲', '闪婚', '重生', '穿越', '虐恋', '甜宠', '霸总',
    '豪门', '复仇', '逆袭', '战神', '神医', '赘婿', '团宠', '萌宝', '追妻',
    '离婚', '打脸', '爽文', '先婚后爱', '破镜重圆', '契约婚姻', '真假千金',
    '天降', '青梅竹马', '扮猪吃虎', '鉴宝', '神豪', '御兽', '年代', '乡村',
    '龙王', '兵王', '退婚', '废柴', '无敌', '丹药', '太子', '皇帝', '首富',
    '都市', '古装', '宫斗', '宅斗', '婆媳', '师生', '邻居', '老板', '明星',
]

# ★ 短剧：剧情关键词表（用于分类名/标题/简介的关键词匹配）
DUANJU_PLOT_KEYWORDS = {
    '系统': ['系统', '金手指', '签到', '开局'],
    '马甲': ['马甲', '隐藏身份', '身份暴露', '揭穿', '扮猪吃虎', '深藏不露'],
    '闪婚': ['闪婚', '闪娶', '闪嫁', '先婚后爱', '婚约', '婚契'],
    '重生': ['重生', '重活', '再世', '一世', '前世'],
    '穿越': ['穿越', '穿书', '穿成', '穿到', '回到古代'],
    '虐恋': ['虐恋', '虐心', '虐爱', '心碎'],
    '甜宠': ['甜宠', '甜蜜', '宠爱', '娇宠', '独宠'],
    '霸总': ['霸总', '总裁', '董事长', '首富', '老板'],
    '豪门': ['豪门', '世家', '贵族', '千金', '阔太'],
    '复仇': ['复仇', '报仇', '报复', '雪耻'],
    '逆袭': ['逆袭', '翻身', '反转', '崛起', '翻盘'],
    '战神': ['战神', '神王', '天帝', '至尊', '武帝'],
    '神医': ['神医', '医圣', '医神', '医术', '药师'],
    '赘婿': ['赘婿', '上门女婿', '倒插门', '入赘'],
    '团宠': ['团宠', '团妈', '团爸', '全家宠', '被宠'],
    '萌宝': ['萌宝', '萌娃', '宝贝', '小奶包', '小孩', '宝宝'],
    '追妻': ['追妻', '追夫', '追爱', '追回', '复合'],
    '离婚': ['离婚', '分手', '退婚', '悔婚', '和离'],
    '打脸': ['打脸', '装逼', '装X', '啪啪打脸'],
    '爽文': ['爽文', '爽剧', '打脸', '逆袭'],
    '先婚后爱': ['先婚后爱', '婚后恋爱', '婚后再爱', '闪婚后'],
    '破镜重圆': ['破镜重圆', '复合', '重圆', '重修旧好'],
    '契约婚姻': ['契约婚姻', '协议结婚', '契约婚', '假结婚'],
    '真假千金': ['真假千金', '真千金', '假千金', '千金归来'],
    '天降': ['天降', '天降姻缘', '天降横财', '天降老公'],
    '青梅竹马': ['青梅竹马', '竹马', '两小无猜'],
    '扮猪吃虎': ['扮猪吃虎', '隐藏实力', '深藏不露', '实力碾压'],
    '鉴宝': ['鉴宝', '鉴宝师', '宝物', '古董'],
    '神豪': ['神豪', '富豪', '首富', '有钱人', '暴富'],
    '御兽': ['御兽', '召唤', '灵兽', '神兽'],
    '年代': ['年代', '80年代', '90年代', '下乡', '知青'],
    '乡村': ['乡村', '农村', '乡土', '村花'],
    '龙王': ['龙王', '龙神', '龙皇', '龙尊'],
    '兵王': ['兵王', '老兵', '特种兵', '战士'],
    '退婚': ['退婚', '悔婚', '退亲'],
    '废柴': ['废柴', '废物', '废材'],
    '无敌': ['无敌', '无双', '绝世', '天下第一'],
    '丹药': ['丹药', '炼丹', '丹药师', '丹神'],
    '太子': ['太子', '皇子', '储君', '世子'],
    '皇帝': ['皇帝', '皇上', '大帝', '帝王'],
    '首富': ['首富', '全球首富', '亚洲首富', '世界首富'],
    '都市': ['都市', '现代', '城市', '都市剧'],
    '古装': ['古装', '宫廷', '宫斗', '朝廷', '古风'],
    '宫斗': ['宫斗', '后宫', '争宠', '选秀'],
    '宅斗': ['宅斗', '府斗', '后院', '大宅'],
    '婆媳': ['婆媳', '婆婆', '岳母', '丈母娘'],
    '师生': ['师生', '老师', '学生', '校园'],
    '邻居': ['邻居', '隔壁', '对门'],
    '老板': ['老板', '上司', 'boss', '老板恋'],
    '明星': ['明星', '影帝', '影后', '偶像', '顶流'],
}

STRONG_FILTER_KEYWORDS = {
    '电影': ['电影', '剧场版', '影片'],
    '电视剧': ['电视剧', '连续剧', '剧集', '电视'],
    '动漫': ['动漫', '动画', '番剧', 'OVA', '国漫', '日漫'],
    '综艺': ['综艺', '真人秀', '脱口秀', '访谈', '晚会', '演唱会', '选秀'],
    # ★ 短剧：扩展关键词
    '短剧': ['短剧', '漫剧', '擦边剧', '擦边短剧', 'AI漫剧', 'AI剧', '爽剧', '竖屏',
             '微短剧', '抖音短剧', '快手短剧', '小程序剧', '竖屏短剧'],
    '纪录': ['纪录', '记录', '专题', '纪实'],
    '伦理': ['伦理', '理伦', '三级', '四级', '两性', '成人', '情色'],
    '三级': ['三级', '四级', '三级片', '四级片', '理伦', '伦理', 'AV', '成人'],
    '福利': ['福利', '写真', '擦边', '主播', '网黄'],
    '动作': ['动作', '武打', '打斗', '功夫', '格斗', '枪战'],
    '喜剧': ['喜剧', '搞笑', '恶搞', '幽默', '爆笑'],
    '爱情': ['爱情', '恋爱', '言情', '浪漫', '情感'],
    '科幻': ['科幻', '未来', '星际', '太空', '科技', '赛博'],
    '恐怖': ['恐怖', '惊悚', '灵异', '鬼', '厉鬼', '阴森'],
    '剧情': ['剧情', '故事', '情感', '伦理剧'],
    '战争': ['战争', '军事', '战役', '战场', '抗战'],
    '犯罪': ['犯罪', '警匪', '黑帮', '罪案', '缉毒', '卧底'],
    '悬疑': ['悬疑', '推理', '侦探', '疑案', '烧脑', '谜', '惊悚'],
    '奇幻': ['奇幻', '魔幻', '魔法', '神话', '传说'],
    '冒险': ['冒险', '探险', '寻宝', '冒险家'],
    '灾难': ['灾难', '末日', '天灾', '浩劫', '地震'],
    '武侠': ['武侠', '功夫', '武打', '江湖', '侠客'],
    '家庭': ['家庭', '亲情', '家事', '温馨'],
    '青春': ['青春', '校园', '少年', '学生', '初恋'],
    '历史': ['历史', '古装', '朝代', '史诗'],
    '文艺': ['文艺', '艺术', '文学'],
    '古装': ['古装', '宫廷', '宫斗', '朝廷', '古风'],
    '都市': ['都市', '现代', '城市'],
    '惊悚': ['惊悚', '恐怖', '悬疑', '刺激'],
    '偶像': ['偶像', '爱豆', '明星'],
    '谍战': ['谍战', '间谍', '特工', '潜伏'],
    '穿越': ['穿越', '重生', '穿书', '回到', '穿越剧'],
    '仙侠': ['仙侠', '修仙', '修真', '仙侠剧', '玄幻修仙'],
    '玄幻': ['玄幻', '奇幻', '修仙'],
    '真人秀': ['真人秀', '综艺'],
    '脱口秀': ['脱口秀', '段子', '脱口'],
    '军事': ['军事', '战争', '军队', '军旅'],
    '警匪': ['警匪', '警察', '犯罪', '警察剧'],
    '公路': ['公路', '旅行', '旅途'],
    '西部': ['西部', '牛仔'],
    '歌舞': ['歌舞', '音乐', '舞蹈', '歌唱'],
    '四级': ['四级'],
    '偷拍': ['偷拍', '偷摄'],
    '主播': ['主播', '网黄', '秀'],
    '探花': ['探花'],
    '换妻': ['换妻', '交换', '互换'],
    '传媒': ['传媒'],
    '熟女': ['熟女'],
    '乱伦': ['乱伦'],
    '同性': ['同性', '百合', 'BL', 'GL'],
    '亚洲': ['亚洲', '日韩', '国产'],
    '无码': ['无码'],
    '有码': ['有码'],
    '人妻': ['人妻'],
    '群交': ['群交', '多人'],
    '自拍': ['自拍'],
    '强奸': ['强奸', '强暴'],
    'AV解说': ['AV解说', '解说'],
    '中文字幕': ['中文字幕', '中字'],
    '重口': ['重口', '猎奇'],
    '人兽': ['人兽'],
    '吃瓜': ['吃瓜', '爆料'],
    '黑料': ['黑料', '爆料'],
}

ADULT_COMMON_CATS = (
    'AV', 'av', '日本', '国产', '无码', '有码', '港台',
    '韩国', '自拍', '偷拍', '主播', '传媒', '熟女', '人妻',
    '乱伦', '同性', '重口', '中文字幕', '三级', '四级', '理伦',
    '里番', '写真', '探花', '网黄', '群交', '人兽', '口交', '萝莉',
)

EROTIC_KEYWORDS = ('伦理', '理伦', '三级', '四级', '两性')
EROTIC_ALIASES = {'伦理', '三级', '四级', '伦理片', '三级片', '四级片'}
AGG_FILTER_KEYS = ('source', 'cate', 'sub', 'area', 'year', 'rank', 'sort')

CATE_KEYWORDS = {
    '电影': ['电影', '片'],
    '电视剧': ['剧'],
    '动漫': ['动漫', '动画'],
    '综艺': ['综艺', '真人秀', '脱口秀', '演唱会'],
    '短剧': ['短剧', '漫剧', '擦边短剧', '擦边剧', 'AI漫剧'],
    '纪录': ['纪录', '记录'],
    '伦理': ['伦理', '理伦', '三级', '四级', '两性'],
    '三级': ['三级', '四级', '理伦', '伦理', '三级片', '四级片'],
    '福利': ['福利', '写真', '擦边'],
}

ADULT_GENERIC_CATS = [
    '全部', '厕拍', '厕所', '国产', '自拍', '偷拍', '无码',
    '有码', '里番', '三级', '韩国', '日本', '欧美',
    '中文字幕', '伦理', '传媒', '主播', '网黄',
    '萝莉', '长腿', '巨乳', '口交', '强奸', 'AV',
]
_ADULT_CAT_ALIAS = {'里番': '动漫/里番'}

# ==================== 数据源 ====================
SOURCES = [
#普通资源 🛡普通
    {'key': '天堂', 'name': '🎬天堂', 'api': 'http://caiji.dyttzyapi.com/api.php/provide/vod/from/dyttm3u8/at/json/?ac=list'},
    {'key': '量子', 'name': '❄量子', 'api': 'https://cj.lziapi.com/api.php/provide/vod'},
    {'key': '非凡', 'name': '👑非凡', 'api': 'http://ffzy.tv/api.php/provide/vod/'},
    {'key': '豆瓣', 'name': '📉豆瓣', 'api': 'https://dbzy.tv/api.php/provide/vod'},
    {'key': '暴风', 'name': '🌪暴风', 'api': 'https://bfzyapi.com/api.php/provide/vod'},
    {'key': '闪电', 'name': '⚡闪电', 'api': 'http://sdzyapi.com/api.php/provide/vod'},
    {'key': '天涯', 'name': '🗻天涯', 'api': 'https://tyyszy.com/api.php/provide/vod'},
    {'key': '无忧', 'name': '🌀无忧', 'api': 'https://www.wyvod.com/api.php/provide/vod', 'type': 1},
    {'key': '索尼', 'name': '🌐索尼', 'api': 'https://suoniapi.com/api.php/provide/vod'},
    {'key': '爱酷', 'name': '🐮爱酷', 'api': 'https://ikunzy.xyz/api.php/provide/vod/at/json'},
    {'key': '虎牙', 'name': '🐯虎牙', 'api': 'https://www.huyaapi.com/api.php/provide/vod'},
    {'key': '豪华', 'name': '🎊豪华', 'api': 'https://hhzyapi.com/api.php/provide/vod'},
    {'key': '魔都', 'name': '🏙魔都', 'api': 'https://caiji.moduapi.cc/api.php/provide/vod/?ac=list'},
    {'key': '无尽', 'name': '⛅无尽', 'api': 'https://api.wujinapi.cc/api.php/provide/vod'},
    {'key': '光速', 'name': '🌕光速', 'api': 'https://api.guangsuapi.com/api.php/provide/vod'},
    {'key': '新浪', 'name': '🍂新浪', 'api': 'https://api.xinlangapi.com/xinlangapi.php/provide/vod'},
    {'key': '最大', 'name': '🍀最大', 'api': 'https://api.zuidapi.com/api.php/provide/vod'},
    {'key': '樱花', 'name': '🌸樱花', 'api': 'https://m3u8.apiyhzy.com/api.php/provide/vod'},
    {'key': '牛牛', 'name': '🐮牛牛', 'api': 'https://api.niuniuzy.me/api.php/provide/vod'},
    {'key': '速播', 'name': '🏎速播', 'api': 'https://subocaiji.com/api.php/provide/vod'},
    {'key': '鸭鸭', 'name': '🦆鸭鸭', 'api': 'https://yayazy2.com/api.php/provide/vod'},
    {'key': '极速', 'name': '⚡极速', 'api': 'https://jszyapi.com/api.php/provide/vod'},
    {'key': '优质', 'name': '✨优质', 'api': 'https://api.yyzy-tv.vip/inc/apijson.php?ac=list'},
    {'key': '优库', 'name': '🌿优库', 'api': 'https://api.ukuapi88.com/api.php/provide/vod'},
    {'key': '茅台¹', 'name': '🍶茅台¹', 'api': 'https://caiji.maotaizy.cc/api.php/provide/vod/at/josn/'},
    {'key': '茅台²', 'name': '🍶茅台²', 'api': 'https://caiji.maotai999.vip/api.php/provide/vod/at/josn/'},
    {'key': '360¹', 'name': '🐾360¹', 'api': 'https://360zy.com/api.php/provide/vod'},
    {'key': '360²', 'name': '🐾360²', 'api': 'https://360zy2.com/api.php/provide/vod'},
    {'key': '360³', 'name': '🐾360³', 'api': 'https://360zy5.com/api.php/provide/vod'},
    {'key': '飘零xml', 'name': '🍃飘零', 'api': 'https://p2100.net/api.php/provide/vod/at/xml', 'type': 0},
    {'key': '无水印', 'name': '💧无水印', 'api': 'https://api.wsyzy.net/api.php/provide/vod/?ac=list'},
    {'key': '爱奇艺', 'name': '💧爱奇艺', 'api': 'https://iqiyizyapi.com/api.php/provide/vod'},
#成人资源 ㊙️资源
    {'key': '火速', 'name': '🏩火速', 'api': 'https://api.huosuapi.cc/api.php/provide/vod', 'adult': True},
    {'key': 'CK¹', 'name': '💒CK¹', 'api': 'http://ckzyjpg.vip/api.php/provide/vod', 'adult': True},
    {'key': 'CK²', 'name': '💒CK²', 'type': 1, 'api': 'https://ckzy.me/api.php/provide/vod/?ac=list', 'adult': True},
    {'key': '精品98', 'name': '㊙️精品98', 'api': 'https://jp98.vip/api.php/provide/vod', 'adult': True},
    {'key': '155', 'name': '㊙️155', 'api': 'https://155api.com/api.php/provide/vod', 'adult': True},
    {'key': '黑料', 'name': '㊙️黑料', 'api': 'https://heiliaozyapi.com/api.php/provide/vod', 'adult': True},
    {'key': '乐播', 'name': '㊙️乐播', 'api': 'https://lbapi9.com/api.php/provide/vod', 'adult': True},
    {'key': '番号', 'name': '㊙️番号', 'api': 'http://fhapi9.com/api.php/provide/vod', 'adult': True},
    {'key': '性吧', 'name': '㊙️性吧', 'api': 'https://json.xgbbk8.com/api.php/provide/vod/', 'adult': True},
    {'key': '桃花', 'name': '㊙️桃花', 'api': 'https://thzy1.me/api.php/provide/vod', 'adult': True},
    {'key': '滴滴', 'name': '㊙️滴滴', 'api': 'https://api.ddapi.cc/api.php/provide/vod/at/json', 'adult': True},
    {'key': '夜色', 'name': '㊙️夜色', 'api': 'https://www.vnzyz.com/api.php/provide/vod', 'adult': True},
    {'key': '豆豆', 'name': '㊙️豆豆', 'api': 'https://doudouzy.com/api.php/provide/vod/?ac=list', 'adult': True},
    {'key': '精库', 'name': '㊙️精库', 'api': 'https://jkunzyapi.com/api.php/provide/vod', 'adult': True},
    {'key': '小鸡¹', 'name': '㊙️小鸡¹', 'api': 'https://api.xjzyapi.xyz/provide/vod', 'adult': True},
    {'key': '小鸡²', 'name': '㊙️小鸡²', 'api': 'https://api.xiaojizy.live/provide/vod', 'adult': True},
    {'key': '老色屄', 'name': '㊙️老色屄', 'api': 'https://apilsbzy1.com/api.php/provide/vod', 'adult': True},
    {'key': '黄仓库', 'name': '㊙️黄仓库', 'api': 'http://hsckzy888.com/api.php/provide/vod/at/json', 'adult': True},
    {'key': '大奶子', 'name': '㊙️大奶子', 'api': 'https://apidanaizi.com/api.php/provide/vod/', 'adult': True},
    {'key': '美少女', 'name': '㊙️美少女', 'api': 'https://www.msnii.com/api/json.php', 'adult': True},
    {'key': '淫水机xml', 'name': '㊙️淫水机', 'api': 'https://www.xrbsp.com/api/xml.php', 'type': 0, 'adult': True},
    {'key': '香奶儿xml', 'name': '㊙️香奶儿', 'api': 'https://www.gdlsp.com/api/xml.php', 'type': 0, 'adult': True},
    {'key': '开心果xml', 'name': '㊙️开心果', 'api': 'https://www.kxgav.com/api/xml.php', 'type': 0, 'adult': True},
]

AGGREGATE_KEY = '__aggregate__'
AGGREGATE_TAG = {'key': AGGREGATE_KEY, 'name': '🔗聚合资源', 'api': ''}

# ★ 短剧：独立聚合标签
DUANJU_KEY = '__duanju__'
DUANJU_TAG = {'key': DUANJU_KEY, 'name': '💎聚合短剧', 'api': ''}

BLOCKED_CATEGORIES = {
    '电视剧', 'NBA', '动漫', '综艺', '电影片', '综艺片', '动漫片', '汽车', '资讯', '预告资讯', '影视资讯', '明星资讯',
    '福利', '足球', '台球', '篮球', '网球', '斯诺克', '演员', '电影资讯', '电影', '连续剧', '短片', '未分类', '影视解说',
    '预告解说', '科普学习', '娱乐新闻', '体育', '新闻资讯', '预告片', '体育赛事', '其他赛事', 'LPL', '写真热舞',
    '娱乐动态', '八卦爆料', '影片资讯', '站内新闻'
}

# ==================== 预编译正则 ====================
_EMOJI_RE = re.compile(
    r'[\U0001F000-\U0001FAFF\U00002190-\U000021FF\U00002300-\U000023FF'
    r'\U000025A0-\U000025FF\U00002600-\U000027BF\U00002900-\U0000297F'
    r'\U00002B00-\U00002BFF\uFE0F\u200D\u20E3\u203C\u2049'
    r'\u2122\u2139\u3030\u303D\u3297\u3299]'
)
_SIMPLE_NAME_RE = re.compile(
    r'(第[一二三四五六七八九十\d]+季|Season\s*\d+|S\d+|'
    r'[（(【\[]\s*\d{4}\s*[）)】\]]|\s+\d{4}\s*$)', re.I
)
_PAREN_RE = re.compile(r'[（(【\[][^）)】\]]*[）)】\]]')
_WS_RE = re.compile(r'[\s·•：:，,。！？!?（）()【】\[\]]')
_EPNUM_RE = re.compile(r'^第?[一二三四五六七八九十\d]+[章节集]?$')
_NOISE_RE = re.compile(
    r'(国语版|国语|粤语|日语|英语原版|英语原|英语|韩语中|韩语|中文字幕|中文字|原声|'
    r'高清版|超清|蓝光|2160p|1080p|720p|4k|hdr|hd|tc|bd|dvd|'
    r'完整版|未删减|全集|正片|高清|'
    r'第一季|第二季|第三季|第四季|第五季|第六季|第[一二三四五六七八九十]季|季|'
    r'电影|电视剧|剧集|动画|动漫|剧|版|部|'
    r'我的|网飞|Netflix|网飞版|Netflix版|官方)', re.I
)
_STRICT_NOISE_RE = re.compile(
    r'(高清版|超清|蓝光|2160p|1080p|720p|4k|hdr|hd|tc|bd|dvd|'
    r'国语版|国语|粤语|日语|英语|韩语|中文字幕|英语原版|原声|中字|'
    r'完整版|正片|未删减)', re.I
)
_SEASON_NORM_RE1 = re.compile(r'第([一二三四五六七八九十\d]+)季')
_SEASON_NORM_RE2 = re.compile(r'(?i)season\s*(\d+)')
_SEASON_NORM_RE3 = re.compile(r'(?i)(?<![a-zA-Z])S(\d+)(?![0-9a-zA-Z])')
_EP_UPDATE_SEASON_RE = re.compile(r'更新\s*(?:至|到)?\s*第?\s*([一二三四五六七八九十\d]+)\s*季')
_EP_UPDATE_EP_RE = re.compile(r'更新\s*(?:至|到)?\s*第?\s*(\d+)\s*[集话話]')
_EP_ALL_RE = re.compile(r'全\s*(\d+)\s*[集话話]')
_EP_REV_ALL_RE = re.compile(r'(\d+)\s*[集话話]\s*全')
_EP_TOTAL_RE = re.compile(r'共\s*(\d+)\s*[集话話]')
_EP_FINISH_RE = re.compile(r'(已?完结|大结局|完结篇)')
_EP_SEASON_RE = re.compile(r'第\s*([一二三四五六七八九十\d]+)\s*季')
_EP_ONE_RE = re.compile(r'(\d+)\s*[集话話期]')
_EP_MOVIE_RE = re.compile(r'(正片|HD|BD|高清|超清|抢先|TC|HDTC|DVD|枪版)', re.I)
_PIC_EXT_RE = re.compile(r'\.(?:jpg|jpeg|png|webp|gif)(?:\?|$)', re.I)
_LINE_PREFIX_RE = re.compile(r'^\d+线')
_HTML_TAG_RE = re.compile(r'<[^>]+>')
_FB_PUNCT_RE = re.compile(r'[【】\[\]（）()]')

_CN_NUM = {'一': '1', '二': '2', '三': '3', '四': '4', '五': '5',
           '六': '6', '七': '7', '八': '8', '九': '9', '十': '10'}


# ==================== 工具函数 ====================
def _source_mode(source_sel, cate_sel, sub_sel):
    ss = str(source_sel or '')
    if '㊙' in ss or '资源' in ss:
        return 'adult'
    if '🛡' in ss or '普通' in ss:
        return 'normal'
    if cate_sel or sub_sel:
        return 'all'
    return 'normal'


def _strip_emoji(s):
    if not s:
        return ''
    return _EMOJI_RE.sub('', str(s)).replace('㊙️', '').replace('㊙', '').strip()


def _simple_name(name):
    if not name:
        return ''
    s = _SIMPLE_NAME_RE.sub('', str(name))
    s = re.sub(r'\s+', ' ', s).strip()
    return s if s and s != name else ''


def _norm_for_match(s):
    s = _PAREN_RE.sub('', str(s or ''))
    s = s.lower()
    s = _NOISE_RE.sub('', s)
    s = _WS_RE.sub('', s)
    s = _EPNUM_RE.sub('', s)
    return s


def _norm_strict(s):
    s = str(s or '').lower()
    s = _STRICT_NOISE_RE.sub('', s)
    s = _SEASON_NORM_RE1.sub(lambda m: f"第{_CN_NUM.get(m.group(1), m.group(1))}季", s)
    s = _SEASON_NORM_RE2.sub(lambda m: f"第{m.group(1)}季", s)
    s = _SEASON_NORM_RE3.sub(lambda m: f"第{m.group(1)}季", s)
    return _WS_RE.sub('', s)


def _same_name(a, b):
    x, y = _norm_for_match(a), _norm_for_match(b)
    if not x or not y:
        return False
    if len(x) < 2 or len(y) < 2:
        return x == y
    return x in y or y in x


def _name_match_loose(a, b):
    if not a or not b:
        return False
    if _same_name(a, b):
        return True
    sa = _simple_name(a) or str(a)
    sb = _simple_name(b) or str(b)
    xa = _norm_for_match(sa)
    xb = _norm_for_match(sb)
    if xa and xb and (xa == xb or xa in xb or xb in xa):
        return True
    a2 = str(a).strip()
    b2 = str(b).strip()
    if len(a2) >= 2 and len(b2) >= 2:
        if a2 in b2 or b2 in a2:
            return True
    if len(a2) >= 2 and len(b2) >= 2:
        if a2[:2] == b2[:2] and abs(len(a2) - len(b2)) <= 3:
            return True
    return False


def _same_name_strict(a, b):
    x, y = _norm_strict(a), _norm_strict(b)
    return bool(x and y and x == y)


def _is_direct_url(url):
    if not url or not isinstance(url, str):
        return False
    u = url.split('?')[0].split('#')[0].lower()
    return any(u.endswith(ext) for ext in _VIDEO_EXTS) if u else False


def _is_valid_pic_url(pic):
    if not pic or not isinstance(pic, str):
        return False
    p = pic.strip().lower()
    if not p:
        return False
    if p.startswith(('http://', 'https://', '//')):
        return True
    return bool(_PIC_EXT_RE.search(p))


def _is_adult_source(source_or_name):
    if not source_or_name:
        return False
    if isinstance(source_or_name, dict):
        if source_or_name.get('adult') is True:
            return True
        name = source_or_name.get('name', '') or ''
    else:
        name = str(source_or_name)
    return '㊙' in name


def _is_erotic_type(type_name):
    tn = str(type_name or '').strip()
    return any(kw in tn for kw in EROTIC_KEYWORDS) if tn else False


def _sub_type_match(sub_sel, type_name):
    # ★ 短剧：同步支持剧情关键词
    if not sub_sel or sub_sel == '全部':
        return True
    if sub_sel in EROTIC_ALIASES:
        return _is_erotic_type(type_name)
    tn = str(type_name or '')
    if not tn:
        return True
    if sub_sel in tn:
        return True
    kws = STRONG_FILTER_KEYWORDS.get(sub_sel) or DUANJU_PLOT_KEYWORDS.get(sub_sel) or [sub_sel]
    if any(kw in tn for kw in kws):
        return True
    return False


def _get_adult_generic_cats():
    return [{'v': v, 'n': _ADULT_CAT_ALIAS.get(v, v)} for v in ADULT_GENERIC_CATS]


def _parse_xml_to_dict(xml_text):
    import xml.etree.ElementTree as ET
    result = {'list': [], 'class': [], 'pagecount': 1, 'total': 0}
    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return result
    for c in root.findall('class'):
        tid = c.findtext('ty') or c.findtext('type_id') or ''
        tname = c.findtext('tyname') or c.findtext('type_name') or ''
        if tid and tname:
            result['class'].append({'type_id': tid, 'type_name': tname})
    try:
        raw_pc = root.findtext('pagecount') or root.findtext('page_count')
        if raw_pc:
            result['pagecount'] = max(1, int(raw_pc))
    except Exception:
        pass
    try:
        raw_total = root.findtext('total') or root.findtext('totalcount')
        if raw_total:
            result['total'] = max(0, int(raw_total))
    except Exception:
        pass
    for v in root.findall('.//video'):
        item = {
            'vod_id': v.findtext('id') or v.findtext('vod_id') or '',
            'vod_name': v.findtext('name') or v.findtext('vod_name') or '',
            'vod_pic': v.findtext('pic') or v.findtext('vod_pic') or '',
            'vod_remarks': v.findtext('note') or v.findtext('vod_remarks') or '',
            'vod_actor': v.findtext('actor') or v.findtext('vod_actor') or '',
            'vod_year': v.findtext('year') or v.findtext('vod_year') or '',
            'vod_class': v.findtext('class') or v.findtext('vod_class') or '',
            'vod_area': v.findtext('area') or v.findtext('vod_area') or '',
            'type_name': v.findtext('type_name') or '',
            'vod_play_from': v.findtext('dl') or '',
            'vod_play_url': v.findtext('dd') or '',
        }
        dl, dd = v.findtext('dl'), v.findtext('dd')
        if dl and dd:
            froms = [x.strip() for x in dl.split('$$$') if x.strip()]
            groups = [x.strip() for x in dd.split('$$$') if x.strip()]
            ff, fu = [], []
            for i, fname in enumerate(froms):
                if i < len(groups):
                    eps = [p[-1].strip() for p in (ep.split('$') for ep in groups[i].split('#')) if len(p) >= 2]
                    if eps:
                        ff.append(fname)
                        fu.append('#'.join(eps))
            if ff:
                item['vod_play_from'] = '$$$'.join(ff)
                item['vod_play_url'] = '$$$'.join(fu)
        result['list'].append(item)
    return result


class Spider(Spider):
    def getName(self):
        return '采集之王聚合'

    def init(self, extend=''):
        self.header = {'User-Agent': UA}
        self.sess = requests.Session()
        self.sess.headers.update(self.header)
        self.sess.verify = False
        try:
            from requests.adapters import HTTPAdapter
            ad = HTTPAdapter(pool_connections=256, pool_maxsize=512, max_retries=0)
            self.sess.mount('http://', ad)
            self.sess.mount('https://', ad)
        except Exception:
            pass
        self.by_key = {s['key']: s for s in SOURCES}
        self._order = {s['key']: i for i, s in enumerate(SOURCES)}
        self.class_cache = {}
        self.detail_cache = {}
        self.speed_cache = {}
        self._base_params_cache = {}
        self._fetching_cats = False
        self._fetching_speed = False
        self._generic_cats_cache = None
        self._generic_cats_sig = None
        self._disk_cache = self._load_disk_cache()
        self._meta_cache = {}
        self._agg_lines_cache = {}
        self._cache_lock = threading.RLock()
        self._save_lock = threading.RLock()
        self._save_timer = None
        self._save_timer_ts = 0.0
        self._dirty = False
        self._last_pic_refresh = 0.0
        self._agg_cat_cache = {}
        self._agg_cat_lock = threading.Lock()
        self._search_cache = {}
        self._search_raw_cache = {}
        self._last_agg_params = {}
        self._last_duanju_params = {}  # ★ 短剧：独立参数缓存
        self._sources_sorted = None
        self._sources_sig = None
        self._play_url_cache = OrderedDict()
        self._play_url_lock = threading.RLock()
        self._agg_cat_disk_cache = {}
        for k, v in (self._disk_cache.get('agg_cat_disk') or {}).items():
            if isinstance(v, (list, tuple)) and len(v) == 3:
                ts, items, pc = v
                if isinstance(ts, (int, float)) and isinstance(items, list) and items:
                    self._agg_cat_disk_cache[k] = (ts, items, pc)
        if int(self._disk_cache.get('search_cache_ver', 0) or 0) == SEARCH_CACHE_VERSION:
            for k, v in (self._disk_cache.get('search_cache') or {}).items():
                if isinstance(v, list) and v:
                    self._search_cache[k] = v
        for k, v in (self._disk_cache.get('agg_lines') or {}).items():
            if isinstance(v, int) and v > 0:
                self._agg_lines_cache[k] = v
        for k, v in (self._disk_cache.get('meta') or {}).items():
            if isinstance(v, dict):
                self._meta_cache[k] = v
        for key, cats in self._disk_cache.get('classes', {}).items():
            if key in self.by_key:
                self.class_cache[key] = cats
        for key, sp in self._disk_cache.get('speeds', {}).items():
            if key in self.by_key:
                self.speed_cache[key] = sp
        self._cap_mem_dict('meta')
        self._cap_mem_dict('agg_lines')
        threading.Thread(target=self._background_speed_test, args=(True,), daemon=True).start()
        threading.Thread(target=self._prewarm_categories, daemon=True).start()

    # ==================== 磁盘缓存 ====================
    def _disk_cache_path(self):
        for p in ('/storage/emulated/0/cc_cache.json', '/sdcard/cc_cache.json'):
            try:
                d = os.path.dirname(p)
                if os.path.isdir(d) and os.access(d, os.W_OK):
                    return p
            except Exception:
                continue
        return os.path.join(tempfile.gettempdir(), 'cc_cache.json')

    def _load_disk_cache(self):
        try:
            p = self._disk_cache_path()
            if os.path.exists(p):
                with open(p, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _cap_mem_dict(self, which):
        cache = self._meta_cache if which == 'meta' else self._agg_lines_cache
        max_n = META_MEM_MAX if which == 'meta' else AGG_LINES_MEM_MAX
        if len(cache) > max_n * 1.2:
            with self._cache_lock:
                if len(cache) > max_n * 1.2:
                    keep = int(max_n * 0.85)
                    cut = dict(list(cache.items())[-keep:])
                    if which == 'meta':
                        self._meta_cache = cut
                    else:
                        self._agg_lines_cache = cut

    def _save_disk_cache(self, force=False):
        try:
            with self._save_lock:
                self._dirty = True
                now = time.time()
                if force:
                    if self._save_timer is not None and self._save_timer.is_alive():
                        try:
                            self._save_timer.cancel()
                        except Exception:
                            pass
                    t = threading.Timer(0, self._flush_disk_cache)
                    t.daemon = True
                    self._save_timer = t
                    self._save_timer_ts = now
                    t.start()
                    return
                if self._save_timer is not None and self._save_timer.is_alive():
                    return
                t = threading.Timer(SAVE_DEBOUNCE_SEC, self._flush_disk_cache)
                t.daemon = True
                self._save_timer = t
                self._save_timer_ts = now
                t.start()
        except Exception:
            pass

    def _flush_disk_cache(self):
        try:
            with self._save_lock:
                if not self._dirty:
                    return
                self._dirty = False
        except Exception:
            return
        try:
            now = time.time()
            with self._cache_lock:
                meta_snap = dict(self._meta_cache)
                agg_snap = dict(self._agg_lines_cache)
                sc_snap = dict(self._search_cache)
                cls_snap = dict(self.class_cache)
                spd_snap = dict(self.speed_cache)
                classes_ts_prev = dict(self._disk_cache.get('classes_ts', {}))
                speeds_ts_prev = dict(self._disk_cache.get('speeds_ts', {}))

            data = {
                'classes': {k: v for k, v in cls_snap.items()
                            if not classes_ts_prev.get(k) or now - classes_ts_prev[k] < 86400},
                'speeds': {k: v for k, v in spd_snap.items()
                           if speeds_ts_prev.get(k) and now - speeds_ts_prev[k] < SPEED_CACHE_TTL},
                'classes_ts': dict(classes_ts_prev),
                'speeds_ts': dict(speeds_ts_prev),
            }
            data['classes_ts'].update({k: now for k in cls_snap})
            data['speeds_ts'].update({k: now for k in spd_snap})

            if len(meta_snap) > META_MEM_MAX:
                keep = int(META_MEM_MAX * 0.85)
                meta_snap = dict(list(meta_snap.items())[-keep:])
            data['meta'] = meta_snap

            if len(agg_snap) > AGG_LINES_MEM_MAX:
                keep = int(AGG_LINES_MEM_MAX * 0.85)
                agg_snap = dict(list(agg_snap.items())[-keep:])
            data['agg_lines'] = agg_snap

            if len(sc_snap) > SEARCH_CACHE_MAX:
                for k in list(sc_snap.keys())[:-SEARCH_CACHE_MAX]:
                    sc_snap.pop(k, None)
            data['search_cache'] = sc_snap
            data['search_cache_ver'] = SEARCH_CACHE_VERSION
            data['speed_full_ts'] = self._disk_cache.get('speed_full_ts', 0)
            data['spider_ver'] = __VERSION__
            data['spider_created'] = __CREATED__
            data['spider_modified'] = __MODIFIED__

            agg_disk = {}
            for k, v in self._agg_cat_disk_cache.items():
                if isinstance(v, (list, tuple)) and len(v) == 3:
                    ts, items, pc = v
                    if isinstance(ts, (int, float)) and now - ts < AGG_CAT_DISK_TTL and items:
                        agg_disk[k] = (ts, items, pc)
            if len(agg_disk) > AGG_CAT_DISK_MAX:
                oldest = sorted(agg_disk.keys(), key=lambda k: agg_disk[k][0])[:len(agg_disk) - AGG_CAT_DISK_MAX]
                for k in oldest:
                    agg_disk.pop(k, None)
            data['agg_cat_disk'] = agg_disk
            self._agg_cat_disk_cache = {k: (v[0], v[1], v[2]) for k, v in agg_disk.items()}

            if self._disk_cache.get('home_list'):
                data['home_list'] = self._disk_cache['home_list']
                data['home_ts'] = self._disk_cache.get('home_ts', 0)
            if self._disk_cache.get('home_refresh_ts'):
                data['home_refresh_ts'] = self._disk_cache['home_refresh_ts']

            path = self._disk_cache_path()
            tmp_path = path + '.tmp'
            with open(tmp_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False)
            try:
                os.replace(tmp_path, path)
            except Exception:
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False)
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass
            self._disk_cache = data
        except Exception:
            pass

    # ==================== 源排序 / 分层 ====================
    def _speed_key(self, s):
        sp = self.speed_cache.get(s['key'])
        return (0, sp) if sp is not None else (1, self._order.get(s['key'], 999))

    def sorted_sources(self):
        try:
            sig = tuple(self.speed_cache.get(s['key']) for s in SOURCES)
        except Exception:
            sig = None
        if self._sources_sig != sig or self._sources_sorted is None:
            self._sources_sorted = sorted(SOURCES, key=self._speed_key)
            self._sources_sig = sig
        return self._sources_sorted

    def _sources_by_tier(self, sources):
        fast, medium, slow, unknown = [], [], [], []
        for s in sources:
            sp = self.speed_cache.get(s['key'])
            if sp is None:
                unknown.append(s)
            elif sp < SPEED_FAST:
                fast.append(s)
            elif sp < SPEED_MEDIUM:
                medium.append(s)
            else:
                slow.append(s)
        fast.sort(key=lambda x: self.speed_cache.get(x['key'], 999))
        medium.sort(key=lambda x: self.speed_cache.get(x['key'], 999))
        slow.sort(key=lambda x: self.speed_cache.get(x['key'], 999))
        return fast, medium, slow, unknown

    def _is_blocked(self, category_name):
        return bool(category_name) and category_name.strip() in BLOCKED_CATEGORIES

    def _is_xml_source(self, source):
        if source.get('type') == 0:
            return True
        if source.get('type') == 1:
            return False
        api = source.get('api', '')
        return 'at/xml' in api or 'xml.php' in api or api.rstrip('/').endswith('/xml')

    # ==================== HTTP ====================
    def _get(self, source, timeout=5, retry=True, **params):
        attempts = 2 if retry else 1
        is_xml = self._is_xml_source(source)
        base_api = source['api'].split('?')[0]
        ck = source['key']
        if ck not in self._base_params_cache:
            bp = {}
            if '?' in source['api']:
                for k, v in parse_qs(urlparse(source['api']).query).items():
                    bp[k] = v[0]
            self._base_params_cache[ck] = bp
        base_params = self._base_params_cache[ck]

        for attempt in range(attempts):
            try:
                merged = dict(base_params)
                merged.update(params)
                r = self.sess.get(base_api, params=merged, timeout=timeout)
                if r.status_code != 200:
                    return {}
                text = r.text.strip()
                if not text:
                    return {}
                if is_xml or text.startswith(('<?xml', '<rss', '<root')):
                    return _parse_xml_to_dict(text)
                try:
                    return r.json()
                except Exception:
                    return _parse_xml_to_dict(text) if text.startswith('<') else {}
            except Exception:
                if attempt == 0:
                    continue
                return {}
        return {}

    # ==================== 集数识别 ====================
    @staticmethod
    def _parse_ep_text(remarks):
        if not remarks:
            return ''
        s = str(remarks).strip()
        if not s:
            return ''
        is_movie = bool(_EP_MOVIE_RE.search(s))
        m = _EP_UPDATE_SEASON_RE.search(s)
        if m:
            return f"更新至第{_CN_NUM.get(m.group(1), m.group(1))}季"
        m = _EP_UPDATE_EP_RE.search(s)
        if m:
            return f"更新至{m.group(1)}集"
        m = _EP_ALL_RE.search(s)
        if m:
            return f"全{m.group(1)}集"
        m = _EP_REV_ALL_RE.search(s)
        if m:
            return f"全{m.group(1)}集"
        m = _EP_TOTAL_RE.search(s)
        if m:
            return f"共{m.group(1)}集"
        if _EP_FINISH_RE.search(s):
            return '完结'
        if not is_movie and '全集' in s:
            return '全集'
        if is_movie:
            return ''
        m = _EP_SEASON_RE.search(s)
        if m:
            return f"第{_CN_NUM.get(m.group(1), m.group(1))}季"
        m = _EP_ONE_RE.search(s)
        return f"{m.group(1)}集" if m else ''

    # ==================== 元数据 ====================
    def _update_meta(self, src_key, vid, v):
        key = f"{src_key}|{vid}"
        existing = self._meta_cache.get(key, {}) or {}
        from_raw = str(v.get('vod_play_from', '') or '')
        url_raw = str(v.get('vod_play_url', '') or '')
        lines = len([x for x in from_raw.split('$$$') if x.strip()]) or \
                (len([x for x in url_raw.split('$$$') if x.strip()]) if url_raw else 0)
        eps, first_ep_name = 0, ''
        if url_raw:
            ep_list = [e for e in url_raw.split('$$$')[0].split('#') if e.strip()]
            eps = len(ep_list)
            if ep_list and '$' in ep_list[0]:
                first_ep_name = ep_list[0].split('$')[0]
        ep_text = self._parse_ep_text(v.get('vod_remarks', ''))
        if not ep_text and eps > 1:
            ep_text = f"全{eps}集"
        if eps <= 1:
            if any(x in first_ep_name for x in ('正片', 'HD', 'BD', 'TC', '高清', '抢先', '预告', '花絮')):
                ep_text = ''
            elif ep_text in ('全1集', '共1集', '1集'):
                ep_text = ''
        pic = str(v.get('vod_pic', '') or '').strip()
        if not _is_valid_pic_url(pic):
            pic = ''
        merged = {
            'lines': lines if lines else int(existing.get('lines', 0) or 0),
            'eps': eps if eps else int(existing.get('eps', 0) or 0),
            'ep_text': ep_text if ep_text else str(existing.get('ep_text', '') or ''),
            'pic': pic if pic else str(existing.get('pic', '') or ''),
        }
        if any(merged.values()):
            self._meta_cache[key] = merged
            self._cap_mem_dict('meta')

    def _batch_detail_fetch(self, group_map, deadline):
        if not group_map:
            return {}
        results = {}
        end_time = time.time() + deadline
        # ★ 短剧修复：detail 请求 timeout 下限提高
        timeout = max(2.0, min(3.5, deadline))

        def do_group(src_key, vids):
            src = self.by_key.get(src_key)
            if not src:
                return
            local = {}
            for i in range(0, len(vids), 80):
                if time.time() > end_time:
                    break
                j = self._get(src, timeout=timeout, retry=False,
                              ac='detail', ids=','.join(vids[i:i + 80]))
                if not j or not j.get('list'):
                    continue
                for vv in j['list']:
                    k = str(vv.get('vod_id', ''))
                    if k:
                        local[k] = vv
            results[src_key] = local

        ex = ThreadPoolExecutor(max_workers=min(16, max(1, len(group_map))))
        futs = [ex.submit(do_group, sk, vids) for sk, vids in group_map.items()]
        try:
            for _ in as_completed(futs, timeout=deadline + 1.5):
                pass
        except Exception:
            pass
        finally:
            try:
                ex.shutdown(wait=False)
            except Exception:
                pass
        return results

    def _batch_enrich_meta(self, pairs, deadline=2.0):
        if not pairs:
            return
        groups = {}
        for sk, v in pairs:
            vid = str(v.get('vod_id', '') or '')
            if not vid or not sk:
                continue
            if v.get('vod_play_url'):
                self._update_meta(sk, vid, v)
                continue
            if f"{sk}|{vid}" in self._meta_cache:
                continue
            groups.setdefault(sk, []).append((v, vid))
        if not groups:
            return
        vids_map = {sk: [vid for _, vid in arr] for sk, arr in groups.items()}
        details = self._batch_detail_fetch(vids_map, deadline)
        for sk, arr in groups.items():
            m = details.get(sk, {})
            for v, vid in arr:
                vv = m.get(vid)
                if vv:
                    self._update_meta(sk, vid, vv)
                    if not _is_valid_pic_url(v.get('vod_pic', '')) and _is_valid_pic_url(vv.get('vod_pic', '')):
                        v['vod_pic'] = vv.get('vod_pic', '')

    def _batch_enrich_pics(self, items, deadline=1.5):
        if not items:
            return
        groups = {}
        for item in items:
            if _is_valid_pic_url(item.get('vod_pic', '')):
                continue
            vid = item.get('vod_id', '')
            if not vid:
                continue
            parts = vid.split('|')
            if len(parts) >= 3 and parts[0] == AGGREGATE_KEY:
                sk, rid = parts[1], parts[2]
            elif len(parts) >= 2:
                sk, rid = parts[0], parts[1]
            else:
                continue
            meta = self._meta_cache.get(f"{sk}|{rid}")
            if meta and _is_valid_pic_url(meta.get('pic', '')):
                item['vod_pic'] = meta['pic']
                continue
            groups.setdefault(sk, []).append((item, rid))
        if not groups:
            return
        vids_map = {sk: [rid for _, rid in arr] for sk, arr in groups.items()}
        details = self._batch_detail_fetch(vids_map, deadline)
        for sk, arr in groups.items():
            m = details.get(sk, {})
            for item, rid in arr:
                if _is_valid_pic_url(item.get('vod_pic', '')):
                    continue
                vv = m.get(rid)
                if vv:
                    self._update_meta(sk, rid, vv)
                    p = vv.get('vod_pic', '') or ''
                    if _is_valid_pic_url(p):
                        item['vod_pic'] = p

    def _smart_enrich_pics(self, items, first_batch=None, first_deadline=0.8, bg_deadline=2.0):
        if not items:
            return
        need_pic = [it for it in items if not _is_valid_pic_url(it.get('vod_pic', ''))]
        if not need_pic:
            return
        n = len(need_pic)
        batch_n = n if first_batch is None else max(0, int(first_batch))
        head, tail = (need_pic, []) if batch_n >= n else (need_pic[:batch_n], need_pic[batch_n:])
        if head and first_deadline > 0:
            try:
                self._batch_enrich_pics(head, deadline=first_deadline)
            except Exception:
                pass
        remaining = [it for it in (tail + head) if not _is_valid_pic_url(it.get('vod_pic', ''))]
        if not remaining:
            if head:
                self._refresh_pic_in_cache()
            return

        def bg_worker():
            try:
                time.sleep(0.15)
                pending, no_progress, rounds = remaining, 0, 0
                while pending and rounds < 20:
                    rounds += 1
                    before = len(pending)
                    try:
                        self._batch_enrich_pics(pending, deadline=bg_deadline)
                    except Exception:
                        pass
                    pending = [it for it in pending if not _is_valid_pic_url(it.get('vod_pic', ''))]
                    self._refresh_pic_in_cache()
                    if len(pending) >= before:
                        no_progress += 1
                        if no_progress >= 3:
                            break
                    else:
                        no_progress = 0
                self._refresh_pic_in_cache()
                self._save_disk_cache()
            except Exception:
                pass
        threading.Thread(target=bg_worker, daemon=True).start()

    def _refresh_pic_in_cache(self):
        now = time.time()
        if now - self._last_pic_refresh < PIC_REFRESH_MIN_GAP:
            return
        self._last_pic_refresh = now

        def _pick(item):
            if _is_valid_pic_url(item.get('vod_pic', '')):
                return False
            vid = item.get('vod_id', '')
            if not vid:
                return False
            parts = vid.split('|')
            if len(parts) >= 3 and parts[0] == AGGREGATE_KEY:
                sk, rid = parts[1], parts[2]
            elif len(parts) >= 2:
                sk, rid = parts[0], parts[1]
            else:
                return False
            meta = self._meta_cache.get(f"{sk}|{rid}")
            if meta and _is_valid_pic_url(meta.get('pic', '')):
                item['vod_pic'] = meta['pic']
                return True
            return False

        try:
            with self._cache_lock:
                for q in list(self._search_cache.keys()):
                    items = self._search_cache[q] or []
                    if any(_pick(it) for it in items):
                        self._search_cache[q] = items
            with self._agg_cat_lock:
                for ck in list(self._agg_cat_cache.keys()):
                    try:
                        ts, items, pc = self._agg_cat_cache[ck]
                    except Exception:
                        continue
                    if any(_pick(it) for it in items):
                        self._agg_cat_cache[ck] = (ts, items, pc)
                for ck in list(self._agg_cat_disk_cache.keys()):
                    try:
                        ts, items, pc = self._agg_cat_disk_cache[ck]
                    except Exception:
                        continue
                    if any(_pick(it) for it in items):
                        self._agg_cat_disk_cache[ck] = (ts, items, pc)
            home_list = self._disk_cache.get('home_list')
            if isinstance(home_list, list) and home_list:
                if any(_pick(it) for it in home_list):
                    self._disk_cache['home_list'] = home_list
        except Exception:
            pass

    # ==================== 聚合线路统计 ====================
    @staticmethod
    def _norm_key(name):
        return _WS_RE.sub('', str(name or '')).lower()

    def _get_agg_lines(self, name):
        k = self._norm_key(name)
        return int(self._agg_lines_cache.get(k, 0) or 0) if k else 0

    def _set_agg_lines(self, name, total):
        k = self._norm_key(name)
        if k and total > 0:
            old = int(self._agg_lines_cache.get(k, 0) or 0)
            if total >= old:
                self._agg_lines_cache[k] = int(total)
                self._cap_mem_dict('agg_lines')

    def _replace_line_prefix(self, remarks, total):
        s = str(remarks or '').strip()
        if total <= 0:
            return s
        if _LINE_PREFIX_RE.match(s):
            return _LINE_PREFIX_RE.sub(f'{total}线', s, count=1)
        return f'{total}线·{s}' if s else f'{total}线'

    def _apply_agg_lines_to_cache(self, name, total):
        k = self._norm_key(name)
        if not k or total <= 0:
            return
        try:
            with self._cache_lock:
                for q in list(self._search_cache.keys()):
                    items = self._search_cache[q] or []
                    changed = False
                    for it in items:
                        if self._norm_key(it.get('vod_name', '')) == k:
                            nr = self._replace_line_prefix(it.get('vod_remarks', ''), total)
                            if nr != it.get('vod_remarks'):
                                it['vod_remarks'] = nr
                                changed = True
                    if changed:
                        self._search_cache[q] = items
            with self._agg_cat_lock:
                for ck in list(self._agg_cat_cache.keys()):
                    try:
                        ts, items, pc = self._agg_cat_cache[ck]
                    except Exception:
                        continue
                    changed = False
                    for it in items:
                        if self._norm_key(it.get('vod_name', '')) == k:
                            nr = self._replace_line_prefix(it.get('vod_remarks', ''), total)
                            if nr != it.get('vod_remarks'):
                                it['vod_remarks'] = nr
                                changed = True
                    if changed:
                        self._agg_cat_cache[ck] = (ts, items, pc)
                for ck in list(self._agg_cat_disk_cache.keys()):
                    try:
                        ts, items, pc = self._agg_cat_disk_cache[ck]
                    except Exception:
                        continue
                    changed = False
                    for it in items:
                        if self._norm_key(it.get('vod_name', '')) == k:
                            nr = self._replace_line_prefix(it.get('vod_remarks', ''), total)
                            if nr != it.get('vod_remarks'):
                                it['vod_remarks'] = nr
                                changed = True
                    if changed:
                        self._agg_cat_disk_cache[ck] = (ts, items, pc)
        except Exception:
            pass

    def _count_one_source_lines(self, s, name):
        try:
            is_adult = _is_adult_source(s)
            t_list = 4.0 if is_adult else 2.0
            t_detail = 4.0 if is_adult else 2.0
            d = self._get(s, retry=False, timeout=t_list, ac='list', wd=name, key=name)
            if not d or not d.get('list'):
                return 0
            total = 0
            detail_done = 0
            for v in d['list'][:10]:
                if not _name_match_loose(v.get('vod_name', ''), name):
                    continue
                url_raw = str(v.get('vod_play_url', '') or '')
                from_raw = str(v.get('vod_play_from', '') or '')
                if url_raw:
                    cnt = len([x for x in from_raw.split('$$$') if x.strip()])
                    if not cnt:
                        cnt = len([x for x in url_raw.split('$$$') if x.strip()])
                    total += cnt
                    break
                else:
                    if detail_done >= 1:
                        continue
                    detail_done += 1
                    vid = str(v.get('vod_id', '') or '')
                    if vid:
                        d2 = self._get(s, retry=False, timeout=t_detail, ac='detail', ids=vid)
                        if d2 and d2.get('list'):
                            v2 = d2['list'][0]
                            f2 = str(v2.get('vod_play_from', '') or '')
                            u2 = str(v2.get('vod_play_url', '') or '')
                            total += (len([x for x in f2.split('$$$') if x.strip()]) or
                                      len([x for x in u2.split('$$$') if x.strip()]))
                    break
            return total
        except Exception:
            return 0

    def _count_total_lines_across_sources(self, name, adult_only=None):
        if not name:
            return 0
        total = 0
        if adult_only is True:
            total_timeout = BG_LINE_ADULT_TIMEOUT
        else:
            total_timeout = BG_LINE_TIMEOUT
        try:
            sources = self.sorted_sources()
            if adult_only is True:
                sources = [s for s in sources if _is_adult_source(s)]
            elif adult_only is False:
                sources = [s for s in sources if not _is_adult_source(s)]
            with ThreadPoolExecutor(max_workers=BG_LINE_WORKERS) as executor:
                futures = [executor.submit(self._count_one_source_lines, s, name) for s in sources]
                for f in as_completed(futures, timeout=total_timeout):
                    try:
                        total += f.result(timeout=1)
                    except Exception:
                        pass
        except Exception:
            pass
        return total

    def _bg_collect_agg_lines(self, names):
        if not names:
            return
        unique, seen = [], set()
        for item in names:
            if isinstance(item, (tuple, list)) and len(item) >= 2:
                nm, adult_only = item[0], item[1]
            else:
                nm, adult_only = item, None
            k = self._norm_key(nm)
            if not k or k in seen or k in self._agg_lines_cache:
                continue
            seen.add(k)
            unique.append((nm, adult_only))
        if not unique:
            return

        def collect_one(pair):
            nm, adult_only = pair
            try:
                total = self._count_total_lines_across_sources(nm, adult_only=adult_only)
                if total > 0:
                    self._set_agg_lines(nm, total)
                    self._apply_agg_lines_to_cache(nm, total)
            except Exception:
                pass

        with ThreadPoolExecutor(max_workers=BG_LINE_VIDEO_WORKERS) as ex:
            futures = [ex.submit(collect_one, pair) for pair in unique[:BG_LINE_VIDEO_BATCH]]
            try:
                for f in as_completed(futures, timeout=BG_LINE_ADULT_TIMEOUT + 15):
                    try:
                        f.result()
                    except Exception:
                        pass
            except Exception:
                pass
        self._save_disk_cache()

    def _prepare_agg_lines_need(self, raw_items):
        if not raw_items:
            return []
        name_types = {}
        for s, v in raw_items:
            nm = v.get('vod_name', '') or ''
            if not nm:
                continue
            name_types.setdefault(nm, set()).add(_is_adult_source(s))
        need = []
        for nm, types in name_types.items():
            if self._get_agg_lines(nm) > 0:
                continue
            if types == {True}:
                need.append((nm, True))
            elif types == {False}:
                need.append((nm, False))
            else:
                need.append((nm, None))
        return need

    # ==================== 格式化 ====================
    def _resolve_pic(self, initial_pic, src_key, rid):
        if _is_valid_pic_url(initial_pic):
            return initial_pic
        meta = self._meta_cache.get(f"{src_key}|{rid}")
        if meta and _is_valid_pic_url(meta.get('pic', '')):
            return meta['pic']
        return initial_pic if initial_pic else ''

    def _fmt_single_source(self, v, src_key):
        src_name = self.by_key.get(src_key, {}).get('name', '')
        vid = str(v.get('vod_id', ''))
        remarks_raw = str(v.get('vod_remarks', '') or '').strip()
        if src_name and remarks_raw:
            remarks = f"{src_name}·{remarks_raw}"
        elif src_name:
            remarks = src_name
        else:
            remarks = remarks_raw
        pic = self._resolve_pic(v.get('vod_pic', '') or '', src_key, vid)
        return {
            'vod_id': f"{src_key}|{vid}",
            'vod_name': v.get('vod_name', ''),
            'vod_pic': pic,
            'vod_remarks': remarks,
            'vod_actor': v.get('vod_actor', ''),
            'vod_year': v.get('vod_year', ''),
        }

    def _build_page_result(self, items, page, pagecount, total, limit=30, filters=None, allow_extend=True):
        page = max(1, int(page or 1))
        pagecount = max(1, int(pagecount or 1))
        total = int(total or 0)
        if not items:
            pagecount = max(1, page - 1) if page > 1 else max(1, pagecount)
        else:
            if pagecount < page:
                pagecount = page
            if allow_extend and pagecount <= page:
                pagecount = page + 1
            if total <= 0:
                total = (page - 1) * limit + len(items)
        result = {'list': items, 'page': page, 'pagecount': pagecount, 'limit': limit, 'total': total}
        if filters:
            result['filters'] = filters
        return result

    # ==================== 分类/类型匹配 ====================
    def _get_categories(self, source, fast=False):
        key = source['key']
        if key in self.class_cache:
            return self.class_cache[key]
        try:
            d = self._get(source, timeout=2.5 if fast else 4, retry=not fast, ac='list', pg=1)
            classes = d.get('class', []) or d.get('classes', [])
            if not classes and not fast:
                d2 = self._get(source, timeout=3, ac='videolist', pg=1)
                classes = d2.get('class', []) or d2.get('classes', [])
                if not classes:
                    classes = self._get(source, timeout=3).get('class', []) or []
            cats, seen = [], set()
            for c in classes:
                tid = c.get('type_id', '') or c.get('typeId', '') or c.get('id', '')
                tname = c.get('type_name', '') or c.get('typeName', '') or c.get('name', '')
                if tid and tname and not self._is_blocked(tname):
                    tv = str(tid)
                    if tv not in seen:
                        seen.add(tv)
                        cats.append({'v': tv, 'n': str(tname)})
            if cats:
                self.class_cache[key] = cats
            return cats
        except Exception:
            return []

    def _get_generic_categories(self):
        try:
            sig = (tuple(sorted(self.class_cache.keys())),
                   sum(len(v or []) for v in self.class_cache.values()))
        except Exception:
            sig = None
        if self._generic_cats_cache is not None and sig == self._generic_cats_sig:
            return self._generic_cats_cache
        counter = Counter()
        for k, cats in self.class_cache.items():
            if k == AGGREGATE_KEY:
                continue
            for c in cats:
                n = c.get('n', '')
                if n and not self._is_blocked(n):
                    counter[n] += 1
        common = sorted([(n, cnt) for n, cnt in counter.items() if cnt >= 2], key=lambda x: (-x[1], x[0]))
        self._generic_cats_cache = [{'v': n, 'n': n} for n, _ in common[:40]]
        self._generic_cats_sig = sig
        return self._generic_cats_cache

    def _invalidate_generic_cache(self):
        self._generic_cats_cache = None
        self._generic_cats_sig = None

    def _match_cate(self, type_name, cate, adult_mode=False):
        if not cate or cate == '全部':
            return True
        tn = str(type_name or '').strip()
        if not tn:
            return False
        if cate in EROTIC_ALIASES:
            if _is_erotic_type(tn):
                return True
            if adult_mode and any(k in tn for k in ADULT_COMMON_CATS):
                return True
            return False
        if cate == '电影':
            return not any(x in tn for x in ('电视剧', '连续剧', '短剧', '漫剧', '综艺', '动漫', '动画'))
        if cate == '电视剧':
            if '电影' in tn or '剧场版' in tn:
                return False
            return not any(x in tn for x in ('短剧', '漫剧', '动漫', '动画', '综艺', '纪录'))
        if cate == '动漫':
            return any(x in tn for x in ('动漫', '动画', '番', '漫'))
        # ★ 短剧：宽泛关键词匹配
        if cate == '短剧':
            return any(x in tn for x in (
                '短剧', '漫剧', '擦边剧', '擦边短剧', 'AI漫剧', 'AI剧', '爽剧',
                '竖屏剧', '竖屏短剧', '微短剧', '抖音短剧', '快手短剧', '小程序剧'))
        if cate == '综艺':
            return any(x in tn for x in ('综艺', '真人秀', '脱口秀', '访谈', '演唱会', '晚会'))
        return any(kw in tn for kw in CATE_KEYWORDS.get(cate, []))

    def _keyword_match(self, text, filter_val):
        # ★ 短剧：支持剧情关键词
        if not text or not filter_val:
            return False
        kws = STRONG_FILTER_KEYWORDS.get(filter_val) \
              or DUANJU_PLOT_KEYWORDS.get(filter_val, [filter_val])
        t = str(text)
        return any(kw in t for kw in kws)

    def _match_area(self, vod_area, area_sel):
        if area_sel in vod_area or vod_area in area_sel:
            return True
        if area_sel in ('国产', '大陆'):
            return any(x in vod_area for x in ('大陆', '中国', '内地', '国产', '华语', '普通话'))
        if area_sel == '欧美':
            return any(x in vod_area for x in ('美国', '英国', '法国', '德国', '欧美', '加拿大',
                                                '西班牙', '意大利', '澳大利亚', '荷兰', '俄罗斯'))
        if area_sel == '日韩':
            return any(x in vod_area for x in ('日本', '韩国', '日韩'))
        if area_sel == '港台':
            return any(x in vod_area for x in ('香港', '台湾', '港台'))
        if area_sel == '其他':
            return not any(x in vod_area for x in (
                '大陆', '中国', '内地', '香港', '台湾', '港台',
                '美国', '英国', '法国', '德国', '欧美', '日本', '韩国', '日韩', '泰国'))
        return False

    def _match_year(self, vod_year, year_sel):
        if year_sel == '更早':
            try:
                y = int(re.sub(r'\D', '', vod_year)[:4] or 0)
                return (y and y < 2000) or True
            except Exception:
                return True
        return year_sel in vod_year

    def _filter_vod(self, v, cate_sel, sub_sel, area_sel, year_sel, adult_mode=False):
        type_name = str(v.get('vod_class', '') or v.get('type_name', '') or '')
        vod_name = str(v.get('vod_name', '') or '')

        if cate_sel and cate_sel != '全部':
            ok = False
            if type_name and self._match_cate(type_name, cate_sel, adult_mode):
                ok = True
            elif self._keyword_match(vod_name, cate_sel) or self._keyword_match(type_name, cate_sel):
                ok = True
            if not ok:
                return False

        if sub_sel and sub_sel != '全部':
            ok = False
            if type_name and _sub_type_match(sub_sel, type_name):
                ok = True
            elif self._keyword_match(vod_name, sub_sel):
                ok = True
            if not ok:
                return False

        if area_sel and area_sel != '全部':
            vod_area = str(v.get('vod_area', '') or '')
            if vod_area and not self._match_area(vod_area, area_sel):
                return False

        if year_sel and year_sel != '全部':
            vod_year = str(v.get('vod_year', '') or '')
            if vod_year and not self._match_year(vod_year, year_sel):
                return False

        return True

    def _filter_with_fallback(self, items, cate_sel, sub_sel, area_sel, year_sel, adult_mode=False):
        if not items:
            return items
        if not (cate_sel or sub_sel or area_sel or year_sel):
            return items

        strict = [v for v in items if self._filter_vod(v, cate_sel, sub_sel, area_sel, year_sel, adult_mode)]
        if strict:
            return strict

        if year_sel:
            r = [v for v in items if self._filter_vod(v, cate_sel, sub_sel, area_sel, '', adult_mode)]
            if r:
                return r

        if area_sel:
            r = [v for v in items if self._filter_vod(v, cate_sel, sub_sel, '', '', adult_mode)]
            if r:
                return r

        if year_sel or area_sel:
            r = [v for v in items if self._filter_vod(v, cate_sel, sub_sel, '', '', adult_mode)]
            if r:
                return r

        if cate_sel or sub_sel:
            r = []
            for v in items:
                name = str(v.get('vod_name', '') or '')
                type_name = str(v.get('vod_class', '') or v.get('type_name', '') or '')
                actor = str(v.get('vod_actor', '') or '')
                # ★ 修复：短剧简介/演员往往含剧情词（如"闪婚""重生"）
                content = str(v.get('vod_content', '') or v.get('vod_blurb', '') or '')[:300]
                text = name + '|' + type_name + '|' + actor + '|' + content
                matched = False
                if cate_sel:
                    kws = STRONG_FILTER_KEYWORDS.get(cate_sel) \
                          or DUANJU_PLOT_KEYWORDS.get(cate_sel, [cate_sel])
                    if any(kw in text for kw in kws):
                        matched = True
                if not matched and sub_sel:
                    kws = STRONG_FILTER_KEYWORDS.get(sub_sel) \
                          or DUANJU_PLOT_KEYWORDS.get(sub_sel, [sub_sel])
                    if any(kw in text for kw in kws):
                        matched = True
                if matched:
                    r.append(v)
            if r:
                return r

        return []

    def _find_cate_ids(self, src, cate, adult_mode=False):
        if not cate or cate == '全部':
            return []
        return [c['v'] for c in self._get_categories(src) if self._match_cate(c['n'], cate, adult_mode)]

    # ==================== 聚合筛选 ====================
    def _build_aggregate_filters(self):
        def opt(names):
            return [{'n': x, 'v': x} for x in names]
        return [
            {'key': 'source', 'name': '来源', 'value': opt(AGG_FILTERS['source'])},
            {'key': 'cate', 'name': '类型', 'value': opt(AGG_FILTERS['cate'])},
            {'key': 'sub', 'name': '子类', 'value': opt(AGG_SUB_FILTERS)},
            {'key': 'area', 'name': '地区', 'value': opt(AGG_FILTERS['area'])},
            {'key': 'year', 'name': '年份', 'value': opt(AGG_FILTERS['year'])},
            {'key': 'rank', 'name': '榜单', 'value': AGG_RANK_OPTIONS},
            {'key': 'sort', 'name': '排序', 'value': opt(AGG_FILTERS['sort'])},
        ]

    # ★ 短剧：专属筛选面板
    def _build_duanju_filters(self):
        def opt(names):
            return [{'n': x, 'v': x} for x in names]
        return [
            {'key': 'source', 'name': '来源', 'value': opt(AGG_FILTERS['source'])},
            {'key': 'sub', 'name': '剧情', 'value': opt(DUANJU_PLOT_FILTERS)},
            {'key': 'area', 'name': '地区', 'value': opt(AGG_FILTERS['area'])},
            {'key': 'year', 'name': '年份', 'value': opt(AGG_FILTERS['year'])},
            {'key': 'rank', 'name': '榜单', 'value': AGG_RANK_OPTIONS},
            {'key': 'sort', 'name': '排序', 'value': opt(AGG_FILTERS['sort'])},
        ]

    def _extract_agg_params(self, extend):
        keys = ('source', 'cate', 'sub', 'area', 'year', 'rank', 'sort')
        if isinstance(extend, dict):
            vals = {k: str(extend.get(k, '') or '') for k in keys}
        elif isinstance(extend, str):
            vals = {k: '' for k in keys}
            vals['cate'] = extend
        else:
            vals = {k: '' for k in keys}
        clears = {'source': '全部', 'cate': '全部', 'sub': '全部',
                  'area': '全部', 'year': '全部', 'sort': '默认'}
        for k, dv in clears.items():
            if vals.get(k) == dv:
                vals[k] = ''
        by_param = {'hot': 'hits', 'score': 'score', 'new': 'time'}.get(vals['rank'], '')
        if not by_param:
            by_param = {'最新': 'time', '最热': 'hits'}.get(vals['sort'], '')
        return (vals['source'], vals['cate'], vals['sub'], vals['area'],
                vals['year'], by_param, vals['rank'])

    def _keyword_search_source(self, source, cate_sel, sub_sel, page, by_param, duanju_mode=False):
        kws = []
        # ★ 修复：剧情关键词优先（短剧模式下 sub_sel 才是核心筛选条件）
        if sub_sel:
            sub_kws = STRONG_FILTER_KEYWORDS.get(sub_sel) \
                      or DUANJU_PLOT_KEYWORDS.get(sub_sel) or [sub_sel]
            kws.extend(sub_kws)
        if cate_sel:
            kws.extend(STRONG_FILTER_KEYWORDS.get(cate_sel, [cate_sel]))
        if cate_sel and cate_sel not in kws:
            kws.append(cate_sel)
        if sub_sel and sub_sel not in kws:
            kws.append(sub_sel)
        seen_kw, unique_kws = set(), []
        for kw in kws:
            kw = str(kw).strip()
            if kw and len(kw) >= 2 and kw not in seen_kw:
                seen_kw.add(kw)
                unique_kws.append(kw)
        if not unique_kws:
            return None
        top_n = 4 if duanju_mode else KW_SEARCH_TOP_N
        search_kws = unique_kws[:top_n]
        merged = {'list': [], 'pagecount': 1, 'total': 0}
        seen_ids = set()

        def do_search(kw):
            params = {'ac': 'list', 'pg': page, 'page': page, 'wd': kw, 'key': kw}
            if by_param:
                params['by'] = by_param
            return self._get(source, timeout=AGG_CAT_HTTP_TIMEOUT, retry=False, **params)

        try:
            with ThreadPoolExecutor(max_workers=len(search_kws)) as ex:
                fs = [ex.submit(do_search, kw) for kw in search_kws]
                for f in as_completed(fs, timeout=AGG_CAT_HTTP_TIMEOUT + 2.0):
                    try:
                        r = f.result()
                        if r and r.get('list'):
                            for v in r['list']:
                                vid = str(v.get('vod_id', ''))
                                if vid and vid not in seen_ids:
                                    seen_ids.add(vid)
                                    merged['list'].append(v)
                            try:
                                pc = int(r.get('pagecount', 1) or 1)
                                if pc > merged['pagecount']:
                                    merged['pagecount'] = pc
                            except Exception:
                                pass
                    except Exception:
                        pass
        except Exception:
            pass
        return merged if merged['list'] else None

    def _make_fetch_one(self, page, cate_sel, sub_sel, area_sel, year_sel, by_param,
                        cate_ids_cache, mode='normal', duanju_mode=False):
        def _single_t_fetch(src, tid):
            params = {'ac': 'list', 'pg': page, 'page': page, 't': tid}
            if by_param:
                params['by'] = by_param
            return self._get(src, timeout=AGG_CAT_HTTP_TIMEOUT, retry=False, **params)

        def fetch_one(s):
            src_adult = _is_adult_source(s)
            if mode == 'all':
                adult_mode = src_adult
            elif mode == 'adult':
                adult_mode = True
            else:
                adult_mode = False

            local_tids = []

            if cate_sel:
                matched = cate_ids_cache.get(s['key'])
                if matched is None:
                    cats = self.class_cache.get(s['key'])
                    if cats:
                        matched = [c['v'] for c in cats
                                   if self._match_cate(c['n'], cate_sel, adult_mode)]
                        cate_ids_cache[s['key']] = matched
                    else:
                        matched = []
                if matched:
                    if sub_sel:
                        cats = self.class_cache.get(s['key']) or []
                        local_tids = [c['v'] for c in cats
                                      if c['v'] in matched and _sub_type_match(sub_sel, c['n'])][:MULTI_TID_LIMIT]
                    if not local_tids:
                        local_tids = matched[:MULTI_TID_LIMIT]
            elif sub_sel:
                cats = self.class_cache.get(s['key'])
                if cats:
                    local_tids = [c['v'] for c in cats
                                  if _sub_type_match(sub_sel, c['n'])][:MULTI_TID_LIMIT]

            if local_tids:
                if len(local_tids) == 1:
                    d = _single_t_fetch(s, local_tids[0])
                else:
                    merged = {'list': [], 'pagecount': 1, 'total': 0}
                    try:
                        with ThreadPoolExecutor(max_workers=len(local_tids)) as t_ex:
                            t_fs = [t_ex.submit(_single_t_fetch, s, tid) for tid in local_tids]
                            for tf in as_completed(t_fs, timeout=AGG_CAT_HTTP_TIMEOUT + 2):
                                try:
                                    r = tf.result()
                                    if r:
                                        merged['list'].extend(r.get('list', []) or [])
                                        try:
                                            pc = int(r.get('pagecount', 1) or 1)
                                            if pc > merged['pagecount']:
                                                merged['pagecount'] = pc
                                        except Exception:
                                            pass
                                except Exception:
                                    pass
                    except Exception:
                        pass
                    d = merged

                # ★ 修复：短剧剧情筛选 = 分类结果（按剧情匹配）+ 剧情关键词搜索，双路合并
                if duanju_mode and sub_sel:
                    result_items = []
                    seen_ids = set()

                    def _name_hit(v):
                        return self._keyword_match(str(v.get('vod_name', '') or ''), sub_sel)

                    # 路 1：短剧分类拉回的结果（本身就是短剧），只要片名/分类含剧情词
                    if d and d.get('list'):
                        for v in d['list']:
                            vid = str(v.get('vod_id', '') or '')
                            if not vid:
                                continue
                            vname = str(v.get('vod_name', '') or '')
                            vtype = str(v.get('vod_class', '') or v.get('type_name', '') or '')
                            if _sub_type_match(sub_sel, vtype) or _name_hit(v):
                                if vid not in seen_ids:
                                    seen_ids.add(vid)
                                    result_items.append(v)

                    # 路 2：剧情关键词搜索（各站搜索接口补充，片名含剧情词即收）
                    kw_d = self._keyword_search_source(s, cate_sel, sub_sel, page,
                                                       by_param, duanju_mode=True)
                    if kw_d and kw_d.get('list'):
                        for v in kw_d['list']:
                            vid = str(v.get('vod_id', '') or '')
                            if not vid or vid in seen_ids:
                                continue
                            vname = str(v.get('vod_name', '') or '')
                            # 短剧特征：片名含剧情词 + 片名长度 <= 20（排除长片名电影）
                            if _name_hit(v) and 0 < len(vname) <= 20:
                                seen_ids.add(vid)
                                result_items.append(v)

                    # area/year 辅助过滤
                    if area_sel or year_sel:
                        result_items = self._filter_with_fallback(
                            result_items, '', '', area_sel, year_sel, adult_mode)

                    merged_d = {
                        'list': result_items,
                        'pagecount': max((d or {}).get('pagecount', 1) or 1,
                                         (kw_d or {}).get('pagecount', 1) or 1),
                        'total': len(result_items),
                    }
                    return s, merged_d, '__duanju_merge__'

                # 非短剧剧情筛选，或短剧但未选剧情：走原逻辑
                if d and d.get('list') and (area_sel or year_sel):
                    d['list'] = self._filter_with_fallback(
                        d['list'], '', sub_sel, area_sel, year_sel, adult_mode)
                return s, d, ''

            if cate_sel or sub_sel:
                d = self._keyword_search_source(s, cate_sel, sub_sel, page, by_param,
                                                duanju_mode=duanju_mode)
                if d and d.get('list'):
                    if duanju_mode:
                        d['list'] = self._filter_with_fallback(
                            d['list'], '', sub_sel, area_sel, year_sel, adult_mode)
                        if d['list']:
                            short = [v for v in d['list']
                                     if self._match_cate(
                                         v.get('vod_class', '') or v.get('type_name', ''),
                                         '短剧', adult_mode)
                                     or self._keyword_match(v.get('vod_name', ''), '短剧')]
                            if short:
                                d['list'] = short
                    else:
                        d['list'] = self._filter_with_fallback(
                            d['list'], cate_sel, sub_sel, area_sel, year_sel, adult_mode)
                    return s, d, '__kw__'

            params = {'ac': 'list', 'pg': page, 'page': page}
            if by_param:
                params['by'] = by_param
            d = self._get(s, timeout=AGG_CAT_HTTP_TIMEOUT, retry=False, **params)
            if d and d.get('list'):
                d['list'] = self._filter_with_fallback(
                    d['list'], cate_sel, sub_sel, area_sel, year_sel, adult_mode)
            return s, d, '__fallback__'
        return fetch_one

    # ==================== 聚合分类 ====================
    def _aggregate_category(self, page, extend=None, duanju_mode=False):
        source_sel, cate_sel, sub_sel, area_sel, year_sel, by_param, rank_sel = \
            self._extract_agg_params(extend)

        # ★ 短剧：强制分类为"短剧"
        if duanju_mode:
            cate_sel = '短剧'

        should_update = page == 1
        if not should_update:
            if isinstance(extend, dict) and any(extend.get(k) for k in AGG_FILTER_KEYS):
                should_update = True
            elif isinstance(extend, str) and extend:
                should_update = True
        if should_update:
            raw = {}
            if isinstance(extend, dict):
                for k in AGG_FILTER_KEYS:
                    if k in extend and extend[k] not in ('', None):
                        raw[k] = extend[k]
            elif isinstance(extend, str) and extend:
                raw['cate'] = extend
            if duanju_mode:
                raw['cate'] = '短剧'
                self._last_duanju_params = raw
            else:
                self._last_agg_params = raw

        mode = _source_mode(source_sel, cate_sel, sub_sel)
        ck_mode = {'normal': 'N', 'adult': 'A', 'all': 'X'}[mode]
        if duanju_mode:
            ck = f"D|{ck_mode}|{cate_sel}|{sub_sel or ''}|{area_sel or ''}|{year_sel or ''}|{by_param or ''}|{page}"
        else:
            ck = f"{ck_mode}|{cate_sel or ''}|{sub_sel or ''}|{area_sel or ''}|{year_sel or ''}|{by_param or ''}|{page}"

        now = time.time()
        if ck in self._agg_cat_disk_cache:
            ts_d, items_d, pc_d = self._agg_cat_disk_cache[ck]
            if now - ts_d < AGG_CAT_DISK_TTL and items_d:
                self._smart_enrich_pics(items_d, first_batch=0, first_deadline=0, bg_deadline=2.0)
                return [dict(it) for it in items_d], max(pc_d, page)

        with self._agg_cat_lock:
            cached = self._agg_cat_cache.get(ck)
        if cached:
            ts, cached_items, cached_pc = cached
            ttl = AGG_CAT_CACHE_TTL if page <= 3 else AGG_CAT_CACHE_PAGE_TTL
            if time.time() - ts < ttl and cached_items:
                self._smart_enrich_pics(cached_items, first_batch=0, first_deadline=0, bg_deadline=2.0)
                return [dict(it) for it in cached_items], max(cached_pc, page)

        all_sources = self.sorted_sources()
        if mode == 'adult':
            sources = [s for s in all_sources if _is_adult_source(s)]
        elif mode == 'normal':
            sources = [s for s in all_sources if not _is_adult_source(s)]
        else:
            sources = list(all_sources)

        has_filter = bool(cate_sel or sub_sel or area_sel or year_sel or by_param)
        target_sources = sources[:(AGG_CAT_SOURCE_LIMIT_FILTERED if has_filter else AGG_CAT_SOURCE_LIMIT_ALL)]

        if cate_sel or sub_sel:
            missing = [s for s in target_sources if s['key'] not in self.class_cache]
            if missing:
                threading.Thread(target=self._bg_prefetch_categories,
                                 args=(missing,), daemon=True).start()

        raw_items, seen_vod, results = [], set(), []
        cate_ids_cache = {}
        fetch_one = self._make_fetch_one(page, cate_sel, sub_sel, area_sel, year_sel,
                                          by_param, cate_ids_cache, mode=mode,
                                          duanju_mode=duanju_mode)

        thresholds = AGG_CAT_THRESHOLDS_FIRST if page == 1 else AGG_CAT_THRESHOLDS_PAGE
        hard_deadline = thresholds[-1][0]

        start = time.time()
        executor = ThreadPoolExecutor(max_workers=AGG_CAT_WORKERS)
        futures = {executor.submit(fetch_one, s): s for s in target_sources}
        processed = set()
        early_break = False

        def _collect_one(s, d, local_tid):
            if not d or not d.get('list'):
                return
            results.append(d)
            src_adult = _is_adult_source(s)
            for v in d.get('list', []):
                type_name = v.get('vod_class', '') or v.get('type_name', '')
                if self._is_blocked(type_name):
                    continue
                # ★ 修复：合并结果已按剧情过滤，跳过 _filter_vod 避免误杀
                if local_tid == '__duanju_merge__':
                    pass
                elif local_tid == '' or local_tid is None:
                    if not self._filter_vod(v, cate_sel, sub_sel, area_sel, year_sel, src_adult):
                        continue
                vid = str(v.get('vod_id', '') or '')
                if not vid:
                    continue
                dedup = f"{s['key']}|{vid}"
                if dedup in seen_vod:
                    continue
                seen_vod.add(dedup)
                raw_items.append((s, v))

        try:
            for future in as_completed(futures, timeout=hard_deadline + 2):
                s = futures[future]
                processed.add(future)
                try:
                    _, d, local_tid = future.result(timeout=1)
                    _collect_one(s, d, local_tid)
                except Exception:
                    continue
                elapsed = time.time() - start
                for dl, need in thresholds:
                    if elapsed >= dl and len(raw_items) >= need:
                        early_break = True
                        break
                if early_break:
                    break
        except Exception:
            pass
        finally:
            for future, s in futures.items():
                if future in processed or not future.done():
                    continue
                processed.add(future)
                try:
                    _, d, local_tid = future.result(timeout=0)
                    _collect_one(s, d, local_tid)
                except Exception:
                    pass

        remaining = {f: s for f, s in futures.items() if f not in processed}
        if remaining:
            try:
                threading.Thread(
                    target=self._bg_collect_agg_remaining,
                    args=(executor, remaining, set(seen_vod), page, extend,
                          cate_sel, sub_sel, area_sel, year_sel, by_param, mode, ck),
                    daemon=True
                ).start()
            except Exception:
                try:
                    executor.shutdown(wait=False)
                except Exception:
                    pass
        else:
            try:
                executor.shutdown(wait=False)
            except Exception:
                pass

        if raw_items:
            def bg_meta():
                try:
                    self._batch_enrich_meta([(s['key'], v) for s, v in raw_items], deadline=2.5)
                    self._save_disk_cache()
                except Exception:
                    pass
            threading.Thread(target=bg_meta, daemon=True).start()

        for s, v in raw_items:
            if _is_valid_pic_url(v.get('vod_pic', '')):
                continue
            vid = str(v.get('vod_id', '') or '')
            meta = self._meta_cache.get(f"{s['key']}|{vid}")
            if meta and _is_valid_pic_url(meta.get('pic', '')):
                v['vod_pic'] = meta['pic']

        items = self._group_search_items(raw_items)

        if rank_sel == 'new' or by_param == 'time':
            def _id_key(x):
                try:
                    vid_part = str(x.get('vod_id', '')).split('|')[-1]
                    return int(re.sub(r'\D', '', vid_part)[-9:] or 0)
                except Exception:
                    return 0
            items.sort(key=_id_key, reverse=True)

        if items:
            # ★ 短剧修复：整页同步补图，更长 deadline
            if duanju_mode:
                self._smart_enrich_pics(items, first_batch=len(items),
                                        first_deadline=2.5, bg_deadline=3.5)
            elif page <= 1:
                self._smart_enrich_pics(items, first_batch=PIC_FIRST_BATCH,
                                        first_deadline=PIC_FIRST_DEADLINE, bg_deadline=2.0)
            elif page <= 3:
                self._smart_enrich_pics(items, first_batch=PIC_PAGE2_BATCH,
                                        first_deadline=PIC_PAGE2_DEADLINE, bg_deadline=2.0)
            else:
                self._smart_enrich_pics(items, first_batch=0, first_deadline=0, bg_deadline=2.0)

        max_src_pc = 1
        for d in results:
            try:
                pc = int(d.get('pagecount', 1) or 1)
                if pc > max_src_pc:
                    max_src_pc = pc
            except Exception:
                pass

        if not items:
            pagecount = max(1, page - 1) if page > 1 else 1
        elif len(items) >= AGG_PAGE_FULL:
            pagecount = max(page + 1, max_src_pc if max_src_pc > page else page + 1)
        else:
            pagecount = max(page, 1)

        if items:
            self._agg_cat_disk_cache[ck] = (time.time(), [dict(it) for it in items], pagecount)
            if len(self._agg_cat_disk_cache) > AGG_CAT_DISK_MAX * 1.2:
                oldest = sorted(self._agg_cat_disk_cache.keys(),
                                key=lambda k: self._agg_cat_disk_cache[k][0])
                for k in oldest[:int(AGG_CAT_DISK_MAX * 0.2)]:
                    self._agg_cat_disk_cache.pop(k, None)
            with self._agg_cat_lock:
                self._agg_cat_cache[ck] = (time.time(), [dict(it) for it in items], pagecount)
                if len(self._agg_cat_cache) > AGG_CAT_CACHE_MAX:
                    oldest = min(self._agg_cat_cache.items(), key=lambda x: x[1][0])[0]
                    self._agg_cat_cache.pop(oldest, None)
            self._save_disk_cache()

        need_items = self._prepare_agg_lines_need(raw_items)
        if need_items:
            threading.Thread(target=self._bg_collect_agg_lines, args=(need_items,), daemon=True).start()

        return items, pagecount

    def _bg_prefetch_categories(self, sources):
        if not sources:
            return
        try:
            with ThreadPoolExecutor(max_workers=min(20, len(sources))) as ex:
                futures = [ex.submit(self._get_categories, s, True) for s in sources]
                try:
                    for f in as_completed(futures, timeout=15):
                        try:
                            f.result(timeout=1)
                        except Exception:
                            pass
                except Exception:
                    pass
            self._invalidate_generic_cache()
            self._save_disk_cache()
        except Exception:
            pass

    def _bg_collect_agg_remaining(self, executor, remaining, seen_vod_snapshot, page, extend,
                                   cate_sel, sub_sel, area_sel, year_sel, by_param, mode='normal', ck=None):
        try:
            new_raw, seen = [], set(seen_vod_snapshot)
            try:
                for future in as_completed(remaining, timeout=30):
                    s = remaining[future]
                    try:
                        _, d, local_tid = future.result(timeout=2)
                        if d:
                            src_adult = _is_adult_source(s)
                            if mode == 'all':
                                adult_mode = src_adult
                            elif mode == 'adult':
                                adult_mode = True
                            else:
                                adult_mode = False
                            for v in d.get('list', []):
                                type_name = v.get('vod_class', '') or v.get('type_name', '')
                                if self._is_blocked(type_name):
                                    continue
                                # ★ 修复：合并结果跳过二次过滤
                                if local_tid == '__duanju_merge__':
                                    pass
                                elif local_tid == '' or local_tid is None:
                                    if not self._filter_vod(v, cate_sel, sub_sel, area_sel, year_sel, adult_mode):
                                        continue
                                vid = str(v.get('vod_id', '') or '')
                                dedup = f"{s['key']}|{vid}"
                                if dedup in seen:
                                    continue
                                seen.add(dedup)
                                new_raw.append((s, v))
                    except Exception:
                        pass
            except Exception:
                pass
            finally:
                try:
                    executor.shutdown(wait=False)
                except Exception:
                    pass

            if not new_raw:
                return

            try:
                self._batch_enrich_meta([(s['key'], v) for s, v in new_raw], deadline=3.0)
            except Exception:
                pass

            if not ck:
                source_sel, _, _, _, _, _, _ = self._extract_agg_params(extend)
                new_mode = _source_mode(source_sel, cate_sel, sub_sel)
                ck_mode = {'normal': 'N', 'adult': 'A', 'all': 'X'}[new_mode]
                ck = f"{ck_mode}|{cate_sel or ''}|{sub_sel or ''}|{area_sel or ''}|{year_sel or ''}|{by_param or ''}|{page}"

            with self._agg_cat_lock:
                cached = self._agg_cat_cache.get(ck)
            if not cached:
                return
            ts, cached_items, cached_pc = cached

            new_grouped = self._group_search_items(new_raw)
            existing_names = {self._norm_key(it.get('vod_name', '')) for it in cached_items}
            added = 0
            for item in new_grouped:
                if self._norm_key(item.get('vod_name', '')) in existing_names:
                    continue
                cached_items.append(item)
                added += 1

            if added > 0:
                with self._agg_cat_lock:
                    self._agg_cat_cache[ck] = (ts, cached_items, cached_pc)
                self._agg_cat_disk_cache[ck] = (time.time(), [dict(it) for it in cached_items], cached_pc)
                self._save_disk_cache()

            need_items = self._prepare_agg_lines_need(new_raw)
            if need_items:
                try:
                    self._bg_collect_agg_lines(need_items)
                except Exception:
                    pass
        except Exception:
            pass

    # ==================== 首页（单源模式） ====================
    def homeContent(self, filter):
        ordered_sources = list(SOURCES)
        # ★ 短剧：新增 💎聚合短剧 标签
        classes = [
            {'type_id': AGGREGATE_KEY, 'type_name': AGGREGATE_TAG['name']},
            {'type_id': DUANJU_KEY, 'type_name': DUANJU_TAG['name']},
        ]
        classes.extend([{'type_id': s['key'], 'type_name': s['name']} for s in ordered_sources])
        filters = {
            AGGREGATE_KEY: self._build_aggregate_filters(),
            DUANJU_KEY: self._build_duanju_filters(),
        }
        generic_cats = self._get_generic_categories()
        for s in ordered_sources:
            cached = self.class_cache.get(s['key'])
            if cached:
                filters[s['key']] = [{'key': 'cateId', 'name': '分类', 'value': cached}]
            elif _is_adult_source(s):
                filters[s['key']] = [{'key': 'cateId', 'name': '分类', 'value': _get_adult_generic_cats()}]
            elif generic_cats:
                filters[s['key']] = [{'key': 'cateId', 'name': '分类', 'value': generic_cats}]
            else:
                filters[s['key']] = [{'key': 'cateId', 'name': '分类', 'value': [{'v': '', 'n': '全部'}]}]

        now = time.time()
        cached_home = self._disk_cache.get('home_list')
        cached_ts = self._disk_cache.get('home_ts', 0)
        if cached_home and isinstance(cached_home, list) and cached_home and now - cached_ts < HOME_CACHE_TTL:
            missing_pic = any(not _is_valid_pic_url(it.get('vod_pic', '')) for it in cached_home)
            if missing_pic:
                try:
                    self._smart_enrich_pics(cached_home, first_batch=HOME_PIC_FIRST_BATCH,
                                            first_deadline=HOME_PIC_FIRST_DEADLINE, bg_deadline=2.0)
                except Exception:
                    pass
            threading.Thread(target=self._refresh_home_bg, daemon=True).start()
            threading.Thread(target=self._background_fetch_categories, args=(ordered_sources,), daemon=True).start()
            threading.Thread(target=self._background_speed_test, daemon=True).start()
            return {'class': classes, 'filters': filters, 'list': [dict(it) for it in cached_home]}

        normal_sources = [s for s in self.sorted_sources() if not _is_adult_source(s)]
        if not normal_sources:
            normal_sources = list(self.sorted_sources())
        target_sources = normal_sources[:HOME_SINGLE_TRY]

        items = []
        for src in target_sources:
            try:
                d = self._get(src, timeout=1.8, retry=False, ac='list', pg=1)
                if not d or not d.get('list'):
                    continue
                for v in d['list']:
                    type_name = v.get('vod_class', '') or v.get('type_name', '')
                    if self._is_blocked(type_name):
                        continue
                    vid = str(v.get('vod_id', '') or '')
                    if not vid:
                        continue
                    items.append(self._fmt_single_source(v, src['key']))
                if items:
                    break
            except Exception:
                continue

        items = items[:20]

        if items:
            self._smart_enrich_pics(items, first_batch=HOME_PIC_FIRST_BATCH,
                                    first_deadline=HOME_PIC_FIRST_DEADLINE, bg_deadline=2.0)

        if items:
            try:
                self._disk_cache['home_list'] = [dict(it) for it in items]
                self._disk_cache['home_ts'] = time.time()
                self._save_disk_cache()
            except Exception:
                pass

        threading.Thread(target=self._background_fetch_categories, args=(ordered_sources,), daemon=True).start()
        threading.Thread(target=self._background_speed_test, daemon=True).start()
        if not items:
            cached_home = self._disk_cache.get('home_list')
            if cached_home and isinstance(cached_home, list) and cached_home:
                return {'class': classes, 'filters': filters, 'list': [dict(it) for it in cached_home]}

        return {'class': classes, 'filters': filters, 'list': items}

    def _refresh_home_bg(self):
        try:
            now = time.time()
            last = self._disk_cache.get('home_refresh_ts', 0)
            if now - last < HOME_REFRESH_GAP:
                return
            self._disk_cache['home_refresh_ts'] = now
            time.sleep(0.2)

            normal_sources = [s for s in self.sorted_sources() if not _is_adult_source(s)]
            if not normal_sources:
                normal_sources = list(self.sorted_sources())
            target_sources = normal_sources[:HOME_SINGLE_TRY]

            items = []
            for src in target_sources:
                try:
                    d = self._get(src, timeout=2.5, retry=False, ac='list', pg=1)
                    if not d or not d.get('list'):
                        continue
                    for v in d['list']:
                        type_name = v.get('vod_class', '') or v.get('type_name', '')
                        if self._is_blocked(type_name):
                            continue
                        vid = str(v.get('vod_id', '') or '')
                        if not vid:
                            continue
                        items.append(self._fmt_single_source(v, src['key']))
                    if items:
                        break
                except Exception:
                    continue

            if items:
                items = items[:20]
                self._smart_enrich_pics(items, first_batch=None, first_deadline=0, bg_deadline=2.0)
                self._disk_cache['home_list'] = [dict(it) for it in items]
                self._disk_cache['home_ts'] = time.time()
                self._save_disk_cache()
        except Exception:
            pass

    def _background_fetch_categories(self, sources):
        if self._fetching_cats:
            return
        self._fetching_cats = True

        def worker():
            try:
                with ThreadPoolExecutor(max_workers=10) as executor:
                    futures = {executor.submit(self._get_categories, s): s for s in sources}
                    for future in as_completed(futures, timeout=20):
                        s = futures[future]
                        try:
                            cats = future.result(timeout=2)
                            if cats:
                                self.class_cache[s['key']] = cats
                        except Exception:
                            continue
                self._invalidate_generic_cache()
                self._save_disk_cache()
            except Exception:
                pass
            finally:
                self._fetching_cats = False
        threading.Thread(target=worker, daemon=True).start()

    def _prewarm_categories(self):
        try:
            time.sleep(0.3)
            missing = [s for s in SOURCES if s['key'] not in self.class_cache]
            if not missing:
                return
            with ThreadPoolExecutor(max_workers=AGG_PREWARM_WORKERS) as ex:
                futures = {ex.submit(self._get_categories, s, True): s for s in missing}
                try:
                    for f in as_completed(futures, timeout=25):
                        try:
                            f.result(timeout=2)
                        except Exception:
                            pass
                except Exception:
                    pass
            self._invalidate_generic_cache()
            self._save_disk_cache()
        except Exception:
            pass

    def _background_speed_test(self, force=False):
        if self._fetching_speed:
            return
        if not force:
            last = self._disk_cache.get('speed_full_ts', 0) or 0
            if len(self.speed_cache) >= len(SOURCES) and time.time() - last < SPEED_CACHE_TTL:
                return
        self._fetching_speed = True

        def worker():
            try:
                with ThreadPoolExecutor(max_workers=SPEED_WORKERS) as executor:
                    futures = {executor.submit(self._speed_one, s): s for s in SOURCES}
                    for future in as_completed(futures, timeout=30):
                        s = futures[future]
                        try:
                            sp = future.result(timeout=1)
                            if sp is not None:
                                self.speed_cache[s['key']] = sp
                        except Exception:
                            continue
                if len(self.speed_cache) >= len(SOURCES):
                    self._disk_cache['speed_full_ts'] = time.time()
                self._save_disk_cache()
            except Exception:
                pass
            finally:
                self._fetching_speed = False
        threading.Thread(target=worker, daemon=True).start()

    def _speed_one(self, s):
        try:
            api = s['api'].split('?')[0]
            t0 = time.time()
            r = self.sess.get(api, timeout=SPEED_TIMEOUT, stream=True, allow_redirects=True)
            dt = time.time() - t0
            r.close()
            return dt if r.status_code < 500 else None
        except Exception:
            return None

    # ==================== 聚合搜索 ====================
    def _collect_search_items(self, d, s, raw_items, seen):
        if not d or not d.get('list'):
            return
        for v in d['list'][:SEARCH_PER_SOURCE_LIMIT]:
            type_name = v.get('vod_class', '') or v.get('type_name', '')
            if self._is_blocked(type_name):
                continue
            vid = str(v.get('vod_id', '') or '')
            if not vid:
                continue
            dedup = f"{s['key']}|{vid}"
            if dedup in seen:
                continue
            seen.add(dedup)
            raw_items.append((s, v))

    def _calc_single_line_info(self, s, v):
        vid = str(v.get('vod_id', ''))
        meta = self._meta_cache.get(f"{s['key']}|{vid}")
        lines = int(meta.get('lines', 0) or 0) if meta else 0
        ep_text = (meta.get('ep_text', '') if meta else '') or ''
        if lines <= 0:
            pu = str(v.get('vod_play_url', '') or '')
            if pu:
                lines = len([x for x in pu.split('$$$') if x.strip()])
        if not ep_text:
            ep_text = self._parse_ep_text(v.get('vod_remarks', ''))
        return lines, ep_text

    def _fmt_single_search(self, s, v):
        vid = str(v.get('vod_id', ''))
        total_lines, ep_text = self._calc_single_line_info(s, v)
        agg_total = self._get_agg_lines(v.get('vod_name', ''))
        total_lines = max(total_lines, agg_total) or 1
        source_name = self.by_key.get(s['key'], {}).get('name', '')
        parts = [f"{total_lines}线"]
        if source_name:
            parts.append(source_name)
        if ep_text:
            parts.append(ep_text)
        else:
            fb = _FB_PUNCT_RE.sub('', _strip_emoji(str(v.get('vod_remarks', '') or ''))).strip()
            if fb and fb != _strip_emoji(source_name):
                parts.append(fb)
        pic = self._resolve_pic(v.get('vod_pic', '') or '', s['key'], vid)
        return {
            'vod_id': f"{s['key']}|{vid}",
            'vod_name': v.get('vod_name', ''),
            'vod_pic': pic,
            'vod_remarks': '·'.join(parts),
            'vod_actor': v.get('vod_actor', ''),
            'vod_year': v.get('vod_year', ''),
        }

    def _fmt_agg_group(self, group):
        name = group['name']
        sources = group['sources']

        # ★ 短剧修复：三级优选 primary
        # 1. 有图且有播放地址（最稳）
        # 2. 仅有图
        # 3. 仅有播放地址
        # 4. 兜底 sources[0]
        primary_s, primary_v = None, None
        for s, v in sources:
            p = self._resolve_pic(v.get('vod_pic', '') or '', s['key'], str(v.get('vod_id', '')))
            if p and v.get('vod_play_url'):
                primary_s, primary_v = s, v
                break
        if not primary_s:
            for s, v in sources:
                p = self._resolve_pic(v.get('vod_pic', '') or '', s['key'], str(v.get('vod_id', '')))
                if p:
                    primary_s, primary_v = s, v
                    break
        if not primary_s:
            for s, v in sources:
                if v.get('vod_play_url'):
                    primary_s, primary_v = s, v
                    break
        if not primary_s:
            primary_s, primary_v = sources[0]

        total_lines = 0
        ep_text = ''
        for s, v in sources:
            from_raw = str(v.get('vod_play_from', '') or '')
            url_raw = str(v.get('vod_play_url', '') or '')
            cnt = 0
            if url_raw:
                cnt = len([x for x in url_raw.split('$$$') if x.strip()])
            if not cnt and from_raw:
                for sep in ('$$$', ',', '，', '|'):
                    from_raw = from_raw.replace(sep, '$$$')
                cnt = len([x for x in from_raw.split('$$$') if x.strip()])
            total_lines += cnt if cnt > 0 else 1
            if not ep_text:
                ep_text = self._parse_ep_text(v.get('vod_remarks', ''))

        cached_lines = self._get_agg_lines(name)
        total_lines = max(total_lines, cached_lines, len(sources)) or 1

        if not ep_text:
            for s, v in sources:
                e = self._parse_ep_text(v.get('vod_remarks', ''))
                if e:
                    ep_text = e
                    break

        short_names = []
        for s, v in sources:
            sn = self.by_key.get(s['key'], {}).get('name', '')
            if sn and sn not in short_names:
                short_names.append(sn)

        parts = [f"{total_lines}线"]
        if short_names:
            if len(short_names) <= 3:
                parts.append('·'.join(short_names))
            else:
                parts.append('·'.join(short_names[:3]) + f"等{len(short_names)}站")
        if ep_text:
            parts.append(ep_text)

        pic = ''
        for s, v in sources:
            p = self._resolve_pic(v.get('vod_pic', '') or '', s['key'], str(v.get('vod_id', '')))
            if p:
                pic = p
                break

        vid = str(primary_v.get('vod_id', ''))
        return {
            'vod_id': f"{AGGREGATE_KEY}|{primary_s['key']}|{vid}",
            'vod_name': name,
            'vod_pic': pic,
            'vod_remarks': '·'.join(parts),
            'vod_actor': primary_v.get('vod_actor', ''),
            'vod_year': primary_v.get('vod_year', ''),
        }

    def _group_search_items(self, raw_items):
        if not raw_items:
            return []
        grouped, order = {}, []
        for s, v in raw_items:
            nm = v.get('vod_name', '') or ''
            if not nm:
                continue
            key = _norm_strict(nm)
            if not key:
                continue
            if key not in grouped:
                grouped[key] = {'name': nm, 'sources': []}
                order.append(key)
            grouped[key]['sources'].append((s, v))

        items = []
        for idx, key in enumerate(order):
            g = grouped[key]
            if len(g['sources']) == 1:
                s, v = g['sources'][0]
                item = self._fmt_single_search(s, v)
                gs = 1
            else:
                item = self._fmt_agg_group(g)
                gs = len(g['sources'])
            item['_gs'] = gs
            item['_idx'] = idx
            items.append(item)

        items.sort(key=lambda x: (-x['_gs'], x['_idx']))
        for it in items:
            it.pop('_gs', None)
            it.pop('_idx', None)
        return items

    def _aggregate_search(self, key, pg=1):
        if not key or not str(key).strip():
            return []
        query = str(key).strip()
        cache_key = query.lower()
        try:
            pg_int = max(1, int(pg))
        except Exception:
            pg_int = 1

        if pg_int == 1:
            with self._cache_lock:
                cached = self._search_cache.get(cache_key)
            if cached:
                self._smart_enrich_pics(cached, first_batch=0, first_deadline=0, bg_deadline=2.0)
                return list(cached)

        sources = self.sorted_sources()
        if not sources:
            return []

        start = time.time()
        executor = ThreadPoolExecutor(max_workers=min(len(sources), SEARCH_MAX_WORKERS))
        timeout_tuple = (SEARCH_CONNECT_TIMEOUT, SEARCH_REQUEST_TIMEOUT)
        params = {'ac': 'list', 'wd': query, 'key': query}
        if pg_int > 1:
            params['pg'] = pg_int
            params['page'] = pg_int
        futures = {executor.submit(self._get, s, retry=False, timeout=timeout_tuple, **params): s
                   for s in sources}

        raw_items, seen, processed = [], set(), set()
        try:
            for future in as_completed(futures, timeout=SEARCH_HARD_DEADLINE):
                s = futures[future]
                processed.add(future)
                try:
                    self._collect_search_items(future.result(timeout=1), s, raw_items, seen)
                except Exception:
                    pass
                elapsed = time.time() - start
                if (len(raw_items) >= SEARCH_FAST_THRESHOLD and elapsed >= SEARCH_FAST_DEADLINE) or \
                   (len(raw_items) >= SEARCH_MEDIUM_THRESHOLD and elapsed >= SEARCH_MEDIUM_DEADLINE) or \
                   elapsed >= SEARCH_HARD_DEADLINE:
                    break
        except Exception:
            pass
        finally:
            for future, s in futures.items():
                if future in processed or not future.done():
                    continue
                processed.add(future)
                try:
                    self._collect_search_items(future.result(timeout=0), s, raw_items, seen)
                except Exception:
                    pass

        items = self._group_search_items(raw_items)[:SEARCH_RESULT_LIMIT]

        if items and pg_int == 1:
            with self._cache_lock:
                self._search_cache[cache_key] = items
                self._search_raw_cache[cache_key] = list(raw_items)
                if len(self._search_cache) > SEARCH_CACHE_MAX:
                    for k in list(self._search_cache.keys())[:-SEARCH_CACHE_MAX]:
                        self._search_cache.pop(k, None)
                        self._search_raw_cache.pop(k, None)
            self._save_disk_cache()

        remaining = {f: s for f, s in futures.items() if f not in processed}
        if remaining:
            threading.Thread(target=self._bg_collect_remaining,
                             args=(executor, remaining, set(seen), cache_key, pg_int),
                             daemon=True).start()
        else:
            try:
                executor.shutdown(wait=False)
            except Exception:
                pass

        if items:
            self._smart_enrich_pics(items, first_batch=SEARCH_PIC_FIRST_BATCH,
                                    first_deadline=PIC_FIRST_DEADLINE, bg_deadline=2.0)

        need_items = self._prepare_agg_lines_need(raw_items)
        if need_items:
            threading.Thread(target=self._bg_collect_agg_lines, args=(need_items,), daemon=True).start()

        return items

    def _bg_collect_remaining(self, executor, remaining, seen_snapshot, cache_key, pg_int=1):
        new_raw, seen = [], set(seen_snapshot)
        try:
            for future in as_completed(remaining, timeout=25):
                s = remaining[future]
                try:
                    self._collect_search_items(future.result(timeout=2), s, new_raw, seen)
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            try:
                executor.shutdown(wait=False)
            except Exception:
                pass

        if not new_raw:
            return
        try:
            self._batch_enrich_meta([(s['key'], v) for s, v in new_raw], deadline=2.0)
        except Exception:
            pass
        if pg_int != 1:
            return

        with self._cache_lock:
            existing_raw = list(self._search_raw_cache.get(cache_key, []) or [])
            existing_dedup = {f"{s['key']}|{str(v.get('vod_id', ''))}" for s, v in existing_raw}
            appended = 0
            for s, v in new_raw:
                dk = f"{s['key']}|{str(v.get('vod_id', ''))}"
                if dk in existing_dedup:
                    continue
                existing_dedup.add(dk)
                existing_raw.append((s, v))
                appended += 1
            if appended <= 0:
                return
            self._search_raw_cache[cache_key] = existing_raw
            self._search_cache[cache_key] = self._group_search_items(existing_raw)[:SEARCH_RESULT_LIMIT]

        self._save_disk_cache()
        merged = self._search_cache[cache_key]
        if merged:
            self._smart_enrich_pics(merged, first_batch=0, first_deadline=0, bg_deadline=2.0)

        need_items = self._prepare_agg_lines_need(new_raw)
        if need_items:
            try:
                self._bg_collect_agg_lines(need_items)
            except Exception:
                pass

    # ==================== 分类入口 ====================
    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = max(1, int(pg) if str(pg).isdigit() else 1)
        except Exception:
            page = 1

        if tid == AGGREGATE_KEY:
            effective_extend = extend
            if page > 1:
                if isinstance(extend, dict):
                    if any(k not in extend for k in AGG_FILTER_KEYS) and self._last_agg_params:
                        merged = dict(self._last_agg_params)
                        merged.update(extend)
                        effective_extend = merged
                elif self._last_agg_params:
                    effective_extend = dict(self._last_agg_params)

            items, pagecount = self._aggregate_category(page, effective_extend)
            filters_out = {f['key']: f['value'] for f in self._build_aggregate_filters()}
            return self._build_page_result(items, page, pagecount, 0, limit=30,
                                           filters=filters_out, allow_extend=False)

        # ★ 短剧：独立聚合入口
        if tid == DUANJU_KEY:
            effective_extend = extend
            if page > 1:
                if isinstance(extend, dict):
                    if any(k not in extend for k in AGG_FILTER_KEYS) and self._last_duanju_params:
                        merged = dict(self._last_duanju_params)
                        merged.update(extend)
                        effective_extend = merged
                elif self._last_duanju_params:
                    effective_extend = dict(self._last_duanju_params)

            items, pagecount = self._aggregate_category(page, effective_extend, duanju_mode=True)

            # ★ 短剧修复：改写 vod_id 前再补一次图（缓存命中兜底）
            if items:
                need = [it for it in items if not _is_valid_pic_url(it.get('vod_pic', ''))]
                if need:
                    try:
                        self._smart_enrich_pics(need, first_batch=len(need),
                                                first_deadline=1.5, bg_deadline=3.0)
                    except Exception:
                        pass

            # 所有结果统一转聚合格式（点进去走全源聚合播放）
            for it in items:
                vid = it.get('vod_id', '')
                parts = vid.split('|')
                if len(parts) == 2 and parts[0] != AGGREGATE_KEY:
                    it['vod_id'] = f"{AGGREGATE_KEY}|{parts[0]}|{parts[1]}"

            filters_out = {f['key']: f['value'] for f in self._build_duanju_filters()}
            return self._build_page_result(items, page, pagecount, 0, limit=30,
                                           filters=filters_out, allow_extend=False)

        cate_id = ''
        if extend:
            if isinstance(extend, dict):
                cate_id = extend.get('cateId', '') or extend.get('category', '')
            elif isinstance(extend, str):
                cate_id = extend
        if cate_id in ('全部', 'all', 'All', 'ALL'):
            cate_id = ''

        src = self.by_key.get(tid)
        if not src:
            return {'list': []}

        cats = self._get_categories(src)
        use_generic = use_adult_fallback = False
        if not cats:
            if _is_adult_source(src):
                cats = _get_adult_generic_cats()
                use_generic = use_adult_fallback = True
            else:
                cats = self._get_generic_categories() or [{'v': '', 'n': '全部'}]
                use_generic = True

        if cate_id and cats and not any(str(c['v']) == str(cate_id) for c in cats):
            if str(cate_id).strip().isdigit():
                cate_id = ''

        params = {'ac': 'list', 'pg': page}
        if page > 1:
            params['page'] = page
        if cate_id:
            params['t'] = cate_id

        d = self._get(src, **params)
        items = []
        for v in (d.get('list', []) if d else []):
            type_name = v.get('vod_class', '') or v.get('type_name', '')
            if self._is_blocked(type_name):
                continue
            if use_generic and not use_adult_fallback and cate_id:
                vtype = v.get('type_name', '') or v.get('vod_class', '')
                if vtype and cate_id not in vtype and vtype not in cate_id:
                    continue
            items.append(self._fmt_single_source(v, tid))

        if items:
            if page <= 2:
                self._smart_enrich_pics(items, first_batch=PIC_FIRST_BATCH,
                                        first_deadline=PIC_FIRST_DEADLINE, bg_deadline=2.0)
            else:
                self._smart_enrich_pics(items, first_batch=0, first_deadline=0, bg_deadline=2.0)

        raw_pc = d.get('pagecount', 1) if d else 1
        raw_total = d.get('total', 0) if d else 0
        return self._build_page_result(items, page, raw_pc, raw_total, limit=30,
                                       filters={'cateId': [{'key': 'cateId', 'name': '分类', 'value': cats}]})

    def searchContent(self, key, quick, pg='1'):
        try:
            p = max(1, int(pg) if str(pg).isdigit() else 1)
        except Exception:
            p = 1
        return {'list': self._aggregate_search(key, p)[:SEARCH_RESULT_LIMIT]}

    # ==================== 详情（全源聚合 + 成人源严格限定） ====================
    def detailContent(self, ids):
        if isinstance(ids, list):
            ids = ids[0]
        if not ids or '|' not in ids:
            return {'list': []}
        parts = ids.split('|')
        aggregate_mode = False
        if len(parts) >= 3 and parts[0] == AGGREGATE_KEY:
            aggregate_mode = True
            key, vid = parts[1], parts[2]
        elif len(parts) >= 2:
            key, vid = parts[0], parts[1]
        else:
            return {'list': []}
        src = self.by_key.get(key)
        if not src:
            return {'list': []}
        if ids in self.detail_cache:
            return self.detail_cache[ids]

        d = self._get(src, ac='detail', ids=vid, timeout=4)
        if not d.get('list'):
            d = self._get(src, ac='detail', ids=vid, retry=True, timeout=6)
        if not d.get('list'):
            d = self._get(src, ac='detail', ids=vid, retry=True, timeout=8)
        if not d.get('list'):
            return {'list': []}
        vod = d['list'][0]
        name = vod.get('vod_name', '') or ''
        if self._is_blocked(vod.get('vod_class', '') or vod.get('type_name', '')):
            return {'list': []}

        play_froms, play_urls = [], []
        self._collect_lines(src, vod, play_froms, play_urls, aggregate=aggregate_mode)

        if aggregate_mode and name:
            primary_is_adult = _is_adult_source(src)
            others = [s for s in self.sorted_sources()
                      if s['key'] != key and _is_adult_source(s) == primary_is_adult]
            if others:
                # 命中加速：普通 12s 窗口，成人 25s；命中 >=3 源 + >=15 线即提前退出
                EARLY_SRC_TARGET = 3
                EARLY_LINE_TARGET = 15
                if primary_is_adult:
                    wait_window = min(DETAIL_ADULT_TOTAL_DEADLINE, 25.0)
                else:
                    wait_window = min(DETAIL_NORMAL_TOTAL_DEADLINE, 12.0)

                executor = ThreadPoolExecutor(max_workers=min(len(others), DETAIL_MAX_WORKERS))
                futures = {executor.submit(self._fetch_matches, s, name): s for s in others}
                processed = set()
                matched_src = 0

                def _merge(s2, d2):
                    nonlocal matched_src
                    if not d2 or not d2.get('list'):
                        return
                    added = 0
                    for v2 in d2['list']:
                        f2, u2 = [], []
                        self._collect_lines(s2, v2, f2, u2, aggregate=True)
                        if u2:
                            play_froms.extend(f2)
                            play_urls.extend(u2)
                            added += len(u2)
                    if added > 0:
                        matched_src += 1

                try:
                    for future in as_completed(futures, timeout=wait_window):
                        s = futures[future]
                        processed.add(future)
                        try:
                            _merge(s, future.result(timeout=0.3))
                        except Exception:
                            continue
                        if matched_src >= EARLY_SRC_TARGET and len(play_froms) >= EARLY_LINE_TARGET:
                            break
                except Exception:
                    pass
                finally:
                    # 只收已完成的，不阻塞
                    for future, s in futures.items():
                        if future in processed or not future.done():
                            continue
                        processed.add(future)
                        try:
                            _merge(s, future.result(timeout=0))
                        except Exception:
                            pass
                    try:
                        executor.shutdown(wait=False)
                    except Exception:
                        pass

        play_froms, play_urls = self._deduplicate_playlists(play_froms, play_urls)

        if aggregate_mode and len(play_froms) > 1:
            play_froms, play_urls = self._sort_playlines_by_speed(
                play_froms, play_urls, primary_key=key)

        if aggregate_mode and play_froms:
            try:
                self._set_agg_lines(name, len(play_froms))
                self._apply_agg_lines_to_cache(name, len(play_froms))
                self._save_disk_cache()
            except Exception:
                pass

        final_remarks = vod.get('vod_remarks', '')
        if aggregate_mode:
            parts2 = []
            if play_froms:
                parts2.append(f"{len(play_froms)}线")
            src_clean = _strip_emoji(src.get('name', ''))
            if src_clean:
                parts2.append(src_clean)
            ep_text = self._parse_ep_text(vod.get('vod_remarks', ''))
            if not ep_text and play_urls:
                first_eps = len([e for e in play_urls[0].split('#') if e.strip()])
                if first_eps > 1:
                    ep_text = f"全{first_eps}集"
            if ep_text:
                parts2.append(ep_text)
            if parts2:
                final_remarks = '·'.join(parts2)

        result = {'list': [{
            'vod_id': ids,
            'vod_name': name,
            'vod_pic': vod.get('vod_pic', ''),
            'vod_remarks': final_remarks,
            'vod_year': vod.get('vod_year', ''),
            'vod_area': vod.get('vod_area', ''),
            'vod_actor': vod.get('vod_actor', ''),
            'vod_director': vod.get('vod_director', ''),
            'vod_content': _HTML_TAG_RE.sub('', str(vod.get('vod_content', ''))),
            'vod_play_from': '$$$'.join(play_froms),
            'vod_play_url': '$$$'.join(play_urls),
        }]}
        if len(self.detail_cache) > DETAIL_CACHE_MAX:
            for k in list(self.detail_cache.keys())[:DETAIL_CACHE_MAX // 2]:
                self.detail_cache.pop(k, None)
        self.detail_cache[ids] = result
        return result

    def _collect_lines(self, src, vod, play_froms, play_urls, aggregate=False):
        src_name = src.get('name', src.get('key', ''))
        from_raw = str(vod.get('vod_play_from', '') or '')
        for sep in ('$$$', ',', '，', '|'):
            from_raw = from_raw.replace(sep, '$$$')
        froms = [x.strip() for x in from_raw.split('$$$') if x.strip()]

        url_groups = [x.strip() for x in str(vod.get('vod_play_url', '') or '').split('$$$') if x.strip()]
        if not url_groups:
            return

        if not froms:
            froms = ['线路'] * len(url_groups)

        for i, url_group in enumerate(url_groups):
            if not url_group:
                continue
            raw_line = froms[i] if i < len(froms) and froms[i] else '线路'
            if aggregate:
                line_name = f"{src_name}·{raw_line}"
            else:
                line_name = raw_line
            episodes, seen_ep = [], set()
            for ep in url_group.split('#'):
                parts = ep.split('$')
                if len(parts) < 2:
                    continue
                ep_name, ep_url = parts[0], parts[-1].strip()
                if not ep_url or ep_name.lower() in seen_ep:
                    continue
                seen_ep.add(ep_name.lower())
                episodes.append(f'{ep_name}${ep_url}')
            if episodes:
                play_froms.append(line_name)
                play_urls.append('#'.join(episodes))

    def _extract_source_from_line(self, line_name):
        if not line_name:
            return None
        ln = str(line_name)
        for s in SOURCES:
            if s['name'] == ln or s['key'] == ln:
                return s
        for s in SOURCES:
            if s['name'] in ln:
                return s
        for s in SOURCES:
            if s['key'] in ln:
                return s
        return None

    def _sort_playlines_by_speed(self, play_froms, play_urls, primary_key=None):
        if len(play_froms) <= 1:
            return play_froms, play_urls
        primary_items, other_items = [], []
        for i, (pf, pu) in enumerate(zip(play_froms, play_urls)):
            src = self._extract_source_from_line(pf)
            is_primary = src and src.get('key') == primary_key
            if is_primary:
                speed = 0.0
            elif src:
                speed = float(self.speed_cache.get(src['key'], 999.0))
            else:
                speed = 500.0
            bucket = (0, speed, i) if is_primary else (1, speed, i)
            (primary_items if is_primary else other_items).append((bucket, pf, pu))
        other_items.sort(key=lambda x: x[0])
        ordered = primary_items + other_items
        return [x[1] for x in ordered], [x[2] for x in ordered]

    # ==================== 匹配加速工具 ====================
    def _build_search_keywords(self, name):
        """生成一组高覆盖率的搜索关键词：原名 + 精简/去季/去噪/英文数字/前缀。"""
        if not name:
            return []
        kws = []

        def add(x):
            x = str(x or '').strip()
            if x and len(x) >= 2 and x not in kws:
                kws.append(x)

        add(name)

        simple = _simple_name(name)
        if simple and simple != name:
            add(simple)

        strict = _STRICT_NOISE_RE.sub('', name)
        strict = re.sub(r'\s+', ' ', strict).strip()
        if strict and strict != name:
            add(strict)

        base = _SEASON_NORM_RE1.sub('', name)
        base = _SEASON_NORM_RE2.sub('', base)
        base = _SEASON_NORM_RE3.sub('', base)
        base = re.sub(r'\s+', ' ', base).strip()
        if base and base != name:
            add(base)

        core = _PAREN_RE.sub('', name).strip()
        core = re.sub(r'\s+', ' ', core).strip()
        if core and core != name:
            add(core)

        eng = self._extract_eng_num(name)
        if eng:
            add(eng)

        if len(name) > 5:
            add(name[:6])
        if len(name) > 4:
            add(name[:4])

        return kws[:8]

    def _lookup_search_cache(self, name, source_key):
        """聚合搜索时缓存的 raw_items 里，直接按名字粗匹一次，无需再网络。"""
        hits = []
        if not name or not source_key:
            return hits
        try:
            keys = set()
            n = str(name).strip()
            if n:
                keys.add(n.lower())
            simple = _simple_name(n)
            if simple:
                keys.add(simple.lower())
            with self._cache_lock:
                for k in keys:
                    for s, v in (self._search_raw_cache.get(k) or []):
                        if s.get('key') != source_key:
                            continue
                        if _name_match_loose(v.get('vod_name', '') or '', n):
                            hits.append(v)
        except Exception:
            pass
        return hits

    def _fetch_matches(self, source, name):
        try:
            is_adult = _is_adult_source(source)
            search_timeout = 5.0 if is_adult else 3.5
            detail_timeout = 7.0 if is_adult else 5.0
            parallel_timeout = 8.0 if is_adult else 6.0

            seen_ids, candidates = set(), []

            def _add(vs):
                for v in (vs or []):
                    vid = str(v.get('vod_id', '') or '')
                    if not vid or vid in seen_ids:
                        continue
                    seen_ids.add(vid)
                    candidates.append(v)

            # 1) 全局搜索缓存命中（零网络）
            _add(self._lookup_search_cache(name, source.get('key', '')))

            # 2) 多关键词 × 多页并行搜索
            kws = self._build_search_keywords(name)
            if kws:
                tasks = [(kw, pg) for kw in kws for pg in (1, 2)]

                def _search(kw, pg):
                    params = {'ac': 'list', 'wd': kw, 'key': kw}
                    if pg > 1:
                        params['pg'] = pg
                        params['page'] = pg
                    try:
                        d = self._get(source, retry=False, timeout=search_timeout, **params)
                        if not d or not d.get('list'):
                            return []
                        kl = kw.lower()
                        out = []
                        for v in d['list'][:100]:
                            vn = v.get('vod_name', '') or ''
                            if _name_match_loose(vn, name):
                                out.append(v)
                            elif len(vn) >= 2 and (kl in vn.lower() or vn.lower() in kl):
                                out.append(v)
                        return out
                    except Exception:
                        return []

                ex = ThreadPoolExecutor(max_workers=min(len(tasks), 10))
                try:
                    futs = [ex.submit(_search, kw, pg) for kw, pg in tasks]
                    try:
                        for f in as_completed(futs, timeout=parallel_timeout):
                            try:
                                _add(f.result(timeout=0.2))
                            except Exception:
                                pass
                    except Exception:
                        pass
                finally:
                    try:
                        ex.shutdown(wait=False)
                    except Exception:
                        pass

            # 3) 兜底首页扫描
            if not candidates:
                try:
                    d = self._get(source, retry=False, timeout=search_timeout, ac='list', pg=1)
                    if d and d.get('list'):
                        _add([v for v in d['list'][:100]
                              if _name_match_loose(v.get('vod_name', '') or '', name)])
                except Exception:
                    pass

            # 4) 成人源扩页（2/3/4）
            if not candidates and is_adult:
                for pg in (2, 3, 4):
                    try:
                        d = self._get(source, retry=False, timeout=search_timeout, ac='list', pg=pg)
                        if d and d.get('list'):
                            hit = [v for v in d['list'][:100]
                                   if _name_match_loose(v.get('vod_name', '') or '', name)]
                            if hit:
                                _add(hit)
                                break
                    except Exception:
                        continue

            if not candidates:
                return None

            # 5) 已有 URL 的先进结果，其余批量 detail
            result = []
            no_url = []
            for v in candidates:
                if v.get('vod_play_url'):
                    result.append(v)
                    try:
                        self._update_meta(source['key'], str(v.get('vod_id', '')), v)
                    except Exception:
                        pass
                else:
                    no_url.append(v)

            if no_url:
                need = [v for v in no_url[:20] if v.get('vod_id')]
                ids = [str(v.get('vod_id', '')) for v in need]
                for i in range(0, len(ids), 20):
                    batch = ids[i:i + 20]
                    if not batch:
                        continue
                    try:
                        d = self._get(source, retry=True, timeout=detail_timeout,
                                      ac='detail', ids=','.join(batch))
                        if d and d.get('list'):
                            for vv in d['list']:
                                if vv.get('vod_play_url'):
                                    result.append(vv)
                                    try:
                                        self._update_meta(source['key'],
                                                          str(vv.get('vod_id', '')), vv)
                                    except Exception:
                                        pass
                    except Exception:
                        pass

            return {'list': result} if result else None
        except Exception:
            return None

    def _extract_eng_num(self, name):
        try:
            if not name:
                return ''
            s = str(name)
            m = re.search(r'([A-Za-z]{2,6}[-_\s]?\d{2,5})', s)
            if m:
                return m.group(1).strip()
            m = re.search(r'([A-Za-z]{2,}\d{2,})', s)
            if m:
                return m.group(1)
            m = re.search(r'\d{4,}', s)
            if m:
                return m.group(0)
            return ''
        except Exception:
            return ''

    def _deduplicate_playlists(self, play_froms, play_urls):
        uf, uu = [], []
        seen_combo, seen_url = set(), set()
        for pf, pu in zip(play_froms, play_urls):
            n, u = (pf or '').strip(), (pu or '').strip()
            if not n or not u:
                continue
            combo = (n.lower(), u.lower())
            if combo in seen_combo:
                continue
            url_key = u.lower()
            # 同 URL 只保留第一条线路名（避免重复线路刷屏拉长列表）
            if url_key in seen_url:
                continue
            seen_combo.add(combo)
            seen_url.add(url_key)
            uf.append(pf)
            uu.append(pu)
        return uf, uu

    # ==================== 播放 ====================
    def _is_valid_play_url(self, url):
        return _is_direct_url(url) if url and isinstance(url, str) else False

    def _make_play_result(self, url):
        return {'parse': 0, 'playUrl': '', 'url': url, 'header': {'User-Agent': UA}}

    def _get_play_url_cached(self, raw):
        with self._play_url_lock:
            v = self._play_url_cache.get(raw)
            if v is not None:
                self._play_url_cache.move_to_end(raw)
                return v
        result = None
        if '%' not in raw and self._is_valid_play_url(raw):
            result = raw
        else:
            try:
                url = unquote(raw)
            except Exception:
                url = raw
            if self._is_valid_play_url(url):
                result = url
            elif 'url=' in url:
                try:
                    params = parse_qs(urlparse(url).query)
                    if 'url' in params:
                        real = unquote(params['url'][0])
                        if self._is_valid_play_url(real):
                            result = real
                except Exception:
                    pass
        if result:
            with self._play_url_lock:
                self._play_url_cache[raw] = result
                self._play_url_cache.move_to_end(raw)
                while len(self._play_url_cache) > PLAY_URL_CACHE_MAX:
                    self._play_url_cache.popitem(last=False)
        return result

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or '').strip()
        if not raw:
            return {'parse': 1, 'playUrl': '', 'url': '', 'header': self.header}
        cached = self._get_play_url_cached(raw)
        if cached:
            return self._make_play_result(cached)
        try:
            url = unquote(raw)
        except Exception:
            url = raw
        return {'parse': 1, 'playUrl': '', 'url': url, 'header': self.header}

    def isVideoFormat(self, url):
        return _is_direct_url(url) if url else False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        try:
            with self._save_lock:
                if self._save_timer is not None and self._save_timer.is_alive():
                    try:
                        self._save_timer.cancel()
                    except Exception:
                        pass
                self._save_timer = None
                self._dirty = True
            self._flush_disk_cache()
        except Exception:
            pass
        try:
            self.sess.close()
        except Exception:
            pass
        self.class_cache.clear()
        self.detail_cache.clear()