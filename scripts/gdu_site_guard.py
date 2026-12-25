# -*- coding: utf-8 -*-
"""gdu_site_guard.py — 场地冲突防护共享工具（2026-12-19 第十八轮）

本轮用户反馈"很多地方都穿模了"后，把此前各模块各自为政的避让逻辑统一：
  · 道路走廊索引 RoadIndex：按「车行道半宽 + 人行道宽」给出点到道路带的最小间隙；
  · 道路裁剪 clipped_roads()：车行道/步道/标线在【实心建筑足迹】与【南门校前区】
    内不再绘制（旧版 OSM 人行道直接穿楼、外环西路横穿校门平台与广场）；
  · 南门校前区：新增落地平台(P_LATFORMS 见 core_config)后，广场砖/旗杆/花池/
    阻车桩统一取 gate_surface_h() 的铺装面高程，不再被地形粗网格顶穿；
  · 通用避让：PRECINCT 盒（南门平台+大阶梯 / 图书馆东广场）供树木/路灯/绿篱/
    坐凳/车棚/停车场统一避让。
"""
import math

from gdu_core_config import load_scene_data, valid_building, terrain_h

# 与 gdu_road_network.SPEC 的人行道宽度保持一致（半宽 w 已含在 road['w']）
SPEC_W = {
    'primary': 2.5, 'secondary': 2.2, 'tertiary': 2.0, 'unclassified': 1.5,
    'residential': 1.5, 'living_street': 1.5,
    'primary_link': 2.0, 'secondary_link': 2.0, 'tertiary_link': 1.5,
    'service': 0.0,
    'pedestrian': 0.0, 'footway': 0.0, 'path': 0.0, 'steps': 0.0,
    'cycleway': 0.0, 'track': 0.0,
}
WALK_ONLY = ('pedestrian', 'footway', 'path', 'steps', 'cycleway', 'track')

# ---- 南门校前区（与 gdu_detail_admin._build_south_gate 常量对齐） ----
GATE_CX, GATE_CY = 188.0, -509.0
GATE_XW, GATE_YD = 84.0, 36.0
GATE_X0, GATE_X1 = GATE_CX - GATE_XW / 2.0, GATE_CX + GATE_XW / 2.0     # 146, 230
GATE_Y0, GATE_Y1 = GATE_CY - GATE_YD / 2.0, GATE_CY + GATE_YD / 2.0     # -527, -491
GATE_Z = 2.8
PLAZA_X0, PLAZA_X1 = GATE_X0 - 36.0, GATE_X1 + 36.0                     # 110, 266
PLAZA_Y0, PLAZA_Y1 = GATE_Y0 - 64.0, GATE_Y0 - 4.0                      # -591, -531
PLAZA_STEP = 4.0
LIB_BOX = (34.0, 122.0, -74.0, 64.0)

# 放置类物件（树/路灯/绿篱/坐凳/车棚）统一避让
PRECINCT_BOXES = [
    (PLAZA_X0 - 5.0, PLAZA_X1 + 5.0, PLAZA_Y0 - 5.0, PLAZA_Y1 + 8.0),
    (GATE_X0 - 10.0, GATE_X1 + 10.0, GATE_Y0 - 8.0, GATE_Y1 + 8.0),
    (GATE_X0 - 14.0, GATE_X1 + 14.0, GATE_Y1 + 2.0, GATE_Y1 + 42.0),   # 大阶梯
    LIB_BOX,
]
# 道路几何裁剪区（南门平台/广场/阶梯）
ROAD_CUT_BOXES = [
    (PLAZA_X0 - 1.0, PLAZA_X1 + 1.0, PLAZA_Y0 - 1.0, PLAZA_Y1 + 1.0),
    (GATE_X0 - 8.0, GATE_X1 + 8.0, GATE_Y0 - 8.0, GATE_Y1 + 8.0),
    (GATE_X0 - 12.0, GATE_X1 + 12.0, GATE_Y1 + 2.0, GATE_Y1 + 42.0),
]

_CACHE = {}


def is_canopy_rec(rec):
    """与 gdu_detail_zones.build_one 的 canopy 规则一致：仅长条连廊 roof 不做实心楼。"""
    if rec.get('tag') != 'roof':
        return False
    pts = rec.get('pts') or []
    if not pts:
        return False
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    w = max(xs) - min(xs)
    d = max(ys) - min(ys)
    lv = max(1, min(int(rec.get('levels') or 4), 22))
    ratio = max(w, d) / max(1.0, min(w, d))
    return ratio >= 4.0 or lv < 5 or min(w, d) < 12.0


def in_box(x, y, box, margin=0.0):
    return (box[0] - margin <= x <= box[1] + margin and
            box[2] - margin <= y <= box[3] + margin)


def in_precinct(x, y, margin=0.0):
    for b in PRECINCT_BOXES:
        if in_box(x, y, b, margin):
            return True
    return False


def rect_dist2(x, y, box):
    dx = box[0] - x if x < box[0] else (x - box[1] if x > box[1] else 0.0)
    dy = box[2] - y if y < box[2] else (y - box[3] if y > box[3] else 0.0)
    return dx * dx + dy * dy


def gate_surface_h(x, y):
    """南门校前广场 4m 网格铺装面高程（terrain_h + 0.07，双线性插值）。"""
    n_x = int(round((PLAZA_X1 - PLAZA_X0) / PLAZA_STEP))
    n_y = int(round((PLAZA_Y1 - PLAZA_Y0) / PLAZA_STEP))
    fx = min(max((x - PLAZA_X0) / PLAZA_STEP, 0.0), n_x - 1e-6)
    fy = min(max((y - PLAZA_Y0) / PLAZA_STEP, 0.0), n_y - 1e-6)
    i = int(fx)
    j = int(fy)
    tx = fx - i
    ty = fy - j
    x0 = PLAZA_X0 + i * PLAZA_STEP
    x1 = x0 + PLAZA_STEP
    y0 = PLAZA_Y0 + j * PLAZA_STEP
    y1 = y0 + PLAZA_STEP
    z00 = terrain_h(x0, y0) + 0.07
    z10 = terrain_h(x1, y0) + 0.07
    z01 = terrain_h(x0, y1) + 0.07
    z11 = terrain_h(x1, y1) + 0.07
    return (z00 * (1 - tx) + z10 * tx) * (1 - ty) + (z01 * (1 - tx) + z11 * tx) * ty


def _pip(x, y, pts):
    c = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i][0], pts[i][1]
        x2, y2 = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def _edge_dist2(x, y, pts):
    best = 1e30
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i][0], pts[i][1]
        x2, y2 = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        if L2 < 1e-12:
            t = 0.0
        else:
            t = ((x - x1) * dx + (y - y1) * dy) / L2
            t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
        px, py = x1 + dx * t, y1 + dy * t
        d2 = (x - px) ** 2 + (y - py) ** 2
        if d2 < best:
            best = d2
    return best


def solid_buildings(data):
    """道路裁剪需要避开的实心建筑（valid、非 canopy 连廊、非看台）。"""
    key = 'solids'
    if key in _CACHE:
        return _CACHE[key]
    out = []
    for b in data.get('buildings', []):
        if not valid_building(b) or b.get('tag') == 'grandstand':
            continue
        if is_canopy_rec(b):
            continue
        pts = [tuple(p) for p in b['pts']]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        out.append({'pts': pts, 'bb': (min(xs), max(xs), min(ys), max(ys)),
                    'name': b.get('name') or ''})
    _CACHE[key] = out
    return out


def _bgrid(solids, cell=32.0, pad=24.0):
    g = {}
    for i, b in enumerate(solids):
        x0, x1, y0, y1 = b['bb']
        ix0 = int(math.floor((x0 - pad) / cell))
        ix1 = int(math.floor((x1 + pad) / cell))
        iy0 = int(math.floor((y0 - pad) / cell))
        iy1 = int(math.floor((y1 + pad) / cell))
        for ix in range(ix0, ix1 + 1):
            for iy in range(iy0, iy1 + 1):
                g.setdefault((ix, iy), []).append(i)
    return g


def _solid_blocked(x, y, pad, solids, grid, cell=32.0):
    cand = grid.get((int(math.floor(x / cell)), int(math.floor(y / cell))))
    if not cand:
        return False
    p2 = pad * pad
    for i in cand:
        b = solids[i]
        x0, x1, y0, y1 = b['bb']
        if x < x0 - pad or x > x1 + pad or y < y0 - pad or y > y1 + pad:
            continue
        if _pip(x, y, b['pts']):
            return True
        if pad > 0.0 and _edge_dist2(x, y, b['pts']) < p2:
            return True
    return False


def _dense_points(pts, step=1.5):
    """沿折线每 ≤step 采样，保留原始端点；返回 (dense_pts, seg_lengths)。"""
    dense = []
    for i in range(len(pts) - 1):
        x1, y1 = pts[i][0], pts[i][1]
        x2, y2 = pts[i + 1][0], pts[i + 1][1]
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 1e-9:
            continue
        n = max(1, int(math.ceil(L / step)))
        for k in range(n):
            t = k / n
            p = (x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
            if not dense or (abs(dense[-1][0] - p[0]) + abs(dense[-1][1] - p[1])) > 1e-6:
                dense.append(p)
    if pts:
        p = (pts[-1][0], pts[-1][1])
        if not dense or (abs(dense[-1][0] - p[0]) + abs(dense[-1][1] - p[1])) > 1e-6:
            dense.append(p)
    return dense


def clip_runs_free(pts, free_fn, step=1.5, min_len=1.5):
    """把折线按 free_fn(x,y) 裁成若干连续可用段；整条可用时原样返回 [pts]。"""
    dense = _dense_points(pts, step)
    if len(dense) < 2:
        return []
    flags = [bool(free_fn(x, y)) for x, y in dense]
    if all(flags):
        return [[tuple(p) for p in pts]]
    runs = []
    cur = []
    cur_len = 0.0
    for i, (x, y) in enumerate(dense):
        if flags[i]:
            if cur:
                cur_len += math.hypot(x - cur[-1][0], y - cur[-1][1])
            cur.append((x, y))
        else:
            if len(cur) >= 2 and cur_len >= min_len:
                runs.append(cur)
            cur = []
            cur_len = 0.0
    if len(cur) >= 2 and cur_len >= min_len:
        runs.append(cur)
    return runs


def clipped_roads():
    """返回 [(road_rec, [run_pts, ...]), ...]：已剔除穿实心建筑/穿南门校前区的段。"""
    if 'roads' in _CACHE:
        return _CACHE['roads']
    data = load_scene_data()
    solids = solid_buildings(data)
    grid = _bgrid(solids)
    out = []
    for rec in data['roads']:
        pts = [tuple(p) for p in rec['pts']]
        if len(pts) < 2:
            continue
        hw_kind = rec.get('hw')
        if hw_kind not in SPEC_W:
            continue
        hw = float(rec['w'])
        is_road = hw_kind not in WALK_ONLY
        if is_road:
            pad_solid = hw                       # 车行道：路面带不压楼
            pad_gate = hw + 0.7                  # 带路缘/人行道内沿一起避让
        else:
            pad_solid = hw + 0.05                # 步道/小径：整条宽度
            pad_gate = hw + 0.15

        def free(x, y, _pad_solid=pad_solid, _pad_gate=pad_gate):
            for box in ROAD_CUT_BOXES:
                if rect_dist2(x, y, box) < _pad_gate * _pad_gate:
                    return False
            if _solid_blocked(x, y, _pad_solid, solids, grid):
                return False
            return True

        runs = clip_runs_free(pts, free, step=1.5, min_len=1.5)
        if runs:
            out.append((rec, runs))
    _CACHE['roads'] = out
    return out


class RoadIndex:
    """裁剪后道路带的网格索引；gap(x,y) = 点到最近道路带边缘的距离(负=在带内)。"""
    def __init__(self, with_walk=True, cell=36.0):
        self.cell = cell
        self.grid = {}
        for rec, runs in clipped_roads():
            hw = float(rec['w'])
            ww = SPEC_W.get(rec.get('hw'), 0.0) if with_walk else 0.0
            half = hw + ww + 0.12
            for run in runs:
                for i in range(len(run) - 1):
                    x1, y1 = run[i]
                    x2, y2 = run[i + 1]
                    seg = (x1, y1, x2, y2, half, half * half)
                    ix0 = int(math.floor((min(x1, x2) - half) / cell))
                    ix1 = int(math.floor((max(x1, x2) + half) / cell))
                    iy0 = int(math.floor((min(y1, y2) - half) / cell))
                    iy1 = int(math.floor((max(y1, y2) + half) / cell))
                    for ix in range(ix0, ix1 + 1):
                        for iy in range(iy0, iy1 + 1):
                            self.grid.setdefault((ix, iy), []).append(seg)

    def gap(self, x, y):
        segs = self.grid.get((int(math.floor(x / self.cell)), int(math.floor(y / self.cell))))
        if not segs:
            return 1e9
        best = 1e9
        for x1, y1, x2, y2, half, h2 in segs:
            dx, dy = x2 - x1, y2 - y1
            L2 = dx * dx + dy * dy
            if L2 < 1e-12:
                d2 = (x - x1) ** 2 + (y - y1) ** 2
            else:
                t = ((x - x1) * dx + (y - y1) * dy) / L2
                t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                px, py = x1 + dx * t, y1 + dy * t
                d2 = (x - px) ** 2 + (y - py) ** 2
            g = math.sqrt(d2) - half
            if g < best:
                best = g
        return best


def get_road_index(with_walk=True):
    key = 'idx_corridor' if with_walk else 'idx_roadway'
    if key not in _CACHE:
        _CACHE[key] = RoadIndex(with_walk=with_walk)
    return _CACHE[key]


def seg_point_dist(px, py, ux, uy, half_len, tx, ty):
    """线段中点(px,py) 方向(ux,uy) 半长 half_len 到点(tx,ty)的距离。"""
    dx, dy = tx - px, ty - py
    t = dx * ux + dy * uy
    t = -half_len if t < -half_len else (half_len if t > half_len else t)
    qx, qy = px + ux * t, py + uy * t
    return math.hypot(tx - qx, ty - qy)
