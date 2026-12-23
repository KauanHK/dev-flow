"""Testes do plano.py da skill entregar.

Rode da raiz do repositório: `python3 -m unittest discover testes`.
"""

import copy
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest

CAMINHO = os.path.join(
    os.path.dirname(__file__), "..", "plugins", "fluxo", "skills", "entregar", "plano.py"
)
spec = importlib.util.spec_from_file_location("plano", CAMINHO)
plano = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plano)

SHA_A = "9b8b6d0" + "a" * 33
SHA_B = "eab1277" + "b" * 33
SHA_C = "c" * 40
SHA_D = "d" * 40
SHA_E = "e" * 40

# O exemplo do contrato com o `entregador`, com o `force_push` de E4 e os campos de
# cada ação da tabela da spec entrega-02.
EXEMPLO = {
    "versao": 1,
    "repositorio": "empresa-ia/moda-em-foco-crm",
    "gerado_em": "2026-12-05T10:00:00-03:00",
    "estado": {
        "base": "staging", "base_sha": SHA_A, "producao": "main", "producao_sha": SHA_B,
    },
    "resumo": "texto curto do plano, em markdown simples, até 3000 caracteres",
    "acoes": [
        {"tipo": "force_push", "branch": "feat/pes-12-filtro", "de": SHA_C,
         "sobre": SHA_A, "pai": SHA_D, "pr": 42},
        {"tipo": "redirecionar_pr", "numero": 41, "para": "staging"},
        {"tipo": "recuperar_pr", "numero": 38, "branch_nova": "feat/pes-10-recupera",
         "pai": SHA_E},
        {"tipo": "jira", "chave": "PES-12", "transicao": "31",
         "comentario": "Entregue na v1.4.0 (#50)."},
        {"tipo": "changelog", "versao": "v1.4.0", "assunto": "filtro de leads",
         "entrada": "## v1.4.0 — filtro de leads\n\n- Filtro por origem."},
        {"tipo": "pr_release", "de": "staging", "para": "main",
         "titulo": "release: v1.4.0 — filtro de leads", "corpo": "Promove a v1.4.0."},
    ],
}


def gravar(pasta, dados, nome="plano.json"):
    caminho = os.path.join(pasta, nome)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        if isinstance(dados, str):
            arquivo.write(dados)
        else:
            json.dump(dados, arquivo, ensure_ascii=False)
    return caminho


def cli(*args):
    return subprocess.run(
        ["python3", "-I", CAMINHO, *args], capture_output=True, text=True
    )


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pasta = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()


class ValidarPlano(Base):
    def recusa_com_um_erro(self, dados, trecho):
        """O CLI sai com 1, nada no stdout e uma linha no stderr com o trecho."""
        resultado = cli("validar-plano", gravar(self.pasta, dados))
        self.assertEqual(resultado.returncode, 1)
        self.assertEqual(resultado.stdout, "")
        linhas = resultado.stderr.splitlines()
        self.assertEqual(len(linhas), 1, resultado.stderr)
        self.assertIn(trecho, linhas[0])

    def mudado(self, mudar):
        dados = copy.deepcopy(EXEMPLO)
        mudar(dados)
        return dados

    def test_aceita_o_exemplo_do_contrato(self):
        resultado = cli("validar-plano", gravar(self.pasta, EXEMPLO))
        self.assertEqual((resultado.returncode, resultado.stdout, resultado.stderr),
                         (0, "", ""))

    def test_ler_plano_devolve_o_dicionario(self):
        self.assertEqual(plano.ler_plano(gravar(self.pasta, EXEMPLO)), EXEMPLO)

    def test_aceita_plano_sem_acoes(self):
        dados = self.mudado(lambda d: d.update(acoes=[]))
        self.assertEqual(plano.validar_plano(dados), [])

    def test_recusa_sem_estado(self):
        self.recusa_com_um_erro(self.mudado(lambda d: d.pop("estado")), "estado")

    def test_recusa_sem_acoes(self):
        self.recusa_com_um_erro(self.mudado(lambda d: d.pop("acoes")), "acoes")

    def test_recusa_versao_2(self):
        self.recusa_com_um_erro(self.mudado(lambda d: d.update(versao=2)), "versao")

    def test_recusa_sha_curto(self):
        dados = self.mudado(lambda d: d["estado"].update(base_sha="9b8b6d0"))
        self.recusa_com_um_erro(dados, "estado.base_sha")

    def test_recusa_resumo_com_3001_caracteres(self):
        self.recusa_com_um_erro(self.mudado(lambda d: d.update(resumo="x" * 3001)),
                                "resumo")

    def test_aceita_resumo_com_3000_caracteres(self):
        dados = self.mudado(lambda d: d.update(resumo="x" * 3000))
        self.assertEqual(plano.validar_plano(dados), [])

    def test_recusa_tipo_de_acao_desconhecido(self):
        dados = self.mudado(lambda d: d["acoes"].append({"tipo": "merge", "numero": 1}))
        self.recusa_com_um_erro(dados, "acoes[6].tipo")

    def test_recusa_campo_a_mais_numa_acao(self):
        dados = self.mudado(lambda d: d["acoes"][0].update(para=SHA_E))
        self.recusa_com_um_erro(dados, "acoes[0].para")

    def test_recusa_campo_que_falta_numa_acao(self):
        dados = self.mudado(lambda d: d["acoes"][0].pop("pai"))
        self.assertEqual(plano.validar_plano(dados),
                         ["acoes[0].pai: falta o campo (force_push)"])

    def test_recusa_branch_com_espaco_ou_dois_pontos(self):
        for nome in ("feat/a b", "feat/a..b", ""):
            with self.subTest(nome=nome):
                dados = self.mudado(lambda d: d["acoes"][0].update(branch=nome))
                erros = plano.validar_plano(dados)
                self.assertEqual(len(erros), 1)
                self.assertTrue(erros[0].startswith("acoes[0].branch:"))

    def test_recusa_branch_que_o_hook_nao_aceita(self):
        for nome in ("-x", "a;b", "$(x)", "a`b", "a//b", "a/", "a.lock", "a.lock/b", "feat/.x", "refs/heads/a",
                     "HEAD", "ação", "a'b", "/a"):
            with self.subTest(nome=nome):
                dados = copy.deepcopy(EXEMPLO)
                dados["acoes"][0]["branch"] = nome
                self.assertRegex("\n".join(plano.validar_plano(dados)), r"acoes\[0\]\.branch")

    def test_recusa_tipo_que_nao_e_texto(self):
        for tipo in (["jira"], {"a": 1}, None, 1):
            with self.subTest(tipo=tipo):
                dados = copy.deepcopy(EXEMPLO)
                dados["acoes"][0]["tipo"] = tipo
                self.assertIn("desconhecido", "\n".join(plano.validar_plano(dados)))

    def test_recusa_repositorio_fora_de_dono_nome(self):
        for valor in ("moda-em-foco-crm", "a/b/c", "dono/ nome"):
            with self.subTest(valor=valor):
                dados = self.mudado(lambda d: d.update(repositorio=valor))
                self.assertEqual(len(plano.validar_plano(dados)), 1)

    def test_recusa_numero_de_pr_que_nao_e_inteiro(self):
        for valor in ("41", True, 0):
            with self.subTest(valor=valor):
                dados = self.mudado(lambda d: d["acoes"][1].update(numero=valor))
                self.assertEqual(len(plano.validar_plano(dados)), 1)

    def test_recuperar_pr_aceita_pai_nulo(self):
        dados = self.mudado(lambda d: d["acoes"][2].update(pai=None))
        self.assertEqual(plano.validar_plano(dados), [])

    def test_ler_plano_levanta_plano_invalido(self):
        caminho = gravar(self.pasta, self.mudado(lambda d: d.update(versao=2)))
        with self.assertRaises(plano.PlanoInvalido) as contexto:
            plano.ler_plano(caminho)
        self.assertEqual(len(contexto.exception.erros), 1)

    def test_json_invalido_e_arquivo_que_falta(self):
        for caminho in (gravar(self.pasta, "{nao e json"),
                        os.path.join(self.pasta, "nao-existe.json")):
            with self.subTest(caminho=caminho):
                with self.assertRaises(plano.PlanoInvalido):
                    plano.ler_plano(caminho)
                self.assertEqual(cli("validar-plano", caminho).returncode, 1)


class ValidarRelatorio(Base):
    def relatorio(self, situacao):
        return {"situacao": situacao, "resumo": "Tudo publicado.",
                "links": ["https://github.com/empresa-ia/moda-em-foco-crm/pull/50"]}

    def test_aceita_as_tres_situacoes(self):
        for situacao in ("concluido", "divergiu", "falhou"):
            with self.subTest(situacao=situacao):
                caminho = gravar(self.pasta, self.relatorio(situacao), "relatorio.json")
                resultado = cli("validar-relatorio", caminho)
                self.assertEqual(
                    (resultado.returncode, resultado.stdout, resultado.stderr),
                    (0, "", ""))
                self.assertEqual(plano.ler_relatorio(caminho), self.relatorio(situacao))

    def test_recusa_resumo_longo(self):
        dados = {"situacao": "concluido", "resumo": "x" * 3001, "links": []}
        self.assertIn("máximo é 3000", "\n".join(plano.validar_relatorio(dados)))

    def test_recusa_outra_situacao(self):
        caminho = gravar(self.pasta, self.relatorio("concluído"), "relatorio.json")
        resultado = cli("validar-relatorio", caminho)
        self.assertEqual(resultado.returncode, 1)
        self.assertEqual(resultado.stdout, "")
        linhas = resultado.stderr.splitlines()
        self.assertEqual(len(linhas), 1)
        self.assertIn("situacao", linhas[0])
        with self.assertRaises(plano.PlanoInvalido):
            plano.ler_relatorio(caminho)


class RelatorioDoExecutar(Base):
    """Os relatórios que o modo executar grava, um de cada situação."""

    PR = "https://github.com/empresa-ia/moda-em-foco-crm/pull/"
    EXEMPLOS = {
        "concluido": {
            "situacao": "concluido",
            "resumo": "**Feito**\n- #42 `feat/pes-12-filtro`: rebase e force push\n"
                      "- #42 → `staging`\n- PES-12 concluído\n\nNada ficou de fora.",
            "links": [PR + "42", PR + "51"],
        },
        "divergiu": {
            "situacao": "divergiu",
            "resumo": "`origin/feat/pes-12-filtro` mudou desde o plano: era "
                      f"`{SHA_C[:7]}`, agora é `{SHA_D[:7]}`. Nada foi publicado.",
            "links": [],
        },
        "falhou": {
            "situacao": "falhou",
            "resumo": "**Feito**\n- PES-12 concluído\n\n**Falhou**\n- #41 foi "
                      "fechado: a troca de base não rodou.",
            "links": [PR + "50"],
        },
    }

    def test_aceita_um_relatorio_de_cada_situacao(self):
        for situacao, dados in self.EXEMPLOS.items():
            with self.subTest(situacao=situacao):
                caminho = gravar(self.pasta, dados, "relatorio.json")
                resultado = cli("validar-relatorio", caminho)
                self.assertEqual(
                    (resultado.returncode, resultado.stdout, resultado.stderr),
                    (0, "", ""))
                self.assertEqual(plano.ler_relatorio(caminho), dados)

    def test_recusa_links_que_nao_sao_lista_de_textos(self):
        for links in (self.PR + "42", [42], None):
            with self.subTest(links=links):
                dados = dict(self.EXEMPLOS["concluido"], links=links)
                caminho = gravar(self.pasta, dados, "relatorio.json")
                resultado = cli("validar-relatorio", caminho)
                self.assertEqual(resultado.returncode, 1)
                self.assertEqual(len(resultado.stderr.splitlines()), 1)
                self.assertIn("links", resultado.stderr)


class Cli(Base):
    def test_subcomando_desconhecido(self):
        self.assertNotEqual(cli("validar", "x.json").returncode, 0)


if __name__ == "__main__":
    unittest.main()
