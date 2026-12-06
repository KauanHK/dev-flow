"""Testes do horas.py da skill apontar-horas.

Rode da raiz do repositório: `python3 -m unittest discover testes`.
"""

import importlib.util
import json
import os
import subprocess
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

    def test_cli_medir_imprime_json(self):
        self.sessao("feat/des-11-um").eu("10:00", "a").claude("10:02").gravar(self.projetos, "a")
        saida = subprocess.run(
            ["python3", "-I", CAMINHO, "medir", "--dia", "2026-11-29", "--projetos",
             self.projetos, "--registro", self.registro],
            capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(saida)["total"], "2 min")


if __name__ == "__main__":
    unittest.main()
