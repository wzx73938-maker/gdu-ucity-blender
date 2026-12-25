# -*- coding: utf-8 -*-
"""
gdu_env_greenery.py — 周边环境补糙: 建筑散水 + 行道树/绿地点缀树 + 草地质感
低模树(合并网格, 性能友好): 阔叶团 + 棕榈两类, 沿路行植 + 绿地散植。
"""
import math
from gdu_core_config import (load_scene_data, terrain_h, DETAILED_BUILDINGS,
                             valid_building)
from gdu_core_meshlib import get_collection, clear_collection, BatchMesh
from gdu_mat_pbr import pbr_mat
import gdu_sports_grounds as sports
import gdu_site_guard as guard

COL = 'gdu_env_greenery'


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


def _in_sports(x, y):
    """运动场地(跑道/球场/泳池/板球场)范围内不种树"""
    for x0, x1, y0, y1 in sports.KEEPOUT_BOXES:
        if x0 <= x <= x1 and y0 <= y <= y1:
            return True
    return False


# 每株树 (x, y, 树冠半径) —— 供 gdu_env_landscape / gdu_env_facilities 避让 (2026-12-19)
TREE_OBSTACLES = []


def _tree(b, x, y, z, kind, s, mats, idx):
    """单棵树进批量网格; kind: 0=行道阔叶乔木(高窄) 1=大榕阔冠(低宽)

    2026-12-20 第十九轮重构: 旧版 kind1“棕榈”是 5.2m 细杆顶 6 片平拍叶, 近看像
    遮阳伞(宿舍区机位里一排平顶绿伞); 改为华南校园最常见的大榕(矮壮树干 +
    3 根气根柱 + 扁平宽冠 7 团)。阔叶冠同步加密: 2 个 80 面主团(细分二十面体)
    + 4 个 20 面侧团, 轮廓更圆润, 并有深浅叶色层次。
    """
    if kind == 0:
        trunk_h = (2.7 + _seed(idx, 2) * 0.8) * s
        b.add_box(x - 0.24 * s, y - 0.24 * s, x + 0.24 * s, y + 0.24 * s,
                  z, z + trunk_h * 0.62, mats['trunk'])
        b.add_box(x - 0.15 * s, y - 0.15 * s, x + 0.15 * s, y + 0.15 * s,
                  z + trunk_h * 0.62, z + trunk_h + 0.9 * s, mats['trunk'])
        pick = _seed(idx, 11)
        main_m = mats['leaf_b'] if pick < 0.52 else (
            mats['leaf_a'] if pick < 0.86 else mats['leaf_warm'])
        alt_m = mats['leaf_a'] if main_m is mats['leaf_b'] else mats['leaf_b']
        hi_m = mats['leaf_c']
        lo_m = mats['leaf_dark']
        cz0 = z + trunk_h
        blobs = (
            (0.05, 0.02, 0.92, 1.48, 1.08, 1, main_m),
            (0.55, -0.35, 0.52, 1.16, 0.92, 1, alt_m),
            (-1.02, 0.30, 0.70, 1.00, 0.88, 0, hi_m if _seed(idx, 12) > 0.5 else main_m),
            (0.25, 1.02, 0.66, 0.98, 0.86, 0, alt_m),
            (-0.35, -0.95, 0.58, 0.96, 0.84, 0, lo_m if _seed(idx, 13) > 0.45 else main_m),
            (1.12, 0.42, 0.52, 0.86, 0.80, 0, main_m),
        )
        for bi, (ox, oy, oz, rr, hh, sub, lm) in enumerate(blobs):
            r = rr * s * (0.86 + _seed(idx, bi) * 0.28)
            cx = x + ox * s * (0.85 + _seed(idx, bi, 2) * 0.34)
            cy = y + oy * s * (0.85 + _seed(idx, bi, 3) * 0.34)
            zc = cz0 + oz * s * (0.88 + _seed(idx, bi, 6) * 0.24)
            rz = hh * s * 0.80 * (0.9 + _seed(idx, bi, 5) * 0.22)
            b.add_blob(cx, cy, zc, r, r * (0.90 + _seed(idx, bi, 5) * 0.16), rz, lm,
                       rot=_seed(idx, bi, 4) * 6.283, sub=sub)
        return
    # kind 1: 大榕阔冠
    trunk_h = (1.9 + _seed(idx, 2) * 0.5) * s
    b.add_box(x - 0.40 * s, y - 0.40 * s, x + 0.40 * s, y + 0.40 * s,
              z, z + trunk_h, mats['trunk'])
    b.add_box(x - 0.30 * s, y - 0.30 * s, x + 0.30 * s, y + 0.30 * s,
              z + trunk_h, z + trunk_h + 1.2 * s, mats['trunk'])
    for k in range(3):
        a = _seed(idx, 30 + k) * 6.283
        rad = 1.35 * s * (0.82 + 0.30 * _seed(idx, 33 + k))
        bx, by = x + math.cos(a) * rad, y + math.sin(a) * rad
        b.add_box(bx - 0.11 * s, by - 0.11 * s, bx + 0.11 * s, by + 0.11 * s,
                  z, z + trunk_h + 0.8 * s, mats['trunk'])
    main_m = mats['leaf_a'] if _seed(idx, 11) < 0.58 else mats['leaf_b']
    hi_m = mats['leaf_b'] if main_m is mats['leaf_a'] else mats['leaf_c']
    lo_m = mats['leaf_dark']
    cz0 = z + trunk_h + 0.70 * s
    blobs = [(0.0, 0.0, 0.30, 1.85, 1.02, 1, main_m),
             (0.20, -0.15, 1.15, 1.35, 0.95, 0, hi_m)]
    for k in range(5):
        a = 6.283 * k / 5 + _seed(idx, 40) * 0.7
        rr = 1.06 + 0.26 * _seed(idx, 50 + k)
        blobs.append((math.cos(a) * 1.55, math.sin(a) * 1.55,
                      0.08 + 0.26 * _seed(idx, 60 + k), rr, 0.86, 0,
                      lo_m if k % 2 else main_m))
    for bi, (ox, oy, oz, rr, hh, sub, lm) in enumerate(blobs):
        r = rr * s * (0.88 + _seed(idx, bi, 7) * 0.24)
        cx = x + ox * s * (0.88 + _seed(idx, bi, 2) * 0.24)
        cy = y + oy * s * (0.88 + _seed(idx, bi, 3) * 0.24)
        zc = cz0 + oz * s
        rz = hh * s * 0.80
        b.add_blob(cx, cy, zc, r, r * 0.95, rz, lm, rot=_seed(idx, bi, 4) * 6.283, sub=sub)


def build():
    data = load_scene_data()
    col = get_collection(COL)
    clear_collection(COL)

    mats = {
        'trunk': pbr_mat('gdu_ev_trunk', (0.14, 0.095, 0.06, 1), rough=0.93),
        'leaf_dark': pbr_mat('gdu_ev_leaf_dark', (0.036, 0.090, 0.033, 1), rough=0.90),
        'leaf_a': pbr_mat('gdu_ev_leaf_a', (0.052, 0.125, 0.040, 1), rough=0.88),
        'leaf_b': pbr_mat('gdu_ev_leaf_b', (0.092, 0.190, 0.055, 1), rough=0.88),
        'leaf_c': pbr_mat('gdu_ev_leaf_c', (0.150, 0.245, 0.080, 1), rough=0.88),
        'leaf_warm': pbr_mat('gdu_ev_leaf_warm', (0.30, 0.25, 0.075, 1), rough=0.88),
    }
    mat_lookup = {m.name: m for m in mats.values()}
    TREE_OBSTACLES.clear()

    # ---------- 建筑散水(gdu_env_aprons)已移除 ----------
    # 2026-12-19 第十八轮: 旧版按「质心径向放大 1.6m 的整块足迹」拉成 z=terrain(cx,cy)-0.15
    # 的实心板 —— 整块压在建筑/道路/围墙/运动场/南门平台下面, 坡地上又被粗地形顶成
    # 锯齿白片(全景里大片三角碎斑)。建筑自身已有基座/铺装, 该层全部不再生成。

    bld_all = [b for b in data['buildings'] if valid_building(b)]
    ri = guard.get_road_index(with_walk=True)

    # ---------- 树木 ----------
    bt = BatchMesh('gdu_env_trees')
    n_tree = 0
    idx = 0

    def _crown_r(kind, s):
        # 第十九轮: 树冠最大水平半径(米): 阔叶 2.9*s / 大榕 3.3*s
        return (2.9 if kind == 0 else 3.3) * s

    def _tree_ok(px, py, s, min_sep, kind=0):
        if terrain_h(px, py) < 2.0:
            return False
        if guard.in_precinct(px, py, 1.6):
            return False
        # 树冠半径 + 雨篷/台阶外挑 1.6m 留距
        if _in_building(px, py, bld_all, _crown_r(kind, s) + 1.6):
            return False
        if _in_sports(px, py):
            return False
        for x0, x1, y0, y1 in sports.KEEPOUT_BOXES:
            if x0 - 1.2 <= px <= x1 + 1.2 and y0 - 1.2 <= py <= y1 + 1.2:
                return False
        if ri.gap(px, py) < 0.45 + 0.30 * s:
            return False
        r = _crown_r(kind, s)
        for ox, oy, orr in TREE_OBSTACLES:
            if math.hypot(px - ox, py - oy) < max(min_sep, 0.55 * (r + orr)):
                return False
        return True

    # 行道树: 沿裁剪后的车行道, 种在【人行道外侧草地】上(旧版种在人行道正中,
    # 树干穿过人行道/路口沥青面, 与路灯、绿篱互穿)。
    for rec, runs in guard.clipped_roads():
        hw_kind = rec.get('hw')
        if hw_kind in guard.WALK_ONLY:
            continue
        hw = float(rec['w'])
        ww = guard.SPEC_W.get(hw_kind, 0.0)
        if hw_kind in ('primary', 'secondary'):
            step = 16.0
        elif hw_kind == 'service':
            step = 26.0
        else:
            step = 20.0
        off = hw + ww + 1.15
        acc = 0.0
        for pts in runs:
            for i in range(len(pts) - 1):
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                L = math.hypot(x2 - x1, y2 - y1)
                if L < 0.5:
                    continue
                ux, uy = (x2 - x1) / L, (y2 - y1) / L
                nx, ny = -uy, ux
                t = 0.0
                while t < L:
                    if acc >= step:
                        acc = 0.0
                        side = 1 if (idx % 2 == 0) else -1
                        px = x1 + ux * t + nx * off * side
                        py = y1 + uy * t + ny * off * side
                        s = 0.75 + _seed(idx, 7) * 0.5
                        kind = 1 if _seed(idx, 3) > 0.72 else 0
                        if (-1470 <= px <= 1080 and -770 <= py <= 1120
                                and _tree_ok(px, py, s, 5.0, kind)):
                            _tree(bt, px, py, terrain_h(px, py) - 0.35, kind, s, mats, idx)
                            TREE_OBSTACLES.append((px, py, _crown_r(kind, s)))
                            n_tree += 1
                        idx += 1
                    t += 3.0
                    acc += 3.0

    # 绿地散植: 网格采样稀疏树丛; 避让道路/建筑/南门平台/图书馆广场/既有树
    for gx in range(-1220, 870, 34):
        for gy in range(-600, 900, 34):
            if _seed(gx, gy, 5) > 0.38:
                continue
            px = gx + (_seed(gx, gy, 6) - 0.5) * 30
            py = gy + (_seed(gx, gy, 7) - 0.5) * 30
            s = 0.8 + _seed(gx, gy, 9) * 0.6
            kind = 1 if _seed(gx, gy, 8) > 0.8 else 0
            if not _tree_ok(px, py, s, 6.0, kind):
                continue
            _tree(bt, px, py, terrain_h(px, py) - 0.35, kind, s, mats, idx)
            TREE_OBSTACLES.append((px, py, _crown_r(kind, s)))
            n_tree += 1
            idx += 1

    bt.to_object(col, mat_lookup)
    print('[gdu_env_greenery] trees=%d obstacles=%d' % (n_tree, len(TREE_OBSTACLES)))
