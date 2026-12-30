# GHMirrorDL — 全协议智能加速下载器

> 全协议下载（HTTP/HTTPS · GitHub 镜像 · FTP/SFTP · BT 种子 · 磁力 · Metalink · M3U8/HLS · 视频站点 · 迅雷链接）· 多节点并发聚合跑满带宽 · 断点续传 · SHA-256 校验 · 现代深色 GUI

针对 GitHub 直连速度慢、公共加速节点时快时慢、经常失效的痛点，GHMirrorDL 会在下载前**并发实测每个候选节点的真实下载速度与内容合法性**，自动按速度权重把分块分配给**多个节点同时并发下载**（而不是只挑一个节点），节点中途出问题时自动切换；同时内置 aria2c 与 yt-dlp 引擎，把市面上常见的其他下载方式统一进同一个界面。

## 支持的下载方式

| 链接类型 | 识别示例 | 使用引擎 | 说明 |
| --- | --- | --- | --- |
| GitHub 链接 | `https://github.com/owner/repo/releases/download/...` | 镜像智能引擎 | 并发测速全部镜像，多节点按速度权重并发聚合，最多 72+ 线程分块 |
| 普通 HTTP(S) 直链 | `https://example.com/file.zip` | 镜像智能引擎 | 自动仅使用「GitHub 直连」节点，多线程分块 + 断点续传 |
| FTP / FTPS / SFTP | `ftp://user:pass@host/file.bin` | aria2c（RPC） | 最多 16 连接并发（受服务端限制） |
| BitTorrent 种子 | `https://.../file.torrent` | aria2c（RPC） | 自动跟随种子下载全部文件，支持 DHT / LPD / 最多 200 个 BT 节点 |
| 磁力链接 | `magnet:?xt=urn:btih:...` | aria2c（RPC） | 自动获取元数据后开始下载，支持暂停/继续/取消 |
| Metalink | `https://.../file.meta4` / `.metalink` | aria2c（RPC） | 自动跟随 Metalink 描述文件下载 |
| M3U8 / HLS / DASH | `https://.../index.m3u8` | yt-dlp | 16 个分片并发下载，直接合并输出 |
| 视频站点 | B站、抖音、YouTube、小红书、微博、快手、西瓜、A站、爱奇艺、优酷、腾讯视频、芒果TV、斗鱼、虎牙、Twitch、Vimeo、Twitter/X、Instagram、TikTok、SoundCloud 等 | yt-dlp | 自动解析标题命名；不支持 DRM 加密内容与需要登录/会员的付费内容 |
| 迅雷专链 | `thunder://...` | 自动解码 | 自动还原为 `http(s)/ftp` 地址后按上表分派（不支持迅雷私有协议/P2P 加速） |
| ed2k / 电驴 | `ed2k://\|file\|...` | — | 需要 eMule/aMule 内核，本软件暂不支持，会给出明确提示 |

> 所有非 HTTP 引擎下载同样支持 SHA-256 校验、暂停/继续、取消、实时速度/进度/剩余时间显示；文件命名、磁力/BT 元数据解析完成后自动回填真实文件名。

## 功能特性

- 🔎 **智能镜像选择**：并发对全部候选节点发起 512 KB `Range` 实测（含延迟、实测速度），并校验响应是否为真实文件（拦截返回 HTML 错误页的假节点），按速度排序。
- 🚀 **多节点并发聚合（跑满带宽）**：按实测速度给各节点分配权重，分块同时从多个节点并发拉取；速度低于最快节点 20% 或连续失败的节点首轮不再分配（仅作重试兜底），避免慢节点拖后腿。
- 🧵 **多线程分块下载**：HTTP Range 分块 + 线程池调度，按 CPU 线程数 / 内存 / 文件大小自动决定线程数与分块大小；支持手动指定。
- 🔁 **故障自动切换**：某分块在当前节点失败时自动换其他节点重试；首选节点连续失败自动降级轮换。
- 🧩 **多协议引擎**：内置 aria2c 1.37.0（FTP/SFTP/BT 种子/磁力/Metalink）与 yt-dlp（视频站点/M3U8/HLS/DASH），设置页可查看两个引擎的版本与状态。
- ⏸ **断点续传 + 暂停/继续/取消**：HTTP 分块进度保存在 `.ghmdl.json`，临时文件为 `.ghmdlpart`；aria2 使用 `.aria2` 控制文件续传；yt-dlp 使用 `.part` 续传。
- 🔐 **SHA-256 校验**：可选填写期望摘要（64 位十六进制），所有引擎下载完成后都会自动校验，不匹配会报错。
- 🖥 **现代深色 GUI**：侧边导航（下载 / 镜像节点 / 设置）+ 圆角卡片 + 自绘控件，带按钮悬停、开关滑块、输入框聚焦、页面滑入、进度条缓动流光（元数据解析阶段显示不确定进度带）、节点速度条生长、日志抽屉与底部通知条等动效；基于 Python 标准库 tkinter，Windows / macOS / Linux 均可运行；Windows 下支持高 DPI 与单文件 EXE。
- ⌨️ **命令行模式**：`--cli` 支持纯终端使用，同样支持上表全部链接类型。
- 📦 **单文件 EXE**：内置 Python 运行时与两个下载引擎，无需安装任何依赖。

## 快速开始

### 方式一：直接运行 EXE（Windows，推荐）

1. 到 [Releases](https://github.com/74752iii22/gh-mirror-dl/releases/latest) 下载 `GHMirrorDL.exe` 与 `SHA256SUMS.txt`，可用 `Get-FileHash .\GHMirrorDL.exe -Algorithm SHA256` 核对摘要（约 30 MB，已内含 aria2c 与 yt-dlp）。
2. 双击运行，在「下载」页粘贴任意支持的链接（GitHub / 直链 / FTP / 磁力 / `.torrent` / Metalink / m3u8 / 视频站点 / `thunder://`），点击 **开始下载**；线程数、分块大小、SHA-256 校验与镜像源开关在左侧 **设置** 页，测速结果在 **镜像节点** 页。
3. GitHub 链接会自动测速所有节点并按权重多节点并发聚合下载；其他链接自动交给对应引擎，进度面板、日志与通知条行为一致。

### 方式二：源码运行

```bash
# 需要 Python 3.9+（含 tkinter）
# 多协议引擎：把 aria2c.exe 与 yt-dlp.exe 放到 vendor/ 目录（或系统 PATH）即可启用；没有也能只用 HTTP/GitHub 镜像下载
python app.py                # 启动图形界面
python app.py --cli <url>    # 命令行模式
```

命令行常用参数（全部链接类型通用）：

```bash
python app.py --cli <url> -o D:\Downloads           # 指定保存目录
python app.py --cli <url> -t 64 --chunk 4           # 手动线程数 / 分块大小(MB)（aria2 引擎取 4~16 连接）
python app.py --cli <url> --sha256 <64位十六进制>    # 下载完成后校验 SHA-256
python app.py --cli <url> --probe-only              # 只测速不下载（仅 HTTP 链接）
```

## 工作原理

### 1. 节点测速（`ghmdl/mirrors.py`）

- 对每个启用节点请求 `Range: bytes=0-524287`（512 KB），记录首字节延迟、读取耗时与字节数；
- 仅接受状态码 206（支持分块）或 200（单流），校验 `Content-Range` 起始位置；
- 检查响应前 512 字节是否为 `<!DOCTYPE html>` / `<html>` 等网页内容（防止节点返回错误页冒充文件）；
- 整体探测限时 10 秒，慢节点直接忽略；使用多数表决确定文件总大小；
- 排序：**支持分块的可用节点（按实测速度降序）→ 仅单流可用节点 → 失败节点**。

### 2. 自适应硬件策略（`ghmdl/hardware.py`）

| 项目 | 规则 |
| --- | --- |
| CPU 探测 | `os.cpu_count()` 逻辑线程数 |
| 内存探测 | Windows `GlobalMemoryStatusEx` / macOS `sysctl hw.memsize` / Linux `sysconf` |
| 初始线程数 | `CPU 逻辑线程 × 6`，上限受内存约束：<4GB→16，<8GB→32，<16GB→48，≥16GB→96，最高 128 |
| 文件大小修正 | <4MB→最多 8 线程；<32MB→24；<128MB→48；<512KB→单线程 |
| 分块大小 | 取 `文件大小 ÷ (线程数 × 3)`，规整到 256KB / 512KB / 1MB / 2MB / 4MB / 8MB 档位 |
| 手动模式 | 在「设置」页关闭「自动适配硬件」后，可自行填写线程数（1–256）与分块大小（MB） |

> 示例：12 线程 CPU / 32 GB 内存下载 1.45 GB 文件 → 自动 72 线程、4 MB 分块，所有可用节点按权重同时吞吐。

### 3. 多节点并发分块引擎（`ghmdl/engine.py`）

- 将文件切分为等长分块，`queue.Queue` 分发，每个工作线程独立文件句柄 `seek+write` 写入同一临时文件；
- 每块首轮按**实测速度权重轮询**选择节点：例如 4 个节点速度 3.6 MB/s、0.36 MB/s、0.18 MB/s、0.13 MB/s → 权重约 12 : 1 : 0 : 0，快速节点承担绝大多数分块，慢节点与连续失败节点暂不首轮分配，仅在重试时兜底；
- 读取超时 10 秒，某节点失败后立即改派到其他节点重试，最多 `max(6, 节点数×2)` 次；主节点连续失败 3 次自动轮换；
- 每 1 秒把已完成分块集合原子写入 `<目标文件>.ghmdl.json`，再次启动同一链接自动续传；
- 暂停：工作线程在当前读取块边界停下并把未完成分块放回队列，恢复后重下该块；
- 取消：停止全部线程并清理 `.ghmdlpart` 与状态文件；
- 全部完成后校验大小（及可选 SHA-256），`os.replace` 原子改名为最终文件。

### 4. 多协议引擎（`ghmdl/engines.py`）

- **链接识别**：`resolve_input` 区分 http / ftp / magnet / torrent / metalink / ytdlp / ed2k，并自动解码 `thunder://`。
- **aria2 引擎**：启动 `aria2c --enable-rpc`（仅监听 `127.0.0.1` 随机端口 + 随机 token），通过 JSON-RPC `addUri` 提交任务、`tellStatus` 每 0.35 秒拉取进度，`forcePause` / `unpause` / `forceRemove` 对应暂停/继续/取消；参数启用 `split=4~16`、`max-connection-per-server=16`、`bt-max-peers=200`、DHT、LPD、`file-allocation=none`（立即开始写入，不等待预分配）。
- **yt-dlp 引擎**：以子进程方式调用，自定义进度模板解析速度/进度/ETA；`--concurrent-fragments 16` 并发下载 HLS/DASH 分片；暂停时终止进程、继续时以 `--continue` 续传分片；完成后通过 `after_move` 打印真实输出路径。
- **非 GitHub 直链**：只使用模板为 `{url}` 的直连节点测速，不会浪费时间去请求不适用的 GitHub 镜像。

### 5. 内置候选节点（可在配置中增删）

`GitHub 直连`、`gh.monlor.com`、`ghproxy.cfd`、`gh-proxy.com`、`gh-proxy.org`、`ghproxy.net`、`ghfast.top`、`gh.llkk.cc`、`mirror.ghproxy.com`、`ghproxy.cn`

> 公共加速节点由第三方提供，可用性与速度随时间波动；如发现失效节点或想加入新节点，编辑 `config.json` 即可（模板中 `{url}` 代表原始链接）。

## 配置文件

位置：

- Windows：`%APPDATA%\GHMirrorDL\config.json`
- macOS / Linux：`~/.config/ghmdl/config.json`

```json
{
  "mirrors": [
    {"name": "GitHub 直连", "template": "{url}", "enabled": true},
    {"name": "gh.monlor.com", "template": "https://gh.monlor.com/{url}", "enabled": true}
  ],
  "auto_threads": true,
  "threads": 0,
  "auto_chunk": true,
  "chunk_mb": 0,
  "save_dir": "C:\\Users\\你\\Downloads",
  "last_url": ""
}
```

## 常见问题

- **所有节点都显示失败？** 请检查本机网络 / 代理；公共节点偶尔集体失效，稍后重试或换网络。
- **镜像节点页只对 GitHub 链接有意义？** 是；非 GitHub 直链只使用直连节点，FTP/磁力/视频等链接由 aria2/yt-dlp 处理，不走镜像测速（点「仅测速」会给出提示）。
- **下载速度没有跑满带宽？** 实际速度受源站限速、镜像节点质量、本机网络与运营商共同影响，软件只能尽可能聚合可用节点与连接数；如果所有节点都慢，可尝试在设置页开启/关闭某些镜像源后重新下载。
- **磁力链接一直卡在“解析元数据”？** 冷门种子可能没有足够的 DHT 节点/做种者，属于 BT 网络本身特性；可换热门种子或用支持 Tracker 的工具。
- **B站/抖音等提示解析失败？** 视频站点规则经常变动，yt-dlp 需要较新版本；本版本内置的是构建时最新稳定版，失效时请等待新 Release 或自行用新版 `yt-dlp.exe` 替换 `vendor/yt-dlp.exe`。会员/付费/DRM 内容无法下载。
- **下载目录已有同名文件？** 若没有续传状态会自动改名或由引擎自动重命名，不会覆盖；有 `.ghmdl.json` 状态文件时自动续传。
- **提示 SHA-256 不匹配？** 说明文件内容与期望值不符，可能是链接内容已更新或下载异常，程序会保留临时文件不覆盖目标文件。
- **Windows 提示无数字签名？** EXE 为开源构建、未购买代码签名证书，属正常现象；可自行按下方步骤从源码构建。
- **ed2k 为什么加不进去？** aria2 与 yt-dlp 均不支持 eMule 的 ed2k/Kad 协议，内置该协议需要移植整套 eMule 内核，本版本仅做识别与提示。

## 开发与构建

```powershell
pip install -r requirements.txt                       # 仅构建需要 pyinstaller / pillow
# 1) 下载内置引擎到 vendor/（CI 会自动执行；本地可从上文两个 GitHub Release 下载 aria2c.exe 与 yt-dlp.exe）
# 2) 生成图标并打包
python tools/make_icon.py
python -m PyInstaller --noconfirm --clean --onefile --windowed --name GHMirrorDL `
  --add-data "assets/icon.ico;assets" `
  --add-binary "vendor/aria2c.exe;vendor" --add-binary "vendor/yt-dlp.exe;vendor" `
  --icon "assets/icon.ico" --hidden-import ghmdl.engines app.py
```

测试：

```bash
python tests/test_offline.py          # 离线单测（URL 识别/迅雷解码/镜像过滤/排序/硬件策略）
python app.py --smoke-test out.txt    # GUI 冒烟测试（需 tkinter 可用）
python app.py --enginetest out.txt    # 多引擎自检：本地回环实测 aria2 + yt-dlp（验证打包后的 EXE）
python app.py --selftest <url> <outdir> <outfile>   # 联网自检：镜像测速 → 多节点聚合下载
python tests/test_network.py          # 联网自测：测速→暂停/继续→SHA-256→续传
```

GitHub Actions 工作流（`.github/workflows/build.yml`）会在以下时机自动构建并发布：向 `main` 推送且改动涉及 `ghmdl/*.py`、`tests/*.py`、`RELEASE_NOTES.md` 或工作流本身；推送 `v*` 标签；或手动触发。流程为：下载 aria2c/yt-dlp → 离线单测 → 生成图标 → PyInstaller 打包单文件 EXE（含两个引擎）→ EXE `--smoke-test` → EXE `--enginetest`（本地回环实测两个引擎）→ 生成 `SHA256SUMS.txt` → 创建/更新 `v<版本号>` GitHub Release 并上传 `GHMirrorDL.exe` 与 `SHA256SUMS.txt`。

## 目录结构

```
app.py                  入口：GUI / --cli / --smoke-test / --selftest / --enginetest
ghmdl/
  gui.py                主程序 App：窗口、事件循环、页面切换与收尾
  gui_pages.py          App 页面构建 Mixin（下载页 / 镜像节点页 / 设置页）
  gui_actions.py        App 动作 Mixin（开始下载 / 会话线程 / 多引擎调度 / 轮询）
  ui_theme.py           深色主题常量、字体、DPI 缩放与绘图辅助
  ui_controls.py        自绘控件（按钮/开关/输入框/卡片/进度条/导航/Toast）
  ui_panels.py          复合控件（节点列表 NodeList / 可折叠日志 CollapsibleLog）
  engine.py             多线程分块下载引擎（多节点聚合/续传/暂停/切换/校验）
  engines.py            多协议引擎适配层（aria2 RPC / yt-dlp / 链接识别 / 迅雷解码）
  mirrors.py            候选节点、URL 处理、并发测速
  hardware.py           软硬件探测与线程/分块自适应
  config.py             配置读写
vendor/                 构建时下载的 aria2c.exe / yt-dlp.exe（不提交，CI 自动获取并打包）
tools/make_icon.py      图标生成（pillow）
tools/screenshot_demo.py 界面截图脚本（开发用）
tests/test_network.py   联网自测
tests/test_offline.py   离线单测
RELEASE_NOTES.md        发行说明（发布流水线读取并写入 Release 正文）
```

## 风险提示与免责声明

- 本项目仅提供下载调度与协议适配功能，**不托管、不修改任何第三方文件**；文件的合法性、安全性（是否含病毒、是否侵权）由下载来源决定，请自行甄别，运行可执行文件前建议先做安全扫描。
- BT / 磁力下载会同时上传分享已下载内容（做种），可能产生上传流量；请勿下载或分享侵权、违法内容。
- 视频站点解析基于第三方开源工具 yt-dlp，可能受站点改版、地区限制或登录要求影响；请遵守目标平台的用户协议与版权规定，不要下载付费/DRM 保护内容。
- 内置镜像均为公开第三方服务，其可用性、速度与隐私策略不受本项目控制；请勿通过不可信节点传输敏感或涉密文件。
- “跑满带宽 / 最快” 等描述指软件侧的调度优化目标，实际速度取决于源站、节点、运营商与网络环境，不作任何速度保证。
- 本工具输出仅供学习与效率参考，不构成任何担保；因使用或无法使用本软件产生的任何直接或间接损失，作者不承担责任。

## License

[MIT](LICENSE)
