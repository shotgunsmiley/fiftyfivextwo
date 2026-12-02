"""Blender (bpy module) helpers: turn Parts into objects, decimate for LOD, bake AO, quick previews.
Runs under the bpy virtualenv (see gen/char3d/README.md)."""
import math
import numpy as np
import bpy
import bmesh
from mathutils import Vector


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def to_object(name, P, F, UV=None, N=None):
    """Blender is z-up: map our (x, y, z) to Blender (x, -z, y)."""
    me = bpy.data.meshes.new(name)
    Pb = np.stack([P[:, 0], -P[:, 2], P[:, 1]], axis=1)
    me.from_pydata(Pb.tolist(), [], F.tolist())
    me.update()
    if UV is not None:
        uvl = me.uv_layers.new(name='uv')
        loops = np.array([v for f in F for v in f])
        uv = UV[loops]
        uvl.data.foreach_set('uv', uv.ravel())
    for p in me.polygons:
        p.use_smooth = True
    if N is not None:
        Nb = np.stack([N[:, 0], -N[:, 2], N[:, 1]], axis=1)
        me.normals_split_custom_set_from_vertices(Nb.tolist())
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def from_object(ob):
    me = ob.data
    me.calc_loop_triangles()
    n = len(me.vertices)
    co = np.zeros(n * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    P = np.stack([co[:, 0], co[:, 2], -co[:, 1]], axis=1)
    tris = np.zeros(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get('vertices', tris)
    loops = np.zeros(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get('loops', loops)
    uvl = me.uv_layers[0].data if me.uv_layers else None
    return P, tris.reshape(-1, 3), loops.reshape(-1, 3), uvl


def preview(parts_or_meshes, out, cam_pos, look_at, size=(512, 512), fov=30.0, samples=16, colors=None):
    """Render grey-clay previews of shapes (Cycles, CPU)."""
    reset()
    sc = bpy.context.scene
    for i, (name, P, F, N) in enumerate(parts_or_meshes):
        ob = to_object(name, P, F, None, N)
        mat = bpy.data.materials.new('m%d' % i)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes['Principled BSDF']
        col = (colors[i] if colors else (0.75, 0.62, 0.52))
        bsdf.inputs['Base Color'].default_value = (*col, 1)
        bsdf.inputs['Roughness'].default_value = 0.6
        ob.data.materials.append(mat)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.angle = math.radians(fov)
    cp = Vector((cam_pos[0], -cam_pos[2], cam_pos[1]))
    la = Vector((look_at[0], -look_at[2], look_at[1]))
    cam.location = cp
    cam.rotation_euler = (la - cp).to_track_quat('-Z', 'Y').to_euler()
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(-35))
    sc.collection.objects.link(sun)
    w = bpy.data.worlds.new('w')
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.35, 0.38, 0.45, 1)
    w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.8
    sc.world = w
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = samples
    sc.cycles.device = 'CPU'
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.filepath = out
    sc.render.film_transparent = False
    bpy.ops.render.render(write_still=True)
