---
id: ci-03
tipo: feat
depende_de: [ci-02]
estimativa_h: 4
status: aprovada
jira: DEV-4
toca: [.github/workflows/convencoes.yml, scripts/checar.py, testes/test_checar.py, README.md, .claude/CLAUDE.md]
---

# Spec 03 — Bump de versão, títulos e coautoria conferidos no PR

Um PR que muda o plugin sem subir a versão, com commit fora do formato ou com
coautoria fica vermelho. Usa o `scripts/checar.py` e o padrão de testes da spec 02.

## O problema

A instalação pelo `/plugin` é uma cópia: sem subir o `version` de
`plugins/fluxo/.claude-plugin/plugin.json`, quem instalou não recebe a mudança. A
regra está só no `.claude/CLAUDE.md:30`. O hook `guarda-git.py` barra coautoria
apenas nos commits feitos pelo Claude Code; um commit pelo terminal ou pela web
passa.

## Objetivo

Um workflow `convencoes.yml` que roda nos PRs e confere a versão, a linha
`Bump X -> Y.`, os títulos e a ausência de coautoria, olhando só os commits do PR
(X8).

## Desenho

Subcomandos novos no `checar.py`, todos com `--base <ref>` (padrão `origin/main`) e
lendo o git por `subprocess`:

- `versao`: se `git diff --name-only <base>...HEAD` tem algo em `plugins/fluxo/`, o
  `version` do `plugin.json` no `HEAD` tem que ser maior que o da base, comparando
  `X.Y.Z` como números. O commit do PR que muda o `version` tem no corpo
  `Bump <da base> -> <do HEAD>.`, com os números certos. Mais de um commit mudando a
  versão: vale a linha do último, com a versão da base à esquerda.
- `commits`: cada commit de `git log --no-merges <base>..HEAD` tem título no formato
  `<tipo>(<escopo>)?: <descrição>( \[<CHAVE>\])?`, com `tipo` em
  `feat|fix|docs|chore|refactor|test|ci|perf`. `wip` é aceito com aviso (o
  `/fluxo:implementar` faz um `wip:` quando para). Nenhum commit tem
  `Co-Authored-By:` nem "Generated with Claude Code".
- `titulo <texto>`: o mesmo formato para o título do PR, e a mesma proibição para o
  corpo, lido de `--corpo-arquivo`.

`.github/workflows/convencoes.yml`:

- Gatilho `pull_request` (tipos `opened`, `synchronize`, `reopened`, `edited`, para
  reagir ao título editado), checkout com `fetch-depth: 0`.
- O título e o corpo do PR chegam ao script por variáveis de ambiente
  (`env: TITULO: ${{ github.event.pull_request.title }}`) e por arquivo, nunca
  interpolados no `run:`, para não haver injeção de shell.
- Um job `convencoes`; o nome é estável, para a proteção da `main`.

`versao` e `commits` entram nos Comandos do `.claude/CLAUDE.md` e do `README.md`,
para rodar antes do push, mas ficam fora da `verificacao` do `.claude/fluxo.yml`,
porque dependem da base do PR.

## Pontos de partida

- `.claude/CLAUDE.md:219`: as convenções de commit e a proibição de coautoria.
- `plugins/fluxo/skills/implementar/SKILL.md:385`: o formato `<tipo>: <o que muda>
  [<REF>]` que o `implementar` usa e que tem que passar.
- `plugins/fluxo/hooks/guarda-git.py`: a regex de coautoria que o hook já usa; o
  script segue a mesma.
- `plugins/fluxo/.claude-plugin/plugin.json:3`: o `version`.

## Fora de escopo

- Conferir se o tamanho do bump bate com o tipo do commit (feat → minor): o
  histórico não segue isso (`0.12.0 -> 0.12.1` num `feat`).
- Commits antigos, fora do PR (X8).

## Critérios de aceite

- [x] PR que muda `plugins/fluxo/skills/specs/SKILL.md` sem mudar o `version`:
      `checar.py versao` sai com 1 (teste com repositório git temporário).
      (`Versao.test_muda_o_plugin_sem_subir_a_versao_falha`)
- [x] Com o `version` maior e `Bump 0.12.2 -> 0.13.0.` no corpo, sai com 0; com
      `Bump 0.12.1 -> 0.13.0.` (versão da base errada), sai com 1.
      (`Versao.test_versao_maior_com_bump_certo_passa`,
      `Versao.test_bump_com_a_versao_da_base_errada_falha`)
- [x] PR que só muda `testes/` ou `docs/` não exige bump.
      (`Versao.test_so_testes_e_docs_nao_exigem_bump`)
- [x] `checar.py commits` aceita `feat(fluxo): x`, `fix: x [PES-12]` e
      `feat: x [ci-03]`, avisa em `wip: x` e recusa `move CLAUDE.md` e um corpo com
      `Co-Authored-By: A <a@a>`. (`Commits.test_formatos_validos_passam`,
      `Commits.test_wip_passa_com_aviso`, `Commits.test_titulo_fora_do_formato_falha`,
      `Commits.test_coautoria_no_corpo_falha`)
- [x] `checar.py titulo` aplica o mesmo formato ao título do PR e recusa
      "Generated with Claude Code" no corpo. (`Titulo.test_mesmo_formato_dos_commits`,
      `Titulo.test_generated_with_claude_code_no_corpo_falha`)
- [x] O `convencoes.yml` não interpola título nem corpo do PR no `run:`.
      (`Workflow.test_titulo_e_corpo_nao_vao_no_run`)
- [x] O `README.md` descreve os checks e os acrescenta ao comando da proteção da
      `main`. (conferido no README pelo implementador)
