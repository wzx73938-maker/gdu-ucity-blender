# -*- coding: utf-8 -*-
"""
gdu_fetch_dem.py — 拉取真实 DEM 高程(AWS Terrarium 公开瓦片, 无鉴权)
产出 data/gdu_dem.json: {lat0,lon0,lat1,lon1, rows,cols, grid[][]} 高程=绝对海拔(米)
"""
import json, math, os, urllib.request, io
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')

# 校区范围+余量 (原点=图书馆 23.040127,113.389745)
LAT0, LON0 = 23.040127, 113.389745
MARGIN_M = 1300.0
dlat = MARGIN_M / 110540.0
dlon = MARGIN_M / (111320.0 * math.cos(math.radians(LAT0)))
S, Wn, N, E = LAT0 - dlat, LON0 - dlon, LAT0 + dlat, LON0 + dlon
print('bbox', S, Wn, N, E)

Z = 15
n = 2 ** Z
def lonlat_to_tile(lon, lat):
    x = int((lon + 180.0) / 360.0 * n)
    lat_r = math.radians(lat)
    y = int((1.0 - math.log(math.tan(lat_r) + 1.0 / math.cos(lat_r)) / math.pi) / 2.0 * n)
    return x, y

x0, y0 = lonlat_to_tile(Wn, N)   # 左上
x1, y1 = lonlat_to_tile(E, S)   # 右下
print('tiles x', x0, x1, 'y', y0, y1)

tiles = {}
for tx in range(x0, x1 + 1):
    for ty in range(y0, y1 + 1):
        key = (tx, ty)
        url = f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{tx}/{ty}.png'
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={'User-Agent': 'gdu-ucity-dem/1.0'})
                with urllib.request.urlopen(req, timeout=30) as r:
                    png = r.read()
                tiles[key] = Image.open(io.BytesIO(png)).convert('RGB')
                print('tile', Z, tx, ty, 'ok')
                break
            except Exception as ex:
                print('tile', Z, tx, ty, 'fail', ex)

# 采样网格
COLS, ROWS = 260, 220
grid = []
def tile_height_at(px, py):
    # 全局像素坐标 -> 瓦片
    tx, lx = divmod(px, 256)
    ty, ly = divmod(py, 256)
    img = tiles.get((tx, ty))
    if img is None:
        return None
    r, g, b = img.getpixel((lx, ly))
    return (r * 256 + g + b / 256.0) - 32768.0

# 全局像素范围
PX0, PY0 = x0 * 256, y0 * 256
PX1, PY1 = (x1 + 1) * 256, (y1 + 1) * 256

for j in range(ROWS):
    row = []
    lat = N - (N - S) * j / (ROWS - 1)
    for i in range(COLS):
        lon = Wn + (E - Wn) * i / (COLS - 1)
        # 经纬 -> 全局像素(浮点)
        fx = (lon + 180.0) / 360.0 * n * 256
        lat_r = math.radians(lat)
        fy = (1.0 - math.log(math.tan(lat_r) + 1.0 / math.cos(lat_r)) / math.pi) / 2.0 * n * 256
        px, py = int(fx), int(fy)
        h = tile_height_at(px, py)
        if h is None:
            h = 20.0
        row.append(round(h, 2))
    grid.append(row)

# 统计
flat = [v for row in grid for v in row]
print('elev min/max/mean: %.1f %.1f %.1f' % (min(flat), max(flat), sum(flat)/len(flat)))
# 图书馆处高程
import bisect
def elev_at(lat, lon):
    j = int((N - lat) / (N - S) * (ROWS - 1))
    i = int((lon - Wn) / (E - Wn) * (COLS - 1))
    return grid[j][i]
print('elev at library: %.2f (规划图: 室内±0.000=20.4m)' % elev_at(LAT0, LON0))
print('elev at south gate: %.2f' % elev_at(LAT0 - 529/110540, LON0 + 184/(111320*math.cos(math.radians(LAT0)))))

with open(os.path.join(DATA, 'gdu_dem.json'), 'w', encoding='utf-8') as f:
    json.dump({'S': S, 'W': Wn, 'N': N, 'E': E, 'rows': ROWS, 'cols': COLS,
               'lat0': LAT0, 'lon0': LON0, 'grid': grid}, f)
print('written gdu_dem.json')
