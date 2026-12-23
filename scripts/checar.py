#!/usr/bin/env python3
"""Verificações do repositório do plugin fluxo, para a máquina e para o CI.

Uso, da raiz do repositório:

    python3 scripts/checar.py stdlib [--raiz <pasta>]
    python3 scripts/checar.py versao [--base <ref>] [--raiz <pasta>]
    python3 scripts/checar.py commits [--base <ref>] [--raiz <pasta>]
    python3 scripts/checar.py titulo <texto> [--corpo-arquivo <arquivo>]
    python3 scripts/checar.py skills [--raiz <pasta>]
    python3 scripts/checar.py referencias [--raiz <pasta>]
    python3 scripts/checar.py operacoes [--raiz <pasta>]
    python3 scripts/checar.py estilo [--raiz <pasta>]

Cada subcomando imprime `erro:`/`aviso:` com `caminho:linha` e sai com 1 se houver
erro. Com `GITHUB_ACTIONS` no ambiente, imprime anotações `::error file=…,line=…::`
e `::warning …`, que o GitHub mostra no diff do PR. Só usa a biblioteca padrão
(como o hook e o `horas.py`), para rodar igual no CI e na máquina, sem
`pip install`.
"""

import argparse
import ast
import json
import os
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
# A mesma regex de coautoria do hook plugins/fluxo/hooks/guarda-git.py (um teste
# confere).
RE_COAUTORIA = re.compile(
    r"co-authored-by[ \t]*[:=][^\n<]*<[^>\n]*@[^>\n]*>"
    r"|co-authored-by[ \t]*[:=][ \t]*(?:claude|anthropic)\b"
    r"|assisted-by[ \t]*[:=][ \t]*claude\b"
    r"|claude-session:[ \t]*https?://"
    r"|generated (?:with|by) \W{0,3}claude code",
    re.IGNORECASE,
)
RE_BUMP = re.compile(r"^Bump (\d+(?:\.\d+)*) -> (\d+(?:\.\d+)*)\.[ \t]*$", re.MULTILINE)
RE_VERSAO = re.compile(r"\d+(?:\.\d+)*")


# Consistência da documentação: skills, caminhos e operações do Atlassian MCP.
SKILLS_DIR = "plugins/fluxo/skills"
README = "README.md"
CLAUDE_MD = ".claude/CLAUDE.md"
REGRAS_MD = ".claude/rules/*.md"
OPERACOES_TXT = "scripts/operacoes-atlassian.txt"
GLOBS_MD = ("plugins/fluxo/**/*.md", README, CLAUDE_MD, REGRAS_MD)
EXTENSOES = (".md", ".py", ".mjs", ".json", ".yml")
# Caminhos que as skills citam mas que são do projeto consumidor do plugin, não
# deste repositório: não há o que conferir. `docs/nfse/` é o exemplo de grupo de
# specs do modelo `visao-geral.md`; `docs/ui/` é a pasta de UI padrão (`ui:` do
# `fluxo.yml`).
EXCECOES_REFERENCIAS = (
    ".claude/rules/",
    ".claude/settings.json",
    ".claude/skills/",
    "docs/nfse/",
    "docs/ui/",
)
# Onde cada início de caminho é resolvido, na ordem: da raiz do repositório ou de
# `plugins/fluxo/`. O que não começa por um deles é ignorado (ou, em `modelos/` e
# `../`, resolvido pela pasta da skill e pelo arquivo).
INICIOS_DA_RAIZ = ("plugins/", "testes/", "scripts/", "docs/", ".claude/")
INICIOS_DO_PLUGIN = ("skills/", "agents/", "padroes/", "hooks/")
VARIAVEL_PLUGIN = "${CLAUDE_PLUGIN_ROOT}/"
RE_CAMINHO = re.compile(r"[\w./@-]+")
RE_LINHA_NO_CAMINHO = re.compile(r":\d+(?:-\d+)?$")
RE_TRECHO_DE_CODIGO = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.DOTALL)
RE_LINK = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
RE_OPERACAO = re.compile(
    r"(?:[a-z]\w*(?:Jira|Atlassian|Confluence)\w*|execute(?:Read|Write|Destructive))"
    r"(?:\(.*\))?"
)
RE_NOME_OPERACAO = re.compile(r"[A-Za-z]\w*")

# Estilo (só avisos): prosa longa e palavras sem acento nos mesmos .md do `referencias`
# (`GLOBS_MD`).
LIMITE_COLUNAS = 85
SEM_ACENTO = {
    "nao": "não",
    "voce": "você",
    "codigo": "código",
    "sessao": "sessão",
    "funcao": "função",
    "especificacao": "especificação",
    "numero": "número",
    "ja": "já",
    "tambem": "também",
    "entao": "então",
}
# Palavra inteira: sem letra, número, `/`, `.` ou `-` colado antes (um caminho ou um
# arquivo) e sem letra, número, `/` ou `-` depois (o ponto final da frase vale).
RE_SEM_ACENTO = re.compile(
    r"(?<![\w./-])(" + "|".join(SEM_ACENTO) + r")(?![\w/-])", re.IGNORECASE
)


class ErroGit(Exception):
    """O git falhou; a mensagem vai para o usuário."""


def anotacao(nivel, caminho, linha, texto):
    """A anotação do GitHub Actions (`::error file=…,line=…::…`), com os escapes."""

    def escapar(valor, propriedade=False):
        valor = str(valor).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        if propriedade:
            valor = valor.replace(":", "%3A").replace(",", "%2C")
        return valor

    return (
        f"::{nivel} file={escapar(caminho, True)},line={escapar(linha, True)}"
        f"::{escapar(texto)}"
    )


def relatar(nivel, caminho, linha, texto):
    """O único ponto de saída de erros e avisos: texto simples, ou anotação no CI.

    `nivel` é `erro` ou `aviso`.
    """
    if os.environ.get("GITHUB_ACTIONS"):
        print(anotacao("error" if nivel == "erro" else "warning", caminho, linha, texto))
    else:
        print(f"{nivel}: {caminho}:{linha}: {texto}")


class Relatorio:
    """Junta as mensagens de um subcomando e decide o código de saída."""

    def __init__(self):
        self.erros = 0

    def erro(self, caminho, linha, texto):
        self.erros += 1
        relatar("erro", caminho, linha, texto)

    def aviso(self, caminho, linha, texto):
        relatar("aviso", caminho, linha, texto)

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
    """Mudança em `plugins/fluxo/` sobe o `version`, com uma cadeia de `Bump X -> Y.`."""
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

    # Cada commit do PR que muda o `version` é um elo: o `Bump` dele sai da versão do
    # pai e chega à do próprio commit; juntos, os elos ligam a base ao HEAD.
    elos = []
    for sha, mensagem in commits_do_pr(raiz, base):
        do_pai = versao_em(raiz, f"{sha}^")
        do_commit = versao_em(raiz, sha)
        if do_commit != do_pai:
            elos.append((sha, mensagem, do_pai, do_commit))
    if not elos:
        rel.erro(PLUGIN_JSON, 1, "nenhum commit do PR muda o `version`")
        return rel.codigo

    for sha, mensagem, do_pai, do_commit in elos:
        if do_pai is None or do_commit is None:
            rel.erro(sha[:7], 1, "o commit deixa o `version` sem o formato X.Y.Z")
            continue
        esperado = f"Bump {do_pai} -> {do_commit}."
        if numeros(do_commit) <= numeros(do_pai):
            rel.erro(
                sha[:7],
                1,
                f"o commit não sobe o `version` ({do_pai} -> {do_commit}): "
                "uma volta de versão no meio da branch não vale",
            )
            continue
        linhas = RE_BUMP.findall(mensagem)
        if not linhas:
            rel.erro(sha[:7], 1, f"o commit que muda o `version` não tem `{esperado}`")
        elif (numeros(linhas[-1][0]), numeros(linhas[-1][1])) != (
            numeros(do_pai),
            numeros(do_commit),
        ):
            achado = f"Bump {linhas[-1][0]} -> {linhas[-1][1]}."
            rel.erro(
                sha[:7],
                1,
                f"`{achado}` não bate com a versão do pai e a do commit: `{esperado}`",
            )

    if elos[-1][3] != do_head:
        rel.erro(
            PLUGIN_JSON,
            1,
            f"o último commit que muda o `version` chega a {elos[-1][3]}, mas o HEAD "
            f"está em {do_head}: um merge mudou o `version` depois dele",
        )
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


def linhas_fora_de_codigo(texto):
    """(número da linha, linha) de cada linha fora de blocos de código cercados."""
    cerca = None
    for numero, linha in enumerate(texto.split("\n"), 1):
        marca = re.match(r"\s*(`{3,}|~{3,})", linha)
        if cerca is None:
            if marca:
                cerca = marca.group(1)
            else:
                yield numero, linha
        elif marca and marca.group(1)[0] == cerca[0] and len(marca.group(1)) >= len(cerca):
            if not linha.strip().strip(cerca[0]):
                cerca = None


def paragrafos(texto):
    """(primeira linha, texto) de cada parágrafo fora de blocos de código.

    Cada linha de tabela é um parágrafo, para um `|` solto não casar crases de
    linhas diferentes.
    """
    atual, inicio = [], 0

    def fechar():
        if atual:
            yield inicio, "\n".join(atual)
            atual.clear()

    for numero, linha in linhas_fora_de_codigo(texto):
        if not linha.strip() or linha.lstrip().startswith("|"):
            yield from fechar()
            if linha.strip():
                yield numero, linha
        else:
            if not atual:
                inicio = numero
            atual.append(linha)
    yield from fechar()


def trechos_de_codigo(texto):
    """(linha, conteúdo) de cada trecho entre crases fora de blocos de código."""
    for inicio, paragrafo in paragrafos(texto):
        for m in RE_TRECHO_DE_CODIGO.finditer(paragrafo):
            yield inicio + paragrafo.count("\n", 0, m.start()), m.group(2).strip()


def links_relativos(texto):
    """(linha, destino) de cada link `[…](…)` fora de blocos de código."""
    for inicio, paragrafo in paragrafos(texto):
        for m in RE_LINK.finditer(paragrafo):
            yield inicio + paragrafo.count("\n", 0, m.start()), m.group(1)


def frontmatter(texto):
    """Os pares `chave: valor` simples do frontmatter, ou {} se não houver."""
    linhas = texto.split("\n")
    if not linhas or linhas[0].strip() != "---":
        return {}
    pares = {}
    for linha in linhas[1:]:
        if linha.strip() == "---":
            break
        m = re.match(r"([\w-]+):\s*(.*)$", linha)
        if m:
            pares[m.group(1)] = m.group(2).strip().strip("\"'")
    return pares


def skills_do_plugin(raiz):
    """Os nomes das pastas de `plugins/fluxo/skills/` que têm `SKILL.md`."""
    pasta = raiz / SKILLS_DIR
    if not pasta.is_dir():
        return []
    return sorted(p.name for p in pasta.iterdir() if (p / "SKILL.md").is_file())


def ler(raiz, nome):
    """O texto de `raiz/nome`, ou None se o arquivo não existir."""
    caminho = raiz / nome
    return caminho.read_text(encoding="utf-8") if caminho.is_file() else None


def checar_skills(args):
    """Toda skill tem linha no README e no CLAUDE.md, e o `name:` é o da pasta."""
    raiz = Path(args.raiz).resolve()
    rel = Relatorio()
    readme = ler(raiz, README)
    claude = ler(raiz, CLAUDE_MD)

    for nome in skills_do_plugin(raiz):
        arquivo = f"{SKILLS_DIR}/{nome}/SKILL.md"
        declarado = frontmatter((raiz / arquivo).read_text(encoding="utf-8")).get("name")
        if declarado != nome:
            rel.erro(
                arquivo,
                1,
                f"o `name:` do frontmatter é {declarado!r}, não o da pasta `{nome}`",
            )

        na_tabela = readme is not None and re.search(
            rf"^\s*\|[^\n]*`/fluxo:{re.escape(nome)}[ `]", readme, re.MULTILINE
        )
        if not na_tabela:
            rel.erro(
                arquivo,
                1,
                f"a skill `{nome}` não tem linha `/fluxo:{nome}` na tabela do {README}",
            )
        na_lista = claude is not None and re.search(
            rf"^- `{re.escape(nome)}`", claude, re.MULTILINE
        )
        if not na_lista:
            rel.erro(
                arquivo,
                1,
                f"a skill `{nome}` não tem linha `- `{nome}`` na lista do {CLAUDE_MD}",
            )
    return rel.codigo


def resolver_referencia(raiz, arquivo, referencia, link=False):
    """O caminho em `raiz` que `referencia` aponta, ou None se não há o que conferir.

    `arquivo` é o caminho, relativo à raiz, do .md que cita. Em link, o que não
    começa por um prefixo conhecido vale a partir da pasta do arquivo.
    """
    if referencia.startswith(VARIAVEL_PLUGIN):
        return raiz / PLUGIN_DIR / referencia[len(VARIAVEL_PLUGIN) :]
    if referencia.startswith(INICIOS_DA_RAIZ):
        if referencia.startswith(EXCECOES_REFERENCIAS):
            return None
        return raiz / referencia
    if referencia.startswith(INICIOS_DO_PLUGIN):
        return raiz / PLUGIN_DIR / referencia
    if referencia.startswith("modelos/"):
        partes = Path(arquivo).parts
        skills = Path(SKILLS_DIR).parts
        if partes[: len(skills)] == skills and len(partes) > len(skills) + 1:
            return raiz.joinpath(*partes[: len(skills) + 1], referencia)
        return None
    if referencia.startswith("../") or link:
        return raiz / Path(arquivo).parent / referencia
    return None


def referencia_conferivel(texto, link=False):
    """O caminho do texto, sem `:linha` nem `#âncora`, se for um para conferir."""
    texto = texto.split("#", 1)[0] if link else texto
    texto = RE_LINHA_NO_CAMINHO.sub("", texto)
    sem_variavel = texto.removeprefix(VARIAVEL_PLUGIN)
    if not sem_variavel or not RE_CAMINHO.fullmatch(sem_variavel) or "//" in texto:
        return None
    if not (sem_variavel.endswith("/") or sem_variavel.endswith(EXTENSOES)):
        return None
    return texto


def checar_referencias(args):
    """Os caminhos entre crases e os links relativos dos .md existem."""
    raiz = Path(args.raiz).resolve()
    rel = Relatorio()
    for caminho in arquivos(raiz, GLOBS_MD):
        nome = caminho.relative_to(raiz).as_posix()
        texto = caminho.read_text(encoding="utf-8")
        citados = [(n, c, False) for n, c in trechos_de_codigo(texto)]
        citados += [(n, c, True) for n, c in links_relativos(texto)]
        for linha, bruto, link in sorted(citados, key=lambda c: c[0]):
            referencia = referencia_conferivel(bruto, link)
            if referencia is None:
                continue
            destino = resolver_referencia(raiz, nome, referencia, link)
            if destino is not None and not destino.exists():
                rel.erro(nome, linha, f"`{referencia}` não existe")
    return rel.codigo


def operacoes_conhecidas(raiz):
    """Os nomes de `scripts/operacoes-atlassian.txt`, sem comentários, ou None."""
    texto = ler(raiz, OPERACOES_TXT)
    if texto is None:
        return None
    return {
        linha.split("#", 1)[0].strip()
        for linha in texto.splitlines()
        if linha.split("#", 1)[0].strip()
    }


def checar_operacoes(args):
    """Toda operação do Atlassian MCP citada está em `operacoes-atlassian.txt`."""
    raiz = Path(args.raiz).resolve()
    rel = Relatorio()
    conhecidas = operacoes_conhecidas(raiz)
    if conhecidas is None:
        rel.erro(OPERACOES_TXT, 1, "a lista de operações confirmadas não existe")
        return rel.codigo
    for caminho in arquivos(raiz, GLOBS_MD):
        nome = caminho.relative_to(raiz).as_posix()
        if nome == README:
            continue
        for linha, trecho in trechos_de_codigo(caminho.read_text(encoding="utf-8")):
            if RE_OPERACAO.fullmatch(trecho):
                operacao = RE_NOME_OPERACAO.match(trecho).group(0)
                if operacao not in conhecidas:
                    rel.erro(
                        nome,
                        linha,
                        f"operação `{operacao}` fora de {OPERACOES_TXT}: confirme "
                        "pelo `discover` e acrescente a ela",
                    )
    return rel.codigo


def ultima_linha_do_frontmatter(texto):
    """O número da linha que fecha o frontmatter, ou 0 se o texto não tem um."""
    linhas = texto.split("\n")
    if not linhas or linhas[0].strip() != "---":
        return 0
    for numero, linha in enumerate(linhas[1:], 2):
        if linha.strip() == "---":
            return numero
    return 0


def checar_estilo(args):
    """Avisa de prosa acima de 85 colunas e de palavras sem acento; nunca erra.

    Lê os mesmos .md do `referencias` (`GLOBS_MD`). Fora do frontmatter e dos blocos
    de código: a coluna vale para toda linha menos as de tabela e as com URL; as
    palavras sem acento valem fora de trechos entre crases.
    """
    raiz = Path(args.raiz).resolve()
    rel = Relatorio()
    for caminho in arquivos(raiz, GLOBS_MD):
        nome = caminho.relative_to(raiz).as_posix()
        texto = caminho.read_text(encoding="utf-8")
        inicio = ultima_linha_do_frontmatter(texto)

        for numero, linha in linhas_fora_de_codigo(texto):
            if (
                numero > inicio
                and len(linha) > LIMITE_COLUNAS
                and not linha.lstrip().startswith("|")
                and "://" not in linha
            ):
                rel.aviso(
                    nome, numero, f"linha com {len(linha)} colunas (limite {LIMITE_COLUNAS})"
                )

        for primeira, paragrafo in paragrafos(texto):
            limpo = RE_TRECHO_DE_CODIGO.sub(
                lambda m: re.sub(r"[^\n]", " ", m.group(0)), paragrafo
            )
            for deslocamento, linha in enumerate(limpo.split("\n")):
                numero = primeira + deslocamento
                if numero <= inicio:
                    continue
                for m in RE_SEM_ACENTO.finditer(linha):
                    certo = SEM_ACENTO[m.group(1).lower()]
                    rel.aviso(nome, numero, f"`{m.group(1)}` sem acento: `{certo}`")
    return 0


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

    for nome, funcao, ajuda in (
        (
            "skills",
            checar_skills,
            "toda skill tem linha no README e no CLAUDE.md e `name:` igual à pasta",
        ),
        (
            "referencias",
            checar_referencias,
            "os caminhos e links relativos citados nos .md existem",
        ),
        (
            "operacoes",
            checar_operacoes,
            f"as operações do Atlassian MCP citadas estão em {OPERACOES_TXT}",
        ),
        (
            "estilo",
            checar_estilo,
            f"avisa (sem reprovar) de linhas com mais de {LIMITE_COLUNAS} colunas "
            "e de palavras sem acento",
        ),
    ):
        doc = sub.add_parser(nome, help=ajuda)
        doc.add_argument(
            "--raiz",
            default=str(RAIZ_PADRAO),
            help="raiz do repositório (padrão: a deste script)",
        )
        doc.set_defaults(func=funcao)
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
