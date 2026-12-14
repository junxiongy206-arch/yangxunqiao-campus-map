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


def outside_dist(pts, x, z):
    """点在轮廓外为正，内为负。用来把铺出缺角的屋面收回来。"""
    n = 0
    best = 1e9
    m = len(pts)
    for i, a in enumerate(pts):
        b = pts[(i + 1) % m]
        if (a[1] > z) != (b[1] > z):
            xint = a[0] + (z - a[1]) / (b[1] - a[1]) * (b[0] - a[0])
            if x < xint:
                n += 1
        dx, dz = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dz * dz or 1.0
        t = max(0.0, min(1.0, ((x - a[0]) * dx + (z - a[1]) * dz) / L2))
        d = math.hypot(x - (a[0] + t * dx), z - (a[1] + t * dz))
        if d < best:
            best = d
    return -best if n % 2 == 1 else best


def clamp_outside(pts, x, z, margin=0.7):
    """把伸到轮廓外太远的点收回檐口。贴在墙上的出挑留下。"""
    d = outside_dist(pts, x, z)
    if d <= margin:
        return x, z
    best = 1e9
    px, pz = x, z
    m = len(pts)
    for i, a in enumerate(pts):
        b = pts[(i + 1) % m]
        dx, dz = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dz * dz or 1.0
        t = max(0.0, min(1.0, ((x - a[0]) * dx + (z - a[1]) * dz) / L2))
        qx, qz = a[0] + t * dx, a[1] + t * dz
        dist = math.hypot(x - qx, z - qz)
        if dist < best:
            best = dist
            px, pz = qx, qz
    vx, vz = x - px, z - pz
    L = math.hypot(vx, vz) or 1.0
    return px + vx / L * margin, pz + vz / L * margin


def face_on_building(pts, coords, margin=1.15):
    cx = sum(p[0] for p in coords) / len(coords)
    cz = sum(p[1] for p in coords) / len(coords)
    return outside_dist(pts, cx, cz) < margin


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
            end_facade(e, floors, fh)
            continue
        for f in range(1, floors):
            sw = f * fh
            put("slab", e["mx"] + e["nx"] * 0.85, e["mz"] + e["nz"] * 0.85, sw,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] - 0.4, 1.75, 0.38)
            for lift in (0.4, 0.82, 1.22):
                put("rail", e["mx"] + e["nx"] * 1.62, e["mz"] + e["nz"] * 1.62, sw + lift,
                    e["tx"], e["tz"], e["nx"], e["nz"], e["L"] - 0.8, 0.1, 0.08)
            posts = max(2, int(e["L"] / 3.2))
            for i in range(posts + 1):
                t = (i / posts - 0.5) * (e["L"] - 1.0)
                put("rail", e["mx"] + e["tx"] * t + e["nx"] * 1.62, e["mz"] + e["tz"] * t + e["nz"] * 1.62, sw + 0.68,
                    e["tx"], e["tz"], e["nx"], e["nz"], 0.1, 0.1, 1.3)
        # 端部楼梯间是估的，航拍里宿舍短边有竖向体块。
        put("frame", e["mx"] + e["tx"] * (e["L"] * 0.46), e["mz"] + e["tz"] * (e["L"] * 0.46), floors * fh * 0.48,
            e["tx"], e["tz"], e["nx"], e["nz"], 2.6, 1.35, floors * fh * 0.92)
        # 廊后的门窗。开间约 3.4 米，按百草园1、茂林园外廊估，没有这栋近景。
        bay_openings(e, floors, fh)


def bay_openings(e, floors, fh):
    """外廊内侧一排门窗。底层略高，当门；上层是窗。间距是估测。"""
    nwin = max(4, int(e["L"] / 3.4))
    span = e["L"] - 1.8
    ww = min(1.55, span / nwin * 0.62)
    for i in range(nwin):
        t = ((i + 0.5) / nwin - 0.5) * span
        ax = e["mx"] + e["tx"] * t
        az = e["mz"] + e["tz"] * t
        for f in range(floors):
            if f == 0:
                w, wh = 1.25, 2.05
            elif f == floors - 1:
                w, wh = f * fh + 1.05, 1.15
            else:
                w, wh = f * fh + 1.55, 1.5
            put("frame", ax + e["nx"] * 0.2, az + e["nz"] * 0.2, w,
                e["tx"], e["tz"], e["nx"], e["nz"], ww + 0.52, 0.14, wh + 0.42)
            put("glassd", ax + e["nx"] * 0.3, az + e["nz"] * 0.3, w,
                e["tx"], e["tz"], e["nx"], e["nz"], ww, 0.05, wh)
            put("frame", ax + e["nx"] * 0.34, az + e["nz"] * 0.34, w,
                e["tx"], e["tz"], e["nx"], e["nz"], 0.09, 0.06, wh * 0.82)
            put("frame", ax + e["nx"] * 0.34, az + e["nz"] * 0.34, w,
                e["tx"], e["tz"], e["nx"], e["nz"], ww * 0.7, 0.06, 0.08)


def end_facade(e, floors, fh):
    """短边和背面。窗、柱、檐口按同栋主立面的开间做。没有这面近景，是估测。"""
    n = max(2, int(max(e["L"], 4) / 3.4))
    span = max(e["L"] - 1.0, 2.2)
    ww = min(1.55, span / n * 0.62)
    for i in range(n + 1):
        t = (i / n - 0.5) * span
        put("framecol", e["mx"] + e["tx"] * t + e["nx"] * 0.42, e["mz"] + e["tz"] * t + e["nz"] * 0.42,
            floors * fh * 0.48, e["tx"], e["tz"], e["nx"], e["nz"], 0.42, 0.5, floors * fh * 0.92)
    for i in range(n):
        t = ((i + 0.5) / n - 0.5) * span
        ax = e["mx"] + e["tx"] * t
        az = e["mz"] + e["tz"] * t
        for f in range(floors):
            if f == 0:
                w, wh = 1.25, 2.05
            elif f == floors - 1:
                w, wh = f * fh + 1.05, 1.15
            else:
                w, wh = f * fh + 1.55, 1.5
            put("frame", ax + e["nx"] * 0.2, az + e["nz"] * 0.2, w,
                e["tx"], e["tz"], e["nx"], e["nz"], ww + 0.5, 0.14, wh + 0.4)
            put("glassd", ax + e["nx"] * 0.3, az + e["nz"] * 0.3, w,
                e["tx"], e["tz"], e["nx"], e["nz"], ww, 0.05, wh)
            put("frame", ax + e["nx"] * 0.34, az + e["nz"] * 0.34, w,
                e["tx"], e["tz"], e["nx"], e["nz"], 0.09, 0.06, wh * 0.82)
    put("slab", e["mx"] + e["nx"] * 0.55, e["mz"] + e["nz"] * 0.55, floors * fh - 0.15,
        e["tx"], e["tz"], e["nx"], e["nz"], e["L"] + 0.6, 1.15, 0.28)


def end_facade_rich(e, floors, fh):
    """没有外廊的一侧。窗框、窗台、檐口。没有照片，开间按外廊约 3.6 米估。"""
    n = max(2, int(max(e["L"], 4) / 3.6))
    span = max(e["L"] - 1.2, 2.2)
    ww = min(1.65, span / n * 0.55)
    for i in range(n + 1):
        t = (i / n - 0.5) * span
        put("framecol", e["mx"] + e["tx"] * t + e["nx"] * 0.46, e["mz"] + e["tz"] * t + e["nz"] * 0.46,
            floors * fh * 0.48, e["tx"], e["tz"], e["nx"], e["nz"], 0.46, 0.55, floors * fh * 0.94)
    for i in range(n):
        t = ((i + 0.5) / n - 0.5) * span
        ax = e["mx"] + e["tx"] * t
        az = e["mz"] + e["tz"] * t
        for f in range(floors):
            if f == 0:
                w, wh = 1.35, 2.05
            elif f == floors - 1:
                w, wh = f * fh + 1.05, 1.2
            else:
                w, wh = f * fh + 1.5, 1.45
            put("slab", ax + e["nx"] * 0.32, az + e["nz"] * 0.32, w - wh * 0.5 - 0.08,
                e["tx"], e["tz"], e["nx"], e["nz"], ww + 0.55, 0.48, 0.14)
            put("frame", ax + e["nx"] * 0.16, az + e["nz"] * 0.16, w,
                e["tx"], e["tz"], e["nx"], e["nz"], ww + 0.48, 0.16, wh + 0.36)
            put("glassd", ax + e["nx"] * 0.34, az + e["nz"] * 0.34, w,
                e["tx"], e["tz"], e["nx"], e["nz"], ww * 0.92, 0.08, wh * 0.86)
            put("frame", ax + e["nx"] * 0.42, az + e["nz"] * 0.42, w,
                e["tx"], e["tz"], e["nx"], e["nz"], 0.08, 0.06, wh * 0.72)
            put("frame", ax + e["nx"] * 0.28, az + e["nz"] * 0.28, w + wh * 0.5 + 0.06,
                e["tx"], e["tz"], e["nx"], e["nz"], ww + 0.6, 0.2, 0.12)
    put("slab", e["mx"] + e["nx"] * 0.6, e["mz"] + e["nz"] * 0.6, floors * fh - 0.02,
        e["tx"], e["tz"], e["nx"], e["nz"], max(e["L"] - 0.4, 1.5), 1.3, 0.32)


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
    coords = []
    for i in range(nu + 1):
        t = i / nu
        u = u0 + (u1 - u0) * t
        local = (t * bays) % 1.0
        tri = 1.0 - abs(2 * local - 1.0)
        hh = h + 0.35 + rise * tri
        row = []
        poss = []
        for j in range(nv + 1):
            v = v0 - 0.6 + (v1 - v0 + 1.2) * j / nv
            x, z = clamp_outside(pts, *xz(u, v, ux, uz, vx, vz))
            row.append(mesh.verts.new(P(x, z, hh)))
            poss.append((x, z))
        grid.append(row)
        coords.append(poss)
    faces = []
    for i in range(nu):
        for j in range(nv):
            quad = (coords[i][j], coords[i][j + 1], coords[i + 1][j + 1], coords[i + 1][j])
            if not face_on_building(pts, quad):
                continue
            faces.append(mesh.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])))
    mesh.normal_update()
    if faces and faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def pitched_roof(pts, h, rise):
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    mesh = bm("roof")
    nu = 10

    def row(v, hh):
        verts, poss = [], []
        for i in range(nu + 1):
            x, z = clamp_outside(pts, *xz(u0 + (u1 - u0) * i / nu, v, ux, uz, vx, vz))
            verts.append(mesh.verts.new(P(x, z, hh)))
            poss.append((x, z))
        return verts, poss

    a, ap = row(v0 - 0.4, h + 0.2)
    b, bp = row((v0 + v1) * 0.5, h + rise)
    c, cp = row(v1 + 0.4, h + 0.2)
    faces = []
    for i in range(nu):
        if face_on_building(pts, (ap[i], ap[i + 1], bp[i + 1], bp[i])):
            faces.append(mesh.faces.new((a[i], a[i + 1], b[i + 1], b[i])))
        if face_on_building(pts, (bp[i], bp[i + 1], cp[i + 1], cp[i])):
            faces.append(mesh.faces.new((b[i], b[i + 1], c[i + 1], c[i])))
    mesh.normal_update()
    if faces and faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def vault_roof(pts, h, rise):
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    mesh = bm("roof")
    nu, nv = 8, 14
    grid = []
    coords = []
    for i in range(nu + 1):
        u = u0 + (u1 - u0) * i / nu
        row = []
        poss = []
        for j in range(nv + 1):
            t = j / nv
            v = v0 + (v1 - v0) * t
            hh = h + 0.25 + rise * math.sin(t * math.pi)
            x, z = clamp_outside(pts, *xz(u, v, ux, uz, vx, vz))
            row.append(mesh.verts.new(P(x, z, hh)))
            poss.append((x, z))
        grid.append(row)
        coords.append(poss)
    faces = []
    for i in range(nu):
        for j in range(nv):
            quad = (coords[i][j], coords[i][j + 1], coords[i + 1][j + 1], coords[i + 1][j])
            if not face_on_building(pts, quad):
                continue
            faces.append(mesh.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])))
    mesh.normal_update()
    if faces and faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def pitch_skin(pts, h, rise, n=4):
    """分缝和光伏贴在坡面上，高度跟 pitched_roof 同一条折线，不悬在檐口上。"""
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)

    def hh_at(t):
        dist = abs(t - 0.5) * 2.0
        return (h + rise) * (1.0 - dist) + (h + 0.2) * dist

    steps = 12
    for i in range(n + 1):
        u = u0 + (u1 - u0) * i / max(n, 1)
        for j in range(steps):
            t = (j + 0.5) / steps
            v = v0 + (v1 - v0) * t
            x, z = xz(u, v, ux, uz, vx, vz)
            if outside_dist(pts, x, z) > 0.85:
                continue
            put("coping", x, z, hh_at(t) + 0.05, vx, vz, ux, uz, (v1 - v0) / steps * 0.9, 0.14, 0.07)
    for i in range(6):
        u = u0 + (u1 - u0) * (i + 0.5) / 6
        for t in (0.28, 0.72):
            v = v0 + (v1 - v0) * t
            x, z = xz(u, v, ux, uz, vx, vz)
            if outside_dist(pts, x, z) > 0.4:
                continue
            # 深色块是光伏，贴在坡面上，不挖洞，也不悬空。
            put("pv", x, z, hh_at(t) + 0.05, ux, uz, vx, vz, (u1 - u0) / 6 * 0.42, (v1 - v0) * 0.07, 0.05)


def vault_skin(pts, h, rise, n=5):
    """分缝和光伏贴在拱面上。h、rise 与 vault_roof 相同。"""
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)

    def hh(t):
        return h + 0.25 + rise * math.sin(t * math.pi)

    steps = 10
    for i in range(n + 1):
        u = u0 + (u1 - u0) * i / max(n, 1)
        for j in range(steps):
            t = (j + 0.5) / steps
            v = v0 + (v1 - v0) * t
            x, z = xz(u, v, ux, uz, vx, vz)
            if outside_dist(pts, x, z) > 0.9:
                continue
            put("coping", x, z, hh(t) + 0.05, vx, vz, ux, uz, (v1 - v0) / steps * 0.85, 0.14, 0.07)
    for i in range(5):
        u = u0 + (u1 - u0) * (i + 0.5) / 5
        for t in (0.32, 0.68):
            v = v0 + (v1 - v0) * t
            x, z = xz(u, v, ux, uz, vx, vz)
            if outside_dist(pts, x, z) > 0.45:
                continue
            put("pv", x, z, hh(t) + 0.04, ux, uz, vx, vz, (u1 - u0) / 5 * 0.4, (v1 - v0) * 0.07, 0.04)


def roof_seams(pts, h, n=4):
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    steps = 8
    for i in range(n + 1):
        u = u0 + (u1 - u0) * i / max(n, 1)
        for j in range(steps):
            tv = (j + 0.5) / steps
            v = v0 + (v1 - v0) * tv
            x, z = xz(u, v, ux, uz, vx, vz)
            if outside_dist(pts, x, z) > 0.8:
                continue
            put("coping", x, z, h, vx, vz, ux, uz, (v1 - v0) / steps * 0.8, 0.18, 0.14)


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


def low_gallery(b):
    pts = ring(b["footprint"])
    h = float(b["height"])
    floors = b.get("levels") or 3
    fh = h / floors
    body(pts, h - 0.45, "wall")
    parapet(pts, h - 0.15)
    edges = edges_of(pts)
    if b["id"] == "978955552":
        # 原来只在最长一边做栏杆，东南侧看着像悬在半面平墙上。四边都加阳台板，栏杆落在板上。没有近景，是估测。
        for e in edges:
            gallery_one(e, floors, fh, deep=True)
    else:
        # 只在最长的一侧做外廊。哪一侧没有近景，是估测。
        longest = max(edges, key=lambda e: e["L"])
        gallery_one(longest, floors, fh)
        rich = b["id"] in ("978955535", "978955536", "978955537", "978955538", "978955539", "978955540")
        for e in edges:
            if e is longest:
                continue
            if rich:
                end_facade_rich(e, floors, fh)
            else:
                end_facade(e, floors, fh)
    flat_roof(pts, h - 0.05)
    put_eave(pts, h)


def put_eave(pts, h):
    pts = ring(pts)
    if len(pts) == 4:
        ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
        x, z = xz((u0 + u1) * 0.5, (v0 + v1) * 0.5, ux, uz, vx, vz)
        put("slab", x, z, h + 0.15, ux, uz, vx, vz, (u1 - u0) + 1.2, (v1 - v0) + 1.2, 0.22)
        return
    # 缺角轮廓不用一整块外接矩形，否则挑板会脱开墙，铺过空地。
    for e in edges_winding(pts):
        if e["L"] < 4:
            continue
        put("slab", e["mx"] + e["nx"] * 0.4, e["mz"] + e["nz"] * 0.4, h + 0.12,
            e["tx"], e["tz"], e["nx"], e["nz"], e["L"] - 0.3, 0.85, 0.2)


def gallery_one(e, floors, fh, deep=False):
    reach = 2.2 if deep else 1.6
    rail_at = 1.7 if deep else 1.5
    thick = 0.48 if deep else 0.32
    for f in range(1, floors):
        sw = f * fh
        put("slab", e["mx"] + e["nx"] * (reach * 0.5), e["mz"] + e["nz"] * (reach * 0.5), sw,
            e["tx"], e["tz"], e["nx"], e["nz"], e["L"] - 0.4, reach, thick)
        for lift in (0.42, 0.78, 1.12):
            put("rail", e["mx"] + e["nx"] * rail_at, e["mz"] + e["nz"] * rail_at, sw + lift,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] - 0.8, 0.09, 0.07)
        posts = max(2, int(e["L"] / 3.4))
        for i in range(posts + 1):
            t = (i / posts - 0.5) * (e["L"] - 1.0)
            put("rail", e["mx"] + e["tx"] * t + e["nx"] * rail_at, e["mz"] + e["tz"] * t + e["nz"] * rail_at, sw + 0.62,
                e["tx"], e["tz"], e["nx"], e["nz"], 0.09, 0.09, 1.15)
    bay_openings(e, floors, fh)


def low_block(b, punched_gap=3.4):
    pts = ring(b["footprint"])
    h = float(b["height"])
    floors = b.get("levels") or 3
    fh = h / floors
    body(pts, h - 0.25, "wall")
    parapet(pts, h - 0.15)
    punched(pts, floors, fh, gap=punched_gap, y0=fh * 0.48, wh=min(1.4, fh * 0.46))
    flat_roof(pts, h - 0.05)


def edges_winding(pts):
    """外法线按轮廓绕向，不按质心。凹多边形用质心会把某一面的窗翻进墙里。"""
    pts = ring(pts)
    area = 0.0
    for i, a in enumerate(pts):
        b = pts[(i + 1) % len(pts)]
        area += a[0] * b[1] - b[0] * a[1]
    sign = 1.0 if area > 0 else -1.0
    edges = []
    n = len(pts)
    for i, a in enumerate(pts):
        b = pts[(i + 1) % n]
        dx, dz = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dz)
        if L < 0.4:
            continue
        tx, tz = dx / L, dz / L
        # 正面积时室内在行进方向左侧，外法线是右侧 (dz, -dx)。
        if sign > 0:
            nx, nz = dz / L, -dx / L
        else:
            nx, nz = -dz / L, dx / L
        mx, mz = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5
        edges.append({"L": L, "tx": tx, "tz": tz, "nx": nx, "nz": nz, "mx": mx, "mz": mz, "a": a, "b": b})
    return edges


def column_facade(pts, floors, fh, bay=6.2, winding=False, clear=False, pane="panedark"):
    edges = edges_winding(pts) if winding else edges_of(pts)
    if not edges:
        return
    for e in edges:
        n = max(2, int(max(e["L"], bay) / bay))
        span = e["L"] - 0.8
        for i in range(n + 1):
            t = (i / n - 0.5) * span
            put("framecol", e["mx"] + e["tx"] * t + e["nx"] * 0.48,
                e["mz"] + e["tz"] * t + e["nz"] * 0.48, floors * fh * 0.48,
                e["tx"], e["tz"], e["nx"], e["nz"], 0.48, 0.62, floors * fh * 0.92)
        for i in range(n):
            tc = ((i + 0.5) / n - 0.5) * span
            bayw = span / n * 0.7
            for f in range(floors):
                w = f * fh + fh * 0.55
                wh = fh * (0.5 if clear else 0.4)
                wx = e["mx"] + e["tx"] * tc + e["nx"] * 0.16
                wz = e["mz"] + e["tz"] * tc + e["nz"] * 0.16
                if clear:
                    # 窗框探出墙面，玻璃在框外，中挺能在中距离看见。开间仍按柱距。
                    put("frame", wx, wz, w, e["tx"], e["tz"], e["nx"], e["nz"], bayw + 0.42, 0.16, wh + 0.32)
                    gx = wx + e["nx"] * 0.16
                    gz = wz + e["nz"] * 0.16
                    put(pane, gx, gz, w, e["tx"], e["tz"], e["nx"], e["nz"], bayw * 0.82, 0.07, wh * 0.78)
                    put("frame", gx + e["nx"] * 0.06, gz + e["nz"] * 0.06, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], 0.1, 0.06, wh * 0.66)
                    put("frame", gx + e["nx"] * 0.06, gz + e["nz"] * 0.06, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], bayw * 0.66, 0.06, 0.09)
                else:
                    put(pane, wx, wz, w, e["tx"], e["tz"], e["nx"], e["nz"], bayw, 0.06, wh)
                    put("frame", wx, wz, w, e["tx"], e["tz"], e["nx"], e["nz"], bayw + 0.14, 0.05, wh + 0.12)
                    for sgn in (-1, 1):
                        put("frame", wx + e["tx"] * sgn * bayw * 0.22, wz + e["nz"] * 0.02, w,
                            e["tx"], e["tz"], e["nx"], e["nz"], 0.06, 0.07, wh * 0.9)
                    put("frame", wx, wz + e["nz"] * 0.02, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], bayw * 0.86, 0.07, 0.055)
        for f in range(floors):
            put("slab", e["mx"] + e["nx"] * 0.42, e["mz"] + e["nz"] * 0.42, f * fh + 0.12,
                e["tx"], e["tz"], e["nx"], e["nz"], span + 0.4, 0.95, 0.26)
        put("slab", e["mx"] + e["nx"] * 0.7, e["mz"] + e["nz"] * 0.7, floors * fh - 0.2,
            e["tx"], e["tz"], e["nx"], e["nz"], e["L"] + 1.2, 1.4, 0.32)


def roof_pv_strips(pts, h, bays, rise, wave=False):
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    nu, nv = bays * 4, 5
    for i in range(nu):
        t = (i + 0.5) / nu
        local = (t * bays) % 1.0
        if wave:
            tri = 0.5 + 0.5 * math.sin(local * math.pi * 2.0)
        else:
            tri = 1.0 - abs(2 * local - 1.0)
        hh = h + 0.55 + rise * tri
        u = u0 + (u1 - u0) * t
        if tri > 0.86:
            steps = 8
            for j in range(steps):
                tv = (j + 0.5) / steps
                v = v0 + (v1 - v0) * tv
                x, z = xz(u, v, ux, uz, vx, vz)
                if outside_dist(pts, x, z) > 0.9:
                    continue
                put("coping", x, z, hh + 0.12, vx, vz, ux, uz, (v1 - v0) / steps * 0.85, 0.18, 0.12)
        # 坡的下半留浅灰瓦，光伏只铺在坡上段，避免整片死黑。
        if tri < 0.72:
            continue
        v = v0 + (v1 - v0) * 0.5
        x, z = xz(u, v, ux, uz, vx, vz)
        if outside_dist(pts, x, z) > 0.5:
            continue
        put("pv", x, z, hh + 0.04, ux, uz, vx, vz, (u1 - u0) / nu * 0.46, (v1 - v0) * 0.18, 0.04)


def ribbon(b, bays=4, wave=False, rise=3.1):
    pts = ring(b["footprint"])
    h = b["height"]
    floors = b.get("levels") or 5
    fh = h / max(floors, 1)
    body(pts, h - 0.8, "wallpale")
    column_facade(pts, floors, fh, bay=6.0, clear=True)
    if wave:
        wave_roof(pts, h - 0.35, bays, rise)
    else:
        folded_roof(pts, h - 0.35, bays, rise)
    roof_pv_strips(pts, h - 0.35, bays, rise, wave=wave)


def wave_roof(pts, h, bays, rise):
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    nu, nv = bays * 10, 6
    mesh = bm("roof")
    grid = []
    coords = []
    for i in range(nu + 1):
        t = i / nu
        u = u0 + (u1 - u0) * t
        local = (t * bays) % 1.0
        tri = 0.5 + 0.5 * math.sin(local * math.pi * 2.0)
        hh = h + 0.35 + rise * tri
        row = []
        poss = []
        for j in range(nv + 1):
            v = v0 - 0.8 + (v1 - v0 + 1.6) * j / nv
            x, z = clamp_outside(pts, *xz(u, v, ux, uz, vx, vz))
            row.append(mesh.verts.new(P(x, z, hh)))
            poss.append((x, z))
        grid.append(row)
        coords.append(poss)
    faces = []
    for i in range(nu):
        for j in range(nv):
            quad = (coords[i][j], coords[i][j + 1], coords[i + 1][j + 1], coords[i + 1][j])
            if not face_on_building(pts, quad):
                continue
            faces.append(mesh.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])))
    mesh.normal_update()
    if faces and faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)


def teach_pitch(b):
    pts = ring(b["footprint"])
    h = b["height"]
    floors = b.get("levels") or 5
    fh = h / max(floors, 1)
    body(pts, h - 1.1, "wallpale")
    # 978955548 是凹折角。质心法线会把东南侧中间那面的柱窗翻进墙里，看着是一块实墙。
    # 548 的柱和分格窗保持原样。546、547 同一开间，只把窗框和中挺加厚，让横带能看出分格。
    # 548 的分格和浅玻璃保持原样。其余同开间的楼把发淡的半透明玻璃换成实色深玻璃。
    column_facade(
        pts, floors, fh, bay=7.2,
        winding=(b["id"] == "978955548"),
        clear=(b["id"] != "978955548"),
        pane="glass" if b["id"] == "978955548" else "panedark",
    )
    pitched_roof(pts, h - 0.45, 1.55)
    # 光伏和分缝贴在坡上。凹折角的屋面只留在轮廓上，不把外接矩形铺过缺角。
    pitch_skin(pts, h - 0.45, 1.55)


def shangde_neighbor(b):
    pts = ring(b["footprint"])
    h = b["height"]
    floors = 5
    fh = h / floors
    body(pts, 3.2, "brick")
    body_upper_inset(pts, 3.2, h - 1.4)
    column_facade(pts, floors, fh, bay=5.4)
    vault_roof(pts, h - 0.7, 1.45)
    vault_skin(pts, h - 0.7, 1.45)


def body_upper_inset(pts, w0, w1):
    # 上层相对底层略收，用同一轮廓，只是略矮一截的浅色墙叠在砖基座上。
    prism("wallpale", pts, w0, w1)


def annex(b):
    pts = ring(b["footprint"])
    h = b["height"]
    floors = b.get("levels") or 5
    fh = h / floors
    body(pts, h - 0.8, "wallpale")
    column_facade(pts, floors, fh, bay=4.8, clear=True)
    prism("roof", pts, h - 0.15, h + 0.2)
    put_eave(pts, h + 0.05)
    roof_seams(pts, h + 0.45, 4)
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
    body(pts, h - 0.3, "wallpale")
    for e in edges_of(pts):
        if e["nz"] > 0.65 and e["L"] > 20:
            gw = e["L"] * 0.9
            gh = h * 0.66
            gc = 6.6 + gh * 0.5
            over = 2.85
            # 上层整面玻璃出挑，底层退在后面。竖向分格比上一版密。
            put("glassdark", e["mx"] + e["nx"] * over, e["mz"] + e["nz"] * over, gc,
                e["tx"], e["tz"], e["nx"], e["nz"], gw, 0.9, gh)
            put("glassd", e["mx"] + e["nx"] * 0.04, e["mz"] + e["nz"] * 0.04, 2.15,
                e["tx"], e["tz"], e["nx"], e["nz"], gw * 0.9, 0.08, 3.6)
            top = gc + gh * 0.5
            bot = gc - gh * 0.5
            for yy, th in ((top, 0.62), (bot, 0.48)):
                put("frame", e["mx"] + e["nx"] * (over + 0.55), e["mz"] + e["nz"] * (over + 0.55), yy,
                    e["tx"], e["tz"], e["nx"], e["nz"], gw + 1.6, 0.55, th)
            nfin = max(18, int(gw / 2.05))
            for i in range(nfin):
                t = (i / (nfin - 1) - 0.5) * gw
                put("frame", e["mx"] + e["tx"] * t + e["nx"] * (over + 0.55), e["mz"] + e["tz"] * t + e["nz"] * (over + 0.55), gc,
                    e["tx"], e["tz"], e["nx"], e["nz"], 0.12, 0.38, gh + 0.15)
            nb = max(4, int(gh / 2.8))
            for k in range(1, nb):
                yy = bot + gh * k / nb
                put("frame", e["mx"] + e["nx"] * (over + 0.5), e["mz"] + e["nz"] * (over + 0.5), yy,
                    e["tx"], e["tz"], e["nx"], e["nz"], gw, 0.32, 0.1)
            put("deck", e["mx"] + e["nx"] * 4.2, e["mz"] + e["nz"] * 4.2, 1.45,
                e["tx"], e["tz"], e["nx"], e["nz"], gw * 0.92, 8.2, 0.4)
            for s in range(8):
                ht = 1.6 - s * 0.2
                put("tread", e["mx"] + e["nx"] * (8.6 + s * 1.05), e["mz"] + e["nz"] * (8.6 + s * 1.05), ht * 0.5,
                    e["tx"], e["tz"], e["nx"], e["nz"], gw * 0.7, 1.1, ht)
            for i in range(6):
                t = (i / 5 - 0.5) * gw * 0.72
                put("rail", e["mx"] + e["tx"] * t + e["nx"] * 3.4, e["mz"] + e["tz"] * t + e["nz"] * 3.4, 2.3,
                    e["tx"], e["tz"], e["nx"], e["nz"], 0.12, 0.12, 2.2)
                put("canopy", e["mx"] + e["tx"] * t + e["nx"] * 3.4, e["mz"] + e["tz"] * t + e["nz"] * 3.4, 3.45,
                    e["tx"], e["tz"], e["nx"], e["nz"], 2.4, 2.4, 0.08)
        else:
            # 侧面和背面没有近景，按正面的层高做一排分格窗，间距是估测。
            n = max(3, int(e["L"] / 4.4))
            for i in range(n):
                t = ((i + 0.5) / n - 0.5) * (e["L"] - 2.0)
                for f in range(5):
                    w = 3.4 + f * 3.5
                    wx = e["mx"] + e["tx"] * t
                    wz = e["mz"] + e["tz"] * t
                    # 浅色框突出墙面，近景能看见。侧面和背面没有近景，间距是估测。
                    put("frame", wx + e["nx"] * 0.16, wz + e["nz"] * 0.16, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], 2.15, 0.14, 2.05)
                    put("darkclad", wx + e["nx"] * 0.34, wz + e["nz"] * 0.34, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], 1.4, 0.1, 1.25)
                    put("frame", wx + e["nx"] * 0.42, wz + e["nz"] * 0.42, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], 0.1, 0.06, 1.15)
                    put("frame", wx + e["nx"] * 0.42, wz + e["nz"] * 0.42, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], 1.2, 0.06, 0.1)
    flat_roof(pts, h - 0.05)
    pv_grid(pts, h + 0.18, 0.86)
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    x, z = xz((u0 + u1) * 0.5, (v0 + v1) * 0.5, ux, uz, vx, vz)
    put("skylight", x, z, h + 0.95, ux, uz, vx, vz, (u1 - u0) * 0.66, 4.2, 0.9)
    put("glass", x, z, h + 1.45, ux, uz, vx, vz, (u1 - u0) * 0.58, 2.8, 0.1)


def tower(b):
    pts = ring(b["footprint"])
    h = b["height"]
    floors = 12
    fh = h / floors
    body(pts, h - 0.8, "wallpale")
    for e in edges_of(pts):
        south = e["nz"] > 0.5 and e["L"] > 20
        n = max(8, int(e["L"] / (2.15 if south else 3.0)))
        span = e["L"] - 0.8
        rx, rz = e["nz"], -e["nx"]
        if south:
            # 右侧深色肋。左侧不另加实墙板，否则会把常规窗盖住。
            put("darkclad", e["mx"] + rx * (span / 6) + e["nx"] * 0.08, e["mz"] + rz * (span / 6) + e["nz"] * 0.08, h * 0.48,
                e["tx"], e["tz"], e["nx"], e["nz"], span * 0.66, 0.22, h * 0.9)
        for i in range(n):
            t = (i + 0.5) / n - 0.5
            wx = e["mx"] + e["tx"] * t * span
            wz = e["mz"] + e["tz"] * t * span
            along = (wx - e["mx"]) * rx + (wz - e["mz"]) * rz
            light = south and along < -span / 6.0
            dark = south and not light
            for f in range(floors):
                w = f * fh + fh * 0.55
                if dark:
                    put("glassd", wx + e["nx"] * (-0.05), wz + e["nz"] * (-0.05), w,
                        e["tx"], e["tz"], e["nx"], e["nz"], 0.95, 0.06, fh * 0.55)
                elif light:
                    put("glass", wx + e["nx"] * 0.28, wz + e["nz"] * 0.28, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], 1.35, 0.05, fh * 0.58)
                    put("frame", wx + e["nx"] * 0.34, wz + e["nz"] * 0.34, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], 1.57, 0.05, fh * 0.7)
                else:
                    # 另外三面没有近景。深色窗洞外套浅色框，边宽能在近景里看见。间距按朝南浅色窗估。
                    ww = 1.2
                    wh = fh * 0.55
                    put("frame", wx + e["nx"] * 0.14, wz + e["nz"] * 0.14, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], ww + 0.55, 0.14, wh + 0.5)
                    put("darkclad", wx + e["nx"] * 0.3, wz + e["nz"] * 0.3, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], ww, 0.1, wh)
                    put("frame", wx + e["nx"] * 0.38, wz + e["nz"] * 0.38, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], 0.1, 0.06, wh * 0.8)
                    put("frame", wx + e["nx"] * 0.38, wz + e["nz"] * 0.38, w,
                        e["tx"], e["tz"], e["nx"], e["nz"], ww * 0.7, 0.06, 0.1)
            if dark:
                put("fin", wx + e["nx"] * 0.55, wz + e["nz"] * 0.55, h * 0.48,
                    e["tx"], e["tz"], e["nx"], e["nz"], 0.28, 0.85, h * 0.92)
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    ztop = h + 0.4
    cols = []
    for u in (u0 + 0.8, (u0 + u1) * 0.5, u1 - 0.8):
        for v in (v0 + 0.8, (v0 + v1) * 0.5, v1 - 0.8):
            if abs(u - (u0 + u1) * 0.5) < 1 and abs(v - (v0 + v1) * 0.5) < 1:
                continue
            x, z = xz(u, v, ux, uz, vx, vz)
            cols.append((x, z))
            put("framecol", x, z, ztop + 2.2, ux, uz, vx, vz, 0.55, 0.55, 4.4)
    put("beam", xz((u0 + u1) * 0.5, v0 + 0.8, ux, uz, vx, vz)[0], xz((u0 + u1) * 0.5, v0 + 0.8, ux, uz, vx, vz)[1],
        ztop + 4.2, ux, uz, vx, vz, (u1 - u0) - 1.0, 0.45, 0.45)
    put("beam", xz((u0 + u1) * 0.5, v1 - 0.8, ux, uz, vx, vz)[0], xz((u0 + u1) * 0.5, v1 - 0.8, ux, uz, vx, vz)[1],
        ztop + 4.2, ux, uz, vx, vz, (u1 - u0) - 1.0, 0.45, 0.45)
    put("beam", xz(u0 + 0.8, (v0 + v1) * 0.5, ux, uz, vx, vz)[0], xz(u0 + 0.8, (v0 + v1) * 0.5, ux, uz, vx, vz)[1],
        ztop + 4.2, vx, vz, ux, uz, (v1 - v0) - 1.0, 0.45, 0.45)
    put("beam", xz(u1 - 0.8, (v0 + v1) * 0.5, ux, uz, vx, vz)[0], xz(u1 - 0.8, (v0 + v1) * 0.5, ux, uz, vx, vz)[1],
        ztop + 4.2, vx, vz, ux, uz, (v1 - v0) - 1.0, 0.45, 0.45)
    put("beam", xz((u0 + u1) * 0.5, (v0 + v1) * 0.5, ux, uz, vx, vz)[0], xz((u0 + u1) * 0.5, (v0 + v1) * 0.5, ux, uz, vx, vz)[1],
        ztop + 4.2, ux, uz, vx, vz, (u1 - u0) * 0.7, 0.35, 0.35)


def gym(b):
    pts = ring(b["footprint"])
    h = b["height"]
    body(pts, h - 0.25, "stone")
    for e in edges_of(pts):
        if e["nz"] > 0.7 and e["L"] > 25:
            put("stone", e["mx"] + e["nx"] * 0.35, e["mz"] + e["nz"] * 0.35, 1.3,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.96, 1.1, 2.6)
            put("glassdark", e["mx"] + e["nx"] * 0.55, e["mz"] + e["nz"] * 0.55, h * 0.62,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.46, 0.2, 3.4)
            put("glassdark", e["mx"] + e["nx"] * 0.5, e["mz"] + e["nz"] * 0.5, h * 0.38,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.7, 0.12, 1.15)
            glass_half = e["L"] * 0.24
            for side in (-1, 1):
                for k in range(10):
                    t = side * (glass_half + 0.55 + k * 0.62)
                    if abs(t) > e["L"] * 0.47:
                        break
                    put("frame", e["mx"] + e["tx"] * t + e["nx"] * 0.48, e["mz"] + e["tz"] * t + e["nz"] * 0.48, h * 0.52,
                        e["tx"], e["tz"], e["nx"], e["nz"], 0.16, 0.38, h * 0.8)
                nstep = 16
                rise_s = (h * 0.62) / nstep
                run = 0.32
                width = 2.05
                along = side * e["L"] * 0.40
                for s in range(nstep):
                    out = 1.15 + s * run
                    top = 0.2 + s * rise_s
                    put("tread", e["mx"] + e["tx"] * along + e["nx"] * out,
                        e["mz"] + e["tz"] * along + e["nz"] * out, top - 0.06,
                        e["tx"], e["tz"], e["nx"], e["nz"], width, run * 0.9, 0.12)
                for edge in (-width * 0.46, width * 0.46):
                    for s in range(0, nstep, 2):
                        out = 1.15 + s * run
                        top = 0.2 + s * rise_s
                        put("rail", e["mx"] + e["tx"] * (along + edge) + e["nx"] * out,
                            e["mz"] + e["tz"] * (along + edge) + e["nz"] * out, top + 0.48,
                            e["tx"], e["tz"], e["nx"], e["nz"], 0.07, 0.07, 0.95)
                    for s in range(nstep - 1):
                        out = 1.15 + (s + 0.5) * run
                        top = 0.2 + (s + 0.5) * rise_s + 0.92
                        put("rail", e["mx"] + e["tx"] * (along + edge) + e["nx"] * out,
                            e["mz"] + e["tz"] * (along + edge) + e["nz"] * out, top,
                            e["tx"], e["tz"], e["nx"], e["nz"], 0.06, run * 0.95, 0.05)
            for s in range(8):
                ht = 1.7 - s * 0.21
                put("tread", e["mx"] + e["nx"] * (2.2 + s * 1.0), e["mz"] + e["nz"] * (2.2 + s * 1.0), ht * 0.5,
                    e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.28, 1.05, ht)
            for side in (-1, 1):
                put("planter", e["mx"] + e["tx"] * side * e["L"] * 0.22 + e["nx"] * 4.5,
                    e["mz"] + e["tz"] * side * e["L"] * 0.22 + e["nz"] * 4.5, 0.55,
                    e["tx"], e["tz"], e["nx"], e["nz"], 8.0, 2.4, 1.1)
        else:
            # 东西山墙和背面。竖向分格用更深的柱色，窗框突出墙面。没有这几面的近景，是估测。
            n = max(3, int(e["L"] / 4.8))
            span = e["L"] - 1.2
            for i in range(n + 1):
                t = (i / n - 0.5) * span
                put("framecol", e["mx"] + e["tx"] * t + e["nx"] * 0.5, e["mz"] + e["tz"] * t + e["nz"] * 0.5, h * 0.52,
                    e["tx"], e["tz"], e["nx"], e["nz"], 0.32, 0.55, h * 0.82)
            for i in range(n):
                t = ((i + 0.5) / n - 0.5) * span
                for wy, wh in ((h * 0.38, 1.15), (h * 0.62, 2.4)):
                    wx = e["mx"] + e["tx"] * t
                    wz = e["mz"] + e["tz"] * t
                    bw = span / n * 0.5
                    put("frame", wx + e["nx"] * 0.18, wz + e["nz"] * 0.18, wy,
                        e["tx"], e["tz"], e["nx"], e["nz"], bw + 0.42, 0.14, wh + 0.36)
                    put("darkclad", wx + e["nx"] * 0.36, wz + e["nz"] * 0.36, wy,
                        e["tx"], e["tz"], e["nx"], e["nz"], bw, 0.1, wh)
                    put("frame", wx + e["nx"] * 0.44, wz + e["nz"] * 0.44, wy,
                        e["tx"], e["tz"], e["nx"], e["nz"], 0.1, 0.06, wh * 0.72)
            put("slab", e["mx"] + e["nx"] * 0.7, e["mz"] + e["nz"] * 0.7, h - 0.1,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] + 0.8, 1.3, 0.28)
    flat_roof(pts, h + 0.05)
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    _, cz = centroid(pts)
    zmax = max(p[1] for p in pts)
    for i in range(8):
        for j in range(6):
            u = u0 + (u1 - u0) * (i + 0.5) / 8
            v = v0 + (v1 - v0) * (j + 0.5) / 6
            x, z = xz(u, v, ux, uz, vx, vz)
            if z < (cz + zmax) * 0.5:
                continue
            put("pv", x, z, h + 0.28, ux, uz, vx, vz, (u1 - u0) / 8 * 0.86, (v1 - v0) / 6 * 0.72, 0.08)


def membrane(b):
    pts = ring(b["footprint"])
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    arches = 6
    mesh = bm("membrane")
    nu = arches * 14
    grid = []
    for i in range(nu + 1):
        t = i / nu
        u = u0 + (u1 - u0) * t
        local = (t * arches) % 1.0
        arch = math.sin(local * math.pi)
        row = []
        for j in range(12):
            tv = j / 11
            v = v0 + (v1 - v0) * tv
            edge = math.sin(tv * math.pi)
            hh = 0.8 + (b["height"] - 1.2) * edge * (0.25 + 0.75 * arch)
            x, z = xz(u, v, ux, uz, vx, vz)
            row.append(mesh.verts.new(P(x, z, hh)))
        grid.append(row)
    faces = []
    for i in range(nu):
        for j in range(11):
            faces.append(mesh.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j])))
    mesh.normal_update()
    if faces and faces[0].normal.z < 0:
        bmesh.ops.reverse_faces(mesh, faces=faces)
    prism("base", pts, 0.02, 1.4)

    def seam(u_frac, arch_factor):
        # 分缝贴在膜面上。高度和膜网格同一公式，不悬在拱谷上方，也不伸出裙边。
        u = u0 + (u1 - u0) * u_frac
        steps = 18
        for j in range(steps):
            tv = 0.08 + 0.84 * (j + 0.5) / steps
            v = v0 + (v1 - v0) * tv
            edge = math.sin(tv * math.pi)
            hh = 0.8 + (b["height"] - 1.2) * edge * (0.25 + 0.75 * arch_factor)
            x, z = xz(u, v, ux, uz, vx, vz)
            put("framecol", x, z, hh + 0.05, vx, vz, ux, uz, (v1 - v0) / steps * 0.92, 0.14, 0.08)

    for a in range(arches + 1):
        seam(a / arches, 0.0)
    for a in range(arches):
        seam((a + 0.5) / arches, 1.0)
    # 端部：柱、两排窗和檐口。拱的跨数仍是估测。
    nend = 8
    for v, sgn in ((v0, -1), (v1, 1)):
        span_u = u1 - u0
        bay = span_u / nend
        for i in range(nend + 1):
            u = u0 + span_u * i / nend
            x, z = xz(u, v + sgn * 0.55, ux, uz, vx, vz)
            put("framecol", x, z, 2.3, ux, uz, vx, vz, 0.45, 0.45, 4.6)
        xm, zm = xz((u0 + u1) * 0.5, v + sgn * 0.7, ux, uz, vx, vz)
        put("beam", xm, zm, 4.55, ux, uz, vx, vz, span_u * 0.96, 0.55, 0.4)
        for i in range(nend):
            u = u0 + span_u * (i + 0.5) / nend
            x, z = xz(u, v + sgn * 0.7, ux, uz, vx, vz)
            for wy, wh in ((2.15, 1.7), (3.55, 1.15)):
                put("darkclad", x, z, wy, ux, uz, vx, vz, bay * 0.58, 0.16, wh)
                put("frame", x, z, wy, ux, uz, vx, vz, bay * 0.58 + 0.24, 0.12, wh + 0.2)


def badminton(b):
    pts = ring(b["footprint"])
    h = float(b["height"])
    body(pts, h * 0.72, "stone")
    column_facade(pts, 2, h * 0.36, bay=8.0)
    for e in edges_of(pts):
        if e["L"] < 40:
            # 端部开口。没有近景，宽度按长边的横带估。
            n = max(2, int(e["L"] / 6.5))
            span = e["L"] - 2.0
            for i in range(n):
                t = ((i + 0.5) / n - 0.5) * span
                wx = e["mx"] + e["tx"] * t
                wz = e["mz"] + e["tz"] * t
                wy, wh = h * 0.46, h * 0.4
                bw = span / n * 0.58
                put("frame", wx + e["nx"] * 0.16, wz + e["nz"] * 0.16, wy,
                    e["tx"], e["tz"], e["nx"], e["nz"], bw + 0.4, 0.16, wh + 0.36)
                put("darkclad", wx + e["nx"] * 0.34, wz + e["nz"] * 0.34, wy,
                    e["tx"], e["tz"], e["nx"], e["nz"], bw, 0.1, wh)
                put("frame", wx + e["nx"] * 0.42, wz + e["nz"] * 0.42, wy,
                    e["tx"], e["tz"], e["nx"], e["nz"], 0.1, 0.06, wh * 0.7)
                put("slab", wx + e["nx"] * 0.28, wz + e["nz"] * 0.28, wy - wh * 0.55,
                    e["tx"], e["tz"], e["nx"], e["nz"], bw + 0.3, 0.42, 0.12)
            put("slab", e["mx"] + e["nx"] * 0.6, e["mz"] + e["nz"] * 0.6, h * 0.74,
                e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.96, 1.15, 0.28)
            continue
        # 柱面上原来的玻璃是半透明浅色，会把后面的深色洗白。长边再罩一层不透明深玻璃，框留在玻璃后面露边。
        n = max(2, int(max(e["L"], 8.0) / 8.0))
        span = e["L"] - 0.8
        bw = span / n * 0.7
        fh = h * 0.36
        for i in range(n):
            t = ((i + 0.5) / n - 0.5) * span
            wx = e["mx"] + e["tx"] * t
            wz = e["mz"] + e["tz"] * t
            for f in range(2):
                wy = f * fh + fh * 0.55
                wh = fh * 0.5
                put("frame", wx + e["nx"] * 0.22, wz + e["nz"] * 0.22, wy,
                    e["tx"], e["tz"], e["nx"], e["nz"], bw + 0.55, 0.14, wh + 0.28)
                put("darkclad", wx + e["nx"] * 0.42, wz + e["nz"] * 0.42, wy,
                    e["tx"], e["tz"], e["nx"], e["nz"], bw + 0.22, 0.1, wh * 0.86)
                put("frame", wx + e["nx"] * 0.5, wz + e["nz"] * 0.5, wy,
                    e["tx"], e["tz"], e["nx"], e["nz"], 0.1, 0.05, wh * 0.7)
        put("slab", e["mx"] + e["nx"] * 0.65, e["mz"] + e["nz"] * 0.65, h * 0.78,
            e["tx"], e["tz"], e["nx"], e["nz"], e["L"] * 0.98, 1.2, 0.3)
    vault_roof(pts, h * 0.78, 3.8)
    ux, uz, vx, vz, u0, u1, v0, v1 = obb(pts)
    # 墙只到拱脚下面。从端部看，拱下是透空。补到拱曲线，端部带框开口仍留在下面。
    end_mesh = bm("stone")
    end_faces = []
    for u_end, outward in ((u0, -1.0), (u1, 1.0)):
        u = u_end - outward * 0.2
        steps = 28
        base = h * 0.70
        cols = []
        for j in range(steps + 1):
            t = j / steps
            v = v0 + (v1 - v0) * t
            hh = h * 0.78 + 0.25 + 3.8 * math.sin(t * math.pi)
            x, z = xz(u, v, ux, uz, vx, vz)
            cols.append((
                end_mesh.verts.new(P(x, z, base)),
                end_mesh.verts.new(P(x, z, max(hh, base + 0.08))),
            ))
        for j in range(steps):
            bot, top = cols[j]
            bot2, top2 = cols[j + 1]
            end_faces.append(end_mesh.faces.new((bot, top, top2, bot2)))
    end_mesh.normal_update()
    if end_faces:
        nrm = end_faces[0].normal
        # 第一块在 u0，朝外是 -u。法线若朝里就翻面。
        out_x, out_y = -ux, uz
        if nrm.x * out_x + nrm.y * out_y < 0:
            bmesh.ops.reverse_faces(end_mesh, faces=end_faces)
    for i in range(7):
        u = u0 + (u1 - u0) * (i + 0.5) / 7
        # 只留在拱冠。靠檐口的短条会在侧影上探出屋面，看着像悬空。
        steps = 10
        for j in range(steps):
            t = 0.28 + 0.44 * (j + 0.5) / steps
            v = v0 + (v1 - v0) * t
            hh = h * 0.78 + 0.25 + 3.8 * math.sin(t * math.pi)
            x, z = xz(u, v, ux, uz, vx, vz)
            # 顶面贴在拱面上。再抬高就会在侧影上变成悬空短线。
            put("coping", x, z, hh - 0.015, vx, vz, ux, uz, (v1 - v0) / steps * 1.02, 0.1, 0.025)


def hall3(b):
    pts = ring(b["footprint"])
    h = float(b["height"])
    floors = b.get("levels") or 3
    fh = h / floors
    body(pts, h - 0.6, "wallpale")
    column_facade(pts, floors, fh, bay=4.6, clear=True)
    pitched_roof(pts, h - 0.2, 2.4)
    pitch_skin(pts, h - 0.2, 2.4)
    put_eave(pts, h - 0.15)
    parapet(pts, h - 0.3)


def color_mat(name, rgb, rough, metal, alpha=1.0, emit=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = rough
    if "Metallic" in bsdf.inputs:
        bsdf.inputs["Metallic"].default_value = metal
    if emit > 0 and "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*rgb, 1)
        bsdf.inputs["Emission Strength"].default_value = emit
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
        "panedark": color_mat("panedark", (0.12, 0.15, 0.18), 0.2, 0.15),
        "glassd": color_mat("glassd", (0.15, 0.2, 0.26), 0.12, 0.25, alpha=0.55),
        "frame": color_mat("frame", (0.86, 0.87, 0.86), 0.5, 0.05),
        "slab": color_mat("slab", (0.78, 0.78, 0.76), 0.84, 0.02),
        "rail": color_mat("rail", (0.35, 0.37, 0.4), 0.35, 0.7),
        "coping": color_mat("coping", (0.45, 0.46, 0.47), 0.7, 0.05),
        "roof": color_mat("roof", (0.9, 0.91, 0.9), 0.62, 0.02, emit=0.42),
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
        "glassdark": color_mat("glassdark", (0.12, 0.16, 0.2), 0.08, 0.35, alpha=0.72),
        "darkclad": color_mat("darkclad", (0.16, 0.18, 0.22), 0.55, 0.08),
        "stone": color_mat("stone", (0.84, 0.85, 0.84), 0.78, 0.02),
        "canopy": color_mat("canopy", (0.92, 0.9, 0.84), 0.7, 0.0),
    }


def stem_of(bid):
    if bid == "est-badminton-hall":
        return "badminton"
    return "b" + bid


def build_one(b):
    bid = b["id"]
    mass = b.get("massing")
    if bid in ("978955535", "978955536", "978955537", "978955538", "978955539", "978955540"):
        low_gallery(b)
        note = "东北三层。外廊只在最长一侧，朝向是估测。另外几面有窗框、窗台和檐口，开间约 3.6 米，是估测。不挂园名。"
    elif mass == "dorm_gallery" or (b.get("name") or "").find("宿舍") >= 0:
        dorm(b)
        note = "未具名宿舍。外廊后的门窗按百草园1、茂林园约 3.4 米开间估测，不挂园名。短边窗也是估测。"
    elif bid == "978955552":
        low_gallery(b)
        note = "西侧低层大屋。四边都有带板的外廊，栏杆落在板上。没有近景，是估测。不开店招，不挂名。"
    elif bid in ("978955542", "978955543", "978955544", "978955549", "978955550"):
        kind = {
            "978955542": (4, False, 1.45),
            "978955543": (3, True, 1.25),
            "978955544": (5, False, 1.4),
            "978955549": (4, True, 1.3),
            "978955550": (3, False, 1.5),
        }[bid]
        ribbon(b, bays=kind[0], wave=kind[1], rise=kind[2])
        note = "浅灰分段坡屋顶，坡上段有光伏。柱距不变。窗玻璃改成不透明深色，避免半透明浅玻璃把横带洗白。缺角处屋面不铺出墙外。分跨没有逐栋测绘。尚学园不编号。窗色是估测。"
    elif bid in ("978955546", "978955547", "978955548"):
        teach_pitch(b)
        note = "斜屋顶教学楼。光伏贴在坡面上。978955548 的柱窗和收回后的屋面不改。546、547 同一开间，窗玻璃改成不透明深色。不挂园名。窗色是估测。"
    elif mass == "shangde_neighbor":
        shangde_neighbor(b)
        note = "尚德园组团邻栋。浅拱上的光伏贴在拱面，缺角处的屋面收回。柱距不改，窗玻璃从半透明浅色改成不透明深色。没有牌匾，不编号。柱距、拱高和窗色是估测。"
    elif mass == "annex_punched" or bid == "978955541":
        annex(b)
        note = "折角附楼。柱距不变，窗玻璃改成不透明深色。屋顶设备和朝南台阶不改。台阶朝向是按湖估的。窗色是估测。"
    elif mass == "library_hetian" or bid == "978955551":
        library(b)
        note = "贺田图书馆。朝湖幕墙、台阶和平台不改。侧面和背面的小窗加了浅色框，间距是估测。题字不写。"
    elif mass == "lake_tower" or bid == "978955545":
        tower(b)
        note = "湖边塔楼。朝南左侧约三分之一是浅色墙和常规窗，右侧深色竖肋，顶部开敞构架。另外三面是深色窗洞加浅色框，间距按朝南浅色窗估。层高按 43 米均分，是估测。"
    elif mass == "gym_hall" or bid == "978955564":
        gym(b)
        note = "体育馆。南面台阶、横玻璃和外楼梯不改。背面和山墙的深色窗加了浅色框和竖向分格，是估测。"
    elif mass == "membrane_arch" or bid == "978955561":
        membrane(b)
        note = "白色拱形膜结构。拱上的深色分缝贴在膜面上，不悬空。六跨是估测。名称仍是推定。"
    elif mass == "light_hall" or bid == "est-badminton-hall":
        badminton(b)
        note = "羽毛球馆。长边上下两道用实色深玻璃盖住发淡的柱面窗，浅色框留在玻璃外圈。端部带框开口和拱端保留。轮廓不改。没有这面近景，细部是估测。"
    elif bid == "978955560":
        hall3(b)
        note = "南侧三层未具名。窗玻璃改成不透明深色，分缝贴在坡面上。没有牌匾。开间、窗色和屋脊分缝是估测。"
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
