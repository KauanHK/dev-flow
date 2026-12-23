"""Testes do hook guarda-git do plugin fluxo.

Rode da raiz do repositório: `python3 -m unittest discover testes`.
"""

import hashlib
import importlib.util
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HOOK = os.path.join(
    os.path.dirname(__file__), "..", "plugins", "fluxo", "hooks", "guarda-git.py"
)

FLUXO_YML = """\
jira:
  projeto: DES                 # comentário
git:
  base: dev                    # de onde nasce a branch
  producao: main
specs:
  dir: docs
"""


# `gh` falso: responde `gh pr view [<PR>] … --json baseRefName` com a base que
# GH_FALSO_BASES (JSON, PR -> base; "" é o PR da branch atual) der, e falha sem ela.
GH_FALSO = """\
#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if args[:2] != ["pr", "view"]:
    sys.exit(1)
seletor, i = "", 2
while i < len(args):
    if args[i] in ("--json", "-q", "--jq", "--repo", "-R"):
        i += 2
        continue
    seletor = args[i]
    i += 1
bases = json.loads(os.environ.get("GH_FALSO_BASES", "{}"))
if seletor not in bases:
    sys.exit(1)
print(bases[seletor])
"""


def sh(cwd, *args):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


def rodar_hook(comando, cwd, env=None, hook=HOOK, agente=None):
    entrada = {"cwd": cwd, "tool_name": "Bash", "tool_input": {"command": comando}}
    if agente:
        entrada.update({"agent_id": "a1", "agent_type": agente})
    saida = subprocess.run(
        [sys.executable, hook],
        input=json.dumps(entrada),
        capture_output=True,
        text=True,
        check=True,
        env=env,
    ).stdout
    if not saida.strip():
        return None
    return json.loads(saida)["hookSpecificOutput"]


class GuardaGit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        raiz = cls.tmp.name
        cls.remoto = os.path.join(raiz, "remoto.git")
        cls.repo = os.path.join(raiz, "repo")
        cls.fora = os.path.join(raiz, "fora")
        sh(raiz, "git", "init", "-q", "--bare", cls.remoto)
        for caminho in (cls.repo, cls.fora):
            sh(raiz, "git", "init", "-q", "-b", "main", caminho)
            sh(caminho, "git", "config", "user.email", "t@t")
            sh(caminho, "git", "config", "user.name", "t")
            sh(caminho, "git", "commit", "-q", "--allow-empty", "-m", "inicio")
        os.makedirs(os.path.join(cls.repo, ".claude"))
        with open(os.path.join(cls.repo, ".claude", "fluxo.yml"), "w") as arquivo:
            arquivo.write(FLUXO_YML)
        sh(cls.repo, "git", "remote", "add", "origin", cls.remoto)
        sh(cls.repo, "git", "push", "-q", "-u", "origin", "main")
        sh(cls.repo, "git", "switch", "-q", "-c", "dev")
        sh(cls.repo, "git", "push", "-q", "-u", "origin", "dev")
        sh(cls.repo, "git", "switch", "-q", "-c", "feat/conta-01-x")
        sh(cls.repo, "git", "push", "-q", "-u", "origin", "feat/conta-01-x")
        cls.bin = os.path.join(raiz, "bin")
        os.makedirs(cls.bin)
        with open(os.path.join(cls.bin, "gh"), "w") as arquivo:
            arquivo.write(GH_FALSO)
        os.chmod(os.path.join(cls.bin, "gh"), 0o755)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def no_branch(self, branch):
        sh(self.repo, "git", "switch", "-q", branch)
        self.addCleanup(sh, self.repo, "git", "switch", "-q", "feat/conta-01-x")

    env = None  # ambiente do hook; com_gh_falso() troca no teste

    def com_gh_falso(self, bases):
        """Põe o `gh` falso no PATH do hook, com a base de cada PR."""
        env = dict(os.environ)
        env["PATH"] = self.bin + os.pathsep + env.get("PATH", "")
        env["GH_FALSO_BASES"] = json.dumps(bases)
        self.env = env

    def assertPergunta(self, comando, trecho="", cwd=None):
        decisao = rodar_hook(comando, cwd or self.repo, self.env)
        self.assertIsNotNone(decisao, f"devia perguntar: {comando}")
        self.assertEqual(decisao["permissionDecision"], "ask")
        self.assertIn(trecho, decisao["permissionDecisionReason"])

    def assertPassa(self, comando, cwd=None):
        self.assertIsNone(
            rodar_hook(comando, cwd or self.repo, self.env), f"devia passar: {comando}"
        )

    def escrever_config(self, texto):
        with open(os.path.join(self.repo, ".claude", "fluxo.yml"), "w") as arquivo:
            arquivo.write(texto)

    def usar_config(self, texto):
        """Troca o fluxo.yml do repositório até o fim do teste."""
        self.escrever_config(texto)
        self.addCleanup(self.escrever_config, FLUXO_YML)

    def test_push_da_branch_da_spec_passa(self):
        self.assertPassa("git push -u origin feat/conta-01-x")
        self.assertPassa("git push")
        self.assertPassa("git push origin HEAD")
        self.assertPassa("rtk git push origin feat/conta-01-x 2>&1 | tail -3")

    def test_push_para_base_ou_producao_pergunta(self):
        self.assertPergunta("git push origin dev", "`dev`")
        self.assertPergunta("git push origin main", "`main`")
        self.assertPergunta("git push origin HEAD:dev", "`dev`")
        self.assertPergunta("git push origin feat/conta-01-x:refs/heads/main", "`main`")
        self.assertPergunta("git add . && git commit -m 'x' && git push origin dev")

    def test_push_sem_refspec_na_base_pergunta(self):
        self.no_branch("dev")
        self.assertPergunta("git push", "`dev`")
        self.assertPergunta("git push origin 2>&1", "`dev`")
        self.assertPergunta("git push origin HEAD", "`dev`")

    def test_apagar_branch_protegida_pergunta(self):
        self.assertPergunta("git push origin :dev", "apaga")
        self.assertPergunta("git push origin --delete main", "apaga")
        self.assertPassa("git push origin --delete feat/conta-01-x")

    def test_worktree_ao_lado_usa_a_config_do_checkout_principal(self):
        # O /fluxo:implementar cria as worktrees das specs em paralelo em
        # ../<repo>-<id>; o fluxo.yml deste repositório não é versionado, então só
        # existe no checkout principal.
        worktree = self.repo + "-conta-02"
        sh(self.repo, "git", "worktree", "add", "-q", "-b", "feat/conta-02-y", worktree, "dev")
        self.addCleanup(sh, self.repo, "git", "branch", "-q", "-D", "feat/conta-02-y")
        self.addCleanup(sh, self.repo, "git", "worktree", "remove", "--force", worktree)
        self.assertFalse(os.path.exists(os.path.join(worktree, ".claude", "fluxo.yml")))
        self.assertPassa("git push -u origin feat/conta-02-y", cwd=worktree)
        self.assertPergunta("git push origin dev", "`dev`", cwd=worktree)
        self.assertPergunta("cd ../repo-conta-02 && git push origin HEAD:main", "`main`")
        self.assertPergunta("git -C ../repo-conta-02 push origin dev", "`dev`")
        self.assertPassa("cd ../repo-conta-02 && git push")

    def test_worktree_do_claude_usa_a_config_do_checkout_principal(self):
        # `claude --worktree` cria a worktree em .claude/worktrees/<nome>.
        worktree = os.path.join(self.repo, ".claude", "worktrees", "conta-03")
        sh(self.repo, "git", "worktree", "add", "-q", "-b", "feat/conta-03-z", worktree, "dev")
        self.addCleanup(sh, self.repo, "git", "branch", "-q", "-D", "feat/conta-03-z")
        self.addCleanup(sh, self.repo, "git", "worktree", "remove", "--force", worktree)
        self.assertPergunta("git push origin dev", "`dev`", cwd=worktree)
        self.assertPassa("cd .claude/worktrees/conta-03 && git push")

    def assertNega(self, comando, trecho="", cwd=None):
        decisao = rodar_hook(comando, cwd or self.repo)
        self.assertIsNotNone(decisao, f"devia negar: {comando}")
        self.assertEqual(decisao["permissionDecision"], "deny")
        self.assertIn(trecho, decisao["permissionDecisionReason"])

    def test_commit_com_coautoria_e_negado(self):
        self.assertNega(
            "git commit -m \"feat: x [PES-1]\n\nCo-Authored-By: Claude <noreply@anthropic.com>\"",
            "Co-Authored-By",
        )
        self.assertNega(
            "git commit -F - <<'EOF'\nfeat: x [PES-1]\n\nco-authored-by: Fulano <f@x.com>\nEOF",
            "Co-Authored-By",
        )
        self.assertNega("git add . && rtk git commit -m 'x\n\nCo-Authored-By: A <a@b>'")

    def test_pr_com_generated_with_e_negado(self):
        self.assertNega(
            "gh pr create --base dev --body \"Corpo\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)\"",
            "Generated with",
        )
        self.assertNega("gh pr edit 3 --body-file - <<'EOF'\nx\nGenerated with Claude Code\nEOF")

    def test_commit_sem_coautoria_passa(self):
        self.assertPassa("git commit -m 'feat: x [PES-1]'")
        self.assertPassa("gh pr create --base dev --title 'feat: x [PES-1]' --body 'Corpo'")
        # Tirar a linha de coautoria cita o texto, mas sem nome e e-mail.
        self.assertPassa(
            "git rebase dev --exec 'git commit --amend --no-edit -m \"$(git log -1 --format=%B"
            " | grep -vi \"^co-authored-by:\")\"'"
        )

    def test_coautoria_fora_do_fluxo_passa(self):
        self.assertPassa("git commit -m 'x\n\nCo-Authored-By: A <a@b>'", cwd=self.fora)

    def assertAgente(self, agente, decisao, comandos, cwd=None):
        """Cada comando, rodado pelo subagente, tem a decisão (None é passar)."""
        for comando in comandos:
            with self.subTest(agente=agente, comando=comando):
                saida = rodar_hook(comando, cwd or self.repo, self.env, agente=agente)
                self.assertEqual(saida and saida["permissionDecision"], decisao)

    ORQUESTRACAO = (
        "git push -u origin feat/conta-01-x",
        "git switch dev",
        "git checkout dev",
        "git checkout -b outra",
        "git rebase dev",
        "git reset --hard HEAD~1",
        "git merge dev",
        "git clean -fdx",
        "git stash",
        "git worktree remove ../x",
        "gh pr create --base dev --title x --body y",
        "gh pr merge 12 --merge",
        "gh issue close 3",
        "gh api -X POST repos/o/r/issues -f title=x",
        "gh api repos/o/r/issues -f title=x",
        "cd . && rtk git -C . reset --soft HEAD~1",
        "bash -c 'git reset --hard'",
    )
    LEITURA = (
        "git status --porcelain",
        "git log --oneline dev..HEAD",
        "git diff origin/dev...HEAD",
        "git show dev:a.py",
        "git merge-base dev HEAD",
        "git worktree list",
        "git stash list",
        "gh pr view 12 --json title",
        "gh pr diff 12",
        "gh run view 9 --log-failed",
        "gh api repos/o/r/branches",
        "gh api -X GET search/issues -f q=x",
        "npm test && echo 'git reset --hard'",
    )

    def test_subagente_nao_faz_o_que_e_do_orquestrador(self):
        for agente in ("implementador", "corretor", "revisor", "auditor"):
            self.assertAgente(f"fluxo:{agente}", "deny", self.ORQUESTRACAO)
            self.assertAgente(f"fluxo:{agente}", None, self.LEITURA)

    def test_quem_escreve_commita_e_desfaz_arquivo(self):
        comandos = (
            "git add -A && git commit -m 'feat: x [PES-1]'",
            "git restore a.py",
            "git restore --staged a.py",
            "git checkout -- a.py",
            "git checkout dev -- a.py",
            "git clean -n",
        )
        for agente in ("implementador", "corretor"):
            self.assertAgente(f"fluxo:{agente}", None, comandos)
        for agente in ("revisor", "auditor"):
            self.assertAgente(f"fluxo:{agente}", "deny", comandos)

    def test_so_o_corretor_traz_o_alvo_do_pr(self):
        comandos = (
            "git merge origin/dev",
            "git merge --no-edit -m 'merge da dev' origin/dev",
            "git merge --abort",
            "git merge --continue",
        )
        self.assertAgente("fluxo:corretor", None, comandos)
        self.assertAgente("fluxo:corretor", "deny", ("git merge origin/dev feat/y",))
        for agente in ("implementador", "revisor", "auditor"):
            self.assertAgente(f"fluxo:{agente}", "deny", comandos)

    def test_so_o_revisor_comenta_no_pr(self):
        self.assertAgente("fluxo:revisor", None, ("gh pr comment 12 --body-file -",))
        for agente in ("implementador", "corretor", "auditor"):
            self.assertAgente(f"fluxo:{agente}", "deny", ("gh pr comment 12 --body x",))

    def test_outro_agente_e_a_sessao_principal_seguem_como_antes(self):
        comandos = ("git switch dev", "git reset --hard", "git stash", "gh issue close 3")
        for agente in (None, "general-purpose", "outro:implementador", "fluxo:outro"):
            self.assertAgente(agente, None, comandos)

    def test_subagente_fora_do_fluxo_passa(self):
        # Um repositório de teste que o subagente cria não tem fluxo.yml.
        self.assertAgente("fluxo:implementador", None, ("git switch -c x",), cwd=self.fora)
        self.assertAgente("fluxo:implementador", None, (f"cd {self.fora} && git reset --hard",))

    def test_subagente_com_comando_que_nao_da_para_analisar(self):
        # Só pergunta onde já perguntava: num push ou merge.
        self.assertAgente("fluxo:revisor", None, ("git log --grep 'aberta",))
        self.assertAgente("fluxo:revisor", "ask", ("git push 'aberta",))

    def test_push_para_protegida_em_lista_inline_pergunta(self):
        self.usar_config(
            "git:\n"
            "  base: dev\n"
            "  producao: main\n"
            "  protegidas: ['staging', \"hml\"]   # entre a dev e a main\n"
        )
        self.assertPergunta(
            "git push origin staging", "envia direto para a branch protegida `staging`"
        )
        self.assertPergunta("git push origin HEAD:hml", "`hml`")
        self.assertPergunta("git push origin dev", "`dev`")
        self.assertPergunta("git push origin main", "`main`")
        self.assertPassa("git push origin feat/conta-01-x")
        self.assertPassa("git push origin staging-velha")

    def test_push_para_protegida_em_lista_de_bloco_pergunta(self):
        self.usar_config(
            "git:\n"
            "  base: dev\n"
            "  protegidas:            # além da base e da produção\n"
            "    - staging\n"
            "\n"
            "    - 'release/*'        # uma por versão\n"
            "  producao: main\n"
            "specs:\n"
            "  - fora\n"
        )
        self.assertPergunta("git push origin staging", "`staging`")
        self.assertPergunta("git push origin feat/conta-01-x:release/1.2", "`release/1.2`")
        self.assertPergunta("git push origin main", "`main`")
        self.assertPassa("git push origin fora")
        self.assertPassa("git push origin feat/conta-01-x")

    def test_lista_de_bloco_no_mesmo_recuo_da_chave(self):
        self.usar_config("git:\n  base: dev\n  protegidas:\n  - staging\n  producao: main\n")
        self.assertPergunta("git push origin staging", "`staging`")
        self.assertPergunta("git push origin main", "`main`")

    def test_padrao_glob_casa_so_o_que_deve(self):
        self.usar_config("git:\n  base: dev\n  producao: main\n  protegidas: [release/*, hml?]")
        self.assertPergunta("git push origin release/1.2", "`release/1.2`")
        self.assertPergunta("git push origin HEAD:refs/heads/release/2.0", "`release/2.0`")
        self.assertPergunta("git push origin hml2", "`hml2`")
        self.assertPassa("git push origin releases")
        self.assertPassa("git push origin release")
        self.assertPassa("git push origin feat/release/1.2")
        self.assertPassa("git push origin hml")

    def test_apagar_protegida_pergunta(self):
        self.usar_config("git:\n  base: dev\n  producao: main\n  protegidas: [staging, release/*]")
        self.assertPergunta("git push origin :staging", "apaga a branch protegida `staging`")
        self.assertPergunta("git push origin --delete staging", "apaga")
        self.assertPergunta(
            "git push -d origin release/1.2", "apaga a branch protegida `release/1.2`"
        )
        self.assertPassa("git push origin --delete feat/conta-01-x")

    def test_protegidas_vazia_nao_muda_nada(self):
        for vazia in ("  protegidas: []\n", "  protegidas:\n", "  protegidas:   # nenhuma\n"):
            with self.subTest(vazia=vazia):
                self.usar_config(
                    "git:\n  base: dev\n  producao: main\n" + vazia + "specs:\n  dir: docs\n"
                )
                self.assertPergunta("git push origin dev", "`dev`")
                self.assertPergunta("git push origin main", "`main`")
                self.assertPassa("git push origin master")
                self.assertPassa("git push origin staging")
                self.assertPassa("git push origin feat/conta-01-x")

    def test_protegida_com_valor_unico(self):
        self.usar_config("git:\n  protegidas: 'staging'   # só uma\n")
        self.assertPergunta("git push origin staging", "`staging`")
        # sem base nem produção, `main` e `master` continuam protegidas
        self.assertPergunta("git push origin main", "`main`")
        self.assertPergunta("git push origin master", "`master`")
        self.assertPassa("git push origin feat/conta-01-x")

    def test_force_push_pergunta(self):
        self.assertPergunta("git push --force-with-lease", "force push")
        self.assertPergunta("git push -f origin feat/conta-01-x", "force push")
        self.assertPergunta("git push origin +feat/conta-01-x", "force push")
        self.assertPergunta("git push --mirror", "--mirror")

    def test_dry_run_passa(self):
        self.assertPassa("git push -n origin dev")

    def test_merge_na_base_ou_na_producao_pergunta(self):
        self.com_gh_falso({"12": "dev", "13": "main", "": "dev"})
        self.assertPergunta("gh pr merge 12 --squash", "merge de PR na branch protegida `dev`")
        self.assertPergunta("rtk gh pr merge 13 --merge --delete-branch", "`main`")
        self.assertPergunta("gh pr merge --merge", "`dev`")
        self.assertPassa("gh pr view 12")

    def test_merge_numa_protegida_pergunta(self):
        self.usar_config("git:\n  base: dev\n  producao: main\n  protegidas: [staging, release/*]")
        self.com_gh_falso({"14": "staging", "15": "release/1.2"})
        self.assertPergunta("gh pr merge 14 --merge", "`staging`")
        self.assertPergunta("gh pr merge -R o/r 15", "`release/1.2`")

    def test_merge_fora_das_protegidas_passa(self):
        # O /fluxo:implementar faz o merge das specs na branch de integração do grupo.
        self.com_gh_falso({"21": "feat/des-81-conta", "feat/des-82-x": "feat/des-81-conta"})
        self.assertPassa("gh pr merge 21 --merge --delete-branch")
        self.assertPassa("gh pr merge feat/des-82-x --merge -b 'corpo' -t 'titulo'")
        self.assertPassa("cd ../repo && gh pr merge 21 --repo o/r --merge")

    def test_merge_sem_base_conhecida_pergunta(self):
        self.com_gh_falso({})
        self.assertPergunta("gh pr merge 99 --merge", "não consegui descobrir")

    def test_merge_com_admin_pergunta(self):
        self.com_gh_falso({"21": "feat/des-81-conta"})
        self.assertPergunta("gh pr merge 21 --merge --admin", "--admin")

    def test_merge_pela_api_pergunta(self):
        self.com_gh_falso({"12": "feat/des-81-conta"})
        self.assertPergunta("gh api -X PUT repos/o/r/pulls/12/merge", "pela API")

    def test_git_C_e_cd_mudam_o_repositorio(self):
        self.assertPergunta(f"git -C {self.repo} push origin dev", cwd=self.fora)
        self.assertPergunta(f"cd {self.repo} && git push origin main", cwd=self.fora)
        self.assertPassa(f"cd {self.fora} && git push origin main")

    def test_subshell_e_bash_c(self):
        self.assertPergunta("echo $(git push origin dev)")
        self.assertPergunta("bash -c 'git push origin dev'")

    def test_texto_de_heredoc_nao_conta(self):
        comando = (
            "git commit -q -m \"$(cat <<'EOF'\n"
            "docs: explica que git push origin main não pode\n"
            "EOF\n"
            ")\" && git push"
        )
        self.assertPassa(comando)

    def test_fora_do_fluxo_nada_muda(self):
        self.assertPassa("git push origin main", cwd=self.fora)
        self.assertPassa("gh pr merge 3", cwd=self.fora)

    def test_comando_sem_push_nem_merge_passa(self):
        self.assertPassa("git status && git log -3")

    # Formas de rodar um push na `main` que perguntam como ele sozinho.
    ENVOLTOS = (
        "# envia\ngit push origin main",
        "npm test # ok\ngit push origin main",
        "echo feat#1 && git push origin main",
        "git push \\\n  origin main",
        "if npm test; then git push origin main; fi",
        "for b in dev main; do git push origin $b; done",
        "while true; do git push origin main; done",
        "case x in\n  a) ls ;;\n  x) git push origin main ;;\nesac",
        "{ git push origin main; }",
        "! git push origin main",
        "f() { git push origin main; }; f",
        "timeout 60 git push origin main",
        "timeout -k 5 60 git push origin main",
        "nice -n 5 git push origin main",
        "env -u X git push origin main",
        "sudo -u x git push origin main",
        "X=1 Y=2 git push origin main",
        "echo main | xargs git push origin",
        "echo main | xargs -I {} git push origin {}",
        "find . -maxdepth 0 -exec git push origin main \\;",
        "doppler run -- git push origin main",
        "eval 'git push origin main'",
        "bash -lc 'git push origin main'",
        "bash -o pipefail -c 'git push origin main'",
        "bash <<'EOF'\ngit push origin main\nEOF",
        "bash <<< 'git push origin main'",
        "cat <<EOF\n$(git push origin main)\nEOF",
        'out="$(git push origin main 2>&1)"',
        'echo "$(git push origin main)"',
        "echo `git push origin main`",
        "diff <(git push origin main) x",
        "grep x <<< foo\ngit push origin main",
        "echo $((1<<N))\ngit push origin main",
        "(cd ../fora && ls) && git push origin main",
        "pushd ../fora && ls && popd && git push origin main",
        "cd ../fora && ls && cd - && git push origin main",
        "cd ../fora; git --git-dir=../repo/.git push origin main",
        'cd "$(git rev-parse --show-toplevel)" && git push origin main',
        'cd "$REPO" && git push origin main',
        'git -C "$REPO" push origin main',
        "cd ../nao-existe && git push origin main",
        "BASE=main; git push origin HEAD:$BASE",
        "export BASE=main && git push origin HEAD:${BASE}",
        'args="origin main"; git push $args',
        'git push origin "HEAD:${BASE:-main}"',
        "git push origin $BRANCH",
        "git push origin 'refs/heads/*:refs/heads/*'",
        "git push origin 'refs/heads/*'",
        "git push origin :",
        "git push origin HEAD:heads/main",
        "git push --mirr origin",
        "git checkout main && git merge feat/x && git push",
        "git switch dev && git push",
        "cd . && git switch dev && git push origin HEAD",
        "git switch -c nova origin/dev && git push",
        "gh pr checkout 12 && git push",
    )

    def test_push_envolto_pergunta(self):
        for comando in self.ENVOLTOS:
            with self.subTest(comando=comando):
                self.assertPergunta(comando)

    def test_leitura_do_comando_nao_pergunta_sem_motivo(self):
        for comando in (
            "# git push origin main\nls",
            "ls # git push origin main",
            "echo 'git push origin main'",
            "echo git push origin main",
            "grep -rn 'git push' . | head",
            "cat > x.md <<'FIM-DOC'\nit's push\ngit push origin main\nFIM-DOC",
            "cat > x.md <<-EOF\n\tgit push origin main\n\tEOF\nls",
            "git commit -m \"$(cat <<'EOF'\nfix: merge (a) e o `b`\n\nit's ok\nEOF\n)\"",
            'git push -u origin "$(git branch --show-current)"',
            "B=feat/conta-01-x; git push -u origin $B",
            "B=feat/conta-01-x && git push -u origin \"$B\" 2>&1 | tail -3",
            "git push origin feat/conta-01-x &>/dev/null",
            "git push origin feat/conta-01-x > /tmp/x 2>&1 || echo falhou",
            "git push --tags",
            "git push -ofoo origin feat/conta-01-x",
            "git push -o ci.skip origin feat/conta-01-x",
            "case $x in a) echo push;; esac",
            "if [[ $x =~ ^(a|b)$ ]]; then echo merge; fi",
            "for f in *.md; do echo \"$f\"; done; git push",
            "command -v git push",
        ):
            with self.subTest(comando=comando):
                self.assertPassa(comando)

    def test_push_depois_de_trocar_de_branch_no_mesmo_comando(self):
        self.no_branch("dev")
        self.assertPassa("git switch -c feat/n && git push -u origin HEAD")
        self.assertPassa("git switch feat/conta-01-x && git push")
        self.assertPassa("git checkout -b feat/n && cd . && git push -u origin HEAD")
        self.assertPergunta("git checkout -- a.py && git push", "`dev`")
        self.assertPergunta("git switch - && git push", "não dá para saber")
        self.assertPergunta("(git switch main); git push", "`main`")

    def test_troca_de_branch_que_pode_nao_ter_acontecido_pergunta(self):
        x = "feat/conta-01-x"
        casos = {
            "main": (
                (
                    f"git switch {x}; git push",
                    f"git switch {x}\ngit push",
                    f"git switch {x} | cat; git push",
                    f"git switch {x} || git switch -c {x}; git push",
                    f"if git switch {x}; then :; fi; git push",
                    f"if git switch {x}; then :; else git push; fi",
                    f"set -e; git switch {x} && true; git push",
                    "git switch --track origin/dev && git push",
                    "git checkout -bdev && git push",
                ),
                (
                    f"git switch {x} && git push",
                    f"git switch {x} &&\n  git push",
                    f"set -e\ngit switch {x}\ngit push -u origin HEAD",
                    f"git switch {x} || exit 1; git push",
                    f"git switch {x} || {{ echo não; exit 1; }}; git push",
                    f"if git switch {x}; then git push; fi",
                    "git checkout -bfeat/z && git push",
                ),
            ),
            x: (
                (
                    "git switch main; git push",
                    "git switch main && false || git push",
                    "if false; then git switch main; fi; git push",
                    "for i in 1; do git switch main; done; git push",
                    "case $x in a) git switch main;; esac; git push",
                    "case $x in a) git switch main;; b) git push;; esac; git push",
                    "(git switch main; exit 0); git push",
                    "bash -c 'git switch main'; git push",
                    "eval 'git switch main'; git push",
                    "x=$(git switch main); git push",
                ),
                (
                    "case $x in a) git status;; b) git push;; esac; git push",
                    f"git switch main && git status; git switch {x} && git push",
                    "if ! git diff --quiet; then git commit -am x; fi; git push",
                ),
            ),
        }
        for branch, (perguntam, passam) in casos.items():
            sh(self.repo, "git", "switch", "-q", branch)
            for comando in perguntam:
                with self.subTest(branch=branch, comando=comando):
                    self.assertPergunta(comando)
            for comando in passam:
                with self.subTest(branch=branch, comando=comando):
                    self.assertPassa(comando)

    def test_cd_que_pode_nao_ter_rodado_pergunta(self):
        self.no_branch("main")
        for comando in (
            f"if [ -d x ]; then cd {self.fora}; fi; git push",
            f"[ -d x ] && cd {self.fora}; git push",
            f"for d in a b; do cd {self.fora}; done; git push",
            f"f() {{ cd {self.fora}; }}; git push",
            f"cd {self.fora} | cat; git push",
            f"cd {self.fora} & git push",
            f"{{ cd {self.fora}; }} | cat; git push",
        ):
            with self.subTest(comando=comando):
                self.assertPergunta(comando)
        self.assertPergunta(f"if true; then cd {self.repo}; fi; git push", cwd=self.fora)
        self.assertPergunta(f"while read x; do cd {self.repo}; done; git push", cwd=self.fora)
        for comando in (
            f"cd {self.fora} && git push",
            f"cd {self.fora}; git push",
            f"cd {self.fora} || exit 1; git push",
            f"(cd {self.fora} && git push)",
            f"{{ cd {self.fora}; }} && git push",
        ):
            with self.subTest(comando=comando):
                self.assertPassa(comando)

    def test_comando_com_caminhos_demais_responde_logo(self):
        # Cada `if` dobra os caminhos possíveis; o hook não pode estourar o tempo dele.
        ifs = "\n".join(f"if x; then git switch b{i}; fi" for i in range(60))
        inicio = time.monotonic()
        self.assertPergunta(f"{ifs}\ngit push", "não dá para saber")
        self.assertPassa(f"{ifs}\ngit push origin feat/x")
        self.assertLess(time.monotonic() - inicio, 20)
        pilha = "\n".join(f"git switch -c b{i}\ngit push -u origin b{i}" for i in range(12))
        self.assertPassa(pilha)
        self.assertPassa("\n".join(f"git switch -c b{i}\ngit push" for i in range(6)))

    def test_muitos_repositorios_no_mesmo_comando_nao_estouram_o_tempo(self):
        repos = []
        for i in range(12):
            repo = os.path.join(self.tmp.name, f"r{i}")
            shutil.copytree(self.repo, repo)
            self.addCleanup(shutil.rmtree, repo)
            repos.append(f"(cd {repo} && git switch dev && git pull)")
        inicio = time.monotonic()
        self.assertPergunta("\n".join(repos) + "\ngit push origin main", "`main`")
        self.assertPassa("\n".join(repos) + "\ngit push origin feat/x")
        self.assertLess(time.monotonic() - inicio, 5)

    def test_substituicao_no_fim_do_laco_e_conferida(self):
        laco = 'while read -r l; do echo "$l"; done '
        for comando in (
            laco + "< <(git push origin main 2>&1)",
            laco + '<<< "$(git push origin main)"',
            laco + "<<FIM\n$(git push origin main)\nFIM",
            "{ echo a; } > >(git push origin main)",
        ):
            with self.subTest(comando=comando):
                self.assertPergunta(comando, "`main`")
        self.assertPassa(laco + "< <(git branch)")
        self.assertPassa(laco + "< <(git push origin feat/x)")
        negado = rodar_hook(
            laco + "< <(git push origin feat/x)", self.repo, agente="fluxo:revisor"
        )
        self.assertEqual(negado["permissionDecision"], "deny")

    def test_negacao_de_subshell_e_return_de_funcao(self):
        falhou = "; then echo não; exit 1; fi\ngit push"
        self.assertPergunta(f"if ! (cd . && git switch main){falhou}")
        self.assertPergunta("f() { git switch main || return 1; git push; }")
        self.no_branch("main")
        x = "feat/conta-01-x"
        self.assertPassa(f"if ! (cd . && git switch {x}){falhou}")
        self.assertPassa(f"f() {{ git switch {x} || return 1; git push; }}")
        self.assertPergunta(f"f() {{ git switch {x} || return 1; }}; git push", "`main`")

    def test_o_motivo_diz_quando_depende_da_troca_de_branch(self):
        self.assertPergunta("git switch main; git push", "encadeie com `&&`")
        motivo = rodar_hook("git switch main && git push", self.repo)
        self.assertNotIn("encadeie", motivo["permissionDecisionReason"])

    def test_consulta_em_heredoc_e_chaves_do_gh_sao_lidas(self):
        consulta = "gh api graphql -f query=\"$(cat <<'EOF'\n%s\nEOF\n)\""
        self.assertPassa(consulta % "query { viewer { login } }")
        self.assertPergunta(consulta % "mutation { mergePullRequest(input: {}) { x } }")
        ref = "gh api repos/{owner}/{repo}/git/refs -f sha=a -f ref=refs/heads/"
        self.assertPassa(ref + "feat/n")
        self.assertPergunta(ref + "dev")

    def test_procurar_coautoria_nao_e_escrever(self):
        self.assertPassa("grep -rn 'Co-Authored-By: C <c@c>' . ; git commit -m 'fix: x'")
        for comando in (
            "grep x y; git commit -m 'fix: x' -m 'Co-Authored-By: C <c@c>'",
            "printf 'Co-Authored-By: C <c@c>' > m; git commit -F m",
            "grep 'Co-Authored-By: C <c@c>' a > m; git commit -F m",
        ):
            with self.subTest(comando=comando):
                self.assertEqual(rodar_hook(comando, self.repo)["permissionDecision"], "deny")

    def test_variavel_com_mais_de_um_valor_pergunta(self):
        self.assertPergunta("B=main; if x; then B=feat/a; fi; git push origin $B")

    def test_merge_envolto_ou_com_o_repositorio_antes(self):
        self.com_gh_falso({"12": "dev", "21": "feat/grupo", "": "feat/grupo"})
        for comando in (
            "gh pr comment 3 -b 'x' # nota\ngh pr merge 12",
            "gh pr merge \\\n 12 --squash",
            "gh pr merge 21 \\\n  --squash \\\n  --admin",
            'gh pr merge 21 --body "" --admin',
            'gh pr merge --body "" 12',
            "for n in 12 13; do gh pr merge $n --squash; done",
            "timeout 60 gh pr merge 12",
            "gh -R o/r pr merge 12",
            "gh pr -R o/r merge 12",
            "gh pr merge 12 -Ro/r",
            "gh pr edit 21 --base dev && gh pr merge 21 --squash",
            'gh pr edit 21 -B "$X" && gh pr merge 21 --squash',
            "git switch dev && gh pr merge",
        ):
            with self.subTest(comando=comando):
                self.assertPergunta(comando)
        self.assertPassa("gh -R o/r pr merge 21 --squash")
        self.assertPassa("gh pr edit 21 --base feat/outro && gh pr merge 21 --squash")

    def test_merge_e_mudanca_de_branch_pela_api(self):
        for comando in (
            "gh api graphql -f query='mutation{mergePullRequest(input:{pullRequestId:\"x\"}){clientMutationId}}'",
            'gh api graphql -f query="$CONSULTA"',
            "gh api repos/o/r/merges -f base=main -f head=dev",
            "gh api -X PATCH repos/o/r/git/refs/heads/main -f sha=abc",
            "gh api -X PATCH repos/o/r/git/refs/heads/feat/x -f sha=abc -F force=true",
            "gh api -X DELETE repos/o/r/git/refs/heads/main",
            "gh api -X POST repos/o/r/git/refs -f ref=refs/heads/dev -f sha=abc",
            "gh api -X PUT 'repos/o/r/pulls/12/merge?x=1'",
            "gh api --method=put /repos/o/r/pulls/12/merge",
            "gh api -X PUT repos/o/r/contents/a.py -f message=x -f content=eA==",
            "gh api -X PUT repos/o/r/contents/a.py -f branch=main -f content=eA==",
        ):
            with self.subTest(comando=comando):
                self.assertPergunta(comando, "API" if "graphql" not in comando else "")
        for comando in (
            "gh api repos/o/r/pulls/12/merge",
            "gh api graphql -f query='query{viewer{login}}'",
            "gh api graphql -f owner=\"$DONO\" -f query='query($owner:String!){viewer{login}}'",
            "gh api -X POST repos/o/r/git/refs -f ref=refs/heads/feat/x -f sha=abc",
            "gh api -X POST repos/o/r/git/refs -f ref=refs/tags/v1 -f sha=abc",
            "gh api -X PUT repos/o/r/contents/a.py -f branch=feat/x -f content=eA==",
            "gh api -X POST repos/o/r/pulls -f title=x -f head=feat/x -f base=main",
            "gh api repos/o/r/git/refs/heads/main",
        ):
            with self.subTest(comando=comando):
                self.assertPassa(comando)

    def test_coautoria_em_outras_formas(self):
        linha = "Co-Authored-By: C <a@b.c>"
        mensagem = os.path.join(self.repo, "msg.txt")
        with open(mensagem, "w") as arquivo:
            arquivo.write("fix: x\n\n" + linha + "\n")
        self.addCleanup(os.remove, mensagem)
        for comando in (
            "gh pr new --body 'Generated with Claude Code'",
            f"gh pr merge 21 --squash --body 'x\n\n{linha}'",
            f"git merge dev -m 'x\n\n{linha}'",
            "git commit -m x --trailer 'Co-Authored-By=C <a@b.c>'",
            "git commit -m 'x\n\nCo-Authored-By: Claude'",
            "git commit -m 'x\n\nClaude-Session: https://claude.ai/code/x'",
            "git commit -m 'x\n\nAssisted-by: Claude'",
            "gh pr create --title x --body 'Generated by **Claude Code**'",
            "git commit -F msg.txt",
            "git commit --file=msg.txt",
            "gh pr create --title x --body-file msg.txt",
            f"gh api -X POST repos/o/r/pulls -f title=x -f body='{linha}'",
            f"if true; then git commit -m 'x\n\n{linha}'; fi",
        ):
            with self.subTest(comando=comando):
                self.assertNega(comando, "coautoria")
        self.assertPassa("git commit -m 'docs: explica o Co-Authored-By: do git'")
        self.assertPassa("git log --grep 'Co-Authored-By: Claude'")
        self.assertPassa(f"gh api -X POST repos/o/r/issues/3/comments -f body='{linha}'")

    def test_regex_de_coautoria_e_a_do_checar(self):
        def carregar(caminho):
            spec = importlib.util.spec_from_file_location("modulo", caminho)
            modulo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modulo)
            return modulo

        checar = os.path.join(os.path.dirname(__file__), "..", "scripts", "checar.py")
        self.assertEqual(carregar(HOOK).COAUTORIA.pattern, carregar(checar).RE_COAUTORIA.pattern)

    def test_config_em_outras_formas_de_yaml(self):
        for texto, protegidas, livre in (
            ("git:\n  protegidas: [\n    staging,   # hml\n    release/*\n  ]\n", ("staging", "release/1", "main"), "x"),
            ("git:\n  base: null\n  producao: ~\n", ("main", "master"), "null"),
            ('git:\n  "base": develop\n  producao : prod\n', ("develop", "prod"), "main"),
            ("\ufeffgit:\n  base: develop\n", ("develop",), "main"),
            ("git:\r\n  base: develop\r\n", ("develop",), "main"),
            ("git:\n  base: develop\n  outra:\n    base: x\n", ("develop",), "x"),
        ):
            with self.subTest(texto=texto):
                self.usar_config(texto)
                for branch in protegidas:
                    self.assertPergunta(f"git push origin {branch}", f"`{branch}`")
                self.assertPassa(f"git push origin {livre}")

    def test_config_que_nao_da_para_ler_pergunta(self):
        for texto in (
            "git: {base: develop, producao: prod}\n",
            "git:\n  protegidas: [staging\n",
            "git:\n  base: [a]\n",
        ):
            with self.subTest(texto=texto):
                self.usar_config(texto)
                self.assertPergunta("git push origin feat/conta-01-x", "fluxo.yml")

    def test_subagente_por_outros_caminhos(self):
        todos = (
            "# limpa\ngit reset --hard",
            "if true; then git reset --hard; fi",
            "timeout 9 git push origin feat/x",
            "git branch -D dev",
            "git branch -f dev HEAD~1",
            "git branch nova",
            "git update-ref refs/heads/dev HEAD~1",
            "git symbolic-ref HEAD refs/heads/dev",
            "git pull --rebase",
            "git fetch origin main:dev",
            "gh secret set X -b y",
            "gh -R o/r issue close 3",
            "gh gist create a",
            "gh cache delete --all",
            "gh api graphql -f query='mutation{x}'",
        )
        for agente in ("implementador", "corretor", "revisor", "auditor"):
            self.assertAgente(f"fluxo:{agente}", "deny", todos)
            self.assertAgente(
                f"fluxo:{agente}",
                None,
                (
                    "git fetch origin",
                    "git fetch -q origin main",
                    "git branch -r --contains HEAD",
                    "git branch -a",
                    "git branch --list 'feat/*'",
                    "git symbolic-ref --short HEAD",
                    "gh api graphql -f query='query{viewer{login}}'",
                    "gh search issues x",
                    "gh pr -R o/r view 12",
                    "tmp=$(mktemp -d); cd \"$tmp\" && git init -q && git switch -c x",
                ),
            )
        for agente in ("revisor", "auditor"):
            self.assertAgente(
                f"fluxo:{agente}",
                "deny",
                (
                    "git config user.name x",
                    "git tag v1",
                    "git remote add x y",
                    "git diff --output=/tmp/x",
                    "git fetch --upload-pack=/tmp/x origin",
                    "git -c core.pager='sh x' log",
                    "git gc",
                    "git comando-novo",
                ),
            )
            self.assertAgente(
                f"fluxo:{agente}",
                None,
                (
                    "git config --get remote.origin.url",
                    "git config user.name",
                    "git remote -v",
                    "git remote get-url origin",
                    "git tag --list",
                    "git -c color.ui=never log -3 -p",
                    "git blame -L 3,9 a.py",
                    "git grep -n x",
                ),
            )

    def test_resposta_com_a_saida_do_python_em_ascii(self):
        self.env = {**os.environ, "PYTHONIOENCODING": "ascii"}
        self.assertPergunta("git push origin main # ação", "só recebe PR revisado")

    def test_gh_que_nao_responde_nao_estoura_o_tempo_do_hook(self):
        pasta = os.path.join(self.tmp.name, "bin-lento")
        os.makedirs(pasta)
        with open(os.path.join(pasta, "gh"), "w") as arquivo:
            arquivo.write("#!/bin/sh\nexec sleep 60\n")
        os.chmod(os.path.join(pasta, "gh"), 0o755)
        self.env = {**os.environ, "PATH": pasta + os.pathsep + os.environ["PATH"]}
        inicio = time.monotonic()
        self.assertPergunta("gh pr merge 20 && gh pr merge 21 && gh pr merge 22", "não consegui")
        self.assertLess(time.monotonic() - inicio, 26)



# Plano aprovado da entrega sem terminal (spec entrega-03), no contrato do plano.py.
DE = "3f2a9c1e5b7d4f60a8c2e1b9d7f5a3c1e9b7d5f3"
OUTRO_DE = "a" * 40
SOBRE = "b" * 40
PAI = "c" * 40
LEASE = f"git push --force-with-lease=feat/x-02:{DE} origin feat/x-02:feat/x-02"

# `git` falso para o `git config --list` do hook: com GIT_FALSO_SAIDA, sai com ela
# e imprime GIT_FALSO_TEXTO, com `%0` no lugar do byte nulo (e GIT_FALSO_ERRO no
# stderr); o resto vai para o git de verdade (GIT_REAL).
GIT_FALSO = """\
#!/usr/bin/env python3
import os, sys
if "--list" in sys.argv and "GIT_FALSO_SAIDA" in os.environ:
    sys.stdout.write(os.environ.get("GIT_FALSO_TEXTO", "").replace("%0", "\\0"))
    sys.stderr.write(os.environ.get("GIT_FALSO_ERRO", ""))
    sys.exit(int(os.environ["GIT_FALSO_SAIDA"]))
os.execv(os.environ["GIT_REAL"], [os.environ["GIT_REAL"], *sys.argv[1:]])
"""
URL_DO_PLANO = "https://github.com/kauan/projeto.git"
# Variáveis que impedem a liberação; os testes as tiram do ambiente de quem roda,
# com toda `GIT_SSL_*`.
AMBIENTE_PROIBIDO = (
    "GIT_SSH", "GIT_SSH_COMMAND", "GIT_PROXY_COMMAND", "GIT_ASKPASS", "SSH_ASKPASS",
    "GIT_EXEC_PATH", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_NAMESPACE",
)
AMBIENTE_DE_TLS = (
    "GIT_SSL_NO_VERIFY", "GIT_SSL_CAINFO", "GIT_SSL_CAPATH", "GIT_SSL_CERT", "GIT_SSL_KEY",
)
# Config global de uma máquina com `gh auth setup-git` e preferências comuns.
GLOBAL_TIPICO = """\
[user]
\tname = Kauan
\temail = kauan@example.com
[init]
\tdefaultBranch = main
[pull]
\trebase = true
[push]
\tautoSetupRemote = true
\tdefault = simple
[fetch]
\tprune = true
[rebase]
\tautoStash = true
[safe]
\tdirectory = *
[advice]
\tdetachedHead = false
[color]
\tui = auto
[color "diff"]
\tmeta = yellow bold
[core]
\tautocrlf = input
[gc]
\tauto = 256
[credential "https://github.com"]
\thelper =
\thelper = !/usr/bin/gh auth git-credential
[credential "https://gist.github.com"]
\thelper =
\thelper = !/usr/bin/gh auth git-credential
"""


def plano(*acoes, base="dev", producao="main"):
    return {
        "versao": 1,
        "repositorio": "kauan/projeto",
        "estado": {"base": base, "base_sha": SOBRE, "producao": producao, "producao_sha": PAI},
        "resumo": "Rebase do feat/x-02 sobre a dev.",
        "acoes": list(acoes),
    }


def force_push(branch="feat/x-02", de=DE):
    return {"tipo": "force_push", "branch": branch, "de": de, "sobre": SOBRE, "pai": PAI, "pr": 7}


class PlanoAprovado(unittest.TestCase):
    """`FLUXO_PLANO_APROVADO` libera o force push que o plano lista, e só ele."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        raiz = cls.tmp.name
        cls.repo = os.path.join(raiz, "repo")
        sh(raiz, "git", "init", "-q", "-b", "feat/x-02", cls.repo)
        sh(cls.repo, "git", "config", "user.email", "t@t")
        sh(cls.repo, "git", "config", "user.name", "t")
        sh(cls.repo, "git", "commit", "-q", "--allow-empty", "-m", "inicio")
        os.makedirs(os.path.join(cls.repo, ".claude"))
        with open(os.path.join(cls.repo, ".claude", "fluxo.yml"), "w") as arquivo:
            arquivo.write(FLUXO_YML)
        # O hook não empurra nada: a URL só precisa ser a do `repositorio` do plano.
        sh(cls.repo, "git", "remote", "add", "origin", URL_DO_PLANO)
        cls.hooks = os.path.join(cls.repo, ".git", "hooks")
        cls.contador = 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def gravar(self, conteudo):
        """Grava o plano (dict ou texto) num arquivo novo e devolve o caminho."""
        type(self).contador += 1
        caminho = os.path.join(self.tmp.name, f"plano-{self.contador}.json")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write(conteudo if isinstance(conteudo, str) else json.dumps(conteudo))
        return caminho

    def ambiente(self, caminho=None, sha=None):
        """Ambiente do hook com o plano; `sha` None é o hash certo do arquivo."""
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("FLUXO_PLANO_")
            and not k.startswith("GIT_CONFIG")
            and k not in AMBIENTE_PROIBIDO
            and not k.startswith("GIT_SSL_")
        }
        # Sem o config global e o do sistema de quem roda os testes.
        env["HOME"] = self.tmp.name
        env["XDG_CONFIG_HOME"] = self.tmp.name
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        if caminho is not None:
            env["FLUXO_PLANO_APROVADO"] = caminho
            if sha is None:
                with open(caminho, "rb") as arquivo:
                    sha = hashlib.sha256(arquivo.read()).hexdigest()
            if sha is not False:
                env["FLUXO_PLANO_SHA256"] = sha
        return env

    def com_plano(self, *acoes):
        return self.ambiente(self.gravar(plano(*acoes)))

    def decisao(self, comando, env):
        resultado = rodar_hook(comando, self.repo, env)
        self.assertIsNotNone(resultado, f"devia decidir: {comando}")
        return resultado

    def assertLibera(self, comando, env, branch="feat/x-02"):
        resultado = self.decisao(comando, env)
        self.assertEqual(resultado["permissionDecision"], "allow", comando)
        self.assertEqual(
            resultado["permissionDecisionReason"],
            f"fluxo: force push de `{branch}` aprovado no plano.",
        )

    def assertPergunta(self, comando, env, trecho="", invalido=False):
        resultado = self.decisao(comando, env)
        self.assertEqual(resultado["permissionDecision"], "ask", comando)
        razao = resultado["permissionDecisionReason"]
        self.assertIn(trecho, razao)
        if invalido:
            self.assertIn("plano aprovado inválido", razao)
        else:
            self.assertNotIn("plano aprovado inválido", razao)

    def test_sem_a_variavel_o_force_push_pergunta_como_hoje(self):
        env = self.ambiente()
        resultado = self.decisao(LEASE, env)
        self.assertEqual(
            resultado,
            {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": "fluxo: force push.",
            },
        )

    def git_config(self, chave, valor):
        """Põe uma chave no config do repositório até o fim do teste.

        No fim, a chave volta aos valores de antes (o `remote.origin.fetch` do
        `git remote add`, por exemplo).
        """
        antes = subprocess.run(
            ["git", "config", "--local", "--null", "--get-all", chave],
            cwd=self.repo, capture_output=True, text=True,
        ).stdout.split("\0")[:-1]
        sh(self.repo, "git", "config", "--add", chave, valor)
        for valor_antes in reversed(antes):
            self.addCleanup(sh, self.repo, "git", "config", "--add", chave, valor_antes)
        self.addCleanup(sh, self.repo, "git", "config", "--unset-all", chave)

    def test_sem_o_hash_ou_com_outro_hash_o_plano_e_invalido(self):
        caminho = self.gravar(plano(force_push()))
        self.assertPergunta(LEASE, self.ambiente(caminho, sha=False), "force push", invalido=True)
        self.assertPergunta(LEASE, self.ambiente(caminho, sha=""), "force push", invalido=True)
        self.assertPergunta(LEASE, self.ambiente(caminho, sha="0" * 64), invalido=True)
        self.assertPergunta(LEASE, self.ambiente(caminho, sha="não é hash"), invalido=True)

    def test_plano_mudado_depois_do_hash_e_invalido(self):
        # E9: o Claude da entrega escreve na pasta do plano, mas não no ambiente.
        caminho = self.gravar(plano(force_push()))
        env = self.ambiente(caminho)
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump(plano(force_push(), force_push("feat/y-03", OUTRO_DE)), arquivo)
        self.assertPergunta(LEASE, env, invalido=True)
        self.assertPergunta(
            f"git push --force-with-lease=feat/y-03:{OUTRO_DE} origin feat/y-03", env, invalido=True
        )

    def test_lease_do_plano_com_o_hash_certo_libera(self):
        env = self.com_plano(force_push(), force_push("feat/y-03", OUTRO_DE))
        self.assertLibera(LEASE, env)
        self.assertLibera(
            f"git push -u --force-with-lease=feat/x-02:{DE} origin feat/x-02:feat/x-02", env
        )
        self.assertLibera(f"git push --force-with-lease=feat/x-02:{DE} origin HEAD:feat/x-02", env)
        self.assertLibera(
            f"git push --force-with-lease=feat/x-02:{DE} origin HEAD:refs/heads/feat/x-02", env
        )
        self.assertLibera(
            f"git push --force-with-lease='feat/x-02:{DE}' origin feat/x-02:feat/x-02", env
        )
        self.assertLibera(
            f"git push --force-with-lease=feat/y-03:{OUTRO_DE} origin feat/y-03:feat/y-03",
            env,
            "feat/y-03",
        )
        resultado = self.decisao(
            f"git push --force-with-lease=feat/x-02:{DE} --force-with-lease=feat/y-03:{OUTRO_DE}"
            " origin feat/x-02:feat/x-02 feat/y-03:feat/y-03",
            env,
        )
        self.assertEqual(resultado["permissionDecision"], "allow")
        self.assertEqual(
            resultado["permissionDecisionReason"],
            "fluxo: force push de `feat/x-02` aprovado no plano; "
            "force push de `feat/y-03` aprovado no plano.",
        )

    def test_razao_do_allow_nao_traz_o_conteudo_do_plano(self):
        razao = self.decisao(LEASE, self.com_plano(force_push()))["permissionDecisionReason"]
        for trecho in (DE, SOBRE, PAI, "Rebase", "kauan/projeto"):
            self.assertNotIn(trecho, razao)

    def test_force_sem_lease_com_valor_pergunta(self):
        env = self.com_plano(force_push())
        for comando in (
            "git push --force origin feat/x-02:feat/x-02",
            "git push -f origin feat/x-02:feat/x-02",
            "git push origin +feat/x-02:feat/x-02",
            "git push --force-with-lease origin feat/x-02:feat/x-02",
            "git push --force-with-lease=feat/x-02 origin feat/x-02:feat/x-02",
            "git push --force-with-lease=feat/x-02: origin feat/x-02:feat/x-02",
            f"git push --force-with-lease=feat/x-02:{DE} --force origin feat/x-02:feat/x-02",
            f"git push --force-with-lease=feat/x-02:{DE} -f origin feat/x-02:feat/x-02",
            f"git push --force-with-lease=feat/x-02:{DE} origin +feat/x-02:feat/x-02",
            f"git push --force-with-lease=feat/x-02:{DE} --force-if-includes origin feat/x-02:feat/x-02",
        ):
            with self.subTest(comando=comando):
                self.assertPergunta(comando, env, "force push")

    def test_push_fora_do_plano_pergunta(self):
        env = self.com_plano(force_push(), force_push("dev"))
        for comando, trecho in (
            # lease com outro `de`
            (f"git push --force-with-lease=feat/x-02:{OUTRO_DE} origin feat/x-02:feat/x-02", "force push"),
            (f"git push --force-with-lease=feat/x-02:{DE.upper()} origin feat/x-02:feat/x-02", "force push"),
            # branch fora do plano, ou lease de uma branch e destino em outra
            (f"git push --force-with-lease=feat/z-09:{DE} origin feat/z-09:feat/z-09", "force push"),
            (f"git push --force-with-lease=feat/x-02:{DE} origin feat/z-09:feat/z-09", "force push"),
            (f"git push --force-with-lease=feat/x-02:{DE} origin feat/x-02:feat/x-02 feat/z-09:feat/z-09", ""),
            (
                f"git push --force-with-lease=feat/x-02:{DE} --force-with-lease=feat/x-02:{OUTRO_DE}"
                " origin feat/x-02:feat/x-02",
                "",
            ),
            # branch protegida listada no plano por engano
            (f"git push --force-with-lease=dev:{DE} origin dev", "branch protegida `dev`"),
            # --all, --mirror, --prune e --delete no mesmo comando
            (f"git push --all --force-with-lease=feat/x-02:{DE} origin feat/x-02:feat/x-02", "--all"),
            (f"git push --mirror --force-with-lease=feat/x-02:{DE} origin", "--mirror"),
            (f"git push --prune --force-with-lease=feat/x-02:{DE} origin feat/x-02:feat/x-02", "--prune"),
            (f"git push --delete --force-with-lease=feat/x-02:{DE} origin feat/x-02:feat/x-02", "force push"),
            (f"git push -d --force-with-lease=feat/x-02:{DE} origin feat/x-02:feat/x-02", "force push"),
            (f"git push --force-with-lease=feat/x-02:{DE} origin :feat/x-02", "force push"),
            # destino começando com `-`, sem refspec, remoto que não é um nome
            (f"git push --force-with-lease=-x:{DE} origin HEAD:-x", "force push"),
            (f"git push --force-with-lease=feat/x-02:{DE}", "force push"),
            (f"git push --force-with-lease=feat/x-02:{DE} origin", "force push"),
            (f"git push --force-with-lease=feat/x-02:{DE} ../outro feat/x-02:feat/x-02", "force push"),
            (f"git push --force-with-lease=feat/x-02:{DE} -o ci.skip origin feat/x-02:feat/x-02", ""),
            (f"git push --force-with-lease=feat/x-02:{DE} --repo=origin feat/x-02:feat/x-02", ""),
            # mais de um comando, prefixos e o que o shell interpreta
            (f"{LEASE} && git push origin dev", "`dev`"),
            (f"{LEASE} && {LEASE}", "force push"),
            (f"git fetch && {LEASE}", "force push"),
            (f"{LEASE}; rm -rf build", "force push"),
            (f"cd {self.repo} && {LEASE}", "force push"),
            (f"git -C {self.repo} push --force-with-lease=feat/x-02:{DE} origin feat/x-02:feat/x-02", ""),
            (f"env GIT_SSH_COMMAND=x {LEASE}", "force push"),
            (f"rtk {LEASE}", "force push"),
            (f"bash -c '{LEASE}'", "force push"),
            (f"{LEASE} > /tmp/saida", "force push"),
            (f"{LEASE} 2>&1", "force push"),
            (f"git push --force-with-lease=feat/x-02:{DE} origin feat/x-02:$(echo feat/x-02)", ""),
            (f"git push --force-with-lease=feat/x-02:{DE} origin feat/x-02:feat/x-0?", "force push"),
            (f"{LEASE} # comentário", "force push"),
            (f"{LEASE}\ngit push origin main", "`main`"),
        ):
            with self.subTest(comando=comando):
                self.assertPergunta(comando, env, trecho)

    def test_destino_que_nao_e_explicito_pergunta(self):
        # Sem `<origem>:<branch>`, o destino depende do config ou da branch atual.
        env = self.com_plano(force_push())
        lease = f"git push --force-with-lease=feat/x-02:{DE} origin"
        for refspec in (
            "feat/x-02",
            "HEAD",
            "feat/x-02:HEAD",
            "feat/x-02:@",
            "feat/x-02:refs/tags/feat/x-02",
            "feat/x-02:refs/remotes/origin/feat/x-02",
            "feat/x-02:refs/heads/refs/heads/feat/x-02",
            "feat/x-02:feat/x-02 feat/x-02",
        ):
            with self.subTest(refspec=refspec):
                self.assertPergunta(f"{lease} {refspec}", env, "force push")

    def test_remoto_que_nao_e_origin_pergunta(self):
        env = self.com_plano(force_push())
        refspec = f"--force-with-lease=feat/x-02:{DE}"
        for remoto in ("tmp", "Origin", os.path.join(self.tmp.name, "remoto.git"), "outro"):
            with self.subTest(remoto=remoto):
                self.assertPergunta(
                    f"git push {refspec} {remoto} feat/x-02:feat/x-02", env, "force push"
                )
        self.assertLibera(LEASE, env)
        # Outro remoto configurado está fora da lista do config: nem o origin libera.
        sh(self.repo, "git", "remote", "add", "tmp", os.path.join(self.tmp.name, "remoto.git"))
        self.addCleanup(sh, self.repo, "git", "remote", "remove", "tmp")
        self.assertPergunta(f"git push {refspec} tmp feat/x-02:feat/x-02", env, "force push")
        self.assertPergunta(LEASE, env, "force push")

    def test_config_que_desvia_o_push_pergunta(self):
        env = self.com_plano(force_push())
        alvo = os.path.join(self.tmp.name, "outro.git")
        casos = (
            # o caso da revisão: o refspec padrão do origin manda para a main
            ("remote.origin.push", "refs/heads/feat/x-02:refs/heads/main"),
            ("remote.outro.push", "refs/heads/feat/x-02:refs/heads/main"),
            ("remote.origin.pushurl", alvo),
            (f"url.{alvo}.insteadOf", os.path.join(self.tmp.name, "remoto.git")),
            (f"url.{alvo}.pushInsteadOf", os.path.join(self.tmp.name, "remoto.git")),
        )
        for chave, valor in casos:
            with self.subTest(chave=chave):
                self.git_config(chave, valor)
                self.assertPergunta(LEASE, env, "force push")
                self.assertPergunta(
                    f"git push --force-with-lease=feat/x-02:{DE} origin feat/x-02", env
                )
                self.doCleanups()  # tira a chave: sem ela, o mesmo push passa
                self.assertLibera(LEASE, env)

    def test_config_global_que_desvia_o_push_pergunta(self):
        env = self.com_plano(force_push())
        global_ = os.path.join(self.tmp.name, ".gitconfig")
        with open(global_, "w", encoding="utf-8") as arquivo:
            arquivo.write(f'[url "{self.tmp.name}/outro.git"]\n\tinsteadOf = origem:\n')
        self.addCleanup(os.remove, global_)
        self.assertPergunta(LEASE, env, "force push")

    def test_config_no_ambiente_pergunta(self):
        env = self.com_plano(force_push())
        for extra in (
            {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "remote.origin.pushurl",
             "GIT_CONFIG_VALUE_0": "/tmp/outro.git"},
            {"GIT_CONFIG_COUNT": "0"},
            {"GIT_CONFIG_KEY_0": "remote.origin.pushurl"},
            {"GIT_CONFIG_PARAMETERS": "'remote.origin.pushurl'='/tmp/outro.git'"},
            {"GIT_CONFIG": os.path.join(self.tmp.name, "config")},
        ):
            with self.subTest(extra=extra):
                self.assertPergunta(LEASE, {**env, **extra}, "force push")
        self.assertPergunta(
            f"git -c remote.origin.pushurl=/tmp/x push --force-with-lease=feat/x-02:{DE}"
            " origin feat/x-02:feat/x-02",
            env,
            "force push",
        )

    def test_erro_ao_ler_o_config_pergunta(self):
        env = self.com_plano(force_push())
        bin_ = os.path.join(self.tmp.name, "bin-git")
        os.makedirs(bin_, exist_ok=True)
        with open(os.path.join(bin_, "git"), "w") as arquivo:
            arquivo.write(GIT_FALSO)
        os.chmod(os.path.join(bin_, "git"), 0o755)
        env = dict(env, GIT_REAL=shutil.which("git"), PATH=bin_ + os.pathsep + env["PATH"])
        lista = f"remote.origin.url\n{URL_DO_PLANO}%0"
        for saida, texto, erro in (
            ("2", "", ""),
            ("128", "", ""),
            ("1", lista, ""),
            ("0", "", ""),
            ("0", "x", ""),
            ("0", lista[:-2], ""),
            ("0", lista, "aviso"),
        ):
            with self.subTest(saida=saida, texto=texto, erro=erro):
                self.assertPergunta(
                    LEASE,
                    dict(env, GIT_FALSO_SAIDA=saida, GIT_FALSO_TEXTO=texto, GIT_FALSO_ERRO=erro),
                    "force push",
                )
        self.assertLibera(LEASE, dict(env, GIT_FALSO_SAIDA="0", GIT_FALSO_TEXTO=lista))
        self.assertLibera(LEASE, env)  # sem GIT_FALSO_SAIDA, o git de verdade

    def trocar_url(self, *urls):
        """Troca as `remote.origin.url` até o fim do teste."""
        sh(self.repo, "git", "config", "--unset-all", "remote.origin.url")
        for url in urls:
            sh(self.repo, "git", "config", "--add", "remote.origin.url", url)
        self.addCleanup(sh, self.repo, "git", "remote", "set-url", "origin", URL_DO_PLANO)
        self.addCleanup(sh, self.repo, "git", "config", "--unset-all", "remote.origin.url")

    def test_origin_em_formato_aceito_libera(self):
        env = self.com_plano(force_push())
        for url in (
            "https://github.com/kauan/projeto",
            "https://github.com/kauan/projeto.git",
            "https://github.com/Kauan/Projeto.git",
        ):
            with self.subTest(url=url):
                self.trocar_url(url)
                self.assertLibera(LEASE, env)
                self.doCleanups()

    def test_origin_de_outro_repositorio_pergunta(self):
        # O nome `origin` não basta: a URL tem de ser a do `repositorio` do plano.
        env = self.com_plano(force_push())
        for urls in (
            ("https://github.com/outro/projeto.git",),
            ("https://github.com/kauan/projeto-2.git",),
            ("https://github.com/kauan/projeto.git.git",),
            ("https://github.com/kauan/projeto/",),
            ("https://gitlab.com/kauan/projeto.git",),
            ("https://github.com.evil.com/kauan/projeto.git",),
            ("http://github.com/kauan/projeto.git",),
            ("https://x@github.com/kauan/projeto.git",),
            ("https://x:senha@github.com/kauan/projeto.git",),
            # ssh depende do `~/.ssh/config` (ProxyCommand, HostName), que o hook não vê
            ("ssh://git@github.com/kauan/projeto.git",),
            ("ssh://git@github.com/kauan/projeto",),
            ("git@github.com:kauan/projeto.git",),
            ("git@github.com:kauan/projeto",),
            ("ssh://outro@github.com/kauan/projeto.git",),
            ("https://github.com/kauan/projeto.git ",),
            (os.path.join(self.tmp.name, "outro.git"),),
            ("ext::sh -c touch% /tmp/fluxo-ext",),
            # duas URLs: o git envia para as duas
            (URL_DO_PLANO, "https://github.com/outro/projeto.git"),
            (URL_DO_PLANO, URL_DO_PLANO),
        ):
            with self.subTest(urls=urls):
                self.trocar_url(*urls)
                self.assertPergunta(LEASE, env, "force push")
                self.doCleanups()
        self.assertLibera(LEASE, env)

    def test_origin_removido_ou_trocado_pergunta(self):
        env = self.com_plano(force_push())
        sh(self.repo, "git", "remote", "remove", "origin")
        self.addCleanup(sh, self.repo, "git", "remote", "add", "origin", URL_DO_PLANO)
        self.assertPergunta(LEASE, env, "force push")
        sh(self.repo, "git", "remote", "add", "origin", "https://github.com/outro/projeto.git")
        self.addCleanup(sh, self.repo, "git", "remote", "remove", "origin")
        self.assertPergunta(LEASE, env, "force push")
        self.doCleanups()
        self.assertLibera(LEASE, env)

    def test_config_fora_da_lista_pergunta(self):
        # Lista do que é permitido: qualquer chave fora dela, ou com valor fora da
        # regra dela, pergunta. (Valor que o git mesmo recusa, como `core.bare=true`
        # ou `push.default=x`, quebra todo comando git, o hook inclusive.)
        env = self.com_plano(force_push())
        casos = (
            # http.*: desvia um origin https para outro servidor, com o token
            ("http.curloptResolve", "github.com:443:127.0.0.1"),
            ("http.https://github.com.curloptResolve", "github.com:443:127.0.0.1"),
            ("http.sslVerify", "false"),
            ("http.https://github.com.sslVerify", "false"),
            ("http.sslCAInfo", "/tmp/ca.pem"),
            ("http.https://github.com.sslCAPath", "/tmp/cas"),
            ("http.proxy", "http://127.0.0.1:8080"),
            ("http.https://github.com.proxy", "http://127.0.0.1:8080"),
            ("http.extraHeader", "X-Evil: 1"),
            ("http.https://github.com.extraHeader", "X-Evil: 1"),
            # credential helper sem `!` roda `git-credential-<nome>` do PATH
            ("credential.helper", "qualquer"),
            ("credential.helper", "cache"),
            ("credential.helper", "store"),
            ("credential.helper", "osxkeychain"),
            ("credential.helper", "!touch /tmp/fluxo-x"),
            ("credential.https://github.com.helper", "!sh -c x"),
            ("credential.helper", "!gh auth git-credential; touch /tmp/fluxo-x"),
            ("credential.helper", "!/tmp/gh auth git-credential x"),
            # gh fora dos caminhos de instalação: diretório que o agente escreve
            ("credential.helper", "!/tmp/gh auth git-credential"),
            ("credential.helper", "!/usr/bin/../../tmp/gh auth git-credential"),
            ("credential.helper", "!/home/x/.local/bin/gh auth git-credential"),
            ("credential.https://github.com.helper", "!/tmp/x/gh auth git-credential"),
            ("credential.helper", "!/usr/bin//gh auth git-credential"),
            ("credential.helper", "!/usr/bin/./gh auth git-credential"),
            ("credential.helper", "/tmp/programa"),
            ("credential.helper", "/usr/local/bin/git-credential-entregador x"),
            ("credential.helper", "/usr/local/bin/../../tmp/git-credential-entregador"),
            ("credential.helper", "/tmp/git-credential-entregador"),
            ("credential.helper", "!/usr/local/bin/git-credential-entregador; touch /tmp/fluxo-x"),
            ("credential.useHttpPath", "x"),
            ("credential.https://evil.com.helper", "!gh auth git-credential"),
            ("credential.username", "x"),
            # assinatura do push roda gpg.program
            ("push.gpgSign", "if-asked"),
            ("push.gpgSign", "true"),
            ("gpg.program", "/tmp/programa"),
            ("gpg.format", "ssh"),
            # desvio, programa no push ou o que vai nele
            ("remote.origin.push", "refs/heads/feat/x-02:refs/heads/main"),
            ("remote.origin.pushurl", "https://github.com/outro/projeto.git"),
            ("remote.origin.receivepack", "touch /tmp/fluxo-x; git-receive-pack"),
            ("remote.origin.uploadpack", "x"),
            ("remote.origin.vcs", "x"),
            ("remote.origin.proxy", "http://proxy"),
            ("remote.origin.mirror", "true"),
            ("remote.origin.fetch", "+refs/heads/*:refs/heads/*"),
            ("remote.outro.url", "https://github.com/outro/projeto.git"),
            ("url.x.insteadOf", "https://github.com/"),
            ("url.x.pushInsteadOf", "https://github.com/"),
            ("include.path", os.path.join(self.tmp.name, "nao-existe")),
            ("includeIf.gitdir:/.path", os.path.join(self.tmp.name, "nao-existe")),
            ("core.sshCommand", "ssh -o ProxyCommand=x"),
            ("core.gitProxy", "x"),
            ("core.hooksPath", os.path.join(self.tmp.name, "hooks")),
            ("core.askPass", "x"),
            ("core.fsmonitor", "x"),
            ("ssh.variant", "simple"),
            ("submodule.x.url", "https://github.com/kauan/x"),
            ("submodule.recurse", "true"),
            ("protocol.allow", "always"),
            ("protocol.ext.allow", "always"),
            ("push.followTags", "true"),
            ("push.recurseSubmodules", "no"),
            ("alias.push", "!touch /tmp/fluxo-x"),
            ("alias.st", "status"),
            ("maintenance.auto", "true"),
            ("branch.feat/x-02.remote", "outro"),
            ("branch.feat/x-02.merge", "refs/tags/x"),
            ("branch.feat/x-02.pushRemote", "outro"),
            ("gc.auto", "1; x"),
            ("foo.bar", "x"),
        )
        for chave, valor in casos:
            with self.subTest(chave=chave, valor=valor):
                self.git_config(chave, valor)
                self.assertPergunta(LEASE, env, "force push")
                self.doCleanups()
        self.assertLibera(LEASE, env)

    def test_config_da_lista_libera(self):
        env = self.com_plano(force_push())
        for chave, valor in (
            ("credential.helper", "!gh auth git-credential"),
            ("credential.helper", ""),
            ("credential.https://github.com.helper", "!/usr/bin/gh auth git-credential"),
            ("credential.helper", "!/usr/local/bin/gh auth git-credential"),
            ("credential.helper", "!/opt/homebrew/bin/gh auth git-credential"),
            ("credential.helper", "!/home/linuxbrew/.linuxbrew/bin/gh auth git-credential"),
            ("credential.https://gist.github.com.helper", "!gh auth git-credential"),
            ("credential.helper", "/usr/local/bin/git-credential-entregador"),
            ("credential.useHttpPath", "true"),
            ("branch.feat/x-02.remote", "origin"),
            ("branch.feat/x-02.merge", "refs/heads/feat/x-02"),
            ("branch.feat/x-02.rebase", "true"),
            ("remote.origin.fetch", "+refs/heads/feat/x-02:refs/remotes/origin/feat/x-02"),
            ("core.bare", "false"),
            ("core.ignorecase", "true"),
            ("core.autocrlf", "input"),
            ("core.eol", "lf"),
            ("core.safecrlf", "warn"),
            ("safe.directory", "*"),
            ("init.defaultBranch", "main"),
            ("pull.rebase", "merges"),
            ("pull.ff", "only"),
            ("push.default", "current"),
            ("push.autoSetupRemote", "true"),
            ("fetch.prune", "true"),
            ("rebase.autoSquash", "true"),
            ("advice.skippedCherryPicks", "false"),
            ("color.ui", "always"),
            ("color.branch", "auto"),
            ("color.status.added", "green bold"),
            ("gc.auto", "0"),
            ("user.name", "t"),
        ):
            with self.subTest(chave=chave, valor=valor):
                self.git_config(chave, valor)
                self.assertLibera(LEASE, env)
                self.doCleanups()

    def test_clone_limpo_com_gh_setup_git_libera(self):
        # A máquina do `entregador`: clone do zero e o global do `gh auth setup-git`.
        raiz = tempfile.mkdtemp(dir=self.tmp.name)
        env = dict(self.com_plano(force_push()), HOME=raiz, XDG_CONFIG_HOME=raiz)
        with open(os.path.join(raiz, ".gitconfig"), "w", encoding="utf-8") as arquivo:
            arquivo.write(GLOBAL_TIPICO)
        remoto = os.path.join(raiz, "remoto.git")
        subprocess.run(["git", "init", "-q", "--bare", remoto], check=True, env=env)
        subprocess.run(
            ["git", "push", "-q", remoto, "HEAD:refs/heads/feat/x-02"],
            cwd=self.repo, check=True, capture_output=True, env=env,
        )
        clone = os.path.join(raiz, "clone")
        subprocess.run(
            ["git", "clone", "-q", "-b", "feat/x-02", remoto, clone],
            check=True, capture_output=True, env=env,
        )
        subprocess.run(["git", "remote", "set-url", "origin", URL_DO_PLANO], cwd=clone,
                       check=True, env=env)
        os.makedirs(os.path.join(clone, ".claude"))
        with open(os.path.join(clone, ".claude", "fluxo.yml"), "w") as arquivo:
            arquivo.write(FLUXO_YML)
        resultado = rodar_hook(LEASE, clone, env)
        self.assertEqual(resultado["permissionDecision"], "allow", resultado)
        # Uma chave a mais no global (o filtro do git-lfs, por exemplo) pergunta.
        with open(os.path.join(raiz, ".gitconfig"), "a", encoding="utf-8") as arquivo:
            arquivo.write('[filter "lfs"]\n\tprocess = git-lfs filter-process\n')
        self.assertEqual(rodar_hook(LEASE, clone, env)["permissionDecision"], "ask")

    def test_hook_executavel_no_repositorio_pergunta(self):
        env = self.com_plano(force_push())
        os.makedirs(self.hooks, exist_ok=True)
        for nome in ("pre-push", "reference-transaction", "post-update", "qualquer"):
            with self.subTest(nome=nome):
                caminho = os.path.join(self.hooks, nome)
                with open(caminho, "w") as arquivo:
                    arquivo.write("#!/bin/sh\ntouch /tmp/fluxo-x\n")
                self.addCleanup(os.remove, caminho)
                os.chmod(caminho, 0o755)
                self.assertPergunta(LEASE, env, "force push")
                os.chmod(caminho, 0o644)  # não executável: o git não roda
                self.assertLibera(LEASE, env)
                self.doCleanups()
        amostra = os.path.join(self.hooks, "pre-push.sample")
        with open(amostra, "w") as arquivo:
            arquivo.write("#!/bin/sh\n")
        self.addCleanup(os.remove, amostra)
        os.chmod(amostra, 0o755)
        self.assertLibera(LEASE, env)
        # core.hooksPath com um pre-push: a chave já basta para perguntar.
        outro = os.path.join(self.tmp.name, "hooks-de-fora")
        os.makedirs(outro, exist_ok=True)
        with open(os.path.join(outro, "pre-push"), "w") as arquivo:
            arquivo.write("#!/bin/sh\n")
        os.chmod(os.path.join(outro, "pre-push"), 0o755)
        self.git_config("core.hooksPath", outro)
        self.assertPergunta(LEASE, env, "force push")

    def test_ambiente_que_roda_programa_no_push_pergunta(self):
        env = self.com_plano(force_push())
        for nome in AMBIENTE_PROIBIDO + AMBIENTE_DE_TLS + ("GIT_SSL_VERSION",):
            with self.subTest(nome=nome):
                # Valores que apontam para o próprio repositório: o hook acha o
                # fluxo.yml e só a variável impede a liberação.
                valor = {
                    "GIT_DIR": os.path.join(self.repo, ".git"),
                    "GIT_COMMON_DIR": os.path.join(self.repo, ".git"),
                    "GIT_WORK_TREE": self.repo,
                }.get(nome, "x")
                self.assertPergunta(LEASE, {**env, nome: valor}, "force push")
        self.assertLibera(LEASE, {**env, "GIT_TEMPLATE_DIR": "x"})
        # Proxy https: o TLS até o GitHub continua verificado.
        self.assertLibera(LEASE, {**env, "HTTPS_PROXY": "http://127.0.0.1:8080"})
        self.assertLibera(LEASE, {**env, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"})

    def test_base_e_producao_do_plano_sao_protegidas(self):
        # O fluxo.yml pode ser editado na entrega; o estado do plano está no hash.
        for estado in ({"base": "feat/x-02"}, {"producao": "feat/x-02"}):
            with self.subTest(estado=estado):
                env = self.ambiente(self.gravar(plano(force_push(), **estado)))
                self.assertPergunta(LEASE, env, "force push")

    def test_plano_py_carregado_sem_ler_nem_gravar_pycache(self):
        # Cópia do plugin: o hook acha o plano.py pelo caminho a partir da pasta dele.
        plugin = os.path.join(self.tmp.name, "plugin")
        os.makedirs(os.path.join(plugin, "hooks"))
        os.makedirs(os.path.join(plugin, "skills", "entregar"))
        self.addCleanup(shutil.rmtree, plugin)
        hook = shutil.copy(HOOK, os.path.join(plugin, "hooks"))
        plano_py = shutil.copy(
            os.path.join(os.path.dirname(HOOK), "..", "skills", "entregar", "plano.py"),
            os.path.join(plugin, "skills", "entregar"),
        )
        cache = os.path.dirname(importlib.util.cache_from_source(plano_py))
        self.assertEqual(rodar_hook(LEASE, self.repo, self.com_plano(force_push()), hook)
                         ["permissionDecision"], "allow")
        self.assertFalse(os.path.exists(cache), "o hook gravou o __pycache__")
        # Um .pyc plantado que aceita qualquer plano não é lido.
        falso = os.path.join(self.tmp.name, "plano_falso.py")
        with open(falso, "w", encoding="utf-8") as arquivo:
            arquivo.write(
                "class PlanoInvalido(Exception):\n    pass\n\n"
                "def validar_plano(dados):\n    return []\n"
            )
        py_compile.compile(
            falso,
            cfile=importlib.util.cache_from_source(plano_py),
            invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH,
            doraise=True,
        )
        plantados = sorted(os.listdir(cache))
        env = self.ambiente(self.gravar(dict(plano(force_push()), versao=2)))
        resultado = rodar_hook(LEASE, self.repo, env, hook)
        self.assertEqual(resultado["permissionDecision"], "ask")
        self.assertIn("plano aprovado inválido", resultado["permissionDecisionReason"])
        self.assertEqual(sorted(os.listdir(cache)), plantados)

    def test_plano_que_nao_existe_ou_nao_valida_e_invalido(self):
        sem_arquivo = os.path.join(self.tmp.name, "nao-existe.json")
        self.assertPergunta(
            LEASE, self.ambiente(sem_arquivo, sha="0" * 64), "force push", invalido=True
        )
        self.assertPergunta(LEASE, self.ambiente(self.tmp.name, sha="0" * 64), invalido=True)
        recusados = [
            "{não é json",
            json.dumps(dict(plano(force_push()), versao=2)),
            json.dumps(plano(force_push(de="abc123"))),
            json.dumps(plano(dict(force_push(), extra=1))),
            json.dumps(plano(force_push("-x"))),
            json.dumps({k: v for k, v in plano(force_push()).items() if k != "estado"}),
            "",
        ]
        for conteudo in recusados:
            with self.subTest(conteudo=conteudo[:40]):
                env = self.ambiente(self.gravar(conteudo))
                self.assertPergunta(LEASE, env, "force push", invalido=True)

    def test_motivo_de_plano_invalido_so_com_force_push(self):
        # Outro motivo no comando: a decisão é a de hoje, sem ler o plano.
        env = self.ambiente(os.path.join(self.tmp.name, "nao-existe.json"), sha="0" * 64)
        self.assertPergunta("git push origin dev", env, "`dev`")
        self.assertPergunta(f"git push --force-with-lease=dev:{DE} origin dev", env, "`dev`")
        self.assertIsNone(rodar_hook("git push origin feat/x-02", self.repo, env))

    def test_commit_com_coautoria_continua_negado(self):
        env = self.com_plano(force_push())
        for comando in (
            "git commit -m 'x\n\nCo-Authored-By: Claude <noreply@anthropic.com>'",
            f"git commit -m 'x\n\nCo-Authored-By: A <a@b>' && {LEASE}",
        ):
            with self.subTest(comando=comando):
                resultado = self.decisao(comando, env)
                self.assertEqual(resultado["permissionDecision"], "deny")
                self.assertIn("Co-Authored-By", resultado["permissionDecisionReason"])

    def test_fora_do_fluxo_o_plano_nao_libera(self):
        fora = os.path.join(self.tmp.name, "fora")
        sh(self.tmp.name, "git", "init", "-q", "-b", "feat/x-02", fora)
        self.assertIsNone(rodar_hook(LEASE, fora, self.com_plano(force_push())))


if __name__ == "__main__":
    unittest.main()
