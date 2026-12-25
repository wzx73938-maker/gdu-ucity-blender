# -*- coding: utf-8 -*-
"""gdu_env_city.py — 校园周边城市建筑体块(第20轮 C 版: 用 OSM 真实轮廓, 不再随机棋盘)

C 版修正: B 版按 44m 网格随机摆了 12,816 个方盒, 像棋盘乐高, 不真实。
本版直接读取 data/raw/overpass_buildings.json 中【校区外】的真实 OSM 建筑轮廓
(周边高校楼群/城中村/市政楼), 按真实多边形挤出, 层数优先取 OSM building:levels。
1 个合并网格对象 / 4 材质槽, 不登记碰撞(校外背景)。
"""
import json
import math
import os

from gdu_core_config import load_scene_data, terrain_h, DATA_DIR, RAW_DIR
from gdu_core_meshlib import get_collection, BatchMesh
from gdu_mat_pbr import pbr_mat

LAT0, LON0 = 23.040127, 113.389745

_TYPE_LV = {'residential': 6, 'apartments': 7, 'dormitory': 6, 'university': 5, 'school': 5,
            'commercial': 3, 'retail': 3, 'office': 8, 'hotel': 9, 'hospital': 7,
            'train_station': 2, 'public': 3, 'civic': 4, 'warehouse': 2, 'shed': 1,
            'garage': 1, 'garages': 1, 'service': 1, 'guardhouse': 1, 'kindergarten': 2}


def _bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)


def _pip(pts, x, y):
    c = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1:
            c = not c
    return c


def _iou(a, b):
    x0, x1 = max(a[0], b[0]), min(a[1], b[1])
    y0, y1 = max(a[2], b[2]), min(a[3], b[3])
    if x0 >= x1 or y0 >= y1:
        return 0.0
    inter = (x1 - x0) * (y1 - y0)
    return inter / max(1.0, (a[1] - a[0]) * (a[3] - a[2]) + (b[1] - b[0]) * (b[3] - b[2]) - inter)


def build():
    data = load_scene_data()
    rings, ring = [], []
    for x, y in data.get('boundary', []):
        if x > 90000:
            if len(ring) >= 4:
                rings.append(ring)
            ring = []
        else:
            ring.append((x, y))
    if len(ring) >= 4:
        rings.append(ring)

    sc_bbs = [_bbox(b['pts']) for b in data['buildings'] if b.get('pts')]
    raw_p = os.path.join(RAW_DIR, 'overpass_buildings.json')
    els = json.load(open(raw_p, encoding='utf-8')).get('elements', []) if os.path.exists(raw_p) else []

    mats = {
        'a': pbr_mat('gdu_city_a', (0.60, 0.59, 0.55, 1), rough=0.85),
        'b': pbr_mat('gdu_city_b', (0.54, 0.55, 0.56, 1), rough=0.85),
        'c': pbr_mat('gdu_city_c', (0.66, 0.62, 0.55, 1), rough=0.85),
        'roof': pbr_mat('gdu_city_roof', (0.40, 0.40, 0.41, 1), rough=0.9),
    }
    lookup = {m.name: m for m in mats.values()}
    b = BatchMesh('gdu_env_city')
    n_bld = 0
    for e in els:
        g = e.get('geometry') or []
        if len(g) < 3:
            continue
        t = e.get('tags', {})
        tag = t.get('building', 'yes')
        if tag in ('roof', 'grandstand', 'carport', 'shed'):
            continue
        pts = [(round((p['lon'] - LON0) * 111320.0 * math.cos(math.radians(LAT0)), 1),
                round((p['lat'] - LAT0) * 110540.0, 1)) for p in g]
        if pts[0] == pts[-1]:
            pts = pts[:-1]
        if len(pts) < 3:
            continue
        bb = _bbox(pts)
        cx, cy = (bb[0] + bb[1]) / 2, (bb[2] + bb[3]) / 2
        if not (-2200 <= cx <= 1900 and -1100 <= cy <= 1800):
            continue
        if (bb[1] - bb[0]) * (bb[3] - bb[2]) < 45.0:
            continue
        # 排除校区内(任一角或中心落在边界环内 → 交由校内建筑模块负责)
        corners = [(cx, cy), (bb[0], bb[2]), (bb[1], bb[2]), (bb[0], bb[3]), (bb[1], bb[3])]
        if any(any(_pip(r, q[0], q[1]) for r in rings) for q in corners):
            continue
        # 排除与校内已建建筑重叠的
        if max((_iou(bb, sb) for sb in sc_bbs), default=0.0) > 0.05:
            continue
        lv = None
        try:
            lv = int(float(t.get('building:levels', '')))
        except (TypeError, ValueError):
            lv = None
        if lv is None or not (1 <= lv <= 45):
            lv = _TYPE_LV.get(tag, 4)
        h = lv * 3.4
        zs = [terrain_h(x, y) for x, y in pts[::max(1, len(pts) // 8)]]
        z0 = min(zs) - 0.8
        m = mats['a'] if (n_bld % 3 == 0) else (mats['b'] if n_bld % 3 == 1 else mats['c'])
        b.add_prism(pts, z0, z0 + h, m)
        n_bld += 1
    col = get_collection('gdu_env_city')
    obj = b.to_object(col, lookup)
    print('[gdu_env_city] OSM outside-campus real footprints=%d -> 1 mesh' % n_bld)
    return obj
