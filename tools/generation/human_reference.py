"""Render an original, unrigged human reference in a clear frontal A-pose."""
import os
from pathlib import Path
import math
import sys

import bpy
from mathutils import Vector


def material(name, color):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = .8
    return mat


def oval(name, center, scale, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(mat)
    for face in obj.data.polygons:
        face.use_smooth = True
    return obj


def loft(name, profile, mat, axis=(0,0,1), sides=32):
    """Join elliptical cross sections along an arbitrary limb axis."""
    tangent = Vector(axis).normalized()
    depth = Vector((0,1,0))
    width = depth.cross(tangent).normalized()
    vertices = []
    for center, rx, ry in profile:
        for i in range(sides):
            angle = 2*math.pi*i/sides
            vertices.append(tuple(Vector(center)+rx*math.cos(angle)*width+ry*math.sin(angle)*depth))
    faces = [tuple(reversed(range(sides)))]
    for ring in range(len(profile)-1):
        start = ring*sides
        for i in range(sides):
            j = (i+1)%sides
            faces.append((start+i,start+j,start+sides+j,start+sides+i))
    faces.append(tuple(range(len(vertices)-sides,len(vertices))))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    obj = bpy.data.objects.new(name,mesh)
    bpy.context.collection.objects.link(obj)
    mesh.materials.append(mat)
    for face in mesh.polygons:
        face.use_smooth = len(face.vertices)==4
    return obj


def limb(name, start, end, profile, mat):
    a,b = Vector(start),Vector(end)
    return loft(name,[(a.lerp(b,t),rx,ry) for t,rx,ry in profile],mat,b-a,24)


def camera_at(location, target, span):
    bpy.ops.object.camera_add(location=location)
    camera = bpy.context.object
    camera.rotation_euler = (Vector(target)-camera.location).to_track_quat("-Z","Y").to_euler()
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = span
    bpy.context.scene.camera = camera
    return camera


def main():
    output = Path(sys.argv[sys.argv.index("--")+1]).resolve()
    if not output.is_relative_to((Path(os.environ.get("GTA_SA_TOOLKIT_LAB", Path.cwd())) / "Output/ExperimentosAtivos").resolve()):
        raise ValueError("Use Output/ExperimentosAtivos")
    output.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    skin = material("Deep ochre skin",(.42,.205,.108))
    hair = material("Short dark hair",(.034,.017,.012))
    shirt = material("Teal jersey",(.035,.32,.30))
    trim = material("Dark teal ribbing",(.023,.19,.18))
    trousers = material("Clay trousers",(.42,.15,.075))
    seam = material("Clay waistband",(.32,.107,.053))
    shoes = material("Charcoal shoes",(.043,.048,.055))
    soles = material("Warm grey soles",(.20,.19,.17))
    sclera = material("Eye white",(.73,.63,.52))
    iris = material("Dark brown eyes",(.047,.023,.012))
    lips = material("Muted lip tone",(.31,.093,.056))

    loft("T-shirt torso", [((0,0,z),w,d) for z,w,d in [
        (.89,.168,.108),(.94,.182,.112),(1.04,.166,.096),(1.16,.182,.108),
        (1.29,.222,.124),(1.39,.238,.106),(1.44,.191,.086),(1.47,.079,.066)]], shirt)
    loft("Collar",[[(0,0,1.459),.086,.070],[(0,0,1.484),.079,.068]],trim)
    oval("Neck",(0,.008,1.50),(.067,.059,.091),skin)
    loft("Head",[[(0,-.016,1.52),.016,.032],[(0,-.020,1.55),.058,.071],
                  [(0,-.012,1.60),.081,.084],[(0,.002,1.66),.091,.085],
                  [(0,.006,1.72),.086,.079],[(0,.008,1.77),.055,.056],
                  [(0,.010,1.785),.006,.008]],skin)
    oval("Hair cap",(0,.018,1.735),(.092,.086,.064),hair)
    oval("Nose bridge",(0,-.088,1.635),(.017,.024,.033),skin)
    oval("Nose tip",(0,-.103,1.612),(.019,.020,.014),skin)
    oval("Mouth",(0,-.087,1.575),(.026,.008,.006),lips)
    for sign in (-1,1):
        oval("Ear",(sign*.085,.005,1.617),(.016,.025,.029),skin)
        oval("Eye",(sign*.037,-.078,1.651),(.017,.012,.009),sclera)
        oval("Iris",(sign*.037,-.088,1.651),(.007,.004,.007),iris)
        oval("Brow",(sign*.038,-.080,1.676),(.020,.007,.005),hair)

    loft("Trouser hips",[[(0,0,.815),.151,.096],[(0,.004,.875),.172,.108],
                         [(0,.003,.953),.176,.104]],trousers)
    loft("Waistband",[[(0,.003,.915),.177,.106],[(0,.003,.947),.178,.106]],seam)
    for sign in (-1,1):
        def p(x,y,z):
            return sign*x,y,z
        limb("Trouser leg",p(.092,0,.876),p(.213,.011,.107),
             [(0,.082,.098),(.17,.082,.094),(.43,.066,.075),(.59,.055,.063),
              (.78,.056,.064),(1,.045,.050)],trousers)
        oval("Shoe upper",p(.216,-.039,.106),(.064,.116,.058),shoes)
        oval("Shoe sole",p(.216,-.045,.074),(.066,.120,.023),soles)
        shoulder = p(.195,0,1.369)
        elbow = p(.407,.003,1.126)
        wrist = p(.550,-.025,.948)
        limb("Shirt sleeve",shoulder,p(.307,.002,1.241),
             [(0,.084,.078),(.25,.077,.074),(.82,.062,.060),(1,.060,.058)],shirt)
        limb("Sleeve hem",p(.299,.002,1.250),p(.315,.002,1.232),
             [(0,.061,.058),(1,.060,.056)],trim)
        limb("Upper arm",p(.295,.001,1.247),elbow,
             [(0,.057,.056),(.36,.054,.054),(.78,.046,.046),(1,.043,.044)],skin)
        limb("Forearm",elbow,wrist,
             [(0,.044,.045),(.30,.046,.044),(.72,.035,.031),(1,.027,.026)],skin)
        palm = oval("Palm",p(.575,-.028,.915),(.033,.023,.053),skin)
        palm.rotation_euler.y = -sign*.50
        for i in range(4):
            x = .552+i*.014
            z = .895+i*.010
            finger = oval("Finger",p(x+.013,-.035,z-.022),(.0085,.011,.031-i*.0015),skin)
            finger.rotation_euler.y = -sign*.49
        thumb = oval("Thumb",p(.527,-.046,.913),(.011,.013,.027),skin)
        thumb.rotation_euler.y = sign*.20

    scene.world = bpy.data.worlds.new("Neutral studio")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = .4
    center = Vector((0,0,.92))
    for pos,energy,size in [((-2,-4,4),280,4),((3,-2,2.3),155,3),((0,2.5,3),180,2.5)]:
        bpy.ops.object.light_add(type="AREA",location=pos)
        obj=bpy.context.object
        obj.rotation_euler=(center-obj.location).to_track_quat("-Z","Y").to_euler()
        obj.data.energy=energy
        obj.data.size=size
    scene.render.engine="CYCLES"
    scene.cycles.device="CPU"
    scene.cycles.samples=24
    scene.cycles.use_denoising=True
    scene.render.resolution_x=scene.render.resolution_y=640
    scene.render.resolution_percentage=100
    scene.render.film_transparent=True
    scene.render.image_settings.color_mode="RGBA"
    for name,direction in [("reference",(0,-6,0)),("control-back",(0,6,0)),
                           ("control-side",(6,0,0))]:
        camera_at(center+Vector(direction),center,1.95)
        scene.render.filepath=str(output/f"{name}.png")
        bpy.ops.render.render(write_still=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output/"reference.blend"))


if __name__=="__main__":
    main()
