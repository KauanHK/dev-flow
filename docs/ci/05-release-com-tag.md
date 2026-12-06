---
id: ci-05
tipo: feat
depende_de: [ci-02]
estimativa_h: 4
status: aprovada
jira: DEV-6
toca: [.github/workflows/release.yml, README.md]
---

# Spec 05 — Tag e GitHub Release a cada versão nova na `main`

Cada versão do plugin que chega à `main` vira uma tag `fluxo--vX.Y.Z` e uma
release com as notas dos commits. Depende da spec 02 só para ter os checks que o
merge do PR exige.

## O problema

Não há tags nem releases (`git tag -l` e `gh release list` vazios). Para saber o
que entrou numa versão, é preciso caçar o `Bump` no `git log`, e não dá para fixar
uma instalação numa versão.

## Objetivo

Um `release.yml` que, a cada push na `main` com versão nova no `plugin.json`, cria a
tag e a release, e que não faz nada quando a versão já tem tag.

## Desenho

- Gatilho: `push` na `main` com `paths: [plugins/fluxo/.claude-plugin/plugin.json]`,
  mais `workflow_dispatch` para rodar à mão.
- Lê o `version` do `plugin.json`. Se a tag `fluxo--v<version>` já existe
  (`git ls-remote --tags`), termina com sucesso sem fazer nada: o workflow é
  idempotente.
- Instala o CLI como no `ci.yml` (X7) e roda `claude plugin tag plugins/fluxo
  --push -m "fluxo %s"`, que confere que o `plugin.json` e a entrada do marketplace
  concordam antes de criar a tag. A identidade git do passo é a do
  `github-actions[bot]`.
- Notas: os corpos dos commits sem merge desde a tag anterior (`git describe
  --tags --match 'fluxo--v*' --abbrev=0 HEAD^`), cada um sob o título dele. Sem tag
  anterior (a primeira rodada), as notas dizem "Primeira versão com release" e
  linkam o histórico; não se criam tags retroativas.
- `gh release create fluxo--v<version> --title "fluxo v<version>"
  --notes-file <arquivo>`, com `GH_TOKEN: ${{ github.token }}`.
- `permissions: contents: read` no topo e `contents: write` só no job `release`
  (X3). `concurrency: release` sem cancelar, para dois merges seguidos não
  disputarem a tag.

## Pontos de partida

- `plugins/fluxo/.claude-plugin/plugin.json:3`: o `version` lido.
- `.claude-plugin/marketplace.json`: a entrada que o `claude plugin tag` confere.
- `claude plugin tag --help`: `--push`, `--dry-run`, `-m` com `%s`.

## Fora de escopo

- Publicar em registry ou no diretório de plugins.
- Tags retroativas das versões 0.1.1 a 0.12.x.
- Um `CHANGELOG.md`: o `changelog` do `.claude/fluxo.yml` está vazio de propósito.

## Critérios de aceite

- [ ] O merge de um PR que sobe o `version` para `0.13.0` cria a tag
      `fluxo--v0.13.0` e a release "fluxo v0.13.0" com os corpos dos commits desde a
      tag anterior.
      (simulado com remoto local: tag e notas com os corpos dos commits; o
      `gh release create` e o push pelo `GITHUB_TOKEN` só se verificam no primeiro
      merge na `main`)
- [x] Rodar de novo (`workflow_dispatch`) na mesma versão termina verde sem criar
      nada.
      (simulação local: "já existe; nada a fazer", saída 0;
      `WorkflowRelease.test_idempotente_pelo_ls_remote_e_so_na_main`)
- [x] Um push na `main` que não muda o `plugin.json` não dispara o workflow.
      (`WorkflowRelease.test_gatilho_so_o_plugin_json_e_a_mao`; o filtro
      `paths` é do GitHub)
- [x] Só o job `release` tem `contents: write`; nenhum secret além do
      `GITHUB_TOKEN`.
      (`WorkflowRelease.test_escrita_so_no_job_release`,
      `test_nenhum_secret_alem_do_github_token`)
- [x] O `README.md` explica as tags, como instalar uma versão fixa e como disparar
      o workflow à mão.
      (conferido no texto pelo implementador; passa em `skills`,
      `referencias` e `operacoes`)
