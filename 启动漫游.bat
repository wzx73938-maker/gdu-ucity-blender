@echo off
chcp 936 >nul 2>nul
cd /d "%~dp0"
if not exist "%~dp0gdu_ucity_phase1.blend" (
    echo [错误] 未找到场景文件 gdu_ucity_phase1.blend
    echo        请先运行 MENU.bat 选 2 构建场景, 或运行 build_phase1.bat
    pause
    exit /b 1
)
echo 正在启动漫游... (WASD=行走 Shift=奔跑 鼠标=视角 ESC=退出)
start "" "%~dp0tools\blender-3.6.23-windows-x64\blender.exe" "%~dp0gdu_ucity_phase1.blend" --python "%~dp0scripts\gdu_camera_fps.py"
