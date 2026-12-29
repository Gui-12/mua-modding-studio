"""Conversor: moldes de fábrica, regras das animações e ajuste de pesos (só os pesos mudam no arquivo) e seleção de vértices."""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base, uismoke  # noqa: E402

try:
    import numpy as np
except ImportError:
    np = None


def _aba(root, nome):
    from conversor import open_conversor
    from selfcheck.hosts import make_host
    return open_conversor(make_host(root), aba=nome)


def modelo(root): return _aba(root, "modelo")  # noqa: E704
def animacoes(root): return _aba(root, "animacoes")  # noqa: E704
def pesos(root): return _aba(root, "pesos")  # noqa: E704
def boltons(root): return _aba(root, "boltons")  # noqa: E704
def moldes(root): return _aba(root, "moldes")  # noqa: E704


TODAS = ",".join(f"selfcheck.test_conversor:{a}" for a in ("modelo", "animacoes", "pesos", "boltons", "moldes"))


@unittest.skipIf(np is None, "sem numpy")
class Nucleo(unittest.TestCase):
    def test_moldes_de_fabrica_tem_as_juntas(self):
        from conversor import moldes as md
        L = md.de_fabrica()
        self.assertEqual({m.tipo for m in L}, {"M", "F", "G"})
        for m in L:
            self.assertFalse(set(md.JUNTAS_MIN) - {o[0] for o in m.ossos}, m.nome)
        for t, i in md.PADRAO.items():
            self.assertEqual(next(m.tipo for m in L if m.id == i), t)

    def test_o_que_repete(self):
        from conversor.animacoes import repete
        for n in ("idle", "menu_idle", "run", "run_sprint", "walk", "stun", "bored_loop_1"):
            self.assertTrue(repete(n), n)
        for n in ("attack_light1", "power_1", "death_gen", "menu_action", "pain_high"):
            self.assertFalse(repete(n), n)

    def test_pe_apoiado_nao_escorrega(self):
        from conversor import pes
        q = np.random.default_rng(1).normal(size=(5, 4))
        q /= np.linalg.norm(q, axis=1, keepdims=True)
        self.assertLess((1 - np.abs((pes.r2q(pes.q2r(q)) * q).sum(1))).max(), 1e-9)
        NM = ["Bip01", "Bip01 Pelvis", "Bip01 Spine"] + [f"Bip01 {s} {b}" for s in "LR" for b in ("Thigh", "Calf", "Foot")]
        PA = {"Bip01": "", "Bip01 Pelvis": "Bip01", "Bip01 Spine": "Bip01 Pelvis"}
        PA.update({f"Bip01 {s} {b}": a.format(s) for s in "LR" for b, a in (("Thigh", "Bip01 Spine"), ("Calf", "Bip01 {} Thigh"), ("Foot", "Bip01 {} Calf"))})
        t = np.linspace(0, 2 * np.pi, 41)

        def giro(a):                                     # em volta do eixo lateral do osso
            return np.stack([0 * t, 0 * t, np.sin(a / 2), np.cos(a / 2)], 1)
        Q = np.tile([0, 0, 0, 1.], (41, len(NM), 1))
        Q[:, 0] = pes.r2q(np.array([[[0, 1, 0], [0, 0, 1.], [1, 0, 0]]]))      # osso x para cima, corpo de pé
        for s in "LR":
            Q[:, NM.index(f"Bip01 {s} Thigh")] = giro(np.pi - .3 + .05 * np.sin(t))
            Q[:, NM.index(f"Bip01 {s} Calf")] = giro(.6 + 0 * t)

        def ponta(Q, p):
            W, P, r = {}, {}, {}
            for i, b in enumerate(NM):
                R, a = pes.q2r(Q[:, i]), PA[b]
                W[b] = W[a] @ R if a else R
                P[b] = P[a] + np.einsum("nij,j->ni", W[a], np.array(pes.SKIN[b], float)) if a else p
            for s in "LR":
                r[s] = P[f"Bip01 {s} Foot"] + np.einsum("nij,j->ni", W[f"Bip01 {s} Foot"], np.array(pes.SKIN[f"Bip01 {s} Toe0"], float))
            return r
        z = ponta(Q, np.zeros((41, 3)))
        pos = np.tile([0, 0, -min(v[:, 2].min() for v in z.values())], (41, 1))
        self.assertGreater(pos[0, 2], 25)
        antes = ponta(Q, pos)
        Q2, p2, preso = pes.prende(Q, pos, {s: np.zeros(41) for s in "LR"}, NM, PA, 20, True)
        depois = ponta(Q2, p2)
        self.assertGreater(preso, .9)
        for s in "LR":
            self.assertGreater(np.ptp(antes[s], 0).max(), .5)
            self.assertLess(np.ptp(depois[s], 0).max(), .02)
            self.assertAlmostEqual(depois[s][:, 2].mean(), pes.PONTA, places=1)
        Q3, p3, preso = pes.prende(Q, pos, {s: np.full(41, 9.) for s in "LR"}, NM, PA, 20, True)      # no ar: não mexe
        self.assertEqual(preso, 0)
        self.assertTrue(np.array_equal(Q3, Q) and np.array_equal(p3, pos))

    def test_exemplos_usam_perfis_e_moldes_que_existem(self):
        from conversor import core, moldes as md
        for x in core.exemplos(todos=True):
            self.assertIn(x["perfil"], core.POR_ID, x["nome"])
            self.assertIn(x["molde"], {m.id for m in md.de_fabrica()}, x["nome"])

    def test_pesos_mudam_e_o_resto_fica_igual(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")
        from conversor.pesos import Skin
        from galeria import igb
        f = os.path.join(base.GAME_ROOT, "actors", "18701.igb")
        if not os.path.isfile(f):
            self.skipTest("sem a skin de teste")
        with open(f, "rb") as fh:
            d = fh.read()
        s = Skin(d)
        self.assertEqual(s.salvar(), d)
        alto = s.P[:, 2] > np.percentile(s.P[:, 2], 90)
        self.assertGreater(s.passar(None, "Bip01 Spine2", alto, .5), 0)
        self.assertLess(abs(s.W[s.editavel].sum(1) - 1).max(), 1e-6)
        self.assertLessEqual((s.W[s.editavel] > 0).sum(1).max(), 4)
        n = s.salvar()
        self.assertNotEqual(n, d)
        for a, b in zip(igb.load_model(d).meshes, igb.load_model(n).meshes):
            self.assertTrue(np.array_equal(a.pos, b.pos) and np.array_equal(a.uv, b.uv) and np.array_equal(a.tris, b.tris))
        self.assertTrue(s.desfazer())
        self.assertEqual(s.salvar(), d)


def _skin(caso, numero="18701"):
    if not base.GAME_ROOT:
        caso.skipTest("sem a pasta do jogo")
    f = os.path.join(base.GAME_ROOT, "actors", numero + ".igb")
    if not os.path.isfile(f):
        caso.skipTest("sem a skin de teste")
    return f


@unittest.skipIf(np is None, "sem numpy")
class DedosMff(unittest.TestCase):
    """Os três tipos de mão do Marvel Future Fight, com um esqueleto de mentira."""
    @staticmethod
    def rz(g):
        c, s = np.cos(np.radians(g)), np.sin(np.radians(g))
        return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]])

    def clipes(self, tipo, dobras, pulso=0.0):
        import json
        from conversor import animacoes as an
        from conversor import dependencias as dep
        with open(os.path.join(dep.HERE, "moldes", "animacao.json"), encoding="utf-8") as f:
            O = [o for o in json.load(f)["ossos"] if "Finger" not in o["n"]]
        nomes, pai = [o["n"].replace("Bip01", "Bip001") for o in O], [(o["pai"] or "").replace("Bip01", "Bip001") or None for o in O]
        W = [np.vstack([np.c_[an.Z.T @ np.array(o["rot"]), an.Z.T @ np.array(o["pos"])], [0, 0, 0, 1]]) for o in O]
        for s in "LR":
            f = dict(um=["Finger0", "Finger1"], dois=["Finger0", "Finger01", "Finger1", "Finger11"], ori=[])[tipo]
            f = [(f"Bip001 {s} {x}", f"Bip001 {s} " + dict(Finger01="Finger0", Finger11="Finger1").get(x, "Hand")) for x in f]
            f += [(f"Bone_{s}_Finger_ori", f"Bip001 {s} Hand"), (f"Bone_{s}_Finger_ori02", f"Bip001 {s} Hand")] if tipo == "ori" else []
            for n, a in f:
                m = np.array(W[nomes.index(a)])
                m[:3, 3] += m[:3, :3] @ [2, 0, 3. if n.endswith("02") or n.endswith("Finger0") else 0]
                nomes.append(n), pai.append(a), W.append(m)
        rep, P = np.array(W), []
        for z in dobras:
            p = np.array(W)
            for i, n in enumerate(nomes):
                if n.endswith(("Finger1", "Finger_ori")):
                    p[i, :3, :3] = rep[i, :3, :3] @ self.rz(z)
                elif n.endswith("Finger11"):
                    p[i, :3, :3] = rep[i, :3, :3] @ self.rz(z)
                elif n.endswith("Hand") and pulso:
                    p[i, :3, :3] = rep[i, :3, :3] @ self.rz(pulso * (.3 < len(P) / len(dobras) < .7))
            P.append(p)
        return an.Clipes("hero_teste01.fbx", "mff", dict(ossos=nomes, pai=pai, rep=rep, fps=30.0, poses={"x|hero_teste@wait": np.array(P)}))

    @staticmethod
    def dobra(c, junta, s="L"):
        q = c.C["wait"]["Q"][:, c.NM.index(f"Bip01 {s} {junta}")]
        return (-np.degrees(2 * np.arctan2(q[:, 2], q[:, 3])) + 90) % 360 - 90

    def test_um_osso_so_fecha_em_duas_juntas(self):
        c = self.clipes("um", np.linspace(0, 200, 30))
        self.assertEqual(c.tipo, "um")
        for s in "LR":
            a, b = self.dobra(c, "Finger1", s), self.dobra(c, "Finger11", s)
            self.assertLess(a.max(), 95)             # antes ia a 200: dedos virados para trás
            self.assertGreater(a[-1], 75)
            self.assertGreater(b[-1], 90)
            self.assertLess(a[0], 0)                 # e continua abrindo

    def test_duas_juntas_ficam_no_limite_do_jogo(self):
        c = self.clipes("dois", np.linspace(-60, 160, 40))
        self.assertEqual(c.tipo, "dois")
        a, b = self.dobra(c, "Finger1"), self.dobra(c, "Finger11")
        self.assertGreaterEqual(a.min(), -20.1)
        self.assertLessEqual(a.max(), 92.1)
        self.assertGreaterEqual(b.min(), -5.1)
        self.assertLessEqual(b.max(), 123.1)
        x = self.dobra(self.clipes("dois", np.full(10, 40.0)), "Finger1")
        self.assertTrue(np.allclose(x, 40, atol=.5))     # dentro do limite não muda

    def test_dedo_sem_nome_de_biped(self):
        c = self.clipes("ori", np.r_[np.zeros(10), np.full(20, 140.0)])
        self.assertEqual(c.tipo, "ori")
        a = self.dobra(c, "Finger1")
        self.assertLess(a[0], 0)
        self.assertGreater(a[-1], 75)

    def test_mao_recolhida_no_canhao_fica_reta(self):
        c = self.clipes("dois", np.full(60, 10.0), pulso=170)
        q = c.C["wait"]["Q"][:, c.NM.index("Bip01 L Hand")]
        self.assertLess(np.degrees(np.arccos(np.clip(1 - 2 * (q[:, 1] ** 2 + q[:, 2] ** 2), -1, 1))).max(), 100)
        self.assertGreater(self.dobra(c, "Finger1")[30], 75)

    def test_nomes_e_perfil(self):
        from conversor import core, mff
        p = np.zeros((9, 1, 4, 4))
        self.assertEqual(list(mff.nomes({"a|hero_x@skill07-01": p, "a|x@skill07-01_cam": p, "a|x@succ_cam": p})), ["skill07_01", "skill07_01_cam", "succ_cam"])
        self.assertEqual(core.perfil_provavel("D:/x/hero_punisher01_S01.fbx"), "mff")
        self.assertEqual(core.perfil_provavel("D:/x/DC Unchained/batman.fbx"), "unchained")
        self.assertIn("mff", [x.id for x in core.COM_ANIMACAO])
        self.assertEqual(self.clipes("um", np.zeros(9)).sugestao()["idle"], ["wait"])


class PecasNaPrevia(unittest.TestCase):
    """A lista de peças manda na prévia: desligada some, escolhida fica destacada."""
    @staticmethod
    def dois_cubos():
        from conversor.modelo import Modelo, Peca
        m = Modelo("teste", "teste.fbx")
        q = np.array([[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1.]])
        m.P, m.pi, m.uv = np.vstack([q, q + [2, 0, 0]]), np.arange(8), np.zeros((8, 2))
        m.F, m.fm = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]]), np.array([0, 0, 1, 1])
        m.pecas = [Peca("Corpo"), Peca("Arma: faca", papel="segment", segment="faca")]
        m.juntas, m.J = ["HIPS"], np.zeros((1, 3))
        m.W = np.ones((8, 1))
        return m.fechar()

    def test_previa(self):
        from conversor.previa import Previa
        m = self.dois_cubos()
        p = Previa(m)
        c0 = p.enquadre()
        self.assertEqual(p.atualiza(), set())
        m.pecas[1].usar = False
        self.assertEqual(p.atualiza({0}), {"peca1"})
        self.assertIsNotNone(p.partes[0].tex)        # destacada, mesmo sem textura
        self.assertIsNone(p.partes[1].tex)
        np.testing.assert_array_equal(c0[0], p.enquadre()[0])

    def test_arma_sem_peso_acha_o_osso_dela(self):
        from conversor import mff
        rep = np.tile(np.eye(4), (5, 1, 1))
        rep[:, :3, 3] = [[0, 0, 90], [60, 0, 140], [-60, 0, 140], [70, 0, 120], [-70, 0, 120]]
        d = dict(ossos=["Bip001 Pelvis", "Bip001 L Hand", "Bip001 R Hand", "Bone_weapon02", "Bone_weapon01"],
                 pai=[None, "Bip001 Pelvis", "Bip001 Pelvis", "Bip001 L Hand", "Bip001 R Hand"], rep=rep,
                 amostras={"a|hero_x@wait": np.zeros((3, 5, 4, 4))},
                 malhas=[dict(n="corpo", P=np.array([[0, 0, 0], [0, 0, 170.]]), w=[[("Bip001 Pelvis", 1.0)]] * 2),
                         dict(n="Pistola A", P=np.zeros((3, 3)), w=[[], [], []], org=np.array([-71, 0, 118.])),
                         dict(n="Longe", P=np.zeros((3, 3)), w=[[], [], []], org=np.array([0, 300, 0.]))])
        r = mff.preparar_modelo(d)
        self.assertEqual(r["malhas"][1]["w"][0], [("Bone_weapon01", 1.0)])
        self.assertEqual(r["malhas"][2]["w"][0], [])         # nada perto: não inventa
        self.assertEqual(r["nomes_arma"], {"Bone_weapon01": "pistola_a"})
        self.assertIn("idle002", r["amostras"])
        self.assertEqual(d["malhas"][1]["w"][0], [])         # não mexe no que recebeu


class Selecao(unittest.TestCase):
    def test_regioes(self):
        from conversor import selecao as L
        x, y = np.array([5., 50, 95]), np.array([5., 50, 5])
        self.assertEqual(L.retangulo(x, y, (60, 60), (0, 0)).tolist(), [True, True, False])
        self.assertEqual(L.circulo(x, y, (50, 50), 10).tolist(), [False, True, False])
        # laço em "U": o ponto do meio fica no vão, de fora
        self.assertEqual(L.laco(x, y, [(0, 0), (20, 0), (20, 80), (80, 80), (80, 0), (99, 0), (99, 99), (0, 99)]).tolist(), [True, False, True])

    def test_na_frente_ignora_o_que_esta_coberto(self):
        from conversor import selecao as L

        class Cam:
            @staticmethod
            def project(p):
                return p[:, 0], p[:, 1], p[:, 2]
        P = np.array([[0, 0, 5], [90, 0, 5], [0, 90, 5], [20, 20, 0], [80, 80, 0], [20, 20, 9]], float)
        self.assertEqual(L.na_frente(Cam, P, np.array([[0, 1, 2]]), 100, 100, .1).tolist(), [True, True, True, False, True, True])

    def test_vizinhanca_e_valor_exato(self):
        from conversor import selecao as L
        from conversor.pesos import Skin
        with open(_skin(self), "rb") as fh:
            s = Skin(fh.read())
        m = L._pontos(s, L._nos(s, (s.P[:, 2] > np.percentile(s.P[:, 2], 80)) & s.editavel))
        c = L.crescer(s, m)
        self.assertTrue((c | m == c).all() and c.sum() > m.sum())
        self.assertTrue((L.encolher(s, m) & ~m).sum() == 0)
        e = L.elemento(s, m, L.elementos(s))
        self.assertTrue(np.array_equal(L.crescer(s, e), e), "peça inteira não tem vizinho de fora")
        f = L.suave(s, m, 4)
        self.assertTrue((f[m] == 1).all() and ((f > 0) & (f < 1)).any())
        o = "Bip01 Spine2"
        for v in (.3, .05, 0, 1, .4):        # o osso escolhido fica com o valor pedido mesmo com 4 ossos no ponto
            s.definir(o, v, m)
            np.testing.assert_allclose(s.peso(o)[m], v, atol=1e-9)
            self.assertLess(abs(s.W[s.editavel].sum(1) - 1).max(), 1e-6)
            self.assertLessEqual((s.W[s.editavel] > 0).sum(1).max(), 4)
        antes = s.W.copy()
        s.comecar()
        for k in (.1, .2, .3):               # a pincelada não acumula a cada movimento e desfaz de uma vez
            s.pincelar(lambda: s.somar(o, k, m))
        self.assertTrue(s.terminar())
        np.testing.assert_allclose(s.peso(o)[m], .7, atol=1e-9)
        self.assertTrue(s.desfazer())
        np.testing.assert_array_equal(s.W, antes)
        self.assertEqual(len(Skin(s.salvar()).W), len(s.W))   # grava e relê


@unittest.skipIf(np is None, "sem numpy")
class Boltons(unittest.TestCase):
    def test_soltar_poe_em_pe_olhando_para_x(self):
        from conversor import bolton as B
        M = B.OSSO_PARA_MUNDO
        np.testing.assert_allclose(B.aplicar([[1, 0, 0], [0, 1, 0]], M), [[0, 0, 1], [1, 0, 0]])   # cima e frente do osso
        self.assertAlmostEqual(float(np.linalg.det(M[:3, :3])), 1.0)

    def test_encaixe_acha_lugar_giro_e_tamanho(self):
        from conversor import bolton as B
        from galeria.mannequin import adjust_matrix
        P = np.array([[0, 0, 0], [2, 0, 0], [0, 1, 0], [0, 0, 20], [2.5, .4, 5], [-1, .2, 4]], float)
        F = np.array([[0, 2, 1], [0, 1, 4], [1, 3, 4], [1, 2, 3], [0, 5, 2], [0, 3, 5], [2, 3, 5]])
        Q = B.aplicar(P, adjust_matrix([5, -3, 10, 30, -70, 115, 2.5]))
        np.testing.assert_allclose(B.aplicar(Q, B.encaixar(P, F, Q, F)), P, atol=.6)

    def test_raiz_com_lixo_nao_leva_o_boneco_para_longe(self):
        from galeria import anim, igb
        with open(_skin(self, "0101"), "rb") as f:
            s = anim.Skeleton.from_reader(igb.Reader(f.read()))
        self.assertLess(np.abs(s.trans).max(), 1e4)

    def test_osso_sugerido(self):
        from conversor.ui_bolton import osso_provavel
        self.assertEqual([osso_provavel(n, c) for n, c in (("gl_sword_r", False), ("knife_l", False), ("Gl_jet", False), ("b_Doomsday", True))],
                         ["R Hand", "L Hand", "Spine2", "Spine2"])

    def test_mover_e_criar_num_arquivo_do_jogo(self):
        import glob
        from conversor import bolton as B, dependencias as dep
        from galeria.mannequin import adjust_matrix
        raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        fs = [f for f in sorted(glob.glob(os.path.join(glob.escape(raiz), "models", "bolton", "*sword*.igb"))) if os.path.getsize(f) < 400000]
        if not fs or not dep.achar_addon():
            self.skipTest("sem bolton do jogo ou sem o addon")
        with open(fs[0], "rb") as f:
            d = f.read()
        M = adjust_matrix([5, -3, 10, 30, -70, 115, 1.4])
        a, n = B.Bolton(d), B.Bolton(B.mover(d, M))
        np.testing.assert_allclose(n.pontos(), B.aplicar(a.pontos(), M), atol=.01)
        np.testing.assert_allclose(B.Bolton(B.mover(n.dados, np.linalg.inv(M))).pontos(), a.pontos(), atol=.01)
        x = B.Bolton(B.criar(d, B.ler_peca(fs[0]), M, "nova"))
        np.testing.assert_allclose(x.caixa()[0], n.caixa()[0], atol=.02)
        self.assertEqual(len(x.cena.pontos), len(a.cena.pontos))


@unittest.skipIf(np is None, "sem numpy")
class LigarOssos(unittest.TestCase):
    def modelo(self):
        from conversor.modelo import Modelo, Peca
        m = Modelo("x", "x")
        m.juntas, m.pais, m.J = ["SPINE3", "LEFTSHOULDER"], [0, 0], np.zeros((2, 3))
        m.P, m.pi, m.uv, m.F, m.fm, m.pecas = np.eye(3), np.arange(3), np.zeros((3, 2)), [[0, 1, 2]], [0], [Peca("p")]
        m.fechar()
        m.pesos_ossos(["peito", "ns:Cape_01", "Cape_02", "braco"], [-1, 0, 1, 0], [0, 0, 0, 1],
                      [(1, 0, 0), (.5, 1, 1), (.5, 1, 3), (1, 2, 2)])
        return m

    def test_peso_sai_do_automatico_e_vai_para_o_escolhido(self):
        m = self.modelo()
        antes = m.W.copy()
        m.mapa = {"ns:Cape_01": "Bip01 Head", "Cape_02": "Bip01 Head", "nao existe": "Bip01 Neck"}
        self.assertEqual(m.ligar_ossos(), 2)
        self.assertEqual(m.juntas[2:], ["=Bip01 Head"])
        np.testing.assert_allclose(m.W, [[1, 0, 0], [0, .5, .5], [0, 0, 1]])
        self.assertEqual(antes.shape, (3, 2))

    def test_base_reconhece_nomes_parecidos(self):
        from unittest import mock
        from conversor import dependencias as dep, ligacoes
        d = {}
        with mock.patch.object(dep, "ler_ajustes", lambda: d), mock.patch.object(dep, "gravar_ajustes", lambda **k: d.update(k)):
            ligacoes.salvar(" Capa ", {"Cape 01": "Bip01 Spine2", "cape_02": "Bip01 Spine2"})
            o = self.modelo().ossos
            self.assertEqual(ligacoes.reconhecer(o), "Capa")
            self.assertEqual(ligacoes.aplicar(ligacoes.lista()["Capa"], o), {"ns:Cape_01": "Bip01 Spine2", "Cape_02": "Bip01 Spine2"})
            self.assertIsNone(ligacoes.reconhecer(["peito"]))
            ligacoes.apagar("Capa")
            self.assertEqual(ligacoes.lista(), {})


class SemTemplate(unittest.TestCase):
    """Esqueleto que ninguém conhece: sugere, espelha, calcula o que falta e tira a pose de luta."""
    NOMES = dict(hip="Pelvis", waist="Spine", chest="Spine2", neck="Neck", head="Head", **{
        f"{a}_{n}": f"{a.upper()} {m}" for a in "lr" for n, m in dict(clavicle="Clavicle", uparm="UpperArm", foarm="Forearm", hand="Hand",
                                                                       femur="Thigh", tibia="Calf", foot="Foot", toe="Toe0").items()})
    PAI = dict(waist="hip", chest="waist", neck="chest", head="neck", **{
        f"{a}_{n}": (f"{a}_{p}" if p not in ("chest", "hip") else p) for a in "lr" for n, p in dict(
            clavicle="chest", uparm="clavicle", foarm="uparm", hand="foarm", femur="hip", tibia="femur", foot="tibia", toe="foot").items()})

    def modelo(self, torto=0.0, nomes=True):
        from conversor import esqueleto, moldes, motor
        from conversor.modelo import Modelo, Peca
        RP = motor._preparar_molde(moldes.carregar("masculino"), motor.Opcoes(), [])[2]
        O = list(self.NOMES)
        J = np.array([RP["Bip01 " + self.NOMES[n]] for n in O], float)
        c, s = np.cos(torto), np.sin(torto)
        Z = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        cima = [i for i, n in enumerate(O) if n in ("chest", "neck", "head") or n[2:] in ("clavicle", "uparm", "foarm", "hand")]
        J[cima] = J[cima] @ Z.T
        m = Modelo("x", "x")
        d = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)                # um triângulo por osso
        m.P = np.vstack([p + d for p in J])
        m.pi, m.uv = np.arange(len(m.P)), np.zeros((len(m.P), 2))
        m.F, m.fm, m.pecas, m.juntas, m.J = m.pi.reshape(-1, 3), np.zeros(len(J), int), [Peca("p")], ["HIPS"], np.zeros((1, 3))
        m.fechar()
        if not nomes:
            O = [f"Bone{i:03d}" for i in range(len(O))]
        pais = [list(self.NOMES).index(self.PAI[n]) if n in self.PAI else -1 for n in self.NOMES]
        m.pesos_ossos(O, pais, [0] * len(O), [(1, i, i // 3) for i in range(len(m.P))])
        return esqueleto.generico(m, J)

    def setUp(self):
        from conversor import dependencias as dep
        if not dep.achar_addon():
            self.skipTest("sem o addon mua_igb")

    def montado(self, m):
        from conversor import core, esqueleto, moldes
        return esqueleto.montar(core.copiar(m), moldes.carregar("masculino"))

    def test_sugere_pelos_nomes_e_nao_inventa(self):
        m = self.modelo()
        self.assertTrue(m.generico)
        self.assertEqual(m.mapa, {n: "Bip01 " + a for n, a in self.NOMES.items()})
        self.assertEqual(self.modelo(nomes=False).mapa, {})

    def test_padroes_de_nome_de_outros_jogos(self):
        from conversor import esqueleto
        for L in (["mixamorig:Hips", "mixamorig:LeftUpLeg", "mixamorig:LeftLeg", "mixamorig:LeftFoot"], ["pelvis", "thigh_l", "calf_l", "foot_l"],
                  ["J_Bip_C_Hips", "J_Bip_L_UpperLeg", "J_Bip_L_LowerLeg", "J_Bip_L_Foot"], ["BIP01 PELVIS", "BIP01 L THIGH", "BIP01 L CALF", "BIP01 L FOOT"]):
            self.assertEqual(list(esqueleto.sugerir(L, [-1, 0, 1, 2]).values()), ["Bip01 Pelvis", "Bip01 L Thigh", "Bip01 L Calf", "Bip01 L Foot"], L)

    def test_espelhar_sem_nomes_usa_a_posicao(self):
        from conversor import esqueleto
        m = self.modelo(nomes=False)
        todos = dict(zip(m.ossos, ("Bip01 " + a for a in self.NOMES.values())))
        lado = {n: a for n, a in todos.items() if not a[6:].startswith("R ")}
        self.assertEqual(esqueleto.espelhar(lado, m.ossos, m.OJ), todos)

    def test_tira_o_tronco_da_pose(self):
        m = self.modelo(torto=.6)
        reto = self.montado(m)
        d = reto.junta("LEFTSHOULDER") - reto.junta("RIGHTSHOULDER")
        self.assertLess(abs(d[1]), .02 * d[0])
        m.endireitar = False
        d = self.montado(m)
        d = d.junta("LEFTSHOULDER") - d.junta("RIGHTSHOULDER")
        self.assertGreater(abs(d[1]), .3 * abs(d[0]))

    def test_ossos_que_faltam_sao_calculados(self):
        from conversor import esqueleto, motor
        m = self.modelo()
        certo = self.montado(m)
        m.mapa = {n: a for n, a in m.mapa.items() if a[6:] in ("Pelvis", "Head", "L UpperArm", "R UpperArm", "L Hand", "R Hand", "L Thigh", "R Thigh", "L Foot")}
        self.assertIn("R Calf", esqueleto.faltam(m.mapa))
        c = self.montado(m)
        self.assertTrue(set(motor.MINIMO) <= set(c.juntas))
        self.assertLess(np.linalg.norm(c.junta("RIGHTKNEE") - certo.junta("RIGHTKNEE")), 6)
        np.testing.assert_allclose(c.W.sum(1), 1)

    def test_capa_ligada_no_peito_nao_e_dividida(self):
        m = self.modelo()
        m.ossos = [*m.ossos, "manto"]
        m.ossos_pai = [*m.ossos_pai, m.ossos.index("chest")]
        m.casa, m.OJ = [*m.casa, 0], np.vstack([m.OJ, m.OJ[m.ossos.index("chest")]])
        m.PO[0, 2] = len(m.ossos) - 1
        self.assertNotIn("=Bip01 Spine2", self.montado(m).juntas)
        m.mapa["manto"] = "Bip01 Spine2"
        c = self.montado(m)
        self.assertEqual(c.W[0, c.juntas.index("=Bip01 Spine2")], 1)

    def test_template_salvo_e_reconhecido_na_proxima_vez(self):
        from unittest import mock
        from conversor import core, dependencias as dep, ligacoes
        d = {}
        with mock.patch.object(dep, "ler_ajustes", lambda: d), mock.patch.object(dep, "gravar_ajustes", lambda **k: d.update(k)):
            m = self.modelo()
            ligacoes.salvar("So capa", {"hip": "Bip01 Spine2"})
            self.assertFalse(core.usar_template(m))                       # base de um osso só não serve de esqueleto
            ligacoes.salvar("Jogo", m.mapa)
            n = self.modelo()
            n.mapa = {}
            self.assertTrue(core.usar_template(n))
            self.assertEqual((n.template, n.mapa), ("Jogo", m.mapa))

    def test_sem_esqueleto_ganha_ossos_e_pesos(self):
        from conversor import esqueleto
        m = self.modelo()
        m.ossos, m.PO, m.generico = [], np.zeros((0, 3)), False
        esqueleto.generico(m, [])
        self.assertTrue(m.sem_ossos)
        np.testing.assert_allclose(self.montado(m).W.sum(1), 1)


class Mouse(unittest.TestCase):
    """A aba de verdade com o mouse simulado."""

    def test_selecionar_definir_pintar_e_desfazer(self):
        import tkinter as tk
        from unittest import mock
        skin = _skin(self)
        import theme
        from conversor import open_conversor
        from selfcheck.hosts import make_host
        ler = theme.read_settings
        for p in (mock.patch.object(theme, "set_setting"),
                  mock.patch.object(theme, "read_settings", lambda: {**ler(), "gpu_preview": False, "windows": {}})):
            p.start()
            self.addCleanup(p.stop)
        r = tk.Tk()
        self.addCleanup(r.destroy)
        theme.setup(r)
        w = open_conversor(make_host(r), aba="pesos")
        a = w.abas["pesos"]
        r.update()
        a.abrir(skin)
        r.update()
        c = a.view.canvas
        x, y = c.winfo_width() // 2, c.winfo_height() // 3

        def arrasta(p, q, estado=0):
            c.event_generate("<ButtonPress-1>", x=p[0], y=p[1], state=estado)
            c.event_generate("<B1-Motion>", x=(p[0] + q[0]) // 2, y=(p[1] + q[1]) // 2, state=estado | 0x100)
            c.event_generate("<B1-Motion>", x=q[0], y=q[1], state=estado | 0x100)
            c.event_generate("<ButtonRelease-1>", x=q[0], y=q[1], state=estado | 0x100)
            r.update()
        arrasta((x - 30, y - 30), (x, y + 30))
        n = a.dura.copy()
        self.assertTrue(n.any())
        arrasta((x, y - 30), (x + 30, y + 30), 0x4)          # Ctrl soma
        soma = a.dura.copy()
        self.assertTrue((soma & n).sum() == n.sum() and soma.sum() > n.sum())
        arrasta((x - 30, y - 30), (x, y + 30), 0x20000)      # Alt tira
        self.assertLess(a.dura.sum(), soma.sum())
        a.desfazer()
        np.testing.assert_array_equal(a.dura, soma)
        a.definir(.5)
        np.testing.assert_allclose(a.s.peso(a.osso)[soma], .5, atol=1e-9)
        a.desfazer()
        np.testing.assert_array_equal(a.s.W, a.s.W0)
        a.marcar_tudo(False)
        a.usar("peso")
        a.modo_peso.set("tirar")
        arrasta((x - 20, y), (x + 20, y))
        d = a.s.peso(a.osso) - a.s.W0[:, a.s.indice[a.osso]]
        self.assertTrue((d < -1e-3).any() and (d < 1e-9).all())
        a.desfazer()
        np.testing.assert_array_equal(a.s.W, a.s.W0)


class ListasNaTela(unittest.TestCase):
    def setUp(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")
        import tkinter as tk
        import theme
        from conversor import open_conversor
        from selfcheck.hosts import make_host
        ler = theme.read_settings
        for p in (mock.patch.object(theme, "set_setting"),
                  mock.patch.object(theme, "read_settings", lambda: {**ler(), "gpu_preview": False, "windows": {}})):
            p.start()
            self.addCleanup(p.stop)
        self.r = tk.Tk()
        self.addCleanup(self.r.destroy)
        theme.setup(self.r)
        self.w = open_conversor(make_host(self.r), aba="modelo")
        self.r.update()

    def test_desligar_peca_some_da_previa(self):
        from conversor.previa import Previa
        a = self.w.abas["modelo"]
        a.m = PecasNaPrevia.dois_cubos()
        a.previa = Previa(a.m)
        a.res = {"": mock.Mock(), "_armas": mock.Mock()}
        a.vista = "_armas"
        a.lista()
        a._botoes()
        self.r.update()
        self.assertEqual(a.vista, "_armas")              # refazer a lista não troca a prévia
        a._ligar(["1"])
        self.r.update()
        self.assertEqual(a.vista, "pecas")
        self.assertEqual(a.view.hidden, {"peca1"})
        self.assertEqual(len(a.view.prep.tris), 2)
        a._ligar(["1"])
        a.t.selection_set("1")
        self.r.update()
        self.assertEqual(a.view.hidden, set())
        self.assertIsNotNone(a.previa.partes[1].tex)
        self.assertEqual(len(a.b_ver["values"]), 3)

    def test_sugestao_e_todas_guardam_as_escolhas(self):
        a = self.w.abas["animacoes"]
        cl = mock.Mock(C={"wait": 0, "skill01_01": 0, "skill01_02": 0, "skill01_01_cam": 0}, copias={"skill01_01_cam"}, nome="x")
        cl.sugestao.return_value = {"idle": ["wait"], "power_1": ["skill01_01", "skill01_02"]}
        cl.duracao.return_value = 1.0
        cl.acerto.return_value = []
        with mock.patch.object(a, "rodar", lambda t, f, pronto, *_: pronto(cl) if "Lendo" in t else None):
            a.abrir("x.fbx", "mff")
            self.r.update()
            self.assertEqual([x["slot"] for x in a.itens], ["idle", "power_1"])
            a.t.selection_set("1")
            a.modo.set("todas")
            a._trocar_modo()
            self.r.update()
            self.assertEqual([x["slot"] for x in a.itens], list(cl.C))
            self.assertFalse(any(x["usar"] for x in a.itens))
            self.assertEqual(a.t.selection(), ("1",))        # continua na mesma animação
            a.itens[3]["usar"] = True
            a.modo.set("sugestao")
            a._trocar_modo()
            self.assertEqual(len(a.itens), 2)
            a.modo.set("todas")
            a._trocar_modo()
            self.assertTrue(a.itens[3]["usar"])


class Tela(unittest.TestCase):
    def setUp(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")

    def test_abas_no_tema_escuro(self):
        self.assertEqual(uismoke.run_isolated(TODAS, "dark", timeout=200), [])

    def test_abas_no_tema_claro(self):
        self.assertEqual(uismoke.run_isolated(TODAS, "light", timeout=200), [])


if __name__ == "__main__":
    unittest.main()
