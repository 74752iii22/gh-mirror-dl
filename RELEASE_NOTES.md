# GHMirrorDL v1.0.2

**界面全面焕新（柔和浅色）+ 拖拽/粘贴/Release 页面直接解析 + 极速动态调度**：输入 GitHub Release 或仓库地址即可列出该版本全部文件并一键下载；输入框支持直接粘贴、拖入链接或 `.url` 文件；下载引擎升级为 13 节点探测、实时吞吐动态重加权、最高 192 线程与多节点聚合，尽可能把带宽跑满。

> 风险前置提示：本软件仅提供下载调度与协议适配，输出仅供学习与效率参考，不能替代人工审核；下载内容的合法性与安全性由来源决定，请遵守版权与平台规则，运行可执行文件前建议先做安全扫描。

## 下载

| 文件 | 说明 |
| --- | --- |
| `GHMirrorDL.exe` | Windows x64 单文件绿色版（已内置 aria2c 1.37.0 与 yt-dlp，由 GitHub Actions 在 `windows-latest` 构建） |
| `SHA256SUMS.txt` | EXE 的 SHA-256 校验值 |

> 校验方式（Windows PowerShell）：`Get-FileHash .\GHMirrorDL.exe -Algorithm SHA256`，结果应与 `SHA256SUMS.txt` 一致。请确认下载完整后再运行，若 EXE 报 “Could not load PyInstaller's embedded PKG archive” 通常是下载不完整导致。

## v1.0.2 更新内容

### 1. 全新柔和浅色界面（非鲜艳、非纯黑白）

- 采用低饱和“晨雾蓝灰”主题：浅蓝灰底色 `#EDF1F6`、柔和白卡片 `#FBFCFE`、雾蓝主色 `#5C83B8`，长时间使用不刺眼。
- 顶部品牌 + 胶囊分段导航（**下载 / 节点 / 设置**），去掉侧边栏与堆叠控件；导航选中指示块平滑滑动。
- 下载页居中大圆角输入框：左侧链接图标、占位提示、右侧圆形箭头提交按钮；聚焦柔和描边、拖拽悬停高亮并提示“松开即可导入链接”、解析时按钮双弧旋转。
- 低频功能全部收进 **设置** 页：保存目录、硬件自适应/手动线程与分块、SHA-256、GitHub Token、内置引擎状态、13 个镜像源逐项开关（折叠面板）与恢复默认、关于与仓库入口。
- 动效覆盖常用交互：按钮悬停/按压颜色过渡、开关滑块缓动、输入框聚焦柔光、页面切换滑入、进度条数值缓动与探测期往返动画、节点速度条生长动画、日志面板平滑展开/收起、底部 Toast 滑入滑出（完成任务可点“打开文件夹”）。

### 2. 输入区：粘贴 / 拖拽 / Release 页直接查看文件并下载

- **直接输入或粘贴 GitHub Release 地址**（`/releases/tag/v1.0.2`、`/releases/latest`、`/releases`，甚至仓库根地址 `https://github.com/owner/repo`），自动解析并列出该版本的全部可下载文件（名称 + 大小），点击任意一行即可开始下载。
- **拖拽链接**：窗口任意位置可拖入链接文字（依赖 `tkinterdnd2`，已打包进 EXE）；若环境不可用，Windows 自动退回系统 `WM_DROPFILES`，支持拖入 `.url` / `.webloc` / `.txt` 等包含链接的文件。
- **粘贴**：输入框下方提供“粘贴”按钮与 `Ctrl+V`；链接前后带中文、空格或标点也能准确提取。
- Release 解析优先走 GitHub REST API（可在设置页填 Token 提高限额）；API 限流/不可用时自动回退到并发抓取网页 `expanded_assets` 片段（直连 + 多个镜像并发，实测约 2–3 秒），失败给出中文原因并保留重试/刷新。
- 直接指向文件的 `/releases/download/...` 链接按普通文件下载处理，不误判为 Release 页面。

### 3. 极速下载引擎（尽量跑满带宽）

- **13 个候选节点**：GitHub 直连、gh.monlor.com、gh-proxy.com、gh-proxy.org、ghproxy.net、ghproxy.cfd、gh.nxnow.top、ghfast.top、gh.llkk.cc、ghproxy.cn、mirror.ghproxy.com、gh.ddlc.top、github.moeyy.xyz；启动时并发实测筛选，旧配置自动合并新增节点。
- **硬件自适应极速档**：自动线程数 = `max(16, CPU 逻辑线程 × 12)`，受内存约束（<4GB→24、<8GB→64、<16GB→128、≥16GB→192，最高 192），并按文件大小限制（<512KB→1、<4MB→8、<32MB→32、<128MB→64、<512MB→112）；分块目标为 `文件大小 ÷ (线程数 × 4)`，规整到 256KB–8MB。示例：12 线程 CPU / 32GB 内存下载 1.45GB 文件 → 144 线程、4MB 分块。
- **实时吞吐动态调度**：每个节点维护下载吞吐 EWMA，每 1.2 秒按实时速度重新计算权重（低于最快节点 15% 或失败≥2 次的节点权重归零，单节点权重上限 16）；慢节点/失败节点自动降权，分块优先分给当前最快的节点，日志记录每次调度变化。
- **多节点并发聚合**：首轮按权重把分块分发到多个可用节点同时拉取，而非只用一个节点；失败自动改派其他节点重试，读取超时 10 秒；请求 `Accept-Encoding: identity` 避免压缩干扰字节范围。
- **连接参数拉满**：aria2 启用 `split` 上限 32、`max-connection-per-server=16`、`min-split-size=1M`、`piece-length=1M`、`bt-max-peers=200`、DHT、LPD、`file-allocation=none`；yt-dlp 启用 `--concurrent-fragments 32`。
- **断点续传 + 暂停/继续/取消 + SHA-256 校验**保持不变；完成后进度卡片展示峰值速度与 SHA-256 校验结果。

### 4. 支持的下载方式（全协议）

| 链接类型 | 使用引擎 | 说明 |
| --- | --- | --- |
| GitHub 链接（Release 文件 / Release 页面 / raw / archive 等） | 镜像智能引擎 | 13 节点并发测速 → 多节点按实时速度权重并发聚合 → 多线程分块 + 断点续传 |
| 普通 HTTP(S) 直链 | 镜像智能引擎 | 仅使用直连节点，多线程分块 |
| FTP / FTPS / SFTP | aria2c JSON-RPC | 并发连接（上限 32，服务端可限制），支持续传 |
| BitTorrent 种子（`.torrent` 链接） | aria2c JSON-RPC | 自动跟随种子下载全部文件，DHT/LPD，BT 节点上限 200 |
| 磁力链接 `magnet:?xt=urn:btih:...` | aria2c JSON-RPC | 元数据解析完成后自动下载并回填真实文件名 |
| Metalink（`.meta4` / `.metalink`） | aria2c JSON-RPC | 自动跟随描述文件下载 |
| M3U8 / HLS / DASH | yt-dlp | 32 个分片并发下载并合并 |
| 视频站点（B站、抖音、YouTube、小红书、微博、快手、西瓜、A站、爱奇艺、优酷、腾讯视频、芒果TV、斗鱼、虎牙、Twitch、Vimeo、Twitter/X、Instagram、TikTok、SoundCloud 等） | yt-dlp | 自动解析标题命名；不支持 DRM 加密与会员/登录内容 |
| 迅雷专链 `thunder://` | 自动解码 | 还原为标准 URL 后分派到对应引擎（不支持迅雷私有协议/P2P 加速） |
| ed2k 电驴链接 | — | 需要 eMule/aMule 内核，本版本仅识别并提示，不支持下载 |

### 5. 测试与发布流水线

本次发行由 `.github/workflows/build.yml` 自动完成：

1. 安装 `pyinstaller pillow tkinterdnd2`，下载 aria2c 1.37.0 与最新稳定版 yt-dlp 到 `vendor/`；
2. `python tests/test_offline.py` 离线单测（URL/迅雷解码/镜像过滤/排序/硬件策略/Release 解析/拖拽链接提取，全部离线不联网）；
3. 生成图标并用 PyInstaller 打包单文件 EXE（含 aria2c、yt-dlp、tkinterdnd2/tkdnd 及全部 `ghmdl` 子模块）；
4. 运行 `GHMirrorDL.exe --smoke-test`：离线构建完整界面、渲染三页、合成 Release 卡片与资产列表、展开日志与通知条，输出 `SMOKE OK`；
5. 运行 `GHMirrorDL.exe --enginetest`：本地回环实测内置 aria2c 与 yt-dlp 完成真实下载（`ENGINETEST OK`）；
6. 生成 `SHA256SUMS.txt`，创建/更新 `v1.0.2` Release 并上传 `GHMirrorDL.exe` 与 `SHA256SUMS.txt`（同名已存在则覆盖资产并更新说明）。

## 使用提示

- 把 GitHub Release 页面地址粘贴/拖进输入框，稍等 1–3 秒出现文件列表，点击对应文件的“下载”或文件行即可开始。
- 保存目录、SHA-256、GitHub Token、镜像源开关都在右上角 **设置**；测速与实时节点状态在 **节点**。
- 下载页内容超过窗口高度时支持滚轮滚动；日志面板默认收起，可随时展开。

## 已知限制与风险

- **速度不作绝对保证**：>10MB/s 的最低速度无法由软件单方面保证。实际速度取决于用户网络、源站限速、公共镜像节点质量与时段；软件侧已做 13 节点探测、实时动态权重、最高 192 线程与多节点聚合，但在云主机测试环境中受限于云主机出口带宽（单流约 0.6MB/s，多节点聚合峰值约 2.3MB/s，无法代表用户本地网络）。
- 第三方公共镜像节点（如 gh-proxy、ghproxy、monlor 等）可用性、速度与隐私策略随时可能波动或失效；下载时自动探测并跳过失败节点，失败时自动换节点重试。
- 内置 aria2c / yt-dlp 为上游开源发行版；视频站点解析规则经常变化，若失效需等待 yt-dlp 更新并发布新版本；DRM、付费或登录内容无法下载。
- BT / 磁力下载会做种上传，可能产生上行流量；请勿下载或分享侵权、违法内容。
- EXE 未购买代码签名证书，Windows SmartScreen 可能提示“未知发布者”，需点“更多信息 → 仍要运行”。
- 本软件只做下载调度，不托管、不修改任何第三方文件；下载内容的合法性与安全性由来源决定。
- 本发行说明与软件输出仅供学习与效率参考，不构成任何形式的担保。
