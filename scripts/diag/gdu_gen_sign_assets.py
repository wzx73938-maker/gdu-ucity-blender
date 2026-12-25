# -*- coding: utf-8 -*-
"""
gdu_gen_sign_assets.py — 生成命名建筑入口匾额贴图字（2026-12-18 第五轮）

替代 Blender Text→Mesh（每个汉字上万面，28 块匾 = 字体网格 ~29MB，把 .blend 顶到
140MB）。本脚本用系统 SimHei 把楼名排成「深色匾底 + 金字 + 细金边」的 PNG，
运行时 `gdu_detail_zones._add_name_sign` 只在匾额正面贴一张 2 三角面贴片。

运行（需要 Pillow，Blender 自带 Python 没有）:
  "D:/Program Files/Python313/python.exe" scripts/diag/gdu_gen_sign_assets.py
产出: data/signs/<md5(name)[:10]>.png   （128 px/m，按匾额长宽比出图）

规则与 gdu_detail_zones 保持一致:
  · 跳过 DETAILED_BUILDINGS（图书馆/校行政办公楼/综合楼/大讲堂/会议中心）
  · 跳过 sports 类关键词（体育/游泳/板球/风雨/运动 —— 该风格不挂匾）
  · 跳过 tag=roof 长条连廊/矮棚（新科技大楼 11F 27x22 保留）
"""
import os, sys, json, math, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from gdu_core_config import DETAILED_BUILDINGS  # noqa

from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(ROOT, 'data', 'signs')
os.makedirs(OUT, exist_ok=True)
FONT_PATH = r'C:\Windows\Fonts\simhei.ttf'
PPM = 128  # 像素/米


def _edges(pts):
    n = len(pts)
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    out = []
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L < 1.0:
            continue
        nx, ny = -dy / L, dx / L
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if (mx - cx) * nx + (my - cy) * ny < 0:
            nx, ny = -nx, -ny
        out.append(((x1, y1), (x2, y2), (nx, ny), L))
    return out


def want(rec):
    name = rec.get('name') or ''
    if not name:
        return False
    if any(s in name for s in DETAILED_BUILDINGS):
        return False
    if any(k in name for k in ('体育', '游泳', '板球', '风雨', '运动')):
        return False
    pts = rec['pts']
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    w = max(xs) - min(xs); d = max(ys) - min(ys)
    lv = int(rec.get('levels') or 4)
    if rec.get('tag') == 'roof':
        corridor = max(w, d) / max(1.0, min(w, d)) >= 4.0
        if corridor or lv < 5 or min(w, d) < 12.0:
            return False
    L = max(e[3] for e in _edges(pts))
    if L < 11.0:
        return False
    return True


def plaque_width(rec):
    pts = rec['pts']
    L = max(e[3] for e in _edges(pts))
    w = min(13.0, L * 0.34)
    return min(9.0, max(4.5, w * 0.92))   # 米


def render(name, width_m):
    W = max(384, int(round(width_m * PPM)))
    H = int(round(0.92 * PPM))              # 匾高 0.92m
    img = Image.new('RGB', (W, H), (30, 25, 20))
    dr = ImageDraw.Draw(img)
    # 外框金线 + 内框暗线
    dr.rectangle([2, 2, W - 3, H - 3], outline=(176, 140, 68), width=3)
    dr.rectangle([7, 7, W - 8, H - 8], outline=(74, 60, 36), width=1)
    # 字号: 高 ≤78%H, 宽 ≤ (W-44)/n
    n = max(1, len(name))
    fs = int(min(H * 0.78, (W - 44) / (n * 1.04)))
    fs = max(12, fs)
    font = ImageFont.truetype(FONT_PATH, fs)
    bbox = dr.textbbox((0, 0), name, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (W - tw) / 2 - bbox[0]
    y = (H - th) / 2 - bbox[1]
    dr.text((x + 2, y + 2), name, font=font, fill=(70, 52, 22))   # 轻投影
    dr.text((x, y), name, font=font, fill=(238, 196, 110))        # 金字
    return img


def render_scoreboard():
    """田径场东侧 LED 记分牌屏面(2026-12-19 第十一轮): 1280x480 (5:1.875)。
    深色 LED 点阵底 + 琥珀色校名/场名 —— 取代第八轮的 6 块纯色段码方块。"""
    W, H = 1280, 480
    img = Image.new('RGB', (W, H), (7, 9, 12))
    dr = ImageDraw.Draw(img)
    for y in range(4, H, 8):
        for x in range(4, W, 8):
            dr.rectangle([x, y, x + 1, y + 1], fill=(14, 17, 21))
    dr.rectangle([6, 6, W - 7, H - 7], outline=(92, 66, 22), width=3)
    dr.rectangle([20, 20, W - 21, H - 21], outline=(44, 34, 16), width=1)
    amber = (255, 178, 48)
    amber_dim = (208, 138, 34)
    f1 = ImageFont.truetype(FONT_PATH, 168)
    t1 = '广东工业大学'
    b1 = dr.textbbox((0, 0), t1, font=f1)
    x1 = (W - (b1[2] - b1[0])) / 2 - b1[0]
    y1 = 44 - b1[1]
    dr.text((x1 + 3, y1 + 3), t1, font=f1, fill=(96, 52, 10))
    dr.text((x1, y1), t1, font=f1, fill=amber)
    dr.rectangle([150, 290, W - 150, 295], fill=amber_dim)
    f2 = ImageFont.truetype(FONT_PATH, 62)
    t2 = 'GDUT · 大学城校区田径场'
    b2 = dr.textbbox((0, 0), t2, font=f2)
    x2 = (W - (b2[2] - b2[0])) / 2 - b2[0]
    y2 = 330 - b2[1]
    dr.text((x2, y2), t2, font=f2, fill=amber_dim)
    return img


def main():
    D = json.load(open(os.path.join(ROOT, 'data', 'gdu_scene_data.json'), encoding='utf-8'))
    n = 0
    names = []
    for rec in D['buildings']:
        if not want(rec):
            continue
        name = rec['name']
        slug = hashlib.md5(name.encode('utf-8')).hexdigest()[:10]
        img = render(name, plaque_width(rec))
        img.save(os.path.join(OUT, slug + '.png'), optimize=True)
        names.append((name, slug, img.size))
        n += 1
    sb = render_scoreboard()
    sb_path = os.path.join(OUT, 'scoreboard.png')
    sb.save(sb_path, optimize=True)
    print('scoreboard:', sb.size, os.path.getsize(sb_path), 'bytes')
    print('signs:', n, 'total bytes:', sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT)))
    for x in names:
        print('  ', x)


if __name__ == '__main__':
    main()
