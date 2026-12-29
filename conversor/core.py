"""Núcleo do Conversor (sem tkinter): perfis de cada jogo, abrir o modelo, converter, conferir e gravar.

Fluxo: abrir(arquivo, perfil) -> Modelo com as peças já sugeridas -> converter(...) -> dados do .igb -> gravar(...).
Nada é gravado antes de gravar(); arquivo que já existe é guardado antes."""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from dataclasses import dataclass

import numpy as np
from PIL import Image

from . import dependencias as dep
from . import esqueleto, leitores, leitor_bip, ligacoes, mff, moldes, motor
from . import texturas as tx
from .modelo import ErroConversao, Modelo, SemTemplate, need  # noqa: F401  (a tela usa daqui)
from .motor import Opcoes, Resultado


@dataclass(frozen=True)
class Perfil:
    id: str
    nome: str
    ext: tuple
    dica: str
    clarear: bool = False           # a textura vem escura (DC Legends)
    animacao: bool = False          # os FBX deste jogo trazem animações que sabemos converter


PERFIS = [
    Perfil("dcuo", "DC Universe Online (DCUO)", (".psk", ".fbx"),
           "PSK exportado pelo umodel, com as texturas (.dds, .tga ou .png) na mesma pasta. Capa e panos em PSK separado são "
           "achados sozinhos; se houver arquivos .mat do umodel, eles dizem a textura certa."),
    Perfil("injustice2", "Injustice 2 Mobile", (".xps", ".mesh", ".ascii"),
           "XPS (XNALara) com as texturas na mesma pasta."),
    Perfil("unchained", "DC Unchained", (".fbx",),
           "FBX com as texturas ao lado. Separa capa e armas e põe cada arma na mão certa usando as animações do arquivo.", animacao=True),
    Perfil("liga", "Justice League Superhero", (".fbx",),
           "FBX com as texturas ao lado. Igual ao Unchained: capa e armas separadas, com as animações do arquivo.", animacao=True),
    Perfil("mff", "Marvel Future Fight", (".fbx",),
           "FBX com as texturas ao lado, como sai do exportador do MFF. Na aba Animações, os dedos são ajustados às mãos do jogo.", animacao=True),
    Perfil("legends", "DC Legends", (".fbx",),
           "FBX com a textura de cor (_D) e a de luz (_E) ao lado. A cor é clareada e a luz é somada, porque vem escura.", clarear=True),
    Perfil("xps", "Outro modelo XPS / XNALara", (".xps", ".mesh", ".ascii"),
           "Qualquer XPS com os nomes de osso padrão do XNALara. Malha pesada é reduzida no Blender."),
    Perfil("fbx", "Qualquer outro modelo", (".fbx", ".glb", ".gltf", ".obj", ".psk", ".pskx", ".xps", ".mesh", ".ascii"),
           "FBX, GLB, OBJ, PSK ou XPS de qualquer jogo. Se eu não conhecer o esqueleto, você liga os ossos uma vez e salva como template."),
]
POR_ID = {p.id: p for p in PERFIS}
# a aba Animações também abre o que não é modelo
COM_ANIMACAO = [p for p in PERFIS if p.animacao] + [
    Perfil("freedom", "Freedom Force", (".kf", ".nif"),
           "O keyframes.kf do personagem. O esqueleto vem do character.nif, na mesma pasta ou em skins. Não precisa do Blender.", animacao=True)]
LIMITE_TRIS = 30000


def perfil_provavel(arquivo: str) -> str:
    e = os.path.splitext(arquivo)[1].lower()
    c = arquivo.replace("\\", "/").lower()
    if e in (".pskx", ".glb", ".gltf", ".obj"):
        return "fbx"
    if e == ".psk":
        return "dcuo"
    if e in (".xps", ".mesh", ".ascii"):
        return "injustice2" if re.search(r"injustice|inj[-_ ]?(2|gau)|multiverse", c) else "xps"
    if re.search(r"mff|future ?fight", c) or re.match(r"(hero|boss|sv|npc)_[a-z]+\d\d", os.path.basename(c)):
        return "mff"
    if "unchained" in c:
        return "unchained"
    if re.search(r"justice league", c) or re.match(r"[hbm]_[a-z]", os.path.basename(c)):
        return "liga"
    if re.search(r"legend|_[cbs](_skin\d)?\.fbx$|_\d(_skin\d)?\.fbx$", c):
        return "legends"
    return "fbx"


def abrir(arquivo: str, perfil: str) -> Modelo:
    need(os.path.isfile(arquivo), "Arquivo não encontrado.")
    pf = POR_ID[perfil]
    e = os.path.splitext(arquivo)[1].lower()
    need(e in pf.ext, f"O perfil {pf.nome} espera {', '.join(pf.ext)}, e este arquivo é {e or 'sem extensão'}.")
    if e in (".psk", ".pskx"):
        m = _abrir_psk(arquivo)
    elif e in (".xps", ".mesh", ".ascii"):
        lido = leitores.xps_cru(arquivo)
        try:
            m = leitores.ler_xps(arquivo, lido=lido)
        except SemTemplate:
            m = leitores.ler_xps(arquivo, cru=True, lido=lido)
            m = esqueleto.generico(m, [(p[0] * 100., -p[2] * 100., p[1] * 100.) for _, _, p in lido[0]])
    else:
        bip = perfil in ("unchained", "liga")
        d = dep.rodar_blender("extrai", dict(arquivo=os.path.abspath(arquivo), malhas=True, poses="amostra",
                                             filtro=["IDLE", "ATTACK00", "SKILL001"] if perfil == "unchained" else [],
                                             embutidas=_pasta_embutidas(arquivo)))
        fam = leitores.familia(d["ossos"])
        if perfil == "mff" and d["ossos"]:
            d = mff.preparar_modelo(d)
        need(d["malhas"] or d["sem_uv"], "O arquivo não tem malha.")
        try:
            need(fam and d["malhas"], "Esqueleto desconhecido.", SemTemplate)
            if bip or fam == "bip":
                m = leitor_bip.ler_bip(dict(d, malhas=[dict(q) for q in d["malhas"]]), arquivo, perfil if bip else "liga")
            else:
                m = leitores.fbx_nomes(d, arquivo)
        except SemTemplate:
            m = esqueleto.de_blender(d, arquivo)
    m.perfil = perfil
    if m.generico:
        usar_template(m)
    sem = [p.nome for p in m.pecas if p.usar and p.tris and not p.textura]
    if sem:
        m.log.append("sem textura (escolha na lista de peças): " + ", ".join(sem[:6]))
    return m


def _pasta_embutidas(arquivo: str) -> str:
    import hashlib
    n = hashlib.md5(os.path.abspath(arquivo).lower().encode()).hexdigest()[:10]
    return os.path.join(dep.pasta_temp(), "embutidas_" + n)


def _cinza() -> str:
    f = os.path.join(dep.pasta_temp(), "sem_textura.png")
    if not os.path.isfile(f):
        os.makedirs(os.path.dirname(f), exist_ok=True)
        Image.new("RGB", (64, 64), (150, 150, 150)).save(f)
    return f


def _abrir_psk(arquivo: str) -> Modelo:
    m = leitores.ler_psk(arquivo, dep.pasta_temp())
    if not set(motor.MINIMO) <= set(m.juntas):
        esqueleto.generico(m, m.J)
    return m


def usar_template(m: Modelo, nome: str | None = None) -> bool:
    """Modelo sem esqueleto conhecido: procura um template salvo que sirva (ou usa o pedido) e aplica."""
    nome = nome or ligacoes.reconhecer(m.ossos, completos=True)
    if not nome or m.sem_ossos:
        return False
    m.mapa, m.template = ligacoes.aplicar(ligacoes.lista()[nome], m.ossos), nome
    esqueleto.marcar_armas(m)
    m.log.append(f"esqueleto reconhecido pelo seu template \"{nome}\"")
    return True


def copiar(m: Modelo) -> Modelo:
    """Cópia para converter sem mexer no modelo aberto."""
    from copy import copy
    c = copy(m)
    c.pecas = [copy(p) for p in m.pecas]
    c.log = []
    return c


def tem_armas(m: Modelo) -> bool:
    return any(p.arma and p.usar and p.tris for p in m.pecas)


def converter(m: Modelo, molde: str, nome: str, op: Opcoes | None = None, limite: int = LIMITE_TRIS, clarear: bool | None = None,
              armas: bool = True) -> dict[str, Resultado]:
    """{sufixo: resultado}. '' = a skin; '_armas' = a mesma com as armas como segments (só quando há armas ligadas)."""
    need(re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", nome), "O nome do arquivo só pode ter letras sem acento, números, _ e -.")
    c = copiar(m)
    mol = moldes.carregar(molde)
    if c.generico:
        esqueleto.montar(c, mol)
        sem = [c.pecas[i] for i in c.usadas() if not (c.pecas[i].textura and os.path.isfile(c.pecas[i].textura))]
        for p in sem:
            p.textura = _cinza()
        if sem:
            c.log.append(f"{len(sem)} peças sem textura saíram cinza; escolha a imagem na lista de peças")
    n = c.ligar_ossos()
    if n:
        c.log.append(f"{n} ossos presos onde você escolheu")
    usa = c.usadas()
    need(usa, "Ligue pelo menos uma peça.")
    for i in usa:
        p = c.pecas[i]
        need(p.textura and os.path.isfile(p.textura), f"A peça \"{p.nome}\" está sem textura. Escolha uma imagem ou desligue a peça.")
        if p.mascara:
            motor.cortar_mascara(c, i)
    c.fechar()
    precisa = any(c.pecas[i].reducao not in (None, 1.0) for i in usa) or (limite and c.tris_usados() > limite)
    if precisa:
        if dep.achar_blender():
            motor.reduzir(c, limite)
            c.fechar()
        else:
            c.log.append(f"malha pesada ({c.tris_usados()} triângulos) e sem Blender para reduzir: convertida inteira")
    if POR_ID[getattr(m, "perfil", "xps")].clarear if clarear is None else clarear:
        for k, f in tx.clarear(c, os.path.join(dep.pasta_temp(), nome)).items():
            c.pecas[k].textura, c.pecas[k].emissao = f, None
    cache: dict = {}
    sem = [i for i in c.usadas() if not c.pecas[i].arma]
    out = {}
    if sem:
        out[""] = motor.converter(c, mol, nome, op, sem, cache)
    if armas and len(sem) < len(c.usadas()):
        out["_armas"] = motor.converter(c, mol, nome + "_armas", op, None, cache)
    for r in out.values():
        conferir(r.dados)
    return out


def conferir(dados: bytes) -> dict:
    """Relê o arquivo com o leitor da Galeria e confere pesos e pontos de efeito."""
    from galeria import anim, igb
    r = igb.Reader(dados)
    md = igb.load_model(dados)
    sk = anim.Skeleton.from_reader(r)
    need("Bip01 R Hand" in [b[0] for b in sk.bones], "O arquivo gravado não tem os ossos do jogo.")
    ruins = int((np.abs(sk.inv[:, :3, 3]).max(1) != 0).sum() + (np.abs(sk.inv[:, 3, 3] - 1) > 1e-6).sum())
    need(not ruins, "Há ossos que o jogo não aceitaria como ponto de efeito.")
    for x in md.meshes:
        need(x.weights is not None and abs(float(x.weights.sum(1).min()) - 1) < .02, f"A parte {x.part} saiu com pesos errados.")
    return dict(partes=len(md.meshes), tris=int(sum(len(x.tris) for x in md.meshes)))


def desenhar(dados: bytes, poses=((0, None, 0), (180, None, 0)), conjunto: str | None = None, lado: int = 420) -> Image.Image:
    """Prévia: poses = [(giro, animação ou None, fração)]."""
    from galeria import anim, igb, render
    mod = igb.load_model(dados)
    sk = anim.Skeleton.from_reader(igb.Reader(dados))
    A = {}
    if conjunto and os.path.isfile(conjunto):
        with open(conjunto, "rb") as f:
            A = anim.load_animations(f.read())
    I = Image.new("RGB", (lado * len(poses), lado))
    for i, (g, a, t) in enumerate(poses):
        q = mod
        if a in A:
            q = anim.posed_model(mod, sk, anim.pose(sk, A[a], A[a].duration * t, lock_root=True))
        I.paste(render.render(q, lado, lado, g).convert("RGB"), (i * lado, 0))
    return I


def gravar(caminho: str, dados: bytes, proj=None):
    """Grava trocando o arquivo de uma vez; o que já existia vai para backups (jogo aberto) ou ganha uma cópia ao lado."""
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    if proj is not None and proj.owns(caminho):
        from galeria import core as gc
        gc.write_file(proj, caminho, dados)
        return
    if os.path.isfile(caminho):
        with open(caminho, "rb") as f:
            if f.read() == dados:
                return
        shutil.copy2(caminho, f"{caminho}.{time.strftime('%Y%m%d_%H%M%S')}.bak")
    tmp = caminho + ".tmp~"
    with open(tmp, "wb") as f:
        f.write(dados)
    os.replace(tmp, caminho)


# ------------------------------------------------------------------ exemplos (o que já convertemos)
def _bases() -> dict:
    return {k: v for k, v in dep.ler_ajustes().get("exemplos", {}).items() if isinstance(v, str)}


def _achar(rel: str) -> str:
    b, _, r = rel.partition(":")
    return os.path.join(_bases()[b], *r.split("/")) if b in _bases() else ""


def exemplos(todos: bool = False) -> list[dict]:
    """Exemplos cujo arquivo de origem existe neste computador (todos=True: inclui os que faltam, com origem '')."""
    with open(os.path.join(dep.HERE, "exemplos.json"), encoding="utf-8") as f:
        L = json.load(f)
    out = []
    for x in L:
        o, p = _achar(x["arquivo"]), _achar(x.get("pronto", ""))
        ok = bool(o) and os.path.isfile(o)
        if ok or todos:
            out.append(dict(x, origem=o if ok else "", resultado=p if p and os.path.isfile(p) else ""))
    return out


def aplicar_receita(m: Modelo, x: dict):
    """Ajustes de um exemplo: {"pecas": {"parte do nome": {campo: valor}}, "so": [nomes ligados], "corta": [[nome, z0, z1]]}."""
    pasta = os.path.dirname(m.arquivo)
    if x.get("so"):
        for p in m.pecas:
            p.usar = any(n in p.nome for n in x["so"])
    for n, aj in x.get("pecas", {}).items():
        for p in m.pecas:
            if n == "*" or n in p.nome:
                for k, v in aj.items():
                    if k in ("textura", "emissao") and v:
                        v = os.path.join(pasta, *v.split("/"))
                        if not os.path.isfile(v):
                            continue
                    setattr(p, k, v)
    for n, z0, z1 in x.get("corta", []):        # pele escondida sob a roupa
        z = m.P[m.pi[m.F], 2]
        k = np.array([n in p.nome for p in m.pecas])[m.fm] & (z > z0).all(1) & (z < z1).all(1)
        m.F, m.fm = m.F[~k], m.fm[~k]
    m.fechar()
