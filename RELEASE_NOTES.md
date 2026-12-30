# GHMirrorDL v1.0.0

首个公开发行版：GitHub 镜像智能测速 + 多线程分块下载的 Windows 桌面软件。

## 下载

| 文件 | 说明 |
| --- | --- |
| `GHMirrorDL.exe` | Windows x64 单文件绿色版（约 11 MB，无需安装 Python），由 GitHub Actions 在 `windows-latest` 上构建 |
| `SHA256SUMS.txt` | EXE 的 SHA-256 校验值 |

> 校验方式（Windows PowerShell）：`Get-FileHash .\GHMirrorDL.exe -Algorithm SHA256`，结果应与 `SHA256SUMS.txt` 一致。

## 本版功能

- **智能选最快镜像**：并发对全部候选节点做 512 KB Range 实测，校验 206 `Content-Range` 并拦截返回 HTML 错误页的假节点，按实测速度排序选最快节点（整体限时 10 秒）。
- **多线程分块下载**：HTTP Range 分块 + 线程池调度；某节点失败自动切换备选节点，首选节点连续失败 3 次自动降级。
- **软硬件自适应**：按 CPU 逻辑线程数、内存容量、文件大小自动计算线程数（1–128）与分块大小（256 KB–8 MB）；也支持手动指定。
- **断点续传 / 暂停 / 继续 / 取消**：进度写入 `.ghmdl.json`，再次启动同一链接自动续传。
- **SHA-256 校验**：可选填写期望摘要，下载完成后自动比对。
- **双模式**：双击 EXE 进入深色图形界面；`GHMirrorDL.exe --cli <URL>` 或 `python app.py --cli <URL>` 走命令行。
- **零第三方运行时依赖**：仅 Python 3.9+ 标准库（tkinter 自绘界面）。

## 快速上手

1. 运行 `GHMirrorDL.exe`；
2. 粘贴 GitHub 下载链接（如 `https://github.com/owner/repo/releases/download/vX.Y.Z/file.zip`）；
3. 点击「仅测速」查看各节点速度，或直接点「开始下载」。

## 发布流水线做了什么

本次发行由 `.github/workflows/build.yml` 自动完成：

1. `python tests/test_offline.py` 离线单测；
2. 生成图标并用 PyInstaller 打包单文件 EXE；
3. 运行 `GHMirrorDL.exe --smoke-test`，确认图形界面可启动并完成渲染（`SMOKE OK`）；
4. 生成 `SHA256SUMS.txt` 并创建/更新本 Release，上传 `GHMirrorDL.exe` 与 `SHA256SUMS.txt`（若同名 Release 已存在，则覆盖上传资产并更新发行说明，可重复执行）。

## 已知限制与风险

- 内置 10 个候选节点含第三方公共加速镜像，可用性与速度会波动甚至随时失效，程序运行时自动探测筛选，不保证任何单个节点长期可用。
- EXE 未购买代码签名证书，Windows SmartScreen 可能提示“未知发布者”，需点「更多信息 → 仍要运行」。
- 本软件只做下载调度，不托管、不修改任何第三方文件；下载内容的合法性与安全性由来源决定，运行前请自行扫描甄别。
- 本发行说明与软件输出仅供学习与效率参考，不构成任何形式的担保。
