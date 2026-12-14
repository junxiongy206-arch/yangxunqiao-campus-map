# 西北宿舍区 — Blender 体量（单位：米）
#
# 校园坐标：+X 东，+Z 南，+Y 上。Blender 是 Z 轴朝上。导出 glTF（Y 轴朝上）时
#   glTF X = Blender X，glTF Y = Blender Z，glTF Z = -Blender Y。
# 因此校园 (x 东, y 上, z 南) 写成 Blender (x, -z, y)。
# 进 Three.js 之后仍是 +X 东、+Y 上、+Z 南。和尚德园 3 同一套。
#
# 网格放在现有 OSM 轮廓上，不新加轮廓，不挪折线。
# 层高、出挑、柱距、窗宽、楼梯踏步都是按 2026-12-09 地面照片估的，不是图纸。
# 照片里看不到的立面按看得到的一面简化，脚本里用「估测」标出。
#
# 运行：blender --background --python models/build_nw_dorms.py
# 只建一栋：ONLY=shop|baicao|maolin1|maolin2|maolin3|mingde

import math
import os
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
TEX = "/tmp/nw_tex_8773"
FONT = "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"

BMS = {}
FRAME = None
DECAL = set()


class Frame:
    def __init__(self, ox, oz, ux, uz, vx, vz):
        self.ox, self.oz = ox, oz
        self.ux, self.uz = ux, uz
        self.vx, self.vz = vx, vz

    def P(self, u, v, w):
        x = self.ox + u * self.ux + v * self.vx
        z = self.oz + u * self.uz + v * self.vz
        return (x, -z, w)

    def uv_of(self, x, z):
        dx, dz = x - self.ox, z - self.oz
        return dx * self.ux + dz * self.uz, dx * self.vx + dz * self.vz

    def to_uvw(self, bx, by, bz):
        return self.uv_of(bx, -by) + (bz,)

    def n_to_uvw(self, nx, ny, nz):
        u = nx * self.ux + (-ny) * self.uz
        v = nx * self.vx + (-ny) * self.vz
        return u, v, nz


def bm(name):
    if name not in BMS:
        BMS[name] = bmesh.new()
    return BMS[name]


def place(name, u, v, w, su, sv, sw):
    if su < 0.012 or sv < 0.012 or sw < 0.012:
        return
    mesh = bm(name)
    res = bmesh.ops.create_cube(mesh, size=1.0)
    for vt in res["verts"]:
        x, y, z = vt.co
        if abs(x) > 2 or abs(y) > 2 or abs(z) > 2:
            continue
        # 立方体局部 +Y 指向 -v，行列式为正，法线朝外。
        vt.co = Vector(FRAME.P(u + x * su, v - y * sv, w + z * sw))


def place_on(name, u, v, w, tu, tv, ou, ov, su, so, sw):
    """盒子中心在 (u, v, w)。su 沿切向，so 沿外法向，sw 是高度。尺寸是全长。"""
    if su < 0.02 or so < 0.02 or sw < 0.02:
        return
    mesh = bm(name)
    res = bmesh.ops.create_cube(mesh, size=1.0)
    for vt in res["verts"]:
        x, y, z = vt.co
        if abs(x) > 2 or abs(y) > 2 or abs(z) > 2:
            continue
        vt.co = Vector(
            FRAME.P(
                u + x * su * tu + y * so * ou,
                v + x * su * tv + y * so * ov,
                w + z * sw,
            )
        )


def add_prism(name, poly, w0, w1):
    """poly 为 (u, v) 列表。顶面朝上。"""
    mesh = bm(name)
    area = 0.0
    for i, (u, v) in enumerate(poly):
        u2, v2 = poly[(i + 1) % len(poly)]
        area += u * v2 - u2 * v
    pts = list(poly)
    if area < 0:
        pts = list(reversed(pts))
    bot = [mesh.verts.new(FRAME.P(u, v, w0)) for u, v in pts]
    top = [mesh.verts.new(FRAME.P(u, v, w1)) for u, v in pts]
    n = len(pts)
    faces = [mesh.faces.new(top), mesh.faces.new(list(reversed(bot)))]
    for i in range(n):
        j = (i + 1) % n
        faces.append(mesh.faces.new((bot[i], bot[j], top[j], top[i])))
    mesh.normal_update()
    if faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def add_wedge(name, u0, u1, v_bot, w_bot, v_top, w_top, w_ground=0.02):
    """楼梯下的实心斜墙。v_bot 是低的一端，v_top 是高的一端。"""
    mesh = bm(name)

    def V(u, v, w):
        return mesh.verts.new(FRAME.P(u, v, w))

    A0, B0 = V(u0, v_bot, w_ground), V(u0, v_top, w_ground)
    C0, D0 = V(u0, v_top, w_top), V(u0, v_bot, w_bot)
    A1, B1 = V(u1, v_bot, w_ground), V(u1, v_top, w_ground)
    C1, D1 = V(u1, v_top, w_top), V(u1, v_bot, w_bot)
    faces = [
        mesh.faces.new((A0, D0, C0, B0)),
        mesh.faces.new((A1, B1, C1, D1)),
        mesh.faces.new((A0, A1, D1, D0)),
        mesh.faces.new((B0, C0, C1, B1)),
        mesh.faces.new((D0, D1, C1, C0)),
        mesh.faces.new((A0, B0, B1, A1)),
    ]
    mesh.normal_update()
    if mesh.calc_volume(signed=True) < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def add_bar(name, u, v0, w0, v1, w1, su, thick):
    """沿 v-w 斜放的细杆，截面 su × thick。"""
    dv, dw = v1 - v0, w1 - w0
    length = math.hypot(dv, dw)
    if length < 0.02:
        return
    dv /= length
    dw /= length
    pv, pw = -dw, dv
    mesh = bm(name)
    hu, ht = su * 0.5, thick * 0.5
    vc, wc = (v0 + v1) * 0.5, (w0 + w1) * 0.5
    pts = []
    for s in (-1, 1):
        for a in (-1, 1):
            for c in (-1, 1):
                pts.append(
                    mesh.verts.new(
                        FRAME.P(
                            u + s * hu,
                            vc + dv * a * length * 0.5 + pv * c * ht,
                            wc + dw * a * length * 0.5 + pw * c * ht,
                        )
                    )
                )
    # 索引 si*4 + ai*2 + ci，s/a/c 取 0,1
    def q(a, b, c, d):
        return mesh.faces.new((pts[a], pts[b], pts[c], pts[d]))

    faces = [
        q(0, 1, 3, 2),
        q(4, 6, 7, 5),
        q(0, 4, 5, 1),
        q(2, 3, 7, 6),
        q(0, 2, 6, 4),
        q(1, 5, 7, 3),
    ]
    mesh.normal_update()
    if mesh.calc_volume(signed=True) < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def add_cyl(name, u, v, w0, w1, r, n=12):
    mesh = bm(name)
    bot, top = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        du, dv = r * math.cos(a), r * math.sin(a)
        bot.append(mesh.verts.new(FRAME.P(u + du, v + dv, w0)))
        top.append(mesh.verts.new(FRAME.P(u + du, v + dv, w1)))
    faces = [mesh.faces.new(top), mesh.faces.new(list(reversed(bot)))]
    for i in range(n):
        j = (i + 1) % n
        faces.append(mesh.faces.new((bot[i], bot[j], top[j], top[i])))
    mesh.normal_update()
    if faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def apply_uv(mesh, tile):
    uv_layer = mesh.loops.layers.uv.get("UVMap") or mesh.loops.layers.uv.new("UVMap")
    mesh.normal_update()
    for face in mesh.faces:
        nu, nv, nw = FRAME.n_to_uvw(face.normal.x, face.normal.y, face.normal.z)
        au, av, aw = abs(nu), abs(nv), abs(nw)
        for loop in face.loops:
            u, v, w = FRAME.to_uvw(loop.vert.co.x, loop.vert.co.y, loop.vert.co.z)
            if au >= av and au >= aw:
                loop[uv_layer].uv = (v / tile, w / tile)
            elif av >= au and av >= aw:
                loop[uv_layer].uv = (u / tile, w / tile)
            else:
                loop[uv_layer].uv = (u / tile, v / tile)


def decal_uv(name, pred, horiz, vert):
    """pred(nu,nv,nw) 为真的面贴整张图。horiz/vert 把坐标映到 0..1。"""
    mesh = BMS[name]
    uv_layer = mesh.loops.layers.uv.get("UVMap") or mesh.loops.layers.uv.new("UVMap")
    mesh.normal_update()
    for face in mesh.faces:
        nu, nv, nw = FRAME.n_to_uvw(face.normal.x, face.normal.y, face.normal.z)
        hit = pred(nu, nv, nw)
        for loop in face.loops:
            u, v, w = FRAME.to_uvw(loop.vert.co.x, loop.vert.co.y, loop.vert.co.z)
            if hit:
                loop[uv_layer].uv = (horiz(u, v), vert(w))
            else:
                loop[uv_layer].uv = (0.02, 0.02)
    DECAL.add(name)


def image_mat(name, filename, rough, metal, tint=None, clip=False, alpha=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(os.path.join(TEX, filename))
    img.colorspace_settings.name = "sRGB"
    tex.image = img
    tex.interpolation = "Linear"
    if clip:
        tex.extension = "CLIP"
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
    if alpha < 0.999:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"
        mat.use_backface_culling = False
    return mat


def color_mat(name, rgb, rough, metal, alpha=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1)
    bsdf.inputs["Roughness"].default_value = rough
    if "Metallic" in bsdf.inputs:
        bsdf.inputs["Metallic"].default_value = metal
    if alpha < 0.999:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"
        mat.use_backface_culling = False
    return mat


def finish_mesh(name, material, tile):
    mesh = BMS.get(name)
    if mesh is None or not mesh.faces:
        return None
    if name not in DECAL:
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


def new_scene():
    global FRAME
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    BMS.clear()
    DECAL.clear()
    FRAME = None
    return scene


def export_current(stem, note):
    bpy.context.scene["note"] = note
    mats = bpy.data.materials
    # 材质在 main 里按名字建好后，这里按 BMS 的键去配。调用方先建材质再 finish。
    return mats


def save_and_export(stem, note):
    blend = os.path.join(ROOT, stem + ".blend")
    glb = os.path.join(ROOT, stem + ".glb")
    bpy.context.scene["note"] = note
    for img in bpy.data.images:
        try:
            img.pack()
        except RuntimeError as exc:
            print("pack skip", img.name, exc)
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    bpy.ops.export_scene.gltf(
        filepath=glb,
        export_format="GLB",
        export_apply=True,
        export_yup=True,
        export_texcoords=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_jpeg_quality=86,
    )
    print("wrote", blend, glb)


def bind(mat_of, tiles):
    objects = []
    for name in list(BMS.keys()):
        mat = mat_of.get(name)
        if mat is None:
            print("no mat", name)
            continue
        ob = finish_mesh(name, mat, tiles.get(name, 2.0))
        if ob:
            objects.append(ob)
    return objects


# ---------- 贴图（程序生成，不是照片） ----------

def _font(size):
    return ImageFont.truetype(FONT, size)


def tex_brick(path, mortar, brick, bw=58, bh=26):
    w, h = 512, 512
    im = Image.new("RGB", (w, h), mortar)
    dr = ImageDraw.Draw(im)
    y = 0
    row = 0
    while y < h:
        shift = 0 if row % 2 == 0 else bw // 2
        x = -bw + shift
        while x < w:
            dr.rectangle([x + 2, y + 2, x + bw - 2, y + bh - 2], fill=brick)
            x += bw
        y += bh
        row += 1
    im.save(path, quality=90)


def tex_tile(path, base, grout, cell=128):
    w, h = 512, 512
    im = Image.new("RGB", (w, h), grout)
    dr = ImageDraw.Draw(im)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            dr.rectangle([x + 3, y + 3, x + cell - 3, y + cell - 3], fill=base)
    im.save(path, quality=90)


def tex_noise(path, base, amp, n=80):
    import random

    rng = random.Random(7)
    im = Image.new("RGB", (256, 256), base)
    px = im.load()
    for _ in range(n * 40):
        x, y = rng.randrange(256), rng.randrange(256)
        d = rng.randint(-amp, amp)
        r, g, b = px[x, y]
        px[x, y] = (max(0, min(255, r + d)), max(0, min(255, g + d)), max(0, min(255, b + d)))
    im.save(path, quality=88)


def tex_glass(path):
    im = Image.new("RGB", (128, 128), (28, 42, 52))
    dr = ImageDraw.Draw(im)
    dr.rectangle([0, 0, 127, 40], fill=(48, 68, 80))
    im.save(path, quality=85)


def tex_hsign(path, text, fg, bg, stripes=None, size=78):
    w, h = 1024, 280
    im = Image.new("RGB", (w, h), bg)
    dr = ImageDraw.Draw(im)
    if stripes:
        band = h // len(stripes)
        for i, col in enumerate(stripes):
            dr.rectangle([0, i * band, w, (i + 1) * band + 1], fill=col)
    font = _font(size)
    bbox = dr.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    dr.text(((w - tw) / 2, (h - th) / 2 - bbox[1]), text, font=font, fill=fg)
    im.save(path)


def tex_vsign(path, text, fg, bg):
    w, h = 256, 1024
    im = Image.new("RGB", (w, h), bg)
    dr = ImageDraw.Draw(im)
    font = _font(168)
    chars = list(text)
    step = (h - 100) / max(len(chars), 1)
    for i, ch in enumerate(chars):
        bbox = dr.textbbox((0, 0), ch, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        y = 50 + step * i + (step - th) / 2 - bbox[1]
        dr.text(((w - tw) / 2, y), ch, font=font, fill=fg)
    im.save(path)


def make_textures():
    os.makedirs(TEX, exist_ok=True)
    tex_brick(os.path.join(TEX, "brick_shop.jpg"), (92, 78, 66), (138, 104, 78))
    tex_brick(os.path.join(TEX, "brick_tower.jpg"), (62, 50, 44), (96, 68, 56))
    tex_brick(os.path.join(TEX, "brick_roof.jpg"), (74, 52, 40), (132, 86, 58), bw=72, bh=36)
    tex_tile(os.path.join(TEX, "tile.jpg"), (228, 216, 196), (186, 170, 148), cell=128)
    tex_noise(os.path.join(TEX, "concrete.jpg"), (214, 208, 198), 14)
    tex_noise(os.path.join(TEX, "plaster.jpg"), (206, 196, 176), 10)
    tex_noise(os.path.join(TEX, "soffit.jpg"), (236, 234, 228), 8)
    tex_glass(os.path.join(TEX, "glass.jpg"))
    tex_hsign(os.path.join(TEX, "sign_fruit.png"), "鲜多多水果", (244, 232, 206), (92, 58, 36), size=92)
    tex_hsign(os.path.join(TEX, "sign_market.png"), "印象校联教育超市", (32, 32, 32), (244, 240, 230), size=64)
    tex_hsign(
        os.path.join(TEX, "sign_711.png"),
        "7-ELEVEN",
        (255, 255, 255),
        (20, 110, 60),
        stripes=[(232, 96, 28), (16, 122, 64), (196, 32, 40)],
        size=86,
    )
    tex_hsign(os.path.join(TEX, "sign_guming.png"), "Good me  古茗", (245, 245, 245), (18, 18, 18), size=78)
    for name, text in (
        ("plaque_baicao.png", "百草园1"),
        ("plaque_m1.png", "茂林园1"),
        ("plaque_m2.png", "茂林园2"),
        ("plaque_m3.png", "茂林园3"),
        ("plaque_mingde.png", "明德书院"),
    ):
        bg = (236, 232, 224) if name == "plaque_mingde.png" else (228, 216, 196)
        tex_vsign(os.path.join(TEX, name), text, (28, 36, 48), bg)
    tex_vsign(os.path.join(TEX, "banner.png"), "愿你在明哲", (255, 255, 255), (120, 42, 150))


# ---------- 店铺排 978955521 ----------

SHOP = [
    (-212.63, -348.17),
    (-181.64, -299.88),
    (-186.81, -291.87),
    (-199.97, -295.49),
    (-218.05, -291.11),
    (-226.05, -330.36),
    (-216.76, -335.78),
    (-220.89, -342.75),
]


def build_shop():
    global FRAME
    p0, p1 = SHOP[0], SHOP[1]
    elx, elz = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(elx, elz)
    ux, uz = elx / length, elz / length
    # 朝外是东北。面对这条立面时，右侧是 u 较小的一端（P0，北端），楼梯在这里。
    vx, vz = uz, -ux
    # 质心在 -v 一侧的话要把 v 翻到朝外。
    cx = sum(p[0] for p in SHOP) / len(SHOP)
    cz = sum(p[1] for p in SHOP) / len(SHOP)
    if (cx - p0[0]) * vx + (cz - p0[1]) * vz > 0:
        vx, vz = -vx, -vz
    FRAME = Frame(p0[0], p0[1], ux, uz, vx, vz)
    poly = [FRAME.uv_of(x, z) for x, z in SHOP]
    print(f"shop L={length:.2f} v-range {min(v for _, v in poly):.2f}..{max(v for _, v in poly):.2f}")

    # 墙身跟轮廓走。背面、端部没有近景，就是这堵砖墙，估测。
    add_prism("brick_shop", poly, 0.02, 7.9)

    # 一整段折坡：中间高，两端落到外廊柱顶。矢高按立面能看出坡，不是测绘。
    spring, rise, bays = 7.85, 4.6, 1
    nu, nv = 48, 8

    def fold(u):
        t = min(max(u / length, 0.0), 0.999)
        x = (t * bays) % 1.0
        tri = 1.0 - abs(2 * x - 1.0)
        return spring + rise * tri

    def slice_v(u):
        vs = []
        m = len(poly)
        for i in range(m):
            u0, v0 = poly[i]
            u1, v1 = poly[(i + 1) % m]
            if (u0 - u) * (u1 - u) <= 1e-8:
                if abs(u1 - u0) < 1e-8:
                    vs.extend((v0, v1))
                else:
                    tt = (u - u0) / (u1 - u0)
                    if -0.02 <= tt <= 1.02:
                        vs.append(v0 + tt * (v1 - v0))
        if len(vs) < 2:
            return None
        return min(vs), max(vs)

    us = [length * i / nu for i in range(nu + 1)]
    profiles = []
    for u in us:
        sv = slice_v(min(max(u, 0.05), length - 0.05))
        if sv:
            profiles.append((sv[0] - 0.4, sv[1] + 3.15))
        else:
            profiles.append(profiles[-1] if profiles else (-8, 1.8))

    def roof_grid(mat, drop):
        mesh = bm(mat)
        grid = []
        for i, u in enumerate(us):
            h = fold(u) - drop
            vmin, vmax = profiles[i]
            row = []
            for j in range(nv + 1):
                v = vmin + (vmax - vmin) * j / nv
                row.append(mesh.verts.new(FRAME.P(u, v, h)))
            grid.append(row)
        faces = []
        for i in range(nu):
            for j in range(nv):
                faces.append(mesh.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])))
        mesh.normal_update()
        # 顶面应朝上；底面（soffit）朝下，由调用方决定是否反过来。
        return mesh, faces

    _, top_faces = roof_grid("brick_roof", 0.0)
    if top_faces and top_faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(BMS["brick_roof"], faces=top_faces)
    # 折坡下沿按照片是棕色砖，不要用发绿的吊顶色。
    _, bot_faces = roof_grid("brick_roof", 0.16)
    if bot_faces and bot_faces[0].normal.z > 0:
        bmesh.ops.reverse_faces(BMS["soffit"], faces=bot_faces)

    # 临街檐口一条砖封边，跟着折线走。
    mesh = bm("brick_roof")
    band = []
    for i, u in enumerate(us):
        h = fold(u)
        vmax = profiles[i][1]
        band.append((
            mesh.verts.new(FRAME.P(u, vmax - 0.05, h)),
            mesh.verts.new(FRAME.P(u, vmax + 0.16, h)),
            mesh.verts.new(FRAME.P(u, vmax + 0.16, h - 0.95)),
            mesh.verts.new(FRAME.P(u, vmax - 0.05, h - 0.95)),
        ))
    for i in range(nu):
        a, b = band[i], band[i + 1]
        mesh.faces.new((a[0], b[0], b[1], a[1]))
        mesh.faces.new((a[1], b[1], b[2], a[2]))
        mesh.faces.new((a[2], b[2], b[3], a[3]))
        mesh.faces.new((a[3], b[3], b[0], a[0]))

    # 二层外廊。出挑约 2.8 m，柱距约 4.7 m，都是照片估测。方柱从地面撑到檐底。
    deck_w = 4.42
    place("concrete", length * 0.5, 1.4, deck_w, length - 0.8, 2.95, 0.22)
    place("soffit", length * 0.5, 1.4, deck_w - 0.16, length - 1.0, 2.8, 0.06)
    u = 13.2
    while u < length - 1.3:
        place("brick_shop", u, 1.85, 3.95, 0.5, 0.5, 7.8)
        u += 4.7

    # 外廊栏杆：三道横杆加立柱。银色，按照片估的间距。
    for hw in (0.48, 0.86, 1.12):
        place("alu", length * 0.55, 2.72, deck_w + hw, length * 0.76, 0.07, 0.05)
    uu = 13.0
    while uu < length - 1.0:
        place("alu", uu, 2.72, deck_w + 0.62, 0.07, 0.07, 1.2)
        uu += 1.55

    # 外廊后面的玻璃。分格是估的，没有逐樘数。
    glass_u = 1.0
    while glass_u < length - 1.6:
        place("glass", glass_u + 1.35, 0.08, 6.15, 2.5, 0.04, 2.55)
        place("mullion", glass_u + 2.62, 0.1, 6.15, 0.06, 0.05, 2.7)
        glass_u += 2.7
    place("mullion", length * 0.5, 0.1, 6.15, length - 2.2, 0.04, 0.06)
    place("mullion", length * 0.5, 0.1, 4.85, length - 2.2, 0.04, 0.06)
    place("mullion", length * 0.5, 0.1, 7.45, length - 2.2, 0.04, 0.06)

    # 底层四块牌子。面对立面时从左到右是这个顺序，左是 u 大的一端。
    names = [
        ("sign_fruit", "鲜多多水果"),
        ("sign_market", "印象校联教育超市"),
        ("sign_711", "7-ELEVEN"),
        ("sign_guming", "Good me 古茗"),
    ]
    u_left, u_right = length - 1.0, 12.8
    span = (u_left - u_right) / 4
    for i, (mat, _label) in enumerate(names):
        uc = u_left - (i + 0.5) * span
        sw = min(7.4, span * 0.78)
        place("glass", uc, 0.1, 1.72, sw * 0.92, 0.04, 2.35)
        # 牌子伸到柱子前面，避免字被方柱挡住。
        place(mat, uc, 2.45, 2.95, max(sw, 8.6), 0.1, 1.9)
        u0, u1 = uc - max(sw, 8.2) * 0.5, uc + max(sw, 8.2) * 0.5
        decal_uv(
            mat,
            # 立方体法线因 det<0 和几何朝向相反，朝外的那面 nv 为负。两面都贴，避免只贴到墙里。
            lambda nu, nv, nw: abs(nv) > 0.6,
            lambda u, v, a=u0, b=u1: (b - u) / (b - a),
            lambda w, lo=2.95 - 0.95, hi=2.95 + 0.95: (w - lo) / (hi - lo),
        )
    pier = u_right
    while pier < u_left + 0.2:
        place("brick_shop", pier, 0.2, 1.7, 0.38, 0.32, 3.45)
        pier += span

    # 店前几级台阶。踏步数和宽度是估的。
    for s in range(4):
        place("tread", (u_left + u_right) * 0.5, 0.55 + s * 0.38, 0.08 + s * 0.13, u_left - u_right - 0.4, 0.42, 0.14)

    # 右侧斜楼梯。旧版是一排方盒子，这里改成踏步、斜栏杆和楼梯下的浅色墙。
    # 跑向、踏步数按照片估，不是测绘。升到二层外廊。
    su0, su1 = 1.35, 5.55
    v_bot, v_top = 8.15, 1.55
    w_bot, w_top = 0.18, deck_w
    add_wedge("plaster", su0, su1, v_bot, w_bot, v_top, w_top)
    nstep = 22
    for i in range(nstep):
        t = (i + 0.5) / nstep
        vv = v_bot + (v_top - v_bot) * t
        ww = w_bot + (w_top - w_bot) * t
        place("tread", (su0 + su1) * 0.5, vv, ww + 0.07, (su1 - su0) + 0.18, abs(v_top - v_bot) / nstep * 0.96, 0.09)
    for side in (su0 - 0.02, su1 + 0.02):
        for k in range(nstep + 1):
            if k % 2:
                continue
            t = k / nstep
            vv = v_bot + (v_top - v_bot) * t
            ww = w_bot + (w_top - w_bot) * t
            place("steel", side, vv, ww + 0.55, 0.04, 0.04, 1.05)
        for lift in (0.48, 0.95):
            add_bar(
                "steel",
                side,
                v_bot,
                w_bot + lift,
                v_top,
                w_top + lift,
                0.045,
                0.028,
            )
    # 梯段顶上接一块平台，连到外廊板。
    place("concrete", (su0 + su1) * 0.5, 1.15, deck_w, su1 - su0 + 0.4, 1.3, 0.2)

    # 背面和两端没有近景。窗、外廊、栏杆、檐口按临街这一面的节奏估。
    # 不挂店招，不加第二道楼梯。临街折坡、四块牌子和右侧楼梯不改。
    shop_unseen(poly, length)


def shop_unseen(poly, length):
    cu = sum(u for u, _ in poly) / len(poly)
    cv = sum(v for _, v in poly) / len(poly)
    m = len(poly)
    for i in range(m):
        ua, va = poly[i]
        ub, vb = poly[(i + 1) % m]
        # 临街长边两端 v 都是 0，这一面已经按照片做完。
        if abs(va) < 0.4 and abs(vb) < 0.4 and abs(ub - ua) > 40:
            continue
        du, dv = ub - ua, vb - va
        L = math.hypot(du, dv)
        if L < 6:
            continue
        tu, tv = du / L, dv / L
        ou, ov = -tv, tu
        mu, mv = (ua + ub) * 0.5, (va + vb) * 0.5
        if (mu - cu) * ou + (mv - cv) * ov < 0:
            ou, ov = -ou, -ov

        def putb(name, along, out, w, su, so, sw, tu=tu, tv=tv, ou=ou, ov=ov, mu=mu, mv=mv):
            place_on(
                name,
                mu + tu * along + ou * out,
                mv + tv * along + ov * out,
                w,
                tu,
                tv,
                ou,
                ov,
                su,
                so,
                sw,
            )

        inset = 0.65
        span = L - inset * 2
        if span < 2.4:
            continue
        putb("concrete", 0, 0.55, 7.55, span, 0.85, 0.26)
        bay = 2.7
        n = max(1, int(span / bay))
        bw = span / n
        for k in range(n):
            along = -span * 0.5 + bw * (k + 0.5)
            for wc, wh in ((1.7, 2.15), (6.05, 2.25)):
                putb("wframe", along, 0.08, wc, bw * 0.84, 0.08, wh + 0.32)
                putb("glass", along, 0.16, wc, bw * 0.62, 0.05, wh)
                putb("wframe", along, 0.22, wc, 0.08, 0.05, wh * 0.78)
        if L < 16:
            continue
        putb("concrete", 0, 1.45, 4.42, span, 2.5, 0.22)
        for hw in (0.48, 0.86, 1.12):
            putb("alu", 0, 2.6, 4.42 + hw, span * 0.94, 0.07, 0.05)
        step = 4.7
        k = 0
        while True:
            along = -span * 0.5 + 0.35 + step * k
            if along > span * 0.5 - 0.25:
                break
            putb("brick_shop", along, 1.65, 3.9, 0.46, 0.46, 7.5)
            k += 1
        k = 0
        while True:
            along = -span * 0.5 + 0.25 + 1.55 * k
            if along > span * 0.5 - 0.15:
                break
            putb("alu", along, 2.6, 5.04, 0.07, 0.07, 1.15)
            k += 1


def shop_materials():
    return {
        "brick_shop": image_mat("brick_shop", "brick_shop.jpg", 0.9, 0.0),
        "brick_roof": image_mat("brick_roof", "brick_roof.jpg", 0.88, 0.0),
        "concrete": image_mat("concrete", "concrete.jpg", 0.82, 0.02),
        "soffit": image_mat("soffit", "soffit.jpg", 0.9, 0.0),
        "plaster": image_mat("plaster", "plaster.jpg", 0.9, 0.0),
        "glass": color_mat("glass", (0.62, 0.76, 0.86), 0.06, 0.12, alpha=0.38),
        "alu": color_mat("alu", (0.78, 0.81, 0.83), 0.32, 0.72),
        "steel": color_mat("steel", (0.32, 0.34, 0.36), 0.38, 0.7),
        "mullion": color_mat("mullion", (0.22, 0.24, 0.26), 0.4, 0.55),
        "wframe": color_mat("wframe", (0.9, 0.9, 0.88), 0.5, 0.04),
        "tread": color_mat("tread", (0.72, 0.7, 0.66), 0.86, 0.0),
        "sign_fruit": image_mat("sign_fruit", "sign_fruit.png", 0.6, 0.0, clip=True),
        "sign_market": image_mat("sign_market", "sign_market.png", 0.6, 0.0, clip=True),
        "sign_711": image_mat("sign_711", "sign_711.png", 0.55, 0.0, clip=True),
        "sign_guming": image_mat("sign_guming", "sign_guming.png", 0.5, 0.05, clip=True),
    }


def shop_tiles():
    return {
        "brick_shop": 1.7,
        "brick_roof": 2.2,
        "concrete": 2.4,
        "soffit": 2.0,
        "plaster": 2.0,
        "glass": 1.4,
    }


# ---------- 宿舍 ----------

def corners_of(pts):
    if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-4:
        return pts[:-1]
    return pts


def build_dorm(pts, plaque_file, gable_sign, tower_sign, detail_sign, holes):
    """gable_sign: 有竖字的山墙在 +u(+1) 还是 -u(-1)。
    tower_sign: 砖塔在这面山墙的 +v 端还是 -v 端。
    detail_sign: 阳台外廊按照片做的长边。另一长边是估测，少了室外机。
    """
    global FRAME
    pts = corners_of(pts)
    cx = sum(p[0] for p in pts) / len(pts)
    cz = sum(p[1] for p in pts) / len(pts)
    # 调用方传入的 FRAME 已经设好。这里只用 FRAME。
    poly = [FRAME.uv_of(x, z) for x, z in pts]
    halfl = max(abs(u) for u, _ in poly)
    halfw = max(abs(v) for _, v in poly)
    H = 19.8
    floors = 6
    fh = H / floors
    print(f"dorm plaque={plaque_file} L={halfl*2:.2f} W={halfw*2:.2f} gable_u={gable_sign} tower_v={tower_sign}")

    add_prism("body", poly, 0.02, H - 0.55)

    # 深色压顶。四面都有，高度按照片里的檐口估。
    for u_edge in (-halfl, halfl):
        place("coping", u_edge, 0, H - 0.22, 0.46, halfw * 2 + 0.35, 0.7)
    for v_edge in (-halfw, halfw):
        place("coping", 0, v_edge, H - 0.22, halfl * 2 + 0.2, 0.42, 0.7)
    place("roof", 0, 0, H - 0.5, halfl * 2 - 0.8, halfw * 2 - 0.8, 0.12)
    # 屋顶一小块深色板，沿用以前航拍注记里的光伏，这批地面照片看不到屋面。
    place("pv", 0, 0, H - 0.38, halfl * 1.15, halfw * 0.7, 0.06)

    # 山墙浅色方砖。砖塔占掉一端，剩下的是米色面。
    gu = gable_sign * halfl
    skin_u = gu + gable_sign * 0.08
    tower_w = 5.6
    beige_v0 = -halfw + 0.25
    beige_v1 = halfw - 0.25
    if tower_sign > 0:
        beige_v1 = halfw - tower_w + 0.4
    else:
        beige_v0 = -halfw + tower_w - 0.4
    place("tile", skin_u, (beige_v0 + beige_v1) * 0.5, H * 0.48, 0.1, beige_v1 - beige_v0, H * 0.9)

    # 竖向园名。贴在米色山墙上，字从照片读，位置是估的。
    pw, ph = 1.25, 6.6
    pc_v = (beige_v0 + beige_v1) * 0.5
    pc_w = H * 0.58
    place("plaque", skin_u + gable_sign * 0.06, pc_v, pc_w, 0.03, pw, ph)
    # 塔旁边的米色山墙。照片里是砖墙加窗，不是一整块素墙。窗距按长边估。
    beige_span = max(beige_v1 - beige_v0, 2.0)
    n_gable = max(2, int(beige_span / 3.3))
    for i in range(n_gable):
        vv = beige_v0 + beige_span * (i + 0.5) / n_gable
        if abs(vv - pc_v) < pw * 0.85:
            continue
        for f in range(floors):
            wc = f * fh + (1.12 if f == floors - 1 else 1.55)
            wh = 1.12 if f == floors - 1 else 1.42
            place("frame", skin_u + gable_sign * 0.1, vv, wc, 0.12, 1.28, wh + 0.26)
            place("glassw", skin_u + gable_sign * 0.18, vv, wc, 0.05, 0.92, wh)
            place("frame", skin_u + gable_sign * 0.22, vv, wc, 0.04, 0.08, wh * 0.72)
            place("slab", skin_u + gable_sign * 0.16, vv, wc - wh * 0.55, 0.22, 1.42, 0.1)
    decal_uv(
        "plaque",
        lambda nu, nv, nw, gs=gable_sign: nu * gs > 0.5,
        lambda u, v, a=pc_v - pw * 0.5, b=pc_v + pw * 0.5: (v - a) / (b - a),
        lambda w, lo=pc_w - ph * 0.5, hi=pc_w + ph * 0.5: (w - lo) / (hi - lo),
    )

    # 深棕砖塔。百草园 1 的塔顶下有约三排小方洞；茂林园的塔照片里没有这组洞，不加。
    td = 4.7
    tu0 = gu - gable_sign * (td - 0.45)
    tu1 = gu + gable_sign * 0.38
    if tower_sign > 0:
        tv0, tv1 = halfw - tower_w + 0.15, halfw + 0.32
    else:
        tv0, tv1 = -halfw - 0.32, -halfw + tower_w - 0.15
    tuc, tvc = (tu0 + tu1) * 0.5, (tv0 + tv1) * 0.5
    tsu, tsv = abs(tu1 - tu0), abs(tv1 - tv0)
    place("brick", tuc, tvc, (H + 0.45) * 0.5, tsu, tsv, H + 0.45)
    place("coping", tuc, tvc, H + 0.62, tsu + 0.18, tsv + 0.18, 0.38)

    # tu1 = gu + gable_sign * 0.38，山墙外侧。百草园 gable_sign 为负，不能改去贴内侧。
    outer_u = tu1

    def tower_windows(face):
        # 照片里砖塔窗是深色玻璃。框放在里侧，玻璃探出框外，实心框不能把玻璃盖成浅色方块。
        for f in range(floors):
            wc = f * fh + 1.55
            if f == floors - 1:
                wc = f * fh + 1.15
            for shift in (-0.7, 0.7):
                if face == "u":
                    place("frame", outer_u + gable_sign * 0.04, tvc + shift, wc, 0.08, 1.02, 1.68)
                    place("glassw", outer_u + gable_sign * 0.12, tvc + shift, wc, 0.06, 0.68, 1.26)
                    place("frame", outer_u + gable_sign * 0.16, tvc + shift, wc, 0.03, 0.08, 1.02)
                else:
                    vv = tv1 if tower_sign > 0 else tv0
                    place("frame", tuc + shift, vv + tower_sign * 0.04, wc, 0.96, 0.08, 1.62)
                    place("glassw", tuc + shift, vv + tower_sign * 0.11, wc, 0.62, 0.06, 1.2)
                    place("frame", tuc + shift, vv + tower_sign * 0.15, wc, 0.07, 0.03, 0.98)

    tower_windows("u")
    tower_windows("v")
    if holes:
        # 约三排，每排五个。个数和具体位置是照片估的。
        for row in range(3):
            wz = 18.35 + row * 0.55
            for col in range(-2, 3):
                place("frame", outer_u + gable_sign * 0.05, tvc + col * 0.55, wz, 0.06, 0.5, 0.46)
                place("hole", outer_u + gable_sign * 0.09, tvc + col * 0.55, wz, 0.04, 0.32, 0.28)
                vv = (tv1 if tower_sign > 0 else tv0) + tower_sign * 0.05
                place("frame", tuc + col * 0.5, vv, wz, 0.5, 0.06, 0.46)
                place("hole", tuc + col * 0.5, vv + tower_sign * 0.04, wz, 0.32, 0.04, 0.28)

    # 长边阳台。看得到的一侧有室外机；另一侧按同一节奏简化，不放室外机。
    bays = max(8, int(round((halfl * 2) / 3.45)))
    bay = (halfl * 2 - 1.2) / bays
    for vsign in (1, -1):
        wall_v = vsign * halfw
        outer = wall_v + vsign * 1.55
        detailed = vsign == detail_sign
        for f in range(1, floors):
            sw = f * fh
            place("slab", 0, (wall_v + outer) * 0.5, sw, halfl * 2 - 0.3, 1.85, 0.42)
            for k, lift in enumerate((0.42, 0.82, 1.22)):
                place("alu", 0, outer, sw + lift, halfl * 2 - 0.5, 0.12, 0.09)
            posts = bays + 1
            for i in range(posts):
                uu = -halfl + 0.6 + bay * i
                place("alu", uu, outer, sw + 0.7, 0.12, 0.12, 1.35)
        for f in range(floors):
            wc = f * fh + (1.15 if f == floors - 1 else 1.6)
            wh = 1.25 if f == floors - 1 else 1.6
            for i in range(bays):
                uu = -halfl + 0.6 + bay * (i + 0.5)
                # 外廊后的开口。框探出墙，玻璃在框外，避免看成浅色实块。
                place("frame", uu, wall_v + vsign * 0.08, wc, bay * 0.76, 0.12, wh + 0.26)
                place("glassw", uu, wall_v + vsign * 0.18, wc, bay * 0.54, 0.05, wh * 0.84)
                place("frame", uu, wall_v + vsign * 0.24, wc, 0.08, 0.05, wh * 0.7)
                place("slab", uu, wall_v + vsign * 0.14, wc - wh * 0.55, bay * 0.68, 0.2, 0.08)
                if detailed and f >= 1 and i % 2 == 0:
                    place("ac", uu + bay * 0.22, wall_v + vsign * 0.55, f * fh + 0.42, 0.7, 0.32, 0.48)

    # 远端山墙没有照片。浅色砖、带框窗、短阳台和檐口按看得见的一面估。
    # 不写园名，不加第二座砖塔。砖塔仍只在靠院子的那一端。
    far = -gable_sign
    fu = far * halfl
    place("tile", fu + far * 0.07, 0, H * 0.47, 0.14, halfw * 1.82, H * 0.9)
    place("coping", fu + far * 0.38, 0, H - 0.02, 0.72, halfw * 2 + 0.1, 0.32)
    cols = max(4, int((halfw * 2 - 1.6) / 2.5))
    spanv = halfw * 2 - 2.2
    for f in range(floors):
        wc = f * fh + (1.05 if f == floors - 1 else 1.5)
        wh = 1.05 if f == floors - 1 else 1.45
        for i in range(cols):
            vv = -spanv * 0.5 + spanv * (i + 0.5) / cols
            place("frame", fu + far * 0.14, vv, wc, 0.1, 1.65, wh + 0.3)
            place("glassw", fu + far * 0.22, vv, wc, 0.06, 1.2, wh)
            place("frame", fu + far * 0.26, vv, wc, 0.05, 0.09, wh * 0.76)
    for f in range(1, floors):
        sw = f * fh
        depth = 1.15
        outer_u = fu + far * (0.2 + depth)
        place("slab", fu + far * (0.2 + depth * 0.5), 0, sw, depth, halfw * 2 - 3.1, 0.3)
        place("alu", outer_u, 0, sw + 0.7, 0.08, halfw * 2 - 3.4, 0.08)
        place("alu", outer_u, 0, sw + 1.05, 0.08, halfw * 2 - 3.4, 0.07)
        vv = -(halfw - 1.8)
        while vv < halfw - 1.7:
            place("alu", outer_u, vv, sw + 0.68, 0.08, 0.08, 1.1)
            vv += 1.55

    # 屋顶一圈细栏杆。照片里檐口上有一道，间距是估的。
    for vsign in (-1, 1):
        vv = vsign * (halfw - 0.15)
        place("steel", 0, vv, H + 0.22, halfl * 2 - 1.0, 0.03, 0.025)
        uu = -halfl + 1.0
        while uu < halfl - 0.8:
            place("steel", uu, vv, H + 0.05, 0.03, 0.03, 0.4)
            uu += 3.2


def dorm_materials(plaque_file):
    return {
        "body": image_mat("body", "concrete.jpg", 0.84, 0.02),
        "tile": image_mat("tile", "tile.jpg", 0.8, 0.0),
        "brick": image_mat("brick", "brick_tower.jpg", 0.9, 0.0),
        "glassw": color_mat("glassw", (0.1, 0.14, 0.18), 0.15, 0.35),
        "frame": color_mat("frame", (0.8, 0.78, 0.74), 0.55, 0.04),
        "slab": color_mat("slab", (0.78, 0.76, 0.72), 0.84, 0.02),
        "alu": color_mat("alu", (0.72, 0.75, 0.77), 0.34, 0.68),
        "steel": color_mat("steel", (0.34, 0.36, 0.38), 0.4, 0.62),
        "coping": color_mat("coping", (0.26, 0.27, 0.29), 0.7, 0.08),
        "roof": color_mat("roof", (0.45, 0.46, 0.47), 0.8, 0.05),
        "pv": color_mat("pv", (0.12, 0.16, 0.22), 0.35, 0.4),
        "ac": color_mat("ac", (0.9, 0.91, 0.9), 0.45, 0.15),
        "hole": color_mat("hole", (0.08, 0.09, 0.1), 0.5, 0.1),
        "plaque": image_mat("plaque", plaque_file, 0.62, 0.0, clip=True),
    }


def dorm_tiles():
    return {"body": 2.6, "tile": 3.2, "brick": 1.55, "glassw": 1, "frame": 1, "slab": 1, "alu": 1, "steel": 1, "coping": 1, "roof": 1, "pv": 1, "ac": 1, "hole": 1, "plaque": 1}


def frame_maolin(pts):
    pts = corners_of(pts)
    edges = []
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        edges.append((L, (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, a, b))
    shorts = sorted(edges, key=lambda e: e[0])[:2]
    east = max(shorts, key=lambda e: e[1])
    west = min(shorts, key=lambda e: e[1])
    ux, uz = east[1] - west[1], east[2] - west[2]
    L = math.hypot(ux, uz)
    ux, uz = ux / L, uz / L
    vx, vz = -uz, ux
    if vz > 0:
        vx, vz = -vx, -vz
    cx = sum(p[0] for p in pts) / len(pts)
    cz = sum(p[1] for p in pts) / len(pts)
    return Frame(cx, cz, ux, uz, vx, vz)


def frame_baicao():
    # 西南短边朝向店铺。+u 从这面山墙指向楼内，+v 是面对山墙时的画面右侧（阳台那一侧）。
    C = (-162.61, -308.46)
    D = (-173.49, -325.30)
    A = (-137.78, -348.38)
    B = (-126.90, -331.54)
    G = ((C[0] + D[0]) * 0.5, (C[1] + D[1]) * 0.5)
    F = ((A[0] + B[0]) * 0.5, (A[1] + B[1]) * 0.5)
    ux, uz = F[0] - G[0], F[1] - G[1]
    L = math.hypot(ux, uz)
    ux, uz = ux / L, uz / L
    cx = (A[0] + B[0] + C[0] + D[0]) / 4
    cz = (A[1] + B[1] + C[1] + D[1]) / 4
    ox, oz = G[0] - cx, G[1] - cz
    ol = math.hypot(ox, oz)
    ox, oz = ox / ol, oz / ol
    vx, vz = oz, -ox  # 面对山墙时的右侧
    return Frame(cx, cz, ux, uz, vx, vz)


# ---------- 明德书院 ----------

def build_mingde():
    global FRAME
    # +u 北，+v 东。东立面是照片里的正面。画面左侧（南）是「明德书院」竖牌。
    # 正面收到两栋东山墙附近，避免亭缩在院子深处。中心仍在两栋之间，不是新轮廓。
    FRAME = Frame(-261.2, -282.2, 0.0, -1.0, 1.0, 0.0)
    half_u, half_v = 9.6, 7.0
    nu = 28

    def hh(u):
        return 3.55 + 2.7 * math.cos(u / half_u * math.pi * 0.5)

    def curved(mat, drop, v0, v1, nv=5):
        mesh = bm(mat)
        grid = []
        for i in range(nu + 1):
            u = -half_u + (2 * half_u) * i / nu
            h = hh(u) - drop
            row = []
            for j in range(nv + 1):
                v = v0 + (v1 - v0) * j / nv
                row.append(mesh.verts.new(FRAME.P(u, v, h)))
            grid.append(row)
        faces = []
        for i in range(nu):
            for j in range(nv):
                faces.append(mesh.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])))
        mesh.normal_update()
        return faces

    top = curved("roofmetal", 0.0, -half_v - 0.7, half_v + 1.35)
    if top and top[0].normal.z < 0:
        bmesh.ops.reverse_faces(BMS["roofmetal"], faces=top)
    bot = curved("soffitdark", 0.22, -half_v - 0.55, half_v + 1.2)
    if bot and bot[0].normal.z > 0:
        bmesh.ops.reverse_faces(BMS["soffitdark"], faces=bot)

    # 檐口金属包边，跟着缓弧走。东、西、南、北都有一条。
    def fascia(v_edge, outward):
        mesh = bm("roofmetal")
        row = []
        for i in range(nu + 1):
            u = -half_u + (2 * half_u) * i / nu
            h = hh(u)
            row.append((
                mesh.verts.new(FRAME.P(u, v_edge, h)),
                mesh.verts.new(FRAME.P(u, v_edge + outward * 0.22, h + 0.02)),
                mesh.verts.new(FRAME.P(u, v_edge + outward * 0.22, h - 0.48)),
                mesh.verts.new(FRAME.P(u, v_edge, h - 0.42)),
            ))
        for i in range(nu):
            a, b = row[i], row[i + 1]
            mesh.faces.new((a[0], b[0], b[1], a[1]))
            mesh.faces.new((a[1], b[1], b[2], a[2]))
            mesh.faces.new((a[2], b[2], b[3], a[3]))
            mesh.faces.new((a[3], b[3], b[0], a[0]))

    fascia(half_v + 1.2, 1)
    fascia(-half_v - 0.55, -1)

    # 两端封板
    for usign, u in ((-1, -half_u), (1, half_u)):
        place("roofmetal", u, 0, (hh(u) + 3.4) * 0.5, 0.16, half_v * 2 + 0.4, hh(u) - 3.4)

    # 弧形屋面下的整面玻璃。竖向分格贴在玻璃上，不是前面一排柱子。开间是估的。
    front_v = half_v - 0.02
    # 玻璃顶到两端檐口，中间更高的弧形屋面露在玻璃上方。
    place("glass", 0.2, front_v, 1.9, half_u * 2 - 0.8, 0.06, 3.45)
    place("mullion", 0.2, front_v + 0.06, 1.75, half_u * 2 - 1.2, 0.05, 0.1)
    place("mullion", 0.2, front_v + 0.06, 3.15, half_u * 2 - 1.2, 0.05, 0.1)
    u = -half_u + 0.45
    kind = 0
    banner_slots = []
    while u < half_u - 0.3:
        place("mullion", u, front_v + 0.07, 1.9, 0.1, 0.08, 3.5)
        if kind in (5, 9, 13):
            banner_slots.append(u + 0.7)
        kind += 1
        u += 1.15
    # 南侧门旁竖牌。画面左侧是南，也就是 -u。
    place("plaque", -6.9, front_v + 0.16, 2.2, 0.78, 0.06, 2.5)
    decal_uv(
        "plaque",
        lambda nu, nv, nw: abs(nv) > 0.5,
        lambda u, v: (u - (-6.9 - 0.39)) / 0.78,
        lambda w: (w - (2.2 - 1.25)) / 2.5,
    )
    # 只把读清的「愿你在明哲」写在横幅上。别的横幅句子没逐条抄，做成素的紫色。
    if banner_slots:
        bu = banner_slots[0]
        place("banner", bu, front_v + 0.12, 1.85, 0.85, 0.03, 2.6)
        decal_uv(
            "banner",
            lambda nu, nv, nw: abs(nv) > 0.5,
            lambda u, v, c=bu: (u - (c - 0.48)) / 0.95,
            lambda w: (w - (1.85 - 1.3)) / 2.6,
        )
        for bu in banner_slots[1:]:
            place("bannerplain", bu, front_v + 0.12, 1.85, 0.85, 0.03, 2.6)

    # 侧面和背面没有近景。用正面同一套浅色玻璃和竖向分格，不开横幅。开间是估测。
    def side_curtain(u, v, su, sv):
        place("glass", u, v, 1.9, su, sv, 3.45)
        place("mullion", u, v, 1.75, su * 0.92, max(sv, 0.05), 0.1)
        place("mullion", u, v, 3.15, su * 0.92, max(sv, 0.05), 0.1)

    for usign, u in ((-1, -half_u + 0.08), (1, half_u - 0.08)):
        side_curtain(u, 0.1, 0.05, half_v * 1.7)
        vv = -half_v + 0.7
        while vv < half_v - 0.4:
            place("mullion", u + usign * 0.04, vv, 1.9, 0.08, 0.1, 3.5)
            vv += 1.15
    side_curtain(0.2, -half_v + 0.08, half_u * 1.75, 0.05)
    uu = -half_u + 0.6
    while uu < half_u - 0.4:
        place("mullion", uu, -half_v + 0.12, 1.9, 0.1, 0.08, 3.5)
        uu += 1.15
    place("floor", 0, 0, 0.12, half_u * 1.85, half_v * 1.85, 0.16)

    # 门前几级台阶。踏步数估测。
    for s in range(4):
        place(
            "tread",
            -2.2,
            half_v + 0.55 + s * 0.42,
            0.08 + s * 0.13,
            10.5,
            0.46,
            0.13,
        )


def mingde_materials():
    return {
        "roofmetal": color_mat("roofmetal", (0.22, 0.23, 0.25), 0.38, 0.62),
        "soffitdark": color_mat("soffitdark", (0.16, 0.15, 0.14), 0.8, 0.05),
        "glass": color_mat("glass", (0.62, 0.74, 0.82), 0.06, 0.2, alpha=0.32),
        "mullion": color_mat("mullion", (0.9, 0.9, 0.88), 0.4, 0.08),
        "pierdark": color_mat("pierdark", (0.28, 0.26, 0.24), 0.78, 0.02),
        "pierred": color_mat("pierred", (0.48, 0.28, 0.2), 0.76, 0.02),
        "column": color_mat("column", (0.55, 0.57, 0.59), 0.35, 0.55),
        "plaque": image_mat("plaque", "plaque_mingde.png", 0.55, 0.0, clip=True),
        "banner": image_mat("banner", "banner.png", 0.6, 0.0, clip=True),
        "bannerplain": color_mat("bannerplain", (0.48, 0.16, 0.58), 0.6, 0.0),
        "floor": color_mat("floor", (0.55, 0.52, 0.48), 0.85, 0.0),
        "tread": color_mat("tread", (0.75, 0.73, 0.68), 0.88, 0.0),
    }


def mingde_tiles():
    return {"glass": 1.6}


def run_one(key):
    new_scene()
    if key == "shop":
        build_shop()
        objs = bind(shop_materials(), shop_tiles())
        save_and_export(
            "shop_row",
            "7-ELEVEN 店铺排 978955521。临街折坡、店招和右侧楼梯按照片。背面和两端的外廊、窗、栏杆是按临街节奏估的，不挂店招。",
        )
        # save_and_export uses scene objects; pass objs for bbox via global? 
        # bind already linked them. Recompute from scene.
        _bbox("shop_row")
    elif key == "baicao":
        global FRAME
        FRAME = frame_baicao()
        build_dorm(
            [(-137.78, -348.38), (-126.90, -331.54), (-162.61, -308.46), (-173.49, -325.30)],
            "plaque_baicao.png",
            gable_sign=-1,
            tower_sign=-1,
            detail_sign=1,
            holes=True,
        )
        bind(dorm_materials("plaque_baicao.png"), dorm_tiles())
        save_and_export("baicaoyuan1", "百草园1 978955533。砖塔、小方洞和米色墙按照片。塔上窗按地面照片改成深色玻璃。背面和远端山墙按这一面估，不写园名，不加第二座塔。")
        _bbox("baicaoyuan1")
    elif key in ("maolin1", "maolin2", "maolin3"):
        spec = {
            # 朝西看：画面左是南。两座砖塔都靠中间院子，不在外侧。
            # 茂林园1 塔在东山墙北端，茂林园2 塔在东山墙南端。
            "maolin1": (
                [(-309.91, -270.72), (-253.15, -266.07), (-254.80, -245.88), (-311.56, -250.53)],
                "plaque_m1.png",
                1,
                1,
                "maolin1",
                "茂林园1 978955522。砖塔仍在东山墙北端。塔上窗按地面照片改成深色玻璃，框留在玻璃外。西端按这一面估，不写园名。",
            ),
            "maolin2": (
                [(-306.81, -318.76), (-250.06, -314.10), (-251.71, -293.91), (-308.46, -298.56)],
                "plaque_m2.png",
                -1,
                -1,
                "maolin2",
                "茂林园2 978955523。砖塔仍在东山墙南端，不和茂林园1对调。塔上窗按地面照片改成深色玻璃。西端是估测。",
            ),
            "maolin3": (
                [(-302.87, -367.05), (-246.12, -362.40), (-247.78, -342.20), (-304.53, -346.86)],
                "plaque_m3.png",
                -1,
                -1,
                "maolin3",
                "茂林园3 978955524。整栋没有地面照片，细部都是估测。砖塔仍在东山墙南端。塔上深色窗按茂林园1、2 估，不另写园名。",
            ),
        }[key]
        pts, plaque, detail, tower, stem, note = spec
        FRAME = frame_maolin(pts)
        build_dorm(pts, plaque, gable_sign=1, tower_sign=tower, detail_sign=detail, holes=False)
        bind(dorm_materials(plaque), dorm_tiles())
        save_and_export(stem, note)
        _bbox(stem)
    elif key == "mingde":
        build_mingde()
        bind(mingde_materials(), mingde_tiles())
        save_and_export(
            "mingde",
            "明德书院。曲屋顶玻璃亭，大约在 x=-268 z=-282.2，不是 OSM 轮廓。横幅「愿你在明哲」不是楼名。背面估测。",
        )
        _bbox("mingde")
    else:
        raise SystemExit("unknown " + key)


def _bbox(stem):
    xs, ys, zs, faces = [], [], [], 0
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH":
            continue
        faces += len(ob.data.polygons)
        for vt in ob.data.vertices:
            x, y, z = ob.matrix_world @ vt.co
            xs.append(x)
            zs.append(-y)
            ys.append(z)
    glb = os.path.join(ROOT, stem + ".glb")
    print(
        f"{stem} BBOX x {min(xs):.2f}..{max(xs):.2f}  z {min(zs):.2f}..{max(zs):.2f}  "
        f"y {min(ys):.2f}..{max(ys):.2f}  faces {faces}  bytes {os.path.getsize(glb)}"
    )


def main():
    make_textures()
    only = os.environ.get("ONLY", "").strip()
    keys = [only] if only else ["shop", "baicao", "maolin1", "maolin2", "maolin3", "mingde"]
    for key in keys:
        print("---", key)
        run_one(key)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
