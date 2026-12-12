# 尚德园 3 — Blender 体量（单位：米）
#
# 校园坐标：+X 东，+Z 南，+Y 上。Blender 是 Z 轴朝上，导出 glTF（Y 轴朝上）时
#   glTF X = Blender X，glTF Y = Blender Z，glTF Z = -Blender Y。
# 因此这里把校园 (x, y上, z南) 写成 Blender (x, -z, y)。
#
# 轮廓仍是 OSM way 978955559，网格放在这条轮廓上，不移动折线。
# 洞口宽高、外廊出挑、柱距、浅拱矢高都是按 2026-12-07 地面照片估的，不是图纸。
# 北侧、西端和屋顶表面照片里没有，按南立面和东端的做法简化，材料同一套。
# 竖牌贴图是「尚德园 3」，不是「尚德园区」。

import math
import os
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(ROOT, "textures")
BLEND = os.path.join(ROOT, "shangde3.blend")
GLB = os.path.join(ROOT, "shangde3.glb")

# OSM 978955559 四角（校园 x 东, z 南），顺序与 campus.json 一致。
SW = (-305.02, 161.64)
NW = (-302.83, 136.33)
NE = (-237.36, 141.97)
SE = (-239.54, 167.29)


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


WEST = ((NW[0] + SW[0]) * 0.5, (NW[1] + SW[1]) * 0.5)
EAST = ((NE[0] + SE[0]) * 0.5, (NE[1] + SE[1]) * 0.5)
CX = (WEST[0] + EAST[0]) * 0.5
CZ = (WEST[1] + EAST[1]) * 0.5
ELX = EAST[0] - WEST[0]
ELZ = EAST[1] - WEST[1]
LENGTH = math.hypot(ELX, ELZ)
LX = ELX / LENGTH
LZ = ELZ / LENGTH


def line_dist(p, a, b):
    abx, abz = b[0] - a[0], b[1] - a[1]
    lab = math.hypot(abx, abz)
    return abs((p[0] - a[0]) * abz - (p[1] - a[1]) * abx) / lab


WIDTH = (line_dist(SW, NW, NE) + line_dist(SE, NW, NE)) * 0.5
HALFL = LENGTH * 0.5
HALFW = WIDTH * 0.5

# 照片估测，不是图纸。
END_D = 11.0
BRICK_TOP = 3.50
GALLERY1 = 3.48
GALLERY2 = 6.68
SOFFIT = 9.88
HOLE_SILL = 12.02
HOLE_HEAD = 17.28
BOX_TOP = 19.40
WING_MID = 13.05
WING_TOP = 16.42
ROOF_RISE = 2.05
VOID_DEPTH = 8.6
FRONT_T = 0.52

BMS = {}


def bm(name):
    if name not in BMS:
        BMS[name] = bmesh.new()
    return BMS[name]


def P(u, v, w):
    """局部坐标 → Blender。u 东为正（中心为 0），v 南为正，w 上。"""
    campus_x = CX + u * LX + v * (-LZ)
    campus_z = CZ + u * LZ + v * LX
    return (campus_x, -campus_z, w)


def to_uvw(bx, by, bz):
    dx = bx - CX
    dz = -by - CZ
    u = dx * LX + dz * LZ
    v = dx * (-LZ) + dz * LX
    return u, v, bz


def n_to_uvw(nx, ny, nz):
    dx, dz = nx, -ny
    u = dx * LX + dz * LZ
    v = dx * (-LZ) + dz * LX
    return u, v, nz


def place(name, u, v, w, su, sv, sw):
    if su < 0.012 or sv < 0.012 or sw < 0.012:
        return
    mesh = bm(name)
    res = bmesh.ops.create_cube(mesh, size=1.0)
    for vt in res["verts"]:
        x, y, z = vt.co
        if abs(x) > 2 or abs(y) > 2 or abs(z) > 2:
            continue
        # 立方体局部 +Y 指向北（-v），这样行列式为正，法线朝外。
        lu = u + x * su
        lv = v - y * sv
        lw = w + z * sw
        vt.co = Vector(P(lu, lv, lw))


def add_prism(name, poly, w0, w1):
    mesh = bm(name)
    bot = [mesh.verts.new(P(u, v, w0)) for u, v in poly]
    top = [mesh.verts.new(P(u, v, w1)) for u, v in poly]
    n = len(poly)
    faces = [mesh.faces.new(top), mesh.faces.new(list(reversed(bot)))]
    for i in range(n):
        j = (i + 1) % n
        faces.append(mesh.faces.new((bot[i], bot[j], top[j], top[i])))
    mesh.normal_update()
    if faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)
        mesh.normal_update()


def apply_uv(mesh, tile):
    uv_layer = mesh.loops.layers.uv.get("UVMap") or mesh.loops.layers.uv.new("UVMap")
    mesh.normal_update()
    for face in mesh.faces:
        nu, nv, nw = n_to_uvw(face.normal.x, face.normal.y, face.normal.z)
        au, av, aw = abs(nu), abs(nv), abs(nw)
        for loop in face.loops:
            u, v, w = to_uvw(loop.vert.co.x, loop.vert.co.y, loop.vert.co.z)
            if au >= av and au >= aw:
                loop[uv_layer].uv = (v / tile, w / tile)
            elif av >= au and av >= aw:
                loop[uv_layer].uv = (u / tile, w / tile)
            else:
                loop[uv_layer].uv = (u / tile, v / tile)


def complement(z0, z1, holes):
    bands = []
    cursor = z0
    for a, b in sorted(holes):
        a = max(a, z0)
        b = min(b, z1)
        if a - cursor > 0.04:
            bands.append((cursor, a))
        cursor = max(cursor, b)
    if z1 - cursor > 0.04:
        bands.append((cursor, z1))
    return bands


def bay_grid(u0, u1, win):
    origin = -HALFL + 0.45
    step = 3.28
    holes = []
    i = 0
    while True:
        c = origin + (i + 0.5) * step
        if c > u1:
            break
        if c - win / 2 > u0 + 0.08 and c + win / 2 < u1 - 0.08:
            holes.append((c - win / 2, c + win / 2))
        i += 1
        if i > 40:
            break
    solids = []
    cursor = u0
    for a, b in holes:
        if a - cursor > 0.04:
            solids.append((cursor, a))
        cursor = b
    if u1 - cursor > 0.04:
        solids.append((cursor, u1))
    return solids, holes


def add_window_u(u0, u1, w0, w1, v_outer, inward):
    if u1 - u0 < 0.25 or w1 - w0 < 0.25:
        return
    depth = 0.26
    uc = (u0 + u1) * 0.5
    wc = (w0 + w1) * 0.5
    uw = (u1 - u0) - 0.08
    wh = (w1 - w0) - 0.08
    gv = v_outer + inward * depth
    place("glass", uc, gv, wc, max(uw, 0.08), 0.02, max(wh, 0.08))
    ft = 0.09
    fv = v_outer + inward * (depth - 0.04)
    place("wframe", u0 + ft * 0.5, fv, wc, ft, 0.05, w1 - w0)
    place("wframe", u1 - ft * 0.5, fv, wc, ft, 0.05, w1 - w0)
    place("wframe", uc, fv, w1 - ft * 0.5, u1 - u0, 0.05, ft)
    place("wframe", uc, fv, w0 + ft * 0.5, u1 - u0, 0.05, ft)
    if uw > 0.7:
        place("wframe", uc, fv, wc, 0.045, 0.04, max(wh, 0.08))
    if wh > 0.65:
        place("wframe", uc, fv, wc, max(uw, 0.08), 0.04, 0.045)
    rv0 = v_outer + inward * 0.02
    rc = (rv0 + gv) * 0.5
    rt = abs(gv - rv0)
    jt = 0.06
    place("concrete", u0 + jt * 0.5, rc, wc, jt, rt, w1 - w0)
    place("concrete", u1 - jt * 0.5, rc, wc, jt, rt, w1 - w0)
    place("concrete", uc, rc, w1 - jt * 0.5, max(u1 - u0 - 0.02, 0.05), rt, jt)
    place("concrete", uc, rc, w0 + jt * 0.5, max(u1 - u0 - 0.02, 0.05), rt, jt)


def add_window_v(v0, v1, w0, w1, u_outer, inward):
    if v1 - v0 < 0.25 or w1 - w0 < 0.25:
        return
    depth = 0.26
    vc = (v0 + v1) * 0.5
    wc = (w0 + w1) * 0.5
    vw = (v1 - v0) - 0.08
    wh = (w1 - w0) - 0.08
    gu = u_outer + inward * depth
    place("glass", gu, vc, wc, 0.02, max(vw, 0.08), max(wh, 0.08))
    ft = 0.09
    fu = u_outer + inward * (depth - 0.04)
    place("wframe", fu, v0 + ft * 0.5, wc, 0.05, ft, w1 - w0)
    place("wframe", fu, v1 - ft * 0.5, wc, 0.05, ft, w1 - w0)
    place("wframe", fu, vc, w1 - ft * 0.5, 0.05, v1 - v0, ft)
    place("wframe", fu, vc, w0 + ft * 0.5, 0.05, v1 - v0, ft)
    if vw > 0.7:
        place("wframe", fu, vc, wc, 0.04, 0.045, max(wh, 0.08))
    if wh > 0.65:
        place("wframe", fu, vc, wc, 0.04, max(vw, 0.08), 0.045)


def wall_u(mat, u0, u1, v_outer, inward, thick, z0, z1, hole_zs, win):
    solids, holes = bay_grid(u0, u1, win)
    vc = v_outer + inward * thick * 0.5
    for a, b in solids:
        place(mat, (a + b) * 0.5, vc, (z0 + z1) * 0.5, b - a, thick, z1 - z0)
    bands = complement(z0, z1, hole_zs)
    for a, b in holes:
        for za, zb in bands:
            place(mat, (a + b) * 0.5, vc, (za + zb) * 0.5, b - a, thick, zb - za)
        for wa, wb in hole_zs:
            add_window_u(a, b, wa, wb, v_outer, inward)


def wall_v(mat, v0, v1, u_outer, inward, thick, z0, z1, hole_zs, win):
    """短边：窗洞沿 v。bay 单独算，不跟长边共用。"""
    span = v1 - v0
    n = max(1, int(round(span / 4.4)))
    step = span / n
    holes = []
    for i in range(n):
        c = v0 + (i + 0.5) * step
        if win < step - 0.2:
            holes.append((c - win * 0.5, c + win * 0.5))
    solids = []
    cursor = v0
    for a, b in holes:
        if a - cursor > 0.04:
            solids.append((cursor, a))
        cursor = b
    if v1 - cursor > 0.04:
        solids.append((cursor, v1))
    uc = u_outer + inward * thick * 0.5
    for a, b in solids:
        place(mat, uc, (a + b) * 0.5, (z0 + z1) * 0.5, thick, b - a, z1 - z0)
    bands = complement(z0, z1, hole_zs)
    for a, b in holes:
        for za, zb in bands:
            place(mat, uc, (a + b) * 0.5, (za + zb) * 0.5, thick, b - a, zb - za)
        for wa, wb in hole_zs:
            add_window_v(a, b, wa, wb, u_outer, inward)


def rail_v(u, v0, v1, w):
    place("metal", u, (v0 + v1) * 0.5, w, 0.038, abs(v1 - v0), 0.028)


def rail_u(v, u0, u1, w):
    place("metal", (u0 + u1) * 0.5, v, w, abs(u1 - u0), 0.038, 0.028)


def posts_v(u, v0, v1, w0, w1, step=1.38):
    n = max(2, int(abs(v1 - v0) / step) + 1)
    for i in range(n):
        v = v0 + (v1 - v0) * i / (n - 1)
        place("metal", u, v, (w0 + w1) * 0.5, 0.048, 0.048, w1 - w0)


def posts_u(v, u0, u1, w0, w1, step=1.38):
    n = max(2, int(abs(u1 - u0) / step) + 1)
    for i in range(n):
        u = u0 + (u1 - u0) * i / (n - 1)
        place("metal", u, v, (w0 + w1) * 0.5, 0.048, 0.048, w1 - w0)


def gallery_rails(top, u_out, v_out, u_west, v_north):
    hs = (0.40, 0.76, 1.06)
    for h in hs:
        rail_v(u_out - 0.02, v_north + 0.08, v_out - 0.02, top + h)
        rail_u(v_out - 0.02, u_west + 0.08, u_out - 0.15, top + h)
    posts_v(u_out - 0.02, v_north + 0.08, v_out - 0.02, top, top + 1.14)
    posts_u(v_out - 0.02, u_west + 0.08, u_out - 0.7, top, top + 1.14)


def add_roof(u0, u1, v0, v1, spring, rise, thick=0.2, nu=32, nv=6):
    mesh = bm("roof")

    def hh(i):
        t = i / nu
        return spring + rise * math.sin(math.pi * t)

    top = []
    bot = []
    for i in range(nu + 1):
        u = u0 + (u1 - u0) * (i / nu)
        h = hh(i)
        row_t = []
        row_b = []
        for j in range(nv + 1):
            v = v0 + (v1 - v0) * (j / nv)
            row_t.append(mesh.verts.new(P(u, v, h)))
            row_b.append(mesh.verts.new(P(u, v, h - thick)))
        top.append(row_t)
        bot.append(row_b)
    faces = []
    for i in range(nu):
        for j in range(nv):
            faces.append(mesh.faces.new((top[i][j], top[i + 1][j], top[i + 1][j + 1], top[i][j + 1])))
            faces.append(mesh.faces.new((bot[i][j], bot[i][j + 1], bot[i + 1][j + 1], bot[i + 1][j])))
        faces.append(mesh.faces.new((bot[i][0], top[i][0], top[i + 1][0], bot[i + 1][0])))
        faces.append(mesh.faces.new((top[i][nv], bot[i][nv], bot[i + 1][nv], top[i + 1][nv])))
    for j in range(nv):
        faces.append(mesh.faces.new((top[0][j], bot[0][j], bot[0][j + 1], top[0][j + 1])))
        faces.append(mesh.faces.new((bot[nu][j], top[nu][j], top[nu][j + 1], bot[nu][j + 1])))
    mesh.normal_update()
    # 顶面应朝上。抽样第一片。
    if faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def image_mat(name, filename, rough, metal, plaque=False, tint=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(os.path.join(TEX, filename))
    img.colorspace_settings.name = "sRGB"
    tex.image = img
    tex.interpolation = "Linear" if plaque else "Smart"
    color_out = tex.outputs["Color"]
    if tint:
        mix = nt.nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs["Fac"].default_value = 1.0
        mix.inputs["Color2"].default_value = (tint[0], tint[1], tint[2], 1)
        nt.links.new(tex.outputs["Color"], mix.inputs["Color1"])
        color_out = mix.outputs["Color"]
    nt.links.new(color_out, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    if "Metallic" in bsdf.inputs:
        bsdf.inputs["Metallic"].default_value = metal
    return mat


def color_mat(name, rgb, rough, metal):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1)
    bsdf.inputs["Roughness"].default_value = rough
    if "Metallic" in bsdf.inputs:
        bsdf.inputs["Metallic"].default_value = metal
    return mat


def finish_mesh(name, material, tile):
    mesh = BMS.get(name)
    if mesh is None or not mesh.faces:
        return None
    if name != "plaque":
        apply_uv(mesh, tile)
    me = bpy.data.meshes.new(name)
    mesh.to_mesh(me)
    mesh.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(material)
    for poly in me.polygons:
        poly.use_smooth = False
    return ob


def add_vault_soffit(u0, u1, v0, v1, spring, rise, nu=28, nv=5):
    """拱底浅色板，贴在屋面板下面，避免和深色光伏面叠在一起。"""
    mesh = bm("soffit")
    grid = []
    for i in range(nu + 1):
        t = i / nu
        u = u0 + (u1 - u0) * t
        h = spring + rise * math.sin(math.pi * t) - 0.36
        row = []
        for j in range(nv + 1):
            v = v0 + (v1 - v0) * (j / nv)
            row.append(mesh.verts.new(P(u, v, h)))
        grid.append(row)
    for i in range(nu):
        for j in range(nv):
            mesh.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]))


def add_eave_fascia(u0, u1, v_e, spring, rise, nu=28):
    """南檐一条浅色封边。北檐没拍到，不加同样的封边。"""
    mesh = bm("soffit")
    drop = 0.92
    tkn = 0.22
    rows = []
    for i in range(nu + 1):
        t = i / nu
        u = u0 + (u1 - u0) * t
        h = spring + rise * math.sin(math.pi * t)
        rows.append((
            mesh.verts.new(P(u, v_e, h)),
            mesh.verts.new(P(u, v_e + tkn, h)),
            mesh.verts.new(P(u, v_e + tkn, h - drop)),
            mesh.verts.new(P(u, v_e, h - drop)),
        ))
    for i in range(nu):
        a = rows[i]
        b = rows[i + 1]
        mesh.faces.new((a[0], b[0], b[1], a[1]))
        mesh.faces.new((a[1], b[1], b[2], a[2]))
        mesh.faces.new((a[2], b[2], b[3], a[3]))
        mesh.faces.new((a[3], b[3], b[0], a[0]))


def plaque_uv(mesh, v0, v1, w0, w1):
    uv_layer = mesh.loops.layers.uv.new("UVMap")
    mesh.normal_update()
    for face in mesh.faces:
        nu, nv, nw = n_to_uvw(face.normal.x, face.normal.y, face.normal.z)
        for loop in face.loops:
            u, v, w = to_uvw(loop.vert.co.x, loop.vert.co.y, loop.vert.co.z)
            if nu > 0.45:
                # 从东边看，画面左侧是南（+v），上方是 +w。尚在贴图顶部。
                uvx = (v1 - v) / (v1 - v0)
                uvy = (w - w0) / (w1 - w0)
                loop[uv_layer].uv = (uvx, uvy)
            else:
                loop[uv_layer].uv = (0.5, 0.02)


def ensure_outward(ob):
    mesh = bmesh.new()
    mesh.from_mesh(ob.data)
    mesh.normal_update()
    best = None
    for face in mesh.faces:
        c = face.calc_center_median()
        u, v, w = to_uvw(c.x, c.y, c.z)
        nu, nv, nw = n_to_uvw(face.normal.x, face.normal.y, face.normal.z)
        if best is None or u > best[0]:
            best = (u, nu)
    if best and best[1] < -0.25:
        bmesh.ops.reverse_faces(mesh, faces=list(mesh.faces))
        mesh.to_mesh(ob.data)
        print("flipped normals", ob.name, "east-face nu", round(best[1], 3))
    else:
        print("normals", ob.name, "east nu", None if not best else round(best[1], 3))
    mesh.free()


def build():
    u_end = HALFL - END_D
    print(f"L={LENGTH:.2f} W={WIDTH:.2f} center=({CX:.2f},{CZ:.2f}) heading lx={LX:.4f} lz={LZ:.4f}")

    # 长边。南立面有顶层退台；北立面没拍到，不开退台，窗节奏与南侧相同。
    upper_holes = [(4.02, 6.12), (7.15, 9.22), (10.32, 12.48)]
    brick_holes = [(0.92, 2.42)]
    wall_u("brick", -HALFL + 0.15, HALFL - 0.15, HALFW, -1, 0.42, 0.0, BRICK_TOP, brick_holes, 1.18)
    wall_u("brick", -HALFL + 0.15, HALFL - 0.15, -HALFW, 1, 0.42, 0.0, BRICK_TOP, brick_holes, 1.18)
    wall_u("concrete", -HALFL + 0.2, u_end, HALFW, -1, 0.40, BRICK_TOP, WING_MID, upper_holes, 1.76)
    wall_u(
        "concrete",
        -HALFL + 0.2,
        u_end - 0.15,
        HALFW - 1.45,
        -1,
        0.38,
        WING_MID,
        WING_TOP,
        [(13.62, 15.72)],
        1.62,
    )
    wall_u(
        "concrete",
        -HALFL + 0.2,
        u_end,
        -HALFW,
        1,
        0.40,
        BRICK_TOP,
        WING_TOP - 0.05,
        upper_holes + [(13.55, 15.62)],
        1.70,
    )
    # 西端没拍到，按长边的窗洞节奏收一头。
    wall_v(
        "brick",
        -HALFW + 0.3,
        HALFW - 0.3,
        -HALFL,
        1,
        0.42,
        0.0,
        BRICK_TOP,
        brick_holes,
        1.15,
    )
    wall_v(
        "concrete",
        -HALFW + 0.35,
        HALFW - 0.35,
        -HALFL,
        1,
        0.40,
        BRICK_TOP,
        WING_TOP - 0.08,
        upper_holes + [(13.55, 15.55)],
        1.45,
    )

    # 东端上部盒体的南、北侧面是灰分格，不是长边那种窗墙。
    place(
        "tile",
        (u_end + HALFL) * 0.5,
        HALFW - 0.20,
        (SOFFIT + BOX_TOP) * 0.5,
        HALFL - u_end,
        0.42,
        BOX_TOP - SOFFIT,
    )
    place(
        "tile",
        (u_end + HALFL) * 0.5,
        -HALFW + 0.20,
        (SOFFIT + BOX_TOP) * 0.5,
        HALFL - u_end,
        0.42,
        BOX_TOP - SOFFIT,
    )
    # 盒体西侧只露出屋顶以上的一段，以下在翼楼里面。
    place(
        "tile",
        u_end + 0.16,
        0,
        (WING_TOP + BOX_TOP) * 0.5 - 0.05,
        0.36,
        WIDTH - 0.5,
        BOX_TOP - WING_TOP + 0.15,
    )
    # 上层底板，外廊的天花。
    place(
        "concrete",
        (u_end + HALFL) * 0.5 + 0.15,
        0,
        SOFFIT - 0.11,
        (HALFL - u_end) + 0.55,
        WIDTH + 0.12,
        0.22,
    )

    # 东立面：两条通长带子 + 三根壁垛，中间两个洞是空的。
    south_pier = 3.85
    hole_w = 6.55
    center_w = 2.55
    v = HALFW
    south_pier_v = (v - south_pier, v)
    v -= south_pier
    south_hole = (v - hole_w, v)
    v -= hole_w
    center_pier = (v - center_w, v)
    v -= center_w
    north_hole = (v - hole_w, v)
    v -= hole_w
    north_pier = (-HALFW, v)
    print("east piers/holes S→N", south_pier_v, south_hole, center_pier, north_hole, north_pier)

    def front_band(w0, w1):
        place("tile", HALFL - FRONT_T * 0.5, 0, (w0 + w1) * 0.5, FRONT_T, WIDTH, w1 - w0)

    def front_pier(vv):
        place(
            "tile",
            HALFL - FRONT_T * 0.5,
            (vv[0] + vv[1]) * 0.5,
            (HOLE_SILL + HOLE_HEAD) * 0.5,
            FRONT_T,
            vv[1] - vv[0],
            HOLE_HEAD - HOLE_SILL,
        )

    front_band(SOFFIT, HOLE_SILL)
    front_band(HOLE_HEAD, BOX_TOP)
    front_pier(south_pier_v)
    front_pier(center_pier)
    front_pier(north_pier)

    def east_courses(v0, v1, w0, w1):
        span = v1 - v0
        if span < 0.35 or w1 - w0 < 0.6:
            return
        y = w0 + 0.95
        while y < w1 - 0.2:
            place("joint", HALFL + 0.02, (v0 + v1) * 0.5, y, 0.03, span - 0.06, 0.028)
            y += 1.08

    east_courses(-HALFW + 0.15, HALFW - 0.15, SOFFIT, HOLE_SILL)
    east_courses(-HALFW + 0.15, HALFW - 0.15, HOLE_HEAD, BOX_TOP)
    for vv in (south_pier_v, center_pier, north_pier):
        east_courses(vv[0] + 0.04, vv[1] - 0.04, HOLE_SILL, HOLE_HEAD)

    u_inner = HALFL - FRONT_T
    u_back = HALFL - VOID_DEPTH
    for hole in (south_hole, north_hole):
        hv0, hv1 = hole
        # 深色凹口，里面是栏杆，不要在洞口加白色十字窗格。
        # 侧壁，能看见分格和进深
        place("tile", (u_back + u_inner) * 0.5, hv0 + 0.08, (HOLE_SILL + HOLE_HEAD) * 0.5, u_inner - u_back, 0.16, HOLE_HEAD - HOLE_SILL)
        place("tile", (u_back + u_inner) * 0.5, hv1 - 0.08, (HOLE_SILL + HOLE_HEAD) * 0.5, u_inner - u_back, 0.16, HOLE_HEAD - HOLE_SILL)
        # 洞底
        place("concrete", (u_back + u_inner) * 0.5, (hv0 + hv1) * 0.5, HOLE_SILL - 0.08, u_inner - u_back, hv1 - hv0, 0.16)
        # 前部天花接在门梁后面，不跟门梁底面叠在一起。后部敞开。
        soffit_u0 = u_inner - 2.35
        soffit_u1 = u_inner - 0.04
        place(
            "concrete",
            (soffit_u0 + soffit_u1) * 0.5,
            (hv0 + hv1) * 0.5,
            HOLE_HEAD + 0.08,
            soffit_u1 - soffit_u0,
            hv1 - hv0 - 0.2,
            0.16,
        )
        # 后部矮墙
        place("concrete", u_back + 0.1, (hv0 + hv1) * 0.5, HOLE_SILL + 0.55, 0.18, hv1 - hv0, 1.10)
        for h in (0.42, 0.78, 1.06):
            rail_v(u_inner - 0.9, hv0 + 0.25, hv1 - 0.25, HOLE_SILL + h)
            rail_v(u_back + 0.28, hv0 + 0.2, hv1 - 0.2, HOLE_SILL + h)
        posts_v(u_inner - 0.9, hv0 + 0.3, hv1 - 0.3, HOLE_SILL, HOLE_SILL + 1.12, step=1.6)

    # 盒体屋顶避开两个洞，洞上方留空。
    roof_w0, roof_w1 = BOX_TOP - 0.22, BOX_TOP
    place("roof", (u_end + u_back) * 0.5, 0, (roof_w0 + roof_w1) * 0.5, u_back - u_end + 0.3, WIDTH + 0.35, roof_w1 - roof_w0)
    for vv in (south_pier_v, center_pier, north_pier):
        place(
            "roof",
            (u_back + HALFL) * 0.5 + 0.06,
            (vv[0] + vv[1]) * 0.5,
            (roof_w0 + roof_w1) * 0.5,
            HALFL - u_back + 0.18,
            (vv[1] - vv[0]) + 0.04,
            roof_w1 - roof_w0,
        )

    # 竖牌在东立面北侧壁垛上（面朝东端时的右侧）。
    pv0, pv1 = north_pier
    pv = (pv0 + pv1) * 0.5
    psv, psw = 1.38, 5.25
    pw = (HOLE_SILL + HOLE_HEAD) * 0.5 + 0.15
    place("plaque", HALFL + 0.045, pv, pw, 0.07, psv, psw)

    # 两层外廊。东立面通长。南侧柱廊按照片 03 向西延续：柱子沿南立面退进画面，
    # 不是只包住东端。西端没收进照片，柱廊停在西端约 7.5 m 之前，收头是估测。
    u_out = HALFL + 1.86
    v_out = HALFW + 1.86
    u_west = -HALFL + 7.5
    v_north = -HALFW + 0.75
    u_in = HALFL - 0.04
    v_in = HALFW - 0.04
    east_deck = [
        (u_in, v_north),
        (u_out, v_north),
        (u_out, v_out),
        (u_in, v_out),
    ]
    south_deck = [
        (u_in, v_in),
        (u_in, v_out),
        (u_west, v_out),
        (u_west, v_in),
    ]
    # 北侧和西端外廊按南侧出挑估。栏杆落在板上，不悬空。东端两个凹口不加窗格。
    v_nout = -HALFW - 1.86
    u_wout = -HALFL - 1.7
    north_deck = [
        (u_west, -HALFW + 0.04),
        (u_in, -HALFW + 0.04),
        (u_in, v_nout),
        (u_west, v_nout),
    ]
    west_deck = [
        (u_wout, -HALFW + 0.6),
        (-HALFL + 0.04, -HALFW + 0.6),
        (-HALFL + 0.04, HALFW - 0.6),
        (u_wout, HALFW - 0.6),
    ]
    for top in (GALLERY1, GALLERY2):
        add_prism("concrete", east_deck, top - 0.20, top)
        add_prism("concrete", south_deck, top - 0.20, top)
        add_prism("concrete", north_deck, top - 0.20, top)
        add_prism("concrete", west_deck, top - 0.20, top)
        gallery_rails(top, u_out, v_out, u_west, v_north)
        for h in (0.40, 0.76, 1.06):
            rail_u(v_nout + 0.02, u_west + 0.15, u_in - 0.4, top + h)
            rail_v(u_wout + 0.02, -HALFW + 0.8, HALFW - 0.8, top + h)
        posts_u(v_nout + 0.02, u_west + 0.2, u_in - 0.6, top, top + 1.14)
        posts_v(u_wout + 0.02, -HALFW + 0.9, HALFW - 0.9, top, top + 1.14)

    # 南立面竖向壁柱。照片 03 里窗洞是嵌在凸出的壁柱之间，不是平墙上挖洞。间距跟着开间，没有逐根量。
    pier_u = -HALFL + 0.45
    while pier_u < u_end - 0.4:
        place(
            "concrete",
            pier_u,
            HALFW + 0.14,
            (BRICK_TOP + WING_MID) * 0.5,
            0.46,
            0.32,
            WING_MID - BRICK_TOP - 0.15,
        )
        pier_u += 3.28
    # 北立面和西端没有照片。壁柱间距按南立面约 3.28 米估，不改东端洞口。
    pier_u = -HALFL + 0.45
    while pier_u < u_end - 0.4:
        place(
            "concrete",
            pier_u,
            -HALFW - 0.28,
            (BRICK_TOP + WING_TOP) * 0.5,
            0.42,
            0.5,
            WING_TOP - BRICK_TOP - 0.2,
        )
        pier_u += 3.28
    pier_v = -HALFW + 0.9
    while pier_v < HALFW - 0.7:
        place(
            "concrete",
            -HALFL - 0.28,
            pier_v,
            (BRICK_TOP + WING_TOP) * 0.5,
            0.5,
            0.42,
            WING_TOP - BRICK_TOP - 0.2,
        )
        pier_v += 3.4
    # 顶层退台的挑板和栏杆。北侧没拍到，不加同样的挑板。
    place(
        "concrete",
        (-HALFL + u_end) * 0.5,
        HALFW - 0.72,
        WING_MID + 0.08,
        u_end + HALFL - 0.6,
        1.55,
        0.16,
    )
    rail_u(HALFW - 0.15, -HALFL + 1.2, u_end - 0.5, WING_MID + 0.58)
    rail_u(HALFW - 0.15, -HALFL + 1.2, u_end - 0.5, WING_MID + 0.92)
    posts_u(HALFW - 0.15, -HALFL + 1.2, u_end - 0.5, WING_MID + 0.16, WING_MID + 1.05, step=2.6)
    place(
        "wframe",
        (-HALFL + u_end) * 0.5,
        HALFW + 0.08,
        BRICK_TOP + 0.09,
        u_end + HALFL - 0.5,
        0.14,
        0.16,
    )

    # 方柱，地面到上层底板。南侧柱距按照片 03 的节奏估，大约 5.1 m，不是测绘。
    for cv in (-0.64 * HALFW, -0.02 * HALFW, 0.52 * HALFW):
        place("concrete", HALFL + 1.22, cv, SOFFIT * 0.5, 0.68, 0.68, SOFFIT)
    u_col0 = u_west + 1.6
    u_col1 = u_in - 1.2
    n_col = max(2, int(round((u_col1 - u_col0) / 5.1)))
    for i in range(n_col + 1):
        cu = u_col0 + (u_col1 - u_col0) * i / n_col
        place("concrete", cu, HALFW + 1.18, SOFFIT * 0.5, 0.62, 0.62, SOFFIT)
        place("concrete", cu, -HALFW - 1.15, SOFFIT * 0.5, 0.62, 0.62, SOFFIT)
    for cv in (-0.55 * HALFW, 0.0, 0.55 * HALFW):
        place("concrete", -HALFL - 1.05, cv, SOFFIT * 0.5, 0.58, 0.58, SOFFIT)

    # 南侧砖墙外的室外机。照片 03 里沿墙有一排，台数和间距没有逐台清点。
    u_ac = u_west + 3.2
    while u_ac < HALFL - 6.0:
        place("equip", u_ac, HALFW + 0.55, 0.58, 1.35, 0.52, 0.88)
        place("frame", u_ac, HALFW + 0.84, 0.58, 1.15, 0.04, 0.62)
        u_ac += 4.8

    # 东端北侧在砖墙和盒体之间补一面墙。北侧没拍到，按南侧的分层估。
    place(
        "concrete",
        (u_end + HALFL) * 0.5,
        -HALFW + 0.20,
        (BRICK_TOP + SOFFIT) * 0.5,
        HALFL - u_end,
        0.40,
        SOFFIT - BRICK_TOP,
    )

    # 南侧外廊后面的退进墙（东端这一段），估测，避免外廊直接看穿翼楼。
    place("concrete", (u_end + HALFL - 0.8) * 0.5, HALFW - 1.55, (BRICK_TOP + SOFFIT) * 0.5, HALFL - 0.8 - u_end, 0.28, SOFFIT - BRICK_TOP)
    place("glass", (u_end + HALFL) * 0.5 - 1.2, HALFW - 1.38, 6.3, 1.4, 0.02, 2.1)
    place("glass", (u_end + HALFL) * 0.5 - 3.4, HALFW - 1.38, 6.3, 1.4, 0.02, 2.1)

    # 东端底层架空的后墙，进深约 7.5 m，估测。
    place("brick", HALFL - 7.5, 0, BRICK_TOP * 0.5, 0.32, WIDTH - 1.3, BRICK_TOP)
    place("concrete", HALFL - 7.5, 0, (BRICK_TOP + SOFFIT) * 0.5, 0.28, WIDTH - 1.3, SOFFIT - BRICK_TOP)

    # 白栅栏和设备箱在东端前方、偏南。
    fence_u = HALFL + 3.7
    fv0, fv1 = 0.3, 8.4
    n_pick = int((fv1 - fv0) / 0.16)
    for i in range(n_pick + 1):
        v = fv0 + (fv1 - fv0) * i / n_pick
        place("fence", fence_u, v, 0.58, 0.03, 0.03, 1.16)
        place("fence", fence_u, v, 1.18, 0.045, 0.045, 0.08)
    place("fence", fence_u, (fv0 + fv1) * 0.5, 0.28, 0.04, fv1 - fv0, 0.035)
    place("fence", fence_u, (fv0 + fv1) * 0.5, 0.95, 0.04, fv1 - fv0, 0.035)
    place("equip", HALFL + 2.55, 5.6, 0.62, 1.7, 0.72, 1.24)
    place("equip", HALFL + 2.7, 7.35, 0.78, 1.15, 0.62, 1.5)
    place("equip", HALFL + 2.4, 3.6, 0.48, 1.05, 0.48, 0.72)
    for i in range(8):
        vv = -HALFW * 0.82 + i * (WIDTH * 0.82 / 7)
        place("metal", HALFL + 0.05, vv, BOX_TOP + 0.28, 0.025, 0.025, 0.5)
    place("metal", HALFL + 0.05, 0, BOX_TOP + 0.52, 0.03, WIDTH * 0.86, 0.03)
    place("frame", HALFL + 2.55, 5.6, 0.95, 1.72, 0.05, 0.04)
    place("frame", HALFL + 2.55, 5.6, 0.55, 1.72, 0.05, 0.04)

    # 南檐退到主立面之后，顶层退台才看得见。北檐、矢高是估测。
    # 矢高从地面仰视的浅拱估，约 2.05 m，不是屋面测量。
    roof_u0, roof_u1 = -HALFL - 0.55, u_end + 0.05
    roof_v0, roof_v1 = -HALFW - 0.45, HALFW - 0.85
    add_roof(roof_u0, roof_u1, roof_v0, roof_v1, WING_TOP, ROOF_RISE)
    # 仰视能看见浅色拱底。北侧拱底没拍到，用同一片，标成估测。
    add_vault_soffit(roof_u0, roof_u1, roof_v0, roof_v1, WING_TOP, ROOF_RISE)
    add_eave_fascia(roof_u0, roof_u1, roof_v1, WING_TOP, ROOF_RISE)

    # 室内地面，避免从架空层底下看到穿模。
    place("concrete", 0, 0, 0.06, LENGTH - 0.4, WIDTH - 0.5, 0.1)

    # 竖牌 UV 要按字的方向，不能跟墙面一起平铺。
    plaque_uv(BMS["plaque"], pv - psv * 0.5, pv + psv * 0.5, pw - psw * 0.5, pw + psw * 0.5)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene["note"] = (
        "尚德园 3。洞口、出挑、南侧柱距、约 5 层、19.4 m 和拱高都是 2026-12-07 照片估测，不是图纸。"
        "南侧柱廊按照片 03。北侧和西端的壁柱、外廊按南侧节奏估，没有照片。东端两个凹口是深色栏杆，不加十字窗格。竖牌为尚德园 3。"
    )
    build()

    mats = {
        "tile": image_mat("tile", "tile.jpg", 0.78, 0.0),
        "brick": image_mat("brick", "brick.jpg", 0.92, 0.0, tint=(0.38, 0.36, 0.37)),
        "concrete": image_mat("concrete", "concrete.jpg", 0.84, 0.02),
        "roof": image_mat("roof", "roof.jpg", 0.7, 0.08),
        "glass": image_mat("glass", "glass.jpg", 0.14, 0.55),
        "metal": image_mat("metal", "metal.jpg", 0.32, 0.82),
        "plaque": image_mat("plaque", "plaque.png", 0.62, 0.0, plaque=True),
        "frame": color_mat("frame", (0.22, 0.24, 0.26), 0.42, 0.62),
        "wframe": color_mat("wframe", (0.91, 0.91, 0.88), 0.5, 0.04),
        "soffit": color_mat("soffit", (0.90, 0.90, 0.87), 0.84, 0.0),
        "fence": color_mat("fence", (0.90, 0.91, 0.90), 0.38, 0.15),
        "equip": color_mat("equip", (0.86, 0.87, 0.86), 0.48, 0.12),
        "joint": color_mat("joint", (0.28, 0.30, 0.32), 0.7, 0.0),
    }
    tiles = {
        "tile": 3.6,
        "brick": 1.65,
        "concrete": 2.4,
        "roof": 6.5,
        "glass": 1.4,
        "metal": 0.35,
        "frame": 1,
        "wframe": 1,
        "soffit": 1,
        "fence": 1,
        "equip": 1,
        "joint": 1,
        "plaque": 1,
    }
    objects = []
    for name, mat in mats.items():
        ob = finish_mesh(name, mat, tiles.get(name, 1))
        if ob:
            objects.append(ob)
            ensure_outward(ob)

    xs, ys, zs = [], [], []
    faces = 0
    for ob in objects:
        faces += len(ob.data.polygons)
        for vt in ob.data.vertices:
            x, y, z = ob.matrix_world @ vt.co
            xs.append(x)
            zs.append(-y)
            ys.append(z)
    print(
        f"CAMPUS BBOX x {min(xs):.2f}..{max(xs):.2f}  z {min(zs):.2f}..{max(zs):.2f}  y {min(ys):.2f}..{max(ys):.2f}  faces {faces}"
    )

    for img in bpy.data.images:
        try:
            img.pack()
        except RuntimeError as exc:
            print("pack skip", img.name, exc)

    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
    bpy.ops.export_scene.gltf(
        filepath=GLB,
        export_format="GLB",
        export_apply=True,
        export_yup=True,
        export_texcoords=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_jpeg_quality=88,
    )
    print("wrote", BLEND, os.path.getsize(BLEND))
    print("wrote", GLB, os.path.getsize(GLB))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
