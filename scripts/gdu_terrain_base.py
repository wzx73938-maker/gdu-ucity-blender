# -*- coding: utf-8 -*-
"""
gdu_terrain_base.py — 真实尺寸地形(AWS Terrarium DEM 高程) + OSM 真实水体 + 远景底板

本轮(阶段5)改进:
  ① 主地形板从 2300×1700 扩到 2560×2560(DEM 实际覆盖 ±1300), 原来校界西侧
     x<-1150 的宿舍/体育区其实已经掉到板外 —— 这是"模型不全"的原因之一;
  ② 新增 16km 远景底板(只填 DEM 盒以外的环带), 解决"远处出现地形板边缘/地平线
     下方是一片黑洞"的问题(不这么做的话, 摄像机越过板边就只能看到 Nishita 天空
     在地平线以下的近黑色)。
"""
import json
import os
import math

from gdu_core_config import (COL_TERRAIN, TERRAIN_SIZE, TERRAIN_CENTER, TERRAIN_SEG,
                             DEM_HALF, FAR_SIZE, FAR_SEG, terrain_h, far_h, DATA_DIR, RAW_DIR,
                             LAKE_LEVEL, LAKE_LEVEL_AUTO, COLOR_GRASS, COLOR_WATER, lake_surface_polys)
from gdu_core_meshlib import (get_collection, clear_collection, make_material,
                              grid_z, flat_poly, BatchMesh)
from gdu_mat_pbr import pbr_mat, set_specular


def _water_polys():
    """OSM natural=water 真实水体轮廓(本地坐标)"""
    path = os.path.join(RAW_DIR, 'overpass_leisure.json')
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        d = json.load(f)
    LAT0, LON0 = 23.040127, 113.389745

    def xy(lat, lon):
        return (lon - LON0) * 111320.0 * math.cos(math.radians(LAT0)), (lat - LAT0) * 110540.0

    polys = []
    for e in d.get('elements', []):
        t = e.get('tags', {})
        if t.get('natural') != 'water':
            continue
        g = e.get('geometry', [])
        if len(g) < 3:
            continue
        pts = [xy(p['lat'], p['lon']) for p in g]
        pts = [(round(x, 1), round(y, 1)) for x, y in pts]
        if pts[0] == pts[-1]:
            pts = pts[:-1]
        if len(pts) >= 3:
            polys.append(pts)
    return polys


def _lake_level(poly):
    """湖面高程 = 多边形顶点 DEM 最低处 + 0.35m"""
    zs = [terrain_h(x, y) for x, y in poly]
    return min(zs) + 0.35


def _pip(pts, px, py):
    c = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if ((y1 > py) != (y2 > py)) and (px < (x2 - x1) * (py - y1) / (y2 - y1 + 1e-12) + x1):
            c = not c
    return c


def _water_mesh(col, mat):
    """湖面网格(第20轮 H): 每个水体多边形用 mathutils tessellate 精确三角化成整片水平面。

    边界 = OSM 湖岸真实多边形(零锯齿), 水位 = 整湖统一常量(绝对水平),
    面数仅 (顶点数-2) 个三角形(千级)。地形平滑下挖/岛堤垫高后自然裁出水岸。
    """
    from mathutils import Vector
    from mathutils.geometry import tessellate_polygon
    polys = lake_surface_polys()
    b = BatchMesh('gdu_terrain_water')
    mi = b.mat_idx(mat)
    n_tri = 0
    for pts, lvl in polys:
        vecs = [Vector((x, y, lvl)) for x, y in pts]
        tris = tessellate_polygon([vecs])
        base = len(b.verts)
        for v in vecs:
            b.verts.append((v.x, v.y, lvl))
        for t in tris:
            b.faces.append([base + t[0], base + t[1], base + t[2]])
            b.face_mat.append(mi)
            n_tri += 1
    if n_tri:
        b.to_object(col, {mat.name: mat})
    return n_tri


def _far_ring(col, mat):
    """远景底板: 只在主地形板之外生成网格, 避免与大板重叠闪面。
    板心已改为**校区几何中心**(不再是图书馆), 否则总览会切掉西北侧大片。"""
    import bpy
    bx, by = TERRAIN_CENTER
    px0, px1 = bx - TERRAIN_SIZE[0] / 2.0, bx + TERRAIN_SIZE[0] / 2.0
    py0, py1 = by - TERRAIN_SIZE[1] / 2.0, by + TERRAIN_SIZE[1] / 2.0
    half = FAR_SIZE / 2.0
    step = FAR_SIZE / FAR_SEG
    verts, faces = [], []
    idx = {}

    def vid(i, j):
        k = (i, j)
        if k not in idx:
            x = bx - half + step * i
            y = by - half + step * j
            idx[k] = len(verts)
            verts.append((x, y, far_h(x, y) - 0.4))   # 略压低, 与主地形重叠处被盖住
        return idx[k]

    for j in range(FAR_SEG):
        for i in range(FAR_SEG):
            xlo = bx - half + step * i
            xhi = xlo + step
            ylo = by - half + step * j
            yhi = ylo + step
            # 只有当整格都落在主地形板内部才跳过 —— 判"格心"会在大板边缘留下
            # 一条 10~200m 的空隙(渲染成地平线上一道黑缝, 就是之前看到的细黑线)。
            if px0 <= xlo and xhi <= px1 and py0 <= ylo and yhi <= py1:
                continue
            faces.append([vid(i, j), vid(i + 1, j), vid(i + 1, j + 1), vid(i, j + 1)])
    if not faces:
        return None
    mesh = bpy.data.meshes.new('gdu_terrain_far')
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new('gdu_terrain_far', mesh)
    col.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def build():
    col = get_collection(COL_TERRAIN)
    clear_collection(COL_TERRAIN)

    # 2026-12-18 升级: 旧版单一噪波只调明度、颜色偏荧光; 现用 Object 坐标双尺度:
    # 大斑块(≈80m 草带/枯黄) × 细颗粒(≈1.2m 草皮明暗), 贴近黄昏实拍草地
    mat_grass = make_material('gdu_mat_grass', COLOR_GRASS, rough=0.95)
    nt = mat_grass.node_tree
    bsdf = nt.nodes['Principled BSDF']
    _g_tc = nt.nodes.new('ShaderNodeTexCoord')
    _g_tc.location = (-940, 120)
    _g_big = nt.nodes.new('ShaderNodeTexNoise')
    _g_big.location = (-720, 220)
    _g_big.inputs['Scale'].default_value = 0.022
    _g_big.inputs['Detail'].default_value = 5.0
    _g_big.inputs['Roughness'].default_value = 0.58
    _g_ramp = nt.nodes.new('ShaderNodeValToRGB')
    _g_ramp.location = (-500, 220)
    _g_ramp.color_ramp.interpolation = 'EASE'
    _ge = _g_ramp.color_ramp.elements
    _ge[0].position = 0.33
    _ge[0].color = (0.045, 0.098, 0.040, 1)
    _ge[1].position = 0.74
    _ge[1].color = (0.155, 0.200, 0.078, 1)
    _ge_m = _g_ramp.color_ramp.elements.new(0.52)
    _ge_m.color = (0.082, 0.150, 0.055, 1)
    _g_fine = nt.nodes.new('ShaderNodeTexNoise')
    _g_fine.location = (-720, -60)
    _g_fine.inputs['Scale'].default_value = 0.42
    _g_fine.inputs['Detail'].default_value = 3.0
    _g_fine.inputs['Roughness'].default_value = 0.62
    _g_mr = nt.nodes.new('ShaderNodeMapRange')
    _g_mr.location = (-500, -40)
    _g_mr.inputs['To Min'].default_value = 0.62
    _g_mr.inputs['To Max'].default_value = 1.36
    _g_mix = nt.nodes.new('ShaderNodeMixRGB')
    _g_mix.location = (-230, 160)
    _g_mix.blend_type = 'MULTIPLY'
    _g_mix.inputs['Fac'].default_value = 0.6
    nt.links.new(_g_tc.outputs['Object'], _g_big.inputs['Vector'])
    nt.links.new(_g_tc.outputs['Object'], _g_fine.inputs['Vector'])
    nt.links.new(_g_big.outputs['Fac'], _g_ramp.inputs['Fac'])
    nt.links.new(_g_fine.outputs['Fac'], _g_mr.inputs['Value'])
    nt.links.new(_g_ramp.outputs['Color'], _g_mix.inputs['Color1'])
    nt.links.new(_g_mr.outputs['Result'], _g_mix.inputs['Color2'])
    # 2026-12-20 第十九轮: 第三层 ≈150m 大尺度斑块(干黄/湿润区), 打破远处
    # "一整片均匀果绿"的塑料感
    _g_mac = nt.nodes.new('ShaderNodeTexNoise')
    _g_mac.location = (-720, 440)
    _g_mac.inputs['Scale'].default_value = 0.0065
    _g_mac.inputs['Detail'].default_value = 2.0
    _g_mac.inputs['Roughness'].default_value = 0.5
    _g_macr = nt.nodes.new('ShaderNodeMapRange')
    _g_macr.location = (-500, 440)
    _g_macr.inputs['From Min'].default_value = 0.40
    _g_macr.inputs['From Max'].default_value = 0.66
    _g_macr.inputs['To Min'].default_value = 0.72
    _g_macr.inputs['To Max'].default_value = 1.14
    _g_mix2 = nt.nodes.new('ShaderNodeMixRGB')
    _g_mix2.location = (-20, 240)
    _g_mix2.blend_type = 'MULTIPLY'
    _g_mix2.inputs['Fac'].default_value = 1.0
    nt.links.new(_g_tc.outputs['Object'], _g_mac.inputs['Vector'])
    nt.links.new(_g_mac.outputs['Fac'], _g_macr.inputs['Value'])
    nt.links.new(_g_mix.outputs['Color'], _g_mix2.inputs['Color1'])
    nt.links.new(_g_macr.outputs['Result'], _g_mix2.inputs['Color2'])
    nt.links.new(_g_mix2.outputs['Color'], bsdf.inputs['Base Color'])
    # 2026-12-18: 细噪波 → Bump 法线(近景草地有颗粒/起伏, 不平涂)
    _g_bump = nt.nodes.new('ShaderNodeBump')
    _g_bump.location = (-230, -170)
    _g_bump.inputs['Strength'].default_value = 0.22
    _g_bump.inputs['Distance'].default_value = 0.08
    nt.links.new(_g_fine.outputs['Fac'], _g_bump.inputs['Height'])
    nt.links.new(_g_bump.outputs['Normal'], bsdf.inputs['Normal'])

    # 水面: 压掉镜面反射率 —— 否则黄昏天空被整片镜像, 俯瞰时湖面变成一块惨白
    # 的"云"。低 specular + 微粗糙 + 深色基色 = 读得出是水。
    # 2026-12-20 第20轮: 改不透明深湖水(旧版半透明 alpha0.88 在湖底深绿下几乎看不出是水)
    # + 细波纹 Bump 波光 + 适度镜面高光
    mat_water = make_material('gdu_mat_water', (0.020, 0.062, 0.070, 1), rough=0.20, metal=0.0)
    _wb = mat_water.node_tree.nodes['Principled BSDF']
    set_specular(_wb, 0.20)
    _wnt = mat_water.node_tree
    _wtc = _wnt.nodes.new('ShaderNodeTexCoord')
    _wn = _wnt.nodes.new('ShaderNodeTexNoise')
    _wn.inputs['Scale'].default_value = 0.35
    _wn.inputs['Detail'].default_value = 3.0
    _wn.inputs['Roughness'].default_value = 0.45
    _wbp = _wnt.nodes.new('ShaderNodeBump')
    _wbp.inputs['Strength'].default_value = 0.14
    _wbp.inputs['Distance'].default_value = 0.05
    _wnt.links.new(_wtc.outputs['Object'], _wn.inputs['Vector'])
    _wnt.links.new(_wn.outputs['Fac'], _wbp.inputs['Height'])
    _wnt.links.new(_wbp.outputs['Normal'], _wb.inputs['Normal'])

    # 远景地面: 接近草地但略冷(距离感), 边缘与大板高程相差仅 0.4m, 接缝不可见
    mat_far = pbr_mat('gdu_mat_far_ground', (0.14, 0.19, 0.11, 1), rough=1.0)

    grid_z('gdu_terrain_ground', TERRAIN_SIZE, TERRAIN_SEG, terrain_h, col, mat_grass,
           center=TERRAIN_CENTER)

    n = _water_mesh(col, mat_water)
    _far_ring(col, mat_far)
    print('[gdu_terrain_base] DEM地形(%.0fx%.0f @%.0f,%.0f) + 水面格%d + 远景底板%.0f'
          % (TERRAIN_SIZE[0], TERRAIN_SIZE[1], TERRAIN_CENTER[0], TERRAIN_CENTER[1],
             n, FAR_SIZE))
