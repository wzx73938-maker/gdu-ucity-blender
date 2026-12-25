# -*- coding: utf-8 -*-
"""
gdu_road_network.py — 主路网(真实 OSM 中心线走向) + 路面 / 人行道 / 路缘石 / 车道标线

走向 = OSM 实测中心线(真实值); 宽度按等级估算(见 campus_layout.md §6, 待核实)。
本轮(阶段5)改进: 原路面只有一层深色沥青, 在黄昏草地上几乎看不见 ——
  ① 车行道抬到 +0.12m 并略微提亮; ② 两侧加人行道(浅灰混凝土)与路缘石;
  ③ 主/次干道加白色中心虚线与车道边线; ④ 全部合并进 BatchMesh, 大幅降 Drawcall。
"""
import math
from gdu_core_config import (COL_ROADS, load_scene_data, terrain_h,
                             COLOR_ROAD, COLOR_PATH)
from gdu_core_meshlib import get_collection, clear_collection, make_material, BatchMesh
from gdu_mat_pbr import pbr_mat
import gdu_site_guard as guard

# 等级 → (是否沥青车行道, 人行道宽, 有无中心线, 有无边线, 面层抬升)
# 阶段6: 补 *_link 匝道与步行/自行车网络(共 ~1780 段, 之前整段缺失)
SPEC = {
    'primary':      (True, 2.5, True, True, 0.12),
    'secondary':    (True, 2.2, True, True, 0.12),
    'tertiary':     (True, 2.0, False, False, 0.12),
    'unclassified': (True, 1.5, False, False, 0.12),
    'residential':  (True, 1.5, False, False, 0.12),
    'living_street': (True, 1.5, False, False, 0.12),
    'primary_link':  (True, 2.0, True, False, 0.12),
    'secondary_link': (True, 2.0, True, False, 0.12),
    'tertiary_link': (True, 1.5, False, False, 0.12),
    'service':      (True, 0.0, False, False, 0.12),
    'pedestrian':   (False, 0.0, False, False, 0.115),
    'footway':      (False, 0.0, False, False, 0.105),
    'path':         (False, 0.0, False, False, 0.105),
    'steps':        (False, 0.0, False, False, 0.105),
    'cycleway':     (False, 0.0, False, False, 0.105),
    'track':        (False, 0.0, False, False, 0.105),
}
# 步道/小径不算"车行道", 用铺装材质
WALK_KINDS = ('pedestrian', 'footway', 'path', 'steps', 'cycleway', 'track')

Z_ASPHALT = 0.12
Z_MARK = 0.155
Z_WALK = 0.185
Z_CURB = 0.225
LW = 0.13          # 标线宽
DASH, GAP = 4.0, 6.0


def _offset_poly(pts, d):
    """折线沿左法线整体偏移 d(米)"""
    n = len(pts)
    out = []
    for i, (x, y) in enumerate(pts):
        if i == 0:
            dx, dy = pts[1][0] - x, pts[1][1] - y
        elif i == n - 1:
            dx, dy = x - pts[-2][0], y - pts[-2][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        L = math.hypot(dx, dy) or 1.0
        out.append((x - dy / L * d, y + dx / L * d))
    return out


def _zs(pts, off):
    return [terrain_h(x, y) + off for x, y in pts]


def _dash_polys(pts, dash=DASH, gap=GAP):
    """把折线切成虚线小段(返回 [[(x,y)...], ...])"""
    out = []
    acc = 0.0
    cur = [pts[0]]
    on = True
    t = 0.0
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        seg = math.hypot(x2 - x1, y2 - y1)
        if seg < 1e-6:
            continue
        ux, uy = (x2 - x1) / seg, (y2 - y1) / seg
        while t < seg:
            period = dash if on else gap
            need = period - acc
            step = min(need, seg - t)
            t += step
            acc += step
            px, py = x1 + ux * t, y1 + uy * t
            cur.append((px, py))
            if acc >= period - 1e-6:
                if on and len(cur) >= 2:
                    out.append(cur)
                cur = [(px, py)]
                on = not on
                acc = 0.0
        t = 0.0
    if on and len(cur) >= 2:
        out.append(cur)
    return out


def build():
    data = load_scene_data()
    col = get_collection(COL_ROADS)
    clear_collection(COL_ROADS)

    mats = {
        'road': pbr_mat('gdu_mat_road_asphalt', COLOR_ROAD, rough=0.8,
                        noise_scale=9.0, noise_rough=0.05),
        'path': pbr_mat('gdu_mat_road_path', (0.32, 0.32, 0.30, 1), rough=0.9,
                        noise_scale=12.0, noise_rough=0.05),
        'walk': pbr_mat('gdu_mat_walk', (0.36, 0.35, 0.33, 1), rough=0.88),
        'curb': pbr_mat('gdu_mat_curb', (0.40, 0.40, 0.38, 1), rough=0.85),
        'mark': pbr_mat('gdu_mat_mark', (0.86, 0.86, 0.82, 1), rough=0.62),
    }
    lookup = {v.name: v for v in mats.values()}
    b = BatchMesh('gdu_roads_all')

    n_road = n_path = n_walk = n_dash = 0
    # 2026-12-19 第十八轮: 道路先按「实心建筑足迹 + 南门校前区」裁剪 ——
    # 旧版 642 条路(含 432 条 footway)中心线直接穿楼, 外环西路横穿南门平台/广场。
    for r, runs in guard.clipped_roads():
        hw = float(r['w'])
        spec = SPEC.get(r['hw'])
        if spec is None:
            continue
        is_road, w_walk, has_ctr, has_edge, zc = spec
        z_surf = zc
        surf_mat = mats['road'] if is_road else mats['path']
        drawn = False
        for pts in runs:
            if len(pts) < 2:
                continue
            # 第20轮: 裁剪后残留的孤立短 run(<20m 车道/<14m 步道)不画 —— 否则地面上
            # 散落一截截孤立的灰路条+两侧人行道白框(教学区机位实测像碎布条)。
            _rlen = sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
                        for i in range(len(pts) - 1))
            if _rlen < (20.0 if is_road else 14.0):
                continue
            drawn = True
            # ---- 车行道 / 步道面 ----
            right = _offset_poly(pts, -hw)
            left = _offset_poly(pts, hw)
            b.add_band(left, right, _zs(left, z_surf), _zs(right, z_surf),
                       surf_mat, closed=False)

            # ---- 人行道 + 路缘石(仅宽路) ----
            if w_walk > 0:
                for sgn in (1.0, -1.0):
                    wi = _offset_poly(pts, sgn * (hw - 0.3))
                    wo = _offset_poly(pts, sgn * (hw + w_walk))
                    if sgn > 0:
                        b.add_band(wo, wi, _zs(wo, Z_WALK), _zs(wi, Z_WALK), mats['walk'], closed=False)
                    else:
                        b.add_band(wi, wo, _zs(wi, Z_WALK), _zs(wo, Z_WALK), mats['walk'], closed=False)
                    ci = _offset_poly(pts, sgn * (hw - 0.08))
                    co = _offset_poly(pts, sgn * (hw + 0.34))
                    if sgn > 0:
                        b.add_band(co, ci, _zs(co, Z_CURB), _zs(ci, Z_CURB), mats['curb'], closed=False)
                    else:
                        b.add_band(ci, co, _zs(ci, Z_CURB), _zs(co, Z_CURB), mats['curb'], closed=False)

            # ---- 标线 ----
            if has_ctr and hw >= 3.0:
                for seg in _dash_polys(pts):
                    a = _offset_poly(seg, LW / 2)
                    c = _offset_poly(seg, -LW / 2)
                    b.add_band(a, c, _zs(a, Z_MARK), _zs(c, Z_MARK), mats['mark'], closed=False)
                    n_dash += 1
            if has_edge and hw >= 5.0:
                for sgn in (1.0, -1.0):
                    a = _offset_poly(pts, sgn * (hw - 0.5) + LW / 2)
                    c = _offset_poly(pts, sgn * (hw - 0.5) - LW / 2)
                    b.add_band(a, c, _zs(a, Z_MARK), _zs(c, Z_MARK), mats['mark'], closed=False)
        if drawn:
            if is_road:
                n_road += 1
            else:
                n_path += 1
            if w_walk > 0:
                n_walk += 1

    obj = b.to_object(col, lookup)
    if obj is not None:
        obj['gdu_kind'] = 'roads'
    print('[gdu_road_network] 车行道=%d 步道/小径=%d 含人行道=%d 虚线段=%d -> 1对象'
          % (n_road, n_path, n_walk, n_dash))
