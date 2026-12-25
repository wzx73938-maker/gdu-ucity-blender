# -*- coding: utf-8 -*-
"""
gdu_render_setup.py — Eevee 实时渲染管线: 黄昏色调 + 实时AO + 体积雾
目标 60fps 可漫游(Eevee, 非 Cycles)。
"""
import bpy, math
from gdu_core_config import COL_ENV
from gdu_core_meshlib import get_collection


def build():
    scene = bpy.context.scene

    # ---------- 引擎 ----------
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.fps = 60
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 900
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.length_unit = 'METERS'
    scene.unit_settings.scale_length = 1.0

    ee = scene.eevee
    ee.taa_samples = 12            # 视口采样(60fps 平衡)
    ee.taa_render_samples = 32     # 渲染采样
    ee.use_gtao = True             # 实时 AO
    ee.gtao_distance = 16.0
    ee.gtao_factor = 1.25
    ee.use_bloom = True            # 黄昏高光泛光
    ee.bloom_threshold = 0.92
    ee.bloom_intensity = 0.045
    ee.use_ssr = True              # 第20轮: 湖/玻璃需要真实倒影(图书馆映在湖面)
    ee.use_volumetric_lights = True
    ee.volumetric_start = 1.0
    ee.volumetric_end = 1400.0         # 阶段5 从 550 放大: 校区纵深 2.5km, 太短会"截断"远景光效
    ee.volumetric_tile_size = '8'
    ee.volumetric_samples = 48
    ee.use_soft_shadows = True
    ecsm = getattr(ee, 'use_shadow_high_bitdepth', None)
    ee.shadow_cube_size = '2048'
    ee.shadow_cascade_size = '2048'
    if ecsm is not None:
        ee.use_shadow_high_bitdepth = True
    # 视口/相机裁剪: 默认 1000m 会把校区另一头(最远 2.5km)整个裁掉 —— 用户反馈的
    # "远处的模型会被边界挡住" 就是这个。
    cam = scene.camera or bpy.data.objects.get('gdu_camera_fps')
    if cam is not None and cam.type == 'CAMERA':
        cam.data.clip_start = 0.05
        cam.data.clip_end = 24000.0
    scene.view_settings.view_transform = 'Filmic'   # 电影感
    scene.view_settings.look = 'Medium High Contrast'
    scene.view_settings.exposure = -0.18             # 2026-12-18: 压高光, 避免天空/远景泛白

    # ---------- 世界: 黄昏天空 + 体积雾 ----------
    world = bpy.data.worlds.get('gdu_world_dusk') or bpy.data.worlds.new('gdu_world_dusk')
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    out.location = (400, 0)

    sky = nt.nodes.new('ShaderNodeTexSky')
    sky.location = (-200, 100)
    sky.sky_type = 'NISHITA'
    sky.sun_elevation = math.radians(5.2)     # 暖光更有方向感, 阴影拉长
    sky.sun_rotation = math.radians(250.0)    # 罗盘方位250°(西南西), 实测约定
    sky.sun_intensity = 1.05                  # 2026-12-18: 1.35→1.05, 天光不再压过太阳主光
    sky.altitude = 20.0
    sky.air_density = 1.3
    sky.dust_density = 1.35                   # 2.4 太浑浊 → 远景泛白; 1.35 保留黄昏暖雾
    bg = nt.nodes.new('ShaderNodeBackground')
    bg.location = (100, 100)
    bg.inputs['Strength'].default_value = 0.85

    # 2026-12-20 第十九轮: 程序化黄昏云层。旧世界只有 Nishita 渐变 → 所有渲染的
    # 天空是一条平涂的米黄带, 最不像实拍。做法: 视线方向投影到云平面
    # (dir.xy / (dir.z+0.14)) → fBm 噪声 → 色带取云团 → 乘地平线淡出 → 与天空混色。
    _tc = nt.nodes.new('ShaderNodeTexCoord')
    _tc.location = (-900, 420)
    _sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    _sep.location = (-720, 420)
    nt.links.new(_tc.outputs['Generated'], _sep.inputs['Vector'])
    _az = nt.nodes.new('ShaderNodeMath')
    _az.operation = 'ADD'
    _az.location = (-560, 480)
    _az.inputs[1].default_value = 0.14
    nt.links.new(_sep.outputs['Z'], _az.inputs[0])
    _dx = nt.nodes.new('ShaderNodeMath')
    _dx.operation = 'DIVIDE'
    _dx.location = (-400, 520)
    nt.links.new(_sep.outputs['X'], _dx.inputs[0])
    nt.links.new(_az.outputs['Value'], _dx.inputs[1])
    _dy = nt.nodes.new('ShaderNodeMath')
    _dy.operation = 'DIVIDE'
    _dy.location = (-400, 420)
    nt.links.new(_sep.outputs['Y'], _dy.inputs[0])
    nt.links.new(_az.outputs['Value'], _dy.inputs[1])
    _cmb = nt.nodes.new('ShaderNodeCombineXYZ')
    _cmb.location = (-240, 470)
    nt.links.new(_dx.outputs['Value'], _cmb.inputs['X'])
    nt.links.new(_dy.outputs['Value'], _cmb.inputs['Y'])
    _cn = nt.nodes.new('ShaderNodeTexNoise')
    _cn.location = (-80, 520)
    _cn.inputs['Scale'].default_value = 0.55
    _cn.inputs['Detail'].default_value = 7.0
    _cn.inputs['Roughness'].default_value = 0.58
    _cn.inputs['Distortion'].default_value = 0.35
    nt.links.new(_cmb.outputs['Vector'], _cn.inputs['Vector'])
    _cr = nt.nodes.new('ShaderNodeValToRGB')
    _cr.location = (100, 560)
    _cr.color_ramp.interpolation = 'EASE'
    _cr.color_ramp.elements[0].position = 0.515
    _cr.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    _cr.color_ramp.elements[1].position = 0.665
    _cr.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(_cn.outputs['Fac'], _cr.inputs['Fac'])
    _hf = nt.nodes.new('ShaderNodeMapRange')
    _hf.location = (100, 360)
    _hf.inputs['From Min'].default_value = 0.015
    _hf.inputs['From Max'].default_value = 0.11
    _hf.inputs['To Min'].default_value = 0.0
    _hf.inputs['To Max'].default_value = 1.0
    nt.links.new(_sep.outputs['Z'], _hf.inputs['Value'])
    _cm = nt.nodes.new('ShaderNodeMath')
    _cm.operation = 'MULTIPLY'
    _cm.location = (280, 520)
    nt.links.new(_cr.outputs['Color'], _cm.inputs[0])
    nt.links.new(_hf.outputs['Result'], _cm.inputs[1])
    _cm2 = nt.nodes.new('ShaderNodeMath')
    _cm2.operation = 'MULTIPLY'
    _cm2.location = (430, 520)
    _cm2.inputs[1].default_value = 0.86
    nt.links.new(_cm.outputs['Value'], _cm2.inputs[0])
    _cmix = nt.nodes.new('ShaderNodeMixRGB')
    _cmix.location = (580, 300)
    _cmix.inputs['Color2'].default_value = (1.0, 0.88, 0.78, 1.0)
    nt.links.new(sky.outputs['Color'], _cmix.inputs['Color1'])
    nt.links.new(_cm2.outputs['Value'], _cmix.inputs['Fac'])
    nt.links.new(_cmix.outputs['Color'], bg.inputs['Color'])

    # 环境底光: 抬升天空最暗的部分 —— 否则背对太阳的地平线是一条近黑的死带
    amb = nt.nodes.new('ShaderNodeBackground')
    amb.location = (100, -20)
    amb.inputs['Color'].default_value = (0.30, 0.34, 0.48, 1.0)
    amb.inputs['Strength'].default_value = 0.06
    add_a = nt.nodes.new('ShaderNodeAddShader')
    add_a.location = (220, 60)
    nt.links.new(bg.outputs['Background'], add_a.inputs[0])
    nt.links.new(amb.outputs['Background'], add_a.inputs[1])

    # 体积雾(黄昏薄雾; 校区尺度1-2km, 密度必须很小否则远景被雾墙吃掉)
    vol = nt.nodes.new('ShaderNodeVolumeScatter')
    vol.location = (100, -150)
    vol.inputs['Color'].default_value = (0.85, 0.60, 0.42, 1.0)   # 暖雾
    vol.inputs['Density'].default_value = 0.00003
    vol.inputs['Anisotropy'].default_value = 0.3
    add = nt.nodes.new('ShaderNodeAddShader')
    add.location = (260, 0)
    nt.links.new(add_a.outputs['Shader'], add.inputs[0])
    nt.links.new(vol.outputs['Volume'], add.inputs[1])
    nt.links.new(add.outputs['Shader'], out.inputs['Surface'])

    # ---------- 太阳光(暖色低角度) ----------
    col = get_collection(COL_ENV)
    sun_data = bpy.data.lights.get('gdu_sun_dusk') or bpy.data.lights.new('gdu_sun_dusk', 'SUN')
    sun_data.energy = 5.0
    sun_data.color = (1.0, 0.56, 0.30)
    sun_data.angle = math.radians(2.2)
    sun = bpy.data.objects.get('gdu_sun_dusk')
    if sun is None:
        sun = bpy.data.objects.new('gdu_sun_dusk', sun_data)
        col.objects.link(sun)
    # 太阳方向: 罗盘方位250°(西南西) 仰角6°, 与天空纹理 sun_rotation=250° 一致
    # (灯光 -Z 朝向传播方向: Rx(84°)→低仰角, Rz(-70°)→光射向东北东)
    sun.rotation_euler = (math.radians(84.0), 0.0, math.radians(-70.0))

    # 冷色补光(天空反射感)
    fill_data = bpy.data.lights.get('gdu_fill_cool') or bpy.data.lights.new('gdu_fill_cool', 'SUN')
    fill_data.energy = 0.30
    fill_data.color = (0.35, 0.45, 0.75)
    fill = bpy.data.objects.get('gdu_fill_cool')
    if fill is None:
        fill = bpy.data.objects.new('gdu_fill_cool', fill_data)
        col.objects.link(fill)
    fill.rotation_euler = (math.radians(55.0), 0.0, math.radians(70.0))

    # 雾气距离提示
    scene.world.mist_settings.start = 60.0
    scene.world.mist_settings.depth = 700.0

    print('[gdu_render_setup] Eevee dusk pipeline ready')
