# -*- coding: utf-8 -*-
"""诊断7: 南门/校门 GATES 与实际南门几何/围墙缺口的对应关系"""
import json, math, os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # scripts/diag/ 下
DATA = os.path.join(ROOT, 'data')

sc = json.load(open(os.path.join(DATA, 'gdu_scene_data.json'), encoding='utf-8'))
co = json.load(open(os.path.join(DATA, 'gdu_colliders.json'), encoding='utf-8'))

print('=== GATES(碰撞登记) ===')
for g in co.get('gates', []):
    print('  ', g)

print()
print('=== 南门实际几何(代码 gdu_detail_admin._build_south_gate) ===')
cx, cy = 188.0, -509.0
XW, YD = 84.0, 36.0
print('  顶棚 x[%.1f,%.1f] y[%.1f,%.1f] 立柱排 y=%.1f/%.1f' % (
    cx - XW / 2, cx + XW / 2, cy - YD / 2, cy + YD / 2, cy - YD / 2 + 3.2, cy + YD / 2 - 3.2))
print('  阶梯起点 y=%.1f 向北大踏 10 步 x3.6 = %.1fm → 到 y=%.1f' % (
    cy + YD / 2 + 2.0, 36.0, cy + YD / 2 + 2.0 + 36.0))
print('  起步点 START_POS=(184,-548) 距顶棚南缘 %.1fm' % (-548.0 - (cy + YD / 2)))

print()
print('=== 围墙缺口核对: 南门 GATES r=30 @ (184,-529) 是否覆盖真实门洞 ===')
bnd = sc['boundary']
print('  校区边界南缘(y<-400 段):')
for i in range(len(bnd) - 1):
    x1, y1 = bnd[i]; x2, y2 = bnd[i + 1]
    if y1 < -400 and y2 < -400:
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        L = math.hypot(x2 - x1, y2 - y1)
        d = math.hypot(mx - 184.0, my + 529.0)
        flag = 'GAP' if d < 30 + L / 2 + 8 else '   '
        print('   %s x[%.0f,%.0f] y[%.0f,%.0f] mid=(%.0f,%.0f) L=%.0f d_to_gate=%.0f'
              % (flag, x1, x2, y1, y2, mx, my, L, d))

print()
print('=== 起点(184,-548) 附近碰撞盒 ===')
for b in co['boxes']:
    if abs((b[0] + b[1]) / 2 - 184) < 60 and abs((b[2] + b[3]) / 2 + 548) < 60:
        print('  box x[%.1f,%.1f] y[%.1f,%.1f] ztop=%.1f tag=%s' % (b[0], b[1], b[2], b[3], b[4], b[5]))
print('  walls 数:', len(co['walls']))
for w in co['walls']:
    if abs((w[0] + w[2]) / 2 - 184) < 60 and abs((w[1] + w[3]) / 2 + 548) < 60:
        print('  wall', w)

print()
print('=== 南门立柱碰撞盒 y 范围 vs 阶梯区域 ===')
rows = [b for b in co['boxes'] if b[5] == '南门立柱']
print('  南门立柱 %d 个, y 范围:' % len(rows), sorted(set(round(b[2]) for b in rows)))
rows2 = [b for b in co['boxes'] if b[5] == '南门门卫房']
print('  门卫房 %d 个:' % len(rows2), [(round(b[0], 1), round(b[2], 1)) for b in rows2])
rows3 = [b for b in co['boxes'] if b[5] == '校名石']
print('  校名石 %d 个:' % len(rows3), [(round(b[0], 1), round(b[2], 1)) for b in rows3])
