# -*- coding: utf-8 -*-
"""诊断8: 体育区几何真相 — OSM leisure 全部元素 + 田径场/看台关系"""
import json, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # scripts/diag/ 下
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
DATA = os.path.join(ROOT, 'data')

LAT0, LON0 = 23.040127, 113.389745
def xy(lat, lon):
    return ((lon - LON0) * 111320.0 * math.cos(math.radians(LAT0)),
            (lat - LAT0) * 110540.0)

def bbox(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)

print('=== overpass_leisure.json 元素清单 ===')
d = json.load(open(os.path.join(DATA, 'raw', 'overpass_leisure.json'), encoding='utf-8'))
rows = []
for e in d.get('elements', []):
    t = e.get('tags', {})
    g = e.get('geometry', [])
    if len(g) < 3:
        continue
    pts = [xy(p['lat'], p['lon']) for p in g]
    x0, x1, y0, y1 = bbox(pts)
    rows.append((t.get('leisure', '?'), t.get('sport', ''), t.get('name', ''),
                 (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0,
                 t.get('indoor', ''), t.get('covered', '')))
rows.sort(key=lambda r: (r[0], r[3], r[4]))
for r in rows:
    print('  %-15s %-12s %-22s c=(%7.1f,%7.1f) w=%6.1f d=%6.1f %s%s'
          % (r[0], r[1], r[2][:22], r[3], r[4], r[5], r[6], r[7], r[8]))
print('  total:', len(rows))

print()
print('=== overpass_buildings.json 的 grandstand ===')
b = json.load(open(os.path.join(DATA, 'raw', 'overpass_buildings.json'), encoding='utf-8'))
for e in b.get('elements', []):
    t = e.get('tags', {})
    if t.get('building') != 'grandstand':
        continue
    g = e.get('geometry', [])
    if len(g) < 3:
        continue
    pts = [xy(p['lat'], p['lon']) for p in g]
    x0, x1, y0, y1 = bbox(pts)
    print('  id=%-11s ref=%-8s bbox_c=(%8.1f,%8.1f) w=%6.1f d=%6.1f lv=%s h=%s n=%d'
          % (e['id'], t.get('ref', ''), (x0 + x1) / 2, (y0 + y1) / 2,
             x1 - x0, y1 - y0, t.get('building:levels', '?'),
             t.get('height', '?'), len(g)))

print()
print('=== 田径场(现位置 -232,-157) 与 看台 的距离 ===')
TRACK = (-232.0, -157.0)
for label, gx, gy in [('id1349533815(旧西看台)', -456.2, 236.3),
                      ('BQGJ-1', -937.8, 205.7),
                      ('BQGJ-2', -844.1, 113.2),
                      ('id1366151469(北)', -720.5, 857.4)]:
    print('  %-22s 到田径场中心 %.1f m' % (label, math.hypot(gx - TRACK[0], gy - TRACK[1])))
print('  田径场外缘半径 = R36.5+8*1.22+10(apron) = %.1f m' % (36.5 + 8 * 1.22 + 10))

print()
print('=== 旧田径场中心 (-401.8,249.2) 与 看台的距离 ===')
OLD = (-401.8, 249.2)
for label, gx, gy in [('id1349533815(旧西看台)', -456.2, 236.3),
                      ('BQGJ-1', -937.8, 205.7),
                      ('BQGJ-2', -844.1, 113.2),
                      ('id1366151469(北)', -720.5, 857.4)]:
    print('  %-22s 到旧中心 %.1f m' % (label, math.hypot(gx - OLD[0], gy - OLD[1])))

print()
print('=== 规划图标注(plan_labels_local.json) 结构 ===')
pl = json.load(open(os.path.join(DATA, 'plan_labels_local.json'), encoding='utf-8'))
print('  type:', type(pl).__name__, 'len:', len(pl))
if isinstance(pl, dict):
    print('  keys:', list(pl.keys())[:10])
    for k, v in list(pl.items())[:3]:
        print('   ', k, '->', type(v).__name__, str(v)[:200])
elif isinstance(pl, list):
    for v in pl[:3]:
        print('   ', type(v).__name__, str(v)[:250])
