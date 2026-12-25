# -*- coding: utf-8 -*-
"""
gdu_bake_data.py — 阶段1/2 数据烘焙
产出 data/gdu_scene_data.json:
  buildings[]: OSM真实轮廓 + 人工核对名称/层数(规划图) + 区域默认
  roads[]:     OSM真实中心线 + 等级宽度(估算,待核实)
  boundary[]:  校区边界
坐标系: 原点=图书馆广场(图书馆中心) X东 Y北 Z上, 单位=米
"""
import json, math, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
RAW = os.path.join(DATA, 'raw')   # 原始 Overpass 抓取

LAT0, LON0 = 23.040127, 113.389745
LEVEL_H = 3.5   # 占位体块层高(米), 待核实


def wgs_to_local(lat, lon):
    x = (lon - LON0) * 111320.0 * math.cos(math.radians(LAT0))
    y = (lat - LAT0) * 110540.0
    return x, y


# ============ 重点建筑人工核对表(规划图+OSM 双源互证) ============
# (名称, x, y, 匹配半径m, 层数, 备注) —— 半径内最近的 OSM 足迹获得该名称/层数
LANDMARKS = [
    ('图书馆',                 0,    0,  70, 8,  '褐色方形83x81m 坐西朝东'),
    ('校行政办公楼',           122, -369, 70, 6,  'BGGJ-1 校门北侧'),
    ('会议中心',               254, -369, 70, 4,  '即大讲堂 BGGJ-2'),
    ('行政楼综合楼教工餐厅',    31, -338, 60, 2,  ''),
    ('综合楼',                  90, -282, 60, 6,  'JXGJ-1'),
    ('共享平台',               177, -296, 55, 1,  'GXPT-2'),
    ('多功能体育馆',          -599,  325, 90, 4,  'TTYJ-1 92x113m'),
    ('田径场看台',            -509,  294, 70, 2,  'TTYJ-5'),
    ('田径场连廊',            -506,  130, 70, 2,  'TTYJ-6'),
    ('游泳中心',              -589,  196, 70, 2,  'TTYJ-4'),
    ('板球馆',                -990,  190, 130, 3, '圆弧形'),
    ('公共教学楼西楼',           28,  180, 85, 4,  'JNGJ-11/14 3-4F'),
    ('公共教学楼中楼',          167,  208, 85, 2,  'JNGJ-11/14 含1-5号大教室'),
    ('公共教学楼东楼',          286,  218, 85, 5,  'JNGJ-12/15'),
    ('基础实验中心北楼',        439,   29, 70, 7,  'SYGJ-4'),
    ('基础实验中心南楼',        443,  -59, 70, 7,  'SYGJ-3'),
    ('化工环境材料学院综合楼北楼', 251, -31, 70, 7, 'JXGJ-5'),
    ('化工环境材料学院综合楼南楼', 251, -139, 70, 7, 'JXGJ-4'),
    ('机电自动化学院综合楼',    279, -222, 70, 7,  'UNJXGJ-3'),
    ('信息计算机学院综合楼',    275, -278, 70, 7,  'UNJXGJ-2'),
    ('理学院综合楼',            443, -278, 70, 7,  'JXGJ-6'),
    ('专业实验中心北楼',        467, -139, 70, 6,  'SYGJ-2'),
    ('专业实验中心南楼',        467, -222, 70, 6,  'SYGJ-1'),
    ('科创实训楼A栋西楼',        91,  332, 55, 4,  'GJGJ-2-1 工训中心'),
    ('科创实训楼A栋东楼',       199,  333, 55, 4,  'GJGJ-2-2'),
    ('新科技大楼',              295,  355, 90, 11, '2024封顶 5.5万㎡'),
    ('建设学院教学楼',          510, -155, 80, 2,  'JNGJ-7'),
    ('建设学院实验楼',          515, -260, 80, 2,  'UNJNGJ-9'),
    ('建设学院办公楼',          520, -310, 80, 6,  ''),
    ('科研综合楼',              610, -120, 90, 4,  'JNGJ-16 规划'),
    ('大讲堂',                  260, -368, 40, 4,  'OSM名称 会议中心'),
    ('第一饭堂',                 16,  685, 70, 2,  ''),
    ('第二饭堂',               -273,  497, 80, 2,  '东区学生食堂'),
    ('东区服务中心',           -115,  705, 70, 2,  ''),
    ('文化活动中心',           -265,  228, 90, 2,  ''),
    ('西区生活服务中心',      -1008,  691, 80, 5,  '规划'),
    ('研究生食堂',            -1231,  545, 80, 2,  ''),
    ('本科生食堂',             -788,  502, 80, 2,  ''),
]

# 区域默认(无名称、也无 OSM 类型标签时才用)
# 阶段6.5 重做: 原来"体育运动区"是一个 950×590m 的大矩形(-1100..-150, -250..340),
# 把 175 栋楼全硬塞成 2F —— 规划图上这些楼明明是 4~7F。现在收紧到真实体育盆地。
ZONES = [
    (-400,   320,  400,  730, 7, '东区宿舍'),    # 学生宿舍1-14#
    (-1310, -560,  420,  840, 7, '西区宿舍'),    # 研究生/本科生宿舍
    (-1060, -540,  295,  425, 8, '教师公寓'),
    (-330,    80,  700,  845, 9, '教师宿舍'),    # 教师宿舍ABC栋
    ( 150,   650, -330,  390, 6, '教学科研区'),
    (-250,   150, -525,  120, 4, '校前区'),
    (-1010, -320,   60,  420, 3, '体育运动区'),  # 真实体育盆地(收紧了)
]
ZONE_FALLBACK = 5

# OSM `building=*` 功能类型 → 层数。这是**数据驱动**的推断, 不是杜撰:
# OSM 在 340 栋里有 dormitory 21 / university 29 / service 25 / roof 15 / apartments 17 …
TYPE_LEVELS = {
    'dormitory': 7, 'apartments': 8, 'residential': 6, 'terrace': 4,
    'university': 5, 'college': 5, 'school': 4, 'kindergarten': 3,
    'retail': 2, 'commercial': 3, 'office': 4, 'supermarket': 2,
    'service': 1, 'guardhouse': 1, 'shed': 1, 'toilets': 1, 'roof': 1,
    'garage': 1, 'garages': 1, 'hut': 1,
    'train_station': 3, 'fire_station': 3, 'hospital': 4,
    'grandstand': 3, 'sports_hall': 2, 'pavilion': 1, 'warehouse': 1,
}
# 未知类型(building=yes 共 182 栋): 按占地面积给保守先验, 防止 1 万㎡ 的盒子只有 2F
def area_level_cap(area):
    if area < 150:
        return 1
    if area < 380:
        return 3
    if area < 1000:
        return 5
    return 8


def zone_levels(x, y):
    for xmin, xmax, ymin, ymax, lv, _n in ZONES:
        if xmin <= x <= xmax and ymin <= y <= ymax:
            return lv
    return ZONE_FALLBACK


# ============ 道路 ============
# 第20轮: 半宽重新核定 —— 旧 primary 半宽12m(24m 车行道+人行道 ≈30m 断面)过宽,
# service 半宽 3.5m(7m)画了 27 公里服务路 → 俯瞰一片灰白宽带。改按校园道路真实量级:
# 主干道车行道 16m, 次干道 12m, 支路 8~9m, 服务路 5.2m, 步道 2m。
ROAD_WIDTH = {
    'primary': 8.0, 'secondary': 6.0, 'tertiary': 4.5,
    'unclassified': 3.8, 'residential': 3.8, 'service': 2.6,
    'pedestrian': 2.0, 'living_street': 3.2,
    'primary_link': 4.5, 'secondary_link': 4.2, 'tertiary_link': 3.5,
    'footway': 1.0, 'path': 0.8, 'steps': 0.9, 'cycleway': 1.3, 'track': 1.5,
}
# 碎段过滤(米): 低于长度的 service/footway/steps 多为测绘残段或路口碎段, 画了就是满屏白线
ROAD_MIN_LEN = {
    'service': 35.0, 'footway': 18.0, 'steps': 10.0, 'path': 12.0,
    'cycleway': 25.0, 'pedestrian': 14.0, 'track': 20.0,
}


def _polyline_len(pts):
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
               for i in range(len(pts) - 1))
ROAD_SKIP = {'bridleway', 'construction', 'proposed', 'raceway'}
# 步行网络只保留落在校区范围(+余量)内的, 其余是周边城市路网
PATH_BOX = (-1245.0, 885.0, -545.0, 905.0)      # xmin,xmax,ymin,ymax


def bake_roads():
    R = json.load(open(os.path.join(RAW, 'overpass_roads.json'), encoding='utf-8'))['elements']
    roads = []

    def _clean(g):
        pts = [wgs_to_local(p['lat'], p['lon']) for p in g]
        pts = [(round(x, 2), round(y, 2)) for x, y in pts]
        clean = [pts[0]]
        for p in pts[1:]:
            if abs(p[0] - clean[-1][0]) > 0.3 or abs(p[1] - clean[-1][1]) > 0.3:
                clean.append(p)
        return clean if len(clean) >= 2 else None

    for e in R:
        t = e.get('tags', {})
        hw = t.get('highway', '')
        if hw in ROAD_SKIP or hw not in ROAD_WIDTH:
            continue
        g = e.get('geometry', [])
        if len(g) < 2:
            continue
        clean = _clean(g)
        if clean is None:
            continue
        if _polyline_len(clean) < ROAD_MIN_LEN.get(hw, 0.0):
            continue
        roads.append({'name': t.get('name', ''), 'hw': hw,
                      'w': ROAD_WIDTH[hw], 'pts': clean})

    # ---- 步行/自行车网络(阶段6 补: 之前完全没抓, 校区少了 90+ km 步道) ----
    ppath = os.path.join(RAW, 'overpass_paths.json')
    n_path = 0
    if os.path.exists(ppath):
        for e in json.load(open(ppath, encoding='utf-8')).get('elements', []):
            t = e.get('tags', {})
            hw = t.get('highway', '')
            if hw not in ROAD_WIDTH:
                continue
            g = e.get('geometry', [])
            if len(g) < 2:
                continue
            clean = _clean(g)
            if clean is None:
                continue
            x0, x1, y0, y1 = PATH_BOX
            if not any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for p in clean):
                continue
            if _polyline_len(clean) < ROAD_MIN_LEN.get(hw, 0.0):
                continue
            roads.append({'name': t.get('name', ''), 'hw': hw,
                          'w': ROAD_WIDTH[hw], 'pts': clean})
            n_path += 1
    return roads



# ============ 建筑 ============
# OSM 未录入、从规划 PDF 矢量提取的楼栋(真实轮廓)
EXTRA_BUILDINGS = [
    {'name': '校行政办公楼', 'levels': 6, 'tag': 'university', 'note': 'BGGJ-1 规划PDF实测轮廓',
     'pts': [(137.2, -358.4), (64.0, -358.4), (64.0, -377.1), (68.0, -377.1),
             (68.0, -389.5), (64.0, -389.5), (64.0, -408.1), (129.8, -408.1),
             (129.8, -400.4), (137.2, -400.4)]},
    {'name': '综合楼', 'levels': 6, 'tag': 'university', 'note': 'JXGJ-1 规划PDF实测轮廓',
     'pts': [(63.8, -274.7), (63.8, -317.5), (123.5, -317.5), (123.5, -357.4),
             (128.9, -357.4), (128.9, -317.5), (137.2, -317.5), (137.2, -274.7)]},
]


# 地形板范围(与 gdu_core_config.TERRAIN_CENTER/SIZE 对应): 超出就会悬空
PLATE_BOX = (-1290.0, 1080.0, -660.0, 1050.0)


def _bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)


# 规划图 nF 标注(前一阶段已从批后公布图离线提取, 1121 条): 这是最权威的层数来源
_PLAN_LABELS = None


_NF_RE = re.compile(r'^\s*(\d{1,2})\s*[Ff]\s*$')


def _nf_labels():
    """真实层数标注(形如 '7F','2F') —— 第20轮修根因: 旧版解析纯整数, 把图面
    编号('2' 出现 26 次等)当成层数 → plan 楼 60% 被压成 2F/4F, 用户反馈"层数/类型不对"。"""
    global _PLAN_LABELS
    if _PLAN_LABELS is None:
        _PLAN_LABELS = []
        try:
            raw = json.load(open(os.path.join(DATA, 'plan_labels_local.json'),
                                 encoding='utf-8'))
            for it in raw:
                m = _NF_RE.match(str(it[2]))
                if m:
                    v = int(m.group(1))
                    if 1 <= v <= 15:
                        _PLAN_LABELS.append((float(it[0]), float(it[1]), v))
        except Exception as ex:
            print('  [plan labels] 跳过:', ex)
            _PLAN_LABELS = []
    return _PLAN_LABELS


def _in_poly(x, y, pts):
    c = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1:
            c = not c
    return c


def _poly_dist(x, y, pts):
    best = 1e18
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy or 1.0
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L2))
        d = math.hypot(x - (x1 + dx * t), y - (y1 + dy * t))
        if d < best:
            best = d
    return best


def _plan_level(x, y, radius=20.0):
    best, bd = None, radius * radius
    for lx, ly, v in _nf_labels():
        d2 = (x - lx) ** 2 + (y - ly) ** 2
        if d2 < bd:
            bd = d2
            best = v
    return best


def assign_poly_levels(outs):
    """最终轮廓表上重算估算层数(nF 标注 > tag/真面积默认), 保留 OSM 实测与人工校核。

    note 语义保持不变(prune_overlaps 依赖 note=='plan' 识别规划轮廓)。
    """
    nf = _nf_labels()
    n_lab = n_def = 0
    for b in outs:
        if b.get('note') not in ('zone', 'type', 'plan'):
            continue
        pts = [tuple(q) for q in b['pts']]
        vals = []
        for lx, ly, v in nf:
            xs = [q[0] for q in pts]
            ys = [q[1] for q in pts]
            if min(xs) - 8 <= lx <= max(xs) + 8 and min(ys) - 8 <= ly <= max(ys) + 8:
                if _in_poly(lx, ly, pts) or _poly_dist(lx, ly, pts) <= 8.0:
                    vals.append(v)
        if vals:
            vals.sort()
            lv = vals[len(vals) // 2]
            n_lab += 1
        else:
            tag = b.get('tag') or ''
            xs = [q[0] for q in pts]
            ys = [q[1] for q in pts]
            pa = abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1]
                         - pts[(i + 1) % len(pts)][0] * pts[i][1]
                         for i in range(len(pts)))) * 0.5
            if tag in ('dormitory', 'apartments', 'residential'):
                lv = 7 if pa >= 450 else 6
            elif tag in ('university', 'school'):
                lv = 6 if pa >= 900 else (5 if pa >= 350 else 3)
            elif tag in ('retail', 'commercial', 'service', 'shed'):
                lv = 1 if pa < 350 else 2
            else:
                # 广工教学楼/实验实训楼主体 5~7F, 裙房配套 1~2F(规划 7F 标注最多=40个)
                if pa >= 1500:
                    lv = 7
                elif pa >= 800:
                    lv = 6
                elif pa >= 400:
                    lv = 5
                elif pa >= 180:
                    lv = 4
                else:
                    lv = 2
            n_def += 1
        lv = max(1, min(int(lv), 12))
        b['levels'] = lv
        b['h'] = round(lv * LEVEL_H, 1)
    print('  [levels] nF 标注重算: 命中标注 %d 栋, 类型默认 %d 栋' % (n_lab, n_def))
    return outs

# 运动场地范围(与 gdu_sports_grounds / gdu_core_config.PLATFORMS 对应):
# (中心x, 中心y, 半宽x, 半宽y) —— 规划图里这些场地也是粉红色, 不能当建筑
# 注: 首项 (-395.0,238.2) 是旧区足球场(OSM soccer pitch), 阶段7.2 田径场迁至
#     (-211,-156) 后此处保留为球场区台面(见 gdu_core_config.PLATFORMS 第8项注释),
#     两个体育复合体在 OSM/规划图均真实存在, 不能互相顶替。
SPORTS_BOXES = [
    (-395.0, 238.2, 72.0, 118.0), (-898.3, 166.8, 95.0, 95.0),
    (-528.0, 194.0, 50.0, 45.0), (-660.5, 278.0, 32.0, 58.0),
    (-211.0, -156.0, 45.0, 65.0), (-670.1, 872.6, 60.0, 70.0),
    (102.4, 751.0, 32.0, 42.0), (316.0, 713.7, 22.0, 22.0),
    (-26.1, 876.8, 17.0, 24.0), (-931.6, 529.7, 32.0, 48.0),
    (-940.1, 613.1, 36.0, 52.0), (-844.8, -173.8, 26.0, 26.0),
    (-1265.0, 281.0, 30.0, 45.0),
]


def _bbox_iou(a, b):
    ix = max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[2], b[2]))
    inter = ix * iy
    ua = (a[1] - a[0]) * (a[3] - a[2]) + (b[1] - b[0]) * (b[3] - b[2]) - inter
    return inter / ua if ua > 0 else 0.0


def _poly_cells(pts, cell, dilate=1):
    """扫描线栅格化多边形 -> 占用格集合(米→格)"""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    if x1 - x0 < cell * 0.5 or y1 - y0 < cell * 0.5:
        return {(int(x0 / cell), int(y0 / cell))}
    out = set()
    j0 = int(y0 / cell) - dilate
    j1 = int(y1 / cell) + dilate
    n = len(pts)
    for j in range(j0, j1 + 1):
        yc = (j + 0.5) * cell
        ix = []
        for k in range(n):
            ax, ay = pts[k]
            bx, by = pts[(k + 1) % n]
            if (ay > yc) != (by > yc):
                ix.append(ax + (bx - ax) * (yc - ay) / (by - ay))
        if len(ix) < 2:
            continue
        ix.sort()
        for t in range(0, len(ix) - 1, 2):
            i0 = int(ix[t] / cell) - dilate
            i1 = int(ix[t + 1] / cell) + dilate
            for i in range(i0, i1 + 1):
                out.add((i, j))
    return out


def resolve_overlaps(outs, cell=2.0, drop_frac=0.28):
    """消除建筑互相穿插(用户反馈"有些建模穿模了")。

    做法: 把所有建筑按【有名 > OSM > 规划图补齐】的优先级、同类里按体量降序,
    依次栅格化到 2m 网格; 后放的楼若与已占格重合超过 drop_frac 就判定为
    "同一栋被画了两遍/重复轮廓", 直接丢弃; 否则保留(轻度搭接=真实校园里的贴建)。
    """
    def prio(b):
        if b['name']:
            return 0
        return 2 if b.get('note') == 'plan' else 1

    order = sorted(range(len(outs)),
                   key=lambda i: (prio(outs[i]), -outs[i].get('area', 0.0)))
    occ = set()
    keep = []
    dropped = 0
    for k in order:
        b = outs[k]
        cs = _poly_cells(b['pts'], cell)
        if not cs:
            continue
        hit = len(cs & occ)
        if hit > drop_frac * len(cs):
            dropped += 1
            continue
        occ |= cs
        keep.append(b)
    if dropped:
        print('  [overlap] 剔除重复/穿插轮廓 %d 栋 -> %d' % (dropped, len(keep)))
    return keep


def apply_curated(outs):
    """2026-12-19 第十七轮: 在最终建筑表(OSM+规划图合并、重叠剔除之后)上做人工校核修正。

    ① 教学区「公共教学楼西/中/东楼」: 旧版只剩一栋 2F 小「中楼」(191,179), 周边 13 块
       板楼无名且统一 5F/6F(21m) generic —— 与规划图/调研表不符(西楼 3F/4F 阶梯,
       中楼 1F/2F 含 1-5 号大教室, 东楼 5F)。按顶点质心最近匹配改 name/levels/tag:
       name 非空 → 命名(出匾额); name 空 → 仅 tag=university(教学风格)+层数, 不出匾额。
    ② 求是科技楼A座 / 求实科技楼B座: 调研表·规划图 8F(OSM 记 5F 不采信)。
    """
    TARGETS = [
        (48.3, 150.0, '公共教学楼西楼', 4, '规划图 3F/4F 阶梯·南翼 4F'),
        (47.8, 247.6, '公共教学楼西楼', 3, '规划图 3F/4F 阶梯·北翼 3F'),
        (160.9, 249.4, '', 2, '公共教学楼中楼·北翼(1F/2F)'),
        (162.9, 225.2, '', 2, '公共教学楼中楼·北廊(1F/2F)'),
        (162.1, 183.9, '', 2, '公共教学楼中楼·南翼(1F/2F)'),
        (237.7, 145.8, '', 2, '公共教学楼中楼·东南翼(1F/2F)'),
        (245.7, 230.5, '', 2, '公共教学楼中楼·东北廊(1F/2F)'),
        (239.8, 262.0, '', 2, '公共教学楼中楼·东北翼(1F/2F)'),
        (321.2, 164.3, '公共教学楼东楼', 5, '规划图 5F·南翼'),
        (310.5, 134.5, '', 5, '公共教学楼东楼·南翼 5F'),
        (389.3, 134.9, '', 5, '公共教学楼东楼·东南翼 5F'),
        (385.8, 166.4, '', 5, '公共教学楼东楼·东南翼 5F'),
        (322.8, 264.3, '', 5, '公共教学楼东楼·北翼 5F'),
    ]
    used = set()
    n_hit = 0
    for (tx, ty, nm, lv, note) in TARGETS:
        best, bd = None, 1e18
        for j, b in enumerate(outs):
            if j in used:
                continue
            d = math.hypot(b['c'][0] - tx, b['c'][1] - ty)
            if d < bd:
                best, bd = j, d
        if best is None or bd > 6.0:
            print('  [curated] 未命中目标 (%.0f,%.0f) %s (最近 %.1fm)' % (tx, ty, nm or note, bd))
            continue
        used.add(best)
        b = outs[best]
        b['levels'] = lv
        b['h'] = round(lv * LEVEL_H, 1)
        b['tag'] = 'university'
        b['note'] = note
        if nm:
            b['name'] = nm
        n_hit += 1
    n_lv = 0
    for b in outs:
        if b.get('name') in ('求是科技楼A座', '求实科技楼B座') and b.get('levels') != 8:
            b['levels'] = 8
            b['h'] = round(8 * LEVEL_H, 1)
            b['note'] = '调研表/规划图 8F (OSM 5F 不采信)'
            n_lv += 1
    print('  [curated] 教学区段复原 %d/%d 栋, 科技楼层数修正 %d 栋'
          % (n_hit, len(TARGETS), n_lv))
    return outs


def prune_overlaps(outs):
    """2026-12-19 第十八轮: 清理建筑轮廓互相穿插(用户反馈"很多地方都穿模")。

    背景: resolve_overlaps 只按 28% 阈值丢"几乎完全重复"的轮廓, 107 对建筑仍互相重叠
    (五号大教室整栋埋在 2F 中楼体量里、规划补齐的灰盒压住板球看台/泳池/教学楼……
    在场景里表现为灰盒子从楼体/平台中穿出、匾额插进邻楼墙里)。
    规则(由大到小保留, 先删与体育场地冲突的规划灰盒):
      ① 无名 note=plan 建筑, 若 ≥10% 面积落在体育场地(含 10m 缓冲)内 → 删;
      ② 与更大保留楼重叠 ≥45% 自身面积 → 删;
      ③ 无名建筑: plan 类重叠 ≥8% 丢; 面积<1500㎡ 重叠 ≥12% 丢; 任意重叠 ≥20% 丢;
      ④ 看台(tag=grandstand)保护, 不参与丢弃。
    """
    import json as _json

    def _area(pts):
        a = 0.0
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            a += x1 * y2 - x2 * y1
        return abs(a) * 0.5

    def _bbox(pts):
        xs = [q[0] for q in pts]
        ys = [q[1] for q in pts]
        return min(xs), max(xs), min(ys), max(ys)

    def _inside(x, y, pts):
        c = False
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c

    # ---- ① 体育场地冲突的规划灰盒 ----
    dropped = []
    raw_p = os.path.join(DATA, 'raw', 'overpass_leisure.json')
    if os.path.exists(raw_p):
        try:
            raw = json.load(open(raw_p, encoding='utf-8'))
        except Exception:
            raw = {'elements': []}
        sp_boxes = []
        c_LAT = math.cos(math.radians(LAT0))
        for e in raw.get('elements', []):
            t = e.get('tags', {})
            if t.get('leisure') not in ('pitch', 'swimming_pool', 'track', 'stadium', 'sports_centre'):
                continue
            g = e.get('geometry') or []
            if len(g) < 3:
                continue
            xs = [(q['lon'] - LON0) * 111320 * c_LAT for q in g]
            ys = [(q['lat'] - LAT0) * 110540 for q in g]
            if (max(xs) - min(xs)) * (max(ys) - min(ys)) < 200:
                continue
            sp_boxes.append((min(xs) - 10.0, max(xs) + 10.0, min(ys) - 10.0, max(ys) + 10.0))
        keep0 = []
        for b in outs:
            pts = [tuple(q) for q in b['pts']]
            if (not b.get('name') and b.get('note') == 'plan'
                    and b.get('tag') not in ('grandstand',)):
                bb = _bbox(pts)
                kill = False
                for (sx0, sx1, sy0, sy1) in sp_boxes:
                    if sx1 < bb[0] or sx0 > bb[1] or sy1 < bb[2] or sy0 > bb[3]:
                        continue
                    step = 2.0
                    n = hit = 0
                    y = bb[2] + step / 2
                    while y < bb[3]:
                        x = bb[0] + step / 2
                        while x < bb[1]:
                            if _inside(x, y, pts):
                                n += 1
                                if sx0 <= x <= sx1 and sy0 <= y <= sy1:
                                    hit += 1
                            x += step
                        y += step
                    if n > 0 and hit >= 0.10 * n:
                        kill = True
                        break
                if kill:
                    dropped.append(b)
                    continue
            keep0.append(b)
        outs = keep0

    # ---- ①b 压在真实水体(湖盆)上的规划补齐灰盒 → 删("湖里长房子") ----
    lake_p = os.path.join(DATA, 'raw', 'overpass_leisure.json')
    lake_polys = []
    if os.path.exists(lake_p):
        try:
            for e in _json.load(open(lake_p, encoding='utf-8')).get('elements', []):
                if e.get('tags', {}).get('natural') != 'water':
                    continue
                g = e.get('geometry') or []
                if len(g) < 3:
                    continue
                pts = [(round((q['lon'] - LON0) * 111320 * math.cos(math.radians(LAT0)), 1),
                        round((q['lat'] - LAT0) * 110540, 1)) for q in g]
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                if (min(xs) + max(xs)) / 2 < -1180 or (min(xs) + max(xs)) / 2 > 420:
                    continue
                lake_polys.append((pts, (min(xs), max(xs), min(ys), max(ys))))
        except Exception:
            lake_polys = []
    if lake_polys:
        keep_lk = []
        n_lk = 0
        for b in outs:
            pts = [tuple(q) for q in b['pts']]
            bb = _bbox(pts)
            kill = False
            if not b.get('name') and b.get('note') == 'plan' and b.get('tag') != 'grandstand':
                for lpts, lbb in lake_polys:
                    x0, x1 = max(bb[0], lbb[0]), min(bb[1], lbb[1])
                    y0, y1 = max(bb[2], lbb[2]), min(bb[3], lbb[3])
                    if x0 >= x1 or y0 >= y1:
                        continue
                    step = 2.0
                    n = hit = 0
                    y = y0 + step / 2
                    while y < y1:
                        x = x0 + step / 2
                        while x < x1:
                            if _inside(x, y, pts):
                                n += 1
                                if _inside(x, y, lpts):
                                    hit += 1
                            x += step
                        y += step
                    if n > 0 and hit >= 0.05 * n:
                        kill = True
                        break
            if kill:
                dropped.append(b)
                n_lk += 1
            else:
                keep_lk.append(b)
        outs = keep_lk
        if n_lk:
            print('  [prune] 剔除压湖水体轮廓 %d 栋' % n_lk)

    # ---- ②~④ 由大到小保留, 小楼与大保留楼重叠则剔除 ----
    for b in outs:
        b['_a'] = _area(b['pts'])
        b['_bb'] = _bbox(b['pts'])
    order = sorted(range(len(outs)),
                   key=lambda i: (-(1 if outs[i].get('tag') == 'grandstand' else 0),
                                  -outs[i]['_a']))
    ov_cache = {}

    def _ov(i, j):
        key = (i, j) if i < j else (j, i)
        if key in ov_cache:
            return ov_cache[key]
        a, b = outs[i], outs[j]
        ax0, ax1, ay0, ay1 = a['_bb']
        bx0, bx1, by0, by1 = b['_bb']
        x0, x1 = max(ax0, bx0), min(ax1, bx1)
        y0, y1 = max(ay0, by0), min(ay1, by1)
        val = 0.0
        if x0 < x1 and y0 < y1:
            step = 1.0
            n = 0
            y = y0 + step / 2
            while y < y1:
                x = x0 + step / 2
                while x < x1:
                    if _inside(x, y, a['pts']) and _inside(x, y, b['pts']):
                        n += 1
                    x += step
                y += step
            val = n * step * step
        ov_cache[key] = val
        return val

    kept_idx = []
    for i in order:
        b = outs[i]
        pts = [tuple(q) for q in b['pts']]
        bb = b['_bb']
        ex, ey = b['c'][0], b['c'][1]
        cand = []
        for j in kept_idx:
            qb = outs[j]['_bb']
            if qb[1] < bb[0] or qb[0] > bb[1] or qb[3] < bb[2] or qb[2] > bb[3]:
                continue
            # 只与更大/保护建筑比
            if outs[j]['_a'] < b['_a'] * 0.98 and outs[j].get('tag') != 'grandstand':
                continue
            o = _ov(i, j)
            if o > 2.0:
                cand.append((o, j))
        kill = False
        if b.get('tag') != 'grandstand':
            for o, j in cand:
                frac = o / max(1.0, b['_a'])
                if frac >= 0.45:
                    kill = True
                    break
                if not b.get('name'):
                    if b.get('note') == 'plan' and frac >= 0.08:
                        kill = True
                        break
                    if b['_a'] < 1500.0 and frac >= 0.12:
                        kill = True
                        break
                    if frac >= 0.20:
                        kill = True
                        break
        if kill:
            dropped.append(b)
        else:
            kept_idx.append(i)
    outs2 = [outs[i] for i in kept_idx]
    # ⑤ 小占位块(无名 bbox<350㎡) 若距任何更大/命名/精模建筑 3.0m 内 → 剔除:
    #    这些 OSM 小附属(门廊/配电房)在场景里是灰盒子, 与大楼雨篷/阳台/台阶互相穿模。
    blocks = []
    for b in outs2:
        bb = b['_bb']
        if (not b.get('name') and b.get('tag') != 'grandstand'
                and (bb[1] - bb[0]) * (bb[3] - bb[2]) < 350.0):
            blocks.append(b)
    near_ids = set()
    for b in blocks:
        x0, x1, y0, y1 = b['_bb']
        for q in outs2:
            if q is b or q.get('tag') == 'grandstand':
                continue
            qb = q['_bb']
            if q['_a'] < b['_a'] - 1.0:
                continue
            if x0 < qb[1] + 3.0 and x1 > qb[0] - 3.0 and y0 < qb[3] + 3.0 and y1 > qb[2] - 3.0:
                near_ids.add(id(b))
                break
    if near_ids:
        outs2 = [b for b in outs2 if id(b) not in near_ids]
        dropped.extend(b for b in blocks if id(b) in near_ids)
    for b in outs2:
        b.pop('_a', None)
        b.pop('_bb', None)
    named_drop = [b.get('name') for b in dropped if b.get('name')]
    print('  [prune] 剔除重叠/压场馆轮廓 %d 栋 (含命名 %s) -> 剩 %d 栋'
          % (len(dropped), named_drop, len(outs2)))
    return outs2


def merge_plan_buildings(outs):
    """把从批后公布总平面图矢量化出来的轮廓并进建筑表。

    OSM 对本校区只覆盖 58 栋(教学科研区西半、西区生活楼大量缺失), 而规划图上
    建筑是完整画出来的 —— gdu_extract_plan.py 已按"粉色=建筑 / 洋红=用地红线"
    提取并配准到本地米。这里只补 OSM 没有的: 与已有 OSM 轮廓 bbox IoU > 0.30
    视为同一栋(OSM 有名称与真实层数, 更准), 不重复添加。
    """
    pth = os.path.join(DATA, 'plan_buildings_local.json')
    if not os.path.exists(pth):
        print('  [plan] 无 plan_buildings_local.json, 跳过')
        return outs
    plan = json.load(open(pth, encoding='utf-8'))
    boxes = [_bbox(b['pts']) for b in outs]
    # 规划图把跑道/球场也画成粉红色, 会被当成建筑提取出来(实测在田径场正中
    # 提了一个 67x66m 的"楼") —— 用运动场地范围把它们剔掉
    def in_sports(x, y):
        for sx0, sy0, hx, hy in SPORTS_BOXES:
            if abs(x - sx0) <= hx + 6 and abs(y - sy0) <= hy + 6:
                return True
        return False

    added = 0
    for it in plan:
        pts = [(round(x, 1), round(y, 1)) for x, y in it['pts']]
        if len(pts) < 3:
            continue
        bx = _bbox(pts)
        area = (bx[1] - bx[0]) * (bx[3] - bx[2])
        if area < 70.0:
            continue
        if max((_bbox_iou(bx, ob) for ob in boxes), default=0.0) > 0.30:
            continue                      # OSM 已有这栋
        cx, cy = _norm_center(pts)
        if in_sports(cx, cy):
            continue
        lv = _plan_level(cx, cy)
        if not lv:
            lv = min(zone_levels(cx, cy), area_level_cap(area))
        lv = max(1, min(int(lv), 12))
        outs.append({
            'name': '', 'levels': lv, 'h': round(lv * LEVEL_H, 1),
            'tag': 'yes', 'note': 'plan',
            'c': [round(cx, 1), round(cy, 1)], 'pts': pts, 'area': round(area, 1),
        })
        boxes.append(bx)
        added += 1
    print('  [plan] 规划图补齐 %d 栋 (总 %d)' % (added, len(outs)))
    return outs


def bake_buildings(inside_fn):
    B = json.load(open(os.path.join(RAW, 'overpass_buildings.json'), encoding='utf-8'))['elements']
    outs = []
    x0, x1, y0, y1 = PLATE_BOX
    n_off = n_tiny = n_outside = 0
    for e in B:
        t = e.get('tags', {})
        g = e.get('geometry', [])
        if len(g) < 3:
            continue
        pts = [wgs_to_local(p['lat'], p['lon']) for p in g]
        pts = [(round(x, 2), round(y, 2)) for x, y in pts]
        if pts[0] == pts[-1]:
            pts = pts[:-1]
        if len(pts) < 3:
            continue
        bx0, bx1, by0, by1 = _bbox(pts)
        if bx0 < x0 or bx1 > x1 or by0 < y0 or by1 > y1:
            n_off += 1
            continue
        cx, cy = _norm_center(pts)
        area = abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1]
                       - pts[(i + 1) % len(pts)][0] * pts[i][1]
                       for i in range(len(pts)))) * 0.5
        if area < 40.0:                      # 真面积 <40㎡ 是映射噪声
            n_tiny += 1
            continue
        # 只保留校区范围内的(向外放宽 50m) —— 其余是别的学校/小区, 层数无从考证,
        # 渲出来只会被当成"广工的楼做错了"
        if not (inside_fn(cx, cy) or inside_fn(bx0, cy) or inside_fn(bx1, cy) or
                inside_fn(cx, by0) or inside_fn(cx, by1)):
            n_outside += 1
            continue

        tag = t.get('building', 'yes')
        levels, src = None, ''
        osm_lv = t.get('building:levels')
        if osm_lv:
            try:
                levels, src = int(float(osm_lv)), 'osm'
            except ValueError:
                levels = None
        if levels is None and tag in TYPE_LEVELS:
            levels, src = TYPE_LEVELS[tag], 'type'
        if levels is None:
            pl = _plan_level(cx, cy)                        # 规划图 nF 标注(已离线提取)
            if pl:
                levels, src = pl, 'plan'
        if levels is None:
            levels, src = zone_levels(cx, cy), 'zone'
            levels = min(levels, area_level_cap(area))      # 防大盒子低层数
        levels = max(1, min(levels, 12))

        h = t.get('height', '')
        try:
            height = float(h) if h else levels * LEVEL_H
        except ValueError:
            height = levels * LEVEL_H
        outs.append({
            'name': t.get('name', ''), 'levels': levels, 'h': round(height, 1),
            'tag': tag, 'note': src,
            'c': [round(cx, 1), round(cy, 1)], 'pts': pts, 'area': round(area, 1),
        })

    # ---- 地标名称: 一栋只能被一个地标认领 ----
    claimed = set()
    for i in sorted(range(len(LANDMARKS)), key=lambda k: LANDMARKS[k][3]):
        lm_name, lx, ly, lr, lv, lm_note = LANDMARKS[i]
        lr = min(lr, 62.0)
        best, bd = None, 1e18
        for j, b in enumerate(outs):
            if j in claimed:
                continue
            if b['area'] < 380.0:
                continue
            d = math.hypot(b['c'][0] - lx, b['c'][1] - ly)
            if d < lr and d < bd:
                best, bd = j, d
        if best is not None:
            claimed.add(best)
            outs[best]['name'] = lm_name
            outs[best]['levels'] = lv
            outs[best]['h'] = round(lv * LEVEL_H, 1)
            outs[best]['note'] = lm_note

    # 追加 PDF 实测楼栋
    for eb in EXTRA_BUILDINGS:
        pts = eb['pts']
        cx, cy = _norm_center(pts)
        outs.append({
            'name': eb['name'], 'levels': eb['levels'],
            'h': round(eb['levels'] * LEVEL_H, 1), 'tag': eb['tag'],
            'note': eb['note'], 'c': [round(cx, 1), round(cy, 1)], 'pts': pts,
            'area': round((max(p[0] for p in pts) - min(p[0] for p in pts)) *
                          (max(p[1] for p in pts) - min(p[1] for p in pts)), 1),
        })

    # ---- 去重: OSM 有同一位置重复录入的轮廓(会重叠成双层墙 + 闪面) ----
    seen = {}
    keep = []
    n_dup = 0
    for b in outs:
        k = (round(b['c'][0] / 1.5), round(b['c'][1] / 1.5))
        if k in seen:
            n_dup += 1
            continue
        seen[k] = True
        keep.append(b)
    print('  [buildings] 板外 %d / 过小 %d / 校区外 %d / 重合 %d 剔除, 地标认领 %d, 保留 %d'
          % (n_off, n_tiny, n_outside, n_dup, len(claimed), len(keep)))
    return keep


def bake_boundary():
    """从 OSM relation 13970407(广东工业大学大学城校区, type=multipolygon) 重建边界。

    数据坑: 旧版 `data/gdut_boundary.json` 是把该 relation 的**所有 outer 成员 way
    首尾相接平铺成一条 485 点折线** —— 但成员 way 之间并没有这个顺序, 于是变成
    18.6km(合理周长 6.9km)、37 处 180° 折返的乱线。围墙照它画就会全校区来回穿栏杆,
    "在不在校区内"判定也会错杀 200 多栋楼。
    正确做法: 按端点把成员 way **串成闭合环**, 再取面积最大的那个当校区轮廓。
    """
    d = json.load(open(os.path.join(RAW, 'overpass_gdut_boundary.json'), encoding='utf-8'))
    el = d['elements'][0]
    ways = []
    for m in el.get('members', []):
        g = m.get('geometry') or []
        if m.get('role') in ('outer', '') and len(g) >= 2:
            ways.append([(p['lat'], p['lon']) for p in g])
    # 经纬度 → 本地米
    ways = [[wgs_to_local(la, lo) for la, lo in w] for w in ways]
    tol = 3.0

    def near(p, q):
        return (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < tol * tol

    rings = []
    pool = [list(w) for w in ways]
    while pool:
        cur = pool.pop(0)
        grew = True
        while grew:
            grew = False
            for i, w in enumerate(pool):
                if near(cur[-1], w[0]):
                    cur = cur + w[1:]
                elif near(cur[-1], w[-1]):
                    cur = cur + list(reversed(w))[1:]
                elif near(cur[0], w[-1]):
                    cur = w[:-1] + cur
                elif near(cur[0], w[0]):
                    cur = list(reversed(w))[:-1] + cur
                else:
                    continue
                pool.pop(i)
                grew = True
                break
        rings.append(cur)

    def ring_area(r):
        s = 0.0
        for i in range(len(r)):
            x1, y1 = r[i]
            x2, y2 = r[(i + 1) % len(r)]
            s += x1 * y2 - x2 * y1
        return abs(s) / 2.0

    rings = [r for r in rings if len(r) >= 4]
    rings.sort(key=ring_area, reverse=True)
    if not rings:
        return []
    # 全部外环都是校区(主环 119.8万㎡ + 次环 20.8万㎡ = 140.6万㎡ ≈ 规划 141.2万㎡)
    main = rings[0]
    if not near(main[0], main[-1]):
        main = main + [main[0]]
    print('  [boundary] relation 成员 way %d 条 → 串成 %d 环; 主环 %d 点, 面积 %.0f ㎡(%.1f 万㎡)'
          % (len(ways), len(rings), len(main), ring_area(main), ring_area(main) / 1e4))
    for r in rings[1:4]:
        print('             次环 %d 点 面积 %.0f ㎡' % (len(r), ring_area(r)))
    # 输出: 各环首尾闭合, 环与环之间插超远哨兵(消费端跳过 >120m 的段)
    out = []
    for k, r in enumerate(rings):
        rr = r + [r[0]] if not near(r[0], r[-1]) else r
        if k:
            out.append((99999.0, 99999.0))
        out.extend((round(x, 2), round(y, 2)) for x, y in rr)
    return out


def _pip(pts, px, py):
    c = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if ((y1 > py) != (y2 > py)) and (px < (x2 - x1) * (py - y1) / (y2 - y1 + 1e-12) + x1):
            c = not c
    return c


# ------------------------------------------------------------------ 校区范围修复
# 原始 data/gdut_boundary.json 是一条 485 点的折线, 但总长 18600m(合理周长约 6900m)、
# 有 37 处 180° 折返、首尾相差 850m —— 是多次抓取拼接的产物, 不是干净轮廓。
# 直接拿它做围墙 → 校区里到处是来回的栏杆; 拿它做"在不在校区内"判定 → 会把
# 行政楼/南门/板球馆都判成校外(实测错杀 215 栋)。
# 这里用栅格法重建: 把折线画到 10m 栅格上 → 膨胀连通 → 从外部泛洪 → 剩下的就是校区内部。
BND_CELL = 10.0


def _campus_region(boundary):
    """返回 (origin_x, origin_y, nx, ny, inside_set, boundary_keep_list)"""
    xs = [p[0] for p in boundary]
    ys = [p[1] for p in boundary]
    pad = 60.0
    x0, y0 = min(xs) - pad, min(ys) - pad
    nx = int((max(xs) + pad - x0) / BND_CELL) + 2
    ny = int((max(ys) + pad - y0) / BND_CELL) + 2

    def cell(x, y):
        return (int((x - x0) / BND_CELL), int((y - y0) / BND_CELL))

    occ = set()
    n = len(boundary)
    for i in range(n):
        ax, ay = boundary[i]
        bx, by = boundary[(i + 1) % n]
        L = math.hypot(bx - ax, by - ay)
        if L > 500:            # 首尾那条 850m 的假闭合边, 不参与
            continue
        steps = max(1, int(L / (BND_CELL * 0.5)))
        for k in range(steps + 1):
            t = k / steps
            occ.add(cell(ax + (bx - ax) * t, ay + (by - ay) * t))

    # 膨胀 3 格(30m)把断口连起来
    cur = set(occ)
    for _ in range(3):
        add = set()
        for (i, j) in cur:
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    add.add((i + di, j + dj))
        cur |= add
    wall = cur

    # 从外框泛洪(4 邻域), 泛不到的就是校区内部
    from collections import deque
    out = set()
    q = deque()
    for i in range(nx):
        q.append((i, 0))
        q.append((i, ny - 1))
    for j in range(ny):
        q.append((0, j))
        q.append((nx - 1, j))
    while q:
        c = q.popleft()
        i, j = c
        if c in out or c in wall:
            continue
        if not (0 <= i < nx and 0 <= j < ny):
            continue
        out.add(c)
        q.append((i + 1, j))
        q.append((i - 1, j))
        q.append((i, j + 1))
        q.append((i, j - 1))
    interior = {(i, j) for i in range(nx) for j in range(ny)
                if (i, j) not in out and (i, j) not in wall}
    return x0, y0, nx, ny, interior


def _campus_test(region):
    x0, y0, nx, ny, interior = region

    def inside(x, y):
        i = int((x - x0) / BND_CELL)
        j = int((y - y0) / BND_CELL)
        if 0 <= i < nx and 0 <= j < ny:
            return (i, j) in interior
        return False
    return inside


def _clean_boundary(boundary, region):
    """只保留真正贴在校区外轮廓上的折线段(去掉折返到内部的那些)。
    用超远哨兵点断开链 —— 消费端(gdu_collision_setup)本来就跳过 >120m 的段。"""
    x0, y0, nx, ny, interior = region
    # 外轮廓格 = 内部格中与"非内部"相邻的
    edge = set()
    for (i, j) in interior:
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if (i + di, j + dj) not in interior:
                edge.add((i, j))
                break

    def near_edge(x, y, r=2):
        ci = int((x - x0) / BND_CELL)
        cj = int((y - y0) / BND_CELL)
        for di in range(-r, r + 1):
            for dj in range(-r, r + 1):
                if (ci + di, cj + dj) in edge:
                    return True
        return False

    outl = []
    kept = 0
    n = len(boundary)
    for i in range(n):
        ax, ay = boundary[i]
        bx, by = boundary[(i + 1) % n]
        L = math.hypot(bx - ax, by - ay)
        if L > 500:
            continue
        mx, my = (ax + bx) / 2, (ay + by) / 2
        if near_edge(ax, ay) and near_edge(bx, by) and near_edge(mx, my):
            outl.append((ax, ay))
            outl.append((bx, by))
            kept += 1
        else:
            outl.append((99999.0, 99999.0))      # 断链哨兵
    # 去掉连续重复点
    res = []
    for p in outl:
        if not res or res[-1] != p:
            res.append(p)
    return res, kept


def _norm_center(pts):
    """轮廓中心: 面积加权比顶点平均稳(长条建筑顶点平均会偏)"""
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


def main():
    clean_bnd = bake_boundary()

    def inside_fn(x, y):
        # 多环: 在任意一个外环内即算校区内
        ring = []
        for p in clean_bnd:
            if p[0] > 90000:
                if len(ring) >= 4 and _pip(ring, x, y):
                    return True
                ring = []
                continue
            ring.append(p)
        return len(ring) >= 4 and _pip(ring, x, y)

    out = {
        'meta': {
            'origin_wgs84': [LAT0, LON0],
            'origin_desc': '图书馆广场(图书馆中心, WGS84)',
            'crs': 'local ENU meters, X=East, Y=North, Z=Up',
            'level_h_m': LEVEL_H,
        },
        'roads': bake_roads(),
        'buildings': prune_overlaps(apply_curated(assign_poly_levels(
            resolve_overlaps(merge_plan_buildings(bake_buildings(inside_fn)))))),
        'boundary': [(round(x, 2), round(y, 2)) for x, y in clean_bnd],
    }
    path = os.path.join(DATA, 'gdu_scene_data.json')
    json.dump(out, open(path, 'w', encoding='utf-8'), ensure_ascii=False)
    named = sum(1 for b in out['buildings'] if b['name'])
    import collections
    print('roads: %d, buildings: %d (named %d), boundary: %d' %
          (len(out['roads']), len(out['buildings']), named, len(out['boundary'])))
    print('  层数分布:', dict(sorted(collections.Counter(
        b['levels'] for b in out['buildings']).items())))
    print('  类型分布:', dict(collections.Counter(
        b['tag'] for b in out['buildings']).most_common()))
    print('  层数来源:', dict(collections.Counter(
        b['note'] if b['note'] in ('osm', 'type', 'zone', 'plan') else 'landmark'
        for b in out['buildings'])))
    print('written:', path)


if __name__ == '__main__':
    main()
