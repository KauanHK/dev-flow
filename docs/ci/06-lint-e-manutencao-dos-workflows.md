---
id: ci-06
tipo: feat
depende_de: [ci-04, ci-05]
estimativa_h: 4
status: aprovada
jira: DEV-7
toca: [.github/workflows/workflows.yml, .github/workflows/semanal.yml, .github/dependabot.yml, .github/workflows/ci.yml, .github/workflows/release.yml, testes/test_checar.py, README.md]
---

# Spec 06 — Lint dos workflows, Dependabot e validação semanal

Os workflows passam a ser conferidos por `actionlint` e `zizmor`, as actions ficam
atualizadas pelo Dependabot e uma rodada semanal avisa quando uma versão nova do
Claude Code, do Python ou do Node quebrar o plugin. Confere os workflows criados
pelas specs 02 a 05.

## O problema

Um erro de sintaxe ou de expressão num workflow só aparece quando ele roda, e uma
interpolação insegura (`${{ github.event.pull_request.title }}` num `run:`) passa
despercebida num repositório público. Os SHAs fixados (X2) envelhecem. O CI usa uma
versão fixa do CLI (X7): uma mudança de esquema no frontmatter de skills ou agentes
(`context: fork`, `agent`, `effort`, `allowed-tools`) só apareceria na máquina de
quem instala.

## Objetivo

Lint de segurança e de sintaxe em todo PR que mexe em `.github/`, atualização
automática das actions e uma rodada semanal com as versões mais novas.

## Desenho

- `.github/workflows/workflows.yml`: em `pull_request` e `push` na `main` com
  `paths: [.github/**]`. Job `actionlint` com o binário oficial, baixado numa versão
  fixa com o checksum conferido, ou pela action do projeto fixada por SHA. Job
  `zizmor` com `pipx run zizmor==<versão> --format plain .github/workflows/`, sem
  `--gh-token` (sem chamadas à API, sem secret). Os dois sem `permissions` além de
  `contents: read`. O que eles apontarem nos workflows das specs 02 a 05 é corrigido
  nesta spec.
- `.github/dependabot.yml`: ecossistema `github-actions`, diretório `/`, semanal,
  com os PRs agrupados num só e prefixo de commit `ci` (passa no check de títulos da
  spec 03).
- `.github/workflows/semanal.yml`: `schedule` semanal (segunda, 09:00 UTC) mais
  `workflow_dispatch`. Instala `@anthropic-ai/claude-code@latest`, roda os dois
  `claude plugin validate` (com o perfil que o `ci.yml` usar) e a `verificacao` com
  Python `3.x` e Node `latest`, com `TZ=UTC`. Falha vira o e-mail padrão do GitHub
  para falha de workflow agendado; não abre issue.
- O `README.md` ganha os três, e o aviso de que o GitHub desliga o cron de
  repositório público sem atividade por 60 dias, e como religá-lo.

## Pontos de partida

- `.github/workflows/ci.yml` (spec 02): a instalação do CLI e os comandos de
  validação que o semanal repete com a versão mais nova.
- `.github/workflows/convencoes.yml` (spec 03): título e corpo do PR por `env`, o
  caso que o `zizmor` confere.
- `.github/workflows/release.yml` (spec 05): o único com `contents: write`.

## Fora de escopo

- Dependabot de `pip` ou `npm`: o projeto não tem dependências.
- Abrir issue quando o semanal falhar.
- Manter o cron ativo com commits automáticos.

## Critérios de aceite

- [x] O `actionlint` e o `zizmor` passam em todos os workflows do repositório.
      (actionlint 1.7.12 e zizmor 1.33.1 locais, rc=0; o job roda neste PR)
- [x] Um PR que põe `${{ github.event.pull_request.title }}` dentro de um `run:`
      fica vermelho no `zizmor`.
      (zizmor em arquivo temporário: `error[template-injection]`, rc=14)
- [ ] O `dependabot.yml` é aceito pelo GitHub (aba Insights → Dependency graph →
      Dependabot sem erro) e agrupa as actions num PR semanal.
      (esquema oficial validado com `check-jsonschema`; a aba Insights e o
      primeiro PR agrupado só se conferem depois do merge na `main`)
- [ ] O `semanal.yml` roda pelo `workflow_dispatch` com o CLI `latest` e passa.
      (o `workflow_dispatch` só aparece na branch padrão: rodar
      `gh workflow run semanal.yml --ref main` depois do merge)
- [x] Nenhum dos três usa secret além do `GITHUB_TOKEN`; actions fixadas por SHA.
      (`WorkflowsDeManutencao.test_nenhum_secret_alem_do_github_token`,
      `test_actions_por_sha_com_a_versao_no_comentario`; zizmor `unpinned-uses`)
- [x] O `README.md` descreve os três e o desligamento do cron depois de 60 dias.
      (conferido no texto pelo implementador; passa em `skills`,
      `referencias` e `operacoes`)
