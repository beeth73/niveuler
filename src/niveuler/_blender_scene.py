# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Runs inside Blender (not imported by niveuler). Renders one scene from a recipe, on a transparent film.

    blender -b --factory-startup -P _blender_scene.py -- recipe.json

The recipe is what niveuler.scene describes and checks; this script only builds it. Today one kind of object, a
title: the words as solid letters with depth and a bevel, in a stone or metal, lit by a sun that can sweep across
them so the light rakes over the bevels as on a carved facade, seen by a camera that eases in. The film is
transparent, so the scene goes over the cut as a layer with its own alpha. Frames: out/f_0001.png ... RGBA,
16-bit, Standard view transform (what was lit is what is laid over). Writes out/done.json last.
"""
import json
import math
import sys
from pathlib import Path

import bpy

R = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text(encoding="utf-8"))
W, H, FPS, N = int(R["w"]), int(R["h"]), int(R["fps"]), int(R["frames"])
OUT = Path(R["out"])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.edit.keyframe_new_interpolation_type = "SINE"   # eased, as a camera operator would
sc = bpy.context.scene
engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 1, N
sc.render.film_transparent = True
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA"
sc.render.image_settings.color_depth = "16"
sc.render.filepath = str(OUT / "f_")
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.eevee.taa_render_samples = int(R["samples"])

# ---------------------------------------------------------------- the world: a dim sky, so shadows are not black
world = bpy.data.worlds.new("sky")
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (*R["sky"], 1.0)
bg.inputs["Strength"].default_value = 1.0

# ---------------------------------------------------------------- the material
m = R["material"]
mat = bpy.data.materials.new("stone")
mat.use_nodes = True
nt = mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (*m["color"], 1.0)
bsdf.inputs["Roughness"].default_value = m["roughness"]
bsdf.inputs["Metallic"].default_value = m["metallic"]
if m["grain"] > 0:      # a fine grain in the surface, as cut stone has; fixed, so every render is the same
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 60.0
    noise.inputs["Detail"].default_value = 8.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = m["grain"]
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

# ---------------------------------------------------------------- the title
font = bpy.data.fonts.load(R["font"])
cu = bpy.data.curves.new("title", "FONT")
cu.body = R["words"]
cu.font = font
cu.align_x, cu.align_y = "CENTER", "CENTER"
cu.size = 1.0
cu.space_line = 1.1
cu.extrude = R["depth"]
cu.bevel_depth = R["bevel"]
cu.bevel_resolution = 4
title = bpy.data.objects.new("title", cu)
sc.collection.objects.link(title)
title.data.materials.append(mat)
title.rotation_euler = (math.radians(90), 0.0, 0.0)          # standing up, facing the camera on -Y
bpy.context.view_layer.update()

LENS, SENSOR, DIST = 50.0, 36.0, 10.0
view_w = DIST * SENSOR / LENS                                  # what the camera sees across, at the title
view_h = view_w * H / W
k = R["width"] * view_w / max(1e-6, title.dimensions.x)
k = min(k, R["max_height"] * view_h / max(1e-6, title.dimensions.y))    # long words fit, a tall block too
title.scale = (k, k, k)
title.location = (0.0, 0.0, (0.5 - R["y"]) * view_h)

# ---------------------------------------------------------------- the camera: eases in, a little round the words
aim = bpy.data.objects.new("aim", None)
sc.collection.objects.link(aim)
aim.location = (0.0, 0.0, 0.0)          # the frame's middle, so the words sit at `y` and not always centred
cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.lens, cam.data.sensor_width = LENS, SENSOR
cam.data.sensor_fit = "HORIZONTAL"      # the lens covers the width, as the sizes above assume, in any frame shape
look = cam.constraints.new("TRACK_TO")
look.target, look.track_axis, look.up_axis = aim, "TRACK_NEGATIVE_Z", "UP_Y"
c = R["camera"]
for frame, (push, side) in ((1, (c["from"], -c["round"])), (N, (c["to"], c["round"]))):
    cam.location = (side * DIST, -DIST * push, -c["low"] * DIST)
    cam.keyframe_insert("location", frame=frame)

# ---------------------------------------------------------------- the light: a low sun that sweeps across
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sc.collection.objects.link(sun)
L = R["light"]
sun.data.energy = L["strength"]
sun.data.angle = math.radians(2.0)
for frame, (az, el) in ((1, L["from"]), (N, L["to"])):
    # azimuth from the camera's left (-90) through straight on (0) to its right; elevation above the horizon
    sun.rotation_euler = (math.radians(90 - el), 0.0, math.radians(az))
    sun.keyframe_insert("rotation_euler", frame=frame)

bpy.ops.render.render(animation=True)
(OUT / "done.json").write_text(json.dumps({"frames": N}), encoding="utf-8")
