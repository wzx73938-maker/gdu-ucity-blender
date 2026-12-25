# -*- coding: utf-8 -*-
"""诊断4: 北区 4th grandstand 是否真在校区外; 以及规划图楼栋总量 vs OSM"""
import json, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # scripts/diag/ 下
DATA = os.path.join(ROOT, 'data')
LAT0, LON0 = 23.040127, 113.389745


def wgs_to_local(lat, lon):
    return ((lon - LON0) * 111320.0 * math.cos(math.radians(LAT0)),
            (lat - LAT0) * 110540.0)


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


def area(r):
    s = 0.0
    for i in range(len(r)):
        x1, y1 = r[i]; x2, y2 = r[(i + 1) % len(r)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


for k, r in enumerate(rings):
    xs = [p[0] for p in r]; ys = [p[1] for p in r]
    print('环%d: %d点 面积 %.0f㎡ (%.1f万) x[%.0f,%.0f] y[%.0f,%.0f]'
          % (k, len(r), area(r), area(r) / 1e4, min(xs), max(xs), min(ys), max(ys)))

print()
print('=== 规划图与 OSM 楼栋总数对比 ===')
pb = json.load(open(os.path.join(DATA, 'plan_buildings_local.json'), encoding='utf-8'))
sc = json.load(open(os.path.join(DATA, 'gdu_scene_data.json'), encoding='utf-8'))
print('  plan_buildings_local: %d' % len(pb))
print('  scene buildings:      %d (plan 来源 %d)'
      % (len(sc['buildings']), sum(1 for b in sc['buildings'] if b.get('note') == 'plan')))
print('  scene buildings note:', end=' ')
import collections
print(dict(collections.Counter(b.get('note') for b in sc['buildings'])))

print()
print('=== 规划图楼栋等级(lv)缺失情况 ===')
lv_none = [it for it in pb if not it.get('levels')]
print('  plan 原始无 levels: %d / %d' % (len(lv_none), len(pb)))
# scene 里 plan 楼的 lv 分布
pl = [b for b in sc['buildings'] if b.get('note') == 'plan']
print('  scene 中 plan 楼 lv 分布:', dict(sorted(collections.Counter(b['levels'] for b in pl).items())))

print()
print('=== plan 楼中"环形/大面积"异常体(可能是场地被误提) ===')
big = [it for it in pb if (max(p[0] for p in it['pts']) - min(p[0] for p in it['pts'])) *
       (max(p[1] for p in it['pts']) - min(p[1] for p in it['pts'])) > 8000]
print('  >8000㎡ 的 plan 楼: %d' % len(big))
for it in sorted(big, key=lambda x: -(max(p[0] for p in x['pts']) - min(p[0] for p in x['pts'])) *
                 (max(p[1] for p in x['pts']) - min(p[1] for p in x['pts'])))[:15]:
    xs = [p[0] for p in it['pts']]; ys = [p[1] for p in it['pts']]
    print('     c=(%.0f,%.0f) w=%.0f d=%.0f area=%.0f' % (
        (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2,
        max(xs) - min(xs), max(ys) - min(ys),
        (max(xs) - min(xs)) * (max(ys) - min(ys))))
