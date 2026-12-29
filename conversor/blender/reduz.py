"""Roda DENTRO do Blender: reduz triângulos por peça (Decimate), mantendo pesos e UV.
entrada: {P, W (vértices x juntas), pi, uv, F, fm, taxa: [fração por peça], capa} -> os mesmos campos reduzidos"""
import pickle
import sys

import bpy
import numpy as np

ent, sai = sys.argv[sys.argv.index("--") + 1:]
r = pickle.load(open(ent, "rb"))
P, W, pi, uv, F, fm = r["P"], r["W"], r["pi"], r["uv"], r["F"], r["fm"]
W = np.c_[W, r["capa"][:, None]]     # a capa vai junto como um grupo a mais
oP, oW, opi, ouv, oF, ofm = [], [], [], [], [], []
for k, taxa in enumerate(r["taxa"]):
    fs = F[fm == k]
    if not len(fs):
        continue
    if taxa is None:                 # peça desligada
        continue
    ix, vs, src, tris, us, vis = {}, [], [], [], [], set()
    for f in fs:
        t = []
        for i in f:
            c = tuple(np.round(P[pi[i]], 4))
            if c not in ix:
                ix[c] = len(vs)
                vs.append(P[pi[i]].tolist())
                src.append(pi[i])
            t.append(ix[c])
        if len(set(t)) < 3 or frozenset(t) in vis:
            continue
        vis.add(frozenset(t))
        tris.append(t)
        us += [uv[i] for i in f]
    if not tris:
        continue
    m = bpy.data.meshes.new("m")
    m.from_pydata(vs, [], tris)
    u = m.uv_layers.new(name="u")
    for q, x in enumerate(us):
        u.data[q].uv = x
    o = bpy.data.objects.new("o", m)
    bpy.context.scene.collection.objects.link(o)
    usados = np.where(W[src].any(0))[0]
    gr = {int(g): o.vertex_groups.new(name=str(g)) for g in usados}
    for q, p in enumerate(src):
        for g in np.nonzero(W[p])[0]:
            gr[int(g)].add([q], float(W[p, g]), "ADD")
    if taxa < 1:
        d = o.modifiers.new("d", "DECIMATE")
        d.ratio = taxa
        d.use_collapse_triangulate = True
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m2 = e.to_mesh()
    m2.calc_loop_triangles()
    ud = m2.uv_layers[0].data
    n0, chave = len(oP), {}
    for v in m2.vertices:
        w = np.zeros(W.shape[1])
        for g in v.groups:
            w[int(o.vertex_groups[g.group].name)] = g.weight
        oP.append(tuple(v.co))
        oW.append(w)
    for t in m2.loop_triangles:
        q = []
        for lp in t.loops:
            z = ud[lp].uv
            c = (n0 + m2.loops[lp].vertex_index, round(z.x, 5), round(z.y, 5))
            if c not in chave:
                chave[c] = len(opi)
                opi.append(c[0])
                ouv.append(c[1:])
            q.append(chave[c])
        oF.append(q)
        ofm.append(k)
    e.to_mesh_clear()
    bpy.data.objects.remove(o)
oW = np.array(oW)
pickle.dump(dict(P=np.array(oP), W=oW[:, :-1], capa=np.clip(oW[:, -1], 0, 1), pi=np.array(opi), uv=np.array(ouv), F=np.array(oF), fm=np.array(ofm)), open(sai, "wb"))
