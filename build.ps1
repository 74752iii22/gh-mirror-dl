# GHMirrorDL Windows 打包脚本：生成单文件可执行程序 dist\GHMirrorDL.exe
# 依赖：python 3.9+、pip install pyinstaller pillow tkinterdnd2
# 内置引擎：vendor\aria2c.exe（aria2 1.37.0）与 vendor\yt-dlp.exe，缺失时脚本会尝试自动下载
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

python tools\make_icon.py

# ---- 准备内置多协议引擎 ----
New-Item -ItemType Directory -Force vendor | Out-Null
if (-not (Test-Path "vendor\aria2c.exe")) {
    Write-Host "Downloading aria2c 1.37.0 ..."
    try {
        Invoke-WebRequest -Uri "https://github.com/aria2/aria2/releases/download/release-1.37.0/aria2-1.37.0-win-64bit-build1.zip" -OutFile "aria2.zip"
        Expand-Archive "aria2.zip" -DestinationPath "aria2tmp" -Force
        $a = Get-ChildItem "aria2tmp" -Recurse -Filter "aria2c.exe" | Select-Object -First 1
        if ($a) { Copy-Item $a.FullName "vendor\aria2c.exe" -Force }
        Remove-Item "aria2.zip", "aria2tmp" -Recurse -Force -ErrorAction SilentlyContinue
    } catch { Write-Warning "aria2c 下载失败，将跳过内置 aria2（FTP/BT/磁力不可用）：$_" }
}
if (-not (Test-Path "vendor\yt-dlp.exe")) {
    Write-Host "Downloading yt-dlp ..."
    try {
        Invoke-WebRequest -Uri "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe" -OutFile "vendor\yt-dlp.exe"
    } catch { Write-Warning "yt-dlp 下载失败，将跳过内置 yt-dlp（视频/m3u8 不可用）：$_" }
}

$argsList = @(
    "--noconfirm", "--clean", "--onefile", "--windowed",
    "--name", "GHMirrorDL",
    "--add-data", "assets/icon.ico;assets",
    "--hidden-import", "ghmdl.gui",
    "--hidden-import", "ghmdl.engine",
    "--hidden-import", "ghmdl.engines",
    "--hidden-import", "ghmdl.mirrors",
    "--hidden-import", "ghmdl.hardware",
    "--hidden-import", "ghmdl.config",
    "--hidden-import", "ghmdl.release",
    "--hidden-import", "ghmdl.dnd",
    "--hidden-import", "ghmdl.ui_theme",
    "--hidden-import", "ghmdl.ui_controls",
    "--hidden-import", "ghmdl.ui_panels",
    "--hidden-import", "ghmdl.gui_pages",
    "--hidden-import", "ghmdl.gui_actions",
    "--collect-submodules", "ghmdl"
)
# 拖拽支持（tkinterdnd2）：未安装时自动降级为 Windows WM_DROPFILES 文件拖入，不影响打包
python -c "import tkinterdnd2" 2>$null
if ($LASTEXITCODE -eq 0) {
    $argsList += @("--collect-all", "tkinterdnd2")
} else {
    Write-Warning "未安装 tkinterdnd2（pip install tkinterdnd2），拖拽链接文字将退回 WM_DROPFILES 文件拖入模式"
}
if (Test-Path "vendor\aria2c.exe") { $argsList += @("--add-binary", "vendor\aria2c.exe;vendor") }
if (Test-Path "vendor\yt-dlp.exe") { $argsList += @("--add-binary", "vendor\yt-dlp.exe;vendor") }
if (Test-Path "assets\icon.ico") { $argsList += @("--icon", "assets\icon.ico") }
$argsList += "app.py"

python -m PyInstaller @argsList
if (Test-Path "dist\GHMirrorDL.exe") {
    Write-Host "BUILD OK -> dist\GHMirrorDL.exe"
} else {
    Write-Error "构建失败：未生成 dist\GHMirrorDL.exe"
}
