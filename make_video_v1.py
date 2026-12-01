# ============================================================================
#  THE NIGHT THE VILLAGE WENT SILENT  -  full procedural 3D short for Blender
#  Built to run headless on a Colab T4:  blender -b -P make_video.py -- <args>
#  args: <out_dir> <samples> <width> <frames|all|none> [noencode]
#  No external assets. Everything (terrain, village, pines, people, snow,
#  sky, moon, fog, camera moves, grade, captions) is generated here.
# ============================================================================
import bpy, bmesh, math, os, sys, random, subprocess, json, time
from mathutils import Vector, Matrix, Euler, noise

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT   = os.path.abspath(argv[0]) if argv else "frames"
SMP   = int(argv[1]) if len(argv) > 1 else 64
WID   = int(argv[2]) if len(argv) > 2 else 720
SPEC  = argv[3] if len(argv) > 3 else "all"
NOENC = "noencode" in argv
FPS   = int(os.environ.get("FPS", "30"))
HERE  = os.path.dirname(os.path.abspath(__file__))
rnd   = random.Random(20261130)
VOL = os.environ.get("VOL", "1") == "1"      # volumetric fog on/off
BNC = int(os.environ.get("BNC", "6"))        # max bounces
NOISE_N = int(os.environ.get("NOISE_N", "240"))
MINL = os.environ.get("LIGHTS", "full") == "min"

# ---------------------------------------------------------------- helpers
def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def mat(name, col, rough=0.7, metal=0.0, emit=None, estr=0.0, sss=0.0, alpha=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if "Subsurface Weight" in b.inputs: b.inputs["Subsurface Weight"].default_value = sss
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha; m.blend_method = "BLEND"
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = estr
    return m

def obj(name, me, m=None, loc=(0,0,0), rot=(0,0,0), scl=(1,1,1)):
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    o.location = loc; o.rotation_euler = Euler(rot); o.scale = scl
    if m: o.data.materials.append(m)
    return o

def cube(name, size=(1,1,1), m=None, loc=(0,0,0), rot=(0,0,0)):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bm.to_mesh(me); bm.free(); return obj(name, me, m, loc, rot)

def cone(name, r1, r2, depth, m=None, loc=(0,0,0), rot=(0,0,0), seg=12):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=depth)
    bm.to_mesh(me); bm.free(); return obj(name, me, m, loc, rot)

def sphere(name, r, m=None, loc=(0,0,0), scl=(1,1,1), seg=16):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(6, seg//2), radius=r)
    bm.to_mesh(me); bm.free(); return obj(name, me, m, loc, (0,0,0), scl)

def smooth_shade(o):
    for p in o.data.polygons: p.use_smooth = True

# ---------------------------------------------------------------- world / sky
clear()
sc = bpy.context.scene
sc.render.fps = FPS
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Punchy"
except Exception:
    try: sc.view_settings.view_transform = "Filmic"
    except Exception: pass
sc.view_settings.exposure = -1.05
print('VIEW', sc.view_settings.view_transform, '|', sc.view_settings.look, flush=True)

world = bpy.data.worlds.new("Night"); sc.world = world; world.use_nodes = True
wnt = world.node_tree
bg = wnt.nodes["Background"]
bg.inputs["Color"].default_value = (0.020, 0.035, 0.075, 1)
bg.inputs["Strength"].default_value = 1.0
# gradient sky: darker at the zenith, pale blue at the horizon (moonlit haze)
tc = wnt.nodes.new("ShaderNodeTexCoord")
sep = wnt.nodes.new("ShaderNodeSeparateXYZ")
ramp = wnt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.0
ramp.color_ramp.elements[0].color = (0.006, 0.012, 0.035, 1)
ramp.color_ramp.elements[1].position = 1.0
ramp.color_ramp.elements[1].color = (0.10, 0.16, 0.28, 1)
wnt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
wnt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
wnt.links.new(ramp.outputs["Color"], bg.inputs["Color"])

# stars: tiny emissive dots on a far shell
STAR = mat("Star", (1,1,1), emit=(0.85,0.92,1.0), estr=6.0)
for i in range(NOISE_N):
    u = rnd.random() * math.tau; v = math.acos(rnd.uniform(0.02, 1.0))
    R = 900.0
    p = (R*math.sin(v)*math.cos(u), R*math.sin(v)*math.sin(u), R*math.cos(v) + 40)
    s = sphere(f"star{i}", rnd.uniform(1.6, 3.4), STAR, p, seg=6)

# moon
MOONM = mat("Moon", (1,1,1), emit=(0.88, 0.93, 1.0), estr=70.0)
moon = sphere("Moon", 34.0, MOONM, (60, 250, 150), seg=32)
smooth_shade(moon)

# ---------------------------------------------------------------- terrain
SNOW = mat("Snow", (0.58, 0.66, 0.80), rough=0.74, sss=0.18)
nt = SNOW.node_tree; b = nt.nodes["Principled BSDF"]
nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 26.0
nz.inputs["Detail"].default_value = 8.0
bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.22
nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])

def terrain():
    me = bpy.data.meshes.new("Terrain"); bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=120, y_segments=120, size=260.0)
    bm.to_mesh(me); bm.free()
    o = obj("Terrain", me, SNOW)
    for v in o.data.vertices:
        p = v.co
        d = math.hypot(p.x, p.y)
        h = noise.noise(Vector((p.x*0.012, p.y*0.012, 0.5))) * 3.2
        h += noise.noise(Vector((p.x*0.05, p.y*0.05, 2.5))) * 0.55
        # the village street is a flat clearing; the ridge rises behind it
        flat = max(0.0, min(1.0, (d - 14.0) / 26.0))
        ridge = max(0.0, (p.y - 30.0) / 90.0) ** 1.5 * 38.0
        v.co.z = h * flat + ridge
    smooth_shade(o)
    return o
ground = terrain()

# snow banks along the street
for i in range(26):
    x = rnd.uniform(-16, 16); y = rnd.uniform(-12, 16)
    if abs(x) < 5.0 and -10 < y < 12: continue
    r = rnd.uniform(0.8, 2.6)
    s = sphere(f"bank{i}", r, SNOW, (x, y, -0.25*r), (1, 1, rnd.uniform(0.35, 0.6)), seg=10)
    smooth_shade(s)

# ---------------------------------------------------------------- village
WOOD   = mat("Wood", (0.085, 0.062, 0.050), rough=0.85)
PLAST  = mat("Plaster", (0.34, 0.30, 0.26), rough=0.9)
ROOFM  = mat("RoofSnow", (0.82, 0.88, 0.97), rough=0.7, sss=0.15)
DARK   = mat("Dark", (0.02, 0.025, 0.035), rough=0.95)
WIN    = mat("Window", (1.0, 0.72, 0.38), emit=(1.0, 0.66, 0.30), estr=32.0)
WINCOOL= mat("WindowCool", (0.6, 0.75, 1.0), emit=(0.55, 0.72, 1.0), estr=4.0)

def house(name, loc, rotz, w=4.2, d=5.0, h=3.4, warm=True, lit=3):
    x, y, z = loc
    g = []
    g.append(cube(name+"_walls", (w, d, h), WOOD, (x, y, z + h/2), (0,0,rotz)))
    # pyramid snow roof
    roof = cone(name+"_roof", w*0.86, 0.10, h*0.62, ROOFM, (x, y, z + h + h*0.31), (0,0,rotz), seg=4)
    roof.rotation_euler = Euler((0, 0, rotz + math.pi/4))
    g.append(roof)
    # stone base
    g.append(cube(name+"_base", (w*1.06, d*1.06, 0.5), PLAST, (x, y, z + 0.25), (0,0,rotz)))
    # windows on the street-facing side (-Y after rotation): use local offsets
    R = Matrix.Rotation(rotz, 3, 'Z')
    m = WIN if warm else WINCOOL
    for i in range(lit):
        lx = (-w*0.28 + i * (w*0.28))
        p = Vector((lx, -d/2 - 0.03, z + h*0.55))
        wp = Vector((x, y, 0)) + R @ p
        g.append(cube(name+f"_win{i}", (w*0.17, 0.06, h*0.22), m, (wp.x, wp.y, wp.z), (0,0,rotz)))
        # warm spill light inside the house (cheap: 1 point light per house)
        if warm and i == 0 and not MINL:
            L = bpy.data.lights.new(name+"_glow", "POINT")
            L.energy = 90.0; L.color = (1.0, 0.62, 0.28); L.shadow_soft_size = 1.6
            lo = bpy.data.objects.new(name+"_glowO", L); sc.collection.objects.link(lo)
            lo.location = (x, y - d*0.5 - 0.8, z + h*0.45)
    return g

# a crooked street of houses on both sides, receding to +Y
HX = [-9.5, -8.8, -10.4, -9.9, -11.0, -10.2]
for i, y in enumerate([-4.0, 2.0, 8.0, 14.0, 20.0, 26.0]):
    jitter = rnd.uniform(-0.9, 0.9)
    house(f"H{i}", (HX[i] + jitter, y, 0.0), math.radians(90 + rnd.uniform(-8, 8)),
          w=rnd.uniform(3.8, 4.6), d=rnd.uniform(4.4, 5.4), h=rnd.uniform(3.0, 3.8),
          warm=(i % 3 != 2), lit=rnd.choice([2, 3]))
for i, y in enumerate([-3.0, 3.0, 9.0, 15.0, 21.0, 27.0]):
    jitter = rnd.uniform(-0.9, 0.9)
    house(f"R{i}", (10.1 - jitter, y, 0.0), math.radians(-90 + rnd.uniform(-8, 8)),
          w=rnd.uniform(3.8, 4.6), d=rnd.uniform(4.4, 5.4), h=rnd.uniform(3.0, 3.8),
          warm=(i % 3 != 1), lit=rnd.choice([2, 3]))

# bell tower at the head of the street (the landmark the camera finds)
TZ = 0.0
tower = cube("Tower", (3.0, 3.0, 11.0), PLAST, (0, 33.0, TZ + 5.5))
tower_roof = cone("TowerRoof", 2.5, 0.05, 4.2, ROOFM, (0, 33.0, TZ + 12.6), seg=8)
smooth_shade(tower_roof)
cube("TowerWin", (1.0, 0.1, 1.4), WIN, (0, 31.45, TZ + 8.6))
TL = bpy.data.lights.new("TowerLight", "POINT"); TL.energy = 420.0; TL.color = (1.0, 0.7, 0.34)
TL.shadow_soft_size = 2.0
tlo = bpy.data.objects.new("TowerLightO", TL); sc.collection.objects.link(tlo); tlo.location = (0, 31.0, 9.0)

# ---------------------------------------------------------------- pines
NEEDLE = mat("Needles", (0.030, 0.055, 0.045), rough=0.9)
def pine(name, loc, h):
    x, y, z = loc
    trunk = cone(name+"_t", h*0.030, h*0.018, h*0.30, WOOD, (x, y, z + h*0.15), seg=7)
    tiers = 4
    for i in range(tiers):
        f = i / tiers
        r = h * 0.20 * (1.0 - 0.62 * f)
        cone(name+f"_c{i}", r, r*0.10, h*0.34, NEEDLE, (x, y, z + h*(0.20 + 0.22*i)), seg=9)
        cone(name+f"_s{i}", r*0.94, r*0.06, h*0.10, ROOFM, (x, y, z + h*(0.31 + 0.22*i)), seg=9)
for i in range(64):
    ang = rnd.uniform(0, math.tau); rad = rnd.uniform(15.0, 95.0)
    x, y = math.sin(ang)*rad*1.1, math.cos(ang)*rad
    if abs(x) < 12.5 and -14 < y < 36: continue
    if y > 60: continue
    pine(f"P{i}", (x, y, 0.0), rnd.uniform(7.0, 17.0))

# ---------------------------------------------------------------- lanterns
LANT = mat("LanternGlass", (1.0, 0.75, 0.4), emit=(1.0, 0.66, 0.28), estr=45.0)
IRON = mat("Iron", (0.03, 0.03, 0.035), rough=0.5, metal=0.85)
lanterns = []
LANT_POS = [(-3.4, -2.0), (3.4, 1.0), (-3.4, 6.0), (3.4, 9.0), (-3.4, 13.0), (3.4, 17.0)]
if MINL: LANT_POS = LANT_POS[1::2]
for i, (x, y) in enumerate(LANT_POS):
    pole = cone(f"LP{i}", 0.055, 0.045, 3.0, IRON, (x, y, 1.5), seg=8)
    arm = cube(f"LA{i}", (0.5, 0.06, 0.06), IRON, (x + (0.22 if x < 0 else -0.22), y, 2.95))
    lx = x + (0.45 if x < 0 else -0.45)
    gl = sphere(f"LG{i}", 0.16, LANT, (lx, y, 2.78), seg=10); smooth_shade(gl)
    L = bpy.data.lights.new(f"LL{i}", "POINT"); L.energy = 34.0
    L.color = (1.0, 0.60, 0.26); L.shadow_soft_size = 0.35
    lo = bpy.data.objects.new(f"LLO{i}", L); sc.collection.objects.link(lo); lo.location = (lx, y, 2.78)
    lanterns.append((gl, lo, lx, y))

# ---------------------------------------------------------------- people
COATS = [(0.055,0.05,0.075), (0.09,0.07,0.06), (0.04,0.05,0.07), (0.075,0.06,0.055), (0.05,0.055,0.08)]
SKIN  = mat("Skin", (0.55, 0.42, 0.36), rough=0.6, sss=0.25)
def person(name, loc, rotz, h=1.78, coat=0, child=False):
    x, y, z = loc
    M = mat(f"Coat{name}", COATS[coat % len(COATS)], rough=0.88)
    bm_ = h * (0.52 if child else 1.0)
    body = cone(name+"_coat", h*0.115, h*0.135, h*0.62, M, (x, y, z + h*0.31), (0,0,rotz), seg=12)
    smooth_shade(body)
    sh = sphere(name+"_sh", h*0.115, M, (x, y, z + h*0.62), (1, 1, 0.55), seg=12); smooth_shade(sh)
    head = sphere(name+"_head", h*0.075, SKIN, (x, y, z + h*0.72), seg=14); smooth_shade(head)
    hood = sphere(name+"_hood", h*0.088, M, (x, y, z + h*0.725), (1, 1, 1.05), seg=14)
    # carve the hood open at the front by scaling and offsetting it back
    hood.scale = (1.06, 1.0, 1.0); hood.location = (x - math.sin(rotz)*h*0.012, y - math.cos(rotz)*h*0.012, z + h*0.725)
    smooth_shade(hood)
    R = Matrix.Rotation(rotz, 3, 'Z')
    for s in (-1, 1):
        p = Vector((s*h*0.135, 0, h*0.40))
        wp = Vector((x, y, 0)) + R @ p
        arm = cone(name+f"_arm{s}", h*0.032, h*0.028, h*0.40, M, (wp.x, wp.y, wp.z), (0,0,rotz), seg=8)
        smooth_shade(arm)
    return body

# the villagers, standing still in the street, all facing the ridge (+Y)
PEOPLE = []
spots = [(-2.1, 3.2, 1.78, 0), (-0.6, 2.4, 1.84, 1), (0.9, 3.0, 1.72, 2),
         (2.3, 2.6, 1.80, 3), (-1.4, 5.4, 1.70, 4), (1.6, 5.6, 1.76, 1), (0.1, 6.6, 1.10, 2)]
for i, (x, y, h, c) in enumerate(spots):
    child = h < 1.3
    PEOPLE.append(person(f"V{i}", (x, y, 0.0), math.radians(rnd.uniform(-14, 14)) + math.pi, h=h, coat=c, child=child))

# ---------------------------------------------------------------- the thing behind the ridge
BEAST = mat("Beast", (0.010, 0.012, 0.020), rough=1.0)
bx, by = 6.0, 118.0
body = sphere("BeastBody", 16.0, BEAST, (bx, by, 26.0), (1.0, 0.55, 1.25), seg=20); smooth_shade(body)
chest = sphere("BeastChest", 11.0, BEAST, (bx, by - 6.0, 34.0), (1.0, 0.6, 1.0), seg=18); smooth_shade(chest)
head = sphere("BeastHead", 6.2, BEAST, (bx, by - 10.0, 45.0), (1.0, 0.9, 1.15), seg=18); smooth_shade(head)
for s in (-1, 1):
    # antlers: a fan of tapering segments
    base = Vector((bx + s*4.0, by - 10.0, 48.0))
    for k in range(5):
        a = math.radians(28 + k*17)
        L = 16.0 - k*1.6
        tip = base + Vector((s*math.sin(a)*L, -math.cos(a)*L*0.30, math.cos(a)*L*0.85))
        mid = (base + tip) / 2
        d = tip - base
        seg_ = cone(f"Ant{s}{k}", 0.85, 0.10, d.length, BEAST, tuple(mid), seg=7)
        seg_.rotation_mode = 'QUATERNION'
        seg_.rotation_quaternion = d.to_track_quat('Z', 'Y')
        smooth_shade(seg_)
    # a long arm reaching down the slope
    arm = cone(f"BeastArm{s}", 3.2, 0.7, 30.0, BEAST, (bx + s*11.0, by - 12.0, 20.0), seg=10)
    arm.rotation_euler = Euler((math.radians(12), math.radians(s*18), 0))
    smooth_shade(arm)

# ---------------------------------------------------------------- snow falling
SNOWF = mat("Flake", (1,1,1), rough=0.5, emit=(0.85,0.92,1.0), estr=0.55)
def snow_slab(idx, count=70, span=60.0, height=34.0):
    me = bpy.data.meshes.new(f"SnowSlab{idx}"); bm = bmesh.new()
    for i in range(count):
        x = rnd.uniform(-span/2, span/2); y = rnd.uniform(-span/2, span/2); z = rnd.uniform(0, height)
        r = rnd.uniform(0.035, 0.085)
        m2 = Matrix.Translation((x, y, z)) @ Matrix.Scale(r, 4)
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0, matrix=m2)
    bm.to_mesh(me); bm.free()
    o = obj(f"SnowSlab{idx}", me, SNOWF, (0, 8.0, 0))
    return o
SLABS = [snow_slab(i) for i in range(6)]

# ---------------------------------------------------------------- fog
FOGM = bpy.data.materials.new("Fog"); FOGM.use_nodes = True
fnt = FOGM.node_tree; fnt.nodes.clear()
fo = fnt.nodes.new("ShaderNodeOutputMaterial")
vs = fnt.nodes.new("ShaderNodeVolumeScatter")
vs.inputs["Color"].default_value = (0.62, 0.72, 0.90, 1)
vs.inputs["Density"].default_value = 0.0014
vs.inputs["Anisotropy"].default_value = 0.35
fnt.links.new(vs.outputs["Volume"], fo.inputs["Volume"])
if VOL: cube("FogVolume", (420, 420, 200), FOGM, (0, 20, 60))

# ---------------------------------------------------------------- lights
sun = bpy.data.lights.new("MoonLight", "SUN")
sun.energy = 3.2; sun.color = (0.60, 0.72, 1.0); sun.angle = math.radians(0.6)
so = bpy.data.objects.new("MoonLightO", sun); sc.collection.objects.link(so)
so.rotation_euler = Euler((math.radians(58), 0, math.radians(-28)))
# hard cool rim from behind the ridge: makes the silhouette read against the night
rim = bpy.data.lights.new("BeastRim", "AREA")
rim.energy = 2600.0; rim.color = (0.62, 0.78, 1.0); rim.size = 70.0
ro = bpy.data.objects.new("BeastRimO", rim); sc.collection.objects.link(ro)
ro.location = (10.0, 210.0, 78.0)
ro.rotation_euler = Euler((math.radians(72), 0, 0))

# soft cool fill from the sky
fill = bpy.data.lights.new("SkyFill", "AREA")
fill.energy = 60.0; fill.color = (0.45, 0.60, 1.0); fill.size = 120.0
fo_ = bpy.data.objects.new("SkyFillO", fill); sc.collection.objects.link(fo_)
fo_.location = (0, -40, 70); fo_.rotation_euler = Euler((math.radians(38), 0, 0))

# ---------------------------------------------------------------- camera
cd = bpy.data.cameras.new("Cam"); cd.sensor_width = 36.0
cd.clip_start = 0.05; cd.clip_end = 4000.0
cd.dof.use_dof = True; cd.dof.aperture_fstop = 2.2
cam = bpy.data.objects.new("Cam", cd); sc.collection.objects.link(cam); sc.camera = cam

def smoothstep(x):
    x = max(0.0, min(1.0, x)); return x*x*(3-2*x)

# Shots: continuous camera, no hard cuts. Each shot starts where the last ended.
V = Vector
SHOTS = [
    # 1. establishing: low over the snow, drifting up the street toward the village
    dict(t=(0.0, 7.0), p0=V((-1.5, -22.0, 1.05)), p1=V((-1.0, -12.0, 1.35)),
         q0=V((0.0, 2.0, 2.0)),  q1=V((0.0, 8.0, 2.4)), lens=24.0, f=4.0, dof=6.0),
    # 2. push in on the backs of the silent villagers, shallow depth
    dict(t=(7.0, 15.0), p0=V((-1.0, -6.0, 1.55)), p1=V((-0.4, 0.4, 1.62)),
         q0=V((0.2, 4.0, 1.55)), q1=V((0.2, 5.2, 1.62)), lens=50.0, f=1.9, dof=1.2),
    # 3. rise and tilt up: the ridge and the silhouette behind it
    dict(t=(15.0, 24.0), p0=V((-0.4, 0.4, 1.62)), p1=V((-1.2, -3.0, 4.6)),
         q0=V((0.2, 5.2, 1.62)), q1=V((4.0, 60.0, 26.0)), lens=35.0, f=2.8, dof=2.0),
    # 4. drift toward a lantern, then pull back out to the whole street
    dict(t=(24.0, 33.0), p0=V((-1.2, -3.0, 4.6)), p1=V((-3.0, -9.5, 2.2)),
         q0=V((4.0, 60.0, 26.0)), q1=V((0.0, 10.0, 4.0)), lens=28.0, f=2.4, dof=4.0),
]
DUR_ENV = float(os.environ.get("DUR", "0") or 0)
DUR = SHOTS[-1]["t"][1]
if DUR_ENV > 0:
    k = DUR_ENV / DUR
    for _s in SHOTS:
        _s["t"] = (_s["t"][0] * k, _s["t"][1] * k)
    DUR = DUR_ENV
NF = int(round(DUR * FPS))
sc.frame_start = 1; sc.frame_end = NF

def cam_at(f):
    t = (f - 1) / FPS
    for s in SHOTS:
        if s["t"][0] <= t <= s["t"][1]:
            k = smoothstep((t - s["t"][0]) / max(1e-6, s["t"][1] - s["t"][0]))
            p = s["p0"].lerp(s["p1"], k); q = s["q0"].lerp(s["q1"], k)
            lens = s["lens"]; fst = s["f"]; dof = s["dof"]
            # subtle handheld float (a fraction of a degree) so nothing feels CG-locked
            p = p + V((math.sin(t*0.9)*0.035, math.sin(t*0.7+1.3)*0.03, math.sin(t*1.3+0.4)*0.022))
            q = q + V((math.sin(t*0.6+2.1)*0.05, 0, math.sin(t*0.8+0.9)*0.04))
            return p, q, lens, fst, dof
    s = SHOTS[-1]
    return s["p1"], s["q1"], s["lens"], s["f"], s["dof"]

for f in range(1, NF + 1):
    p, q, lens, fst, dof = cam_at(f)
    cam.location = p
    d = (q - p)
    cam.rotation_mode = 'QUATERNION'
    cam.rotation_quaternion = d.to_track_quat('-Z', 'Y')
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_quaternion", frame=f)
    cd.lens = lens; cd.keyframe_insert("lens", frame=f)
    cd.dof.focus_distance = dof; cd.dof.keyframe_insert("focus_distance", frame=f)
    cd.dof.aperture_fstop = fst; cd.dof.keyframe_insert("aperture_fstop", frame=f)

# lanterns sway a little
for i, (gl, lo, lx, ly) in enumerate(lanterns):
    for o in (gl, lo):
        o.keyframe_insert("rotation_euler", frame=1)
    for f in range(1, NF + 1, 6):
        a = math.radians(math.sin(f/34.0 + i) * 3.2)
        gl.rotation_euler = Euler((a, a*0.4, 0)); lo.rotation_euler = Euler((a, a*0.4, 0))
        gl.keyframe_insert("rotation_euler", frame=f); lo.keyframe_insert("rotation_euler", frame=f)

# snow slabs fall and loop (positions computed per frame: exact loop, no fcurve modifiers)
for i, s in enumerate(SLABS):
    speed = 2.4 + 0.3 * i
    for f in range(1, NF + 1, 2):
        z = 34.0 - (((f - 1) / FPS) * speed) % 34.0
        s.location = (0.0, 8.0, z)
        s.keyframe_insert("location", frame=f)


# ---------------------------------------------------------------- merge static geometry
# Hundreds of separate objects make Cycles rebuild a big BVH every frame. Join everything
# that does not animate into one mesh (material slots survive) - several times faster.
def join_static():
    keep_out = ("SnowSlab", "LG", "Cam")
    objs = [o for o in bpy.data.objects
            if o.type == "MESH" and not o.name.startswith(keep_out)]
    if len(objs) < 2: return
    tgt = objs[0]
    with bpy.context.temp_override(active_object=tgt, selected_editable_objects=objs,
                                   selected_objects=objs):
        bpy.ops.object.join()
    tgt.name = "StaticSet"
    print("joined", len(objs), "objects ->", tgt.name, flush=True)
join_static()

# ---------------------------------------------------------------- render settings
r = sc.render
ENG = os.environ.get("ENGINE", "CYCLES").upper()
for cand in (("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE") if ENG.startswith("EEVEE") else (ENG,)):
    try:
        r.engine = cand; print("ENGINE", r.engine, flush=True); break
    except Exception as e:
        print("engine", cand, "failed:", e, flush=True)
r.resolution_x = WID; r.resolution_y = int(WID*16/9)//2*2; r.resolution_percentage = 100
r.image_settings.file_format = "PNG"
r.use_motion_blur = True
r.motion_blur_shutter = 0.42
r.film_transparent = False
cy = sc.cycles
cy.samples = SMP
if r.engine.startswith('BLENDER_EEVEE'):
    sc.eevee.taa_render_samples = SMP
    for attr, val in (('use_raytracing', True), ('use_shadows', True)):
        try: setattr(sc.eevee, attr, val)
        except Exception: pass
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.02
cy.max_bounces = BNC; cy.diffuse_bounces = min(2,BNC); cy.glossy_bounces = min(2,BNC)
cy.transmission_bounces = 2; cy.volume_bounces = 1
cy.use_denoising = True
try: cy.denoiser = "OPENIMAGEDENOISE"
except Exception: pass

# GPU if there is one (Colab T4); CPU otherwise
prefs = bpy.context.preferences.addons["cycles"].preferences
used = None
for backend in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = backend; prefs.refresh_devices()
        gpus = [d for d in prefs.devices if d.type == backend]
        if gpus:
            for d in prefs.devices: d.use = (d.type == backend)
            used = backend; print("GPU:", [d.name for d in gpus], backend, flush=True); break
    except Exception as e:
        print("backend", backend, "unavailable:", e, flush=True)
cy.device = "GPU" if used else "CPU"
if not used: print("No GPU, rendering on CPU", flush=True)

# ---------------------------------------------------------------- render frames
os.makedirs(OUT, exist_ok=True)
if SPEC.strip().lower() == "all":
    frames = list(range(1, NF + 1))
elif SPEC.strip().lower() == "none":
    frames = []
elif SPEC.startswith("chunk:"):
    i, n = SPEC.split(":")[1].split("/")
    frames = list(range(1, NF + 1))[int(i)::int(n)]
else:
    frames = []
    for part in SPEC.split(","):
        if "-" in part:
            a_, b_ = part.split("-"); frames += list(range(int(a_), int(b_) + 1))
        elif part: frames.append(int(part))
if "debug" in argv:
    from bpy_extras.object_utils import world_to_camera_view
    for f in (30, 300, 600, 850):
        sc.frame_set(f)
        row = []
        for name in ("Moon", "BeastHead", "BeastBody", "Tower", "V0", "V4"):
            o = bpy.data.objects.get(name)
            if not o: continue
            co = world_to_camera_view(sc, cam, o.matrix_world.translation)
            row.append(f"{name}({co.x:.2f},{co.y:.2f},d{co.z:.0f})")
        print("PROJ", f, " ".join(row), flush=True)
print(f"SHOTS {DUR}s {NF} frames at {FPS}fps, {WID}px, {SMP} samples", flush=True)
for f in frames:
    path = os.path.join(OUT, f"k_{f:04d}.png")
    if os.path.exists(path): continue
    _t = time.time()
    sc.frame_set(f); r.filepath = path
    bpy.ops.render.render(write_still=True)
    print(f"FRAME {f}/{NF} {time.time()-_t:.1f}s", flush=True)

# ---------------------------------------------------------------- grade + encode
if not NOENC and len(frames) == NF:
    import glob
    have = len(glob.glob(os.path.join(OUT, "k_*.png")))
    print("frames on disk:", have, flush=True)
    if have >= NF:
        ass = os.path.join(HERE, "captions.ass")
        fc = (f"[0:v]scale={int(WID*1.5)}:{int(WID*1.5*16/9)//2*2}:flags=lanczos,format=rgb24,split=3[a][b][c];"
              "[c]gblur=sigma=1.1[soft];"
              "[b]lutyuv=y='if(gt(val,170),val,0)',gblur=sigma=16[glow];"
              "[a][soft]blend=all_mode=normal:all_opacity=0.30[s1];"
              "[s1][glow]blend=all_mode=screen:all_opacity=0.40[s2];"
              "[s2]vignette=angle=PI/8.0,eq=brightness=0.02:gamma=1.02[s3];"
              "[s3]noise=alls=6:allf=t+u,unsharp=5:5:0.4[v]")
        if os.path.exists(ass):
            fc += f";[v]ass={ass}[v2]"
        cmd = ["ffmpeg", "-y", "-framerate", str(FPS), "-i", os.path.join(OUT, "k_%04d.png"),
               "-filter_complex", fc, "-map", "[v2]" if os.path.exists(ass) else "[v]",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "slow",
               os.path.join(HERE, "village_silent.mp4")]
        print(" ".join(cmd), flush=True)
        subprocess.run(cmd, check=True)
        print("WROTE", os.path.join(HERE, "village_silent.mp4"), flush=True)
print("DONE", flush=True)
