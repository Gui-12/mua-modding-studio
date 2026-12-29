"""KF e NIF do Freedom Force: arquivos pequenos montados aqui, nas duas versões do formato, até virarem animação do MUA."""
import os
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

from conversor import animacoes as an, dependencias as dep, leitor_kf as kf  # noqa: E402
from conversor.modelo import ErroConversao  # noqa: E402

I3 = np.eye(3)
CIMA = np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0.]])             # osso com X para cima, como no Biped (Y = frente do arquivo)
BAIXO = np.diag([-1., 1, -1])
# nome, pai, T local, R local
OSSOS = [("Scene Root", None, (0, 0, 0), I3), ("Bip01", 0, (0, 0, 19), I3), ("Bip01 Pelvis", 1, (0, 0, 0), CIMA), ("Bip01 Spine", 2, (2, 0, 0), I3),
         ("Bip01 Spine1", 3, (4, 0, 0), I3), ("Bip01 Neck", 4, (4, 0, 0), I3), ("Bip01 Head", 5, (2, 0, 0), I3),
         ("escondido", 6, (0, 0, 0), I3), ("Bip01 L Thigh", 2, (0, 2, 0), BAIXO), ("Bip01 L Calf", 8, (8, 0, 0), I3), ("Bip01 L Foot", 9, (9, 0, 0), I3),
         ("Bip01 R Thigh", 2, (0, -2, 0), BAIXO), ("Bip01 R Calf", 11, (8, 0, 0), I3), ("Bip01 R Foot", 12, (9, 0, 0), I3)]


def txt(s):
    return struct.pack("<I", len(s)) + s.encode("latin1")


def nif(novo, escala_na_rotacao=False):
    b = []
    for i, (n, _, T, R) in enumerate(OSSOS):
        f = [j for j, o in enumerate(OSSOS) if o[1] == i]
        k = 1.03 if escala_na_rotacao and n == "Bip01" else 1
        d = txt(n) + (struct.pack("<Ii", 0, -1) if novo else struct.pack("<ii", -1, -1)) + struct.pack("<H3f9ff", 14, *T, *(np.array(R) * k).ravel(),
                                                                                                   0. if n == "escondido" else 1.)
        d += (b"" if novo else bytes(12)) + struct.pack("<I", 0) + (struct.pack("<i", -1) if novo else bytes(4))
        b.append(d + struct.pack("<I%di" % len(f), len(f), *f) + struct.pack("<I", 0))
    if novo:
        return (b"Gamebryo File Format, Version 10.1.0.0\n" + struct.pack("<IIIH", kf.FF2, 0, len(b), 1) + txt("NiNode") + bytes(2 * len(b)) + bytes(4)
                + b"".join(bytes(4) + x for x in b) + struct.pack("<II", 1, 0))
    return b"NetImmerse File Format, Version 4.0.0.2\n" + struct.pack("<II", kf.FF1, len(b)) + b"".join(txt("NiNode") + x for x in b) + struct.pack("<II", 1, 0)


def dado(giro=None, pos=None):
    d = b""
    for a in (giro, pos):
        d += struct.pack("<I", len(a)) + struct.pack("<I", 1) + np.array(a, "<f4").tobytes() if a else struct.pack("<I", 0)
    return d + struct.pack("<I", 0)


def arquivo_kf(novo, seqs):
    """seqs = {nome: ({osso: dado}, [(t, marca)], duração)}"""
    B = []

    def add(t, d):
        B.append([t, d])
        return len(B) - 1
    raiz = []
    for n, (tr, tx, dur) in seqs.items():
        r = add("NiControllerSequence" if novo else "NiSequenceStreamHelper", b"")
        raiz.append(r)
        ch = struct.pack("<I", len(tx)) + b"".join(struct.pack("<f", t) + txt(x) for t, x in tx)
        nomes = list(tr)
        k = len(nomes)
        t0 = len(B)
        add("NiTextKeyExtraData", (txt("") if novo else struct.pack("<iI", t0 + 1, 0)) + ch)
        if not novo:
            for j, o in enumerate(nomes):
                add("NiStringExtraData", struct.pack("<iI", t0 + 2 + j if j + 1 < k else -1, 0) + txt(o))
        c0 = len(B)
        for j, o in enumerate(nomes):
            add("NiKeyframeController", struct.pack("<iHffffii", c0 + 2 * j + 2 if j + 1 < k and not novo else -1, 8, 1, 0, 0, dur, -1, c0 + 2 * j + 1))
            add("NiKeyframeData", tr[o])
        B[r][1] = (txt(n) + txt("") + struct.pack("<iI", t0, k) + b"".join(txt(o) + struct.pack("<i", c0 + 2 * j) for j, o in enumerate(nomes))) if novo \
            else txt(n) + struct.pack("<ii", t0, c0)
    fim = struct.pack("<I%dI" % len(raiz), len(raiz), *raiz)
    if novo:
        ts = sorted({t for t, _ in B})
        return (b"Gamebryo File Format, Version 10.1.0.0\n" + struct.pack("<IIIH", kf.FF2, 0, len(B), len(ts)) + b"".join(map(txt, ts))
                + b"".join(struct.pack("<H", ts.index(t)) for t, _ in B) + bytes(4) + b"".join(bytes(4) + d for _, d in B) + fim)
    return b"NetImmerse File Format, Version 4.0.0.2\n" + struct.pack("<II", kf.FF1, len(B)) + b"".join(txt(t) + d for t, d in B) + fim


def exemplo():
    r2 = 2 ** -.5
    raiz = dado(pos=[(0, 0, 0, 19), (1, 0, 0, 21)])
    vira = dado(giro=[(0, 1, 0, 0, 0), (1, -r2, 0, 0, -r2)])          # 90 graus em Z, com o sinal trocado de propósito
    par = dado(pos=[(0, 0, 0, 19)])
    return {"idle": ({"Bip01": par}, [(0, "start"), (1, "end")], 1.), "melee": ({"Bip01": raiz, "Bip01 Spine": vira}, [(0, "start"), (.5, "contact")], 1.),
            "ranged": ({"Bip01": par}, [(.75, "leave_hand")], 1.), "melee_2-kick": ({"Bip01": par}, [], 1.)}


class LeitorKF(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = t.name

    def grava(self, novo, sub="", **kw):
        p = os.path.join(self.d, "Heroi " + str(novo))
        os.makedirs(os.path.join(p, sub), exist_ok=True)
        with open(os.path.join(p, "keyframes.kf"), "wb") as f:
            f.write(arquivo_kf(novo, exemplo()))
        with open(os.path.join(p, sub, "character.nif"), "wb") as f:
            f.write(nif(novo, **kw))
        return os.path.join(p, "keyframes.kf")

    def test_as_duas_versoes_dao_o_mesmo(self):
        a, b = kf.ler(self.grava(False)), kf.ler(self.grava(True))
        self.assertEqual(a["ossos"], b["ossos"])
        self.assertEqual(set(a["poses"]), {"idle", "melee", "ranged", "melee_2_kick"})
        for k in a["poses"]:
            np.testing.assert_allclose(a["poses"][k], b["poses"][k], atol=1e-6)
        ix = {n: i for i, n in enumerate(a["ossos"])}
        p = a["poses"]["melee"]
        self.assertEqual(len(p), 31)
        np.testing.assert_allclose(p[15, ix["Bip01"], :3, 3], [0, 0, 20], atol=1e-5)
        q = p[0, ix["Bip01 Spine"], :3, :3].T @ p[15, ix["Bip01 Spine"], :3, :3]
        self.assertAlmostEqual(np.degrees(np.arccos((np.trace(q) - 1) / 2)), 45, places=2)    # metade dos 90, pelo caminho curto
        np.testing.assert_allclose(a["rep"][ix["Bip01 L Foot"]][:3, 3], [2, 0, 2], atol=1e-5)
        self.assertEqual(a["marcas"]["ranged"], [(.75, "leave_hand")])

    def test_escala_dentro_da_rotacao(self):
        a, b = kf.ler(self.grava(False)), kf.ler(self.grava(False, escala_na_rotacao=True))
        np.testing.assert_allclose(a["rep"], b["rep"], atol=1e-5)

    def test_acha_o_par(self):
        k = self.grava(True, os.path.join("skins", "Outra"))
        n = os.path.join(os.path.dirname(k), "skins", "Outra", "character.nif")
        self.assertEqual(kf.achar_par(k), (k, n))
        self.assertEqual(kf.achar_par(n), (k, n))
        os.remove(n)
        with self.assertRaisesRegex(ErroConversao, "character.nif"):
            kf.achar_par(k)

    def test_arquivo_estragado_avisa(self):
        for novo in (False, True):
            k = self.grava(novo)
            with open(k, "rb") as f:
                d = f.read()
            for x in (d[:len(d) // 2], d + b"\0", b"", b"qualquer coisa\n" + bytes(80)):
                with open(k, "wb") as f:
                    f.write(x)
                with self.assertRaises(ErroConversao):
                    kf.KF(k)

    def test_giro_por_eixos(self):
        g = [(1, np.array([[0, np.pi / 2]])), None, (1, np.array([[0, np.pi / 2]]))]      # X e depois Z
        np.testing.assert_allclose(kf._eixos(g, np.zeros(1))[0] @ [0, 1, 0], [0, 0, 1], atol=1e-9)
        np.testing.assert_allclose(kf._eixos(g, np.zeros(1))[0] @ [1, 0, 0], [0, 1, 0], atol=1e-9)

    def test_vira_animacao_do_mua(self):
        if not dep.achar_addon():
            self.skipTest("sem o addon mua_igb")
        c = an.Clipes(self.grava(True), "freedom")
        self.assertEqual(c.nome, "Heroi_True")
        S = c.sugestao()
        self.assertEqual((S["idle"], S["attack_light1"], S["power_1"], S["power_2"]), (["idle"], ["melee"], ["ranged"], ["melee_2_kick"]))
        self.assertEqual(c.acerto("attack_light1", ["melee"]), [(36, "golpe")])
        self.assertEqual(c.acerto("power_1", ["ranged"]), [(75, "solta")])
        self.assertEqual(c.acerto("power_1", ["idle", "ranged"]), [(88, "solta")])
        q, dur, _ = c._montar("attack_light1", ["melee"])
        i = int(round(.36 * (len(q["pos"]) - 1)))
        alvo = (c.C["melee"]["pos"][15, 2])                                                # o quadro do "contact" cai em 36%
        self.assertLess(abs(q["pos"][i, 2] - alvo), .4)
        np.testing.assert_allclose(np.linalg.norm(q["Q"], axis=-1), 1, atol=1e-6)

    def test_a_pessoa_escolhe_o_que_repete(self):
        from selfcheck import base
        if not base.GAME_ROOT or not dep.achar_addon():
            self.skipTest("sem a pasta do jogo")
        import types

        import anims
        from galeria import igb
        t = anims.AnimTools(types.SimpleNamespace(root=base.GAME_ROOT))
        if not t.bin:
            self.skipTest("sem as ferramentas de animação")
        c = an.Clipes(self.grava(True), "freedom")
        r = an.converter(c, [("power_1", ["ranged"], True), ("power_2", ["ranged"]), ("idle", ["idle"], False)], os.path.join(self.d, "s"), t, "junto")
        self.assertEqual(r["erros"], [])

        def modos(arq):                         # 0 = repete, 1 = toca uma vez
            with open(arq, "rb") as f:
                rd = igb.Reader(f.read())
            out = {}
            for a in rd.of_type("igAnimation"):
                for lst in (x for x in rd.refs(a) if x.type.name == "igAnimationTrackList"):
                    for tr in rd.list_(lst):
                        for x in rd.refs(tr):
                            if x.type.name == "igTransformSequence1_5":
                                out.setdefault(rd.node_name(a), set()).add(rd.f(x, 8))
                            elif x.type.name == "igEnbayaTransformSource":
                                out.setdefault(rd.node_name(a), set()).update(rd.f(e, 5) for e in rd.refs(x) if e.type.name == "igEnbayaAnimationSource")
            return out
        self.assertEqual({k: v for k, v in modos(r["conjunto"]).items() if k in ("power_1", "power_2", "idle")}, {"power_1": {0}, "power_2": {1}, "idle": {1}})
        self.assertEqual([modos(f)[k] for f, k in zip(r["soltas"], ("power_1", "power_2", "idle"))], [{0}, {1}, {1}])


if __name__ == "__main__":
    unittest.main()
