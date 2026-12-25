# -*- coding: utf-8 -*-
"""一次性诊断: 复现 gdu_bake_data 的筛选决策, 找出被错误剔除/错名的对象。"""
import json, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # scripts/diag/ 下
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
DATA = os.path.join(ROOT, 'data')
LAT0, LON0 = 23.040127, 113.389745


def wgs_to_local(lat, lon):
    return ((lon - LON0) * 111320.0 * math.cos(math.radians(LAT0)),
            (lat - LAT0) * 110540.0)


def _bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)


def _norm_center(pts):
    s = 0.0
    cx = cy = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        cr = x1 * y2 - x2 * y1
        s += cr
        cx += (x1 + x2) * cr
        cy += (y1 + y2) * cr
    if abs(s) < 1e-6:
        return sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    return cx / (3.0 * s), cy / (3.0 * s)


scene = json.load(open(os.path.join(DATA, 'gdu_scene_data.json'), encoding='utf-8'))
B = json.load(open(os.path.join(DATA, 'raw', 'overpass_buildings.json'), encoding='utf-8'))['elements']

# ---- 1. 四个看台 OSM 原始轮廓在 scene_data 里的下落 ----
print('=== 1) OSM grandstand 轮廓在 scene_data 中的下落 ===')
for e in B:
    if e.get('tags', {}).get('building') != 'grandstand':
        continue
    g = e['geometry']
    pts = [(round(x, 2), round(y, 2)) for x, y in
           [wgs_to_local(p['lat'], p['lon']) for p in g]]
    if pts[0] == pts[-1]:
        pts = pts[:-1]
    cx, cy = _norm_center(pts)
    bx = _bbox(pts)
    area = (bx[1] - bx[0]) * (bx[3] - bx[2])
    # 在 scene_data 里找最近楼
    best, bd = None, 1e18
    for b in scene['buildings']:
        d = math.hypot(b['c'][0] - cx, b['c'][1] - cy)
        if d < bd:
            bd, best = d, b
    print('  osm id=%s ref=%s c=(%.1f,%.1f) w=%.1f d=%.1f lv=%s'
          % (e['id'], e['tags'].get('ref', ''),
             cx, cy, bx[1] - bx[0], bx[3] - bx[2], e['tags'].get('building:levels')))
    if best is not None and bd < 25:
        print('      -> scene 同名楼 c=(%.1f,%.1f) area=%.0f lv=%s name=%r d=%.1fm'
              % (best['c'][0], best['c'][1], best['area'], best['levels'],
                 best['name'], bd))
    else:
        print('      -> **不在 scene_data**(最近楼 d=%.0fm c=(%.1f,%.1f))' % (bd, best['c'][0], best['c'][1]))

# ---- 2. 陈旧地标是否还挂在实际物体上 ----
print('=== 2) 陈旧 LANDMARKS 落点 ===')
for nm, lx, ly, lr in (('田径场看台', -509, 294, 70),
                       ('田径场连廊', -506, 130, 70),
                       ('游泳中心', -589, 196, 70),
                       ('板球馆', -990, 190, 130),
                       ('多功能体育馆', -599, 325, 90)):
    best, bd = None, 1e18
    for b in scene['buildings']:
        d = math.hypot(b['c'][0] - lx, b['c'][1] - ly)
        if d < bd:
            bd, best = d, b
    got = (best is not None and bd < lr)
    print('  %-8s 目标(%d,%d) r=%d -> %s  d=%.1f  实际楼 c=(%.1f,%.1f) area=%.0f lv=%s tag=%s'
          % (nm, lx, ly, lr, '命中' if got else '**落空**',
             bd, best['c'][0], best['c'][1], best['area'], best['levels'], best['tag']))

# ---- 3. SPORTS_BOXES 陈旧项会误杀哪些规划图楼 ----
print('=== 3) SPORTS_BOXES 陈旧项影响 ===')
plan = json.load(open(os.path.join(DATA, 'plan_buildings_local.json'), encoding='utf-8'))
old = (-401.8, 249.2, 72.0, 118.0)
killed = []
for it in plan:
    xs = [p[0] for p in it['pts']]
    ys = [p[1] for p in it['pts']]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    if abs(cx - old[0]) <= old[2] + 6 and abs(cy - old[1]) <= old[3] + 6:
        killed.append((cx, cy, (max(xs) - min(xs)) * (max(ys) - min(ys))))
print('  陈旧盒 (%.1f,%.1f)±(%g,%g)+6m 内的规划图楼: %d 个' % (old[0], old[1], old[2] + 6, old[3] + 6, len(killed)))
for k in killed[:12]:
    print('     c=(%.0f,%.0f) area=%.0f' % k)
# 这些楼最终有没有靠 OSM/其它渠道进 scene
in_scene = 0
for cx, cy, a in killed:
    for b in scene['buildings']:
        if math.hypot(b['c'][0] - cx, b['c'][1] - cy) < 8:
            in_scene += 1
            break
print('  其中最终仍在 scene_data 的: %d / %d' % (in_scene, len(killed)))

# ---- 4. 205 个无名楼分布 ----
print('=== 4) 无名楼 ===')
un = [b for b in scene['buildings'] if not b['name']]
print('  无名 %d / %d, 面积合计 %.0f ㎡' % (len(un), len(scene['buildings']), sum(b['area'] for b in un)))
import collections
print('  无名楼 note 来源:', dict(collections.Counter(b['note'] for b in un)))
print('  无名楼 tag top:', dict(collections.Counter(b['tag'] for b in un).most_common(8)))
