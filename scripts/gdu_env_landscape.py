# -*- coding: utf-8 -*-
"""
gdu_env_landscape.py — 校园景观小品（2026-12-19 第十八轮：穿模专项修正）

  · 主干/次干道两侧：条形绿篱（6.4m 段，交替深浅绿）+ 间隔木坐凳（带靠背）
  · 图书馆东广场：6 个八角石砌花池（花丛球团）+ 4 张坐凳
  · 南门校前广场：3 支旗杆（红旗）+ 8 个花池 + 南缘阻车桩阵列
  · 主要命名楼入口前铺装带（自适应宽度、避让主入口台阶/雨篷柱/车行道）

第十八轮修正（用户反馈"很多地方都穿模"）：
  · 绿篱/坐凳不再种在人行道/路口沥青上：改到人行道外侧草地（+2.2m），并逐点校验
    所有裁剪后道路走廊、建筑、运动场、南门平台/图书馆广场、既有树与小品；
  · 入口铺装按 gdu_core_config.ENTRANCES 登记的主入口让出「台阶+雨篷柱」走廊，
    不再被台阶/支柱/门厅玻璃切穿；花池避让入口走廊/道路/树/其他花池；
  · 南门广场铺装与旗杆/花池/阻车桩统一用 gdu_site_guard.gate_surface_h 贴合砖面
    （旧版对 0.5~9.3m 山坡直接用 terrain_h+0.07，被 4m 网格铺装拦腰切穿）。
"""
import math

from gdu_core_config import (load_scene_data, terrain_h, valid_building, ENTRANCES)
from gdu_core_meshlib import get_collection, clear_collection, BatchMesh
from gdu_mat_pbr import pbr_mat, paving_mat
import gdu_sports_grounds as sports
import gdu_site_guard as guard
import gdu_env_greenery as greenery

COL = 'gdu_env_landscape'

# 已摆景观小品 (x, y, r) —— 路灯/车棚等后建模块避让用
LAND_OBSTACLES = []


def _seed(i, j, k=0):
    v = math.sin(i * 12.9898 + j * 78.233 + k * 37.719) * 43758.5453
    return v - math.floor(v)


def _in_building(x, y, blds, margin=2.0):
    for b in blds:
        xs = [p[0] for p in b['pts']]
        ys = [p[1] for p in b['pts']]
        if min(xs) - margin <= x <= max(xs) + margin and min(ys) - margin <= y <= max(ys) + margin:
            return True
    return False


def _in_sports(x, y, margin=0.0):
    for x0, x1, y0, y1 in sports.KEEPOUT_BOXES:
        if x0 - margin <= x <= x1 + margin and y0 - margin <= y <= y1 + margin:
            return True
    return False


def _obs_free(x, y, r, margin=0.0):
    """与已摆景观小品 + 树(仅树干) 不冲突。"""
    for ox, oy, orr in LAND_OBSTACLES:
        if math.hypot(x - ox, y - oy) < r + orr + margin:
            return False
    for tx, ty, tr in greenery.TREE_OBSTACLES:
        # tr 为树冠半径(≈2.9*s); 地面小品只需避开树干(0.36*s≈0.124*tr)
        if math.hypot(x - tx, y - ty) < r + 0.46 + 0.124 * tr + margin:
            return False
    return True


def _seg_obs_free(px, py, ux, uy, half, r, margin=0.0):
    """沿线段 [中心±half] 校验已摆小品与树干。"""
    for ox, oy, orr in LAND_OBSTACLES:
        if guard.seg_point_dist(px, py, ux, uy, half, ox, oy) < r + orr + margin:
            return False
    for tx, ty, tr in greenery.TREE_OBSTACLES:
        if guard.seg_point_dist(px, py, ux, uy, half, tx, ty) < r + 0.46 + 0.124 * tr + margin:
            return False
    return True


def _obox(b, cx, cy, ux, uy, L, W, z0, z1, mat):
    """沿 (ux, uy) 方向的旋转长方体（W = 横向宽度）"""
    nx, ny = -uy, ux
    hl, hw = L / 2.0, W / 2.0
    b.add_prism([(cx - ux * hl - nx * hw, cy - uy * hl - ny * hw),
                 (cx + ux * hl - nx * hw, cy + uy * hl - ny * hw),
                 (cx + ux * hl + nx * hw, cy + uy * hl + ny * hw),
                 (cx - ux * hl + nx * hw, cy - uy * hl + ny * hw)], z0, z1, mat)


def _bench(b, cx, cy, ux, uy, z, mats):
    """坐凳: 木座板 + 靠背(朝法线 +n) + 两条金属腿"""
    nx, ny = -uy, ux
    L = 1.9
    _obox(b, cx - nx * 0.05, cy - ny * 0.05, ux, uy, L, 0.52, z + 0.42, z + 0.50, mats['wood'])
    _obox(b, cx + nx * 0.24, cy + ny * 0.24, ux, uy, L, 0.09, z + 0.50, z + 0.96, mats['wood'])
    for s in (-0.72, 0.72):
        _obox(b, cx + ux * s, cy + uy * s, ux, uy, 0.12, 0.48, z - 0.25, z + 0.42, mats['metal'])


def _planter(b, cx, cy, z, r, mats, seed):
    """八角石砌花池: 石圈 + 土面 + 两团花丛(椭球)"""
    def ring(rr, n=8):
        return [(cx + rr * math.cos(2 * math.pi * k / n + 0.39),
                 cy + rr * math.sin(2 * math.pi * k / n + 0.39)) for k in range(n)]
    b.add_prism(ring(r), z - 0.24, z + 0.48, mats['stone'])
    b.add_prism(ring(r * 0.84), z + 0.48, z + 0.52, mats['soil'])
    fm = mats['flower_a'] if seed > 0.5 else mats['flower_b']
    b.add_blob(cx, cy, z + 0.76, r * 0.72, r * 0.72, 0.34, fm, rot=seed * 6.28)
    b.add_blob(cx + r * 0.28, cy - r * 0.20, z + 0.66, r * 0.46, r * 0.46, 0.26,
               mats['hedge2'], rot=seed * 3.1)


def _bollard(b, cx, cy, z, h, mats):
    b.add_box(cx - 0.08, cy - 0.08, cx + 0.08, cy + 0.08, z - 0.18, z + h, mats['metal'])
    b.add_box(cx - 0.10, cy - 0.10, cx + 0.10, cy + 0.10, z + h, z + h + 0.07, mats['stone'])


def _flagpole(b, cx, cy, z, h, mats):
    b.add_box(cx - 0.07, cy - 0.07, cx + 0.07, cy + 0.07, z - 0.18, z + h, mats['metal'])
    b.add_box(cx + 0.07, cy - 0.025, cx + 2.05, cy + 0.025, z + h - 1.55, z + h - 0.35, mats['flag'])


def _edge_info(pts, others=None):
    """主入口边 -> (边中点 x, y, 外法线 nx, ny, 长度, 切向 tx, ty)

    与 gdu_detail_zones._entrance 保持同一规则（凹多边形按绕向定外法线；优先取
    法线外 6m 内没有旁楼的开阔边里最长的一条）。
    """
    n = len(pts)
    area2 = 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    ccw = area2 > 0.0
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    self_box = (min(xs), max(xs), min(ys), max(ys))
    obox = []
    for q in (others or []):
        qs = [tuple(p) for p in q["pts"]]
        qx = [p[0] for p in qs]
        qy = [p[1] for p in qs]
        qb = (min(qx), max(qx), min(qy), max(qy))
        if qb != self_box:
            obox.append(qb)
    cand = []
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
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        cand.append((mx, my, nx, ny, L, dx / L, dy / L))
    if not cand:
        return None
    long_ = [e for e in cand if e[4] >= 11.0]

    def _open(e):
        for d in (1.5, 3.0, 4.5, 6.0):
            px, py = e[0] + e[2] * d, e[1] + e[3] * d
            for (x0, x1, y0, y1) in obox:
                if x0 - 1.0 <= px <= x1 + 1.0 and y0 - 1.0 <= py <= y1 + 1.0:
                    return False
        return True

    open_e = [e for e in long_ if _open(e)]
    return max(open_e or long_ or cand, key=lambda e: e[4])


def _paved_apron(b, rec, half_w, depth, mats, blds, ri, ent):
    """入口前铺装带: 自适应宽度, 逐格贴地铺砖; 避让旁楼/道路/南门平台/主入口走廊。
    返回 (铺出行数, 花池数)。
    """
    pts = [tuple(p) for p in rec['pts']]
    others = [q for q in blds if q is not rec]
    info = _edge_info(pts, others)
    if not info:
        return 0, 0
    ex, ey, nx, ny, L, tx, ty = info

    def _free(px, py, margin):
        if terrain_h(px, py) < 2.0:
            return False
        if _in_building(px, py, others, margin):
            return False
        return True

    n_t = int(round(2 * half_w))
    ok = []
    for i in range(n_t + 1):
        t = -half_w + 2 * half_w * i / n_t
        bx, by = ex + tx * t, ey + ty * t
        ok.append(all(_free(bx + nx * dd, by + ny * dd, 0.45) for dd in (1.5, 4.0, 8.0))
                  and not guard.in_precinct(bx + nx * 2.0, by + ny * 2.0, 0.3))
    bi, bj = 0, -1
    i = 0
    while i <= n_t:
        if not ok[i]:
            i += 1
            continue
        j = i
        while j + 1 <= n_t and ok[j + 1]:
            j += 1
        if j - i > bj - bi:
            bi, bj = i, j
        i = j + 1
    t0 = -half_w + 2 * half_w * bi / n_t + 0.6
    t1 = -half_w + 2 * half_w * bj / n_t - 0.6
    width = t1 - t0
    if width < 5.0:
        return 0, 0
    t_mid = (t0 + t1) / 2

    # 主入口走廊: 台阶伸出 ~1.7m、雨篷柱在 2.2m、雨篷外沿 2.6m → 0.2~2.55m 让空
    ent_cor = None
    if ent:
        edx, edy = ent[0] - ex, ent[1] - ey
        ed = edx * nx + edy * ny
        et = edx * tx + edy * ty
        if -1.0 <= ed <= 2.5 and abs(et) < width * 0.5 + 2.0:
            ent_cor = (et, ent[4] * 0.5 + 1.15)

    step = 4.0
    segs = max(2, int(round(width / step)))
    d_start = 1.05            # 离墙 1.05m: 避开基座/层间线脚/阳台/空调板/墙角雨篷柱
    span = max(1.0, depth - d_start)
    rows = max(1, int(round(span / step)))
    laid_rows = 0
    laid_cells = 0
    for j in range(rows):
        d0 = d_start + j * span / rows
        d1 = d_start + (j + 1) * span / rows
        row_used = False
        for k in range(segs):
            ta = t0 + width * k / segs
            tb = t0 + width * (k + 1) / segs
            da = d0
            if ent_cor and ta < ent_cor[0] + ent_cor[1] and tb > ent_cor[0] - ent_cor[1]:
                if da < 2.55:
                    da = 2.55
                if d1 - da < 0.8:
                    continue
            bad = False
            for tt, dd in ((ta, da), (tb, da), (tb, d1), (ta, d1),
                           ((ta + tb) / 2, (da + d1) / 2)):
                px = ex + tx * tt + nx * dd
                py = ey + ty * tt + ny * dd
                if not _free(px, py, 0.40):
                    bad = True
                    break
                if guard.in_precinct(px, py, 0.25) or ri.gap(px, py) < 0.25:
                    bad = True
                    break
                if not _obs_free(px, py, 0.70, 0.0):
                    bad = True
                    break
            if bad:
                continue
            row_a = [(ex + tx * tt + nx * da, ey + ty * tt + ny * da) for tt in (ta, tb)]
            row_b = [(ex + tx * tt + nx * d1, ey + ty * tt + ny * d1) for tt in (ta, tb)]
            # 抬高 0.20: 10m 粗地形网格 vs 4m 铺装采样, 6cm 会被粗面顶穿成锯齿洞
            b.add_band(row_a, row_b, [terrain_h(x, y) + 0.20 for x, y in row_a],
                       [terrain_h(x, y) + 0.20 for x, y in row_b], mats['pave'], closed=False)
            laid_cells += 1
            row_used = True
        if row_used:
            laid_rows += 1
    laid = laid_rows

    # 前场两侧对称花池: 避让入口走廊 / 道路 / 平台 / 树 / 已摆小品
    n_pl = 0
    if laid >= 2:
        for sgn in (-1, 1):
            tt = t_mid + sgn * width * 0.34
            dd = min(depth * 0.55, 7.0)
            px = ex + tx * tt + nx * dd
            py = ey + ty * tt + ny * dd
            if _in_building(px, py, others, 1.2) or terrain_h(px, py) < 2.0:
                continue
            if ri.gap(px, py) < 1.7 or guard.in_precinct(px, py, 1.0):
                continue
            if ent_cor and abs(tt - ent_cor[0]) < ent_cor[1] + 1.4 and dd < 5.0:
                continue
            if not _obs_free(px, py, 1.6, 0.25):
                continue
            _planter(b, px, py, terrain_h(px, py) + 0.06, 1.05, mats,
                     _seed(int(px), int(py), 4))
            LAND_OBSTACLES.append((px, py, 1.45))
            n_pl += 1
    return laid, n_pl


def build():
    data = load_scene_data()
    col = get_collection(COL)
    clear_collection(COL)
    LAND_OBSTACLES.clear()

    mats = {
        'hedge': pbr_mat('gdu_land_hedge', (0.045, 0.13, 0.040, 1), rough=0.92),
        'hedge2': pbr_mat('gdu_land_hedge2', (0.075, 0.185, 0.055, 1), rough=0.92),
        'stone': pbr_mat('gdu_land_stone', (0.50, 0.48, 0.44, 1), rough=0.82),
        'soil': pbr_mat('gdu_land_soil', (0.14, 0.10, 0.065, 1), rough=0.95),
        'wood': pbr_mat('gdu_land_wood', (0.34, 0.21, 0.11, 1), rough=0.75),
        'metal': pbr_mat('gdu_land_metal', (0.30, 0.32, 0.34, 1), rough=0.45, metal=0.8),
        'flower_a': pbr_mat('gdu_land_flower_a', (0.55, 0.13, 0.10, 1), rough=0.85),
        'flower_b': pbr_mat('gdu_land_flower_b', (0.62, 0.45, 0.10, 1), rough=0.85),
        'flag': pbr_mat('gdu_land_flag', (0.62, 0.06, 0.05, 1), rough=0.8),
        'pave': paving_mat('gdu_land_pave', (0.52, 0.50, 0.46, 1), (0.45, 0.43, 0.39, 1),
                           scale=0.55, rough=0.86),
    }
    ml = {m.name: m for m in mats.values()}
    blds = [b for b in data['buildings'] if valid_building(b)]
    b = BatchMesh('gdu_env_landscape')
    ri = guard.get_road_index(with_walk=True)
    n_hedge = n_bench = n_planter = n_boll = n_flag = 0

    # ---- 1) 主干/次干道绿篱 + 坐凳（人行道外侧草地: +2.2m / 坐凳再外移 ~1.5m） ----
    for rec, runs in guard.clipped_roads():
        if rec.get('hw') not in ('primary', 'secondary'):
            continue
        hw = float(rec['w'])
        ww = guard.SPEC_W.get(rec.get('hw'), 0.0)
        off = hw + ww + 2.2
        for pts in runs:
            acc = 0.0
            step = 28.0
            for i in range(len(pts) - 1):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                L = math.hypot(x2 - x1, y2 - y1)
                if L < 3.0:
                    continue
                ux, uy = (x2 - x1) / L, (y2 - y1) / L
                nx, ny = -uy, ux
                t = 0.0
                while t < L:
                    if acc >= step:
                        acc = 0.0
                        side = 1 if _seed(int(x1), int(y1), 1) > 0.5 else -1
                        px, py = x1 + ux * t + nx * off * side, y1 + uy * t + ny * off * side
                        cand_ok = (-1400 <= px <= 1000 and -700 <= py <= 1050 and n_hedge < 900)
                        if cand_ok:
                            if terrain_h(px, py) <= 2.05 or guard.in_precinct(px, py, 1.2):
                                cand_ok = False
                            elif _in_building(px, py, blds, 1.4) or _in_sports(px, py, 1.0):
                                cand_ok = False
                            else:
                                # 绿篱沿 ux 长 6.4m: 两端/中心都要离开道路走廊/建筑/平台
                                for tt in (-3.0, 0.0, 3.0):
                                    qx, qy = px + ux * tt, py + uy * tt
                                    if (ri.gap(qx, qy) < 0.60 or _in_building(qx, qy, blds, 1.0)
                                            or guard.in_precinct(qx, qy, 1.0) or _in_sports(qx, qy, 0.8)):
                                        cand_ok = False
                                        break
                            if cand_ok and not _seg_obs_free(px, py, ux, uy, 3.2, 0.46, 0.10):
                                cand_ok = False
                        if cand_ok:
                            z = terrain_h(px, py) - 0.22
                            hm = mats['hedge'] if _seed(int(px), int(py), 2) > 0.4 else mats['hedge2']
                            _obox(b, px, py, ux, uy, 6.4, 0.85, z, z + 0.72, hm)
                            n_hedge += 1
                            for tt in (-2.2, 0.0, 2.2):
                                LAND_OBSTACLES.append((px + ux * tt, py + uy * tt, 0.70))
                            if n_hedge % 4 == 0 and n_bench < 180:
                                bx, by = px + nx * side * 1.55, py + ny * side * 1.55
                                bench_ok = (ri.gap(bx, by) >= 0.95
                                            and not _in_building(bx, by, blds, 1.6)
                                            and not _in_sports(bx, by, 0.8)
                                            and not guard.in_precinct(bx, by, 1.2)
                                            and terrain_h(bx, by) > 2.0)
                                if bench_ok:
                                    for tt in (-0.65, 0.65):
                                        qx, qy = bx + ux * tt, by + uy * tt
                                        if (ri.gap(qx, qy) < 0.9 or _in_building(qx, qy, blds, 1.2)
                                                or guard.in_precinct(qx, qy, 1.0)):
                                            bench_ok = False
                                            break
                                if bench_ok and not _seg_obs_free(bx, by, ux, uy, 0.95, 0.42, 0.20):
                                    bench_ok = False
                                if bench_ok:
                                    _bench(b, bx, by, ux * side, uy * side, terrain_h(bx, by) - 0.06, mats)
                                    n_bench += 1
                                    for tt in (-0.62, 0.62):
                                        LAND_OBSTACLES.append((bx + ux * tt, by + uy * tt, 0.68))
                    t += 3.0
                    acc += 3.0

    # ---- 2) 图书馆东广场(铺装面 = terrain_h(0,0)-0.55, 单块平面) ----
    lib_z = terrain_h(0.0, 0.0) - 0.55
    for k, (px, py) in enumerate(((48, -67), (78, -67), (108, -67),
                                  (48, 57), (78, 57), (108, 57))):
        _planter(b, px, py, lib_z, 1.35, mats, _seed(k, 21))
        LAND_OBSTACLES.append((px, py, 1.75))
        n_planter += 1
    for k, (px, py, ang) in enumerate(((62, -55, 0.0), (92, -55, 0.0),
                                       (62, 45, math.pi), (92, 45, math.pi))):
        _bench(b, px, py, math.cos(ang), math.sin(ang), lib_z, mats)
        LAND_OBSTACLES.append((px, py, 0.75))
        n_bench += 1

    # ---- 3) 南门校前广场(铺装面高程 = gate_surface_h) ----
    for k, fx in enumerate((176.0, 188.0, 200.0)):
        fy = -586.0
        zs = guard.gate_surface_h(fx, fy)
        _flagpole(b, fx, fy, zs + 0.10, 9.2, mats)
        LAND_OBSTACLES.append((fx, fy, 0.35))
        n_flag += 1
    for k, (px, py) in enumerate(((124, -570), (140, -570), (236, -570), (252, -570),
                                  (124, -584), (140, -584), (236, -584), (252, -584))):
        zs = guard.gate_surface_h(px, py)
        _planter(b, px, py, zs + 0.03, 1.3, mats, _seed(k + 7, 33))
        LAND_OBSTACLES.append((px, py, 1.55))
        n_planter += 1
    for k in range(45):
        px = 116.0 + k * 3.2
        if abs(px - 188.0) < 1.8:
            continue
        py = -589.5
        zs = guard.gate_surface_h(px, py)
        _bollard(b, px, py, zs + 0.04, 0.85, mats)
        LAND_OBSTACLES.append((px, py, 0.28))
        n_boll += 1

    # ---- 4) 主要命名楼入口前铺装带 ----
    n_apron = 0
    n_apl = 0
    for nm, hw, dp in (('多功能体育馆', 12.0, 14.0), ('板球馆', 10.0, 11.0),
                       ('求是科技楼A座', 18.0, 12.0), ('求实科技楼B座', 14.0, 12.0),
                       ('公共教学楼中楼', 14.0, 11.0), ('新科技大楼', 11.0, 10.0),
                       ('文化活动中心', 13.0, 11.0), ('东区一栋', 10.0, 9.0)):
        rec = next((r for r in data['buildings'] if r.get('name') == nm), None)
        if rec is not None:
            laid, pl = _paved_apron(b, rec, hw, dp, mats, blds, ri, ENTRANCES.get(nm))
            n_apron += laid
            n_apl += pl

    obj = b.to_object(col, ml)
    print('[gdu_env_landscape] hedge=%d bench=%d planter=%d flag=%d bollard=%d apronRows=%d apronPl=%d -> %s'
          % (n_hedge, n_bench, n_planter, n_flag, n_boll, n_apron, n_apl, 'ok' if obj else 'empty'))
