# -*- coding: utf-8 -*-
"""
gdu_detail_admin.py — 校前区精模: 校行政办公楼 + 综合楼 + 会议中心(大讲堂) + **南门**

真实依据(规划图 PDF 矢量轮廓 + OSM + campus_layout §5):
  校行政办公楼 6F: 73x50m 带凹缺轮廓 (BGGJ-1), 浅灰白石材
  综合楼 6F: 73x43m + 南向连廊 (JXGJ-1)
  会议中心(大讲堂) 4F: 62x44m 南侧弧形体量 (BGGJ-2), 含报告厅
  南出入口(正校门) @ 门垛 x=188: "超大灰空间 + 超高立柱 + 正交网格顶棚,
        缓升大阶梯; 两侧有巨石校名" —— campus_layout §4.1 / §5

南门几何说明(实测推导, 非杜撰):
  · 校区南边界实测在 y≈-495(x 120~240 段), 大学城外环西路(24m 宽)紧贴其南侧;
  · DEM 在此处是一道东西向土垄(y≈-540 高 3.2m), 垄北即跌入环湖低地 ——
    所以正校门必然骑在土垄/边界上, 这与"校门广场位于最低端"吻合;
  · 因此南门平台取 y -534~-484、x 134~242(见 gdu_core_config.PLATFORMS),
    顶棚跨边界, 北侧以缓升大阶梯下到校内环湖低地。
  · 第一人称起步点在门外的校门广场 (184,-548), 不在门洞处(见交接文档 §5-26)。
"""
import bpy
import math

import gdu_core_config as cfg
from gdu_core_config import terrain_h
from gdu_core_meshlib import get_collection, clear_collection, extrude_polygon, BatchMesh
from gdu_mat_pbr import pbr_mat, glass_mat, paving_mat, set_emission, set_specular

COL = 'gdu_detail_admin'

# 规划 PDF 实测轮廓(本地坐标)
ADMIN_PTS = [
    (137.2, -358.4), (64.0, -358.4), (64.0, -377.1), (68.0, -377.1),
    (68.0, -389.5), (64.0, -389.5), (64.0, -408.1), (129.8, -408.1),
    (129.8, -400.4), (137.2, -400.4),
]
ZHONGHE_PTS = [
    (63.8, -274.7), (63.8, -317.5), (123.5, -317.5), (123.5, -357.4),
    (128.9, -357.4), (128.9, -317.5), (137.2, -317.5), (137.2, -274.7),
]
HALL_PTS = [
    (219.6, -400.3), (219.6, -368.6), (234.6, -368.6), (234.6, -357.2),
    (291.5, -357.2), (291.5, -361.0), (292.0, -368.0), (293.4, -374.8),
    (295.3, -379.0), (297.1, -383.1), (297.7, -387.4), (295.3, -393.2),
    (289.6, -395.7), (282.6, -396.6), (275.9, -399.1), (265.1, -401.9),
    (254.2, -399.9), (246.1, -395.2), (237.0, -393.2), (234.6, -393.2),
    (229.6, -392.9), (229.6, -400.3),
]


def _bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)


# 楼层条带窗体(每层一条暗色玻璃带) + 层间断热披水 + 竖梃
def _ribbon_windows(pts, z0, floor_h, floors, col, mat_glass, mat_mullion,
                   win_h=1.55, sill=1.05, prefix='x', mat_warm=None):

    def _seed(i, j):
        v = math.sin(i * 12.9898 + j * 78.233) * 43758.5453
        return v - math.floor(v)

    n = len(pts)
    area2 = 0.0                 # 2026-12-19 第十三轮: 外法线按绕向判(凹多边形质心法会反)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    ccw = area2 > 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx = x2 - x1
        dy = y2 - y1
        L = math.hypot(dx, dy)
        if L < 3.0:
            continue
        ux = dx / L
        uy = dy / L
        nx = -uy
        ny = ux
        if ccw:
            nx = -nx
            ny = -ny
        for f in range(floors):
            zb = z0 + floor_h * f + sill
            off = 0.18
            x0a, y0a = x1 + nx * off, y1 + ny * off
            x0b, y0b = x2 + nx * off, y2 + ny * off
            th = 0.07
            band_mat = mat_warm if (mat_warm and _seed(i, f) > 0.55) else mat_glass
            extrude_polygon('%s_band_%d_%d' % (prefix, i, f),
                            [(x0a - nx * th, y0a - ny * th),
                             (x0b - nx * th, y0b - ny * th),
                             (x0b + nx * th, y0b + ny * th),
                             (x0a + nx * th, y0a + ny * th)],
                            zb, zb + win_h, col, band_mat)
        # 竖梃(每 3.2m 一根)
        n_mul = max(1, int(L / 3.2))
        for k in range(1, n_mul):
            t = k / n_mul
            px = x1 + dx * t
            py = y1 + dy * t
            off = 0.16
            w = 0.16
            extrude_polygon('%s_mul_%d_%d' % (prefix, i, k),
                            [(px + nx * off - ux * w, py + ny * off - uy * w),
                             (px + nx * off + ux * w, py + ny * off + uy * w),
                             (px + nx * off - ux * w, py + ny * off - uy * w),
                             (px + nx * off - ux * w, py + ny * off - uy * w)],
                            z0 + 0.2, z0 + floor_h * floors - 0.2, col, mat_mullion)


def _seed(i, j):
    v = math.sin(i * 12.9898 + j * 78.233) * 43758.5453
    return v - math.floor(v)


# 屋顶女儿墙, 面向轮廓外侧
def _parapet(pts, z_top, z_up, col, mat, thick=0.5):
    n = len(pts)
    area2 = 0.0                 # 第十三轮: 按绕向判外
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    ccw = area2 > 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L, dx / L
        if ccw:
            nx, ny = -nx, -ny
        a = (x1 + nx * thick, y1 + ny * thick)
        b = (x2 + nx * thick, y2 + ny * thick)
        c = (x2 - nx * thick * 0.2, y2 - ny * thick * 0.2)
        d = (x1 - nx * thick * 0.2, y1 - ny * thick * 0.2)
        extrude_polygon('gdu_adm_parapet', [a, b, c, d], z_top, z_up, col, mat)


# 文字对象 → MESH; 找不到中文字体时安全跳过
def _text_obj(col, name, body, loc, size, mat, rot=(math.radians(90), 0.0, 0.0)):
    try:
        curve = bpy.data.curves.new(name, 'FONT')
        curve.body = body
        try:
            curve.font = bpy.data.fonts.load('C:\\Windows\\Fonts\\simhei.ttf')
        except Exception:
            pass
        curve.size = size
        curve.align_x = 'CENTER'
        curve.align_y = 'CENTER'
        curve.extrude = 0.14
        ob = bpy.data.objects.new(name, curve)
        col.objects.link(ob)
        ob.location = loc
        ob.rotation_euler = rot
        ob.data.materials.append(mat)
        bpy.ops.object.select_all(action='DESELECT')
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.convert(target='MESH')
        return ob
    except Exception as ex:
        print('[admin] text skipped:', ex)
        return None


# 正校门(南出入口): 超大灰空间 + 12.2m 正交网格顶棚 + 5 立柱 + 缓升大阶梯
def _build_south_gate(col, mats):
    cx, cy = (188.0, -509.0)
    z = 2.8
    XW, YD = (84.0, 36.0)
    x0, x1 = cx - XW / 2, cx + XW / 2
    y0, y1 = cy - YD / 2, cy + YD / 2
    H = 12.2
    z_roof = z + H

    # 顶棚主梁(Y 向): 8 根
    n_x = 8
    for i in range(n_x + 1):
        bx = x0 + XW * i / n_x
        extrude_polygon('gdu_gate_beamY%d' % i,
                        [(bx - 0.28, y0), (bx + 0.28, y0),
                         (bx + 0.28, y1), (bx - 0.28, y1)],
                        z_roof - 1.15, z_roof, col, mats['grid'])
    # 次梁(X 向): 6 根
    n_y = 6
    for j in range(n_y + 1):
        by = y0 + YD * j / n_y
        extrude_polygon('gdu_gate_beamX%d' % j,
                        [(x0, by - 0.24), (x1, by - 0.24),
                         (x1, by + 0.24), (x0, by + 0.24)],
                        z_roof - 0.85, z_roof, col, mats['grid'])
    # 屋面板
    extrude_polygon('gdu_gate_roofplate',
                    [(x0 - 0.9, y0 - 0.9), (x1 + 0.9, y0 - 0.9),
                     (x1 + 0.9, y1 + 0.9), (x0 - 0.9, y1 + 0.9)],
                    z_roof, z_roof + 0.34, col, mats['grid_dark'])
    # 顶棚四侧唇口
    e = 0.9
    fascia = [
        [(x0 - e, y0 - e), (x1 + e, y0 - e),
         (x1 + e, y0 - e + 0.25), (x0 - e, y0 - e + 0.25)],
        [(x0 - e, y1 + e - 0.25), (x1 + e, y1 + e - 0.25),
         (x1 + e, y1 + e), (x0 - e, y1 + e)],
        [(x0 - e, y0 - e), (x0 - e, y0 - e + 0.25),
         (x0 - e, y1 + e), (x0 - e, y1 + e)],
        [(x1 + e - 0.25, y0 - e), (x1 + e, y0 - e),
         (x1 + e, y1 + e), (x1 + e - 0.25, y1 + e)],
    ]
    for pts in fascia:
        extrude_polygon('gdu_gate_fascia', pts, z_roof - 0.45, z_roof + 0.34, col,
                        mats['grid_dark'])

    # 立柱 5 根(南北两侧各一排, 沿 x 均布)
    col_x = [x0 + 4.0 + (XW - 8.0) * i / 4.0 for i in range(5)]
    for bx in col_x:
        for by in (y0 + 3.2, y1 - 3.2):
            extrude_polygon('gdu_gate_col',
                            [(bx - 0.8, by - 0.8), (bx + 0.8, by - 0.8),
                             (bx + 0.8, by + 0.8), (bx - 0.8, by + 0.8)],
                            z - 0.4, z_roof - 0.85, col, mats['col'])
            extrude_polygon('gdu_gate_colbase',
                            [(bx - 1.5, by - 1.5), (bx + 1.5, by - 1.5),
                             (bx + 1.5, by + 1.5), (bx - 1.5, by + 1.5)],
                            z - 0.4, z + 0.35, col, mats['stone_dark'])
            cfg.add_collider(bx - 0.75, bx + 0.75, by - 0.75, by + 0.75,
                             z_roof, '南门立柱')

    # 门下硬地平台
    extrude_polygon('gdu_gate_deck',
                    [(x0 - 3.0, y0 - 5.0), (x1 + 3.0, y0 - 5.0),
                     (x1 + 3.0, y1 + 3.0), (x0 - 3.0, y1 + 3.0)],
                    z - 0.5, z + 0.14, col, mats['deck'])

    # 校前入口广场(2026-12-18): 旧版只有门下 90x44m 硬地, 起步点 (184,-548) 四周
    # 全是草地 —— 世界顶级校园的第一印象不能是草坪。这里沿地形逐条带铺装
    # (4m 网格, 每顶点贴 terrain_h + 0.07), 覆盖校门外南侧接驳区。
    pb = BatchMesh('gdu_gate_plaza')
    px0, px1 = x0 - 36.0, x1 + 36.0
    py0, py1 = y0 - 64.0, y0 - 4.0
    step = 4.0
    xs = [px0 + k * step for k in range(int(round((px1 - px0) / step)) + 1)]
    ys = [py0 + k * step for k in range(int(round((py1 - py0) / step)) + 1)]
    for j in range(len(ys) - 1):
        za = [terrain_h(x, ys[j]) + 0.07 for x in xs]
        zb = [terrain_h(x, ys[j + 1]) + 0.07 for x in xs]
        pb.add_band([(x, ys[j]) for x in xs], [(x, ys[j + 1]) for x in xs],
                    za, zb, mats['pave'], closed=False)
    pb.to_object(col, {v.name: v for v in mats.values() if v is not None})

    # 校内一侧缓升大阶梯(10 级)
    sx0, sx1 = x0 - 6.0, x1 + 6.0
    steps = 10
    ty0 = y1 + 2.0
    tread = 3.6
    for i in range(steps):
        o0 = ty0 + tread * i
        o1 = ty0 + tread * (i + 1)
        top = terrain_h((sx0 + sx1) / 2, o0) + 0.16
        extrude_polygon('gdu_gate_step%d' % i,
                        [(sx0, o0), (sx1, o0), (sx1, o1), (sx0, o1)],
                        top - 0.55, top, col, mats['stone'])

    # 两侧巨石校名(主门 + 副门)
    for si, (sx, sy, flip) in enumerate(((x0 - 6.0, cy + 1, 1),
                                         (x1 + 6.0, cy - 1, -1))):
        r = 3.6
        stone = [
            (sx - r * 0.95, sy - r * 0.42), (sx - r * 0.30, sy - r * 0.60),
            (sx + r * 0.55, sy - r * 0.46), (sx + r * 0.92, sy + r * 0.16),
            (sx + r * 0.34, sy + r * 0.58), (sx - r * 0.62, sy + r * 0.52),
        ]
        extrude_polygon('gdu_gate_stele%d' % si, stone, z - 0.6, z + 1.85, col,
                        mats['stone'])
        _text_obj(col, 'gdu_gate_stele_txt%d' % si, '广东工业大学',
                  (sx, sy - r * 0.62, z + 1.05), 1.15, mats['gold'])
        cfg.add_collider(min(p[0] for p in stone), max(p[0] for p in stone),
                         min(p[1] for p in stone), max(p[1] for p in stone),
                         z + 1.85, '校名石')

    # 两座门卫房(门洞两侧)
    for gx in (x0 + 10.0, x1 - 10.0):
        gyy = y1 - 1.0
        extrude_polygon('gdu_gate_room',
                        [(gx - 3.2, gyy - 2.6), (gx + 3.2, gyy - 2.6),
                         (gx + 3.2, gyy + 2.6), (gx - 3.2, gyy + 2.6)],
                        z - 0.4, z + 3.5, col, mats['stone'])
        extrude_polygon('gdu_gate_room_canopy',
                        [(gx - 3.8, gyy - 3.2), (gx + 3.8, gyy - 3.2),
                         (gx + 3.8, gyy + 3.2), (gx - 3.8, gyy + 3.2)],
                        z + 3.5, z + 3.9, col, mats['stone_dark'])
        extrude_polygon('gdu_gate_room_win',
                        [(gx - 2.4, gyy - 2.62), (gx + 2.4, gyy - 2.62),
                         (gx + 2.4, gyy - 2.56), (gx - 2.4, gyy - 2.56)],
                        z + 1.0, z + 2.6, col, mats['glass_warm'])
        cfg.add_collider(gx - 3.2, gx + 3.2, gyy - 2.6, gyy + 2.6,
                         z + 3.9, '南门门卫房')

    # 顶棚上的校名字
    _text_obj(col, 'gdu_gate_sign', '广东工业大学',
              (cx, y0 - 1.02, z_roof - 1.9), 2.6, mats['gold'])

    print('[gdu_detail_admin] 南门: 顶棚 %.0fx%.0fm 高%.1fm, 立柱 %d 根'
          % (XW, YD, H, len(col_x) * 2))


def build():
    col = get_collection(COL)
    clear_collection(COL)

    mat_stone = pbr_mat('gdu_adm_stone', (0.72, 0.70, 0.65, 1), rough=0.62,
                        noise_scale=5.0, noise_rough=0.08)
    mat_stone_dark = pbr_mat('gdu_adm_stone_dark', (0.52, 0.50, 0.46, 1), rough=0.7)
    mat_glass = glass_mat('gdu_adm_glass', (0.06, 0.09, 0.11, 1), rough=0.18)
    set_specular(mat_glass.node_tree.nodes['Principled BSDF'], 0.3)
    mat_glass_warm = glass_mat('gdu_adm_glass_warm', (0.50, 0.30, 0.13, 1), rough=0.28)
    _bw = mat_glass_warm.node_tree.nodes['Principled BSDF']
    set_emission(_bw, (1.0, 0.56, 0.24, 1), 3.2)
    mat_mullion = pbr_mat('gdu_adm_mullion', (0.30, 0.30, 0.32, 1), rough=0.45, metal=0.6)
    mat_hall = pbr_mat('gdu_hall_wall', (0.66, 0.60, 0.52, 1), rough=0.65, noise_scale=5.0)
    mat_roof = pbr_mat('gdu_adm_roof', (0.38, 0.38, 0.38, 1), rough=0.85)

    # ── 校行政办公楼(6F) ──────────────────────────────────────────
    admin_cx, admin_cy = 100.6, -383.25
    z0 = terrain_h(admin_cx, admin_cy) - 0.6
    fh = 3.7
    floors = 6
    body_h = fh * floors
    extrude_polygon('gdu_adm_body', ADMIN_PTS, z0, z0 + body_h, col, mat_stone)
    _ribbon_windows(ADMIN_PTS, z0, fh, floors, col, mat_glass, mat_mullion,
                    win_h=1.7, sill=1.0, prefix='gdu_adm', mat_warm=mat_glass_warm)
    _parapet(ADMIN_PTS, z0 + body_h, z0 + body_h + 1.2, col, mat_stone_dark)

    # 主入口(凹缺侧, 朝北): 三跑大台阶(分设左右, 中央为无障碍坡道)
    ent_x0, ent_x1 = 86.0, 116.0
    ent_y = -408.1
    extrude_polygon('gdu_adm_portal',
                    [(ent_x0, ent_y - 0.2), (ent_x1, ent_y - 0.2),
                     (ent_x1, ent_y + 3.2), (ent_x0, ent_y + 3.2)],
                    z0, z0 + 8.6, col, mat_glass)
    extrude_polygon('gdu_adm_canopy',
                    [(ent_x0 - 1.5, ent_y - 4.2), (ent_x1 + 1.5, ent_y - 4.2),
                     (ent_x1 + 1.5, ent_y + 0.4), (ent_x0 - 1.5, ent_y + 0.4)],
                    z0 + 4.6, z0 + 5.2, col, mat_stone_dark)
    for dx in (ent_x0 + 1.0, ent_x1 - 1.4):
        extrude_polygon('gdu_adm_col',
                        [(dx, ent_y - 3.8), (dx + 0.55, ent_y - 3.8),
                         (dx + 0.55, ent_y - 3.3), (dx, ent_y - 3.3)],
                        z0, z0 + 4.7, col, mat_stone_dark)
    for i in range(4):
        extrude_polygon('gdu_adm_stepL%d' % i,
                        [(ent_x0 - 2, ent_y - 4.6 - i * 0.9),
                         (ent_x0 + 4.5, ent_y - 4.6 - i * 0.9),
                         (ent_x0 + 4.5, ent_y - 3.7 - i * 0.9),
                         (ent_x0 - 2, ent_y - 3.7 - i * 0.9)],
                        z0 - 0.35 - i * 0.32, z0 - i * 0.32, col, mat_stone)
        extrude_polygon('gdu_adm_stepR%d' % i,
                        [(ent_x1 - 4.5, ent_y - 4.6 - i * 0.9),
                         (ent_x1 + 2, ent_y - 4.6 - i * 0.9),
                         (ent_x1 + 2, ent_y - 3.7 - i * 0.9),
                         (ent_x1 - 4.5, ent_y - 3.7 - i * 0.9)],
                        z0 - 0.35 - i * 0.32, z0 - i * 0.32, col, mat_stone)
    # 中央无障碍坡道(1:12)
    for i in range(7):
        o0 = ent_y - 1.6 - 2.8 * (i + 1) / 7.0
        o1 = ent_y - 1.6 - 2.8 * i / 7.0
        extrude_polygon('gdu_adm_ramp%d' % i,
                        [(ent_x0 + 5.0, o0), (ent_x1 - 5.0, o0),
                         (ent_x1 - 5.0, o1), (ent_x0 + 5.0, o1)],
                        z0 - 0.35 - (i + 1) * 0.25, z0 - i * 0.25, col, mat_stone)
        extrude_polygon('gdu_adm_rampwall%d' % i,
                        [(ent_x0 + 5.0, o0 - 0.35), (ent_x0 + 5.0, o0),
                         (ent_x0 + 5.0, o1), (ent_x0 + 5.0, o1 - 0.35)],
                        z0 - 0.35 - (i + 1) * 0.25, z0 - i * 0.25 + 0.12, col,
                        mat_stone_dark)

    # 屋顶电梯机房 + 旗杆
    extrude_polygon('gdu_adm_roofbox',
                    [(96, -372), (118, -372), (118, -388), (96, -388)],
                    z0 + body_h + 1.2, z0 + body_h + 4.6, col, mat_roof)
    try:
        bpy.ops.mesh.primitive_cylinder_add(radius=0.09, depth=9.0,
                                            location=(107, -370, z0 + body_h + 5.5))
        pole = bpy.context.active_object
        pole.name = 'gdu_adm_flagpole'
        for c in pole.users_collection:
            c.objects.unlink(pole)
        col.objects.link(pole)
    except Exception:
        pass

    # ── 综合楼(6F) ────────────────────────────────────────────────
    zh_cx, zh_cy = 100.5, -296.1
    z1 = terrain_h(zh_cx, zh_cy) - 0.6
    zh_h = 22.2
    extrude_polygon('gdu_zh_body', ZHONGHE_PTS, z1, z1 + zh_h, col, mat_stone)
    _ribbon_windows(ZHONGHE_PTS, z1, 3.7, 6, col, mat_glass, mat_mullion,
                    win_h=1.7, sill=1.0, prefix='gdu_zh', mat_warm=mat_glass_warm)
    _parapet(ZHONGHE_PTS, z1 + zh_h, z1 + zh_h + 1.2, col, mat_stone_dark)

    # ── 会议中心 / 大讲堂(4F) ──────────────────────────────────────
    hall_cx, hall_cy = 258.65, -379.55
    z2 = terrain_h(hall_cx, hall_cy) - 0.6
    hall_h = 18.0
    extrude_polygon('gdu_hall_body', HALL_PTS, z2, z2 + hall_h, col, mat_hall)

    # 北立面整面玻璃(4.5F)
    _ribbon_windows([(219.6, -368.6), (234.6, -368.6),
                     (234.6, -357.2), (291.5, -357.2)],
                    z2, 4.5, 4, col, mat_glass, mat_mullion,
                    win_h=2.2, sill=1.2, prefix='gdu_halln', mat_warm=mat_glass_warm)

    # 立面竖梃(每 2.8m 一根)
    n_pts = len(HALL_PTS)
    for i in range(n_pts):
        x1, y1 = HALL_PTS[i]
        x2, y2 = HALL_PTS[(i + 1) % n_pts]
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 2.5:
            continue
        n_fin = max(1, int(L / 2.8))
        for k in range(n_fin):
            t = (k + 0.5) / n_fin
            px = x1 + (x2 - x1) * t
            py = y1 + (y2 - y1) * t
            extrude_polygon('gdu_hall_fin',
                            [(px - 0.22, py - 0.22), (px + 0.22, py - 0.22),
                             (px + 0.22, py + 0.22), (px - 0.22, py + 0.22)],
                            z2 + 0.3, z2 + hall_h + 0.3, col, mat_stone_dark)
    _parapet(HALL_PTS, z2 + hall_h, z2 + hall_h + 1.1, col, mat_hall)

    # 大讲堂入口雨棚(矩形轮廓 + 弧形贴面)
    for pts in (((246, -357.2), (272, -357.2), (272, -351.5), (246, -351.5)),
                ((276.5, -358.4), (288.0, -362.0), (291.0, -371.5),
                 (276.5, -358.4), (276.5, -351.5))):
        if len(pts) < 3:
            continue
        extrude_polygon('gdu_hall_canopy', pts,
                        z2 + 5.0, z2 + 5.6, col, mat_stone_dark)

    # ── 南门(正校门)材质 ──────────────────────────────────────────
    gmats = {
        'grid': pbr_mat('gdu_gate_grid', cfg.COLOR_CANOPY_GRID, rough=0.55, metal=0.25),
        'grid_dark': pbr_mat('gdu_gate_grid_dark', (0.44, 0.44, 0.43, 1), rough=0.62),
        'col': pbr_mat('gdu_gate_col', (0.74, 0.73, 0.70, 1), rough=0.60,
                       noise_scale=6.0, noise_rough=0.06),
        'stone': pbr_mat('gdu_gate_stone', cfg.COLOR_STONE_STELE, rough=0.85,
                         noise_scale=3.0, noise_rough=0.12),
        'stone_dark': pbr_mat('gdu_gate_stone_dark', (0.40, 0.38, 0.35, 1), rough=0.8),
        'deck': pbr_mat('gdu_gate_deck', (0.56, 0.55, 0.51, 1), rough=0.86,
                        noise_scale=8.0),
        'gold': pbr_mat('gdu_gate_gold', (0.82, 0.60, 0.22, 1), rough=0.3, metal=1.0),
        'glass_warm': mat_glass_warm,
        # 2026-12-18: 校前广场砖铺装(世界坐标砖纹, 兼作南门到达面)
        'pave': paving_mat('gdu_gate_paving', (0.54, 0.52, 0.47, 1),
                           (0.47, 0.45, 0.40, 1), scale=0.55, rough=0.86),
    }
    _build_south_gate(col, gmats)

    print('[gdu_detail_admin] built: admin6F + zonghe 6F + hall 4F + 南门, z0=%.1f' % z0)
