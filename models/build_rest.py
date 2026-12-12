# 其余楼的 Blender 体量。Blender：X 东、Z 上、Y 北。导出米。
# 网格落在 campus.json 的现有轮廓上。没有牌匾的不写字。
# 照片没拍到的背面按看得见的同类立面简化，尺寸没有测绘。
import json
import math
import os
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.abspath(__file__))
CAMPUS = os.path.join(os.path.dirname(ROOT), "data", "campus.json")
SKIP = {"978955521", "978955522", "978955523", "978955524", "978955533", "978955559"}
BMS = {}


def P(x, z, w):
    return (x, -z, w)


def bm(name):
    if name not in BMS:
        BMS[name] = bmesh.new()
    return BMS[name]


def put(name, x, z, w, ax, az, bx, bz, su, sv, sw):
    if su < 0.02 or sv < 0.02 or sw < 0.02:
        return
    mesh = bm(name)
    res = bmesh.ops.create_cube(mesh, size=1.0)
    for vt in res["verts"]:
        lx, ly, lz = vt.co
        if abs(lx) > 2 or abs(ly) > 2 or abs(lz) > 2:
            continue
        wx = x + lx * su * ax + ly * sv * bx
        wz = z + lx * su * az + ly * sv * bz
        vt.co = Vector(P(wx, wz, w + lz * sw))


def ring(pts):
    out = []
    for p in pts:
        if not out or abs(p[0] - out[-1][0]) > 0.02 or abs(p[1] - out[-1][1]) > 0.02:
            out.append((p[0], p[1]))
    if len(out) > 1 and abs(out[0][0] - out[-1][0]) < 0.02 and abs(out[0][1] - out[-1][1]) < 0.02:
        out = out[:-1]
    return out


def centroid(pts):
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def edges_of(pts):
    cx, cz = centroid(pts)
    edges = []
    n = len(pts)
    for i, a in enumerate(pts):
        b = pts[(i + 1) % n]
        dx, dz = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dz)
        if L < 0.4:
            continue
        tx, tz = dx / L, dz / L
        nx, nz = -tz, tx
        mx, mz = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5
        if (mx - cx) * nx + (mz - cz) * nz < 0:
            nx, nz = -nx, -nz
        edges.append({"L": L, "tx": tx, "tz": tz, "nx": nx, "nz": nz, "mx": mx, "mz": mz, "a": a, "b": b})
    return edges


def obb(pts):
    edges = edges_of(pts)
    long = max(edges, key=lambda e: e["L"])
    ux, uz = long["tx"], long["tz"]
    vx, vz = -uz, ux
    us, vs = [], []
    for x, z in pts:
        us.append(x * ux + z * uz)
        vs.append(x * vx + z * vz)
    return ux, uz, vx, vz, min(us), max(us), min(vs), max(vs)


def xz(u, v, ux, uz, vx, vz):
    return u * ux + v * vx, u * uz + v * vz


def prism(name, pts, w0, w1):
    mesh = bm(name)
    area = 0.0
    for i, (x, z) in enumerate(pts):
        x2, z2 = pts[(i + 1) % len(pts)]
        area += x * z2 - x2 * z
    seq = list(pts if area > 0 else list(reversed(pts)))
    bot = [mesh.verts.new(P(x, z, w0)) for x, z in seq]
    top = [mesh.verts.new(P(x, z, w1)) for x, z in seq]
    faces = [mesh.faces.new(top), mesh.faces.new(list(reversed(bot)))]
    n = len(seq)
    for i in range(n):
        j = (i + 1) % n
        faces.append(mesh.faces.new((bot[i], bot[j], top[j], top[i])))
    mesh.normal_update()
    if faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def parapet(pts, h, name="coping"):
    for e in edges_of(pts):
        if e["L"] < 6:
            continue
        put(name, e["mx"] + e["nx"] * 0.05, e["mz"] + e["nz"] * 0.05, h + 0.28,
            e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.98, 0.42, 0.55)


def punched(pts, floors, fh, ww=1.15, wh=1.35, gap=3.3, y0=1.55, proud=0.06):
    for e in edges_of(pts):
        if e["L"] < 7:
            continue
        n = max(1, int(e["L"] / gap))
        for i in range(n):
            along = (i + 0.5) / n - 0.5
            span = e["L"] - 1.4
            ax = e["mx"] + e["tx"] * along * span
            az = e["mz"] + e["tz"] * along * span
            for f in range(floors):
                w = f * fh + y0
                put("frame", ax + e["nx"] * proud, az + e["nz"] * proud, w,
                    e["tx"], e["tz"], e["nx"], e["nz"], ww + 0.16, 0.05, wh + 0.16)
                put("glass", ax + e["nx"] * (proud + 0.03), az + e["nz"] * (proud + 0.03), w,
                    e["tx"], e["tz"], e["nx"], e["nz"], ww, 0.04, wh)


def bands(pts, floors, fh, band_h=0.7):
    for e in edges_of(pts):
        if e["L"] < 10:
            continue
        for f in range(floors):
            w = f * fh + fh * 0.55
            put("glass", e["mx"] + e["nx"] * 0.08, e["mz"] + e["nz"] * 0.08, w,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.86, 0.05, band_h)
            put("frame", e["mx"] + e["nx"] * 0.05, e["mz"] + e["nz"] * 0.05, w,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.9, 0.04, band_h + 0.12)


def gallery(pts, floors, fh):
    edges = edges_of(pts)
    long_cut = max(e["L"] for e in edges) * 0.62
    for e in edges:
        if e["L"] < long_cut:
            punched_edge(e, floors, fh)
            continue
        for f in range(1, floors):
            sw = f * fh
            put("slab", e["mx"] + e["nx"] * 0.7, e["mz"] + e["nz"] * 0.7, sw,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] - 0.6, 1.35, 0.2)
            for lift in (0.36, 0.7, 1.05):
                put("rail", e["mx"] + e["nx"] * 1.28, e["mz"] + e["nz"] * 1.28, sw + lift,
                    e["tx"], e["tz"], e["nx"], e["nz"], e["L"] - 1.0, 0.06, 0.05)
            posts = max(2, int(e["L"] / 3.4))
            for i in range(posts + 1):
                t = (i / posts - 0.5) * (e["L"] - 1.2)
                put("rail", e["mx"] + e["tx"] * t + e["nx"] * 1.28, e["mz"] + e["tz"] * t + e["nz"] * 1.28, sw + 0.58,
                    e["tx"], e["tz"], e["nx"], e["nz"], 0.06, 0.06, 1.12)
        for f in range(floors):
            w = f * fh + (1.15 if f == floors - 1 else 1.55)
            wh = 1.2 if f == floors - 1 else 1.55
            put("glass", e["mx"] + e["nx"] * 0.06, e["mz"] + e["nz"] * 0.06, w,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.82, 0.04, wh)


def punched_edge(e, floors, fh):
    n = max(1, int(e["L"] / 3.6))
    for i in range(n):
        t = ((i + 0.5) / n - 0.5) * (e["L"] - 1.2)
        for f in range(floors):
            w = f * fh + 1.55
            put("frame", e["mx"] + e["tx"] * t + e["nx"] * 0.06, e["mz"] + e["tz"] * t + e["nz"] * 0.06, w,
                e["tx"], e["tz"], e["nx"], e["nz"], 1.25, 0.05, 1.5)
            put("glass", e["mx"] + e["tx"] * t + e["nx"] * 0.09, e["mz"] + e["tz"] * t + e["nz"] * 0.09, w,
                e["tx"], e["tz"], e["nx"], e["nz"], 1.05, 0.04, 1.3)


def pv_grid(pts, h, coverage=0.7):
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    nu = max(2, int((u1 - u0) / 3.2))
    nv = max(2, int((v1 - v0) / 1.7))
    du, dv = (u1 - u0) * coverage / nu, (v1 - v0) * 0.72 / nv
    cu, cv = (u0 + u1) * 0.5, (v0 + v1) * 0.5
    for i in range(nu):
        for j in range(nv):
            u = cu + (i - (nu - 1) / 2) * du
            v = cv + (j - (nv - 1) / 2) * dv * 1.15
            x, z = xz(u, v, ux, uz, vx, vz)
            put("pv", x, z, h, ux, uz, vx, vz, du * 0.82, dv * 0.72, 0.06)


def folded_roof(pts, h, bays, rise):
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    nu, nv = bays * 8, 6
    mesh = bm("roof")
    grid = []
    for i in range(nu + 1):
        t = i / nu
        u = u0 + (u1 - u0) * t
        local = (t * bays) % 1.0
        tri = 1.0 - abs(2 * local - 1.0)
        hh = h + 0.35 + rise * tri
        row = []
        for j in range(nv + 1):
            v = v0 - 0.6 + (v1 - v0 + 1.2) * j / nv
            x, z = xz(u, v, ux, uz, vx, vz)
            row.append(mesh.verts.new(P(x, z, hh)))
        grid.append(row)
    faces = []
    for i in range(nu):
        for j in range(nv):
            faces.append(mesh.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])))
    mesh.normal_update()
    if faces and faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def pitched_roof(pts, h, rise):
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    mesh = bm("roof")
    nu = 10

    def row(v, hh):
        return [mesh.verts.new(P(*xz(u0 + (u1 - u0) * i / nu, v, ux, uz, vx, vz), hh)) for i in range(nu + 1)]

    a = row(v0 - 0.4, h + 0.2)
    b = row((v0 + v1) * 0.5, h + rise)
    c = row(v1 + 0.4, h + 0.2)
    faces = []
    for i in range(nu):
        faces.append(mesh.faces.new((a[i], a[i + 1], b[i + 1], b[i])))
        faces.append(mesh.faces.new((b[i], b[i + 1], c[i + 1], c[i])))
    mesh.normal_update()
    if faces and faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def vault_roof(pts, h, rise):
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    mesh = bm("roof")
    nu, nv = 8, 14
    grid = []
    for i in range(nu + 1):
        u = u0 + (u1 - u0) * i / nu
        row = []
        for j in range(nv + 1):
            t = j / nv
            v = v0 + (v1 - v0) * t
            hh = h + 0.25 + rise * math.sin(t * math.pi)
            x, z = xz(u, v, ux, uz, vx, vz)
            row.append(mesh.verts.new(P(x, z, hh)))
        grid.append(row)
    faces = []
    for i in range(nu):
        for j in range(nv):
            faces.append(mesh.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])))
    mesh.normal_update()
    if faces and faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def flat_roof(pts, h):
    prism("roof", pts, h - 0.05, h + 0.08)


def body(pts, h, wall="wall"):
    prism(wall, pts, 0.02, h)


def dorm(b):
    pts = ring(b["footprint"])
    h = b["height"]
    floors = b.get("levels") or 6
    fh = h / floors
    body(pts, h - 0.35, "wall")
    parapet(pts, h - 0.2)
    gallery(pts, floors, fh)
    flat_roof(pts, h - 0.15)
    pv_grid(pts, h + 0.05, 0.45)


def low_block(b, punched_gap=3.4):
    pts = ring(b["footprint"])
    h = float(b["height"])
    floors = b.get("levels") or 3
    fh = h / floors
    body(pts, h - 0.25, "wall")
    parapet(pts, h - 0.15)
    punched(pts, floors, fh, gap=punched_gap, y0=fh * 0.48, wh=min(1.4, fh * 0.46))
    flat_roof(pts, h - 0.05)


def ribbon(b, bays=5):
    pts = ring(b["footprint"])
    h = b["height"]
    floors = b.get("levels") or 5
    body(pts, h - 0.4, "wallpale")
    bands(pts, floors, h / floors, band_h=0.85)
    folded_roof(pts, h - 0.15, bays, 1.35)
    # 光伏顺着折坡，只铺深色条，分格没有实拍。
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    for i in range(bays):
        u = u0 + (u1 - u0) * (i + 0.5) / bays
        x, z = xz(u, (v0 + v1) * 0.5, ux, uz, vx, vz)
        put("pv", x, z, h + 1.15, ux, uz, vx, vz, (u1 - u0) / bays * 0.55, (v1 - v0) * 0.7, 0.05)


def teach_pitch(b):
    pts = ring(b["footprint"])
    h = b["height"]
    floors = b.get("levels") or 5
    body(pts, h - 0.55, "wallpale")
    bands(pts, floors, h / floors, band_h=0.72)
    pitched_roof(pts, h - 0.2, 2.4)
    pv_grid(pts, h + 1.7, 0.55)


def shangde_neighbor(b):
    pts = ring(b["footprint"])
    h = b["height"]
    floors = 5
    fh = h / floors
    body(pts, 3.3, "brick")
    body_upper_inset(pts, 3.3, h - 0.8)
    punched(pts, floors, fh, ww=1.6, wh=1.25, gap=4.6, y0=1.7, proud=0.04)
    vault_roof(pts, h - 0.35, 1.7)
    pv_grid(pts, h + 1.15, 0.62)


def body_upper_inset(pts, w0, w1):
    # 上层相对底层略收，用同一轮廓，只是略矮一截的浅色墙叠在砖基座上。
    prism("wallpale", pts, w0, w1)


def annex(b):
    pts = ring(b["footprint"])
    h = b["height"]
    floors = b.get("levels") or 5
    fh = h / floors
    body(pts, h - 0.3, "wallpale")
    punched(pts, floors, fh, ww=1.05, wh=1.15, gap=3.2, y0=1.5)
    flat_roof(pts, h)
    # 屋顶设备是航拍里的堆块，位置和个数是估的。
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    for i, (du, dv) in enumerate(((-0.2, 0.1), (0.15, -0.15), (0.05, 0.2))):
        u = (u0 + u1) * 0.5 + (u1 - u0) * du
        v = (v0 + v1) * 0.5 + (v1 - v0) * dv
        x, z = xz(u, v, ux, uz, vx, vz)
        put("equip", x, z, h + 0.7, ux, uz, vx, vz, 3.2, 2.2, 1.1)
    # 一条短边的台阶，朝向没有逐级测绘。
    e = max(edges_of(pts), key=lambda ed: ed["nz"])
    for s in range(5):
        put("tread", e["mx"] + e["nx"] * (1.1 + s * 0.38), e["mz"] + e["nz"] * (1.1 + s * 0.38), 0.1 + s * 0.16,
            e["tx"], e["tz"], e["nx"], e["nz"], min(e["L"] * 0.45, 8), 0.42, 0.16)


def library(b):
    pts = ring(b["footprint"])
    h = b["height"]
    body(pts, h - 0.4, "wallpale")
    # 朝湖的一侧（+Z，南）是玻璃幕墙和竖肋、宽台阶。其余面按侧面的浅色墙加不规则小窗，是估测。
    for e in edges_of(pts):
        if e["nz"] > 0.65 and e["L"] > 20:
            put("glass", e["mx"] + e["nx"] * 0.15, e["mz"] + e["nz"] * 0.15, h * 0.48,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.9, 0.08, h * 0.72)
            nfin = max(8, int(e["L"] / 3.1))
            for i in range(nfin):
                t = (i / (nfin - 1) - 0.5) * e["L"] * 0.88
                put("fin", e["mx"] + e["tx"] * t + e["nx"] * 0.45, e["mz"] + e["tz"] * t + e["nz"] * 0.45, h * 0.5,
                    e["tx"], e["tz"], e["nx"], e["nz"], 0.22, 0.7, h * 0.82)
            # 宽台阶做成实心踏步，不是一叠薄板。级数和平台进深是估的。斜面题字没看清，不写。
            for s in range(8):
                ht = 1.84 - s * 0.23
                put("tread", e["mx"] + e["nx"] * (1.6 + s * 0.95), e["mz"] + e["nz"] * (1.6 + s * 0.95), ht * 0.5,
                    e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.62, 1.0, ht)
            put("deck", e["mx"] + e["nx"] * 1.15, e["mz"] + e["nz"] * 1.15, 1.72,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.78, 3.6, 0.28)
        else:
            # 不规则小方窗，疏密是估的。
            n = max(2, int(e["L"] / 7))
            for i in range(n):
                t = (i / n - 0.45) * e["L"] * 0.8
                for f, ww in enumerate((0.7, 1.1, 0.55, 0.9)):
                    put("glass", e["mx"] + e["tx"] * (t + (i % 2) * 0.4) + e["nx"] * 0.06,
                        e["mz"] + e["tz"] * (t + (i % 2) * 0.4) + e["nz"] * 0.06,
                        3.2 + f * 4.1,
                        e["tx"], e["tz"], e["nx"], e["nz"], ww, 0.05, ww * 0.85)
    flat_roof(pts, h - 0.1)
    pv_grid(pts, h + 0.12, 0.82)
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    x, z = xz((u0 + u1) * 0.5, (v0 + v1) * 0.5, ux, uz, vx, vz)
    put("skylight", x, z, h + 0.85, ux, uz, vx, vz, (u1 - u0) * 0.62, 3.4, 0.7)
    put("glass", x, z, h + 1.25, ux, uz, vx, vz, (u1 - u0) * 0.55, 2.4, 0.08)


def tower(b):
    pts = ring(b["footprint"])
    h = b["height"]
    floors = 12
    fh = h / floors
    body(pts, h - 1.2, "wallpale")
    # 朝南的长边按航拍：约三分之一浅色常规窗，三分之二深色竖肋、窗凹进。其余面按常规窗简化。
    for e in edges_of(pts):
        south = e["nz"] > 0.5 and e["L"] > 20
        n = max(6, int(e["L"] / (2.2 if south else 3.2)))
        span = e["L"] - 1.2
        for i in range(n):
            t = (i + 0.5) / n - 0.5
            # 朝南看时画面左是浅色，右约三分之二是深色肋。切线正向在画面左侧。
            dark = south and i < n * 0.67
            for f in range(floors):
                w = f * fh + fh * 0.5
                put("glassd" if dark else "glass",
                    e["mx"] + e["tx"] * t * span + e["nx"] * (-0.22 if dark else 0.05),
                    e["mz"] + e["tz"] * t * span + e["nz"] * (-0.22 if dark else 0.05), w,
                    e["tx"], e["tz"], e["nx"], e["nz"], 1.05 if south else 1.35, 0.05, fh * 0.58)
            if dark:
                tpos = (i / n - 0.5) * span
                put("fin", e["mx"] + e["tx"] * tpos + e["nx"] * 0.42, e["mz"] + e["tz"] * tpos + e["nz"] * 0.42, h * 0.46,
                    e["tx"], e["tz"], e["nx"], e["nz"], 0.18, 0.7, h * 0.88)
        if south:
            # 浅色那一段用浅色墙面压住玻璃后面的深色体量感。
            put("wallpale", e["mx"] + e["tx"] * (span * 0.32) + e["nx"] * 0.02,
                e["mz"] + e["tz"] * (span * 0.32) + e["nz"] * 0.02, h * 0.48,
                e["tx"], e["tz"], e["nx"], e["nz"], span * 0.34, 0.12, h * 0.9)
    # 顶部开敞构架，不是实心帽子。
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    ztop = h + 0.2
    for u in (u0 + 0.6, u1 - 0.6):
        for v in (v0 + 0.6, v1 - 0.6):
            x, z = xz(u, v, ux, uz, vx, vz)
            put("framecol", x, z, ztop + 1.6, ux, uz, vx, vz, 0.45, 0.45, 3.2)
    put("beam", xz((u0 + u1) * 0.5, v0 + 0.6, ux, uz, vx, vz)[0], xz((u0 + u1) * 0.5, v0 + 0.6, ux, uz, vx, vz)[1],
        ztop + 3.1, ux, uz, vx, vz, (u1 - u0) - 0.8, 0.35, 0.35)
    put("beam", xz((u0 + u1) * 0.5, v1 - 0.6, ux, uz, vx, vz)[0], xz((u0 + u1) * 0.5, v1 - 0.6, ux, uz, vx, vz)[1],
        ztop + 3.1, ux, uz, vx, vz, (u1 - u0) - 0.8, 0.35, 0.35)
    put("beam", xz(u0 + 0.6, (v0 + v1) * 0.5, ux, uz, vx, vz)[0], xz(u0 + 0.6, (v0 + v1) * 0.5, ux, uz, vx, vz)[1],
        ztop + 3.1, vx, vz, ux, uz, (v1 - v0) - 0.8, 0.35, 0.35)
    put("beam", xz(u1 - 0.6, (v0 + v1) * 0.5, ux, uz, vx, vz)[0], xz(u1 - 0.6, (v0 + v1) * 0.5, ux, uz, vx, vz)[1],
        ztop + 3.1, vx, vz, ux, uz, (v1 - v0) - 0.8, 0.35, 0.35)


def gym(b):
    pts = ring(b["footprint"])
    h = b["height"]
    body(pts, h - 0.3, "wallpale")
    # 正面朝南，跑道在北侧背后。台阶和大玻璃在南边。屋顶北半光伏、南半浅色，分界是估的。
    for e in edges_of(pts):
        if e["nz"] > 0.7 and e["L"] > 25:
            put("glass", e["mx"] + e["nx"] * 0.08, e["mz"] + e["nz"] * 0.08, h * 0.55,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.48, 0.08, 2.6)
            for s in range(8):
                ht = 1.84 - s * 0.23
                put("tread", e["mx"] + e["nx"] * (1.5 + s * 0.9), e["mz"] + e["nz"] * (1.5 + s * 0.9), ht * 0.5,
                    e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.36, 0.95, ht)
            for side in (-1, 1):
                put("planter", e["mx"] + e["tx"] * side * e["L"] * 0.28 + e["nx"] * 3.2,
                    e["mz"] + e["tz"] * side * e["L"] * 0.28 + e["nz"] * 3.2, 0.45,
                    e["tx"], e["tz"], e["nx"], e["nz"], 6.5, 2.2, 0.9)
        elif abs(e["nx"]) > 0.6 and e["L"] > 20:
            # 两侧外挂楼梯，踏步数是估的。
            for s in range(9):
                ht = 0.45 + s * (h * 0.42 / 9)
                put("tread", e["mx"] + e["nx"] * (0.8 + (8 - s) * 0.42) + e["tx"] * (s - 4) * 0.05,
                    e["mz"] + e["nz"] * (0.8 + (8 - s) * 0.42) + e["tz"] * (s - 4) * 0.05,
                    ht * 0.5,
                    e["tx"], e["tz"], e["nx"], e["nz"], 2.2, 0.85, ht)
        elif e["L"] > 20:
            put("glass", e["mx"] + e["nx"] * 0.06, e["mz"] + e["nz"] * 0.06, h * 0.55,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.7, 0.05, 1.3)
    flat_roof(pts, h)
    # 正面朝南，屋顶前部（南半）光伏，后部浅色。分界没有实拍到厘米。
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    _, cz = centroid(pts)
    for i in range(7):
        for j in range(8):
            u = u0 + (u1 - u0) * (i + 0.5) / 7
            v = v0 + (v1 - v0) * (j + 0.5) / 8
            x, z = xz(u, v, ux, uz, vx, vz)
            if z < cz + 6:
                continue
            put("pv", x, z, h + 0.15, ux, uz, vx, vz, (u1 - u0) / 7 * 0.82, (v1 - v0) / 8 * 0.72, 0.05)


def membrane(b):
    pts = ring(b["footprint"])
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    arches = 5
    mesh = bm("membrane")
    nu = arches * 6
    grid = []
    for i in range(nu + 1):
        t = i / nu
        u = u0 + (u1 - u0) * t
        # 每一跨中间高
        local = (t * arches) % 1.0
        arch = math.sin(local * math.pi)
        row = []
        for j in range(9):
            tv = j / 8
            v = v0 + (v1 - v0) * tv
            edge = math.sin(tv * math.pi)
            hh = 1.2 + (b["height"] - 1.5) * edge * (0.55 + 0.45 * arch)
            x, z = xz(u, v, ux, uz, vx, vz)
            row.append(mesh.verts.new(P(x, z, hh)))
        grid.append(row)
    faces = []
    for i in range(nu):
        for j in range(8):
            faces.append(mesh.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])))
    mesh.normal_update()
    if faces and faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)
    # 拱脚一条浅色基座。
    prism("base", pts, 0.02, 1.15)


def badminton(b):
    pts = ring(b["footprint"])
    h = float(b["height"])
    body(pts, h - 1.6, "wallpale")
    for e in edges_of(pts):
        if e["L"] < 15:
            continue
        put("glass", e["mx"] + e["nx"] * 0.06, e["mz"] + e["nz"] * 0.06, h * 0.62,
            e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.8, 0.05, 1.6)
    vault_roof(pts, h - 1.2, 2.2)


def hall3(b):
    pts = ring(b["footprint"])
    h = float(b["height"])
    floors = b.get("levels") or 3
    body(pts, h - 0.2, "wallpale")
    bands(pts, floors, h / floors, band_h=0.8)
    flat_roof(pts, h)
    parapet(pts, h)


def color_mat(name, rgb, rough, metal, alpha=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = rough
    if "Metallic" in bsdf.inputs:
        bsdf.inputs["Metallic"].default_value = metal
    if alpha < 0.999:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"
    return mat


def finish(name, mat):
    mesh = BMS.get(name)
    if mesh is None or not mesh.faces:
        return
    me = bpy.data.meshes.new(name)
    mesh.to_mesh(me)
    mesh.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat)


def new_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    BMS.clear()


def export(stem, note):
    bpy.context.scene["note"] = note
    blend = os.path.join(ROOT, stem + ".blend")
    glb = os.path.join(ROOT, stem + ".glb")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    bpy.ops.export_scene.gltf(
        filepath=glb,
        export_format="GLB",
        export_apply=True,
        export_yup=True,
        export_texcoords=True,
        export_materials="EXPORT",
    )
    print("wrote", stem)


def materials(seed=0):
    shift = ((seed % 7) - 3) * 0.015
    return {
        "wall": color_mat("wall", (0.72 + shift, 0.7, 0.66), 0.86, 0.02),
        "wallpale": color_mat("wallpale", (0.82, 0.83, 0.82), 0.8, 0.02),
        "brick": color_mat("brick", (0.38, 0.28, 0.24), 0.88, 0.02),
        "glass": color_mat("glass", (0.55, 0.7, 0.82), 0.08, 0.15, alpha=0.45),
        "glassd": color_mat("glassd", (0.15, 0.2, 0.26), 0.12, 0.25, alpha=0.55),
        "frame": color_mat("frame", (0.86, 0.87, 0.86), 0.5, 0.05),
        "slab": color_mat("slab", (0.78, 0.78, 0.76), 0.84, 0.02),
        "rail": color_mat("rail", (0.35, 0.37, 0.4), 0.35, 0.7),
        "coping": color_mat("coping", (0.45, 0.46, 0.47), 0.7, 0.05),
        "roof": color_mat("roof", (0.55, 0.56, 0.57), 0.6, 0.08),
        "pv": color_mat("pv", (0.1, 0.13, 0.16), 0.35, 0.45),
        "fin": color_mat("fin", (0.22, 0.24, 0.27), 0.45, 0.3),
        "tread": color_mat("tread", (0.74, 0.72, 0.68), 0.88, 0.0),
        "planter": color_mat("planter", (0.62, 0.28, 0.22), 0.8, 0.0),
        "deck": color_mat("deck", (0.7, 0.69, 0.66), 0.85, 0.0),
        "skylight": color_mat("skylight", (0.82, 0.84, 0.86), 0.4, 0.2),
        "equip": color_mat("equip", (0.55, 0.56, 0.58), 0.6, 0.3),
        "framecol": color_mat("framecol", (0.75, 0.76, 0.78), 0.4, 0.45),
        "beam": color_mat("beam", (0.7, 0.72, 0.74), 0.4, 0.5),
        "membrane": color_mat("membrane", (0.93, 0.94, 0.95), 0.45, 0.02),
        "base": color_mat("base", (0.8, 0.81, 0.8), 0.8, 0.0),
    }


def stem_of(bid):
    if bid == "est-badminton-hall":
        return "badminton"
    return "b" + bid


def build_one(b):
    bid = b["id"]
    mass = b.get("massing")
    if bid in ("978955535", "978955536", "978955537", "978955538", "978955539", "978955540"):
        low_block(b, punched_gap=3.3)
        note = "东北三层。没有近景，只做点窗和女儿墙，不挂园名。开间是估测。"
    elif mass == "dorm_gallery" or (b.get("name") or "").find("宿舍") >= 0:
        dorm(b)
        note = "未具名宿舍。长边外廊、栏杆和层间板按西北宿舍的做法类推，没有园名。背面开间是估测。"
    elif bid == "978955552":
        low_block(b, punched_gap=4.6)
        note = "西侧低层大屋。两层点窗，没有近景，不开店招。窗距是估测。"
    elif bid in ("978955542", "978955543", "978955544", "978955549", "978955550"):
        ribbon(b, bays=5 if bid != "978955550" else 4)
        note = "折板光伏和横向窗带，按航拍里教学楼和图书馆南侧一排。屋面分格没有实拍。不挂编号。"
    elif bid in ("978955546", "978955547", "978955548"):
        teach_pitch(b)
        note = "斜屋顶教学楼。窗带和屋脊按航拍类推，细部是估测。不挂园名。"
    elif mass == "shangde_neighbor":
        shangde_neighbor(b)
        note = "尚德园组团邻栋。浅拱光伏、底层深色砖、凹窗。没有牌匾，不编号。柱距和拱高是估测。"
    elif mass == "annex_punched" or bid == "978955541":
        annex(b)
        note = "折角附楼。浅色墙点窗、屋顶设备。台阶朝南是按湖的方向估的。"
    elif mass == "library_hetian" or bid == "978955551":
        library(b)
        note = "贺田图书馆。朝湖一侧玻璃幕墙、竖肋、宽台阶和平台；屋顶光伏和中央天窗。侧面小窗是估测。馆名不改。"
    elif mass == "lake_tower" or bid == "978955545":
        tower(b)
        note = "湖边塔楼。长边约三分之一浅色窗、三分之二深色竖肋，顶部开敞构架。另一面按这一面简化。层高按 43 米均分，是估测。"
    elif mass == "gym_hall" or bid == "978955564":
        gym(b)
        note = "体育馆。南面大台阶和中段横向玻璃，屋顶北半光伏。台阶宽度和光伏分界是估测。"
    elif mass == "membrane_arch" or bid == "978955561":
        membrane(b)
        note = "白色拱形膜结构。拱数按航拍形体估，不是测绘。名称仍是推定。"
    elif mass == "light_hall" or bid == "est-badminton-hall":
        badminton(b)
        note = "羽毛球馆。高侧窗和浅拱顶，按航拍形体，细部是估测。名称不改。"
    elif bid == "978955560":
        hall3(b)
        note = "南侧三层未具名。横向窗带，没有牌匾。开间是估测。"
    else:
        low_block(b)
        note = "没有单独近景，按层数做点窗。估测。"
    return note


def main():
    data = json.load(open(CAMPUS, encoding="utf-8"))
    only = os.environ.get("ONLY", "").strip()
    buildings = [b for b in data["buildings"] if b["id"] not in SKIP]
    if only:
        buildings = [b for b in buildings if b["id"] == only or stem_of(b["id"]) == only]
    for b in buildings:
        new_scene()
        note = build_one(b)
        mats = materials(seed=sum(ord(c) for c in b["id"]))
        for name, mat in mats.items():
            finish(name, mat)
        export(stem_of(b["id"]), note + " id=" + b["id"])
    print("done", len(buildings))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
