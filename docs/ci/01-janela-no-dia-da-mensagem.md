---
id: ci-01
tipo: fix
depende_de: []
estimativa_h: 2
status: aprovada
jira: DEV-2
toca: [plugins/fluxo/skills/apontar-horas/horas.py, testes/test_horas.py, plugins/fluxo/.claude-plugin/plugin.json, .claude/CLAUDE.md]
---

# Spec 01 — A janela de horas conta no dia da mensagem que a abriu

Muda o `/fluxo:apontar-horas`: uma conversa que atravessa a meia-noite conta
inteira no dia da mensagem do usuário que abriu a janela. Antes, a janela era cortada
na meia-noite e o pedaço depois dela ia para o dia seguinte.

## O problema

O `medir` corta cada janela nos limites do dia
(`plugins/fluxo/skills/apontar-horas/horas.py:456`), sem olhar de que dia é a
mensagem que a abriu (`eventos[i]`, `horas.py:459`). Uma mensagem às 23:58 de 29/11
com resposta às 00:03 de 30/11 dá 2 min em 29/11 e 3 min em 30/11: a mesma janela
vira dois worklogs, em dias diferentes, e a rodada do dia seguinte propõe horas de
uma conversa do dia anterior.

O teste `test_corta_no_limite_do_dia` (`testes/test_horas.py:194`) espera 0 em
30/11 e falha (`180 != 0`) desde o commit que o criou. O resultado não depende do
`TZ` da máquina: os limites do dia usam `FUSO` (`horas.py:53`, `horas.py:398`).

## Objetivo

Cada janela pertence a um dia só, o da mensagem que a abriu, e conta inteira nele.
A suíte do Python passa.

## Desenho

- No `medir`, a janela entra no dia se a mensagem que a abriu
  (`eventos[i]["t"]`) está em `[inicio_dia, fim_dia)`; senão, é ignorada. Sai o corte
  `max(inicio, inicio_dia), min(fim, fim_dia)`: a janela fica com o `inicio` e o
  `fim` que o `janelas_da_sessao` calculou, mesmo fora do dia.
- Os 15 min de leitura antes de uma mensagem às 00:05 contam no dia dela, mesmo
  começando às 23:50 do dia anterior. Isso é coerente com X6 e entra num teste.
- A varredura que divide a sobreposição entre sessões simultâneas trabalha em tempo
  absoluto e não muda. Uma janela de 23:58 de outra sessão, medida no dia anterior,
  não entra no dia seguinte e não divide nada nele.
- O filtro de arquivos (`os.path.getmtime(caminho) < inicio_dia` e
  `eventos[0]["t"] >= fim_dia`, `horas.py:445` e `horas.py:452`) continua: ele só
  descarta sessões que não têm mensagem no dia.
- A docstring do módulo e a descrição do `apontar-horas` no `.claude/CLAUDE.md`
  ganham a regra: "a janela conta no dia da mensagem que a abriu".
- Bump `0.12.1 -> 0.12.2` no `plugin.json`.

## Pontos de partida

- `plugins/fluxo/skills/apontar-horas/horas.py:456`: o corte que sai.
- `plugins/fluxo/skills/apontar-horas/horas.py:269`: `janelas_da_sessao`, que
  devolve `(inicio, fim, i)`; `i` é a mensagem que abriu a janela.
- `plugins/fluxo/skills/apontar-horas/horas.py:398`: `limites_do_dia`.
- `testes/test_horas.py:194`: o teste que falha e o padrão (`Sessao`, `ts`) para os
  casos novos.
- `.claude/CLAUDE.md:150`: a descrição do `apontar-horas`.

## Fora de escopo

- Mudar `LEITURA` ou `RESPOSTA` (`horas.py:54`).
- Reprocessar dias já lançados: o registro em `~/.claude/fluxo/apontamentos/` fica
  como está.

## Critérios de aceite

- [x] Mensagem às 23:58 de 29/11 com resposta às 00:03 de 30/11: `medir` dá 5 min
      em 29/11 e 0 em 30/11 (`test_corta_no_limite_do_dia` ajustado).
- [x] Mensagem às 00:05 de 30/11 depois de um evento às 23:40 de 29/11: os 15 min
      de leitura contam em 30/11 e nada em 29/11.
- [x] Duas sessões simultâneas no mesmo dia continuam dividindo a sobreposição (os
      testes atuais passam sem mudar).
- [x] `python3 -m unittest discover testes` passa com `TZ=UTC` e com
      `TZ=America/Sao_Paulo`.
- [x] `plugin.json` em `0.12.2`, com `Bump 0.12.1 -> 0.12.2.` no corpo do commit.
