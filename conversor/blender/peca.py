"""Roda DENTRO do Blender: lê uma peça sem esqueleto (arma, acessório) de FBX, OBJ, GLB ou DAE.
entrada: {arquivo}; saída: {malhas: [{n, P, W: [(vértice, u, v)], F: [(a, b, c, material)], tx}]}"""
import os
import pickle
import sys

import bpy
import numpy as np

ent, sai = sys.argv[sys.argv.index("--") + 1:]
arq = pickle.load(open(ent, "rb"))["arquivo"]
bpy.ops.wm.read_factory_settings(use_empty=True)
e = os.path.splitext(arq)[1].lower()
if e == ".fbx":
    bpy.ops.wm.fbx_import(filepath=arq)
elif e == ".obj":
    bpy.ops.wm.obj_import(filepath=arq)
elif e in (".glb", ".gltf"):
    bpy.ops.import_scene.gltf(filepath=arq)
else:
    raise SystemExit("Error: formato nao suportado " + e)
for a in bpy.data.objects:
    if a.type == "ARMATURE":
        a.data.pose_position = "REST"
bpy.context.view_layer.update()
out = []
for o in bpy.data.objects:
    if o.type != "MESH" or not len(o.data.polygons):
        continue
    m = o.data
    m.calc_loop_triangles()
    uv = m.uv_layers[0].data if m.uv_layers else None
    chave, W, F = {}, [], []
    for t in m.loop_triangles:
        q = []
        for lp in t.loops:
            u = uv[lp].uv if uv else (0, 0)
            k = (m.loops[lp].vertex_index, round(u[0], 6), round(1 - u[1], 6))
            if k not in chave:
                chave[k] = len(W)
                W.append(k)
            q.append(chave[k])
        F.append((*q, t.material_index))
    tx = []
    for mt in m.materials:
        im = [x.image.filepath for x in (mt.node_tree.nodes if mt and mt.node_tree else []) if x.type == "TEX_IMAGE" and x.image]
        tx.append((mt.name if mt else "", [os.path.basename(x.replace("\\", "/")) for x in im]))
    P = np.array([np.array(o.matrix_world @ v.co) for v in m.vertices])
    if np.linalg.det(np.array(o.matrix_world)[:3, :3]) < 0:
        F = [(a, c, b, k) for a, b, c, k in F]
    out.append(dict(n=o.name, P=P, W=W, F=F, tx=tx))
pickle.dump(dict(malhas=out), open(sai, "wb"))
