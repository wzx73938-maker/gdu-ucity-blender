# -*- coding: utf-8 -*-
"""
gdu_detail_library.py — 图书馆「工大魔方」精模
真实依据: 83x81m 正方形体量, 8F(规划UNTSGJ-1), 褐色, "凹凸"别致外墙(学生称工大魔方),
坐西朝东, 正门上方金色毛体"图书馆"题字, 倚湖而立建于园林山坡, 网易全国最美图书馆第三。
坐标: 原点=图书馆广场(图书馆中心)。立面凹凸=伪随机凸凹窗格(魔方质感)。
"""
import bpy, math
from gdu_core_config import terrain_h
from gdu_core_meshlib import (get_collection, clear_collection, extrude_polygon,
                              flat_poly, link_only)
from gdu_mat_pbr import pbr_mat, glass_mat, paving_mat, set_emission

COL = 'gdu_detail_library'
# 足迹(简化为方形, 与 OSM 实测 83x81m 一致)
HALF_X, HALF_Y = 41.5, 40.5
CX, CY = 1.0, 2.5                     # 体量中心(原点在广场, 体量中心略偏西)
FLOOR_H = 3.6                          # 层高(米)
N_FLOORS = 8
PLINTH_H = 2.2                         # 台基层(园林山坡上)
BODY_H = FLOOR_H * N_FLOORS            # 28.8
PARAPET_H = 1.3


def _seeded(i, j, k=0):
    """确定性伪随机 [0,1)"""
    v = math.sin(i * 12.9898 + j * 78.233 + k * 37.719) * 43758.5453
    return v - math.floor(v)


def build():
    col = get_collection(COL)
    clear_collection(COL)

    # ---------- 材质 ----------
    mat_brown = pbr_mat('gdu_lib_brown', (0.30, 0.13, 0.08, 1), rough=0.62,
                        noise_scale=6.0, noise_rough=0.10)          # 褐色面砖
    mat_brown_dark = pbr_mat('gdu_lib_brown_dark', (0.20, 0.08, 0.05, 1), rough=0.7)
    mat_glass = glass_mat('gdu_lib_glass', (0.04, 0.07, 0.09, 1), rough=0.10)
    mat_glass_lit = glass_mat('gdu_lib_glass_warm', (0.55, 0.32, 0.12, 1), rough=0.3)
    # 黄昏亮窗(暖光)
    _b = mat_glass_lit.node_tree.nodes['Principled BSDF']
    set_emission(_b, (1.0, 0.55, 0.22, 1), 2.2)
    mat_plinth = pbr_mat('gdu_lib_plinth', (0.42, 0.34, 0.26, 1), rough=0.8,
                         noise_scale=4.0)
    mat_gold = pbr_mat('gdu_lib_gold', (0.85, 0.62, 0.22, 1), rough=0.28, metal=1.0)
    # 2026-12-20 第十九轮: scale 0.22 → 0.72 (4.5m 巨砖 → 1.4m 广场砖),
    # 基色略压暗加暖, 不再一片惨白大格
    mat_pave = paving_mat('gdu_lib_paving', (0.50, 0.47, 0.42, 1), (0.43, 0.40, 0.36, 1),
                          scale=0.72)
    mat_concrete = pbr_mat('gdu_lib_concrete', (0.62, 0.58, 0.52, 1), rough=0.75)

    z0 = terrain_h(CX, CY) - 0.8                 # 埋入地面防悬空
    z_plinth = z0 + PLINTH_H                     # 台基顶 = ±0.000 层
    z_body = z_plinth + BODY_H
    z_roof = z_body + PARAPET_H

    # ---------- 台基(园林山坡上的基座) ----------
    ex = HALF_X + 3.0
    ey = HALF_Y + 3.0
    extrude_polygon('gdu_lib_plinth',
                    [(CX - ex, CY - ey), (CX + ex, CY - ey),
                     (CX + ex, CY + ey), (CX - ex, CY + ey)],
                    z0, z_plinth, col, mat_plinth)

    # ---------- 主体(魔方核心) ----------
    extrude_polygon('gdu_lib_body',
                    [(CX - HALF_X, CY - HALF_Y), (CX + HALF_X, CY - HALF_Y),
                     (CX + HALF_X, CY + HALF_Y), (CX - HALF_X, CY + HALF_Y)],
                    z_plinth, z_body, col, mat_brown)

    # ---------- 魔方立面: 凹凸窗格阵列 ----------
    # 四个立面: 每面 cols 列 x N_FLOORS 层; 深度伪随机 {凸0.55 / 平0.15 / 凹-0.35}
    def facade_grid(face):
        """face: 'N','S','E','W' -> (起点, 切向增量, 法向外向)"""
        if face == 'S':   # 南: y=-HALF_Y, 切向+x, 法向-y
            return (CX - HALF_X, CY - HALF_Y), (1, 0), (0, -1), HALF_X * 2
        if face == 'N':
            return (CX - HALF_X, CY + HALF_Y), (1, 0), (0, 1), HALF_X * 2
        if face == 'W':
            return (CX - HALF_X, CY - HALF_Y), (0, 1), (-1, 0), HALF_Y * 2
        return (CX + HALF_X, CY - HALF_Y), (0, 1), (1, 0), HALF_Y * 2

    CELL_W = 5.6          # 窗格宽
    WIN_W, WIN_H = 3.6, 2.15
    for fi, face in enumerate(('S', 'N', 'W', 'E')):
        (sx, sy), (tx, ty), (nx, ny), length = facade_grid(face)
        n_cols = int(length / CELL_W)
        margin = (length - n_cols * CELL_W) / 2
        for r in range(N_FLOORS):
            zc = z_plinth + FLOOR_H * r + FLOOR_H * 0.52     # 窗中心
            for c in range(n_cols):
                off = margin + CELL_W * c + CELL_W * 0.5
                px = sx + tx * off
                py = sy + ty * off
                rv = _seeded(c, r, fi)
                if rv < 0.36:
                    depth = 0.85      # 强凸面板(魔方块)
                elif rv < 0.72:
                    depth = 0.18      # 平齐
                else:
                    depth = -0.48     # 凹入
                # 凸凹面板(褐色, 深浅双色交替)
                if abs(depth) > 0.2:
                    half = CELL_W * 0.48
                    pmat = mat_brown if (c + r) % 2 == 0 else mat_brown_dark
                    if tx:   # 南北面
                        x0, x1 = px - half, px + half
                        y0, y1 = (py + min(depth, 0), py + max(depth, 0))
                        if ny < 0:
                            y0, y1 = py + min(depth, 0), py + max(depth, 0)
                        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
                    else:
                        y0, y1 = py - half, py + half
                        x0, x1 = (px + min(depth, 0), px + max(depth, 0))
                        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
                    extrude_polygon('gdu_lib_panel_%s%d%d' % (face, r, c),
                                    pts, zc - WIN_H * 0.78, zc + WIN_H * 0.78,
                                    col, pmat)
                # 玻璃窗(嵌在面板深度基准内)
                gd = 0.02 if depth > 0.2 else (depth + 0.1)
                half = WIN_W * 0.5
                if tx:
                    x0, x1 = px - half, px + half
                    y0 = py + gd
                    y1 = y0 + (0.05 * (1 if ny > 0 else -1))
                    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
                    zlo, zhi = zc - WIN_H / 2, zc + WIN_H / 2
                else:
                    y0, y1 = py - half, py + half
                    x0 = px + gd
                    x1 = x0 + (0.05 * (1 if nx > 0 else -1))
                    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
                    zlo, zhi = zc - WIN_H / 2, zc + WIN_H / 2
                wmat = mat_glass_lit if _seeded(c, r, fi + 9) > 0.52 else mat_glass
                extrude_polygon('gdu_lib_win_%s%d%d' % (face, r, c),
                                pts, zlo, zhi, col, wmat)

    # ---------- 东立面主入口(正门) ----------
    # 三层高门洞 + 雨棚 + 金色"图书馆"题字
    ez = CY + 0.0            # 入口居中略偏南(看湖景)
    ex0 = CX + HALF_X
    portal_w = 16.0
    extrude_polygon('gdu_lib_portal_back',
                    [(ex0 - 0.3, ez - portal_w / 2), (ex0 + 1.6, ez - portal_w / 2),
                     (ex0 + 1.6, ez + portal_w / 2), (ex0 - 0.3, ez + portal_w / 2)],
                    z_plinth, z_plinth + 11.5, col, mat_glass)          # 门洞玻璃幕墙
    extrude_polygon('gdu_lib_canopy',
                    [(ex0, ez - portal_w / 2 - 1.5), (ex0 + 5.2, ez - portal_w / 2 - 1.5),
                     (ex0 + 5.2, ez + portal_w / 2 + 1.5), (ex0, ez + portal_w / 2 + 1.5)],
                    z_plinth + 5.4, z_plinth + 6.1, col, mat_brown_dark)   # 雨棚
    # 雨棚支撑柱
    for dy in (-portal_w / 2 + 1.2, portal_w / 2 - 1.2):
        extrude_polygon('gdu_lib_col',
                        [(ex0 + 4.4, ez + dy - 0.25), (ex0 + 4.9, ez + dy - 0.25),
                         (ex0 + 4.9, ez + dy + 0.25), (ex0 + 4.4, ez + dy + 0.25)],
                        z_plinth, z_plinth + 5.5, col, mat_brown_dark)

    # 金色"图书馆"题字(正门上方)
    try:
        curve = bpy.data.curves.new('gdu_lib_sign', 'FONT')
        curve.body = '图书馆'
        try:
            curve.font = bpy.data.fonts.load(r'C:\Windows\Fonts\simhei.ttf')
        except Exception:
            pass
        curve.size = 3.2
        curve.align_x = 'CENTER'
        curve.extrude = 0.12
        sign = bpy.data.objects.new('gdu_lib_sign', curve)
        col.objects.link(sign)
        sign.location = (ex0 + 1.75, ez, z_plinth + 12.8)
        sign.rotation_euler = (math.radians(90), 0, math.radians(90))
        sign.data.materials.append(mat_gold)
        # 转网格固化字体(不依赖系统字体文件)
        bpy.ops.object.select_all(action='DESELECT')
        sign.select_set(True)
        bpy.context.view_layer.objects.active = sign
        bpy.ops.object.convert(target='MESH')
    except Exception as ex:
        print('[library] sign skipped:', ex)

    # ---------- 大台阶(东侧下广场, 园林山坡) ----------
    steps_n = 7
    for i in range(steps_n):
        zz = z_plinth - (i + 1) * (PLINTH_H / steps_n)
        d1 = 5.2 + (i + 1) * 1.15
        extrude_polygon('gdu_lib_step%d' % i,
                        [(ex0 - 20, ez - 24), (ex0 + d1, ez - 24),
                         (ex0 + d1, ez + 24), (ex0 - 20, ez + 24)],
                        zz - 0.35, zz, col, mat_concrete)

    # ---------- 广场铺装(原点, 图书馆广场) ----------
    plaza_z = z0 + 0.25
    flat_poly('gdu_lib_plaza',
              [(ex0 - 6, -72), (ex0 + 78, -72), (ex0 + 78, 62), (ex0 - 6, 62)],
              plaza_z, col, mat_pave)

    # 广场挡土裙墙: DEM 向东侧下坡, 原铺装板边缘悬空露底(从坡下仰视可见)。
    # 沿广场四边下切到最低地形以下, 形成台地挡墙。
    _px0, _px1, _py0, _py1 = ex0 - 6, ex0 + 78, -72, 62
    _edges = (((_px0, _py0), (_px1, _py0)), ((_px1, _py0), (_px1, _py1)),
              ((_px1, _py1), (_px0, _py1)), ((_px0, _py1), (_px0, _py0)))
    for (ax, ay), (bx, by) in _edges:
        bx0, by0 = min(ax, bx), min(ay, by)
        bx1, by1 = max(ax, bx), max(ay, by)
        if abs(bx - ax) < 1e-6:
            bx0 -= 0.4; bx1 += 0.4
        else:
            by0 -= 0.4; by1 += 0.4
        zb = min(terrain_h(bx0, by0), terrain_h(bx1, by0),
                 terrain_h(bx0, by1), terrain_h(bx1, by1)) - 1.2
        if zb < plaza_z - 0.2:
            extrude_polygon('gdu_lib_plaza_skirt',
                            [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)],
                            zb, plaza_z, col, mat_plinth)

    # ---------- 屋顶: 女儿墙 + 机房层 ----------
    pw = 0.45
    for (x0, y0, x1, y1) in [
        (CX - HALF_X, CY - HALF_Y, CX + HALF_X, CY - HALF_Y + pw),
        (CX - HALF_X, CY + HALF_Y - pw, CX + HALF_X, CY + HALF_Y),
        (CX - HALF_X, CY - HALF_Y, CX - HALF_X + pw, CY + HALF_Y),
        (CX + HALF_X - pw, CY - HALF_Y, CX + HALF_X, CY + HALF_Y),
    ]:
        extrude_polygon('gdu_lib_parapet', [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
                        z_body, z_roof, col, mat_brown_dark)
    # 机房层(退台)
    extrude_polygon('gdu_lib_roofbox',
                    [(CX - 13, CY - 11), (CX + 13, CY - 11),
                     (CX + 13, CY + 11), (CX - 13, CY + 11)],
                    z_roof, z_roof + 3.6, col, mat_plinth)

    print('[gdu_detail_library] built: body %.1fm^2, %d floors, z0=%.1f'
          % (HALF_X * HALF_Y * 4, N_FLOORS, z0))
