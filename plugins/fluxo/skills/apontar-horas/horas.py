#!/usr/bin/env python3
"""Mede o tempo que a pessoa passou interagindo com o Claude Code num dia.

    python3 horas.py medir [--dia AAAA-MM-DD] [--projetos DIR] [--registro DIR]
    python3 horas.py registrar [--registro DIR] < itens.json
    python3 horas.py planejamento <tema> [--repo DIR] [--dia AAAA-MM-DD]

`medir` lê os transcripts das sessões (`~/.claude/projects/*/*.jsonl`), monta uma
janela em torno de cada mensagem da pessoa e diz, por repositório, para qual card
ou épico do Jira foi o tempo. Imprime JSON. Não escreve nada.

A janela de uma mensagem vai de até `LEITURA` antes dela (desde o último evento da
sessão: a pessoa lendo a resposta e escrevendo) até `RESPOSTA` depois (a pessoa
acompanhando a resposta, que termina no último evento antes da próxima mensagem).
Execução autônoma além disso não conta. Janelas de sessões diferentes que se
sobrepõem são divididas igualmente, para o total do dia ser o tempo de relógio.
A janela conta no dia da mensagem que a abriu, inteira e sem corte na meia-noite:
uma conversa que atravessa a virada fica toda no dia em que começou, e os 15 min de
leitura antes de uma mensagem às 00:05 contam no dia dela.

O destino de cada janela sai do comando do fluxo ativo na sessão e da branch:

- `intake`, `estimator`, `specs`, `jira`, `entregar` e `reporter`: o épico do grupo
  (`jira:` da visão geral). Grupo sem épico fica pendente, pelo tema.
- `implementar`: os cards das specs cujas branches a sessão usou, em partes iguais.
- `iniciar`: sem destino.
- `apontar-horas`: não conta, até o último `registrar` dele. O que vem depois na
  mesma sessão é trabalho comum. O tempo que ficou de fora sai em `ignorado`.
- Sem comando, ou `revisar`: o card da branch (`<PROJ>-<n>` no nome ou o `id` de
  uma spec), senão o grupo cujos arquivos a sessão editou, senão sem destino.

`registrar` lê `{"itens": [...]}` da entrada e grava cada item no registro do dia
dele (`<registro>/<dia>.json`), trocando o item de mesma identidade. O registro
guarda o que foi lançado (com o `worklog`), o que está pendente, o que foi
descartado e a sessão sem destino que foi atribuída a um card, para a próxima
rodada não lançar de novo. O trabalho fora do Claude entra com `manual: true`, numa
linha própria: ele não se confunde com o medido do mesmo card. Um registro que não
dá para ler para o script: tratá-lo como vazio lançaria tudo de novo.

`planejamento` soma as horas de planejamento de um grupo (as do épico e as
pendentes do tema): o registro de todos os dias mais o que o `dia` mediu e ainda
não registrou. O `estimator` e o `reporter` usam.

Só usa a biblioteca padrão do Python.
"""

import argparse
import glob
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

try:
    import fcntl
except ImportError:  # Windows: sem trava entre dois `registrar` simultâneos
    fcntl = None

FUSO = ZoneInfo("America/Sao_Paulo")
LEITURA = 15 * 60
RESPOSTA = 5 * 60
MULTIPLO = 5  # minutos: o proposto é arredondado para cima neste múltiplo
MINIMO = 60  # segundos: destino com menos que isso no dia não aparece

PLANEJAMENTO = {"intake", "estimator", "specs", "jira", "entregar", "reporter"}
IGNORAR = {"apontar-horas"}
SEM_DESTINO = {"iniciar"}
NAO_HUMANO = ("<local-command-stdout>", "<local-command-caveat>", "<task-notification>")
RECUSA = "The user doesn't want to proceed"
COMANDO = re.compile(
    r"<command-name>/fluxo:([\w-]+)</command-name>.*?<command-args>(.*?)</command-args>",
    re.S,
)
BRANCH_EM_COMANDO = re.compile(
    r"\b(?:feat|fix|refactor|perf|docs|test|chore|build|ci|style)/[A-Za-z0-9._-]+"
)
ID_NA_BRANCH = re.compile(r"^[a-z]+/([a-z0-9]+-\d{2})(?:-|$)")
REGISTRAR = re.compile(r"horas\.py[\"']?\s+registrar\b")
FERRAMENTAS_DE_ESCRITA = {"Write", "Edit", "MultiEdit", "NotebookEdit"}


# ---------------------------------------------------------------- configuração


def ler_yaml_simples(caminho):
    """`secao.chave` → valor das duas primeiras camadas de um YAML simples."""
    valores = {}
    secao = None
    with open(caminho, encoding="utf-8") as arquivo:
        for linha in arquivo:
            linha = re.sub(r"(^|\s)#.*$", "", linha.rstrip("\n"))
            if not linha.strip():
                continue
            recuo = len(linha) - len(linha.lstrip())
            par = re.match(r"\s*([A-Za-z_][\w-]*):\s*(.*)$", linha)
            if not par:
                continue
            chave, valor = par.group(1), par.group(2).strip().strip("'\"")
            if not recuo:
                secao = chave
                valores[chave] = valor
            elif secao and recuo <= 2:
                valores[f"{secao}.{chave}"] = valor
    return valores


def ler_frontmatter(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            texto = arquivo.read()
    except OSError:
        return {}
    achado = re.match(r"---\r?\n(.*?)\r?\n---", texto, re.S)
    dados = {}
    for linha in achado.group(1).splitlines() if achado else []:
        linha = re.sub(r"(^|\s)#.*$", "", linha)
        par = re.match(r"([A-Za-z_][\w-]*):\s*(.*)$", linha)
        if par:
            dados[par.group(1)] = par.group(2).strip().strip("'\"")
    return dados


def git(diretorio, *args):
    try:
        resultado = subprocess.run(
            ["git", "-C", diretorio, *args], capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return resultado.stdout.strip() if resultado.returncode == 0 else ""


class Repo:
    """Um repositório: raiz, `fluxo.yml` e o índice das specs."""

    def __init__(self, raiz):
        self.raiz = raiz
        caminho = os.path.join(raiz, ".claude", "fluxo.yml")
        self.config = ler_yaml_simples(caminho) if os.path.isfile(caminho) else None
        cfg = self.config or {}
        self.site = cfg.get("jira.site", "")
        self.projeto = cfg.get("jira.projeto", "")
        self.specs_dir = os.path.join(raiz, cfg.get("specs.dir") or "docs")
        self.chave = (
            re.compile(rf"(?<![A-Za-z0-9]){re.escape(self.projeto)}-(\d+)", re.I)
            if self.projeto
            else None
        )
        self._indice = None
        self._temas = {}

    def indice(self):
        """Épico de cada tema e, por `id` e por chave, a spec de cada grupo."""
        if self._indice is None:
            epicos, specs, chaves = {}, {}, {}
            for visao in glob.glob(os.path.join(self.specs_dir, "*", "00-VISAO-GERAL.md")):
                tema = os.path.basename(os.path.dirname(visao))
                epicos[tema] = ler_frontmatter(visao).get("jira", "")
                if epicos[tema]:
                    chaves[epicos[tema].upper()] = tema
            for arquivo in glob.glob(os.path.join(self.specs_dir, "*", "[0-9][0-9]-*.md")):
                if os.path.basename(arquivo).startswith("00-"):
                    continue
                tema = os.path.basename(os.path.dirname(arquivo))
                dados = ler_frontmatter(arquivo)
                if dados.get("id"):
                    specs[dados["id"]] = (tema, dados.get("jira", ""))
                if dados.get("jira"):
                    chaves.setdefault(dados["jira"].upper(), tema)
            self._indice = (epicos, specs, chaves)
        return self._indice

    def tema_existe(self, tema):
        if tema not in self._temas:
            self._temas[tema] = bool(tema) and os.path.isdir(
                os.path.join(self.specs_dir, tema)
            )
        return self._temas[tema]

    def epico(self, tema):
        return self.indice()[0].get(tema, "")

    def do_epico(self, item):
        """Se a `chave` do item é o épico do `tema` dele, e não o card de uma spec.

        Sem o épico na visão geral (o PR com as chaves ainda não teve merge), as
        chaves dos cards também não estão nela, e nada aqui distingue um do outro: só
        vale o `epico` que quem registra põe no item.
        """
        chave, tema = (item.get("chave") or "").upper(), item.get("tema")
        if not chave or not tema:
            return False
        return bool(item.get("epico")) or chave == self.epico(tema).upper()


_repos = {}


def raiz_git(diretorio):
    """Raiz da worktree principal do repositório do diretório, ou None."""
    comum = git(diretorio, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if comum.endswith("/.git"):
        return os.path.dirname(comum)
    return git(diretorio, "rev-parse", "--show-toplevel") or None


def raiz_da_pasta_apagada(pasta, outros):
    """O repositório de uma pasta que não existe mais, como a worktree de uma spec.

    A worktree fica ao lado do repositório, com o nome dele no começo
    (`../<repo>-<id>`). Sem um vizinho assim, vale o repositório de outra pasta da
    mesma sessão.
    """
    if not os.path.isabs(pasta):
        return None
    while not os.path.isdir(os.path.dirname(pasta)):
        pasta = os.path.dirname(pasta)
    pai, nome = os.path.split(pasta)
    partes = nome.split("-")
    for n in range(len(partes) - 1, 0, -1):
        vizinho = os.path.join(pai, "-".join(partes[:n]))
        if os.path.exists(os.path.join(vizinho, ".git")):
            return raiz_git(vizinho)
    for outro in (pai, *outros):  # `pai`: uma subpasta do repositório, apagada
        raiz = raiz_git(outro) if os.path.isdir(outro) else None
        if raiz:
            return raiz
    return None


def achar_repo(cwd, outros=(), avisos=None):
    """O `Repo` do diretório da sessão; numa worktree, o da worktree principal.

    `outros` são as outras pastas da sessão, para quando a pasta não existe mais.
    """
    if not cwd:
        return None
    base = cwd.split("/.claude/worktrees/")[0]
    if base not in _repos:
        if os.path.isdir(base):
            raiz = raiz_git(base)
        else:
            raiz = raiz_da_pasta_apagada(base, outros)
            if avisos is not None:
                onde = f"contei em `{raiz}`" if raiz else "e não achei o repositório dela"
                avisos.append(f"a pasta `{base}` não existe mais: {onde}")
        _repos[base] = Repo(raiz or base)
    return _repos[base]


# ---------------------------------------------------------------- transcripts


def instante(texto):
    return datetime.fromisoformat(texto.replace("Z", "+00:00")).timestamp()


def texto_do_conteudo(conteudo):
    if isinstance(conteudo, str):
        return conteudo
    return "\n".join(
        bloco["text"]
        for bloco in conteudo or []
        if isinstance(bloco, dict) and isinstance(bloco.get("text"), str)
    )


def humano(registro):
    """Se a linha do transcript é uma ação da pessoa."""
    if registro.get("type") != "user" or registro.get("isMeta"):
        return False
    if registro.get("isCompactSummary"):
        return False
    origem = registro.get("origin")
    if isinstance(origem, dict) and origem.get("kind", "human") != "human":
        return False  # outra sessão, um subagente, uma notificação
    conteudo = (registro.get("message") or {}).get("content")
    if isinstance(conteudo, str):
        return not conteudo.lstrip().startswith(NAO_HUMANO)
    blocos = [b for b in conteudo or [] if isinstance(b, dict)]
    textos = [str(b.get("text") or "") for b in blocos if b.get("type") == "text"]
    if any(not texto.lstrip().startswith(NAO_HUMANO) for texto in textos):
        return True
    resultado = registro.get("toolUseResult")
    if isinstance(resultado, dict) and "answers" in resultado:
        return True  # resposta a uma pergunta do Claude
    return any(
        bloco.get("type") == "tool_result"
        and bloco.get("is_error")
        and texto_do_conteudo(bloco.get("content")).lstrip().startswith(RECUSA)
        for bloco in blocos
    )  # recusa de uma ferramenta; a frase no meio de uma saída não é


def ler_evento(registro):
    """O que interessa de uma linha do transcript, ou None se ela não é um evento."""
    if (
        registro.get("type") not in ("user", "assistant")
        or registro.get("isSidechain")
        or not registro.get("timestamp")
    ):
        return None
    evento = {
        "t": instante(registro["timestamp"]),
        "humano": humano(registro),
        "cwd": registro.get("cwd") or "",
        "branch": registro.get("gitBranch") or "",
        "texto": "",
        "escritos": [],
        "comandos": [],
    }
    conteudo = (registro.get("message") or {}).get("content")
    if evento["humano"]:
        evento["texto"] = texto_do_conteudo(conteudo)
    if registro["type"] == "assistant" and isinstance(conteudo, list):
        for bloco in conteudo:
            if not isinstance(bloco, dict) or bloco.get("type") != "tool_use":
                continue
            entrada = bloco.get("input") or {}
            if bloco.get("name") in FERRAMENTAS_DE_ESCRITA:
                evento["escritos"].append(
                    str(entrada.get("file_path") or entrada.get("notebook_path") or "")
                )
            elif bloco.get("name") == "Bash":
                evento["comandos"].append(str(entrada.get("command") or ""))
    return evento


def ler_sessao(caminho, avisos=None):
    """Eventos da sessão principal, em ordem, com o que interessa de cada um.

    O formato do transcript não é documentado e muda: a linha que não dá para ler é
    pulada, e um aviso diz quantas.
    """
    eventos = []
    puladas = 0
    with open(caminho, encoding="utf-8", errors="replace") as arquivo:
        for linha in arquivo:
            if not linha.strip():
                continue
            try:
                evento = ler_evento(json.loads(linha))
            except (ValueError, TypeError, AttributeError, OverflowError, RecursionError):
                # A última linha de uma sessão aberta pode estar pela metade.
                puladas += linha.endswith("\n")
                continue
            if evento:
                eventos.append(evento)
    if puladas and avisos is not None:
        avisos.append(f"{puladas} linha(s) que não sei ler em `{caminho}`")
    eventos.sort(key=lambda e: e["t"])
    return eventos


def janelas_da_sessao(eventos):
    """Uma janela `(inicio, fim, indice)` por mensagem da pessoa."""
    janelas = []
    for i, evento in enumerate(eventos):
        if not evento["humano"]:
            continue
        t = evento["t"]
        inicio = max(eventos[i - 1]["t"], t - LEITURA) if i else t
        fim = t
        for seguinte in eventos[i + 1 :]:
            if seguinte["humano"]:
                break
            fim = seguinte["t"]
        janelas.append((inicio, min(fim, t + RESPOSTA), i))
    return janelas


def segmentos(eventos):
    """Índice do evento → segmento: a sessão é cortada a cada comando do fluxo.

    O segmento do `apontar-horas` acaba na primeira mensagem depois do turno que rodou
    o `registrar`: dali em diante a sessão segue com outro trabalho. Se a pessoa pede
    outro lançamento sem repetir o comando, só o turno com o `registrar` novo fica de
    fora; o trabalho entre os dois já pode ter sido lançado e continua contando.
    """
    humanos = [i for i, e in enumerate(eventos) if e["humano"]]
    fim_do_turno = dict(zip(humanos, [*humanos[1:], len(eventos)]))

    def registra(i):
        turno = eventos[i : fim_do_turno[i]]
        return any(REGISTRAR.search(c) for e in turno for c in e["comandos"])

    def novo(comando=None, args=""):
        return {"comando": comando, "args": args, "eventos": []}

    atual = novo()
    retomar = None  # o segmento que segue depois de um turno só de `registrar`
    registrou = False
    por_evento = []
    for i, evento in enumerate(eventos):
        if evento["humano"]:
            achado = COMANDO.search(evento["texto"])
            if achado:
                atual, retomar = novo(achado.group(1), achado.group(2)), None
                registrou = atual["comando"] in IGNORAR and registra(i)
            else:
                if retomar:
                    atual, retomar = retomar, None
                elif atual["comando"] in IGNORAR and registrou:
                    atual, registrou = novo(), False
                if registra(i):
                    if atual["comando"] in IGNORAR:
                        registrou = True
                    else:
                        atual, retomar = novo("apontar-horas"), atual
        atual["eventos"].append(evento)
        por_evento.append(atual)
    return por_evento


# ---------------------------------------------------------------- destino


def chave_da_branch(repo, branch):
    """Card de uma branch, pela chave no nome ou pelo `id` da spec; e o tema."""
    if not branch:
        return "", ""
    if repo.chave:
        achado = repo.chave.search(branch)
        if achado:
            chave = f"{repo.projeto.upper()}-{achado.group(1)}"
            return chave, repo.indice()[2].get(chave, "")
    achado = ID_NA_BRANCH.match(branch)
    if achado and achado.group(1) in repo.indice()[1]:
        tema, chave = repo.indice()[1][achado.group(1)]
        return chave, tema
    return "", ""


def tema_do_segmento(repo, segmento):
    """Grupo de que o segmento trata: pelos argumentos ou pelos arquivos editados."""
    epicos, specs, chaves = repo.indice()
    pasta = os.path.relpath(repo.specs_dir, repo.raiz)
    for palavra in segmento["args"].split():
        palavra = palavra.strip("'\"`,.").rstrip("/")
        if palavra.startswith(pasta + "/"):
            palavra = palavra[len(pasta) + 1 :]
        if repo.tema_existe(palavra):
            return palavra
        if palavra.upper() in chaves:
            return chaves[palavra.upper()]
        if palavra in specs:
            return specs[palavra][0]
    # Pelos arquivos editados: a pasta de um grupo que existe hoje, mesmo que o
    # `specs.dir` tenha mudado de lugar depois.
    contagem = Counter()
    for evento in segmento["eventos"]:
        for caminho in evento["escritos"]:
            partes = os.path.normpath(caminho).split(os.sep)[:-1] if caminho else []
            for parte in reversed(partes):
                if repo.tema_existe(parte):
                    contagem[parte] += 1
                    break
    return contagem.most_common(1)[0][0] if contagem else ""


def destino_do_tema(repo, tema):
    epico = repo.epico(tema)
    return {"chave": epico, "tema": tema} if epico else {"pendente": True, "tema": tema}


def cards_do_segmento(repo, segmento, tema):
    """Cards das specs que uma sessão do implementar tocou, fora o épico."""
    branches = set()
    for evento in segmento["eventos"]:
        branches.add(evento["branch"])
        for comando in evento["comandos"]:
            branches.update(BRANCH_EM_COMANDO.findall(comando))
    epico = repo.epico(tema).upper() if tema else ""
    cards = set()
    for branch in branches:
        chave, _ = chave_da_branch(repo, branch)
        if chave and chave.upper() != epico:
            cards.add(chave.upper())
    for palavra in segmento["args"].split():
        if repo.chave and repo.chave.fullmatch(palavra) and palavra.upper() != epico:
            cards.add(palavra.upper())
    return sorted(cards)


def lembrar(segmento, nome, repo, conta):
    """O resultado de `conta()`, feita uma vez por segmento e repositório."""
    feitas = segmento.setdefault("feitas", {})
    if (nome, repo.raiz) not in feitas:
        feitas[nome, repo.raiz] = conta()
    return feitas[nome, repo.raiz]


def destinos(repo, segmento, evento):
    """Lista de destinos (repartidos igualmente) de uma janela; vazia = não conta."""
    comando = segmento["comando"]
    if comando in IGNORAR:
        return []
    if comando in SEM_DESTINO or not repo.config:
        return [{"sem_destino": True}]
    tema = lembrar(segmento, "tema", repo, lambda: tema_do_segmento(repo, segmento))
    if comando in PLANEJAMENTO and tema:
        return [destino_do_tema(repo, tema)]
    if comando == "implementar":
        cards = lembrar(
            segmento, "cards", repo, lambda: cards_do_segmento(repo, segmento, tema)
        )
        if cards:
            return [{"chave": c, "tema": repo.indice()[2].get(c, tema)} for c in cards]
        if tema:
            return [destino_do_tema(repo, tema)]
    chave, tema_da_chave = chave_da_branch(repo, evento["branch"])
    if chave:
        return [{"chave": chave, "tema": tema_da_chave}]
    if tema_da_chave:
        return [destino_do_tema(repo, tema_da_chave)]
    if tema:
        return [destino_do_tema(repo, tema)]
    return [{"sem_destino": True}]


# ---------------------------------------------------------------- medição


def limites_do_dia(dia):
    inicio = datetime.combine(dia, time(0), FUSO)
    return inicio.timestamp(), (inicio + timedelta(days=1)).timestamp()


def formatar_started(segundos):
    momento = datetime.fromtimestamp(segundos, FUSO)
    return momento.strftime("%Y-%m-%dT%H:%M:%S.000%z")


def formatar_horas(segundos):
    minutos = round(segundos / 60)
    return f"{minutos // 60}h{minutos % 60:02d}" if minutos >= 60 else f"{minutos} min"


def arredondar(segundos):
    if segundos <= 0:
        return 0
    return math.ceil(segundos / 60 / MULTIPLO) * MULTIPLO


def resumo(segmento):
    """Primeira mensagem da pessoa no segmento; de um comando, só os argumentos."""
    for evento in segmento["eventos"]:
        texto = evento["texto"] if evento["humano"] else ""
        if "<command-name>" in texto:
            achado = COMANDO.search(texto)
            texto = achado.group(2) if achado else ""  # `/model opus` não resume nada
        texto = " ".join(re.sub(r"<[^>]+>", " ", texto).split())
        if texto:
            return texto[:120]
    return ""


def identidade(item):
    if item.get("manual"):
        alvo = item.get("chave", "").upper() or f"tema:{item.get('tema', '')}"
        return f"{item['repo']}|{alvo}|manual:{item.get('started', '')}"
    if item.get("chave"):
        return f"{item['repo']}|{item['chave'].upper()}"
    if item.get("pendente"):
        return f"{item['repo']}|tema:{item['tema']}"
    return f"{item['repo']}|sessao:{item.get('sessao', '')}"


def medir(dia, projetos, registro_dir):
    inicio_dia, fim_dia = limites_do_dia(dia)
    janelas = []  # (inicio, fim, sessao, repo, [destinos], segmento, evento)
    avisos = []
    ignorado = 0.0
    for caminho in glob.glob(os.path.join(projetos, "*", "*.jsonl")):
        try:
            if os.path.getmtime(caminho) < inicio_dia:
                continue
        except OSError:
            continue
        try:
            eventos = ler_sessao(caminho, avisos)
        except OSError as erro:
            avisos.append(f"não consegui ler `{caminho}`: {erro.strerror}")
            continue
        if not eventos or eventos[0]["t"] >= fim_dia:
            continue
        sessao = os.path.splitext(os.path.basename(caminho))[0]
        por_evento = segmentos(eventos)
        pastas = list(dict.fromkeys(e["cwd"] for e in eventos if e["cwd"]))
        for inicio, fim, i in janelas_da_sessao(eventos):
            evento = eventos[i]
            # A janela conta inteira no dia da mensagem que a abriu, sem corte na
            # meia-noite: os minutos que passam dela ficam com esse dia.
            if not inicio_dia <= evento["t"] < fim_dia or fim <= inicio:
                continue
            repo = achar_repo(evento["cwd"], pastas, avisos)
            if repo is None:
                continue
            alvos = destinos(repo, por_evento[i], evento)
            if alvos:
                janelas.append((inicio, fim, sessao, repo, alvos, por_evento[i], evento))
            else:
                ignorado += fim - inicio

    # Varredura: cada trecho de tempo é dividido entre as sessões ativas nele.
    pontos = sorted({p for j in janelas for p in j[:2]})
    abrem = sorted(range(len(janelas)), key=lambda k: janelas[k][0], reverse=True)
    acumulado = defaultdict(float)  # índice da janela → segundos
    ativas = []
    total = 0.0
    for a, b in zip(pontos, pontos[1:]):
        while abrem and janelas[abrem[-1]][0] <= a:
            ativas.append(abrem.pop())
        ativas = [k for k in ativas if janelas[k][1] >= b]
        if not ativas:
            continue
        total += b - a
        por_sessao = Counter(janelas[k][2] for k in ativas)
        for k in ativas:
            acumulado[k] += (b - a) / len(por_sessao) / por_sessao[janelas[k][2]]

    itens = {}
    for k, (inicio, fim, sessao, repo, alvos, segmento, evento) in enumerate(janelas):
        for alvo in alvos:
            item = {"repo": repo.raiz, **alvo}
            if alvo.get("sem_destino"):
                item["sessao"] = sessao
            chave = identidade(item)
            atual = itens.setdefault(
                chave,
                {
                    **item,
                    "medido_s": 0.0,
                    "started_s": inicio,
                    "fases": set(),
                    "sessoes": set(),
                    "branch": evento["branch"],
                    "resumo": resumo(segmento) if alvo.get("sem_destino") else "",
                },
            )
            atual["medido_s"] += acumulado[k] / len(alvos)
            atual["started_s"] = min(atual["started_s"], inicio)
            atual["fases"].add(segmento["comando"] or "sem comando")
            atual["sessoes"].add(sessao[:8])

    registro = ler_registro(registro_dir, dia)
    repos = {}
    for chave, item in sorted(itens.items(), key=lambda par: par[1]["started_s"]):
        if item["medido_s"] < MINIMO and chave not in registro:
            continue  # um `/clear` ou `/model` solto não vira apontamento
        repo = _repo_por_raiz(item["repo"])
        bloco = repos.setdefault(
            item["repo"],
            {
                "repo": item["repo"],
                "fluxo": bool(repo.config),
                "site": repo.site,
                "projeto": repo.projeto,
                "destinos": [],
                "sem_destino": [],
            },
        )
        medido = round(item.pop("medido_s"))
        saida = {
            **{c: v for c, v in item.items() if c not in ("started_s", "fases", "sessoes")},
            "medido_s": medido,
            "medido": formatar_horas(medido),
            # Os minutos de leitura antes da meia-noite contam neste dia, e o worklog
            # também começa nele.
            "started": formatar_started(max(item["started_s"], inicio_dia)),
            "fases": sorted(item["fases"]),
            "sessoes": sorted(item["sessoes"]),
        }
        anterior = registro.get(chave)
        if anterior is None and repo.do_epico(item):
            # o grupo ganhou épico depois de o tempo ficar pendente hoje
            anterior = registro.get(identidade({**item, "chave": "", "pendente": True}))
        saida.update(proposta(medido, anterior))
        bloco["sem_destino" if item.get("sem_destino") else "destinos"].append(saida)

    return {
        "dia": dia.isoformat(),
        "fuso": "America/Sao_Paulo",
        "janela": {"leitura_min": LEITURA // 60, "resposta_min": RESPOSTA // 60},
        "total_s": round(total),
        "total": formatar_horas(total),
        "ignorado": formatar_horas(ignorado),
        "repos": list(repos.values()),
        "sumiram": sumiram(registro, itens),
        "pendentes": pendentes_antigos(registro_dir, dia),
        "avisos": list(dict.fromkeys(avisos)),
    }


def sumiram(registro, itens):
    """O que foi registrado neste dia e a medição de agora não acha mais.

    O tempo passou para outro destino (a sessão editou outro grupo, a branch mudou),
    onde volta como novo, ou o transcript foi apagado: só a pessoa sabe o que sobra.
    Vale para o lançado e também para o pendente, o atribuído a um card e o
    descartado, cujo tempo seria oferecido de novo sem ninguém notar.
    """
    saida = []
    for chave, item in registro.items():
        if item.get("manual") or item.get("medido_s", 0) < MINIMO or chave in itens:
            continue
        if item.get("pendente"):
            # O grupo ganhou épico: o pendente é o mesmo destino, com outra chave.
            epico = _repo_por_raiz(item["repo"]).epico(item.get("tema", ""))
            if epico and identidade({"repo": item["repo"], "chave": epico}) in itens:
                continue
        saida.append(item)
    return saida


def proposta(medido, anterior):
    """O que fazer com o destino, dado o que o registro já tem dele.

    `minutos` − o arredondado do `medido_s` registrado é o ajuste que a pessoa fez. O
    proposto é sempre o medido de agora, arredondado uma vez só, mais esse ajuste.
    """
    if not anterior:
        return {"proposto_min": arredondar(medido), "acao": "lancar", "registro": None}
    status = anterior.get("status")
    registrado = anterior.get("medido_s", 0)
    minutos = anterior.get("minutos", 0)
    delta = medido - registrado
    proposto = max(arredondar(medido) + minutos - arredondar(registrado), 0)
    if status == "lancado":
        acao = "nada"
        if delta >= MINIMO and proposto > minutos:
            acao = "editar"
        elif delta <= -MINIMO and proposto < minutos:
            acao = "reduzir"
        return {
            "proposto_min": minutos if acao == "nada" else proposto,
            "acao": acao,
            "registro": anterior,
        }
    if status == "atribuido" and delta <= -MINIMO:
        # Parte do tempo mudou de destino, onde volta como novo; o worklog do card que a
        # recebeu ainda tem tudo.
        return {"proposto_min": arredondar(medido), "acao": "reduzir", "registro": anterior}
    if status in ("descartado", "atribuido"):
        # Só o que veio depois da decisão da pessoa volta a ser proposto.
        cresceu = delta >= MINIMO
        return {
            "proposto_min": arredondar(delta) if cresceu else 0,
            "acao": "lancar" if cresceu else "nada",
            "registro": anterior,
        }
    return {"proposto_min": proposto, "acao": "lancar", "registro": anterior}


def _repo_por_raiz(raiz):
    for repo in _repos.values():
        if repo.raiz == raiz:
            return repo
    return _repos.setdefault(raiz, Repo(raiz))


# ---------------------------------------------------------------- registro


def caminho_registro(registro_dir, dia):
    return os.path.join(registro_dir, f"{dia.isoformat()}.json")


def ler_itens(caminho):
    """Os itens de um arquivo do registro; o que não existe não tem nenhum."""
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            itens = json.load(arquivo)["itens"]
        for item in itens:
            identidade(item)
    except FileNotFoundError:
        return []
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as erro:
        raise SystemExit(
            f"não consegui ler o registro {caminho} ({type(erro).__name__}: {erro}). "
            "Corrija ou mova o arquivo: sem ele, o que já foi lançado seria lançado de novo."
        ) from erro
    return itens


def ler_registro(registro_dir, dia):
    return {identidade(item): item for item in ler_itens(caminho_registro(registro_dir, dia))}


def dias_registrados(registro_dir):
    """`(dia, itens)` de cada arquivo do registro, em ordem."""
    for caminho in sorted(glob.glob(os.path.join(registro_dir, "*.json"))):
        nome = os.path.splitext(os.path.basename(caminho))[0]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", nome):
            yield nome, ler_itens(caminho)


def pendentes_antigos(registro_dir, dia):
    """Itens pendentes de outros dias, com o épico se o grupo já tiver um.

    Do próprio dia, só o trabalho fora do Claude: o resto a medição já traz.
    """
    saida = []
    for nome, itens in dias_registrados(registro_dir):
        for item in itens:
            if item.get("status") != "pendente" or not item.get("pendente"):
                continue
            if nome == dia.isoformat() and not item.get("manual"):
                continue
            repo = _repo_por_raiz(item["repo"])
            saida.append({**item, "dia": nome, "epico": repo.epico(item.get("tema", ""))})
    return saida


@contextmanager
def trava(registro_dir):
    """Um `registrar` de cada vez: dois juntos perderiam o item de um deles."""
    with open(os.path.join(registro_dir, ".trava"), "w") as arquivo:
        if fcntl:
            fcntl.flock(arquivo, fcntl.LOCK_EX)
        yield


def conferir_item(item, dia):
    """Para antes de gravar um item que a próxima rodada não saberia ler."""
    if not isinstance(item, dict):
        raise SystemExit("item inválido: " + json.dumps(item, ensure_ascii=False))
    texto = json.dumps(item, ensure_ascii=False)
    if not dia:
        raise SystemExit("item sem dia: " + texto)
    try:
        date.fromisoformat(dia)
    except (TypeError, ValueError):
        raise SystemExit("dia inválido: " + texto) from None
    if item.get("status") not in ("lancado", "pendente", "descartado", "atribuido"):
        raise SystemExit("status inválido: " + texto)
    if not item.get("repo"):
        raise SystemExit("item sem repo: " + texto)
    if not (item.get("chave") or item.get("sessao") or (item.get("pendente") and item.get("tema"))):
        raise SystemExit("item sem chave, tema pendente ou sessao: " + texto)
    for campo in ("minutos", "medido_s"):
        valor = item.get(campo, 0)
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or valor < 0:
            raise SystemExit(f"`{campo}` inválido: " + texto)


def registrar(registro_dir, entrada):
    os.makedirs(registro_dir, exist_ok=True)
    por_dia = defaultdict(list)
    for item in entrada.get("itens", []):
        dia = (item.get("dia") if isinstance(item, dict) else None) or entrada.get("dia")
        conferir_item(item, dia)
        por_dia[dia].append(item)
    gravados = []
    with trava(registro_dir):
        for dia, itens in sorted(por_dia.items()):
            caminho = caminho_registro(registro_dir, date.fromisoformat(dia))
            atual = ler_registro(registro_dir, date.fromisoformat(dia))
            for item in itens:
                item = {c: v for c, v in item.items() if c != "dia"}
                item["atualizado_em"] = datetime.now(FUSO).isoformat(timespec="seconds")
                if not item.get("manual") and not item.get("medido_s"):
                    # Um pendente de fora do Claude, lançado sem o `manual`, ficaria
                    # pendente e tomaria o lugar do medido do épico.
                    pendente = {**item, "chave": "", "pendente": True, "manual": True}
                    if identidade(pendente) in atual:
                        item["manual"] = True
                # Um `sumiram` resolvido (zerado) não diz nada do pendente do tema.
                resolvido = item["status"] == "descartado" and not item.get("medido_s")
                if not resolvido and _repo_por_raiz(item["repo"]).do_epico(item):
                    # o pendente do tema, lançado no épico, deixa de ser pendente
                    atual.pop(identidade({**item, "chave": "", "pendente": True}), None)
                atual[identidade(item)] = item
            gravar(caminho, {"dia": dia, "itens": list(atual.values())})
            gravados.append(caminho)
    return gravados


def gravar(caminho, dados):
    """Grava num temporário e troca: uma queda no meio não deixa o arquivo pela metade."""
    descritor, temporario = tempfile.mkstemp(dir=os.path.dirname(caminho), suffix=".tmp")
    try:
        with open(descritor, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2)
        os.replace(temporario, caminho)
    except BaseException:
        os.unlink(temporario)
        raise


def planejamento(cwd, tema, dia, projetos, registro_dir):
    """Horas de planejamento de um grupo: as do épico ou pendentes do tema.

    Soma o registro de todos os dias (lançado e pendente) e o que foi medido no
    `dia` e ainda não está registrado. Dias medidos e não apontados não entram:
    só existem nos transcripts.
    """
    repo = achar_repo(os.path.abspath(cwd))
    epico = repo.epico(tema).upper()

    def do_planejamento(item):
        if item.get("repo") != repo.raiz or item.get("tema") != tema:
            return False
        return bool(item.get("pendente")) or (epico and item.get("chave", "").upper() == epico)

    itens = []
    for nome, registrados in dias_registrados(registro_dir):
        for item in registrados:
            if do_planejamento(item) and item.get("status") in ("lancado", "pendente"):
                itens.append({"dia": nome, "status": item["status"],
                              "minutos": item.get("minutos", 0)})
    hoje = 0
    for bloco in medir(dia, projetos, registro_dir)["repos"]:
        for destino in bloco["destinos"]:
            if do_planejamento({**destino, "repo": bloco["repo"]}):
                registro = destino.get("registro") or {}
                somado = registro.get("status") in ("lancado", "pendente")
                registrado = registro.get("minutos", 0) if somado else 0
                hoje += max(destino["proposto_min"] - registrado, 0)
    lancado = sum(i["minutos"] for i in itens if i["status"] == "lancado")
    pendente = sum(i["minutos"] for i in itens if i["status"] == "pendente")
    return {
        "repo": repo.raiz,
        "tema": tema,
        "epico": epico,
        "lancado_min": lancado,
        "pendente_min": pendente,
        "hoje_nao_registrado_min": hoje,
        "total_min": lancado + pendente + hoje,
        "itens": itens,
    }


# ---------------------------------------------------------------- CLI


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="acao", required=True)
    m = sub.add_parser("medir")
    m.add_argument("--dia", default=datetime.now(FUSO).date().isoformat())
    m.add_argument("--projetos", default=os.path.expanduser("~/.claude/projects"))
    m.add_argument("--registro", default=os.path.expanduser("~/.claude/fluxo/apontamentos"))
    r = sub.add_parser("registrar")
    r.add_argument("--registro", default=os.path.expanduser("~/.claude/fluxo/apontamentos"))
    p = sub.add_parser("planejamento")
    p.add_argument("tema")
    p.add_argument("--repo", default=os.getcwd())
    p.add_argument("--dia", default=datetime.now(FUSO).date().isoformat())
    p.add_argument("--projetos", default=os.path.expanduser("~/.claude/projects"))
    p.add_argument("--registro", default=os.path.expanduser("~/.claude/fluxo/apontamentos"))
    args = parser.parse_args(argv)
    if args.acao == "medir":
        resultado = medir(date.fromisoformat(args.dia), args.projetos, args.registro)
        json.dump(resultado, sys.stdout, ensure_ascii=False, indent=2)
    elif args.acao == "planejamento":
        resultado = planejamento(args.repo, args.tema, date.fromisoformat(args.dia),
                                 args.projetos, args.registro)
        json.dump(resultado, sys.stdout, ensure_ascii=False, indent=2)
    else:
        gravados = registrar(args.registro, json.load(sys.stdin))
        json.dump({"gravados": gravados}, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
