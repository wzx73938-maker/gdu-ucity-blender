# -*- coding: utf-8 -*-
"""
gdu_camera_fps.py — 第一人称漫游 + 自由飞行控制器(Blender 3.6 原生 modal operator)

操作:
  F5          开始/重启漫游(也可从菜单 GDU ▸ 开始FPS漫游)
  W A S D     行走(相机水平朝向)
  Shift       奔跑 / 飞行时高速
  Space / C   飞行模式: 上升 / 下降
  F           切换 行走 ⇄ 自由飞行(飞行时无视地面与碰撞, 可飞到任意视角看模型)
  滚轮         调整速度倍率(0.25×~6×)
  R           回到起步点(南门, 朝北)
  鼠标         转视角
  ESC / 右键   退出漫游

导航实现（2026-12-18 重构）: 只认相机对象 —— 视口锁定「相机视角」（CAMERA），
鼠标环视直接改相机欧拉角，不写 region_3d.view_location。
旧实现把视口视点中心挪到相机脚下，但 Blender 自由轨道模式永远绕单一支点转，
退出漫游/动视口后又会变成「整个世界只围绕一个点运动」。相机视角下不存在轨道支点。

视高 1.7m; 起步点=南门外校门广场(184,-548) 朝北; 建筑/围墙碰撞(不穿墙); 贴地行走。
视口裁剪距离强制放到 24km(默认 1000m 会把校区另一头裁掉 —— 用户反馈的
"远处模型被边界阻挡")。
"""
import os
import sys

import bpy


def _bootstrap_path():
    """把 scripts/ 放进搜索路径。

    用 `blender xxx.blend --python scripts\\gdu_camera_fps.py` 启动时, Blender 不保证
    把脚本目录加进 sys.path; 而把脚本作为 .blend 内嵌 Text 载入时更没有 __file__ ——
    两种入口都得能 import 同级模块。
    """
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

import json
import math
from mathutils import Vector

import gdu_building_tour as tour
import gdu_hud as hud

from gdu_core_config import (SCENE_DATA, load_colliders, terrain_h, EYE_HEIGHT,
                             WALK_SPEED, RUN_SPEED, PLAYER_RADIUS,
                             START_POS, START_YAW_DEG, COLLIDER_DATA,
                             CAMPUS_CENTER, CAMPUS_BBOX)

SCENE_DATA_DIR = os.path.dirname(SCENE_DATA)
OP_ID = 'gdu.fps_roam'
FLY_SPEED = 26.0          # 飞行基础速度 m/s
FLY_RUN = 3.5             # 飞行 Shift 倍率


# ------------------------------------------------------------------ 碰撞
class ColliderWorld:
    """2D AABB 盒 + 线段墙的简易碰撞(圆半径 PLAYER_RADIUS)"""

    def __init__(self):
        self.boxes = []
        self.walls = []
        if os.path.exists(COLLIDER_DATA):
            d = load_colliders()
            self.boxes = d.get('boxes', [])
            self.walls = d.get('walls', [])

    def resolve(self, x, y):
        r = PLAYER_RADIUS
        for xmin, xmax, ymin, ymax, _z, _tag in self.boxes:
            if x > xmin - r and x < xmax + r and y > ymin - r and y < ymax + r:
                pxl = (x) - (xmin - r)
                pxr = (xmax + r) - x
                pyl = (y) - (ymin - r)
                pyr = (ymax + r) - y
                m = min(pxl, pxr, pyl, pyr)
                if m == pxl:
                    x = xmin - r
                elif m == pxr:
                    x = xmax + r
                elif m == pyl:
                    y = ymin - r
                else:
                    y = ymax + r
        for x1, y1, x2, y2 in self.walls:
            dx, dy = x2 - x1, y2 - y1
            L2 = dx * dx + dy * dy
            if L2 < 1e-6:
                continue
            t = ((x - x1) * dx + (y - y1) * dy) / L2
            t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
            px, py = x1 + t * dx, y1 + t * dy
            ddx, ddy = x - px, y - py
            dist2 = ddx * ddx + ddy * ddy
            if dist2 < r * r:
                dist = math.sqrt(dist2) or 1e-6
                push = (r - dist) / dist
                x += ddx * push
                y += ddy * push
        return x, y


# ------------------------------------------------------------------ 操作器
def _cam_xy(context):
    """当前相机水平坐标; 没有场景相机时退回校区中心(小地图缩放用)。"""
    cam_obj = context.scene.camera
    if cam_obj is None:
        return cfg.CAMPUS_CENTER
    return (cam_obj.location.x, cam_obj.location.y)


class GDU_OT_fps_roam(bpy.types.Operator):
    """GDU 漫游/自由飞行: WASD 移动, F 切换飞行, Space/C 升降, 鼠标视角, ESC 退出"""
    bl_idname = OP_ID
    bl_label = 'GDU 开始FPS漫游'
    bl_options = {'GRAB_CURSOR', 'BLOCKING'}

    _timer = None
    _coll = None
    _keys = None

    def _get_camera(self):
        cam_obj = bpy.data.objects.get('gdu_camera_fps')
        if cam_obj is None:
            cam_data = bpy.data.cameras.new('gdu_camera_fps')
            cam_data.clip_start = 0.05
            cam_data.clip_end = 24000.0
            cam_data.lens = 24.0
            cam_obj = bpy.data.objects.new('gdu_camera_fps', cam_data)
            bpy.context.scene.collection.objects.link(cam_obj)
        cam_obj.data.clip_start = 0.05
        cam_obj.data.clip_end = 24000.0
        bpy.context.scene.camera = cam_obj
        return cam_obj

    LASTPOS_FILE = os.path.join(SCENE_DATA_DIR, 'gdu_lastpos.json')

    def _load_last(self):
        try:
            import json as _j
            with open(self.LASTPOS_FILE, encoding='utf-8') as f:
                d = _j.load(f)
            return (float(d['x']), float(d['y']), float(d.get('yaw', START_YAW_DEG)),
                    d.get('z'), d.get('pitch'))
        except Exception:
            return None

    def _save_last(self):
        try:
            import json as _j
            cam = bpy.context.scene.camera
            if cam is None:
                return
            with open(self.LASTPOS_FILE, 'w', encoding='utf-8') as f:
                _j.dump({'x': cam.location.x, 'y': cam.location.y,
                         'z': cam.location.z,
                         'yaw': math.degrees(cam.rotation_euler.z),
                         'pitch': math.degrees(cam.rotation_euler.x)}, f)
        except Exception:
            pass

    def _walkable_spot(self):
        """没有历史位置时: 从**校区几何中心**向四周找第一个不被碰撞体占住的点。

        刻意不用南门 —— 那样等于又给校园安了一个"中心"。
        """
        cx, cy = CAMPUS_CENTER
        for r in (0, 30, 60, 90, 130, 180, 240, 320, 420):
            for k in range(max(1, int(r / 15)) if r else 1):
                a = 2 * math.pi * k / max(1, int(r / 15))
                x, y = cx + r * math.cos(a), cy + r * math.sin(a)
                nx, ny = self._coll.resolve(x, y)
                if abs(nx - x) < 0.5 and abs(ny - y) < 0.5:
                    return x, y
        return cx, cy

    def _reset_pose(self, cam_obj):
        """回到上次停留的位置(跨会话记忆); 没有记录则从校区中心起。

        注: 老版本把南门当"家", 每次重开都回到校门 —— 这也是"以校门为中心"。
        """
        last = self._load_last()
        pitch = math.radians(90.0)
        zc = None
        if last:
            x, y, yaw = last[0], last[1], last[2]
            if len(last) > 3:
                zc = last[3]
            if len(last) > 4 and last[4] is not None:
                try:
                    pitch = max(math.radians(2.0), min(math.radians(178.0),
                                                       math.radians(float(last[4]))))
                except Exception:
                    pass
        else:
            x, y = self._walkable_spot()
            yaw = START_YAW_DEG
        gz = terrain_h(x, y) + EYE_HEIGHT
        # 记忆的垂直位置(广场/台阶等抬高地面)在合理范围内就沿用, 否则贴地
        if zc is not None and (gz - 2.0) <= float(zc) <= (gz + 40.0):
            z = float(zc)
        else:
            z = gz
        cam_obj.location = (x, y, z)
        cam_obj.rotation_euler = (pitch, 0.0, math.radians(yaw))

    def _apply_camera_view(self, context):
        """把 3D 视口锁定为「活动相机视角」(CAMERA) 并设好裁剪/着色/叠加层。

        为什么不写 region_3d.view_location: 那只是 Blender 自由轨道视口的旋转
        支点 —— 只要在轨道模式, 整个世界视图就永远只围绕这一个点转(用户反
        馈的根因)。相机视角下画面只由相机矩阵决定: 鼠标环视 = 改相机朝向,
        WASD = 改相机位置, 不存在任何轨道支点; ESC 退出后仍停在相机视角,
        不会掉回"绕一个点转"的轨道模式。
        """
        screen = getattr(context, 'screen', None)
        if screen is None:
            screen = getattr(bpy.context, 'screen', None)
        if screen is None:
            return
        for area in screen.areas:
            if area.type != 'VIEW_3D':
                continue
            for space in area.spaces:
                if space.type != 'VIEW_3D':
                    continue
                space.clip_start = 0.05
                space.clip_end = 24000.0
                space.shading.type = 'RENDERED'
                space.overlay.show_overlays = False
                try:
                    space.lock_camera = False
                except Exception:
                    pass
                rd = space.region_3d
                if rd is not None:
                    rd.view_perspective = 'CAMERA'
                    try:
                        rd.view_camera_zoom = 0.0
                    except Exception:
                        pass

    def invoke(self, context, event):
        # 关键: 从定时器自动启动时 context 里可能没有 window —— 那样
        # event_timer_add(window=None) 会让 TIMER 事件永远不投递, 表现就是
        # "光标被抓住、但 WASD 完全没反应"。所以一定要拿到真实 window。
        win = getattr(context, 'window', None) or getattr(bpy.context, 'window', None)
        if win is None:
            self.report({'ERROR'}, '没有可用的 Blender 窗口, 无法开始漫游')
            return {'CANCELLED'}
        self._coll = ColliderWorld()
        self._keys = set()
        self.fly = False
        self.free_hold = False
        tour._FPS_HANDLE['op'] = self
        self._mul = 1.0
        cam_obj = self._get_camera()
        self._reset_pose(cam_obj)
        try:
            self._mouse = (win.width // 2, win.height // 2)
            win.cursor_warp(*self._mouse)
        except Exception:
            self._mouse = (0, 0)
        self._overview = False
        self._saved_player = None
        try:
            self._apply_camera_view(context)
        except Exception:
            pass

        wm = context.window_manager or bpy.context.window_manager
        self._timer = wm.event_timer_add(1.0 / 60.0, window=win)
        wm.modal_handler_add(self)
        self.report({'INFO'}, '漫游已开始: WASD移动 Shift跑 F=飞行 Space/C升降 R=回起点 '
                          '滚轮=调速 N/B=下一栋/上一栋建筑 M=小地图 ESC=退出')
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'ESC' or event.type == 'RIGHTMOUSE':
            self._finish(context)
            return {'CANCELLED'}

        if event.value == 'PRESS' and event.type == 'F':
            self.fly = not self.fly
            self.free_hold = False
            self.report({'INFO'}, '自由飞行: %s' % ('开(无视地面/碰撞)' if self.fly else '关'))
        if event.value == 'PRESS' and event.type in ('EQUAL', 'NUMPAD_PLUS', 'PLUS'):
            sp = hud.zoom(1)
            cc = hud._state['center'] or _cam_xy(context)
            hud.set_center(cc[0], cc[1])
            self.report({'INFO'}, '地图视野宽 %.0f m' % sp)
        if event.value == 'PRESS' and event.type in ('MINUS', 'NUMPAD_MINUS'):
            sp = hud.zoom(-1)
            cc = hud._state['center'] or _cam_xy(context)
            hud.set_center(cc[0], cc[1])
            self.report({'INFO'}, '地图视野宽 %.0f m' % sp)

        # 0: 全校区俯瞰 —— 相机自己飞到校区上空(地图式平移/升降), 不动视口轨道支点
        if event.value == 'PRESS' and event.type in ('ZERO', 'NUMPAD_0'):
            cam_obj = context.scene.camera
            if cam_obj is None:
                return {'RUNNING_MODAL'}
            if getattr(self, '_overview', False) and self._saved_player is not None:
                self._restore_player(cam_obj)
                self.report({'INFO'}, '回到原位')
            else:
                self._saved_player = (tuple(cam_obj.location),
                                      tuple(cam_obj.rotation_euler), self.fly)
                self._overview = True
                cx, cy = CAMPUS_CENTER
                cam_obj.location = (cx, cy, terrain_h(cx, cy) + 900.0)
                cam_obj.rotation_euler = (math.radians(12.0), 0.0, 0.0)
                self.fly = True
                self.free_hold = True
                self.report({'INFO'}, '全校区俯瞰 —— 滚轮升降, WASD 平移, 点地图任意位置落地, 0 返回')
            return {'RUNNING_MODAL'}

        if event.value == 'PRESS' and event.type == 'C':
            cam_obj = context.scene.camera
            if cam_obj is not None:
                if getattr(self, '_overview', False):
                    self._restore_player(cam_obj)
                cam_obj.rotation_euler.x = math.radians(90.0)
                self.report({'INFO'}, '视角已回平视')

        if event.value == 'PRESS' and event.type == 'M':
            vis = hud.toggle()
            self.report({'INFO'}, '小地图: %s' % ('显示' if vis else '隐藏'))

        if event.value == 'PRESS' and event.type == 'R':
            self._overview = False
            self._saved_player = None
            self._reset_pose(context.scene.camera)
            self.free_hold = False
            self.report({'INFO'}, '已回到上次位置(无记录则取校区中心)')

        # 建筑巡游: 边走边跳到下一栋/上一栋
        if event.value == 'PRESS' and event.type in ('PAGE_UP', 'N'):
            self.fly = True
            self.free_hold = True
            tour.step(1)
            i = tour._FPS_HANDLE['index']
            if tour.TOUR:
                self.report({'INFO'}, '(%d/%d) %s'
                            % (i + 1, len(tour.TOUR), tour.TOUR[i][0]))
        if event.value == 'PRESS' and event.type in ('PAGE_DOWN', 'B'):
            self.fly = True
            self.free_hold = True
            tour.step(-1)
            i = tour._FPS_HANDLE['index']
            if tour.TOUR:
                self.report({'INFO'}, '(%d/%d) %s'
                            % (i + 1, len(tour.TOUR), tour.TOUR[i][0]))

        if event.value == 'PRESS' and event.type in ('WHEELUPMOUSE', 'WHEELDOWNMOUSE'):
            # 谷歌地图式: 鼠标悬在小地图上时滚轮=缩放地图, 否则=调速度
            r = hud._state.get('rect')
            over = bool(r and r[0] <= event.mouse_x <= r[0] + r[2]
                        and r[1] <= event.mouse_y <= r[1] + r[3])
            if over:
                sp = hud.zoom(1 if event.type == 'WHEELUPMOUSE' else -1)
                cc = hud._state['center']
                if cc is None:
                    cam_obj = context.scene.camera
                    cc = ((cam_obj.location.x, cam_obj.location.y)
                          if cam_obj else cfg.CAMPUS_CENTER)
                hud.set_center(cc[0], cc[1])
                self.report({'INFO'}, '地图视野宽 %.0f m' % sp)
            elif getattr(self, '_overview', False):
                # 俯瞰模式: 滚轮 = 升降高度(谷歌地图式缩放)
                cam_obj = context.scene.camera
                if cam_obj is not None:
                    up = event.type == 'WHEELUPMOUSE'
                    cam_obj.location.z = max(160.0, min(2600.0,
                                             cam_obj.location.z * (1.22 if up else 0.82)))
                    self.report({'INFO'}, '俯瞰高度 %.0f m'
                                % (cam_obj.location.z - terrain_h(*CAMPUS_CENTER)))
            else:
                f = 1.25 if event.type == 'WHEELUPMOUSE' else 0.8
                self._mul = max(0.25, min(6.0, self._mul * f))
                self.report({'INFO'}, '速度 %.2f×' % self._mul)

        if event.type in ('W', 'A', 'S', 'D', 'LEFT_SHIFT', 'RIGHT_SHIFT',
                          'SPACE', 'C', 'E', 'Q'):
            if event.value == 'PRESS':
                self._keys.add(event.type)
            elif event.value == 'RELEASE':
                self._keys.discard(event.type)

        # 谷歌地图式: 左键点小地图任意位置 → 直接传送到那里(保留高度与朝向)
        if event.value == 'PRESS' and event.type == 'LEFTMOUSE':
            loc = hud.click_to_local(event.mouse_x, event.mouse_y)
            if loc:
                cam_obj = context.scene.camera
                if cam_obj is not None:
                    was_ov = getattr(self, '_overview', False)
                    if was_ov:
                        self._overview = False
                        self._saved_player = None
                    cam_obj.location.x = loc[0]
                    cam_obj.location.y = loc[1]
                    if was_ov:
                        cam_obj.location.z = terrain_h(loc[0], loc[1]) + EYE_HEIGHT
                        self.fly = False
                    self.free_hold = True
                    hud.set_center(loc[0], loc[1])
                    self.report({'INFO'}, '已传送到 (%.0f, %.0f)' % loc)
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            dx = event.mouse_x - self._mouse[0]
            dy = event.mouse_y - self._mouse[1]
            cam_obj = context.scene.camera
            if cam_obj:
                sens = 0.0035
                eul = cam_obj.rotation_euler
                eul.z -= dx * sens
                eul.x += dy * sens
                lim = math.radians(88.0)
                eul.x = max(-lim, min(lim, eul.x))
            win = getattr(context, 'window', None) or getattr(bpy.context, 'window', None)
            if win is not None:
                cx = win.width // 2
                cy = win.height // 2
                try:
                    win.cursor_warp(cx, cy)
                except Exception:
                    pass
                self._mouse = (cx, cy)

        if event.type == 'TIMER':
            self._move(context)
        return {'RUNNING_MODAL'}

    def _move(self, context):
        cam_obj = context.scene.camera
        if cam_obj is None:
            return
        fast = bool({'LEFT_SHIFT', 'RIGHT_SHIFT'} & self._keys)
        dt = 1.0 / 60.0
        eul = cam_obj.rotation_euler
        yaw = eul.z

        if self.fly:
            if getattr(self, '_overview', False):
                # 俯瞰模式: WASD 像地图一样水平平移(不朝地下飞), 速度随高度放大
                alt = max(150.0, cam_obj.location.z - terrain_h(*CAMPUS_CENTER))
                spd = alt * 0.9 * max(1.0, self._mul) * (2.5 if fast else 1.0)
                fx, fy = -math.sin(yaw), math.cos(yaw)
                rx, ry = math.cos(yaw), math.sin(yaw)
                px = py = 0.0
                if 'W' in self._keys: px += fx; py += fy
                if 'S' in self._keys: px -= fx; py -= fy
                if 'D' in self._keys: px += rx; py += ry
                if 'A' in self._keys: px -= rx; py -= ry
                if abs(px) + abs(py) > 1e-6:
                    L = math.hypot(px, py)
                    cam_obj.location.x += px / L * spd * dt
                    cam_obj.location.y += py / L * spd * dt
                return
            speed = FLY_SPEED * (FLY_RUN if fast else 1.0) * self._mul
            # 沿视线方向前进(含俯仰), 真正"任意视角"
            pitch = eul.x - math.radians(90.0)     # >0 = 抬头
            fx = -math.sin(yaw) * math.cos(pitch)
            fy = math.cos(yaw) * math.cos(pitch)
            fz = math.sin(pitch)
            fwd = Vector((fx, fy, fz))
            right = Vector((math.cos(yaw), math.sin(yaw), 0.0))
            vel = Vector((0.0, 0.0, 0.0))
            if 'W' in self._keys:
                vel += fwd
            if 'S' in self._keys:
                vel -= fwd
            if 'D' in self._keys:
                vel += right
            if 'A' in self._keys:
                vel -= right
            if self._keys & {'SPACE', 'E'}:
                vel += Vector((0.0, 0.0, 1.0))
            if self._keys & {'C', 'Q'}:
                vel -= Vector((0.0, 0.0, 1.0))
            if vel.length > 1e-6:
                vel.normalize()
                cam_obj.location += vel * speed * dt
            return

        speed = (RUN_SPEED if fast else WALK_SPEED) * self._mul
        fwd = Vector((-math.sin(yaw), math.cos(yaw), 0.0))
        right = Vector((math.cos(yaw), math.sin(yaw), 0.0))
        vel = Vector((0.0, 0.0, 0.0))
        if 'W' in self._keys:
            vel += fwd
        if 'S' in self._keys:
            vel -= fwd
        if 'D' in self._keys:
            vel += right
        if 'A' in self._keys:
            vel -= right
        if vel.length > 1e-6:
            vel.normalize()
            nx = cam_obj.location.x + vel.x * speed * dt
            ny = cam_obj.location.y + vel.y * speed * dt
            nx, ny = self._coll.resolve(nx, ny)
            cam_obj.location.x = nx
            cam_obj.location.y = ny

        if self.free_hold:
            return                      # 刚巡游跳过来, 保持高度不要被地面吸附
        target_z = terrain_h(cam_obj.location.x, cam_obj.location.y) + EYE_HEIGHT
        cam_obj.location.z += (target_z - cam_obj.location.z) * 0.35

    def _restore_player(self, cam_obj):
        """从俯瞰模式恢复玩家相机位姿(不修改视口支点)。"""
        p = getattr(self, '_saved_player', None)
        self._overview = False
        if p is not None:
            cam_obj.location = p[0]
            cam_obj.rotation_euler = p[1]
            self.fly = p[2]
            self.free_hold = True
            self._saved_player = None

    def _finish(self, context):
        # 若正处于俯瞰/临时视角, 先还原玩家位姿再存档, 避免把 900m 高空记成“上次位置”
        if getattr(self, '_overview', False) and self._saved_player is not None:
            cam = context.scene.camera
            if cam is not None:
                self._restore_player(cam)
        self._save_last()
        wm = context.window_manager or bpy.context.window_manager
        if self._timer is not None:
            wm.event_timer_remove(self._timer)
            self._timer = None
        win = getattr(context, 'window', None) or getattr(bpy.context, 'window', None)
        if win is not None:
            try:
                win.cursor_modal_restore()
            except Exception:
                pass
        self.report({'INFO'}, 'FPS漫游结束 (按 F5 或 N 面板「开始漫游」可重新进入)')


# ------------------------------------------------------------------ 图形界面入口
class GDU_PT_roam(bpy.types.Panel):
    """N 面板 → GDU → 漫游: 给不想记快捷键的人一个按钮"""
    bl_idname = 'GDU_PT_roam'
    bl_label = '第一人称漫游 / 自由飞行'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'GDU'

    def draw(self, context):
        col = self.layout.column(align=True)
        col.operator(OP_ID, text='开始漫游（F5）', icon='PLAY')
        col.separator()
        col.label(text='W A S D 移动  ·  Shift 加速')
        col.label(text='F 切换自由飞行')
        col.label(text='飞行中 Space/E 上升  C/Q 下降')
        col.label(text='滚轮 调速  ·  R 回起步点')
        col.label(text='N / PAGE_UP 下一栋建筑')
        col.label(text='B / PAGE_DOWN 上一栋建筑')
        col.label(text='0 全校区俯瞰 / 再按返回  ·  C 回平视')
        col.label(text='鼠标 转视角  ·  M 小地图  ·  ESC / 右键 退出')


# ------------------------------------------------------------------ 自动注册
classes = (GDU_OT_fps_roam, GDU_PT_roam)


def register():
    for c in classes:
        try:
            bpy.utils.register_class(c)
        except ValueError:
            pass
    # 建筑巡游一并注册(Blender 不会把注册过的操作器存进 .blend, 每次打开都要重注册)
    try:
        tour.register()
        if not tour.TOUR:
            tour.build_index()
    except Exception as ex:
        print('[gdu_camera_fps] 巡游模块注册失败:', ex)
    # 视口小地图 HUD(用户反馈"只能以图书馆为中心" —— 给一张全校区小地图定方位)
    try:
        hud.build_minimap()
        hud.register()
    except Exception as ex:
        print('[gdu_camera_fps] 小地图挂载失败:', ex)
    # 键位: addon 与 user 两套 keyconfig 都挂, 免得其中一套为空时按 F5 没反应
    wm = bpy.context.window_manager
    for kc in (getattr(wm.keyconfigs, 'addon', None), getattr(wm.keyconfigs, 'user', None)):
        if kc is None:
            continue
        try:
            km = kc.keymaps.new(name='3D View', space_type='VIEW_3D')
            if not any(i.idname == OP_ID and i.type == 'F5' for i in km.keymap_items):
                km.keymap_items.new(OP_ID, type='F5', value='PRESS')
        except Exception:
            pass


def unregister():
    for c in classes:
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass


def autostart(delay=0.6, max_tries=40):
    """延迟启动漫游: 等窗口 + 3D 视图就绪, 用 temp_override 带正确 context 调用。

    两个入口(命令行 --python / 双击 .blend 的启动器)都走这里, 保证行为一致。
    直接 bpy.ops.gdu.fps_roam('INVOKE_DEFAULT') 会在定时器上下文里执行,
    context.window 可能为 None → event_timer_add(window=None) 之后 TIMER 事件
    永不投递 → 光标被抓住但 WASD 毫无反应(就是用户反馈的"不能移动")。
    """
    if bpy.app.background:
        return
    state = {'n': 0}

    def _try():
        state['n'] += 1
        if state['n'] > max_tries:
            print('[gdu_camera_fps] 自动启动放弃 —— 请按 F5, 或点 3D 视图右侧 '
                  'N 面板 → GDU → 「开始漫游」')
            return None
        win = getattr(bpy.context, 'window', None)
        screen = getattr(bpy.context, 'screen', None)
        if win is None or screen is None:
            return 0.4
        area = next((a for a in screen.areas if a.type == 'VIEW_3D'), None)
        if area is None:
            return 0.4
        region = next((r for r in area.regions if r.type == 'WINDOW'), None)
        try:
            with bpy.context.temp_override(window=win, screen=screen,
                                           area=area, region=region):
                bpy.ops.gdu.fps_roam('INVOKE_DEFAULT')
        except Exception as ex:
            print('[gdu_camera_fps] 自动启动失败(%s) —— 请按 F5 手动开始' % ex)
        return None

    bpy.app.timers.register(_try, first_interval=delay)


if __name__ == '__main__':
    register()
    autostart()
