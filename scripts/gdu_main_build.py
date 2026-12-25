# -*- coding: utf-8 -*-
"""
gdu_main_build.py — 阶段1 场景总装
运行: blender --background --python gdu_main_build.py
产出: gdu_ucity_phase1.blend (Eevee 黄昏 + 地形 + 路网 + 占位体块 + 碰撞 + FPS相机)
"""
import bpy, os, sys, importlib

# 保证可导入同目录模块
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import gdu_core_config as cfg
import gdu_terrain_base, gdu_road_network, gdu_building_blocks
import gdu_collision_setup, gdu_render_setup, gdu_camera_fps
import gdu_detail_library, gdu_detail_admin, gdu_detail_zones, gdu_env_greenery
import gdu_sports_grounds, gdu_env_facilities
import gdu_building_tour
import gdu_opt_batch
import gdu_env_landscape
import gdu_env_city


def clean_scene():
    """清空默认场景"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = 'gdu_ucity_phase1'


def embed_texts():
    """把启动脚本嵌入 .blend

    注意: 只有 `gdu_roam_launch.py` 能设 use_module=True —— 它自己会把项目的
    scripts\\ 目录塞进 sys.path, 然后从文件系统 import 真正的模块。
    而 gdu_camera_fps.py 作为内嵌 Text 模块时无法解析同级 import(gdu_building_tour /
    gdu_core_config), 所以它只留给 Text Editor 里手动 Alt+P 用。
    """
    for fname, as_module in (('gdu_roam_launch.py', True),
                             ('gdu_camera_fps.py', False),
                             ('gdu_core_config.py', False)):
        path = os.path.join(HERE, fname)
        if not os.path.exists(path):
            continue
        with open(path, encoding='utf-8') as f:
            src = f.read()
        txt = bpy.data.texts.get(fname)
        if txt is None:
            txt = bpy.data.texts.new(fname)
        txt.clear()
        txt.write(src)
        txt.use_module = bool(as_module)

    readme = bpy.data.texts.get('GDU_README')
    if readme is None:
        readme = bpy.data.texts.new('GDU_README')
    readme.clear()
    readme.write(
        '=== 广东工业大学大学城校区 · 阶段1-6 ===\r\n'
        '坐标系: 原点=图书馆广场, X东 Y北, 单位米\r\n'
        '\r\n'
        '【第一人称漫游 / 自由飞行】\r\n'
        '1) 首选: 双击项目根目录的「启动漫游.bat」\r\n'
        '2) 或点 3D 视图右侧竖排按钮里的 GDU 标签 → 「开始漫游」按钮\r\n'
        '3) 或在本文件 Text Editor 里选 gdu_roam_launch.py → Alt+P 运行\r\n'
        '4) 操作: F5=开始  WASD=移动  Shift=加速  F=切换自由飞行\r\n'
        '         N/PAGE_UP=下一栋建筑  B/PAGE_DOWN=上一栋(自动切飞行, 高度保持)\r\n'
        '          飞行中 Space/E=上升  C/Q=下降  滚轮=调速  R=回起点  ESC=退出\r\n'
        '5) 起步点=南门(184,-548) 朝北; 建筑/围墙有碰撞体, 不穿墙\r\n'
        '6) 【建筑巡游】3D视图右侧 N 面板 -> GDU -> 建筑巡游:\r\n'
        '   可滚动全部建筑清单, 点“去看这栋”直接飞过去; 还有环绕观察/自动巡游\r\n'
        '5) 视口裁剪已放到 24km, 校区 2.5km 纵深全可见\r\n'
        '\r\n'
        '【渲染】Eevee 实时(非Cycles); 黄昏天空+AO+体积雾已配置\r\n'
        '【布局依据】见 campus_layout.md; 阶段5 已完成体育运动区\r\n'
    )


def purge_orphan_textdata():
    """清除文字转网格后遗留的字体/曲线孤儿数据块.

    _text_obj / 图书馆题字 每次都 bpy.data.fonts.load('C:\\Windows\\Fonts\\simhei.ttf'),
    会为每个文字对象生成一份带绝对路径的字体数据块; convert(target='MESH') 之后这些字体/
    FONT 曲线都变成 0 用户孤儿, 保存时 Blender 尝试把它们的路径做相对化会失败,
    报 "Path ... cannot be made relative ... Failed N" 警告。保存前清掉即可。
    """
    for _ in range(3):  # 多轮: 一次删除可能让新暴露的引用变孤儿
        removed = 0
        for datablocks in (bpy.data.fonts, bpy.data.curves):
            for block in list(datablocks):
                if block.users == 0:
                    datablocks.remove(block)
                    removed += 1
        if removed == 0:
            break


def main():
    clean_scene()
    gdu_terrain_base.build()
    gdu_road_network.build()
    gdu_building_blocks.build()
    # 阶段2 精模: 图书馆「工大魔方」+ 校前区(行政楼/综合楼/大讲堂)
    gdu_detail_library.build()
    gdu_detail_admin.build()
    # 阶段3+4 类型化立面: 教学楼/宿舍/饭堂/体育馆
    gdu_detail_zones.build()
    # 阶段5 体育运动区: 400m田径场/看台/板球场/泳池/球类场地/健身公园
    # (必须在 greenery 之前, 绿化的避让盒由本模块提供)
    gdu_sports_grounds.build()
    # 周边补糙: 散水/树木
    gdu_env_greenery.build()
    # 校外城市背景(第20轮: 避免全景像"绿色孤岛")
    gdu_env_city.build()
    # 景观小品: 绿篱/坐凳/花池/旗杆/阻车桩(1 对象)
    gdu_env_landscape.build()
    # 阶段6 校园设施: 路灯/车棚/公交站/停车划线
    # (必须在 collision 之前 —— 车棚与候车亭的碰撞盒由它登记)
    gdu_env_facilities.build()
    gdu_collision_setup.build()
    gdu_render_setup.build()
    gdu_camera_fps.register()
    # 建筑巡游(用户诉求: 移到任意建筑去观看) —— 注册面板 + 建立观察位索引
    gdu_building_tour.register()
    gdu_building_tour.build_index()
    # 阶段7.3 性能: 静态集合按材质合批(1983 对象/3361 材质槽 → 4 对象/<=45 槽)
    gdu_opt_batch.build()
    embed_texts()

    # 渲染设置补充
    scene = bpy.context.scene
    scene.camera = bpy.data.objects.get('gdu_camera_fps')
    if scene.camera is None:
        # 创建相机并放到起步点
        bpy.ops.object.camera_add()
        cam = bpy.context.active_object
        cam.name = 'gdu_camera_fps'
        scene.camera = cam
    scene.camera.data.clip_start = 0.05
    scene.camera.data.clip_end = 24000.0
    scene.camera.data.lens = 24.0

    purge_orphan_textdata()

    # 不生成 .blend1（同目录 77MB 重复备份）；唯一备份统一放 archive\
    try:
        bpy.context.preferences.filepaths.save_version = 0
    except Exception:
        pass
    bpy.ops.wm.save_as_mainfile(filepath=cfg.BLEND_PATH)
    print('[gdu_main_build] saved:', cfg.BLEND_PATH)


if __name__ == '__main__':
    main()
