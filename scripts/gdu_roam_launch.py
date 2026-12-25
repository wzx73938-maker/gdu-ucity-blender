# -*- coding: utf-8 -*-
r"""gdu_roam_launch.py — 双击 .blend 时的启动器

MENU.bat 选项 7 会把 .blend 关联成:
    blender.exe "%1" --python "<项目>\scripts\gdu_roam_launch.py"
（旧版只关联了 blender.exe "%1"，**没带脚本** —— 双击打开时漫游控制器根本没注册,
  按 F5/WASD 全无反应, 就是"不能移动"的根因。）

本脚本只在打开**本项目场景文件**时才进入漫游, 打开别的 .blend 不受影响。
"""
import os
import sys

import bpy


def _bootstrap_path():
    cands = []
    try:
        cands.append(os.path.dirname(os.path.abspath(__file__)))
    except NameError:
        pass
    try:
        bp = bpy.data.filepath
        if bp:
            cands.append(os.path.join(os.path.dirname(os.path.abspath(bp)), 'scripts'))
    except Exception:
        pass
    for c in cands:
        if c and os.path.isdir(c) and c not in sys.path:
            sys.path.insert(0, c)


_bootstrap_path()

TARGETS = ('gdu_ucity_phase1.blend',)


def _main():
    name = os.path.basename(bpy.data.filepath or '')
    if name not in TARGETS:
        print('[gdu_roam_launch] %s 不是本项目场景, 跳过漫游自动启动' % (name or '(未命名)'))
        return None
    try:
        import gdu_camera_fps as F
        F.register()
        F.autostart(delay=0.6)
        print('[gdu_roam_launch] 漫游控制器已注册, 即将自动进入漫游')
    except Exception as ex:
        print('[gdu_roam_launch] 启动失败:', ex)
    return None


if __name__ == '__main__':
    _main()
else:
    # 被当作 Text 数据块载入时也执行一次
    _main()
