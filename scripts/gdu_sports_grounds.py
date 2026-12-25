# -*- coding: utf-8 -*-
"""
gdu_sports_grounds.py — 阶段5 体育运动区

数据依据(全部可复核, 不瞎编):
  · data/overpass_leisure.json —— OSM 实测 leisure=pitch / swimming_pool / track 真实轮廓
  · 400m 标准田径场几何(国际田联): 内圈半径 36.5m, 直道 84.39m, 分道宽 1.22m×8,
    起终点测量线半径 36.8m → 周长 2×84.39+2π×36.8 ≈ 400m
   · 田径场长轴=南北, 由 OSM 双向实证:
       ① 足球场轮廓 71.4m(X)×108.6m(Y), 长轴南北;
       ② 田径场看台 OSM 轮廓 bbox_c=(-456.2, 236.3) 尺寸 12.4×152.1m 长边南北。
     注: 阶段7.2 前田径场在旧区(-401.8,249.2), 批后公布总平面显示运动场实际在
     图书馆西南(-232,-157); 旧区另有 OSM soccer pitch c=(-395.0,238.2) 与看台
     id1349533815, 两处体育复合体在 OSM/规划图均真实存在, 见 build() 看台段注释。
  · 场地台面高程 = 0.85×真实 DEM + 0.15×最小二乘拟合平面, 四周设放坡过渡带接回地形,
    避免"悬空/埋没"两种穿帮。

生成对象按类别合并(单对象/类), 控制 Drawcall。
"""
import math
import json
import os
import bpy

from gdu_core_config import (DATA_DIR, RAW_DIR, terrain_h, COL_SPORTS, add_collider,
                             COLOR_TRACK, COLOR_TRACK_ALT, COLOR_TURF, COLOR_TURF_ALT,
                             COLOR_LINE_WHITE, COLOR_CLAY, COLOR_COURT_BLUE,
                             COLOR_COURT_GREEN, COLOR_COURT_RED, COLOR_DECK,
                             COLOR_POOL, COLOR_METAL)
from gdu_core_meshlib import get_collection, clear_collection, BatchMesh
from gdu_mat_pbr import pbr_mat, set_specular, set_emission

LAT0, LON0 = 23.040127, 113.389745

# 400m 标准田径场(国际田联): 内圈半径 R, 直道 S, 分道宽 LANE ×N
# 阶段7.2: 迁移前田径场在旧区, 批后公布总平面上运动场在图书馆西南
TRACK_CX, TRACK_CY = -232.0, -157.0    # = 规划图实测中心
TRACK_S, TRACK_R, TRACK_LANE, TRACK_N = 84.39, 36.5, 1.22, 8

# 绿化避让盒(供 gdu_env_greenery 使用); 碰撞盒走 gdu_core_config.add_collider 共享登记
KEEPOUT_BOXES = []


# ==================================================================== 基础工具
def _xy(lat, lon):
    return ((lon - LON0) * 111320.0 * math.cos(math.radians(LAT0)),
            (lat - LAT0) * 110540.0)


def _leisure():
    path = os.path.join(RAW_DIR, 'overpass_leisure.json')
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        d = json.load(f)
    out = []
    for e in d.get('elements', []):
        t = dict(e.get('tags', {}))
        g = e.get('geometry', [])
        if len(g) < 3:
            continue
        pts = [_xy(p['lat'], p['lon']) for p in g]
        if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 0.5:
            pts = pts[:-1]
        if len(pts) < 3:
            continue
        out.append((t, pts))
    return out


def _bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)


def _det3(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def _fit_plane(x0, x1, y0, y1, n=7):
    """最小二乘拟合 z = a + b·x + c·y (场地走向/坡度)"""
    pts = []
    for i in range(n + 1):
        for j in range(n + 1):
            x = x0 + (x1 - x0) * i / n
            y = y0 + (y1 - y0) * j / n
            pts.append((x, y, terrain_h(x, y)))
    N = len(pts)
    sx = sum(p[0] for p in pts); sy = sum(p[1] for p in pts); sz = sum(p[2] for p in pts)
    sxx = sum(p[0] * p[0] for p in pts); syy = sum(p[1] * p[1] for p in pts)
    sxy = sum(p[0] * p[1] for p in pts)
    sxz = sum(p[0] * p[2] for p in pts); syz = sum(p[1] * p[2] for p in pts)
    A = [[N, sx, sy], [sx, sxx, sxy], [sy, sxy, syy]]
    R = [sz, sxz, syz]
    D = _det3(A)
    if abs(D) < 1e-9:
        return (sz / N, 0.0, 0.0)
    coef = []
    for k in range(3):
        M = [row[:] for row in A]
        for r in range(3):
            M[r][k] = R[r]
        coef.append(_det3(M) / D)
    return tuple(coef)


def level_func(pts, w=1.0):
    """场地台面高程函数。

    场地所在区块的地形已由 gdu_core_config.PLATFORMS 整平(见那里的说明),
    因此直接采样 terrain_h 就得到一块水平台面 —— 不需要再做拟合/压平。
    w<1 时向最小二乘平面轻微过渡(仅用于边缘不规则的小场地, 一般不用)。"""
    if w >= 0.999:
        return terrain_h
    x0, x1, y0, y1 = _bbox(pts)
    a, b, c = _fit_plane(x0, x1, y0, y1)

    def zf(x, y):
        return w * terrain_h(x, y) + (1.0 - w) * (a + b * x + c * y)
    return zf


def _offset_loop(pts, d):
    """闭合环整体外扩 d(按质心径向缩放, 适合近凸场地)"""
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        L = math.hypot(dx, dy) or 1.0
        out.append((x + dx / L * d, y + dy / L * d))
    return out


# ------------------------------------------------------------ 简化几何绘制器
def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _fill(b, pts, zf, off, mat):
    b.add_ngon(pts, [zf(x, y) + off for x, y in pts], mat)


def _fill_rings(b, pts, zf, off, mat, rings=7):
    """大多边形按质心分同心环带填充: 避免长条扇形三角化在地形起伏上留下
    放射状明暗条纹(板球场 274 点尤其明显), 同时让面更贴合高程。"""
    n = len(pts)
    if n < 4:
        _fill(b, pts, zf, off, mat)
        return
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    prev = None
    for k in range(rings, 0, -1):
        s = k / float(rings)
        loop = [(cx + (x - cx) * s, cy + (y - cy) * s) for x, y in pts]
        if prev is not None:
            b.add_band(loop, prev, [zf(x, y) + off for x, y in loop],
                       [zf(x, y) + off for x, y in prev], mat, closed=True)
        prev = loop
    if prev is not None:
        _fill(b, prev, zf, off, mat)


def _disc(b, cx, cy, r, zf, off, mat, n=20):
    pts = [(cx + r * math.cos(2 * math.pi * k / n),
            cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    _fill(b, pts, zf, off, mat)


def _seg(b, p0, p1, w, zf, off, mat, ext=0.0):
    ax, ay = p0
    cx, cy = p1
    dx, dy = cx - ax, cy - ay
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    ax -= ux * ext; ay -= uy * ext
    cx += ux * ext; cy += uy * ext
    la = [(ax + nx * w / 2, ay + ny * w / 2), (cx + nx * w / 2, cy + ny * w / 2)]
    lb = [(ax - nx * w / 2, ay - ny * w / 2), (cx - nx * w / 2, cy - ny * w / 2)]
    b.add_band(la, lb, [zf(x, y) + off for x, y in la],
               [zf(x, y) + off for x, y in lb], mat, closed=False)


def _arc_pts(cx, cy, r, a0, a1, n):
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n),
             cy + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def _ring(b, cx, cy, r, w, zf, off, mat, n=48):
    """圆环线(白线): 半径 r 处宽 w 的环"""
    la = _arc_pts(cx, cy, max(0.01, r - w / 2), 0, 2 * math.pi, n)[:-1]
    lb = _arc_pts(cx, cy, r + w / 2, 0, 2 * math.pi, n)[:-1]
    b.add_band(la, lb, [zf(x, y) + off for x, y in la],
               [zf(x, y) + off for x, y in lb], mat, closed=True)


def _arc_band(b, cx, cy, r, w, a0, a1, zf, off, mat, n=24):
    la = _arc_pts(cx, cy, max(0.01, r - w / 2), a0, a1, n)
    lb = _arc_pts(cx, cy, r + w / 2, a0, a1, n)
    b.add_band(la, lb, [zf(x, y) + off for x, y in la],
               [zf(x, y) + off for x, y in lb], mat, closed=False)


# ------------------------------------------------------------ 标准田径场几何
def _stadium(cx, cy, s_len, r, n_arc=26):
    """跑道"元"形环: 两直道(s_len) + 两半圆(r)。长轴沿 Y(N-S)。"""
    pts = []
    for i in range(n_arc + 1):                      # 南半圆 东→南→西
        a = -math.pi * i / n_arc
        pts.append((cx + r * math.cos(a), cy - s_len / 2 + r * math.sin(a)))
    for i in range(1, n_arc + 1):                   # 北半圆 西→北→东
        a = -math.pi - math.pi * i / n_arc
        pts.append((cx + r * math.cos(a), cy + s_len / 2 + r * math.sin(a)))
    return pts


def _stadium_ring(b, cx, cy, s_len, r, w, zf, off, mat, n_arc=26):
    la = _stadium(cx, cy, s_len, r - w / 2, n_arc)
    lb = _stadium(cx, cy, s_len, r + w / 2, n_arc)
    b.add_band(la, lb, [zf(x, y) + off for x, y in la],
               [zf(x, y) + off for x, y in lb], mat, closed=True)


def _apron(b, inner, width, zf, z_in, mat):
    """放坡过渡带: 场地边缘 → 外围地形, 消除悬空/埋没"""
    outer = _offset_loop(inner, width)
    b.add_band(outer, inner,
               [terrain_h(x, y) - 0.06 for x, y in outer],
               [zf(x, y) + z_in for x, y in inner], mat, closed=True)


def _mark_rect(b, pts, zf, z, ln, mat):
    """沿多边形每条边画白线"""
    n = len(pts)
    for i in range(n):
        _seg(b, pts[i], pts[(i + 1) % n], ln, zf, z, mat)


# ==================================================================== 场地建造
def _build_track(b, mats):
    """标准 400m 田径场 + 足球场"""
    cx, cy = TRACK_CX, TRACK_CY
    S, R, LANE, N = TRACK_S, TRACK_R, TRACK_LANE, TRACK_N
    r_out = R + N * LANE                      # 46.26
    ref = [(cx - r_out, cy - S / 2 - r_out), (cx + r_out, cy - S / 2 - r_out),
           (cx + r_out, cy + S / 2 + r_out), (cx - r_out, cy + S / 2 + r_out)]
    zf = level_func(ref)
    zt = 0.14                                 # 场地面层相对台面抬升

    # --- 跑道面 8 条分道(交替色) ---
    for k in range(N):
        r0 = R + k * LANE
        la = _stadium(cx, cy, S, r0 + 0.01)
        lb = _stadium(cx, cy, S, r0 + LANE)
        mat = mats['track'] if k % 2 == 0 else mats['track_alt']
        b.add_band(la, lb, [zf(x, y) + zt for x, y in la],
                   [zf(x, y) + zt for x, y in lb], mat, closed=True)

    # --- 足球场草坪 ---
    infield = _stadium(cx, cy, S, R)
    _fill_rings(b, infield, zf, zt - 0.01, mats['turf'], rings=6)
    # 修剪条纹(沿 Y 每 7m 一条, 交替)
    fl, fw = 105.0, 68.0
    n_st = 15
    for i in range(n_st):
        y0 = cy - fl / 2 + fl * i / n_st
        y1 = cy - fl / 2 + fl * (i + 1) / n_st
        if i % 2 == 0:
            _fill(b, _rect(cx - fw / 2, y0, cx + fw / 2, y1), zf, zt,
                  mats['turf_alt'])
    # --- 足球白线 ---
    LZ = zt + 0.03
    ln = 0.12
    _mark_rect(b, _rect(cx - fw / 2, cy - fl / 2, cx + fw / 2, cy + fl / 2), zf, LZ, ln, mats['line'])
    _seg(b, (cx - fw / 2, cy), (cx + fw / 2, cy), ln, zf, LZ, mats['line'])
    _ring(b, cx, cy, 9.15, ln, zf, LZ, mats['line'], n=48)
    _disc(b, cx, cy, 0.2, zf, LZ, mats['line'], n=10)
    for sgn in (1, -1):
        gl = cy + sgn * fl / 2
        # 罚球区 40.32×16.5 / 球门区 18.32×5.5
        _mark_rect(b, _rect(cx - 20.16, gl, cx + 20.16, gl - sgn * 16.5), zf, LZ, ln, mats['line'])
        _mark_rect(b, _rect(cx - 9.16, gl, cx + 9.16, gl - sgn * 5.5), zf, LZ, ln, mats['line'])
        _disc(b, cx, gl - sgn * 11.0, 0.2, zf, LZ, mats['line'], n=10)
        # 罚球弧(仅罚球区外那一段)
        sp = gl - sgn * 11.0
        if sgn > 0:
            _arc_band(b, cx, sp, 9.15, ln, math.radians(217.0), math.radians(323.0), zf, LZ, mats['line'])
        else:
            _arc_band(b, cx, sp, 9.15, ln, math.radians(37.0), math.radians(143.0), zf, LZ, mats['line'])
        # 角球弧(四角, 1/4 圆)
        d = fw / 2 if sgn > 0 else fw / 2
        if sgn > 0:
            _arc_band(b, cx + fw / 2, gl, 1.0, ln, math.pi / 2, math.pi, zf, LZ, mats['line'], 8)
            _arc_band(b, cx - fw / 2, gl, 1.0, ln, 0.0, math.pi / 2, zf, LZ, mats['line'], 8)
        else:
            _arc_band(b, cx + fw / 2, gl, 1.0, ln, math.pi, math.pi * 1.5, zf, LZ, mats['line'], 8)
            _arc_band(b, cx - fw / 2, gl, 1.0, ln, math.pi * 1.5, math.pi * 2, zf, LZ, mats['line'], 8)
        # 球门(7.32m 内宽)
        for s3 in (1, -1):
            gx = cx + s3 * 3.66
            b.add_box(gx - 0.07, gl - 0.35, gx + 0.07, gl + 0.35,
                      zf(gx, gl) + zt, zf(gx, gl) + zt + 2.44, mats['metal'])
        b.add_box(cx - 3.73, gl - 0.07, cx + 3.73, gl + 0.07,
                  zf(cx, gl) + zt + 2.32, zf(cx, gl) + zt + 2.44, mats['metal'])

    # --- 分道线(9 条白线) + 内圈路缘 ---
    LZ2 = zt + 0.02
    for k in range(N + 1):
        _stadium_ring(b, cx, cy, S, R + k * LANE, 0.05, zf, LZ2, mats['line'])
    _stadium_ring(b, cx, cy, S, R - 0.08, 0.16, zf, zt + 0.06, mats['kerb'])
    # 起终点线(东直道北端, 横跨全部 8 道)
    y0 = cy + S / 2
    _seg(b, (cx + R, y0), (cx + r_out, y0), 0.14, zf, LZ2 + 0.01, mats['line'])

    # --- 四周放坡过渡带 ---
    zf_a = zt
    _apron(b, _stadium(cx, cy, S, r_out), 10.0, zf, zf_a, mats['bank'])

    KEEPOUT_BOXES.append((cx - r_out - 16, cx + r_out + 16,
                          cy - S / 2 - r_out - 16, cy + S / 2 + r_out + 16))
    # 注意: 田径场本身不加碰撞盒 —— 场地是可行走面; 看台碰撞由 _build_grandstand 提供
    return ('田径场', (cx, cy), R, S, LANE, N)


def _build_track_extras(b, mats):
    """2026-12-18 第八轮: 新田径场配套 —— 四角 18m 高杆泛光灯阵 + 东侧记分牌 + 东侧替补席。

    7.2 把田径场迁到 (-232,-157) 后一直没有看台/灯/记分牌（旧看台留在旧球场区）。
    坐标全部由 TRACK_* 常量推出，随场地迁移不变。面数 ~2.5k，并入 track 对象。
    """
    cx, cy = TRACK_CX, TRACK_CY
    S, R, LANE, N = TRACK_S, TRACK_R, TRACK_LANE, TRACK_N
    r_out = R + N * LANE
    # ---------- 1) 四角高杆灯(18.4m): 基座 + 两段收分杆 + 背板 + 4x2 泛光灯 ----------
    px0 = r_out + 12.0
    py0 = S / 2 + r_out + 8.0
    for sx in (-1, 1):
        for sy in (-1, 1):
            mx, my = cx + sx * px0, cy + sy * py0
            z = terrain_h(mx, my)
            b.add_box(mx - 0.55, my - 0.55, mx + 0.55, my + 0.55, z - 0.1, z + 0.5, mats['concrete'])
            b.add_box(mx - 0.22, my - 0.22, mx + 0.22, my + 0.22, z + 0.5, z + 11.0, mats['metal'])
            b.add_box(mx - 0.14, my - 0.14, mx + 0.14, my + 0.14, z + 11.0, z + 18.4, mats['metal'])
            vx, vy = cx - mx, cy - my
            L = math.hypot(vx, vy) or 1.0
            nx, ny = vx / L, vy / L
            tx, ty = -ny, nx
            zc = z + 18.4
            hw = 2.6

            def _q(o0, o1, half, zlo, zhi, mat):
                b.add_prism([(mx + tx * (-half) + nx * o0, my + ty * (-half) + ny * o0),
                             (mx + tx * half + nx * o0, my + ty * half + ny * o0),
                             (mx + tx * half + nx * o1, my + ty * half + ny * o1),
                             (mx + tx * (-half) + nx * o1, my + ty * (-half) + ny * o1)],
                            zlo, zhi, mat)

            _q(-0.05, 0.16, hw + 0.25, zc, zc + 0.18, mats['metal'])     # 托架
            _q(0.10, 0.24, hw, zc + 0.10, zc + 2.55, mats['led'])        # 背板
            for lx in range(4):
                for lz in range(2):
                    t0 = -hw + 0.22 + lx * ((2 * hw - 0.44) / 4.0)
                    t1 = t0 + (2 * hw - 0.44) / 4.0 - 0.14
                    z0_ = zc + 0.28 + lz * 1.06
                    b.add_prism([(mx + tx * t0 + nx * 0.25, my + ty * t0 + ny * 0.25),
                                 (mx + tx * t1 + nx * 0.25, my + ty * t1 + ny * 0.25),
                                 (mx + tx * t1 + nx * 0.40, my + ty * t1 + ny * 0.40),
                                 (mx + tx * t0 + nx * 0.40, my + ty * t0 + ny * 0.40)],
                                z0_, z0_ + 0.82, mats['flood'])

    # ---------- 2) 东侧记分牌(面板朝西, 对西看台/主席台) ----------
    sxm = cx + r_out + 11.0
    sym = cy
    z = terrain_h(sxm, sym)
    for dy in (-4.2, 4.2):
        b.add_box(sxm - 0.16, sym + dy - 0.16, sxm + 0.16, sym + dy + 0.16, z - 0.1, z + 6.2, mats['metal'])
    b.add_box(sxm - 0.12, sym - 5.4, sxm + 0.26, sym + 5.4, z + 4.4, z + 8.6, mats['led'])
    b.add_box(sxm - 0.16, sym - 5.6, sxm + 0.30, sym + 5.6, z + 8.6, z + 8.92, mats['metal'])
    b.add_box(sxm - 0.16, sym - 5.6, sxm + 0.30, sym + 5.6, z + 4.08, z + 4.40, mats['metal'])
    # 2026-12-19 第十一轮: 屏面文字改贴图字(data/signs/scoreboard.png → 2-tri 贴片,
    # 独立集合 gdu_sports_led, 由 _build_led_face() 生成) —— 退出 6 块琥珀纯色方格。
    _LED_QUAD.update(x=sxm - 0.135, y=sym, z0=z + 4.52, z1=z + 8.48, hy=5.25)

    # ---------- 3) 东侧替补席 2 座(3.8m 长, 单坡金属顶 + 座椅条) ----------
    for dy in (-24.0, 24.0):
        bx = cx + r_out + 3.0
        by = cy + dy
        bz = terrain_h(bx, by) + 0.14
        b.add_box(bx - 0.80, by - 1.95, bx + 0.80, by + 1.95, bz + 2.34, bz + 2.48, mats['metal'])
        for oy in (-1.78, 1.78):
            for ox in (-0.66, 0.66):
                b.add_box(bx + ox - 0.05, by + oy - 0.05, bx + ox + 0.05, by + oy + 0.05,
                          bz, bz + 2.34, mats['metal'])
        b.add_box(bx - 0.60, by - 1.82, bx + 0.30, by + 1.82, bz + 0.38, bz + 0.46, mats['seat'])
        b.add_box(bx - 0.64, by - 1.84, bx - 0.54, by + 1.84, bz + 0.46, bz + 0.92, mats['seat'])


def _build_grandstand(b, mats, cx, cy, w, d, levels, face_dir=1.0, roof=True):
    """看台: 阶梯座席 + 后墙 + 雨篷 + 主席台
    face_dir: 座席朝向的 X 方向(+1 = 朝东看向田径场)"""
    z0 = terrain_h(cx, cy) - 0.3
    x0, x1 = cx - w / 2, cx + w / 2
    y0, y1 = cy - d / 2, cy + d / 2
    b.add_box(x0, y0, x1, y1, z0, z0 + 1.4, mats['concrete'])
    steps = 12
    rise = 0.42
    tread = (w - 2.4) / steps
    for i in range(steps):
        if face_dir > 0:
            sx0 = x1 - 1.6 - tread * (i + 1)
            sx1 = x1 - 1.6 - tread * i
        else:
            sx0 = x0 + 1.6 + tread * i
            sx1 = x0 + 1.6 + tread * (i + 1)
        seat = mats['seat'] if i % 2 == 0 else mats['concrete']
        b.add_box(sx0, y0 + 0.4, sx1, y1 - 0.4, z0, z0 + 1.4 + rise * (i + 1), seat)
    top = z0 + 1.4 + rise * steps
    # 后墙(座席后方) + 顶部雨篷
    if face_dir > 0:
        wx0, wx1 = x0, x0 + 0.9
    else:
        wx0, wx1 = x1 - 0.9, x1
    b.add_box(wx0, y0, wx1, y1, z0, top + 3.6, mats['wall'])
    if roof:
        b.add_box(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5, top + 3.3, top + 3.8, mats['metal'])
        n_col = max(2, int(d / 10.0) + 1)
        colx = (wx1 + 0.15) if face_dir > 0 else (wx0 - 0.15)
        for k in range(n_col):
            py = y0 + 0.8 + (d - 1.6) * k / (n_col - 1)
            b.add_box(colx - 0.17, py - 0.17, colx + 0.17, py + 0.17,
                      z0 + 1.4, top + 3.4, mats['metal'])
    # 主席台(中段)
    vx0 = (x1 - 4.0) if face_dir > 0 else x0
    vx1 = (x1 - 1.4) if face_dir > 0 else (x0 + 4.0)
    b.add_box(vx0, cy - 11.0, vx1, cy + 11.0, top - 0.5, top + 0.12, mats['deck'])
    add_collider(x0, x1, y0, y1, top + 3.8, 'gdu_看台')


def _build_cricket(b, mats, pts, zf, tags):
    """板球比赛场: 真实圆形外场 + 边界线 + 中央投球道 + 三柱门"""
    _fill_rings(b, pts, zf, 0.10, mats['turf_alt'], rings=8)
    # 边界白线(近圆环, 按质心缩放)
    inner = [(x + (sum(p[0] for p in pts) / len(pts) - x) * 0.012,
              y + (sum(p[1] for p in pts) / len(pts) - y) * 0.012) for x, y in pts]
    b.add_band(pts, inner, [zf(x, y) + 0.14 for x, y in pts],
               [zf(x, y) + 0.14 for x, y in inner], mats['line'], closed=True)
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    x0, x1, y0, y1 = _bbox(pts)
    r = min(x1 - x0, y1 - y0) / 2.0
    # 中央投球道 (22.56m × 3.05m), 长轴南北
    _fill(b, _rect(cx - 1.55, cy - 11.28, cx + 1.55, cy + 11.28), zf, 0.22, mats['clay'])
    _mark_rect(b, _rect(cx - 1.63, cy - 11.36, cx + 1.63, cy + 11.36), zf, 0.24, 0.1, mats['line'])
    # 三柱门
    for sgn in (1, -1):
        gy = cy + sgn * 10.06
        for k in (-1, 0, 1):
            b.add_box(cx + k * 0.11 - 0.03, gy - 0.03, cx + k * 0.11 + 0.03, gy + 0.03,
                      zf(cx, gy) + 0.15, zf(cx, gy) + 0.86, mats['metal'])
    _apron(b, pts, 10.0, zf, 0.06, mats['bank'])
    KEEPOUT_BOXES.append((x0 - 14, x1 + 14, y0 - 14, y1 + 14))
    return ('板球比赛场', (cx, cy), r, 0, 0, 0)


def _build_pool(b, mats, pts, zf, n_lane):
    """泳池: 池岸铺装框 + 池壁 + 水面 + 泳道线"""
    x0, x1, y0, y1 = _bbox(pts)
    m = 5.0
    dk = 0.28
    # 池岸(环绕框)
    for r in (_rect(x0 - m, y0 - m, x1 + m, y0,), _rect(x0 - m, y1, x1 + m, y1 + m),
              _rect(x0 - m, y0, x0, y1), _rect(x1, y0, x1 + m, y1)):
        _fill(b, r, zf, dk, mats['deck'])
    # 池壁 + 水面: 地形已被整平、无法开挖, 故做 0.3m 池沿, 把水面垫到地坪以上
    b.add_wall(pts, [zf(x, y) + 0.06 for x, y in pts], [zf(x, y) + dk for x, y in pts], mats['poolwall'])
    _fill(b, pts, zf, 0.06, mats['pool'])
    # 泳道线
    long_axis_y = (y1 - y0) >= (x1 - x0)
    if long_axis_y:
        n = n_lane
        for k in range(1, n):
            xk = x0 + (x1 - x0) * k / n
            _seg(b, (xk, y0 + 0.6), (xk, y1 - 0.6), 0.12, zf, 0.09, mats['line'])
    else:
        n = n_lane
        for k in range(1, n):
            yk = y0 + (y1 - y0) * k / n
            _seg(b, (x0 + 0.6, yk), (x1 - 0.6, yk), 0.12, zf, 0.09, mats['line'])
    KEEPOUT_BOXES.append((x0 - m - 2, x1 + m + 2, y0 - m - 2, y1 + m + 2))


def _build_court(b, mats, pts, zf, kind, surface):
    """通用室外球场: 硬地面层 + 白色标线 + 球架/网柱
    kind: basketball / volleyball / tennis / soccer"""
    x0, x1, y0, y1 = _bbox(pts)
    if surface in ('acrylic',):
        col = mats['court_blue']
    elif surface in ('artificial_turf',):
        col = mats['court_green']
    else:
        col = mats['court_red']
    _fill_rings(b, pts, zf, 0.12, col, rings=4)
    # 外框白线(内缩 0.8m)
    bw, bh = x1 - x0, y1 - y0
    ix, iy = min(0.9, bw * 0.06), min(0.9, bh * 0.06)
    bxx0, bxx1 = x0 + ix, x1 - ix
    byy0, byy1 = y0 + iy, y1 - iy
    LZ = 0.15
    long_x = (x1 - x0) >= (y1 - y0)

    if kind == 'basketball':
        # 一或两片
        n_court = 1 if max(bw, bh) < 40 else 2
        if long_x:
            cw = (bxx1 - bxx0) / n_court
            for c in range(n_court):
                cx0 = bxx0 + c * cw
                _mark_rect(b, _rect(cx0, byy0, cx0 + cw, byy1), zf, LZ, 0.1, mats['line'])
                _seg(b, (cx0 + cw / 2, byy0), (cx0 + cw / 2, byy1), 0.1, zf, LZ, mats['line'])
                _ring(b, cx0 + cw / 2, (byy0 + byy1) / 2, 1.8, 0.1, zf, LZ, mats['line'], 24)
                for s in (0, 1):
                    ex = cx0 + cw * (0.06 if s == 0 else 0.94)
                    sx = 1 if s == 0 else -1
                    _seg(b, (ex, (byy0 + byy1) / 2 - 4.9), (ex, (byy0 + byy1) / 2 + 4.9), 0.1, zf, LZ, mats['line'])
                    a0 = 0.0 if sx > 0 else math.pi
                    _arc_band(b, ex + sx * 1.575, (byy0 + byy1) / 2, 6.75, 0.1,
                              a0 - math.pi / 2, a0 + math.pi / 2, zf, LZ, mats['line'], 20)
                    b.add_box(ex + sx * 1.2 - 0.09, (byy0 + byy1) / 2 - 0.09,
                              ex + sx * 1.2 + 0.09, (byy0 + byy1) / 2 + 0.09,
                              zf(ex, (byy0 + byy1) / 2) + 0.12, zf(ex, (byy0 + byy1) / 2) + 3.05, mats['metal'])
                    b.add_box(ex + sx * 1.2 - 0.9, (byy0 + byy1) / 2 - 0.03,
                              ex + sx * 1.2 + 0.9, (byy0 + byy1) / 2 + 0.03,
                              zf(ex, (byy0 + byy1) / 2) + 3.05, zf(ex, (byy0 + byy1) / 2) + 4.1, mats['board'])
        else:
            ch = (byy1 - byy0) / n_court
            for c in range(n_court):
                cy0 = byy0 + c * ch
                _mark_rect(b, _rect(bxx0, cy0, bxx1, cy0 + ch), zf, LZ, 0.1, mats['line'])
                _seg(b, (bxx0, cy0 + ch / 2), (bxx1, cy0 + ch / 2), 0.1, zf, LZ, mats['line'])
                _ring(b, (bxx0 + bxx1) / 2, cy0 + ch / 2, 1.8, 0.1, zf, LZ, mats['line'], 24)
                for s in (0, 1):
                    ey = cy0 + ch * (0.06 if s == 0 else 0.94)
                    sy = 1 if s == 0 else -1
                    a0 = math.pi / 2 if sy > 0 else -math.pi / 2
                    _arc_band(b, (bxx0 + bxx1) / 2, ey + sy * 1.575, 6.75, 0.1,
                              a0 - math.pi / 2, a0 + math.pi / 2, zf, LZ, mats['line'], 20)
                    b.add_box((bxx0 + bxx1) / 2 - 0.09, ey + sy * 1.2 - 0.09,
                              (bxx0 + bxx1) / 2 + 0.09, ey + sy * 1.2 + 0.09,
                              zf((bxx0 + bxx1) / 2, ey) + 0.12, zf((bxx0 + bxx1) / 2, ey) + 3.05, mats['metal'])
                    b.add_box((bxx0 + bxx1) / 2 - 0.9, ey + sy * 1.2 - 0.03,
                              (bxx0 + bxx1) / 2 + 0.9, ey + sy * 1.2 + 0.03,
                              zf((bxx0 + bxx1) / 2, ey) + 3.05, zf((bxx0 + bxx1) / 2, ey) + 4.1, mats['board'])
    else:
        _mark_rect(b, _rect(bxx0, byy0, bxx1, byy1), zf, LZ, 0.1, mats['line'])
        # 中线 + 网
        if long_x:
            mx = (bxx0 + bxx1) / 2
            _seg(b, (mx, byy0), (mx, byy1), 0.1, zf, LZ, mats['line'])
            b.add_box(mx - 0.02, (byy0 + byy1) / 2 - (byy1 - byy0) / 2 * 0.6,
                      mx + 0.02, (byy0 + byy1) / 2 + (byy1 - byy0) / 2 * 0.6,
                      zf(mx, (byy0 + byy1) / 2) + 1.5, zf(mx, (byy0 + byy1) / 2) + 1.56, mats['net'])
        else:
            my = (byy0 + byy1) / 2
            _seg(b, (bxx0, my), (bxx1, my), 0.1, zf, LZ, mats['line'])
            b.add_box((bxx0 + bxx1) / 2 - (bxx1 - bxx0) / 2 * 0.6, my - 0.02,
                      (bxx0 + bxx1) / 2 + (bxx1 - bxx0) / 2 * 0.6, my + 0.02,
                      zf((bxx0 + bxx1) / 2, my) + 1.5, zf((bxx0 + bxx1) / 2, my) + 1.56, mats['net'])
    _apron(b, pts, 5.0, zf, 0.05, mats['bank'])
    KEEPOUT_BOXES.append((x0 - 6, x1 + 6, y0 - 6, y1 + 6))


def _build_soccer_only(b, mats, pts, zf):
    """无跑道的足球场"""
    x0, x1, y0, y1 = _bbox(pts)
    _fill_rings(b, pts, zf, 0.12, mats['turf'], rings=6)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    long_y = (y1 - y0) >= (x1 - x0)
    if long_y:
        fl, fw = (y1 - y0) * 0.92, (x1 - x0) * 0.92
    else:
        fl, fw = (x1 - x0) * 0.92, (y1 - y0) * 0.92
    n_st = 11
    for i in range(n_st):
        if i % 2 == 0:
            if long_y:
                y0s = cy - fl / 2 + fl * i / n_st
                _fill(b, _rect(cx - fw / 2, y0s, cx + fw / 2, y0s + fl / n_st), zf, 0.13, mats['turf_alt'])
    LZ = 0.16
    if long_y:
        r = _rect(cx - fw / 2, cy - fl / 2, cx + fw / 2, cy + fl / 2)
        _mark_rect(b, r, zf, LZ, 0.12, mats['line'])
        _seg(b, (cx - fw / 2, cy), (cx + fw / 2, cy), 0.12, zf, LZ, mats['line'])
        _ring(b, cx, cy, 9.15, 0.12, zf, LZ, mats['line'], 40)
        for sgn in (1, -1):
            gl = cy + sgn * fl / 2
            _mark_rect(b, _rect(cx - fw * 0.30, gl, cx + fw * 0.30, gl - sgn * fl * 0.157), zf, LZ, 0.12, mats['line'])
    _apron(b, pts, 6.0, zf, 0.05, mats['bank'])
    KEEPOUT_BOXES.append((x0 - 9, x1 + 9, y0 - 9, y1 + 9))


def _build_fitness(b, mats, polys):
    """西区智能户外健身主题公园(简化): 铺装 + 器材骨架 + 慢跑环"""
    for pts in polys:
        x0, x1, y0, y1 = _bbox(pts)
        if (x1 - x0) < 8 or (y1 - y0) < 8:
            continue
        zf = level_func(pts, w=0.9)
        _fill(b, pts, zf, 0.10, mats['deck'])
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        # 器材: 立柱 + 横杆/肋
        k = 0
        for gx in range(int(x0 + 6), int(x1 - 4), 7):
            for gy in range(int(y0 + 6), int(y1 - 4), 7):
                k += 1
                if k % 3 == 0:
                    continue
                z = zf(gx, gy)
                b.add_box(gx - 0.06, gy - 0.06, gx + 0.06, gy + 0.06, z + 0.1, z + 2.1, mats['metal'])
                b.add_box(gx - 1.4, gy - 0.05, gx + 1.4, gy + 0.05, z + 2.0, z + 2.12, mats['metal'])
                if k % 3 == 1:
                    b.add_box(gx - 0.05, gy - 1.4, gx + 0.05, gy + 1.4, z + 1.2, z + 1.32, mats['metal'])
        _apron(b, pts, 4.0, zf, 0.04, mats['bank'])
        KEEPOUT_BOXES.append((x0 - 5, x1 + 5, y0 - 5, y1 + 5))


# ==================================================================== 入口
def _mats():
    m = {}
    m['track'] = pbr_mat('gdu_sp_track', COLOR_TRACK, rough=0.62, noise_scale=6.0, noise_rough=0.05)
    m['track_alt'] = pbr_mat('gdu_sp_track_alt', COLOR_TRACK_ALT, rough=0.62, noise_scale=6.0, noise_rough=0.05)
    m['line'] = pbr_mat('gdu_sp_line', COLOR_LINE_WHITE, rough=0.55)
    m['turf'] = pbr_mat('gdu_sp_turf', COLOR_TURF, rough=0.88, noise_scale=8.0, noise_rough=0.05)
    m['turf_alt'] = pbr_mat('gdu_sp_turf_alt', COLOR_TURF_ALT, rough=0.88, noise_scale=8.0, noise_rough=0.05)
    m['clay'] = pbr_mat('gdu_sp_clay', COLOR_CLAY, rough=0.9)
    m['court_blue'] = pbr_mat('gdu_sp_court_blue', COLOR_COURT_BLUE, rough=0.55)
    m['court_green'] = pbr_mat('gdu_sp_court_green', COLOR_COURT_GREEN, rough=0.6)
    m['court_red'] = pbr_mat('gdu_sp_court_red', COLOR_COURT_RED, rough=0.6)
    m['deck'] = pbr_mat('gdu_sp_deck', COLOR_DECK, rough=0.8)
    m['pool'] = pbr_mat('gdu_sp_pool', COLOR_POOL, rough=0.12, metal=0.0)
    set_specular(m['pool'].node_tree.nodes['Principled BSDF'], 0.25)
    m['poolwall'] = pbr_mat('gdu_sp_poolwall', (0.62, 0.72, 0.74, 1), rough=0.35)
    m['metal'] = pbr_mat('gdu_sp_metal', COLOR_METAL, rough=0.35, metal=0.65)
    m['net'] = pbr_mat('gdu_sp_net', (0.80, 0.81, 0.82, 1), rough=0.7)
    m['board'] = pbr_mat('gdu_sp_board', (0.86, 0.87, 0.88, 1), rough=0.4)
    m['concrete'] = pbr_mat('gdu_sp_concrete', (0.60, 0.59, 0.56, 1), rough=0.82, noise_scale=4.0)
    m['seat'] = pbr_mat('gdu_sp_seat', (0.55, 0.20, 0.16, 1), rough=0.7)
    m['wall'] = pbr_mat('gdu_sp_wall', (0.70, 0.69, 0.65, 1), rough=0.72)
    m['kerb'] = pbr_mat('gdu_sp_kerb', (0.90, 0.90, 0.88, 1), rough=0.6)
    m['bank'] = pbr_mat('gdu_sp_bank', (0.20, 0.34, 0.16, 1), rough=0.94, noise_scale=3.0)
    # 2026-12-18 第八轮: 高杆泛光灯阵(自发光) + 记分牌屏/LED 数码
    m['flood'] = pbr_mat('gdu_sp_flood', (1.0, 0.92, 0.72, 1), rough=0.35)
    set_emission(m['flood'].node_tree.nodes['Principled BSDF'], (1.0, 0.88, 0.62, 1), 7.0)
    m['led'] = pbr_mat('gdu_sp_led', (0.055, 0.065, 0.075, 1), rough=0.45)
    # 2026-12-19 第十一轮: gdu_sp_digit 纯色段码退出(屏面改贴图字 gdu_sp_led_txt)
    return m


_LED_QUAD = {}


def _build_led_face():
    """2026-12-19 第十一轮: 记分牌屏面贴图字(广东工业大学 / GDUT·大学城校区田径场)。

    贴图由 scripts/diag/gdu_gen_sign_assets.py 预生成 data/signs/scoreboard.png;
    独立集合 gdu_sports_led + 1 张 2 三角面 UV 贴片(不并入 track 合批对象, 免给
    大网格加 UV 层); 面朝西(-X)对主席台/西看台, 微自发光(1.15)在黄昏读得出。
    """
    col = get_collection('gdu_sports_led')
    clear_collection('gdu_sports_led')
    if not _LED_QUAD:
        return
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    png = os.path.join(root, 'data', 'signs', 'scoreboard.png')
    if not os.path.exists(png):
        print('[gdu_sports_grounds] scoreboard.png missing; LED text skipped')
        return
    try:
        xp, yc = _LED_QUAD['x'], _LED_QUAD['y']
        z0, z1, hy = _LED_QUAD['z0'], _LED_QUAD['z1'], _LED_QUAD['hy']
        mat = bpy.data.materials.get('gdu_sp_led_txt')
        if mat is None:
            img = bpy.data.images.load(png, check_existing=False)
            try:
                img.pack()
            except Exception:
                pass
            mat = bpy.data.materials.new('gdu_sp_led_txt')
            mat.use_nodes = True
            nt = mat.node_tree
            bsdf = nt.nodes.get('Principled BSDF')
            tex = nt.nodes.new('ShaderNodeTexImage')
            tex.location = (-360, 120)
            tex.image = img
            tex.interpolation = 'Linear'
            nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
            bsdf.inputs['Roughness'].default_value = 0.42
            for key in ('Emission Color', 'Emission'):
                if key in bsdf.inputs:
                    nt.links.new(tex.outputs['Color'], bsdf.inputs[key])
                    break
            if 'Emission Strength' in bsdf.inputs:
                bsdf.inputs['Emission Strength'].default_value = 1.15
        # 外法线 -X → 观察者右手方向 t=(0,-1): u=0 在 +Y 侧(左), u=1 在 -Y 侧(右)
        me = bpy.data.meshes.new('gdu_sp_led_txt')
        me.from_pydata([(xp, yc + hy, z0), (xp, yc - hy, z0),
                        (xp, yc - hy, z1), (xp, yc + hy, z1)], [], [(0, 1, 2, 3)])
        uvl = me.uv_layers.new(name='UVMap')
        for li, uv in enumerate(((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
            uvl.data[li].uv = uv
        me.materials.append(mat)
        ob = bpy.data.objects.new('gdu_sp_led_txt', me)
        col.objects.link(ob)
    except Exception as ex:
        print('[gdu_sports_grounds] LED text skipped: %s' % ex)


def build():
    del KEEPOUT_BOXES[:]
    _LED_QUAD.clear()
    col = get_collection(COL_SPORTS)
    clear_collection(COL_SPORTS)
    mats = _mats()
    lookup = {v.name: v for v in mats.values()}

    groups = {k: BatchMesh('gdu_sports_%s' % k) for k in
              ('track', 'grandstand', 'field', 'pool', 'court', 'fitness')}
    els = _leisure()

    # ---------- 田径场(标准几何) ----------
    info = _build_track(groups['track'], mats)
    # 第八轮: 田径场配套(四角高杆灯/记分牌/替补席) —— 随 TRACK_* 自动定位
    _build_track_extras(groups['track'], mats)

    # ---------- 看台(OSM grandstand 实测轮廓) ----------
    # id=1349533815 bbox_c=(-456.2,236.3) w=12.4 d=152.1 levels=3 — 旧田径场西看台
    #   (OSM 自身把它绑在旧 soccer pitch c=(-395.0,238.2) 旁, 距旧中心 55.9m)
    # id=1365882670 ref=BQGJ-2 bbox_c=(-844.1,113.2) w=68.1 d=67.9 levels=2 — 板球馆看台
    # id=1365879116 ref=BQGJ-1 bbox_c=(-937.8,205.7) w=104.2 d=104.0 levels=2 — 板球区主看台
    # id=1366151469 bbox_c=(-720.5,857.4) w=40.6 d=102.6 lv=1 — 北区, 落在次边界环外 102m,
    #   属规划外/待核实, 不补建(见交接文档 §5-31b).
    _build_grandstand(groups['grandstand'], mats, -456.2, 236.3, 12.4, 152.1, 3, face_dir=1.0)
    # 2026-12-19 第十八轮: 删除 (-844.1,113.2) 的 68x68m「板球馆看台」方形体量 ——
    # OSM 该 grandstand 轮廓在板球椭圆形场地内部, 旧版按方形阶梯+整片雨篷建出后
    # 覆盖了 1/4 块草坪(俯视一眼穿模); 板球场保持干净的圆形外场+边界线+投球道。
    # 第八轮: 新田径场西侧看台(7.2 迁移时旧看台留在旧球场区, 新场一直没有看台) ——
    # 前沿贴跑道外缘 x=TRACK_CX-r_out, 朝东看主席台/场地; 14.5x118m, 12 级座席+雨篷。
    _build_grandstand(groups['grandstand'], mats,
                      TRACK_CX - TRACK_R - TRACK_N * TRACK_LANE - 7.25,
                      TRACK_CY, 14.5, 118.0, 3, face_dir=1.0)
    n_gs = 2

    # ---------- OSM 场地 ----------
    n_pool = n_court = n_ball = 0
    for tags, pts in els:
        leisure = tags.get('leisure')
        sport = (tags.get('sport') or '').split(';')[0]
        x0, x1, y0, y1 = _bbox(pts)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        area = (x1 - x0) * (y1 - y0)
        # OSM 标为室内的场地(如风雨操场内的羽毛球/乒乓球)不在室外重复建
        if tags.get('indoor') == 'yes' or tags.get('covered') == 'yes':
            continue
        if leisure == 'swimming_pool':
            continue   # 泳池单独一轮处理(见下), 这里跳过
        if leisure == 'pitch' and sport == 'soccer':
            # 田径场内场的足球场已由 _build_track 绘制, 避免重复
            if math.hypot(cx - TRACK_CX, cy - TRACK_CY) < 110.0:
                continue
        zf = level_func(pts)
        if leisure == 'pitch' and sport == 'cricket':
            _build_cricket(groups['field'], mats, pts, zf, tags)
            n_court += 1
        elif leisure == 'pitch' and sport == 'soccer':
            if area > 3000:
                _build_soccer_only(groups['field'], mats, pts, zf)
                n_court += 1
        elif leisure == 'pitch' and sport == 'basketball':
            if area > 200:
                _build_court(groups['court'], mats, pts, zf, 'basketball',
                             tags.get('surface', ''))
                n_court += 1
        elif leisure == 'pitch' and sport == 'volleyball':
            if area > 300:
                _build_court(groups['court'], mats, pts, zf, 'volleyball',
                             tags.get('surface', ''))
                n_ball += 1

    # ---------- 泳池(独立一轮) ----------
    for tags, pts in els:
        if tags.get('leisure') != 'swimming_pool':
            continue
        x0, x1, y0, y1 = _bbox(pts)
        _build_pool(groups['pool'], mats, pts, level_func(pts),
                    8 if (y1 - y0) > (x1 - x0) else 10)
        n_pool += 1

    # ---------- 健身公园 ----------
    fit = [pts for tags, pts in els
           if tags.get('name', '').startswith('西区智能户外健身')
           or (tags.get('leisure') == 'pitch' and 'fitness' in (tags.get('sport') or ''))]
    if fit:
        _build_fitness(groups['fitness'], mats, fit)

    n_obj = 0
    for key, b in groups.items():
        obj = b.to_object(col, lookup)
        if obj is not None:
            n_obj += 1
    _build_led_face()
    print('[gdu_sports_grounds] 看台%d 泳池%d 场地%d 球类%d 健身公园%d -> %d对象'
          % (n_gs, n_pool, n_court, n_ball, len(fit), n_obj))
