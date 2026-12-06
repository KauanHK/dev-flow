#!/usr/bin/env python3
"""Verificações do repositório do plugin fluxo, para a máquina e para o CI.

Uso, da raiz do repositório:

    python3 scripts/checar.py stdlib [--raiz <pasta>]
    python3 scripts/checar.py versao [--base <ref>] [--raiz <pasta>]
    python3 scripts/checar.py commits [--base <ref>] [--raiz <pasta>]
    python3 scripts/checar.py titulo <texto> [--corpo-arquivo <arquivo>]

Cada subcomando imprime `erro:`/`aviso:` com `caminho:linha` e sai com 1 se houver
erro. Só usa a biblioteca padrão (como o hook e o `horas.py`), para rodar igual no
CI e na máquina, sem `pip install`.
"""

import argparse
import ast
import json
import re
import subprocess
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

# Convenções de versão e de commits (X8, X9): só os commits do PR, `base..HEAD`.
PLUGIN_DIR = "plugins/fluxo/"
PLUGIN_JSON = "plugins/fluxo/.claude-plugin/plugin.json"
BASE_PADRAO = "origin/main"
TIPOS = "feat|fix|docs|chore|refactor|test|ci|perf"
RE_TITULO = re.compile(
    rf"^(?P<tipo>{TIPOS}|wip)(\([^()\s]+\))?: (?P<descricao>\S.*?)( \[[\w.-]+\])?$"
)
# A mesma regex de coautoria do hook plugins/fluxo/hooks/guarda-git.py.
RE_COAUTORIA = re.compile(
    r"co-authored-by:[^\n<]*<[^>\n]*@[^>\n]*>|generated with \[?claude code",
    re.IGNORECASE,
)
RE_BUMP = re.compile(r"^Bump (\d+(?:\.\d+)*) -> (\d+(?:\.\d+)*)\.[ \t]*$", re.MULTILINE)
RE_VERSAO = re.compile(r"\d+(?:\.\d+)*")


class ErroGit(Exception):
    """O git falhou; a mensagem vai para o usuário."""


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


def git(raiz, *args, tolerante=False):
    """Saída do `git -C <raiz> <args>`; com `tolerante`, None se o git falhar."""
    r = subprocess.run(
        ["git", "-C", str(raiz), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if r.returncode != 0:
        if tolerante:
            return None
        detalhe = r.stderr.strip() or f"código {r.returncode}"
        raise ErroGit(f"git {' '.join(args)}: {detalhe}")
    return r.stdout


def numeros(versao):
    """`X.Y.Z` como tupla de inteiros, para comparar como números (0.9 < 0.12)."""
    return tuple(int(parte) for parte in versao.split("."))


def versao_em(raiz, ref):
    """O `version` do plugin.json em `ref`, ou None se não houver arquivo ou versão."""
    texto = git(raiz, "show", f"{ref}:{PLUGIN_JSON}", tolerante=True)
    if texto is None:
        return None
    try:
        versao = json.loads(texto).get("version")
    except (ValueError, AttributeError):
        return None
    if isinstance(versao, str) and RE_VERSAO.fullmatch(versao):
        return versao
    return None


def commits_do_pr(raiz, base):
    """(sha, mensagem) de cada commit de `base..HEAD`, fora os merges, do mais antigo."""
    saida = git(
        raiz, "log", "--no-merges", "--reverse", "--format=%H%x1f%B%x1e", f"{base}..HEAD"
    )
    commits = []
    for bloco in saida.split("\x1e"):
        if bloco.strip():
            sha, _, mensagem = bloco.lstrip("\n").partition("\x1f")
            commits.append((sha, mensagem.strip("\n")))
    return commits


def checar_titulo_texto(rel, onde, titulo):
    """Confere o formato `<tipo>(<escopo>)?: <descrição>( [<CHAVE>])?`."""
    m = RE_TITULO.match(titulo)
    if not m:
        rel.erro(
            onde,
            1,
            f"título fora do formato `<tipo>(<escopo>)?: <descrição> [<CHAVE>]` "
            f"(tipos: {TIPOS.replace('|', ', ')}): {titulo!r}",
        )
    elif m["tipo"] == "wip":
        rel.aviso(onde, 1, "título `wip:` (parada do /fluxo:implementar)")


def checar_coautoria(rel, onde, texto, primeira_linha=1):
    """Erra em cada `Co-Authored-By:` com e-mail e em "Generated with Claude Code"."""
    for m in RE_COAUTORIA.finditer(texto):
        linha = primeira_linha + texto.count("\n", 0, m.start())
        rel.erro(onde, linha, f"coautoria proibida: {m.group(0).strip()!r}")


def checar_versao(args):
    """Mudança em `plugins/fluxo/` sobe o `version`, com `Bump X -> Y.` no commit."""
    rel = Relatorio()
    raiz = args.raiz
    base = args.base
    mudou = git(raiz, "diff", "--name-only", f"{base}...HEAD").splitlines()
    if not any(arquivo.startswith(PLUGIN_DIR) for arquivo in mudou):
        return 0

    da_base = versao_em(raiz, base)
    do_head = versao_em(raiz, "HEAD")
    if do_head is None:
        rel.erro(PLUGIN_JSON, 1, "não achei um `version` no formato X.Y.Z no HEAD")
        return rel.codigo
    if da_base is None:
        rel.erro(PLUGIN_JSON, 1, f"não achei um `version` no formato X.Y.Z em {base}")
        return rel.codigo
    if numeros(do_head) <= numeros(da_base):
        rel.erro(
            PLUGIN_JSON,
            1,
            f"o PR muda `{PLUGIN_DIR}` mas o `version` segue {do_head} "
            f"(base {da_base}): suba o `version`",
        )
        return rel.codigo

    # O último commit do PR que muda o `version` é o que vale.
    ultimo = None
    for sha, mensagem in commits_do_pr(raiz, base):
        if versao_em(raiz, sha) != versao_em(raiz, f"{sha}^"):
            ultimo = (sha, mensagem)
    if ultimo is None:
        rel.erro(PLUGIN_JSON, 1, "nenhum commit do PR muda o `version`")
        return rel.codigo

    sha, mensagem = ultimo
    esperado = f"Bump {da_base} -> {do_head}."
    linhas = RE_BUMP.findall(mensagem)
    if not linhas:
        rel.erro(sha[:7], 1, f"o commit que muda o `version` não tem `{esperado}`")
    elif (numeros(linhas[-1][0]), numeros(linhas[-1][1])) != (
        numeros(da_base),
        numeros(do_head),
    ):
        achado = f"Bump {linhas[-1][0]} -> {linhas[-1][1]}."
        rel.erro(sha[:7], 1, f"`{achado}` não bate com a base e o HEAD: `{esperado}`")
    return rel.codigo


def checar_commits(args):
    """Título no formato e sem coautoria em cada commit de `base..HEAD`."""
    rel = Relatorio()
    for sha, mensagem in commits_do_pr(args.raiz, args.base):
        onde = sha[:7]
        checar_titulo_texto(rel, onde, mensagem.split("\n", 1)[0])
        checar_coautoria(rel, onde, mensagem)
    return rel.codigo


def checar_titulo(args):
    """O mesmo formato no título do PR e a proibição de coautoria no corpo."""
    rel = Relatorio()
    checar_titulo_texto(rel, "título do PR", args.texto.strip())
    if args.corpo_arquivo:
        corpo = Path(args.corpo_arquivo).read_text(encoding="utf-8")
        checar_coautoria(rel, args.corpo_arquivo, corpo)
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

    def git_args(comando):
        comando.add_argument(
            "--base",
            default=BASE_PADRAO,
            help=f"ref da base do PR (padrão: {BASE_PADRAO})",
        )
        comando.add_argument(
            "--raiz",
            default=str(RAIZ_PADRAO),
            help="repositório git (padrão: o deste script)",
        )

    versao = sub.add_parser(
        "versao",
        help="mudança em plugins/fluxo/ sobe o version, com `Bump X -> Y.` no commit",
    )
    git_args(versao)
    versao.set_defaults(func=checar_versao)

    commits = sub.add_parser(
        "commits",
        help="títulos no formato e sem coautoria nos commits de <base>..HEAD",
    )
    git_args(commits)
    commits.set_defaults(func=checar_commits)

    titulo = sub.add_parser(
        "titulo", help="o formato no título do PR e sem coautoria no corpo"
    )
    titulo.add_argument("texto", help="o título do PR")
    titulo.add_argument(
        "--corpo-arquivo", help="arquivo com o corpo do PR, conferido contra coautoria"
    )
    titulo.add_argument(
        "--base", default=BASE_PADRAO, help="aceito por uniformidade; não é usado"
    )
    titulo.set_defaults(func=checar_titulo)
    return parser


def main(argv=None):
    args = montar_parser().parse_args(argv)
    try:
        return args.func(args)
    except ErroGit as e:
        print(f"erro: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
