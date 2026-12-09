# tvbox-config · 视频源订阅与分客户端版本

把全网视频源做成**可验证、可订阅、按客户端分版**的仓库：采集 → 实测 → 目录 → 按软件出配置 → Pages 订阅站。

- **订阅站**：https://hebijunge.github.io/tvbox-config/ecosystems/
- **主站导航**：https://hebijunge.github.io/tvbox-config/
- **当前版本基线**：2026-12-09 实测（CMS + Spider/CSP + DRPY；成人线单独维护，不在此仓库发布）

## 快速订阅

### TVBox / 影视仓 / FongMi / OK影视 / PickTV / ZyPlayer / MarcoMovie

推荐版（4 站：CMS，均有分类 + 搜索；金鹰为低码率快速备选）：

```text
https://ghproxy.net/https://raw.githubusercontent.com/hebijunge/tvbox-config/main/dist/ecosystems/tvbox/video-recommended.json
```

全量版（149 站：CMS + DRPY + Spider）：

```text
https://ghproxy.net/https://raw.githubusercontent.com/hebijunge/tvbox-config/main/dist/ecosystems/tvbox/video-full.json
```

按画质备选池（按实测分辨率分档；池内站点名已改为 `1080P①` / `720P①` / `SD①`，按码率+起播排序）：

- 1080P（6 站）：`dist/ecosystems/tvbox/video-1080p.json`
- 720P（7 站）：`dist/ecosystems/tvbox/video-720p.json`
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

- 当前 `dist/` 与 `sources/cms/` 由 `scripts/build_cms_catalog.py`、`build_video_versions.py`、`build_ecosystem_versions.py` 基于 2026-12-09 实测证据生成。
- 旧版 `tvbox.json` / `vod.json` / `live.json` / `exports/` 仍由每日 CI 管线维护；新分客户端版本尚未并入每日自动重建，当前为固定快照。
- Pages 发布：`.github/workflows/pages.yml` 自动发布 `dist/ecosystems` 与订阅页；修改 `dist/**` 或 `ecosystems/**` 会触发。

## 旧版订阅（兼容保留）

- 推荐：`tvbox_recommended.json`（实测可连通）
- 全量：`tvbox.json`
- 点播/直播/短剧：`vod.json` / `live.json` / `short.json`
- 健康分层：`exports/healthy.json`、`exports/usable.json`、`exports/all.json`
- 状态：`status.json`；上游校验：`checks.json`

## 上游可用性（自动回写）

<!-- availability:start -->
（由 validate-sources 每日巡检自动回写）
<!-- availability:end -->
