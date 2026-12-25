# -*- coding: utf-8 -*-
"""
gdu_env_facilities.py — 阶段6 校园环境设施

  ① **路灯**: 沿主/次/支路每 ~40m 交错布设(共约 700 盏)。
     灯杆 6.5~8m + 悬臂 + 暖光自发光灯头; 黄昏下靠自发光 + Bloom 出效果。
     真实点光源**限量**放在南门主轴与图书馆广场一带(≤20 盏), 否则 Eevee 帧率会垮。
  ② **公交首末站**: 规划图注 (-98,-550) 且标"已建"(campus_layout §4.1); 但 OSM 实测
     大学城外环西路是双幅车道(中心线 y=-539 / -556, 含路幅约 y -568~-527), 正好压住
     该坐标 —— 故按路侧首末站的常规做法南移到 (-98,-586), 紧贴外环西路南侧、与路面平接。
  ③ **自行车棚**: 紧邻宿舍组团与教学区(规划图仅注"多处", 位置为合理推定, 见 §5)。
  ④ **地面停车划线**: 校门附近退线区(规划图 1520 地面车位, 位置未标, 推定点)。

依赖: `data/gdu_scene_data.json` 的道路中心线(路灯沿真实路网布)。
"""
import math
import bpy

from gdu_core_config import (COL_FACILITIES, load_scene_data, terrain_h,
                             COLOR_LAMP_POLE, COLOR_LAMP_GLOW, COLOR_PARKING,
                             add_collider)
from gdu_core_meshlib import get_collection, clear_collection, BatchMesh
from gdu_mat_pbr import pbr_mat, set_emission
import gdu_sports_grounds as sports
import gdu_site_guard as guard
import gdu_env_greenery as greenery
import gdu_env_landscape as landscape

MAX_REAL_LIGHTS = 20          # 真实点光上限(Eevee 性能)
LIGHT_ENERGY = 380.0
LAMP_STEP_MAIN = 40.0
LAMP_STEP_MINOR = 46.0


def _seed(i, j, k=0):
    v = math.sin(i * 12.9898 + j * 78.233 + k * 37.719) * 43758.5453
    return v - math.floor(v)


def _in_boxes(x, y, boxes, m=1.0):
    for x0, x1, y0, y1 in boxes:
        if x0 - m <= x <= x1 + m and y0 - m <= y <= y1 + m:
            return True
    return False


def _mats():
    m = {}
    m['pole'] = pbr_mat('gdu_fac_pole', COLOR_LAMP_POLE, rough=0.42, metal=0.55)
    glow = pbr_mat('gdu_fac_glow', COLOR_LAMP_GLOW, rough=0.3)
    set_emission(glow.node_tree.nodes['Principled BSDF'], (1.0, 0.70, 0.36, 1), 8.0)
    m['glow'] = glow
    pool = pbr_mat('gdu_fac_pool', (0.62, 0.42, 0.20, 1), rough=0.9)
    set_emission(pool.node_tree.nodes['Principled BSDF'], (1.0, 0.66, 0.32, 1), 1.1)
    m['pool'] = pool
    m['canopy'] = pbr_mat('gdu_fac_canopy', (0.62, 0.63, 0.65, 1), rough=0.45, metal=0.4)
    m['conc'] = pbr_mat('gdu_fac_concrete', (0.60, 0.59, 0.56, 1), rough=0.82,
                        noise_scale=4.0)
    m['deck'] = pbr_mat('gdu_fac_deck', (0.52, 0.51, 0.48, 1), rough=0.86)
    m['line'] = pbr_mat('gdu_fac_line', COLOR_PARKING, rough=0.62)
    m['glassw'] = pbr_mat('gdu_fac_glassw', (0.55, 0.34, 0.14, 1), rough=0.3)
    set_emission(m['glassw'].node_tree.nodes['Principled BSDF'], (1.0, 0.62, 0.28, 1), 2.0)
    return m


# ------------------------------------------------------------------ 路灯
class _ObsIndex:
    """树冠/景观小品障碍空间索引（24m 格），供路灯/车棚/停车场快速避让。"""
    CELL = 24.0

    def __init__(self):
        self.g = {}
        for tx, ty, tr in greenery.TREE_OBSTACLES:
            self._add(('t', tx, ty, tr))
        for ox, oy, orr in landscape.LAND_OBSTACLES:
            self._add(('l', ox, oy, orr))

    def _add(self, e):
        _, x, y, r = e
        pad = r + 2.0
        for ix in range(int(math.floor((x - pad) / self.CELL)), int(math.floor((x + pad) / self.CELL)) + 1):
            for iy in range(int(math.floor((y - pad) / self.CELL)), int(math.floor((y + pad) / self.CELL)) + 1):
                self.g.setdefault((ix, iy), []).append(e)

    def free(self, x, y, r, tree_full=True, margin=0.0):
        ix = int(math.floor(x / self.CELL))
        iy = int(math.floor(y / self.CELL))
        for i in (ix - 1, ix, ix + 1):
            for j in (iy - 1, iy, iy + 1):
                for e in self.g.get((i, j), ()):
                    d = math.hypot(x - e[1], y - e[2])
                    if e[0] == 't':
                        req = (r + e[3] + margin) if tree_full else (r + 0.46 + 0.124 * e[3] + margin)
                    else:
                        req = r + e[3] + margin
                    if d < req:
                        return False
        return True


def _collect_lamp_sites(blds):
    """沿裁剪后的路网布灯：灯杆落在人行道靠路缘(或路侧 0.55m)，逐点校验：
    不进入车行道、不进建筑/南门平台/运动场、不与树冠/绿篱/坐凳/花池/旗杆/阻车桩相交。
    """
    sites = []
    ri_road = guard.get_road_index(with_walk=False)
    obs = _ObsIndex()
    for rec, runs in guard.clipped_roads():
        hw_kind = rec.get('hw')
        if hw_kind in ('primary', 'secondary'):
            step, h, arm = LAMP_STEP_MAIN, 8.0, 1.5
        elif hw_kind in ('tertiary', 'unclassified'):
            step, h, arm = LAMP_STEP_MINOR, 6.6, 1.3
        elif hw_kind == 'residential':
            step, h, arm = 48.0, 6.0, 1.1
        elif hw_kind == 'service':
            step, h, arm = 58.0, 5.6, 1.0
        elif hw_kind == 'pedestrian':
            step, h, arm = 62.0, 4.2, 0.75
        else:
            continue
        hw = float(rec['w'])
        ww = guard.SPEC_W.get(hw_kind, 0.0)
        for pts in runs:
            acc = 0.0
            idx = 0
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
                    t += 3.0
                    acc += 3.0
                    if acc < step:
                        continue
                    acc = 0.0
                    s0 = 1.0 if idx % 2 == 0 else -1.0
                    idx += 1
                    # 偏移: 有人行道 → 人行道靠路缘 hw+0.55；无 → 路外 0.55m
                    off0 = hw + 0.55
                    off1 = hw + ww + 0.55
                    cands = []
                    for side in (s0, -s0):
                        for off in (off0, off1 if ww > 0.1 else off0):
                            for dt in (0.0, 2.4, -2.4, 4.8, -4.8):
                                tt = t + dt
                                if tt < 0.0 or tt > L:
                                    continue
                                px = x1 + ux * tt + nx * off * side
                                py = y1 + uy * tt + ny * off * side
                                cands.append((px, py, side))
                        if cands:
                            break
                    placed = False
                    for (px, py, side) in cands[:12]:
                        if not (-1290 <= px <= 1050 and -700 <= py <= 1000):
                            continue
                        if guard.in_precinct(px, py, 0.8):
                            continue
                        if _in_boxes(px, py, blds, 1.1):
                            continue
                        if _in_boxes(px, py, sports.KEEPOUT_BOXES, 0.4):
                            continue
                        if ri_road.gap(px, py) < 0.30:          # 不在任何车行道/步道面里
                            continue
                        if not obs.free(px, py, 0.28, tree_full=True, margin=0.35):
                            continue
                        dup = False
                        for q in sites:
                            if (px - q[0]) ** 2 + (py - q[1]) ** 2 < 64.0:
                                dup = True
                                break
                        if dup:
                            continue
                        dx, dy = -nx * side, -ny * side
                        sites.append((px, py, h, dx, dy, arm))
                        obs._add(('l', px, py, 0.28))
                        placed = True
                        break
                    if not placed:
                        # 该灯位冲突（树/绿篱/建筑/路口），沿路前后各再找一次已含 dt 尝试
                        pass
    return sites


def _lamp(b, mats, x, y, z, dx, dy, h, arm_len=1.5):
    """一盏路灯: 杆 + 悬臂 + 灯头"""
    b.add_box(x - 0.11, y - 0.11, x + 0.11, y + 0.11, z, z + h, mats['pole'])
    b.add_box(x - 0.17, y - 0.17, x + 0.17, y + 0.17, z, z + 0.42, mats['conc'])
    px, py = -dy, dx
    ax0, ay0 = x + dx * 0.08, y + dy * 0.08
    ax1, ay1 = x + dx * arm_len, y + dy * arm_len
    b.add_prism([(ax0 - px * 0.06, ay0 - py * 0.06), (ax1 - px * 0.06, ay1 - py * 0.06),
                 (ax1 + px * 0.06, ay1 + py * 0.06), (ax0 + px * 0.06, ay0 + py * 0.06)],
                z + h - 0.10, z + h, mats['pole'])
    hx, hy = ax1 + dx * 0.30, ay1 + dy * 0.30
    b.add_prism([(hx - px * 0.20 - dx * 0.42, hy - py * 0.20 - dy * 0.42),
                 (hx + px * 0.20 - dx * 0.42, hy + py * 0.20 - dy * 0.42),
                 (hx + px * 0.20 + dx * 0.42, hy + py * 0.20 + dy * 0.42),
                 (hx - px * 0.20 + dx * 0.42, hy - py * 0.20 + dy * 0.42)],
                z + h - 0.26, z + h - 0.10, mats['glow'])


def _light_pool(b, mats, cx, cy, r=4.6):
    """灯下地面暖光斑(两层近似径向渐变) —— 逐顶点按 terrain_h+0.225 贴地(旧版平面
    z=terrain(中心)+0.21, 在坡地上会半埋/悬空), 用 add_ngon 扇形跟随地形。"""
    for rr, mat in ((r, mats['pool']), (r * 0.55, mats['pool'])):
        pts = [(cx + rr * math.cos(2 * math.pi * k / 16),
                cy + rr * math.sin(2 * math.pi * k / 16)) for k in range(16)]
        zs = [terrain_h(x, y) + 0.225 for x, y in pts]
        # 中心点略高于边沿顶点均值, 防凹地形反折
        zc = terrain_h(cx, cy) + 0.228
        zs = [max(z, zc) for z in zs]
        b.add_ngon(pts, zs, mat)


# ------------------------------------------------------------------ 车棚 / 公交站 / 停车
def _bike_shed(b, mats, cx, cy, w, d, ang=0.0):
    """自行车棚: 顶棚 + 立柱 + 两排车架(位置为推定)"""
    ca, sa = math.cos(ang), math.sin(ang)

    def R(dx, dy):
        return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)

    hw, hd = w / 2, d / 2
    corners = [R(-hw, -hd), R(hw, -hd), R(hw, hd), R(-hw, hd)]
    z = min(terrain_h(x, y) for x, y in corners) - 0.12
    b.add_prism(corners, z, z + 0.18, mats['deck'])
    for dx in (-hw + 0.5, hw - 0.5):
        for dy in (-hd + 0.5, hd - 0.5):
            px, py = R(dx, dy)
            b.add_box(px - 0.12, py - 0.12, px + 0.12, py + 0.12, z, z + 2.6, mats['canopy'])
            add_collider(px - 0.2, px + 0.2, py - 0.2, py + 0.2, z + 2.6, '车棚立柱')
    b.add_prism(corners, z + 2.6, z + 2.85, mats['canopy'])
    n = max(2, int(w / 0.75))
    for i in range(n):
        dx = -hw + 1.0 + (w - 2.0) * i / max(1, n - 1)
        for dy in (-hd * 0.45, hd * 0.45):
            px, py = R(dx, dy)
            b.add_box(px - 0.5, py - 0.035, px + 0.5, py + 0.035, z + 0.18, z + 0.95, mats['canopy'])


def _bus_stop(b, mats, cx, cy, w=46.0, d=14.0):
    """公交首末站: 站台 + 候车亭 + 站牌 + 车位线(位置见模块头说明)"""
    z = terrain_h(cx, cy)
    b.add_prism([(cx - w / 2, cy - d / 2), (cx + w / 2, cy - d / 2),
                 (cx + w / 2, cy + d / 2), (cx - w / 2, cy + d / 2)],
                z - 0.3, z + 0.18, mats['deck'])
    # 候车亭(北侧)
    hx, hy = cx + 6.0, cy + d / 2 - 2.4
    b.add_prism([(hx - 7, hy - 1.6), (hx + 7, hy - 1.6), (hx + 7, hy + 1.6), (hx - 7, hy + 1.6)],
                z + 0.18, z + 0.30, mats['conc'])
    for sx in (-6.2, 6.2):
        for sy in (-1.1, 1.1):
            b.add_box(hx + sx - 0.13, hy + sy - 0.13, hx + sx + 0.13, hy + sy + 0.13,
                      z + 0.2, z + 3.0, mats['canopy'])
            add_collider(hx + sx - 0.2, hx + sx + 0.2, hy + sy - 0.2, hy + sy + 0.2,
                         z + 3.0, '公交候车亭立柱')
    b.add_prism([(hx - 7.4, hy - 2.0), (hx + 7.4, hy - 2.0), (hx + 7.4, hy + 2.0), (hx - 7.4, hy + 2.0)],
                z + 3.0, z + 3.35, mats['canopy'])
    # 站牌
    # 2026-12-19 第十八轮: 站牌从北缘(紧贴外环绿道步道, 被步道穿牌)移到南缘
    sy = cy - d / 2 + 2.4
    b.add_box(cx - 14 - 0.05, sy - 0.05, cx - 14 + 0.05, sy + 0.05,
              z + 0.2, z + 3.2, mats['canopy'])
    b.add_box(cx - 14.6, sy - 0.05, cx - 12.6, sy + 0.05, z + 3.2, z + 4.4, mats['glassw'])
    # 车位划线
    for i in range(4):
        x = cx - 2.0 + i * 3.2
        b.add_box(x, cy - d / 2 + 0.8, x + 0.13, cy + d / 2 - 0.8, z + 0.19, z + 0.215, mats['line'])


def _parking(b, mats, cx, cy, rows=3, per_row=10):
    """地面停车场: 铺装 + 车位网格线(位置为推定)"""
    st_w, st_d = 2.6, 5.4
    W = per_row * st_w + 1.6
    D = rows * st_d * 2 + (rows - 1) * 6.0 + 1.6
    if cx < -1265 or cx > 1040 or cy < -690 or cy > 990:
        return
    z = terrain_h(cx, cy)
    b.add_prism([(cx - W / 2, cy - D / 2), (cx + W / 2, cy - D / 2),
                 (cx + W / 2, cy + D / 2), (cx - W / 2, cy + D / 2)],
                z - 0.28, z + 0.14, mats['deck'])
    y = cy - D / 2 + 0.8
    for r in range(rows):
        for j in range(per_row + 1):
            x = cx - W / 2 + 0.8 + j * st_w
            b.add_box(x, y, x + 0.12, y + st_d, z + 0.15, z + 0.175, mats['line'])
        b.add_box(cx - W / 2 + 0.8, y + st_d, cx + W / 2 - 0.8, y + st_d + 0.12,
                  z + 0.15, z + 0.175, mats['line'])
        y += st_d + 6.0


# ------------------------------------------------------------------ 入口
# 自行车棚(推定位置: 紧邻宿舍组团/教学区)
SHEDS = [
    (-250, 505, 24, 6, 0.0), (-60, 505, 24, 6, 0.0), (60, 560, 22, 6, 0.0),
    (-560, 640, 24, 6, 0.0), (-360, 200, 22, 6, 1.57), (300, 250, 22, 6, 1.57),
]
# 公交首末站(见模块头说明: 由规划图 (-98,-550) 南移到路侧)
BUS_XY = (-98.0, -586.0)
# 地面停车场(推定位置: 校门退线区 —— 规划图列 1520 个地面车位但未标位置)
LOTS = [
    (300, -500, 3, 12), (-45, -612, 2, 10), (640, 40, 2, 10), (-760, 420, 2, 8),
]


def _rect_samples(cx, cy, w, d, ang, step=2.6):
    ca, sa = math.cos(ang), math.sin(ang)
    hw, hd = w / 2.0, d / 2.0
    nx = max(2, int(round(w / step)))
    ny = max(2, int(round(d / step)))
    out = []
    for i in range(nx + 1):
        lx = -hw + w * i / nx
        for j in range(ny + 1):
            ly = -hd + d * j / ny
            if i in (0, nx) or j in (0, ny) or (i % 2 == 0 and j % 2 == 0):
                out.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
    return out


def _rect_free(px, py, w, d, ang, blds, ri, obs, tree_full, margin):
    for (qx, qy) in _rect_samples(px, py, w, d, ang):
        if guard.in_precinct(qx, qy, margin):
            return False
        if _in_boxes(qx, qy, blds, margin):
            return False
        if _in_boxes(qx, qy, sports.KEEPOUT_BOXES, margin):
            return False
        if ri.gap(qx, qy) < margin + 0.55:
            return False
        if not obs.free(qx, qy, 0.35, tree_full=tree_full, margin=margin):
            return False
    # 地块内各点地形高差过大不铺(防平面板悬空/埋坡)
    zs = [terrain_h(qx, qy) for qx, qy in _rect_samples(px, py, w, d, ang, step=4.0)]
    if max(zs) - min(zs) > 0.55:
        return False
    return True


def _find_rect(cx0, cy0, w, d, ang, blds, ri, obs, tree_full, margin, max_ring=8, step=4.0):
    for ring in range(max_ring + 1):
        for dx in range(-ring, ring + 1):
            for dy in range(-ring, ring + 1):
                if max(abs(dx), abs(dy)) != ring:
                    continue
                cx, cy = cx0 + dx * step, cy0 + dy * step
                if _rect_free(cx, cy, w, d, ang, blds, ri, obs, tree_full, margin):
                    return cx, cy
    return None


def build():
    data = load_scene_data()
    col = get_collection(COL_FACILITIES)
    clear_collection(COL_FACILITIES)
    mats = _mats()
    lookup = {v.name: v for v in mats.values()}

    blds = []
    for bd in data['buildings']:
        xs = [p[0] for p in bd['pts']]
        ys = [p[1] for p in bd['pts']]
        blds.append((min(xs), max(xs), min(ys), max(ys)))

    ri = guard.get_road_index(with_walk=True)
    obs = _ObsIndex()

    # ---- 路灯 ----
    road_b = BatchMesh('gdu_fac_lamps')
    sites = _collect_lamp_sites(blds)
    for (x, y, h, dx, dy, arm) in sites:
        _lamp(road_b, mats, x, y, terrain_h(x, y) - 0.05, dx, dy, h, arm)

    # 真实点光: 只放在南门主轴 + 图书馆广场一带(限量, 保帧率)
    focus = [(184.0, -548.0), (0.0, 0.0), (184.0, -430.0)]
    picked = []
    for s in sites:
        d = min(math.hypot(s[0] - fx, s[1] - fy) for fx, fy in focus)
        picked.append((d, s))
    picked.sort(key=lambda t: t[0])
    real = [s for _d, s in picked[:MAX_REAL_LIGHTS]]
    pool_b = BatchMesh('gdu_fac_lamp_pool')
    n_pool = 0
    for (x, y, h, dx, dy, arm) in real:
        px, py = x + dx * 1.7, y + dy * 1.7
        # 光斑不压进建筑/南门平台
        if _in_boxes(px, py, blds, 3.0) or guard.in_precinct(px, py, 0.5):
            continue
        _light_pool(pool_b, mats, px, py)
        n_pool += 1
    for i, (x, y, h, dx, dy, arm) in enumerate(real):
        ld = bpy.data.lights.new('gdu_lamp_light_%02d' % i, 'POINT')
        ld.energy = LIGHT_ENERGY
        ld.color = (1.0, 0.70, 0.40)
        ld.shadow_soft_size = 1.6
        ld.use_shadow = False   # 阶段7.3: 20 盏点光阴影 = 每帧 120 面 cube shadow, 关掉;
        ob = bpy.data.objects.new('gdu_lamp_light_%02d' % i, ld)
        col.objects.link(ob)
        ob.location = (x + dx * 1.5, y + dy * 1.5, terrain_h(x, y) + h - 0.25)

    # ---- 车棚: 原推定位置多数压路/压楼(第二饭堂/教学楼/道路) → 就近找空地 ----
    shed_b = BatchMesh('gdu_fac_sheds')
    n_shed_ok = 0
    shed_rects = []
    for (cx, cy, w, d, ang) in SHEDS:
        hit = _find_rect(cx, cy, w, d, ang, blds, ri, obs, tree_full=True,
                         margin=1.2, max_ring=7, step=4.0)
        if hit is None:
            continue
        nx, ny = hit
        _bike_shed(shed_b, mats, nx, ny, w, d, ang)
        shed_rects.append((nx, ny, w, d, ang))
        n_shed_ok += 1

    # ---- 公交首末站: 平台固定位置若压步道/道路带, 沿路侧小范围挪位 ----
    bus_b = BatchMesh('gdu_fac_bus')
    bus_xy = None
    for dy in (0.0, -2.5, -5.0, -7.5, 2.5, -10.0):
        bx, by = BUS_XY[0], BUS_XY[1] + dy
        if _rect_free(bx, by, 46.0, 14.0, 0.0, blds, ri, obs, tree_full=True, margin=0.8):
            bus_xy = (bx, by)
            break
    if bus_xy is None:
        bus_xy = BUS_XY
    _bus_stop(bus_b, mats, bus_xy[0], bus_xy[1], 46.0, 14.0)

    # ---- 地面停车场: 原 4 处多在建筑/道路/运动场/坡地上 → 逐处找平地, 找不到就不放 ----
    park_b = BatchMesh('gdu_fac_park')
    n_lot_ok = 0
    for (cx, cy, rows, per_row) in LOTS:
        W = per_row * 2.6 + 1.6
        D = rows * 5.4 * 2 + (rows - 1) * 6.0 + 1.6
        hit = _find_rect(cx, cy, W, D, 0.0, blds, ri, obs, tree_full=False,
                         margin=1.2, max_ring=6, step=4.0)
        if hit is None:
            continue
        nx, ny = hit
        _parking(park_b, mats, nx, ny, rows, per_row)
        n_lot_ok += 1

    n = 0
    for b in (road_b, pool_b, shed_b, bus_b, park_b):
        if b.to_object(col, lookup) is not None:
            n += 1
    print('[gdu_env_facilities] 路灯%d(真实点光%d 光斑%d) 车棚%d/%d 公交站1@(%.1f,%.1f) 停车场%d/%d -> %d对象'
          % (len(sites), len(real), n_pool, n_shed_ok, len(SHEDS), bus_xy[0], bus_xy[1],
             n_lot_ok, len(LOTS), n))
