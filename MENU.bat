@echo off
chcp 936 >nul 2>nul
title 广工大学城校区 1:1 场景 - 总控菜单
cd /d "%~dp0"
:menu
cls
echo ================================================================
echo.
echo          广东工业大学大学城校区  1:1 开放世界场景
echo                     总 控 菜 单
echo.
echo ================================================================
echo.
echo     1.  开始第一人称漫游      (WASD 行走 / Shift 奔跑)
echo     2.  重新构建场景          (地形/路网/体块/碰撞)
echo     3.  重新渲染参考截图
echo     4.  打开布局调研报告      (HTML, 浏览器)
echo     5.  打开总览面板          (HTML, 含截图画廊)
echo     6.  打开参考截图目录
echo     7.  修复 .blend 文件双击关联
echo     8.  打开项目目录
echo     9.  项目自检              (可行走性/穿模/悬空检查)
echo    10.  Web 自由视角查看器     (浏览器, 无需 Blender)
echo.
echo     0.  退出
echo.
echo ================================================================
set "choice="
set /p choice=  请选择 [0-10]:
if "%choice%"=="1" goto roam
if "%choice%"=="2" goto build
if "%choice%"=="3" goto shots
if "%choice%"=="4" goto report
if "%choice%"=="5" goto panel
if "%choice%"=="6" goto refdir
if "%choice%"=="7" goto assoc
if "%choice%"=="8" goto projdir
if "%choice%"=="9" goto selftest
if "%choice%"=="10" goto webview
if "%choice%"=="0" exit /b 0
goto menu

:roam
if not exist "%~dp0gdu_ucity_phase1.blend" (
    echo [提示] 场景尚未构建, 请先选 2 构建场景
    pause
    goto menu
)
start "" "%~dp0tools\blender-3.6.23-windows-x64\blender.exe" "%~dp0gdu_ucity_phase1.blend" --python "%~dp0scripts\gdu_camera_fps.py"
goto menu

:build
"%~dp0tools\blender-3.6.23-windows-x64\blender.exe" --background --python "%~dp0scripts\gdu_main_build.py"
echo 构建完成!
pause
goto menu

:shots
if not exist "%~dp0gdu_ucity_phase1.blend" (
    echo [提示] 请先构建场景(选项2)
    pause
    goto menu
)
"%~dp0tools\blender-3.6.23-windows-x64\blender.exe" --background "%~dp0gdu_ucity_phase1.blend" --python "%~dp0scripts\gdu_screenshot_ref.py"
echo 截图完成! 已输出到 ref\
pause
goto menu

:report
start "" "%~dp0campus_layout.html"
goto menu

:panel
start "" "%~dp0index.html"
goto menu

:refdir
start "" "%~dp0ref"
goto menu

:assoc
echo 正在注册 .blend 文件关联 (当前用户, 无需管理员)...
reg add "HKCU\Software\Classes\.blend" /ve /d "GDUT.BlendFile" /f >nul
reg add "HKCU\Software\Classes\GDUT.BlendFile" /ve /d "Blender Scene (GDUT)" /f >nul
reg add "HKCU\Software\Classes\GDUT.BlendFile\shell\open\command" /ve /d "\"%~dp0tools\blender-3.6.23-windows-x64\blender.exe\" \"%%1\" --python \"%~dp0scripts\gdu_roam_launch.py\"" /f >nul
echo 完成! 现在双击 .blend 会用项目自带 Blender 打开, 并自动进入漫游.
pause
goto menu

:projdir
start "" "%~dp0"
goto menu

:webview
if not exist "%~dp0viewer\campus.glb" (
    echo [提示] 尚未导出 Web 场景 viewer\campus.glb
    echo        请先执行: tools\blender-3.6.23-windows-x64\blender.exe --background gdu_ucity_phase1.blend --python scripts\gdu_export_web.py
    pause
    goto menu
)
if exist "D:\Program Files\Python313\pythonw.exe" (
    start "" "D:\Program Files\Python313\pythonw.exe" "%~dp0viewer\serve.py"
) else (
    start "" /min python "%~dp0viewer\serve.py"
)
goto menu

:selftest
if not exist "%~dp0gdu_ucity_phase1.blend" (
    echo [提示] 请先构建场景(选项2)
    pause
    goto menu
)
"%~dp0tools\blender-3.6.23-windows-x64\blender.exe" --background "%~dp0gdu_ucity_phase1.blend" --python "%~dp0scripts\gdu_selftest.py"
pause
goto menu
