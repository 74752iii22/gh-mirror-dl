# GHMirrorDL v1.0.2

**功能升级：GitHub Release 页面解析 + 拖拽/粘贴链接 + 13 节点实时动态调度极速引擎**。

> 风险提示：本软件仅提供下载调度与协议适配，输出仅供学习与效率参考，不能替代人工审核；下载内容的合法性与安全性由来源决定，请遵守版权与平台规则。

## 下载

| 文件 | 说明 |
| --- | --- |
| `GHMirrorDL.exe` | Windows x64 单文件绿色版（内置 aria2c 1.37.0、yt-dlp 与 tkinterdnd2/tkdnd，由 GitHub Actions 在 `windows-latest` 构建） |
| `SHA256SUMS.txt` | EXE 的 SHA-256 校验值 |

> 校验方式（Windows PowerShell）：`Get-FileHash .\GHMirrorDL.exe -Algorithm SHA256`，结果应与 `SHA256SUMS.txt` 一致。若 EXE 报 “Could not load PyInstaller's embedded PKG archive”，通常是下载不完整导致，请重新完整下载。

## v1.0.2 功能更新

### 1. Release 页面解析与资产下载

- 直接输入、粘贴或拖入 GitHub Release 地址（`/releases/tag/{tag}`、`/releases/latest`、`/releases`）或仓库根地址 `https://github.com/{owner}/{repo}`，自动解析该版本并列出全部可下载文件（文件名 + 大小），选择文件即可开始下载。
- 解析优先调用 GitHub REST API（可在配置中填写 `github_token` 提高限额）；API 限流或不可用时自动回退为并发抓取网页 `releases/expanded_assets/{tag}` 片段（直连 + 多个镜像，最先成功者生效），实测约 2–3 秒。
- 直接文件链接 `/releases/download/...` 按普通文件下载处理，不误判为 Release 页面；不存在或无附件的 Release 返回中文错误原因，可刷新重试。

### 2. 链接导入：粘贴 / 拖拽 / 文本提取

- 支持把链接文字拖入程序任意位置（`tkinterdnd2`，EXE 已内置）；环境不支持 TkDND 时，Windows 自动回退系统 `WM_DROPFILES`，支持拖入 `.url` / `.webloc` / `.txt` 等包含链接的文件。
- 支持 `Ctrl+V` 粘贴；`extract_first_url` 仅匹配 ASCII URL 字符，链接前后带中文、空格或标点也能准确提取第一个链接。
- 拖入或粘贴 Release 页面地址后自动触发解析；拖入普通文件链接直接进入测速与下载流程。

### 3. 极速下载引擎（尽量跑满带宽）

- **13 个候选节点**：GitHub 直连、gh.monlor.com、gh-proxy.com、gh-proxy.org、ghproxy.net、ghproxy.cfd、gh.nxnow.top、ghfast.top、gh.llkk.cc、ghproxy.cn、mirror.ghproxy.com、gh.ddlc.top、github.moeyy.xyz；启动时并发实测内容合法性与真实速度，旧配置自动合并新增默认节点。
- **硬件自适应极速档**：自动线程数 = `max(16, CPU 逻辑线程 × 12)`，受内存上限约束（<4GB→24、<8GB→64、<16GB→128、≥16GB→192，最高 192）；按文件大小限制（<512KB→1、<4MB→8、<32MB→32、<128MB→64、<512MB→112）；分块目标 `文件大小 ÷ (线程数 × 4)`，规整到 256KB–8MB。示例：12 线程 CPU / 32GB 内存下载 1.45GB 文件 → 144 线程、4MB 分块。
- **实时吞吐动态调度**：每个节点维护下载吞吐 EWMA，每 1.2 秒按实时速度重算权重——低于最快节点 15% 或失败 ≥2 次的节点权重归零，单节点权重上限 16；分块优先调度给当前最快节点并记录“实时调度更新”日志。
- **多节点并发聚合**：首轮按权重把分块分发到多个可用节点同时拉取；失败自动改派其他节点重试，读取超时 10 秒；请求 `Accept-Encoding: identity` 避免压缩干扰字节范围。
- **连接参数**：aria2 `split` 上限 32、`max-connection-per-server=16`、`min-split-size=1M`、`piece-length=1M`、`bt-max-peers=200`、DHT、LPD、`file-allocation=none`；yt-dlp `--concurrent-fragments 32`。
- 保持断点续传（`.ghmdl.json` + `.ghmdlpart`）、暂停/继续/取消、完成后大小校验与可选 SHA-256 校验；下载结束记录峰值速度与 SHA-256 结果。

### 4. 支持的下载方式（全协议）

| 链接类型 | 使用引擎 | 说明 |
| --- | --- | --- |
| GitHub Release 页面 / 仓库 | Release 解析 + 镜像引擎 | 列出该版本全部附件，选择后开始极速下载 |
| GitHub 文件（Release 文件 / raw / archive 等） | 镜像智能引擎 | 13 节点并发测速 → 多节点按实时速度权重并发聚合 → 多线程分块 + 断点续传 |
| 普通 HTTP(S) 直链 | 镜像智能引擎 | 仅使用直连节点，多线程分块 |
| FTP / FTPS / SFTP | aria2c JSON-RPC | 并发连接上限 32（受服务端限制），支持续传 |
| BitTorrent 种子（`.torrent`） | aria2c JSON-RPC | 自动跟随种子下载全部文件，DHT/LPD，BT 节点上限 200 |
| 磁力链接 `magnet:?xt=urn:btih:...` | aria2c JSON-RPC | 元数据解析完成后自动下载并回填真实文件名 |
| Metalink（`.meta4` / `.metalink`） | aria2c JSON-RPC | 自动跟随描述文件下载 |
| M3U8 / HLS / DASH | yt-dlp | 32 个分片并发下载并合并 |
| 视频站点（B站、抖音、YouTube、小红书、微博、快手、西瓜、A站、爱奇艺、优酷、腾讯视频、芒果TV、斗鱼、虎牙、Twitch、Vimeo、Twitter/X、Instagram、TikTok、SoundCloud 等） | yt-dlp | 自动解析标题命名；不支持 DRM 加密与会员/登录内容 |
| 迅雷专链 `thunder://` | 自动解码 | 还原为标准 URL 后分派到对应引擎（不支持迅雷私有协议/P2P 加速） |
| ed2k 电驴链接 | — | 需要 eMule/aMule 内核，本版本仅识别并提示，不支持下载 |

### 5. 测试与发布流水线

本次发行由 `.github/workflows/build.yml` 自动完成：

1. 安装 `pyinstaller pillow tkinterdnd2`，下载 aria2c 1.37.0 与最新稳定版 yt-dlp 到 `vendor/`；
2. 运行离线单测（URL/迅雷解码/镜像过滤/排序/硬件策略/Release 解析/拖拽链接提取，不联网）；
3. 生成图标并用 PyInstaller 打包单文件 EXE（包含 aria2c、yt-dlp、tkinterdnd2/tkdnd 与全部 `ghmdl` 子模块）；
4. 运行 `GHMirrorDL.exe --smoke-test`（离线启动程序并校验 Release 数据流程），输出 `SMOKE OK`；
5. 运行 `GHMirrorDL.exe --enginetest`（本地回环实测内置 aria2c 与 yt-dlp 完成真实下载），输出 `ENGINETEST OK`；
6. 生成 `SHA256SUMS.txt`，创建/更新 `v1.0.2` Release 并上传 `GHMirrorDL.exe` 与 `SHA256SUMS.txt`（同名 Release 已存在则覆盖资产并更新说明）。

## 使用方式

- 输入或粘贴 GitHub Release 页面地址，等待解析出文件列表后选择目标文件即可下载；普通文件链接直接开始测速与下载。
- 线程数/分块大小默认按硬件自动适配；可在配置中关闭 `auto_threads` 手动指定 `threads` / `chunk_mb`。保存目录、SHA-256、GitHub Token 与镜像源开关通过配置文件持久化。
- 下载任务运行中可暂停、继续或取消；完成后可打开所在文件夹；运行日志记录测速、实时调度与重试详情。

## 已知限制与风险

- **速度不作绝对保证**：>10MB/s 的最低速度无法由软件单方面保证。实际速度取决于用户网络、源站限速、公共镜像节点质量与时段；软件侧已做 13 节点探测、实时动态权重、最高 192 线程与多节点聚合，但在云主机测试环境中受限于云主机出口带宽（单流约 0.6MB/s，多节点聚合峰值约 2.3MB/s，无法代表用户本地网络）。
- 第三方公共镜像节点可用性、速度与隐私策略随时可能波动或失效；程序运行时自动探测跳过失败节点并在分块失败时换节点重试。
- 内置 aria2c / yt-dlp 为上游开源发行版；视频站点解析规则经常变化，若失效需等待 yt-dlp 更新并发布新版本；DRM、付费或登录内容无法下载。
- BT / 磁力下载会做种上传，可能产生上行流量；请勿下载或分享侵权、违法内容。
- EXE 未购买代码签名证书，Windows SmartScreen 可能提示“未知发布者”，需点“更多信息 → 仍要运行”。
- 本软件只做下载调度，不托管、不修改任何第三方文件；下载内容的合法性与安全性由来源决定。
- 本发行说明与软件输出仅供学习与效率参考，不构成任何形式的担保。
