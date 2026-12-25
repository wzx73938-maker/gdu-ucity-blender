# -*- coding: utf-8 -*-
"""
gdu_core_meshlib.py — 网格构建辅助(挤出多边形/条带/集合/材质)
"""
import bpy, bmesh, math
from mathutils import Vector


def get_collection(name):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def clear_collection(name):
    col = bpy.data.collections.get(name)
    if col is None:
        return
    for obj in list(col.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def make_material(name, rgba, rough=0.7, metal=0.0, emit=None):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    if emit is not None:
        for key in ('Emission Color', 'Emission'):
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = emit[0]
                break
        if 'Emission Strength' in bsdf.inputs:
            bsdf.inputs['Emission Strength'].default_value = emit[1]
    mat.diffuse_color = rgba
    return mat


def link_only(obj, col):
    """只链接到指定集合(避免默认场景集合)"""
    for c in obj.users_collection:
        c.objects.unlink(obj)
    col.objects.link(obj)


def extrude_polygon(name, pts2d, z_bottom, z_top, col, mat=None):
    """简单多边形(可凹)挤出为棱柱。pts2d 为 [(x,y),...] 闭合环(不重复首点)。"""
    n = len(pts2d)
    verts = [(x, y, z_bottom) for x, y in pts2d] + [(x, y, z_top) for x, y in pts2d]
    faces = [list(range(n - 1, -1, -1)), list(range(n, 2 * n))]  # 底(反) + 顶
    for i in range(n):
        j = (i + 1) % n
        faces.append([i, j, n + j, n + i])
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def ribbon(name, pts, half_widths, z_func, col, mat=None, z_offset=0.06):
    """沿折线条带(pts: [(x,y),...], half_widths: 标量或逐点列表)生成路面。
    z_func(x,y)->z"""
    n = len(pts)
    if isinstance(half_widths, (int, float)):
        half_widths = [half_widths] * n
    left, right = [], []
    for i, (x, y) in enumerate(pts):
        # 切线方向
        if i == 0:
            dx, dy = pts[1][0] - x, pts[1][1] - y
        elif i == n - 1:
            dx, dy = x - pts[-2][0], y - pts[-2][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        L = (dx * dx + dy * dy) ** 0.5 or 1.0
        nx, ny = -dy / L, dx / L   # 左法线
        hw = half_widths[i]
        left.append((x + nx * hw, y + ny * hw))
        right.append((x - nx * hw, y - ny * hw))
    verts = []
    for x, y in left:
        verts.append((x, y, z_func(x, y) + z_offset))
    for x, y in right:
        verts.append((x, y, z_func(x, y) + z_offset))
    faces = []
    for i in range(n - 1):
        faces.append([i, i + 1, n + i + 1, n + i])
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def flat_poly(name, pts2d, z, col, mat=None):
    """平面多边形(水面/草地)"""
    verts = [(x, y, z) for x, y in pts2d]
    faces = [list(range(len(pts2d)))]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def grid_z(name, size, seg, z_func, col, mat=None, center=(0.0, 0.0)):
    """带高程的地形网格"""
    sx, sy = size
    nx, ny = seg, int(seg * sy / sx)
    verts, faces = [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x = center[0] - sx / 2 + sx * i / nx
            y = center[1] - sy / 2 + sy * j / ny
            verts.append((x, y, z_func(x, y)))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append([a, a + 1, a + nx + 2, a + nx + 1])
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    # 平滑着色
    for p in mesh.polygons:
        p.use_smooth = True
    return obj


class BatchMesh:
    """批量网格构建器: 把一栋楼的所有构件合并成单对象(控制对象数, 保证60fps)"""

    def __init__(self, name):
        self.name = name
        self.verts = []
        self.faces = []
        self.face_mat = []
        self.mat_names = []

    def mat_idx(self, mat):
        """返回材质在 mat_names 中的下标。

        只有本 BatchMesh 登记过的材质才会拿到下标, 所以同一个 BatchMesh 内
        下标即最终 material_index —— to_object() 里 mat_lookup 必须覆盖
        mat_names 全集(缺一个就抛错, 不会静默错位)。
        """
        n = mat.name if hasattr(mat, 'name') else str(mat)
        if n not in self.mat_names:
            self.mat_names.append(n)
        return self.mat_names.index(n)

    def add_prism(self, pts2d, z0, z1, mat):
        """多边形挤出"""
        mi = self.mat_idx(mat)
        base = len(self.verts)
        n = len(pts2d)
        for x, y in pts2d:
            self.verts.append((x, y, z0))
        for x, y in pts2d:
            self.verts.append((x, y, z1))
        self.faces.append([base + i for i in range(n - 1, -1, -1)])
        self.face_mat.append(mi)
        self.faces.append([base + n + i for i in range(n)])
        self.face_mat.append(mi)
        for i in range(n):
            j = (i + 1) % n
            self.faces.append([base + i, base + j, base + n + j, base + n + i])
            self.face_mat.append(mi)

    def add_box(self, x0, y0, x1, y1, z0, z1, mat):
        self.add_prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, mat)

    # ---------------- 阶段5 追加: 逐顶点高程的曲面构件 ----------------
    # (场地/跑道/标线需要贴合地形, 不能只用水平 z0/z1 的棱柱)

    def _push_tri_fan_face(self, idx, mat):
        """按 XY 投影自动定向(法线朝上)后写入面"""
        n = len(idx)
        s = 0.0
        for k in range(n):
            ax, ay = self.verts[idx[k]][0], self.verts[idx[k]][1]
            bx, by = self.verts[idx[(k + 1) % n]][0], self.verts[idx[(k + 1) % n]][1]
            s += ax * by - bx * ay
        if s < 0:
            idx = list(reversed(idx))
        self.faces.append(idx)
        self.face_mat.append(self.mat_idx(mat))

    def add_ngon(self, pts2d, zs, mat):
        """多边形面; 以质心扇形三角化(凸/星形多边形均稳, 且能跟随地形起翘)"""
        n = len(pts2d)
        if n < 3:
            return
        base = len(self.verts)
        ccx = sum(p[0] for p in pts2d) / n
        ccy = sum(p[1] for p in pts2d) / n
        cz = sum(zs) / n
        self.verts.append((ccx, ccy, cz))
        for (x, y), z in zip(pts2d, zs):
            self.verts.append((x, y, z))
        for i in range(n):
            self._push_tri_fan_face([base, base + 1 + i, base + 1 + (i + 1) % n], mat)

    def add_band(self, loop_a, loop_b, za, zb, mat, closed=True):
        """两条等长折线之间的四边形条带(逐顶点高程); 自动朝上定向"""
        n = len(loop_a)
        base = len(self.verts)
        for (x, y), z in zip(loop_a, za):
            self.verts.append((x, y, z))
        for (x, y), z in zip(loop_b, zb):
            self.verts.append((x, y, z))
        m = n if closed else n - 1
        for i in range(m):
            j = (i + 1) % n
            self._push_tri_fan_face(
                [base + i, base + j, base + n + j, base + n + i], mat)

    def add_wall(self, loop, zb, zt, mat, closed=True):
        """沿折线生成竖直墙面; 自动取逆时针使法线朝外"""
        n = len(loop)
        s = 0.0
        for k in range(n):
            ax, ay = loop[k]
            bx, by = loop[(k + 1) % n]
            s += ax * by - bx * ay
        if s < 0:
            loop = list(reversed(loop))
            zb = list(reversed(zb))
            zt = list(reversed(zt))
        base = len(self.verts)
        for (x, y), z in zip(loop, zb):
            self.verts.append((x, y, z))
        for (x, y), z in zip(loop, zt):
            self.verts.append((x, y, z))
        m = n if closed else n - 1
        for i in range(m):
            j = (i + 1) % n
            self.faces.append([base + i, base + j, base + n + j, base + n + i])
            self.face_mat.append(self.mat_idx(mat))

    def add_blob(self, cx, cy, cz, rx, ry, rz, mat, rot=0.0, sub=0):
        """椭球团(正二十面体, 法线朝外) —— 树冠等有机团块。

        sub=0: 12 顶点 / 20 三角面(侧团); sub=1: 各边中点归一化细分 → 42 顶点 / 80 面
        (2026-12-20 第十九轮: 主树冠用 sub=1, 轮廓不再是 20 面晶体棱角)。
        """
        t = (1.0 + math.sqrt(5.0)) / 2.0
        inv = 1.0 / math.sqrt(1.0 + t * t)
        base = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0),
                (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
                (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
        base = [(vx * inv, vy * inv, vz * inv) for vx, vy, vz in base]
        tris = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
                (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
                (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
                (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
        if sub >= 1:
            _cache = {}

            def _mid(ia, ib):
                key = (ia, ib) if ia < ib else (ib, ia)
                if key not in _cache:
                    ax_, ay_, az_ = base[ia]
                    bx_, by_, bz_ = base[ib]
                    mx = (ax_ + bx_) * 0.5
                    my = (ay_ + by_) * 0.5
                    mz = (az_ + bz_) * 0.5
                    ln = math.sqrt(mx * mx + my * my + mz * mz) or 1.0
                    base.append((mx / ln, my / ln, mz / ln))
                    _cache[key] = len(base) - 1
                return _cache[key]

            _nt = []
            for a, b, c in tris:
                ab, bc, ca = _mid(a, b), _mid(b, c), _mid(c, a)
                _nt.extend(((a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)))
            tris = _nt
        ca, sa = math.cos(rot), math.sin(rot)
        base_i = len(self.verts)
        for vx, vy, vz in base:
            X = (vx * ca - vy * sa) * rx
            Y = (vx * sa + vy * ca) * ry
            self.verts.append((cx + X, cy + Y, cz + vz * rz))
        mi = self.mat_idx(mat)
        for a, b, c in tris:
            # 法线朝外校验: (b-a)x(c-a) 与 面心同向
            p0, p1, p2 = base[a], base[b], base[c]
            ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            if nx * (p0[0] + p1[0] + p2[0]) + ny * (p0[1] + p1[1] + p2[1]) + nz * (p0[2] + p1[2] + p2[2]) < 0:
                b, c = c, b
            self.faces.append([base_i + a, base_i + b, base_i + c])
            self.face_mat.append(mi)

    def to_object(self, col, mat_lookup):
        """mat_lookup: name->Material

        注意: mat_idx() 返回的是材质名在 mat_names 中的**下标**, 不是最终
        material_index(还要减掉没进 mat_lookup 的槽位), 所以这里统一按
        材质名反查, 而不是直接用 face_mat 里的值当下标。
        """
        if not self.faces:
            return None
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.verts, [], self.faces)
        mesh.validate()
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        col.objects.link(obj)
        # name -> material_index 映射; 缺材质一律显式报错, 避免静默错位
        slot_of = {}
        for n in self.mat_names:
            if n in mat_lookup:
                slot_of[n] = len(obj.data.materials)
                obj.data.materials.append(mat_lookup[n])
            else:
                raise RuntimeError(
                    'BatchMesh %s: 材质名 %r 不在 mat_lookup 中, 拒绝继续(会错位)'
                    % (self.name, n))
        for p, mi in zip(mesh.polygons, self.face_mat):
            p.material_index = mi
        return obj
