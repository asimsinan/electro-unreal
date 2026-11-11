# U79: the shops' insides seen through their glass fronts, by kind, built and rendered in Blender (no photographs, no
# downloads): a room 3.8 m wide, 5 m deep, 3 m tall behind the glass, with what that kind of shop has in it, lit by its
# ceiling lights, seen from the pavement 3 m out at 1.2 m up. Each picture is the glass front's own size in the façade
# kit's shop bay (make_facade_tex.py: x 30-994, y 335-1024 of 1024, a bay 4 m wide and 3.6 m tall: 3.77 x 2.42 m).
# Kinds: market, firin, kafe, restoran, giyim, eczane, kuyumcu, ofis, kuafor, telefon, kitap (each in two variants,
# their goods, colours and layout drawn from another seed); the closed shutter is drawn in make_facade_tex.py.
# Writes Import/facades/interiors/<kind>_<variant>.png (964 x 689).
# Run: /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/make_shop_interiors.py [-- kind ...]
import math
import os
import random
import sys

import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "facades", "interiors")
os.makedirs(OUT, exist_ok=True)
KINDS = ["market", "firin", "kafe", "restoran", "giyim", "eczane", "kuyumcu", "ofis", "kuafor", "telefon", "kitap"]
ONLY = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
W, D, H = 3.8, 5.0, 3.0  # the room: x across, y in from the glass, z up
GW, GH = 3.77, 2.42  # the glass


def reset():
    MATS.clear()  # (the materials go with the scene)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 64
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 964, 689
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = -.7  # (the lit rooms behind dark glass: at 0 the white shops washed out)
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.0
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        sc.cycles.device = "GPU"
    except Exception:
        pass
    return sc


MATS = {}
VARIANT = 0


def pick(options):  # the variant's own choice (the two variants of a kind never alike)
    return options[VARIANT % len(options)]




def mat(rgb, rough=.6, metal=0., emit=0., glass=False):
    key = (tuple(round(c, 3) for c in rgb), round(rough, 2), metal, emit, glass)
    if key in MATS:
        return MATS[key]
    m = bpy.data.materials.new("m%d" % len(MATS))
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*rgb, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if emit:
        p.inputs["Emission Color"].default_value = (*rgb, 1)
        p.inputs["Emission Strength"].default_value = emit
    if glass:
        p.inputs["Transmission Weight"].default_value = 1.0
        p.inputs["Roughness"].default_value = .02
    MATS[key] = m
    return m


def box(x, y, z, sx, sy, sz, m, rot=0.):
    """A box from its foot's middle (x, y, z) and its size."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + sz / 2), rotation=(0, 0, rot))
    o = bpy.context.object
    o.scale = (sx, sy, sz)
    o.data.materials.append(m)
    return o


def cyl(x, y, z, r, h, m, verts=24):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=h, location=(x, y, z + h / 2))
    o = bpy.context.object
    bpy.ops.object.shade_smooth()
    o.data.materials.append(m)
    return o


def ball(x, y, z, r, m, sz=1.):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=r, location=(x, y, z))
    o = bpy.context.object
    bpy.ops.object.shade_smooth()
    o.scale = (1, 1, sz)
    o.data.materials.append(m)
    return o


def light(x, y, z, power, size=.6, col=(1, .95, .88)):
    lamp = bpy.data.lights.new("l", "AREA")
    lamp.energy, lamp.size, lamp.color = power, size, col
    o = bpy.data.objects.new("l", lamp)
    o.location = (x, y, z)
    bpy.context.scene.collection.objects.link(o)


def room(wall, floor, ceil=(.85, .85, .83), warm=False, lights=3, power=140):
    box(0, D / 2, -.05, W, D, .05, mat(floor, .35))
    box(0, D / 2, H, W, D, .05, mat(ceil, .8))
    box(0, D, 0, W, .05, H, mat(wall, .7))
    for s in (-1, 1):
        box(s * W / 2, D / 2, 0, .05, D, H, mat(wall, .7))
    col = (1, .86, .68) if warm else (1, .97, .92)
    for k in range(lights):
        y = .9 + (D - 1.6) * k / max(lights - 1, 1)
        light(0, y, H - .06, power, .9, col)
        box(0, y, H - .04, .9, .25, .02, mat(col, emit=6.))  # the fitting's glow seen from below


def shelf_wall(y, x0, x1, levels, goods, rng, depth=.4, top=2.2, frame=(.85, .85, .84), dense=.9, size=(.06, .2)):
    """A wall of shelves at depth y (against the back or a side), goods: a list of colours."""
    fm = mat(frame, .5)
    box((x0 + x1) / 2, y, 0, x1 - x0, depth, .12, fm)
    for k in range(levels):
        z = .25 + (top - .25) * k / max(levels - 1, 1)
        box((x0 + x1) / 2, y, z, x1 - x0, depth, .025, fm)
        x = x0 + .03
        while x < x1 - .05:
            w = rng.uniform(*size)
            h = rng.uniform(.12, .3) if levels > 2 else rng.uniform(.2, .45)
            if rng.random() < dense:
                box(x + w / 2, y - depth * .1, z + .025, w * .92, depth * .7, min(h, (top - .25) / max(levels - 1, 1) - .06), mat(rng.choice(goods), .45))
            x += w + .008


def counter(x, y, w, d=.6, h=1.0, col=(.3, .25, .2), top=(.85, .85, .82)):
    box(x, y, 0, w, d, h - .04, mat(col, .5))
    box(x, y, h - .04, w + .04, d + .04, .04, mat(top, .25))


def table(x, y, r, col, cloth=None):
    m = mat(cloth or col, .55)
    cyl(x, y, .72, r, .04, m)
    cyl(x, y, 0, .04, .72, mat((.15, .15, .15), .4, 1.))
    if cloth:
        cyl(x, y, .5, r * .98, .24, m)


def chair(x, y, col, rot=0.):
    m = mat(col, .5)
    box(x, y, .44, .42, .42, .04, m, rot)
    box(x + .19 * math.sin(rot), y + .19 * math.cos(rot), .44, .42, .04, .45, m, rot)
    for dx in (-.18, .18):
        for dy in (-.18, .18):
            box(x + dx, y + dy, 0, .03, .03, .44, mat((.1, .1, .1), .4, 1.))


def bottles(x0, x1, y, z, rng, cols, h=.28):
    x = x0
    while x < x1:
        cyl(x, y, z, .035, h, mat(rng.choice(cols), .15, glass=False))
        x += .09


def person(x, y, rng, rot=0.):  # a figure: clothes, head (the shop's staff or a customer, simple)
    shirt = rng.choice([(.75, .2, .2), (.15, .3, .6), (.85, .85, .82), (.2, .2, .22), (.3, .5, .3)])
    for dx in (-.07, .07):
        cyl(x + dx * math.cos(rot), y + dx * math.sin(rot), 0, .06, .85, mat((.12, .13, .18), .7), 16)
    cyl(x, y, .85, .17, .58, mat(shirt, .7), 20)
    ball(x, y, 1.43, .16, mat(shirt, .7), sz=.35)  # the shoulders
    ball(x, y, 1.6, .1, mat((.75, .56, .45), .6), sz=1.15)
    ball(x, y - .01, 1.66, .105, mat(rng.choice([(.08, .06, .05), (.3, .2, .12), (.6, .58, .55)]), .8), sz=.8)  # the hair


def market(rng):
    room(pick([(.92, .92, .9), (.95, .9, .8)]), pick([(.55, .55, .56), (.62, .5, .4)]), lights=3, power=120)
    goods = [(.85, .15, .1), (.95, .75, .1), (.1, .4, .75), (.95, .95, .92), (.2, .6, .25), (.9, .45, .1), (.55, .15, .5), (.1, .1, .12)]
    shelf_wall(D - .25, -1.8, 1.8, 6, goods, rng)
    shelf_wall(D - 2.2, -1.4, -.1, 5, goods, rng, depth=.5, top=1.6)
    for s in (-1, 1):
        box(s * 1.65, 2.6, 0, .4, 2.6, 2.1, mat((.85, .87, .9), .4))
    box(1.62, 2.6, .1, .32, 2.4, 1.9, mat((.75, .9, 1.), emit=1.4))  # the drinks fridge's glow
    for k in range(5):
        bottles(1.5, 1.75, 1.5 + k * .45, .3, rng, [(.9, .1, .1), (.2, .5, .2), (.95, .6, .1), (.1, .1, .1)])
    counter(1.0, .9, 1.2, col=(.6, .1, .1))
    box(1.0, .9, 1.0, .35, .25, .3, mat((.1, .1, .1), .3))  # the till
    for k in range(4):  # crates of fruit by the door
        box(-1.4 + k * .4, .7, 0, .36, .5, .25, mat((.5, .35, .2), .8))
        for j in range(6):
            ball(-1.5 + k * .4 + (j % 3) * .1, .6 + (j // 3) * .15, .3, .06, mat(rng.choice([(.9, .2, .1), (.95, .7, .1), (.3, .6, .1)]), .5))
    person(.9, 1.5, rng)


def firin(rng):
    room(pick([(.95, .9, .82), (.75, .55, .35)]), (.55, .48, .4), warm=True, lights=3, power=120)
    breads = [(.72, .45, .2), (.62, .36, .15), (.8, .58, .3), (.55, .3, .12)]
    rack = mat((.45, .3, .18), .6)
    for k in range(5):  # the bread racks on the back wall
        z = .5 + k * .38
        box(0, D - .3, z, 3.4, .45, .03, rack)
        x = -1.6
        while x < 1.6:
            ball(x, D - .3, z + .07, rng.uniform(.07, .12), mat(rng.choice(breads), .7), sz=.6)
            x += rng.uniform(.17, .25)
    # the glass counter of cakes and pastries
    counter(0, 1.6, 3.0, d=.7, h=.95, col=(.9, .88, .85), top=(.95, .95, .95))
    box(0, 1.6, .95, 3.0, .7, .35, mat((.9, .95, 1.), glass=True))
    for k in range(14):
        c = rng.choice([(.95, .9, .85), (.55, .25, .15), (.9, .3, .4), (.95, .8, .4), (.4, .2, .1)])
        cyl(-1.35 + k * .2, 1.55 + (k % 2) * .15, .75, .07, .1, mat(c, .5))
    light(0, 1.6, 1.25, 25, .8, (1, .9, .7))
    person(.6, 2.4, rng)


def kafe(rng):
    wall = pick([(.35, .25, .18), (.88, .85, .78), (.2, .28, .25)])
    room(wall, (.42, .3, .2), warm=True, lights=2, power=90)
    for k in range(3):  # pendant lamps
        x = -1.2 + k * 1.2
        cyl(x, 2.0, H - .9, .005, .9, mat((.1, .1, .1)))
        ball(x, 2.0, H - .95, .12, mat((1, .8, .5), emit=12.))
    counter(.4, D - 1.0, 2.8, d=.6, h=1.05, col=(.25, .17, .12), top=(.15, .15, .15))
    box(-.4, D - 1.0, 1.05, .45, .4, .45, mat((.7, .7, .72), .25, 1.))  # the espresso machine
    shelf_wall(D - .2, -1.2, 1.6, 3, [(.9, .9, .88), (.3, .2, .15), (.8, .5, .2)], rng, depth=.25, top=2.0, frame=(.3, .2, .12), dense=.6)
    tcol = (.4, .28, .18)
    for x, y in ((-1.2, 1.2), (.4, 1.3), (-1.0, 2.7), (1.1, 2.6)):
        table(x, y, .35, tcol)
        chair(x - .5, y, (.2, .2, .2), math.pi / 2)
        chair(x + .5, y, (.2, .2, .2), -math.pi / 2)
    person(-1.0, 1.1, rng)
    person(.9, 2.2, rng)


def restoran(rng):
    room(pick([(.8, .7, .55), (.6, .25, .2), (.9, .88, .82)]), (.55, .4, .28), warm=True, lights=3, power=110)
    for x, y in ((-1.1, 1.3), (.9, 1.3), (-1.1, 2.8), (.9, 2.8), (0, 4.0)):
        table(x, y, .45, (.95, .95, .92), cloth=(.95, .94, .9))
        for a in range(4):
            r = a * math.pi / 2
            chair(x + .65 * math.cos(r), y + .65 * math.sin(r), (.35, .2, .12), r + math.pi / 2)
        for a in range(3):
            cyl(x + .15 * math.cos(a * 2.1), y + .15 * math.sin(a * 2.1), .76, .1, .02, mat((.98, .98, .98), .3))
    box(0, D - .1, .9, 2.0, .05, 1.2, mat((.85, .8, .7), emit=.6))  # a lit picture of the dishes on the back wall
    person(-.2, 2.0, rng)


def giyim(rng):
    room(pick([(.95, .95, .95), (.25, .24, .26)]), pick([(.75, .72, .7), (.5, .38, .28)]), lights=3, power=150)
    cloth = [(rng.random(), rng.random(), rng.random()) for _ in range(6)] + [(.1, .1, .12), (.9, .9, .9), (.2, .25, .45)]
    for s in (-1, 1):  # hanging rails on both sides
        box(s * 1.55, 2.6, 1.55, .03, 3.4, .03, mat((.7, .7, .72), .3, 1.))
        y = 1.0
        while y < 4.2:
            box(s * 1.55, y, .65, .4, .04, .9, mat(rng.choice(cloth), .8))
            y += .1
    for x in (-.5, .5):  # mannequins by the glass
        cyl(x, .8, 0, .15, .05, mat((.1, .1, .1)))
        cyl(x, .8, .05, .02, .9, mat((.1, .1, .1)))
        cyl(x, .8, .95, .17, .6, mat(rng.choice(cloth), .8), 16)
        ball(x, .8, 1.68, .1, mat((.92, .9, .88), .3))
    box(0, 3.2, 0, 1.4, .7, .8, mat((.85, .8, .72), .5))  # the table of folded clothes
    for k in range(6):
        box(-.5 + (k % 3) * .5, 3.05 + (k // 3) * .35, .8, .4, .3, .15, mat(rng.choice(cloth), .8))
    box(0, D - .05, .3, 1.2, .05, 2.0, mat((.85, .87, .9), .05, 1.))  # the mirror


def eczane(rng):
    room((.97, .97, .97), pick([(.7, .72, .74), (.6, .66, .7)]), lights=3, power=150)
    goods = [(.95, .95, .95), (.85, .9, .95), (.2, .5, .8), (.9, .3, .3), (.3, .7, .4), (.95, .85, .3)]
    shelf_wall(D - .25, -1.8, 1.8, 7, goods, rng, top=2.3, frame=(.95, .95, .95), size=(.04, .12))
    for s in (-1, 1):
        box(s * 1.65, 2.4, 0, .35, 2.6, 2.2, mat((.95, .95, .95), .5))
    counter(0, 2.5, 2.6, d=.6, h=1.0, col=(.95, .95, .95), top=(.8, .85, .9))
    for sx, sz in ((.5, .16), (.16, .5)):  # the green cross over the counter, lit (before the shelves, not behind them)
        box(0, 2.1, 1.75 - sz / 2 + .25, sx, .04, sz, mat((.1, .8, .3), emit=8.))
    person(.3, 3.1, rng)


def kuyumcu(rng):
    room((.12, .1, .12), (.2, .18, .18), lights=4, power=120)
    gold = mat((1., .76, .35), .2, 1.)
    for x, y, w in ((-1.0, 1.4, 1.4), (1.0, 1.4, 1.4), (0, 3.4, 3.2)):
        box(x, y, 0, w, .6, .9, mat((.1, .08, .08), .4))
        box(x, y, .9, w, .6, .3, mat((.95, .95, 1.), glass=True))
        light(x, y, 1.15, 20, .5, (1, .97, .9))
        for k in range(int(w / .12)):
            ball(x - w / 2 + .08 + k * .12, y + rng.uniform(-.15, .15), .95, .025, gold)
    for k in range(4):  # lit wall cases
        box(-1.5 + k, D - .1, 1.0, .7, .05, 1.0, mat((1, .95, .85), emit=3.))
    person(0, 4.0, rng)


def ofis(rng):
    room(pick([(.2, .3, .5), (.85, .86, .88), (.75, .12, .12)]), (.6, .6, .62), lights=3, power=170)
    for k in range(3):  # desks with screens and chairs
        x = -1.2 + k * 1.2
        box(x, 2.6, 0, 1.0, .7, .74, mat((.9, .9, .9), .4))
        box(x, 2.75, .74, .5, .04, .32, mat((.05, .05, .06), .2))
        box(x, 2.73, .78, .44, .01, .24, mat((.6, .75, .95), emit=2.))
        chair(x, 2.0, (.1, .1, .12), 0)
        person(x, 3.2, rng, math.pi)
    box(0, D - .1, 1.6, 2.4, .05, .6, mat((.95, .95, .95), emit=1.2))  # the lit board with the company's colours
    box(1.6, 1.0, 0, .5, .5, 1.1, mat((.3, .3, .32), .4))  # a cash machine
    box(1.6, .75, .7, .35, .02, .25, mat((.4, .7, 1.), emit=3.))
    for k in range(3):  # chairs to wait on
        chair(-1.3 + k * .5, 1.0, (.2, .3, .6), math.pi)


def kuafor(rng):
    room(pick([(.95, .93, .9), (.55, .45, .38)]), (.15, .15, .15), lights=3, power=130)
    for k in range(3):  # chairs before the mirrors on the left wall, lit
        y = 1.3 + k * 1.2
        box(-1.85, y, .5, .04, .9, 1.2, mat((.85, .87, .9), .03, 1.))
        box(-1.84, y, 1.75, .03, .9, .06, mat((1, 1, .95), emit=6.))
        cyl(-1.2, y, 0, .25, .05, mat((.6, .6, .62), .3, 1.))
        cyl(-1.2, y, .05, .05, .4, mat((.6, .6, .62), .3, 1.))
        box(-1.2, y, .45, .55, .55, .12, mat((.08, .08, .08), .4))
        box(-1.0, y, .57, .08, .55, .55, mat((.08, .08, .08), .4))
        if k != 1:
            person(-1.2, y, rng)
    shelf_wall(D - .2, -.5, 1.8, 4, [(.9, .2, .5), (.95, .95, .95), (.2, .2, .2), (.3, .5, .8)], rng, depth=.25, top=1.9, size=(.03, .08))
    box(1.4, 2.5, 0, .6, .6, 1.0, mat((.9, .9, .9), .4))


def telefon(rng):
    room(pick([(.98, .98, .98), (.2, .2, .22)]), (.6, .6, .62), lights=4, power=160)
    for x in (-1.85, 1.85):  # walls of phones and covers
        for i in range(5):
            for j in range(6):
                y = 1.0 + j * .55
                z = .7 + i * .35
                box(x, y, z, .02, .16, .3, mat((.05, .05, .06), .2))
                box(x - .015 * (1 if x > 0 else -1), y, z + .03, .01, .14, .24, mat(rng.choice([(.3, .6, 1.), (.9, .5, .2), (.4, .9, .6)]), emit=2.5))
    for x in (-.5, .5):  # tables with phones on display
        box(x, 2.2, 0, .7, 1.4, .9, mat((.95, .95, .95), .4))
        for k in range(4):
            box(x, 1.7 + k * .32, .9, .1, .18, .015, mat((.1, .1, .12), .2))
    box(0, D - .1, 1.6, 2.6, .05, .9, mat((.2, .45, .95), emit=2.))  # the brand's lit wall
    person(.3, 3.2, rng)


def kitap(rng):
    room(pick([(.9, .87, .8), (.3, .4, .32)]), (.45, .32, .22), warm=True, lights=3, power=120)
    books = [(.6, .1, .1), (.1, .25, .5), (.85, .8, .7), (.15, .35, .2), (.9, .6, .2), (.2, .2, .2), (.7, .7, .65)]
    shelf_wall(D - .25, -1.8, 1.8, 7, books, rng, top=2.5, frame=(.4, .28, .18), size=(.025, .05))
    box(0, 2.0, 0, 1.6, .9, .8, mat((.4, .28, .18), .5))  # the table of new books
    for k in range(12):
        box(-.65 + (k % 6) * .26, 1.75 + (k // 6) * .45, .8, .2, .3, .04 + rng.random() * .06, mat(rng.choice(books), .6))
    person(1.0, 3.0, rng)


def render(kind, variant):
    global VARIANT
    VARIANT = variant
    reset()
    rng = random.Random(f"{kind}{variant}")
    globals()[kind](rng)
    sc = bpy.context.scene
    cam = bpy.data.cameras.new("c")
    cam.sensor_fit = "HORIZONTAL"
    cam.lens_unit = "FOV"
    dist = 3.0
    cam.angle = 2 * math.atan(GW / 2 / dist)
    o = bpy.data.objects.new("c", cam)
    eye = 1.2
    o.location = (0, -dist, eye)
    o.rotation_euler = (math.pi / 2, 0, 0)
    cam.shift_y = (GH / 2 - eye) / GW  # the frame on the glass: its foot at the floor, its top 2.42 m up
    sc.collection.objects.link(o)
    sc.camera = o
    sc.render.filepath = os.path.join(OUT, f"{kind}_{variant}.png")
    if variant:  # (the second variant mirrored: its counter, racks and chairs on the other side)
        for ob in list(sc.objects):
            if ob.type != "CAMERA" and ob.parent is None:
                ob.location.x = -ob.location.x
                ob.rotation_euler[2] = -ob.rotation_euler[2]
    bpy.ops.render.render(write_still=True)
    print("make_shop_interiors:", sc.render.filepath, flush=True)


for k in KINDS:
    if ONLY and k not in ONLY:
        continue
    for v in (0, 1):
        render(k, v)
