"""Hook PreToolUse do fluxo: pede confirmação antes de push e merge arriscados.

Vale só em repositórios com `.claude/fluxo.yml`. Pede confirmação da pessoa
(`permissionDecision: ask`) quando um comando Bash:

- faz `gh pr merge` de um PR cuja base é uma branch protegida, cuja base não deu
  para descobrir (pelo `gh pr view`) ou com `--admin`; o merge pela API
  (`gh api …/merge`) sempre pergunta. O merge numa branch que não é protegida
  (a de integração de um grupo, onde o `/fluxo:implementar` faz o merge das
  specs) passa;
- faz `git push` para uma branch protegida, inclusive apagando a branch;
- faz force push (`-f`, `--force*`, `+refspec`) ou `--all`, `--mirror`, `--prune`.

As branches protegidas são a `git.base`, a `git.producao` (`main` e `master` se as
duas estão vazias) e as de `git.protegidas`, cujos itens podem ser padrões
`fnmatch` (`release/*`).

E nega (`permissionDecision: deny`) o `git commit` e o `gh pr create`/`edit` cujo
texto leva coautoria: uma linha `Co-Authored-By: Nome <e-mail>` ou "Generated with
Claude Code". No fluxo, nada sai com coautoria.

Nega também, só nos subagentes do fluxo (o `agent_type` que o Claude Code manda ao
hook), o que a definição de cada um proíbe:

- `implementador` e `corretor`: push, trocar de branch, `rebase`, `reset`, `merge` (o
  corretor pode `git merge origin/<alvo>`), `clean`, `stash` e `worktree`, e toda
  escrita no GitHub pelo `gh`;
- `revisor` e `auditor`: o mesmo e o que mais muda o repositório (`add`, `commit`,
  `restore`…). O `revisor` pode `gh pr comment`, do `--comentar`.

Na sessão principal nada disso vale: ela é quem cuida de branch, push e PR.

O resto passa sem saída, e a permissão segue o fluxo normal do Claude Code. É uma
grade de proteção, não uma barreira de segurança: a análise do comando é de
melhor esforço e erra para o lado de perguntar.

Entrega sem terminal: com `FLUXO_PLANO_APROVADO` apontando para o `plano.json`
aprovado e `FLUXO_PLANO_SHA256` com o SHA-256 dele, o hook libera
(`permissionDecision: allow`) o force push que bate com uma ação `force_push` do
plano: um `git push` sozinho para o `origin`, com refspecs de destino explícito
(`<origem>:<branch>`) e `--force-with-lease=<branch>:<de>` para cada destino, cada
destino uma `branch` do plano com esse `de` e fora das protegidas (as do fluxo.yml,
mais a base e a produção do `estado` do plano), com uma `remote.origin.url` só, a
do `repositorio` do plano no GitHub por https, só chaves da lista do que é
permitido no config (`CONFIG_PERMITIDO`, a de um clone limpo com o `gh auth
setup-git`), sem hook executável no repositório e sem config, programa nem TLS
mudado no ambiente do hook. Qualquer outra coisa segue como acima;
plano sem o hash certo ou fora do contrato do `plano.py` acrescenta o motivo
"plano aprovado inválido". Sem `FLUXO_PLANO_APROVADO`, nada disso roda.
"""

import fnmatch
import hashlib
import hmac
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import types

PONTUACAO = ";&|()"
REDIRECAO = re.compile(r"^\d*(&>|>>?|<<?<?)")
SO_OPERADOR = re.compile(r"^\d*(&>|>>?|<<?<?)$")
PREFIXOS = {"rtk", "proxy", "command", "env", "sudo", "time", "nohup", "exec"}
OPCOES_GIT_COM_VALOR = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
OPCOES_PUSH_COM_VALOR = {"--repo", "-o", "--push-option", "--receive-pack", "--exec"}
OPCOES_MERGE_COM_VALOR = {
    "-t", "--subject", "-b", "--body", "-F", "--body-file", "-A", "--author-email",
    "--match-head-commit",
}
PADRAO_PROTEGIDAS = {"main", "master"}
COAUTORIA = re.compile(
    r"co-authored-by:[^\n<]*<[^>\n]*@[^>\n]*>|generated with \[?claude code", re.IGNORECASE
)
SEM_COAUTORIA = "No fluxo, nada sai com coautoria: tire a linha e rode de novo"

# Subagentes do fluxo (`agent_type` do hook, `fluxo:<nome>`): o que a definição de cada
# um proíbe, com o que dizer a ele. A regra no prompt depende do modelo; esta, não.
PREFIXO_AGENTE = "fluxo:"
AGENTES_QUE_ESCREVEM = {"implementador", "corretor"}
AGENTES_SO_LEITURA = {"revisor", "auditor"}
GIT_DO_ORQUESTRADOR = {
    "push": "o push é de quem chamou você",
    "switch": "você fica na branch em que está",
    "checkout": "você fica na branch em que está; para desfazer um arquivo, use"
    " `git restore <arquivo>`",
    "rebase": "a base da branch é de quem chamou você",
    "reset": "ele descarta trabalho; para tirar um arquivo do índice, use"
    " `git restore --staged <arquivo>`",
    "merge": "o merge é de quem chamou você",
    "clean": "ele apaga arquivos que o git não recupera; apague pelo nome os que você criou",
    "stash": "o stash é um só para todas as worktrees; faça um commit ou use `git show`",
    "worktree": "as worktrees são de quem chamou você",
}
GIT_QUE_ESCREVE = {
    "add", "am", "apply", "cherry-pick", "commit", "mv", "pull", "restore", "revert", "rm",
}
OPCOES_GIT_MERGE_COM_VALOR = {"-m", "-F", "--file", "-s", "--strategy", "-X", "--strategy-option"}
GRUPOS_GH = {"pr", "issue", "release", "label", "repo", "workflow", "run"}
LEITURA_GH = {"view", "list", "diff", "checks", "status", "watch", "download", "clone"}
CAMPOS_GH_API = ("-f", "-F", "--field", "--raw-field", "--input")

# Entrega sem terminal (spec entrega-03): o force push que o plano aprovado lista.
PLANO_PY = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, "skills", "entregar", "plano.py"
)
PLANO_TAMANHO_MAXIMO = 1 << 20  # bytes; um plano de verdade tem poucos KB
# Opções de `git push` que não impedem a liberação, além do lease com valor.
OPCOES_PUSH_LIBERADAS = {
    "-q", "--quiet", "-v", "--verbose", "-u", "--set-upstream",
    "--porcelain", "--progress", "--no-progress",
}
# Caracteres que o shell interpreta (separador, redirecionamento, expansão,
# comentário): com qualquer um no comando, o push não é liberado.
CARACTERES_DO_SHELL = set(";&|()<>$`\\\n\r*?[]{}~#!")
REMOTO_LIBERADO = "origin"
NOME_BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/-]*")
# URL do `origin` aceita, antes do `dono/nome` do plano (com `.git` opcional): só
# https, sem usuário nem senha. Uma URL ssh dependeria do `~/.ssh/config`
# (`ProxyCommand`, `HostName`), que o hook não vê.
PREFIXO_URL_GITHUB = "https://github.com/"


def booleano(valor):
    """Valor booleano do git; None (chave sem `=`) é verdadeiro."""
    return valor is None or valor.lower() in ("true", "false", "yes", "no", "on", "off", "1", "0", "")


def booleano_ou(*extras):
    return lambda valor: booleano(valor) or valor.lower() in extras


def um_de(*valores):
    return lambda valor: valor is not None and valor.lower() in valores


def texto(valor):
    return valor is not None


def padrao(expressao):
    regex = re.compile(expressao)
    return lambda valor: valor is not None and bool(regex.fullmatch(valor))


def fetch_normal(valor):
    """`+refs/heads/*:refs/remotes/origin/*` ou o mesmo de uma branch só."""
    achado = re.fullmatch(r"\+?refs/heads/(.+):refs/remotes/origin/(.+)", valor or "")
    return bool(achado) and achado.group(1) == achado.group(2) and (
        achado.group(1) == "*" or nome_de_branch_seguro(achado.group(1))
    )


def merge_normal(valor):
    return (valor or "").startswith("refs/heads/") and nome_de_branch_seguro(valor[11:])


# O `gh auth setup-git` grava o valor vazio (que zera a lista de helpers) e
# `!<caminho>/gh auth git-credential`. Só os caminhos de instalação do `gh`
# abaixo, comparados como texto exato (sem normalizar, sem `..`): qualquer outro
# diretório pode ser um que o agente escreve, e o git roda o programa no push.
# Nenhum helper sem `!`: o git roda `git-credential-<nome>` achado no PATH. A
# exceção é o caminho absoluto do helper do entregador do resumo-ia, que o
# Dockerfile dele instala em `/usr/local/bin` (do root), com
# `credential.useHttpPath`: o `path=` diz o dono do repositório.
GH_PERMITIDOS = (
    "gh",
    "/usr/bin/gh",
    "/usr/local/bin/gh",
    "/opt/homebrew/bin/gh",
    "/home/linuxbrew/.linuxbrew/bin/gh",
)
HELPER_ENTREGADOR = "/usr/local/bin/git-credential-entregador"
HELPERS_PERMITIDOS = frozenset(
    ["", HELPER_ENTREGADOR] + ["!" + gh + " auth git-credential" for gh in GH_PERMITIDOS]
)


def helper_gh(valor):
    return valor is not None and valor in HELPERS_PERMITIDOS

# Lista do que é permitido no config efetivo: a de um clone limpo mais o config
# global de uma máquina com `gh auth setup-git`. Chave como o `git config --list`
# a escreve (seção e nome em minúsculas, subseção com a caixa original), em
# `(seção, subseção, nome)`: subseção None é chave sem subseção e `*` qualquer
# uma; nome `*` é qualquer nome. O valor é a regra que o valor tem de seguir.
# Qualquer chave fora daqui (`http.*`, `gpg.*`, `url.*`, `include*`,
# `submodule.*`, `alias.*`, `core.*` e `remote.*` fora destas…) não libera.
CONFIG_PERMITIDO = {
    ("core", None, "repositoryformatversion"): um_de("0", "1"),
    ("core", None, "filemode"): booleano,
    ("core", None, "bare"): um_de("false", "no", "off", "0"),
    ("core", None, "logallrefupdates"): booleano_ou("always"),
    ("core", None, "ignorecase"): booleano,
    ("core", None, "precomposeunicode"): booleano,
    ("core", None, "symlinks"): booleano,
    ("core", None, "autocrlf"): booleano_ou("input"),
    ("core", None, "eol"): um_de("lf", "crlf", "native"),
    ("core", None, "safecrlf"): booleano_ou("warn"),
    # `remote.origin.url` é conferida à parte: exatamente uma, a do plano.
    ("remote", "origin", "url"): texto,
    ("remote", "origin", "fetch"): fetch_normal,
    ("branch", "*", "remote"): padrao(re.escape(REMOTO_LIBERADO)),
    ("branch", "*", "merge"): merge_normal,
    ("branch", "*", "rebase"): booleano,
    ("user", None, "name"): texto,
    ("user", None, "email"): texto,
    ("credential", None, "helper"): helper_gh,
    ("credential", "https://github.com", "helper"): helper_gh,
    ("credential", "https://gist.github.com", "helper"): helper_gh,
    ("credential", None, "usehttppath"): booleano,
    ("safe", None, "directory"): texto,
    ("init", None, "defaultbranch"): texto,
    ("pull", None, "rebase"): booleano_ou("merges", "interactive"),
    ("pull", None, "ff"): booleano_ou("only"),
    ("push", None, "default"): um_de("nothing", "current", "upstream", "tracking", "simple", "matching"),
    ("push", None, "autosetupremote"): booleano,
    ("fetch", None, "prune"): booleano,
    ("rebase", None, "autostash"): booleano,
    ("rebase", None, "autosquash"): booleano,
    ("advice", None, "*"): booleano,
    # `color.ui`, `color.diff`…: liga ou desliga; `color.diff.meta`…: uma cor.
    ("color", None, "*"): booleano_ou("auto", "always", "never"),
    ("color", "*", "*"): padrao(r"[A-Za-z0-9# -]*"),
    ("gc", None, "auto"): padrao(r"-?[0-9]+[kKmMgG]?"),
}
# Variáveis que acrescentam config (como `git -c`) ou trocam o arquivo que o
# `git config` lê sem mudar o do `git push` (`GIT_CONFIG`). `GIT_CONFIG_GLOBAL`,
# `GIT_CONFIG_SYSTEM` e `GIT_CONFIG_NOSYSTEM` valem igual para os dois e passam.
AMBIENTE_DE_CONFIG = re.compile(r"GIT_CONFIG(_PARAMETERS|_COUNT|_KEY_.*|_VALUE_.*)?")
# Variáveis que rodam um programa no push ou trocam o repositório ou o git.
AMBIENTE_PROIBIDO = {
    "GIT_SSH", "GIT_SSH_COMMAND", "GIT_PROXY_COMMAND", "GIT_ASKPASS", "SSH_ASKPASS",
    "GIT_EXEC_PATH", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_NAMESPACE",
}
# Variáveis que mudam a verificação do TLS do git (`GIT_SSL_NO_VERIFY`,
# `GIT_SSL_CAINFO`, `GIT_SSL_CAPATH`, `GIT_SSL_CERT`, `GIT_SSL_KEY`…): toda
# `GIT_SSL_*`. `HTTPS_PROXY` passa: o TLS até o GitHub continua verificado.
AMBIENTE_DE_TLS = re.compile(r"GIT_SSL_.*")


def git(diretorio, *args):
    resultado = subprocess.run(
        ["git", "-C", diretorio, *args],
        capture_output=True,
        text=True,
        timeout=5,
    )
    return resultado.stdout.strip() if resultado.returncode == 0 else ""


def achar_config(diretorio):
    """Caminho do `.claude/fluxo.yml` do repositório, ou None fora do fluxo.

    Numa worktree o arquivo pode não estar versionado; nesse caso vale o da
    worktree principal.
    """
    raizes = [git(diretorio, "rev-parse", "--show-toplevel")]
    comum = git(diretorio, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if comum.endswith("/.git"):
        raizes.append(os.path.dirname(comum))
    for raiz in raizes:
        caminho = os.path.join(raiz, ".claude", "fluxo.yml") if raiz else ""
        if caminho and os.path.isfile(caminho):
            return caminho
    return None


def ler_protegidas(caminho):
    """Branches protegidas do fluxo.yml, sem depender de PyYAML.

    São a `git.base` e a `git.producao` (`main` e `master` se as duas estão
    vazias) mais os itens de `git.protegidas`. A chave aceita lista inline
    (`[staging, release/*]`), lista em bloco (`- staging`) ou um valor só.
    """
    secao = None
    valores = {}
    extras = []
    recuo_lista = None  # recuo de `protegidas:` enquanto a lista em bloco segue
    with open(caminho, encoding="utf-8") as arquivo:
        for linha in arquivo:
            linha = re.sub(r"(^|\s)#.*$", "", linha.rstrip("\n"))
            if not linha.strip():
                continue
            recuo = len(linha) - len(linha.lstrip())
            if recuo_lista is not None:
                item = re.match(r"\s*-(\s.*|)$", linha)
                if item and recuo >= recuo_lista:
                    extras.append(item.group(1))
                    continue
                recuo_lista = None
            if not recuo:
                secao = linha.split(":", 1)[0].strip()
                continue
            achado = re.match(r"\s+(base|producao|protegidas):\s*(.*)$", linha)
            if secao != "git" or not achado:
                continue
            chave, valor = achado.group(1), achado.group(2).strip()
            if chave != "protegidas":
                valor = valor.strip("'\"")
                if valor:
                    valores[chave] = valor
            elif valor.startswith("["):
                extras += valor.strip("[]").split(",")
            elif valor:
                extras.append(valor)
            else:
                recuo_lista = recuo
    protegidas = set(valores.values()) or set(PADRAO_PROTEGIDAS)
    return protegidas | ({item.strip().strip("'\"") for item in extras} - {""})


def protegida(branch, protegidas):
    """Se a branch está em `protegidas`, pelo nome ou por um padrão `fnmatch`."""
    return bool(branch) and any(fnmatch.fnmatchcase(branch, item) for item in protegidas)


def tirar_heredocs(comando):
    """Remove o corpo dos heredocs, que é texto (mensagem de commit, por exemplo)."""
    linhas = comando.split("\n")
    saida = []
    fim = None
    for linha in linhas:
        if fim is not None:
            if linha.strip() == fim:
                fim = None
            continue
        saida.append(linha)
        achado = re.search(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1", linha)
        if achado:
            fim = achado.group(2)
    return "\n".join(saida)


def segmentos(comando):
    """Quebra o comando em comandos simples, cada um como lista de palavras.

    Separadores (`;`, `&&`, `|`, subshell) fecham um comando. Redirecionamentos
    saem da lista, para `2>&1` não virar refspec de um push.
    """
    lexer = shlex.shlex(
        tirar_heredocs(comando).replace("\n", " ; "),
        posix=True,
        punctuation_chars=PONTUACAO,
    )
    lexer.whitespace_split = True
    atual = []
    pular_alvo = False
    for palavra in lexer:
        if set(palavra) <= set(PONTUACAO):
            if atual:
                yield atual
            atual = []
            pular_alvo = False
        elif pular_alvo:
            pular_alvo = False
        elif REDIRECAO.match(palavra):
            pular_alvo = bool(SO_OPERADOR.match(palavra))
        else:
            atual.append(palavra)
    if atual:
        yield atual


def sem_prefixos(palavras):
    i = 0
    while i < len(palavras):
        palavra = palavras[i]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", palavra) or palavra in PREFIXOS:
            i += 1
        elif palavra.startswith("-") and i > 0 and palavras[i - 1] in PREFIXOS:
            i += 1
        else:
            break
    return palavras[i:]


def branch_atual(diretorio):
    return git(diretorio, "symbolic-ref", "--quiet", "--short", "HEAD")


def destino_upstream(diretorio):
    upstream = git(diretorio, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    return upstream.split("/", 1)[1] if "/" in upstream else ""


def analisar_push(args, diretorio, protegidas):
    """Motivos para pedir confirmação de um `git push` e o que o push faz.

    Devolve `(motivos, push)`. `motivos` é a lista de motivos para perguntar, ou
    vazia. `push` (None num `--dry-run`) traz o que o `main` compara com o plano
    aprovado: `destinos` (branch -> se o push a apaga), `leases` (cada
    `--force-with-lease=<branch>:<de>` como `(branch, de)`), `forca` (o que força o
    push sem um lease com valor: `--force`, `-f`, `+refspec`, lease sem valor),
    `opcoes`, `posicionais`, `protegidas` e `so_forca` (se os únicos motivos são de
    force push).
    """
    motivos = []
    outros = []  # os motivos que não são de force push
    posicionais = []
    opcoes = []
    leases = []
    forca = []
    apagar = False
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in OPCOES_PUSH_COM_VALOR:
            opcoes.append(arg)
            i += 2
            continue
        if arg in ("-n", "--dry-run"):
            return [], None
        if arg.startswith("--"):
            opcoes.append(arg)
            nome, _, valor = arg.partition("=")
            if nome.startswith("--force"):
                motivos.append("force push")
                ref, dois_pontos, de = valor.partition(":")
                if nome == "--force-with-lease" and ref and dois_pontos and de:
                    leases.append((ref, de))
                else:
                    forca.append(arg)
            elif nome in ("--all", "--branches", "--mirror", "--prune"):
                motivo = f"`{nome}` mexe em todas as branches, inclusive as protegidas"
                motivos.append(motivo)
                outros.append(motivo)
            elif nome == "--delete":
                apagar = True
        elif arg.startswith("-") and len(arg) > 1:
            opcoes.append(arg)
            if "f" in arg[1:]:
                motivos.append("force push")
                forca.append(arg)
            if "d" in arg[1:]:
                apagar = True
        else:
            posicionais.append(arg)
        i += 1

    refspecs = posicionais[1:]
    destinos = {}  # branch de destino -> se o push apaga a branch
    if not refspecs:
        for destino in (branch_atual(diretorio), destino_upstream(diretorio)):
            if destino:
                destinos[destino] = False
    for refspec in refspecs:
        if refspec.startswith("+"):
            motivos.append(f"force push (`{refspec}`)")
            forca.append(refspec)
            refspec = refspec[1:]
        origem, dois_pontos, destino = refspec.partition(":")
        if not dois_pontos:
            destino = origem
        if destino in ("HEAD", "@"):
            destino = branch_atual(diretorio)
        destinos[destino.removeprefix("refs/heads/")] = apagar or (dois_pontos and not origem)

    for destino in sorted(d for d in destinos if protegida(d, protegidas)):
        acao = "apaga" if destinos[destino] else "envia direto para"
        motivo = f"{acao} a branch protegida `{destino}`, que só recebe PR revisado"
        motivos.append(motivo)
        outros.append(motivo)
    push = {
        "motivos": list(motivos),
        "so_forca": bool(motivos) and not outros,
        "destinos": destinos,
        "leases": leases,
        "forca": forca,
        "opcoes": opcoes,
        "posicionais": posicionais,
        "protegidas": protegidas,
        "diretorio": diretorio,
    }
    return motivos, push


def base_do_pr(seletor, repo, diretorio):
    """Base do PR pelo `gh pr view`, ou "" se não deu para descobrir."""
    try:
        resultado = subprocess.run(
            ["gh", "pr", "view", *seletor, *repo, "--json", "baseRefName", "-q", ".baseRefName"],
            cwd=diretorio,
            capture_output=True,
            text=True,
            timeout=10,  # abaixo do timeout do hook (hooks.json), para perguntar
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return resultado.stdout.strip() if resultado.returncode == 0 else ""


def analisar_merge(args, diretorio, protegidas):
    """Motivos para pedir confirmação de um `gh pr merge`, ou lista vazia."""
    seletor = []  # número, URL ou branch do PR; vazio é o PR da branch atual
    repo = []
    motivos = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("-R", "--repo") and i + 1 < len(args):
            repo = ["--repo", args[i + 1]]
            i += 2
            continue
        if arg.startswith("--repo="):
            repo = ["--repo", arg.split("=", 1)[1]]
        elif arg in OPCOES_MERGE_COM_VALOR:
            i += 2
            continue
        elif arg == "--admin":
            motivos.append("merge com `--admin`, que passa por cima das regras da branch")
        elif not arg.startswith("-"):
            seletor = [arg]
        i += 1
    base = base_do_pr(seletor, repo, diretorio)
    if not base:
        motivos.append("merge de PR cuja base não consegui descobrir")
    elif protegida(base, protegidas):
        motivos.append(f"merge de PR na branch protegida `{base}`, que é decisão de quem revisa")
    return motivos


def subagente_do_fluxo(entrada):
    """Nome do subagente do fluxo que roda o comando, sem o prefixo, ou None."""
    tipo = entrada.get("agent_type") or ""
    nome = tipo.removeprefix(PREFIXO_AGENTE)
    conhecidos = AGENTES_QUE_ESCREVEM | AGENTES_SO_LEITURA
    return nome if tipo != nome and nome in conhecidos else None


def merge_do_corretor(args):
    """Se o `git merge` é o que o corretor faz: `origin/<alvo>`, ou o fim dele."""
    posicionais = []
    i = 0
    while i < len(args):
        if args[i] in ("--abort", "--continue"):
            return True
        if args[i] in OPCOES_GIT_MERGE_COM_VALOR:
            i += 1
        elif not args[i].startswith("-"):
            posicionais.append(args[i])
        i += 1
    return len(posicionais) == 1 and posicionais[0].startswith("origin/")


def barrar_git(agente, subcomando, args):
    """Por que o subagente não pode rodar este `git`, ou "" se pode."""
    if subcomando in GIT_QUE_ESCREVE and agente in AGENTES_SO_LEITURA:
        return f"`git {subcomando}` muda o repositório, e você só lê"
    if subcomando not in GIT_DO_ORQUESTRADOR:
        return ""
    if agente in AGENTES_QUE_ESCREVEM and (
        (subcomando == "checkout" and "--" in args)
        or (subcomando == "clean" and {"-n", "--dry-run"} & set(args))
        or (subcomando == "merge" and agente == "corretor" and merge_do_corretor(args))
    ):
        return ""
    if (subcomando, *args[:1]) in (("worktree", "list"), ("stash", "list"), ("stash", "show")):
        return ""
    return f"`git {subcomando}` não é do {agente}: {GIT_DO_ORQUESTRADOR[subcomando]}"


def barrar_gh(agente, args):
    """Por que o subagente não pode rodar este `gh`, ou "" se só lê."""
    grupo, acao = (args + ["", ""])[:2]
    if grupo == "api":
        metodo = ""
        campos = False
        for i, arg in enumerate(args):
            if arg in ("-X", "--method"):
                metodo = (args + [""])[i + 1]
            elif arg.startswith("--method="):
                metodo = arg.split("=", 1)[1]
            elif arg.startswith("-X"):
                metodo = arg[2:]
            campos = campos or arg.startswith(CAMPOS_GH_API)
        escreve = metodo.upper() != "GET" if metodo else campos
    else:
        escreve = grupo in GRUPOS_GH and bool(acao) and acao not in LEITURA_GH
        if agente == "revisor" and (grupo, acao) == ("pr", "comment"):
            escreve = False
    if not escreve:
        return ""
    return f"`gh {grupo} {acao}` escreve no GitHub, e isso é de quem chamou você"


def analisar(comando, cwd, negar=None, pushes=None, agente=None):
    """Motivos para perguntar. Os motivos para negar vão para a lista `negar`.

    Com `agente` (um subagente do fluxo), o que a definição dele proíbe é negado.
    Cada `git push` num repositório do fluxo vai para a lista `pushes`, como o
    `analisar_push` o descreve.
    """
    negar = [] if negar is None else negar
    pushes = [] if pushes is None else pushes
    motivos = []
    diretorio = cwd
    for palavras in segmentos(comando):
        palavras = sem_prefixos(palavras)
        if not palavras:
            continue
        programa = os.path.basename(palavras[0])
        if agente and programa == "gh":
            barrado = barrar_gh(agente, palavras[1:])
            if barrado and achar_config(diretorio):
                negar.append(barrado)

        if programa in ("cd", "pushd") and len(palavras) > 1:
            diretorio = os.path.normpath(os.path.join(diretorio, os.path.expanduser(palavras[1])))
        elif programa in ("bash", "sh", "zsh") and "-c" in palavras:
            interno = palavras[palavras.index("-c") + 1 :]
            if interno:
                motivos += analisar(interno[0], diretorio, negar, pushes, agente)
        elif programa == "gh" and palavras[1:2] == ["pr"] and palavras[2:3] in (["create"], ["edit"]):
            if COAUTORIA.search(comando) and achar_config(diretorio):
                negar.append(f"o corpo do PR leva coautoria (Generated with Claude Code). {SEM_COAUTORIA}")
        elif programa == "gh" and palavras[1:3] == ["pr", "merge"]:
            config = achar_config(diretorio)
            if config:
                motivos += analisar_merge(palavras[3:], diretorio, ler_protegidas(config))
        elif programa == "gh" and palavras[1:2] == ["api"] and any(
            p.endswith("/merge") for p in palavras
        ):
            if achar_config(diretorio):
                motivos.append("merge de PR pela API, que é decisão de quem revisa")
        elif programa == "git":
            alvo = diretorio
            i = 1
            while i < len(palavras) and palavras[i].startswith("-"):
                if palavras[i] == "-C" and i + 1 < len(palavras):
                    alvo = os.path.normpath(os.path.join(alvo, os.path.expanduser(palavras[i + 1])))
                i += 2 if palavras[i] in OPCOES_GIT_COM_VALOR else 1
            if agente and i < len(palavras):
                barrado = barrar_git(agente, palavras[i], palavras[i + 1 :])
                if barrado and achar_config(alvo):
                    negar.append(barrado)
            if i < len(palavras) and palavras[i] == "commit":
                if COAUTORIA.search(comando) and achar_config(alvo):
                    negar.append(f"a mensagem do commit leva coautoria (Co-Authored-By). {SEM_COAUTORIA}")
            elif i < len(palavras) and palavras[i] == "push":
                config = achar_config(alvo)
                if config:
                    mais, push = analisar_push(palavras[i + 1 :], alvo, ler_protegidas(config))
                    motivos += mais
                    if push is not None:
                        pushes.append(push)
    return motivos


def carregar_plano_py():
    """O `plano.py` da skill entregar, compilado da fonte, sem `.pyc`.

    Vem pelo caminho a partir desta pasta: nem o cwd nem o sys.path de quem roda o
    hook decidem qual arquivo é carregado. A fonte é compilada aqui, sem ler nem
    gravar o `__pycache__` da pasta do plugin.
    """
    with open(PLANO_PY, "rb") as arquivo:
        fonte = arquivo.read()
    modulo = types.ModuleType("fluxo_plano")
    modulo.__file__ = PLANO_PY
    exec(compile(fonte, PLANO_PY, "exec", dont_inherit=True), modulo.__dict__)
    return modulo


def ler_plano_aprovado(caminho, sha256):
    """O plano aprovado, validado pelo `plano.py`; levanta exceção se não vale.

    O arquivo é lido uma vez só: o SHA-256 é conferido (E9) e o plano validado
    sobre os mesmos bytes, para nada mudar entre a conferência e a leitura.
    """
    if not sha256:
        raise ValueError("sem FLUXO_PLANO_SHA256")
    # O_NONBLOCK: um FIFO no lugar do plano não trava o hook no open.
    descritor = os.open(caminho, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(descritor, "rb") as arquivo:
        if not stat.S_ISREG(os.fstat(arquivo.fileno()).st_mode):
            raise ValueError("o plano não é um arquivo comum")
        dados = arquivo.read(PLANO_TAMANHO_MAXIMO + 1)
    if len(dados) > PLANO_TAMANHO_MAXIMO:
        raise ValueError("plano grande demais")
    calculado = hashlib.sha256(dados).hexdigest().encode("ascii")
    if not hmac.compare_digest(calculado, sha256.strip().lower().encode("utf-8")):
        raise ValueError("o SHA-256 do plano não bate com FLUXO_PLANO_SHA256")
    plano_py = carregar_plano_py()
    plano = json.loads(dados.decode("utf-8"))
    erros = plano_py.validar_plano(plano)  # a mesma validação do ler_plano
    if erros:
        raise plano_py.PlanoInvalido(erros)
    return plano


def so_force_push(motivos, pushes):
    """Se os únicos motivos do comando são de force push, de um push só."""
    return (
        len(pushes) == 1
        and pushes[0]["so_forca"]
        and len(motivos) == len(pushes[0]["motivos"])
    )


def nome_de_branch_seguro(nome):
    """Nome simples de branch: sem `-` no começo, sem curinga, sem `refs/`."""
    return (
        bool(NOME_BRANCH.fullmatch(nome))
        and ".." not in nome
        and "//" not in nome
        and not nome.endswith(("/", ".", ".lock"))
        and not nome.startswith("refs/")
        and nome != "HEAD"
    )


def ler_config(diretorio):
    """O config efetivo como lista de `(chave, valor)`, ou None se não deu para ler.

    Lê pelo `git config --null --list` no diretório do comando: do repositório,
    global e do sistema, com os includes. `valor` é None numa chave sem `=`.
    """
    try:
        resultado = subprocess.run(
            ["git", "-C", diretorio, "config", "--null", "--list"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if resultado.returncode != 0 or resultado.stderr or not resultado.stdout.endswith("\0"):
        return None
    entradas = []
    for entrada in resultado.stdout[:-1].split("\0"):
        chave, quebra, valor = entrada.partition("\n")
        if "." not in chave.strip("."):
            return None
        entradas.append((chave, valor if quebra else None))
    return entradas


def chave_permitida(chave, valor):
    """Se a chave está no `CONFIG_PERMITIDO` e o valor segue a regra dela."""
    secao, _, resto = chave.partition(".")
    subsecao, ponto, nome = resto.rpartition(".")
    secao, nome = secao.lower(), nome.lower()
    for sub in (subsecao, "*") if ponto else (None,):
        for nome_ in (nome, "*"):
            regra = CONFIG_PERMITIDO.get((secao, sub, nome_))
            if regra is not None:
                return regra(valor)
    return False


def url_do_plano(url, repositorio):
    """Se a URL é `https://github.com/<dono>/<nome>` do plano, `.git` opcional."""
    if not url.startswith(PREFIXO_URL_GITHUB):
        return False
    resto = url[len(PREFIXO_URL_GITHUB):].lower()
    return resto in (repositorio.lower(), repositorio.lower() + ".git")


def hooks_executaveis(diretorio):
    """Se o diretório de hooks do repositório tem um executável (fora `.sample`).

    Verdadeiro também quando não deu para descobrir ou listar o diretório.
    """
    caminho = git(diretorio, "rev-parse", "--path-format=absolute", "--git-path", "hooks")
    if not caminho:
        return True
    try:
        nomes = os.listdir(caminho)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    for nome in nomes:
        arquivo = os.path.join(caminho, nome)
        if nome.endswith(".sample"):
            continue
        if os.path.isfile(arquivo) and os.access(arquivo, os.X_OK):
            return True
    return False


def config_sem_desvio(diretorio, repositorio):
    """Se o push vai para o repositório do plano sem rodar nada que o config escolhe.

    Exige uma `remote.origin.url` só, igual à URL https do GitHub do
    `repositorio` do plano, só chaves do `CONFIG_PERMITIDO` no config efetivo,
    cada uma com um valor que segue a regra dela, nenhum hook executável no
    repositório e nada de `AMBIENTE_DE_CONFIG`, `AMBIENTE_PROIBIDO` ou
    `AMBIENTE_DE_TLS` no ambiente do hook. Falso com erro, timeout ou saída
    inesperada.
    """
    if any(
        AMBIENTE_DE_CONFIG.fullmatch(nome)
        or nome in AMBIENTE_PROIBIDO
        or AMBIENTE_DE_TLS.fullmatch(nome)
        for nome in os.environ
    ):
        return False
    config = ler_config(diretorio)
    if config is None:
        return False
    if not all(chave_permitida(chave, valor) for chave, valor in config):
        return False
    urls = [valor for chave, valor in config if chave == f"remote.{REMOTO_LIBERADO}.url"]
    if len(urls) != 1 or urls[0] is None or not url_do_plano(urls[0], repositorio):
        return False
    return not hooks_executaveis(diretorio)


def destinos_explicitos(refspecs):
    """Branches de destino de refspecs `<origem>:<branch>`, ou None se algum não é.

    O destino vale como `<branch>` ou `refs/heads/<branch>`; sem `:`, sem origem,
    `HEAD`, `@` ou outra ref, o destino depende do config ou da branch atual.
    """
    destinos = set()
    for refspec in refspecs:
        origem, dois_pontos, destino = refspec.partition(":")
        branch = destino.removeprefix("refs/heads/")
        if not (dois_pontos and origem and nome_de_branch_seguro(branch)):
            return None
        destinos.add(branch)
    return destinos


def branches_liberadas(comando, push, plano):
    """Branches do force push que o plano libera, ou lista vazia se não bate.

    Libera só um `git push` sozinho, sem nada que o shell interprete, para o
    `origin`, com refspecs de destino explícito e
    `--force-with-lease=<branch>:<de>` para cada destino e nenhuma outra forma de
    forçar, sem apagar, cada destino uma `branch` de uma ação `force_push` do plano
    com esse `de`, fora das protegidas do fluxo.yml e da base e da produção do
    `estado` do plano, para o `origin` do `repositorio` do plano, num repositório cujo config,
    hooks e ambiente não desviam o push nem rodam nada nele.
    """
    if any(c in CARACTERES_DO_SHELL for c in comando):
        return []
    if shlex.split(comando)[:2] != ["git", "push"]:
        return []
    if push["forca"]:
        return []
    for opcao in push["opcoes"]:
        if opcao not in OPCOES_PUSH_LIBERADAS and not opcao.startswith("--force-with-lease="):
            return []
    if len(push["posicionais"]) < 2 or push["posicionais"][0] != REMOTO_LIBERADO:
        return []
    if destinos_explicitos(push["posicionais"][1:]) != set(push["destinos"]):
        return []
    # A base e a produção do plano estão presas pelo hash; o fluxo.yml, não.
    protegidas = set(push["protegidas"]) | {
        plano["estado"]["base"], plano["estado"]["producao"]
    }
    aprovados = {}  # branch -> os `de` das ações force_push dela
    for acao in plano["acoes"]:
        if acao["tipo"] == "force_push":
            aprovados.setdefault(acao["branch"], set()).add(acao["de"])
    leases = {}
    for branch, de in push["leases"]:
        if leases.setdefault(branch, de) != de:
            return []
    destinos = push["destinos"]
    if not destinos or set(leases) != set(destinos):
        return []
    for destino, apaga in destinos.items():
        if apaga or not nome_de_branch_seguro(destino):
            return []
        if protegida(destino, protegidas):
            return []
        if leases[destino] not in aprovados.get(destino, set()):
            return []
    if not config_sem_desvio(push["diretorio"], plano["repositorio"]):
        return []
    return sorted(destinos)


def main():
    entrada = json.load(sys.stdin)
    comando = (entrada.get("tool_input") or {}).get("command") or ""
    agente = subagente_do_fluxo(entrada)
    arriscado = re.search(r"\b(push|merge)\b", comando) or COAUTORIA.search(comando)
    if not arriscado and not (agente and re.search(r"\b(git|gh)\b", comando)):
        return
    cwd = entrada.get("cwd") or os.getcwd()
    negar = []
    pushes = []
    try:
        motivos = analisar(comando, cwd, negar, pushes, agente)
    except Exception as erro:  # comando que não deu para analisar: pergunte
        if not arriscado:  # só um subagente lendo: não pare a execução por isso
            return
        motivos = [f"não consegui analisar o comando ({erro})"]
        pushes = []
    liberadas = []
    plano_aprovado = os.environ.get("FLUXO_PLANO_APROVADO")
    if plano_aprovado and not negar and motivos and so_force_push(motivos, pushes):
        try:
            plano = ler_plano_aprovado(plano_aprovado, os.environ.get("FLUXO_PLANO_SHA256", ""))
        except Exception:  # sem hash, hash diferente, não abre ou não valida
            motivos.append("plano aprovado inválido")
        else:
            try:
                liberadas = branches_liberadas(comando, pushes[0], plano)
            except Exception:  # na dúvida, pergunte como hoje
                liberadas = []
    if negar:
        decisao = "deny"
        razao = "; ".join(dict.fromkeys(negar))
    elif liberadas:
        decisao = "allow"
        razao = "; ".join(f"force push de `{branch}` aprovado no plano" for branch in liberadas)
    elif motivos:
        decisao = "ask"
        razao = "; ".join(dict.fromkeys(motivos))
    else:
        return
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decisao,
                    "permissionDecisionReason": f"fluxo: {razao}.",
                }
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
