# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Run inside Blender: build a stage recipe (nl.scene.stage) and render its frames as f_0000.png ... (0.1.5).

Every shape is a flat plane; its material glows its colour (look "flat"), or glows part of it and takes light for the
rest (look "lit", Cycles; "lit-fast", Eevee ray tracing), and mixes with transparency so any shape can fade. Writes done.json at the end."""
import json
import math
import random
import sys
from typing import Any

import bmesh
import bpy

with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as fh:
    R = json.load(fh)
OUT, LIT, FAST = R["out"], R["look"] in ("lit", "lit-fast"), R["look"] == "lit-fast"
AMBIENT = 0.55                    # in "lit", the share of each colour that glows by itself

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
sc = bpy.context.scene
if LIT and not FAST:
    sc.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                if any(d.type != "CPU" for d in prefs.devices):
                    for d in prefs.devices:
                        d.use = True
                    sc.cycles.device = "GPU"
                    break
            except TypeError:
                continue
    except Exception:
        pass
    sc.cycles.samples = R["samples"]
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.cycles.transparent_max_bounces = 32
else:
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    try:
        sc.eevee.taa_render_samples = R["samples"]
    except AttributeError:
        pass
    if FAST:                                                # Eevee's ray tracing: lamps shadow the paper behind
        for k_, v_ in (("use_raytracing", True), ("use_shadows", True), ("shadow_ray_count", 2),
                       ("shadow_step_count", 8), ("use_volumetric_shadows", True)):
            try:
                setattr(sc.eevee, k_, v_)
            except (AttributeError, TypeError):
                pass
sc.render.resolution_x, sc.render.resolution_y = R["w"], R["h"]
sc.render.resolution_percentage = 100
sc.render.fps = int(round(R["fps"]))
sc.view_settings.view_transform = "Standard"
sc.render.image_settings.file_format = "PNG"
sc.render.use_motion_blur = R["motion_blur"] > 0
if R["motion_blur"] > 0:
    sc.render.motion_blur_shutter = R["motion_blur"]
sc.frame_start, sc.frame_end = 0, R["frames"] - 1


def lin(h, a=1.0):
    """sRGB hex to linear, with the exact sRGB curve that the Standard view transform undoes."""
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [a]


sc.world = sc.world or bpy.data.worlds.new("w")
sc.world.use_nodes = True
bg = sc.world.node_tree.nodes["Background"]
bg.inputs[0].default_value = lin(R["background"])
if LIT:                                                     # the backdrop: seen by the camera, lighting nothing
    wt = sc.world.node_tree
    lp = wt.nodes.new("ShaderNodeLightPath")
    dark = wt.nodes.new("ShaderNodeBackground")
    dark.inputs[1].default_value = 0.0
    mixw = wt.nodes.new("ShaderNodeMixShader")
    wout = next(nd for nd in wt.nodes if nd.type == "OUTPUT_WORLD")
    wt.links.new(lp.outputs["Is Camera Ray"], mixw.inputs[0])
    wt.links.new(dark.outputs[0], mixw.inputs[1])
    wt.links.new(bg.outputs[0], mixw.inputs[2])
    wt.links.new(mixw.outputs[0], wout.inputs["Surface"])
    sd = bpy.data.lights.new("key", "SUN")
    sd.energy, sd.angle = 1.6, math.radians(6)
    sun = bpy.data.objects.new("key", sd)
    sc.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(-14), math.radians(18), 0)     # raking from the upper left


def blended(m):
    if FAST:                                                # dithered takes ray-traced light and shadow; alpha still keys
        try:
            m.surface_render_method = "DITHERED"
            return
        except AttributeError:
            pass
    try:
        m.surface_render_method = "BLENDED"
    except AttributeError:
        m.blend_method = "BLEND"


def material(color, a, radial=0.0, up=False):
    m = bpy.data.materials.new("m")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs[0].default_value = lin(color)
    surface = em
    if LIT and not radial and not up:                                  # part glow, part paper lit by the stage
        em.inputs[1].default_value = AMBIENT
        df = nt.nodes.new("ShaderNodeBsdfDiffuse")
        df.inputs[0].default_value = lin(color)
        add = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(em.outputs[0], add.inputs[0])
        nt.links.new(df.outputs[0], add.inputs[1])
        surface = add
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if radial or up:                                        # opacity falls off: from the centre, or upward
        tc = nt.nodes.new("ShaderNodeTexCoord")
        pw = nt.nodes.new("ShaderNodeMath")
        pw.operation = "POWER"
        pw.inputs[1].default_value = 2.0
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = a
        if radial:
            g = nt.nodes.new("ShaderNodeTexGradient")
            g.gradient_type = "SPHERICAL"
            sc_ = nt.nodes.new("ShaderNodeVectorMath")       # object space divided by the radius: 0 at the rim
            sc_.operation = "SCALE"
            sc_.inputs["Scale"].default_value = 1.0 / radial
            nt.links.new(tc.outputs["Object"], sc_.inputs[0])
            nt.links.new(sc_.outputs[0], g.inputs[0])
            nt.links.new(g.outputs[1], pw.inputs[0])
        else:
            sep = nt.nodes.new("ShaderNodeSeparateXYZ")
            inv = nt.nodes.new("ShaderNodeMath")
            inv.operation = "SUBTRACT"
            inv.inputs[0].default_value = 1.0
            nt.links.new(tc.outputs["Generated"], sep.inputs[0])
            nt.links.new(sep.outputs[1], inv.inputs[1])
            nt.links.new(inv.outputs[0], pw.inputs[0])
        nt.links.new(pw.outputs[0], mul.inputs[0])
        nt.links.new(mul.outputs[0], mix.inputs[0])
    else:
        mix.inputs[0].default_value = a
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(surface.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    blended(m)
    return m


NODES: dict = {}
PARENTS: list = []


def place(ob, op, z=None):
    sc.collection.objects.link(ob)
    if z is not None:
        ob.location.z = z
    if op.get("parent"):
        PARENTS.append((ob, op["parent"]))                  # set once every object exists (a parent may come later)
    NODES[op["id"]] = ob
    return ob


def mesh_from(pts):
    me = bpy.data.meshes.new("p")
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, 0)) for x, y in pts]
    bm.faces.new(vs)
    bm.to_mesh(me)
    bm.free()
    return me


FONTS: dict = {}


def font(path):
    if not path:
        return None
    if path not in FONTS:
        FONTS[path] = bpy.data.fonts.load(path)
    return FONTS[path]


cam: Any = None
shakes = []
for op in R["ops"]:
    k = op["op"]
    if k == "group":
        ob = bpy.data.objects.new("group", None)
        place(ob, op)
        ob.location = op["at"]
    elif k == "poly":
        me = mesh_from(op["pts"])
        me.materials.append(material(op["color"], op["alpha"]))
        place(bpy.data.objects.new("poly", me), op, op["z"])
    elif k == "ring":
        (cx, cy), (ri, ro), n = op["c"], op["r"], 96
        me = bpy.data.meshes.new("ring")
        bm = bmesh.new()
        inner = [bm.verts.new((cx + ri * math.cos(2 * math.pi * i / n), cy + ri * math.sin(2 * math.pi * i / n), 0))
                 for i in range(n)]
        outer = [bm.verts.new((cx + ro * math.cos(2 * math.pi * i / n), cy + ro * math.sin(2 * math.pi * i / n), 0))
                 for i in range(n)]
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((inner[i], outer[i], outer[j], inner[j]))
        bm.to_mesh(me)
        bm.free()
        me.materials.append(material(op["color"], op["alpha"]))
        place(bpy.data.objects.new("ring", me), op, op["z"])
    elif k == "glow":
        r = op["r"]
        me = mesh_from([(r * math.cos(2 * math.pi * i / 48), r * math.sin(2 * math.pi * i / 48)) for i in range(48)])
        me.materials.append(material(op["color"], op["alpha"], radial=r))
        ob = place(bpy.data.objects.new("glow", me), op)
        ob.location = (op["c"][0], op["c"][1], op["z"])      # centred on its origin, so its scale can be keyed
    elif k == "haze":
        x0, y0, x1, y1 = op["box"]
        me = mesh_from([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
        me.materials.append(material(op["color"], op["alpha"], up=True))
        place(bpy.data.objects.new("haze", me), op, op["z"])
    elif k == "place":
        ob = NODES.get(op["id"])
        if ob is not None:
            if "location" in op:
                ob.location = op["location"]
            if "rotation" in op:
                ob.rotation_euler = [math.radians(x) for x in op["rotation"]]
            if "scale" in op:
                ob.scale = op["scale"]
    elif k == "text":
        cu = bpy.data.curves.new("t", "FONT")
        cu.body = op["words"]
        cu.size = op["size"]
        cu.space_character = op["spacing"]
        cu.align_x = op["align"].upper()
        cu.align_y = "CENTER"
        f = font(op["font"])
        if f:
            cu.font = f
        cu.materials.append(material(op["color"], op["alpha"]))
        ob = place(bpy.data.objects.new("text", cu), op)
        ob.location = op["at"]
    elif k == "lamp":
        if LIT:
            d = bpy.data.lights.new("lamp", "POINT")
            d.energy, d.shadow_soft_size, d.color = op["watts"], op["radius"], lin(op["color"])[:3]
            ob = place(bpy.data.objects.new("lamp", d), op)
            ob.location = op["at"]
    elif k == "camera":
        d = bpy.data.cameras.new("c")
        d.lens, d.clip_end = op["lens"], 1000
        cam = place(bpy.data.objects.new("cam", d), op)
        sc.camera = cam
        for f, v in op["keys"]:
            cam.location = v
            cam.keyframe_insert("location", frame=f)
    elif k == "key":
        ob = NODES.get(op["id"])
        if ob is None:
            continue                                        # a lamp in the flat look
        path = {"location": "location", "rotation": "rotation_euler", "scale": "scale"}[op["path"]]
        for f, v in op["keys"]:
            setattr(ob, path, [math.radians(x) for x in v] if path == "rotation_euler" else v)
            ob.keyframe_insert(path, frame=f)
    elif k == "fade":
        ob = NODES[op["id"]]
        m = ob.data.materials[0].copy()
        ob.data.materials[0] = m
        node = next(nd for nd in m.node_tree.nodes if nd.type == "MIX_SHADER")
        if node.inputs[0].is_linked:                        # a glow: scale its falloff instead
            node = next(nd for nd in m.node_tree.nodes if nd.type == "MATH" and nd.operation == "MULTIPLY").inputs[1]
        else:
            node = node.inputs[0]
        for f, a in op["keys"]:
            node.default_value = a
            node.keyframe_insert("default_value", frame=f)
    elif k == "shake":
        shakes.append(op)


for child, pid in PARENTS:
    child.parent = NODES[pid]


def fcurves(action):
    """Every F-curve of an action, in Blender 4 (action.fcurves) and in Blender 5 (layers, strips, channelbags)."""
    if hasattr(action, "layers") and action.layers:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    yield from bag.fcurves
    else:
        yield from getattr(action, "fcurves", [])


interp = {"bezier": "BEZIER", "linear": "LINEAR", "constant": "CONSTANT"}[R["ease"]]
actions = list(bpy.data.actions) + [m.node_tree.animation_data.action for m in bpy.data.materials
                                    if m.node_tree and m.node_tree.animation_data and m.node_tree.animation_data.action]
for act in set(actions):
    for fc in fcurves(act):
        for kp in fc.keyframe_points:
            kp.interpolation = interp

for s in shakes:                                            # kicks on top of the camera's eased path
    for f0 in s["frames"]:
        rnd = random.Random(f0)  # noqa: S311  (a camera kick, not security)
        for i in range(s["length"] + 1):
            f = f0 + i
            d = s["amount"] * (1 - i / s["length"])
            sc.frame_set(f)
            base = list(cam.location)
            cam.location = (base[0] + rnd.uniform(-d, d), base[1] + rnd.uniform(-d, d), base[2])
            cam.keyframe_insert("location", frame=f)
    for fc in fcurves(cam.animation_data.action):              # the kicks follow the stage's easing too
        for kp in fc.keyframe_points:
            kp.interpolation = interp

for f in range(R["frames"]):
    sc.frame_set(f)
    sc.render.filepath = f"{OUT}/f_{f:04d}.png"
    bpy.ops.render.render(write_still=True)
with open(f"{OUT}/done.json", "w", encoding="utf-8") as fh:
    json.dump({"frames": R["frames"]}, fh)
