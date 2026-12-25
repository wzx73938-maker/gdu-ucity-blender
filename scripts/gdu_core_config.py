# -*- coding: utf-8 -*-
"""
gdu_core_config.py — 全项目常量与共享函数
坐标系: 原点=图书馆广场(图书馆中心)  X东 Y北 Z上  单位=米
"""
import os, math, json

# ---- 路径 ----
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, 'data')
RAW_DIR = os.path.join(DATA_DIR, 'raw')    # OSM 原始抓取(2026-12-18 整理: 原 data/overpass_*.json)
REF_DIR = os.path.join(ROOT, 'ref')
SCENE_DATA = os.path.join(DATA_DIR, 'gdu_scene_data.json')
COLLIDER_DATA = os.path.join(DATA_DIR, 'gdu_colliders.json')
BLEND_PATH = os.path.join(ROOT, 'gdu_ucity_phase1.blend')

# ---- 原点(真实经纬) ----
ORIGIN_WGS84 = (23.040127, 113.389745)  # 图书馆中心
LIBRARY_GROUND_Z = 20.4                 # 图书馆室内±0.000 = 绝对高程20.4m(规划图注记)

# ---- 起步点 ----
# 阶段6: 南门精模建成后, 起步点从原来被顶棚盖住的南门内侧南移到门外的
# 校门广场 (184,-548) —— 朝北正好看到"广东工业大学"门楣与校内景深。
START_POS = (184.0, -548.0)
START_YAW_DEG = 0.0           # 绕Z旋转: 0=朝北(+Y)
EYE_HEIGHT = 1.7              # 第一人称视高(米)
WALK_SPEED = 3.2              # m/s
RUN_SPEED = 7.0               # m/s (Shift)
PLAYER_RADIUS = 0.45          # 碰撞半径(米)

# ---- 地形(真实 DEM: AWS Terrarium z15, data/gdu_dem.json) ----
# DEM 实际覆盖本地 x/y ∈ [-1300,1300]（超出会回退合成地形并产生断层）。
# 注意: 校区并不以图书馆为中心 —— 校区外包 x[-1222,828] y[-517,868],
#      几何中心在 (-197, 175)。地形板/远景板/总览机位一律按**校区中心**取,
#      否则俯视图必然切掉北侧宿舍带与西侧体育区。
TERRAIN_CENTER = (-105.0, 195.0)  # 地形板中心(米) —— 按校区几何中心取
TERRAIN_SIZE = (2370.0, 1710.0)   # 地形板尺寸(米) -> x[-1290,1080] y[-660,1050]
TERRAIN_SEG = 240                 # 网格分段(约 10m 一格)
DEM_HALF = 1280.0                 # DEM 安全半宽(米)

# 校区外包盒(边界实测) —— 总览机位/正交俯视按它取景
CAMPUS_BBOX = (-1222.0, 828.0, -517.0, 868.0)
CAMPUS_CENTER = (-197.0, 175.5)

# ---- 远景(校园外的大范围背景地面, 消除"地平线黑洞/地形板边缘") ----
# 阶段6: 800m 高空航拍时, 16km 的远景板在画面顶部仍会露黑边(需要 ≥ h/tan(半画角)),
#        所以放大到 26km —— 从 900m 高俯视 28mm 镜头时正好铺满整幅画面。
FAR_SIZE = 26000.0                # 远景板尺寸(米)
FAR_SEG = 130                     # 远景板分段(200m 一格)
FAR_BLEND = 900.0                 # 从 DEM 边界过渡到远景平原的距离(米)
FAR_PLAIN_Z = 3.0                 # 远景平原基准高程(米, 珠三角冲积平原/河网)
LAKE_LEVEL_AUTO = True            # 湖面高程按湖区 DEM 自动取
LAKE_LEVEL = 5.2                  # 兜底值(待核实)

_dem = None


def _load_dem():
    global _dem
    if _dem is None:
        with open(os.path.join(DATA_DIR, 'gdu_dem.json'), encoding='utf-8') as f:
            d = json.load(f)
        _dem = d
    return _dem


def _raw_h(x, y):
    """合成高程兜底(DEM 缺失时): 东高西低+缓丘"""
    z = 0.0115 * y
    z += 1.2 * math.sin(x * 0.006 + 1.3) * math.cos(y * 0.0045)
    z += 0.5 * math.sin((x + y) * 0.0025)
    z += 1.6 * math.exp(-((x * x + (y - 10) ** 2)) / (180.0 ** 2))
    z -= 2.4 * math.exp(-(((x + 30) ** 2 + (y + 220) ** 2)) / (240.0 ** 2))
    return z


_H00 = _raw_h(0.0, 0.0)


def _terrain_raw(x, y):
    """本地高程(米, 绝对海拔)。优先真实 DEM 双线性插值; 失败回退合成地形。"""
    try:
        d = _load_dem()
        S, W, N, E = d['S'], d['W'], d['N'], d['E']
        ROWS, COLS, grid = d['rows'], d['cols'], d['grid']
        lat = d['lat0'] + y / 110540.0
        lon = d['lon0'] + x / (111320.0 * math.cos(math.radians(d['lat0'])))
        if not (S <= lat <= N and W <= lon <= E):
            raise ValueError('out of dem')
        j = (N - lat) / (N - S) * (ROWS - 1)
        i = (lon - W) / (E - W) * (COLS - 1)
        j0, i0 = int(j), int(i)
        j1, i1 = min(j0 + 1, ROWS - 1), min(i0 + 1, COLS - 1)
        fj, fi = j - j0, i - i0
        z = (grid[j0][i0] * (1 - fi) * (1 - fj) + grid[j0][i1] * fi * (1 - fj)
             + grid[j1][i0] * (1 - fi) * fj + grid[j1][i1] * fi * fj)
        return float(z)
    except Exception:
        return LIBRARY_GROUND_Z + _raw_h(x, y) - _H00


# ---- 阶段5 场地台面(terracing) -------------------------------------------
# 运动场地必须水平, 但 DEM 在体育区受"体育馆屋面 + 中环西路路基"影响, 高差极大
# (田径场地块 1.1m ~ 9.9m)。若让场地去贴合地形, 跑道会出现 5.6% 纵坡 —— 一眼假。
# 因此把场地所在区块的地形**本身**整平为平台, 边缘 smoothstep 放坡回自然地形。
# 这样"地形—场地—道路—相机"始终一致, 既不会悬空也不会被地形埋掉。
# (cx, cy, rx, ry, 平台高程, 放坡宽度)  单位: 米
PLATFORMS = [
    # 阶段7.2 按批后公布总平面图纠正: 运动场在图书馆西南, 不在 (-402,249)
    # 2026-12-18 第八轮: 田径场平台原 (90x115) 过大且排在首位, 被后面 排球场(5.2)/
    # 篮球场(5.2)/足球场(4.6) 平台整片覆盖 → 内场东半 5.2m vs 西半 3.2m, 2m 断裂,
    # 8 道环带/内场草坪呈折叠三角面。改为刚好包住 跑道+看台+四角灯(64x106) 并排到最后
    # 让它在重叠区优先(东侧排球场落在平整区内, 场地与大场同高 3.2 即可)。
    (-215.0,  -10.0, 38.0,  53.0, 4.60, 40.0),   # 足球场(图书馆正西)
    (-290.0,  -18.0, 36.0,  49.0, 5.20, 35.0),   # 篮球场(图书馆西)
    (-193.0,  -67.0, 14.0,  86.0, 5.20, 25.0),   # 排球场(田径场东)
    (-898.3, 166.8, 95.0, 95.0, 3.60, 50.0),     # 板球比赛场
    (-528.0, 194.0, 50.0, 45.0, 8.50, 35.0),     # 游泳中心/泳池区
    (-660.5, 278.0, 32.0, 58.0, 5.80, 35.0),     # 篮球场(西)
    (-401.8, 249.2, 40.0, 55.0, 6.20, 40.0),    # 旧区球场区(规划图标"标准田径场/篮球场×3",
    #   OSM 有 soccer pitch c=(-395.0,238.2) 与篮球场) — 阶段7.2 把田径场迁到
    #   (-232,-157) 后此地保留为球场区台面(高程 6.20 与原规划一致), 不删平台。
    (-670.1, 872.6, 60.0, 70.0, 1.80, 40.0),     # 足球场(北)
    (102.4, 751.0, 32.0, 42.0, 10.70, 30.0),     # 东区篮球场
    (316.0, 713.7, 22.0, 22.0, 13.90, 25.0),
    (-26.1, 876.8, 17.0, 24.0, 13.70, 25.0),
    (-931.6, 529.7, 32.0, 48.0, 3.50, 35.0),     # 西区健身公园
    (-940.1, 613.1, 36.0, 52.0, 3.60, 35.0),
    (-844.8, -173.8, 26.0, 26.0, 1.60, 25.0),    # 篮球场(板球场南)
    (-1265.0, 281.0, 30.0, 45.0, -1.50, 25.0),   # 篮球场(西界外)
    (-232.0, -157.0, 64.0, 106.0, 3.20, 45.0),   # 田径场+看台+灯杆(末位优先；见上 2026-12-18 注)
    (188.0, -509.0, 54.0, 25.0, 2.80, 28.0),     # 阶段6 南门灰空间平台
    # 2026-12-19 第十八轮: 校前广场落地平台 —— 原 160x60m 铺装直接贴在 0.5~9.3m 的
    # 山坡上(4m 网格砖面被 10m 地形粗网格顶出大片绿斑, 旗杆/花池/阻车桩被埋/穿面);
    # 整平成 2.8m 与南门平台同高, 与平台重叠段同为 2.8 不影响原平台。
    (188.0, -559.5, 78.5, 32.0, 2.80, 30.0),
]


def _base_terrain_h(x, y):
    """DEM + 场地平台(不含湖盆下挖) —— 供湖盆水位计算与最终地形调用"""
    z = _terrain_raw(x, y)
    for cx, cy, rx, ry, lv, bl in PLATFORMS:
        dx = abs(x - cx) - rx
        dy = abs(y - cy) - ry
        if dx <= 0.0 and dy <= 0.0:
            z = lv                      # 平台内部: 完全水平
            continue
        d = math.hypot(dx if dx > 0.0 else 0.0, dy if dy > 0.0 else 0.0)
        if d >= bl:
            continue
        t = 1.0 - d / bl
        t = t * t * (3.0 - 2.0 * t)     # smoothstep 放坡
        z = z * (1.0 - t) + lv * t
    return z


# ---------------------------------------------------------------- 湖盆(第20轮)
# 背景: 实测校区 6 条 OSM 水体共约 10.5 万㎡(团结湖 5.4 万㎡环抱图书馆南麓),
# 旧 _water_mesh 只画"地面低于 lvl"的格子 → 湖底 DEM 高于水位, 全湖只出了 2,112㎡
# 水面, 用户反馈"不像我们学校"。这里把湖多边形内的地形下挖成湖盆并给出局部水位,
# 水面模块直接按格铺水。
# ---------------------------------------------------------------- 湖盆(第20轮 H: 连续函数式)
# 原则: ① 地形按"到湖多边形的有符号距离"平滑下挖(10m 过渡带宽, 无任何方格台阶);
# ② 水面 = 湖多边形精确三角化的整片水平面(边界 100% 精确, 绝对水平, 极低面数);
# ③ 建筑基座/道路在湖内局部平滑垫高到水位之上 → 形成自然岛屿与跨湖堤路, 渲染深度
#    自动遮挡水下部分的水面, 无需任何"挖洞", 因此水面永远完整连续。
_LAKE = None
_LAKE_WALK = ('pedestrian', 'footway', 'path', 'steps', 'cycleway', 'track')
# 广场保护框(不参与湖盆): 南门校前广场/平台、图书馆东广场
_LAKE_PLAZA = ((100.0, 276.0, -600.0, -522.0), (28.0, 128.0, -80.0, 70.0))


def _in_plaza(x, y):
    for x0, x1, y0, y1 in _LAKE_PLAZA:
        if x0 <= x <= x1 and y0 <= y <= y1:
            return True
    return False


def _seg_d2(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy or 1.0
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
    qx, qy = x1 + dx * t, y1 + dy * t
    return (px - qx) ** 2 + (py - qy) ** 2


def _signed_dist(x, y, pts, bb):
    d2 = min(_seg_d2(x, y, pts[i][0], pts[i][1], pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1])
             for i in range(len(pts)))
    c = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            c = not c
        j = i
    return -math.sqrt(d2) if c else math.sqrt(d2)


def _lake_specs():
    """懒加载: [(poly_pts, bbox, lvl, (bgrid_bbs, rgrid_segs))] —— 每条水体一个常量水位"""
    global _LAKE
    if _LAKE is not None:
        return _LAKE
    _LAKE = []
    raw = os.path.join(RAW_DIR, 'overpass_leisure.json')
    if not os.path.exists(raw):
        return _LAKE
    try:
        lj = json.load(open(raw, encoding='utf-8'))
    except Exception:
        return _LAKE
    polys = []
    for e in lj.get('elements', []):
        if e.get('tags', {}).get('natural') != 'water':
            continue
        g = e.get('geometry') or []
        if len(g) < 3:
            continue
        pts = [((p['lon'] - 113.389745) * 111320.0 * math.cos(math.radians(23.040127)),
                (p['lat'] - 23.040127) * 110540.0) for p in g]
        xs = [q[0] for q in pts]
        ys = [q[1] for q in pts]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        a2 = abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1]
                     - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))) * 0.5
        if a2 < 800.0 or not (-1180.0 <= cx <= 420.0 and -665.0 <= cy <= 950.0):
            continue
        # 去掉重复相邻顶点以加速
        clean = [pts[0]]
        for q in pts[1:]:
            if math.hypot(q[0] - clean[-1][0], q[1] - clean[-1][1]) > 0.5:
                clean.append(q)
        polys.append((clean, (min(xs), max(xs), min(ys), max(ys))))

    try:
        sd = load_scene_data()
    except Exception:
        sd = {'buildings': [], 'roads': []}
    bbs = []
    for b in sd['buildings']:
        bpts = b.get('pts') or []
        if len(bpts) < 3:
            continue
        bxs = [q[0] for q in bpts]
        bys = [q[1] for q in bpts]
        bbs.append((min(bxs) - 3.0, max(bxs) + 3.0, min(bys) - 3.0, max(bys) + 3.0))
    roads = []
    for r in sd['roads']:
        if r.get('hw') in _LAKE_WALK:
            continue
        rp = r['pts']
        hw = float(r.get('w', 4.0)) + 0.8
        for i in range(len(rp) - 1):
            roads.append((rp[i][0], rp[i][1], rp[i + 1][0], rp[i + 1][1], hw))

    specs = []
    for pts, bb in polys:
        x0, x1, y0, y1 = bb
        hs = []
        gx = x0 + 2.0
        while gx < x1:
            gy = y0 + 2.0
            while gy < y1:
                sdv = _signed_dist(gx, gy, pts, bb)
                if sdv < -3.0 and not _in_plaza(gx, gy):
                    hs.append(_base_terrain_h(gx, gy))
                gy += 12.0
            gx += 12.0
        if not hs:
            continue
        hs.sort()
        lvl = hs[int(len(hs) * 0.38)]
        specs.append((pts, (x0 - 16.0, x1 + 16.0, y0 - 16.0, y1 + 16.0), lvl))
    _LAKE = specs
    return specs


def _lake_context(x, y):
    """返回 (sd, lvl, kind, target_override) —— kind: 'bed'/'island'/'causeway'"""
    specs = _lake_specs()
    best = None
    for pts, bb, lvl in specs:
        if not (bb[0] <= x <= bb[1] and bb[2] <= y <= bb[3]):
            continue
        sdv = _signed_dist(x, y, pts, bb)
        if sdv < 14.0 and (best is None or sdv < best[0]):
            best = (sdv, lvl)
    if best is None or _in_plaza(x, y):
        return None
    sdv, lvl = best
    # 是否建筑格(外扩3m)
    for bx0, bx1, by0, by1 in _lake_bboxes():
        if bx0 <= x <= bx1 and by0 <= y <= by1:
            return (sdv, lvl, 'island', max(lvl + 0.35, _base_terrain_h(x, y)))
    # 是否道路走廊
    hw_lim = None
    for x1, y1, x2, y2, hw in _lake_road_segs():
        if min(x1, x2) - hw > x or max(x1, x2) + hw < x or min(y1, y2) - hw > y or max(y1, y2) + hw < y:
            continue
        if _seg_d2(x, y, x1, y1, x2, y2) <= hw * hw:
            return (sdv, lvl, 'causeway', max(lvl + 0.25, _base_terrain_h(x, y)))
    return (sdv, lvl, 'bed', lvl - 1.2)


_LAKE_BBS = None
_LAKE_RS = None


def _lake_bboxes():
    global _LAKE_BBS
    if _LAKE_BBS is None:
        _LAKE_BBS = []
        try:
            sd = load_scene_data()
            for b in sd['buildings']:
                p = b.get('pts') or []
                if len(p) >= 3:
                    xs = [q[0] for q in p]
                    ys = [q[1] for q in p]
                    _LAKE_BBS.append((min(xs) - 3.0, max(xs) + 3.0, min(ys) - 3.0, max(ys) + 3.0))
        except Exception:
            pass
    return _LAKE_BBS


def _lake_road_segs():
    global _LAKE_RS
    if _LAKE_RS is None:
        _LAKE_RS = []
        try:
            sd = load_scene_data()
            for r in sd['roads']:
                if r.get('hw') in _LAKE_WALK:
                    continue
                rp = r['pts']
                hw = float(r.get('w', 4.0)) + 0.8
                for i in range(len(rp) - 1):
                    _LAKE_RS.append((rp[i][0], rp[i][1], rp[i + 1][0], rp[i + 1][1], hw))
        except Exception:
            pass
    return _LAKE_RS


def lake_water_quads():
    """兼容接口: 返回整湖精确多边形面(不再逐格) —— 由 terrain_base 的 _water_mesh 专用"""
    return []


def lake_surface_polys():
    """供 gdu_terrain_base 铺水平湖面: [(poly_pts, lvl), ...]"""
    return [(pts, lvl) for pts, bb, lvl in _lake_specs()]


def terrain_h(x, y):
    """最终地形高程 = 真实 DEM + 场地台面整平 + 湖盆平滑下挖/岛堤垫高。全项目统一入口。"""
    z = _base_terrain_h(x, y)
    ctx = _lake_context(x, y)
    if ctx is None:
        return z
    sdv, lvl, kind, tgt = ctx
    # sd=-2m 以内(湖心侧) 100% 湖盆; 向外 14m 平滑过渡回岸边原地形
    w = max(0.0, min(1.0, (14.0 - max(sdv, -2.0)) / 14.0))
    w = w * w * (3.0 - 2.0 * w)
    return z * (1.0 - w) + tgt * w


def load_scene_data():
    with open(SCENE_DATA, encoding='utf-8') as f:
        return json.load(f)


# ---- OSM 异常建筑过滤 ----------------------------------------------------
# 原始数据里混有把"屋面/场地/车站广场"误标成 building 的超大轮廓:
#   ① 42.3 万㎡ (915×463m, tag=roof) —— 罩住整个校前区, 会被渲成一块巨大板块,
#      也会挡住南门起步点;
#   ② 12.7 万㎡ 大学城南站(tag=train_station) —— 实际是整个站前广场范围。
# 两者都远超任何真实单体建筑, 统一剔除。
MAX_BUILDING_FOOTPRINT = 60000.0   # ㎡


def building_area(rec):
    pts = rec['pts']
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (max(xs) - min(xs)) * (max(ys) - min(ys))


def base_z(rec, sink=0.5, samples=12):
    """建筑底面高程 = 足迹范围内**地形最低点** - sink。

    阶段6 修: 原来取质心地形 -0.5, 但 101/342 栋的足迹跨 2m 以上地形
    (最夸张的 20m+), 取质心会让半栋楼悬空。取最低点保证一定"坐"进地面,
    高的一侧被地形盖住, 视觉上永远不悬空。
    """
    pts = rec['pts']
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    zs = [terrain_h(x, y) for x, y in pts]
    cx = sum(xs) / len(xs)
    cy = sum(ys) / len(ys)
    zs.append(terrain_h(cx, cy))
    for i in range(samples):
        t = (i + 0.5) / samples
        zs.append(terrain_h(min(xs) + (max(xs) - min(xs)) * t, cy))
        zs.append(terrain_h(cx, min(ys) + (max(ys) - min(ys)) * t))
    return min(zs) - sink


def valid_building(rec):
    """False = OSM 异常超大轮廓, 不参与建模/碰撞/绿化避让"""
    return building_area(rec) <= MAX_BUILDING_FOOTPRINT


# ---- 追加碰撞盒登记处 ---------------------------------------------------
# 各模块(运动场地/南门/路灯…)把自己需要的碰撞盒登记到这里, gdu_collision_setup 统一
# 收集写入 data/gdu_colliders.json。按几何去重, 同一进程内重复 build 不会翻倍。
EXTRA_COLLIDERS = []
_COLLIDER_KEYS = set()

# 类型化建筑主入口登记表: name -> (ex, ey, nx, ny, w, hh)  (2026-12-19 第十八轮)
# gdu_detail_zones.build_one 写入; gdu_env_landscape 铺装/花池据此避开台阶+雨篷柱。
ENTRANCES = {}


def add_collider(x0, x1, y0, y1, z_top, tag, shrink=0.0):
    """登记一个 AABB 碰撞盒(米)。shrink>0 时四边内缩, 避免细杆卡住玩家。"""
    x0, x1 = min(x0, x1) + shrink, max(x0, x1) - shrink
    y0, y1 = min(y0, y1) + shrink, max(y0, y1) - shrink
    if x1 - x0 < 0.05 or y1 - y0 < 0.05:
        return
    key = (round(x0, 2), round(x1, 2), round(y0, 2), round(y1, 2), tag)
    if key in _COLLIDER_KEYS:
        return
    _COLLIDER_KEYS.add(key)
    EXTRA_COLLIDERS.append([round(x0, 2), round(x1, 2), round(y0, 2), round(y1, 2),
                            round(float(z_top), 2), tag])


def far_h(x, y):
    """远景地面高程: DEM 内=真实高程; DEM 外=沿边界外推 900m 过渡到冲积平原+缓丘。
    用途: 铺一张 18km 的大底板, 消除"地形板边缘露出虚空"的假象。"""
    ax, ay = abs(x), abs(y)
    if ax <= DEM_HALF and ay <= DEM_HALF:
        return terrain_h(x, y)
    base = terrain_h(min(max(x, -DEM_HALF + 10.0), DEM_HALF - 10.0),
                     min(max(y, -DEM_HALF + 10.0), DEM_HALF - 10.0))
    d = max(ax - DEM_HALF, ay - DEM_HALF)
    t = min(1.0, d / FAR_BLEND)
    plain = (FAR_PLAIN_Z
             + 7.0 * math.sin(x * 0.00042 + 0.6) * math.cos(y * 0.00037)
             + 3.5 * math.sin((x + y) * 0.00095)
             + 1.8 * math.cos(x * 0.0019 - y * 0.0013))
    return base * (1.0 - t) + plain * t


def load_colliders():
    with open(COLLIDER_DATA, encoding='utf-8') as f:
        return json.load(f)


# ---- 集合/材质命名规范: gdu_类别_名称 ----
COL_TERRAIN = 'gdu_terrain_base'
COL_ROADS = 'gdu_road_network'
COL_BUILDINGS = 'gdu_building_blocks'
COL_COLLISION = 'gdu_collision_setup'
COL_ENV = 'gdu_env_lighting'
COL_SPORTS = 'gdu_sports_grounds'
COL_FACILITIES = 'gdu_env_facilities'
COL_DEBUG = 'gdu_debug_markers'

# ---- 阶段6 校园设施配色 ----
COLOR_LAMP_POLE = (0.22, 0.23, 0.25, 1)     # 灯杆(深灰金属)
COLOR_LAMP_GLOW = (1.00, 0.72, 0.38, 1)     # 灯头暖光(自发光)
COLOR_FENCE_POST = (0.30, 0.31, 0.33, 1)    # 围墙立柱
COLOR_FENCE_BAR = (0.34, 0.35, 0.37, 1)     # 围墙横杆
COLOR_FENCE_BASE = (0.62, 0.60, 0.56, 1)    # 围墙基座(混凝土)
COLOR_STONE_STELE = (0.50, 0.47, 0.42, 1)   # 校名巨石
COLOR_CANOPY_GRID = (0.68, 0.68, 0.66, 1)   # 南门网格顶棚
COLOR_PARKING = (0.80, 0.80, 0.78, 1)       # 停车位划线

# ---- 阶段5 运动场地配色 ----
COLOR_TRACK = (0.36, 0.13, 0.10, 1)       # 塑胶跑道(暗砖红)
COLOR_TRACK_ALT = (0.44, 0.17, 0.12, 1)   # 塑胶跑道(浅一档, 分道交替)
COLOR_TURF = (0.11, 0.27, 0.10, 1)        # 球场草坪(比大草深)
COLOR_TURF_ALT = (0.15, 0.33, 0.13, 1)    # 草坪修剪条纹
COLOR_LINE_WHITE = (0.88, 0.88, 0.85, 1)  # 场地白线
COLOR_CLAY = (0.58, 0.45, 0.30, 1)        # 板球投球道/sand
COLOR_COURT_BLUE = (0.13, 0.25, 0.42, 1)  # 丙烯酸硬地(蓝)
COLOR_COURT_GREEN = (0.10, 0.30, 0.22, 1)  # 丙烯酸硬地(绿)
COLOR_COURT_RED = (0.44, 0.16, 0.12, 1)   # 丙烯酸硬地(红棕)
COLOR_DECK = (0.72, 0.71, 0.67, 1)        # 泳池铺装/混凝土地坪
COLOR_POOL = (0.05, 0.30, 0.42, 1)        # 泳池水
COLOR_METAL = (0.60, 0.62, 0.66, 1)       # 器材金属(灯柱/网柱/杆)

# 阶段标记(占位体块用色)
COLOR_LIBRARY = (0.28, 0.16, 0.10, 1)     # 褐色 图书馆
COLOR_TEACH = (0.55, 0.62, 0.52, 1)       # 灰绿 教学楼
COLOR_ADMIN = (0.75, 0.73, 0.68, 1)       # 浅灰白 行政
COLOR_DORM = (0.72, 0.45, 0.38, 1)        # 砖红 宿舍
COLOR_SPORTS = (0.62, 0.66, 0.72, 1)      # 银灰 体育
COLOR_SERVICE = (0.70, 0.62, 0.45, 1)     # 土黄 饭堂/服务
COLOR_OTHER = (0.58, 0.58, 0.58, 1)       # 中灰 其他
COLOR_ROAD = (0.205, 0.208, 0.215, 1)     # 沥青(较上一版提亮, 黄昏下才看得清)
COLOR_PATH = (0.46, 0.45, 0.42, 1)        # 步道/铺地
COLOR_GRASS = (0.18, 0.30, 0.14, 1)       # 草地
COLOR_WATER = (0.045, 0.13, 0.17, 1)      # 湖水(深, 靠菲涅耳泛天光)
COLOR_WALL = (0.55, 0.52, 0.46, 1)        # 围墙

# 已精模的楼(gdu_detail_library / gdu_detail_admin 生成)
DETAILED_BUILDINGS = ('图书馆', '校行政办公楼', '综合楼', '大讲堂', '会议中心')
# 类型化立面(gdu_detail_zones 生成)的最小足迹面积(㎡); 以下由占位体块兜底
ZONE_MIN_AREA = 350.0


def building_color(name, tag):
    """按建筑类别给占位体块配色"""
    n = name or ''
    if '图书馆' in n:
        return COLOR_LIBRARY
    if any(k in n for k in ('教学', '实验', '学院', '科技', '实训', '理学', '工学', '大教室')):
        return COLOR_TEACH
    if any(k in n for k in ('行政', '会议', '大讲堂', '综合楼', '礼堂', '报告厅')):
        return COLOR_ADMIN
    if any(k in n for k in ('宿舍', '公寓')):
        return COLOR_DORM
    if any(k in n for k in ('体育', '游泳', '板球', '风雨', '运动', '球')):
        return COLOR_SPORTS
    if any(k in n for k in ('饭堂', '食堂', '服务', '超市', '商业')):
        return COLOR_SERVICE
    if tag in ('dormitory', 'apartments'):
        return COLOR_DORM
    if tag in ('university', 'school'):
        return COLOR_TEACH
    return COLOR_OTHER
