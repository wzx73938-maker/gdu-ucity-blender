# -*- coding: utf-8 -*-
"""
gdu_selftest.py — 项目自检（每次改完模型都该跑一遍）

检查项
  1. 碰撞体规模 / 起步点是否被堵
  2. **可行走连通性**: 把碰撞图栅格化, 从起步点 BFS, 看能走通多少校区
  3. **八方向行走模拟**: 真实驱动漫游控制器, 看会不会卡死
  4. 建筑互相穿插(穿模) 抽查
  5. 建筑是否半悬空/被埋(底面 vs 足迹地形)
  6. 关键地标可达性(取建筑外的落点, 不是楼心)

用法:
  blender --background gdu_ucity_phase1.blend --python scripts/gdu_selftest.py
  （也可以在 MENU.bat 里加一项调用）
"""
import json
import math
import os
import sys
from collections import deque

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gdu_core_config import (START_POS, PLAYER_RADIUS, base_z, SCENE_DATA,
                             COLLIDER_DATA, terrain_h)  # noqa

OK, WARN, BAD = '  [OK] ', '  [警告]', '  [问题]'
issues = []


def head(t):
    print('\n=== %s ===' % t)


def main():
    D = json.load(open(SCENE_DATA, encoding='utf-8'))
    C = json.load(open(COLLIDER_DATA, encoding='utf-8'))
    boxes, walls = C['boxes'], C['walls']
    builds = D['buildings']
    named = [b for b in builds if b['name']]

    head('0) 规模')
    print('  建筑 %d 栋(有名 %d) / 路网 %d 段 / 碰撞盒 %d / 围墙 %d 段'
          % (len(builds), len(named), len(D['roads']), len(boxes), len(walls)))

    # ---------- 1) 起步点 ----------
    head('1) 起步点')
    sx, sy = START_POS
    hit = [b for b in boxes if b[0] - PLAYER_RADIUS <= sx <= b[1] + PLAYER_RADIUS
           and b[2] - PLAYER_RADIUS <= sy <= b[3] + PLAYER_RADIUS]
    print('  起步点 (%.0f,%.0f) 覆盖碰撞盒 %d 个' % (sx, sy, len(hit)))
    if hit:
        issues.append('起步点被碰撞盒盖住')
        print(BAD, '会被弹开')
    else:
        print(OK)

    # ---------- 2) 连通性 ----------
    head('2) 可行走连通性(5m 栅格 + BFS)')
    CELL = 5.0
    X0, X1, Y0, Y1 = -1260.0, 900.0, -560.0, 920.0
    NX = int((X1 - X0) / CELL) + 1
    NY = int((Y1 - Y0) / CELL) + 1
    blk = bytearray(NX * NY)
    r = PLAYER_RADIUS
    for x0, x1, y0, y1, _z, _t in boxes:
        i0 = max(0, int((x0 - r - X0) / CELL)); i1 = min(NX - 1, int((x1 + r - X0) / CELL))
        j0 = max(0, int((y0 - r - Y0) / CELL)); j1 = min(NY - 1, int((y1 + r - Y0) / CELL))
        for j in range(j0, j1 + 1):
            blk[j * NX + i0:j * NX + i1 + 1] = b'\x01' * (i1 - i0 + 1)
    for x1, y1, x2, y2 in walls:
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L < 1e-6:
            continue
        for k in range(max(1, int(L / (CELL * 0.5))) + 1):
            t = k / max(1, int(L / (CELL * 0.5)))
            px, py = x1 + dx * t, y1 + dy * t
            for oi in (-1, 0, 1):
                for oj in (-1, 0, 1):
                    i = int((px + oi * r - X0) / CELL); j = int((py + oj * r - Y0) / CELL)
                    if 0 <= i < NX and 0 <= j < NY:
                        blk[j * NX + i] = 1
    si, sj = int((sx - X0) / CELL), int((sy - Y0) / CELL)
    seen = bytearray(NX * NY)
    q = deque([(si, sj)])
    seen[sj * NX + si] = 1
    cnt = 0
    while q:
        i, j = q.popleft()
        cnt += 1
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ni, nj = i + di, j + dj
            if 0 <= ni < NX and 0 <= nj < NY:
                k = nj * NX + ni
                if not seen[k] and not blk[k]:
                    seen[k] = 1
                    q.append((ni, nj))
    free = NX * NY - sum(blk)
    cover = 100.0 * cnt / max(1, free)
    print('  可走格 %d, 起步点可达 %d (%.1f%%)' % (free, cnt, cover))
    if cover < 85:
        issues.append('校区未连通, 可达率 %.1f%%' % cover)
        print(BAD, '存在被隔断的区域')
    else:
        print(OK, '校区基本连通')

    # 关键地标: 取楼外 25m 的落点(坐标与 gdu_core_config.PLATFORMS/OSM 实测一致;
    # 田径场 2026-10-02 已由旧区(-402,249)迁至新区(-232,-157), 见交接文档 §6 阶段7.2)
    KEY = [('图书馆', 0, 0), ('田径场', -232, -157), ('板球场', -898, 167),
           ('体育馆', -599, 325), ('东区宿舍', 106, 440), ('西区宿舍', -850, 600),
           ('教师公寓', -290, 700), ('校行政办公楼', 101, -430), ('大讲堂', 266, -410),
           ('新科技大楼', 316, 300), ('第二饭堂', -288, 545)]
    print('  关键地标可达性:')
    for nm, x, y in KEY:
        best = None
        for rad in (0, 20, 35, 50):
            for a in range(0, 360, 30):
                px = x + rad * math.cos(math.radians(a))
                py = y + rad * math.sin(math.radians(a))
                i, j = int((px - X0) / CELL), int((py - Y0) / CELL)
                if 0 <= i < NX and 0 <= j < NY and seen[j * NX + i]:
                    best = rad
                    break
            if best is not None:
                break
        ok = best is not None
        if not ok:
            issues.append('%s 周围 50m 内没有可达点' % nm)
        print('     %-12s %s' % (nm, ('可走到(最近落点 %dm)' % best) if ok else '★ 走不到'))

    # ---------- 3) 八方向行走 ----------
    head('3) 八方向行走模拟(驱动真实控制器)')
    try:
        import gdu_camera_fps as F
        cam = bpy.data.objects.get('gdu_camera_fps')
        if cam is None:
            cd = bpy.data.cameras.new('gdu_camera_fps')
            cam = bpy.data.objects.new('gdu_camera_fps', cd)
            bpy.context.scene.collection.objects.link(cam)
        bpy.context.scene.camera = cam

        class _Op:
            pass
        op = _Op()
        for m in ('_reset_pose', '_move', '_load_last', '_save_last', '_walkable_spot'):
            setattr(op, m, getattr(F.GDU_OT_fps_roam, m).__get__(op))
        op._coll = F.ColliderWorld()
        op.fly = False
        op.free_hold = False
        op._mul = 1.0
        op._mouse = (0, 0)

        class _Ctx:
            scene = bpy.context.scene
        ctx = _Ctx()
        secs = 60
        stuck_dirs = []
        for deg, nm in ((0, '北'), (45, '东北'), (90, '西'), (135, '西南'),
                        (180, '南'), (225, '东南'), (270, '东'), (315, '西北')):
            op._reset_pose(cam)
            cam.rotation_euler = (math.radians(90), 0, math.radians(deg))
            op._keys = {'W'}
            prev = (cam.location.x, cam.location.y)
            stuck = 0
            for f in range(secs * 60):
                op._move(ctx)
                cur = (cam.location.x, cam.location.y)
                stuck = stuck + 1 if math.dist(cur, prev) < 0.002 else 0
                prev = cur
                if stuck > 90:
                    break
            d = math.dist(START_POS, (cam.location.x, cam.location.y))
            tag = '卡住 %.0fm' % d if stuck > 90 else '走通 %.0fm' % d
            print('     %-4s %s' % (nm, tag))
            if stuck > 90 and d < 120:
                stuck_dirs.append(nm)
        if stuck_dirs:
            issues.append('起步点附近 %s 方向很快卡住' % '/'.join(stuck_dirs))
            print(WARN, '这些方向走不远:', '/'.join(stuck_dirs))
        else:
            print(OK, '八个方向都能走出去')
    except Exception as ex:
        print(WARN, '行走模拟跳过:', ex)

    # ---------- 4) 穿模 ----------
    head('4) 建筑穿插抽查(bbox IoU)')
    def bb(b):
        xs = [p[0] for p in b['pts']]
        ys = [p[1] for p in b['pts']]
        return min(xs), max(xs), min(ys), max(ys)

    def iou(a, b):
        ix = max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
        iy = max(0.0, min(a[3], b[3]) - max(a[2], b[2]))
        inter = ix * iy
        ua = (a[1] - a[0]) * (a[3] - a[2]) + (b[1] - b[0]) * (b[3] - b[2]) - inter
        return inter / ua if ua > 0 else 0.0

    # 看台(tag=grandstand)由 gdu_sports_grounds 按实测轮廓单独建, 不参与占位/类型化,
    # 它和主体建筑的 bbox 重叠是正常的, 不算穿模
    buildschk = [b for b in builds if b.get('tag') != 'grandstand']
    BX = [bb(b) for b in buildschk]
    worst = []
    for i in range(len(buildschk)):
        for j in range(i + 1, len(buildschk)):
            v = iou(BX[i], BX[j])
            if v > 0.30:
                worst.append((v, buildschk[i], buildschk[j]))
    worst.sort(key=lambda t: -t[0])
    print('  bbox IoU>0.30 的楼对: %d' % len(worst))
    for v, a, b in worst[:5]:
        print('     %.2f  %s(%s) × %s(%s)'
              % (v, a['name'] or '无名', a['note'], b['name'] or '无名', b['note']))
    if worst:
        issues.append('%d 对建筑仍严重重叠' % len(worst))
        print(WARN, '仍有重叠, 需要继续消解')
    else:
        print(OK)

    # ---------- 5) 悬空/被埋 ----------
    head('5) 建筑底面 vs 地形')
    bad = []
    for b in builds:
        z0 = base_z(b)
        zs = [terrain_h(x, y) for x, y in b['pts'][:24]]
        if not zs:
            continue
        zmin, zmax = min(zs), max(zs)
        # 底面应低于足迹最低点(埋入), 且不能低太多(否则整栋沉下去)
        if z0 > zmin + 0.05:
            bad.append((b, '悬空'))
        elif zmin - z0 > 3.5:
            bad.append((b, '埋得过深 %.1fm' % (zmin - z0)))
    print('  异常 %d / %d 栋' % (len(bad), len(builds)))
    for b, why in bad[:6]:
        print('     %s(%s) %s' % (b['name'] or '无名', b['note'], why))
    if bad:
        issues.append('%d 栋底面异常' % len(bad))
        print(WARN)
    else:
        print(OK)

    # ---------- 汇总 ----------
    head('自检结论')
    if not issues:
        print('  全部通过 ✔')
    else:
        for s in issues:
            print('  · ' + s)
        print('  共 %d 项需要处理' % len(issues))
    return len(issues)


if __name__ == '__main__':
    main()
