"""Models the props and renders each on a clear background. Only we need this: users get the pictures in props/.

    blender -b --factory-startup -P make_props.py [-- helmet vest rifle]
"""
import math, sys
from pathlib import Path
import bpy
from mathutils import Vector

OUT = Path(__file__).parent / 'props'


def material(name, colour, rough=.8, metal=0, weave=0, camo=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    t = m.node_tree; b = t.nodes['Principled BSDF']; link = t.links.new
    b.inputs['Roughness'].default_value, b.inputs['Metallic'].default_value = rough, metal
    where = t.nodes.new('ShaderNodeTexCoord').outputs['Object']
    big = t.nodes.new('ShaderNodeTexNoise'); big.inputs['Scale'].default_value = 3.2; big.inputs['Detail'].default_value = 3
    ramp = t.nodes.new('ShaderNodeValToRGB'); link(where, big.inputs['Vector']); link(big.outputs[0], ramp.inputs[0]); link(ramp.outputs[0], b.inputs['Base Color'])
    e = ramp.color_ramp.elements
    if camo:
        ramp.color_ramp.interpolation = 'CONSTANT'
        e[0].color = (*colour, 1); e[1].position = .5; e[1].color = (*camo[0], 1); e.new(.6).color = (*camo[1], 1)
    else:
        e[0].position, e[1].position = .3, .75; e[0].color = (*[c * .6 for c in colour], 1); e[1].color = (*colour, 1)
    fine = t.nodes.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value = 90 if weave else 25; fine.inputs['Detail'].default_value = 6
    bump = t.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = weave or .12; bump.inputs['Distance'].default_value = .02
    link(where, fine.inputs['Vector']); link(fine.outputs[0], bump.inputs['Height']); link(bump.outputs[0], b.inputs['Normal'])
    return m


def finish(o, m, bevel=.02, smooth=0):
    o.data.materials.append(m)
    if bevel:
        x = o.modifiers.new('b', 'BEVEL'); x.width = bevel; x.segments = 3
    if smooth:
        x = o.modifiers.new('s', 'SUBSURF'); x.levels = x.render_levels = smooth
    bpy.context.view_layer.objects.active = o; bpy.ops.object.shade_smooth()
    return o


def box(m, at, size, turn=(0, 0, 0), bevel=.02, smooth=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at, rotation=[math.radians(a) for a in turn])
    o = bpy.context.object; o.scale = size; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, m, bevel, smooth)


def tube(m, at, r, length, axis='X', bevel=.01):
    turn = dict(X=(0, math.pi / 2, 0), Y=(math.pi / 2, 0, 0), Z=(0, 0, 0))[axis]
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=r, depth=length, location=at, rotation=turn)
    return finish(bpy.context.object, m, bevel)


def helmet():
    shell = material('shell', (.075, .085, .045), .7, camo=((.14, .125, .07), (.035, .04, .025)))
    black = material('black', (.02, .02, .022), .45); web = material('web', (.10, .10, .06), .95, weave=.5)
    edge = lambda x: .06 - .42 * min(1, abs(x)) ** 2.2              # the rim is high over the face and low over the ears
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=64, radius=1); o = bpy.context.object
    for v in o.data.vertices:
        v.co.z = max(v.co.z, edge(v.co.x)) * .93; v.co.y *= 1.12
    finish(o, shell, 0)
    c = bpy.data.curves.new('rim', 'CURVE'); c.dimensions = '3D'; c.bevel_depth = .035; c.materials.append(black)
    n = 120; s = c.splines.new('POLY'); s.points.add(n - 1); s.use_cyclic_u = True
    for i in range(n):
        x, y = math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n); z = edge(x); k = math.sqrt(max(0, 1 - z * z))
        s.points[i].co = (x * k * 1.005, y * k * 1.125, z * .93, 1)
    bpy.context.collection.objects.link(bpy.data.objects.new('rim', c))
    box(black, (0, -1.0, .47), (.34, .10, .34), (-27, 0, 0), .03); box(black, (0, -1.07, .50), (.20, .10, .20), (-27, 0, 0), .03)     # mount on the brow
    for x in (-1, 1):
        box(black, (x * .93, -.25, .22), (.10, .95, .13), (0, x * 14, 0), .03)
        for y in (-.55, -.3, -.05): box(black, (x * .99, y, .235), (.06, .09, .17), (0, x * 14, 0), .015)
        box(web, (x * .47, -.72, .66), (.30, .34, .04), (-47, x * 22, x * 14), .02)
        tube(black, (x * .99, -.18, -.38), .30, .24, bevel=.07); tube(shell, (x * 1.12, -.18, -.38), .22, .08, bevel=.03)             # headset
        box(black, (x * 1.0, -.18, -.02), (.07, .10, .45))
    return (0, -.1, .22), 2.75


def vest():
    cloth = material('jacket', (.055, .06, .035), .95, weave=.6, camo=((.095, .085, .05), (.03, .032, .02)))
    web = material('web', (.12, .115, .07), .95, weave=.6); dark = material('dark', (.03, .03, .025), .8, weave=.4)
    box(cloth, (0, 0, -.35), (1.75, .95, 2.3), bevel=.25, smooth=2)
    for x in (-1, 1):
        box(cloth, (x * .82, .02, .28), (.75, .78, .85), (0, x * 24, 0), .22, 2); box(cloth, (x * 1.12, -.02, -.45), (.52, .62, 1.5), (0, -x * 9, 0), .2, 2)
        box(web, (x * .47, -.42, .55), (.30, .12, .85), (-16, 0, 0), .03); box(dark, (x * .47, -.52, .34), (.34, .06, .14), (-10, 0, 0))
    bpy.ops.mesh.primitive_torus_add(location=(0, .02, .74), major_radius=.46, minor_radius=.17)                                    # collar
    finish(bpy.context.object, cloth, 0).scale = (1, .85, .9)
    box(web, (0, -.50, -.32), (1.30, .20, 1.35), bevel=.05)
    for z in (.18, .04, -.10): box(dark, (0, -.61, z), (1.22, .025, .055), bevel=.008)
    for x in (-.41, 0, .41):
        box(web, (x, -.68, -.55), (.37, .20, .72), bevel=.04); box(dark, (x, -.70, -.10), (.27, .13, .30), bevel=.03)
        box(web, (x, -.80, -.30), (.35, .035, .24), bevel=.015); box(dark, (x, -.825, -.40), (.09, .02, .12), bevel=.008)
    box(dark, (-.42, -.65, .22), (.30, .12, .36), bevel=.03); tube(dark, (-.52, -.65, .60), .022, .5, 'Z')                          # radio
    box(web, (.33, -.63, .16), (.46, .05, .24), bevel=.015)                                                                        # patch
    return (0, 0, -.1), 2.9


def rifle():
    steel = material('steel', (.035, .036, .04), .38, .75); poly = material('polymer', (.03, .03, .03), .6); tan = material('tan', (.23, .165, .09), .7)
    box(steel, (0, 0, .03), (1.05, .13, .22)); box(steel, (.05, 0, .16), (1.0, .10, .08), bevel=.015)
    for i in range(22): box(steel, (-.42 + i * .078, 0, .215), (.045, .09, .035), bevel=.006)
    box(tan, (.92, 0, .07), (.85, .17, .19), bevel=.04)
    for i in range(6): box(poly, (.62 + i * .12, -.086, .075), (.07, .01, .055), bevel=.004)
    tube(steel, (1.62, 0, .07), .032, .65); tube(steel, (1.98, 0, .07), .052, .20)
    for i in range(3): box(poly, (1.93 + i * .05, -.05, .07), (.02, .02, .06), bevel=.003)
    box(poly, (-.36, 0, -.24), (.16, .11, .40), (0, 20, 0), .035); box(poly, (.04, 0, -.10), (.25, .11, .12))
    for i in range(6): box(tan, (.10 + i * i * .006, 0, -.20 - i * .075), (.20, .09, .10), (0, -4 - i * 4, 0))                      # magazine
    tube(poly, (-.13, 0, -.14), .012, .22); box(poly, (-.13, 0, -.09), (.025, .03, .09), (0, -15, 0), .008)
    tube(steel, (-.72, 0, .06), .045, .5); box(tan, (-.95, 0, 0), (.42, .12, .24), bevel=.04); box(poly, (-1.17, 0, -.03), (.05, .13, .36))
    box(poly, (.12, 0, .30), (.24, .11, .08), bevel=.015); tube(poly, (.13, 0, .41), .085, .34); tube(steel, (.31, 0, .41), .095, .05)
    box(tan, (.95, 0, -.13), (.10, .09, .28), bevel=.03)
    return (.4, 0, 0), 3.5


for name in sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ('helmet', 'vest', 'rifle'):
    bpy.ops.wm.read_factory_settings(use_empty=True); s = bpy.context.scene
    middle, width = globals()[name]()
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); s.collection.objects.link(cam); s.camera = cam
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = width; cam.location = (middle[0], -6, middle[2]); cam.rotation_euler = (math.pi / 2, 0, 0)
    for at, power, size, colour in (((-3, -4, 4), 420, 2, (1, .95, .88)), ((3.5, -3, .5), 90, 3, (.8, .88, 1)), ((2, 3.5, 3), 500, 1, (.85, .92, 1)), ((-2.5, 3, 1), 250, 1, (1, .9, .8))):
        l = bpy.data.lights.new('l', 'AREA'); l.energy, l.size, l.color = power, size, colour
        o = bpy.data.objects.new('l', l); s.collection.objects.link(o); o.location = at; o.rotation_euler = (-Vector(at)).to_track_quat('-Z', 'Y').to_euler()
    w = bpy.data.worlds.new('w'); w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (.12, .12, .13, 1); s.world = w
    s.render.engine = 'CYCLES'; s.cycles.samples = 96; s.cycles.use_denoising = True; s.render.film_transparent = True; s.view_settings.view_transform = 'AgX'
    p = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('OPTIX', 'CUDA', 'HIP'):
        try: p.compute_device_type = kind; p.get_devices()
        except TypeError: continue
        if any(d.type == kind for d in p.devices):
            for d in p.devices: d.use = d.type == kind
            s.cycles.device = 'GPU'; break
    s.render.resolution_x, s.render.resolution_y = 1200, 600 if name == 'rifle' else 1200
    s.render.image_settings.color_mode = 'RGBA'; s.render.filepath = str(OUT / f'{name}.png'); bpy.ops.render.render(write_still=True)
