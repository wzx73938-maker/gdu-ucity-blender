# -*- coding: utf-8 -*-
"""
gdu_detail_zones.py — 类型化立面批处理(阶段3+4 建筑)
按建筑类型生成质量立面(单对象/栋, 性能友好):
  teaching 教学/实验/学院楼: 横向带窗 + 竖向遮阳肋 + 浅灰绿
  dorm     宿舍/公寓: 首层架空(规划实证) + 窗格 + 分区彩色
  canteen  饭堂/服务: 大玻璃 + 檐口
  sports   体育馆类: 大跨体量 + 高侧窗 + 弧形屋面
  generic  其他: 带窗+檐口
覆盖范围: 足迹>=350㎡ 或 命名建筑(精模/占位除外)。
"""
import math
import os
import hashlib
import bpy
from gdu_core_config import (load_scene_data, terrain_h, DETAILED_BUILDINGS,
                             valid_building, base_z, ENTRANCES, ZONE_MIN_AREA)
from gdu_core_meshlib import get_collection, clear_collection, BatchMesh
from gdu_mat_pbr import pbr_mat, glass_mat, set_emission, set_specular

COL = 'gdu_detail_zones'


def _mat_set():
    """共享材质池"""
    mats = {}
    mats['wall_teach'] = pbr_mat('gdu_z_wall_teach', (0.62, 0.66, 0.58, 1), rough=0.68,
                                 noise_scale=5.0, noise_rough=0.07)
    mats['wall_teach2'] = pbr_mat('gdu_z_wall_teach2', (0.70, 0.70, 0.64, 1), rough=0.66)
    mats['wall_lab'] = pbr_mat('gdu_z_wall_lab', (0.81, 0.81, 0.79, 1), rough=0.62,
                               noise_scale=5.0, noise_rough=0.06)
    mats['wall_dorm_a'] = pbr_mat('gdu_z_wall_dorm_a', (0.68, 0.40, 0.33, 1), rough=0.7)
    mats['wall_dorm_b'] = pbr_mat('gdu_z_wall_dorm_b', (0.74, 0.52, 0.36, 1), rough=0.7)
    mats['wall_dorm_c'] = pbr_mat('gdu_z_wall_dorm_c', (0.52, 0.56, 0.64, 1), rough=0.7)
    mats['wall_dorm_d'] = pbr_mat('gdu_z_wall_dorm_d', (0.66, 0.62, 0.55, 1), rough=0.7)
    mats['wall_canteen'] = pbr_mat('gdu_z_wall_canteen', (0.72, 0.64, 0.50, 1), rough=0.68)
    mats['wall_activity'] = pbr_mat('gdu_z_wall_activity', (0.52, 0.21, 0.15, 1), rough=0.68,
                                    noise_scale=5.0, noise_rough=0.07)   # 文化活动中心: 红砖色
    mats['wall_sports'] = pbr_mat('gdu_z_wall_sports', (0.66, 0.68, 0.72, 1), rough=0.55,
                                  noise_scale=4.0)
    mats['wall_gen'] = pbr_mat('gdu_z_wall_gen', (0.66, 0.64, 0.60, 1), rough=0.68)
    # 真实校园外立面是混色, 全部同一个米白会显得很"假" —— 按位置哈希分 5 种
    # 2026-12-20 第十九轮: 旧 5 色全部是米白近色(全景一片奶油色); 拉开为
    # 象牙白 / 冷灰 / 暖沙 / 陶土 / 灰褐, 与真实校园混色立面一致
    # 第20轮: 广工楼群以白/浅灰为主, 穿插浅米与红砖(旧版陶土/灰褐偏深像土屋)
    for _i, _c in enumerate(((0.82, 0.81, 0.78), (0.72, 0.74, 0.75), (0.80, 0.73, 0.62),
                             (0.62, 0.33, 0.27), (0.76, 0.75, 0.71))):
        mats['wall_gen%d' % _i] = pbr_mat('gdu_z_wall_gen%d' % _i, _c + (1,), rough=0.68)
    for _i, _c in enumerate(((0.82, 0.82, 0.80), (0.73, 0.75, 0.76), (0.85, 0.83, 0.78))):
        mats['wall_teach%d' % _i] = pbr_mat('gdu_z_wall_teach%d' % _i, _c + (1,), rough=0.66)
    mats['balcony'] = pbr_mat('gdu_z_balcony', (0.70, 0.69, 0.66, 1), rough=0.72)
    mats['trim'] = pbr_mat('gdu_z_trim', (0.42, 0.41, 0.38, 1), rough=0.6, metal=0.25)
    mats['roof'] = pbr_mat('gdu_z_roof', (0.36, 0.36, 0.37, 1), rough=0.85)
    mats['glass'] = glass_mat('gdu_z_glass', (0.09, 0.15, 0.20, 1), rough=0.09)
    set_specular(mats['glass'].node_tree.nodes['Principled BSDF'], 0.78)
    gw = glass_mat('gdu_z_glass_warm', (0.52, 0.31, 0.12, 1), rough=0.30)
    set_emission(gw.node_tree.nodes['Principled BSDF'], (1.0, 0.60, 0.28, 1), 1.5)
    mats['glass_warm'] = gw
    mats['dark'] = pbr_mat('gdu_z_dark', (0.16, 0.15, 0.14, 1), rough=0.8)
    # ---- 阶段6 立面深化材质 ----
    mats['plinth'] = pbr_mat('gdu_z_plinth', (0.44, 0.42, 0.38, 1), rough=0.78,
                             noise_scale=5.0, noise_rough=0.07)   # 首层石材基座
    mats['cap'] = pbr_mat('gdu_z_cap', (0.78, 0.77, 0.73, 1), rough=0.6)  # 压顶
    mats['metal'] = pbr_mat('gdu_z_metal', (0.56, 0.57, 0.59, 1), rough=0.42,
                            metal=0.5)                            # 空调机组/水箱/连廊柱
    # 2026-12-18: 入口匾额(深色背板; 文字改由 data/signs 贴图字提供, 原 sign_gold 立体字退出)
    mats['sign_board'] = pbr_mat('gdu_z_sign_board', (0.13, 0.11, 0.10, 1), rough=0.55)
    return mats


def _seed(i, j, k=0):
    v = math.sin(i * 12.9898 + j * 78.233 + k * 37.719) * 43758.5453
    return v - math.floor(v)


def _edges(pts):
    """多边形各边(起点,终点,外法线,长度)

    2026-12-19 第十三轮: 外法线改按多边形绕向(带符号面积)判定 —— 旧版「边中点指向
    顶点质心」判外, 对凹多边形(内院/凹口)会把朝院子的边判反: 全校 342 栋里 134 栋
    至少有 1 条边法线反了(129 栋类型化楼), 窗带/竖肋/空调被画进墙体内侧, 朝院子的
    那面变成十几米长的空白墙(教学区 6F 长板楼内院墙实测)。
    单连通多边形: 逆时针(signed area>0)时左法线 (-dy,dx) 指向内, 取反即外法线。
    """
    n = len(pts)
    area2 = 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    ccw = area2 > 0.0
    out = []
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L < 1.0:
            continue
        nx, ny = -dy / L, dx / L
        if ccw:
            nx, ny = -nx, -ny
        out.append(((x1, y1), (x2, y2), (nx, ny), L))
    return out


def _band_windows(b, pts, z0, fh, floors, mats, wall, win_h=1.6, sill=1.0,
                  warm_seed=0, fin_step=4.0):
    """横向带窗 + 竖肋"""
    for ei, ((x1, y1), (x2, y2), (nx, ny), L) in enumerate(_edges(pts)):
        if L < 3.0:
            continue
        ux, uy = (x2 - x1) / L, (y2 - y1) / L
        off = 0.16
        th = 0.06
        for f in range(floors):
            zb = z0 + fh * f + sill
            # 暖窗比例从 45% 降到 28%: 黄昏亮窗是点缀, 铺满整面会曝成一片白
            wmat = mats['glass_warm'] if _seed(ei + warm_seed, f) > 0.72 else mats['glass']

            def _band(o, t2):
                ax, ay = x1 + nx * o, y1 + ny * o
                bx, by = x2 + nx * o, y2 + ny * o
                return [(ax - nx * t2, ay - ny * t2), (bx - nx * t2, by - ny * t2),
                        (bx + nx * t2, by + ny * t2), (ax + nx * t2, ay + ny * t2)]

            # ① 深色窗洞(略大、内凹) —— 只有玻璃没有洞, 立面就会变成一条条"刷漆"
            b.add_prism(_band(0.10, 0.075), zb - 0.14, zb + win_h + 0.14, mats['dark'])
            # ② 玻璃(略外移、略小)
            b.add_prism(_band(0.16, 0.055), zb, zb + win_h, wmat)
            # ③ 出挑窗台(浅色薄板, 接光形成水平线脚)
            b.add_prism(_band(0.26, 0.11), zb - 0.19, zb - 0.05, mats['cap'])
            # ④ 竖梃分格(玻璃前 0.19) + 中横档: 长条玻璃不再是整条"色带"
            n_mul = max(1, int(L / 2.8))
            for k in range(1, n_mul):
                t = k / n_mul
                px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
                wm = 0.06
                b.add_prism([(px + nx * 0.19 - ux * wm, py + ny * 0.19 - uy * wm),
                             (px + nx * 0.19 + ux * wm, py + ny * 0.19 + uy * wm),
                             (px - nx * 0.08 + ux * wm, py - ny * 0.08 + uy * wm),
                             (px - nx * 0.08 - ux * wm, py - ny * 0.08 - uy * wm)],
                            zb, zb + win_h, mats['dark'])
            b.add_prism(_band(0.19, 0.035), zb + win_h * 0.48, zb + win_h * 0.55,
                        mats['dark'])
        # 竖肋
        n_fin = max(1, int(L / fin_step))
        for k in range(1, n_fin):
            t = k / n_fin
            px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            w = 0.18
            b.add_prism([(px + nx * 0.22 - ux * w, py + ny * 0.22 - uy * w),
                         (px + nx * 0.22 + ux * w, py + ny * 0.22 + uy * w),
                         (px - nx * 0.1 + ux * w, py - ny * 0.1 + uy * w),
                         (px - nx * 0.1 - ux * w, py - ny * 0.1 - uy * w)],
                        z0 + 0.25, z0 + fh * floors - 0.25, mats['trim'])


def _punched_windows(b, pts, z0, fh, floors, mats, bay=3.6, win_w=1.8,
                     win_h=1.7, sill=1.0, warm_seed=0):
    """窗格洞窗(宿舍/实验)"""
    for ei, ((x1, y1), (x2, y2), (nx, ny), L) in enumerate(_edges(pts)):
        n_bay = max(1, int(L / bay))
        ux, uy = (x2 - x1) / L, (y2 - y1) / L
        for k in range(n_bay):
            t = (k + 0.5) / n_bay
            px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            for f in range(floors):
                zb = z0 + fh * f + sill
                zc = zb + win_h / 2
                wmat = mats['glass_warm'] if _seed(k + warm_seed, f, ei) > 0.62 else mats['glass']
                hw = win_w / 2
                off = 0.12
                b.add_prism([(px + nx * off - ux * hw, py + ny * off - uy * hw),
                             (px + nx * off + ux * hw, py + ny * off + uy * hw),
                             (px - nx * off + ux * hw, py - ny * off + uy * hw),
                             (px - nx * off - ux * hw, py - ny * off - uy * hw)],
                            zc - win_h / 2, zc + win_h / 2, wmat)


def _parapet(b, pts, z_top, h, mats, wall):
    for (x1, y1), (x2, y2), (nx, ny), L in _edges(pts):
        t = 0.4
        b.add_prism([(x1 + nx * t, y1 + ny * t), (x2 + nx * t, y2 + ny * t),
                     (x2 - nx * 0.1, y2 - ny * 0.1), (x1 - nx * 0.1, y1 - ny * 0.1)],
                    z_top, z_top + h, wall)
    # 压顶(顶面一圈浅色石材, 女儿墙不做压顶会像"纸片")
    cap = mats.get('cap', wall)
    for (x1, y1), (x2, y2), (nx, ny), L in _edges(pts):
        t = 0.46
        b.add_prism([(x1 + nx * t, y1 + ny * t), (x2 + nx * t, y2 + ny * t),
                     (x2 - nx * 0.14, y2 - ny * 0.14), (x1 - nx * 0.14, y1 - ny * 0.14)],
                    z_top + h, z_top + h + 0.16, cap)


def _courses(b, pts, z0, fh, floors, mats, out=0.16):
    """每层楼面线脚(浅出挑 0.16m): 立面有水平层次, 不再是平盒子"""
    for (x1, y1), (x2, y2), (nx, ny), L in _edges(pts):
        for f in range(1, floors):
            zc = z0 + fh * f
            b.add_prism([(x1 + nx * 0.02, y1 + ny * 0.02),
                         (x2 + nx * 0.02, y2 + ny * 0.02),
                         (x2 + nx * out, y2 + ny * out),
                         (x1 + nx * out, y1 + ny * out)],
                        zc - 0.09, zc + 0.09, mats['trim'])


def _corner_piers(b, pts, z_bot, z_top, mats, w=0.32):
    """转角壁柱: 框住立面、强化体量转角(四角/多边形转折处)"""
    for px, py in pts:
        b.add_prism([(px - w, py - w), (px + w, py - w),
                     (px + w, py + w), (px - w, py + w)],
                    z_bot, z_top, mats['trim'])


# ---------------------------------------------------------------- 阶段6 立面深化
def _outset(pts, d):
    """多边形整体外扩 d(米) —— 顶点处取相邻两边法线的角平分线(miter), 比按质心缩放准确"""
    n = len(pts)
    area2 = 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    ccw = area2 > 0.0          # 第十三轮: 与 _edges 一致按绕向判外(凹多边形质心法会反)
    nrm = []
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        if ccw:
            nx, ny = -nx, -ny
        nrm.append((nx, ny))
    out = []
    for i in range(n):
        px, py = pts[i]
        n1, n2 = nrm[(i - 1) % n], nrm[i]
        sx, sy = n1[0] + n2[0], n1[1] + n2[1]
        L = math.hypot(sx, sy)
        if L < 1e-6:
            out.append((px + n2[0] * d, py + n2[1] * d))
            continue
        ux, uy = sx / L, sy / L
        cosh = ux * n2[0] + uy * n2[1]
        k = d / max(0.35, cosh)
        out.append((px + ux * k, py + uy * k))
    return out


def _pip(x, y, pts):
    """点是否在多边形内(奇偶射线法; 凹多边形同样适用)"""
    c = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def _edge_dist(x, y, pts):
    """点到多边形各边的最小距离(米)"""
    best = 1e9
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        if L2 < 1e-9:
            dd = math.hypot(x - x1, y - y1)
        else:
            t = ((x - x1) * dx + (y - y1) * dy) / L2
            t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
            dd = math.hypot(x - (x1 + dx * t), y - (y1 + dy * t))
        if dd < best:
            best = dd
    return best


def _poly_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a * 0.5


def _inset_poly(pts, d):
    """按边向内偏移 d 米(_outset 负值); 不合法(窄翼塌陷/顶点出界/面积骤减)返回 None"""
    if len(pts) < 4 or d <= 0:
        return None
    try:
        ins = _outset(pts, -d)
    except Exception:
        return None
    if not ins or len(ins) != len(pts):
        return None
    a0 = _poly_area(pts)
    a1 = _poly_area(ins)
    if a0 == 0 or a1 == 0 or (a1 > 0) != (a0 > 0) or abs(a1) < 0.45 * abs(a0):
        return None
    for (x, y) in ins:
        if not _pip(x, y, pts) or _edge_dist(x, y, pts) < 0.25 * d:
            return None
    return ins


def _roof_detail(b, pts, ztop, mats, seed):
    """屋面构造: 内退的结构板 + 分隔缝 —— 纯平屋顶从远处看就是一张纸。

    2026-12-19 第十四轮:
      ① 内缩改「按边内偏 0.9m」(_inset_poly, 对凹形/内院正确; 旧版顶点向质心等比 10%
         在凹口会把板边拉进缺口上空), 不合法时退回质心等比 6%;
      ② 分隔缝按轮廓裁剪分段 —— 旧版整条 bbox 直线会横穿凹口飘在院子上空。
    """
    n = len(pts)
    inner = _inset_poly(pts, 0.9)
    if inner is None:
        cx = sum(p[0] for p in pts) / n
        cy = sum(p[1] for p in pts) / n
        inner = [(x + (cx - x) * 0.06, y + (cy - y) * 0.06) for x, y in pts]
    b.add_prism(inner, ztop + 0.02, ztop + 0.22, mats['roof'])
    # 分隔缝: 每 ~14m 一道浅色窄条(沿轮廓裁剪, 只在屋面内成形)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    w = max(xs) - min(xs)
    d = max(ys) - min(ys)
    nx = max(1, int(w / 14.0))
    ny = max(1, int(d / 14.0))

    def _runs_x(y, x0, x1):
        runs = []
        run = None
        xx = x0
        while xx <= x1 + 1e-6:
            if _pip(xx, y, pts) and _edge_dist(xx, y, pts) >= 1.3:
                if run is None:
                    run = [xx, xx]
                else:
                    run[1] = xx
            elif run is not None:
                runs.append(tuple(run))
                run = None
            xx += 1.0
        if run is not None:
            runs.append(tuple(run))
        return runs

    def _runs_y(x, y0, y1):
        runs = []
        run = None
        yy = y0
        while yy <= y1 + 1e-6:
            if _pip(x, yy, pts) and _edge_dist(x, yy, pts) >= 1.3:
                if run is None:
                    run = [yy, yy]
                else:
                    run[1] = yy
            elif run is not None:
                runs.append(tuple(run))
                run = None
            yy += 1.0
        if run is not None:
            runs.append(tuple(run))
        return runs

    for i in range(1, nx):
        x = min(xs) + (w + 0.1) * i / nx
        for a, c in _runs_y(x, min(ys) + 1.2, max(ys) - 1.2):
            if c - a >= 2.0:
                b.add_box(x - 0.09, a - 0.3, x + 0.09, c + 0.3, ztop + 0.22, ztop + 0.30, mats['cap'])
    for j in range(1, ny):
        y = min(ys) + (d + 0.1) * j / ny
        for a, c in _runs_x(y, min(xs) + 1.2, max(xs) - 1.2):
            if c - a >= 2.0:
                b.add_box(a - 0.3, y - 0.09, c + 0.3, y + 0.09, ztop + 0.22, ztop + 0.30, mats['cap'])


def _balconies(b, pts, z0, fh, floors, mats, depth=1.25, th=0.16):
    """宿舍连续阳台: 每层挑出一圈板 + 栏板, 是中国宿舍最强的识别特征"""
    for f in range(floors):
        zb = z0 + fh * f
        for (x1, y1), (x2, y2), (nx, ny), L in _edges(pts):
            if L < 3.0:
                continue
            ax, ay = x1 + nx * depth, y1 + ny * depth
            bx, by = x2 + nx * depth, y2 + ny * depth
            b.add_prism([(ax - nx * th, ay - ny * th), (bx - nx * th, by - ny * th),
                         (bx + nx * th, by + ny * th), (ax + nx * th, ay + ny * th)],
                        zb - 0.14, zb + 0.04, mats['balcony'])       # 阳台板
            b.add_prism([(ax - nx * 0.05, ay - ny * 0.05), (bx - nx * 0.05, by - ny * 0.05),
                         (bx + nx * 0.05, by + ny * 0.05), (ax + nx * 0.05, ay + ny * 0.05)],
                        zb + 0.04, zb + 1.02, mats['trim'])          # 栏板


def _plinth(b, pts, z0, h0, h1, off, mat):
    """首层石材基座(外凸一圈, 让建筑"坐"在地上而不是插进去)"""
    b.add_prism(_outset(pts, off), z0 + h0, z0 + h1, mat)


_BOXES = []   # 其他建筑 footprint bbox [(x0,x1,y0,y1)] — 入口选边避让用(2026-12-19)


def _set_boxes(buildings):
    del _BOXES[:]
    for rec in buildings:
        pts = rec.get('pts') or []
        if len(pts) < 3:
            continue
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        _BOXES.append((min(xs), max(xs), min(ys), max(ys)))


def _edge_open(mx, my, nx, ny, self_box, need=6.0):
    """沿外法线 1.5..need m 采样: 是否撞到旁楼(bbox 外扩 1.0m)。"""
    for d in (1.5, 3.0, 4.5, need):
        px, py = mx + nx * d, my + ny * d
        for (x0, x1, y0, y1) in _BOXES:
            if abs(x0 - self_box[0]) < 0.5 and abs(x1 - self_box[1]) < 0.5 and \
               abs(y0 - self_box[2]) < 0.5 and abs(y1 - self_box[3]) < 0.5:
                continue
            if x0 - 1.0 <= px <= x1 + 1.0 and y0 - 1.0 <= py <= y1 + 1.0:
                return False
    return True


def _entrance(b, pts, z0, mats, seed, fh):
    """主入口: 门厅玻璃 + 雨篷 + 支柱 + 台阶(优先取开阔边的正立面)

    2026-12-19 第十一轮: 旧逻辑只取最长边 —— 公共教学楼中楼最长边(西 33.7m)贴着
    1.3m 外一栋 6F 邻楼, 门厅/雨篷/匾额/铺装全被夹进 1m 窄缝。现在先筛「法线外 6m
    内没有旁楼」的边再取最长, 全被贴脸才退回最长边。
    """
    edges = _edges(pts)
    if not edges:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    self_box = (min(xs), max(xs), min(ys), max(ys))
    cand = [e for e in edges if e[3] >= 11.0]
    if not cand:
        return None
    open_e = [e for e in cand if _edge_open((e[0][0] + e[1][0]) / 2, (e[0][1] + e[1][1]) / 2,
                                            e[2][0], e[2][1], self_box)]
    (x1, y1), (x2, y2), (nx, ny), L = max(open_e or cand, key=lambda e: e[3])
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    w = min(13.0, L * 0.34)
    m = L / 2.0
    ax, ay = x1 + ux * (m - w / 2), y1 + uy * (m - w / 2)
    bx, by = x1 + ux * (m + w / 2), y1 + uy * (m + w / 2)
    hh = min(4.6, fh * 1.4)
    # 门厅(暖光玻璃, 略内凹)
    d0, d1 = -0.05, 0.22
    b.add_prism([(ax + nx * d0, ay + ny * d0), (bx + nx * d0, by + ny * d0),
                 (bx + nx * d1, by + ny * d1), (ax + nx * d1, ay + ny * d1)],
                z0 + 0.5, z0 + hh, mats['glass_warm'])
    # 雨篷
    b.add_prism([(ax - ux * 0.9 + nx * 2.6, ay - uy * 0.9 + ny * 2.6),
                 (bx + ux * 0.9 + nx * 2.6, by + uy * 0.9 + ny * 2.6),
                 (bx + ux * 0.9 + nx * 0.1, by + uy * 0.9 + ny * 0.1),
                 (ax - ux * 0.9 + nx * 0.1, ay - uy * 0.9 + ny * 0.1)],
                z0 + hh, z0 + hh + 0.42, mats['trim'])
    # 雨篷支柱
    for t in (0.04, 0.96):
        px, py = ax + (bx - ax) * t + nx * 2.2, ay + (by - ay) * t + ny * 2.2
        b.add_box(px - 0.17, py - 0.17, px + 0.17, py + 0.17, z0 + 0.5, z0 + hh, mats['dark'])
    # 台阶(3 级, 从地面升到 +0.45 门厅标高)
    for i in range(3):
        o0 = 0.45 + i * 0.42
        o1 = 0.45 + (i + 1) * 0.42
        top = z0 + 0.95 - 0.15 * (i + 1)
        b.add_prism([(ax - ux * 0.5 + nx * o0, ay - uy * 0.5 + ny * o0),
                     (bx + ux * 0.5 + nx * o0, by + uy * 0.5 + ny * o0),
                     (bx + ux * 0.5 + nx * o1, by + uy * 0.5 + ny * o1),
                     (ax - ux * 0.5 + nx * o1, ay - uy * 0.5 + ny * o1)],
                    top - 0.35, top, mats['plinth'])
    return ((ax + bx) / 2, (ay + by) / 2, nx, ny, w, hh)


def _roof_kit(b, xs, ys, ztop, mats, area, seed, avoid=None, pts=None):
    """屋面设备: 电梯机房 + 空调机组阵列 + 水箱(纯屋面会像纸盒)

    2026-12-19 第十一轮: 大屋面(>2800㎡)机组减密并放大间距; avoid 避让采光天窗。
    2026-12-19 第十四轮: 传 pts 后按「轮廓内接圆」锚定 —— 旧版按 bbox 中心/网格摆放,
    72 栋凹形(L/U/带缺口)楼的机房/机组/水箱落到轮廓外(凹口上空悬空), 板球馆 85% 网格越界。
    """
    cx = (min(xs) + max(xs)) / 2
    cy = (min(ys) + max(ys)) / 2
    w, d = max(xs) - min(xs), max(ys) - min(ys)
    have_poly = bool(pts) and len(pts) >= 4

    # 内接圆锚点: 在 bbox 网格上找「在轮廓内且离边最远」的点
    ax, ay, md = cx, cy, 0.0
    if have_poly:
        if _pip(cx, cy, pts):
            md = _edge_dist(cx, cy, pts)
        step = max(2.0, min(w, d) / 12.0)
        nxg = max(2, int(w / step))
        nyg = max(2, int(d / step))
        for i in range(nxg + 1):
            gx = min(xs) + 1.5 + (w - 3.0) * i / nxg
            for j in range(nyg + 1):
                gy = min(ys) + 1.5 + (d - 3.0) * j / nyg
                if not _pip(gx, gy, pts):
                    continue
                dd = _edge_dist(gx, gy, pts)
                if dd > md:
                    md, ax, ay = dd, gx, gy

    # 机房(按可用内接半径收放; 放不下就不放, 不硬悬在凹口)
    hx, hy = 0.0, 0.0
    if not have_poly:
        hx, hy = (8.0, 6.0) if area > 2200 else (5.0, 4.0)
    elif md > 4.0:
        hx = min(8.0, md * 0.78)
        hy = min(6.0, md * 0.62)
        if hx < 2.0 or hy < 1.6:
            hx, hy = 0.0, 0.0
    if hx > 0.0:
        roof_h = 4.0 if area > 2200 else 3.2
        b.add_box(ax - hx, ay - hy, ax + hx, ay + hy, ztop + 0.3, ztop + roof_h, mats['roof'])
        if area > 2200:
            b.add_box(ax - hx - 0.4, ay - hy - 0.4, ax + hx + 0.4, ay + hy + 0.4,
                      ztop + roof_h, ztop + roof_h + 0.3, mats['cap'])

    # 空调机组阵列(带风机圈)
    if area <= 2800:
        sx_step, sy_step, thr = 7, 6, 0.42
    elif area <= 6000:
        sx_step, sy_step, thr = 9, 8, 0.30
    else:
        sx_step, sy_step, thr = 11, 9, 0.24
    k = 0
    for gx in range(int(min(xs) + 6), int(max(xs) - 6), sx_step):
        for gy in range(int(min(ys) + 6), int(max(ys) - 6), sy_step):
            if _seed(gx, gy, seed) > thr:
                continue
            if abs(gx - ax) < hx + 2.0 and abs(gy - ay) < hy + 2.0:
                continue                     # 避开机房
            if avoid and any(ax0 - 2.6 <= gx <= ax1 + 2.6 and ay0 - 2.6 <= gy <= ay1 + 2.6
                             for (ax0, ax1, ay0, ay1) in avoid):
                continue                     # 避开天窗带
            if have_poly and not (_pip(gx, gy, pts) and _edge_dist(gx, gy, pts) >= 2.1):
                continue                     # 第十四轮: 凹口/轮廓外不摆
            k += 1
            b.add_box(gx - 1.1, gy - 0.75, gx + 1.1, gy + 0.75,
                      ztop + 0.3, ztop + 1.35, mats['metal'])
            b.add_box(gx - 0.55, gy - 0.55, gx + 0.55, gy + 0.55,
                      ztop + 1.35, ztop + 1.45, mats['dark'])

    # 生活水箱(依次试几个落点, 都要在轮廓内留边)
    txs = []
    if have_poly:
        for (ox, oy) in ((0.22, 0.20), (-0.22, 0.20), (0.22, -0.20), (-0.22, -0.20),
                         (0.0, 0.26), (0.0, -0.26), (0.28, 0.0), (-0.28, 0.0)):
            tx, ty = ax + w * ox - 2.0, ay + d * oy - 1.5
            if _pip(tx, ty, pts) and _pip(tx + 4.0, ty + 3.0, pts) \
                    and _edge_dist(tx + 2.0, ty + 1.5, pts) >= 2.4:
                txs.append((tx, ty))
                break
    else:
        txs.append((cx + w * 0.22, cy + d * 0.20))
    for (tx, ty) in txs:
        b.add_box(tx, ty, tx + 4.0, ty + 3.0, ztop + 0.3, ztop + 3.0, mats['metal'])
    return k


def _acu(b, pts, z0, fh, floors, mats, seed, step=5.2):
    """立面空调外机(挂在窗下, 让立面不再只是一排窗户)"""
    n = 0
    for ei, ((x1, y1), (x2, y2), (nx, ny), L) in enumerate(_edges(pts)):
        if L < 5.0:
            continue
        ux, uy = (x2 - x1) / L, (y2 - y1) / L
        cnt = max(1, int(L / step))
        for k in range(cnt):
            if _seed(k + seed, ei, 3) > 0.42:
                continue
            f = int(_seed(k + seed, ei, 4) * floors)
            t = (k + 0.5) / cnt
            px = x1 + ux * L * t + nx * 0.42
            py = y1 + uy * L * t + ny * 0.42
            zc = z0 + fh * f + 1.15
            hw, hd = 0.5, 0.36
            b.add_prism([(px - ux * hw - nx * hd, py - uy * hw - ny * hd),
                         (px + ux * hw - nx * hd, py + uy * hw - ny * hd),
                         (px + ux * hw + nx * hd, py + uy * hw + ny * hd),
                         (px - ux * hw + nx * hd, py - uy * hw + ny * hd)],
                        zc - 0.32, zc + 0.32, mats['metal'])
            n += 1
    return n


def style_of(name, tag, cx, cy):
    n = name or ''
    if any(k in n for k in ('体育', '游泳', '板球', '风雨', '运动')):
        return 'sports'
    if any(k in n for k in ('饭堂', '食堂', '服务', '超市', '商业', '活动中心')):
        return 'canteen'
    if any(k in n for k in ('宿舍', '公寓')) or tag in ('dormitory', 'apartments'):
        return 'dorm'
    if any(k in n for k in ('实验', '学院', '科技', '实训', '工学', '理学', '教学', '大教室', '科研')) \
            or tag in ('university', 'school'):
        return 'teaching'
    return 'generic'


def _canopy(rec, mats):
    """OSM `building=roof` = 有顶无墙的连廊/雨棚。

    阶段6.5 修: 这类轮廓原来走通用建筑分支, 被按 zone 默认层数拉成多层楼 ——
    最离谱的是教学区那条 18×371m 的连廊, 被渲成"7 层、371m 长的巨型教学楼"。
    正确做法: 只做顶板 + 支撑柱。
    """
    pts = [tuple(p) for p in rec['pts']]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    cx = (min(xs) + max(xs)) / 2
    cy = (min(ys) + max(ys)) / 2
    w, d = max(xs) - min(xs), max(ys) - min(ys)
    z0 = base_z(rec) + 0.05
    H = 4.4
    b = BatchMesh('gdu_zone_canopy_%d' % int(cx))
    b.add_prism(pts, z0 + H, z0 + H + 0.34, mats['roof'])       # 顶板
    # 周边柱(每 ~7m) + 内部柱网(每 ~14m), 但总数封顶, 免得长连廊爆柱
    n = len(pts)
    cols = []
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 1.0:
            continue
        k = max(1, int(L / 7.0))
        for t in range(k):
            cols.append((x1 + (x2 - x1) * t / k, y1 + (y2 - y1) * t / k))
    # 内部柱网
    if w > 20 and d > 20:
        gx = max(1, int(w / 14.0))
        gy = max(1, int(d / 14.0))
        for i in range(1, gx):
            for j in range(1, gy):
                cols.append((min(xs) + w * i / gx, min(ys) + d * j / gy))
    if len(cols) > 120:
        step = len(cols) // 120 + 1
        cols = cols[::step]
    for (px, py) in cols:
        b.add_box(px - 0.09, py - 0.09, px + 0.09, py + 0.09, z0, z0 + H, mats['metal'])
    return b


def _qpr(b, cx0, cy0, tx, ty, nx, ny, half, o0, o1, zlo, zhi, mat):
    """沿切向(tx,ty)宽 2*half、法向 o0..o1 厚、竖向 zlo..zhi 的板件"""
    b.add_prism([(cx0 - tx * half + nx * o0, cy0 - ty * half + ny * o0),
                 (cx0 + tx * half + nx * o0, cy0 + ty * half + ny * o0),
                 (cx0 + tx * half + nx * o1, cy0 + ty * half + ny * o1),
                 (cx0 - tx * half + nx * o1, cy0 - ty * half + ny * o1)], zlo, zhi, mat)


def _tech_face(b, ent, z0, levels, fh, mats):
    """2026-12-19 第十轮: 「科技楼」专属 —— 入口上方通高玻璃中庭 + 屋面钢门架冠。

    求是科技楼A座(102x26)/求实科技楼B座(62x28) 这类长板楼原本只有均质带窗,
    在中段入口上方加 6~8m 宽通高中庭玻璃 + 横档/竖梃, 顶部加金属门架, 打破单调。
    """
    ex, ey, nx, ny, w, hh = ent[0], ent[1], ent[2], ent[3], ent[4], ent[5]
    tx, ty = -ny, nx
    hw = min(4.4, max(3.0, w * 0.60)) / 2.0
    z_a = z0 + hh + 0.42
    z_b = z0 + fh * levels - 0.45
    # 深色框底 + 玻璃幕墙(微凸墙面) + 两侧金属竖框
    _qpr(b, ex, ey, tx, ty, nx, ny, hw + 0.30, 0.02, 0.14, z_a, z_b, mats['dark'])
    _qpr(b, ex, ey, tx, ty, nx, ny, hw, 0.14, 0.24, z_a + 0.10, z_b - 0.10, mats['glass'])
    for sgn in (-1, 1):
        _qpr(b, ex + tx * sgn * (hw + 0.22), ey + ty * sgn * (hw + 0.22),
             tx, ty, nx, ny, 0.22, 0.10, 0.34, z_a, z_b, mats['metal'])
    # 层间横档 + 中竖梃
    for f in range(1, levels):
        zc = z0 + fh * f
        if z_a + 0.2 < zc < z_b - 0.2:
            _qpr(b, ex, ey, tx, ty, nx, ny, hw, 0.22, 0.31, zc - 0.07, zc + 0.07, mats['metal'])
    n_m = max(2, int(round(2 * hw / 1.8)))
    for k in range(1, n_m):
        t = -hw + 2 * hw * k / n_m
        _qpr(b, ex + tx * t, ey + ty * t, tx, ty, nx, ny, 0.055, 0.22, 0.31,
             z_a, z_b, mats['metal'])
    # 屋面钢门架冠(两柱 + 横梁 + 两根短竖肋, 高出女儿墙 ~2.8m)
    zr = z0 + fh * levels + 1.15
    for sgn in (-1, 1):
        _qpr(b, ex + tx * sgn * (hw + 0.45), ey + ty * sgn * (hw + 0.45),
             tx, ty, nx, ny, 0.26, 0.0, 0.52, zr - 0.30, zr + 2.80, mats['metal'])
    _qpr(b, ex, ey, tx, ty, nx, ny, hw + 0.72, 0.0, 0.52, zr + 2.30, zr + 2.80, mats['metal'])
    for t in (-hw * 0.5, hw * 0.5):
        _qpr(b, ex + tx * t, ey + ty * t, tx, ty, nx, ny, 0.09, 0.05, 0.47,
             zr + 0.05, zr + 2.34, mats['metal'])


def _skylight_rects(xs, ys):
    """活动中心屋面 4 条东西向采光天窗带的平面范围 [(x0,x1,y0,y1)]"""
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, d = x1 - x0, y1 - y0
    L = w * 0.34
    xa, xb = cx - L / 2, cx + L / 2
    out = []
    for dy in (-0.30, -0.11, 0.11, 0.30):
        ym = cy + d * dy
        if ym - 1.5 < y0 + 2 or ym + 1.5 > y1 - 2:
            continue
        out.append((xa, xb, ym - 1.5, ym + 1.5))
    return out


def _roof_skylights(b, xs, ys, z_roof, mats):
    """大跨屋面采光天窗带(活动中心): 金属反坎框 + 玻璃面 + 横向金属档(每 ~2.6m)。
    打破 106x106m 一整块灰屋面。"""
    n = 0
    for (xa, xb, ya, yb) in _skylight_rects(xs, ys):
        b.add_box(xa, ya, xb, ya + 0.24, z_roof, z_roof + 0.46, mats['metal'])
        b.add_box(xa, yb - 0.24, xb, yb, z_roof, z_roof + 0.46, mats['metal'])
        b.add_box(xa, ya, xa + 0.24, yb, z_roof, z_roof + 0.46, mats['metal'])
        b.add_box(xb - 0.24, ya, xb, yb, z_roof, z_roof + 0.46, mats['metal'])
        b.add_box(xa + 0.24, ya + 0.24, xb - 0.24, yb - 0.24,
                  z_roof + 0.24, z_roof + 0.40, mats['glass'])
        n_m = max(2, int(round((xb - xa) / 2.6)))
        for k in range(1, n_m):
            xm = xa + (xb - xa) * k / n_m
            b.add_box(xm - 0.08, ya + 0.24, xm + 0.08, yb - 0.24,
                      z_roof + 0.40, z_roof + 0.52, mats['metal'])
        n += 1
    return n


def _glass_atrium(b, ent, z_bot, z_top, mats):
    """入口雨篷上方通高玻璃门厅(活动中心): 深色框底 + 玻璃 + 金属竖梃/横档 + 压顶。"""
    ex, ey, nx, ny, w, hh = ent[0], ent[1], ent[2], ent[3], ent[4], ent[5]
    tx, ty = -ny, nx
    hw = min(5.4, max(4.2, w * 0.80)) / 2.0
    _qpr(b, ex, ey, tx, ty, nx, ny, hw + 0.30, 0.02, 0.14, z_bot - 0.14, z_top, mats['dark'])
    _qpr(b, ex, ey, tx, ty, nx, ny, hw, 0.14, 0.26, z_bot, z_top - 0.10, mats['glass'])
    for sgn in (-1, 1):
        _qpr(b, ex + tx * sgn * (hw + 0.28), ey + ty * sgn * (hw + 0.28),
             tx, ty, nx, ny, 0.28, 0.12, 0.42, z_bot - 0.14, z_top + 0.22, mats['metal'])
    _qpr(b, ex, ey, tx, ty, nx, ny, hw + 0.36, 0.08, 0.46, z_top - 0.04, z_top + 0.24, mats['metal'])
    n_m = max(3, int(round(2 * hw / 1.7)))
    for k in range(1, n_m):
        t = -hw + 2 * hw * k / n_m
        _qpr(b, ex + tx * t, ey + ty * t, tx, ty, nx, ny, 0.06, 0.25, 0.33,
             z_bot, z_top - 0.10, mats['metal'])
    n_r = max(2, int(round((z_top - z_bot) / 1.9)))
    for k in range(1, n_r):
        zc = z_bot + (z_top - z_bot) * k / n_r
        _qpr(b, ex, ey, tx, ty, nx, ny, hw, 0.25, 0.33, zc - 0.06, zc + 0.06, mats['metal'])


def _add_name_sign(b, sign_col, name, ent, z0, mats):
    """主入口雨篷外沿挂深色匾额 + 楼名贴图字（2026-12-18 第五轮改贴图画）。

    匾额实体板(0.25m 厚)并进本栋 BatchMesh; 文字是单独集合 gdu_zone_signs 里的
    2 三角面贴片(不参与静态合批: 避免给 140 万顶点网格加 UV 层)。
    贴图由 scripts/diag/gdu_gen_sign_assets.py 用 SimHei 预生成到 data/signs/,
    29 张合计 ~0.5MB —— 取代 Blender Text→Mesh 的 ~29MB 字体网格。
    """
    if ent is None or len(ent) < 6:
        return False
    ex, ey, nx, ny = ent[0], ent[1], ent[2], ent[3]
    w, hh = ent[4], ent[5]
    tx, ty = -ny, nx
    hw = min(9.0, max(4.5, w * 0.92)) / 2.0
    zc = z0 + hh + 0.42 + 0.48
    o0, o1 = 2.55, 2.80
    plate = [(ex - tx * hw + nx * o0, ey - ty * hw + ny * o0),
             (ex + tx * hw + nx * o0, ey + ty * hw + ny * o0),
             (ex + tx * hw + nx * o1, ey + ty * hw + ny * o1),
             (ex - tx * hw + nx * o1, ey - ty * hw + ny * o1)]
    b.add_prism(plate, zc - 0.46, zc + 0.46, mats['sign_board'])
    if sign_col is None or not name:
        return False
    try:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        slug = hashlib.md5(name.encode('utf-8')).hexdigest()[:10]
        png = os.path.join(root, 'data', 'signs', slug + '.png')
        if not os.path.exists(png):
            return False
        mname = 'gdu_sign_txt_' + slug
        mat = bpy.data.materials.get(mname)
        if mat is None:
            img = bpy.data.images.load(png, check_existing=False)
            try:
                img.pack()
            except Exception:
                pass
            mat = bpy.data.materials.new(mname)
            mat.use_nodes = True
            nt = mat.node_tree
            bsdf = nt.nodes.get('Principled BSDF')
            tex = nt.nodes.new('ShaderNodeTexImage')
            tex.location = (-360, 120)
            tex.image = img
            tex.interpolation = 'Linear'
            nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
            bsdf.inputs['Roughness'].default_value = 0.52
            # 微自发光: 黄昏读得出招牌(深底近黑几乎不发光, 只亮金字)
            for key in ('Emission Color', 'Emission'):
                if key in bsdf.inputs:
                    nt.links.new(tex.outputs['Color'], bsdf.inputs[key])
                    break
            if 'Emission Strength' in bsdf.inputs:
                bsdf.inputs['Emission Strength'].default_value = 0.30
        o = o1 + 0.012
        cxx, cyy = ex + nx * o, ey + ny * o
        zl, zh = zc - 0.46, zc + 0.46
        me = bpy.data.meshes.new('gdu_sign_txt_' + slug)
        me.from_pydata([(cxx - tx * hw, cyy - ty * hw, zl),
                        (cxx + tx * hw, cyy + ty * hw, zl),
                        (cxx + tx * hw, cyy + ty * hw, zh),
                        (cxx - tx * hw, cyy - ty * hw, zh)], [], [(0, 1, 2, 3)])
        uvl = me.uv_layers.new(name='UVMap')
        for li, uv in enumerate(((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
            uvl.data[li].uv = uv
        me.materials.append(mat)
        ob = bpy.data.objects.new('gdu_zone_sign_' + slug[:6], me)
        sign_col.objects.link(ob)
        return True
    except Exception as ex:
        print('[zones] sign skipped: %s (%s)' % (name, ex))
        return False


def build_one(rec, mats, col=None):
    """单栋类型化立面 -> BatchMesh"""
    pts = [tuple(p) for p in rec['pts']]
    if len(pts) < 3:
        return None, 0
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    area = (max(xs) - min(xs)) * (max(ys) - min(ys))
    name = rec.get('name', '')
    tiny = (area < ZONE_MIN_AREA and not name)
    levels = int(rec.get('levels') or 4)
    levels = max(1, min(levels, 22))
    if rec.get('tag') == 'roof':
        # 2026-12-18: OSM 把「新科技大楼」(11F, 27x22m) 也标成 building=roof —— 旧逻辑
        # 一律当连廊 → 只长 4.4m 的矮棚, 校园天际线缺了这栋地标。只把「长条连廊」当
        # canopy; 紧凑且 >=5 层的 roof 标签按真实建筑处理(名称 科技→teaching)。
        _w = max(xs) - min(xs)
        _d = max(ys) - min(ys)
        _corridor = max(_w, _d) / max(1.0, min(_w, _d)) >= 4.0
        if _corridor or levels < 5 or min(_w, _d) < 12.0:
            return _canopy(rec, mats), 'canopy'
    style = style_of(name, rec.get('tag', 'yes'), cx, cy)

    z0 = base_z(rec)          # 足迹最低点 - 0.5, 防半悬空
    b = BatchMesh('gdu_zone_%s_%d' % (style, int(cx)))
    sd = int(cx) * 7 + int(cy)
    top_z = 0.0
    ent = None

    if style == 'dorm':
        fh = 3.0
        # 首层架空: 地面层柱廊 + 上部体量
        for (x1, y1), (x2, y2), (nx, ny), L in _edges(pts):
            n_col = max(1, int(L / 5.5))
            for k in range(n_col + 1):
                t = k / n_col
                px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
                b.add_box(px - 0.32, py - 0.32, px + 0.32, py + 0.32, z0, z0 + fh, mats['dark'])
        if '教师公寓' in name:
            wall = mats['wall_dorm_d']       # 教师公寓: 暖灰米色, 与学生宿舍区区分
        else:
            wall = mats['wall_dorm_a'] if cx > -350 and cy > 350 and cx < 320 else \
                   (mats['wall_dorm_c'] if cx < -550 else mats['wall_dorm_b'])
        b.add_prism(pts, z0 + fh - 0.15, z0 + fh * levels, wall)
        _punched_windows(b, pts, z0 + fh, fh, levels - 1, mats,
                         bay=3.6, win_w=1.7, win_h=1.65, sill=0.95, warm_seed=int(cx))
        _balconies(b, pts, z0 + fh, fh, levels - 1, mats)
        _courses(b, pts, z0 + fh, fh, levels - 1, mats, out=0.12)
        _corner_piers(b, pts, z0 + fh - 0.15, z0 + fh * levels + 0.85, mats, w=0.28)
        _parapet(b, pts, z0 + fh * levels, 1.0, mats, wall)
        top_z = z0 + fh * levels
        # 架空层门厅 + 空调外机 + 屋面设备
        ent = _entrance(b, pts, z0, mats, sd, fh)
        _acu(b, pts, z0 + fh, fh, levels - 1, mats, sd, step=6.4)
        # 2026-12-19 第十一轮: 旧版传 top_z+女儿墙高 → 屋面构造层/机组悬在屋面上方 1m;
        # 改传屋面标高 top_z, 并补 _roof_detail(0.2m 构造层+分缝), 机组落在 0.30 上。
        _roof_detail(b, pts, top_z, mats, sd)
        _roof_kit(b, xs, ys, top_z, mats, area, sd, pts=pts)
    elif style == 'teaching':
        fh = 3.7
        wall = mats['wall_teach%d' % (int(_seed(int(cx // 9), int(cy // 9)) * 3) % 3)]
        if any(k in name for k in ('实验', '科技', '实训', '科研')):
            wall = mats['wall_lab']
        b.add_prism(pts, z0, z0 + fh * levels, wall)
        _plinth(b, pts, z0, 0.35, 2.05, 0.16, mats['plinth'])
        _band_windows(b, pts, z0, fh, levels, mats, wall, win_h=1.75, sill=0.95,
                      warm_seed=int(cy), fin_step=4.2)
        _courses(b, pts, z0, fh, levels, mats)
        _corner_piers(b, pts, z0 + 0.2, z0 + fh * levels + 0.9, mats)
        _parapet(b, pts, z0 + fh * levels, 1.15, mats, wall)
        top_z = z0 + fh * levels
        # 2026-12-19 第十一轮: 传屋面标高 top_z(旧版 +1.15 是女儿墙顶, 屋面板悬空 1.15m)
        _roof_detail(b, pts, top_z, mats, sd)
        ent = _entrance(b, pts, z0, mats, sd, fh)
        _acu(b, pts, z0 + fh * 0.8, fh, max(1, levels - 1), mats, sd)
        _roof_kit(b, xs, ys, top_z, mats, area, sd, pts=pts)
        if '科技楼' in name and ent is not None:
            _tech_face(b, ent, z0, levels, fh, mats)
    elif style == 'canteen':
        # 2026-12-18 第七轮: 饭堂/活动中心专属 —— 深挑檐 0.9m + 文化活动中心红砖色 +
        # 大玻璃带窗(首层起 0.25m 做通透感) + 饭堂屋面两座厨房排风井(金属帽)。
        fh = 4.5
        is_act = '活动' in name
        wall = mats['wall_activity'] if is_act else mats['wall_canteen']
        b.add_prism(pts, z0, z0 + fh * levels, wall)
        _plinth(b, pts, z0, 0.30, 2.1, 0.18, mats['plinth'])
        _band_windows(b, pts, z0 + 0.25, fh - 0.25, levels, mats, wall,
                      win_h=2.5 if is_act else 2.3, sill=0.55,
                      warm_seed=int(cx), fin_step=6.0)
        _courses(b, pts, z0, fh, levels, mats, out=0.20)
        _corner_piers(b, pts, z0 + 0.2, z0 + fh * levels + 1.1, mats, w=0.38)
        _parapet(b, pts, z0 + fh * levels, 1.3, mats, wall)
        top_z = z0 + fh * levels
        # 深挑檐(0.9m 出挑, 个性雨檐/遮阳)
        b.add_prism(_outset(pts, 0.90), top_z + 1.30, top_z + 1.62, mats['roof'])
        b.add_prism(_outset(pts, 0.72), top_z + 1.62, top_z + 1.76, mats['trim'])
        ent = _entrance(b, pts, z0, mats, sd, fh)
        if is_act:
            # 2026-12-19 第十一轮: 活动中心专属 —— 雨篷上方通高玻璃门厅 + 屋面 4 条天窗带,
            # 机组阵列避让天窗; 深挑檐板顶面 z=top_z+1.76 为屋面完成面。
            _sk = _skylight_rects(xs, ys)
            _roof_kit(b, xs, ys, top_z + 1.3, mats, area, sd, avoid=_sk, pts=pts)
            _roof_skylights(b, xs, ys, top_z + 1.74, mats)
            if ent is not None:
                _glass_atrium(b, ent, z0 + ent[5] + 0.42 + 0.12, top_z - 0.30, mats)
        else:
            _roof_kit(b, xs, ys, top_z + 1.3, mats, area, sd, pts=pts)
        if '饭堂' in name or '食堂' in name:
            _w = max(xs) - min(xs)
            _d = max(ys) - min(ys)
            for _ox, _oy in ((-_w * 0.24, _d * 0.10), (_w * 0.22, -_d * 0.12)):
                _cx2, _cy2 = cx + _ox, cy + _oy
                if not (_pip(_cx2, _cy2, pts) and _edge_dist(_cx2, _cy2, pts) >= 2.4):
                    continue                 # 第十四轮: 凹形饭堂排气井不出轮廓
                b.add_box(_cx2 - 1.1, _cy2 - 0.9, _cx2 + 1.1, _cy2 + 0.9,
                          top_z + 1.3, top_z + 3.6, mats['metal'])
                b.add_box(_cx2 - 1.4, _cy2 - 1.2, _cx2 + 1.4, _cy2 + 1.2,
                          top_z + 3.6, top_z + 3.85, mats['dark'])
    elif style == 'sports':
        # 2026-12-18 第六轮: 旧版高侧窗放在 z0+1.2~4.4m(贴地一条带), 20m 大盒子像厂房。
        # 重做: 石材基座 2.4m + 每层 2.1m 高带窗(5.4m 层高, 竖梃 7.5m) + 层间线脚 +
        # 0.6m 转角壁柱 + 金属檐口 + 4 级收分浅拱屋面(出挑 0.55m)。
        fh = 5.4
        lv = max(levels, 2)
        H = fh * lv
        wall = mats['wall_sports']
        b.add_prism(pts, z0, z0 + H, wall)
        _plinth(b, pts, z0, 0.30, 2.4, 0.24, mats['plinth'])
        _band_windows(b, pts, z0, fh, lv, mats, wall, win_h=2.1, sill=2.0,
                      warm_seed=int(cy), fin_step=7.5)
        _courses(b, pts, z0, fh, lv, mats, out=0.22)
        _corner_piers(b, pts, z0 + 0.2, z0 + H + 0.85, mats, w=0.60)
        # 大跨屋面: 金属檐口 + 4 级收分浅拱
        zt = z0 + H
        b.add_prism(_outset(pts, 0.55), zt + 0.02, zt + 0.40, mats['metal'])
        for i, s in enumerate((0.15, 0.55, 1.00, 1.50)):
            inner = [(x + (cx - x) * s / 60.0, y + (cy - y) * s / 60.0)
                     for x, y in pts]
            b.add_prism(inner, zt + 0.20 + i * 0.90, zt + 0.90 * (i + 1) + 0.35, mats['roof'])
        top_z = zt + 0.20 + 4 * 0.90 + 0.35
        ent = _entrance(b, pts, z0, mats, sd, fh)
    elif tiny:
        # 2026-12-20 第十九轮: 旧版 52 栋无名附属小楼(面积<350㎡)留给
        # gdu_building_blocks 生成纯色白盒(宿舍区机位背景一排白砖块)。现并入
        # 类型化立面: 小尺度基座/带窗/线脚/壁柱/女儿墙, 不设入口雨篷与屋面设备。
        fh = 3.2
        levels = min(levels, 4)      # 第20轮: 无名小体量附属楼限 4 层, 防被 7F 默认档抬成高楼
        wall = mats['wall_gen%d' % (int(_seed(int(cx // 7), int(cy // 7)) * 5) % 5)]
        b.add_prism(pts, z0, z0 + fh * levels, wall)
        _plinth(b, pts, z0, 0.30, 1.85, 0.12, mats['plinth'])
        _band_windows(b, pts, z0, fh, levels, mats, wall, win_h=1.35, sill=0.9,
                      warm_seed=int(cx), fin_step=5.5)
        _courses(b, pts, z0, fh, levels, mats, out=0.12)
        _corner_piers(b, pts, z0 + 0.15, z0 + fh * levels + 0.58, mats, w=0.22)
        _parapet(b, pts, z0 + fh * levels, 0.72, mats, wall)
        top_z = z0 + fh * levels
        if area >= 110:
            _roof_detail(b, pts, top_z, mats, sd)
        ent = None
    else:
        fh = 3.5
        wall = mats['wall_gen%d' % (int(_seed(int(cx // 7), int(cy // 7)) * 5) % 5)]
        b.add_prism(pts, z0, z0 + fh * levels, wall)
        _plinth(b, pts, z0, 0.35, 1.95, 0.15, mats['plinth'])
        _band_windows(b, pts, z0, fh, levels, mats, wall, win_h=1.6, sill=1.0,
                      warm_seed=int(cx), fin_step=5.0)
        _courses(b, pts, z0, fh, levels, mats)
        _corner_piers(b, pts, z0 + 0.2, z0 + fh * levels + 0.85, mats)
        _parapet(b, pts, z0 + fh * levels, 1.0, mats, wall)
        top_z = z0 + fh * levels
        _roof_detail(b, pts, top_z, mats, sd)   # 第十一轮: 落地(原 +1.0 悬空)
        ent = _entrance(b, pts, z0, mats, sd, fh)
        _acu(b, pts, z0 + fh * 0.8, fh, max(1, levels - 1), mats, sd)
        _roof_kit(b, xs, ys, top_z, mats, area, sd, pts=pts)

    if ent is not None and name:
        ENTRANCES[name] = tuple(ent)
    if name and ent is not None and style != 'sports':
        _add_name_sign(b, col, name, ent, z0, mats)

    return b, style


def build():
    data = load_scene_data()
    _set_boxes([r for r in data['buildings'] if valid_building(r)])
    col = get_collection(COL)
    clear_collection(COL)
    sign_col = get_collection('gdu_zone_signs')
    clear_collection('gdu_zone_signs')
    ENTRANCES.clear()
    mats = _mat_set()
    mat_lookup = {m.name: m for m in mats.values()}
    n = 0
    styles = {}
    for rec in data['buildings']:
        name = rec.get('name', '')
        if any(s in name for s in DETAILED_BUILDINGS):
            continue
        if rec.get('tag') == 'grandstand':
            continue   # 看台由 gdu_sports_grounds 专门建(阶梯座席/雨篷), 不做通用立面
        if not valid_building(rec):
            continue   # OSM 异常超大轮廓(见 gdu_core_config.MAX_BUILDING_FOOTPRINT)
        pts = rec['pts']
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        b, style = build_one(rec, mats, sign_col)
        if b is None:
            continue
        obj = b.to_object(col, mat_lookup)
        if obj is not None:
            obj['gdu_name'] = name
            obj['gdu_style'] = style
            n += 1
            styles[style] = styles.get(style, 0) + 1
    print('[gdu_detail_zones] %d buildings -> %s' % (n, styles))
