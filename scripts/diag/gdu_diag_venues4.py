# -*- coding: utf-8 -*-
"""诊断5: 北区第4看台周边 — 用 OSM 全部元素(道路/用地)确认它属于什么"""
import json, math, os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # scripts/diag/ 下
DATA = os.path.join(ROOT, 'data')
LAT0, LON0 = 23.040127, 113.389745


def wgs_to_local(lat, lon):
    return ((lon - LON0) * 111320.0 * math.cos(math.radians(LAT0)),
            (lat - LAT0) * 110540.0)


TGT = (-720.5, 857.4)
print('=== 目标 (-720.5, 857.4) 附近 400m 的所有 OSM 元素 ===')
for fn in ('overpass_buildings.json', 'overpass_leisure.json', 'overpass_paths.json'):
    p = os.path.join(DATA, 'raw', fn)
    if not os.path.exists(p):
        continue
    for e in json.load(open(p, encoding='utf-8'))['elements']:
        g = e.get('geometry') or []
        if len(g) < 2:
            continue
        pts = [wgs_to_local(q['lat'], q['lon']) for q in g]
        xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        d = math.hypot(cx - TGT[0], cy - TGT[1])
        if d < 400:
            t = e.get('tags', {})
            keys = {k: v for k, v in t.items() if k in
                    ('building', 'leisure', 'sport', 'name', 'highway', 'amenity', 'landuse')}
            print('  %-26s %-9s %-30s c=(%7.0f,%7.0f) d=%5.0fm id=%s'
                  % (fn.replace('overpass_', '').replace('.json', ''),
                     e.get('type'), json.dumps(keys, ensure_ascii=False)[:30], cx, cy, d, e.get('id')))

print()
print('=== 规划图: (-720,857) 附近 250m 的标注与楼 ===')
pl = json.load(open(os.path.join(DATA, 'plan_labels_local.json'), encoding='utf-8'))
for it in pl:
    if math.hypot(it[0] - TGT[0], it[1] - TGT[1]) < 250:
        print('   label (%.0f,%.0f) %r' % (it[0], it[1], it[2]))
pb = json.load(open(os.path.join(DATA, 'plan_buildings_local.json'), encoding='utf-8'))
for it in pb:
    xs = [p[0] for p in it['pts']]; ys = [p[1] for p in it['pts']]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    if math.hypot(cx - TGT[0], cy - TGT[1]) < 250:
        print('   bld  (%.0f,%.0f) w=%.0f d=%.0f' % (cx, cy, max(xs) - min(xs), max(ys) - min(ys)))
