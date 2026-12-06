#!/usr/bin/env python3
"""Verificações do repositório do plugin fluxo, para a máquina e para o CI.

Uso, da raiz do repositório:

    python3 scripts/checar.py stdlib [--raiz <pasta>]

Cada subcomando imprime `erro:`/`aviso:` com `caminho:linha` e sai com 1 se houver
erro. Só usa a biblioteca padrão (como o hook e o `horas.py`), para rodar igual no
CI e na máquina, sem `pip install`.
"""

import argparse
import ast
import re
import sys
from pathlib import Path

RAIZ_PADRAO = Path(__file__).resolve().parent.parent

# Arquivos Python e JavaScript que só podem importar a biblioteca padrão.
GLOBS_PY = (
    "plugins/fluxo/hooks/*.py",
    "plugins/fluxo/skills/**/*.py",
    "scripts/*.py",
)
GLOBS_JS = ("plugins/fluxo/**/*.mjs", "plugins/fluxo/**/*.js")

# `import x from '…'`, `import '…'` e `export … from '…'` (o `[^'";]` deixa a lista
# de nomes ocupar várias linhas sem atravessar outra instrução), `import('…')` e
# `require('…')`.
RE_JS = re.compile(
    r"""(?:\b(?:import|export)\s+(?:[^'";]*?\bfrom\s+)?|\b(?:import|require)\s*\(\s*)
        (['"])(?P<spec>[^'"\n]+)\1""",
    re.VERBOSE,
)


class Relatorio:
    """Junta as mensagens de um subcomando e decide o código de saída."""

    def __init__(self):
        self.erros = 0

    def erro(self, caminho, linha, texto):
        self.erros += 1
        print(f"erro: {caminho}:{linha}: {texto}")

    def aviso(self, caminho, linha, texto):
        print(f"aviso: {caminho}:{linha}: {texto}")

    @property
    def codigo(self):
        return 1 if self.erros else 0


def arquivos(raiz, padroes):
    """Os arquivos que casam com os padrões, sem repetição, em ordem estável."""
    achados = {}
    for padrao in padroes:
        for caminho in raiz.glob(padrao):
            if caminho.is_file() and "node_modules" not in caminho.parts:
                achados[caminho] = None
    return sorted(achados)


def imports_python(codigo):
    """(módulo de topo, linha) de cada import absoluto do código."""
    achados = []
    for no in ast.walk(ast.parse(codigo)):
        if isinstance(no, ast.Import):
            achados += [(a.name.split(".")[0], no.lineno) for a in no.names]
        elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
            achados.append((no.module.split(".")[0], no.lineno))
    return sorted(achados, key=lambda achado: achado[1])


def imports_js(codigo):
    """(especificador, linha) de cada import, `import()` e `require()`."""
    return [
        (m["spec"], codigo.count("\n", 0, m.start("spec")) + 1)
        for m in RE_JS.finditer(codigo)
    ]


def checar_stdlib(args):
    """Só biblioteca padrão no Python e só `node:*` ou caminho relativo no JS."""
    raiz = Path(args.raiz).resolve()
    rel = Relatorio()

    for caminho in arquivos(raiz, GLOBS_PY):
        nome = caminho.relative_to(raiz).as_posix()
        try:
            achados = imports_python(caminho.read_text(encoding="utf-8"))
        except SyntaxError as e:
            rel.erro(nome, e.lineno or 1, f"não foi possível ler os imports: {e.msg}")
            continue
        for modulo, linha in achados:
            if modulo not in sys.stdlib_module_names:
                rel.erro(nome, linha, f"`{modulo}` não é da biblioteca padrão")

    for caminho in arquivos(raiz, GLOBS_JS):
        nome = caminho.relative_to(raiz).as_posix()
        codigo = caminho.read_text(encoding="utf-8")
        for especificador, linha in imports_js(codigo):
            if not especificador.startswith(("node:", ".")):
                rel.erro(
                    nome,
                    linha,
                    f"`{especificador}` não é `node:*` nem caminho relativo",
                )

    return rel.codigo


def montar_parser():
    parser = argparse.ArgumentParser(
        description="Verificações do repositório do plugin fluxo."
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    stdlib = sub.add_parser(
        "stdlib",
        help="barra dependência fora da biblioteca padrão (Python e Node)",
    )
    stdlib.add_argument(
        "--raiz",
        default=str(RAIZ_PADRAO),
        help="raiz do repositório (padrão: a deste script)",
    )
    stdlib.set_defaults(func=checar_stdlib)
    return parser


def main(argv=None):
    args = montar_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
