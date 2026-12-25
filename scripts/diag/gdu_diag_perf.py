# -*- coding: utf-8 -*-
"""
gdu_diag_perf.py — 阶段7.3 性能基线诊断（只读，不改场景）

用法:
  blender --background gdu_ucity_phase1.blend --python scripts/diag/gdu_diag_perf.py
输出: stdout（重定向到 docs/ 即可存基线报告）
"""
import bpy, os, sys, collections, time

t0 = time.time()
objs = list(bpy.data.objects)
meshes = [o for o in objs if o.type == 'MESH']
lights = [o for o in objs if o.type == 'LIGHT']

print('=== gdu_diag_perf @ %s ===' % bpy.data.filepath)
print('objects=%d meshes=%d lights=%d cameras=%d empties=%d' % (
    len(objs), len(meshes), len(lights),
    sum(1 for o in objs if o.type == 'CAMERA'), sum(1 for o in objs if o.type == 'EMPTY')))

# ---------- 几何 ----------
tot_v = tot_t = 0
per_obj = []
for o in meshes:
    me = o.data
    me.calc_loop_triangles()
    t = len(me.loop_triangles); v = len(me.vertices)
    tot_v += v; tot_t += t
    slots = len(me.materials)
    per_obj.append((o, t, v, slots))
print('TOTAL verts=%d tris=%d mat_slots=%d  (info: drawcall≈sum(mat_slots)=%d)' % (
    tot_v, tot_t, sum(x[3] for x in per_obj), sum(x[3] for x in per_obj)))

# ---------- 按名称前缀分组 ----------
def group_of(name):
    if name.startswith('gdu_zone_'):
        return 'zone(类型化立面)'
    if name.startswith('gdu_block_'):
        return 'block(占位体块)'
    if name.startswith('gdu_env_trees'):
        return 'env_trees(行道树)'
    if name.startswith('gdu_env_aprons'):
        return 'env_aprons(散水)'
    if name.startswith('gdu_fac_'):
        return 'facilities(路灯/车棚等)'
    if name.startswith('gdu_fence'):
        return 'fence(围墙)'
    if name.startswith('gdu_road'):
        return 'roads(路网)'
    if name.startswith('gdu_terrain'):
        return 'terrain(地形/远景)'
    if name.startswith('gdu_sport') or name.startswith('gdu_cricket') or name.startswith('gdu_track') \
            or name.startswith('gdu_pool') or name.startswith('gdu_court') or name.startswith('gdu_gym') \
            or name.startswith('gdu_stand') or name.startswith('gdu_pitch'):
        return 'sports(体育运动区)'
    if name.startswith('gdu_lib') or name.startswith('gdu_library') or name.startswith('gdu_detail'):
        return 'detail(精模)'
    return 'other:' + name.split('_')[1][:12] if '_' in name else 'other'

agg = collections.defaultdict(lambda: [0, 0, 0, 0])  # objs, tris, verts, slots
for o, t, v, sl in per_obj:
    a = agg[group_of(o.name)]
    a[0] += 1; a[1] += t; a[2] += v; a[3] += sl

print('\n--- 分组统计 (按三角面降序) ---')
print('%-28s %5s %10s %9s %7s %9s' % ('group', 'objs', 'tris', 'verts', 'slots', 'tris/obj'))
for k, a in sorted(agg.items(), key=lambda kv: -kv[1][1]):
    print('%-28s %5d %10d %9d %7d %9.0f' % (k, a[0], a[1], a[2], a[3], a[1] / max(1, a[0])))

print('\n--- Top 15 重对象 (tris) ---')
for o, t, v, sl in sorted(per_obj, key=lambda x: -x[1])[:15]:
    print('  %10d tris %8d verts %2d slots  %s' % (t, v, sl, o.name))

print('\n--- 材质槽分布 (每对象) ---')
slot_hist = collections.Counter(x[3] for x in per_obj)
for k in sorted(slot_hist):
    print('  %2d slots: %4d objs' % (k, slot_hist[k]))

# ---------- 材质 ----------
print('\n--- 材质 ---')
print('materials=%d' % len(bpy.data.materials))
mc = collections.Counter()
for o, t, v, sl in per_obj:
    for m in o.data.materials:
        if m: mc[m.name] += 1
print('distinct materials used=%d ; top:' % len(mc))
for k, v in mc.most_common(15):
    print('  %-36s %4d objs' % (k, v))
print('node-based mats=%d ; image textures=%d ; prodcedural only=%s' % (
    sum(1 for m in bpy.data.materials if m.use_nodes and m.node_tree
        and any(n.type == 'TEX_IMAGE' for n in m.node_tree.nodes)),
    len(bpy.data.images),
    'yes' if not any(m.use_nodes and m.node_tree and any(n.type == 'TEX_IMAGE' for n in m.node_tree.nodes)
                     for m in bpy.data.materials) else 'no'))

# ---------- 灯光 ----------
print('\n--- 灯光 ---')
lt = collections.Counter(l.data.type for l in lights)
print('types:', dict(lt))
for l in lights:
    d = l.data
    print('  %-22s %-6s energy=%.2f shadow=%s radius=%.2f color=(%.2f,%.2f,%.2f)' % (
        l.name, d.type, d.energy, getattr(d, 'use_shadow', None), getattr(d, 'shadow_soft_size', -1),
        d.color[0], d.color[1], d.color[2]))
print('lights_with_shadow=%d' % sum(1 for l in lights if getattr(l.data, 'use_shadow', False)))

# ---------- 渲染设置 ----------
sc = bpy.context.scene
ee = sc.eevee
print('\n--- Eevee 渲染设置 ---')
for attr in ('taa_samples', 'taa_render_samples', 'use_gtao', 'gtao_distance', 'use_bloom',
             'bloom_threshold', 'bloom_intensity', 'use_ssr', 'use_volumetric_lights',
             'volumetric_start', 'volumetric_end', 'volumetric_samples', 'volumetric_tile_size',
             'use_soft_shadows', 'shadow_cube_size', 'shadow_cascade_size', 'use_shadow_high_bitdepth',
             'use_ssr_refraction', 'use_motion_blur', 'use_taa_reprojection'):
    if hasattr(ee, attr):
        v = getattr(ee, attr)
        if attr.endswith('_size') or attr == 'volumetric_tile_size':
            try: v = '%s (%s)' % (v, getattr(ee, 'shadow_' + v.lower() if False else v + 's', ''))
            except Exception: pass
        print('  %-28s %s' % (attr, v))
print('render engine=%s res=%dx%d fps=%d' % (
    sc.render.engine, sc.render.resolution_x, sc.render.resolution_y, sc.render.fps))
print('world=%s view_transform=%s exposure=%.2f look=%s' % (
    sc.world.name if sc.world else None, sc.view_settings.view_transform,
    sc.view_settings.exposure, sc.view_settings.look))

# ---------- 修改器 / 集合 ----------
mods = [(o.name, [m.type for m in o.modifiers]) for o in meshes if o.modifiers]
print('\nobjects_with_modifiers=%d' % len(mods))
print('collections=%d' % len(bpy.data.collections))
for c in bpy.data.collections:
    print('  %-30s objs=%d' % (c.name, len(c.objects)))
print('depsgraph_update_ms=%.0f (measure window only)' % ((time.time() - t0) * 1000))
