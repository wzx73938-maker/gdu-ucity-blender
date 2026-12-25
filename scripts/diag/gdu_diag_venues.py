# -*- coding: utf-8 -*-
"""诊断2: 田径场/看台/泳池/板球 的真实位置关系(OSM vs 代码 vs 规划图)"""
import json, math, os, sys, collections

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # scripts/diag/ 下
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
DATA = os.path.join(ROOT, 'data')
LAT0, LON0 = 23.040127, 113.389745


def wgs_to_local(lat, lon):
    return ((lon - LON0) * 111320.0 * math.cos(math.radians(LAT0)),
            (lat - LAT0) * 110540.0)


def _bb(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)


L = json.load(open(os.path.join(DATA, 'raw', 'overpass_leisure.json'), encoding='utf-8'))['elements']
print('leisure elements:', len(L))
print('--- track / pitch / swimming_pool / stadium 全列表 ---')
for e in L:
    t = e.get('tags', {})
    g = e.get('geometry') or []
    if len(g) < 3:
        continue
    pts = [wgs_to_local(p['lat'], p['lon']) for p in g]
    if pts[0] == pts[-1]:
        pts = pts[:-1]
    x0, x1, y0, y1 = _bb(pts)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    lv = t.get('leisure', '')
    sp = t.get('sport', '')
    nm = t.get('name', '')
    if lv in ('track', 'stadium', 'swimming_pool') or (lv == 'pitch' and sp in ('soccer', 'cricket', 'athletics')):
        print('  %-13s %-10s %-28s c=(%8.1f,%8.1f) w=%6.1f d=%6.1f area=%8.0f id=%s'
              % (lv, sp, nm[:28], cx, cy, x1 - x0, y1 - y0, (x1 - x0) * (y1 - y0), e.get('id')))

print()
print('--- 距离核对 ---')
print('  代码田径场中心 (-232,-157) 与 OSM 各 track/pitch 的距离:')
for e in L:
    t = e.get('tags', {})
    g = e.get('geometry') or []
    if len(g) < 3:
        continue
    if t.get('leisure') not in ('track', 'pitch'):
        continue
    pts = [wgs_to_local(p['lat'], p['lon']) for p in g]
    if pts[0] == pts[-1]:
        pts = pts[:-1]
    x0, x1, y0, y1 = _bb(pts)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    d = math.hypot(cx + 232, cy + 157)
    if d < 200:
        print('    %s %s c=(%.1f,%.1f) d=%.1fm' % (t.get('leisure'), t.get('sport'), cx, cy, d))

print('  代码田径场中心 (-232,-157) 与 4 个看台的距离:')
for e in json.load(open(os.path.join(DATA, 'raw', 'overpass_buildings.json'), encoding='utf-8'))['elements']:
    if e.get('tags', {}).get('building') != 'grandstand':
        continue
    g = e.get('geometry') or []
    if len(g) < 3:
        continue
    pts = [wgs_to_local(p['lat'], p['lon']) for p in g]
    if pts[0] == pts[-1]:
        pts = pts[:-1]
    x0, x1, y0, y1 = _bb(pts)
    print('    id=%s ref=%-8s c=(%.1f,%.1f)  d=%.1fm' % (
        e['id'], e['tags'].get('ref', ''), (x0 + x1) / 2, (y0 + y1) / 2,
        math.hypot((x0 + x1) / 2 + 232, (y0 + y1) / 2 + 157)))

print()
print('--- plan_registration / plan_labels 在 (-232,-157) 附近 ---')
try:
    pr = json.load(open(os.path.join(DATA, 'plan_registration.json'), encoding='utf-8'))
    print('  plan_registration keys:', list(pr.keys())[:12] if isinstance(pr, dict) else type(pr))
    print('  ', json.dumps(pr, ensure_ascii=False)[:600])
except Exception as ex:
    print('  err', ex)

pl = json.load(open(os.path.join(DATA, 'plan_labels_local.json'), encoding='utf-8'))
print('  plan_labels n=%d, 前3条:' % len(pl), pl[:3])
near = [it for it in pl if math.hypot(it[0] + 232, it[1] + 157) < 260]
print('  (-232,-157) 260m 内 plan labels: %d 条' % len(near))
for it in near[:20]:
    print('     (%.0f,%.0f) nF=%s' % (it[0], it[1], it[2]))
