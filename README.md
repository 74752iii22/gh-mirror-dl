# GHMirrorDL — 全协议极速下载器（v1.0.2）

> 全协议下载（GitHub Release 页面解析 · HTTP/HTTPS 镜像聚合 · FTP/SFTP · BT 种子 · 磁力 · Metalink · M3U8/HLS · 视频站点 · 迅雷链接）· 13 节点并发测速 + 实时动态调度 + 最高 192 线程 · 拖拽/粘贴链接 · 断点续传 · SHA-256 校验

针对 GitHub 直连慢、公共加速节点时快时慢、经常失效的问题，GHMirrorDL 在下载前**并发实测每个候选节点的真实速度与内容合法性**，下载中**按实时吞吐动态调整节点权重**，把分块同时分给多个节点并发拉取；同时内置 aria2c 与 yt-dlp，把常见下载方式统一处理。

> 风险提示：本软件仅提供下载调度与协议适配，输出仅供学习与效率参考，不能替代人工审核；下载内容合法性与安全性由来源决定，请遵守版权与平台规则。

## 功能特性（v1.0.2）

- **Release 页面解析**：输入 GitHub Release 或仓库地址，自动解析并列出该版本全部文件（名称 + 大小），选择任意文件即可下载。
- **链接导入**：支持直接输入、粘贴（`Ctrl+V`）和拖拽链接文字；Windows 下另支持 `WM_DROPFILES` 拖入 `.url` / `.webloc` / `.txt` 等包含链接的文件；带中文上下文的文本也能准确提取链接。
- **智能镜像选择**：13 个候选节点并发发起 512 KB `Range` 实测（延迟 + 实测速度），校验响应是否为真实文件（拦截返回 HTML 错误页的假节点），按速度排序。
- **实时动态调度 + 多节点聚合**：每个节点维护吞吐 EWMA，每 1.2 秒重算权重；低于最快节点 15% 或失败 ≥2 次的节点权重归零，单节点权重上限 16；分块同时从多个节点并发拉取，失败自动改派其他节点重试（读取超时 10 秒）。
- **高并发硬件自适应**：自动线程数 `max(16, CPU 逻辑线程 × 12)`，受内存与文件大小约束，最高 192 线程；分块目标 `文件大小 ÷ (线程数 × 4)`，规整到 256KB–8MB。
- **全协议引擎**：内置 aria2c 1.37.0（FTP/SFTP/BT 种子/磁力/Metalink，`split` 上限 32、`max-connection-per-server=16`、`bt-max-peers=200`、DHT/LPD、`file-allocation=none`）与 yt-dlp（视频站点/M3U8/HLS/DASH，`--concurrent-fragments 32`）。
- **断点续传 + 暂停/继续/取消**：HTTP 分块进度原子写入 `.ghmdl.json`，临时文件为 `.ghmdlpart`；aria2 使用 `.aria2` 控制文件；yt-dlp 使用 `.part` 续传。
- **SHA-256 校验**：可选填写期望摘要（64 位十六进制），所有引擎下载完成后自动校验，不匹配报错且不覆盖最终目标文件。
- **命令行模式**：`--cli` 支持全部链接类型；另有 `--smoke-test` / `--enginetest` / `--selftest` 自检入口。
- **单文件 EXE**：Windows x64 单文件绿色版，内置 Python 运行时、aria2c、yt-dlp 与拖拽库，无需安装依赖。

## 支持的下载方式

| 链接类型 | 识别示例 | 使用引擎 | 说明 |
| --- | --- | --- | --- |
| GitHub Release 页面 / 仓库 | `https://github.com/owner/repo/releases/tag/v1.0.2` | Release 解析 + 镜像引擎 | 列出该版本全部附件，选择后下载；API 不可用时回退网页 `expanded_assets` 并发抓取 |
| GitHub 文件 | `https://github.com/owner/repo/releases/download/...` | 镜像智能引擎 | 13 节点并发测速，多节点按实时速度权重聚合，最高 192 线程分块 + 断点续传 |
| 普通 HTTP(S) 直链 | `https://example.com/file.zip` | 镜像智能引擎 | 仅使用直连节点，多线程分块 |
| FTP / FTPS / SFTP | `ftp://user:pass@host/file.bin` | aria2c（RPC） | 并发连接上限 32（受服务端限制） |
| BitTorrent 种子 | `https://.../file.torrent` | aria2c（RPC） | 自动跟随种子下载全部文件，DHT/LPD，最多 200 个 BT 节点 |
| 磁力链接 | `magnet:?xt=urn:btih:...` | aria2c（RPC） | 元数据解析完成后自动开始并回填真实文件名 |
| Metalink | `https://.../file.meta4` / `.metalink` | aria2c（RPC） | 自动跟随 Metalink 描述文件下载 |
| M3U8 / HLS / DASH | `https://.../index.m3u8` | yt-dlp | 32 个分片并发下载，直接合并输出 |
| 视频站点 | B站、抖音、YouTube、小红书、微博、快手、西瓜、A站、爱奇艺、优酷、腾讯视频、芒果TV、斗鱼、虎牙、Twitch、Vimeo、Twitter/X、Instagram、TikTok、SoundCloud 等 | yt-dlp | 自动解析标题命名；不支持 DRM 加密与登录/会员内容 |
| 迅雷专链 | `thunder://...` | 自动解码 | 还原为标准 URL 后按上表分派（不支持迅雷私有协议/P2P 加速） |
| ed2k / 电驴 | `ed2k://\|file\|...` | — | 需要 eMule/aMule 内核，本版本仅识别并提示 |

## 快速开始

### 方式一：运行 EXE（Windows，推荐）

1. 到 [Releases](https://github.com/74752iii22/gh-mirror-dl/releases/latest) 下载 `GHMirrorDL.exe` 与 `SHA256SUMS.txt`，用 `Get-FileHash .\GHMirrorDL.exe -Algorithm SHA256` 核对摘要。
2. 运行 `GHMirrorDL.exe`，粘贴或拖入任意链接；若是 GitHub Release 页面地址，等待 1–3 秒解析出文件列表后选择目标文件下载。
3. 保存目录、硬件自适应/手动线程分块、SHA-256、GitHub Token 与镜像源开关通过配置文件持久化（见下方「配置文件」）。

### 方式二：源码运行

```bash
# 需要 Python 3.9+（含 tkinter）
pip install tkinterdnd2          # 可选：源码运行时拖拽链接文字（EXE 已内置）
# 多协议引擎：把 aria2c.exe 与 yt-dlp.exe 放到 vendor/ 目录（或系统 PATH）即可启用；没有也能只用 HTTP/GitHub 镜像下载
python app.py                    # 启动程序
python app.py --cli <url>        # 命令行模式
```

命令行常用参数（全部链接类型通用）：

```bash
python app.py --cli <url> -o D:\Downloads           # 指定保存目录
python app.py --cli <url> -t 64 --chunk 4           # 手动线程数 / 分块大小(MB)（aria2 引擎取 4~32 连接）
python app.py --cli <url> --sha256 <64位十六进制>    # 下载完成后校验 SHA-256
python app.py --cli <url> --probe-only              # 只测速不下载（仅 HTTP 链接）
```

## 工作原理

### 1. 节点测速（`ghmdl/mirrors.py`）

- 对每个启用节点请求 `Range: bytes=0-524287`（512 KB），记录延迟、读取耗时与字节数；
- 仅接受 206（支持分块）或 200（单流），校验 `Content-Range` 起始位置；
- 检查响应前 512 字节是否为 HTML 错误页（防止假节点）；
- 整体探测限时 10 秒；排序：支持分块的可用节点（速度降序）→ 仅单流可用 → 失败节点。

内置 13 个候选节点：`GitHub 直连`、`gh.monlor.com`、`gh-proxy.com`、`gh-proxy.org`、`ghproxy.net`、`ghproxy.cfd`、`gh.nxnow.top`、`ghfast.top`、`gh.llkk.cc`、`ghproxy.cn`、`mirror.ghproxy.com`、`gh.ddlc.top`、`github.moeyy.xyz`。

### 2. 自适应硬件策略（`ghmdl/hardware.py`）

| 项目 | 规则 |
| --- | --- |
| CPU / 内存探测 | `os.cpu_count()`；Windows `GlobalMemoryStatusEx` / macOS `sysctl hw.memsize` / Linux `sysconf` |
| 初始线程数 | `max(16, CPU 逻辑线程 × 12)`，受内存上限约束：<4GB→24、<8GB→64、<16GB→128、≥16GB→192，最高 192 |
| 文件大小修正 | <512KB→1；<4MB→≤8；<32MB→≤32；<128MB→≤64；<512MB→≤112 |
| 分块大小 | `文件大小 ÷ (线程数 × 4)`，规整到 256KB / 512KB / 1MB / 2MB / 4MB / 8MB 档位 |
| 手动模式 | 关闭 `auto_threads` 后可指定线程数（最高 256）与分块大小（MB） |

> 示例：12 线程 CPU / 32GB 内存下载 1.45GB 文件 → 自动 144 线程、4MB 分块；在 2 线程 / 4GB 的云主机上下载 1.96MB 文件 → 8 线程、0.25MB 分块。

### 3. 多节点并发分块引擎（`ghmdl/engine.py`）

- 文件等长分块，`queue.Queue` 分发，工作线程独立文件句柄 `seek+write` 写入 `.ghmdlpart`；
- **实时动态调度**：每个节点维护吞吐 EWMA，每 1.2 秒重算权重——低于最快节点 15% 或失败≥2 次权重归零，单节点权重上限 16；首轮按权重轮询分发，多个节点并行聚合；
- 读取超时 10 秒，失败自动改派其他节点重试（最多 `max(6, 节点数×2)` 次）；请求 `Accept-Encoding: identity`；
- 每 1 秒把已完成分块原子写入 `<目标>.ghmdl.json`，再次下载同一链接自动断点续传；
- 暂停在当前读取块边界停下并把未完成分块放回队列，继续后重下该块；取消清理 `.ghmdlpart` 与状态文件；
- 全部完成后校验大小（及可选 SHA-256），`os.replace` 原子改名。

### 4. Release 解析（`ghmdl/release.py`）

- `parse_release_url` 识别 `/releases/tag/{tag}`、`/releases/latest`、`/releases`、仓库根地址，返回 owner/repo/tag；直接文件链接返回 None 走普通下载；
- `fetch_release` 先试 GitHub REST API（可配 Token；403/429 后冷却 600 秒），失败回退 HTML：`releases/latest` 取最终 tag，再并发抓取 `releases/expanded_assets/{tag}`（直连 + 至多 6 个镜像，取最先成功者），解析文件名、大小并生成标准下载链接；
- 不存在或无附件的 Release 给出中文错误原因。

### 5. 拖拽与粘贴（`ghmdl/dnd.py`）

- `create_root()` 优先 `TkinterDnD.Tk()`；`setup_drop` 优先 TkDND（注册文件 + 文本拖拽），失败时 Windows 回退 `WM_DROPFILES`（`.url`/`.webloc`/`.txt` 等文件或带链接的文本）；
- `extract_first_url` 仅匹配 ASCII URL 字符，链接前后带中文或标点也能准确提取；支持 `Ctrl+V` 粘贴与文本链接提取。

### 6. 多协议引擎（`ghmdl/engines.py`）

- **aria2 引擎**：`aria2c --enable-rpc`（仅 `127.0.0.1` 随机端口 + 随机 token），JSON-RPC 提交/查询/暂停/继续/取消；参数启用 `split=4~32`、`max-connection-per-server=16`、`min-split-size=1M`、`piece-length=1M`、`bt-max-peers=200`、DHT、LPD、`file-allocation=none`；
- **yt-dlp 引擎**：子进程调用，解析进度模板输出速度/进度/ETA；`--concurrent-fragments 32` 并发 HLS/DASH 分片；暂停终止进程、继续以 `--continue` 续传。

## 配置文件

- Windows：`%APPDATA%\GHMirrorDL\config.json`
- macOS / Linux：`~/.config/ghmdl/config.json`

```json
{
  "mirrors": [
    {"name": "GitHub 直连", "template": "{url}", "enabled": true},
    {"name": "gh.monlor.com", "template": "https://gh.monlor.com/{url}", "enabled": true}
  ],
  "mirror_version": 2,
  "auto_threads": true,
  "threads": 0,
  "auto_chunk": true,
  "chunk_mb": 0,
  "save_dir": "C:\\Users\\你\\Downloads",
  "github_token": "",
  "last_url": ""
}
```

## 常见问题

- **Release 地址解析失败？** 检查仓库/版本是否存在且为公开仓库；未配 Token 时 API 限额 60 次/小时，程序会自动回退网页解析；仍失败可稍后重试。
- **拖拽没反应？** EXE 已内置 tkinterdnd2；若系统策略阻止 TkDND，Windows 下可把包含链接的 `.url` / `.txt` 文件拖入兜底；或直接 `Ctrl+V` 粘贴。
- **所有节点都显示失败？** 检查网络/代理；公共节点偶发集体波动，稍后重试或在配置中保留/启用多几个节点。
- **速度没有超过 10MB/s？** 软件侧已尽量聚合 13 个节点并拉满连接数，但实际速度受本机带宽、源站限速与节点质量影响，不能保证下限或跑满；可查看节点测速确认当前可用节点。
- **磁力链接卡在解析元数据？** 冷门种子缺少 DHT 节点/做种者，属 BT 网络特性。
- **视频站点解析失败？** yt-dlp 解析规则随站点变动，需等待新版 yt-dlp 并重新构建；付费/登录/DRM 内容无法下载。
- **提示 SHA-256 不匹配？** 文件内容与期望值不符（链接更新或下载异常），程序不会覆盖最终目标。
- **Windows 提示无数字签名？** EXE 为开源构建、未购买代码签名证书，属正常现象。
- **ed2k 为什么加不进去？** aria2 与 yt-dlp 均不支持 eMule 的 ed2k 协议，本版本仅识别提示。

## 开发与构建

```powershell
pip install -r requirements.txt                       # 构建依赖：pyinstaller / pillow / tkinterdnd2
# 1) 下载内置引擎到 vendor/（CI 会自动执行）
# 2) 生成图标并打包（也可直接运行 .\build.ps1）
python tools/make_icon.py
python -m PyInstaller --noconfirm --clean --onefile --windowed --name GHMirrorDL `
  --add-data "assets/icon.ico;assets" --add-binary "vendor/aria2c.exe;vendor" --add-binary "vendor/yt-dlp.exe;vendor" `
  --collect-all tkinterdnd2 --collect-submodules ghmdl `
  --icon "assets/icon.ico" app.py
```

测试：

```bash
python tests/test_offline.py          # 离线单测（URL/迅雷解码/镜像过滤/排序/硬件极速档/Release 解析/拖拽提取）
python app.py --smoke-test out.txt    # 冒烟测试（需 tkinter 可用；离线校验程序与 Release 数据流程）
python app.py --enginetest out.txt    # 多引擎自检：本地回环实测 aria2 + yt-dlp（验证打包后的 EXE）
python app.py --selftest <url> <outdir> <outfile>   # 联网自检：镜像测速 → 多节点聚合下载
python tests/test_network.py          # 联网自测：测速→暂停/继续→SHA-256→续传
```

GitHub Actions 工作流（`.github/workflows/build.yml`）在推送改动到 `ghmdl/*.py`、`tests/*.py`、`RELEASE_NOTES.md` 或工作流本身时，或推送 `v*` 标签/手动触发时自动构建发布：安装依赖 → 下载 aria2c/yt-dlp → 离线单测 → 生成图标 → PyInstaller 打包（含引擎、tkinterdnd2 与全部子模块）→ EXE `--smoke-test` → EXE `--enginetest` → 生成 `SHA256SUMS.txt` → 创建/更新 `v<版本号>` Release 并上传 `GHMirrorDL.exe` 与 `SHA256SUMS.txt`。

## 目录结构

```
app.py                  入口：主程序 / --cli / --smoke-test / --selftest / --enginetest
ghmdl/
  gui.py / gui_pages.py / gui_actions.py   程序入口编排与事件循环（粘贴/拖拽、Release 解析、下载调度、多引擎、事件轮询）
  release.py            GitHub Release / 仓库地址解析（REST API + HTML 并发回退）
  dnd.py                拖拽与剪贴板链接提取（tkinterdnd2 优先 + Windows WM_DROPFILES 兜底）
  engine.py             多线程分块下载引擎（实时动态调度/多节点聚合/续传/暂停/切换/校验）
  engines.py            多协议引擎适配层（aria2 RPC / yt-dlp / 链接识别 / 迅雷解码）
  mirrors.py            13 个候选节点、URL 处理、并发测速
  hardware.py           软硬件探测与极速线程/分块策略
  config.py             配置读写（自动合并新增默认镜像）
  ui_theme.py / ui_controls.py / ui_panels.py   程序运行所需的基础绘制与组件模块
vendor/                 构建时下载的 aria2c.exe / yt-dlp.exe（不提交，CI 自动获取并打包）
tools/make_icon.py      图标生成（pillow）
tests/test_network.py   联网自测
tests/test_offline.py   离线单测
RELEASE_NOTES.md        发行说明（发布流水线读取并写入 Release 正文）
```

## 风险提示与免责声明

- 本项目仅提供下载调度与协议适配功能，**不托管、不修改任何第三方文件**；文件的合法性、安全性（病毒、侵权等）由下载来源决定，请自行甄别，运行可执行文件前建议先做安全扫描。
- BT / 磁力下载会同时上传分享已下载内容（做种），可能产生上传流量；请勿下载或分享侵权、违法内容。
- 视频站点解析基于第三方开源工具 yt-dlp，可能受站点改版、地区限制或登录要求影响；请遵守目标平台的用户协议与版权规定，不要下载付费/DRM 保护内容。
- 内置镜像均为公开第三方服务，其可用性、速度与隐私策略不受本项目控制；请勿通过不可信节点传输敏感或涉密文件。
- “跑满带宽 / 最快 / 极速” 等描述指软件侧的调度优化目标，实际速度取决于源站、节点、运营商与网络环境，**不保证最低速度（如 >10MB/s）或一定跑满带宽**。
- 本工具输出仅供学习与效率参考，不构成任何担保；因使用或无法使用本软件产生的任何直接或间接损失，作者不承担责任。

## License

[MIT](LICENSE)
