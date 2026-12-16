"""No seu jogo (somente leitura): conversas viram roteiro e voltam iguais.

ACHADO (2026-12-16): 27 de 1255 conversas (quase todas `sim/*`) NÃO voltam iguais: o nome de quem fala difere de um
nome do herostat/npcstat só pela caixa (ex.: `INVISIBLEWOMANSimple` na conversa x `InvisibleWomanSimple` no jogo).
Ao salvar pela janela de Diálogos essa grafia vira MAIÚSCULA. Por isso a conferência usa baseline: conversas que
voltam iguais hoje não podem deixar de voltar, e nenhuma conversa nova entra na lista de exceções."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import xmlb  # noqa: E402
from selfcheck import base  # noqa: E402
from selfcheck.base import GameCase  # noqa: E402

BASELINE = os.path.join(HERE, "selfcheck", "baseline_dialogos.json")


class GameDialogos(GameCase):
    def test_script_roundtrip_all_conversations(self):
        self.require_game()
        import project as pj
        from dialogos import core, roteiro
        proj = pj.Project(self.root)
        chars = [c[0] for c in core.characters(proj)]
        ids = core.list_conversations(proj)
        self.assertTrue(ids, "nenhuma conversa em conversations/")
        bad = []
        for cid in ids:
            root = core.load_conversation(proj, cid)
            names = list(roteiro.speakers(root)) + ["PLAYER", "BLANK"] + chars  # as mesmas grafias que a janela usa
            back = roteiro.parse_script(roteiro.format_script(root), names)
            if xmlb.format_text(back) != xmlb.format_text(root):
                bad.append(cid)
        if base.RECORD_BASELINE:
            with open(BASELINE, "w", encoding="utf-8") as f:
                json.dump({"nao_voltam_iguais": bad}, f, indent=0)
            print(f"  (baseline) {len(bad)} de {len(ids)} conversas não voltam iguais")
            return
        known = set()
        if os.path.isfile(BASELINE):
            with open(BASELINE, encoding="utf-8") as f:
                known = set(json.load(f)["nao_voltam_iguais"])
        new = [c for c in bad if c not in known]
        self.assertEqual(new[:10], [], f"{len(new)} conversas novas não voltaram iguais")


if __name__ == "__main__":
    unittest.main()
