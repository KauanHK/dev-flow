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

O resto passa sem saída, e a permissão segue o fluxo normal do Claude Code. É uma
grade de proteção, não uma barreira de segurança: a análise do comando é de
melhor esforço e erra para o lado de perguntar.

Entrega sem terminal: com `FLUXO_PLANO_APROVADO` apontando para o `plano.json`
aprovado e `FLUXO_PLANO_SHA256` com o SHA-256 dele, o hook libera
(`permissionDecision: allow`) o force push que bate com uma ação `force_push` do
plano: um `git push` sozinho, num remoto pelo nome, com
`--force-with-lease=<branch>:<de>` para cada destino, cada destino uma `branch` do
plano com esse `de` e fora das protegidas. Qualquer outra coisa segue como acima;
plano sem o hash certo ou fora do contrato do `plano.py` acrescenta o motivo
"plano aprovado inválido". Sem `FLUXO_PLANO_APROVADO`, nada disso roda.
"""

import fnmatch
import hashlib
import hmac
import importlib.util
import json
import os
import re
import shlex
import stat
import subprocess
import sys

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
NOME_REMOTO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
NOME_BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/-]*")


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


def analisar(comando, cwd, negar=None, pushes=None):
    """Motivos para perguntar. Os motivos para negar vão para a lista `negar`.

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

        if programa in ("cd", "pushd") and len(palavras) > 1:
            diretorio = os.path.normpath(os.path.join(diretorio, os.path.expanduser(palavras[1])))
        elif programa in ("bash", "sh", "zsh") and "-c" in palavras:
            interno = palavras[palavras.index("-c") + 1 :]
            if interno:
                motivos += analisar(interno[0], diretorio, negar, pushes)
        elif programa == "gh" and palavras[1:2] == ["pr"] and palavras[2:3] in (["create"], ["edit"]):
            if COAUTORIA.search(comando) and achar_config(diretorio):
                negar.append("o corpo do PR leva coautoria (Generated with Claude Code)")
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
            if i < len(palavras) and palavras[i] == "commit":
                if COAUTORIA.search(comando) and achar_config(alvo):
                    negar.append("a mensagem do commit leva coautoria (Co-Authored-By)")
            elif i < len(palavras) and palavras[i] == "push":
                config = achar_config(alvo)
                if config:
                    mais, push = analisar_push(palavras[i + 1 :], alvo, ler_protegidas(config))
                    motivos += mais
                    if push is not None:
                        pushes.append(push)
    return motivos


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
    # O plano.py da skill entregar, pelo caminho a partir desta pasta: nem o cwd
    # nem o sys.path de quem roda o hook decidem qual arquivo é carregado.
    especificacao = importlib.util.spec_from_file_location("fluxo_plano", PLANO_PY)
    plano_py = importlib.util.module_from_spec(especificacao)
    especificacao.loader.exec_module(plano_py)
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


def branches_liberadas(comando, push, plano):
    """Branches do force push que o plano libera, ou lista vazia se não bate.

    Libera só um `git push` sozinho, sem nada que o shell interprete, num remoto
    pelo nome, com `--force-with-lease=<branch>:<de>` para cada destino e nenhuma
    outra forma de forçar, sem apagar, cada destino uma `branch` de uma ação
    `force_push` do plano com esse `de`, fora das protegidas.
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
    if len(push["posicionais"]) < 2 or not NOME_REMOTO.fullmatch(push["posicionais"][0]):
        return []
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
        if protegida(destino, push["protegidas"]):
            return []
        if leases[destino] not in aprovados.get(destino, set()):
            return []
    return sorted(destinos)


def main():
    entrada = json.load(sys.stdin)
    comando = (entrada.get("tool_input") or {}).get("command") or ""
    if not re.search(r"\b(push|merge)\b", comando) and not COAUTORIA.search(comando):
        return
    cwd = entrada.get("cwd") or os.getcwd()
    negar = []
    pushes = []
    try:
        motivos = analisar(comando, cwd, negar, pushes)
    except Exception as erro:  # comando que não deu para analisar: pergunte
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
        razao = "; ".join(dict.fromkeys(negar)) + ". No fluxo, nada sai com coautoria: tire a linha e rode de novo"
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
