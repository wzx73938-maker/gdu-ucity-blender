# -*- coding: utf-8 -*-
"""
gdu_hud.py — 视口内置小地图 + 位置读数（"漫步校园"用）

用户反馈: "我就只能以图书馆为中心去移动这个建模地图"。世界原点是图书馆, 所以
视口里的方位感永远是"以图书馆为中心"。这里在 3D 视口右上角画一张**全校区小地图**:

  · 校区用地红线(绿) + 全部建筑足迹(浅灰) + 运动场地(暗红描边)
  · 当前位置的黄色箭头(朝向) + 视野扇形
  · 文字: 坐标 / 最近地标 / 步行-飞行状态 / 速度倍率

实现要点:
  · 小地图位图在构建阶段用 numpy 栅格化一次, 存成 bpy Image 数据块, 随 .blend 保存;
  · 每帧只做一次贴图 + 画箭头 + 写字, 开销极小;
  · 按 M 键可以隐藏/显示。
"""
import math

import bpy
import numpy as np

# 小地图覆盖范围(本地米)与分辨率
MAP_X0, MAP_X1 = -1260.0, 900.0
MAP_Y0, MAP_Y1 = -560.0, 920.0
MAP_W = MAP_H = 420
IMG_NAME = 'gdu_minimap'

_state = {'visible': True, 'handle': None, 'tex': None, 'img': None,
          'built_for': '',
          # 谷歌地图式交互: 小地图可缩放、可点击传送
          'span': 2160.0,            # 当前窗口宽(米), 2160=全校区
          'center': None,            # 窗口中心(本地米), None=跟随相机
          'rect': None,              # 小地图在窗口坐标里的 (x,y,w,h)
          'SPANS': (2160.0, 1100.0, 560.0, 280.0, 140.0)}


def _to_px(x, y):
    """本地米 → 位图像素(图像原点在左上, 所以 y 翻转)"""
    u = (x - MAP_X0) / (MAP_X1 - MAP_X0)
    v = (y - MAP_Y0) / (MAP_Y1 - MAP_Y0)
    return u * (MAP_W - 1), (1.0 - v) * (MAP_H - 1)


def _fill_poly(arr, pts, color):
    """扫描线填充多边形到 RGBA 数组(arr: H,W,4 float, 行 0 = 最北)"""
    if len(pts) < 3:
        return
    xy = [_to_px(x, y) for x, y in pts]
    ys = [p[1] for p in xy]
    j0 = max(0, int(min(ys)))
    j1 = min(MAP_H - 1, int(max(ys)) + 1)
    n = len(xy)
    for j in range(j0, j1 + 1):
        yc = j + 0.5
        ix = []
        for k in range(n):
            x1, y1 = xy[k]
            x2, y2 = xy[(k + 1) % n]
            if (y1 > yc) != (y2 > yc):
                ix.append(x1 + (x2 - x1) * (yc - y1) / (y2 - y1))
        if len(ix) < 2:
            continue
        ix.sort()
        for t in range(0, len(ix) - 1, 2):
            a = max(0, int(ix[t]))
            b = min(MAP_W - 1, int(ix[t + 1]))
            if b >= a:
                arr[j, a:b + 1, 0] = color[0]
                arr[j, a:b + 1, 1] = color[1]
                arr[j, a:b + 1, 2] = color[2]
                arr[j, a:b + 1, 3] = color[3]


def _line(arr, pts, color, width=0):
    xy = [_to_px(x, y) for x, y in pts]
    for k in range(len(xy) - 1):
        x1, y1 = xy[k]
        x2, y2 = xy[k + 1]
        steps = max(1, int(max(abs(x2 - x1), abs(y2 - y1))))
        for s in range(steps + 1):
            t = s / steps
            px = int(x1 + (x2 - x1) * t)
            py = int(y1 + (y2 - y1) * t)
            for oi in range(-width, width + 1):
                ii = px + oi
                if 0 <= ii < MAP_W and 0 <= py < MAP_H:
                    arr[py, ii] = color


def build_minimap(force=False):
    """用场景数据栅格化小地图位图(构建时调一次即可, 结果随 .blend 保存)"""
    import os
    from gdu_core_config import SCENE_DATA
    key = str(os.path.getmtime(SCENE_DATA)) if os.path.exists(SCENE_DATA) else ''
    if not force and _state['built_for'] == key and bpy.data.images.get(IMG_NAME):
        return bpy.data.images[IMG_NAME]

    arr = np.zeros((MAP_H, MAP_W, 4), np.float32)
    arr[:, :, 3] = 0.62                                  # 半透明底板
    arr[:, :, 0] = 0.06
    arr[:, :, 1] = 0.08
    arr[:, :, 2] = 0.11

    try:
        import json
        D = json.load(open(SCENE_DATA, encoding='utf-8'))
    except Exception as ex:
        print('[gdu_hud] 读场景数据失败:', ex)
        D = {'buildings': [], 'boundary': []}

    # 建筑足迹
    for b in D.get('buildings', []):
        x0 = min(p[0] for p in b['pts'])
        x1 = max(p[0] for p in b['pts'])
        y0 = min(p[1] for p in b['pts'])
        y1 = max(p[1] for p in b['pts'])
        named = bool(b.get('name'))
        col = (0.98, 0.72, 0.38, 0.95) if named else (0.62, 0.65, 0.70, 0.90)
        _fill_poly(arr, b['pts'], col)
        if named:                                        # 命名建筑加个亮点
            cx, cy = _to_px((x0 + x1) / 2, (y0 + y1) / 2)
            for dj in (-1, 0, 1):
                for di in (-1, 0, 1):
                    ii, jj = int(cx) + di, int(cy) + dj
                    if 0 <= ii < MAP_W and 0 <= jj < MAP_H:
                        arr[jj, ii] = (1.0, 0.95, 0.55, 1.0)

    # 校区用地红线
    ring = []
    for p in D.get('boundary', []):
        if p[0] > 90000:
            if len(ring) > 1:
                _line(arr, ring + [ring[0]], (0.30, 0.95, 0.45, 1.0), 0)
            ring = []
        else:
            ring.append(p)
    if len(ring) > 1:
        _line(arr, ring + [ring[0]], (0.30, 0.95, 0.45, 1.0), 0)

    img = bpy.data.images.get(IMG_NAME)
    if img is None or img.size[0] != MAP_W:
        if img is not None:
            bpy.data.images.remove(img)
        img = bpy.data.images.new(IMG_NAME, MAP_W, MAP_H, alpha=True)
    img.alpha_mode = 'STRAIGHT'
    img.pixels.foreach_set(np.flipud(arr).ravel())        # Blender 图像行 0 = 最南
    img.pack()
    _state['img'] = img
    _state['built_for'] = key
    _state['tex'] = None
    print('[gdu_hud] 小地图已生成 %dx%d' % (MAP_W, MAP_H))
    return img


# ------------------------------------------------------------------ 绘制
def _draw():
    if not _state['visible']:
        return
    img = _state['img'] or bpy.data.images.get(IMG_NAME)
    if img is None:
        return
    try:
        import gpu
        import blf
        from gpu_extras.batch import batch_for_shader
    except Exception:
        return

    ctx = bpy.context
    area = getattr(ctx, 'area', None)
    if area is None or area.type != 'VIEW_3D':
        return
    cam = ctx.scene.camera
    if cam is None:
        return
    win = ctx.window
    if win is None:
        return

    pad = 14
    x0 = area.width - MAP_W - pad
    y0 = area.height - MAP_H - pad
    _state['rect'] = (area.x + x0, area.y + y0, MAP_W, MAP_H)
    _state['center'] = _state['center']  # 保持用户设定的窗口中心
    mx, my = cam.location.x, cam.location.y

    if _state['tex'] is None:
        _state['tex'] = gpu.texture.from_image(img)
    tex = _state['tex']

    # 谷歌地图式缩放: 位图始终是全校区, 这里只贴"当前窗口"对应的那块子矩形
    span = _state['span']
    cc = _state['center'] or (cam.location.x, cam.location.y)
    cx, cy = cc
    u0 = (cx - span / 2 - MAP_X0) / (MAP_X1 - MAP_X0)
    u1 = (cx + span / 2 - MAP_X0) / (MAP_X1 - MAP_X0)
    v0 = (cy - span / 2 - MAP_Y0) / (MAP_Y1 - MAP_Y0)
    v1 = (cy + span / 2 - MAP_Y0) / (MAP_Y1 - MAP_Y0)
    u0, u1 = max(0.0, u0), min(1.0, u1)
    v0, v1 = max(0.0, v0), min(1.0, v1)
    shader = gpu.shader.from_builtin('2D_IMAGE')
    coords = ((x0, y0), (x0 + MAP_W, y0), (x0 + MAP_W, y0 + MAP_H), (x0, y0 + MAP_H))
    uvs = ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
    batch = batch_for_shader(shader, 'TRI_FAN', {'pos': coords, 'texCoord': uvs})
    gpu.state.blend_set('ALPHA')
    shader.bind()
    shader.uniform_sampler('image', tex)
    batch.draw(shader)
    gpu.state.blend_set('NONE')

    # 当前位置箭头(纯色, 不能用贴图着色器)
    u, v = _to_px(mx, my)
    px = x0 + u
    py = y0 + (MAP_H - 1 - v)
    if x0 <= px <= x0 + MAP_W and y0 <= py <= y0 + MAP_H:
        yaw = cam.rotation_euler.z
        hx, hy = -math.sin(yaw), math.cos(yaw)          # 本地坐标系里的朝向
        sx, sy = hx, -hy                                # 画布 y 向下
        n = math.hypot(sx, sy) or 1.0
        sx, sy = sx / n, sy / n
        tri = ((px + sx * 11, py + sy * 11),
               (px - sy * 6 - sx * 5, py + sx * 6 - sy * 5),
               (px + sy * 6 - sx * 5, py - sx * 6 - sy * 5))
        try:
            sh2 = gpu.shader.from_builtin('2D_UNIFORM_COLOR')
            b2 = batch_for_shader(sh2, 'TRI_FAN', {'pos': tri})
            gpu.state.blend_set('ALPHA')
            sh2.bind()
            sh2.uniform_float('color', (1.0, 0.85, 0.1, 1.0))
            b2.draw(sh2)
            gpu.state.blend_set('NONE')
        except Exception:
            pass

    # 文字读数
    try:
        font = 0
        blf.size(font, 13)
        blf.color(font, 1.0, 0.95, 0.75, 1.0)
        blf.position(font, x0 + 6, y0 + MAP_H - 18, 0)
        blf.draw(font, '校区地图  +/-缩放  左键点图传送  M隐藏')
        blf.size(font, 12)
        blf.color(font, 0.85, 0.92, 1.0, 1.0)
        blf.position(font, x0 + 6, y0 + 6, 0)
        blf.draw(font, 'X %.0f m   Y %.0f m   图宽 %.0f m' % (mx, my, _state['span']))
    except Exception:
        pass


def register():
    if _state['handle'] is None:
        _state['handle'] = bpy.types.SpaceView3D.draw_handler_add(
            _draw, (), 'WINDOW', 'POST_PIXEL')
        print('[gdu_hud] 小地图 HUD 已挂载 (M 键隐藏/显示)')


def unregister():
    if _state['handle'] is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(_state['handle'], 'WINDOW')
        except Exception:
            pass
        _state['handle'] = None


def toggle():
    _state['visible'] = not _state['visible']
    return _state['visible']


if __name__ == '__main__':
    register()


# ------------------------------------------------------------------ 谷歌地图式交互
def zoom(delta):
    """delta=+1 放大(看得更细), -1 缩小"""
    sp = _state['SPANS']
    try:
        i = sp.index(_state['span'])
    except ValueError:
        i = 0
    _state['span'] = sp[max(0, min(len(sp) - 1, i + delta))]
    return _state['span']


def set_center(x, y):
    """把地图窗口中心定到某处(本地米)"""
    half = _state['span'] / 2.0
    _state['center'] = (max(MAP_X0 + half, min(MAP_X1 - half, x)),
                        max(MAP_Y0 + half, min(MAP_Y1 - half, y)))
    return _state['center']


def follow_camera():
    _state['center'] = None


def click_to_local(win_x, win_y):
    """把窗口坐标换算成本地米; 不在小地图上则返回 None"""
    r = _state['rect']
    if not r:
        return None
    rx, ry, rw, rh = r
    if not (rx <= win_x <= rx + rw and ry <= win_y <= ry + rh):
        return None
    u = (win_x - rx) / rw
    v = (win_y - ry) / rh          # v=0 在小地图下边
    span = _state['span']
    cc = _state['center']
    if cc is None:
        import bpy as _b
        cam = _b.context.scene.camera
        cc = (cam.location.x, cam.location.y) if cam else (0.0, 0.0)
    x = cc[0] - span / 2 + u * span
    y = cc[1] - span / 2 + (1.0 - v) * span
    return (x, y)
