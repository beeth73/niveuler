# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Runs inside Blender (not imported by niveuler). Renders one effect as a light layer on black.

    blender -b --factory-startup -P _blender_effects.py -- recipe.json

The recipe is JSON: {"effect": "leak"|"glint"|"rings", "w", "h", "fps", "frames", "out", "seed", "samples", ...}.
Every effect is emitted light only, on pure black, in the Standard view transform, so laying it over a
picture with a screen blend adds light and never repaints (decision D23). Frames: out/f_0001.png ...
Writes out/done.json last, so a half-finished render is never mistaken for a finished one.
"""
import json
import math
import sys
from pathlib import Path

import bpy

R = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text(encoding="utf-8"))
W, H, FPS, N = int(R["w"]), int(R["h"]), int(R["fps"]), int(R["frames"])
OUT = Path(R["out"])
UW = 10.0
UH = UW * H / W

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in [
    e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 1, N
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGB"
sc.render.filepath = str(OUT / "f_")
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
try:
    sc.eevee.taa_render_samples = int(R.get("samples", 16))
except AttributeError:
    pass
world = bpy.data.worlds.new("w")
sc.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 0, 1)

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = UW
cam.location = (0, 0, 10)
bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"


def plane(name, z=0.0, sx=UW, sy=UH):
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, z))
    o = bpy.context.active_object
    o.name = name
    o.scale = (sx, sy, 1)
    return o


def ramp_colors(cr, stops):
    cr.interpolation = "B_SPLINE"
    cr.elements[0].position, cr.elements[0].color = stops[0]
    cr.elements[-1].position, cr.elements[-1].color = stops[-1]
    for pos, col in stops[1:-1]:
        e = cr.elements.new(pos)
        e.color = col


def hexcol(s, a=1.0):
    s = s.lstrip("#")
    srgb = [int(s[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, a)


def key(node, f, v):
    node.outputs[0].default_value = v
    node.outputs[0].keyframe_insert("default_value", frame=f)


def emissive_material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    return m, nt, nt.nodes.new("ShaderNodeOutputMaterial")


def comp(*passes):
    """Compositor chain of glare passes, each a dict: type, threshold, strength, size (+ streaks, angle)."""
    if hasattr(sc, "compositing_node_group"):          # Blender 5: a compositor node group on the scene
        ng = bpy.data.node_groups.new("comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl, go = ng.nodes.new("CompositorNodeRLayers"), ng.nodes.new("NodeGroupOutput")
    else:                                              # Blender 4: the scene's own node tree, a Composite output
        sc.use_nodes = True
        ng = sc.node_tree
        ng.nodes.clear()
        rl, go = ng.nodes.new("CompositorNodeRLayers"), ng.nodes.new("CompositorNodeComposite")
    sock = rl.outputs["Image"]
    for ps in passes:
        gl = ng.nodes.new("CompositorNodeGlare")
        vals = {"Type": ps["type"], "Quality": "High", "Threshold": ps.get("threshold", 0.6),
                "Strength": ps.get("strength", 0.4), "Size": ps.get("size", 0.6)}
        if ps["type"] == "Streaks":
            vals.update({"Streaks": ps.get("streaks", 4), "Streaks Angle": ps.get("angle", 0.0), "Fade": ps.get("fade", 0.9)})
        for k, v in vals.items():
            try:
                gl.inputs[k].default_value = v
            except (KeyError, TypeError, AttributeError):
                _old_glare(gl, k, v)                   # Blender 4 keeps these as node properties, not inputs
        ng.links.new(sock, gl.inputs["Image"])
        sock = gl.outputs["Image"]
    ng.links.new(sock, go.inputs[0])


def _old_glare(gl, k, v):
    """A glare setting on Blender 4's node: its properties have other names and ranges."""
    try:
        if k == "Type":
            gl.glare_type = {"Fog Glow": "FOG_GLOW", "Streaks": "STREAKS", "Bloom": "BLOOM", "Ghosts": "GHOSTS",
                             "Simple Star": "SIMPLE_STAR"}.get(v, "FOG_GLOW")
        elif k == "Quality":
            gl.quality = "HIGH"
        elif k == "Threshold":
            gl.threshold = float(v)
        elif k == "Strength":
            gl.mix = max(-1.0, min(1.0, float(v) * 2 - 1))
        elif k == "Size":
            gl.size = max(1, min(9, round(5 + 4 * float(v))))
        elif k == "Streaks":
            gl.streaks = int(v)
        elif k == "Streaks Angle":
            gl.angle_offset = float(v)
        elif k == "Fade":
            gl.fade = float(v)
    except (AttributeError, TypeError, ValueError):
        pass


def envelope(t, dur, attack, release):
    a = min(1.0, t / attack) if attack > 0 else 1.0
    r = min(1.0, (dur - t) / release) if release > 0 else 1.0
    x = max(0.0, min(a, r))
    return x * x * (3 - 2 * x)


# ------------------------------------------------------------------ leak: flowing film light sweeping across

def leak():
    p = plane("leak")
    m, nt, out = emissive_material("leak")
    L = nt.links.new
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); L(tc.outputs["Object"], sep.inputs[0])
    st = nt.nodes.new("ShaderNodeMapping"); st.inputs["Scale"].default_value = (1.0, 2.4, 1.0)
    L(tc.outputs["Object"], st.inputs[0])
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.noise_dimensions = "4D"
    for k, v in (("Scale", 1.6), ("Detail", 7.0), ("Roughness", 0.55), ("Distortion", 0.9)):
        nz.inputs[k].default_value = v
    L(st.outputs[0], nz.inputs["Vector"])
    wv = nt.nodes.new("ShaderNodeValue"); L(wv.outputs[0], nz.inputs["W"])
    sx = nt.nodes.new("ShaderNodeValue")
    sub = nt.nodes.new("ShaderNodeMath"); sub.operation = "SUBTRACT"; L(sep.outputs[0], sub.inputs[0]); L(sx.outputs[0], sub.inputs[1])
    dv = nt.nodes.new("ShaderNodeMath"); dv.operation = "DIVIDE"; dv.inputs[1].default_value = float(R.get("width", 0.16)); L(sub.outputs[0], dv.inputs[0])
    sq = nt.nodes.new("ShaderNodeMath"); sq.operation = "MULTIPLY"; L(dv.outputs[0], sq.inputs[0]); L(dv.outputs[0], sq.inputs[1])
    ng = nt.nodes.new("ShaderNodeMath"); ng.operation = "MULTIPLY"; ng.inputs[1].default_value = -1.0; L(sq.outputs[0], ng.inputs[0])
    ex = nt.nodes.new("ShaderNodeMath"); ex.operation = "EXPONENT"; L(ng.outputs[0], ex.inputs[0])
    amt = nt.nodes.new("ShaderNodeValue")
    m1 = nt.nodes.new("ShaderNodeMath"); m1.operation = "MULTIPLY"; L(ex.outputs[0], m1.inputs[0]); L(amt.outputs[0], m1.inputs[1])
    # a faint fringe from the gate edge the sweep comes from: leaks start at the edge of the film
    ed = nt.nodes.new("ShaderNodeMath"); ed.operation = "MULTIPLY"; ed.inputs[1].default_value = -1.0 if R.get("direction", "right") == "right" else 1.0
    L(sep.outputs[0], ed.inputs[0])
    eo = nt.nodes.new("ShaderNodeMath"); eo.operation = "ADD"; eo.inputs[1].default_value = 0.5; L(ed.outputs[0], eo.inputs[0])
    ep = nt.nodes.new("ShaderNodeMath"); ep.operation = "POWER"; ep.inputs[1].default_value = 5.0; L(eo.outputs[0], ep.inputs[0])
    eamt = nt.nodes.new("ShaderNodeMath"); eamt.operation = "MULTIPLY"; eamt.inputs[1].default_value = 0.45
    L(ep.outputs[0], eamt.inputs[0])
    ea = nt.nodes.new("ShaderNodeMath"); ea.operation = "MULTIPLY"; L(eamt.outputs[0], ea.inputs[0]); L(amt.outputs[0], ea.inputs[1])
    mk = nt.nodes.new("ShaderNodeMath"); mk.operation = "ADD"; L(m1.outputs[0], mk.inputs[0]); L(ea.outputs[0], mk.inputs[1])
    # noise with gaps: light pools and breaks up instead of filling a band
    nb = nt.nodes.new("ShaderNodeMath"); nb.operation = "SUBTRACT"; nb.inputs[1].default_value = 0.4; L(nz.outputs["Fac"], nb.inputs[0])
    nc = nt.nodes.new("ShaderNodeMath"); nc.operation = "MAXIMUM"; nc.inputs[1].default_value = 0.0; L(nb.outputs[0], nc.inputs[0])
    sh = nt.nodes.new("ShaderNodeMath"); sh.operation = "MULTIPLY"; L(nc.outputs[0], sh.inputs[0]); L(mk.outputs[0], sh.inputs[1])
    s2 = nt.nodes.new("ShaderNodeMath"); s2.operation = "MULTIPLY"; s2.inputs[1].default_value = 2.6; L(sh.outputs[0], s2.inputs[0])
    cl = nt.nodes.new("ShaderNodeMath"); cl.operation = "MINIMUM"; cl.inputs[1].default_value = 1.0; L(s2.outputs[0], cl.inputs[0])
    rp = nt.nodes.new("ShaderNodeValToRGB")
    ramp_colors(rp.color_ramp, [(0.0, (0, 0, 0, 1)), (0.22, (0.38, 0.02, 0.01, 1)), (0.48, (0.95, 0.22, 0.03, 1)),
                                (0.72, (1.0, 0.62, 0.18, 1)), (1.0, (1.0, 0.93, 0.78, 1))])
    L(cl.outputs[0], rp.inputs[0])
    em = nt.nodes.new("ShaderNodeEmission"); L(rp.outputs[0], em.inputs["Color"])
    gain = nt.nodes.new("ShaderNodeMath"); gain.operation = "MULTIPLY"; gain.inputs[1].default_value = float(R.get("strength", 1.35))
    L(cl.outputs[0], gain.inputs[0]); L(gain.outputs[0], em.inputs["Strength"])
    L(em.outputs[0], out.inputs["Surface"])
    p.data.materials.append(m)
    d = 1 if R.get("direction", "right") == "right" else -1
    dur = N / FPS
    for f in range(1, N + 1):
        t = (f - 1) / FPS
        s = t / dur
        key(sx, f, d * (-0.75 + 1.5 * s))
        key(amt, f, math.sin(max(0.0, min(1.0, s)) * math.pi) ** 1.5)
        key(wv, f, t * 0.32 + float(R.get("seed", 0)) * 7.1)
    comp({"type": "Fog Glow", "threshold": 0.55, "strength": 0.35, "size": 0.7})


# ------------------------------------------------------------------ glint: a star of light crossing a point

def glint():
    x0, y0 = R.get("from", [0.15, 0.4])
    x1, y1 = R.get("to", [0.85, 0.6])
    color = hexcol(R.get("color", "#fff3dc"))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=UW * float(R.get("size", 0.006)), location=(0, 0, 1))
    s = bpy.context.active_object
    m, nt, out = emissive_material("glint")
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = color
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    s.data.materials.append(m)
    peak = float(R.get("strength", 60.0))
    dur = N / FPS
    for f in range(1, N + 1):
        t = (f - 1) / FPS
        u = t / dur
        e = u * u * (3 - 2 * u)
        s.location = ((-0.5 + x0 + (x1 - x0) * e) * UW, (0.5 - (y0 + (y1 - y0) * e)) * UH, 1)
        s.keyframe_insert("location", frame=f)
        em.inputs["Strength"].default_value = peak * math.sin(math.pi * u) ** 4  # a brief swell, not a steady star
        em.inputs["Strength"].keyframe_insert("default_value", frame=f)
    comp({"type": "Fog Glow", "threshold": 0.3, "strength": 0.6, "size": 0.8},
         {"type": "Streaks", "threshold": 0.85, "strength": 0.35, "streaks": int(R.get("streaks", 4)),
          "angle": math.radians(float(R.get("angle", 20))), "fade": 0.82})


# ------------------------------------------------------------------ rings: soft rings of light opening from a point

def rings():
    cx, cy = R.get("center", [0.5, 0.5])
    color = hexcol(R.get("color", "#ffd9a0"))
    count = int(R.get("count", 3))
    p = plane("rings")
    m, nt, out = emissive_material("rings")
    L = nt.links.new
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (-(cx - 0.5), (cy - 0.5) * UH / UW, 0)
    mp.inputs["Scale"].default_value = (1.0, UH / UW, 1.0)
    L(tc.outputs["Object"], mp.inputs[0])
    ln = nt.nodes.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"; L(mp.outputs[0], ln.inputs[0])
    total = None
    radii = []
    for _ in range(count):
        r = nt.nodes.new("ShaderNodeValue"); radii.append(r)
        d = nt.nodes.new("ShaderNodeMath"); d.operation = "SUBTRACT"; L(ln.outputs["Value"], d.inputs[0]); L(r.outputs[0], d.inputs[1])
        q = nt.nodes.new("ShaderNodeMath"); q.operation = "DIVIDE"; q.inputs[1].default_value = float(R.get("thickness", 0.012)); L(d.outputs[0], q.inputs[0])
        q2 = nt.nodes.new("ShaderNodeMath"); q2.operation = "MULTIPLY"; L(q.outputs[0], q2.inputs[0]); L(q.outputs[0], q2.inputs[1])
        q3 = nt.nodes.new("ShaderNodeMath"); q3.operation = "MULTIPLY"; q3.inputs[1].default_value = -1.0; L(q2.outputs[0], q3.inputs[0])
        g = nt.nodes.new("ShaderNodeMath"); g.operation = "EXPONENT"; L(q3.outputs[0], g.inputs[0])
        a = nt.nodes.new("ShaderNodeValue"); radii.append(a)
        ga = nt.nodes.new("ShaderNodeMath"); ga.operation = "MULTIPLY"; L(g.outputs[0], ga.inputs[0]); L(a.outputs[0], ga.inputs[1])
        if total is None:
            total = ga.outputs[0]
        else:
            ad = nt.nodes.new("ShaderNodeMath"); ad.operation = "ADD"; L(total, ad.inputs[0]); L(ga.outputs[0], ad.inputs[1]); total = ad.outputs[0]
    # light catches unevenly: a slow noise along the ring makes it brighter in places and nearly gone in others
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.noise_dimensions = "4D"
    nz.inputs["Scale"].default_value = 2.2; nz.inputs["Detail"].default_value = 3.0
    L(mp.outputs[0], nz.inputs["Vector"])
    wv = nt.nodes.new("ShaderNodeValue"); L(wv.outputs[0], nz.inputs["W"])
    nr = nt.nodes.new("ShaderNodeMapRange"); nr.inputs["From Min"].default_value = 0.35; nr.inputs["From Max"].default_value = 0.7
    L(nz.outputs["Fac"], nr.inputs["Value"])
    var = nt.nodes.new("ShaderNodeMath"); var.operation = "MULTIPLY"; L(total, var.inputs[0]); L(nr.outputs["Result"], var.inputs[1])
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = color
    gain = nt.nodes.new("ShaderNodeMath"); gain.operation = "MULTIPLY"; gain.inputs[1].default_value = float(R.get("strength", 1.2))
    L(var.outputs[0], gain.inputs[0]); L(gain.outputs[0], em.inputs["Strength"])
    L(em.outputs[0], out.inputs["Surface"])
    p.data.materials.append(m)
    dur = N / FPS
    reach = float(R.get("reach", 0.6))
    for f in range(1, N + 1):
        t = (f - 1) / FPS
        for k in range(count):
            start = k * dur / (count + 1)
            u = (t - start) / (dur - start) if t >= start else -1
            rr, aa = (0.0, 0.0) if u < 0 else (reach * (1 - (1 - u) ** 2), min(1.0, u * 8) * (1 - u) ** 2.5)
            key(radii[2 * k], f, rr)
            key(radii[2 * k + 1], f, aa)
        key(wv, f, t * 0.6 + float(R.get("seed", 0)) * 3.3)
    comp({"type": "Fog Glow", "threshold": 0.15, "strength": 0.7, "size": 0.75})


{"leak": leak, "glint": glint, "rings": rings}[R["effect"]]()
OUT.mkdir(parents=True, exist_ok=True)
bpy.ops.render.render(animation=True)
(OUT / "done.json").write_text(json.dumps({"frames": N, "w": W, "h": H, "fps": FPS, "blender": bpy.app.version_string}), encoding="utf-8")
