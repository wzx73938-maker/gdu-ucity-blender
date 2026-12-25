# -*- coding: utf-8 -*-
"""
gdu_screenshot_ref.py — 阶段1参考截图(Eevee 渲染) → ref/
运行: blender --background gdu_ucity_phase1.blend --python gdu_screenshot_ref.py
"""
import bpy, os, sys, math

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gdu_core_config import REF_DIR, terrain_h, EYE_HEIGHT

# 从建筑巡游索引取几栋代表性建筑的观察位(用于立面近景)
import gdu_building_tour as _tour
_tour.build_index()
BLD_SHOT = {t[5]: (t[1], t[2]) for t in _tour.TOUR if t[5]}

VIEWS = [
    # (文件名, 位置xyz或'eye', 朝向目标xyz, 镜头mm)
    ('phase1_view_south_gate',  (184, -548, terrain_h(184, -548) + EYE_HEIGHT),
     (184, -470, 9), 24),
    # 站在图书馆东广场铺装上(旧机位 z 取坡下 DEM, 实际钻到广场板底下了)
    ('phase1_view_library',     (74, -34, terrain_h(0.0, 0.0) - 0.55 + EYE_HEIGHT),
     (16, 0, 19.5), 24),
    # 站两楼间街道上空 12m(地面机位会正对行道树/贴墙): 完整看 6 层带窗+线脚+壁柱
    ('phase1_view_teaching',    (270, -252, terrain_h(270, -252) + 12.0),
     (250, -200, 15), 26),
    # 2026-12-19 第十三轮: 旧机位 (-260,-60) 对着大片空草地(运动场在更西侧); 改从旧田径场
    # 北侧 46m 高空俯看: 足球场+红白看台+泳池+多功能体育馆+教学区背景 一次入画
    ('phase1_view_sports',      (-395, 430, 46),
     (-530, 185, 0), 26),
    # 阶段6: 全景按校区几何中心(-197,175)取景 —— 原来看不到北侧宿舍带与西侧体育区
    ('phase1_view_overview',    (-197, -1720, 880),
     (-197, 205, 0), 28),
    ('phase1_view_overview_n',  (-197, 2010, 880),
     (-197, 150, 0), 28),
    ('phase1_view_dorm_east',   (-50, 360, terrain_h(-50, 360) + EYE_HEIGHT),
     (-50, 540, 26), 24),
    # ---- 阶段2 精模特写 ----
    ('phase2_view_library_facade', (95, -40, terrain_h(95, -40) + 14),
     (0, 5, 15), 30),
    ('phase2_view_library_entrance', (78, 6, terrain_h(78, 6) + 4),
     (18, 5, 11), 28),
    # 行政楼: 东南上方 28m 斜俯(远处平视被入口雨篷/行道树挡, 且楼高 22m 填满画面)
    ('phase2_view_admin',       (152, -458, terrain_h(152, -458) + 28.0),
     (100, -386, 11), 28),
    ('phase2_view_admin_hall',  (315, -345, terrain_h(315, -345) + 8),
     (258, -382, 11), 32),
    # 2026-12-20 第20轮: 湖盆恢复后, 站到湖南岸 (-20,-492) 朝北越过湖面看图书馆,
    # 前景是湖水面 + 岸线, 背景是图书馆台地与"工大魔方"
    ('phase2_view_lib_from_lake', (-20, -492, terrain_h(-20, -492) + 6),
     (5, -30, 20), 30),
    # ---- 阶段5 体育运动区 ----
    # 注: 7.2 田径场已迁到 (-232,-157); 旧机位指向 (-402,250) 会拍成别的球场
    ('phase5_view_track_air',   (-232 + 150, -157 - 140, 62),
     (-232, -157, 4), 32),
    ('phase5_view_track_stand', (-232 + 60, -157 - 12, terrain_h(-232 + 60, -157 - 12) + 5.2),
     (-232 - 40, -157, 6), 28),
    ('phase5_view_track_eye',   (-232, -157 - 84, terrain_h(-232, -157 - 84) + 1.7),
     (-232, -67, 6), 24),
    ('phase5_view_track_infield', (-232, -157, terrain_h(-232, -157) + 1.7),
     (-292, -157, 7), 24),
    ('phase5_view_sports_all',  (-120, -520, 340),
     (-430, 40, 0), 28),
    ('phase5_view_cricket',     (-898, -80, 155),
     (-898, 167, 0), 30),
    ('phase5_view_pool',        (-528, 105, terrain_h(-528, 105) + 13),
     (-528, 195, 6), 30),
    ('phase5_view_basketball',  (-660, 190, terrain_h(-660, 190) + 11),
     (-660, 282, 6), 28),
    # ---- 阶段5 远景/边界专项检查 ----
    ('phase5_check_horizon',    (-300, -620, terrain_h(-300, -620) + 45),
     (100, 900, 40), 30),
    ('phase5_check_far',        (-300, -1100, 700),
     (0, 100, 0), 28),
    # ---- 阶段6 校园设施 ----
    ('phase6_view_south_gate',  (262, -578, terrain_h(262, -578) + 5),
     (188, -508, 7), 32),
    ('phase6_view_south_gate_eye', (188, -566, terrain_h(188, -566) + 1.7),
     (188, -505, 9), 26),
    ('phase6_view_south_gate_in', (176, -462, terrain_h(176, -462) + 2.6),
     (188, -512, 8), 28),
    ('phase6_view_gate_air',    (188 - 120, -650, 70),
     (188, -505, 6), 34),
    ('phase6_view_lamp_axis',   (100, -538, terrain_h(100, -538) + 1.7),
     (520, -498, 5), 26),
    ('phase6_view_lamp_gate',   (196, -560, terrain_h(196, -560) + 1.7),
     (400, -520, 5), 26),
    # 立面近景: 直接用建筑巡游的观察位(自动解出的最佳方位/距离/高度)
    ('phase6_view_facade',) + tuple(BLD_SHOT.get('公共教学楼中楼', ((0,0,20),(0,0,10))))[0:1]
     + (BLD_SHOT.get('公共教学楼中楼', ((0,0,20),(0,0,10)))[1], 35),
    ('phase6_view_fence',       (-30, 782, terrain_h(-30, 782) + 1.7),
     (72, 799, 9), 26),
    ('phase6_view_bus',         (-150, -612, terrain_h(-150, -612) + 3.5),
     (-93, -580, 4.5), 30),
]


def point_camera(cam_obj, loc, target):
    from mathutils import Vector
    cam_obj.location = loc
    direction = Vector(target) - Vector(loc)
    cam_obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()


def main():
    scene = bpy.context.scene
    cam = scene.camera
    if cam is None:
        bpy.ops.object.camera_add()
        cam = bpy.context.active_object
        scene.camera = cam

    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.eevee.taa_render_samples = 32
    cam.data.clip_start = 0.05
    cam.data.clip_end = 24000.0    # 校区尺度2.5km, 默认100m会把航拍裁黑

    os.makedirs(REF_DIR, exist_ok=True)
    for name, loc, target, lens in VIEWS:
        cam.data.lens = lens
        point_camera(cam, loc, target)
        path = os.path.join(REF_DIR, name + '.png')
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print('[screenshot]', path)

    # 布局俯视图(正交, 便于核对布局)
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = 2620
    point_camera(cam, (-197, 175.5, 2400), (-197, 175.5, 0))
    # 正交俯视是"看布局用的图", 不是氛围图: 黄昏 4.5° 的太阳照水平面几乎没直射光,
    # 顶视会是一片惨白的平光。这里临时把太阳抬到 45°、关掉雾, 出一张清晰的布局图。
    # 场景用 Nishita 天空(太阳参数在天空纹理节点里), 另有 SUN 灯 gdu_sun_dusk
    # (energy 4.2, euler (84°,0,-70°)) 与 gdu_fill_cool(energy 0.45)。
    # 顶视要改天光参数, 改的是天空节点的 sun_elevation / sun_intensity。
    _wf = scene.world.node_tree
    _sky = next((n for n in _wf.nodes if n.type == 'TEX_SKY'), None)
    _vol = next((n for n in _wf.nodes if n.type == 'VOLUME_SCATTER'), None)
    _sv = None
    if _sky is not None:
        _sv = [math.degrees(_sky.sun_elevation), _sky.sun_intensity]
        _sky.sun_elevation = math.radians(48.0)
        _sky.sun_intensity = 1.0
    _vd = _vol.inputs['Density'].default_value if _vol else None
    if _vol:
        _vol.inputs['Density'].default_value = 0.0
    # 再压 1.2 档曝光: 顶视时整屏都是受光面, 不压会整体曝白
    _exp = scene.view_settings.exposure
    scene.view_settings.exposure = _exp - 1.2
    path = os.path.join(REF_DIR, 'phase1_view_topdown.png')
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print('[screenshot]', path)
    scene.view_settings.exposure = _exp
    if _sky is not None and _sv:
        _sky.sun_elevation = math.radians(_sv[0])
        _sky.sun_intensity = _sv[1]
    if _vol and _vd is not None:
        _vol.inputs['Density'].default_value = _vd
    cam.data.type = 'PERSP'
    print('[gdu_screenshot_ref] done ->', REF_DIR)


if __name__ == '__main__':
    main()
