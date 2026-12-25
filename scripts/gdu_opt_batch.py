# -*- coding: utf-8 -*-
"""
gdu_opt_batch.py — 阶段7.3 静态合批（降 Drawcall，不改视觉）

背景（2026-12-18 实测）: 1983 个网格对象 / 3361 个材质槽（≈Drawcall 基准）。
其中 4 个静态集合是碎对象大头:
    gdu_detail_library  767 对象（8 材质）
    gdu_detail_admin    525 对象（14 材质，含南门）
    gdu_detail_zones    168 对象（22 材质，每栋 9~10 槽）
    gdu_building_blocks 166 对象（1 材质）
做法: 每个集合内 join 成 1 个对象 + 去重材质槽 → 4 对象 / ≤45 槽。
排除:
  · 使用 TexCoord.Object 的砖纹材质（gdu_lib_paving）的对象 —— 合并会改变砖尺度;
  · hide_render 对象（碰撞代理）。
调用: gdu_main_build 末尾（所有对象建完之后、保存之前）。
"""
import bpy

GROUPS = (
    ('gdu_detail_library', 'gdu_lib_batch'),
    ('gdu_detail_admin', 'gdu_admin_batch'),
    ('gdu_building_blocks', 'gdu_blocks_batch'),
    ('gdu_detail_zones', 'gdu_zones_batch'),
)
_EXCLUDE_MATS = {'gdu_lib_paving'}


def _has_excluded_mat(obj):
    for m in obj.data.materials:
        if m is not None and m.name in _EXCLUDE_MATS:
            return True
    return False


def _dedupe_slots(obj):
    me = obj.data
    uniq, mp, remap = [], {}, []
    for m in me.materials:
        key = m.name if m is not None else ''
        if key not in mp:
            mp[key] = len(uniq)
            uniq.append(m)
        remap.append(mp[key])
    if len(uniq) == len(me.materials):
        return
    idx = [remap[p.material_index] for p in me.polygons]
    me.materials.clear()
    for m in uniq:
        me.materials.append(m)
    for p, i in zip(me.polygons, idx):
        p.material_index = i


def _merge(colname, newname):
    col = bpy.data.collections.get(colname)
    if col is None:
        return None
    objs = [o for o in col.objects
            if o.type == 'MESH' and not o.hide_render and not _has_excluded_mat(o)]
    if len(objs) < 2:
        return None
    vl = bpy.context.view_layer
    try:
        for o in vl.objects:
            o.select_set(False)
        base = max(objs, key=lambda o: len(o.data.polygons))
        for o in objs:
            o.select_set(True)
        vl.objects.active = base
        bpy.ops.object.join()
        base = vl.objects.active or base
        base.name = newname
        base.data.name = newname
        _dedupe_slots(base)
        return base
    except Exception as ex:
        print('[gdu_opt_batch] join failed for %s: %s' % (colname, ex))
        return None


def build():
    n_objs = 0
    n_slots = 0
    for colname, newname in GROUPS:
        col = bpy.data.collections.get(colname)
        if col is None:
            continue
        o_before = sum(1 for o in col.objects if o.type == 'MESH')
        s_before = sum(len(o.data.materials) for o in col.objects if o.type == 'MESH')
        res = _merge(colname, newname)
        if res is None:
            continue
        n_objs += o_before
        n_slots += s_before
    left = [o for o in bpy.data.objects if o.type == 'MESH']
    left_slots = sum(len(o.data.materials) for o in left)
    print('[gdu_opt_batch] merged %d objs / %d slots -> now meshes=%d slots=%d'
          % (n_objs, n_slots, len(left), left_slots))
