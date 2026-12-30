# GHMirrorDL Windows 打包脚本：生成单文件可执行程序 dist\GHMirrorDL.exe
# 依赖：python 3.9+、pip install pyinstaller pillow
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

python tools\make_icon.py

$argsList = @(
    "--noconfirm", "--clean", "--onefile", "--windowed",
    "--name", "GHMirrorDL",
    "--add-data", "assets/icon.ico;assets",
    "--hidden-import", "ghmdl.gui",
    "--hidden-import", "ghmdl.engine",
    "--hidden-import", "ghmdl.mirrors",
    "--hidden-import", "ghmdl.hardware",
    "--hidden-import", "ghmdl.config"
)
if (Test-Path "assets\icon.ico") { $argsList += @("--icon", "assets\icon.ico") }
$argsList += "app.py"

python -m PyInstaller @argsList
if (Test-Path "dist\GHMirrorDL.exe") {
    Write-Host "BUILD OK -> dist\GHMirrorDL.exe"
} else {
    Write-Error "构建失败：未生成 dist\GHMirrorDL.exe"
}
