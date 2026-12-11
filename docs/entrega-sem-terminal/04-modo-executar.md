---
id: entrega-04
tipo: feat
depende_de: [entrega-02, entrega-03]
estimativa_h: 6
status: aprovada
jira:
toca: [plugins/fluxo/skills/entregar/sem-terminal.md, plugins/fluxo/skills/entregar/SKILL.md, plugins/fluxo/skills/entregar/plano.py, testes/test_plano.py, plugins/fluxo/.claude-plugin/plugin.json, README.md, .claude/CLAUDE.md]
---

# Spec 04 — `/fluxo:entregar --executar` faz só as ações do plano, ou diz que divergiu

Alterada na implementação (11/12): o push leva destino explícito, como a spec 03 exige.

`/fluxo:entregar --executar <arquivo>` confere que o estado ainda é o do plano e faz
exatamente as ações dele, sem perguntar, gravando `.fluxo/entrega/relatorio.json`.
Se algo mudou, não publica nada e grava `divergiu`. Usa o plano da spec 02 e o hook
da spec 03.

## O problema

- Hoje a execução (passos 4 a 7 do `entregar`) só começa depois do `AskUserQuestion`
  do passo 3 e faz o que a skill levantar naquela hora
  (`plugins/fluxo/skills/entregar/SKILL.md:216-223`).
- O `entregador` refaz o clone antes do executar
  (`src/resumos/entregador/servico.py:96` no `resumo-ia`): o que o modo plano
  calculou tem que ser refeito a partir do arquivo, sem levantar de novo nem
  acrescentar nada.

## Objetivo

O toque no Telegram executa aquele plano e só ele, e o Kauan recebe o que foi feito
ou por que nada foi.

## Desenho

`sem-terminal.md`, seção "Modo executar":

- **Entrada.** O arquivo do argumento tem que ser o mesmo de `FLUXO_PLANO_APROVADO`
  e passar em `plano.py validar-plano`. Senão, `falhou` sem publicar nada.
- **Conferir o estado (E7).** `git fetch origin`, e `origin/<base>`,
  `origin/<producao>` e `origin/<branch>` de cada `force_push` têm que bater com
  `estado` e com `de`. Um diferente: relatório `divergiu`, com o que mudou no
  `resumo`, e fim. O PR de cada `redirecionar_pr` e `force_push` tem que estar
  aberto; o card de cada `jira`, fora de concluído.
- **Executar na ordem dos passos 4 a 7**, uma ação por vez, com as regras de cada
  passo: o rebase de `force_push` é `git rebase --onto <sobre> <pai> <branch>`, com
  os campos da ação, e o push é
  `git push --force-with-lease=<branch>:<de> origin <branch>:<branch>`, com o destino
  explícito que o hook da spec 03 exige, rodado sozinho no diretório do clone, sem
  `cd` nem `git -C` no mesmo comando. Conflito no rebase: aborta, não dá push e segue
  com as ações que não dependem dela.
- **Nada fora da lista.** O que o executar notar e não estiver no plano vai para o
  `resumo` do relatório, sem ação. Nunca `AskUserQuestion`, nunca merge.
- **Changelog.** Grava a `entrada` da ação como está, na posição do passo 6.
- **Relatório.** `concluido` se todas as ações deram certo; `falhou` se alguma
  falhou, com quais no `resumo`; `links` com os PRs criados ou editados. Grava,
  roda `plano.py validar-relatorio` e corrige até passar.
- `plano.py` ganha `ler_relatorio` usado nos testes de ponta a ponta do relatório,
  se a spec 02 não tiver trazido.

## Pontos de partida

- `plugins/fluxo/skills/entregar/SKILL.md:225-263`: o passo 4, redirecionar e
  recuperar, que o executar segue com os dados do plano.
- `plugins/fluxo/skills/entregar/SKILL.md:278-341`: changelog e release.
- `plugins/fluxo/skills/entregar/SKILL.md:343-357`: o relatório do terminal, que o
  `relatorio.json` resume.

## Fora de escopo

- Repetir uma ação que falhou: o Kauan pede uma entrega nova, que levanta outro
  plano.
- Merge de qualquer PR (B14 do `resumo-ia`).

## Critérios de aceite

- [x] `--executar` com um arquivo diferente do de `FLUXO_PLANO_APROVADO`, ou sem a
      variável, grava `falhou` e não publica nada.
- [ ] Passo manual, num repositório de teste: o plano da spec 02, executado num
      clone novo, faz o rebase, o push passa pelo hook sem pergunta, o PR muda de
      base, o card vai para concluído e o relatório diz `concluido` com os links.
- [ ] Passo manual: um push na branch do filho entre o plano e o executar faz o
      relatório dizer `divergiu`, e nenhum PR, branch ou card muda.
- [ ] Passo manual: uma ação de PR já fechado faz o relatório dizer `falhou` com o
      motivo, e as outras ações independentes acontecem.
- [x] Sem `--executar`, o `SKILL.md` segue igual ao da spec 02.
- [x] O `version` sobe, e o README descreve os dois modos na tabela de comandos e
      na seção de rotinas.
