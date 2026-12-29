# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Runs inside Blender (not imported by niveuler). Renders a drawing that becomes a photograph (0.1.4).

    blender -b --factory-startup -P _blender_drawing.py -- recipe.json

The recipe comes from niveuler.scene.drawing, which traced the photograph already: strokes or a skyline, in
shares of the frame. Here a sheet of paper fills an orthographic camera's view; ink lines draw themselves on it
(each a curve whose bevel grows along its length), and then the photograph comes up through the paper and the
ink. Every surface is opaque and shows one colour mixed towards the photograph, sampled at the same place in the
frame, so a line or a silhouette turns into the very part of the picture it traced and no transparency is
needed. The camera eases in a little over the whole clip, as a still is pushed in a cut. Frames: out/f_0001.png
... RGB, 16-bit, Standard view transform. Writes out/done.json last.
"""
import json
import sys
from pathlib import Path

import bpy

R = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text(encoding="utf-8"))
W, H, FPS, N = int(R["w"]), int(R["h"]), float(R["fps"]), int(R["frames"])
OUT = Path(R["out"])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.edit.keyframe_new_interpolation_type = "SINE"   # every key eased, as a hand or camera moves
sc = bpy.context.scene
engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
sc.render.fps = round(FPS)
sc.frame_start, sc.frame_end = 1, N
sc.render.film_transparent = False
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGB"
sc.render.image_settings.color_depth = "16"
sc.render.filepath = str(OUT / "f_")
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.eevee.taa_render_samples = int(R["samples"])

VW = 16.0                                  # the sheet's width in Blender units; its height keeps the frame's shape
VH = VW * H / W


def frame(t: float) -> float:
    return 1 + t * FPS


def at(x: float, y: float, z: float = 0.0):
    """A point given in shares of the frame (x from the left, y from the top) on the sheet."""
    return ((x - 0.5) * VW, (0.5 - y) * VH, z)


# ---------------------------------------------------------------- the sheet, with the photograph waiting in it
img = bpy.data.images.load(R["photo"])
img.colorspace_settings.name = "sRGB"
bpy.ops.mesh.primitive_plane_add(size=2.0)
sheet = bpy.context.active_object
sheet.scale = (VW / 2, VH / 2, 1.0)


def keyed(socket, keys):
    """Keyframes on a node input: [(seconds, value), ...], eased in and out."""
    for t, v in keys:
        socket.default_value = v
        socket.keyframe_insert("default_value", frame=frame(t))


PAPER_GRAIN = 0.035


def surface(name: str, base, grain: float = 0.0):
    """An emission material that shows `base` (or a mix of two colours) mixed towards the photograph by factor
    sockets returned to be keyed. The photograph is sampled through the sheet's own coordinates, so it lines up
    with the frame wherever the surface is."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    co = nt.nodes.new("ShaderNodeTexCoord")
    co.object = sheet
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0.0)
    mp.inputs["Scale"].default_value = (0.5, 0.5, 1.0)
    nt.links.new(co.outputs["Object"], mp.inputs["Vector"])
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image, tex.extension, tex.interpolation = img, "EXTEND", "Cubic"
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    def grained(rgb, amount: float):
        """A colour with paper's fixed, faint fibre, laid in the sheet's own coordinates, so a shape cut from the
        paper (a silhouette before it is inked) carries the very same fibre and no flat patch shows (review, 0.1.4)."""
        colour = nt.nodes.new("ShaderNodeRGB")
        colour.outputs[0].default_value = (*rgb, 1.0)
        if amount <= 0:
            return colour.outputs[0]
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 180.0
        noise.inputs["Detail"].default_value = 6.0
        nt.links.new(co.outputs["Object"], noise.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeMix")
        ramp.data_type = "RGBA"
        ramp.inputs["Factor"].default_value = amount
        nt.links.new(colour.outputs[0], ramp.inputs["A"])
        nt.links.new(noise.outputs["Color"], ramp.inputs["B"])
        return ramp.outputs["Result"]

    src = grained(base, grain)
    appear = None
    if name in ("fill",):                  # a silhouette first rises out of the paper as ink
        rise = nt.nodes.new("ShaderNodeMix")
        rise.data_type = "RGBA"
        nt.links.new(grained(R["paper"], PAPER_GRAIN), rise.inputs["A"])
        nt.links.new(src, rise.inputs["B"])
        appear = rise.inputs["Factor"]
        src = rise.outputs["Result"]
    real = nt.nodes.new("ShaderNodeMix")
    real.data_type = "RGBA"
    nt.links.new(src, real.inputs["A"])
    nt.links.new(tex.outputs["Color"], real.inputs["B"])
    nt.links.new(real.outputs["Result"], emit.inputs["Color"])
    return mat, real.inputs["Factor"], appear


paper_mat, paper_real, _ = surface("paper", R["paper"], grain=PAPER_GRAIN)
sheet.data.materials.append(paper_mat)
keyed(paper_real, R["timing"]["paper"])


def ink_object(name: str, lines, z: float, keys_draw, keys_real):
    """Lines as one curve object, each a spline whose bevel grows from its start to its end."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = R["line"] / 2 * VW / W
    cu.bevel_resolution = 2
    cu.use_fill_caps = True
    cu.bevel_factor_mapping_start = cu.bevel_factor_mapping_end = "SPLINE"
    for pts in lines:
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for p, q in zip(sp.points, pts):
            p.co = (*at(q[0], q[1], z), 1.0)
            p.radius = q[2] if len(q) > 2 else 1.0       # a join of the one line is drawn thin
    ob = bpy.data.objects.new(name, cu)
    sc.collection.objects.link(ob)
    mat, real, _ = surface("ink", R["ink"])
    cu.materials.append(mat)
    for t, v in keys_draw:
        cu.bevel_factor_end = v
        cu.keyframe_insert("bevel_factor_end", frame=frame(t))
    keyed(real, keys_real)
    return ob


T = R["timing"]
for k, group in enumerate(R["groups"]):
    ink_object(f"ink{k}", group["lines"], 0.02 + 0.0005 * k, group["draw"], T["ink"])

if R.get("fill"):                          # the city below its skyline, filled, rising out of the paper as ink
    cu = bpy.data.curves.new("fill", "CURVE")
    cu.dimensions = "2D"
    cu.fill_mode = "BOTH"
    sp = cu.splines.new("POLY")
    pts = R["fill"]
    sp.points.add(len(pts) - 1)
    for p, (x, y) in zip(sp.points, pts):
        p.co = (*at(x, y), 1.0)
    sp.use_cyclic_u = True
    ob = bpy.data.objects.new("fill", cu)
    ob.location.z = 0.01
    sc.collection.objects.link(ob)
    mat, real, appear = surface("fill", R["ink"])
    cu.materials.append(mat)
    keyed(appear, T["fill"])
    keyed(real, T["fill_real"])

# ---------------------------------------------------------------- the camera: straight down, easing in
cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type = "ORTHO"
cam.data.sensor_fit = "HORIZONTAL"      # ortho_scale is the sheet's width, in a tall frame too
cam.location = (0.0, 0.0, 10.0)
for t, s in ((0.0, VW), ((N - 1) / FPS, VW * (1 - R["push"]))):
    cam.data.ortho_scale = s
    cam.data.keyframe_insert("ortho_scale", frame=frame(t))

bpy.ops.render.render(animation=True)
(OUT / "done.json").write_text(json.dumps({"frames": N}), encoding="utf-8")
