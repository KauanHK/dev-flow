"""Testes do .claude/hooks/on-stop.sh, com um scripts/check.sh de mentira.

Rode da raiz do repositório: `python3 -m unittest discover testes`.
"""

import json
import os
import subprocess
import tempfile
import unittest

RAIZ_REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
HOOK = os.path.join(RAIZ_REPO, ".claude", "hooks", "on-stop.sh")


class OnStop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = os.path.join(tmp.name, "repo")
        self.estado = os.path.join(tmp.name, "tmp")
        os.makedirs(os.path.join(self.repo, "scripts"))
        os.makedirs(self.estado)
        # Cada rodada do check de mentira deixa uma linha fora do repositório.
        self.rodadas = os.path.join(tmp.name, "rodadas")
        self.check(0)
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("-c", "user.name=T", "-c", "user.email=t@t.t", "commit", "-qm", "base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True)

    def check(self, codigo):
        with open(os.path.join(self.repo, "scripts", "check.sh"), "w", encoding="utf-8") as f:
            f.write(f"echo x >> '{self.rodadas}'\necho 'FALHOU: tal'\nexit {codigo}\n")

    def mudar(self, texto):
        with open(os.path.join(self.repo, "novo.txt"), "w", encoding="utf-8") as f:
            f.write(texto)

    def parar(self, web=True):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_REMOTE"}
        env.update(CLAUDE_PROJECT_DIR=self.repo, TMPDIR=self.estado)
        if web:
            env["CLAUDE_CODE_REMOTE"] = "true"
        return subprocess.run(
            ["bash", HOOK], env=env, input="{}", capture_output=True, text=True
        )

    def vezes(self):
        if not os.path.exists(self.rodadas):
            return 0
        with open(self.rodadas, encoding="utf-8") as arquivo:
            return len(arquivo.readlines())

    def test_fora_da_web_nao_roda(self):
        self.check(1)
        self.assertEqual(self.parar(web=False).returncode, 0)
        self.assertEqual(self.vezes(), 0)

    def test_sem_mudanca_sobre_a_main_nao_roda(self):
        self.assertEqual(self.parar().returncode, 0)
        self.assertEqual(self.vezes(), 0)

    def test_verde_deixa_parar_e_so_roda_de_novo_com_mudanca(self):
        self.mudar("a")
        self.assertEqual(self.parar().returncode, 0)
        self.assertEqual(self.parar().returncode, 0)
        self.assertEqual(self.vezes(), 1)
        self.mudar("b")
        self.assertEqual(self.parar().returncode, 0)
        self.assertEqual(self.vezes(), 2)

    def test_vermelho_devolve_a_falha_e_desiste_depois_de_tres(self):
        self.check(1)
        for _ in range(3):
            r = self.parar()
            self.assertEqual(r.returncode, 2)
            self.assertIn("FALHOU: tal", r.stderr)
        self.assertEqual(self.parar().returncode, 0)
        # A mesma árvore não é cobrada de novo no próximo turno; a que mudou, sim.
        self.assertEqual(self.parar().returncode, 0)
        self.assertEqual(self.vezes(), 4)
        self.mudar("a")
        self.assertEqual(self.parar().returncode, 2)

    def test_volta_a_arvore_verde_zera_as_tentativas(self):
        self.mudar("verde")
        self.assertEqual(self.parar().returncode, 0)
        self.check(1)
        for _ in range(3):
            self.assertEqual(self.parar().returncode, 2)
        self.check(0)
        self.assertEqual(self.parar().returncode, 0)
        self.check(1)
        self.mudar("outra falha")
        self.assertEqual(self.parar().returncode, 2)

    def test_trecho_movido_entre_arquivos_novos_roda_de_novo(self):
        for nome, texto in (("n1.txt", "a\nb\n"), ("n2.txt", "c\n")):
            with open(os.path.join(self.repo, nome), "w", encoding="utf-8") as arquivo:
                arquivo.write(texto)
        self.assertEqual(self.parar().returncode, 0)
        for nome, texto in (("n1.txt", "a\n"), ("n2.txt", "b\nc\n")):
            with open(os.path.join(self.repo, nome), "w", encoding="utf-8") as arquivo:
                arquivo.write(texto)
        self.assertEqual(self.parar().returncode, 0)
        self.assertEqual(self.vezes(), 2)

    def test_arquivo_novo_renomeado_roda_de_novo(self):
        self.mudar("a")
        self.assertEqual(self.parar().returncode, 0)
        os.rename(os.path.join(self.repo, "novo.txt"), os.path.join(self.repo, "outro.txt"))
        self.assertEqual(self.parar().returncode, 0)
        self.assertEqual(self.vezes(), 2)

    def test_vermelho_ja_commitado_tambem_segura(self):
        self.check(1)
        self.git("add", "-A")
        self.git("-c", "user.name=T", "-c", "user.email=t@t.t", "commit", "-qm", "x")
        self.git("update-ref", "refs/remotes/origin/outra", "HEAD")
        self.assertEqual(self.parar().returncode, 2)

    def test_o_modelo_do_iniciar_e_o_mesmo_hook(self):
        modelo = os.path.join(
            RAIZ_REPO, "plugins", "fluxo", "skills", "iniciar", "modelos", "on-stop.sh"
        )
        with open(modelo, encoding="utf-8") as arquivo:
            texto = arquivo.read()
        with open(HOOK, encoding="utf-8") as arquivo:
            daqui = arquivo.read()
        texto = texto.replace("check-<repo>", "dev-flow-check")
        texto = texto.replace('"origin/<git.base>"', "origin/main").replace(
            "já está na base", "já está na `main`"
        )
        self.assertEqual(texto, daqui)

    def test_o_settings_aponta_para_o_hook(self):
        caminho = os.path.join(RAIZ_REPO, ".claude", "settings.json")
        with open(caminho, encoding="utf-8") as arquivo:
            comando = json.load(arquivo)["hooks"]["Stop"][0]["hooks"][0]["command"]
        self.assertIn("${CLAUDE_PROJECT_DIR}/.claude/hooks/on-stop.sh", comando)


if __name__ == "__main__":
    unittest.main()
