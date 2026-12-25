# -*- coding: utf-8 -*-
"""
gdu_mat_pbr.py — PBR 材质工厂(纯程序化, 无外部贴图, Eevee 友好)
粗糙度用噪波做微变化, 近看有质感, 远看干净。
"""
import bpy
from gdu_core_meshlib import make_material


def set_emission(bsdf, color, strength):
    """兼容 Blender 3.6('Emission') 与 4.x('Emission Color')"""
    for key in ('Emission Color', 'Emission'):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = color
            break
    if 'Emission Strength' in bsdf.inputs:
        bsdf.inputs['Emission Strength'].default_value = strength


def set_specular(bsdf, value):
    for key in ('Specular IOR Level', 'Specular'):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = value
            break


def _nt_clear(mat):
    return mat.node_tree


def pbr_mat(name, color, rough=0.6, metal=0.0, noise_scale=None, noise_rough=0.12,
            emit=None, alpha=None):
    """标准 PBR + 可选噪波粗糙度扰动"""
    mat = make_material(name, color, rough=rough, metal=metal)
    nt = mat.node_tree
    bsdf = nt.nodes.get('Principled BSDF')
    if noise_scale:
        noise = nt.nodes.new('ShaderNodeTexNoise')
        noise.location = (-500, -200)
        noise.inputs['Scale'].default_value = noise_scale
        noise.inputs['Detail'].default_value = 3.0
        ramp = nt.nodes.new('ShaderNodeMapRange')
        ramp.location = (-280, -200)
        ramp.inputs['From Min'].default_value = 0.0
        ramp.inputs['From Max'].default_value = 1.0
        ramp.inputs['To Min'].default_value = max(0.0, rough - noise_rough)
        ramp.inputs['To Max'].default_value = min(1.0, rough + noise_rough)
        nt.links.new(noise.outputs['Fac'], ramp.inputs['Value'])
        nt.links.new(ramp.outputs['Result'], bsdf.inputs['Roughness'])
    if emit is not None:
        set_emission(bsdf, emit[0], emit[1])
    if alpha is not None:
        bsdf.inputs['Alpha'].default_value = alpha
        mat.blend_method = 'BLEND'
    return mat


def glass_mat(name, color=(0.05, 0.08, 0.10, 1), rough=0.08, metal=0.15):
    """深色玻璃: 低粗糙 + 环境反射(Eevee SSR/天空)"""
    mat = pbr_mat(name, color, rough=rough, metal=metal)
    bsdf = mat.node_tree.nodes['Principled BSDF']
    set_specular(bsdf, 0.7)
    return mat


def paving_mat(name, color1, color2, scale=0.35, rough=0.85):
    """铺地砖: Brick 勾缝程序纹理"""
    mat = make_material(name, color1, rough=rough)
    nt = mat.node_tree
    bsdf = nt.nodes['Principled BSDF']
    brick = nt.nodes.new('ShaderNodeTexBrick')
    brick.location = (-420, 120)
    brick.inputs['Color1'].default_value = color1
    brick.inputs['Color2'].default_value = color2
    brick.inputs['Mortar'].default_value = (0.28, 0.27, 0.25, 1)
    brick.inputs['Scale'].default_value = scale
    brick.inputs['Mortar Size'].default_value = 0.015
    tc = nt.nodes.new('ShaderNodeTexCoord')
    tc.location = (-620, 120)
    mapn = nt.nodes.new('ShaderNodeMapping')
    mapn.location = (-520, 120)
    mapn.inputs['Scale'].default_value = (1.0, 1.0, 1.0)
    nt.links.new(tc.outputs['Object'], mapn.inputs['Vector'])
    nt.links.new(mapn.outputs['Vector'], brick.inputs['Vector'])
    nt.links.new(brick.outputs['Color'], bsdf.inputs['Base Color'])
    return mat
