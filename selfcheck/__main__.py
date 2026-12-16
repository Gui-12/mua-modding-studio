"""Verificação do MUA Studio:  python -m selfcheck [--game PASTA] [--synthetic-only] [--record-baseline] [-v]

Roda as conferências em selfcheck/test_*.py. As "sintéticas" geram os próprios dados e não precisam do jogo.
As "no seu jogo" leem a pasta do jogo SOMENTE para leitura (cópias vão para a pasta temporária) e, no fim,
confirmamos que nada na pasta do jogo mudou. Código de saída 0 = tudo certo (ou pulado), 1 = algo falhou."""
from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # tools/MUAStudio
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base  # noqa: E402


class _Result(unittest.TextTestResult):
    def __init__(self, stream, descriptions, verbosity):
        super().__init__(stream, descriptions, verbosity)
        self.lines: list[tuple[str, str]] = []

    def _name(self, test):
        return f"{type(test).__module__.replace('selfcheck.', '')}.{test._testMethodName}"

    def addSuccess(self, test):
        super().addSuccess(test)
        self.lines.append(("OK", self._name(test)))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.lines.append(("FALHOU", self._name(test)))

    def addError(self, test, err):
        super().addError(test, err)
        self.lines.append(("FALHOU", f"{self._name(test)} (erro: {err[1]})"))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.lines.append(("PULADO", f"{self._name(test)} — {reason}"))


def _find_root(args: list[str]) -> str | None:
    if "--synthetic-only" in args:
        return None
    if "--game" in args:
        i = args.index("--game")
        return args[i + 1] if i + 1 < len(args) else None
    env = os.environ.get("MUA_GAME_ROOT")
    if env:
        return env
    import project as pj
    return pj.find_game_root(HERE)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    verbose = "-v" in args
    root = _find_root(args)
    if root and not os.path.isdir(root):
        print(f"Pasta do jogo não encontrada: {root}")
        return 1
    base.GAME_ROOT = root
    base.RECORD_BASELINE = "--record-baseline" in args
    before = base.snapshot(root) if root else None
    suite = unittest.defaultTestLoader.discover(os.path.join(HERE, "selfcheck"), pattern="test_*.py", top_level_dir=HERE)
    import io
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0, resultclass=_Result)
    result = runner.run(suite)
    for state, name in result.lines:
        print(f"{state:7} {name}")
    bad = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    print()
    print(f"{result.testsRun} conferências: {result.testsRun - bad - skipped} OK, {bad} falharam, {skipped} puladas")
    if root is None:
        print("Modo sem o jogo: só as conferências sintéticas rodaram.")
    elif skipped:
        print("Puladas não são falhas: faltou algo opcional (Pillow, numpy, tela ou uma base de comparação).")
    if bad and verbose:
        for _t, tb in result.failures + result.errors:
            print("\n" + tb)
    changed = False
    if before is not None and base.snapshot(root) != before:
        changed = True
        print("FALHOU  O selfcheck alterou a pasta do jogo (isso nunca deveria acontecer).")
    return 1 if bad or changed else 0


if __name__ == "__main__":
    sys.exit(main())
