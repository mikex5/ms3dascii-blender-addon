import bpy, bmesh
import mathutils
from mathutils import Matrix
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ExportHelper
from os import path

bl_info = {
    "name": "Export to MS3DASCII",
    "author": "Mikex5",
    "version": (0, 2, 5),
    "blender": (2, 80, 0),
    "location": "File > Export > MS3DASCII",
    "description": "Export > MS3DASCII",
    "warning": "",
    "category": "Import-Export"
}

# Utility classes to organize data for MS3DASCII
class MS3DMesh:
    def __init__(self, name="", flag=0, mat=0):
        self.Name = name
        self.Flags = flag
        self.Material = mat
        self.Vertices = []
        self.Normals = []
        self.Triangles = []

class MS3DVertex:
    def __init__(self, flag=0, x=0, y=0, z=0, u=0, v=0, bone=-1):
        self.Flags = flag
        self.X = round(x, 6)
        self.Y = round(y, 6)
        self.Z = round(z, 6)
        self.U = round(u, 6)
        self.V = round(v, 6)
        self.Bone = bone
    def __eq__(self,other):
        return ((self.X == other.X)
                and (self.Y == other.Y)
                and (self.Z == other.Z)
                and (self.U == other.U)
                and (self.V == other.V)
                and (self.Flags == other.Flags)
                and (self.Bone == other.Bone))
    def __hash__(self):
        # For vertex lookup
        return hash((
            self.Flags,
            self.X, self.Y, self.Z,
            self.U, self.V,
            self.Bone
        ))

class MS3DNormal:
    def __init__(self, x=0, y=0, z=0):
        self.X = round(x, 6)
        self.Y = round(y, 6)
        self.Z = round(z, 6)
    def __eq__(self,other):
        return ((self.X == other.X)
                and (self.Y == other.Y)
                and (self.Z == other.Z))
    def __hash__(self):
        # For normal lookup
        return hash((self.X, self.Y, self.Z))

class MS3DTriangle:
    def __init__(self, flag=0, v1=0, v2=0, v3=0, n1=0, n2=0, n3=0, smooth=1):
        self.Flags = flag
        self.Verts = [v1, v2, v3]
        self.Norms = [n1, n2, n3]
        self.SmoothGroup = smooth

class MS3DMaterial:
    def __init__(self, name="",
                    ambient=[.2,.2,.2,1],
                    diffuse=[.8,.8,.8,1],
                    specular=[0,0,0,1],
                    emissive=[0,0,0,1],
                    shininess=0,
                    alpha=1,
                    colorMap="",
                    alphaMap=""):
        self.Name = name
        self.Ambient = ambient
        self.Diffuse = diffuse
        self.Specular = specular
        self.Emissive = emissive
        self.Shininess = shininess
        self.Alpha = alpha
        self.ColorMap = colorMap
        self.AlphaMap = alphaMap

class MS3DKeyFrame:
    def __init__(self, time=1, x=0, y=0, z=0):
        self.Time = time
        self.X = x
        self.Y = y
        self.Z = z

class MS3DBone:
    def __init__(self, name="", parent="", flag=0, pos=[0,0,0], rot=[0,0,0]):
        self.Name = name
        self.Parent = parent
        self.Flags = flag
        self.IdlePos = pos
        self.IdleRot = rot
        self.PosFrames = []
        self.RotFrames = []

class ExportMs3dascii(Operator, ExportHelper):
    """Export Object(s) to MS3DASCII"""
    bl_idname = "export_ms3dascii.scene"
    bl_label = "Export MS3DASCII"
    bl_options = {"PRESET", "UNDO"}

    filename_ext = ".txt"

    filter_glob: StringProperty(
        default="*.txt",
        options={'HIDDEN'},
        maxlen=255,
    )

    global_scale: FloatProperty(
        name="Scale",
        description="Value by which to enlarge or shrink the objects with respect to the world's origin",
        default=1.0,
        min=0.0001,
        max=10000.0,
        soft_min=0.0001,
        soft_max=10000.0
    )

    export_selection: BoolProperty(
        name="Export Selected",
        description="Only export selected objects",
        default=False,
    )

    not_export_hidden: BoolProperty(
        name="Ignore Hidden Objects",
        description="Don't export objects that aren't visible in the active viewport",
        default=True,
    )

    apply_world_transformations: BoolProperty(
        name="Apply World Transformations",
        description="Applies all transformations that are set via the N-panel",
        default=True,
    )

    use_relpath: BoolProperty(
        name="Use Relative Path",
        description="Whether to use the relative path or the absolute path for redirects to material textures",
        default=True,
    )

    export_animations: BoolProperty(
        name="Export Animation",
        description="Export bone group animations",
        default=True,
    )

    bone_threshold: FloatProperty(
        name="Bone Weight Threshold",
        description="Minimum weight needed for a vertex to be considered part of a bone group",
        default=0.5,
        min=0.0,
        max=1.0,
        soft_min=0.0,
        soft_max=1.0
    )

    animation_fps: IntProperty(
        name="Keyframes Per Second",
        description="Number of keyframes per second for the exported animations",
        default=30,
        min=1,
        max=300,
        soft_min=1,
        soft_max=300,
        step=10
    )

    export_normals: EnumProperty(
        name="Normals",
        description="Choose how normals are calculated",
        items=(
            ("CORNER", "Per Corner", "Per Corner"),
            ("VERTEX", "Per Vertex", "Per Vertex"),
            ("FACE", "Per Face", "Per Face"),
        ),
        default="CORNER",
    )

    mesh_name: EnumProperty(
        name="Mesh Names",
        description="Choose what to use as the exported meshes' names",
        items=(
            ("MESHDATA", "Data Property Name", "Use the mesh's Name set in Object Data Properties"),
            ("OBJECTNAME", "Object Name", "Use the object's name shown in Outliner/Collection")
        ),
        default="MESHDATA",
    )

    mesh_flag_names: bpy.props.StringProperty(
        name="Flagged Meshes",
        description="Put the names of the meshes you want to flag (will follow the ones set in Mesh Names), separated by commas. Meshes not found here will not be flagged (Flag 0)",
        default=""
    )

    mesh_flag_numbers: bpy.props.StringProperty(
        name="Flag Numbers",
        description="Put the flag numbers corresponding to the mesh names set in Flagged Meshes, separated by commas. If a mesh is present in Flagged Meshes, but there's no corresponding flag number, it will be Flag 3",
        default=""
    )

    separate_materials: BoolProperty(
        name="Separate Materials",
        description="Export materials in separate file",
        default=False,
    )

    separate_animations: BoolProperty(
        name="Separate Animations",
        description="Export animations in separate file",
        default=False,
    )

    unchanged_mat_ambient: BoolProperty(
        name="Use Original Ambient",
        description="For meshes imported via ms3dascii-import plugin, export material ambient exactly as they were when importing. Materials might look slightly different from how they're displayed in Blender",
        default=True
    )
    
    def execute(self, context):
        # Get list of objects to export
        if self.export_selection:
            source_objects = bpy.context.selected_objects
        else:
            source_objects = bpy.context.scene.collection.all_objects
        exportList = [
            obj for obj in source_objects
            if obj.type in {"MESH", "ARMATURE"}
            # if not_export_hidden is true then only get the objects that are not hidden
            and (not self.not_export_hidden or not obj.hide_get())
        ]
        meshes = []
        materials = []
        animations = []
        material_lookup = {}
        objidx = 0
        self.no_mat_mesh_num = 0
        scene = bpy.context.scene

        # Parse materials first
        # Best effort, Blender materials do not translate well
        for obj in bpy.data.objects:
            for slot in obj.material_slots:
                mat = slot.material
                if mat is None:
                    continue
                if mat not in material_lookup:
                    material_lookup[mat] = len(materials)
                    diffuse = [x for x in mat.diffuse_color]
                    specular = [x for x in mat.specular_color]
                    specular.append(mat.specular_intensity)
                    roughness = mat.roughness
                    ambient = [0.2, 0.2, 0.2, 1.0]
                    emissive = [0.0, 0.0, 0.0, 1.0]
                    alpha = mat.diffuse_color[3]
                    if self.unchanged_mat_ambient:
                        ambient = mat.get("ms3d_ambient", [0.2, 0.2, 0.2, 1.0])
                    tex = ""
                    if mat.node_tree:
                        for node in mat.node_tree.nodes:
                            if node.type == "TEX_IMAGE" and node.image is not None:
                                tex = path.normpath(bpy.path.abspath(node.image.filepath))
                                if self.use_relpath:
                                    try:
                                        tex = path.relpath(tex, path.dirname(self.filepath))
                                    except ValueError:
                                        pass
                                break
                        if mat.use_nodes:
                            bsdf = next(
                                (n for n in mat.node_tree.nodes
                                if n.type == 'BSDF_PRINCIPLED'),
                                None
                            )
                            if bsdf:
                                inputs = bsdf.inputs
                                roughness = bsdf.inputs["Roughness"].default_value

                                spec_name = ("Specular IOR Level" if "Specular IOR Level" in inputs else "Specular")
                                intensity = inputs[spec_name].default_value
                                tint_name = ("Specular Tint" if "Specular Tint" in inputs else None)
                                if tint_name and inputs[tint_name].type == 'RGBA':
                                    tint = inputs[tint_name].default_value
                                    specular = [tint[0], tint[1], tint[2], intensity]
                                else:
                                    specular = [intensity, intensity, intensity, intensity]
                                
                                emission_name = ("Emission Color" if "Emission Color" in inputs else "Emission")
                                emission_color = inputs[emission_name].default_value
                                strength = (inputs["Emission Strength"].default_value
                                    if "Emission Strength" in inputs
                                    else 1.0
                                )
                                emissive = [
                                    emission_color[0] * strength,
                                    emission_color[1] * strength,
                                    emission_color[2] * strength,
                                    1.0 # Blender doesn't store Emission Alpha, but I also have never seen anyone use low emission alpha so
                                ]

                                alpha = bsdf.inputs["Base Color"].default_value[3]

                    # https://computergraphics.stackexchange.com/questions/1515/what-is-the-accepted-method-of-converting-shininess-to-roughness-and-vice-versa
                    shininess = max(0.0, min(128.0, (2.0 / max(roughness ** 2, 1e-8)) - 2.0)) # divide by zero prevention my beloved
                    materials.append(MS3DMaterial(name=mat.name, ambient=ambient, diffuse=diffuse, specular=specular, shininess=shininess, emissive=emissive, alpha=alpha, colorMap=tex))
        
        # Blender and MS3D have very different ways of representing data, parse it all before writing out
        # Also important: XYZ in Blender -> YZX in MS3D
        #         Z              Y
        # Blender |         MS3D |
        #         |____Y         |____X
        #        /              /
        #       X              Z
        while objidx < len(exportList):
            # TODO: modify for edit mode support? see gotchas page https://docs.blender.org/api/current/info_gotcha.html
            originalObj = exportList[objidx]
            anims = []
            if originalObj.type == "ARMATURE":
                obj = None
                # Separate any meshes that are using this armature
                # !!!!!!
                # PoRa: Can you check this part again? This caused the meshes that are within an armature to be duplicated
                # You already defined exportList to contain all meshes and armatures, why the need for this
                """for child in originalObj.children:
                    if child.type == "MESH":
                        if obj == None:
                            obj = child
                        else:
                            exportList.append(child)"""
                # Parse bones and animations
                for bone in originalObj.data.bones:
                    if bone.parent == None:
                        posIdle = bone.head_local
                        posIdle = originalObj.matrix_world @ posIdle
                        parent = ""
                    else:
                        posIdle = [x for x in bone.head_local]
                        parent = bone.parent.name
                    rotIdle = [y for y in bone.matrix_local.to_euler("YZX")]
                    anims.append(MS3DBone(bone.name,parent,0,[posIdle[1],posIdle[2],posIdle[0]],rotIdle))
                # MS3D animations are 30fps but support floats for keyframe times
                # Sample animations at user specified output fps
                # TO-DO: maybe check for intervals that use linear interpolation and don't export the frames there?
                if self.export_animations:
                    timeStep = 1 / self.animation_fps
                    currentTime = 0
                    blenderFrame = scene.frame_start
                    exportFrame = 1
                    while blenderFrame <= scene.frame_end + 1:
                        scene.frame_set(frame=int(blenderFrame), subframe=blenderFrame % 1)
                        for boneidx in range(len(anims)):
                            correctIdlePos = [anims[boneidx].IdlePos[2],anims[boneidx].IdlePos[0],anims[boneidx].IdlePos[1]]
                            bone = originalObj.pose.bones[boneidx]
                            if anims[boneidx].Parent == "":
                                posAnim = [x for x in bone.head]
                            else:
                                posAnim = [bone.head[x] - correctIdlePos[x] for x in range(3)]
                            rotAnim = [bone.matrix.to_euler("YZX")[x] - anims[boneidx].IdleRot[x] for x in range(3)]
                            anims[boneidx].PosFrames.append(MS3DKeyFrame(exportFrame, posAnim[1], posAnim[2], posAnim[0]))
                            anims[boneidx].RotFrames.append(MS3DKeyFrame(exportFrame, rotAnim[0], rotAnim[1], rotAnim[2]))
                        currentTime += timeStep
                        blenderFrame = (scene.render.fps * currentTime) + scene.frame_start
                        exportFrame = (30 * currentTime) + 1
                    # Root bones should have a starting rotation of 0, so sayeth I
                    for bone in anims:
                        if bone.Parent == "":
                            bone.IdleRot = [0,0,0]
                    # Add animation
                    animations.append(anims)
                # No meshes to parse, continue
                if obj == None:
                    objidx += 1
                    continue
            else:
                obj = exportList[objidx]

            mesh = obj.data.copy() # Make a copy, don't modify the mesh we're editing
            if self.apply_world_transformations:
                mesh.transform(obj.matrix_world)
            mesh.transform(Matrix.Scale(self.global_scale, 4))

            # Check for whatever flagged mesh names the user set up
            flagged_names = [flagged_name.strip() for flagged_name in self.mesh_flag_names.split(",") if flagged_name.strip()]
            raw_flagged_numbers = [flagged_number.strip() for flagged_number in self.mesh_flag_numbers.split(",")]
            flagged_numbers = []
            for flagged_number in raw_flagged_numbers:
                try:
                    flagged_numbers.append(int(flagged_number))
                except (ValueError, TypeError):
                    flagged_numbers.append(3)
            # If mesh name is found but a corresponding flag number is not found, default to 3
            mesh_flags = {
                flagged_name: flagged_numbers[i] if i < len(flagged_numbers) else 3
                for i, flagged_name in enumerate(flagged_names)
            }

            vertex_lookup = {}
            normal_lookup = {}
            mat_normal_lookup = {}
            mat_meshes = {}
            vbones_lookup = {}
            mesh.calc_loop_triangles()
            if bpy.app.version < (4, 1, 0):
                mesh.calc_normals_split()
            
            for tri in mesh.loop_triangles:
                # Each object in Blender can have MULTIPLE material slots
                # But each mesh in MS3DASCII can only have one material
                # So for each object, we will also sort the triangles into different meshes based on the material they're using
                matidx = -1
                if obj.material_slots and tri.material_index < len(obj.material_slots):
                    mat = obj.material_slots[tri.material_index].material
                    if mat is not None:
                        matidx = material_lookup.get(mat, -1)
                if matidx not in mat_meshes:
                    # New unique mesh found. Parse the mesh
                    meshName = mesh.name if self.mesh_name == "MESHDATA" else obj.name
                    meshFlag = mesh_flags.get(meshName, 0) # If the mesh name isn't flagged, default to 0
                    outMesh = MS3DMesh(meshName, meshFlag, matidx)
                    mat_meshes[matidx] = outMesh
                    mat_normal_lookup[matidx] = {}

                outMesh = mat_meshes[matidx]
                normal_lookup = mat_normal_lookup[matidx]

                poly = mesh.polygons[tri.polygon_index]
                vl = []
                nl = []
                
                for lidx in tri.loops:
                    loop = mesh.loops[lidx]

                    vcoords = mesh.vertices[loop.vertex_index].co
                    vtexmap = mesh.uv_layers.active.data[lidx].uv
                    # Determine the bone for this vertex
                    """vweight = 0
                    vbone = -1
                    for bone in obj.vertex_groups:
                        try:
                            weight = bone.weight(loop.vertex_index)
                        except:
                            weight = 0
                        if weight > vweight:
                            vweight = weight
                            if weight >= self.bone_threshold:
                                vbone = bone.index"""
                    for vertex in mesh.vertices:
                        best_weight = 0
                        best_bone = -1
                        for assignment in vertex.groups:
                            if assignment.weight > best_weight:
                                if assignment.weight >= self.bone_threshold:
                                    best_weight = assignment.weight
                                    best_bone = assignment.group
                        vbones_lookup[vertex.index] = best_bone

                    vbone = vbones_lookup.get(loop.vertex_index, -1)
                    # tempVert = MS3DVertex(meshFlag, vcoords[1], vcoords[2], vcoords[0], vtexmap[0], vtexmap[1]*-1, vbone)
                    tempVert = MS3DVertex(meshFlag, vcoords[0], vcoords[2], -vcoords[1], vtexmap[0], 1-vtexmap[1], vbone)

                    # Python's list.index is inefficent, replaced with lookup table
                    """try:
                        vidx = outMesh.Vertices.index(tempVert)
                    except ValueError:
                        vidx = len(outMesh.Vertices)
                        outMesh.Vertices.append(tempVert)"""
                    
                    vidx = vertex_lookup.get(tempVert)
                    if vidx is None:
                        vidx = len(outMesh.Vertices)
                        vertex_lookup[tempVert] = vidx
                        outMesh.Vertices.append(tempVert)

                    if self.export_normals == "VERTEX":
                        normal = mesh.vertices[loop.vertex_index].normal
                    elif self.export_normals == "FACE":
                        normal = poly.normal
                    else: # defaults to CORNER
                        normal = loop.normal
                    tempNormRound = MS3DNormal(round(float(normal[0]), 4), round(float(normal[2]), 4), round(float(-normal[1]), 4))
                    tempNorm = MS3DNormal(normal[0], normal[2], -normal[1])
                    
                    # Python's list.index is inefficent, replaced with lookup table
                    """try:
                        nidx = outMesh.Normals.index(tempNorm)
                    except ValueError:
                        nidx = len(outMesh.Normals)
                        outMesh.Normals.append(tempNorm)"""

                    nidx = normal_lookup.get(tempNormRound)
                    if nidx is None:
                        nidx = len(outMesh.Normals)
                        normal_lookup[tempNormRound] = nidx
                        outMesh.Normals.append(tempNorm)

                    vl.append(vidx)
                    nl.append(nidx)
                    
                # Detect and skip degenerate polygons
                v0 = outMesh.Vertices[vl[0]]
                v1 = outMesh.Vertices[vl[1]]
                v2 = outMesh.Vertices[vl[2]]
                vec1 = mathutils.Vector((v1.X - v0.X, v1.Y - v0.Y, v1.Z - v0.Z))
                vec2 = mathutils.Vector((v2.X - v0.X, v2.Y - v0.Y, v2.Z - v0.Z))
                edge1_sq = vec1.length_squared
                edge2_sq = vec2.length_squared
                if edge1_sq < 1e-20 or edge2_sq < 1e-20:
                    print(f"Skipping degenerate polygon {tri.polygon_index} (Zero-length edge)")
                    continue
                if vec1.cross(vec2).length_squared < (edge1_sq * edge2_sq) * 1e-12:
                    print(f"Skipping degenerate polygon {tri.polygon_index} (Zero-length cross product)")
                    continue

                # We don't care about Smoothing Groups because Milkshape 3D's Auto Smooth is the only thing that cares about Smoothing Groups in a MS3DASCII file.
                # So we set them all to 1
                outMesh.Triangles.append(MS3DTriangle(meshFlag,vl[0],vl[1],vl[2],nl[0],nl[1],nl[2],1))
            
            meshes.extend(mat_meshes.values())
            objidx += 1

        # Open file and write out
        extIdx = self.filepath.rfind(".")
        f = open(self.filepath, 'w')
        f.write("// MilkShape 3D ASCII\n// Converted using ms3dascii-export Blender plugin\n// https://github.com/mikex5/ms3dascii-blender-addon")
        # write out frames, which is on top for some reason
        f.write("\nFrames: {}\nFrame: 1\n\n".format(int((scene.frame_end - scene.frame_start + 1) * (30 / scene.render.fps))))
        # write out meshes, normals, and triangles
        f.write("Meshes: {}\n".format(len(meshes)))
        for mesh in meshes:
            f.write("\"{}\" {} {}\n".format(mesh.Name, mesh.Flags, mesh.Material))
            f.write("{}\n".format(len(mesh.Vertices)))
            for v in mesh.Vertices:
                f.write("{} {:.6f} {:.6f} {:.6f} {:.6f} {:.6f} {}\n".format(v.Flags,round(v.X,6),round(v.Y,6),round(v.Z,6),round(v.U,6),round(v.V,6),v.Bone))
            f.write("{}\n".format(len(mesh.Normals)))
            for n in mesh.Normals:
                f.write("{:.6f} {:.6f} {:.6f}\n".format(round(n.X,6),round(n.Y,6),round(n.Z,6)))
            f.write("{}\n".format(len(mesh.Triangles)))
            for t in mesh.Triangles:
                f.write("{} {} {} {} {} {} {} {}\n".format(t.Flags,t.Verts[0],t.Verts[1],t.Verts[2],t.Norms[0],t.Norms[1],t.Norms[2],t.SmoothGroup))
        # Write out materials
        if self.separate_materials:
            f.write("Materials: 0\n")
            matfile = open("{} mats.{}".format(self.filepath[:extIdx], self.filepath[extIdx+1:]), 'w')
        else:
            matfile = f
        matfile.write("Materials: {}\n".format(len(materials)))
        for mat in materials:
            matfile.write("\"{}\"\n".format(mat.Name))
            matfile.write("{:.6f} {:.6f} {:.6f} {:.6f}\n".format(round(mat.Ambient[0],6),round(mat.Ambient[1],6),round(mat.Ambient[2],6),round(mat.Ambient[3],6)))
            matfile.write("{:.6f} {:.6f} {:.6f} {:.6f}\n".format(round(mat.Diffuse[0],6),round(mat.Diffuse[1],6),round(mat.Diffuse[2],6),round(mat.Diffuse[3],6)))
            matfile.write("{:.6f} {:.6f} {:.6f} {:.6f}\n".format(round(mat.Specular[0],6),round(mat.Specular[1],6),round(mat.Specular[2],6),round(mat.Specular[3],6)))
            matfile.write("{:.6f} {:.6f} {:.6f} {:.6f}\n".format(round(mat.Emissive[0],6),round(mat.Emissive[1],6),round(mat.Emissive[2],6),round(mat.Emissive[3],6)))
            matfile.write("{:.6f}\n".format(round(mat.Shininess,6)))
            matfile.write("{:.6f}\n".format(round(mat.Alpha,6)))
            matfile.write("\"{}\"\n".format(mat.ColorMap))
            matfile.write("\"{}\"\n".format(mat.AlphaMap))
        if self.separate_materials:
            matfile.close()
        # Write out bones and animation
        # Only one animation can be stored per file, other animations need their own files
        animFiles = 0
        if self.separate_animations:
            f.write("Bones: 0\n")
            animfile = open("{} anim.{}".format(self.filepath[:extIdx], self.filepath[extIdx+1:]), 'w')
        else:
            animfile = f
        for anim in animations:
            animfile.write("Bones: {}\n".format(len(anim)))
            for bone in anim:
                animfile.write("\"{}\"\n".format(bone.Name))
                animfile.write("\"{}\"\n".format(bone.Parent))
                animfile.write("{} {:.6f} {:.6f} {:.6f} {:.6f} {:.6f} {:.6f}\n".format(
                                    bone.Flags,
                                    round(bone.IdlePos[0], 6),
                                    round(bone.IdlePos[1], 6),
                                    round(bone.IdlePos[2], 6),
                                    round(bone.IdleRot[0], 6),
                                    round(bone.IdleRot[1], 6),
                                    round(bone.IdleRot[2], 6)))
                if self.export_animations:
                    animfile.write("{}\n".format(len(bone.PosFrames)))
                    for pos in bone.PosFrames:
                        animfile.write("{:.6f} {:.6f} {:.6f} {:.6f}\n".format(round(pos.Time, 6),round(pos.X, 6),round(pos.Y,6),round(pos.Z,6)))
                    animfile.write("{}\n".format(len(bone.RotFrames)))
                    for rot in bone.RotFrames:
                        animfile.write("{:.6f} {:.6f} {:.6f} {:.6f}\n".format(round(rot.Time, 6),round(rot.X, 6),round(rot.Y,6),round(rot.Z,6)))
                else:
                    animfile.write("1\n1 0 0 0\n1\n1 0 0 0\n")
            animFiles += 1
            # Do not close the original file handle
            if self.separate_animations or animFiles > 1:
                animfile.close()
            if animFiles < len(animations):
                animfile = open("{} anim {}.{}".format(self.filepath[:extIdx], animFiles, self.filepath[extIdx+1:]), 'w')
        # Boilerplate comments at the end
        f.write("GroupComments: 0\nMaterialComments: 0\nBoneComments: 0\nModelComment: 0\n")
        f.close()
        self.report({'INFO'}, "File exported successfully")
        return {'FINISHED'}

    def invoke(self, context, event):
        if not self.filepath:
            blend_filepath = context.blend_data.filepath
            if not blend_filepath:
                blend_filepath = "UNKNOWN"
            else:
                blend_filepath = path.splitext(blend_filepath)[0]
            self.filepath = blend_filepath + self.filename_ext
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

def menu_func_export(self, context):
    self.layout.operator(ExportMs3dascii.bl_idname, text="MS3DASCII (.txt)")

def register():
    bpy.utils.register_class(ExportMs3dascii)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)

def unregister():
    bpy.utils.unregister_class(ExportMs3dascii)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)

if __name__ == "__main__":
    register()
    bpy.ops.export_ms3dascii.scene('INVOKE_DEFAULT')
