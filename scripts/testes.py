#!/usr/bin/env python3
"""A suíte de `testes/` em paralelo, um teste por processo.

Uso, da raiz do repositório: `python3 scripts/testes.py`.

É a mesma suíte do `python3 -m unittest discover testes`, que em série passa de um
minuto: os testes do hook abrem um processo por comando conferido, e um deles espera
20 s de propósito. Imprime só o que falhou e sai com 1 se algo falhou.
"""

import os
import re
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RE_TOTAL = re.compile(r"^Ran (\d+) tests?", re.MULTILINE)


def testes(suite):
    """O nome `modulo.Classe.teste` de cada teste da suíte, em ordem."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from testes(item)
        else:
            # De um módulo que não importou, o `discover` faz um teste que falha, com o
            # nome dele no fim do id; rodado de novo, mostra o erro.
            yield item.id().removeprefix("unittest.loader._FailedTest.")


def rodar(nome):
    r = subprocess.run(
        [sys.executable, "-m", "unittest", nome],
        cwd=RAIZ / "testes",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    total = RE_TOTAL.search(r.stderr)
    rodou = total is not None and total.group(1) == "1"
    return nome, r.returncode == 0 and rodou, r.stdout + r.stderr


def main():
    nomes = list(testes(unittest.defaultTestLoader.discover(str(RAIZ / "testes"))))
    if not nomes:
        print("erro: nenhum teste em testes/")
        return 1
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as fila:
        falhas = [r for r in fila.map(rodar, nomes) if not r[1]]
    for nome, _, saida in falhas:
        print(f"== {nome}\n{saida}")
    print(f"{len(nomes)} testes, {len(falhas)} com falha")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
