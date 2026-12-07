$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$taskPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) {
    python -m venv .venv
    & $taskPython -m pip install -r requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
}
& $taskPython -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
$taskVersion = & $taskPython -c 'from material_app import __version__; print(__version__)'
if ($taskVersion -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid version.' }
$taskReleaseDirectory = Join-Path $PSScriptRoot ('发布\v' + $taskVersion)
& $taskPython -m PyInstaller --noconfirm --clean --onefile --windowed --name '料单工坊' --icon 'assets\icon.ico' --add-data 'assets\NotoSansSC-Regular.ttf;assets' --add-data 'assets\OFL.txt;assets' --add-data 'assets\icon.ico;assets' --add-data 'assets\check.svg;assets' --add-data 'assets\check-partial.svg;assets' --add-data 'assets\chevron-down.svg;assets' --add-data 'assets\file-plus.svg;assets' --add-data 'assets\gear.svg;assets' --exclude-module tkinter --distpath $taskReleaseDirectory --workpath 'build' app.py
if ($LASTEXITCODE -ne 0) { throw 'Packaging failed.' }
Copy-Item -LiteralPath '使用说明.md' -Destination (Join-Path $taskReleaseDirectory '使用说明.md') -Force
Copy-Item -LiteralPath '开源组件说明.txt' -Destination (Join-Path $taskReleaseDirectory '开源组件说明.txt') -Force
Copy-Item -LiteralPath 'assets\OFL.txt' -Destination (Join-Path $taskReleaseDirectory '字体许可.txt') -Force
Write-Host ('Build completed: ' + (Join-Path $taskReleaseDirectory '料单工坊.exe'))
