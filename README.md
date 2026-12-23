# MS3DASCII Blender AddOn

Python add-on for exporting (and maybe eventually importing) MilkShape3D ASCII files for Blender.

## How to Install

1. Download the .py file(s)  
2. Open Blender, go to Edit -> Preferences -> Add-ons  
3. Click the Install button, select the .py file(s) you just downloaded, press Install  
4. Enable the add-on(s) in the same Add-ons menu

After installation, a new MS3DASCII option should be added to File -> Export

## Features

* Export all objects in a scene, or only selected objects  
* Export meshes with materials and UV maps  
* Export normals per face for flat faces, or per vertex, or per corner for smoother meshes  
* Export bones and animations
* Assign flags to meshes

## Options

* **Export Selected** - export only the selected meshes/armatures (default False)
* **Ignore Hidden Objects** - don't export objects that aren't visible in the active viewport (default True)
* **Apply World Transformations** - applies all transformations that are set via the N-panel, same as selecting the mesh, Ctrl+A > All Transforms (default True)
* **Export Animation** - export any animations defined through armatures in the objects to export (default True, no animation will be exported if no armatures are selected for export)  
* **Bone Weight Threshold** - minimum threshold for a vertex to be considered part of a bone group (default 0.5)  
* **Keyframes Per Second** - number of samples per second when exporting animation data (default 30, for best results keep this at 30 and set your render fps to a multiple of 30 in Blender!)  
* **Normals** - whether to export normals as per-face, per-vertex or per-corner (default Per Corner)
* **Mesh Names** - whether to use the mesh names set in Object Data Properties, or Object Names set in the Outliner/Collections (default Data Property Name)
* **Flagged Meshes** - put the names of the meshes you want to flag (will follow the ones set in Mesh Names), separated by commas (e.g. Mesh01, Mesh02, Mesh03). Meshes not found here will not be flagged (Flag 0).
* **Flag Numbers** - put the flag numbers corresponding to the mesh names set in Mesh Names To Flag, separated by commas (e.g. 3, 3, 3). If a mesh is present in Mesh Names To Flag, but there's no corresponding flag number, it will be Flag 3.
* **Separate Materials** - save all materials to a separate file (default False, file will be named "\* mats.txt")  
* **Separate Animations** - save all animations to separate files (default False, only 1 animation can be saved per file, so exporting two animations with this option set to False will create one new file anyways, files will be named "\* anim X.txt" where X is an integer)


## Flags in StepMania

Flags in MS3DASCII files give special interactions depending on the program. In StepMania:
* Meshes with Flag 1 will ignore all texture velocity, offset and spacing on the **X** axis (both X and Y axis on D3D).
* Meshes with Flag 2 will ignore all texture velocity, offset and spacing on the **Y** axis (both X and Y axis on D3D).
* Meshes with Flag 3 will ignore all texture velocity, offset and spacing on **both** X and Y axis.
