# GHMirrorDL — GitHub 镜像智能加速下载器

> 智能测速选最快 GitHub 镜像 · 多线程分块并行 · 断点续传 · 失败自动切换备选节点 · SHA-256 校验 · 跨平台深色 GUI

针对 GitHub 直连速度慢、公共加速节点时快时慢、经常失效的痛点，GHMirrorDL 会在下载前**并发实测每个候选节点的真实下载速度与内容合法性**，自动选出最快节点，并以多线程分块方式下载；节点中途出问题时自动切换到备选节点，让下载尽量跑满带宽。

## 功能特性

- 🔎 **智能镜像选择**：并发对全部候选节点发起 512 KB `Range` 实测（含延迟、实测速度），并校验响应是否为真实文件（拦截返回 HTML 错误页的假节点），按速度排序选最快节点。
- 🧵 **多线程分块下载**：HTTP Range 分块 + 线程池调度，按 CPU 线程数 / 内存 / 文件大小自动决定线程数与分块大小；支持手动指定。
- 🔁 **故障自动切换**：某分块在首选节点失败时自动尝试备选节点；首选节点连续失败会自动降级、提升备选为主节点。
- ⏸ **断点续传 + 暂停/继续/取消**：分块进度保存在 `.ghmdl.json`，临时文件为 `.ghmdlpart`；中断后再次下载同一链接可续传，完成后原子重命名为最终文件。
- 🔐 **SHA-256 校验**：可选填写期望摘要（64 位十六进制），下载完成后自动校验，不匹配会报错并保留文件供排查。
- 🖥 **跨平台 GUI**：基于 Python 标准库 tkinter 自绘深色界面，Windows / macOS / Linux 均可运行；Windows 下支持高 DPI 与单文件 EXE 打包。
- ⌨️ **命令行模式**：`--cli` 支持纯终端使用，适合脚本/自动化。
- ⚙️ **零第三方运行时依赖**：仅用 Python 3.9+ 标准库；镜像列表、偏好保存在用户目录 `config.json` 中可自由增删。

## 快速开始

### 方式一：直接运行 EXE（Windows，推荐）

1. 到 [Releases](https://github.com/74752iii22/gh-mirror-dl/releases/latest) 下载 `GHMirrorDL.exe` 与 `SHA256SUMS.txt`（或使用本地构建的 `dist/GHMirrorDL.exe`），可用 `Get-FileHash .\GHMirrorDL.exe -Algorithm SHA256` 核对摘要。
2. 双击运行，粘贴 GitHub 下载链接（例如 `https://github.com/owner/repo/releases/download/vX.Y.Z/file.zip`），点击 **开始下载**。
3. 程序会自动测速所有候选节点 → 选出最快节点 → 自动计算线程/分块 → 显示实时速度、进度与剩余时间。

### 方式二：源码运行

```bash
# 需要 Python 3.9+（含 tkinter），无第三方依赖
python app.py                # 启动图形界面
python app.py --cli <url>    # 命令行模式
```

命令行常用参数：

```bash
python app.py --cli <url> -o D:\Downloads           # 指定保存目录
python app.py --cli <url> -t 64 --chunk 4           # 手动线程数 / 分块大小(MB)
python app.py --cli <url> --sha256 <64位十六进制>    # 下载完成后校验 SHA-256
python app.py --cli <url> --probe-only              # 只测速不下载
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
| 手动模式 | 取消勾选“自动适配硬件”后可自行填写线程数（1–256）与分块大小（MB） |

> 示例：12 线程 CPU / 32 GB 内存下载 1.45 GB 文件 → 自动 72 线程、4 MB 分块。

### 3. 多线程分块引擎（`ghmdl/engine.py`）

- 将文件切分为等长分块，`queue.Queue` 分发，每个工作线程独立文件句柄 `seek+write` 写入同一临时文件；
- 每块最多 `max(6, 节点数×2)` 次重试，按节点排序依次尝试；主节点连续失败 3 次自动轮换为首选；
- 每 1 秒把已完成分块集合原子写入 `<目标文件>.ghmdl.json`，再次启动同一链接自动续传；
- 暂停：工作线程在当前读取块边界停下并把未完成分块放回队列，恢复后重下该块；
- 取消：停止全部线程并清理 `.ghmdlpart` 与状态文件；
- 全部完成后校验大小（及可选 SHA-256），`os.replace` 原子改名为最终文件。

### 4. 内置候选节点（可在配置中增删）

`GitHub 直连`、`gh.monlor.com`、`ghproxy.cfd`、`gh-proxy.com`、`gh-proxy.org`、`ghproxy.net`、`ghfast.top`、`gh.llkk.cc`、`mirror.ghproxy.com`、`ghproxy.cn`

> 公共加速节点由第三方提供，可用性与速度随时间波动，如发现失效节点或想加入新节点，编辑 `config.json` 即可（模板中 `{url}` 代表原始链接）。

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
- **某些节点“支持分块”显示不支持？** 个别节点不支持 HTTP Range，只能单流下载，程序会自动把它排在支持分块的可用节点之后。
- **下载目录已有同名文件？** 若没有续传状态会自动改名为 `文件名 (1).扩展名`，不会覆盖；有 `.ghmdl.json` 状态文件时则自动续传。
- **提示 SHA-256 不匹配？** 说明文件内容与期望值不符，可能是链接内容已更新或下载异常，程序会保留 `.ghmdlpart` 文件不覆盖目标文件。
- **Windows 提示无数字签名？** EXE 为本地开源构建、未购买代码签名证书，属正常现象；可自行按下方步骤从源码构建。

## 开发与构建

```bash
pip install -r requirements.txt          # 仅构建需要 pyinstaller / pillow
python tools/make_icon.py                # 生成 assets/icon.ico
python -m PyInstaller --noconfirm --clean --onefile --windowed --name GHMirrorDL \
  --add-data "assets/icon.ico;assets" --icon "assets/icon.ico" app.py
# 或 Windows 下直接运行 build.bat / build.ps1
```

测试：

```bash
python app.py --smoke-test out.txt   # GUI 冒烟测试（需 tkinter 可用）
python tests/test_network.py         # 联网自测：测速→暂停/继续→SHA-256→续传
```

GitHub Actions 工作流（`.github/workflows/build.yml`）会在以下时机自动构建并发布：向 `main` 推送且改动涉及 `ghmdl/__init__.py`（版本号）、`RELEASE_NOTES.md` 或工作流本身；推送 `v*` 标签；或手动触发。流程为：离线单测 → 生成图标 → PyInstaller 打包单文件 EXE → 对 EXE 执行 `--smoke-test` GUI 冒烟测试 → 生成 `SHA256SUMS.txt` → 创建/更新 `v<版本号>` GitHub Release 并上传 `GHMirrorDL.exe` 与 `SHA256SUMS.txt`。

## 目录结构

```
app.py                  入口：GUI / --cli / --smoke-test / --selftest
ghmdl/
  gui.py                tkinter 深色界面
  engine.py             多线程分块下载引擎（续传/暂停/切换/校验）
  mirrors.py            候选节点、URL 处理、并发测速
  hardware.py           软硬件探测与线程/分块自适应
  config.py             配置读写
tools/make_icon.py      图标生成（pillow）
tools/screenshot_demo.py 界面截图脚本（开发用）
tests/test_network.py   联网自测
tests/test_offline.py   离线单测
RELEASE_NOTES.md        发行说明（发布流水线读取并写入 Release 正文）
```

## 风险提示与免责声明

- 本项目仅提供下载调度与镜像测速功能，**不托管、不修改任何第三方文件**；文件的合法性、安全性（是否含病毒、是否侵权）由下载来源决定，请自行甄别，运行可执行文件前建议先做安全扫描。
- 内置镜像均为公开第三方服务，其可用性、速度与隐私策略不受本项目控制；请勿通过不可信节点传输敏感或涉密文件。
- 本工具输出仅供学习与效率参考，不构成任何担保；因使用或无法使用本软件产生的任何直接或间接损失，作者不承担责任。

## License

[MIT](LICENSE)
