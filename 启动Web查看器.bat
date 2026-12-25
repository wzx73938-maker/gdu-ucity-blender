@echo off
chcp 936 >nul 2>nul
cd /d "%~dp0"
if not exist "%~dp0viewer\campus.glb" (
    echo [错误] 未找到 viewer\campus.glb
    echo        请先导出 Web 场景:
    echo        tools\blender-3.6.23-windows-x64\blender.exe --background gdu_ucity_phase1.blend --python scripts\gdu_export_web.py
    pause
    exit /b 1
)
echo 正在启动 Web 自由视角查看器... (浏览器会自动打开 http://127.0.0.1:8765/)
if exist "D:\Program Files\Python313\pythonw.exe" (
    start "" "D:\Program Files\Python313\pythonw.exe" "%~dp0viewer\serve.py"
) else (
    start "" /min python "%~dp0viewer\serve.py"
)
