# -*- coding: utf-8 -*-
"""
gdu_collision_setup.py — 围墙 + 碰撞体

- 每栋楼: 足迹 AABB 柱体(线框调试对象)
- **围墙: 校区边界沿线实体栏杆围墙**(阶段6 新增可见几何: 混凝土基座 + 立柱 +
  三道横杆), 校门处留缺口。此前围墙只写碰撞数据、渲染里完全看不到 —— 校区没有
  边界感, 这也是"模型不全"的一部分。
- 各模块(看台/南门立柱/灯杆…)登记的附带碰撞盒从 gdu_core_config.EXTRA_COLLIDERS 取。

碰撞数据写入 data/gdu_colliders.json, 供 gdu_camera_fps 读取。
"""
import json

import gdu_core_config as cfg
from gdu_core_config import (COL_COLLISION, load_scene_data, terrain_h,
                             COLLIDER_DATA, valid_building, base_z)
from gdu_core_meshlib import (get_collection, clear_collection, make_material,
                              extrude_polygon, BatchMesh)
from gdu_mat_pbr import pbr_mat
import gdu_site_guard as guard
import gdu_sports_grounds as sports

# 校门(围墙缺口), 见 campus_layout.md §5
# 南出入口半径 30→40m: 南门顶棚半宽 42m(x[146,230]), 门卫房/校名石都在缺口附近,
# 30m 时东侧立柱与校名石仍会留下可钻的窄缝(实测缺口 x[172,203] 居中 187.5)。
GATES = [
    ('南出入口', 188.0, -509.0, 40.0),   # 门垛 x=188(南门平台中心), 半径 40 覆盖顶棚
    ('西北校门', -996.0, 272.0, 22.0),
    ('西区北门', -834.0, 775.0, 18.0),
    ('东出入口', 547.0, 154.0, 22.0),
    ('东北出入口', 132.0, 401.0, 18.0),
]
WALL_H = 2.15          # 围墙总高(米)
POST_STEP = 3.8        # 立柱间距


def _near_gate(x, y, radius):
    for _, gx, gy, gr in GATES:
        if (x - gx) ** 2 + (y - gy) ** 2 < (radius + gr) ** 2:
            return True
    return False


def _fence(b, mats, x1, y1, x2, y2, z0):
    """一段栏杆围墙: 基座 + 立柱 + 三道横杆"""
    dx, dy = x2 - x1, y2 - y1
    L = (dx * dx + dy * dy) ** 0.5
    if L < 0.6:
        return 0
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    e = 0.09

    def band(off, z, h, mat, half):
        b.add_prism([(x1 + nx * (off + half), y1 + ny * (off + half)),
                     (x2 + nx * (off + half), y2 + ny * (off + half)),
                     (x2 + nx * (off - half), y2 + ny * (off - half)),
                     (x1 + nx * (off - half), y1 + ny * (off - half))],
                    z, z + h, mat)

    band(0.0, z0, 0.52, mats['base'], 0.24)              # 混凝土基座
    for z in (0.92, 1.46, 1.96):                          # 三道横杆
        band(0.0, z0 + z, 0.085, mats['bar'], e)
    n = max(1, int(L / POST_STEP))
    for k in range(n + 1):
        t = k / n
        px, py = x1 + dx * t, y1 + dy * t
        b.add_box(px - 0.085, py - 0.085, px + 0.085, py + 0.085,
                  z0, z0 + WALL_H, mats['post'])
    return 1


def _footprint_rects(pts, min_w=0.05):
    """凹多边形 footprint → 若干轴对齐矩形 [x0,x1,y0,y1](精确覆盖内部)

    2026-12-19 第十五轮: 按多边形顶点 x 切片, 每片取竖线与各边交点成对得 y 区间,
    再反复合并等 y 的左右相邻/等 x 的上下相邻矩形, 把盒数压到可接受范围。
    """
    n = len(pts)
    if n < 3:
        return []
    ux = sorted(set(round(q[0], 3) for q in pts))
    out = []
    for a, b in zip(ux[:-1], ux[1:]):
        if b - a < min_w:
            continue
        xm = (a + b) * 0.5
        cut = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (x1 <= xm < x2) or (x2 <= xm < x1):
                cut.append(y1 + (y2 - y1) * (xm - x1) / (x2 - x1))
        cut.sort()
        for k in range(0, len(cut) - 1, 2):
            if cut[k + 1] - cut[k] > min_w:
                out.append([a, b, cut[k], cut[k + 1]])
    changed = True
    while changed:
        changed = False
        res = []
        used = [False] * len(out)
        for i in range(len(out)):
            if used[i]:
                continue
            r = out[i]
            for j in range(i + 1, len(out)):
                if used[j]:
                    continue
                q = out[j]
                if abs(r[1] - q[0]) < 0.02 and abs(r[2] - q[2]) < 0.02 and abs(r[3] - q[3]) < 0.02:
                    r = [r[0], q[1], r[2], r[3]]
                    used[j] = True
                    changed = True
                elif abs(q[1] - r[0]) < 0.02 and abs(r[2] - q[2]) < 0.02 and abs(r[3] - q[3]) < 0.02:
                    r = [q[0], r[1], r[2], r[3]]
                    used[j] = True
                    changed = True
                elif abs(r[3] - q[2]) < 0.02 and abs(r[0] - q[0]) < 0.02 and abs(r[1] - q[1]) < 0.02:
                    r = [r[0], r[1], r[2], q[3]]
                    used[j] = True
                    changed = True
                elif abs(q[3] - r[2]) < 0.02 and abs(r[0] - q[0]) < 0.02 and abs(r[1] - q[1]) < 0.02:
                    r = [r[0], r[1], q[2], r[3]]
                    used[j] = True
                    changed = True
            used[i] = True
            res.append(r)
        out = res
    return out


def build():
    data = load_scene_data()
    col = get_collection(COL_COLLISION)
    clear_collection(COL_COLLISION)
    mat_wall = make_material('gdu_mat_wall', cfg.COLOR_WALL, rough=0.9)

    mats = {
        'base': pbr_mat('gdu_fence_base', cfg.COLOR_FENCE_BASE, rough=0.82,
                        noise_scale=5.0),
        'post': pbr_mat('gdu_fence_post', cfg.COLOR_FENCE_POST, rough=0.42, metal=0.5),
        'bar': pbr_mat('gdu_fence_bar', cfg.COLOR_FENCE_BAR, rough=0.44, metal=0.45),
    }
    lookup = {v.name: v for v in mats.values()}
    fence = BatchMesh('gdu_fence_railing')

    boxes = []   # [xmin,xmax,ymin,ymax,zmax, tag]
    walls = []   # [[x1,y1,x2,y2], ...]

    # ---------------- 建筑碰撞(轮廓切条矩形分解; 第十五轮) ----------------
    # 旧版每栋只出一个足迹 AABB —— 凹形(L/U/带缺口/弧形)楼的内院/凹口被整块封死
    # (看着敞开的院子走不进去=隐形墙)。改为按轮廓分解成轴对齐矩形: 碰撞逐矩形登记,
    # 线框也逐矩形(仍是每栋 1 个对象, WIRE, hide_render 不参与渲染)。
    for b in data['buildings']:
        if b.get('tag') == 'grandstand':
            continue   # 看台碰撞盒由 gdu_sports_grounds 提供(含阶梯/雨篷真实高度)
        if not valid_building(b):
            continue   # OSM 异常超大轮廓: 否则会把南门起步点整个包进碰撞盒
        pts = [tuple(p) for p in b['pts']]
        z0 = base_z(b)
        z1 = z0 + float(b['h']) + 0.5
        w = 0.12
        rects = _footprint_rects(pts)
        if not rects:
            continue
        bm = BatchMesh('gdu_col_bld_%s' % (b['name'][:10] or 'x'))
        for (rx0, rx1, ry0, ry1) in rects:
            bm.add_prism([(rx0 - w, ry0 - w), (rx1 + w, ry0 - w),
                          (rx1 + w, ry1 + w), (rx0 - w, ry1 + w)], z0, z1, mat_wall)
            boxes.append([round(rx0, 2), round(rx1, 2), round(ry0, 2), round(ry1, 2),
                          round(z1, 2), b['name'] or b['tag']])
        obj = bm.to_object(col, {'gdu_mat_wall': mat_wall})
        if obj is not None:
            obj.display_type = 'WIRE'
            obj.hide_render = True

    # ---------------- 围墙(实体 + 碰撞) ----------------
    # 2026-12-19 第十八轮: 旧版沿 OSM boundary 整段拉墙 —— 边界在几处穿过建筑/道路,
    # 围墙直接从楼里穿出、横在车行道上(2355 个与建筑相交面 / 1725 个与道路相交面)。
    # 改为逐段按「不撞建筑(留 0.7m) / 不进道路走廊(含人行道) / 不进南门平台」裁剪。
    boundary = data['boundary']
    n_wall = 0
    ri_corr = guard.get_road_index(with_walk=True)
    bd_boxes = []
    for bd in data['buildings']:
        if not valid_building(bd):
            continue
        if guard.is_canopy_rec(bd):
            continue
        bx = [p[0] for p in bd['pts']]
        by = [p[1] for p in bd['pts']]
        bd_boxes.append((min(bx), max(bx), min(by), max(by)))

    def _fence_free(x, y):
        if guard.in_precinct(x, y, 0.6):
            return False
        for (x0, x1, y0, y1) in bd_boxes:
            if x0 - 3.8 <= x <= x1 + 3.8 and y0 - 3.8 <= y <= y1 + 3.8:
                return False
        if ri_corr.gap(x, y) < 0.55:
            return False
        for (x0, x1, y0, y1) in sports.KEEPOUT_BOXES:
            if x0 - 0.5 <= x <= x1 + 0.5 and y0 - 0.5 <= y <= y1 + 0.5:
                return False
        return True

    for i in range(len(boundary) - 1):
        x1, y1 = boundary[i]
        x2, y2 = boundary[i + 1]
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        seg_len = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        if seg_len > 120 or seg_len < 1.5:
            continue
        if _near_gate(mx, my, seg_len / 2 + 8):
            continue
        runs = guard.clip_runs_free([(x1, y1), (x2, y2)], _fence_free, step=1.5, min_len=2.2)
        for run in runs:
            ax, ay = run[0]
            bx2, by2 = run[-1]
            if ((bx2 - ax) ** 2 + (by2 - ay) ** 2) ** 0.5 < 1.8:
                continue
            z0 = terrain_h((ax + bx2) / 2, (ay + by2) / 2) - 0.35
            n_wall += _fence(fence, mats, ax, ay, bx2, by2, z0)
            walls.append([round(ax, 2), round(ay, 2), round(bx2, 2), round(by2, 2)])

    fo = fence.to_object(col, lookup)
    if fo is not None:
        fo['gdu_kind'] = 'fence'

    # ---------------- 各模块登记的附属构筑 ----------------
    for bx in cfg.EXTRA_COLLIDERS:
        boxes.append(list(bx))

    json.dump({'boxes': boxes, 'walls': walls, 'gates': GATES},
              open(COLLIDER_DATA, 'w', encoding='utf-8'), ensure_ascii=False)
    print('[gdu_collision_setup] boxes=%d walls=%d 围墙段=%d'
          % (len(boxes), len(walls), n_wall))
