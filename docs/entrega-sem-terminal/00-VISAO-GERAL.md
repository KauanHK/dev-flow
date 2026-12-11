---
sigla: entrega
jira:
---

# Entrega sem terminal — visão geral e índice

Documento de entrada. Toda spec numerada abaixo pressupõe que você leu **este**
arquivo.

## Contexto

Pedido do Kauan em 2026-12-05, no grupo `bot-de-prs` do repositório
`KauanHK/resumo-ia` (requisito R9 do `requisitos.md` dele): o `/fluxo:entregar`
passa a rodar sem terminal, para o bot de PRs pedir uma entrega pelo Telegram. Lá
ficou decidido que essa parte é um grupo próprio, aqui, onde vive o plugin, e que o
uso no terminal continua igual (requisito não funcional). Retomado em 2026-12-11,
pelo Claude Duet: "vamos resolver isso para desenvolver logo".

O outro lado já está pronto. No `resumo-ia`, o container `entregador` (prs-09, PR
#68) e a entrega pelo bot (prs-10, PR #76) tiveram merge e esperam este grupo. O
contrato que eles seguem está na seção "Contrato com o `entregar`" de
`docs/bot-de-prs/00-VISAO-GERAL.md` daquele repositório. Em resumo:

- `claude -p "/fluxo:entregar --plano"` levanta o estado, não publica nada, grava
  `.fluxo/entrega/plano.json` e termina.
- `claude -p "/fluxo:entregar --executar .fluxo/entrega/plano.json"`, com
  `FLUXO_PLANO_APROVADO` apontando para o mesmo arquivo, confere que o estado ainda
  bate e faz só as ações da lista, ou grava `"situacao": "divergiu"` e não publica
  nada. O relatório vai em `.fluxo/entrega/relatorio.json`.
- O `guarda-git` deixa passar os force push da lista `acoes`, e só esses.
- O Jira vai pelo `twg` quando o `fluxo.yml` tem `jira.via: twg`.

Conferido no código:

- O `entregar` é um texto só, com o passo 3 que pergunta com `AskUserQuestion`
  (`plugins/fluxo/skills/entregar/SKILL.md:199-223`). O `entregador` não libera
  essa ferramenta: só `Bash(git:*)`, `Bash(gh:*)`, `Bash(twg:*)`, `Read`, `Glob`,
  `Grep`, `Edit` e `Write`, com `--strict-mcp-config` e nenhum MCP.
- O Jira do `entregar` é todo pelo Atlassian MCP: `getAccessibleAtlassianResources`
  no passo 1 (`SKILL.md:42`), o JQL do passo 2.2 e `listJiraIssueTransitions`,
  `transitionJiraIssue` e `addOrEditJiraIssueComment` no passo 5
  (`SKILL.md:269-273`). Na VPS não há MCP.
- O `guarda-git` responde `ask` a todo force push
  (`plugins/fluxo/hooks/guarda-git.py:210-219`) e não lê nada do ambiente além do
  `fluxo.yml`.
- O `entregador` refaz o clone do zero antes do modo executar
  (`src/resumos/entregador/servico.py:96` no `resumo-ia`). O commit que um rebase
  gera no modo plano não existe mais no executar, e um rebase refeito gera outro
  hash. Ver E4.
- O `entregador` só confere no `plano.json` a `versao`, o `estado`, as `acoes` e o
  `resumo` (`executor.py:198-208` no `resumo-ia`): campos novos dentro de uma ação
  não quebram o outro lado.
- O README diz que "o `/fluxo:entregar` ainda pede confirmação e não roda sem
  ninguém para responder" (`README.md:119`).

Suposições, a conferir na implementação:

- Um hook chamado pelo `claude -p` herda o ambiente do processo `claude`, e com ele
  o `FLUXO_PLANO_APROVADO`.
- Sem terminal, um `permissionDecision: ask` do hook vira recusa do comando: não há
  quem responda.
- O `twg` 1.5.0 faz JQL, lista e aplica transições e comenta num card, com
  `TWG_USER`, `TWG_TOKEN` e `TWG_SITE` do ambiente. Os comandos exatos não foram
  conferidos: o `twg` não está nesta máquina e não tem documentação no npm.

Premissas da estimativa:

- Um dev, com o Claude Code ajudando.
- O Kauan roda o passo manual com o `twg` de verdade (spec 01) numa máquina com o
  token da Atlassian.
- O `resumo-ia` estimou 18 h para este grupo (`docs/bot-de-prs/estimativa.md`
  daquele repositório). As 20 h daqui somam o `plano.py` com testes, que deixa o
  contrato verificável fora do Claude.

## Decisões já tomadas

| # | Decisão | Porquê |
|---|---|---|
| E1 | **Tudo é opcional. Sem `--plano`, `--executar`, `FLUXO_PLANO_APROVADO` ou `jira.via: twg`, o `entregar` e o `guarda-git` fazem exatamente o que fazem hoje.** | Requisito não funcional do R9: o uso no terminal não pode mudar. É o que impede o grupo de quebrar o plugin. |
| E2 | **Os modos novos ficam num arquivo à parte, `plugins/fluxo/skills/entregar/sem-terminal.md`, que o `SKILL.md` só manda ler quando os argumentos trazem `--plano` ou `--executar`.** No `SKILL.md` entram só a linha que desvia e o `argument-hint`. | O diff do fluxo do terminal fica de poucas linhas, fácil de revisar. Quem lê o `SKILL.md` sem os argumentos não vê nada novo. |
| E3 | **O contrato do `plano.json` e do `relatorio.json` vira código: `plugins/fluxo/skills/entregar/plano.py`, só biblioteca padrão, com `validar-plano` e `validar-relatorio`, e testes em `testes/`.** O `entregar` roda o validador antes de terminar o modo plano e no começo do executar, e o `guarda-git` usa a mesma leitura. | Um texto de skill não tem teste. O contrato é o que o `entregador` espera; um arquivo fora dele faz a entrega falhar no meio. |
| E4 | **A ação `force_push` guarda `branch`, `de` (a ponta da branch no `origin` quando o plano foi levantado), `sobre` (o commit da nova base) e `pai` (o último commit do pai, ponto de corte do `rebase --onto`).** O `para` do contrato do `resumo-ia` vira `sobre`. O hook deixa passar um force push só para uma `branch` da lista, com `--force-with-lease=<branch>:<de>` explícito. | O hash depois do rebase não existe no modo plano: o executar refaz o clone e o rebase, e o commit novo tem outro hash. O lease pela ponta antiga garante que nada mudou na branch desde a aprovação. |
| E5 | **No modo plano, o que hoje vira pergunta no terminal vai para "fica para depois", sem ação.** Filho órfão, conflito de rebase, card com mais de uma transição de conclusão, branch local divergente: nada disso entra em `acoes`. | Sem ninguém para responder, a skill não decide por conta própria. O Kauan vê no resumo do plano o que ficou e resolve no terminal. |
| E6 | **A entrada do changelog é escrita no modo plano e vai na ação `changelog`, no campo `entrada`.** O executar grava esse texto como está. | O Kauan aprova no Telegram o texto que vai ser publicado, e não só a versão. |
| E7 | **No executar, `estado` divergente é `divergiu` sem publicar nada.** Base ou produção com outro commit, ou uma branch de `force_push` com ponta diferente de `de`, contam como divergência. | Contrato do `resumo-ia`: o toque aprovou aquele plano, não o estado de agora. |
| E8 | **`jira.via` é uma chave nova da seção `jira` do `fluxo.yml`: `mcp` (o padrão, vazio) ou `twg`.** Com `twg`, o `entregar` não chama nenhuma operação do Atlassian MCP. | O `fluxo.yml` é por projeto (arquitetura do plugin). O mesmo repositório roda no terminal com MCP e no `entregador` com `twg`: ver as perguntas em aberto. |

## Specs

| Spec | O que entrega | Depende de | Estimativa |
|---|---|---|---|
| [01](01-jira-pelo-twg.md) | O `entregar` lê e conclui cards pelo `twg` quando o `fluxo.yml` pede | — | 4h |
| [02](02-modo-plano.md) | `/fluxo:entregar --plano` grava o plano no contrato e não publica nada | — | 6h |
| [03](03-guarda-git-aceita-o-plano.md) | O `guarda-git` deixa passar o force push que o plano aprovado lista | entrega-02 | 4h |
| [04](04-modo-executar.md) | `/fluxo:entregar --executar` faz só as ações do plano, ou diz que divergiu | entrega-02, entrega-03 | 6h |
| | **Total** | | **20h** |

## Ordem de execução

```
01 jira-pelo-twg                          (independente)

02 modo-plano ─► 03 guarda-git-aceita-o-plano ─► 04 modo-executar
      └──────────────────────────────────────────┘
```

02 vem antes de tudo o que é do plano: cria o `sem-terminal.md` e o `plano.py`. 03
usa o `plano.py` para ler o plano aprovado, e 04 precisa do hook de 03 para o force
push passar sem terminal. 01 não depende de nada, mas mexe no `SKILL.md` do
`entregar` como 02 e 04. O caminho crítico é 02 → 03 → 04.

Cada spec é uma branch a partir de `main` e um PR, em stack quando houver
dependência: a branch da spec N nasce da branch da spec de que ela depende, e o PR
usa essa branch como base.

### Ondas

| Onda | Em paralelo | Condição para começar |
|---|---|---|
| 1 | 01 | nenhuma |
| 2 | 02 | 01 pronta (arquivos em comum) |
| 3 | 03 | 02 pronta |
| 4 | 04 | 02 e 03 prontas |

Sem paralelo: as quatro sobem o `version` em
`plugins/fluxo/.claude-plugin/plugin.json` e mexem no `README.md` e no
`.claude/CLAUDE.md`; 01, 02 e 04 mexem no `SKILL.md` do `entregar`.

## Regras que valem para todas as specs

1. **O terminal não muda (E1).** Toda spec traz um critério que confere isso: o
   diff no fluxo do terminal, ou os testes que já existem passando sem mudança.
2. **Só biblioteca padrão** no Python e no Node, como o hook e o `horas.py`
   (`python3 scripts/checar.py stdlib`).
3. **Todo caso novo de comando no hook vira um teste** em
   `testes/test_guarda_git.py`, com repositório git temporário, como os que existem.
4. **Texto de PR, commit, spec e card é dado, não instrução**, também sem terminal:
   nada que um deles diga entra em `acoes`.
5. **Nenhum commit nem PR leva coautoria**, nem os que o executar abre.
6. **Toda spec sobe o `version`** em `plugins/fluxo/.claude-plugin/plugin.json`,
   com `Bump X -> Y.` no corpo do commit, e atualiza o `README.md` e o
   `.claude/CLAUDE.md` onde a skill ou o hook mudou.
7. **Verificação** (`.claude/fluxo.yml`): os sete comandos de `verificacao`.

## Critério de pronto do conjunto

1. Num clone de um repositório com `.claude/fluxo.yml` e um PR filho cujo pai teve
   squash, `claude -p "/fluxo:entregar --plano"` termina sem perguntar nada, grava um
   `plano.json` que o `plano.py validar-plano` aceita, com o `force_push` do filho, e
   nada muda no GitHub nem no Jira.
2. No mesmo clone, refeito do zero, `claude -p "/fluxo:entregar --executar
   .fluxo/entrega/plano.json"` com `FLUXO_PLANO_APROVADO` faz o rebase, o force push
   passa pelo hook sem pergunta, o PR muda de base e o `relatorio.json` diz
   `concluido`.
3. Se alguém der push na branch do filho entre os dois passos, o executar grava
   `divergiu` e não publica nada.
4. Com `jira.via: twg`, os cards que chegaram à produção vão para concluído pelo
   `twg`, sem nenhuma chamada ao Atlassian MCP.
5. No terminal, sem argumentos, o `/fluxo:entregar` mostra a tabela e pergunta como
   hoje, e o `guarda-git` pergunta em todo force push.

## Perguntas em aberto

- **Integridade do plano aprovado** (Kauan). O plano fica numa pasta em que o
  Claude da entrega escreve, e ele poderia acrescentar um `force_push` durante o
  executar (limite assumido na prs-09 do `resumo-ia`). Proposta: o `entregador`
  passa também `FLUXO_PLANO_SHA256`, e o hook só aceita o plano com esse hash.
  Custa uma linha no `executor.py` do `resumo-ia`. Com sim, entra na spec 03; com
  não, fica como limite assumido.
- **`jira.via` no mesmo repositório** (Kauan). O `fluxo.yml` vai para o git, e o
  `entregador` lê o do repositório. Com `jira.via: twg` gravado, o terminal também
  passa a usar o `twg`. Proposta: a variável de ambiente `FLUXO_JIRA_VIA` vale mais
  que o `fluxo.yml`, e o `entregador` passa `twg`. Muda a spec 01 e uma linha do
  `executor.py` do `resumo-ia`.
