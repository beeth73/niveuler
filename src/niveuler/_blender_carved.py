# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Runs inside Blender (not imported by niveuler). Carves words into a slab of stone, from a recipe.

    blender -b --factory-startup -P _blender_carved.py -- recipe.json

niveuler sets the words and hands over a height map (white the stone's face, darker deeper, each stroke a V).
Here a slab is cut to that map as real geometry, so a low sun raking across it throws real shadows into the
letters, as on a foundation stone; the stone's colour and grain are made here, the same on every render. The
camera looks straight at the slab and eases in. Frames: out/f_0001.png ... RGB, 16-bit, Standard view transform,
opaque. Writes out/done.json last.
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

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
sc.render.film_transparent = False
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGB"
sc.render.image_settings.color_depth = "16"
sc.render.filepath = str(OUT / "f_")
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.eevee.taa_render_samples = int(R["samples"])

world = bpy.data.worlds.new("sky")          # a dim sky, so the shadows in the cuts are not black
sc.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (*R["sky"], 1.0)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0

# ---------------------------------------------------------------- the slab, cut to the height map
OVER = float(R["over"])                     # the slab is this much larger than the frame, for the camera's push
SW = 16.0                                   # the slab's width in Blender units
SH = SW * H / W
across = min(1600, int(W * OVER * 0.75))    # vertices across: about one for every 1.3 pixels of the frame
down = max(2, round(across * H / W))
bpy.ops.mesh.primitive_grid_add(x_subdivisions=across, y_subdivisions=down, size=1.0, calc_uvs=True)
slab = bpy.context.active_object
slab.name = "slab"
slab.scale = (SW * OVER, SH * OVER, 1.0)
slab.rotation_euler = (math.radians(90), 0.0, 0.0)          # standing up, its face towards the camera on -Y

relief = bpy.data.images.load(R["relief"])
relief.colorspace_settings.name = "Non-Color"
tex = bpy.data.textures.new("relief", "IMAGE")
tex.image = relief
tex.extension = "EXTEND"
cut = slab.modifiers.new("cut", "DISPLACE")
cut.texture, cut.texture_coords = tex, "UV"
cut.mid_level = 1.0                          # white, the face, stays where it is; the letters go in
cut.strength = R["depth"] * SW              # in Blender units: a share of the slab's width
cut.direction = "NORMAL"
bpy.ops.object.shade_smooth()

# ---------------------------------------------------------------- the stone: two buffs, a grain, dust in the cuts
m = R["material"]
mat = bpy.data.materials.new("stone")
mat.use_nodes = True
nt = mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
bsdf.inputs["Roughness"].default_value = max(0.8, m["roughness"])
bsdf.inputs["Metallic"].default_value = 0.0
uv = nt.nodes.new("ShaderNodeTexCoord")
broad = nt.nodes.new("ShaderNodeTexNoise")            # the slow change of colour across a dressed block
broad.inputs["Scale"].default_value = 2.5
broad.inputs["Detail"].default_value = 6.0
nt.links.new(uv.outputs["Object"], broad.inputs["Vector"])
ramp = nt.nodes.new("ShaderNodeValToRGB")
base = m["color"]
ramp.color_ramp.elements[0].color = (base[0] * 0.68, base[1] * 0.62, base[2] * 0.52, 1.0)
ramp.color_ramp.elements[1].color = (min(1, base[0] * 1.08), min(1, base[1] * 1.02), base[2] * 0.9, 1.0)
ramp.color_ramp.elements.new(0.5).color = (base[0] * 0.9, base[1] * 0.82, base[2] * 0.68, 1.0)
fine = nt.nodes.new("ShaderNodeTexNoise")             # a second, smaller mottle, as a stone's grains vary
fine.inputs["Scale"].default_value = 14.0
fine.inputs["Detail"].default_value = 8.0
nt.links.new(uv.outputs["Object"], fine.inputs["Vector"])
both = nt.nodes.new("ShaderNodeMix")
both.data_type = "FLOAT"
both.inputs["Factor"].default_value = 0.35
nt.links.new(broad.outputs["Fac"], both.inputs["A"])
nt.links.new(fine.outputs["Fac"], both.inputs["B"])
nt.links.new(both.outputs["Result"], ramp.inputs["Fac"])
streak_at = nt.nodes.new("ShaderNodeMapping")         # rain streaks: noise stretched down the face
streak_at.inputs["Scale"].default_value = (6.0, 6.0, 0.35)
nt.links.new(uv.outputs["Object"], streak_at.inputs["Vector"])
streak = nt.nodes.new("ShaderNodeTexNoise")
streak.inputs["Scale"].default_value = 3.0
streak.inputs["Detail"].default_value = 4.0
nt.links.new(streak_at.outputs["Vector"], streak.inputs["Vector"])
streak_ramp = nt.nodes.new("ShaderNodeValToRGB")
streak_ramp.color_ramp.elements[0].position = 0.5
streak_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
streak_ramp.color_ramp.elements[1].position = 0.75
streak_ramp.color_ramp.elements[1].color = (0.78, 0.76, 0.74, 1.0)
nt.links.new(streak.outputs["Fac"], streak_ramp.inputs["Fac"])
weather = nt.nodes.new("ShaderNodeMix")
weather.data_type = "RGBA"
weather.blend_type = "MULTIPLY"
weather.inputs["Factor"].default_value = 1.0
nt.links.new(ramp.outputs["Color"], weather.inputs["A"])
nt.links.new(streak_ramp.outputs["Color"], weather.inputs["B"])
img = nt.nodes.new("ShaderNodeTexImage")              # the cut, to darken it with the dust that gathers there
img.image = relief
img.extension = "EXTEND"
nt.links.new(uv.outputs["UV"], img.inputs["Vector"])
dust = nt.nodes.new("ShaderNodeMix")
dust.data_type = "RGBA"
dust.blend_type = "MULTIPLY"
inv = nt.nodes.new("ShaderNodeMath")
inv.operation = "SUBTRACT"
inv.inputs[0].default_value = 1.0
nt.links.new(img.outputs["Color"], inv.inputs[1])
nt.links.new(inv.outputs["Value"], dust.inputs["Factor"])
dust.inputs["B"].default_value = (0.72, 0.68, 0.62, 1.0)
nt.links.new(weather.outputs["Result"], dust.inputs["A"])
nt.links.new(dust.outputs["Result"], bsdf.inputs["Base Color"])
grain = nt.nodes.new("ShaderNodeTexNoise")            # the stone's grain, finer than the cut
grain.inputs["Scale"].default_value = 220.0
grain.inputs["Detail"].default_value = 10.0
grain.inputs["Roughness"].default_value = 0.65
nt.links.new(uv.outputs["Object"], grain.inputs["Vector"])
pits = nt.nodes.new("ShaderNodeTexVoronoi")           # the small pits of a sandstone
pits.inputs["Scale"].default_value = 140.0
nt.links.new(uv.outputs["Object"], pits.inputs["Vector"])
mix = nt.nodes.new("ShaderNodeMath")
mix.operation = "MULTIPLY_ADD"
nt.links.new(pits.outputs["Distance"], mix.inputs[0])
mix.inputs[1].default_value = 0.6
nt.links.new(grain.outputs["Fac"], mix.inputs[2])
tool_at = nt.nodes.new("ShaderNodeMapping")           # a dressed face: fine diagonal marks of the chisel
tool_at.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(35))
nt.links.new(uv.outputs["Object"], tool_at.inputs["Vector"])
tool = nt.nodes.new("ShaderNodeTexWave")
tool.inputs["Scale"].default_value = 9.0
tool.inputs["Distortion"].default_value = 6.0
tool.inputs["Detail"].default_value = 3.0
nt.links.new(tool_at.outputs["Vector"], tool.inputs["Vector"])
marks = nt.nodes.new("ShaderNodeMath")
marks.operation = "MULTIPLY_ADD"
nt.links.new(tool.outputs["Fac"], marks.inputs[0])
marks.inputs[1].default_value = 0.08
nt.links.new(mix.outputs["Value"], marks.inputs[2])
swell = nt.nodes.new("ShaderNodeTexNoise")            # a hand-dressed face is never flat: a slow undulation
swell.inputs["Scale"].default_value = 4.0
swell.inputs["Detail"].default_value = 2.0
nt.links.new(uv.outputs["Object"], swell.inputs["Vector"])
face = nt.nodes.new("ShaderNodeMath")
face.operation = "MULTIPLY_ADD"
nt.links.new(swell.outputs["Fac"], face.inputs[0])
face.inputs[1].default_value = 2.5
nt.links.new(marks.outputs["Value"], face.inputs[2])
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.07
bump.inputs["Distance"].default_value = 0.02
nt.links.new(face.outputs["Value"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
slab.data.materials.append(mat)

# ---------------------------------------------------------------- the camera: straight on, easing in
LENS, SENSOR = 50.0, 36.0
DIST = SW * LENS / SENSOR                    # at this distance the lens sees the slab's width at OVER = 1
cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.lens, cam.data.sensor_width, cam.data.sensor_fit = LENS, SENSOR, "HORIZONTAL"
cam.data.clip_start, cam.data.clip_end = 0.1, 200.0
cam.rotation_euler = (math.radians(90), 0.0, 0.0)          # looking along +Y, at the slab's face
push = float(R["push"])
for frame, k in ((1, 1.0), (N, 1.0 - push)):
    cam.location = (0.0, -DIST * k, 0.0)
    cam.keyframe_insert("location", frame=frame)

# ---------------------------------------------------------------- the light: a low sun raking across the face
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sc.collection.objects.link(sun)
L = R["light"]
sun.data.angle = math.radians(1.5)
FACE = Vector((0.0, -1.0, 0.0))             # the slab faces the camera


def on_face(euler) -> float:
    """How squarely the sun falls on the slab's face, 0 (along it) to 1 (straight on)."""
    to_sun = euler.to_matrix() @ Vector((0.0, 0.0, 1.0))
    return max(0.04, to_sun.dot(FACE))


first = min(on_face(Euler((math.radians(90 - el), 0.0, math.radians(az)))) for az, el in (L["from"], L["to"]))
#        the strength is set for the lower, raking sun; every frame is as bright as that one
for frame, (az, el) in ((1, L["from"]), (N, L["to"])):
    sun.rotation_euler = (math.radians(90 - el), 0.0, math.radians(az))
    sun.keyframe_insert("rotation_euler", frame=frame)
for frame in range(1, N + 1):        # the face equally bright on every frame, as the light comes round: keyed only
    sc.frame_set(frame)              # at the ends, the strength and the angle drifted apart and the stone swelled
    sun.data.energy = L["strength"] * first / on_face(sun.matrix_world.to_euler())
    sun.data.keyframe_insert("energy", frame=frame)
sc.frame_set(1)

bpy.ops.render.render(animation=True)
(OUT / "done.json").write_text(json.dumps({"frames": N}), encoding="utf-8")
