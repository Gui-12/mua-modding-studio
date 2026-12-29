"""Roda DENTRO do Blender: lê um FBX (ou GLB, glTF, OBJ) e devolve malhas, ossos em repouso e poses.
entrada: {arquivo, poses: 'nada'|'amostra'|'tudo', malhas: bool, filtro: [começos de nome de animação],
          embutidas: pasta para as imagens guardadas dentro do arquivo}
Sem esqueleto, "ossos" sai vazio."""
import os
import pickle
import sys

import bpy
import numpy as np
from mathutils import Matrix

ent, sai = sys.argv[sys.argv.index("--") + 1:]
c = pickle.load(open(ent, "rb"))
K = 10000.0
bpy.ops.wm.read_factory_settings(use_empty=True)
e_ = os.path.splitext(c["arquivo"])[1].lower()
if e_ == ".obj":
    bpy.ops.wm.obj_import(filepath=c["arquivo"])
elif e_ in (".glb", ".gltf"):
    bpy.ops.import_scene.gltf(filepath=c["arquivo"])
else:
    bpy.ops.wm.fbx_import(filepath=c["arquivo"])
for o in list(bpy.data.objects):            # bolinha que o importador de GLB cria para desenhar os ossos
    if any(x.name == "glTF_not_exported" for x in o.users_collection):
        bpy.data.objects.remove(o)
arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
if not arms and not c.get("malhas", True):
    raise SystemExit("Error: o arquivo nao tem esqueleto")
arm = max(arms, key=lambda a: len(a.data.bones)) if arms else None
TW = np.array(arm.matrix_world.translation) * K if arm else np.zeros(3)


def mundo(m):
    a = np.array(m)
    a[:3, 3] = a[:3, 3] * K - TW
    return a


ossos = arm.data.bones if arm else []
d = dict(ossos=[b.name for b in ossos], pai=[b.parent.name if b.parent else None for b in ossos],
         rep=np.array([mundo(arm.matrix_world @ b.matrix_local) for b in ossos]), malhas=[], sem_uv=[], poses={}, amostras={})
if arm:
    arm.data.pose_position = "REST"
bpy.context.view_layer.update()
for o in bpy.data.objects if c.get("malhas", True) else ():
    if o.type != "MESH" or not len(o.data.polygons):
        continue
    m = o.data
    m.calc_loop_triangles()
    uv = m.uv_layers[0].data if m.uv_layers else None
    P = np.array([np.array(o.matrix_world @ v.co) * K - TW for v in m.vertices])
    chave, W, F = {}, [], []
    for t in m.loop_triangles:
        q = []
        for lp in t.loops:
            u = uv[lp].uv if uv else (0., 0.)
            k = (m.loops[lp].vertex_index, round(u[0], 6), round(1 - u[1], 6))
            if k not in chave:
                chave[k] = len(W)
                W.append(k)
            q.append(chave[k])
        F.append((*q, t.material_index))
    tx = []
    for mt in m.materials:
        for x in (mt.node_tree.nodes if mt and mt.node_tree and c.get("embutidas") else []):
            g = x.image if x.type == "TEX_IMAGE" else None
            if g and g.packed_file:                    # imagem dentro do arquivo: vai para uma pasta temporária
                nome = os.path.basename((g.filepath or g.name).replace("\\", "/"))
                nome += "" if os.path.splitext(nome)[1] else ".jpg" if g.packed_file.data[:2] == b"\xff\xd8" else ".png"
                os.makedirs(c["embutidas"], exist_ok=True)
                with open(os.path.join(c["embutidas"], nome), "wb") as fh:
                    fh.write(g.packed_file.data)
                g.filepath_raw = nome
                d["embutidas"] = c["embutidas"]
        im = [x.image.filepath for x in (mt.node_tree.nodes if mt and mt.node_tree else []) if x.type == "TEX_IMAGE" and x.image]
        tx.append([mt and mt.name, [os.path.basename(x.replace("\\", "/")) for x in im]])
    gn = [g.name for g in o.vertex_groups]
    d["malhas" if uv else "sem_uv"].append(dict(n=o.name, P=P, W=W, F=F, tx=tx, pb=o.parent_bone if o.parent_type == "BONE" else "",
                            org=np.array(o.matrix_world.translation) * K - TW,
                            w=[[(gn[g.group], g.weight) for g in v.groups if g.weight > 0] for v in m.vertices]))
if not arm:
    c["poses"] = "nada"
else:
    arm.data.pose_position = "POSE"
sc = bpy.context.scene
nomes = [b.name for b in ossos]
if c.get("poses", "nada") != "nada":
    MW = arm.matrix_world.copy()
    for o in list(bpy.data.objects):
        if o.type == "MESH":
            bpy.data.objects.remove(o)
    for a in list(bpy.data.actions):
        if c["poses"] == "amostra" and c.get("filtro") and not a.name.split("|")[-1].upper().startswith(tuple(c["filtro"])):
            continue
        arm.animation_data_create()
        arm.animation_data.action = a
        if a.slots and arm.animation_data.action_slot is None:
            arm.animation_data.action_slot = a.slots[0]
        s, e = [int(round(x)) for x in a.frame_range]
        L = []
        for x in (range(s, e + 1) if c["poses"] == "tudo" else sorted({s, (s + e) // 2, s + (e - s) // 4})):
            sc.frame_set(x)
            if c["poses"] == "tudo":
                L.append([mundo(arm.matrix_world @ b.matrix) for b in arm.pose.bones])
                continue
            M, o = {}, []       # sem a escala: arma escondida tem escala 0 na animação
            for b in arm.pose.bones:
                l_, r_, _ = b.matrix_basis.decompose()
                rb = b.bone.matrix_local if not b.parent else b.parent.bone.matrix_local.inverted() @ b.bone.matrix_local
                M[b.name] = (M[b.parent.name] if b.parent else Matrix()) @ rb @ (Matrix.Translation(l_) @ r_.to_matrix().to_4x4())
                o.append(mundo(MW @ M[b.name]))
            L.append(o)
        d["poses" if c["poses"] == "tudo" else "amostras"][a.name.split("|")[-1]] = np.array(L, np.float32)
    if [b.name for b in arm.pose.bones] != nomes:
        raise SystemExit("Error: ordem dos ossos mudou")
d["fps"] = sc.render.fps / sc.render.fps_base
pickle.dump(d, open(sai, "wb"))
