"""
Wine Glass Overflow Simulation
Blender 4.0 headless script - fluid dynamics with Mantaflow

Usage: blender --background --python render_overflow.py

Imports a real wine glass OBJ model, rotates it upright (Z-up),
fills it with simulated wine using Mantaflow FLIP fluid simulation,
and renders the overflow as a sequence of PNG frames.
"""
import bpy
import os
import sys
import math
import bmesh
from mathutils import Vector, Matrix

# ── Configuration ──────────────────────────────────────────────────
SIM_RESOLUTION = 96
RENDER_RES_X = 400
RENDER_RES_Y = 400
RENDER_SAMPLES = 64
FPS = 15
DURATION_SECONDS = 3
TOTAL_FRAMES = FPS * DURATION_SECONDS  # 45 frames

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OBJ_PATH = os.path.join(BASE_DIR, 'wineglass.obj')
OUTPUT_DIR = os.path.join(BASE_DIR, 'frames')
CACHE_DIR = os.path.join(BASE_DIR, 'fluid_cache')

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)

print(f"=== Wine Glass Overflow Renderer ===")
print(f"Sim resolution: {SIM_RESOLUTION}")
print(f"Frames: {TOTAL_FRAMES} @ {FPS}fps ({DURATION_SECONDS}s)")
print(f"Render: {RENDER_RES_X}x{RENDER_RES_Y}, {RENDER_SAMPLES} samples")

# ── Scene Setup ────────────────────────────────────────────────────
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = TOTAL_FRAMES
scene.render.fps = FPS
scene.gravity = (0, 0, -9.81)

# ══════════════════════════════════════════════════════════════════
# PHASE 1: Create all geometry first (avoid Blender Python crash)
# ══════════════════════════════════════════════════════════════════

# ── Import Wine Glass ──────────────────────────────────────────────
print("Importing wine glass model...")
bpy.ops.wm.obj_import(filepath=OBJ_PATH)
glass = bpy.context.selected_objects[0]
glass.name = 'WineGlass'
print(f"  Imported: {len(glass.data.vertices)} verts, {len(glass.data.polygons)} faces")

# Rotate to Z-up (model is Y-up)
glass.rotation_euler = (math.radians(90), 0, 0)
bpy.context.view_layer.objects.active = glass
bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

verts = glass.data.vertices
zs = [v.co.z for v in verts]
print(f"  After rotation - Z range: {min(zs):.3f} to {max(zs):.3f}")

# Add thickness for fluid interaction
solidify = glass.modifiers.new(name='Solidify', type='SOLIDIFY')
solidify.thickness = 0.015
solidify.offset = -1
bpy.ops.object.modifier_apply(modifier='Solidify')
print("  Applied solidify")

# ── Fluid Domain ───────────────────────────────────────────────────
print("Creating fluid domain...")
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.9))
domain = bpy.context.active_object
domain.name = 'FluidDomain'
domain.scale = (1.2, 1.2, 1.4)
bpy.context.view_layer.objects.active = domain
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

# ── Initial Fluid Volume ──────────────────────────────────────────
print("Creating initial wine volume...")
bpy.ops.mesh.primitive_cylinder_add(
    radius=0.30,
    depth=0.90,
    location=(0, 0, 1.60),
    vertices=32
)
initial_fluid = bpy.context.active_object
initial_fluid.name = 'InitialWine'

# ── Inflow Source (using ico_sphere to avoid UV sphere crash) ─────
print("Creating inflow source...")
bpy.ops.mesh.primitive_ico_sphere_add(
    radius=0.06,
    location=(0, 0, 1.80),
    subdivisions=2
)
inflow = bpy.context.active_object
inflow.name = 'Inflow'

# ── Camera ─────────────────────────────────────────────────────────
print("Setting up camera...")

cam_pos = Vector((2.0, -1.8, 1.8))
look_at = Vector((0, 0, 1.2))  # Look at mid-glass area

bpy.ops.object.camera_add(location=cam_pos)
camera = bpy.context.active_object
camera.name = 'Camera'
camera.data.lens = 50

# Compute look-at rotation manually (constraints don't eval in background)
direction = look_at - cam_pos
rot_quat = direction.to_track_quat('-Z', 'Y')
camera.rotation_euler = rot_quat.to_euler()

bpy.context.scene.camera = camera
print(f"  Camera at {cam_pos[:]} looking at {look_at[:]}")
print(f"  Rotation: {[math.degrees(r) for r in camera.rotation_euler]}")

# ── Lighting ───────────────────────────────────────────────────────
print("Setting up lighting...")

bpy.ops.object.light_add(type='AREA', location=(2.0, -1.5, 3.0))
key_light = bpy.context.active_object
key_light.name = 'KeyLight'
key_light.data.energy = 250
key_light.data.size = 2.0
key_light.data.color = (1.0, 0.95, 0.9)

bpy.ops.object.light_add(type='AREA', location=(-1.5, 1.0, 2.0))
fill_light = bpy.context.active_object
fill_light.name = 'FillLight'
fill_light.data.energy = 80
fill_light.data.size = 1.5
fill_light.data.color = (0.9, 0.92, 1.0)

bpy.ops.object.light_add(type='AREA', location=(0, 2.0, 2.5))
rim_light = bpy.context.active_object
rim_light.name = 'RimLight'
rim_light.data.energy = 150
rim_light.data.size = 1.0

# World background
world = bpy.data.worlds.new('World')
bpy.context.scene.world = world
world.use_nodes = True
bg_node = world.node_tree.nodes['Background']
bg_node.inputs['Color'].default_value = (0.08, 0.06, 0.05, 1.0)
bg_node.inputs['Strength'].default_value = 1.0

# ══════════════════════════════════════════════════════════════════
# PHASE 2: Add fluid physics to existing objects
# ══════════════════════════════════════════════════════════════════
print("Setting up fluid physics...")

# Domain fluid settings
bpy.context.view_layer.objects.active = domain
domain.select_set(True)
fluid_mod = domain.modifiers.new(name='Fluid', type='FLUID')
fluid_mod.fluid_type = 'DOMAIN'
ds = fluid_mod.domain_settings
ds.domain_type = 'LIQUID'
ds.resolution_max = SIM_RESOLUTION
ds.cache_directory = CACHE_DIR
ds.cache_frame_start = 1
ds.cache_frame_end = TOTAL_FRAMES
ds.cache_type = 'ALL'
ds.use_mesh = True
ds.mesh_concave_upper = 3.5
ds.mesh_concave_lower = 3.5
ds.mesh_particle_radius = 1.2
ds.time_scale = 1.0
print("  Domain configured")

# Glass as effector
bpy.context.view_layer.objects.active = glass
glass.select_set(True)
glass_fluid = glass.modifiers.new(name='Fluid', type='FLUID')
glass_fluid.fluid_type = 'EFFECTOR'
eff = glass_fluid.effector_settings
eff.effector_type = 'COLLISION'
eff.surface_distance = 0.005
print("  Glass set as effector")

# Initial fluid volume
bpy.context.view_layer.objects.active = initial_fluid
initial_fluid.select_set(True)
init_fluid_mod = initial_fluid.modifiers.new(name='Fluid', type='FLUID')
init_fluid_mod.fluid_type = 'FLOW'
flow = init_fluid_mod.flow_settings
flow.flow_type = 'LIQUID'
flow.flow_behavior = 'GEOMETRY'
print("  Initial fluid configured")

# Continuous inflow
bpy.context.view_layer.objects.active = inflow
inflow.select_set(True)
inflow_mod = inflow.modifiers.new(name='Fluid', type='FLUID')
inflow_mod.fluid_type = 'FLOW'
inflow_flow = inflow_mod.flow_settings
inflow_flow.flow_type = 'LIQUID'
inflow_flow.flow_behavior = 'INFLOW'
inflow_flow.velocity_factor = 1.0
print("  Inflow configured")

# Hide helper objects from render
initial_fluid.hide_render = True
inflow.hide_render = True

# ══════════════════════════════════════════════════════════════════
# PHASE 3: Materials
# ══════════════════════════════════════════════════════════════════
print("Setting up materials...")

# Wine material
wine_mat = bpy.data.materials.new(name='Wine')
wine_mat.use_nodes = True
wn = wine_mat.node_tree.nodes
wl = wine_mat.node_tree.links
wn.clear()
out = wn.new('ShaderNodeOutputMaterial')
out.location = (400, 0)
p = wn.new('ShaderNodeBsdfPrincipled')
p.location = (0, 0)
p.inputs['Base Color'].default_value = (0.25, 0.01, 0.03, 1.0)
p.inputs['Roughness'].default_value = 0.08
p.inputs['IOR'].default_value = 1.34
p.inputs['Metallic'].default_value = 0.0
p.inputs['Subsurface Weight'].default_value = 0.3
p.inputs['Subsurface Radius'].default_value = (0.5, 0.05, 0.03)
p.inputs['Subsurface Scale'].default_value = 0.1
wl.new(p.outputs['BSDF'], out.inputs['Surface'])

if domain.data.materials:
    domain.data.materials[0] = wine_mat
else:
    domain.data.materials.append(wine_mat)

# Glass material
glass_mat = bpy.data.materials.new(name='GlassMat')
glass_mat.use_nodes = True
gn = glass_mat.node_tree.nodes
gl = glass_mat.node_tree.links
gn.clear()
go = gn.new('ShaderNodeOutputMaterial')
go.location = (400, 0)
gb = gn.new('ShaderNodeBsdfGlass')
gb.location = (0, 0)
gb.inputs['Color'].default_value = (0.95, 0.95, 0.97, 1.0)
gb.inputs['Roughness'].default_value = 0.02
gb.inputs['IOR'].default_value = 1.52
gl.new(gb.outputs['BSDF'], go.inputs['Surface'])

glass.data.materials.clear()
glass.data.materials.append(glass_mat)
print("  Materials assigned")

# ══════════════════════════════════════════════════════════════════
# PHASE 4: Render settings
# ══════════════════════════════════════════════════════════════════
print("Configuring render settings...")
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = RENDER_SAMPLES
scene.cycles.use_denoising = False  # No OIDN on this system; using more samples instead
scene.render.resolution_x = RENDER_RES_X
scene.render.resolution_y = RENDER_RES_Y
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.film_transparent = False
scene.render.threads_mode = 'AUTO'
scene.cycles.tile_size = 256

# ══════════════════════════════════════════════════════════════════
# PHASE 5: Bake fluid simulation
# ══════════════════════════════════════════════════════════════════
print("=" * 50)
print("BAKING FLUID SIMULATION...")
print(f"  Resolution: {SIM_RESOLUTION}, Frames: {TOTAL_FRAMES}")
print("  This may take 10-30 minutes...")
print("=" * 50)
sys.stdout.flush()

bpy.context.view_layer.objects.active = domain
domain.select_set(True)

try:
    bpy.ops.fluid.bake_all()
    print("Fluid bake complete!")
except Exception as e:
    print(f"ERROR: Fluid bake failed: {e}")
    sys.exit(1)

sys.stdout.flush()

# ══════════════════════════════════════════════════════════════════
# PHASE 6: Render frames
# ══════════════════════════════════════════════════════════════════
print("=" * 50)
print(f"RENDERING {TOTAL_FRAMES} FRAMES...")
print("=" * 50)
sys.stdout.flush()

for frame in range(1, TOTAL_FRAMES + 1):
    scene.frame_set(frame)
    filepath = os.path.join(OUTPUT_DIR, f'frame_{frame:04d}.png')
    scene.render.filepath = filepath
    bpy.ops.render.render(write_still=True)
    print(f"  Frame {frame}/{TOTAL_FRAMES} done")
    sys.stdout.flush()

print("=" * 50)
print("ALL FRAMES RENDERED")
print(f"Output: {OUTPUT_DIR}")
print("=" * 50)
