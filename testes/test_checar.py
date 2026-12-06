"""Testes do scripts/checar.py.

Rode da raiz do repositório: `python3 -m unittest discover testes`.
"""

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


class Cli(unittest.TestCase):
    def test_sem_subcomando_falha(self):
        self.assertNotEqual(checar().returncode, 0)


if __name__ == "__main__":
    unittest.main()
