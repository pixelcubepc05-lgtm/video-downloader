# Builds the Video Downloader desktop app into dist\Video Downloader\ (run from anywhere).
#   powershell -ExecutionPolicy Bypass -File desktop\build.ps1
# The folder can be copied to any Windows 10/11 PC; it needs WebView2 (built into Windows 10/11).
# For the Mac app, run desktop/build_mac.sh on a Mac (or let GitHub build both, see
# .github/workflows/desktop.yml).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$dist = if ($env:VD_DIST) { $env:VD_DIST } else { "dist" }   # output folder; set VD_DIST to build elsewhere
$version = (Get-Content "$root\VERSION" -Raw).Trim()

python -m pip install --quiet --upgrade pyinstaller -r requirements.txt

python -m PyInstaller --noconfirm --clean --windowed `
    --name "Video Downloader" `
    --icon "$root\desktop\app.ico" `
    --add-data "$root\templates;templates" `
    --add-data "$root\static;static" `
    --add-data "$root\VERSION;." `
    --paths "$root\desktop\launcher" `
    --hidden-import desktop `
    --hidden-import launcher `
    --hidden-import app `
    --hidden-import mcp_server `
    --collect-submodules uvicorn `
    --collect-submodules gallery_dl `
    --collect-data gallery_dl `
    --exclude-module imageio_ffmpeg `
    --exclude-module numpy `
    --distpath $dist --workpath build --specpath build `
    app_window.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# The browser extension ships with the app (Load unpacked from the installed "extension" folder),
# plus the file that lets it start the app ("native messaging"; Setup registers it). The path is
# relative to this file, and the ID is fixed by the "key" in extension\manifest.json.
$app = "$dist\Video Downloader"
Copy-Item "$root\extension" "$app\extension" -Recurse -Force
@{ name = "com.videodownloader.launcher"; description = "Starts Video Downloader"
   path = "Video Downloader.exe"; type = "stdio"
   allowed_origins = @("chrome-extension://oeniodpmibfjhddgilnmkfijjaoaebbl/") } |
    ConvertTo-Json | Set-Content "$app\native-host.json" -Encoding ascii

# Ship ffmpeg next to the program (HD joining, trims, MP3, frames and scenes need it).
$ffmpeg = $env:FFMPEG_PATH
if (-not $ffmpeg) { $ffmpeg = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source }
if (-not $ffmpeg -and (Test-Path "$HOME\bin\ffmpeg.exe")) { $ffmpeg = "$HOME\bin\ffmpeg.exe" }
if (-not $ffmpeg) {
    # No ffmpeg on this PC (e.g. a fresh PC or the GitHub build): use the self-contained one
    # from the imageio-ffmpeg package.
    python -m pip install --quiet --upgrade imageio-ffmpeg
    $ffmpeg = (python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())").Trim()
}
if ($ffmpeg) {
    Copy-Item $ffmpeg "$dist\Video Downloader\ffmpeg.exe" -Force
    Write-Host "Included ffmpeg from $ffmpeg"
} else {
    Write-Warning "ffmpeg not found: the app will look for it on the PC it runs on."
}
# Ship deno too: yt-dlp uses it to unlock YouTube's formats on PCs that don't have it.
$deno = (Get-Command deno -ErrorAction SilentlyContinue).Source
if (-not $deno) {
    # Not installed: fetch the official single-file build.
    New-Item -ItemType Directory -Force build | Out-Null
    Invoke-WebRequest "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip" -OutFile build\deno.zip
    Expand-Archive build\deno.zip -DestinationPath build\deno -Force
    $deno = "$root\build\deno\deno.exe"
}
if ($deno) {
    Copy-Item $deno "$dist\Video Downloader\deno.exe" -Force
    Write-Host "Included deno from $deno"
} else {
    Write-Warning "deno not found: some YouTube qualities may be missing (winget install DenoLand.Deno)."
}

# One zip to share: unzip anywhere on another Windows 10/11 PC and run Video Downloader.exe.
Remove-Item "$dist\Video Downloader.zip" -ErrorAction SilentlyContinue
tar -a -c -f "$dist\Video Downloader.zip" -C $dist "Video Downloader"
Write-Host "Zip: $root\$dist\Video Downloader.zip"
Write-Host "Built: $root\$dist\Video Downloader\Video Downloader.exe"

# Installer (Setup.exe with shortcuts and uninstall), when Inno Setup is installed.
$iscc = (Get-Command iscc -ErrorAction SilentlyContinue).Source
foreach ($p in "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") {
    if (-not $iscc -and (Test-Path $p)) { $iscc = $p }
}
if ($iscc) {
    & $iscc /Q "/DAppVersion=$version" "/DSourceDir=$root\$dist\Video Downloader" "/DOutputDir=$root\$dist" "$root\desktop\installer.iss"
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
    Write-Host "Installer: $root\$dist\Video-Downloader-Setup.exe"
} else {
    Write-Warning "Inno Setup not found, so no installer (winget install JRSoftware.InnoSetup)."
}
