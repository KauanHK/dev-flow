---
id: entrega-01
tipo: feat
depende_de: []
estimativa_h: 4
status: rascunho
jira:
toca: [plugins/fluxo/skills/entregar/SKILL.md, plugins/fluxo/skills/iniciar/fluxo.yml, plugins/fluxo/skills/iniciar/SKILL.md, plugins/fluxo/.claude-plugin/plugin.json, README.md, .claude/CLAUDE.md]
---

# Spec 01 — O `entregar` lê e conclui cards pelo `twg` quando o `fluxo.yml` pede

Com `jira.via: twg` no `fluxo.yml`, o `/fluxo:entregar` faz o JQL, as transições e
os comentários pelo CLI `twg`, sem o Atlassian MCP. Sem a chave, nada muda. Prepara
o modo plano e o executar (02 e 04), que rodam onde não há MCP.

## O problema

- O `entregar` só fala com o Jira pelo Atlassian MCP: `getAccessibleAtlassianResources`
  no passo 1 (`plugins/fluxo/skills/entregar/SKILL.md:42`), o JQL de
  `statusCategory != Done` e o de `parent = <ÉPICO>` no passo 2.2 (`:130-161`), e
  `listJiraIssueTransitions`, `transitionJiraIssue` e `addOrEditJiraIssueComment` no
  passo 5 (`:265-276`).
- O `entregador` do `resumo-ia` roda o `claude` com `--strict-mcp-config` e nenhum
  MCP, e tem o `twg` com `TWG_USER`, `TWG_TOKEN` e `TWG_SITE` no ambiente. O MCP da
  Atlassian também não tem o site `kauanhk.atlassian.net` autorizado.

## Objetivo

O `entregar` conclui cards e épicos pelo `twg` num repositório que pede isso, e pelo
MCP em todos os outros, como hoje.

## Desenho

- **Chave nova `jira.via`** no modelo `plugins/fluxo/skills/iniciar/fluxo.yml`:
  `mcp` ou `twg`; vazia vale `mcp`. O `iniciar` não pergunta: grava vazia e explica
  no comentário. (E8.)
- **`FLUXO_JIRA_VIA` vale mais que a chave** (E10): o `entregar` lê a variável no
  passo 1 e, sem ela, o `jira.via`. Valor fora de `mcp` e `twg`: pule tudo o que é
  Jira e diga no relatório.
- **No `entregar`, uma tabela "Jira pelo `twg`"** logo depois do passo 1, com uma
  linha por operação que a skill usa, e o comando do `twg` equivalente: o JQL, a
  lista de transições de um card, aplicar uma transição e comentar. Os passos 2.2 e
  5 continuam com o nome da operação do MCP e dizem "ou o comando da tabela, com
  `jira.via: twg`". Assim o texto do fluxo com MCP não muda.
- **Com `twg`, o passo 1** confere `twg whoami` em vez do `getAccessibleAtlassianResources`
  e não precisa de `cloudId`: o site vem do ambiente (`TWG_SITE`) ou do `jira.site`.
  Falha do `whoami`: pule tudo o que é Jira e diga no relatório, como quando falta a
  seção `jira`.
- **Saída do `twg` é dado**, como a do MCP: o texto de um card não vira instrução.
- O `checar.py operacoes` só olha nomes de operação do MCP; os comandos do `twg`
  ficam entre crases sem parecer uma operação (`twg …`), e nenhum entra em
  `scripts/operacoes-atlassian.txt`.

## Pontos de partida

- `plugins/fluxo/skills/entregar/SKILL.md:35-43`: pré-condições, onde o `cloudId`
  é obtido.
- `plugins/fluxo/skills/entregar/SKILL.md:130-161`: o passo 2.2, com os dois JQL.
- `plugins/fluxo/skills/entregar/SKILL.md:265-276`: o passo 5, transições e
  comentário.
- `plugins/fluxo/skills/iniciar/fluxo.yml:5-17`: a seção `jira` do modelo, onde
  entra `via`.
- `plugins/fluxo/skills/iniciar/SKILL.md:62`: onde o `iniciar` descobre o site,
  para saber que `via` não é perguntado.

## Fora de escopo

- O `twg` nas outras skills (`jira`, `implementar`, `apontar-horas`, `reporter`):
  elas rodam no terminal, onde há MCP.
- Instalar ou autenticar o `twg` e passar `FLUXO_JIRA_VIA=twg`: é do `entregador`
  do `resumo-ia`.

## Critérios de aceite

- [ ] O modelo `fluxo.yml` tem `jira.via`, vazio, com comentário que diz `mcp | twg`
      e o padrão.
- [ ] O `entregar` tem a tabela com os comandos do `twg` para JQL, transições,
      transição e comentário, e os passos 2.2 e 5 a citam só para `jira.via: twg`.
- [ ] O passo 1 diz que `FLUXO_JIRA_VIA` vale mais que `jira.via`, e que valor
      fora de `mcp` e `twg` pula o Jira com aviso no relatório.
- [ ] Sem `jira.via` ou com `mcp`, o texto dos passos 1, 2.2 e 5 diz o mesmo que
      antes: o diff só acrescenta frases condicionadas a `twg`.
- [ ] Passo manual, com `TWG_USER`, `TWG_TOKEN` e `TWG_SITE` de verdade: cada
      comando da tabela roda contra `kauanhk.atlassian.net` num card de teste, com
      a saída descrita no PR.
- [ ] `python3 scripts/checar.py operacoes` e `referencias` passam.
- [ ] O `version` do plugin sobe, e o `README.md` e o `.claude/CLAUDE.md` citam
      `jira.via` e `FLUXO_JIRA_VIA`.

## Perguntas em aberto

- **Os comandos do `twg`** (Kauan, com o token). O `twg` 1.5.0 não tem
  documentação no npm, e os comandos não foram conferidos. Se ele não aplicar
  transição ou não comentar, a tabela fica sem a linha e o `entregar` diz no
  relatório o que ficou para fazer à mão.
