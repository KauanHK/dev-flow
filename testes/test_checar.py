"""Testes do scripts/checar.py.

Rode da raiz do repositório: `python3 -m unittest discover testes`.
"""

import json
import os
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


def checar(*args):
    return subprocess.run(
        [sys.executable, CHECAR, *args], capture_output=True, text=True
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

    def test_vale_o_ultimo_commit_que_muda_a_versao(self):
        self.subir_versao("0.12.3", "feat(fluxo): a\n\nBump 0.12.2 -> 0.12.3.")
        self.subir_versao("0.13.0", "feat(fluxo): b\n\nBump 0.12.2 -> 0.13.0.")
        r = self.versao()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_ultimo_commit_com_a_linha_da_etapa_anterior_falha(self):
        self.subir_versao("0.12.3", "feat(fluxo): a\n\nBump 0.12.2 -> 0.12.3.")
        self.subir_versao("0.13.0", "feat(fluxo): b\n\nBump 0.12.3 -> 0.13.0.")
        self.assertEqual(self.versao().returncode, 1)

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


class Workflow(unittest.TestCase):
    """O convencoes.yml não interpola o PR no `run:` (injeção de shell)."""

    def setUp(self):
        caminho = os.path.join(RAIZ_REPO, ".github", "workflows", "convencoes.yml")
        with open(caminho, encoding="utf-8") as arquivo:
            self.texto = arquivo.read()

    def test_titulo_e_corpo_nao_vao_no_run(self):
        linhas = self.texto.splitlines()
        em_run = False
        indent = 0
        for linha in linhas:
            atual = len(linha) - len(linha.lstrip())
            if em_run and linha.strip() and atual <= indent:
                em_run = False
            if em_run or linha.lstrip().lstrip("- ").startswith("run:"):
                if not em_run:
                    indent = atual
                    em_run = linha.rstrip().endswith(("|", ">", "|-", ">-"))
                self.assertNotIn("${{", linha, f"expressão no run: {linha!r}")

    def test_titulo_e_corpo_chegam_por_env(self):
        self.assertIn("TITULO: ${{ github.event.pull_request.title }}", self.texto)
        self.assertIn("CORPO: ${{ github.event.pull_request.body }}", self.texto)

    def test_gatilho_e_job_estavel(self):
        for tipo in ("opened", "synchronize", "reopened", "edited"):
            self.assertIn(tipo, self.texto)
        self.assertIn("fetch-depth: 0", self.texto)
        self.assertIn("\n  convencoes:\n", self.texto)


class Cli(unittest.TestCase):
    def test_sem_subcomando_falha(self):
        self.assertNotEqual(checar().returncode, 0)


if __name__ == "__main__":
    unittest.main()
