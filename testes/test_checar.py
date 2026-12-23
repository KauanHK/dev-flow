"""Testes do scripts/checar.py.

Rode da raiz do repositório: `python3 -m unittest discover testes`.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

RAIZ_REPO = os.path.join(os.path.dirname(__file__), "..")
CHECAR = os.path.join(RAIZ_REPO, "scripts", "checar.py")

HOOK = "plugins/fluxo/hooks/guarda-git.py"
SKILL_PY = "plugins/fluxo/skills/apontar-horas/horas.py"
SCRIPT = "scripts/checar.py"
MJS = "plugins/fluxo/skills/specs/specs.mjs"


def checar(*args, **ambiente):
    """Roda o script; sem `GITHUB_ACTIONS` no ambiente, salvo se vier em `ambiente`."""
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
    env.update(ambiente)
    return subprocess.run(
        [sys.executable, CHECAR, *args], capture_output=True, text=True, env=env
    )


class Stdlib(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = self._tmp.name

    def escrever(self, caminho, texto):
        destino = os.path.join(self.raiz, caminho)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)

    def stdlib(self):
        return checar("stdlib", "--raiz", self.raiz)

    def test_repositorio_atual_passa(self):
        r = checar("stdlib")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout, "")

    def test_arvore_vazia_passa(self):
        self.assertEqual(self.stdlib().returncode, 0)

    def test_import_yaml_no_hook_falha_com_caminho_e_linha(self):
        self.escrever(HOOK, "import json\n\nimport yaml\n")
        r = self.stdlib()
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"erro: {HOOK}:3:", r.stdout)
        self.assertIn("yaml", r.stdout)

    def test_from_import_de_terceiro_falha(self):
        self.escrever(SKILL_PY, "import os\nfrom requests.auth import HTTPBasicAuth\n")
        r = self.stdlib()
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"erro: {SKILL_PY}:2:", r.stdout)

    def test_import_dentro_de_funcao_e_em_scripts_tambem_conta(self):
        self.escrever(SCRIPT, "def f():\n    import numpy as np\n")
        r = self.stdlib()
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"erro: {SCRIPT}:2:", r.stdout)

    def test_biblioteca_padrao_e_relativos_passam(self):
        self.escrever(
            HOOK,
            "from __future__ import annotations\n"
            "import os.path\n"
            "from zoneinfo import ZoneInfo\n"
            "from . import vizinho\n",
        )
        self.assertEqual(self.stdlib().returncode, 0)

    def test_py_fora_dos_diretorios_vigiados_e_ignorado(self):
        self.escrever("testes/outro.py", "import yaml\n")
        self.assertEqual(self.stdlib().returncode, 0)

    def test_python_com_erro_de_sintaxe_falha_com_a_linha(self):
        self.escrever(HOOK, "import json\ndef (\n")
        r = self.stdlib()
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"erro: {HOOK}:2:", r.stdout)

    def test_mjs_com_lodash_falha_com_caminho_e_linha(self):
        self.escrever(MJS, 'import fs from "node:fs";\nimport x from "lodash";\n')
        r = self.stdlib()
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"erro: {MJS}:2:", r.stdout)
        self.assertIn("lodash", r.stdout)

    def test_mjs_com_node_e_relativo_passa(self):
        self.escrever(
            MJS,
            'import fs from "node:fs";\n'
            "import { a, b } from './a.mjs';\n"
            "import '../c.mjs';\n"
            "const m = await import('node:path');\n"
            "const n = await import('./d.mjs');\n",
        )
        r = self.stdlib()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_mjs_import_de_varias_linhas_e_dinamico_e_require(self):
        self.escrever(
            "plugins/fluxo/skills/x/a.mjs",
            "import {\n  a,\n  b,\n} from 'pacote-a';\n"
            "const m = await import('pacote-b');\n",
        )
        self.escrever("plugins/fluxo/hooks/b.js", "const c = require('pacote-c');\n")
        r = self.stdlib()
        self.assertEqual(r.returncode, 1)
        for pacote in ("pacote-a", "pacote-b", "pacote-c"):
            self.assertIn(pacote, r.stdout)
        self.assertIn("plugins/fluxo/skills/x/a.mjs:4:", r.stdout)
        self.assertIn("plugins/fluxo/skills/x/a.mjs:5:", r.stdout)
        self.assertIn("plugins/fluxo/hooks/b.js:1:", r.stdout)

    def test_js_sem_espaco_com_crase_e_cjs(self):
        self.escrever("plugins/fluxo/skills/x/a.mjs", 'import{a}from"pacote-a";import"pacote-b";\n')
        self.escrever("plugins/fluxo/skills/x/b.mjs", "const m = await import(`pacote-c`);\n")
        self.escrever("plugins/fluxo/skills/x/c.cjs", "require('pacote-d');\n")
        r = self.stdlib()
        for pacote in ("pacote-a", "pacote-b", "pacote-c", "pacote-d"):
            self.assertIn(f"`{pacote}`", r.stdout)

    def test_python_em_subpasta_dos_hooks_e_import_dinamico(self):
        self.escrever("plugins/fluxo/hooks/util/x.py", "import yaml\n")
        self.escrever(
            HOOK,
            "import importlib\n__import__('requests')\n"
            "importlib.import_module('numpy.linalg')\nimportlib.import_module('json')\n"
            "importlib.import_module(nome)\n",
        )
        r = self.stdlib()
        for modulo in ("yaml", "requests", "numpy"):
            self.assertIn(f"`{modulo}`", r.stdout)
        self.assertEqual(r.stdout.count("erro:"), 3, r.stdout)

    def test_comentario_que_cita_import_entre_crases_passa(self):
        self.escrever("plugins/fluxo/x.mjs", "// O import `yaml` fica de fora.\nconst a = 1;\n")
        r = self.stdlib()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_js_fora_do_plugin_e_ignorado(self):
        self.escrever("testes/x.test.mjs", 'import x from "lodash";\n')
        self.assertEqual(self.stdlib().returncode, 0)


PLUGIN_JSON = "plugins/fluxo/.claude-plugin/plugin.json"
SKILL = "plugins/fluxo/skills/specs/SKILL.md"


class RepoGit(unittest.TestCase):
    """Base dos testes que precisam de um repositório git temporário."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = self._tmp.name
        self.git("init", "-q", "-b", "main")
        self.escrever(PLUGIN_JSON, json.dumps({"name": "fluxo", "version": "0.12.2"}))
        self.escrever(SKILL, "# Specs\n")
        self.commit("chore: base")
        self.git("switch", "-q", "-c", "pr")

    def git(self, *args):
        r = subprocess.run(
            [
                "git",
                "-C",
                self.raiz,
                "-c",
                "user.name=T",
                "-c",
                "user.email=t@t.t",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def escrever(self, caminho, texto):
        destino = os.path.join(self.raiz, caminho)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)

    def commit(self, mensagem, **arquivos):
        """Commit com `arquivos` {caminho: texto}; sem eles, um commit vazio."""
        for caminho, texto in arquivos.items():
            self.escrever(caminho.replace("__", "/"), texto)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", mensagem)

    def subir_versao(self, versao, mensagem):
        self.commit(
            mensagem,
            **{PLUGIN_JSON.replace("/", "__"): json.dumps({"version": versao})},
        )

    def mexer_na_skill(self, mensagem="feat(fluxo): mexe na skill"):
        self.commit(mensagem, **{SKILL.replace("/", "__"): "# Specs\nmais\n"})


class Versao(RepoGit):
    def versao(self):
        return checar("versao", "--base", "main", "--raiz", self.raiz)

    def test_muda_o_plugin_sem_subir_a_versao_falha(self):
        self.mexer_na_skill()
        r = self.versao()
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"erro: {PLUGIN_JSON}:1:", r.stdout)
        self.assertIn("0.12.2", r.stdout)

    def test_versao_maior_com_bump_certo_passa(self):
        self.mexer_na_skill()
        self.subir_versao("0.13.0", "feat(fluxo): sobe\n\nBump 0.12.2 -> 0.13.0.")
        r = self.versao()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_bump_com_a_versao_da_base_errada_falha(self):
        self.mexer_na_skill()
        self.subir_versao("0.13.0", "feat(fluxo): sobe\n\nBump 0.12.1 -> 0.13.0.")
        r = self.versao()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Bump 0.12.1 -> 0.13.0.", r.stdout)
        self.assertIn("Bump 0.12.2 -> 0.13.0.", r.stdout)

    def test_bump_com_a_versao_do_head_errada_falha(self):
        self.subir_versao("0.13.0", "feat(fluxo): sobe\n\nBump 0.12.2 -> 0.12.3.")
        self.assertEqual(self.versao().returncode, 1)

    def test_commit_que_muda_a_versao_sem_bump_falha(self):
        self.subir_versao("0.13.0", "feat(fluxo): sobe")
        r = self.versao()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Bump 0.12.2 -> 0.13.0.", r.stdout)

    def base_em(self, versao):
        """Troca a versão do commit da base (e da `main`) por `versao`."""
        self.git("switch", "-q", "main")
        self.escrever(PLUGIN_JSON, json.dumps({"version": versao}))
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "-m", "chore: base")
        self.git("switch", "-q", "-C", "pr")

    def test_cadeia_de_bumps_passa(self):
        self.base_em("0.12.1")
        self.subir_versao("0.12.2", "feat(fluxo): a\n\nBump 0.12.1 -> 0.12.2.")
        self.subir_versao("0.13.0", "feat(fluxo): b\n\nBump 0.12.2 -> 0.13.0.")
        r = self.versao()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_elo_que_pula_para_a_versao_da_base_falha_com_a_linha_esperada(self):
        self.base_em("0.12.1")
        self.subir_versao("0.12.2", "feat(fluxo): a\n\nBump 0.12.1 -> 0.12.2.")
        self.subir_versao("0.13.0", "feat(fluxo): b\n\nBump 0.12.1 -> 0.13.0.")
        sha = self.git("rev-parse", "--short=7", "HEAD").strip()
        r = self.versao()
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"erro: {sha}:1:", r.stdout)
        self.assertIn("Bump 0.12.2 -> 0.13.0.", r.stdout)
        self.assertEqual(r.stdout.count("erro:"), 1, r.stdout)

    def test_dois_elos_errados_dao_um_erro_para_cada(self):
        self.base_em("0.12.1")
        self.subir_versao("0.12.2", "feat(fluxo): a\n\nBump 0.12.0 -> 0.12.2.")
        primeiro = self.git("rev-parse", "--short=7", "HEAD").strip()
        self.subir_versao("0.13.0", "feat(fluxo): b\n\nBump 0.12.1 -> 0.13.0.")
        segundo = self.git("rev-parse", "--short=7", "HEAD").strip()
        r = self.versao()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.count("erro:"), 2, r.stdout)
        self.assertIn(f"erro: {primeiro}:1:", r.stdout)
        self.assertIn("Bump 0.12.1 -> 0.12.2.", r.stdout)
        self.assertIn(f"erro: {segundo}:1:", r.stdout)
        self.assertIn("Bump 0.12.2 -> 0.13.0.", r.stdout)

    def test_elo_que_desce_no_meio_da_cadeia_falha(self):
        self.base_em("0.12.1")
        self.subir_versao("0.12.3", "feat(fluxo): a\n\nBump 0.12.1 -> 0.12.3.")
        self.subir_versao("0.12.2", "feat(fluxo): b\n\nBump 0.12.3 -> 0.12.2.")
        descida = self.git("rev-parse", "--short=7", "HEAD").strip()
        self.subir_versao("0.13.0", "feat(fluxo): c\n\nBump 0.12.2 -> 0.13.0.")
        r = self.versao()
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"erro: {descida}:1:", r.stdout)
        self.assertEqual(r.stdout.count("erro:"), 1, r.stdout)

    def test_merge_que_muda_a_versao_depois_do_ultimo_elo_falha(self):
        self.subir_versao("0.12.3", "feat(fluxo): a\n\nBump 0.12.2 -> 0.12.3.")
        self.git("switch", "-q", "main")
        self.commit("docs: outro PR", **{"docs__a.md": "# a\n"})
        self.git("switch", "-q", "pr")
        base = self.git("rev-parse", "main~1").strip()
        self.git("merge", "-q", "--no-commit", "--no-ff", "main")
        self.escrever(PLUGIN_JSON, json.dumps({"version": "0.12.5"}))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Merge da main")
        r = checar("versao", "--base", base, "--raiz", self.raiz)
        self.assertEqual(r.returncode, 1)
        self.assertIn("0.12.3", r.stdout)
        self.assertIn("0.12.5", r.stdout)

    def test_um_commit_so_de_0_12_2_para_0_13_0_passa_e_sem_a_linha_falha(self):
        self.subir_versao("0.13.0", "feat(fluxo): sobe\n\nBump 0.12.2 -> 0.13.0.")
        self.assertEqual(self.versao().returncode, 0)
        self.git("reset", "-q", "--hard", "main")
        self.subir_versao("0.13.0", "feat(fluxo): sobe")
        r = self.versao()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Bump 0.12.2 -> 0.13.0.", r.stdout)

    def test_compara_como_numeros_e_nao_como_texto(self):
        self.escrever(PLUGIN_JSON, json.dumps({"version": "0.9.0"}))
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "-m", "chore: base")
        self.git("branch", "-f", "main", "HEAD")
        self.subir_versao("0.12.0", "feat(fluxo): a\n\nBump 0.9.0 -> 0.12.0.")
        self.assertEqual(self.versao().returncode, 0)

    def test_versao_menor_falha(self):
        self.subir_versao("0.12.1", "feat(fluxo): a\n\nBump 0.12.2 -> 0.12.1.")
        self.assertEqual(self.versao().returncode, 1)

    def test_so_testes_e_docs_nao_exigem_bump(self):
        self.commit("test: x", **{"testes__a.py": "x = 1\n"})
        self.commit("docs: x", **{"docs__a.md": "# a\n"})
        r = self.versao()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_arquivo_que_sai_do_plugin_exige_bump(self):
        self.git("mv", SKILL, "movido.md")
        self.commit("refactor: tira do plugin")
        self.assertEqual(self.versao().returncode, 1)

    def test_nome_com_acento_exige_bump(self):
        self.commit("docs(fluxo): x", **{"plugins__fluxo__padrões.md": "x\n"})
        self.assertEqual(self.versao().returncode, 1)

    def test_versao_sem_as_tres_partes_falha(self):
        self.subir_versao("0.13", "feat(fluxo): x\n\nBump 0.12.2 -> 0.13.")
        r = self.versao()
        self.assertEqual(r.returncode, 1)
        self.assertIn("X.Y.Z", r.stdout)

    def test_pr_sem_commits_passa(self):
        self.assertEqual(self.versao().returncode, 0)

    def test_base_inexistente_falha_com_mensagem(self):
        r = checar("versao", "--base", "nao-existe", "--raiz", self.raiz)
        self.assertEqual(r.returncode, 1)
        self.assertIn("erro: git", r.stdout)

    def test_commit_antigo_fora_do_pr_nao_conta(self):
        # A base já tem um commit sem bump; só o que o PR traz é conferido.
        self.mexer_na_skill()
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--ff-only", "pr")
        self.git("switch", "-q", "-c", "outro")
        self.commit("test: x", **{"testes__a.py": "x = 1\n"})
        self.assertEqual(self.versao().returncode, 0)


class Commits(RepoGit):
    def commits(self):
        return checar("commits", "--base", "main", "--raiz", self.raiz)

    def test_formatos_validos_passam(self):
        self.commit("feat(fluxo): x")
        self.commit("fix: x [PES-12]")
        self.commit("feat: x [ci-03]")
        self.commit("chore(ci): x")
        r = self.commits()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout, "")

    def test_todos_os_tipos_passam(self):
        for tipo in ("feat", "fix", "docs", "chore", "refactor", "test", "ci", "perf"):
            self.commit(f"{tipo}: x")
        self.assertEqual(self.commits().returncode, 0)

    def test_wip_passa_com_aviso(self):
        self.commit("wip: x")
        r = self.commits()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("aviso:", r.stdout)
        self.assertIn("wip", r.stdout)

    def test_titulo_fora_do_formato_falha(self):
        self.commit("move CLAUDE.md")
        r = self.commits()
        self.assertEqual(r.returncode, 1)
        self.assertIn("erro:", r.stdout)
        self.assertIn("move CLAUDE.md", r.stdout)

    def test_tipo_desconhecido_sem_espaco_ou_sem_descricao_falha(self):
        for titulo in ("feature: x", "feat:x", "feat: ", "feat(): x", "Feat: x"):
            with self.subTest(titulo=titulo):
                self.git("reset", "-q", "--hard", "main")
                self.commit(titulo)
                self.assertEqual(self.commits().returncode, 1)

    def test_coautoria_no_corpo_falha(self):
        self.commit("feat: x\n\nExplica.\n\nCo-Authored-By: A <a@a>")
        r = self.commits()
        self.assertEqual(r.returncode, 1)
        self.assertIn(":5:", r.stdout)
        self.assertIn("coautoria", r.stdout)

    def test_generated_with_claude_code_no_corpo_falha(self):
        self.commit("feat: x\n\n🤖 Generated with [Claude Code](https://x)")
        self.assertEqual(self.commits().returncode, 1)

    def test_menciona_coautoria_sem_e_mail_nao_falha(self):
        self.commit("docs: x\n\nNinguém usa Co-Authored-By aqui.")
        self.assertEqual(self.commits().returncode, 0)

    def test_merge_commits_e_commits_fora_do_pr_sao_ignorados(self):
        self.git("switch", "-q", "main")
        self.commit("título velho fora do formato")
        self.git("switch", "-q", "pr")
        self.commit("feat: x")
        self.git("merge", "-q", "--no-ff", "-m", "Merge branch 'main' into pr", "main")
        r = self.commits()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_coautoria_no_merge_falha(self):
        self.git("switch", "-q", "main")
        self.commit("feat: y")
        self.git("switch", "-q", "pr")
        self.commit("feat: x")
        self.git("merge", "-q", "--no-ff", "-m", "Merge\n\nCo-Authored-By: A <a@a>", "main")
        r = self.commits()
        self.assertEqual(r.returncode, 1)
        self.assertIn("coautoria", r.stdout)

    def test_sem_commits_passa(self):
        self.assertEqual(self.commits().returncode, 0)


class Titulo(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def titulo(self, texto, corpo=None):
        args = ["titulo", "--", texto]
        if corpo is not None:
            arquivo = os.path.join(self._tmp.name, "corpo.md")
            with open(arquivo, "w", encoding="utf-8") as f:
                f.write(corpo)
            args = ["titulo", texto, "--corpo-arquivo", arquivo]
        return checar(*args)

    def test_mesmo_formato_dos_commits(self):
        for texto in ("feat(fluxo): x", "fix: x [PES-12]", "feat: x [ci-03]"):
            with self.subTest(texto=texto):
                self.assertEqual(self.titulo(texto).returncode, 0)

    def test_titulo_fora_do_formato_falha(self):
        r = self.titulo("Move CLAUDE.md")
        self.assertEqual(r.returncode, 1)
        self.assertIn("erro:", r.stdout)

    def test_titulo_que_parece_opcao_e_lido_como_texto(self):
        r = self.titulo("--help")
        self.assertEqual(r.returncode, 1)
        self.assertIn("erro:", r.stdout)

    def test_wip_avisa(self):
        r = self.titulo("wip: x")
        self.assertEqual(r.returncode, 0)
        self.assertIn("aviso:", r.stdout)

    def test_generated_with_claude_code_no_corpo_falha(self):
        corpo = "Resumo.\n\n🤖 Generated with [Claude Code](https://claude.com)\n"
        r = self.titulo("feat: x", corpo)
        self.assertEqual(r.returncode, 1)
        self.assertIn("corpo.md:3:", r.stdout)

    def test_co_authored_by_no_corpo_falha(self):
        r = self.titulo("feat: x", "Co-Authored-By: A <a@a>\n")
        self.assertEqual(r.returncode, 1)

    def test_corpo_limpo_passa(self):
        self.assertEqual(self.titulo("feat: x", "Resumo.\n").returncode, 0)

    def test_rodape_da_sessao_na_web_passa_so_no_fim_do_corpo(self):
        rodape = "\n---\n_Generated by [Claude Code](https://claude.ai/code)_"
        for corpo in (f"Resumo.\n{rodape}", f"Resumo.\n{rodape}\n".replace("\n", "\r\n")):
            with self.subTest(corpo=corpo):
                r = self.titulo("feat: x", corpo)
                self.assertEqual(r.returncode, 0, r.stdout)
        for corpo in (
            f"Resumo.\n{rodape}\n\nMais texto.\n",
            f"Resumo.\n{rodape}\n{rodape}\n",
            "Resumo.\n\nGenerated by [Claude Code](https://claude.ai/code)\n",
            f"Co-Authored-By: A <a@a>\n{rodape}\n",
        ):
            with self.subTest(corpo=corpo):
                self.assertEqual(self.titulo("feat: x", corpo).returncode, 1)


def expressoes_no_run(texto):
    """As linhas de `run:` (inclusive em bloco) que têm `${{`: injeção de shell."""
    achadas = []
    em_run = False
    indent = 0
    for linha in texto.splitlines():
        atual = len(linha) - len(linha.lstrip())
        if em_run and linha.strip() and atual <= indent:
            em_run = False
        if em_run or linha.lstrip().lstrip("- ").startswith("run:"):
            if not em_run:
                indent = atual
                em_run = linha.rstrip().endswith(("|", ">", "|-", ">-"))
            if "${{" in linha:
                achadas.append(linha)
    return achadas


class Workflow(unittest.TestCase):
    """O convencoes.yml não interpola o PR no `run:` (injeção de shell)."""

    def setUp(self):
        caminho = os.path.join(RAIZ_REPO, ".github", "workflows", "convencoes.yml")
        with open(caminho, encoding="utf-8") as arquivo:
            self.texto = arquivo.read()

    def test_titulo_e_corpo_nao_vao_no_run(self):
        self.assertEqual(expressoes_no_run(self.texto), [])

    def test_titulo_e_corpo_chegam_por_env(self):
        self.assertIn("TITULO: ${{ github.event.pull_request.title }}", self.texto)
        self.assertIn("CORPO: ${{ github.event.pull_request.body }}", self.texto)

    def test_gatilho_e_job_estavel(self):
        for tipo in ("opened", "synchronize", "reopened", "edited"):
            self.assertIn(tipo, self.texto)
        self.assertIn("fetch-depth: 0", self.texto)
        self.assertIn("\n  convencoes:\n", self.texto)

    def test_roda_os_checks_da_documentacao(self):
        for comando in ("skills", "referencias", "operacoes", "estilo"):
            self.assertIn(f"python3 scripts/checar.py {comando}\n", self.texto)


class WorkflowRelease(unittest.TestCase):
    """O release.yml: gatilho, permissões e nenhum secret além do GITHUB_TOKEN."""

    def setUp(self):
        caminho = os.path.join(RAIZ_REPO, ".github", "workflows", "release.yml")
        with open(caminho, encoding="utf-8") as arquivo:
            self.texto = arquivo.read()
        # O texto sem comentários: os testes olham o YAML, não as explicações.
        self.codigo = "\n".join(
            linha for linha in self.texto.splitlines() if not linha.lstrip().startswith("#")
        )

    def test_gatilho_so_o_plugin_json_e_a_mao(self):
        gatilho = self.codigo.split("permissions:")[0]
        self.assertIn("branches: [main]", gatilho)
        self.assertIn("paths:\n      - plugins/fluxo/.claude-plugin/plugin.json\n", gatilho)
        self.assertEqual(gatilho.count("      - "), 1, "só um caminho no paths")
        self.assertIn("workflow_dispatch:", gatilho)
        self.assertNotIn("pull_request", self.codigo)
        self.assertNotIn("schedule:", self.codigo)

    def test_escrita_so_no_job_release(self):
        self.assertEqual(self.codigo.count("contents: write"), 1)
        antes_dos_jobs, jobs = self.codigo.split("\njobs:\n")
        self.assertIn("permissions:\n  contents: read\n", antes_dos_jobs)
        self.assertNotIn("write", antes_dos_jobs)
        self.assertTrue(jobs.startswith("  release:\n"))
        self.assertEqual(re.findall(r"^  \S.*:$", jobs, re.M), ["  release:"])
        self.assertIn("    permissions:\n      contents: write\n", jobs)

    def test_nenhum_secret_alem_do_github_token(self):
        self.assertNotIn("secrets.", self.codigo)
        self.assertIn("GH_TOKEN: ${{ github.token }}", self.codigo)

    def test_nada_externo_no_run(self):
        self.assertEqual(expressoes_no_run(self.codigo), [])

    def test_actions_por_sha_e_limites(self):
        usos = [l for l in self.codigo.splitlines() if "uses:" in l]
        self.assertTrue(usos)
        for linha in usos:
            self.assertRegex(linha, r"@[0-9a-f]{40} # v\d+\.\d+\.\d+$")
        self.assertIn("concurrency:\n  group: release\n  cancel-in-progress: false\n", self.codigo)
        self.assertIn("timeout-minutes:", self.codigo)

    def test_credencial_so_no_passo_do_push(self):
        self.assertEqual(self.codigo.count("persist-credentials: false"), 1)
        antes, passo = self.codigo.split("name: Cria a tag e a release de cada versão")
        self.assertIn("GIT_CONFIG_VALUE_0", passo)
        self.assertNotIn("extraheader", antes)
        self.assertIn("::add-mask::", passo)

    def test_idempotente_pela_release_e_so_na_main(self):
        self.assertIn("gh release list", self.codigo)
        self.assertIn("if: github.ref == 'refs/heads/main'", self.codigo)
        self.assertIn("claude plugin tag plugins/fluxo --push", self.codigo)
        self.assertIn('python3 scripts/release.py "$RUNNER_TEMP/release"', self.codigo)
        self.assertIn('--publicadas "$RUNNER_TEMP/publicadas.txt"', self.codigo)


class Release(RepoGit):
    """O release.py: uma versão por commit da linha principal depois da última tag."""

    def setUp(self):
        super().setUp()
        self.git("switch", "-q", "main")
        self.destino = os.path.join(self.raiz, "..", os.path.basename(self.raiz) + "-saida")
        self.addCleanup(shutil.rmtree, self.destino, True)

    def release(self, publicadas=None):
        extra = []
        if publicadas is not None:
            os.makedirs(self.destino, exist_ok=True)
            arquivo = os.path.join(self.destino, "publicadas.txt")
            with open(arquivo, "w", encoding="utf-8") as f:
                f.write("".join(f"{tag}\n" for tag in publicadas))
            extra = ["--publicadas", arquivo]
        r = subprocess.run(
            [sys.executable, os.path.join(RAIZ_REPO, "scripts", "release.py"), self.destino,
             "--raiz", self.raiz, *extra],
            capture_output=True, text=True,
        )
        return r

    def versoes(self, publicadas=None):
        r = self.release(publicadas)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(os.path.join(self.destino, "versoes.txt"), encoding="utf-8") as arquivo:
            return [linha.split() for linha in arquivo]

    def notas(self, versao):
        with open(os.path.join(self.destino, f"notas-{versao}.md"), encoding="utf-8") as f:
            return f.read()

    def merge_com_versao(self, versao):
        self.git("switch", "-q", "-c", f"v{versao}")
        self.commit(f"feat: antes da {versao}")
        self.subir_versao(versao, f"feat(fluxo): traz a {versao}\n\nCorpo da {versao}.")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", f"Merge {versao}", f"v{versao}")
        return self.git("rev-parse", "HEAD").strip()

    def test_dois_merges_no_mesmo_push_dao_duas_versoes(self):
        self.git("tag", "-a", "fluxo--v0.12.2", "-m", "x")
        a = self.merge_com_versao("0.12.3")
        self.commit("docs: sem versão")
        b = self.merge_com_versao("0.13.0")
        self.assertEqual(self.versoes(), [[a, "0.12.3"], [b, "0.13.0"]])
        self.assertIn("Commits desde `fluxo--v0.12.2`.", self.notas("0.12.3"))
        self.assertIn("### feat(fluxo): traz a 0.12.3\n\nCorpo da 0.12.3.", self.notas("0.12.3"))
        self.assertNotIn("0.13.0", self.notas("0.12.3"))
        self.assertIn("Commits desde `fluxo--v0.12.3`.", self.notas("0.13.0"))
        self.assertIn("### docs: sem versão", self.notas("0.13.0"))
        self.assertNotIn("traz a 0.12.3", self.notas("0.13.0"))

    def test_sem_versao_nova_nao_ha_nada_a_publicar(self):
        self.git("tag", "-a", "fluxo--v0.12.2", "-m", "x")
        self.assertEqual(self.versoes(), [])
        self.commit("docs: x")
        self.assertEqual(self.versoes(), [])

    def test_revert_da_versao_nao_e_versao_nova(self):
        self.merge_com_versao("0.13.0")
        self.git("tag", "-a", "fluxo--v0.13.0", "-m", "x")
        self.subir_versao("0.12.2", "revert")
        self.subir_versao("0.13.0", "de novo")
        self.assertEqual(self.versoes(), [])
        self.subir_versao("0.13.1", "feat: x")
        self.assertEqual([v for _, v in self.versoes()], ["0.13.1"])

    def test_sem_tag_anterior_so_a_do_head(self):
        self.merge_com_versao("0.12.3")
        b = self.merge_com_versao("0.13.0")
        self.assertEqual(self.versoes(), [[b, "0.13.0"]])
        self.assertIn("Primeira versão com release.", self.notas("0.13.0"))

    def test_tag_sem_release_e_listada_de_novo(self):
        self.git("tag", "-a", "fluxo--v0.12.2", "-m", "x")
        a = self.merge_com_versao("0.12.3")
        self.git("tag", "-a", "fluxo--v0.12.3", "-m", "x")
        b = self.merge_com_versao("0.13.0")
        self.git("tag", "-a", "fluxo--v0.13.0", "-m", "x")
        self.assertEqual(self.versoes(["fluxo--v0.12.2"]), [[a, "0.12.3"], [b, "0.13.0"]])
        self.assertEqual(self.versoes(["fluxo--v0.12.2", "fluxo--v0.12.3"]), [[b, "0.13.0"]])
        self.assertEqual(self.versoes(["fluxo--v0.13.0", "outra"]), [])

    def test_version_invalido_ja_consertado_so_avisa(self):
        self.git("tag", "-a", "fluxo--v0.12.2", "-m", "x")
        self.subir_versao("0.13", "feat: x")
        self.subir_versao("0.13.1", "fix: x")
        self.assertEqual([v for _, v in self.versoes()], ["0.13.1"])
        self.assertIn("pulei", self.release().stdout)

    def test_marketplace_divergente_no_meio_e_pulado_e_no_head_falha(self):
        def marketplace(versao):
            entrada = {"name": "fluxo", **({"version": versao} if versao else {})}
            self.escrever(".claude-plugin/marketplace.json", json.dumps({"plugins": [entrada]}))

        self.git("tag", "-a", "fluxo--v0.12.2", "-m", "x")
        marketplace("0.12.2")
        self.git("add", "-A")
        self.subir_versao("0.13.0", "feat: a pulada")
        r = self.release()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("marketplace.json", r.stdout + r.stderr)
        marketplace(None)
        self.git("add", "-A")
        self.subir_versao("0.13.1", "fix: a seguinte")
        self.assertEqual([v for _, v in self.versoes()], ["0.13.1"])
        with open(os.path.join(self.destino, "notas-0.13.1.md"), encoding="utf-8") as f:
            texto = f.read()
        self.assertIn("Commits desde `fluxo--v0.12.2`", texto)
        self.assertIn("### feat: a pulada", texto)

    def test_version_invalido_falha(self):
        self.git("tag", "-a", "fluxo--v0.12.2", "-m", "x")
        self.subir_versao("0.13", "feat: x")
        r = self.release()
        self.assertEqual(r.returncode, 1)
        self.assertIn("version inválido", r.stdout)


class WorkflowsDeManutencao(unittest.TestCase):
    """workflows.yml, semanal.yml e dependabot.yml: SHA, permissões, limites, secrets."""

    ARQUIVOS = ("workflows.yml", "semanal.yml")

    def bruto(self, *partes):
        caminho = os.path.join(RAIZ_REPO, ".github", *partes)
        with open(caminho, encoding="utf-8") as arquivo:
            return arquivo.read()

    def codigo(self, *partes):
        # O texto sem comentários: os testes olham o YAML, não as explicações.
        return "\n".join(
            linha
            for linha in self.bruto(*partes).splitlines()
            if not linha.lstrip().startswith("#")
        )

    def test_actions_por_sha_com_a_versao_no_comentario(self):
        for nome in self.ARQUIVOS:
            usos = [l for l in self.bruto("workflows", nome).splitlines() if "uses:" in l]
            self.assertTrue(usos, nome)
            for linha in usos:
                self.assertRegex(linha, r"@[0-9a-f]{40} # v\d+\.\d+\.\d+$", nome)

    def test_nenhum_secret_alem_do_github_token(self):
        for nome in self.ARQUIVOS:
            codigo = self.codigo("workflows", nome)
            self.assertNotIn("secrets.", codigo, nome)
            self.assertNotIn("claude-code-action", codigo, nome)

    def test_permissoes_so_de_leitura(self):
        for nome in self.ARQUIVOS:
            codigo = self.codigo("workflows", nome)
            self.assertIn("permissions:\n  contents: read\n", codigo, nome)
            self.assertNotIn("write", codigo, nome)

    def test_concurrency_e_timeout_em_cada_job(self):
        for nome in self.ARQUIVOS:
            codigo = self.codigo("workflows", nome)
            antes, jobs = codigo.split("\njobs:\n")
            self.assertIn("concurrency:\n  group: ${{ github.workflow }}-${{ github.ref }}\n", antes, nome)
            nomes = re.findall(r"^  \S.*:$", jobs, re.M)
            self.assertTrue(nomes, nome)
            self.assertEqual(jobs.count("timeout-minutes:"), len(nomes), nome)

    def test_workflows_so_em_pr_e_main_com_cancelamento(self):
        codigo = self.codigo("workflows", "workflows.yml")
        gatilho = codigo.split("permissions:")[0]
        self.assertIn("pull_request:\n    paths:\n      - \".github/**\"", gatilho)
        self.assertIn("push:\n    branches: [main]\n    paths:\n      - \".github/**\"", gatilho)
        self.assertIn("cancel-in-progress: ${{ github.event_name == 'pull_request' }}", codigo)

    def test_versoes_fixas_do_actionlint_e_do_zizmor(self):
        codigo = self.codigo("workflows", "workflows.yml")
        self.assertRegex(codigo, r'VERSAO: "\d+\.\d+\.\d+"')
        self.assertRegex(codigo, r"SHA256: [0-9a-f]{64}\n")
        self.assertIn("sha256sum --check", codigo)
        self.assertRegex(codigo, r"pipx run zizmor==\d+\.\d+\.\d+ ")
        self.assertNotIn("gh-token", codigo)
        self.assertEqual(expressoes_no_run(codigo), [])

    def test_semanal_agenda_e_roda_a_mao_com_o_cli_mais_novo(self):
        codigo = self.codigo("workflows", "semanal.yml")
        self.assertIn('cron: "0 9 * * 1"', codigo)
        self.assertIn("workflow_dispatch:", codigo)
        self.assertNotIn("pull_request", codigo)
        self.assertIn("npm i -g @anthropic-ai/claude-code@latest", codigo)
        self.assertIn("claude plugin validate .\n", codigo)
        self.assertIn("claude plugin validate plugins/fluxo --profile directory\n", codigo)
        self.assertIn("TZ: UTC", codigo)
        self.assertIn('python-version: "3.x"', codigo)
        self.assertIn("node-version: latest", codigo)
        self.assertEqual(expressoes_no_run(codigo), [])

    def test_ci_valida_o_plugin_no_perfil_directory_e_o_marketplace_no_comum(self):
        codigo = self.codigo("workflows", "ci.yml")
        self.assertIn("claude plugin validate .\n", codigo)
        self.assertTrue(
            codigo.endswith("claude plugin validate plugins/fluxo --profile directory")
        )

    def test_dependabot_actions_semanal_agrupado_com_prefixo_ci(self):
        codigo = self.codigo("dependabot.yml")
        self.assertIn("package-ecosystem: github-actions", codigo)
        self.assertIn("directory: /\n", codigo)
        self.assertIn("interval: weekly", codigo)
        self.assertIn('patterns: ["*"]', codigo)
        self.assertIn("prefix: ci\n", codigo)
        self.assertNotIn("pip", codigo)
        self.assertNotIn("npm", codigo)


README_COM = "| `/fluxo:{nome}` | Faz {nome} |\n"
CLAUDE_COM = "- `{nome}` grava o que {nome} grava.\n"
OPERACOES_TXT = "scripts/operacoes-atlassian.txt"


class Documentacao(unittest.TestCase):
    """Base dos testes dos checks de documentação, com árvores temporárias."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = self._tmp.name

    def escrever(self, caminho, texto):
        destino = os.path.join(self.raiz, caminho)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)

    def skill(self, nome, corpo="", name=None):
        self.escrever(
            f"plugins/fluxo/skills/{nome}/SKILL.md",
            f"---\nname: {name or nome}\n---\n\n# {nome}\n{corpo}",
        )

    def rodar(self, comando, **ambiente):
        return checar(comando, "--raiz", self.raiz, **ambiente)


class Skills(Documentacao):
    def documentar(self, *nomes):
        self.escrever(
            "README.md",
            "| Comando | O que faz |\n|---|---|\n"
            + "".join(README_COM.format(nome=n) for n in nomes),
        )
        self.escrever(
            ".claude/CLAUDE.md", "".join(CLAUDE_COM.format(nome=n) for n in nomes)
        )

    def test_repositorio_atual_passa(self):
        r = checar("skills")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout, "")

    def test_skill_documentada_passa(self):
        self.skill("iniciar")
        self.documentar("iniciar")
        r = self.rodar("skills")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_comando_com_argumentos_na_tabela_passa(self):
        self.skill("intake")
        self.escrever("README.md", "| `/fluxo:intake <tema> <texto>` | Faz |\n")
        self.escrever(".claude/CLAUDE.md", CLAUDE_COM.format(nome="intake"))
        self.assertEqual(self.rodar("skills").returncode, 0)

    def test_arvore_sem_skills_passa(self):
        self.assertEqual(self.rodar("skills").returncode, 0)

    def test_skill_sem_linha_no_readme_falha_citando_o_arquivo(self):
        self.skill("iniciar")
        self.skill("nova")
        self.documentar("iniciar")
        self.escrever(".claude/CLAUDE.md", "".join(
            CLAUDE_COM.format(nome=n) for n in ("iniciar", "nova")
        ))
        r = self.rodar("skills")
        self.assertEqual(r.returncode, 1)
        self.assertIn("erro: plugins/fluxo/skills/nova/SKILL.md:1:", r.stdout)
        self.assertIn("`/fluxo:nova`", r.stdout)
        self.assertIn("README.md", r.stdout)
        self.assertNotIn("skills/iniciar/", r.stdout)

    def test_skill_sem_linha_no_claude_md_falha(self):
        self.skill("nova")
        self.escrever("README.md", README_COM.format(nome="nova"))
        self.escrever(".claude/CLAUDE.md", "# Nada\n")
        r = self.rodar("skills")
        self.assertEqual(r.returncode, 1)
        self.assertIn("erro: plugins/fluxo/skills/nova/SKILL.md:1:", r.stdout)
        self.assertIn(".claude/CLAUDE.md", r.stdout)
        self.assertNotIn("README.md", r.stdout)

    def test_sem_readme_nem_claude_md_falha_nos_dois(self):
        self.skill("nova")
        r = self.rodar("skills")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.count("erro:"), 2, r.stdout)

    def test_nome_que_e_prefixo_de_outro_nao_vale(self):
        self.skill("spec")
        self.documentar("specs")
        r = self.rodar("skills")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.count("erro:"), 2, r.stdout)

    def test_linha_fora_da_tabela_nao_vale_para_o_readme(self):
        self.skill("nova")
        self.escrever("README.md", "Use `/fluxo:nova` quando quiser.\n")
        self.escrever(".claude/CLAUDE.md", CLAUDE_COM.format(nome="nova"))
        r = self.rodar("skills")
        self.assertEqual(r.returncode, 1)
        self.assertIn("README.md", r.stdout)

    def test_name_diferente_da_pasta_falha(self):
        self.skill("nova", name="outra")
        self.documentar("nova")
        r = self.rodar("skills")
        self.assertEqual(r.returncode, 1)
        self.assertIn("erro: plugins/fluxo/skills/nova/SKILL.md:1:", r.stdout)
        self.assertIn("`name:`", r.stdout)

    def test_sem_name_no_frontmatter_falha(self):
        self.escrever("plugins/fluxo/skills/nova/SKILL.md", "# Nova\n")
        self.documentar("nova")
        r = self.rodar("skills")
        self.assertEqual(r.returncode, 1)
        self.assertIn("`name:`", r.stdout)

    def test_pasta_sem_skill_md_e_ignorada(self):
        self.escrever("plugins/fluxo/skills/rascunho/notas.md", "# Notas\n")
        self.assertEqual(self.rodar("skills").returncode, 0)


class Referencias(Documentacao):
    def citar(self, texto, caminho="plugins/fluxo/skills/iniciar/SKILL.md"):
        self.escrever(caminho, texto)
        return self.rodar("referencias")

    def test_repositorio_atual_passa(self):
        r = checar("referencias")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout, "")

    def test_modelo_inexistente_falha_com_arquivo_e_linha(self):
        r = self.citar("# Iniciar\n\nUse `modelos/inexistente.md` aqui.\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn(
            "erro: plugins/fluxo/skills/iniciar/SKILL.md:3:"
            " `modelos/inexistente.md` não existe",
            r.stdout,
        )

    def test_modelo_que_existe_passa(self):
        self.escrever("plugins/fluxo/skills/iniciar/modelos/x.md", "# X\n")
        r = self.citar("Use `modelos/x.md`.\n")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_placeholder_e_caminho_do_projeto_consumidor_nao_falham(self):
        r = self.citar(
            "Grava em `<specs.dir>/<tema>/` e em `<specs.dir>/<tema>/00-VISAO-GERAL.md`;\n"
            "o código fica em `api/conta.py` e em `.claude/rules/api.md`,\n"
            "e `docs/<tema>/*.md` e `{pasta}/x.md` também.\n"
        )
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_pasta_de_ui_do_projeto_consumidor_nao_falha(self):
        r = self.citar(
            "Leia `docs/ui/README.md` e `docs/ui/patterns/list-screen.md`;\n"
            "a pasta é `docs/ui/`.\n"
        )
        self.assertEqual(r.returncode, 0, r.stdout)
        r = self.citar("`docs/uix/README.md` não é a pasta de UI.\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("`docs/uix/README.md` não existe", r.stdout)

    def test_caminho_sem_extensao_conhecida_e_ignorado(self):
        r = self.citar("`modelos/x.txt`, `scripts/checar` e `modelos/semfim`.\n")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_variavel_do_plugin_resolve_a_partir_do_plugin(self):
        self.escrever("plugins/fluxo/hooks/guarda-git.py", "")
        ok = self.citar("`${CLAUDE_PLUGIN_ROOT}/hooks/guarda-git.py`\n")
        self.assertEqual(ok.returncode, 0, ok.stdout)
        r = self.citar("`${CLAUDE_PLUGIN_ROOT}/hooks/nenhum.py`\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("hooks/nenhum.py", r.stdout)

    def test_prefixos_da_raiz_e_do_plugin(self):
        self.escrever("scripts/a.py", "")
        self.escrever("plugins/fluxo/agents/revisor.md", "")
        self.escrever("plugins/fluxo/padroes/README.md", "")
        ok = self.citar(
            "`scripts/a.py`, `agents/revisor.md`, `padroes/` e `skills/iniciar/`.\n"
        )
        self.assertEqual(ok.returncode, 0, ok.stdout)
        r = self.citar("`scripts/b.py` e `hooks/c.py` e `docs/d.md` e `testes/e.py`\n")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.count("erro:"), 4, r.stdout)

    def test_pasta_com_barra_final_precisa_existir(self):
        r = self.citar("`skills/inexistente/`\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("`skills/inexistente/` não existe", r.stdout)

    def test_caminho_com_linha_confere_so_o_arquivo(self):
        self.escrever("scripts/a.py", "")
        self.assertEqual(self.citar("`scripts/a.py:57`\n").returncode, 0)
        self.assertEqual(self.citar("`scripts/b.py:57`\n").returncode, 1)

    def test_ponto_ponto_parte_do_arquivo(self):
        self.escrever("plugins/fluxo/skills/iniciar/fluxo.yml", "")
        ok = self.citar("`../iniciar/fluxo.yml`\n", "plugins/fluxo/skills/revisar/SKILL.md")
        self.assertEqual(ok.returncode, 0, ok.stdout)
        r = self.citar("`../nenhuma/fluxo.yml`\n", "plugins/fluxo/skills/revisar/SKILL.md")
        self.assertEqual(r.returncode, 1)

    def test_link_com_cara_de_caminho_da_raiz_parte_da_pasta_do_arquivo(self):
        self.escrever("docs/a.md", "")
        r = self.citar("Veja [a](docs/a.md).\n", ".claude/rules/x.md")
        self.assertEqual(r.returncode, 1)
        ok = self.citar("Veja [a](../../docs/a.md) e [b](/docs/a.md).\n", ".claude/rules/x.md")
        self.assertEqual(ok.returncode, 0, ok.stdout)

    def test_workflows_e_marketplace_sao_conferidos(self):
        self.escrever(".github/workflows/ci.yml", "")
        r = self.citar(
            "`.github/workflows/ci.yml`, `.github/workflows/nada.yml` e"
            " `.claude-plugin/marketplace.json`\n",
            "README.md",
        )
        self.assertEqual(r.stdout.count("erro:"), 2, r.stdout)

    def test_link_relativo_parte_da_pasta_do_arquivo(self):
        self.escrever("plugins/fluxo/padroes/README.md", "")
        ok = self.citar("Veja [os padrões](README.md#topo).\n", "plugins/fluxo/padroes/x.md")
        self.assertEqual(ok.returncode, 0, ok.stdout)
        r = self.citar("Veja [nada](nada.md) e [site](https://x.com/a.md).\n", "README.md")
        self.assertEqual(r.returncode, 1)
        self.assertIn("erro: README.md:1: `nada.md` não existe", r.stdout)
        self.assertEqual(r.stdout.count("erro:"), 1, r.stdout)

    def test_bloco_de_codigo_e_ignorado(self):
        r = self.citar(
            "Texto.\n\n```bash\ncat `modelos/no-bloco.md`\n```\n\n"
            "~~~\n`scripts/outro.py`\n~~~\n\n"
            "````md\n```\n`scripts/aninhado.py`\n```\n````\n"
        )
        self.assertEqual(r.returncode, 0, r.stdout)
        r = self.citar("```\nx\n```\n`scripts/fora.py`\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("SKILL.md:4:", r.stdout)

    def test_citacao_em_paragrafo_com_crase_quebrada_acha_a_linha(self):
        r = self.citar("Um `trecho com\nquebra` e depois `scripts/fora.py`.\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("SKILL.md:2:", r.stdout)

    def test_confere_readme_claude_md_regras_e_so_md_do_plugin(self):
        self.escrever("README.md", "`scripts/a.py`\n")
        self.escrever(".claude/CLAUDE.md", "`scripts/b.py`\n")
        self.escrever(".claude/rules/x.md", "`scripts/d.py`\n")
        self.escrever("docs/x.md", "`scripts/c.py`\n")
        r = self.rodar("referencias")
        self.assertEqual(r.returncode, 1)
        self.assertIn("erro: README.md:1:", r.stdout)
        self.assertIn("erro: .claude/CLAUDE.md:1:", r.stdout)
        self.assertIn("erro: .claude/rules/x.md:1:", r.stdout)
        self.assertNotIn("docs/x.md", r.stdout)

    def test_modelos_fora_de_uma_skill_e_ignorado(self):
        r = self.citar("`modelos/nenhum.md`\n", "plugins/fluxo/padroes/README.md")
        self.assertEqual(r.returncode, 0, r.stdout)


class Operacoes(Documentacao):
    def setUp(self):
        super().setUp()
        self.escrever(
            OPERACOES_TXT,
            "# Confirmadas pelo discover\n\ngetJiraIssue  # leitura\nexecuteRead\n",
        )

    def citar(self, texto, caminho="plugins/fluxo/skills/jira/SKILL.md"):
        self.escrever(caminho, texto)
        return self.rodar("operacoes")

    def test_repositorio_atual_passa(self):
        r = checar("operacoes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout, "")

    def test_operacao_inventada_falha_com_arquivo_e_linha(self):
        r = self.citar("# Jira\n\nChame `getJiraIssueFake` antes.\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("erro: plugins/fluxo/skills/jira/SKILL.md:3:", r.stdout)
        self.assertIn("`getJiraIssueFake`", r.stdout)

    def test_operacao_conhecida_passa(self):
        r = self.citar("Chame `getJiraIssue` e depois `executeRead`.\n")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_operacao_com_argumentos_e_conferida_pelo_nome(self):
        ok = self.citar("`executeRead({ name, cloudId })`\n")
        self.assertEqual(ok.returncode, 0, ok.stdout)
        r = self.citar("`executeDestructive({ name })`\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("`executeDestructive`", r.stdout)

    def test_discover_e_palavras_comuns_ficam_de_fora(self):
        r = self.citar("`discover`, `unittest discover`, `jira`, `jira.status`, `Jira`.\n")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_so_o_que_esta_entre_crases_conta(self):
        r = self.citar("Chame getJiraIssueFake sem crases.\n")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_bloco_de_codigo_e_ignorado(self):
        r = self.citar("```\n`getJiraIssueFake`\n```\n")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_confere_o_claude_md_e_outros_md_do_plugin(self):
        self.escrever(".claude/CLAUDE.md", "`createJiraIssueFake`\n")
        r = self.citar("`searchConfluenceFake`\n", "plugins/fluxo/agents/revisor.md")
        self.assertEqual(r.returncode, 1)
        self.assertIn("erro: .claude/CLAUDE.md:1:", r.stdout)
        self.assertIn("erro: plugins/fluxo/agents/revisor.md:1:", r.stdout)

    def test_sem_a_lista_falha(self):
        os.remove(os.path.join(self.raiz, OPERACOES_TXT))
        r = self.rodar("operacoes")
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"erro: {OPERACOES_TXT}:1:", r.stdout)

    def test_comentario_na_lista_nao_vira_operacao(self):
        self.escrever(OPERACOES_TXT, "# getJiraIssueFake\n")
        r = self.citar("`getJiraIssueFake`\n")
        self.assertEqual(r.returncode, 1)


class Estilo(Documentacao):
    """O `estilo` só avisa: nenhum caso sai com código diferente de 0."""

    def prosa(self, texto, caminho="plugins/fluxo/skills/iniciar/SKILL.md"):
        self.escrever(caminho, texto)
        return self.rodar("estilo")

    def test_repositorio_atual_sai_com_zero_e_imprime_avisos(self):
        r = checar("estilo")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("aviso:", r.stdout)
        self.assertNotIn("erro:", r.stdout)

    def test_linha_de_90_colunas_gera_aviso_e_sai_com_zero(self):
        linha = ("palavra " * 12)[:90]
        self.assertEqual(len(linha), 90)
        r = self.prosa(f"# Iniciar\n\n{linha}\n")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(
            "aviso: plugins/fluxo/skills/iniciar/SKILL.md:3: linha com 90 colunas",
            r.stdout,
        )

    def test_linha_de_85_colunas_nao_avisa(self):
        r = self.prosa(("palavra " * 12)[:85] + "\n")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")

    def test_nao_sem_acento_gera_aviso_e_sai_com_zero(self):
        r = self.prosa("# Iniciar\n\nIsto nao funciona.\n")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("aviso: plugins/fluxo/skills/iniciar/SKILL.md:3:", r.stdout)
        self.assertIn("`nao` sem acento: `não`", r.stdout)

    def test_cada_palavra_da_lista_e_maiuscula_ou_no_fim_da_frase(self):
        palavras = (
            "nao voce codigo sessao funcao especificacao numero ja tambem entao"
        ).split()
        r = self.prosa(" ".join(palavras[:-1]) + f" {palavras[-1]}. Nao!\n")
        self.assertEqual(r.stdout.count("aviso:"), len(palavras) + 1, r.stdout)

    def test_com_acento_e_dentro_de_palavra_nao_avisa(self):
        r = self.prosa(
            "Não, você, código, já; naoter, janela, numeros, nao-sei, a/nao,"
            " x.ja e codigos.\n"
        )
        self.assertEqual(r.stdout, "")

    def test_crases_blocos_e_frontmatter_ficam_de_fora(self):
        longa = "x " * 60
        r = self.prosa(
            f"---\nname: nao\ndescription: {longa}\n---\n\n"
            "Veja `nao` e `um codigo\nquebrado` aqui.\n\n"
            f"```\nnao {longa}\n```\n\n"
            f"| nada | {longa} |\n"
            f"Ver https://exemplo.com/{longa}\n"
        )
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout, "")

    def test_palavra_na_linha_apos_crase_quebrada_acha_a_linha(self):
        r = self.prosa("Um `trecho com\nquebra` e depois nao.\n")
        self.assertIn("SKILL.md:2:", r.stdout)

    def test_le_os_mesmos_md_do_referencias(self):
        self.escrever("README.md", "nao\n")
        self.escrever(".claude/CLAUDE.md", "voce\n")
        self.escrever("docs/x.md", "tambem\n")
        r = self.rodar("estilo")
        self.assertIn("aviso: README.md:1:", r.stdout)
        self.assertIn("aviso: .claude/CLAUDE.md:1:", r.stdout)
        self.assertNotIn("docs/x.md", r.stdout)

    def test_no_github_actions_o_aviso_sai_como_anotacao(self):
        self.escrever("README.md", "# R\n\nIsto nao funciona.\n")
        r = self.rodar("estilo", GITHUB_ACTIONS="true")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("::warning file=README.md,line=3::", r.stdout)
        self.assertNotIn("aviso:", r.stdout)

    def test_coluna_no_github_actions_tambem_e_anotacao(self):
        self.escrever("README.md", "palavra " * 12 + "\n")
        r = self.rodar("estilo", GITHUB_ACTIONS="true")
        self.assertEqual(r.returncode, 0)
        self.assertIn("::warning file=README.md,line=1::linha com 96 colunas", r.stdout)


class Anotacoes(Documentacao):
    """Com `GITHUB_ACTIONS`, erros e avisos saem como anotações do GitHub."""

    def test_erro_sai_como_anotacao_com_arquivo_e_linha(self):
        self.skill("iniciar", "\nUse `modelos/inexistente.md`.\n")
        r = self.rodar("referencias", GITHUB_ACTIONS="true")
        self.assertEqual(r.returncode, 1)
        self.assertIn(
            "::error file=plugins/fluxo/skills/iniciar/SKILL.md,line=7::"
            "`modelos/inexistente.md` não existe",
            r.stdout,
        )
        self.assertNotIn("erro:", r.stdout)

    def test_sem_github_actions_sai_texto_simples(self):
        self.skill("iniciar", "\nUse `modelos/inexistente.md`.\n")
        r = self.rodar("referencias")
        self.assertIn("erro: plugins/fluxo/skills/iniciar/SKILL.md:7:", r.stdout)
        self.assertNotIn("::error", r.stdout)

    def test_skills_e_operacoes_tambem_saem_como_anotacao(self):
        self.skill("nova", "\nChame `getJiraIssueFake`.\n")
        self.escrever(OPERACOES_TXT, "getJiraIssue\n")
        r = self.rodar("skills", GITHUB_ACTIONS="true")
        self.assertIn("::error file=plugins/fluxo/skills/nova/SKILL.md,line=1::", r.stdout)
        r = self.rodar("operacoes", GITHUB_ACTIONS="true")
        self.assertIn("::error file=plugins/fluxo/skills/nova/SKILL.md,line=7::", r.stdout)

    def test_aviso_sai_como_warning(self):
        r = checar("titulo", "wip: parada", GITHUB_ACTIONS="true")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("::warning file=título do PR,line=1::", r.stdout)

    def test_caracteres_especiais_sao_escapados(self):
        sys.path.insert(0, os.path.dirname(CHECAR))
        try:
            import checar as modulo
        finally:
            sys.path.remove(os.path.dirname(CHECAR))
        self.assertEqual(
            modulo.anotacao("error", "a:b,c.md", 3, "100%\nlinha"),
            "::error file=a%3Ab%2Cc.md,line=3::100%25%0Alinha",
        )


class Cli(unittest.TestCase):
    def test_sem_subcomando_falha(self):
        self.assertNotEqual(checar().returncode, 0)


if __name__ == "__main__":
    unittest.main()
