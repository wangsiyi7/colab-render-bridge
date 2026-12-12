"""Bundled Blender script; never accepts code, files, or commands from callers."""
import sys
import math
import bpy
from mathutils import Vector

def main():
    output, size, angle, palette, device = sys.argv[sys.argv.index("--") + 1:]
    size, angle = int(size), int(angle)
    if size not in (256, 512, 768) or not 0 <= angle <= 359:
        raise ValueError("Unsupported scene parameters")
    colors = {"jade": (0.05, 0.55, 0.35, 1), "amber": (0.95, 0.33, 0.035, 1),
              "violet": (0.48, 0.21, 0.88, 1)}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1.08))
    cube = bpy.context.object
    cube.rotation_euler.z = math.radians(angle)
    bevel = cube.modifiers.new("Soft edges", "BEVEL")
    bevel.width, bevel.segments = 0.16, 4
    cube.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    mat = bpy.data.materials.new("Accent")
    mat.diffuse_color = colors[palette]
    cube.data.materials.append(mat)
    bpy.ops.mesh.primitive_plane_add(size=200)
    mat = bpy.data.materials.new("Floor")
    mat.diffuse_color = (0.10, 0.13, 0.18, 1)
    bpy.context.object.data.materials.append(mat)
    bpy.ops.object.camera_add(location=(5, -7, 4.6))
    camera = bpy.context.object
    camera.rotation_euler = (Vector((0, 0, 0.95)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.type, camera.data.ortho_scale = "ORTHO", 5
    scene = bpy.context.scene
    scene.camera = camera
    for position, power, size_m in [((1, -4, 6), 850, 5), ((-4, -1, 4), 650, 4), ((2, 4, 5), 1100, 3)]:
        bpy.ops.object.light_add(type="AREA", location=position)
        light = bpy.context.object
        light.data.energy, light.data.shape, light.data.size = power, "DISK", size_m
        light.rotation_euler = (Vector((0, 0, 0.8)) - light.location).to_track_quat("-Z", "Y").to_euler()
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.color = (0.16, 0.16, 0.16)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    if device == "gpu":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "CUDA"
        prefs.refresh_devices()
        gpu = [d for d in prefs.devices if d.type == "CUDA"]
        if not gpu:
            raise RuntimeError("No CUDA rendering device")
        for d in prefs.devices:
            d.use = d in gpu
        scene.cycles.device = "GPU"
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = output
    bpy.ops.render.render(write_still=True)

if __name__ == "__main__":
    main()
