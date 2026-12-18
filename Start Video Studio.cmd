@echo off
setlocal
cd /d "%~dp0"
if not exist "desktop.py" (
  echo Please extract the entire ZIP to a folder before running Video Studio.
  pause
  exit /b 1
)
if not exist "runtime\python.exe" (
  echo Getting a private copy of Python for this folder...
  powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $file=Join-Path $PWD 'studio-python.zip'; Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip' -OutFile $file; if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne '9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38') {throw 'Python download did not verify'}; Expand-Archive -LiteralPath $file -DestinationPath 'runtime' -Force; Remove-Item -LiteralPath $file"
  if errorlevel 1 goto failed
)
> "runtime\python313._pth" (
  echo python313.zip
  echo .
  echo packages
  echo ..
  echo import site
)
"runtime\python.exe" -X utf8 desktop.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Video Studio could not start. Check the message above and try again.
pause
exit /b 1
