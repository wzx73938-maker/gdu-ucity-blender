# -*- coding: utf-8 -*-
"""
gdu_building_tour.py — 建筑巡游: 移到任意一栋楼前面去观察

用户诉求: "我可以移动到任意的建筑上去观看"。

提供两套入口
  ① 3D 视图右侧 N 面板 → GDU → 建筑巡游:
     可滚动的建筑清单(已命名建筑在前, 其余按体量降序), 点一下即飞过去;
     附带「环绕观察」(绕建筑转圈) 与「自动巡游」(每 7s 换下一栋)。
  ② 漫游中直接按键(PAGE_UP / PAGE_DOWN), 边走边跳, 不用退出漫游。

观察位自动求解, 不是写死的:
  · 距离 = clamp(1.15×对角线, 28, 170)m      —— 大体量退远、小房子走近
  · 方位 = 12 个候选方向里选"周围建筑最空"的那个 —— 避免镜头怼在别的楼上
  · 高度 = 建筑 0.62 高处, 视线对准 0.45 高处 —— 完整看到立面又不俯视
"""
import math
import os

import bpy
from mathutils import Vector

from gdu_core_config import SCENE_DATA, terrain_h, base_z, valid_building

# 运行时生成的索引: [(label, loc, target), ...]
TOUR = []
_BBOX = []          # [(x0,x1,y0,y1)] 供净空判定
_CACHE_STATE = {'n': -1}


def _bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)


def _clearance(px, py, boxes, skip_i):
    """点 (px,py) 到最近建筑外框的距离(米)"""
    best = 1e9
    for i, (x0, x1, y0, y1) in enumerate(boxes):
        if i == skip_i:
            continue
        dx = max(x0 - px, 0.0, px - x1)
        dy = max(y0 - py, 0.0, py - y1)
        d = math.hypot(dx, dy)
        if d < best:
            best = d
    return best


def _vantage(rec, i, boxes):
    """求一栋建筑的最佳观察位 -> (cam_loc, target)"""
    x0, x1, y0, y1 = boxes[i]
    cx, cy = rec['c']
    w, d = x1 - x0, y1 - y0
    z0 = base_z(rec)
    h = max(3.5, float(rec.get('h') or 14.0))
    diag = math.hypot(w, d)
    dist = max(28.0, min(175.0, 1.15 * diag))
    dist = max(dist, diag * 0.85)
    tgt = (cx, cy, z0 + h * 0.45)

    best, bestscore = None, -1e9
    for k in range(12):
        a = 2.0 * math.pi * k / 12.0
        px = cx + math.cos(a) * dist
        py = cy + math.sin(a) * dist
        inside = False
        for j, (bx0, bx1, by0, by1) in enumerate(boxes):
            if j == i:
                continue
            if bx0 - 2 <= px <= bx1 + 2 and by0 - 2 <= py <= by1 + 2:
                inside = True
                break
        if inside:
            continue
        sc = _clearance(px, py, boxes, i)
        if sc > bestscore:
            bestscore, best = sc, (px, py)
    if best is None:
        best = (cx, cy - dist)
    px, py = best
    zc = max(terrain_h(px, py) + 2.0, z0 + h * 0.62)
    return (px, py, zc), tgt


def _label(rec, i):
    nm = rec.get('name') or '(无名)'
    lv = rec.get('levels')
    return '%s  %sF' % (nm, lv if lv else '?')


def build_index(force=False):
    """从烘焙数据重建巡游索引(已命名建筑优先)。"""
    try:
        import json
        with open(SCENE_DATA, encoding='utf-8') as f:
            data = json.load(f)
    except Exception as ex:
        print('[gdu_building_tour] 读取失败:', ex)
        return 0
    recs = [b for b in data['buildings'] if valid_building(b)]
    boxes = [_bbox(r['pts']) for r in recs]

    named, unnamed = [], []
    for i, r in enumerate(recs):
        if r.get('name'):
            named.append((r['name'], i))
        else:
            x0, x1, y0, y1 = boxes[i]
            unnamed.append(((x1 - x0) * (y1 - y0), i))
    named.sort(key=lambda t: t[0])
    unnamed.sort(key=lambda t: -t[0])
    order = [i for _n, i in named] + [i for _a, i in unnamed]

    del TOUR[:]
    del _BBOX[:]
    _BBOX.extend(boxes)
    for i in order:
        loc, tgt = _vantage(recs[i], i, boxes)
        TOUR.append((_label(recs[i], i), loc, tgt, recs[i]['c'][0], recs[i]['c'][1],
                     recs[i].get('name') or '', recs[i].get('levels') or 0))

    _fill_scene_list()
    _CACHE_STATE['n'] = len(TOUR)
    print('[gdu_building_tour] 巡游索引 %d 栋(有名称 %d)' % (len(TOUR), len(named)))
    return len(TOUR)


# ------------------------------------------------------------------ UI 数据
class GDU_building_item(bpy.types.PropertyGroup):
    label: bpy.props.StringProperty()
    name: bpy.props.StringProperty()
    levels: bpy.props.IntProperty()
    idx: bpy.props.IntProperty()


def _fill_scene_list():
    scene = bpy.context.scene
    try:
        scene.gdu_buildings.clear()
        for n, (label, loc, tgt, _x, _y, raw, lv) in enumerate(TOUR):
            it = scene.gdu_buildings.add()
            it.label = label
            it.name = raw
            it.levels = int(lv)
            it.idx = n
        scene.gdu_tour_index = 0
    except Exception as ex:
        print('[gdu_building_tour] UI 列表填充失败:', ex)


def _put_camera(loc, tgt):
    cam = bpy.data.objects.get('gdu_camera_fps')
    if cam is None:
        return None
    cam.location = loc
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.scene.camera = cam
    return cam


def goto(index, fly=True):
    """把相机移到第 index 栋建筑前。fly=True 时通知 FPS 操作器切到飞行(保持高度)。"""
    if not TOUR:
        build_index()
    if not TOUR:
        return False
    index = index % len(TOUR)
    _label_, loc, tgt = TOUR[index][0], TOUR[index][1], TOUR[index][2]
    cam = _put_camera(loc, tgt)
    if cam is None:
        return False
    op = _FPS_HANDLE.get('op')
    if op is not None:
        op._keys.clear()
        if fly:
            op.fly = True
            op.free_hold = True      # 巡游时不要被地面吸附
    try:
        bpy.context.scene.gdu_tour_index = index
    except Exception:
        pass
    return True


_FPS_HANDLE = {'op': None, 'index': 0}


def step(delta):
    """漫游中切上一栋/下一栋"""
    _FPS_HANDLE['index'] = (_FPS_HANDLE['index'] + delta) % max(1, len(TOUR) or 1)
    return goto(_FPS_HANDLE['index'])


# ------------------------------------------------------------------ 操作器
class GDU_OT_tour_goto(bpy.types.Operator):
    bl_idname = 'gdu.tour_goto'
    bl_label = '跳到该建筑'
    bl_description = '把相机移到选中建筑前方观察'

    index: bpy.props.IntProperty(default=-1)

    def execute(self, context):
        i = self.index
        if i < 0:
            i = context.scene.gdu_tour_index
        if goto(i):
            lbl = TOUR[i % len(TOUR)][0]
            _FPS_HANDLE['index'] = i % len(TOUR)
            self.report({'INFO'}, '已移至: %s' % lbl)
        return {'FINISHED'}


class GDU_OT_tour_step(bpy.types.Operator):
    bl_idname = 'gdu.tour_step'
    bl_label = '上一栋/下一栋'
    delta: bpy.props.IntProperty(default=1)

    def execute(self, context):
        if not TOUR:
            build_index()
        _FPS_HANDLE['index'] = (_FPS_HANDLE['index'] + self.delta) % len(TOUR)
        i = _FPS_HANDLE['index']
        goto(i)
        self.report({'INFO'}, '(%d/%d) %s' % (i + 1, len(TOUR), TOUR[i][0]))
        return {'FINISHED'}


class GDU_OT_tour_orbit(bpy.types.Operator):
    bl_idname = 'gdu.tour_orbit'
    bl_label = '环绕观察选中建筑'
    bl_options = {'GRAB_CURSOR'}

    _timer = None
    _t = 0.0

    def modal(self, context, event):
        if event.type in ('ESC', 'RIGHTMOUSE') or \
                (event.type == 'MOUSEMOVE' and False):
            self._stop(context)
            return {'CANCELLED'}
        if event.type == 'TIMER':
            i = context.scene.gdu_tour_index
            if not TOUR:
                self._stop(context)
                return {'CANCELLED'}
            lbl, loc, tgt = TOUR[i][0], TOUR[i][1], TOUR[i][2]
            cx, cy = TOUR[i][3], TOUR[i][4]
            r = math.hypot(loc[0] - cx, loc[1] - cy)
            self._t += 0.010
            a = self._t
            px = cx + math.cos(a) * r
            py = cy + math.sin(a) * r
            z = loc[2]
            cam = _put_camera((px, py, z), tgt)
            if cam is None:
                self._stop(context)
                return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def _stop(self, context):
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None

    def invoke(self, context, event):
        if not TOUR:
            build_index()
        self._t = math.atan2(TOUR[0][1][1] - TOUR[0][4], TOUR[0][1][0] - TOUR[0][3]) \
            if TOUR else 0.0
        self._timer = context.window_manager.event_timer_add(1.0 / 30.0, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}


class GDU_OT_tour_auto(bpy.types.Operator):
    bl_idname = 'gdu.tour_auto'
    bl_label = '自动巡游(每 7 秒换一栋)'
    bl_options = {'REGISTER'}

    _timer = None
    _acc = 0.0
    PERIOD = 7.0

    def modal(self, context, event):
        if event.type == 'ESC':
            self._stop(context)
            return {'CANCELLED'}
        if event.type == 'TIMER':
            self._acc += 1.0 / 20.0
            if self._acc >= self.PERIOD:
                self._acc = 0.0
                _FPS_HANDLE['index'] = (_FPS_HANDLE['index'] + 1) % len(TOUR)
                goto(_FPS_HANDLE['index'])
        return {'RUNNING_MODAL'}

    def _stop(self, context):
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        self.report({'INFO'}, '自动巡游结束')

    def invoke(self, context, event):
        if not TOUR:
            build_index()
        self._timer = context.window_manager.event_timer_add(1.0 / 20.0, window=context.window)
        context.window_manager.modal_handler_add(self)
        self.report({'INFO'}, '自动巡游中… 再按一次/ESC 停止')
        return {'RUNNING_MODAL'}


# ------------------------------------------------------------------ UIList / 面板
class GDU_UL_building_tour(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        layout.label(text=item.label, icon='HOME')


class GDU_PT_building_tour(bpy.types.Panel):
    bl_idname = 'GDU_PT_building_tour'
    bl_label = '建筑巡游'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'GDU'

    def draw(self, context):
        sc = context.scene
        col = self.layout.column(align=True)
        if not TOUR:
            col.label(text='尚未建立索引', icon='ERROR')
            col.operator('gdu.tour_reload', icon='FILE_REFRESH')
            return
        col.label(text='共 %d 栋（已命名优先）' % len(TOUR), icon='INFO')
        col.template_list('GDU_UL_building_tour', '', sc, 'gdu_buildings',
                          sc, 'gdu_tour_index', rows=12)
        row = col.row(align=True)
        row.operator('gdu.tour_step', text='上一栋', icon='TRIA_LEFT').delta = -1
        row.operator('gdu.tour_goto', text='去看这栋', icon='PLAY')
        row.operator('gdu.tour_step', text='下一栋', icon='TRIA_RIGHT').delta = 1
        col.separator()
        col.operator('gdu.tour_orbit', text='环绕观察这栋', icon='FILE_REFRESH')
        col.operator('gdu.tour_auto', text='自动巡游(7s/栋)', icon='TIME')
        col.label(text='漫游中: PAGE_UP/N 下一栋, PAGE_DOWN/B 上一栋')
        col.operator('gdu.tour_reload', text='重建索引', icon='FILE_REFRESH')


class GDU_OT_tour_reload(bpy.types.Operator):
    bl_idname = 'gdu.tour_reload'
    bl_label = '重建建筑索引'

    def execute(self, context):
        n = build_index(force=True)
        self.report({'INFO'}, '索引 %d 栋' % n)
        return {'FINISHED'}


classes = (GDU_building_item, GDU_UL_building_tour, GDU_PT_building_tour,
           GDU_OT_tour_goto, GDU_OT_tour_step, GDU_OT_tour_orbit,
           GDU_OT_tour_auto, GDU_OT_tour_reload)


def register():
    for c in classes:
        try:
            bpy.utils.register_class(c)
        except ValueError:
            pass
    sc = bpy.types.Scene
    if not hasattr(sc, 'gdu_buildings'):
        sc.gdu_buildings = bpy.props.CollectionProperty(type=GDU_building_item)
        sc.gdu_tour_index = bpy.props.IntProperty(default=0)


def unregister():
    for c in reversed(classes):
        try:
            bpy.utils.unregister_class(c)
        except RuntimeError:
            pass
