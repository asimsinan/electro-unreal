# U50.2: Istanbul's three city trees, grown procedurally in Blender and written as glTF for the city's props:
#   tree_plane    a plane tree (çınar), the streets' and squares' tree: a short trunk, a wide crown, about 14 m
#   tree_pine     a stone pine (fıstık çamı): a long leaning trunk and a flat umbrella crown, about 12 m
#   tree_cypress  a cypress (servi): a narrow dark column, about 12 m
# Branches are tapered tubes bent by gravity, recursive; the foliage is cards (quads) at the twigs with the cluster
# textures of make_foliage_tex.py (masked in Unreal). Vertex colours darken the crown's inside (ambient occlusion by
# depth). Materials are named for the Unreal import (bark_plane, bark_pine, leaf_broad, leaf_pine, leaf_cypress).
# Run: /Applications/Blender.app/Contents/MacOS/Blender -b --python Tools/make_trees.py
import json
import math
import os
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "foliage")


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def material(name):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


class Tree:
    def __init__(self, name, bark, leaf, seed):
        self.name, self.rng = name, random.Random(seed)
        self.bm = bmesh.new()
        self.col = self.bm.loops.layers.color.new("Col")
        self.uv = self.bm.loops.layers.uv.new("UV")
        self.mats = [material(bark), material(leaf)]
        self.cards = []  # (centre, size, normal-ish direction) of each foliage card, built at the end

    def tube(self, pts, radii, sides):
        """A tapered tube along pts (Vectors) with radii; u round, v along (metres / 1.5)."""
        rings, prev_side = [], None
        for i, (p, r) in enumerate(zip(pts, radii)):
            t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            side = prev_side if prev_side is not None else (t.orthogonal().normalized())
            side = (side - t * side.dot(t)).normalized()
            prev_side = side
            up = t.cross(side)
            rings.append([self.bm.verts.new(p + (side * math.cos(2 * math.pi * k / sides) + up * math.sin(2 * math.pi * k / sides)) * r) for k in range(sides)])
        vacc = [0.0]
        for i in range(1, len(pts)):
            vacc.append(vacc[-1] + (pts[i] - pts[i - 1]).length / 1.5)
        for i in range(len(rings) - 1):
            for k in range(sides):
                a, b = rings[i][k], rings[i][(k + 1) % sides]
                c, d = rings[i + 1][(k + 1) % sides], rings[i + 1][k]
                f = self.bm.faces.new((a, b, c, d))
                f.material_index = 0
                for loop, (u, v) in zip(f.loops, ((k / sides, vacc[i]), ((k + 1) / sides, vacc[i]), ((k + 1) / sides, vacc[i + 1]), (k / sides, vacc[i + 1]))):
                    loop[self.uv].uv = (u, v)
                    loop[self.col] = (1, 1, 1, 1)

    def branch(self, start, direction, length, radius, depth, spec):
        """A bent branch with children; spec holds the species' shape (callables and numbers)."""
        n = max(3, int(length / spec["seg"]))
        pts, d = [start.copy()], direction.normalized()
        for i in range(n):
            d = (d + Vector((self.rng.gauss(0, spec["wiggle"]), self.rng.gauss(0, spec["wiggle"]), self.rng.gauss(0, spec["wiggle"])))
                 + Vector((0, 0, spec["rise"][min(depth, len(spec["rise"]) - 1)]))).normalized()
            pts.append(pts[-1] + d * (length / n))
        radii = [radius * (1 - .75 * i / n) for i in range(n + 1)]
        self.tube(pts, radii, max(3, spec["sides"] - 2 * depth))
        if depth >= spec["depth"]:
            for p in pts[1:]:
                for _ in range(spec["cards_per_point"]):
                    self.cards.append(p + Vector((self.rng.gauss(0, .35), self.rng.gauss(0, .35), self.rng.gauss(0, .25))))
            return
        kids = spec["children"][depth]
        for j in range(kids):
            f = spec["from"] + (1 - spec["from"]) * (j + self.rng.random()) / kids
            i = min(n - 1, int(f * n))
            base_dir = (pts[i + 1] - pts[i]).normalized()
            az = 2 * math.pi * self.rng.random()
            perp = base_dir.orthogonal().normalized()
            perp.rotate(Matrix.Rotation(az, 3, base_dir))
            ang = math.radians(self.rng.uniform(*spec["spread"][depth]))
            child = (base_dir * math.cos(ang) + perp * math.sin(ang)).normalized()
            self.branch(pts[i], child, length * spec["shrink"] * self.rng.uniform(.8, 1.15), radii[i] * .62, depth + 1, spec)

    def foliage(self, size, facing, centre, reach):
        """Cards at the twigs: facing 'up' (pine: mostly horizontal), 'side' (cypress: upright) or 'any'."""
        for p in self.cards:
            if facing == "up":
                nrm = Vector((self.rng.gauss(0, .35), self.rng.gauss(0, .35), 1)).normalized()
            elif facing == "side":
                nrm = Vector((p.x - centre.x, p.y - centre.y, self.rng.gauss(0, .3))).normalized()
            else:
                nrm = Vector((self.rng.gauss(0, 1), self.rng.gauss(0, 1), self.rng.gauss(0, 1) + .4)).normalized()
            a = nrm.orthogonal().normalized()
            a.rotate(Matrix.Rotation(self.rng.uniform(0, 2 * math.pi), 3, nrm))
            b = nrm.cross(a)
            s = size * self.rng.uniform(.75, 1.2) / 2
            vs = [self.bm.verts.new(p + (a * x + b * y) * s) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            f = self.bm.faces.new(vs)
            f.material_index = 1
            depth = min(1.0, (p - centre).length / reach)  # inside the crown darker
            shade = .45 + .55 * depth ** .8
            for loop, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
                loop[self.uv].uv = uv
                loop[self.col] = (shade, shade, shade, 1)

    def twigs(self, facing, centre, scale, per_card=1, up=.5):
        """U53.6: the twig places for the scanned twigs (make_trees_ue.py) in place of the cards: at each card point
        per_card twigs, their stem (+z of the twig mesh) pointing out of the crown (or up, for the pine) with up of
        upward lean, turned about it at random; scale a range. In Unreal's frame (x, -y, z), metres: [x, y, z, zx, zy,
        zz, xx, xy, xz, s] (the twig's z and x axes)."""
        out = []
        for p in self.cards:
            for _ in range(per_card):
                q = p + Vector((self.rng.gauss(0, .2), self.rng.gauss(0, .2), self.rng.gauss(0, .15)))
                if facing == "up":
                    z = Vector((self.rng.gauss(0, .5), self.rng.gauss(0, .5), 1.0))
                else:
                    z = Vector((q.x - centre.x, q.y - centre.y, q.z - centre.z)).normalized() + Vector((self.rng.gauss(0, .45), self.rng.gauss(0, .45), up + self.rng.gauss(0, .3)))
                z.normalize()
                x = z.orthogonal().normalized()
                x.rotate(Matrix.Rotation(self.rng.uniform(0, 2 * math.pi), 3, z))
                k = self.rng.uniform(*scale)
                out.append([round(v, 4) for v in (q.x, -q.y, q.z, z.x, -z.y, z.z, x.x, -x.y, x.z, k)])
        self.twig_list = out

    def write_trunk(self):
        """The branches alone (the bark faces) as <name>_trunk.gltf and the twig places as <name>_twigs.json."""
        bm = self.bm.copy()
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index != 0], context="FACES")
        me = bpy.data.meshes.new(self.name + "_trunk")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(self.mats[0])
        for poly in me.polygons:
            poly.use_smooth = True
        ob = bpy.data.objects.new(self.name + "_trunk", me)
        bpy.context.scene.collection.objects.link(ob)
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        os.makedirs(OUT, exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, self.name + "_trunk.gltf"), export_format="GLTF_SEPARATE", use_selection=True,
                                  export_yup=True, export_texcoords=True, export_normals=True, export_materials="EXPORT",
                                  export_vertex_color="ACTIVE", export_cameras=False, export_lights=False)
        json.dump(self.twig_list, open(os.path.join(OUT, self.name + "_twigs.json"), "w"))
        print("TRUNK", self.name, len(me.polygons), "faces,", len(self.twig_list), "twigs")
        bpy.data.objects.remove(ob)

    def write(self):
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(self.name, me)
        bpy.context.scene.collection.objects.link(ob)
        for p in me.polygons:
            p.use_smooth = p.material_index == 0
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        os.makedirs(OUT, exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, self.name + ".gltf"), export_format="GLTF_SEPARATE", use_selection=True,
                                  export_yup=True, export_texcoords=True, export_normals=True, export_materials="EXPORT",
                                  export_vertex_color="ACTIVE", export_cameras=False, export_lights=False)
        print("TREE", self.name, len(me.polygons), "faces")


def plane_tree(seed):
    reset()
    t = Tree("tree_plane", "bark_plane", "leaf_broad", seed)
    spec = {"seg": .9, "wiggle": .12, "rise": [.05, .03, -.02, -.05], "sides": 9, "depth": 3, "children": [5, 4, 3], "from": .35, "shrink": .55,
            "spread": [(35, 55), (30, 55), (25, 50)], "cards_per_point": 2}
    trunk = [Vector((0, 0, 0)), Vector((.1, 0, 1.5)), Vector((.15, .1, 3.0)), Vector((.1, .2, 4.2))]
    t.tube(trunk, [.42, .36, .33, .3], 9)
    for k in range(5):  # the main limbs from the fork, spreading
        az = 2 * math.pi * k / 5 + t.rng.uniform(-.3, .3)
        d = Vector((math.cos(az) * .7, math.sin(az) * .7, 1)).normalized()
        t.branch(trunk[-1], d, 6.5 * t.rng.uniform(.85, 1.1), .24, 0, spec)
    t.twigs("out", Vector((0, 0, 8.0)), (2.2, 3.0))
    t.write_trunk()
    t.foliage(1.6, "any", Vector((0, 0, 9.0)), 6.5)
    t.write()


def stone_pine(seed):
    reset()
    t = Tree("tree_pine", "bark_pine", "leaf_pine", seed)
    spec = {"seg": 1.0, "wiggle": .1, "rise": [-.05, -.08, -.05], "sides": 8, "depth": 2, "children": [4, 4], "from": .3, "shrink": .55,
            "spread": [(40, 70), (30, 60)], "cards_per_point": 4}
    lean = Vector((.25, 0, 1)).normalized()
    trunk = [Vector((0, 0, 0)) + lean * h + Vector((0, .15 * math.sin(h / 3), 0)) for h in (0, 2, 4, 6, 8)]
    t.tube(trunk, [.34, .3, .27, .24, .2], 8)
    for k in range(6):  # limbs out sideways at the top: the umbrella
        az = 2 * math.pi * k / 6 + t.rng.uniform(-.3, .3)
        d = Vector((math.cos(az), math.sin(az), .45)).normalized()
        t.branch(trunk[-1], d, 4.5 * t.rng.uniform(.85, 1.1), .16, 0, spec)
    t.cards = [p for p in t.cards if p.z > 8.4]  # needles only on the crown's top part
    t.twigs("up", trunk[-1], (3.0, 4.0), per_card=2)
    t.write_trunk()
    t.foliage(1.8, "up", trunk[-1] + Vector((0, 0, 2.2)), 5.0)
    t.write()


def cypress(seed):
    reset()
    t = Tree("tree_cypress", "bark_pine", "leaf_cypress", seed)
    t.tube([Vector((0, 0, z)) for z in (0, 3, 6, 9, 11.5)], [.22, .18, .14, .09, .04], 7)
    for _ in range(420):  # cards round a slim column, wider low, upright
        z = t.rng.uniform(1.2, 12.0)
        rmax = 1.25 * (1 - (z - 1.2) / 11.5) ** .7 + .15
        a, r = t.rng.uniform(0, 2 * math.pi), rmax * math.sqrt(t.rng.random())
        t.cards.append(Vector((r * math.cos(a), r * math.sin(a), z)))
    t.twigs("out", Vector((0, 0, 6.5)), (2.4, 3.2), per_card=4, up=.9)
    t.write_trunk()
    t.foliage(1.3, "side", Vector((0, 0, 6.5)), 1.6)
    t.write()


plane_tree(11)
stone_pine(23)
cypress(37)
