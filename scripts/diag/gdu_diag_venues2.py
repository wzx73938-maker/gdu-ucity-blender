# -*- coding: utf-8 -*-
"""诊断3: 为什么第4个看台被剔除 + 规划图标注核实"""
import json, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # scripts/diag/ 下
DATA = os.path.join(ROOT, 'data')
LAT0, LON0 = 23.040127, 113.389745
PLATE_BOX = (-1290.0, 1080.0, -660.0, 1050.0)


def wgs_to_local(lat, lon):
    return ((lon - LON0) * 111320.0 * math.cos(math.radians(LAT0)),
            (lat - LAT0) * 110540.0)


def _bbox(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)


def _norm_center(pts):
    s = cx = cy = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % n]
        cr = x1 * y2 - x2 * y1
        s += cr; cx += (x1 + x2) * cr; cy += (y1 + y2) * cr
    if abs(s) < 1e-6:
        return sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    return cx / (3.0 * s), cy / (3.0 * s)


def _pip(pts, px, py):
    c = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % n]
        if ((y1 > py) != (y2 > py)) and (px < (x2 - x1) * (py - y1) / (y2 - y1 + 1e-12) + x1):
            c = not c
    return c


bnd = json.load(open(os.path.join(DATA, 'gdu_scene_data.json'), encoding='utf-8'))['boundary']
rings, cur = [], []
for p in bnd:
    if p[0] > 90000:
        if len(cur) >= 4:
            rings.append(cur)
        cur = []
        continue
    cur.append(p)
if len(cur) >= 4:
    rings.append(cur)
print('boundary rings: %d, sizes %s' % (len(rings), [len(r) for r in rings]))


def inside(x, y):
    return any(_pip(r, x, y) for r in rings)


print()
print('=== 第4看台 id=1366151469 剔除原因逐步排查 ===')
e = [x for x in json.load(open(os.path.join(DATA, 'raw', 'overpass_buildings.json'), encoding='utf-8'))['elements']
     if x['id'] == 1366151469][0]
g = e['geometry']
pts = [(round(x, 2), round(y, 2)) for x, y in [wgs_to_local(p['lat'], p['lon']) for p in g]]
if pts[0] == pts[-1]:
    pts = pts[:-1]
cx, cy = _norm_center(pts)
bx0, bx1, by0, by1 = _bbox(pts)
area = (bx1 - bx0) * (by1 - by0)
print('  c=(%.1f,%.1f) bbox x[%.1f,%.1f] y[%.1f,%.1f] area=%.0f' % (cx, cy, bx0, bx1, by0, by1, area))
print('  PLATE_BOX 内?', PLATE_BOX[0] <= bx0 and bx1 <= PLATE_BOX[1] and PLATE_BOX[2] <= by0 and by1 <= PLATE_BOX[3])
print('  area>40?', area > 40)
print('  inside(c)?', inside(cx, cy), ' inside(bbox4角)?',
      [inside(bx0, cy), inside(bx1, cy), inside(cx, by0), inside(cx, by1)])
print('  -> 任一为 True 即保留; 全 False 才剔除')
# 该点在哪个环附近
for k, r in enumerate(rings):
    d = min(math.hypot(p[0] - cx, p[1] - cy) for p in r)
    print('     到环%d 最近距离 %.1fm' % (k, d))

print()
print('=== 规划图标注: 两大体育区 ===')
pl = json.load(open(os.path.join(DATA, 'plan_labels_local.json'), encoding='utf-8'))
for name, (qx, qy), rad in (('A 老田径场区 (-401.8,249.2)', (-401.8, 249.2), 200),
                            ('B 运动场区 (-232,-157)', (-232.0, -157.0), 200),
                            ('C 板球馆区 (-898,167)', (-898.5, 167.3), 150),
                            ('D 北区 (-720.857.4)', (-720.5, 857.4), 150)):
    near = [it for it in pl if math.hypot(it[0] - qx, it[1] - qy) < rad]
    kw = [it for it in near if any(k in str(it[2]) for k in
          ('场', '馆', '池', '运', '足', '篮', '田', '泳', '看台', '体育'))]
    print('  %s r=%dm: 标注 %d 条, 场馆相关 %d 条' % (name, rad, len(near), len(kw)))
    for it in kw[:14]:
        print('       (%.0f,%.0f) %r' % (it[0], it[1], it[2]))

print()
print('=== 规划图楼栋: 两大体育区是否有环形跑道轮廓 ===')
pb = json.load(open(os.path.join(DATA, 'plan_buildings_local.json'), encoding='utf-8'))
for name, (qx, qy), rad in (('A (-401.8,249.2)', (-401.8, 249.2), 180),
                            ('B (-232,-157)', (-232.0, -157.0), 180)):
    print('  --- %s ---' % name)
    for it in pb:
        xs = [p[0] for p in it['pts']]; ys = [p[1] for p in it['pts']]
        cx2, cy2 = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        if math.hypot(cx2 - qx, cy2 - qy) < rad:
            print('     c=(%.0f,%.0f) w=%.0f d=%.0f n=%d lv=%s' % (
                cx2, cy2, max(xs) - min(xs), max(ys) - min(ys), len(it['pts']), it.get('levels')))
