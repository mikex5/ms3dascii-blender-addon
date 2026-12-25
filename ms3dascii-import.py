import bpy, bmesh
import math, mathutils
from mathutils import Vector, Matrix
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ImportHelper

from pathlib import Path
import shlex

bl_info = {
    "name": "Import MS3DASCII",
    "author": "PoRa and Mikex5",
    "version": (0, 1, 0),
    "blender": (3, 0, 0),
    "location": "File > Import > MS3DASCII",
    "description": "Import > MS3DASCII",
    "warning": "",
    "category": "Import-Export"
}

class MS3DVertex:
    def __init__(self, flags=0, x=0, y=0, z=0, u=0, v=0, bone=-1):
        self.Flags = flags
        self.X = x
        self.Y = y
        self.Z = z
        self.U = u
        self.V = v
        self.Bone = bone

class MS3DNormal:
    def __init__(self, x=0, y=0, z=0):
        self.X = x
        self.Y = y
        self.Z = z

class MS3DTriangle:
    def __init__(self, flags=0, verts=None, norms=None, smooth=1):
        self.Flags = flags
        self.Verts = verts if verts is not None else [0, 0, 0]
        self.Norms = norms if norms is not None else [0, 0, 0]
        self.SmoothGroup = smooth

class MS3DMesh:
    def __init__(self, name="", flags=0, mat=0):
        self.Name = name
        self.Flags = flags
        self.Material = mat
        self.Vertices = []
        self.Normals = []
        self.Triangles = []

class MS3DMaterial:
    def __init__(self, name="",
                ambient=None,
                diffuse=None,
                specular=None,
                emissive=None,
                shininess=0,
                alpha=1,
                colorMap="",
                alphaMap=""):
        self.Name = name
        self.Ambient = ambient if ambient is not None else [0.2, 0.2, 0.2, 1]
        self.Diffuse = diffuse if diffuse is not None else [0.8, 0.8, 0.8, 1]
        self.Specular = specular if specular is not None else [0, 0, 0, 1]
        self.Emissive = emissive if emissive is not None else [0, 0, 0, 1]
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
    def __init__(self, name="", parent="", flags=0,
                 idle_pos=None, idle_rot=None,
                 pos_frames=None, rot_frames=None):
        self.Name = name
        self.Parent = parent
        self.Flags = flags
        self.IdlePos = idle_pos if idle_pos is not None else [0, 0, 0]
        self.IdleRot = idle_rot if idle_rot is not None else [0, 0, 0]
        self.PosFrames = pos_frames if pos_frames is not None else []
        self.RotFrames = rot_frames if rot_frames is not None else []

class MS3DParser:
    def __init__(self, filepath):
        self.filepath = str(filepath)
        self.lines = []
        self.line_index = 0

        self.frames = 0
        self.frame = 1
        self.meshes = []
        self.materials = []
        self.bones = []

    def read_file(self):
        path = Path(self.filepath)
        with path.open("r", encoding="utf-8-sig") as file:
            self.lines = file.readlines()
        self.line_index = 0
        if not self.lines:
            raise ValueError("The MS3D ASCII file is empty.")

    # Return the next non-comment line that's not empty.
    def _next_line(self, description="data"):
        while self.line_index < len(self.lines):
            line_number = self.line_index + 1
            raw = self.lines[self.line_index]
            self.line_index += 1
            line = raw.strip()
            if not line or line.startswith("//"):
                continue
            return line

        print(f"End of file while reading {description} "
            f"(after line {self.line_index})."
        )
        return ""

    # Return the next non-comment line without advancing the reader.
    def _peek_line(self, offset=0):
        index = self.line_index + offset
        while index < len(self.lines):
            line = self.lines[index].strip()
            if line and not line.startswith("//"):
                return line
            index += 1
        return None

    # Check a section header and return its declared count.
    # The count is just there for debugging. If you put nonsense or negative as the count it'll still throw an error though.
    # The parser actually checks the starting character of the next line to determine whether it should stop or not.
    def _read_section_count(self, section, optional=False):
        line = self._next_line(f"{section} section")
        prefix = f"{section}:"
        if not line.startswith(prefix):
            if optional:
                self.line_index -= 1
                return 0
            raise ValueError(f"Expected {prefix} section, got {line!r}")
        try:
            count = int(line.split(":", 1)[1].strip())
        except ValueError as exc:
            raise ValueError(f"Invalid {section} count.") from exc
        if count < 0:
            raise ValueError(f"{section} count cannot be negative.")
        return count

    # Split the data in the next line into individual strings (tokens) in a list
    def _tokens(self, description="data"):
        line = self._next_line(description)
        try:
            return shlex.split(line, comments=False, posix=True)
        except ValueError:
            print(
                f"Warning: Missing closing quotation on line "
                f"{self.line_index}: {line!r}. Automatically fixing."
            )
            line += '"'
            try:
                return shlex.split(line, comments=False, posix=True)
            except ValueError as exc:
                raise ValueError(
                    f"Could not parse line {self.line_index}: {line!r}"
                ) from exc

    # For the counts that are actually important like vertices, normals, triangles, etc.
    def _read_count(self, description):
        tokens = self._tokens(description)
        if len(tokens) != 1:
            raise ValueError(
                f"Expected one integer for {description}, got: {tokens}"
            )
        try:
            count = int(tokens[0])
        except ValueError as exc:
            raise ValueError(
                f"Expected an integer for {description}, got {tokens[0]!r}"
            ) from exc
        if count < 0:
            raise ValueError(f"{description} cannot be negative.")
        return count

    def _read_vector(self, expected, description):
        tokens = self._tokens(description)
        if len(tokens) != expected:
            raise ValueError(
                f"Expected {expected} values for {description}, "
                f"got {len(tokens)}: {tokens}"
            )
        try:
            return [float(value) for value in tokens]
        except ValueError as exc:
            raise ValueError(
                f"Non-numeric value in {description}: {tokens}"
            ) from exc

    def _read_name(self, description):
        tokens = self._tokens(description)
        if len(tokens) != 1:
            raise ValueError(
                f"Expected one quoted name for {description}, got: {tokens}"
            )
        return tokens[0]

    # Check the topmost headers (Frames, Frame, Meshes)
    def parse_header(self):
        found_frames = False
        found_frame = False

        while self.line_index < len(self.lines):
            raw = self.lines[self.line_index].strip()
            self.line_index += 1
            if not raw or raw.startswith("//"):
                continue

            if raw.startswith("Frames:"):
                self.frames = int(raw.split(":", 1)[1].strip())
                found_frames = True
            elif raw.startswith("Frame:"):
                self.frame = int(raw.split(":", 1)[1].strip())
                found_frame = True
            elif raw.startswith("Meshes:"):
                try:
                    mesh_count = int(raw.split(":", 1)[1].strip())
                except ValueError as exc:
                    raise ValueError("Invalid Meshes count.") from exc
                if mesh_count < 0:
                    raise ValueError("Meshes count cannot be negative.")
                self.mesh_count = mesh_count
                return mesh_count

        if not found_frames or not found_frame:
            raise ValueError("Missing Frames or Frame header.")
        raise ValueError("Missing Meshes section.")

    # Read meshes until the next line is not a number, a - or a "
    def parse_meshes(self):
        mesh_index = 0

        while True:
            next_line = self._peek_line()
            if next_line is None:
                break
            next_line = next_line.lstrip()
            if not next_line.startswith('"'):
                break

            tokens = self._tokens(f"mesh {mesh_index + 1} header")
            if len(tokens) != 3:
                raise ValueError(
                    f"Mesh header must contain name, flags and material: {tokens}"
                )

            name = tokens[0]
            try:
                flags = int(tokens[1])
                material = int(tokens[2])
            except ValueError as exc:
                raise ValueError(f"Invalid mesh header: {tokens}") from exc

            mesh = MS3DMesh(name, flags, material)
            vertex_count = self._read_count(f"{name} vertex count")
            for vertex_index in range(vertex_count):
                values = self._tokens(f"{name} vertex {vertex_index}")
                if len(values) != 7:
                    raise ValueError(
                        f"{name} vertex {vertex_index}: expected 7 values, "
                        f"got {values}"
                    )
                try:
                    mesh.Vertices.append(MS3DVertex(
                        int(values[0]),
                        float(values[1]), float(values[2]), float(values[3]),
                        float(values[4]), float(values[5]),
                        int(values[6])
                    ))
                except ValueError as exc:
                    raise ValueError(
                        f"Invalid values in {name} vertex {vertex_index}: {values}"
                    ) from exc

            normal_count = self._read_count(f"{name} normal count")
            for normal_index in range(normal_count):
                values = self._read_vector(3, f"{name} normal {normal_index}")
                mesh.Normals.append(MS3DNormal(*values))

            triangle_count = self._read_count(f"{name} triangle count")
            for triangle_index in range(triangle_count):
                values = self._tokens(f"{name} triangle {triangle_index}")
                if len(values) != 8:
                    raise ValueError(
                        f"{name} triangle {triangle_index}: expected 8 values, "
                        f"got {values}"
                    )
                try:
                    mesh.Triangles.append(MS3DTriangle(
                        flags=int(values[0]),
                        verts=[int(values[1]), int(values[2]), int(values[3])],
                        norms=[int(values[4]), int(values[5]), int(values[6])],
                        smooth=int(values[7])
                    ))
                except ValueError as exc:
                    raise ValueError(
                        f"Invalid values in {name} triangle {triangle_index}: {values}"
                    ) from exc

            self.meshes.append(mesh)
            mesh_index += 1

    # Read materials until the next line is not a number, a - or a "
    # or until the next line is a ", but the line after that is not a number or a -
    def parse_materials(self):
        count = self._read_section_count("Materials", optional=True)
        if count == 0:
            return
        material_index = 0

        while True:
            next_line = self._peek_line()
            next_next_line = self._peek_line(1)
            if next_line is None:
                break
            if not next_line.startswith('"') and not next_line[0].isdigit() and next_line[0] != '-':
                break
            if next_line.startswith('"') and not next_next_line[0].isdigit() and next_next_line[0] != '-':
                break

            name = self._read_name(f"material {material_index} name")
            ambient = self._read_vector(4, f"{name} ambient")
            diffuse = self._read_vector(4, f"{name} diffuse")
            specular = self._read_vector(4, f"{name} specular")
            emissive = self._read_vector(4, f"{name} emissive")
            shininess = self._read_vector(1, f"{name} shininess")[0]
            alpha = self._read_vector(1, f"{name} alpha")[0]
            color_map = self._read_name(f"{name} color map")
            alpha_map = self._read_name(f"{name} alpha map")

            self.materials.append(MS3DMaterial(
                name, ambient, diffuse, specular, emissive,
                shininess, alpha, color_map, alpha_map
            ))
            material_index += 1

    # WIP. I haven't tested any edge cases for this
    # Read bones until the next line is not a number, a - or a "
    def parse_bones(self):
        count = self._read_section_count("Bones", optional=True)
        if count == 0:
            return
        bone_index = 0

        while True:
            next_line = self._peek_line()
            if next_line is None:
                break
            if not next_line.startswith('"') and not next_line[0].isdigit() and next_line[0] != '-':
                break
            name = self._read_name(f"bone {bone_index} name")
            parent = self._read_name(f"{name} parent")
            values = self._tokens(f"{name} flags and idle transforms")

            if len(values) != 7:
                raise ValueError(
                    f"{name}: expected 7 flags/transform values, got {values}"
                )

            try:
                flags = int(values[0])
                idle_pos = [float(v) for v in values[1:4]]
                idle_rot = [float(v) for v in values[4:7]]
            except ValueError as exc:
                raise ValueError(f"Invalid idle transform for bone {name}") from exc

            pos_count = self._read_count(f"{name} position keyframe count")
            pos_frames = []
            for key_index in range(pos_count):
                values = self._read_vector(4, f"{name} position keyframe {key_index}")
                pos_frames.append(MS3DKeyFrame(*values))

            rot_count = self._read_count(f"{name} rotation keyframe count")
            rot_frames = []
            for key_index in range(rot_count):
                values = self._read_vector(4, f"{name} rotation keyframe {key_index}")
                rot_frames.append(MS3DKeyFrame(*values))

            self.bones.append(MS3DBone(
                name, parent, flags, idle_pos, idle_rot,
                pos_frames, rot_frames
            ))
            bone_index += 1

    def parse(self):
        self.read_file()
        self.parse_header()
        self.parse_meshes()
        self.parse_materials()
        self.parse_bones()
        return self

if bpy.app.version >= (4, 1, 0):
    class MS3DASCII_FH_Import(bpy.types.FileHandler):
        bl_idname = "MS3DASCII_FH_import"
        bl_label = "MS3DASCII Import Handler"

        bl_file_extensions = ".txt"
        bl_import_operator = "import_scene.ms3dascii"

        @classmethod
        def poll_drop(cls, context):
            return context.area is not None and context.area.type == 'VIEW_3D'

class ImportMs3dascii(Operator, ImportHelper):
    """Import a MS3DASCII file."""
    bl_idname = "import_scene.ms3dascii"
    bl_label = "Import MS3DASCII"
    bl_options = {"PRESET", "UNDO"}

    filename_ext = ".txt"

    filter_glob: StringProperty(
        default="*.txt",
        options={'HIDDEN'}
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

    import_materials: BoolProperty(
        name="Import Materials",
        description="Import materials defined in the MS3DASCII file",
        default=True,
    )

    convert_sm_ini: BoolProperty(
        name="Convert StepMania .ini",
        description="Converts materials that are StepMania's AnimatedTexture .ini files into what they use for Frame0000",
        default=True,
    )

    import_normals: EnumProperty(
        name="Normals",
        description="Choose how normals are calculated",
        items=(
            ("IMPORT", "Import Original", "Import existing normals from the ASCII file"),
            ("MILKSHAPE", "MilkShape 3D Auto Smooth", "Clear all custom normals and re-calculate normals similar to MilkShape 3D's Auto Smooth"),
            ("BLENDER", "Blender Clear Custom Normals", "Clear all custom normals and let Blender re-calculate normals"),
        ),
        default="IMPORT",
    )

    def execute(self, context):

        test_path = self.filepath

        try:
            parser = MS3DParser(test_path).parse()
            importer = MS3DASCIIImporter(parser)
            if self.import_materials:
                importer.create_materials(self)
            importer.create_meshes(self)
            self.report({'INFO'}, "File imported successfully")
            print("Import successful!")
            print("Objects created:", len(importer.Objects))
            return {'FINISHED'}

        except Exception as e:
            self.report({'ERROR'}, str(e))
            print("Import failed:", e)
            raise

class MS3DASCIIImporter:
    def __init__(self, parser):
        self.Parser = parser
        self.Objects = []
        self.Materials = []

    def apply_smoothing_groups(self, mesh, ms3d_mesh):
        edge_faces = {}
        for edge in mesh.edges:
            edge.use_edge_sharp = False

        # Collect the faces sharing each edge
        for polygon, triangle in zip(mesh.polygons, ms3d_mesh.Triangles):
            group = triangle.SmoothGroup
            polygon.use_smooth = group != 0
            vertices = polygon.vertices
            for i in range(len(vertices)):
                v1 = vertices[i]
                v2 = vertices[(i + 1) % len(vertices)]
                edge_key = tuple(sorted((v1, v2)))
                edge_faces.setdefault(edge_key, []).append(group)

    # If it's an INI file and the convert_sm_ini option is true, find Frame0000 inside it and use whatever image that points to
    def _resolve_texture_path(self, texture_path, import_class):
        texture_path = Path(texture_path)

        # convert relative path of the TXT file to full path
        if not texture_path.is_absolute():
            texture_path = Path(self.Parser.filepath).parent / texture_path

        if texture_path.suffix.lower() == ".ini" and import_class.convert_sm_ini:
            if not texture_path.exists():
                print(f"Texture INI not found: {texture_path}")
                return None
            frame_path = None
            with open(texture_path, "r", encoding="utf-8-sig") as file:
                for line in file:
                    key, separator, value = line.partition("=")
                    if separator and key.strip().lower() == "frame0000":
                        frame_path = value.strip().strip('"\'')
                        break
            if not frame_path:
                print(f"Frame0000 not found in: {texture_path}")
                return None

            # convert relative path of the INI file to full path
            texture_path = texture_path.parent / frame_path

        if not texture_path.exists():
            print(f"Texture image not found: {texture_path}")
            return None
        return texture_path

    def create_materials(self, import_class):
        for ms3d_mat in self.Parser.materials:
            mat = bpy.data.materials.new(ms3d_mat.Name)
            mat.diffuse_color = tuple(ms3d_mat.Diffuse)
            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            links = mat.node_tree.links
            bsdf = nodes.get("Principled BSDF")

            # Diffuse color
            bsdf.inputs["Base Color"].default_value = tuple(
                ms3d_mat.Diffuse
            )
            # Alpha
            bsdf.inputs["Alpha"].default_value = ms3d_mat.Alpha
            # Blender does Ambient completely differently so not even gonna bother converting
            # Instead we store custom material properties so the exporter can use later
            mat["ms3d_ambient"] = list(ms3d_mat.Ambient)
            # Specular
            if "Specular IOR Level" in bsdf.inputs:
                bsdf.inputs["Specular IOR Level"].default_value = (
                    ms3d_mat.Specular[3]
                )
            elif "Specular" in bsdf.inputs:
                bsdf.inputs["Specular"].default_value = (
                    ms3d_mat.Specular[3]
                )
            if "Specular Tint" in bsdf.inputs:
                tint = bsdf.inputs["Specular Tint"]
                if tint.type == 'RGBA':
                    tint.default_value = tuple(ms3d_mat.Specular)
                else:
                    # Older versions may use a scalar tint value
                    tint.default_value = 1.0
            # Shininess -> Roughness
            # https://computergraphics.stackexchange.com/questions/1515/what-is-the-accepted-method-of-converting-shininess-to-roughness-and-vice-versa
            bsdf.inputs["Roughness"].default_value = max(
                0.0,
                min(1.0, (2.0 / (ms3d_mat.Shininess + 2.0)) ** 0.5)
            )
            # Emission
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = tuple(
                    ms3d_mat.Emissive
                )
            else:
                bsdf.inputs["Emission"].default_value = tuple(
                ms3d_mat.Emissive
            )
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 1.0
            # Color texture
            if ms3d_mat.ColorMap:
                texture_path = self._resolve_texture_path(
                    ms3d_mat.ColorMap, import_class
                )
                if texture_path:
                    image = bpy.data.images.load(
                        str(texture_path),
                        check_existing=True
                    )
                    tex_node = nodes.new("ShaderNodeTexImage")
                    tex_node.image = image
                    tex_node.select = True
                    nodes.active = tex_node
                    links.new(
                        tex_node.outputs["Color"],
                        bsdf.inputs["Base Color"]
                    )
            self.Materials.append(mat)

    def create_meshes(self, import_class):
        # Blender and MS3D have very different ways of representing data, parse it all before writing out
        # Also important: XYZ in Blender -> YZX in MS3D
        #         Z              Y
        # Blender |         MS3D |
        #         |____Y         |____X
        #        /              /
        #       X              Z
        mesh_index = 0
        for ms3d_mesh in self.Parser.meshes:
            vertices = [
                (vertex.X, -vertex.Z, vertex.Y)
                for vertex in ms3d_mesh.Vertices
            ]
            valid_triangles = []
            for triangle_index, triangle in enumerate(ms3d_mesh.Triangles):
                if len(set(triangle.Verts)) != 3:
                    print(f"Skipping degenerate triangle {triangle_index}")
                    continue

                valid_triangles.append(triangle)
            faces = [
                tuple(triangle.Verts)
                for triangle in valid_triangles
            ]

            mesh = bpy.data.meshes.new(ms3d_mesh.Name)
            mesh.from_pydata(vertices, [], faces)
            mesh.update()

            # UV
            if mesh.loops:
                uv_layer = mesh.uv_layers.new(name="UVMap")
                for polygon, triangle in zip(mesh.polygons, ms3d_mesh.Triangles):
                    for loop_index, vertex_index in zip(
                        polygon.loop_indices,
                        triangle.Verts
                    ):
                        vertex = ms3d_mesh.Vertices[vertex_index]
                        uv_layer.data[loop_index].uv = (
                            vertex.U,
                            1.0 - vertex.V
                        )

            # Custom corner normals
            corner_normals = []
            
            if import_class.import_normals == "MILKSHAPE":
                self.apply_smoothing_groups(mesh, ms3d_mesh)
                
                vertex_normal_accum = {}
                #Accumate face normals
                for triangle in valid_triangles:
                    i0, i1, i2 = triangle.Verts
                    group = triangle.SmoothGroup
                    a = Vector(vertices[i0])
                    b = Vector(vertices[i1])
                    c = Vector(vertices[i2])

                    # Calculate unit face normal
                    face_normal = (b - a).cross(c - a)
                    if face_normal.length_squared < 1e-12:
                        continue
                    face_normal.normalize()

                    # Equal-weighted accumulation, the triangle's area is IGNORED
                    for vertex_index in (i0, i1, i2):
                        key = (vertex_index, group)
                        if key not in vertex_normal_accum:
                            #Zero-length normal
                            vertex_normal_accum[key] = Vector((0.0, 0.0, 0.0))
                        vertex_normal_accum[key] += face_normal

                for normal in vertex_normal_accum.values():
                    if normal.length_squared >= 1e-12:
                        normal.normalize()

                #Generate corner normals
                for triangle in valid_triangles:
                    group = triangle.SmoothGroup
                    i0, i1, i2 = triangle.Verts
                    a = Vector(vertices[i0])
                    b = Vector(vertices[i1])
                    c = Vector(vertices[i2])
                    face_normal = (b - a).cross(c - a)

                    if face_normal.length_squared >= 1e-12:
                        face_normal.normalize()
                    else:
                        face_normal = Vector((0.0, 0.0, 0.0))

                    for vertex_index in (i0, i1, i2):
                        key = (vertex_index, group)
                        normal = vertex_normal_accum.get(key)
                        if normal is None or normal.length_squared < 1e-12:
                            normal = face_normal
                        corner_normals.append(normal.copy())
            else:
                for triangle in valid_triangles:
                    for normal_index in triangle.Norms:
                        if not 0 <= normal_index < len(ms3d_mesh.Normals):
                            #Referenced a normal that doesn't exist, give a placeholder normal instead
                            print(
                                f"Invalid normal index {normal_index} "
                                f"in mesh {ms3d_mesh.Name}"
                            )
                            corner_normals.append(Vector((0.0, 0.0, 1.0)))
                            continue
                        normal = ms3d_mesh.Normals[normal_index]
                        normal_vector = Vector((
                            normal.X,
                            -normal.Z,
                            normal.Y
                        ))
                        if normal_vector.length_squared < 1e-12:
                            print(f"Zero-length normal {normal_index}")
                            normal_vector = Vector((0.0, 0.0, 1.0))
                        else:
                            normal_vector.normalize()

                        corner_normals.append(normal_vector)

            obj = bpy.data.objects.new(ms3d_mesh.Name, mesh)
            bpy.context.collection.objects.link(obj)

            if len(corner_normals) == len(mesh.loops) and corner_normals:
                for polygon in mesh.polygons:
                    polygon.use_smooth = True
                if bpy.app.version < (4, 1, 0):
                    mesh.use_auto_smooth = True
                try:
                    mesh.normals_split_custom_set(corner_normals)
                except Exception as exc:
                    print(f"Failed to assign custom normals for {ms3d_mesh.Name}: {exc}")

            scale_matrix = Matrix.Scale(import_class.global_scale, 4)
            obj.matrix_world = scale_matrix @ obj.matrix_world
            self.Objects.append(obj)

            material_index = ms3d_mesh.Material

            if 0 <= material_index < len(self.Materials):
                obj.data.materials.append(self.Materials[material_index])
            
            if import_class.import_normals == "BLENDER":
                if bpy.app.version >= (3, 2, 0):
                    with bpy.context.temp_override(
                        object=obj,
                        active_object=obj,
                        selected_objects=[obj],
                    ):
                        bpy.ops.mesh.customdata_custom_splitnormals_clear()
                else:
                    override = bpy.context.copy()
                    override["object"] = obj
                    override["active_object"] = obj
                    override["selected_objects"] = [obj]
                    bpy.ops.mesh.customdata_custom_splitnormals_clear(override)

            # Hide the meshes that go past the mesh count defined at Meshes:
            if mesh_index >= self.Parser.mesh_count:
                obj.hide_set(True)
                obj.hide_render = True
            mesh_index += 1
                
def menu_func_import(self, context):
    self.layout.operator(ImportMs3dascii.bl_idname, text="MS3DASCII (.txt)")

def register():
    bpy.utils.register_class(ImportMs3dascii)
    if bpy.app.version >= (4, 1, 0):
        bpy.utils.register_class(MS3DASCII_FH_Import)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)

def unregister():
    bpy.utils.unregister_class(ImportMs3dascii)
    if bpy.app.version >= (4, 1, 0):
        bpy.utils.unregister_class(MS3DASCII_FH_Import)
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)

if __name__ == "__main__":
    register()
