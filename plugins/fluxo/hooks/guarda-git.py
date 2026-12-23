"""Hook PreToolUse do fluxo: pede confirmação antes de push e merge arriscados.

Vale só em repositórios com `.claude/fluxo.yml`. Pede confirmação da pessoa
(`permissionDecision: ask`) quando um comando Bash:

- faz `gh pr merge` de um PR cuja base é uma branch protegida, cuja base não deu
  para descobrir (pelo `gh pr view`) ou com `--admin`. O merge numa branch que não
  é protegida (a de integração de um grupo, onde o `/fluxo:implementar` faz o merge
  das specs) passa;
- faz pela API (`gh api`, REST ou graphql) um merge, que sempre pergunta, ou uma
  mudança numa branch protegida ou que não dá para saber qual é;
- faz `git push` para uma branch protegida, inclusive apagando a branch, ou para um
  destino que só o shell sabe (`$BRANCH` que o comando não define);
- faz force push (`-f`, `--force*`, `+refspec`) ou `--all`, `--mirror`, `--prune`.

As branches protegidas são a `git.base`, a `git.producao` (`main` e `master` se as
duas estão vazias) e as de `git.protegidas`, cujos itens podem ser padrões
`fnmatch` (`release/*`).

E nega (`permissionDecision: deny`) o `git commit`, o `git merge` e o `gh pr
create`/`edit`/`merge` cujo texto, no comando ou no arquivo do `-F`, leva coautoria:
uma linha `Co-Authored-By: Nome <e-mail>`, "Generated with Claude Code" e as outras
formas do `COAUTORIA`. No fluxo, nada sai com coautoria.

Nega também, só nos subagentes do fluxo (o `agent_type` que o Claude Code manda ao
hook), o que a definição de cada um proíbe:

- `implementador` e `corretor`: push, `pull`, criar, trocar, mover ou apagar branch,
  `rebase`, `reset`, `merge` (o corretor pode `git merge origin/<alvo>`), `clean`,
  `stash` e `worktree`, e toda escrita no GitHub pelo `gh`;
- `revisor` e `auditor`: tudo no git que não está em `GIT_QUE_LE`, e a escrita no
  GitHub. O `revisor` pode `gh pr comment`, do `--comentar`.

Na sessão principal nada disso vale: ela é quem cuida de branch, push e PR.

O resto passa sem saída, e a permissão segue o fluxo normal do Claude Code. É uma
grade de proteção, não uma barreira de segurança: a análise do comando é de
melhor esforço e erra para o lado de perguntar. O `Leitor` entende o shell que um
agente costuma escrever (várias linhas, `if`, laço, subshell, `$(…)`, heredoc,
`timeout`, `xargs`, `bash -c`) e a `Analise` acompanha o `cd`, as variáveis e o
`git switch` do próprio comando, com todos os casos possíveis quando um deles pode não
ter acontecido (`if`, laço, `;` em vez de `&&`). Um alias do git, um script e o que outro programa
roda por conta própria ficam de fora.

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
import time
import types
from functools import lru_cache

# O hook tem 30 s (hooks.json); a análise e as consultas ao GitHub param antes, para ele
# responder: um hook que estoura o tempo não pergunta.
FIM_DO_PRAZO = time.monotonic() + 20
OPCOES_GIT_COM_VALOR = {
    "-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--super-prefix",
}
OPCOES_PUSH_COM_VALOR = {"--repo", "-o", "--push-option", "--receive-pack", "--exec"}
OPCOES_MERGE_COM_VALOR = {
    "-t", "--subject", "-b", "--body", "-F", "--body-file", "-A", "--author-email",
    "--match-head-commit",
}
PADRAO_PROTEGIDAS = {"main", "master"}
YAML_VAZIO = {"", "~", "null", "Null", "NULL"}
# A mesma regex do `RE_COAUTORIA` do scripts/checar.py do repositório do plugin. Só a
# linha com quem assina: citar `Co-Authored-By` sem ninguém depois (num `grep` que a
# tira) não conta.
COAUTORIA = re.compile(
    r"co-authored-by[ \t]*[:=][^\n<]*<[^>\n]*@[^>\n]*>"
    r"|co-authored-by[ \t]*[:=][ \t]*(?:claude|anthropic)\b"
    r"|assisted-by[ \t]*[:=][ \t]*claude\b"
    r"|claude-session:[ \t]*https?://"
    r"|generated (?:with|by) \W{0,3}claude code",
    re.IGNORECASE,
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
    "pull": "ele faz merge ou rebase na branch, que é de quem chamou você",
    "branch": "criar, mover e apagar branch é de quem chamou você",
    "update-ref": "as branches são de quem chamou você",
    "symbolic-ref": "as branches são de quem chamou você",
    "fetch": "`<origem>:<destino>` muda uma branch local; use `git fetch origin`",
}
# Os que só escrevem com certos argumentos, que o `muda_ref_ou_config` confere.
GIT_QUE_ORA_LE = {"worktree", "stash", "branch", "symbolic-ref", "fetch"}
# O que os subagentes de só leitura podem rodar: o resto do git é negado a eles.
GIT_QUE_LE = {
    "annotate", "blame", "cat-file", "check-attr", "check-ignore", "check-ref-format",
    "cherry", "config", "count-objects", "describe", "diff", "diff-files", "diff-index",
    "diff-tree", "for-each-ref", "fsck", "grep", "help", "interpret-trailers", "lfs", "log",
    "ls-files", "ls-remote", "ls-tree", "merge-base", "merge-tree", "name-rev", "notes",
    "patch-id", "range-diff", "reflog", "remote", "rev-list", "rev-parse", "shortlog",
    "show", "show-branch", "show-ref", "status", "stripspace", "submodule", "tag", "var",
    "verify-commit", "verify-tag", "version", "whatchanged",
}
OPCOES_BRANCH_QUE_ESCREVE = (
    "-d", "-D", "-m", "-M", "-c", "-C", "-f", "-u", "-t", "--delete", "--move", "--copy",
    "--force", "--set-upstream-to", "--unset-upstream", "--track", "--edit-description",
    "--create-reflog",
)
OPCOES_DE_LISTA = (
    "-l", "--list", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at",
    "--show-current",
)
OPCOES_CONFIG_QUE_LE = (
    "-l", "--list", "--get", "--get-all", "--get-regexp", "--get-urlmatch", "--get-color",
    "--get-colorbool",
)
# Opções que gravam arquivo ou rodam um programa num comando que só lê.
OPCOES_GIT_QUE_ESCREVEM = (
    "--output", "--output-directory", "--upload-pack", "--exec", "--ext-diff",
    "--open-files-in-pager", "--in-place",
)
CONFIG_QUE_RODA = re.compile(
    r"(alias|filter|credential|gpg|protocol|uploadpack|include|includeif)\."
    r"|core\.(sshcommand|editor|fsmonitor|hookspath|gitproxy|askpass|pager=(?!cat$|$))"
    r"|pager\.|diff\..*(external|command|textconv)",
    re.IGNORECASE,
)
OPCOES_GIT_MERGE_COM_VALOR = {"-m", "-F", "--file", "-s", "--strategy", "-X", "--strategy-option"}
# Grupos do `gh` que só leem; nos outros, só as ações de `LEITURA_GH` passam.
GRUPOS_GH_QUE_LEEM = {"browse", "completion", "help", "search", "status", "version"}
LEITURA_GH = {
    "check", "checks", "clone", "diff", "download", "field-list", "get", "item-list", "list",
    "status", "verify", "view", "watch",
}
CAMPOS_GH_API = ("-f", "-F", "--field", "--raw-field", "--input")
OPCOES_GH_API_COM_VALOR = CAMPOS_GH_API + (
    "-X", "--method", "-H", "--header", "-q", "--jq", "-t", "--template", "-p", "--preview",
    "--cache", "--hostname",
)
# Mutations do GitHub que fazem merge ou mudam uma branch.
MUTATION_ARRISCADA = re.compile(
    r"merge(PullRequest|Branch)|enablePullRequestAutoMerge|enqueuePullRequest"
    r"|(update|delete)Refs?\b|createCommitOnBranch"
)
# O que segue o `git` ou o `gh` atrás de um programa que o hook não conhece.
CONHECIDOS = {
    "git": set(GIT_DO_ORQUESTRADOR) | GIT_QUE_LE | {"add", "commit"},
    "gh": {"api", "issue", "label", "pr", "release", "repo", "run", "secret", "workflow"},
}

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
        encoding="utf-8",
        errors="replace",
        timeout=5,
    )
    return resultado.stdout.strip() if resultado.returncode == 0 else ""


@lru_cache(maxsize=None)
def raiz(diretorio):
    """A raiz do repositório, para o mesmo valer em qualquer pasta dele."""
    return git(diretorio, "rev-parse", "--show-toplevel") or diretorio


@lru_cache(maxsize=None)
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
    (`[staging, release/*]`), em uma ou mais linhas, lista em bloco (`- staging`) ou um
    valor só. O YAML dessas chaves que ele não sabe ler levanta ValueError, que vira
    pergunta: seguir sem elas deixaria a branch sem proteção.
    """
    with open(caminho, encoding="utf-8-sig") as arquivo:
        linhas = [re.sub(r"(^|\s)#.*$", "", linha.rstrip("\r\n")) for linha in arquivo]
    linhas = [linha for linha in linhas if linha.strip()]
    secao = None
    recuo_da_secao = None  # o das chaves diretas da seção: as de dentro delas não contam
    valores = {}
    extras = []
    recuo_lista = None  # recuo de `protegidas:` enquanto a lista em bloco segue
    i = 0
    while i < len(linhas):
        linha = linhas[i]
        i += 1
        recuo = len(linha) - len(linha.lstrip())
        if recuo_lista is not None:
            item = re.match(r"\s*-(\s.*|)$", linha)
            if item and recuo >= recuo_lista:
                extras.append(item.group(1))
                continue
            recuo_lista = None
        par = re.match(r"\s*([\"']?)([\w-]+)\1\s*:(?:\s+(.*))?$", linha)
        chave = par.group(2) if par else ""
        valor = (par.group(3) or "").strip() if par else ""
        if not recuo:
            secao = chave
            recuo_da_secao = None
            if chave == "git" and valor not in YAML_VAZIO:
                raise ValueError("não sei ler o `git:` do fluxo.yml numa linha só")
            continue
        if recuo_da_secao is None:
            recuo_da_secao = recuo
        if secao != "git" or recuo != recuo_da_secao:
            continue
        if chave not in ("base", "producao", "protegidas"):
            continue
        if chave == "protegidas" and valor.startswith("["):
            while not valor.endswith("]"):
                if i >= len(linhas):
                    raise ValueError("falta o `]` das `git.protegidas` do fluxo.yml")
                valor += " " + linhas[i].strip()
                i += 1
            extras += valor.strip("[]").split(",")
        elif valor[:1] in tuple("[{&*!|>"):
            raise ValueError(f"não sei ler o `git.{chave}` do fluxo.yml")
        elif chave == "protegidas":
            if valor in YAML_VAZIO:
                recuo_lista = recuo
            else:
                extras.append(valor)
        elif valor not in YAML_VAZIO:
            valores[chave] = valor.strip("'\"")
    protegidas = (set(valores.values()) - {""}) or set(PADRAO_PROTEGIDAS)
    return protegidas | ({item.strip().strip("'\"") for item in extras} - YAML_VAZIO)


def protegida(branch, protegidas):
    """Se a branch está em `protegidas`, pelo nome ou por um padrão `fnmatch`."""
    return bool(branch) and any(fnmatch.fnmatchcase(branch, item) for item in protegidas)


# ------------------------------------------------------------ leitura do comando
#
# Um leitor pequeno do shell: separa comandos, palavras, redirecionamentos, heredocs,
# subshells e substituições. Não roda nada nem cobre o shell inteiro; o que não dá
# para ler levanta ValueError, que vira pergunta.

SEPARA_PALAVRA = set(" \t\n;&|()<>")
NOME_DE_VARIAVEL = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
OPERADOR = re.compile(r"<<<|<<-|<<|<>|<&|>>|>\||>&|[<>]")
LIGADOR = re.compile(r"&&|\|\||;;&|;;|;&|\|&|[;&|]")
CHAVES_LITERAIS = re.compile(r"\{[A-Za-z0-9_-]+\}")
ATRIBUICAO = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\+?=")


class Comando:
    """Um comando simples: as palavras e o que ele lê da entrada.

    Uma palavra é uma lista de partes `(tipo, valor, cru, citada)`: `texto` (o valor é
    o texto), `variavel` (o nome), `comando` (a sequência de um `$(…)`) ou `incerta`
    (glob, chaves, `${x:-y}`…, que só o shell sabe em que viram). `entradas` são os
    textos que chegam pela entrada (heredoc e here-string), `dentro` as sequências que
    rodam por causa dele fora das palavras (num heredoc, num redirecionamento). `antes`
    é o ligador com o comando anterior, `funcao` diz que ele abre o corpo de uma função,
    `expande` que o shell troca os `$` do heredoc, e `grava` que a saída vai para um arquivo, e `trecho` é onde ele está no texto.
    """

    def __init__(self, antes=";"):
        self.antes = antes
        self.palavras = []
        self.entradas = []
        self.dentro = []
        self.funcao = False
        self.expande = False
        self.grava = False
        self.trecho = None


class Subshell:
    def __init__(self, sequencia, antes=";"):
        self.sequencia = sequencia
        self.antes = antes


class Leitor:
    def __init__(self, texto):
        self.texto = texto
        self.i = 0
        self.heredocs = []  # os que esperam o corpo: (comando, fim, tira_tab, citado)

    def olhar(self, quantos=1):
        return self.texto[self.i : self.i + quantos]

    def sequencia(self, fecha=False):
        """Os comandos até o fim do texto ou, com `fecha`, até o `)` que a fecha."""
        itens = []
        atual = Comando()
        casos = 0  # `case` abertos: neles, `padrão)` não fecha nada
        comeco = self.i

        def terminar(ligador=None):
            """Fecha o comando atual; `ligador` é o que vem antes do próximo."""
            nonlocal atual, casos, comeco
            if atual.palavras or atual.entradas or atual.dentro:
                itens.append(atual)
                atual.trecho = (comeco, self.i)
                primeira = texto_puro(atual.palavras[0]) if atual.palavras else ""
                casos += (primeira == "case") - (primeira == "esac")
                atual = Comando(ligador or ";")
            else:  # uma quebra de linha depois de `&&` não o desfaz
                funcao = atual.funcao
                atual = Comando(ligador or atual.antes)
                atual.funcao = funcao
            comeco = self.i

        while self.i < len(self.texto):
            c = self.olhar()
            if c in " \t\r":
                self.i += 1
            elif self.olhar(2) == "\\\n":
                self.i += 2
            elif c == "\n":
                self.i += 1
                terminar()
                self.ler_heredocs()
            elif c == "#":
                while self.i < len(self.texto) and self.olhar() != "\n":
                    self.i += 1
            elif self.olhar(2) == "&>":
                self.i += 1
                self.redirecionar(atual)
            elif c in ";&|":
                ligador = LIGADOR.match(self.texto, self.i).group(0)
                terminar(ligador)
                self.i += len(ligador)
            elif c == "(":
                if self.olhar(2) == "((" and not atual.palavras:
                    self.i += 2
                    atual.dentro += self.aritmetica()
                    continue
                self.i += 1
                vazio = re.compile(r"\s*\)").match(self.texto, self.i)
                if atual.palavras and vazio:
                    self.i = vazio.end()  # `nome()`: função
                    atual = Comando(atual.antes)
                    atual.funcao = True
                    continue
                dentro = self.sequencia(fecha=True)
                if atual.palavras and texto_puro(atual.palavras[-1]).endswith("="):
                    atual.palavras[-1].append(("incerta", "", "(…)", False))  # vetor
                else:
                    terminar()
                    itens.append(Subshell(dentro, atual.antes))
                    atual = Comando()
            elif c == ")":
                self.i += 1
                primeira = texto_puro(atual.palavras[0]) if atual.palavras else ""
                esac = primeira == "esac"
                terminar()
                if fecha and (not casos or esac):
                    return itens
            elif c in "<>":
                self.redirecionar(atual)
            else:
                inicio = self.i
                palavra = self.palavra()
                if self.olhar() in ("<", ">") and self.texto[inicio : self.i].isdigit():
                    continue  # o número de `2>`
                if palavra:
                    atual.palavras.append(palavra)
        terminar()
        if fecha:
            raise ValueError("falta fechar um `(`")
        if self.heredocs:
            raise ValueError("heredoc sem corpo")
        return itens

    def redirecionar(self, comando):
        """Lê `>`, `<`, `>>`, `<<`… e o alvo; não entram nas palavras."""
        if self.olhar(2) in ("<(", ">("):
            self.i += 2
            comando.palavras.append(
                [("comando", self.sequencia(fecha=True), "<(…)", True)]
            )
            return
        operador = OPERADOR.match(self.texto, self.i).group(0)
        self.i += len(operador)
        while self.olhar() in (" ", "\t"):
            self.i += 1
        if operador in ("<<", "<<-"):
            inicio = self.i
            fim = texto_puro(self.palavra())
            citado = any(c in self.texto[inicio : self.i] for c in "'\"\\")
            if not fim:
                raise ValueError("heredoc sem delimitador")
            self.heredocs.append((comando, fim, operador == "<<-", citado))
            return
        if self.olhar() in SEPARA_PALAVRA and self.olhar(2) not in ("<(", ">("):
            return  # `2>&` no fim, ou um redirecionamento que o shell recusaria
        if self.olhar(2) in ("<(", ">("):
            self.i += 2
            comando.dentro.append(self.sequencia(fecha=True))
            return
        alvo = self.palavra()
        if operador == "<<<":
            comando.entradas.append(alvo)
            return
        if ">" in operador and texto_puro(alvo) not in ("/dev/null", "1", "2", "-"):
            comando.grava = True
        comando.dentro += [parte[1] for parte in alvo if parte[0] == "comando"]

    def ler_heredocs(self):
        """O corpo de cada heredoc pendente, que começa na linha em que o leitor está."""
        pendentes, self.heredocs = self.heredocs, []
        for comando, fim, tira_tab, citado in pendentes:
            linhas = self.texto[self.i :].split("\n")
            normal = [linha.lstrip("\t") if tira_tab else linha for linha in linhas]
            normal = [linha.rstrip("\r") for linha in normal]
            if fim in normal:
                n = normal.index(fim)
                resto = len(linhas[n])
            else:
                # Na substituição, o bash aceita `FIM)`: o `)` continua para o leitor.
                achadas = [
                    k for k, linha in enumerate(normal)
                    if re.fullmatch(re.escape(fim) + r"\s*\).*", linha)
                ]
                if not achadas:
                    raise ValueError(f"heredoc sem a linha `{fim}`")
                n = achadas[0]
                resto = linhas[n].index(fim) + len(fim)
            corpo = "\n".join(normal[:n])
            self.i += sum(len(linha) + 1 for linha in linhas[:n]) + resto
            comando.entradas.append([("texto", corpo, corpo, True)])
            if not citado:
                comando.expande = True
                try:
                    partes = Leitor(corpo).citado(fim=None)
                except ValueError:
                    continue
                comando.dentro += [parte[1] for parte in partes if parte[0] == "comando"]

    def aritmetica(self):
        """Pula `((…))` depois de aberto; devolve as substituições de dentro."""
        nivel = 2
        dentro = []
        while nivel:
            if self.i >= len(self.texto):
                raise ValueError("falta fechar um `((`")
            if self.olhar(2) == "$(" and self.olhar(3) != "$((":
                self.i += 2
                dentro.append(self.sequencia(fecha=True))
                continue
            nivel += {"(": 1, ")": -1}.get(self.olhar(), 0)
            self.i += 1
        return dentro

    def expansao(self, citada):
        """O que começa num `$` ou numa crase, como uma lista de partes."""
        inicio = self.i

        def cru():
            return self.texto[inicio : self.i]

        if self.olhar() == "`":
            fim = self.i + 1
            while fim < len(self.texto) and self.texto[fim] != "`":
                fim += 2 if self.texto[fim] == "\\" else 1
            if fim >= len(self.texto):
                raise ValueError("falta fechar uma crase")
            dentro = re.sub(r"\\([\\`$])", r"\1", self.texto[self.i + 1 : fim])
            self.i = fim + 1
            return [("comando", Leitor(dentro).sequencia(), cru(), citada)]
        if self.olhar(3) == "$((":
            self.i += 3
            dentro = self.aritmetica()
            return [("incerta", "", cru(), citada)] + [
                ("comando", d, "", citada) for d in dentro
            ]
        if self.olhar(2) == "$(":
            self.i += 2
            dentro = self.sequencia(fecha=True)
            return [("comando", dentro, cru(), citada)]
        if self.olhar(2) == "${":
            self.i += 2
            partes = []
            while self.olhar() != "}":
                if self.i >= len(self.texto):
                    raise ValueError("falta fechar um `${`")
                if self.olhar() == "\\":
                    self.i += 2
                elif self.olhar() in "$`" and self.olhar(2) != "$}":
                    partes += [p for p in self.expansao(citada) if p[0] == "comando"]
                else:
                    self.i += 1
            self.i += 1
            nome = NOME_DE_VARIAVEL.fullmatch(cru()[2:-1])
            if nome:
                return [("variavel", nome.group(0), cru(), citada)]
            return [("incerta", "", cru(), citada)] + partes
        self.i += 1
        nome = NOME_DE_VARIAVEL.match(self.texto, self.i)
        if nome:
            self.i = nome.end()
            return [("variavel", nome.group(0), cru(), citada)]
        if self.olhar() and self.olhar() in "0123456789@*#?$!-":
            self.i += 1
            return [("incerta", "", cru(), citada)]
        return [("texto", "$", "$", citada)]

    def citado(self, fim='"'):
        """As partes de um texto entre aspas duplas; com `fim` None, até o fim."""
        partes = []
        texto = []

        def guardar():
            if texto:
                partes.append(("texto", "".join(texto), "".join(texto), True))
                texto.clear()

        while self.olhar() != fim:
            c = self.olhar()
            if not c:
                if fim is None:
                    break
                raise ValueError("falta fechar aspas")
            if c == "\\" and self.olhar(2)[1:] in tuple('$`"\\\n'):
                texto.append(self.olhar(2)[1:].replace("\n", ""))
                self.i += 2
            elif c in "$`":
                guardar()
                partes += self.expansao(True)
            else:
                texto.append(c)
                self.i += 1
        self.i += 1
        guardar()
        return partes or [("texto", "", "", True)]

    def palavra(self):
        """As partes de uma palavra, até um espaço ou operador fora de aspas."""
        partes = []
        while self.i < len(self.texto) and self.olhar() not in SEPARA_PALAVRA:
            c = self.olhar()
            if self.olhar(2) == "\\\n":
                self.i += 2
            elif c == "\\":
                partes.append(("texto", self.olhar(2)[1:], self.olhar(2)[1:], True))
                self.i += 2
            elif c == "'" or self.olhar(2) == "$'":
                ansi = c == "$"
                fim = self.i = self.i + (2 if ansi else 1)
                while fim < len(self.texto) and self.texto[fim] != "'":
                    fim += 2 if ansi and self.texto[fim] == "\\" else 1
                if fim >= len(self.texto):
                    raise ValueError("falta fechar aspas")
                texto = self.texto[self.i : fim]
                if ansi:
                    simples = {"n": "\n", "t": "\t"}
                    texto = re.sub(
                        r"\\(.)", lambda m: simples.get(m.group(1), m.group(1)), texto, flags=re.S
                    )
                partes.append(("texto", texto, texto, True))
                self.i = fim + 1
            elif c == '"' or self.olhar(2) == '$"':
                self.i += 1 if c == '"' else 2
                partes += self.citado()
            elif c in "$`":
                partes += self.expansao(False)
            elif c == "{" and CHAVES_LITERAIS.match(self.texto, self.i):
                # Sem `,` nem `..`, o shell não expande: `{owner}`, `@{u}`.
                texto = CHAVES_LITERAIS.match(self.texto, self.i).group(0)
                partes.append(("texto", texto, texto, False))
                self.i += len(texto)
            elif c in "*?[{":
                partes.append(("incerta", "", c, False))
                self.i += 1
            else:
                inicio = self.i
                while self.i < len(self.texto) and (
                    self.olhar() not in SEPARA_PALAVRA and self.olhar() not in "\\'\"$`*?[{"
                ):
                    self.i += 1
                texto = self.texto[inicio : self.i]
                partes.append(("texto", texto, texto, False))
        return partes


def texto_puro(partes):
    """A palavra como está escrita, sem as aspas."""
    return "".join(parte[2] for parte in partes)


class Palavra(str):
    """Uma palavra já resolvida; `incerta` se só o shell sabe em que ela vira."""

    incerta = False

    @classmethod
    def nova(cls, texto, incerta):
        palavra = cls(texto)
        palavra.incerta = incerta
        return palavra


class Estado:
    """Onde o comando está: o diretório, as variáveis e a branch de cada repositório.

    `incerto` diz que o diretório não deu para descobrir (`cd "$X"`, uma pasta que o
    próprio comando cria): `diretorio` é então o último conhecido. Um comando que pode ou
    não rodar, ou que pode falhar, deixa mais de um estado possível (`Analise.percorrer`).
    """

    def __init__(self, diretorio):
        self.diretorio = diretorio
        self.incerto = False
        self.anterior = None  # o `(diretorio, incerto)` de `cd -`
        self.pilha = []  # do `pushd`
        self.variaveis = {
            nome: os.environ[nome] for nome in ("HOME", "CLAUDE_PROJECT_DIR") if nome in os.environ
        }
        self.branches = {}  # raiz do repositório -> branch depois de um `git switch` no comando
        # (raiz, branch criada no comando) -> as branches que ela pode seguir; None é a
        # que o git disser.
        self.upstreams = {}
        self.bases = []  # as de `gh pr edit --base` no comando

    def copia(self):
        """Outro diretório e outras variáveis, com as mesmas branches e bases."""
        outro = Estado(self.diretorio)
        outro.__dict__.update(self.__dict__)
        outro.pilha = list(self.pilha)
        outro.variaveis = dict(self.variaveis)
        return outro

    def separado(self, do_repositorio=None):
        """Um estado à parte; as branches e as bases vêm de `do_repositorio`, se houver."""
        outro = self.copia()
        fonte = do_repositorio or self
        outro.branches = dict(fonte.branches)
        outro.upstreams = dict(fonte.upstreams)
        outro.bases = list(fonte.bases)
        return outro

    def lugar(self):
        return (self.diretorio, self.incerto, self.anterior, tuple(self.pilha))

    def repositorio(self):
        return (dict(self.branches), dict(self.upstreams), list(self.bases))

    def junto(self, outro):
        """Um estado que vale pelos dois: o que difere fica incerto, e o que só pode dar
        mais motivo para perguntar (bases, upstreams) soma."""
        novo = self.separado()
        novo.incerto = self.incerto or outro.incerto
        if self.anterior != outro.anterior:
            novo.anterior = None
        if self.pilha != outro.pilha:
            fundo = max(len(self.pilha), len(outro.pilha))
            novo.pilha = [(self.diretorio, True)] * fundo
        for nome in {**self.variaveis, **outro.variaveis}:
            if self.variaveis.get(nome) != outro.variaveis.get(nome):
                novo.variaveis[nome] = None
        for onde in {**self.branches, **outro.branches}:
            tem = [e.branches.get(onde, branch_atual(onde)) for e in (self, outro)]
            novo.branches[onde] = tem[0] if tem[0] == tem[1] else None
        for chave in {**self.upstreams, **outro.upstreams}:
            novo.upstreams[chave] = tuple(dict.fromkeys(
                self.upstreams.get(chave, (None,)) + outro.upstreams.get(chave, (None,))
            ))
        novo.bases = list(dict.fromkeys(self.bases + outro.bases))
        return novo

    def atribuir(self, nome, valor):
        """Guarda a variável. Mudada para outro valor, ela passa a ser incerta: o hook
        não sabe qual das atribuições roda (`if`, laço)."""
        novo = None if valor.incerta else str(valor)
        if nome in self.variaveis and self.variaveis[nome] != novo:
            novo = None
        self.variaveis[nome] = novo

    def ir(self, destino):
        antes = (self.diretorio, self.incerto)
        if destino == "-":
            self.diretorio, self.incerto = self.anterior or (self.diretorio, True)
        else:
            caminho = os.path.normpath(os.path.join(self.diretorio, os.path.expanduser(destino)))
            if destino.incerta or not os.path.isdir(caminho):
                self.incerto = True
            else:
                # Um caminho relativo a um diretório incerto continua incerto.
                self.incerto = self.incerto and not os.path.isabs(os.path.expanduser(destino))
                self.diretorio = caminho
        self.anterior = antes

    def branch(self, diretorio):
        """A branch atual, "" sem branch (HEAD destacado) ou None se não dá para saber."""
        if self.incerto:
            return None
        if raiz(diretorio) in self.branches:
            return self.branches[raiz(diretorio)]
        return branch_atual(diretorio)


def unir(*listas):
    """Os estados possíveis, sem repetir: um para cada lugar e branch.

    Passando do `MAXIMO_DE_ESTADOS`, fica um por diretório, com a branch incerta: o push
    com destino escrito segue conferido como antes, e o da branch atual pergunta.
    """
    estados = [estado for lista in listas for estado in lista]

    def agrupar(chave_de):
        unicos = {}
        for estado in estados:
            chave = chave_de(estado)
            igual = unicos.get(chave)
            if igual is None or igual is estado:
                unicos[chave] = estado
            elif (igual.variaveis, igual.repositorio()) != (
                estado.variaveis, estado.repositorio()
            ):
                unicos[chave] = igual.junto(estado)
        return list(unicos.values())

    estados = agrupar(lambda e: (e.lugar(), tuple(sorted(
        e.branches.items(), key=lambda par: (par[0], par[1] or "")
    ))))
    if len(estados) > MAXIMO_DE_ESTADOS:
        estados = agrupar(lambda e: (e.diretorio, e.incerto))
    if len(estados) > MAXIMO_DE_ESTADOS:
        raise ValueError("comando com caminhos possíveis demais")
    return estados


def resolver(partes, estado):
    """As palavras em que uma palavra do comando vira, com o que dá para saber dela."""
    palavras = []
    texto = ""
    incerta = False
    vazia = False  # uma palavra vazia só fica se tem aspas: `""`, e não `$NADA`
    for tipo, valor, cru, citada in partes:
        vazia = vazia or citada or tipo != "variavel"
        if tipo == "variavel":
            valor = estado.variaveis.get(valor)
        elif tipo == "comando":
            valor = resposta_conhecida(valor, estado)
        elif tipo == "incerta":
            valor = None
        if valor is None:
            texto += cru
            incerta = True
        elif tipo == "texto" or citada or not re.search(r"\s", valor):
            texto += valor
        else:  # variável sem aspas: o shell a separa nos espaços
            pedacos = valor.split()
            if valor[0].isspace() and texto:
                palavras.append(Palavra.nova(texto, incerta))
                texto, incerta = "", False
            for pedaco in pedacos[:-1]:
                palavras.append(Palavra.nova(texto + pedaco, incerta))
                texto, incerta = "", False
            texto += pedacos[-1] if pedacos else ""
    if texto or vazia:
        palavras.append(Palavra.nova(texto, incerta))
    return palavras


def resposta_conhecida(sequencia, estado):
    """O que um `$(…)` responde, para as consultas comuns; None para as outras."""
    if len(sequencia) != 1 or not isinstance(sequencia[0], Comando) or estado.incerto:
        return None
    comando = tuple(texto_puro(palavra) for palavra in sequencia[0].palavras)
    if comando == ("cat",) and len(sequencia[0].entradas) == 1:  # `$(cat <<'EOF' …)`
        entrada = sequencia[0].entradas[0]
        if len(entrada) == 1 and entrada[0][0] == "texto" and not (
            sequencia[0].expande and re.search(r"[$`\\]", entrada[0][1])
        ):
            return entrada[0][1].rstrip("\n")
        return None
    if comando in (
        ("git", "branch", "--show-current"),
        ("git", "rev-parse", "--abbrev-ref", "HEAD"),
        ("git", "symbolic-ref", "--short", "HEAD"),
        ("git", "symbolic-ref", "--short", "-q", "HEAD"),
    ):
        return estado.branch(estado.diretorio) or None
    if comando == ("git", "rev-parse", "--show-toplevel"):
        return git(estado.diretorio, "rev-parse", "--show-toplevel") or None
    if comando == ("pwd",):
        return estado.diretorio
    return None


MAXIMO_DE_ESTADOS = 16
SE_NAO_RODAR = (
    ", se o `cd` ou o `git switch` de antes não rodar ou falhar (encadeie com `&&`)"
)
# Ligadores que rodam o comando num subshell, ou perdem o resultado dele.
DE_CANO = {"|", "|&"}
BUSCAS = {"grep", "egrep", "fgrep", "rg", "ag"}
# Palavras do shell que vêm antes de um comando.
RESERVADAS = {"if", "then", "elif", "else", "while", "until", "do", "!", "{", "}", "fi", "done"}
# Programas que rodam outro: as opções que levam um valor à parte e quantos argumentos
# vêm antes do comando.
LANCADORES = {
    "rtk": ((), 0),
    "proxy": ((), 0),
    "command": ((), 0),
    "builtin": ((), 0),
    "nohup": ((), 0),
    "setsid": ((), 0),
    "exec": (("-a",), 0),
    "time": (("-f", "--format", "-o", "--output"), 0),
    "env": (("-u", "--unset", "-C", "--chdir"), 0),
    "sudo": (("-u", "-g", "-h", "-p", "-C", "-r", "-t", "-U", "-D", "-R", "-T",
              "--user", "--group"), 0),
    "doas": (("-u", "-C"), 0),
    "timeout": (("-k", "--kill-after", "-s", "--signal"), 1),
    "gtimeout": (("-k", "--kill-after", "-s", "--signal"), 1),
    "nice": (("-n", "--adjustment"), 0),
    "ionice": (("-c", "--class", "-n", "--classdata"), 0),
    "stdbuf": (("-i", "--input", "-o", "--output", "-e", "--error"), 0),
    "flock": (("-w", "--timeout", "-E", "--conflict-exit-code"), 1),
    "xargs": (("-I", "-n", "-P", "-L", "-d", "-a", "-E", "-s", "--max-args", "--max-procs",
               "--delimiter", "--arg-file", "--max-lines", "--replace"), 0),
}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
# Programas que recebem texto: `echo git push` não roda nada. Em outro programa que o
# hook não conhece (`doppler run -- git push`), o git ou o gh depois dele conta.
SO_TEXTO = {
    "echo", "printf", "grep", "egrep", "rg", "ag", "which", "whereis", "type", "man", "ls",
    "cat", "test", "[", "[[", "sed", "awk", "case", "for", "select", "apt", "apt-get", "brew",
    "tldr", "read",
}


def desembrulhar(palavras):
    """Tira o que vem antes do programa: palavras do shell, `X=1`, `timeout 60`…

    Devolve `(palavras, atribuicoes)`. No `xargs`, os argumentos que ele acrescenta
    entram como uma palavra incerta no fim.
    """
    atribuicoes = {}
    acrescenta = []
    i = 0
    while i < len(palavras):
        palavra = palavras[i]
        atribuicao = ATRIBUICAO.match(palavra)
        if atribuicao:
            atribuicoes[atribuicao.group(1)] = Palavra.nova(
                palavra[atribuicao.end() :], palavra.incerta or "+=" in atribuicao.group(0)
            )
            i += 1
            continue
        if palavra in RESERVADAS:
            i += 1
            continue
        programa = os.path.basename(palavra)
        if programa not in LANCADORES:
            break
        com_valor, argumentos = LANCADORES[programa]
        i += 1
        while i < len(palavras) and palavras[i].startswith("-") and palavras[i] != "-":
            if programa == "command" and palavras[i] in ("-v", "-V"):
                return [], atribuicoes  # só procura o programa
            if programa == "env" and palavras[i] in ("-S", "--split-string"):
                return [Palavra("eval"), *palavras[i + 1 :]], atribuicoes
            opcao = palavras[i]
            i += 2 if opcao in com_valor else 1
            if opcao == "--":
                break
        i += argumentos
        if programa == "xargs":
            acrescenta = [Palavra.nova("<argumentos do xargs>", True)]
    return palavras[i:] + (acrescenta if i < len(palavras) else []), atribuicoes


def script_do_shell(args):
    """O texto do `-c` de um shell, ou None; `""` se ele lê o script da entrada."""
    i = 0
    tem_c = False
    while i < len(args) and args[i][:1] in ("-", "+") and len(args[i]) > 1:
        if not args[i].startswith("--"):
            tem_c = tem_c or "c" in args[i]
            i += args[i][-1:] in ("o", "O")
        i += 1
    if tem_c:
        return args[i] if i < len(args) else ""
    return None if i < len(args) and args[i] != "-" and "-s" not in args else ""


@lru_cache(maxsize=None)
def branch_atual(diretorio):
    return git(diretorio, "symbolic-ref", "--quiet", "--short", "HEAD")


@lru_cache(maxsize=None)
def destino_upstream(diretorio, branch=""):
    upstream = git(
        diretorio, "rev-parse", "--abbrev-ref", "--symbolic-full-name", branch + "@{u}"
    )
    return upstream.split("/", 1)[1] if "/" in upstream else ""


def opcao_longa(nome, *opcoes):
    """Se `nome` é uma das opções, inteira ou abreviada, que o git também aceita."""
    return any(nome == opcao or (len(nome) > 4 and opcao.startswith(nome)) for opcao in opcoes)


def analisar_push(args, diretorio, protegidas, estado=None):
    """Motivos para pedir confirmação de um `git push` e o que o push faz.

    Devolve `(motivos, push)`. `motivos` é a lista de motivos para perguntar, ou
    vazia. `push` (None num `--dry-run`) traz o que o `main` compara com o plano
    aprovado: `destinos` (branch -> se o push a apaga), `leases` (cada
    `--force-with-lease=<branch>:<de>` como `(branch, de)`), `forca` (o que força o
    push sem um lease com valor: `--force`, `-f`, `+refspec`, lease sem valor),
    `opcoes`, `posicionais`, `protegidas` e `so_forca` (se os únicos motivos são de
    force push).
    """
    estado = estado or Estado(diretorio)
    motivos = []
    outros = []  # os motivos que não são de force push
    posicionais = []
    opcoes = []
    leases = []
    forca = []
    apagar = False
    so_tags = False
    simulado = False

    def perguntar(motivo):
        motivos.append(motivo)
        outros.append(motivo)

    i = 0
    while i < len(args):
        arg = args[i]
        if arg in OPCOES_PUSH_COM_VALOR:
            opcoes.append(arg)
            i += 2
            continue
        if arg.startswith("--"):
            opcoes.append(arg)
            nome, _, valor = arg.partition("=")
            if nome == "--dry-run":
                simulado = True
            elif nome.startswith("--force"):
                motivos.append("force push")
                ref, dois_pontos, de = valor.partition(":")
                if nome == "--force-with-lease" and ref and dois_pontos and de:
                    leases.append((ref, de))
                else:
                    forca.append(arg)
            elif opcao_longa(nome, "--all", "--branches", "--mirror", "--prune"):
                perguntar(f"`{nome}` mexe em todas as branches, inclusive as protegidas")
            elif opcao_longa(nome, "--delete"):
                apagar = True
            elif nome == "--tags":
                so_tags = True
        elif arg.startswith("-") and len(arg) > 1:
            opcoes.append(arg)
            letras = arg[1:].split("o", 1)[0]  # o que vem colado no `-o` é o valor dele
            if "n" in letras:
                simulado = True
            if "f" in letras:
                motivos.append("force push")
                forca.append(arg)
            if "d" in letras:
                apagar = True
            if arg.endswith("o") and arg.count("o") == 1:
                i += 1  # `-fo <valor>`
        else:
            posicionais.append(arg)
        i += 1
    if simulado:
        return [], None

    refspecs = posicionais[1:]
    destinos = {}  # branch de destino -> se o push apaga a branch
    if posicionais and not refspecs and posicionais[0].incerta:
        perguntar(f"push com argumentos que só o shell sabe (`{posicionais[0]}`)")
    elif not refspecs and not so_tags:
        atual = estado.branch(diretorio)
        if atual is None:
            perguntar("push da branch atual, que não dá para saber antes de o comando rodar")
        else:
            seguidas = [
                destino_upstream(diretorio, atual) if seguida is None else seguida
                for seguida in estado.upstreams.get((raiz(diretorio), atual), (None,))
            ]
            for destino in (atual, *seguidas):
                if destino:
                    destinos[destino] = False
        if git(diretorio, "config", "push.default") == "matching":
            perguntar("push com `push.default=matching`, que envia todas as branches em comum")
    for refspec in refspecs:
        incerta = refspec.incerta
        if refspec.startswith("+"):
            motivos.append(f"force push (`{refspec}`)")
            forca.append(refspec)
            refspec = refspec[1:]
        origem, dois_pontos, destino = refspec.partition(":")
        if not dois_pontos:
            destino = origem
        if destino in ("HEAD", "@"):
            destino = estado.branch(diretorio)
        if incerta or destino is None:
            perguntar(f"push para um destino que só dá para saber ao rodar (`{refspec}`)")
            continue
        if "*" in destino or refspec == ":":
            perguntar(f"`{refspec}` envia todas as branches, inclusive as protegidas")
            continue
        destino = destino.removeprefix("refs/").removeprefix("heads/")
        destinos[destino] = apagar or bool(dois_pontos and not origem)

    for destino in sorted(d for d in destinos if protegida(d, protegidas)):
        acao = "apaga" if destinos[destino] else "envia direto para"
        perguntar(f"{acao} a branch protegida `{destino}`, que só recebe PR revisado")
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


@lru_cache(maxsize=None)  # o mesmo merge é conferido em cada estado possível
def consultar_base(seletor, repo, diretorio):
    """Base do PR pelo `gh pr view`, ou "" se não deu para descobrir."""
    # Abaixo do timeout do hook (hooks.json) mesmo com vários merges no comando: um
    # hook que estoura o tempo não pergunta.
    prazo = min(10, FIM_DO_PRAZO - time.monotonic())
    if prazo <= 0:
        return ""
    try:
        resultado = subprocess.run(
            ["gh", "pr", "view", *seletor, *repo, "--json", "baseRefName", "-q", ".baseRefName"],
            cwd=diretorio,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=prazo,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return resultado.stdout.strip() if resultado.returncode == 0 else ""


def base_do_pr(seletor, repo, diretorio):
    return consultar_base(tuple(seletor), tuple(repo), diretorio)


def analisar_merge(args, repo, estado, protegidas):
    """Motivos para pedir confirmação de um `gh pr merge`, ou lista vazia."""
    seletor = []  # número, URL ou branch do PR; vazio é o PR da branch atual
    motivos = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in OPCOES_MERGE_COM_VALOR:
            i += 2
            continue
        if arg == "--admin":
            motivos.append("merge com `--admin`, que passa por cima das regras da branch")
        elif not arg.startswith("-"):
            seletor = [arg]
        i += 1
    if not seletor and raiz(estado.diretorio) in estado.branches:
        seletor = [Palavra(estado.branches[raiz(estado.diretorio)] or "")]
    if any(palavra.incerta or not palavra for palavra in seletor + repo):
        base = ""
    else:
        base = base_do_pr(seletor, repo, estado.diretorio)
    bases = [base, *estado.bases]
    if not all(bases):
        motivos.append("merge de PR cuja base não consegui descobrir")
    for base in dict.fromkeys(b for b in bases if protegida(b, protegidas)):
        motivos.append(f"merge de PR na branch protegida `{base}`, que é decisão de quem revisa")
    return motivos


def tirar_repo(args):
    """Os argumentos do `gh` sem o `-R`, que vale em qualquer posição, e ele à parte."""
    repo = []
    resto = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("-R", "--repo") and i + 1 < len(args):
            repo = [Palavra("--repo"), args[i + 1]]
            i += 1
        elif arg.startswith("--repo="):
            repo = [Palavra("--repo"), Palavra.nova(arg.split("=", 1)[1], arg.incerta)]
        elif re.match(r"-R.", arg):
            repo = [Palavra("--repo"), Palavra.nova(arg[2:].removeprefix("="), arg.incerta)]
        else:
            resto.append(arg)
        i += 1
    return resto, repo


def consulta_oculta(campo):
    """Se o campo do graphql pode trazer uma consulta que o hook não vê."""
    nome, igual, valor = campo.partition("=")
    if not igual:
        return True  # `--input`, ou um campo que veio inteiro de uma variável
    return nome == "query" and (
        valor.startswith("@") or (campo.incerta and not re.match(r"\s*(query|mutation|\{)", valor))
    )


def pedido_api(args, diretorio):
    """O pedido de um `gh api`: `(caminho, campos, escreve)`.

    O graphql é sempre POST: só escreve com uma `mutation`, ou com uma consulta que o
    hook não vê. A consulta num arquivo (`query=@x.graphql`) é lida.
    """
    metodo = ""
    caminho = None
    campos = []
    i = 0
    while i < len(args):
        arg = args[i]
        valor = None
        for opcao in OPCOES_GH_API_COM_VALOR:
            if arg == opcao:
                valor = args[i + 1] if i + 1 < len(args) else Palavra("")
                i += 1
            elif arg.startswith(opcao + "=" if opcao.startswith("--") else opcao):
                valor = Palavra.nova(arg[len(opcao) :].removeprefix("="), arg.incerta)
            else:
                continue
            if opcao in ("-X", "--method"):
                metodo = valor.upper()
            elif opcao in CAMPOS_GH_API:
                if valor.startswith("query=@"):
                    texto = texto_de_arquivo(["-F", valor[7:]], ("-F",), diretorio)
                    valor = Palavra("query=" + texto) if texto else valor
                campos.append(valor)
            break
        if valor is None and not arg.startswith("-") and caminho is None:
            caminho = arg
        i += 1
    caminho = caminho if caminho is not None else Palavra("")
    limpo = Palavra.nova(caminho.split("?", 1)[0].strip("/"), caminho.incerta)
    if limpo == "graphql":
        escreve = any(consulta_oculta(c) or "mutation" in c for c in campos)
    else:
        escreve = metodo != "GET" if metodo else bool(campos)
    return limpo, campos, escreve


def analisar_api(pedido, protegidas):
    """Motivos para perguntar de um `gh api` que faz merge ou muda uma branch."""
    caminho, campos, escreve = pedido
    if not escreve:
        return []
    if caminho == "graphql":
        if any(consulta_oculta(c) for c in campos):
            return ["`gh api graphql` com uma consulta que não dá para ler antes de rodar"]
        if any(MUTATION_ARRISCADA.search(c) for c in campos):
            return ["merge ou mudança de branch pela API, que é decisão de quem revisa"]
        return []
    if re.search(r"/(pulls/[^/]+/(merge|ccr/auto_merge)|merges|merge-upstream)$", caminho):
        return ["merge de PR pela API, que é decisão de quem revisa"]
    ref = re.search(r"/git/refs(?:/(.*))?$", caminho)
    if ref:
        alvos = [ref.group(1)] if ref.group(1) else [
            c.split("=", 1)[1] for c in campos if c.startswith("ref=")
        ]
        alvos = [alvo.removeprefix("refs/") for alvo in alvos]
        if any(c in ("force=true", "force=1") for c in campos):
            return ["force push pela API"]
        incerto = caminho.incerta or any(c.incerta for c in campos) or not alvos
        if incerto or any(
            protegida(alvo.removeprefix("heads/"), protegidas)
            for alvo in alvos
            if alvo.startswith("heads/")
        ):
            return ["mudança pela API numa branch protegida, ou que não dá para saber qual é"]
        return []
    if "/contents/" in caminho:
        branches = [c.split("=", 1)[1] for c in campos if c.startswith("branch=")]
        if not branches or any(c.incerta for c in campos if c.startswith("branch=")):
            return ["commit pela API que vai para a branch padrão ou não dá para saber para qual"]
        if any(protegida(b.removeprefix("refs/heads/"), protegidas) for b in branches):
            return ["commit direto numa branch protegida pela API"]
    return []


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


def tem_opcao(args, opcoes):
    """Se uma das opções está em `args`: longa, com ou sem `=`, ou letra num grupo."""
    longas = tuple(o for o in opcoes if o.startswith("--"))
    letras = {o[1] for o in opcoes if not o.startswith("--")}
    for arg in args:
        if arg == "--":
            return False
        if arg.startswith("--"):
            if arg.split("=", 1)[0] in longas:
                return True
        elif arg.startswith("-") and letras & set(arg[1:]):
            return True
    return False


def muda_ref_ou_config(subcomando, args):
    """Se um comando do git que ora lê, ora escreve está escrevendo."""
    soltos = [arg for arg in args if not arg.startswith("-")]
    if subcomando == "branch":
        if tem_opcao(args, OPCOES_BRANCH_QUE_ESCREVE):
            return True
        if tem_opcao(args, OPCOES_DE_LISTA):
            return False
        valores = {args[i + 1] for i, a in enumerate(args[:-1]) if a in ("--format", "--sort")}
        return any(arg not in valores for arg in soltos)
    if subcomando == "tag":
        if tem_opcao(args, ("-d", "-a", "-s", "-u", "-m", "-F", "-f", "--delete", "--force")):
            return True
        return bool(soltos) and not tem_opcao(args, OPCOES_DE_LISTA + ("-n",))
    if subcomando == "symbolic-ref":
        return len(soltos) > 1 or tem_opcao(args, ("-d", "--delete"))
    if subcomando == "config":
        if soltos[:1] in (["get"], ["list"]) or tem_opcao(args, OPCOES_CONFIG_QUE_LE):
            return False
        return len(soltos) != 1 or tem_opcao(args, ("-e", "--edit", "--unset", "--unset-all"))
    if subcomando == "fetch":
        # `<origem>:<destino>` muda uma branch local; `--upload-pack` roda um programa.
        return any(":" in arg and "://" not in arg and "@" not in arg for arg in soltos) or (
            tem_opcao(args, ("--upload-pack",))
        )
    if subcomando == "remote":
        return soltos[:1] not in ([], ["show"], ["get-url"])
    if subcomando == "reflog":
        return soltos[:1] in (["expire"], ["delete"], ["drop"])
    if subcomando in ("notes", "submodule", "worktree", "stash", "bisect", "lfs"):
        return soltos[:1] not in ([], ["list"], ["show"], ["status"], ["log"], ["ls-files"]) or (
            subcomando == "stash" and not soltos
        )
    return False


def barrar_git(agente, subcomando, args, configs=()):
    """Por que o subagente não pode rodar este `git`, ou "" se pode."""
    so_le = agente in AGENTES_SO_LEITURA
    if so_le and any(CONFIG_QUE_RODA.match(config) for config in configs):
        return "`git -c` com um config que roda um programa, e você só lê"
    if so_le and (
        tem_opcao(args, OPCOES_GIT_QUE_ESCREVEM)
        or (subcomando == "grep" and any(arg.startswith("-O") for arg in args))
    ):
        return f"`git {subcomando}` com uma opção que grava arquivo ou roda um programa"
    if subcomando in GIT_DO_ORQUESTRADOR:
        if not so_le and (
            (subcomando == "checkout" and "--" in args)
            or (subcomando == "clean" and tem_opcao(args, ("-n", "--dry-run")))
            or (subcomando == "merge" and agente == "corretor" and merge_do_corretor(args))
        ):
            return ""
        if subcomando in GIT_QUE_ORA_LE and not muda_ref_ou_config(subcomando, args):
            return ""
        return f"`git {subcomando}` não é do {agente}: {GIT_DO_ORQUESTRADOR[subcomando]}"
    if so_le and (subcomando not in GIT_QUE_LE or muda_ref_ou_config(subcomando, args)):
        return f"`git {subcomando}` muda o repositório, e você só lê"
    return ""


def barrar_gh(agente, args, diretorio):
    """Por que o subagente não pode rodar este `gh`, ou "" se só lê."""
    grupo, acao = (args + ["", ""])[:2]
    if grupo.startswith("-") or not grupo or "--help" in args:
        return ""
    if grupo == "api":
        escreve = pedido_api(args[1:], diretorio)[2]
    else:
        escreve = grupo not in GRUPOS_GH_QUE_LEEM and bool(acao) and acao not in LEITURA_GH
        if agente == "revisor" and (grupo, acao) == ("pr", "comment"):
            escreve = False
    if not escreve:
        return ""
    return f"`gh {grupo} {acao}` escreve no GitHub, e isso é de quem chamou você"


def texto_de_arquivo(args, opcoes, diretorio):
    """O texto dos arquivos passados numa das `opcoes` (`-F msg.txt`), se existem."""
    textos = []
    for i, arg in enumerate(args):
        caminho = None
        for opcao in opcoes:
            if arg == opcao:
                caminho = args[i + 1] if i + 1 < len(args) else None
            elif opcao.startswith("--") and arg.startswith(opcao + "="):
                caminho = arg[len(opcao) + 1 :]
            elif not opcao.startswith("--") and arg.startswith(opcao):
                caminho = arg[len(opcao) :]
            if caminho:
                break
        if not caminho or caminho == "-":
            continue
        inteiro = os.path.join(diretorio, os.path.expanduser(caminho))
        if os.path.isfile(inteiro):  # um FIFO travaria a leitura
            try:
                with open(inteiro, encoding="utf-8", errors="replace") as arquivo:
                    textos.append(arquivo.read(PLANO_TAMANHO_MAXIMO))
            except OSError:
                pass
    return "\n".join(textos)


def sem_buscas(texto):
    """O comando sem os `grep` dele: procurar uma coautoria não é escrever uma."""
    if not COAUTORIA.search(texto):
        return texto
    trechos = []

    def juntar(sequencia):
        for item in sequencia:
            if isinstance(item, Subshell):
                juntar(item.sequencia)
                continue
            nomes = [texto_puro(p) for p in item.palavras]
            nomes = [nome for nome in nomes if nome not in RESERVADAS]
            if nomes and nomes[0] in BUSCAS and not item.dentro and item.trecho:
                if not item.grava and not any(
                    parte[0] == "comando" for p in item.palavras for parte in p
                ):
                    trechos.append(item.trecho)

    juntar(Leitor(texto).sequencia())
    for inicio, fim in sorted(trechos, reverse=True):
        texto = texto[:inicio] + "\n" + texto[fim:]
    return texto


class Bloco:
    """Um `if`, um laço, um `case`, um `{ }` ou o corpo de uma função em aberto."""

    def __init__(self, tipo, entrada, pulou_ok, pulou_falha, no_cano):
        self.tipo = tipo
        self.entrada = entrada
        self.pulou_ok = pulou_ok
        self.pulou_falha = pulou_falha
        self.no_cano = no_cano
        self.falha = []  # num `if`, os estados em que a condição não valeu
        self.saidas = []  # os do fim de cada ramo
        self.tem_else = False


class Analise:
    """Percorre os comandos e junta os motivos para perguntar e para negar.

    Leva todos os estados possíveis, e não o caso feliz: depois de `git switch x; git
    push`, o push pode sair de `x` ou, se a troca falhou, da branch de antes; o `cd`
    dentro de um `if` pode não ter rodado. Cada comando é conferido em cada estado.
    """

    def __init__(self, comando, agente):
        self.comando = comando  # o texto inteiro, onde a coautoria é procurada
        self.agente = agente
        self.motivos = []
        self.negar = []
        self.pushes = []

    def texto(self, texto, estados, nivel):
        """Um comando em texto: a entrada do hook, o `bash -c`, o `eval`."""
        if nivel > 20:
            raise ValueError("comando com níveis demais")
        return self.percorrer(Leitor(texto).sequencia(), estados, nivel, topo=not nivel)

    def percorrer(self, sequencia, estados, nivel, topo=False):
        """Os estados com que a sequência acaba: `(ok, falha, sairam)`.

        `ok` e `falha` são os do último comando ter dado certo ou não, e `sairam` os de
        um `exit` no meio.
        """
        ok, falha, falha_pulada, sairam = list(estados), [], [], []
        ultimos = list(estados)
        blocos = []
        negado = None  # o `!` antes de um `( … )`, que é outro item
        estrito = False  # `set -e`: depois de `;`, o comando anterior deu certo

        def fechar(tipos):
            nonlocal ok, falha, falha_pulada
            while blocos and blocos[-1].tipo not in tipos:
                blocos.pop()  # o fim de um bloco que o hook não viu abrir
            if not blocos:
                return
            bloco = blocos.pop()
            if bloco.tipo == "if":
                ok = falha = unir(
                    bloco.saidas, ok, falha, [] if bloco.tem_else else bloco.falha
                )
            elif bloco.tipo == "case":
                ok = falha = unir(bloco.saidas, ok, falha, bloco.entrada)
            elif bloco.tipo != "grupo" or bloco.no_cano or no_cano:
                ok = falha = unir(bloco.entrada, bloco.saidas, ok, falha)
            falha_pulada = bloco.pulou_falha
            ok = unir(ok, bloco.pulou_ok)
            falha = unir(falha, bloco.pulou_falha)

        for n, item in enumerate(sequencia):
            depois = sequencia[n + 1].antes if n + 1 < len(sequencia) else ";"
            no_cano = item.antes in DE_CANO or depois in DE_CANO or depois == "&"
            pulou_ok, pulou_falha = [], []
            if item.antes == "&&":
                entrada, pulou_falha = ok, falha
            elif item.antes == "||":
                entrada, pulou_ok = falha, ok
            elif item.antes in (";;", ";&", ";;&") and blocos and blocos[-1].tipo == "case":
                blocos[-1].saidas = unir(blocos[-1].saidas, ok, falha)
                entrada = unir(blocos[-1].entrada, *([ok, falha] if item.antes != ";;" else []))
            elif estrito and not blocos and item.antes == ";":
                entrada = unir(ok, falha_pulada)
            else:
                entrada = unir(ok, falha)
            # Um ramo que parece nunca rodar é conferido assim mesmo.
            entrada = entrada or unir(ok, falha) or ultimos
            ultimos = entrada
            inverter = False
            if negado:
                inverter, (pulou_ok, pulou_falha) = True, negado
                negado = None
            palavras = item.palavras if isinstance(item, Comando) else []
            k = 0
            while k < len(palavras):
                palavra = texto_puro(palavras[k])
                if palavra in ("if", "while", "until", "for", "select", "case", "{"):
                    tipo = {"if": "if", "case": "case", "{": "grupo"}.get(palavra, "laco")
                    if palavra == "{" and item.funcao:
                        tipo = "funcao"
                    blocos.append(Bloco(tipo, entrada, pulou_ok, pulou_falha, no_cano))
                    pulou_ok, pulou_falha = [], []
                    if palavra in ("for", "select", "case"):
                        break
                elif palavra in ("then", "elif", "else") and blocos and blocos[-1].tipo == "if":
                    if palavra == "then":
                        blocos[-1].falha = falha or ok
                        entrada = ok or falha
                    else:
                        blocos[-1].saidas = unir(blocos[-1].saidas, ok, falha)
                        blocos[-1].tem_else = palavra == "else"
                        entrada = blocos[-1].falha
                    entrada = entrada or ultimos
                elif palavra in ("fi", "done", "}", "esac"):
                    fechar({"fi": ("if",), "done": ("laco",), "esac": ("case",),
                            "}": ("grupo", "funcao")}[palavra])
                    k = len(palavras)
                    break
                elif palavra == "!":
                    inverter = not inverter
                elif palavra not in RESERVADAS:
                    break
                k += 1
            if palavras and k == len(palavras):  # só palavras do shell
                fechou = texto_puro(palavras[-1]) in ("fi", "done", "}", "esac")
                if item.dentro or item.entradas:  # `done < <(git push)`
                    bons, ruins, _ = self.conferir(item, unir(entrada, ok, falha), nivel)
                    if fechou:
                        ok, falha = unir(ok, bons, ruins), unir(falha, bons, ruins)
                    else:
                        entrada = unir(entrada, bons, ruins)
                if not fechou:
                    ok, falha, falha_pulada = entrada, [], []
                if inverter:
                    negado = (pulou_ok, pulou_falha)
                continue

            bons, ruins, foram = self.conferir(item, entrada, nivel)
            if k < len(palavras) and texto_puro(palavras[k]) == "return":
                funcoes = [bloco for bloco in blocos if bloco.tipo == "funcao"]
                if funcoes:  # sai da função, e não do comando
                    funcoes[-1].saidas = unir(funcoes[-1].saidas, foram)
                else:
                    bons = ruins = foram
                foram = []
            if no_cano:
                bons = ruins = unir(entrada, bons, ruins, foram)
                foram = []
            if inverter:
                bons, ruins = ruins or bons, bons
            sairam = unir(sairam, foram)
            ok, falha_pulada = unir(bons, pulou_ok), pulou_falha
            falha = unir(ruins, pulou_falha)
            if topo and not blocos and item.antes == ";" and not no_cano:
                nomes = [texto_puro(palavra) for palavra in palavras]
                if nomes[:1] == ["set"]:
                    for opcao in nomes[1:]:
                        if re.fullmatch(r"[-+][a-z]*e[a-z]*", opcao) or opcao == "errexit":
                            estrito = not any(o.startswith("+") for o in nomes[1:])
        return ok, falha, sairam

    def conferir(self, item, entrada, nivel):
        """Confere um comando em cada estado e junta o que achou, sem repetir."""
        listas = ("motivos", "negar", "pushes")
        antes = {nome: getattr(self, nome) for nome in listas}
        achados = {nome: [] for nome in listas}
        saidas = ([], [], [])
        em_quantos = {}
        try:
            for estado in entrada:
                if time.monotonic() > FIM_DO_PRAZO:
                    raise ValueError("comando grande demais para conferir a tempo")
                for nome in listas:
                    setattr(self, nome, [])
                try:
                    if isinstance(item, Subshell):
                        partes = self.em_subshell(item.sequencia, estado, nivel)
                    else:
                        partes = self.executar(item, estado, nivel)
                finally:
                    for motivo in set(self.motivos):
                        em_quantos[motivo] = em_quantos.get(motivo, 0) + 1
                    for nome in listas:
                        for achado in getattr(self, nome):
                            # O mesmo achado noutro estado é um só; dois no mesmo, dois.
                            if achados[nome].count(achado) < getattr(self, nome).count(achado):
                                achados[nome].append(achado)
                for lista, parte in zip(saidas, partes):
                    lista += parte
        finally:
            achados["motivos"] = [
                motivo if em_quantos[motivo] == len(entrada) or motivo.endswith(SE_NAO_RODAR)
                else motivo + SE_NAO_RODAR
                for motivo in achados["motivos"]
            ]
            for nome in listas:
                setattr(self, nome, antes[nome] + achados[nome])
        return tuple(unir(lista) for lista in saidas)

    def em_subshell(self, sequencia, estado, nivel, texto=None):
        """Roda à parte: o diretório e as variáveis não saem dali, as branches sim."""
        dentro = [estado.separado()]
        if texto is None:
            ok, falha, sairam = self.percorrer(sequencia, dentro, nivel)
        else:
            ok, falha, sairam = self.texto(texto, dentro, nivel)
        ok, falha = unir(ok, sairam), unir(falha, sairam)
        return (
            unir([estado.separado(e) for e in ok]),
            unir([estado.separado(e) for e in falha]),
            [],
        )

    def executar(self, comando, estado, nivel):
        """Um comando simples num estado: `(ok, falha, sairam)`, como no `percorrer`."""
        estados = [estado]
        partes = [p for lista in comando.palavras + comando.entradas for p in lista]
        for sequencia in comando.dentro + [p[1] for p in partes if p[0] == "comando"]:
            estados = unir(*(
                lista for e in estados for lista in self.em_subshell(sequencia, e, nivel)
            ))
        saidas = ([], [], [])
        for e in estados:
            for lista, parte in zip(saidas, self.simples(comando, e, nivel)):
                lista += parte
        return saidas

    def simples(self, comando, estado, nivel):
        novo = estado.separado()
        palavras = [p for partes in comando.palavras for p in resolver(partes, novo)]
        palavras, atribuicoes = desembrulhar(palavras)
        if not palavras:
            for nome, valor in atribuicoes.items():
                novo.atribuir(nome, valor)
            return [novo], [novo], []
        if palavras[0] in ("exit", "return"):
            return [], [], [estado]
        saida = self.programa(palavras, atribuicoes, comando, novo, nivel)
        if saida:
            return saida
        if novo.repositorio() != estado.repositorio() or (novo.incerto and not estado.incerto):
            return [novo], [estado], []  # a troca de branch ou o `cd` podem falhar
        if novo.lugar() != estado.lugar():
            return [novo], [], []  # `cd` para uma pasta que existe
        return [novo], [novo], []

    def programa(self, palavras, atribuicoes, comando, estado, nivel):
        """Muda o `estado`, ou devolve as saídas de quem tem mais de uma (`eval`)."""
        programa = os.path.basename(palavras[0])
        args = palavras[1:]
        if programa in ("cd", "pushd", "popd"):
            soltos = [a for a in args if a == "-" or not a.startswith("-")]
            if programa == "popd":
                if estado.pilha:
                    estado.diretorio, estado.incerto = estado.pilha.pop()
                return None
            if programa == "pushd":
                estado.pilha.append((estado.diretorio, estado.incerto))
            estado.ir(soltos[0] if soltos else Palavra("~"))
        elif programa in ("export", "declare", "local", "readonly", "typeset"):
            for arg in args:
                nome = ATRIBUICAO.match(arg)
                if nome:
                    estado.atribuir(nome.group(1), Palavra.nova(arg[nome.end() :], arg.incerta))
        elif programa in ("for", "select", "read"):
            for nome in args[:1] if programa != "read" else args:
                estado.variaveis[str(nome)] = None
        elif programa == "eval":
            return self.texto(" ".join(args), [estado], nivel + 1)
        elif programa in SHELLS:
            script = script_do_shell(args)
            if script == "":
                script = "\n".join(
                    " ".join(resolver(entrada, estado)) for entrada in comando.entradas
                )
            if script:
                return self.em_subshell(None, estado, nivel + 1, texto=script)
        elif programa == "gh":
            self.gh(args, estado)
        elif programa == "git":
            self.git(args, atribuicoes, estado)
        elif programa == "find":
            for i, arg in enumerate(args):
                if arg in ("-exec", "-execdir", "-ok", "-okdir"):
                    fim = next((k for k in range(i, len(args)) if args[k] in (";", "+")), len(args))
                    self.outro(args[i + 1 : fim], comando, estado, nivel)
        elif programa not in SO_TEXTO:
            # Um lançador que o hook não conhece: `doppler run -- git push`.
            for i, arg in enumerate(args[:-1]):
                nome, seguinte = os.path.basename(arg), args[i + 1]
                if nome in CONHECIDOS and (
                    seguinte.startswith("-") or seguinte in CONHECIDOS[nome]
                ):
                    return self.programa(args[i:], atribuicoes, comando, estado, nivel)
        return None

    def outro(self, palavras, comando, estado, nivel):
        palavras, atribuicoes = desembrulhar(palavras)
        if palavras:
            self.programa(palavras, atribuicoes, comando, estado.copia(), nivel)

    def coautoria(self, onde, linha, arquivos=""):
        if COAUTORIA.search(sem_buscas(self.comando)) or COAUTORIA.search(arquivos):
            self.negar.append(f"{onde} leva coautoria ({linha}). {SEM_COAUTORIA}")

    def gh(self, args, estado):
        args, repo = tirar_repo(args)
        config = achar_config(estado.diretorio)
        if not config:
            return
        if self.agente:
            barrado = barrar_gh(self.agente, args, estado.diretorio)
            if barrado:
                self.negar.append(barrado)
        grupo, acao = (args + [Palavra(""), Palavra("")])[:2]
        if grupo == "pr" and acao in ("create", "new", "edit", "merge"):
            self.coautoria(
                "o corpo do PR" if acao != "merge" else "a mensagem do merge",
                "Co-Authored-By ou Generated with Claude Code",
                texto_de_arquivo(args, ("-F", "--body-file"), estado.diretorio),
            )
        if grupo == "pr" and acao == "edit":
            for i, arg in enumerate(args):
                if arg in ("-B", "--base"):
                    base = args[i + 1] if i + 1 < len(args) else Palavra("")
                elif arg.startswith("--base="):
                    base = Palavra.nova(arg[7:], arg.incerta)
                elif re.match(r"-B.", arg):
                    base = Palavra.nova(arg[2:].removeprefix("="), arg.incerta)
                else:
                    continue
                estado.bases.append("" if base.incerta else str(base))
        elif grupo == "pr" and acao == "checkout":
            estado.branches[raiz(estado.diretorio)] = None
        elif grupo == "pr" and acao == "merge":
            self.motivos += analisar_merge(args[2:], repo, estado, ler_protegidas(config))
        elif grupo == "api":
            pedido = pedido_api(args[1:], estado.diretorio)
            caminho, _, escreve = pedido
            if escreve and re.search(r"/pulls(/[^/]+(/merge)?)?$", caminho):
                self.coautoria(
                    "o texto do PR", "Co-Authored-By ou Generated with Claude Code",
                    texto_de_arquivo(args, ("--input",), estado.diretorio),
                )
            self.motivos += analisar_api(pedido, ler_protegidas(config))

    def git(self, args, atribuicoes, estado):
        # Uma cópia: o `-C` e o `--git-dir` valem só para este comando.
        alvo = estado.copia()
        configs = []
        if "GIT_DIR" in atribuicoes:
            alvo.ir(atribuicoes["GIT_DIR"])
        i = 0
        while i < len(args) and args[i].startswith("-"):
            opcao, igual, valor = args[i].partition("=")
            if igual:
                valor = Palavra.nova(valor, args[i].incerta)
            elif args[i] in OPCOES_GIT_COM_VALOR and i + 1 < len(args):
                valor = args[i + 1]
                i += 1
            if opcao in ("-C", "--git-dir") and valor:
                alvo.ir(valor)
            elif opcao == "-c":
                configs.append(valor)
            i += 1
        if i >= len(args):
            return
        config = achar_config(alvo.diretorio)
        if not config:
            return
        subcomando, args = args[i], args[i + 1 :]
        # Num diretório que não dá para saber, o subagente pode estar num repositório
        # de teste que ele mesmo criou: só o push é negado.
        if self.agente and (not alvo.incerto or subcomando == "push"):
            barrado = barrar_git(self.agente, subcomando, args, configs)
            if barrado:
                self.negar.append(barrado)
        if subcomando in ("commit", "merge"):
            self.coautoria(
                "a mensagem do commit", "Co-Authored-By",
                texto_de_arquivo(args, ("-F", "--file"), alvo.diretorio),
            )
        elif subcomando in ("switch", "checkout"):
            self.trocar_branch(subcomando, args, alvo)
        elif subcomando == "push":
            mais, push = analisar_push(args, alvo.diretorio, ler_protegidas(config), alvo)
            self.motivos += mais
            if push is not None:
                self.pushes.append(push)

    @staticmethod
    def trocar_branch(subcomando, args, alvo):
        """Guarda a branch em que um `git switch` ou `git checkout` deixa o repositório."""
        if alvo.incerto:
            return
        criar = ("-c", "-C", "--create", "--force-create", "-b", "-B", "--orphan")
        soltos = []
        nova = None
        i = 0
        while i < len(args):
            nome, igual, valor = args[i].partition("=")
            if args[i] == "--":
                return  # restaura arquivos
            colada = re.match(r"-[qf]*[cCbB](.+)", args[i])  # `-bfeat/x`
            if colada:
                nova = Palavra.nova(colada.group(1), args[i].incerta)
                i += 1
                continue
            if nome in criar:
                nova = Palavra.nova(valor, args[i].incerta) if igual else None
                if not igual and i + 1 < len(args):
                    nova = args[i + 1]
                    i += 1
            elif args[i] == "-" or not args[i].startswith("-"):
                soltos.append(args[i])
            i += 1
        diretorio = raiz(alvo.diretorio)
        if nova is not None:
            alvo.branches[diretorio] = None if nova.incerta else str(nova)
            origem = soltos[0] if soltos else ""
            segue = origem.startswith("origin/") and "--no-track" not in args
            alvo.upstreams[(diretorio, str(nova))] = (origem.split("/", 1)[1] if segue else "",)
            return
        if tem_opcao(args, ("-d", "--detach")):
            alvo.branches[diretorio] = ""
            return
        if not soltos:
            return
        destino = soltos[0]
        if tem_opcao(args, ("-t", "--track")) and destino.count("/"):
            # `--track origin/dev` cria a `dev` local, que segue a de lá.
            destino = Palavra.nova(destino.split("/", 1)[1], destino.incerta)
            alvo.upstreams[(diretorio, str(destino))] = (str(destino),)
            alvo.branches[diretorio] = None if destino.incerta else str(destino)
        elif destino == "-" or destino.incerta:
            alvo.branches[diretorio] = None
        elif subcomando == "switch" or (
            len(soltos) == 1
            and (
                git(diretorio, "rev-parse", "--verify", "-q", f"refs/heads/{destino}")
                or git(diretorio, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{destino}")
            )
        ):
            alvo.branches[diretorio] = str(destino)
        elif len(soltos) == 1 and git(
            diretorio, "rev-parse", "--verify", "-q", f"{destino}^{{commit}}"
        ):
            alvo.branches[diretorio] = ""  # um commit ou uma tag: HEAD destacado


def analisar(comando, cwd, negar=None, pushes=None, agente=None):
    """Motivos para perguntar. Os motivos para negar vão para a lista `negar`.

    Com `agente` (um subagente do fluxo), o que a definição dele proíbe é negado.
    Cada `git push` num repositório do fluxo vai para a lista `pushes`, como o
    `analisar_push` o descreve.
    """
    analise = Analise(comando, agente)
    try:
        analise.texto(comando, [Estado(cwd)], 0)
    finally:
        # O que já se achou vale mesmo que o resto do comando não dê para ler.
        if negar is not None:
            negar += analise.negar
        if pushes is not None:
            pushes += analise.pushes
    return analise.motivos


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
        and not nome.endswith(("/", "."))
        and not any(p.startswith(".") or p.endswith(".lock") for p in nome.split("/"))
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
    # Bytes lidos como UTF-8, qualquer que seja o locale de quem roda o hook.
    entrada = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    comando = (entrada.get("tool_input") or {}).get("command") or ""
    agente = subagente_do_fluxo(entrada)
    if not re.search(r"\b(git|gh)\b", comando):
        return
    # O que merece pergunta se a análise falhar; o resto dos comandos só é analisado.
    arriscado = re.search(r"\bpush\b|merge|\bgit/refs\b", comando) or COAUTORIA.search(comando)
    interessa = re.search(r"\bcommit\b|\bpr\b|\bapi\b", comando)
    if not (arriscado or interessa or agente):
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
            }
        )
    )


if __name__ == "__main__":
    main()
