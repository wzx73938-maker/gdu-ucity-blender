# -*- coding: utf-8 -*-
"""
gdu_building_blocks.py — 建筑占位体块(阶段1 布局审阅用)

2026-12-20 第十九轮: 已退役。原来面积 < ZONE_MIN_AREA(350㎡) 的无名小楼在这里
生成纯色挤出白盒(宿舍区机位背景一排白砖块), 现全部交给 gdu_detail_zones 的
tiny 分支做小尺度类型化立面(基座/带窗/线脚/女儿墙), 并随 gdu_detail_zones
一起合批进 gdu_zones_batch。本模块保留为空实现, 仅为兼容 gdu_main_build 调用。
"""
from gdu_core_config import COL_BUILDINGS
from gdu_core_meshlib import get_collection, clear_collection


def build():
    col = get_collection(COL_BUILDINGS)
    clear_collection(COL_BUILDINGS)
    print('[gdu_building_blocks] retired -> 0 placeholder blocks (zones tiny handles them)')
