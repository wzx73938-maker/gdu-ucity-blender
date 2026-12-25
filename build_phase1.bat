@echo off
chcp 936 >nul 2>nul
cd /d "%~dp0"
echo [1/3] 数据烘焙...
python "%~dp0scripts\gdu_bake_data.py"
echo [2/3] 场景构建...
"%~dp0tools\blender-3.6.23-windows-x64\blender.exe" --background --python "%~dp0scripts\gdu_main_build.py"
echo [3/3] 参考截图...
"%~dp0tools\blender-3.6.23-windows-x64\blender.exe" --background "%~dp0gdu_ucity_phase1.blend" --python "%~dp0scripts\gdu_screenshot_ref.py"
echo 完成! 截图在 ref\ 目录, 漫游请用 MENU.bat 选 1 或 启动漫游.bat
pause
