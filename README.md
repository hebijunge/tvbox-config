# tvbox-config · 视频源订阅与分客户端版本

把全网视频源做成**可验证、可订阅、按客户端分版**的仓库：采集 → 实测 → 目录 → 按软件出配置 → Pages 订阅站。

- **订阅站**：https://hebijunge.github.io/tvbox-config/ecosystems/
- **主站导航**：https://hebijunge.github.io/tvbox-config/
- **当前版本基线**：2026-12-09 实测（CMS + Spider/CSP + DRPY；成人线单独维护，不在此仓库发布）

## 快速订阅

### TVBox / 影视仓 / FongMi / OK影视 / PickTV / ZyPlayer / MarcoMovie

推荐版（4 站：巨量 / 木吉 / 大众 / 金鹰，均有分类 + 搜索；2026-12-12 实测替换超时的西瓜）：

```text
https://ghproxy.net/https://raw.githubusercontent.com/hebijunge/tvbox-config/main/dist/ecosystems/tvbox/video-recommended.json
```

全量版（149 站：CMS + DRPY + Spider）：

```text
https://ghproxy.net/https://raw.githubusercontent.com/hebijunge/tvbox-config/main/dist/ecosystems/tvbox/video-full.json
```

按画质备选池（按实测分辨率分档；池内站点名已改为 `1080P①` / `720P①` / `SD①`，按码率+起播排序）：

- 1080P（4 站，2026-12-12 全量实测刷新）：`dist/ecosystems/tvbox/video-1080p.json`
- 720P（4 站，2026-12-12 全量实测刷新）：`dist/ecosystems/tvbox/video-720p.json`
- SD（49 站）：`dist/ecosystems/tvbox/video-sd.json`

猫影视 CatVod 画质池：`dist/ecosystems/catvod/catvod-720p.json`（4 站）、`dist/ecosystems/catvod/catvod-sd.json`（49 站）。

4K 池暂缺：本轮 25 个 4K 命名源 + 6 个 CMS 用《流浪地球2》复测，未出现 2160p（最高 1080x608），暂不建 4K 池。

把 `tvbox` 换成 `yingcang` / `fongmi` / `ok` / `picktv` / `zyplayer` / `marcomovie` 即可得到对应客户端版本：

| 客户端 | 推荐版 | 全量版 |
|---|---|---|
| TVBox / TVBoxOSC | `dist/ecosystems/tvbox/video-recommended.json` | `dist/ecosystems/tvbox/video-full.json` |
| 影视仓 | `dist/ecosystems/yingcang/video-recommended.json` | `dist/ecosystems/yingcang/video-full.json` |
| FongMi / 蜂蜜影视 | `dist/ecosystems/fongmi/video-recommended.json` | `dist/ecosystems/fongmi/video-full.json` |
| OK影视 | `dist/ecosystems/ok/video-recommended.json` | `dist/ecosystems/ok/video-full.json` |
| PickTV | `dist/ecosystems/picktv/video-recommended.json` | `dist/ecosystems/picktv/video-full.json` |
| ZyPlayer | `dist/ecosystems/zyplayer/video-recommended.json` | `dist/ecosystems/zyplayer/video-full.json` |
| MarcoMovie | `dist/ecosystems/marcomovie/video-recommended.json` | `dist/ecosystems/marcomovie/video-full.json` |

多线路同构，把上面的 ghproxy 前缀替换即可：

```text
https://raw.githubusercontent.com/hebijunge/tvbox-config/main/dist/ecosystems/tvbox/video-recommended.json
https://cdn.jsdelivr.net/gh/hebijunge/tvbox-config@main/dist/ecosystems/tvbox/video-recommended.json
https://hebijunge.github.io/tvbox-config/ecosystems/tvbox/video-recommended.json
```

> 含 DRPY / Spider / CatVod 的版本依赖仓内 `deps/`：请优先 ghproxy / raw / jsDelivr。Pages 通道不带 `deps/`，只适合 CMS-only 版本。

### 猫影视 CatVod（仅 Spider/CSP）

```text
https://ghproxy.net/https://raw.githubusercontent.com/hebijunge/tvbox-config/main/dist/ecosystems/catvod/catvod-global-c5.json
https://ghproxy.net/https://raw.githubusercontent.com/hebijunge/tvbox-config/main/dist/ecosystems/catvod/catvod-global-c3plus.json
```

- 全局 C5：77 站；全局 C3+：130 站。
- 单站自带 jar 的源另出 per-jar 分组，索引：`dist/ecosystems/catvod/index.json`。
- CatVod **不吃 CMS JSON/XML 和 DRPY**；全局版用 `tvbox.json` 顶层 spider，发布时需连同 `deps/` 托管。

## 源形式与版本

| 形式 | 说明 | 产物 |
|---|---|---|
| CMS JSON（type1） | 标准 `api.php/provide/vod`，`ac=list/detail` | `dist/cms/cms-json.json` |
| CMS XML（type0） | `<rss><list><video>`，字段名可能不同 | `dist/cms/cms-xml.json` |
| Spider/CSP（type3） | 真机五关；C5/C3+ | `dist/spider/spider-c5.json`、`spider-c3plus.json` |
| DRPY 本地 JS | Node 沙箱五关；D5/D3+ | `dist/drpy/drpy-d5.json`、`drpy-full.json` |
| 总视频 | CMS + DRPY + Spider 合成 | `dist/video/video-recommended.json`、`video-full.json` |
| 客户端分版 | 按软件目录 | `dist/ecosystems/<client>/` |

版本索引：`dist/ecosystems/index.json`；CMS 目录：`dist/cms/catalog.json`。

## 质量口径

- **只认实测**：不是 HTTP 200 就算可用；CMS 走搜索 → 详情 → 取链 → 媒体探测；Spider/CSP 走真机五关；DRPY 走 Node 沙箱五关。
- **画质/速度**：媒体用 ffprobe 实测分辨率/码率，首片测速度比与起播；画质随片源变化，目录标“最高实测/典型”，不外推全站。
- **推荐版**只放通过「分类 + 搜索」实测的 CMS 站，画质分级见全量；**全量版**包含 DRPY/Spider/短剧等更多源，type 语义与能力因客户端而异，体感可能参差。
- **成人线单独维护**，不进入本仓库版本；如发现源名干净但内容涉黄，直接剔除。
- **安全**：jar/js/py 都是可执行代码，只收可信来源；公共推荐不自动加载陌生 spider 包。

## 仓库结构

```text
dist/                     按形式 + 按客户端生成的订阅版本
  cms/                    CMS JSON/XML
  spider/                 Spider/CSP
  drpy/                   DRPY
  video/                  总视频
  ecosystems/             按客户端（tvbox/yingcang/fongmi/ok/picktv/zyplayer/marcomovie/catvod）
sources/cms/              CMS 源记录（form/role/evidence）
scripts/build_*           目录/版本生成器
probe/                    实测证据（sites/csp/drpy 等）
deps/                     jar/js/json 依赖（本地路径，供订阅配置引用）
exports/                  旧版健康分层导出
lives/                    直播源
tvbox.json / vod.json …   旧版全量配置
```

## 更新方式

- **推荐版 / 1080P / 720P**：由每日 CI 调用 `scripts/build_dist_versions.py`，以 `state/quality_pools.json`（质量审计事实源）重建，并按 `state/sites_state.json` 剔除死源，报告见 `state/dist_build_report.json`；全量版按 `probe/csp_probe`（CSP C3+）与 `probe/drpy_probe`（DRPY D3+）逐站校验、同位补血；SD 暂按上版复制。
- 旧版 `tvbox.json` / `vod.json` / `live.json` / `exports/` 仍由每日 CI 管线维护。
- **周度审计**：`quality-audit.yml` 每周日实测 CMS 候选并刷新 `state/quality_pools.json`（留证 `state/quality_audit.json`）；CSP/DRPY 画质实测仍由本地设备审计后提交。
- **池下限告警**：每日构建后 `dist_health_alert.py` 检查推荐/1080P/720P 数量，不足自动开 issue，恢复自动关闭。
- 画质池的实测证据与刷新记录见 `docs/quality-audit-20261212.md`。
- Pages 发布：`.github/workflows/pages.yml` 自动发布 `dist/ecosystems` 与订阅页；修改 `dist/**` 或 `ecosystems/**` 会触发。

## 旧版订阅（兼容保留）

- 推荐：`tvbox_recommended.json`（实测可连通）
- 全量：`tvbox.json`
- 点播/直播/短剧：`vod.json` / `live.json` / `short.json`
- 健康分层：`exports/healthy.json`、`exports/usable.json`、`exports/all.json`
- 状态：`status.json`；上游校验：`checks.json`

## 上游可用性（自动回写）

<!-- availability:start -->
| 上游 | 状态 | 字节数 | 指纹 | 连续失败 | 最近通过 |
|------|------|--------|------|----------|----------|
| feishu-sync | 🟢 可用 | 1294552 | `9171aa70e4c2` | 0 | 2026-12-21 04:16:07 |
| juhe-tvapi | 🟢 可用 | 47345 | `0faa16e2daec` | 0 | 2026-12-21 04:16:07 |
| qist/jsm | 🟢 可用 | 41680 | `9b716b2bc326` | 0 | 2026-12-21 04:16:07 |
| qist/js | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| qist/dianshi | 🟢 可用 | 40983 | `17316cb8f93f` | 0 | 2026-12-21 04:16:07 |
| qist/fty | 🟢 可用 | 11611 | `1036d8ce07d1` | 0 | 2026-12-21 04:16:07 |
| qist/XYQ | 🟢 可用 | 19018 | `bce6b21e1c9b` | 0 | 2026-12-21 04:16:07 |
| qist/0821 | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| qist/0825 | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| qist/0826 | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| qist/0827 | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| qist/367 | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| qist/9918 | 🟢 可用 | 15401 | `807a297ef5a0` | 0 | 2026-12-21 04:16:07 |
| qist/99188 | 🟢 可用 | 15378 | `5b08a9ac5f06` | 0 | 2026-12-21 04:16:07 |
| gao/js | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| gao/XYQ | 🟢 可用 | 19203 | `82db008c0fa4` | 0 | 2026-12-21 04:16:07 |
| gao/0821 | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| gao/0825 | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| gao/0826 | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| gao/0827 | 🟢 可用 | 9973 | `1c2b6b2f9aa0` | 0 | 2026-12-21 04:16:07 |
| cluntop/jsm | 🟢 可用 | 40273 | `a6653d3e64c2` | 0 | 2026-12-21 04:16:07 |
| cluntop/box | 🟢 可用 | 29148 | `66cf45312c4b` | 0 | 2026-12-21 04:16:07 |
| cluntop/fun | 🟢 可用 | 34725 | `b64ba7faa095` | 0 | 2026-12-21 04:16:07 |
| cluntop/aa | 🟢 可用 | 16215 | `7c28549d4358` | 0 | 2026-12-21 04:16:07 |
| cluntop/bb | 🔴 失效 | - | `-` | 18 | 2026-10-29 05:16:14 |
| cluntop/wv | 🟢 可用 | 3406 | `3172c3f8a933` | 0 | 2026-12-21 04:16:11 |
| cluntop/test | 🟢 可用 | 1923 | `9f57a4a67587` | 0 | 2026-12-21 04:16:11 |
| nxppru/jsm | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| nxppru/js | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| nxppru/dianshi | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| nxppru/fty | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| nxppru/XYQ | 🟢 可用 | 19018 | `bce6b21e1c9b` | 0 | 2026-12-21 04:16:11 |
| nxppru/0821 | 🟢 可用 | 21010 | `8565b80bf942` | 0 | 2026-12-21 04:16:11 |
| nxppru/0825 | 🟢 可用 | 27092 | `44edcae15eff` | 0 | 2026-12-21 04:16:11 |
| nxppru/0826 | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| nxppru/0827 | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| top98 | 🟢 可用 | 16543 | `9e3411a57300` | 0 | 2026-12-21 04:16:11 |
| wex/newwex | 🟢 可用 | 33846 | `658aab6b6741` | 0 | 2026-12-21 04:16:11 |
| pg/jsm | 🟢 可用 | 34366 | `aca21bfad0bf` | 0 | 2026-12-21 04:16:11 |
| fatcat/tv | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| liu673cn/m | 🚫 黑名单 | - | `-` | 0 | 2026-09-20 06:58:54 |
| deepseek/8815wmz | 🔴 失效 | 30527 | `bd4edab3407a` | 10 | 2026-10-29 05:15:49 |
| deepseek/gaoops404 | 🟢 可用 | 17547 | `e8e1450749e9` | 0 | 2026-12-21 04:16:11 |
| deepseek/gao777520 | 🟢 可用 | 17547 | `e8e1450749e9` | 0 | 2026-12-21 04:16:11 |
| tushen6/tvbox | 🔴 失效 | 8115 | `224249b4b2d2` | 2 | 2026-12-20 06:00:55 |
| victor/tvbox | 🟢 可用 | 49829 | `c979bbce4a30` | 0 | 2026-12-21 04:16:11 |
| franksun/cks2026 | 🟢 可用 | 23989 | `7a0fc8068beb` | 0 | 2026-12-21 04:16:11 |
| yingm/dm | 🟢 可用 | 8737 | `4cd6fd0b453b` | 0 | 2026-12-21 04:16:11 |
| bocai/x4pro | 🔴 失效 | 84605 | `8a652f6b94d7` | 14 | 2026-11-13 06:25:06 |
| bocai/x4 | 🟢 可用 | 56438 | `6640c6cc3d61` | 0 | 2026-12-21 04:16:11 |
| bocai/update | ⚫ 已停用 | - | `-` | 6 | 2026-12-12 11:19:39 |
| xingfu/bbm | 🟢 可用 | 53722 | `8cd2c64de453` | 0 | 2026-12-21 04:16:11 |
| fantaiying/tv | 🔴 失效 | 18351 | `fe338649b018` | 12 | 2026-10-15 06:11:03 |
| aowu/kstore | 🟢 可用 | 15131 | `81704e1842bf` | 0 | 2026-12-21 04:16:11 |
| shaoer/tv | 🟢 可用 | 35203 | `a242c276c64b` | 0 | 2026-12-21 04:16:11 |
| laozhang/serv00 | 🟢 可用 | 12834 | `d4f3737adace` | 0 | 2026-12-21 04:16:11 |
| zhouj/box | 🟢 可用 | 5803 | `adb8c317552c` | 0 | 2026-12-21 04:16:01 |
| cainisi/tv | 🟢 可用 | 16013 | `727600c8f311` | 0 | 2026-12-21 04:16:01 |
| xiaxia/qk4k | 🟢 可用 | 22658 | `1e5cc37784ec` | 0 | 2026-12-21 04:16:11 |
| xiaokai/kai | 🟢 可用 | 20844 | `6507a05f0e5b` | 0 | 2026-12-21 04:16:11 |
| dongli/chigua | 🔴 失效 | 60026 | `af6ae9d0d52d` | 12 | 2026-10-15 06:11:03 |
| juwan/xhz | 🟢 可用 | 19728 | `7594130e1ba6` | 0 | 2026-12-21 04:16:01 |
| hajimi/kstore | 🟢 可用 | 59960 | `43993a0517ed` | 0 | 2026-12-21 04:16:01 |
| zhenliu/cccimg | 🟢 可用 | 33298 | `a6f843784086` | 0 | 2026-12-21 04:16:01 |
| xiaohuban/hb | 🔴 失效 | 107504 | `fb884e81016b` | 12 | 2026-10-15 06:11:03 |
| tianshen/iy | 🔴 失效 | 95892 | `ed96329fd12d` | 12 | 2026-10-15 06:11:03 |
| xingwei/kstore | 🟢 可用 | 37385 | `1913caf07282` | 0 | 2026-12-21 04:16:07 |
| ysc/wangxiaoer-tvbox | 🟢 可用 | 33846 | `658aab6b6741` | 0 | 2026-12-21 04:16:07 |
| sv/tiantian-qiaoji | 🟢 可用 | 41791 | `501fbca4734f` | 0 | 2026-12-21 04:16:11 |
| sv/api | 🟢 可用 | 60179 | `1e42307f5fdb` | 0 | 2026-12-21 04:16:11 |
| sv/feimao | 🟢 可用 | 23283 | `f7c9b666cf68` | 0 | 2026-12-21 04:16:11 |
| sv/wangxiaoer | 🟢 可用 | 27934 | `45c10db6b013` | 0 | 2026-12-21 04:16:11 |
| sv/xiaobudian | 🟢 可用 | 35955 | `024c480be071` | 0 | 2026-12-21 04:16:11 |
| sv/xiaomi | 🟢 可用 | 18269 | `d69559a1d7fe` | 0 | 2026-12-21 04:16:11 |
| sv/xiaosa | 🟢 可用 | 62428 | `6b42af294f86` | 0 | 2026-12-21 04:16:11 |
| sv/liucn-m | 🟢 可用 | 57874 | `784d1e374385` | 0 | 2026-12-21 04:16:11 |
| sv/changqing | 🟢 可用 | 24728 | `3a3fbd37936e` | 0 | 2026-12-21 04:16:11 |
| sv/iqinu | 🔴 失效 | 46286 | `4284d960a04a` | 12 | 2026-10-15 06:11:03 |
| sv/fenxiangzhe | 🟢 可用 | 83634 | `3d06706f4582` | 0 | 2026-12-21 04:16:11 |
| sv/lege-dj | 🟢 可用 | 40179 | `2c3010461fcb` | 0 | 2026-12-21 04:16:11 |
| sv/fongmi-z | 🟢 可用 | 18346 | `e2ce3bab3cbf` | 0 | 2026-12-21 04:16:11 |
| sv/xiaogege | 🟢 可用 | 6185 | `b3612dd5ed79` | 0 | 2026-12-21 04:16:07 |
| sv/tianwei | 🟢 可用 | 51249 | `ca637f0d2781` | 0 | 2026-12-21 04:16:11 |
| sv/tiantiankaixin | 🟢 可用 | 65316 | `c7915f8f26c0` | 0 | 2026-12-21 04:16:11 |
| sv/xiangyaqing | 🟢 可用 | 33882 | `df4c4da45d12` | 0 | 2026-12-21 04:16:11 |
| sv/baipiao | 🟢 可用 | 4633 | `66216c15de73` | 0 | 2026-12-21 04:16:11 |
| sv/xiquyinyue | 🟢 可用 | 13739 | `8ee9bb2639a4` | 0 | 2026-12-21 04:16:11 |
| shiguang/svip | 🟢 可用 | 108349 | `8832da306e2e` | 0 | 2026-12-21 04:16:11 |
| jinying/wdjyys | 🟢 可用 | 69634 | `b71483ed7603` | 0 | 2026-12-21 04:16:07 |
| cluntop/yt | 🔴 失效 | - | `-` | 16 | - |
| feimao2/catvod | ⚫ 已停用 | - | `-` | 14 | 2026-09-25 10:09:09 |
| canary/moyu-direct | 🟢 可用 | 34071 | `6022c23ac195` | 0 | 2026-12-21 04:16:11 |
| sv/quanying | 🟢 可用 | 28809 | `6b031343e816` | 0 | 2026-12-21 04:16:11 |
| guovin-gd-ipv4 | 🟢 可用 | 106329 | `7b6f299f36c3` | 0 | 2026-12-21 04:16:11 |
| guovin-release | 🟢 可用 | 263085 | `30e78fb068be` | 0 | 2026-12-21 04:16:11 |
| 3377-iptv | 🟢 可用 | 565501 | `3ae79899ebd4` | 0 | 2026-12-21 04:16:11 |
| kshao123-tv | 🟢 可用 | 675663 | `6e3a875166b6` | 0 | 2026-12-21 04:16:11 |
| bestfan-status | 🟢 可用 | 105709 | `e8733779f798` | 0 | 2026-12-21 04:16:11 |
| bruce0422-iptv | 🟢 可用 | 835945 | `e893403f9105` | 0 | 2026-12-21 04:16:11 |
| juntv-main | 🟢 可用 | 356847 | `cb77553590ba` | 0 | 2026-12-21 04:16:11 |
| zhi35-iptv | 🟢 可用 | 81996 | `efbeea5e8921` | 0 | 2026-12-21 04:16:11 |
| itcoffe-itv | 🟢 可用 | 183245 | `470a430a0162` | 0 | 2026-12-21 04:16:11 |
| xuy132-tv | ⚫ 已停用 | - | `-` | 10 | 2026-11-23 05:57:29 |
| svefnz-iptvn | 🟢 可用 | 72105 | `bbccdf6e3352` | 0 | 2026-12-21 04:16:11 |
| yoursmile66-tvbox | 🟢 可用 | 114941 | `642a23605a7a` | 0 | 2026-12-21 04:16:11 |
| ibert-fmml | 🟢 可用 | 26772 | `ff2ecd34f25e` | 0 | 2026-12-21 04:16:11 |
| ibert-ycl | 🟢 可用 | 35029 | `51ad8d105470` | 0 | 2026-12-21 04:16:11 |
| vbskycn-iptv4 | 🟢 可用 | 78232 | `408c893732ce` | 0 | 2026-12-21 04:16:11 |
| yuechan-iptv | 🟢 可用 | 33681 | `0d381407e060` | 0 | 2026-12-21 04:16:11 |
| burningc4-iptv | 🟢 可用 | 8021 | `6a888a9258bd` | 0 | 2026-12-21 04:16:11 |
| hujingguang-cntv | 🟢 可用 | 14032 | `442e462a2ab8` | 0 | 2026-12-21 04:16:11 |
| ccsh-iptv | 🟢 可用 | 1488523 | `79ef2dca0623` | 0 | 2026-12-21 04:16:11 |
| kimwang-bbxx365lite | 🟢 可用 | 1162783 | `f0fd3b3c487a` | 0 | 2026-12-21 04:16:11 |
| iptv0610-xp | 🔴 失效 | - | `-` | 11 | 2026-10-22 04:21:00 |
| fanmingming-index | 🟢 可用 | 28517 | `76cf22fd7d77` | 0 | 2026-12-21 04:16:11 |
| yang-gather | 🟢 可用 | 26227 | `f945658ede25` | 0 | 2026-12-21 04:16:11 |
| xisohi-china-iptv | 🟢 可用 | 131577 | `02fcd8e147bb` | 0 | 2026-12-21 04:16:11 |
| kilvn-iptv | ⚫ 已停用 | - | `-` | 15 | - |
| iill-gather | ⚫ 已停用 | - | `-` | 15 | - |
| zbds-iptv4 | ⚫ 已停用 | - | `-` | 15 | - |
| zwc456baby-iptv | ⚫ 已停用 | - | `-` | 15 | - |
| yang-migu | ⚫ 已停用 | - | `-` | 15 | - |
| romaxa55-cn | 🟢 可用 | 6646 | `1c115c0c1622` | 0 | 2026-12-21 04:16:11 |
| qist/duanju | 🔴 失效 | - | `-` | 16 | - |
| qist/duoduo | 🔴 失效 | - | `-` | 16 | - |
| qist/wogg | 🔴 失效 | - | `-` | 16 | - |
| gao/duanju | 🔴 失效 | - | `-` | 16 | - |
| nxppru/duanju | 🔴 失效 | - | `-` | 16 | - |
| cluntop/duanju | 🔴 失效 | - | `-` | 16 | - |
<!-- availability:end -->
