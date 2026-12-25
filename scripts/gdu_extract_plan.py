# -*- coding: utf-8 -*-
"""从批后公布总平面图提取建筑轮廓 → 本地米坐标（多页）

关键: 批后公布图分**左右两页**(gdut_plan_left / gdut_plan_right)。之前只提了右页 ——
西区宿舍那一片在右页的像素坐标是负数(根本不在图里), 所以西生活区大量缺楼。

做法
  1. 每页各自配准: 用位置可信的 OSM 建筑当锚点, 搜 (scale, tx, ty) 让锚点落在粉色块上
     （不要用"用地红线 bbox"定标 —— 洋红掩膜混进指北针/图例, bbox 被撑大,
       会算出虚假的 16% 各向异性, 直接导致楼位整体偏移几十米）
  2. 粉色(建筑)掩膜 → 连通域 → 轮廓 → Douglas-Peucker 简化 → 外扩半条线宽补偿
  3. 像素 → 本地米；落在校区用地红线内的保留
  4. 层数取最近一张规划图 nF 标注(data/plan_labels_local.json)
产出 data/plan_buildings_local.json + data/plan_registration.json
"""
import json
import math
import os
import numpy as np
import cv2
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')

SD = json.load(open(os.path.join(DATA, 'gdu_scene_data.json'), encoding='utf-8'))
anchors = np.array([(b['c'][0], b['c'][1]) for b in SD['buildings']
                    if b.get('note') != 'plan' and b.get('area', 0) > 400], float)
rings, cur = [], []
for p in SD['boundary']:
    if p[0] > 90000:
        rings.append(cur); cur = []
    else:
        cur.append(p)
if cur:
    rings.append(cur)


def pip(pts, px, py):
    c = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if ((y1 > py) != (y2 > py)) and (px < (x2 - x1) * (py - y1) / (y2 - y1 + 1e-12) + x1):
            c = not c
    return c


def fit_page(img_path, apt, s_prior=None):
    """在指定页上搜 (scale, tx, ty): 让尽量多的锚点落在粉色块上"""
    arr = np.asarray(Image.open(img_path).convert('RGB')).astype(np.int16)
    H, W, _ = arr.shape
    R, G, B = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    pink = ((R > 195) & (B > 130) & (G > 70) & ((R - G) > 45) & ((B - G) > 20)).astype(np.uint8)
    pink[:900, :] = 0          # 顶部标题条
    pink[3450:, :] = 0         # 底部图例/配套设施统计表(大片粉色会带偏配准)
    pink = cv2.morphologyEx(pink, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8), iterations=2)
    mask = cv2.dilate(pink, np.ones((9, 9), np.uint8)) > 0
    ys, xs = np.nonzero(pink)
    pcx, pcy = xs.mean(), ys.mean()

    def score(s, tx, ty):
        px = np.rint(apt[:, 0] / s + tx).astype(int)
        py = np.rint(-apt[:, 1] / s + ty).astype(int)
        ok = (px >= 0) & (px < W) & (py >= 0) & (py < H)
        if not ok.any():
            return 0
        return int(mask[py[ok], px[ok]].sum())

    best = (0, 0, 0, -1)
    if s_prior:
        # 两页是同一张图扫出来的, 比例必然相同 —— 左页只搜平移, 范围放宽
        # (左页只含校区西条带, 用全校区锚点质心对齐会差出一千多像素)
        for tx in range(int(pcx - 3200 / s_prior), int(pcx + 3200 / s_prior) + 1, 4):
            for ty in range(int(pcy - 3200 / s_prior), int(pcy + 3200 / s_prior) + 1, 4):
                n = score(s_prior, tx, ty)
                if n > best[3]:
                    best = (s_prior, tx, ty, n)
    else:
        acx, acy = apt[:, 0].mean(), apt[:, 1].mean()
        for s in np.arange(0.55, 1.45, 0.01):
            tx0 = pcx - acx / s
            ty0 = pcy + acy / s
            for dx in range(-320, 321, 20):
                for dy in range(-320, 321, 20):
                    n = score(s, tx0 + dx, ty0 + dy)
                    if n > best[3]:
                        best = (s, tx0 + dx, ty0 + dy, n)
        s0, tx0, ty0, _n0 = best
    if s_prior:
        # 比例已由第一页定死, 只精调平移
        bx0, by0 = best[1], best[2]
        for dx in range(-26, 27, 2):
            for dy in range(-26, 27, 2):
                n = score(s_prior, bx0 + dx, by0 + dy)
                if n > best[3]:
                    best = (s_prior, bx0 + dx, by0 + dy, n)
    else:
        for s in np.arange(s0 - 0.02, s0 + 0.0201, 0.002):
            for dx in range(-26, 27, 2):
                for dy in range(-26, 27, 2):
                    n = score(s, tx0 + dx, ty0 + dy)
                    if n > best[3]:
                        best = (s, tx0 + dx, ty0 + dy, n)
    return best[0], best[1], best[2], best[3], len(apt), pink, (H, W)


def _outset(pts, d):
    """多边形沿外法线外扩 d 米（粉色填色画在黑轮廓线之内, 天然小一圈）"""
    n = len(pts)
    if n < 3 or d <= 0:
        return pts
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    nrm = []
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if (mx - cx) * nx + (my - cy) * ny < 0:
            nx, ny = -nx, -ny
        nrm.append((nx, ny))
    out = []
    for i in range(n):
        px, py = pts[i]
        n1, n2 = nrm[(i - 1) % n], nrm[i]
        sx, sy = n1[0] + n2[0], n1[1] + n2[1]
        L = math.hypot(sx, sy)
        if L < 1e-6:
            out.append((px + n2[0] * d, py + n2[1] * d))
            continue
        ux, uy = sx / L, sy / L
        k = d / max(0.35, ux * n2[0] + uy * n2[1])
        out.append((px + ux * k, py + uy * k))
    return out


def extract(pink, shape, S, TX, TY):
    H, W = shape
    n2, lab2, st2, ct2 = cv2.connectedComponentsWithStats(pink, 8)
    out = []
    MIN_PX = 42
    for i in range(1, n2):
        if st2[i, 4] < MIN_PX:
            continue
        m = (lab2 == i).astype(np.uint8)
        cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts:
            continue
        c = max(cnts, key=cv2.contourArea)
        if cv2.contourArea(c) < MIN_PX * 0.8:
            continue
        eps = max(1.2, 0.012 * cv2.arcLength(c, True))
        ap = cv2.approxPolyDP(c, eps, True).reshape(-1, 2)
        if len(ap) < 3:
            continue
        pts = [((p[0] + 0.5 - TX) * S, -(p[1] + 0.5 - TY) * S) for p in ap]
        pts = _outset(pts, 1.3)
        area = 0.0
        for k in range(len(pts)):
            x1, y1 = pts[k]
            x2, y2 = pts[(k + 1) % len(pts)]
            area += x1 * y2 - x2 * y1
        area = abs(area) / 2.0
        if area < 60.0 or area > 12000.0:      # 过小=噪声; 过大=多栋粘成一片
            continue
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        if not any(pip(r, cx, cy) for r in rings):
            continue
        out.append({'pts': [(round(x, 1), round(y, 1)) for x, y in pts],
                    'area': round(area, 1), 'c': [round(cx, 1), round(cy, 1)]})
    return out


# 规划图 nF 标注 → 层数
labels = []
for it in json.load(open(os.path.join(DATA, 'plan_labels_local.json'), encoding='utf-8')):
    try:
        v = int(str(it[2]).strip())
    except (ValueError, TypeError):
        continue
    if 1 <= v <= 20:
        labels.append((float(it[0]), float(it[1]), v))


def nearest_level(cx, cy, rad=28.0):
    best, bd = None, rad * rad
    for lx, ly, lv in labels:
        d = (lx - cx) ** 2 + (ly - cy) ** 2
        if d < bd:
            bd, best = d, lv
    return best


# 每页配准用的锚点: 左页只画了校区**西半**, 用全校区锚点去拟合会拉偏(实测只有 40% 命中,
# 换成只用西区锚点 → 78%)。右页用全部锚点(81%)。
PAGES = [('gdut_plan_right.png', anchors),
         ('gdut_plan_left.png', anchors[anchors[:, 0] < -700])]
regs = {}
OUT = []
for name, apt in PAGES:
    p = os.path.join(ROOT, 'ref', 'plan', name)
    # 每页**独立**配准: 实测左页 scale≈1.27 m/px, 右页 0.68 —— 两页比例不同!
    # (曾假设"同一张图扫出来比例必然相同", 结果左页提取的 128 栋全部放错位)
    S, TX, TY, hit, n, pink, shape = fit_page(p, apt)
    regs[name] = {'scale': S, 'tx': TX, 'ty': TY, 'hit': hit, 'n': n}
    got = extract(pink, shape, S, TX, TY)
    OUT.extend(got)
    print('%-22s scale=%.4f m/px  锚点命中 %d/%d (%.0f%%)  提取 %d 栋'
          % (name, S, hit, n, 100.0 * hit / max(1, n), len(got)))

# 两页交界处去重
seen, keep = set(), []
for o in OUT:
    k = (round(o['c'][0] / 3.0), round(o['c'][1] / 3.0))
    if k in seen:
        continue
    seen.add(k)
    keep.append(o)
for o in keep:
    o['levels'] = nearest_level(o['c'][0], o['c'][1])
tot = sum(o['area'] for o in keep)
print()
print('合计 %d 栋, 总占地 %.0f ㎡ (公布口径 325105 ㎡, 覆盖 %.0f%%)'
      % (len(keep), tot, 100 * tot / 325105.0))
with open(os.path.join(DATA, 'plan_buildings_local.json'), 'w',
          encoding='utf-8') as f:
    json.dump(keep, f, ensure_ascii=False)
with open(os.path.join(DATA, 'plan_registration.json'), 'w',
          encoding='utf-8') as f:
    json.dump(regs, f, ensure_ascii=False, indent=1)
print('written: data/plan_buildings_local.json, data/plan_registration.json')
