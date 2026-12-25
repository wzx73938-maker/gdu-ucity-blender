# -*- coding: utf-8 -*-
"""
gdu_match_plan.py — 规划图标注(名称/层数)逐栋匹配 OSM 真实轮廓
产出 data/gdu_buildings_verified.json:
  [{name, name_osm, levels, level_src, pts, c, tag, matched_label}]
层=规划图 nF 标注优先 > OSM building:levels > 区域默认
"""
import json, math, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'DATA'.lower())

labels = json.load(open(os.path.join(DATA, 'plan_labels_local.json'), encoding='utf-8'))
B = json.load(open(os.path.join(DATA, 'raw', 'overpass_buildings.json'), encoding='utf-8'))['elements']

LAT0, LON0 = 23.040127, 113.389745
def xy(lat, lon):
    return (lon - LON0) * 111320.0 * math.cos(math.radians(LAT0)), (lat - LAT0) * 110540.0

# OSM 建筑本地化
blds = []
for e in B:
    t = e.get('tags', {})
    g = e.get('geometry', [])
    if len(g) < 3:
        continue
    pts = [xy(p['lat'], p['lon']) for p in g]
    pts = [(round(x, 2), round(y, 2)) for x, y in pts]
    if pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) < 3:
        continue
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    blds.append({
        'name_osm': t.get('name', ''),
        'tag': t.get('building', 'yes'),
        'levels_osm': t.get('building:levels', ''),
        'height_osm': t.get('height', ''),
        'pts': pts,
        'c': (sum(xs) / len(xs), sum(ys) / len(ys)),
        'bb': (min(xs), max(xs), min(ys), max(ys)),
        'plan_names': [], 'plan_floors': [],
    })

NAME_RE = re.compile(r'(楼|堂|馆|中心|宿舍|公寓|食堂|实验|学院|科技|教学|报告厅|礼堂|实训|平台|服务|站|库|泳|球|操场|看台|连廊)')
BAD_RE = re.compile(r'(入口|出口|标高|景观|铺地|绿化|草坡|泊|区位|示意|统计|规划路|河涌|挡土|护坡|桥|隧道|号线|公厕|保安|器材|停车|自行车|用地|水位|沙滩)')
FLOOR_RE = re.compile(r'^(\d{1,2})F$')


def edge_dist(x, y, b):
    xmin, xmax, ymin, ymax = b['bb']
    dx = max(xmin - x, 0.0, x - xmax)
    dy = max(ymin - y, 0.0, y - ymax)
    return (dx * dx + dy * dy) ** 0.5


def find_bld(x, y, max_d=90.0):
    """点位→建筑: 优先落入足迹bbox(25m外扩), 否则取轮廓边距最近(<max_d)"""
    inside, best_in, best_in_d = [], None, 1e18
    best, best_d = None, 1e18
    for i, b in enumerate(blds):
        xmin, xmax, ymin, ymax = b['bb']
        d = edge_dist(x, y, b)
        if xmin - 25 <= x <= xmax + 25 and ymin - 25 <= y <= ymax + 25:
            if d < best_in_d:
                best_in, best_in_d = i, d
        if d < best_d:
            best, best_d = i, d
    if best_in is not None:
        return best_in
    if best is not None and best_d < max_d:
        return best
    return None


n_name = n_floor = 0
for x, y, txt in labels:
    txt = txt.strip()
    m = FLOOR_RE.match(txt)
    if m:
        i = find_bld(x, y, max_d=70.0)
        if i is not None:
            blds[i]['plan_floors'].append(int(m.group(1)))
            n_floor += 1
        continue
    if NAME_RE.search(txt) and not BAD_RE.search(txt) and len(txt) >= 3:
        i = find_bld(x, y)
        if i is not None:
            blds[i]['plan_names'].append(txt)
            n_name += 1

# 合成结果
out = []
for b in blds:
    name = ''
    if b['plan_names']:
        # 取最长(最完整)名称, 去掉"已建/规划"后缀差异
        cand = sorted(set(b['plan_names']), key=len, reverse=True)
        name = cand[0]
        for ch in ('(已建)', '(已建）', '(规划)', '(规划）', '(首层架空)', '(首层架空）', '（首层架空）'):
            name = name.replace(ch, '')
        name = name.rstrip('(').rstrip('（').strip()
    levels, lsrc = None, ''
    if b['plan_floors']:
        levels = max(set(b['plan_floors']), key=b['plan_floors'].count)
        lsrc = 'plan'
    elif b['levels_osm']:
        try:
            levels = int(float(b['levels_osm']))
            lsrc = 'osm'
        except ValueError:
            pass
    if levels is None:
        tag = b['tag']
        levels = {'dormitory': 7, 'apartments': 7, 'university': 6, 'school': 6,
                  'retail': 2, 'commercial': 3, 'roof': 1, 'train_station': 2}.get(tag, 4)
        lsrc = 'default'
    out.append({
        'name': name, 'name_osm': b['name_osm'], 'levels': levels, 'level_src': lsrc,
        'tag': b['tag'], 'c': [round(b['c'][0], 1), round(b['c'][1], 1)],
        'pts': b['pts'],
    })

with open(os.path.join(DATA, 'archive', 'gdu_buildings_verified.json'), 'w',
          encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False)
named = sum(1 for o in out if o['name'])
planlv = sum(1 for o in out if o['level_src'] == 'plan')
print('buildings: %d, named(plan): %d, levels from plan: %d' % (len(out), named, planlv))
print('label hits: names=%d floors=%d' % (n_name, n_floor))
