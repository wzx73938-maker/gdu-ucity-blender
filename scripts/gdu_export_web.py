# -*- coding: utf-8 -*-
"""
gdu_export_web.py — 导出 Web 自由相机查看器用的 GLB（阶段7.3 第十二轮, 2026-12-19）

只改内存、不保存 .blend。运行:
  tools/blender-3.6.23-windows-x64/blender.exe --background gdu_ucity_phase1.blend \
      --python scripts/gdu_export_web.py
产出: viewer/campus.glb

流程:
  1) 材质扁平化 —— Eevee 程序化节点(Brick 铺装 / 噪波粗糙度 / Bump / 草地混色)glTF 不支持,
     把 Base Color 连线换成等效纯色(砖纹两色加权、ColorRamp 取均值), 断开 Roughness/Normal
     连线保留数值; 招牌/记分牌的 Image Texture 保留(随 GLB 内嵌 PNG)。
  2) 仅导出可见网格(use_renderable=True): 339 个 hide_render 碰撞代理 + 灯 + 相机不进 GLB。
  3) 先试 Draco 压缩; 环境不支持则回退无压缩(打印实际大小)。
"""
import os
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, 'viewer')
OUT_GLB = os.path.join(OUT_DIR, 'campus.glb')


def _clamp(c):
    return (max(0.0, min(1.0, c[0])), max(0.0, min(1.0, c[1])), max(0.0, min(1.0, c[2])), 1.0)


def _approx(node, depth=0, seen=None):
    """粗略求节点输出的颜色 (r,g,b,a)"""
    if seen is None:
        seen = set()
    if node is None or depth > 8 or node.name in seen:
        return None
    seen.add(node.name)
    t = node.type
    try:
        if t == 'RGB':
            v = node.outputs[0].default_value
            return (v[0], v[1], v[2], 1.0)
        if t == 'REROUTE':
            if node.inputs[0].is_linked:
                return _approx(node.inputs[0].links[0].from_node, depth + 1, seen)
            return None
        if t == 'TEX_BRICK':
            c1 = tuple(node.inputs['Color1'].default_value)[:3]
            c2 = tuple(node.inputs['Color2'].default_value)[:3]
            return (c1[0] * 0.55 + c2[0] * 0.45, c1[1] * 0.55 + c2[1] * 0.45,
                    c1[2] * 0.55 + c2[2] * 0.45, 1.0)
        if t == 'VALTORGB':
            els = [tuple(e.color)[:3] for e in node.color_ramp.elements]
            n = len(els)
            return (sum(c[0] for c in els) / n, sum(c[1] for c in els) / n,
                    sum(c[2] for c in els) / n, 1.0)
        if t in ('MIX_RGB', 'MIX'):
            if t == 'MIX_RGB':
                fac = node.inputs['Fac'].default_value if not node.inputs['Fac'].is_linked else 0.5
                a_s, b_s = node.inputs['Color1'], node.inputs['Color2']
            else:
                fac_s = [s for s in node.inputs if s.enabled and s.name == 'Factor']
                fac = fac_s[0].default_value if fac_s and not fac_s[0].is_linked else 0.5
                rg = [s for s in node.inputs if s.enabled and s.type == 'RGBA']
                if len(rg) < 2:
                    return None
                a_s, b_s = rg[0], rg[1]
            a = _approx(a_s.links[0].from_node, depth + 1, seen) if a_s.is_linked else tuple(a_s.default_value)
            b = _approx(b_s.links[0].from_node, depth + 1, seen) if b_s.is_linked else tuple(b_s.default_value)
            if a is None and b is None:
                return None
            a = a or b
            b = b or a
            return _clamp((a[0] * (1 - fac) + b[0] * fac, a[1] * (1 - fac) + b[1] * fac,
                           a[2] * (1 - fac) + b[2] * fac, 1.0))
    except Exception:
        return None
    return None


def flatten_materials():
    n_flat = n_tex = 0
    for m in bpy.data.materials:
        if not m.use_nodes or m.node_tree is None:
            continue
        nt = m.node_tree
        bsdf = nt.nodes.get('Principled BSDF')
        if bsdf is None:
            continue
        bc = bsdf.inputs.get('Base Color')
        if bc is not None and bc.is_linked:
            link = bc.links[0]
            src = link.from_node
            if src.type == 'TEX_IMAGE':
                n_tex += 1            # 招牌/记分牌贴图 → 保留, glTF 会打包 PNG
            else:
                col = _approx(src)
                if col is None:
                    col = _clamp(tuple(bc.default_value))
                nt.links.remove(link)
                bc.default_value = col
                n_flat += 1
        ro = bsdf.inputs.get('Roughness')
        if ro is not None and ro.is_linked:
            nt.links.remove(ro.links[0])
        me = bsdf.inputs.get('Metallic')
        if me is not None and me.is_linked:
            nt.links.remove(me.links[0])
        no = bsdf.inputs.get('Normal')
        if no is not None and no.is_linked:
            nt.links.remove(no.links[0])
        # 其它可选输入里残留的连线(如 Specular/Alpha) 若 glTF 不支持导出也无害; 保留
    print('[export_web] materials flattened=%d, kept texture=%d' % (n_flat, n_tex))


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    flatten_materials()
    vis = [o for o in bpy.data.objects if o.type == 'MESH' and not o.hide_render]
    print('[export_web] visible meshes=%d, polys=%d' % (len(vis), sum(len(o.data.polygons) for o in vis)))

    def do_export(draco):
        kw = dict(
            filepath=OUT_GLB,
            export_format='GLB',
            use_renderable=True,
            export_cameras=False,
            export_lights=False,
            export_apply=True,
            export_yup=True,
            export_texcoords=True,
            export_normals=True,
            export_materials='EXPORT',
            export_image_format='AUTO',
            export_extras=False,
        )
        if draco:
            kw.update(
                export_draco_mesh_compression_enable=True,
                export_draco_mesh_compression_level=6,
                export_draco_position_quantization=14,
                export_draco_normal_quantization=10,
                export_draco_texcoord_quantization=12,
                export_draco_generic_quantization=12,
            )
        bpy.ops.export_scene.gltf(**kw)

    used_draco = True
    try:
        do_export(True)
        if not os.path.exists(OUT_GLB) or os.path.getsize(OUT_GLB) < 1000:
            raise RuntimeError('draco output empty')
    except Exception as ex:
        print('[export_web] draco failed (%s) -> retry without compression' % ex)
        used_draco = False
        do_export(False)
    sz = os.path.getsize(OUT_GLB)
    print('[export_web] saved %s  %.1f MB  draco=%s' % (OUT_GLB, sz / 1048576.0, used_draco))


main()
