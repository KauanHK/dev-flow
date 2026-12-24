"""Testes do horas.py da skill apontar-horas.

Rode da raiz do repositório: `python3 -m unittest discover testes`.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

CAMINHO = os.path.join(
    os.path.dirname(__file__), "..", "plugins", "fluxo", "skills", "apontar-horas", "horas.py"
)
spec = importlib.util.spec_from_file_location("horas", CAMINHO)
horas = importlib.util.module_from_spec(spec)
spec.loader.exec_module(horas)

FUSO = ZoneInfo("America/Sao_Paulo")
DIA = date(2026, 11, 29)

FLUXO_YML = """\
jira:
  site: exemplo.atlassian.net
  projeto: DES                 # comentário
git:
  base: dev
specs:
  dir: docs
"""


def ts(hhmm, dia=DIA):
    h, m = map(int, hhmm.split(":"))
    momento = datetime(dia.year, dia.month, dia.day, h, m, tzinfo=FUSO)
    return momento.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def escrever(caminho, texto):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write(texto)


class Sessao:
    """Monta um transcript `.jsonl` no formato do Claude Code."""

    def __init__(self, cwd, branch="dev"):
        self.cwd, self.branch, self.linhas = cwd, branch, []

    def _base(self, tipo, hora, **extra):
        return {"type": tipo, "timestamp": ts(hora), "cwd": self.cwd,
                "gitBranch": extra.pop("branch", self.branch), "isSidechain": False, **extra}

    def eu(self, hora, texto, **extra):
        self.linhas.append({**self._base("user", hora, **extra),
                            "message": {"role": "user", "content": texto}})
        return self

    def comando(self, hora, nome, args="", **extra):
        texto = (f"<command-message>fluxo:{nome}</command-message>\n<command-name>/fluxo:"
                 f"{nome}</command-name>\n<command-args>{args}</command-args>")
        return self.eu(hora, texto, **extra)

    def claude(self, hora, ferramentas=(), **extra):
        conteudo = [{"type": "text", "text": "ok"}] + [
            {"type": "tool_use", "id": "x", "name": nome, "input": entrada}
            for nome, entrada in ferramentas
        ]
        self.linhas.append({**self._base("assistant", hora, **extra),
                            "message": {"role": "assistant", "content": conteudo}})
        return self

    def resultado(self, hora, texto="saída", **extra):
        self.linhas.append({**self._base("user", hora, **extra), "message": {
            "role": "user", "content": [{"type": "tool_result", "content": texto}]}})
        return self

    def gravar(self, projetos, nome):
        caminho = os.path.join(projetos, "proj", f"{nome}.jsonl")
        escrever(caminho, "".join(json.dumps(l) + "\n" for l in self.linhas))


class Horas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        self.repo = os.path.join(base, "repo")
        self.projetos = os.path.join(base, "projetos")
        self.registro = os.path.join(base, "registro")
        os.makedirs(self.repo)
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        escrever(os.path.join(self.repo, ".claude", "fluxo.yml"), FLUXO_YML)
        docs = os.path.join(self.repo, "docs")
        escrever(os.path.join(docs, "grupo", "00-VISAO-GERAL.md"),
                 "---\nsigla: gr\njira: DES-10\n---\n# Grupo\n")
        escrever(os.path.join(docs, "grupo", "01-primeira.md"),
                 "---\nid: gr-01\njira: DES-11\nstatus: aprovada\n---\n# Um\n")
        escrever(os.path.join(docs, "grupo", "02-segunda.md"),
                 "---\nid: gr-02\njira: DES-12\nstatus: aprovada\n---\n# Dois\n")
        escrever(os.path.join(docs, "novo", "00-VISAO-GERAL.md"),
                 "---\nsigla: no\njira:\n---\n# Novo\n")
        horas._repos.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def sessao(self, branch="dev"):
        return Sessao(self.repo, branch)

    def medir(self, dia=DIA):
        horas._repos.clear()
        return horas.medir(dia, self.projetos, self.registro)

    def destinos(self, resultado):
        return {
            (d.get("chave") or "pendente:" + d.get("tema", "")): d
            for r in resultado["repos"] for d in r["destinos"]
        }

    def test_janela_corta_leitura_e_resposta(self):
        # 14:00 pede; Claude roda até 14:20; 14:30 responde; Claude até 14:31.
        (self.sessao("feat/des-11-um").eu("14:00", "começa").claude("14:20")
         .eu("14:30", "segue").claude("14:31").gravar(self.projetos, "a"))
        resultado = self.medir()
        # [14:00, 14:05] + [14:20, 14:31] = 16 min
        self.assertEqual(resultado["total_s"], 16 * 60)
        destino = self.destinos(resultado)["DES-11"]
        self.assertEqual(destino["proposto_min"], 20)
        self.assertTrue(destino["started"].startswith("2026-11-29T14:00:00.000-0300"))

    def test_planejamento_vai_para_o_epico_e_sem_epico_fica_pendente(self):
        (self.sessao().comando("10:00", "specs", "grupo").claude("10:04")
         .gravar(self.projetos, "a"))
        (self.sessao().comando("11:00", "intake", "o cliente pediu um relatório")
         .claude("11:03", [("Write", {"file_path": f"{self.repo}/docs/novo/requisitos.md"})])
         .gravar(self.projetos, "b"))
        destinos = self.destinos(self.medir())
        self.assertEqual(destinos["DES-10"]["medido_s"], 4 * 60)
        self.assertTrue(destinos["pendente:novo"]["pendente"])
        self.assertEqual(destinos["pendente:novo"]["medido_s"], 3 * 60)

    def test_branch_pela_chave_ou_pelo_id_da_spec(self):
        self.sessao("fix/DES-99-algo").eu("09:00", "a").claude("09:02").gravar(self.projetos, "a")
        self.sessao("feat/gr-02-segunda").eu("10:00", "b").claude("10:03").gravar(
            self.projetos, "b")
        destinos = self.destinos(self.medir())
        self.assertEqual(destinos["DES-99"]["medido_s"], 2 * 60)
        self.assertEqual(destinos["DES-12"]["medido_s"], 3 * 60)
        self.assertEqual(destinos["DES-12"]["tema"], "grupo")

    def test_implementar_divide_entre_os_cards(self):
        (self.sessao().comando("10:00", "implementar", "grupo")
         .claude("10:01", [("Bash", {"command": "git worktree add ../r-gr-01 -b feat/des-11-um dev"}),
                           ("Bash", {"command": "git worktree add ../r-gr-02 -b feat/des-12-dois dev"})])
         .claude("10:06").gravar(self.projetos, "a"))
        destinos = self.destinos(self.medir())
        self.assertEqual(set(destinos), {"DES-11", "DES-12"})
        self.assertEqual(destinos["DES-11"]["medido_s"], 150)

    def test_sessoes_simultaneas_dividem_a_sobreposicao(self):
        self.sessao("feat/des-11-um").eu("10:00", "a").claude("10:04").gravar(self.projetos, "a")
        self.sessao("feat/des-12-dois").eu("10:02", "b").claude("10:06").gravar(
            self.projetos, "b")
        resultado = self.medir()
        self.assertEqual(resultado["total_s"], 6 * 60)  # união 10:00–10:06
        destinos = self.destinos(resultado)
        self.assertEqual(destinos["DES-11"]["medido_s"], 3 * 60)  # 2 + 2/2
        self.assertEqual(destinos["DES-12"]["medido_s"], 3 * 60)

    def test_iniciar_sem_destino_e_apontar_horas_nao_conta(self):
        self.sessao().comando("10:00", "iniciar").claude("10:05").gravar(self.projetos, "a")
        self.sessao().comando("18:00", "apontar-horas").claude("18:05").gravar(
            self.projetos, "b")
        resultado = self.medir()
        self.assertEqual(resultado["total_s"], 5 * 60)
        sem = resultado["repos"][0]["sem_destino"]
        self.assertEqual(len(sem), 1)
        self.assertEqual(sem[0]["fases"], ["iniciar"])

    def test_resposta_a_pergunta_conta_e_notificacao_nao(self):
        s = self.sessao("feat/des-11-um").eu("10:00", "a").claude("10:01")
        s.linhas.append({**s._base("user", "10:20"), "toolUseResult": {"answers": {}},
                         "message": {"content": [{"type": "tool_result", "content": "ok"}]}})
        s.claude("10:21").eu("11:00", "<task-notification>x</task-notification>").claude("11:30")
        s.gravar(self.projetos, "a")
        # [10:00, 10:01] + [10:05, 10:25]: a resposta conta 5 min depois dela, e a
        # notificação das 11h não abre janela
        self.assertEqual(self.medir()["total_s"], 21 * 60)

    def test_corta_no_limite_do_dia(self):
        # A janela conta inteira no dia da mensagem que a abriu: 23:58 → 00:03 são
        # 5 min em 29/11 e nada em 30/11.
        s = Sessao(self.repo, "feat/des-11-um")
        s.linhas.append({**s._base("user", "23:58"), "message": {"content": "a"}})
        s.linhas.append({**s._base("assistant", "23:59"),
                         "timestamp": ts("00:03", date(2026, 11, 30)),
                         "message": {"content": [{"type": "text", "text": "ok"}]}})
        s.gravar(self.projetos, "a")
        self.assertEqual(self.medir()["total_s"], 5 * 60)
        self.assertEqual(self.medir(date(2026, 11, 30))["total_s"], 0)

    def test_leitura_antes_da_meia_noite_conta_no_dia_da_mensagem(self):
        # Evento às 23:40 de 29/11 e mensagem às 00:05 de 30/11: os 15 min de
        # leitura (23:50–00:05) e os 5 de resposta contam em 30/11, nada em 29/11.
        dia_seguinte = date(2026, 11, 30)
        s = Sessao(self.repo, "feat/des-11-um")
        s.linhas.append({**s._base("user", "23:40"), "message": {"content": "a"}})
        s.linhas.append({**s._base("assistant", "23:40"),
                         "message": {"content": [{"type": "text", "text": "ok"}]}})
        s.linhas.append({**s._base("user", "00:05"), "timestamp": ts("00:05", dia_seguinte),
                         "message": {"content": "b"}})
        s.linhas.append({**s._base("assistant", "00:10"),
                         "timestamp": ts("00:10", dia_seguinte),
                         "message": {"content": [{"type": "text", "text": "ok"}]}})
        s.gravar(self.projetos, "a")
        # 29/11: só a janela da primeira mensagem (23:40, sem tempo depois dela)
        self.assertEqual(self.medir()["total_s"], 0)
        self.assertEqual(self.medir(dia_seguinte)["total_s"], 20 * 60)

    def test_registro_evita_lancar_duas_vezes(self):
        sessao = self.sessao("feat/des-11-um").eu("10:00", "a").claude("10:04")
        sessao.gravar(self.projetos, "a")
        destino = self.destinos(self.medir())["DES-11"]
        self.assertEqual(destino["acao"], "lancar")
        horas.registrar(self.registro, {"dia": "2026-11-29", "itens": [{
            "repo": destino["repo"], "chave": "DES-11", "medido_s": destino["medido_s"],
            "minutos": 10, "status": "lancado", "worklog": "123"}]})
        self.assertEqual(self.destinos(self.medir())["DES-11"]["acao"], "nada")
        sessao.eu("15:00", "b").claude("15:05").gravar(self.projetos, "a")
        destino = self.destinos(self.medir())["DES-11"]
        # 15:00 depois de horas parado: 15 min de leitura + 5 de resposta
        self.assertEqual((destino["acao"], destino["proposto_min"]), ("editar", 30))
        self.assertEqual(destino["registro"]["worklog"], "123")

    def test_pendente_vira_epico_e_sai_dos_pendentes(self):
        (self.sessao().comando("10:00", "intake", "novo").claude("10:10")
         .gravar(self.projetos, "a"))
        pendente = self.destinos(self.medir())["pendente:novo"]
        horas.registrar(self.registro, {"dia": "2026-11-29", "itens": [{
            **{c: pendente[c] for c in ("repo", "tema", "pendente", "medido_s", "started")},
            "minutos": pendente["proposto_min"], "status": "pendente"}]})
        # Outro dia: o grupo ganhou épico; o pendente aparece com ele.
        escrever(os.path.join(self.repo, "docs", "novo", "00-VISAO-GERAL.md"),
                 "---\nsigla: no\njira: DES-20\n---\n# Novo\n")
        antigos = self.medir(date(2026, 12, 2))["pendentes"]
        self.assertEqual([(p["tema"], p["epico"], p["dia"]) for p in antigos],
                         [("novo", "DES-20", "2026-11-29")])
        horas.registrar(self.registro, {"itens": [{
            "dia": "2026-11-29", "repo": pendente["repo"], "tema": "novo", "chave": "DES-20",
            "medido_s": pendente["medido_s"], "minutos": 10, "status": "lancado",
            "worklog": "9"}]})
        self.assertEqual(self.medir(date(2026, 12, 2))["pendentes"], [])
        self.assertEqual(self.destinos(self.medir())["DES-20"]["acao"], "nada")

    def test_sessao_sem_destino_atribuida_nao_volta(self):
        self.sessao("main").eu("10:00", "revisar o deploy").claude("10:04").gravar(
            self.projetos, "s1")
        sem = self.medir()["repos"][0]["sem_destino"][0]
        self.assertEqual((sem["resumo"], sem["acao"]), ("revisar o deploy", "lancar"))
        horas.registrar(self.registro, {"dia": "2026-11-29", "itens": [
            {"repo": sem["repo"], "sessao": sem["sessao"], "sem_destino": True,
             "medido_s": sem["medido_s"], "minutos": 5, "status": "atribuido",
             "destino": "DES-11"}]})
        self.assertEqual(self.medir()["repos"][0]["sem_destino"][0]["acao"], "nada")

    def test_planejamento_soma_registro_e_o_dia(self):
        # Dia 1: intake de 10 min, registrado como pendente.
        horas.registrar(self.registro, {"dia": "2026-11-28", "itens": [{
            "repo": os.path.realpath(self.repo), "tema": "novo", "pendente": True,
            "medido_s": 600, "minutos": 10, "status": "pendente"}]})
        # Hoje: estimator de 4 min, ainda não registrado; card de spec não conta.
        (self.sessao().comando("10:00", "estimator", "novo").claude("10:04")
         .gravar(self.projetos, "a"))
        self.sessao("feat/des-11-um").eu("11:00", "x").claude("11:05").gravar(
            self.projetos, "b")
        horas._repos.clear()
        resultado = horas.planejamento(self.repo, "novo", DIA, self.projetos, self.registro)
        self.assertEqual(
            (resultado["pendente_min"], resultado["hoje_nao_registrado_min"],
             resultado["total_min"]), (10, 5, 15))

    def registrar(self, dia="2026-11-29", **item):
        horas.registrar(self.registro, {"dia": dia, "itens": [
            {"repo": os.path.realpath(self.repo), "status": "lancado", **item}]})

    def test_medido_que_caiu_propoe_reduzir(self):
        self.sessao("feat/des-11-um").eu("10:00", "a").claude("10:04").gravar(self.projetos, "a")
        self.registrar(chave="DES-11", medido_s=1200, minutos=25, worklog="1")
        destino = self.destinos(self.medir())["DES-11"]
        # 20 → 4 min medidos, mantido o ajuste de 5 min que a pessoa fez
        self.assertEqual((destino["acao"], destino["proposto_min"]), ("reduzir", 10))

    def test_lancado_que_a_medicao_nao_acha_mais_aparece(self):
        self.sessao("feat/des-12-dois").eu("10:00", "a").claude("10:04").gravar(
            self.projetos, "a")
        self.registrar(chave="DES-11", medido_s=240, minutos=5, worklog="1")
        self.registrar(chave="DES-11", manual=True, minutos=30, started="x", worklog="2")
        resultado = self.medir()
        self.assertEqual([i["worklog"] for i in resultado["sumiram"]], ["1"])

    def test_trabalho_fora_do_claude_nao_troca_o_medido(self):
        self.sessao("feat/des-11-um").eu("10:00", "a").claude("10:04").gravar(self.projetos, "a")
        self.registrar(chave="DES-11", medido_s=240, minutos=5, worklog="1")
        for inicio, worklog in (("14:00", "2"), ("16:00", "3")):
            self.registrar(chave="DES-11", manual=True, medido_s=0, minutos=60,
                           started=inicio, worklog=worklog)
        destino = self.destinos(self.medir())["DES-11"]
        self.assertEqual((destino["acao"], destino["registro"]["worklog"]), ("nada", "1"))
        itens = horas.ler_registro(self.registro, DIA)
        self.assertEqual(len(itens), 3)

    def test_trabalho_fora_do_claude_pendente_aparece_no_mesmo_dia(self):
        self.registrar(tema="novo", pendente=True, manual=True, minutos=60, started="x",
                       status="pendente")
        self.assertEqual([p["tema"] for p in self.medir()["pendentes"]], ["novo"])
        self.registrar(tema="novo", chave="DES-20", epico=True, manual=True, minutos=60,
                       started="x", worklog="1")
        self.assertEqual(self.medir()["pendentes"], [])

    def test_card_do_grupo_nao_herda_o_pendente_do_tema(self):
        escrever(os.path.join(self.repo, "docs", "novo", "01-um.md"),
                 "---\nid: no-01\njira: DES-21\nstatus: aprovada\n---\n# Um\n")
        self.sessao("feat/des-21-um").eu("10:00", "a").claude("10:10").gravar(self.projetos, "a")
        self.registrar(tema="novo", pendente=True, medido_s=600, minutos=40, status="pendente")
        destino = self.destinos(self.medir())["DES-21"]
        self.assertEqual((destino["proposto_min"], destino["registro"]), (5, None))
        self.registrar(tema="novo", chave="DES-21", medido_s=600, minutos=10, worklog="1")
        self.assertIn("pendente", {i["status"] for i in
                                   horas.ler_registro(self.registro, DIA).values()})

    def test_arredondamento_nao_acumula_a_cada_edicao(self):
        sessao = self.sessao("feat/des-11-um").eu("10:00", "a").claude("10:01")
        sessao.gravar(self.projetos, "a")
        self.registrar(chave="DES-11", medido_s=60, minutos=5, worklog="1")
        for hora in ("10:02", "10:03", "10:04"):
            sessao.claude(hora).gravar(self.projetos, "a")
            destino = self.destinos(self.medir())["DES-11"]
            self.assertEqual((destino["acao"], destino["proposto_min"]), ("nada", 5))
            self.registrar(chave="DES-11", medido_s=destino["medido_s"], minutos=5, worklog="1")

    def test_descartado_que_cresceu_propoe_so_a_diferenca(self):
        sessao = self.sessao("feat/des-11-um").eu("10:00", "a").claude("10:04")
        sessao.gravar(self.projetos, "a")
        self.registrar(chave="DES-11", medido_s=240, minutos=0, status="descartado")
        self.assertEqual(self.destinos(self.medir())["DES-11"]["acao"], "nada")
        sessao.eu("15:00", "b").claude("15:05").gravar(self.projetos, "a")
        destino = self.destinos(self.medir())["DES-11"]
        self.assertEqual((destino["acao"], destino["proposto_min"]), ("lancar", 20))
        self.registrar(chave="DES-11", medido_s=destino["medido_s"], minutos=20, worklog="1")
        self.assertEqual(self.destinos(self.medir())["DES-11"]["acao"], "nada")

    def test_trabalho_depois_do_apontar_horas_conta(self):
        sessao = (self.sessao("feat/des-11-um").comando("10:00", "apontar-horas")
                  .claude("10:02").eu("10:03", "pode lançar"))
        sessao.claude("10:04").gravar(self.projetos, "a")
        resultado = self.medir()
        self.assertEqual((resultado["total_s"], resultado["ignorado"]), (0, "4 min"))
        sessao.claude("10:05", [("Bash", {
            "command": 'python3 "/x/skills/apontar-horas/horas.py" registrar <<EOF'})])
        sessao.eu("10:06", "agora arrume o teste").claude("10:10").gravar(self.projetos, "a")
        resultado = self.medir()
        self.assertEqual(self.destinos(resultado)["DES-11"]["medido_s"], 5 * 60)

    def test_segundo_registrar_nao_ignora_o_trabalho_do_meio(self):
        registrar = [("Bash", {"command": 'python3 "/x/horas.py" registrar <<EOF'})]
        sessao = self.sessao("feat/des-11-um").comando("18:00", "apontar-horas")
        sessao.claude("18:02", registrar)
        for hora in ("18:10", "18:20", "18:30"):
            sessao.eu(hora, "trabalho").claude(hora[:-1] + "5")
        sessao.gravar(self.projetos, "a")
        antes = self.destinos(self.medir())["DES-11"]["medido_s"]
        self.assertGreater(antes, 25 * 60)
        sessao.eu("18:40", "aponta o resto").claude("18:42", registrar)
        sessao.gravar(self.projetos, "a")
        self.assertEqual(self.destinos(self.medir())["DES-11"]["medido_s"], antes)
        sessao.eu("18:50", "mais").claude("18:55").gravar(self.projetos, "a")
        self.assertGreater(self.destinos(self.medir())["DES-11"]["medido_s"], antes)

    def test_registrado_que_muda_de_destino_aparece_em_sumiram(self):
        edita = [("Write", {"file_path": f"{self.repo}/docs/grupo/a.md"})]
        for campos in (
            dict(sessao="a", status="atribuido", destino="DES-11"),
            dict(sessao="a", status="descartado"),
            dict(tema="novo", pendente=True, status="pendente"),
        ):
            with self.subTest(status=campos["status"]):
                self.registrar(medido_s=600, minutos=10, **campos)
                self.sessao().eu("10:00", "a").claude("10:04", edita).gravar(
                    self.projetos, "a")
                sumiu = self.medir()["sumiram"]
                self.assertEqual([i["status"] for i in sumiu], [campos["status"]])
                # Resolvido com o usuário, como a SKILL.md manda, não volta mais.
                self.registrar(medido_s=0, minutos=0, **{**campos, "status": "descartado"})
                resultado = self.medir()
                self.assertEqual((resultado["sumiram"], resultado["pendentes"]), ([], []))
        self.assertEqual(self.medir(date(2026, 11, 30))["pendentes"], [])

    def test_sessao_atribuida_que_muda_so_em_parte_pede_para_reduzir(self):
        edita = [("Write", {"file_path": f"{self.repo}/docs/grupo/a.md"})]
        sessao = self.sessao().comando("10:00", "iniciar").claude("10:05")
        sessao.eu("10:10", "x").claude("10:15").comando("10:20", "specs").claude("10:25")
        sessao.eu("10:35", "y").claude("10:40").gravar(self.projetos, "a")
        antes = self.medir()["repos"][0]["sem_destino"][0]["medido_s"]
        self.registrar(sessao="a", status="atribuido", destino="DES-11", medido_s=antes,
                       minutos=antes // 60)
        sessao.eu("14:00", "z").claude("14:01", edita).gravar(self.projetos, "a")
        sem = self.medir()["repos"][0]["sem_destino"][0]
        self.assertLess(sem["medido_s"], antes)
        self.assertEqual((sem["acao"], sem["registro"]["destino"]), ("reduzir", "DES-11"))
        self.registrar(sessao="a", status="atribuido", destino="DES-11",
                       medido_s=sem["medido_s"], minutos=sem["proposto_min"])
        self.assertEqual(self.medir()["repos"][0]["sem_destino"][0]["acao"], "nada")

    def test_sumiram_do_epico_resolvido_nao_tira_o_pendente(self):
        self.registrar(tema="novo", chave="DES-20", epico=True, medido_s=1200, minutos=20,
                       worklog="1")
        self.registrar(tema="novo", pendente=True, status="pendente", medido_s=1200, minutos=20)
        self.registrar(tema="novo", chave="DES-20", epico=True, status="descartado",
                       medido_s=0, minutos=0)
        status = sorted(i["status"] for i in horas.ler_registro(self.registro, DIA).values())
        self.assertEqual(status, ["descartado", "pendente"])

    def test_pendente_que_virou_o_epico_nao_sumiu(self):
        self.sessao().comando("10:00", "intake", "novo").claude("10:05").gravar(
            self.projetos, "a")
        self.registrar(tema="novo", pendente=True, status="pendente", medido_s=300, minutos=5)
        escrever(os.path.join(self.repo, "docs", "novo", "00-VISAO-GERAL.md"),
                 "---\njira: DES-20\n---\n")
        resultado = self.medir()
        self.assertEqual(resultado["sumiram"], [])
        self.assertEqual(self.destinos(resultado)["DES-20"]["registro"]["status"], "pendente")

    def test_pendente_manual_lancado_sem_o_manual_sai_dos_pendentes(self):
        escrever(os.path.join(self.repo, "docs", "novo", "00-VISAO-GERAL.md"),
                 "---\njira: DES-20\n---\n")
        self.registrar(tema="novo", chave="DES-20", medido_s=1200, minutos=20, worklog="1")
        self.registrar(tema="novo", pendente=True, manual=True, status="pendente",
                       medido_s=0, minutos=60, started="x")
        self.registrar(tema="novo", chave="DES-20", medido_s=0, minutos=60, started="x",
                       worklog="2")
        itens = horas.ler_registro(self.registro, DIA)
        self.assertEqual(sorted(i["worklog"] for i in itens.values()), ["1", "2"])
        self.assertEqual(self.medir()["pendentes"], [])

    def test_card_com_as_chaves_fora_da_pasta_nao_apaga_o_pendente(self):
        self.registrar(tema="novo", pendente=True, medido_s=1200, minutos=40, status="pendente")
        cria = [("Bash", {"command": "git worktree add ../x -b feat/des-21-um"})]
        self.sessao().comando("15:00", "implementar", "novo").claude("15:05", cria).gravar(
            self.projetos, "a")
        destino = self.destinos(self.medir())["DES-21"]
        self.assertEqual((destino["proposto_min"], destino["registro"]), (5, None))
        self.registrar(tema="novo", chave="DES-21", medido_s=300, minutos=5, worklog="1")
        self.assertEqual(len(self.medir(date(2026, 11, 30))["pendentes"]), 1)

    def test_started_nao_cai_no_dia_anterior(self):
        amanha = date(2026, 11, 30)
        s = Sessao(self.repo, "feat/des-11-um")
        s.eu("23:50", "a")
        s.eu("00:05", "b", timestamp=ts("00:05", amanha))
        s.gravar(self.projetos, "a")
        destino = self.destinos(self.medir(amanha))["DES-11"]
        self.assertEqual(destino["medido_s"], 15 * 60)
        self.assertTrue(destino["started"].startswith("2026-11-30T00:00:00"))

    def test_worktree_apagada_conta_no_repositorio_ao_lado(self):
        apagada = self.repo + "-gr-01"
        Sessao(apagada, "feat/des-11-um").eu("10:00", "a").claude("10:04").gravar(
            self.projetos, "a")
        resultado = self.medir()
        self.assertEqual(self.destinos(resultado)["DES-11"]["medido_s"], 240)
        self.assertIn("não existe mais", resultado["avisos"][0])
        Sessao("C:\\x\\y").eu("10:00", "a").claude("10:04").gravar(self.projetos, "a")
        self.assertEqual(self.medir()["total_s"], 240)

    def test_registro_corrompido_para_sem_gravar(self):
        caminho = os.path.join(self.registro, "2026-11-29.json")
        for texto in ('{"itens": [', "[]", '{"itens": [{"chave": "DES-11"}]}', '{"itens": null}'):
            with self.subTest(texto=texto):
                escrever(caminho, texto)
                with self.assertRaisesRegex(SystemExit, "não consegui ler o registro"):
                    self.medir()
                with self.assertRaises(SystemExit):
                    self.registrar(chave="DES-12", medido_s=60, minutos=5)
                with open(caminho, encoding="utf-8") as arquivo:
                    self.assertEqual(arquivo.read(), texto)

    def test_item_invalido_nao_grava_nenhum(self):
        bom = {"repo": self.repo, "chave": "DES-11", "minutos": 5, "status": "lancado"}
        for ruim in ({**bom, "repo": ""}, {**bom, "minutos": "5"}, {**bom, "chave": ""},
                     {**bom, "dia": "29/11"}, {**bom, "status": "x"}, "x"):
            with self.subTest(ruim=ruim), self.assertRaises(SystemExit):
                horas.registrar(self.registro, {"dia": "2026-11-29", "itens": [bom, ruim]})
        self.assertEqual([n for n in os.listdir(self.registro) if n.endswith(".json")], [])

    def test_registrar_ao_mesmo_tempo_nao_perde_item(self):
        processos = []
        for n in range(8):
            item = {"dia": "2026-11-29", "repo": self.repo, "chave": f"DES-{n}",
                    "minutos": 5, "status": "lancado"}
            processo = subprocess.Popen(
                [sys.executable, CAMINHO, "registrar", "--registro", self.registro],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
            processo.stdin.write(json.dumps({"itens": [item]}))
            processos.append(processo)
        for processo in processos:
            processo.stdin.close()
        self.assertEqual([p.wait() for p in processos], [0] * 8)
        self.assertEqual(len(horas.ler_registro(self.registro, DIA)), 8)

    def test_linha_inesperada_e_pulada_com_aviso(self):
        s = self.sessao("feat/des-11-um").eu("10:00", "a").claude("10:04")
        s.linhas += [None, [1], {"type": "user", "timestamp": 3}, {"type": "user"},
                     {**s._base("user", "10:05"), "message": None},
                     {**s._base("assistant", "10:05"), "message": {"content": [None, {
                         "type": "tool_use", "name": "Bash", "input": "x"}]}},
                     {**s._base("user", "10:05"), "message": {"content": [{
                         "type": "text", "text": None}]}, "isMeta": True}]
        s.gravar(self.projetos, "a")
        caminho = os.path.join(self.projetos, "proj", "a.jsonl")
        with open(caminho, "a", encoding="utf-8") as arquivo:
            arquivo.write("[" * 100000 + "\n" + '{"type": "us')
        resultado = self.medir()
        self.assertEqual(self.destinos(resultado)["DES-11"]["medido_s"], 5 * 60)
        self.assertRegex(resultado["avisos"][0], "^5 linha")

    def test_o_que_nao_e_a_pessoa_nao_abre_janela(self):
        s = self.sessao("feat/des-11-um").eu("10:00", "a").claude("10:01")
        recusa = "The user doesn't want to proceed with this tool use."
        s.resultado("11:00", "42: RECUSA = \"" + recusa + "\"").claude("11:01")
        s.eu("12:00", [{"type": "text", "text": "<task-notification>x"}]).claude("12:01")
        s.eu("13:00", "resumo", isCompactSummary=True).claude("13:01")
        s.eu("14:00", "de outra sessão", origin={"kind": "peer"}).claude("14:01")
        s.gravar(self.projetos, "a")
        self.assertEqual(self.medir()["total_s"], 60 + 4 * 60)
        s.linhas.append({**s._base("user", "15:00"), "message": {"content": [
            {"type": "tool_result", "is_error": True, "content": recusa}]}})
        s.gravar(self.projetos, "a")
        self.assertEqual(self.medir()["total_s"], 60 + 4 * 60 + 15 * 60)

    def test_cli_medir_imprime_json(self):
        self.sessao("feat/des-11-um").eu("10:00", "a").claude("10:02").gravar(self.projetos, "a")
        saida = subprocess.run(
            ["python3", "-I", CAMINHO, "medir", "--dia", "2026-11-29", "--projetos",
             self.projetos, "--registro", self.registro],
            capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(saida)["total"], "2 min")


if __name__ == "__main__":
    unittest.main()
