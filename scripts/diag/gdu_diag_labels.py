# -*- coding: utf-8 -*-
"""诊断9: 规划图标注(plan_labels_local.json) 体育相关 + 旧/新田径场区的规划图证据"""
import json, math, os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # scripts/diag/ 下
DATA = os.path.join(ROOT, 'data')

pl = json.load(open(os.path.join(DATA, 'plan_labels_local.json'), encoding='utf-8'))
KEYS = ('田径', '看台', '运动', '足球', '篮球', '体育', '健身', '游泳', '球场',
        '板球', '跑道', '风雨', '训练')
print('=== plan_labels_local.json 共 %d 条, 体育相关: ===' % len(pl))
for it in pl:
    if not isinstance(it, (list, tuple)) or len(it) < 3:
        continue
    x, y, nm = it[0], it[1], str(it[2])
    if any(k in nm for k in KEYS):
        print('  %-34s (%8.1f,%8.1f)' % (nm.replace('\xa0', ' ')[:34], x, y))

print()
print('=== 旧田径场中心 (-401.8,249.2) 半径 160m 内所有标注 ===')
for it in pl:
    if not isinstance(it, (list, tuple)) or len(it) < 3:
        continue
    x, y, nm = it[0], it[1], str(it[2])
    if math.hypot(x + 401.8, y - 249.2) < 160:
        print('  d=%5.0f  %-34s (%8.1f,%8.1f)'
              % (math.hypot(x + 401.8, y - 249.2), nm.replace('\xa0', ' ')[:34], x, y))

print()
print('=== 新田径场中心 (-232,-157) 半径 160m 内所有标注 ===')
for it in pl:
    if not isinstance(it, (list, tuple)) or len(it) < 3:
        continue
    x, y, nm = it[0], it[1], str(it[2])
    if math.hypot(x + 232.0, y + 157.0) < 160:
        print('  d=%5.0f  %-34s (%8.1f,%8.1f)'
              % (math.hypot(x + 232.0, y + 157.0), nm.replace('\xa0', ' ')[:34], x, y))
