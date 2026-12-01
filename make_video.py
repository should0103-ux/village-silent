# ============================================================================
#  "Every Night, A New House Appears"  -  multi-environment Blender short
#
#  Structure follows the reference shorts: NOT one continuous scene. Three
#  separate built environments (snowy village / boy's bedroom / elder's room),
#  reusable characters and props, and ~18 short directed shots with their own
#  camera, lens and movement, cut together.
#
#  blender -b -P make_video.py -- <out_dir> <samples> <width> <frames|all|chunk:i/n> [noencode]
# ============================================================================
import bpy, bmesh, math, os, sys, random, subprocess, time
from mathutils import Vector, Matrix, Euler, noise

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT   = os.path.abspath(argv[0]) if argv else "frames"
SMP   = int(argv[1]) if len(argv) > 1 else 16
WID   = int(argv[2]) if len(argv) > 2 else 480
SPEC  = argv[3] if len(argv) > 3 else "all"
NOENC = "noencode" in argv
FPS   = int(os.environ.get("FPS", "30"))
VOL   = os.environ.get("VOL", "1") == "1"
BNC   = int(os.environ.get("BNC", "3"))
HERE  = os.path.dirname(os.path.abspath(__file__))
rnd   = random.Random(20261201)

# ---------------------------------------------------------------- helpers
def mat(name, col, rough=0.7, metal=0.0, emit=None, estr=0.0, sss=0.0, tex=None, uv=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if "Subsurface Weight" in b.inputs: b.inputs["Subsurface Weight"].default_value = sss
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = estr
    if tex:
        nt = m.node_tree; img = nt.nodes.new("ShaderNodeTexImage")
        img.image = bpy.data.images.load(tex, check_existing=True)
        img.extension = "EXTEND"
        nt.links.new(img.outputs["Color"], b.inputs["Base Color"])
        if emit:
            nt.links.new(img.outputs["Color"], b.inputs["Emission Color"])
    return m

def obj(name, me, m=None, loc=(0,0,0), rot=(0,0,0), scl=(1,1,1), env=None):
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    o.location = loc; o.rotation_euler = Euler(rot); o.scale = scl
    if m: o.data.materials.append(m)
    if env is not None: env.append(o)
    return o

def cube(name, size=(1,1,1), m=None, loc=(0,0,0), rot=(0,0,0), env=None):
    me = bpy.data.meshes.new(name); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts); bm.to_mesh(me); bm.free()
    return obj(name, me, m, loc, rot, (1,1,1), env)

def cone(name, r1, r2, depth, m=None, loc=(0,0,0), rot=(0,0,0), seg=12, env=None):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=depth)
    bm.to_mesh(me); bm.free(); return obj(name, me, m, loc, rot, (1,1,1), env)

def sphere(name, r, m=None, loc=(0,0,0), scl=(1,1,1), seg=16, env=None):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(6, seg//2), radius=r)
    bm.to_mesh(me); bm.free(); return obj(name, me, m, loc, (0,0,0), scl, env)

def plane(name, sx, sy, m=None, loc=(0,0,0), rot=(0,0,0), env=None):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    bmesh.ops.scale(bm, vec=Vector((sx, sy, 1)), verts=bm.verts)
    bm.to_mesh(me); bm.free(); return obj(name, me, m, loc, rot, (1,1,1), env)

def smooth(o):
    for p in o.data.polygons: p.use_smooth = True
    return o

def light(name, kind, energy, color, loc, rot=(0,0,0), size=None, env=None):
    L = bpy.data.lights.new(name, kind); L.energy = energy; L.color = color
    if size is not None:
        if kind == "AREA": L.size = size
        elif kind in ("POINT", "SPOT"): L.shadow_soft_size = size
    if kind == "SUN": L.angle = size or 0.02
    o = bpy.data.objects.new(name, L); sc.collection.objects.link(o)
    o.location = loc; o.rotation_euler = Euler(rot)
    if env is not None: env.append(o)
    return o

# ---------------------------------------------------------------- scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
try:
    sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Punchy"
except Exception: pass
sc.view_settings.exposure = -0.9

world = bpy.data.worlds.new("Night"); sc.world = world; world.use_nodes = True
wnt = world.node_tree; bg = wnt.nodes["Background"]
tc = wnt.nodes.new("ShaderNodeTexCoord"); sep = wnt.nodes.new("ShaderNodeSeparateXYZ")
ramp = wnt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = (0.006, 0.012, 0.035, 1)
ramp.color_ramp.elements[1].position = 1.0; ramp.color_ramp.elements[1].color = (0.10, 0.16, 0.28, 1)
wnt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
wnt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
wnt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 1.0

VILLAGE, ROOM, ELDER = [], [], []

# ================================================================ ENV 1: village
SNOW = mat("Snow", (0.58, 0.66, 0.80), rough=0.74, sss=0.18)
nt = SNOW.node_tree; b = nt.nodes["Principled BSDF"]
nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 26.0
nz.inputs["Detail"].default_value = 8.0
bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.22
nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])

me = bpy.data.meshes.new("Terrain"); bm = bmesh.new()
bmesh.ops.create_grid(bm, x_segments=110, y_segments=110, size=240.0)
bm.to_mesh(me); bm.free()
ground = obj("Terrain", me, SNOW, env=VILLAGE)
for v in ground.data.vertices:
    p = v.co; d = math.hypot(p.x, p.y)
    h = noise.noise(Vector((p.x*0.012, p.y*0.012, 0.5))) * 3.2
    h += noise.noise(Vector((p.x*0.05, p.y*0.05, 2.5))) * 0.55
    flat = max(0.0, min(1.0, (d - 14.0) / 26.0))
    ridge = max(0.0, (p.y - 30.0) / 90.0) ** 1.5 * 38.0
    v.co.z = h * flat + ridge
smooth(ground)

STAR = mat("Star", (1,1,1), emit=(0.85,0.92,1.0), estr=6.0)
for i in range(90):
    u = rnd.random()*math.tau; v = math.acos(rnd.uniform(0.02,1.0)); R = 900.0
    sphere(f"star{i}", rnd.uniform(1.6,3.2), STAR,
           (R*math.sin(v)*math.cos(u), R*math.sin(v)*math.sin(u), R*math.cos(v)+40), seg=6, env=VILLAGE)
MOONM = mat("Moon", (1,1,1), emit=(0.88,0.93,1.0), estr=70.0)
smooth(sphere("Moon", 34.0, MOONM, (60, 250, 150), seg=28, env=VILLAGE))

WOOD = mat("Wood", (0.085,0.062,0.050), rough=0.85)
PLAST = mat("Plaster", (0.34,0.30,0.26), rough=0.9)
ROOFM = mat("RoofSnow", (0.82,0.88,0.97), rough=0.7, sss=0.15)
WIN = mat("Window", (1.0,0.72,0.38), emit=(1.0,0.66,0.30), estr=32.0)
NEEDLE = mat("Needles", (0.030,0.055,0.045), rough=0.9)
LANT = mat("LanternGlass", (1.0,0.75,0.4), emit=(1.0,0.66,0.28), estr=45.0)
IRON = mat("Iron", (0.03,0.03,0.035), rough=0.5, metal=0.85)

def house(name, loc, rotz, w=4.2, d=5.0, h=3.4, lit=3):
    x, y, z = loc
    cube(name+"_walls", (w, d, h), WOOD, (x, y, z+h/2), (0,0,rotz), VILLAGE)
    roof = cone(name+"_roof", w*0.86, 0.10, h*0.62, ROOFM, (x, y, z+h+h*0.31), (0,0,rotz+math.pi/4), 4, VILLAGE)
    smooth(roof)
    cube(name+"_base", (w*1.06, d*1.06, 0.5), PLAST, (x, y, z+0.25), (0,0,rotz), VILLAGE)
    R = Matrix.Rotation(rotz, 3, 'Z')
    for i in range(lit):
        p = Vector((-w*0.28 + i*(w*0.28), -d/2-0.03, h*0.55))
        wp = Vector((x, y, 0)) + R @ p
        cube(name+f"_win{i}", (w*0.17, 0.06, h*0.22), WIN, (wp.x, wp.y, z+wp.z), (0,0,rotz), VILLAGE)
    light(name+"_glow", "POINT", 60.0, (1.0,0.62,0.28), (x, y-d*0.5-0.8, z+h*0.45), size=1.6, env=VILLAGE)

for i, y in enumerate([-4.0, 2.0, 8.0, 14.0, 20.0, 26.0]):
    house(f"H{i}", (-9.6 + rnd.uniform(-0.9,0.9), y, 0.0), math.radians(90 + rnd.uniform(-8,8)),
          w=rnd.uniform(3.8,4.6), d=rnd.uniform(4.4,5.4), h=rnd.uniform(3.0,3.8), lit=rnd.choice([2,3]))
for i, y in enumerate([-3.0, 3.0, 9.0, 15.0, 21.0, 27.0]):
    house(f"R{i}", (10.1 - rnd.uniform(-0.9,0.9), y, 0.0), math.radians(-90 + rnd.uniform(-8,8)),
          w=rnd.uniform(3.8,4.6), d=rnd.uniform(4.4,5.4), h=rnd.uniform(3.0,3.8), lit=rnd.choice([2,3]))

cube("Tower", (3.0,3.0,11.0), PLAST, (0, 33.0, 5.5), env=VILLAGE)
smooth(cone("TowerRoof", 2.5, 0.05, 4.2, ROOFM, (0, 33.0, 12.6), seg=8, env=VILLAGE))
cube("TowerWin", (1.0,0.1,1.4), WIN, (0, 31.45, 8.6), env=VILLAGE)
light("TowerLight", "POINT", 420.0, (1.0,0.7,0.34), (0, 31.0, 9.0), size=2.0, env=VILLAGE)

def pine(name, loc, h):
    x, y, z = loc
    cone(name+"_t", h*0.030, h*0.018, h*0.30, WOOD, (x, y, z+h*0.15), seg=7, env=VILLAGE)
    for i in range(4):
        f = i/4.0; r = h*0.20*(1.0-0.62*f)
        cone(name+f"_c{i}", r, r*0.10, h*0.34, NEEDLE, (x, y, z+h*(0.20+0.22*i)), seg=9, env=VILLAGE)
        cone(name+f"_s{i}", r*0.94, r*0.06, h*0.10, ROOFM, (x, y, z+h*(0.31+0.22*i)), seg=9, env=VILLAGE)
for i in range(56):
    ang = rnd.uniform(0, math.tau); rad = rnd.uniform(15.0, 95.0)
    x, y = math.sin(ang)*rad*1.1, math.cos(ang)*rad
    if abs(x) < 12.5 and -14 < y < 36: continue
    if y > 60: continue
    pine(f"P{i}", (x, y, 0.0), rnd.uniform(7.0, 17.0))

LANTERNS = []
for i, (x, y) in enumerate([(-3.4,-2.0), (3.4,1.0), (-3.4,6.0), (3.4,9.0), (-3.4,13.0), (3.4,17.0)]):
    cone(f"LP{i}", 0.055, 0.045, 3.0, IRON, (x, y, 1.5), seg=8, env=VILLAGE)
    cube(f"LA{i}", (0.5,0.06,0.06), IRON, (x + (0.22 if x<0 else -0.22), y, 2.95), env=VILLAGE)
    lx = x + (0.45 if x<0 else -0.45)
    smooth(sphere(f"LG{i}", 0.16, LANT, (lx, y, 2.78), seg=10, env=VILLAGE))
    L = light(f"LL{i}", "POINT", 34.0, (1.0,0.60,0.26), (lx, y, 2.78), size=0.35, env=VILLAGE)
    LANTERNS.append((lx, y, L))

COATS = [(0.055,0.05,0.075), (0.09,0.07,0.06), (0.04,0.05,0.07), (0.075,0.06,0.055), (0.05,0.055,0.08)]
SKIN = mat("Skin", (0.55,0.42,0.36), rough=0.6, sss=0.25)

def person(name, loc, rotz, h=1.78, coat=0, env=None, child=False):
    """Reusable standing villager: one mesh set, different coat/height/rotation."""
    x, y, z = loc
    M = mat(f"Coat{name}", COATS[coat % len(COATS)], rough=0.88)
    body = cone(name+"_coat", h*0.115, h*0.135, h*0.62, M, (x, y, z+h*0.31), (0,0,rotz), 12, env)
    smooth(body)
    smooth(sphere(name+"_sh", h*0.115, M, (x, y, z+h*0.62), (1,1,0.55), 12, env))
    smooth(sphere(name+"_head", h*0.075, SKIN, (x, y, z+h*0.72), seg=14, env=env))
    hood = sphere(name+"_hood", h*0.088, M, (x, y, z+h*0.725), (1.06,1.0,1.0), 14, env); smooth(hood)
    R = Matrix.Rotation(rotz, 3, 'Z')
    for s in (-1, 1):
        wp = Vector((x, y, 0)) + R @ Vector((s*h*0.135, 0, h*0.40))
        smooth(cone(name+f"_arm{s}", h*0.032, h*0.028, h*0.40, M, (wp.x, wp.y, wp.z), (0,0,rotz), 8, env))
    return body

def person_seated(name, loc, rotz, h=1.78, coat=0, env=None):
    """Seated variant for the bedroom / elder's room (desk and table shots)."""
    x, y, z = loc
    M = mat(f"Coat{name}", COATS[coat % len(COATS)], rough=0.88)
    torso = cone(name+"_torso", h*0.115, h*0.130, h*0.42, M, (x, y, z+h*0.42), (0,0,rotz), 12, env)
    smooth(torso)
    smooth(sphere(name+"_sh", h*0.115, M, (x, y, z+h*0.63), (1,1,0.55), 12, env))
    smooth(sphere(name+"_head", h*0.075, SKIN, (x, y, z+h*0.75), seg=14, env=env))
    R = Matrix.Rotation(rotz, 3, 'Z')
    for s in (-1, 1):
        wp = Vector((x, y, 0)) + R @ Vector((s*h*0.115, h*0.10, h*0.46))
        smooth(cone(name+f"_arm{s}", h*0.030, h*0.026, h*0.30, M, (wp.x, wp.y, wp.z), (math.radians(70),0,rotz), 8, env))
    # legs forward under the desk
    for s in (-1, 1):
        wp = Vector((x, y, 0)) + R @ Vector((s*h*0.075, h*0.16, h*0.22))
        smooth(cone(name+f"_leg{s}", h*0.042, h*0.036, h*0.42, M, (wp.x, wp.y, wp.z), (math.radians(90),0,rotz), 8, env))
    return torso

VILLAGERS = [(-2.1,3.2,1.78,0), (-0.6,2.4,1.84,1), (0.9,3.0,1.72,2),
             (2.3,2.6,1.80,3), (-1.4,5.4,1.70,4), (1.6,5.6,1.76,1), (0.1,6.6,1.10,2)]
for i, (x, y, h, c) in enumerate(VILLAGERS):
    person(f"V{i}", (x, y, 0.0), math.radians(rnd.uniform(-14,14)) + math.pi, h=h, coat=c, env=VILLAGE)

# the thing that builds the houses
BEAST = mat("Beast", (0.010,0.012,0.020), rough=1.0)
bx, by = 6.0, 118.0
smooth(sphere("BeastBody", 16.0, BEAST, (bx, by, 26.0), (1.0,0.55,1.25), 20, VILLAGE))
smooth(sphere("BeastChest", 11.0, BEAST, (bx, by-6.0, 34.0), (1.0,0.6,1.0), 18, VILLAGE))
smooth(sphere("BeastHead", 6.2, BEAST, (bx, by-10.0, 45.0), (1.0,0.9,1.15), 18, VILLAGE))
for s in (-1, 1):
    base = Vector((bx+s*4.0, by-10.0, 48.0))
    for k in range(5):
        a = math.radians(28+k*17); L = 16.0-k*1.6
        tip = base + Vector((s*math.sin(a)*L, -math.cos(a)*L*0.30, math.cos(a)*L*0.85))
        d = tip-base
        seg_ = cone(f"Ant{s}{k}", 0.85, 0.10, d.length, BEAST, tuple((base+tip)/2), seg=7, env=VILLAGE)
        seg_.rotation_mode = 'QUATERNION'; seg_.rotation_quaternion = d.to_track_quat('Z','Y'); smooth(seg_)
    arm = cone(f"BeastArm{s}", 3.2, 0.7, 30.0, BEAST, (bx+s*11.0, by-12.0, 20.0), seg=10, env=VILLAGE)
    arm.rotation_euler = Euler((math.radians(12), math.radians(s*18), 0)); smooth(arm)

# falling snow (loops by frame arithmetic, no fcurve modifiers)
SNOWF = mat("Flake", (1,1,1), rough=0.5, emit=(0.85,0.92,1.0), estr=0.55)
def snow_slab(idx, count=60, span=60.0, height=34.0):
    me = bpy.data.meshes.new(f"SnowSlab{idx}"); bm = bmesh.new()
    for i in range(count):
        m2 = Matrix.Translation((rnd.uniform(-span/2,span/2), rnd.uniform(-span/2,span/2), rnd.uniform(0,height))) @ Matrix.Scale(rnd.uniform(0.035,0.085), 4)
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0, matrix=m2)
    bm.to_mesh(me); bm.free()
    return obj(f"SnowSlab{idx}", me, SNOWF, (0, 8.0, 0), env=VILLAGE)
SLABS = [snow_slab(i) for i in range(5)]

if VOL:
    FOGM = bpy.data.materials.new("Fog"); FOGM.use_nodes = True
    fnt = FOGM.node_tree; fnt.nodes.clear()
    fo = fnt.nodes.new("ShaderNodeOutputMaterial"); vs = fnt.nodes.new("ShaderNodeVolumeScatter")
    vs.inputs["Color"].default_value = (0.62,0.72,0.90,1)
    vs.inputs["Density"].default_value = 0.0014
    vs.inputs["Anisotropy"].default_value = 0.35
    fnt.links.new(vs.outputs["Volume"], fo.inputs["Volume"])
    cube("FogVolume", (420,420,200), FOGM, (0,20,60), env=VILLAGE)

light("MoonLight", "SUN", 3.2, (0.60,0.72,1.0), (0,0,0), (math.radians(58),0,math.radians(-28)), size=math.radians(0.6), env=VILLAGE)
light("SkyFill", "AREA", 60.0, (0.45,0.60,1.0), (0,-40,70), (math.radians(38),0,0), size=120.0, env=VILLAGE)
light("BeastRim", "AREA", 2600.0, (0.62,0.78,1.0), (10,210,78), (math.radians(72),0,0), size=70.0, env=VILLAGE)

# ================================================================ monitor texture
# Render one village frame first and use it as the monitor / window image: the
# reference shorts do exactly this (render to texture instead of a live scene).
cam_d = bpy.data.cameras.new("Cam"); cam_d.sensor_width = 36.0
cam_d.clip_start = 0.05; cam_d.clip_end = 4000.0
cam_d.dof.use_dof = True
cam = bpy.data.objects.new("Cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam

def aim(pos, target, lens, fstop=2.8, focus=None):
    cam.location = Vector(pos)
    cam.rotation_mode = 'QUATERNION'
    cam.rotation_quaternion = (Vector(target)-Vector(pos)).to_track_quat('-Z','Y')
    cam_d.lens = lens; cam_d.dof.aperture_fstop = fstop
    cam_d.dof.focus_distance = focus if focus else (Vector(target)-Vector(pos)).length

r = sc.render
r.engine = "CYCLES"; r.resolution_x = 320; r.resolution_y = 568; r.resolution_percentage = 100
r.image_settings.file_format = "PNG"
cy = sc.cycles
cy.samples = 8; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.1
cy.max_bounces = 2; cy.use_denoising = True
try: cy.denoiser = "OPENIMAGEDENOISE"
except Exception: pass

MONITOR_TEX = os.path.join(HERE, "monitor_tex.png")
if not os.path.exists(MONITOR_TEX):
    aim((-1.0, -12.0, 1.6), (0.4, 12.0, 2.4), 30.0, 4.0, 12.0)
    r.filepath = MONITOR_TEX
    bpy.ops.render.render(write_still=True)
    print("monitor texture rendered", flush=True)

# ================================================================ ENV 2: bedroom
WALL = mat("RoomWall", (0.10, 0.115, 0.14), rough=0.92)
FLOOR = mat("RoomFloor", (0.13, 0.10, 0.085), rough=0.8)
DESK = mat("Desk", (0.16, 0.13, 0.11), rough=0.6)
MONITOR = mat("Monitor", (0.05,0.05,0.06), rough=0.35)
SCREEN = mat("Screen", (1,1,1), rough=0.25, emit=(1,1,1), estr=2.4, tex=MONITOR_TEX)
LAMPW = mat("LampWarm", (1.0,0.7,0.4), emit=(1.0,0.62,0.30), estr=18.0)
FABRIC = mat("Bed", (0.20,0.16,0.20), rough=0.95)

RX, RY, RZ, RH = 0.0, 0.0, 0.0, 2.6          # bedroom shell
cube("RoomFloorM", (4.6, 4.4, 0.1), FLOOR, (RX, RY, 0.0), env=ROOM)
cube("RoomBack", (4.6, 0.1, RH), WALL, (RX, RY+2.2, RH/2), env=ROOM)
cube("RoomLeft", (0.1, 4.4, RH), WALL, (RX-2.3, RY, RH/2), env=ROOM)
cube("RoomRight", (0.1, 4.4, RH), WALL, (RX+2.3, RY, RH/2), env=ROOM)
cube("RoomCeil", (4.6, 4.4, 0.1), WALL, (RX, RY, RH), env=ROOM)
# window with the snowy world outside
plane("WinGlass", 1.3, 1.0, SCREEN, (RX-2.24, RY+0.4, 1.6), (0, math.radians(90), 0), ROOM)
cube("WinFrame", (0.08, 1.4, 1.1), DESK, (RX-2.3, RY+0.4, 1.6), env=ROOM)
# desk, chair, monitor, keyboard
cube("Desk", (2.0, 0.8, 0.06), DESK, (RX+0.2, RY+1.0, 0.75), env=ROOM)
for sx in (-1,1):
    for sy in (-1,1):
        cube(f"DeskLeg{sx}{sy}", (0.07,0.07,0.75), DESK, (RX+0.2+sx*0.9, RY+1.0+sy*0.32, 0.375), env=ROOM)
cube("MonitorBody", (1.0, 0.06, 0.60), MONITOR, (RX+0.15, RY+1.28, 1.12), env=ROOM)
plane("MonitorScreen", 0.92, 0.52, SCREEN, (RX+0.15, RY+1.24, 1.12), (math.radians(90),0,0), ROOM)
cube("MonitorStand", (0.10, 0.10, 0.30), MONITOR, (RX+0.15, RY+1.28, 0.87), env=ROOM)
cube("Keyboard", (0.72, 0.22, 0.03), MONITOR, (RX+0.15, RY+0.86, 0.79), env=ROOM)
cube("Mouse", (0.09, 0.14, 0.04), MONITOR, (RX+0.62, RY+0.86, 0.79), env=ROOM)
cube("ChairSeat", (0.5,0.5,0.08), FABRIC, (RX+0.1, RY+0.35, 0.45), env=ROOM)
cube("ChairBack", (0.5,0.08,0.6), FABRIC, (RX+0.1, RY+0.10, 0.78), env=ROOM)
cube("Bed", (1.4, 2.0, 0.35), FABRIC, (RX+1.5, RY-0.9, 0.25), env=ROOM)
cube("Pillow", (0.7, 0.35, 0.14), mat("Pillow", (0.55,0.55,0.60), rough=0.95), (RX+1.5, RY-1.7, 0.5), env=ROOM)
person_seated("KID", (RX+0.1, RY+0.42, 0.0), math.pi, h=1.35, coat=1, env=ROOM)
light("ScreenGlow", "AREA", 45.0, (0.55,0.72,1.0), (RX+0.15, RY+1.05, 1.15), (math.radians(90),0,0), size=0.7, env=ROOM)
light("RoomLamp", "POINT", 22.0, (1.0,0.62,0.30), (RX-1.5, RY-0.4, 1.2), size=0.5, env=ROOM)
light("RoomFill", "AREA", 6.0, (0.35,0.45,0.70), (RX, RY-1.5, 2.3), (math.radians(20),0,0), size=2.0, env=ROOM)

# ================================================================ ENV 3: elder's room
EWALL = mat("ElderWall", (0.11, 0.095, 0.08), rough=0.95)
ETABLE = mat("ElderTable", (0.14, 0.10, 0.07), rough=0.7)
PAPER = mat("Map", (0.62, 0.55, 0.42), rough=0.9)
CANDLE = mat("Candle", (0.95, 0.90, 0.78), rough=0.6, emit=(1.0,0.72,0.35), estr=6.0)
EX = 0.0; EY = 0.0
cube("ElderFloor", (4.0, 3.6, 0.1), ETABLE, (EX, EY, 0.0), env=ELDER)
cube("ElderBack", (4.0, 0.1, 2.5), EWALL, (EX, EY+1.8, 1.25), env=ELDER)
cube("ElderLeft", (0.1, 3.6, 2.5), EWALL, (EX-2.0, EY, 1.25), env=ELDER)
cube("ElderRight", (0.1, 3.6, 2.5), EWALL, (EX+2.0, EY, 1.25), env=ELDER)
cube("ElderCeil", (4.0, 3.6, 0.1), EWALL, (EX, EY, 2.5), env=ELDER)
cube("Table", (1.7, 1.0, 0.07), ETABLE, (EX, EY+0.2, 0.78), env=ELDER)
for sx in (-1,1):
    for sy in (-1,1):
        cube(f"TLeg{sx}{sy}", (0.08,0.08,0.78), ETABLE, (EX+sx*0.75, EY+0.2+sy*0.42, 0.39), env=ELDER)
plane("Map", 1.2, 0.75, PAPER, (EX, EY+0.2, 0.82), (0,0,0), ELDER)
for i, (cxx, cyy) in enumerate([(-0.6,-0.3), (0.55,-0.25), (-0.5,0.35), (0.6,0.3)]):
    cube(f"Candle{i}", (0.05,0.05,0.16), CANDLE, (EX+cxx, EY+0.2+cyy, 0.90), env=ELDER)
    light(f"CandleL{i}", "POINT", 7.0, (1.0,0.66,0.32), (EX+cxx, EY+0.2+cyy, 1.02), size=0.15, env=ELDER)
person_seated("ELDER", (EX, EY-0.55, 0.0), 0.0, h=1.72, coat=3, env=ELDER)
cube("ElderChair", (0.5,0.5,0.06), ETABLE, (EX, EY-0.75, 0.45), env=ELDER)
light("ElderFill", "AREA", 12.0, (1.0,0.66,0.36), (EX, EY-1.2, 2.1), (math.radians(15),0,0), size=1.6, env=ELDER)

# ================================================================ SHOTS
# Each shot: environment, camera move (pos0->pos1, tgt0->tgt1), lens, stop, seconds.
# Short shots, alternating wide / medium / close / low angle / aerial, like the references.
V = Vector
S = []
def shot(env, secs, p0, p1, t0, t1, lens, fstop=2.8, dof=None, shake=0.0, name=""):
    S.append(dict(env=env, secs=secs, p0=V(p0), p1=V(p1), t0=V(t0), t1=V(t1),
                  lens=lens, fstop=fstop, dof=dof, shake=shake, name=name))

# --- village
shot("village", 2.4, (0,-26,14), (0,-14,9), (0,6,1.5), (0,9,2.2), 26, 5.6, 18, 0.02, "aerial_establish")
shot("village", 1.6, (-2.2,-6,1.1), (-1.6,-3.4,1.15), (0.5,4,1.4), (0.4,5,1.5), 40, 2.0, 3.0, 0.05, "street_low")
shot("village", 1.8, (2.6,1.2,1.5), (2.2,2.2,1.5), (-1.2,4.5,1.3), (-1.0,5.2,1.3), 55, 1.8, 2.2, 0.04, "villagers_medium")
shot("village", 1.5, (0.6,3.0,1.62), (0.5,3.4,1.62), (-1.4,5.6,1.55), (-1.3,5.9,1.55), 85, 1.6, 2.0, 0.03, "villager_close")
shot("village", 2.0, (-1.0,-4,0.6), (-0.8,-2.0,0.62), (3.0,40,22), (3.2,42,24), 30, 4.0, 20, 0.03, "look_up_beast")
shot("village", 2.2, (1.0,-8,3.2), (1.4,-5.5,3.0), (4.0,40,20), (4.2,42,21), 45, 3.2, 24, 0.03, "beast_wide")
shot("village", 1.8, (2.0,2.0,1.4), (1.6,3.2,1.5), (-1.0,7.0,1.2), (-0.8,7.4,1.2), 70, 2.0, 3.4, 0.04, "villagers_back")
shot("village", 2.2, (0.2,10,1.7), (0.1,12,1.9), (1.0,30,6.0), (1.4,32,8.0), 35, 3.5, 22, 0.02, "ridge_slow")
shot("village", 2.4, (2.2,-16,11), (1.6,-8,7.5), (0.5,10,1.8), (0.6,12,2.0), 30, 5.0, 16, 0.02, "aerial_final")
# --- bedroom
shot("room", 1.6, (0.55,1.05,1.28), (0.42,1.02,1.20), (0.15,1.25,1.12), (0.15,1.25,1.10), 60, 1.8, 0.55, 0.02, "monitor_close")
shot("room", 2.0, (1.15,0.20,1.45), (1.05,0.45,1.35), (0.10,0.55,1.05), (0.10,0.55,1.05), 35, 2.2, 1.3, 0.03, "kid_medium")
shot("room", 1.5, (0.55,0.95,1.60), (0.50,0.90,1.55), (0.08,0.35,1.15), (0.08,0.35,1.12), 75, 1.6, 0.75, 0.02, "kid_close")
shot("room", 1.8, (0.10,0.35,1.50), (0.10,0.30,1.52), (0.15,1.25,1.12), (0.15,1.25,1.10), 32, 2.6, 1.1, 0.02, "desk_wide")
# --- elder
shot("elder", 1.8, (0.0,-1.35,1.35), (0.0,-1.15,1.25), (0.0,0.2,0.90), (0.0,0.2,0.86), 40, 2.2, 1.4, 0.03, "elder_medium")
shot("elder", 1.5, (0.05,-0.65,1.15), (0.02,-0.50,1.10), (0.0,0.2,0.84), (0.0,0.2,0.83), 70, 1.6, 0.9, 0.02, "map_close")
shot("elder", 1.6, (0.55,-1.30,1.50), (0.45,-1.20,1.45), (0.0,-0.55,1.35), (0.0,-0.55,1.32), 60, 1.8, 1.0, 0.02, "elder_face")
# --- back to the world
shot("village", 1.8, (-1.6,-6,1.4), (-1.2,-3.6,1.5), (1.0,8,1.6), (1.2,9,1.8), 50, 2.2, 3.0, 0.05, "village_push")
shot("village", 2.0, (1.4,-2.0,1.30), (1.0,0.5,1.35), (3.6,44,24), (3.8,46,26), 40, 3.0, 22, 0.03, "beast_turn")
shot("village", 2.6, (0.0,-24,12), (0.0,-12,8), (0.5,8,1.6), (0.5,10,1.8), 28, 5.2, 15, 0.02, "aerial_out")

# durations come from the narration (shotplan.json), so every cut lands on the voice
_sp = os.path.join(HERE, "shotplan.json")
if os.path.exists(_sp):
    import json as _json
    _d = {n: sec for n, _, sec in _json.load(open(_sp))["plan"]}
    for _s in S:
        if _s["name"] in _d: _s["secs"] = _d[_s["name"]]
DUR = sum(s["secs"] for s in S)
NF = int(round(DUR * FPS))
sc.frame_start = 1; sc.frame_end = NF

# per-frame plan: which shot, and the exact camera for that frame
PLAN = []
for si, s in enumerate(S):
    n = int(round(s["secs"] * FPS))
    for k in range(n):
        u = k / max(1, n - 1)
        e = u*u*(3-2*u)
        p = s["p0"].lerp(s["p1"], e); t = s["t0"].lerp(s["t1"], e)
        if s["shake"]:
            p = p + V((math.sin((len(PLAN)+k)*0.9)*s["shake"], math.sin((len(PLAN)+k)*0.7+1.3)*s["shake"], math.sin((len(PLAN)+k)*1.3+0.4)*s["shake"]*0.6))
            t = t + V((math.sin((len(PLAN)+k)*0.6+2.1)*s["shake"], 0, math.sin((len(PLAN)+k)*0.8+0.9)*s["shake"]))
        PLAN.append((s["env"], p, t, s["lens"], s["fstop"], s["dof"]))
PLAN = PLAN[:NF]
print(f"SHOTS {len(S)} scenes {DUR:.1f}s {NF} frames at {FPS}fps {WID}px {SMP}spp", flush=True)

ENVS = {"village": VILLAGE, "room": ROOM, "elder": ELDER}

def set_env(name):
    for k, objs in ENVS.items():
        hide = (k != name)
        for o in objs:
            o.hide_render = hide

# ---------------------------------------------------------------- render settings
r.resolution_x = WID; r.resolution_y = int(WID*16/9)//2*2; r.resolution_percentage = 100
r.use_motion_blur = True; r.motion_blur_shutter = 0.42
cy.samples = SMP; cy.adaptive_threshold = 0.03
cy.max_bounces = BNC; cy.diffuse_bounces = min(2,BNC); cy.glossy_bounces = min(2,BNC)
cy.transmission_bounces = 2; cy.volume_bounces = 1

prefs = bpy.context.preferences.addons["cycles"].preferences
used = None
for backend in ("OPTIX","CUDA"):
    try:
        prefs.compute_device_type = backend; prefs.refresh_devices()
        if [d for d in prefs.devices if d.type == backend]:
            for d in prefs.devices: d.use = (d.type == backend)
            used = backend; break
    except Exception: pass
cy.device = "GPU" if used else "CPU"
print("device", cy.device, flush=True)

# ---------------------------------------------------------------- render
os.makedirs(OUT, exist_ok=True)
if SPEC.lower() == "all": frames = list(range(1, NF+1))
elif SPEC.lower() == "none": frames = []
elif SPEC.startswith("chunk:"):
    i, n = SPEC.split(":")[1].split("/"); frames = list(range(1, NF+1))[int(i)::int(n)]
else:
    frames = []
    for part in SPEC.split(","):
        if "-" in part:
            a_, b_ = part.split("-"); frames += list(range(int(a_), int(b_)+1))
        elif part: frames.append(int(part))

cur_env = None
for f in frames:
    path = os.path.join(OUT, f"k_{f:04d}.png")
    if os.path.exists(path): continue
    env, p, t, lens, fstop, dof = PLAN[f-1]
    if env != cur_env:
        set_env(env); cur_env = env
    aim(p, t, lens, fstop, dof)
    # snow falls by frame arithmetic so strided chunks still match
    for i, sl in enumerate(SLABS):
        sl.location = (0.0, 8.0, 34.0 - ((f-1)/FPS*(2.4+0.3*i)) % 34.0)
    t0 = time.time()
    r.filepath = path
    bpy.ops.render.render(write_still=True)
    print(f"FRAME {f}/{NF} {time.time()-t0:.1f}s", flush=True)

# ---------------------------------------------------------------- encode (single-job runs)
if not NOENC and len(frames) == NF:
    import glob
    if len(glob.glob(os.path.join(OUT,"k_*.png"))) >= NF:
        subprocess.run([sys.executable if False else "python3", os.path.join(HERE,"encode.py"),
                        OUT, os.path.join(HERE,"village_silent.mp4"), str(FPS)], check=False)
print("DONE", flush=True)
