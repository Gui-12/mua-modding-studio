"""Roda dentro do Blender: prova de que ele abre FBX (exporta um cubo e lê de volta). Devolve versão e nº de vértices."""
import os
import pickle
import sys

import bpy

ent, sai = sys.argv[sys.argv.index("--") + 1:][:2]
fbx = os.path.join(os.path.dirname(sai), "teste.fbx")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add()
bpy.ops.export_scene.fbx(filepath=fbx)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.fbx_import(filepath=fbx)              # o mesmo leitor do extrai.py (existe a partir do Blender 4.5)
n = sum(len(o.data.vertices) for o in bpy.data.objects if o.type == "MESH")
with open(sai, "wb") as f:
    pickle.dump(dict(versao=bpy.app.version_string, vertices=n), f)
