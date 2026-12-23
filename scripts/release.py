#!/usr/bin/env python3
"""As versões do plugin que ainda não têm release, com as notas de cada uma.

Uso, da raiz do repositório, com o histórico completo e as tags:

    python3 scripts/release.py <pasta> [--publicadas <arquivo>] [--raiz <repositório>]

O `--publicadas` tem uma tag com release por linha. Olha os commits da linha principal
(`--first-parent`) depois da última tag `fluxo--vX.Y.Z` publicada (sem o arquivo, da
última tag) e, para cada um que sobe o `version` do `plugin.json`, grava em `<pasta>`:

- `versoes.txt`: uma linha `<commit> <versão>` por versão, da mais antiga à mais nova;
- `notas-<versão>.md`: os corpos dos commits desde a versão anterior.

Uma versão por commit, e não só a do `HEAD`: dois merges num push só, ou um merge
enquanto outra release roda, deixariam as versões do meio sem tag. Partir da release, e
não da tag, faz a rodada seguinte completar uma que falhou entre as duas. Não cria tag
nem usa a rede; quem publica é o `release.yml`. Sem release anterior, só a do `HEAD`
conta.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PLUGIN_JSON = "plugins/fluxo/.claude-plugin/plugin.json"
MARKETPLACE_JSON = ".claude-plugin/marketplace.json"
PLUGIN = "fluxo"
PREFIXO = "fluxo--v"
RE_VERSAO = re.compile(r"\d+\.\d+\.\d+")


def avisar(texto):
    """Uma linha no log; no GitHub Actions, também uma anotação na rodada."""
    print(f"::warning::{texto}" if os.environ.get("GITHUB_ACTIONS") else f"aviso: {texto}")


class ErroRelease(Exception):
    """Não dá para publicar; a mensagem vai para o log do workflow."""


def git(raiz, *args, tolerante=False):
    """Saída do `git -C <raiz> <args>`; com `tolerante`, None se o git falhar."""
    r = subprocess.run(
        ["git", "-C", str(raiz), *args], capture_output=True, text=True, encoding="utf-8"
    )
    if r.returncode != 0:
        if tolerante:
            return None
        raise ErroRelease(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def versao_em(raiz, commit):
    """O `version` do plugin.json no commit, ou None se o arquivo não existir lá."""
    texto = git(raiz, "show", f"{commit}:{PLUGIN_JSON}", tolerante=True)
    if texto is None:
        return None
    try:
        versao = json.loads(texto).get("version")
    except (ValueError, AttributeError):
        versao = None
    if not isinstance(versao, str) or not RE_VERSAO.fullmatch(versao):
        raise ErroRelease(f"version inválido no plugin.json de {commit[:7]}: {versao!r}")
    return versao


def conferir_marketplace(raiz, commit, versao):
    """Erro se a entrada do marketplace no commit tem outro `version`: o
    `claude plugin tag` recusaria a tag."""
    texto = git(raiz, "show", f"{commit}:{MARKETPLACE_JSON}", tolerante=True)
    try:
        entradas = json.loads(texto or "{}").get("plugins", [])
        no_marketplace = [e.get("version") for e in entradas if e.get("name") == PLUGIN]
    except (ValueError, AttributeError, TypeError):
        raise ErroRelease(f"não consegui ler o marketplace.json de {commit[:7]}") from None
    for outra in no_marketplace:
        if outra not in (None, versao):
            raise ErroRelease(
                f"o marketplace.json de {commit[:7]} diz {outra!r}, e o plugin.json, {versao!r}"
            )


def numeros(versao):
    return tuple(int(parte) for parte in versao.split("."))


def ultima_publicada(raiz, publicadas):
    """A tag de versão mais alta na história do `HEAD`, entre as publicadas."""
    tags = git(raiz, "tag", "--merged", "HEAD", "--list", f"{PREFIXO}*").split()
    validas = [t for t in tags if RE_VERSAO.fullmatch(t.removeprefix(PREFIXO))]
    if publicadas is not None:
        validas = [t for t in validas if t in publicadas]
    return max(validas, key=lambda t: numeros(t.removeprefix(PREFIXO)), default=None)


def versoes_a_publicar(raiz, publicadas=None):
    """(anterior, [(commit, versão)]); `anterior` é a última publicada, ou None."""
    head = git(raiz, "rev-parse", "HEAD").strip()
    anterior = ultima_publicada(raiz, publicadas)
    if anterior is None:
        versao = versao_em(raiz, head)
        return None, [(head, versao)] if versao else []
    commits = git(
        raiz, "rev-list", "--first-parent", "--reverse", f"{anterior}..HEAD"
    ).split()
    # Compara com a maior já vista, e não com a do pai: um revert baixa a versão, e
    # voltar a ela não é versão nova.
    maior = versao_em(raiz, anterior)
    achadas = []
    for commit in commits:
        try:
            versao = versao_em(raiz, commit)
            nova = versao and (maior is None or numeros(versao) > numeros(maior))
            if nova:
                conferir_marketplace(raiz, commit, versao)
        except ErroRelease as erro:
            # O histórico não muda: um commit ruim já consertado travaria tudo depois.
            # Fora da lista, os commits dele entram nas notas da versão seguinte.
            if commit == head:
                raise
            avisar(f"{erro}; pulei")
            continue
        if nova:
            achadas.append((commit, versao))
            maior = versao
    return anterior, achadas


def notas(raiz, de, ate, titulo_de):
    """As notas em Markdown: cada commit sem merge de `de..ate`, com o corpo."""
    partes = [f"Commits desde `{titulo_de}`."]
    saida = git(
        raiz, "log", "--no-merges", "--reverse", "--format=%s%x1f%b%x1e", f"{de}..{ate}"
    )
    for bloco in saida.split("\x1e"):
        titulo, _, corpo = bloco.strip("\n").partition("\x1f")
        if titulo:
            partes.append(f"### {titulo}")
            if corpo.strip():
                partes.append(corpo.strip())
    return "\n\n".join(partes) + "\n"


def notas_da_primeira(commit):
    servidor = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repositorio = os.environ.get("GITHUB_REPOSITORY", "")
    return (
        "Primeira versão com release.\n\n"
        f"O histórico até aqui: {servidor}/{repositorio}/commits/{commit}\n"
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Versões do plugin fluxo sem release.")
    parser.add_argument("pasta", help="onde gravar o versoes.txt e as notas")
    parser.add_argument("--publicadas", help="arquivo com uma tag com release por linha")
    parser.add_argument("--raiz", default=str(Path(__file__).resolve().parent.parent))
    args = parser.parse_args(argv)
    pasta = Path(args.pasta)
    try:
        publicadas = None
        if args.publicadas:
            publicadas = set(Path(args.publicadas).read_text(encoding="utf-8").split())
        anterior, achadas = versoes_a_publicar(args.raiz, publicadas)
        pasta.mkdir(parents=True, exist_ok=True)
        de, titulo_de = anterior, anterior
        for commit, versao in achadas:
            texto = (
                notas(args.raiz, de, commit, titulo_de)
                if de
                else notas_da_primeira(commit)
            )
            (pasta / f"notas-{versao}.md").write_text(texto, encoding="utf-8")
            de, titulo_de = commit, f"{PREFIXO}{versao}"
        (pasta / "versoes.txt").write_text(
            "".join(f"{commit} {versao}\n" for commit, versao in achadas), encoding="utf-8"
        )
    except ErroRelease as e:
        print(f"::error::{e}" if os.environ.get("GITHUB_ACTIONS") else f"erro: {e}")
        return 1
    for commit, versao in achadas:
        print(f"{PREFIXO}{versao} em {commit[:7]}")
    if not achadas:
        print("Nenhuma versão nova; nada a fazer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
