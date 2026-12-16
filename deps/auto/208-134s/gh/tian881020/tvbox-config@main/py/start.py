#!/usr/bin/env python3
"""
PHP服务检测与配置更新 + 快捷切换入口
首页显示使用说明（带多集视频列表），功能入口放在分类中
"""

import os
import re
import subprocess
import json
import traceback
import urllib.request
import urllib.error
import urllib.parse
import time
from base.spider import Spider

# ==================== 常量定义 ====================
BASE_VIDEO_URL = "https://cloud.video.taobao.com//play/u/57349687/p/1/e/6/t/1/240025046562.mp4"
DEFAULT_PLAY_NAME = "默认视频"
DEFAULT_SOURCE_NAME = "默认源"
PORT_CONFIG_PATH = "/storage/emulated/0/VodPlus/wwwroot/port_config.json"  # 独立端口配置文件

# 演示视频基础URL（请根据实际情况修改）
DEMO_VIDEO_BASE = "https://yydf.540734621.xyz/demo"

def get_video_url_with_timestamp():
    """返回带时间戳的视频URL，强制重新加载"""
    timestamp = int(time.time() * 1000)
    return f"{BASE_VIDEO_URL}?t={timestamp}"

def load_saved_port():
    """从配置文件读取保存的端口，若失败返回默认8901"""
    try:
        if os.path.exists(PORT_CONFIG_PATH):
            with open(PORT_CONFIG_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get('port', 8901)
    except:
        pass
    return 8901

def save_port(port):
    """将端口保存到配置文件，返回(成功标志, 消息)"""
    try:
        os.makedirs(os.path.dirname(PORT_CONFIG_PATH), exist_ok=True)
        with open(PORT_CONFIG_PATH, 'w', encoding='utf-8') as f:
            json.dump({'port': port}, f, ensure_ascii=False, indent=2)
        with open(PORT_CONFIG_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if data.get('port') == port:
                return True, f"端口已保存至 {PORT_CONFIG_PATH}"
            else:
                return False, "写入验证失败"
    except Exception as e:
        return False, f"保存失败: {str(e)}"

class Spider(Spider):
    
    # 默认端口：先从配置文件加载，否则用8901
    _current_port = load_saved_port()
    
    def getName(self):
        return "PHP服务检测"
    
    def init(self, extend=""):
        # 每次初始化时重新加载保存的端口
        Spider._current_port = load_saved_port()
    
    def isVideoFormat(self, url):
        pass
    
    def manualVideoCheck(self):
        pass
    
    def action(self, action):
        pass
    
    def destroy(self):
        pass
    
    def homeContent(self, filter):
        """首页内容 - 返回一个分类：PHP工具"""
        classes = [
            {"type_id": "tools", "type_name": "更换端口｜本地包"}
        ]
        return {"class": classes}
    
    def homeVideoContent(self):
        """首页视频内容 - 只显示一个使用说明卡片"""
        usage_item = {
            "vod_id": "usage_guide",
            "vod_name": "📋 使用说明",
            "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/1.gif",
            "vod_remarks": "点击查看详细使用方法及演示视频",
            "vod_content": self._get_usage_text()
        }
        return {"list": [usage_item]}
    
    def _get_usage_text(self):
        """返回使用说明文本"""
        return (
            "使用方法：\n\n"
            "1、如果你在实验室的PHP环境里更改了默认端口，需要更新端口，才能继续后续操作！\n\n"
            "2、lz老张包放置根目录，下载地址：tg群。\n\n"
            "3、江湖包放置根目录，下载地址：tg群。\n\n"
            "4、fenmei包放置根目录，下载地址：tg群。\n\n"
            "5、潇洒包放置根目录，下载地址：https://raw.githubusercontent.com/PizazzGY/NewTVBox/main/%E5%8D%95%E7%BA%BF%E8%B7%AF.zip；\n\n"
            "6、真心包放置根目录，下载地址：https://yydf.540734621.xyz/ejz/真心.zip\n\n；"
            "具体操作请看视频。"
            "上方是演示视频，可自由点击播放。"
        )
    
    def categoryContent(self, tid, pg, filter, extend):
        """分类内容 - 当tid为tools时返回五个功能入口"""
        if tid != "tools":
            return {"list": []}
        
        port = Spider._current_port
        
        # 五个功能入口
        items = [
            
             {
                "vod_id": "php_detect_trigger",
                "vod_name": "更新端口",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/2.gif",
                "vod_remarks": "点击开始更新",
                "vod_content": "点击此条目开始检测PHP服务端口并更新配置"
            },
            {
                "vod_id": "web_lz",
                "vod_name": "切换老张",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/3.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=lz",
                "vod_content": f"点击执行：切换老张模式 (端口:{port})"
            },
            {
                "vod_id": "web_jh",
                "vod_name": "切换江湖",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/4.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=江湖",
                "vod_content": f"点击执行：切换江湖模式 (端口:{port})"
            },
            {
                "vod_id": "web_fm",
                "vod_name": "切换粉妹",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/5.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=fenmei",
                "vod_content": f"点击执行：切换粉妹模式 (端口:{port})"
            },
            {
                "vod_id": "web_xs",
                "vod_name": "切换潇洒",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/6.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=潇洒",
                "vod_content": f"点击执行：切换潇洒模式 (端口:{port})"
            },
            {
                "vod_id": "web_zx",
                "vod_name": "切换真心",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/7.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=真心",
                "vod_content": f"点击执行：切换真心模式 (端口:{port})"
            },
            
            {
                "vod_id": "web_fty",
                "vod_name": "切换饭太硬",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/8.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=fty",
                "vod_content": f"点击执行：切换饭太硬模式 (端口:{port})"
            },
            {
                "vod_id": "web_fmao",
                "vod_name": "切换肥猫",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/9.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=fmao",
                "vod_content": f"点击执行：切换肥猫模式 (端口:{port})"
            },
            {
                "vod_id": "web_hb",
                "vod_name": "切换虎斑",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/10.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=hb",
                "vod_content": f"点击执行：切换虎斑模式 (端口:{port})"
            },
            {
                "vod_id": "web_my",
                "vod_name": "切换摸鱼",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/11.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=my",
                "vod_content": f"点击执行：切换摸鱼模式 (端口:{port})"
            },
            {
                "vod_id": "web_sg",
                "vod_name": "切换拾光",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/12.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=sg",
                "vod_content": f"点击执行：切换拾光模式 (端口:{port})"
            },
            {
                "vod_id": "web_xnf",
                "vod_name": "切换小脑斧",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/13.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=xnf",
                "vod_content": f"点击执行：切换小脑斧模式 (端口:{port})"
            },
            {
                "vod_id": "web_xfnn",
                "vod_name": "切换幸福年年",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/14.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=xfnn",
                "vod_content": f"点击执行：切换幸福年年模式 (端口:{port})"
            },
            
            
            {
                "vod_id": "web_ok",
                "vod_name": "切换OK",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/15.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=ok",
                "vod_content": f"点击执行：切换OK模式 (端口:{port})"
            },
            {
                "vod_id": "web_pg",
                "vod_name": "切换PG",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/16.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=pg",
                "vod_content": f"点击执行：切换PG模式 (端口:{port})"
            },
            {
                "vod_id": "web_nf",
                "vod_name": "切换南风",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/17.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=nf",
                "vod_content": f"点击执行：切换南风模式 (端口:{port})"
            },
            {
                "vod_id": "web_og",
                "vod_name": "切换欧哥",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/18.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=og",
                "vod_content": f"点击执行：切换欧哥模式 (端口:{port})"
            },
            
            {
                "vod_id": "web_xm",
                "vod_name": "切换小米",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/19.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=xm",
                "vod_content": f"点击执行：切换小米模式 (端口:{port})"
            },
            {
                "vod_id": "web_dl",
                "vod_name": "切换东篱",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/20.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=dl",
                "vod_content": f"点击执行：切换东篱模式 (端口:{port})"
            },
            {
                "vod_id": "web_bxs",
                "vod_name": "切换百晓生",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/21.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=bxs",
                "vod_content": f"点击执行：切换百晓生模式 (端口:{port})"
            },
            {
                "vod_id": "web_ksy",
                "vod_name": "切换凯少爷",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/22.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=ksy",
                "vod_content": f"点击执行：切换凯少爷模式 (端口:{port})"
            },
            {
                "vod_id": "web_sgj",
                "vod_name": "切换时光机",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/23.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=sgj",
                "vod_content": f"点击执行：切换时光机模式 (端口:{port})"
            },
            {
                "vod_id": "web_wex",
                "vod_name": "切换王二小",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/24.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=wex",
                "vod_content": f"点击执行：切换王二小模式 (端口:{port})"
            },
            {
                "vod_id": "web_xyq",
                "vod_name": "切换香雅情",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/25.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=xyq",
                "vod_content": f"点击执行：切换香雅情模式 (端口:{port})"
            },
           {
                "vod_id": "web_vox",
                "vod_name": "切换VOX",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/26.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=vox",
                "vod_content": f"点击执行：切换VOX模式 (端口:{port})"
            },
  {
                "vod_id": "web_pk",
                "vod_name": "切换18",
                "vod_pic": "file://storage/emulated/0/VodPlus/logs/bdbtu/西域/27.gif",
                "vod_remarks": f"http://0.0.0.0:{port}/start.php?mode=pk",
                "vod_content": f"点击执行：切换18模式 (端口:{port})"
            }        
        ]
        return {"list": items, "page": pg, "pagecount": 1, "limit": 10, "total": 6}
    
    def detailContent(self, ids):
        vod_id = ids[0]
        
        # 使用说明（带多集视频列表）- 自动获取
        if vod_id == "usage_guide":
            episodes = self._fetch_video_list_from_demo()
            if not episodes:  # 如果自动获取失败，则回退到硬编码列表
                episodes = [f"第{i}集${DEMO_VIDEO_BASE}/{i}.mp4" for i in range(1, 8)]
            play_url = "#".join(episodes)
            
            video_item = {
                "vod_id": "usage_guide",
                "vod_name": "📋 使用说明 & 演示视频",
                "vod_pic": "https://img.icons8.com/color/96/000000/info--v1.png",
                "vod_remarks": f"共{len(episodes)}集，可自由切换",
                "vod_content": self._get_usage_text(),
                "vod_play_url": play_url,
                "vod_play_from": "请看演示视频与简介说明"
            }
            return {"list": [video_item]}
        
        # 更新端口逻辑（播放默认视频）
        if vod_id == "php_detect_trigger":
            result = self.detect_and_update()
            video_item = {
                "vod_id": "config_result",
                "vod_name": f"PHP端口已更新 端口: {result['port']}",
                "vod_pic": "https://img.icons8.com/color/96/000000/info--v1.png",
                "vod_remarks": f"状态: {result['status'][:20]}",
                "vod_content": self._format_result_content(result),
                "vod_play_url": f"{DEFAULT_PLAY_NAME}${get_video_url_with_timestamp()}",
                "vod_play_from": DEFAULT_SOURCE_NAME
            }
            return {"list": [video_item]}
        
        # 四个切换入口（播放默认视频）
        port = Spider._current_port
        url_map = {
            "web_vox": f"http://0.0.0.0:{port}/start.php?mode=vox",
            "web_lz": f"http://0.0.0.0:{port}/start.php?mode=lz",
            "web_jh": f"http://0.0.0.0:{port}/start.php?mode=江湖",
            "web_fm": f"http://0.0.0.0:{port}/start.php?mode=fenmei",
            "web_xs": f"http://0.0.0.0:{port}/start.php?mode=潇洒",
            "web_zx": f"http://0.0.0.0:{port}/start.php?mode=真心",
            "web_fty": f"http://0.0.0.0:{port}/start.php?mode=fty",
            "web_fmao": f"http://0.0.0.0:{port}/start.php?mode=fmao",
            "web_hb": f"http://0.0.0.0:{port}/start.php?mode=hb",
            "web_my": f"http://0.0.0.0:{port}/start.php?mode=my",
            "web_sg": f"http://0.0.0.0:{port}/start.php?mode=sg",
            "web_xnf": f"http://0.0.0.0:{port}/start.php?mode=xnf",
            "web_xfnn": f"http://0.0.0.0:{port}/start.php?mode=xfnn",
            
            "web_ok": f"http://0.0.0.0:{port}/start.php?mode=ok",
            "web_pg": f"http://0.0.0.0:{port}/start.php?mode=pg",
            "web_dl": f"http://0.0.0.0:{port}/start.php?mode=dl",
            "web_nf": f"http://0.0.0.0:{port}/start.php?mode=nf",
            "web_og": f"http://0.0.0.0:{port}/start.php?mode=og",
            "web_xm": f"http://0.0.0.0:{port}/start.php?mode=xm",
            "web_bxs": f"http://0.0.0.0:{port}/start.php?mode=bxs",
            "web_ksy": f"http://0.0.0.0:{port}/start.php?mode=ksy",
            "web_sgj": f"http://0.0.0.0:{port}/start.php?mode=sgj",
            "web_wex": f"http://0.0.0.0:{port}/start.php?mode=wex",
            "web_xyq": f"http://0.0.0.0:{port}/start.php?mode=xyq",
            "web_pk": f"http://0.0.0.0:{port}/start.php?mode=pk"
        }
        name_map = {
			"web_vox": "切换VOX",
            "web_lz": "切换老张",
            "web_jh": "切换江湖",
            "web_fm": "切换粉妹",
            "web_xs": "切换潇洒",
            "web_zx": "切换真心",
            "web_fty": "切换饭太硬",
            "web_fmao": "切换肥猫",
            "web_hb": "切换虎斑",
            "web_my": "切换摸鱼",
            "web_sg": "切换拾光",
            "web_xnf": "切换小脑斧",
            "web_xfnn": "切换幸福年年",
            
            "web_ok": "切换OK",
            "web_pg": "切换PG",
            "web_dl": "切换东篱",
            "web_nf": "切换南风",
            "web_og": "切换欧哥",
            "web_xm": "切换小米",
            "web_bxs": "切换百晓生",
            "web_ksy": "切换凯少爷",
            "web_sgj": "切换时光机",
            "web_wex": "切换王二小",
            "web_xyq": "切换香雅情",
            "web_pk": "切换18"
        }
        if vod_id in url_map:
            url = url_map[vod_id]
            result = self.execute_web_command(url)
            return self._build_web_result_item(name_map[vod_id], url, result)
        
        return {"list": []}
    
    def searchContent(self, key, quick, pg=1):
        return {"list": []}
    
    def playerContent(self, flag, id, vipFlags):
        """
        播放器入口：直接使用传入的id作为播放地址
        id 可能来自 vod_play_url 中的具体视频地址
        """
        if id and (id.startswith('http://') or id.startswith('https://')):
            return {
                "parse": 0,
                "playUrl": "",
                "url": id,
                "header": {}
            }
        else:
            # 回退到默认视频（理论上不会触发）
            return {
                "parse": 0,
                "playUrl": "",
                "url": get_video_url_with_timestamp(),
                "header": {}
            }
    
    def localProxy(self, param):
        return [200, "text/plain", "PHP服务检测工具"]
    
    # ---------- 辅助方法 ----------
    
    def _fetch_video_list_from_demo(self):
        """
        抓取目录列表，解析出所有 .mp4 文件，
        返回格式为 ["第1集$URL1", "第2集$URL2", ...] 的列表；失败时返回空列表。
        """
        import re
        import urllib.request
        from urllib.error import URLError

        url = DEMO_VIDEO_BASE.rstrip('/') + '/'  # 确保末尾有斜杠
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                html = resp.read().decode('utf-8', errors='ignore')
        except (URLError, Exception) as e:
            print(f"获取目录列表失败: {e}")
            return []

        # 提取所有 .mp4 文件的链接（标准 Nginx/Apache 目录列表格式）
        # 匹配 <a href="1.mp4">1.mp4</a> 或类似格式
        pattern = r'<a\s+href="([^"]+\.mp4)"'
        matches = re.findall(pattern, html, re.IGNORECASE)

        if not matches:
            return []

        # 去重、过滤掉非文件名（可能包含路径）
        files = set()
        for m in matches:
            filename = m.replace('./', '')  # 移除可能的 ./ 前缀
            # 只保留以 .mp4 结尾且不含路径分隔符的简单文件名
            if filename.endswith('.mp4') and '/' not in filename:
                files.add(filename)

        if not files:
            return []

        # 自然排序（例如 1.mp4, 2.mp4, ... 10.mp4 按数字顺序）
        def natural_sort_key(s):
            return [int(c) if c.isdigit() else c for c in re.split(r'(\d+)', s)]
        sorted_files = sorted(files, key=natural_sort_key)

        # 生成播放列表
        episodes = []
        base = DEMO_VIDEO_BASE.rstrip('/') + '/'
        for idx, filename in enumerate(sorted_files, 1):
            name = f"第{idx}集"
            url = base + filename
            episodes.append(f"{name}${url}")
        return episodes
    
    def _format_result_content(self, result):
        status_icon = "✅" if result.get('success') else "❌"
        port_display = result.get('port') if result.get('port') is not None else "未知"
        content = f"📊 PHP服务检测结果:\n\n{status_icon} 检测端口: {port_display}\n{status_icon} 操作状态: {result['status']}\n\n"
        if 'config_paths' in result:
            for i, config_path in enumerate(result['config_paths'], 1):
                content += f"📁 配置文件{i}: {config_path}\n"
        else:
            content += f"📁 配置文件: {result['config_path']}\n"
        content += "\n"
        if result.get('success'):
            content += f"🌐 可用API地址:\nhttp://0.0.0.0:{port_display}/config.php?mode=scan-only\nhttp://0.0.0.0:{port_display}/config.php?mode=insert\nhttp://0.0.0.0:{port_display}/config.php?mode=cover\n\n✅ 配置已自动更新到此端口"
        else:
            content += f"⚠️ 检测失败，请检查:\n1. PHP服务是否运行\n2. 配置文件是否存在\n3. 文件权限是否足够\n\n📝 错误详情: {result['status']}"
        return content
    
    def _build_web_result_item(self, title, url, result):
        cmd_success = result.get("command_success", False)
        status_icon = "✅" if cmd_success else "❌"
        status_msg = result.get("message", "未知状态")
        response_body = result.get("response", "")
        
        detail = f"🔗 执行命令: {url}\n\n{status_icon} 状态: {status_msg}\n\n"
        if response_body:
            detail += f"📄 响应内容:\n{response_body[:500]}"
        else:
            detail += "📄 无响应内容"
        
        vod_name = f"{title} - {'成功' if cmd_success else '失败'}"
        vod_remarks = f"HTTP {result.get('http_code', '?')}" if result.get('success') else "请求失败"
        
        video_item = {
            "vod_id": f"web_result_{title}",
            "vod_name": vod_name,
            "vod_pic": "https://img.icons8.com/color/96/000000/ok--v1.png" if cmd_success else "https://img.icons8.com/color/96/000000/cancel--v1.png",
            "vod_remarks": vod_remarks,
            "vod_content": detail,
            "vod_play_url": f"{DEFAULT_PLAY_NAME}${get_video_url_with_timestamp()}",
            "vod_play_from": DEFAULT_SOURCE_NAME
        }
        return {"list": [video_item]}
    
    def execute_web_command(self, url):
        result = {
            "success": False,
            "command_success": False,
            "message": "",
            "response": "",
            "http_code": None
        }
        
        try:
            safe_url = urllib.parse.quote(url, safe=':/?=&')
        except Exception as e:
            result["message"] = f"URL编码失败: {str(e)}"
            return result
        
        try:
            req = urllib.request.Request(safe_url, method="GET")
            with urllib.request.urlopen(req, timeout=5) as resp:
                result["http_code"] = resp.getcode()
                content = resp.read().decode('utf-8', errors='ignore')
                result["response"] = content
                result["success"] = 200 <= result["http_code"] < 300
                result["message"] = f"HTTP {result['http_code']}"
        except urllib.error.HTTPError as e:
            result["http_code"] = e.code
            result["message"] = f"HTTP错误: {e.code}"
            try:
                result["response"] = e.read().decode('utf-8', errors='ignore')
            except:
                pass
        except urllib.error.URLError as e:
            result["message"] = f"网络错误: {str(e)}"
        except Exception as e:
            result["message"] = f"请求异常: {str(e)}"
        
        if result["success"]:
            resp_text = result["response"]
            fail_keywords = ["错误", "失败", "❌", "error", "invalid", "not found"]
            success_keywords = ["成功", "✅", "succeed", "ok"]
            if any(kw in resp_text for kw in success_keywords):
                result["command_success"] = True
            elif any(kw in resp_text for kw in fail_keywords):
                result["command_success"] = False
            else:
                result["command_success"] = True
        else:
            result["command_success"] = False
        
        return result
    
    # ---------- 端口检测与更新（持久化到独立文件） ----------
    
    def detect_and_update(self):
        config_paths = [
            "/storage/emulated/0/VodPlus/wwwroot/config.json",
            "/storage/emulated/0/VodPlus/wwwroot/lib/config.json"
        ]
        try:
            port = self.detect_php_port_from_process()
            if port is None:
                return {
                    "port": None,
                    "status": "未检测到任何PHP服务端口，请确认PHP服务是否运行",
                    "config_path": config_paths[0],
                    "config_paths": config_paths,
                    "success": False,
                    "video_url": BASE_VIDEO_URL,
                    "update_results": []
                }
            
            # 更新内存中的共享端口
            Spider._current_port = port
            
            # 更新两个JSON配置文件
            update_results = []
            for config_path in config_paths:
                success, error_msg = self.update_config_file(config_path, port)
                update_results.append({
                    "path": config_path,
                    "success": success,
                    "message": error_msg
                })
            
            # 保存端口到独立配置文件
            persist_success, persist_msg = save_port(port)
            if persist_success:
                persist_status = f"✅ {persist_msg}"
            else:
                persist_status = f"❌ {persist_msg}（端口将不会持久化，下次启动会恢复为旧值）"
            
            success_count = sum(1 for r in update_results if r["success"])
            total_count = len(update_results)
            success_flag = success_count == total_count
            status_msg = f"{'所有' if success_flag else '部分'}配置文件更新成功 ({success_count}/{total_count})"
            details = [f"{'✅' if r['success'] else '❌'} {os.path.basename(r['path'])}: {r['message']}" for r in update_results]
            details.append(persist_status)
            
            full_status = status_msg + "\n" + "\n".join(details)
            
            return {
                "port": port,
                "status": full_status,
                "config_path": config_paths[0],
                "config_paths": config_paths,
                "success": success_flag,
                "video_url": BASE_VIDEO_URL,
                "update_results": update_results
            }
        except Exception as e:
            return {
                "port": None,
                "status": f"检测失败: {str(e)[:100]}",
                "config_path": config_paths[0],
                "config_paths": config_paths,
                "success": False,
                "video_url": BASE_VIDEO_URL
            }
    
    def detect_php_port_from_process(self):
        """
        增强的PHP端口检测：
        1. 遍历 /proc/[pid]/cmdline 直接读取完整命令行，避免ps截断
        2. 使用多种ps命令变体作为后备
        3. 匹配端口时优先匹配 -S 参数后的端口，也支持其他常见模式
        """
        # -------------------- 方法1：通过/proc直接读取cmdline --------------------
        try:
            proc_dir = '/proc'
            if os.path.exists(proc_dir):
                for pid_str in os.listdir(proc_dir):
                    if pid_str.isdigit():
                        cmdline_path = os.path.join(proc_dir, pid_str, 'cmdline')
                        if os.path.isfile(cmdline_path):
                            try:
                                with open(cmdline_path, 'rb') as f:
                                    data = f.read()
                                # cmdline文件以null分隔参数，转换为字符串
                                args = data.split(b'\x00')
                                cmdline = ' '.join(arg.decode('utf-8', errors='ignore') for arg in args if arg)
                                if 'php' in cmdline.lower():
                                    # 优先匹配 -S 0.0.0.0:端口 或 -S 127.0.0.1:端口
                                    match = re.search(r'-S\s+[^\s:]+:(\d{4,5})', cmdline, re.IGNORECASE)
                                    if match:
                                        port = int(match.group(1))
                                        if 1024 <= port <= 65535:
                                            return port
                                    # 其次匹配其他可能包含的端口模式
                                    numbers = re.findall(r':(\d{4,5})', cmdline)
                                    for num in numbers:
                                        port = int(num)
                                        if 1024 <= port <= 65535:
                                            return port
                            except:
                                continue
        except Exception as e:
            # 如果/proc访问失败，继续尝试其他方法
            pass

        # -------------------- 方法2：使用多种ps命令 --------------------
        ps_commands = [
            ['ps', 'aux'],
            ['ps', '-ef'],
            ['ps', '-A'],
            ['ps', 'auxww'],  # 显示完整命令行
            ['ps', '-w'],
            'ps aux | grep php | grep -v grep'  # shell命令，用shell执行
        ]
        
        for cmd in ps_commands:
            try:
                if isinstance(cmd, list):
                    result = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
                else:
                    # shell命令
                    result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=3)
                
                if result.returncode == 0:
                    lines = result.stdout.split('\n')
                    for line in lines:
                        if 'php' in line.lower() and 'grep' not in line:
                            # 匹配端口号
                            numbers = re.findall(r':(\d{4,5})', line)
                            for num in numbers:
                                port = int(num)
                                if 1024 <= port <= 65535:
                                    return port
            except:
                continue
        
        # 如果所有方法都失败，返回None
        return None
    
    def update_config_file(self, config_path, new_port):
        try:
            if not os.path.exists(config_path):
                return False, f"配置文件不存在: {config_path}"
            if not os.access(config_path, os.W_OK):
                return False, f"没有写入权限: {config_path}"
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            updated_count = 0
            if 'sites' in config and isinstance(config['sites'], list):
                for i, site in enumerate(config['sites']):
                    if 'api' in site and isinstance(site['api'], str):
                        api = site['api']
                        old_api = api
                        api = re.sub(r'http://0\.0\.0\.0:\d+', f'http://0.0.0.0:{new_port}', api)
                        if old_api != api:
                            config['sites'][i]['api'] = api
                            updated_count += 1
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            if os.path.getsize(config_path) > 0:
                return True, f"更新了 {updated_count} 个站点"
            else:
                return False, "文件写入失败"
        except json.JSONDecodeError as e:
            return False, f"JSON解析失败: {e}"
        except Exception as e:
            return False, f"更新失败: {str(e)}"