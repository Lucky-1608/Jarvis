@echo off
setlocal
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b %errorlevel%

if not exist "%~dp0bin" mkdir "%~dp0bin"

cl /nologo /O2 /EHsc /std:c++17 /DUNICODE /D_UNICODE /DNOMINMAX /LD ^
  "%~dp0jarvis_desktop.cpp" "%~dp0capture.cpp" ^
  /Fe:"%~dp0bin\jarvis_desktop.dll" ^
  /Fo:"%~dp0bin\\" ^
  /link user32.lib gdi32.lib ole32.lib oleaut32.lib uiautomationcore.lib advapi32.lib dwmapi.lib psapi.lib
exit /b %errorlevel%
