#!/usr/bin/env python3
"""Valida o plano e o relatório da entrega sem terminal do `entregar`.

    python3 plano.py validar-plano <arquivo>
    python3 plano.py validar-relatorio <arquivo>

O `plano.json` é o que o modo plano grava em `.fluxo/entrega/plano.json`; o
`relatorio.json`, o que o modo executar grava em `.fluxo/entrega/relatorio.json`.
Os dois seguem o contrato com o `entregador` do `resumo-ia`, com a ação
`force_push` de E4 (`branch`, `de`, `sobre`, `pai`, `pr`).

Arquivo válido: saída 0 e nada no stdout. Inválido: saída 1 e uma linha por erro
no stderr.

`ler_plano(caminho)` e `ler_relatorio(caminho)` devolvem o dicionário validado ou
levantam `PlanoInvalido`, com a lista de erros em `erros`. O `guarda-git` importa
este arquivo pelo caminho: o import não lê nada nem escreve nada.
"""

import json
import re
import sys

VERSAO = 1
RESUMO_MAX = 3000
SITUACOES = ("concluido", "divergiu", "falhou")

RE_SHA = re.compile(r"[0-9a-f]{40}")
RE_REPOSITORIO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
RE_CHAVE = re.compile(r"[A-Z][A-Z0-9_]*-[0-9]+")
# O mesmo nome simples que o `nome_de_branch_seguro` do guarda-git aceita: ele vai
# para a linha de comando do git, do `gh` e do hook.
RE_BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/-]*")
RE_VERSAO = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")


class PlanoInvalido(Exception):
    """Plano ou relatório fora do contrato; `erros` tem uma mensagem por erro."""

    def __init__(self, erros):
        self.erros = list(erros)
        super().__init__("\n".join(self.erros))


# ---------------------------------------------------------------- campos
#
# Cada verificador recebe o valor e devolve a mensagem de erro, ou None.


def _branch(valor):
    if not isinstance(valor, str) or not valor:
        return "nome de branch deve ser texto não vazio"
    if any(c.isspace() for c in valor):
        return f"nome de branch com espaço: {valor!r}"
    if ".." in valor:
        return f"nome de branch com '..': {valor!r}"
    if (
        not RE_BRANCH.fullmatch(valor)
        or "//" in valor
        or valor.endswith(("/", "."))
        or any(p.startswith(".") or p.endswith(".lock") for p in valor.split("/"))
        or valor.startswith("refs/")
        or valor == "HEAD"
    ):
        return (
            "nome de branch só pode ter letras sem acento, números, '.', '_', '/' e '-', "
            f"sem começar por '-' ou 'refs/': {valor!r}"
        )
    return None


def _sha(valor):
    if not isinstance(valor, str) or not RE_SHA.fullmatch(valor):
        return f"SHA deve ter 40 hexadecimais minúsculos: {valor!r}"
    return None


def _sha_ou_nulo(valor):
    return None if valor is None else _sha(valor)


def _numero(valor):
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        return f"número de PR deve ser inteiro positivo: {valor!r}"
    return None


def _texto(valor):
    if not isinstance(valor, str):
        return "deve ser texto"
    return None


def _texto_cheio(valor):
    if not isinstance(valor, str) or not valor.strip():
        return "deve ser texto não vazio"
    return None


def _chave(valor):
    if not isinstance(valor, str) or not RE_CHAVE.fullmatch(valor):
        return f"chave de card deve ser como PROJ-12: {valor!r}"
    return None


def _versao(valor):
    if not isinstance(valor, str) or not RE_VERSAO.fullmatch(valor):
        return f"versão deve ser como v1.2.3: {valor!r}"
    return None


# Tipos de ação e os campos de cada um, na ordem da tabela da spec entrega-02.
ACOES = {
    "force_push": {
        "branch": _branch,
        "de": _sha,
        "sobre": _sha,
        "pai": _sha,
        "pr": _numero,
    },
    "redirecionar_pr": {
        "numero": _numero,
        "para": _branch,
    },
    "recuperar_pr": {
        "numero": _numero,
        "branch_nova": _branch,
        "pai": _sha_ou_nulo,
    },
    "jira": {
        "chave": _chave,
        "transicao": _texto_cheio,
        "comentario": _texto,
    },
    "changelog": {
        "versao": _versao,
        "assunto": _texto_cheio,
        "entrada": _texto_cheio,
    },
    "pr_release": {
        "de": _branch,
        "para": _branch,
        "titulo": _texto_cheio,
        "corpo": _texto,
    },
}

CAMPOS_ESTADO = {
    "base": _branch,
    "base_sha": _sha,
    "producao": _branch,
    "producao_sha": _sha,
}


# ---------------------------------------------------------------- validação


def _acao(indice, acao):
    """Erros de uma ação da lista `acoes`."""
    onde = f"acoes[{indice}]"
    if not isinstance(acao, dict):
        return [f"{onde}: deve ser um objeto"]
    tipo = acao.get("tipo")
    if not isinstance(tipo, str) or tipo not in ACOES:
        return [f"{onde}.tipo: tipo de ação desconhecido: {tipo!r}"]
    campos = ACOES[tipo]
    erros = []
    for nome, verificar in campos.items():
        if nome not in acao:
            erros.append(f"{onde}.{nome}: falta o campo ({tipo})")
            continue
        erro = verificar(acao[nome])
        if erro:
            erros.append(f"{onde}.{nome}: {erro}")
    for nome in acao:
        if nome != "tipo" and nome not in campos:
            erros.append(f"{onde}.{nome}: campo a mais em {tipo}")
    return erros


def _resumo(dados):
    """Erros do `resumo`, que nos dois arquivos vai para o Telegram."""
    if "resumo" not in dados:
        return ["resumo: falta o campo"]
    if not isinstance(dados["resumo"], str):
        return ["resumo: deve ser texto"]
    if len(dados["resumo"]) > RESUMO_MAX:
        return [f"resumo: tem {len(dados['resumo'])} caracteres, o máximo é {RESUMO_MAX}"]
    return []


def validar_plano(dados):
    """Lista de erros do plano; vazia quando ele segue o contrato."""
    if not isinstance(dados, dict):
        return ["o plano deve ser um objeto JSON"]
    erros = []

    if "versao" not in dados:
        erros.append("versao: falta o campo")
    elif isinstance(dados["versao"], bool) or dados["versao"] != VERSAO:
        erros.append(f"versao: deve ser {VERSAO}, veio {dados['versao']!r}")

    if "repositorio" not in dados:
        erros.append("repositorio: falta o campo")
    elif not isinstance(dados["repositorio"], str) or not RE_REPOSITORIO.fullmatch(
        dados["repositorio"]
    ):
        erros.append(f"repositorio: deve ser dono/nome, veio {dados['repositorio']!r}")

    if "estado" not in dados:
        erros.append("estado: falta o campo")
    elif not isinstance(dados["estado"], dict):
        erros.append("estado: deve ser um objeto")
    else:
        estado = dados["estado"]
        for nome, verificar in CAMPOS_ESTADO.items():
            if nome not in estado:
                erros.append(f"estado.{nome}: falta o campo")
                continue
            erro = verificar(estado[nome])
            if erro:
                erros.append(f"estado.{nome}: {erro}")

    erros += _resumo(dados)

    if "acoes" not in dados:
        erros.append("acoes: falta o campo")
    elif not isinstance(dados["acoes"], list):
        erros.append("acoes: deve ser uma lista")
    else:
        for indice, acao in enumerate(dados["acoes"]):
            erros += _acao(indice, acao)

    return erros


def validar_relatorio(dados):
    """Lista de erros do relatório; vazia quando ele segue o contrato."""
    if not isinstance(dados, dict):
        return ["o relatório deve ser um objeto JSON"]
    erros = []

    if "situacao" not in dados:
        erros.append("situacao: falta o campo")
    elif dados["situacao"] not in SITUACOES:
        erros.append(
            f"situacao: deve ser {', '.join(SITUACOES)}; veio {dados['situacao']!r}"
        )

    erros += _resumo(dados)

    if "links" not in dados:
        erros.append("links: falta o campo")
    elif not isinstance(dados["links"], list) or not all(
        isinstance(link, str) for link in dados["links"]
    ):
        erros.append("links: deve ser uma lista de textos")

    return erros


# ---------------------------------------------------------------- leitura


def _ler_json(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            return json.load(arquivo)
    except OSError as e:
        raise PlanoInvalido([f"não deu para ler o arquivo: {e.strerror or e}"]) from e
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise PlanoInvalido([f"JSON inválido: {e}"]) from e


def ler_plano(caminho):
    """O plano validado, ou `PlanoInvalido` com os erros."""
    dados = _ler_json(caminho)
    erros = validar_plano(dados)
    if erros:
        raise PlanoInvalido(erros)
    return dados


def ler_relatorio(caminho):
    """O relatório validado, ou `PlanoInvalido` com os erros."""
    dados = _ler_json(caminho)
    erros = validar_relatorio(dados)
    if erros:
        raise PlanoInvalido(erros)
    return dados


# ---------------------------------------------------------------- CLI

USO = "uso: plano.py validar-plano <arquivo> | validar-relatorio <arquivo>"
LEITORES = {"validar-plano": ler_plano, "validar-relatorio": ler_relatorio}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] not in LEITORES:
        print(USO, file=sys.stderr)
        return 2
    acao, caminho = argv
    try:
        LEITORES[acao](caminho)
    except PlanoInvalido as e:
        for erro in e.erros:
            print(f"{caminho}: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
