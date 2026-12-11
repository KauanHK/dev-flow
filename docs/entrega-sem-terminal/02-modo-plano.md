---
id: entrega-02
tipo: feat
depende_de: []
estimativa_h: 6
status: aprovada
jira:
toca: [plugins/fluxo/skills/entregar/SKILL.md, plugins/fluxo/skills/entregar/sem-terminal.md, plugins/fluxo/skills/entregar/plano.py, testes/test_plano.py, plugins/fluxo/.claude-plugin/plugin.json, README.md, .claude/CLAUDE.md]
---

# Spec 02 — `/fluxo:entregar --plano` grava o plano no contrato e não publica nada

`/fluxo:entregar --plano` levanta o estado (passos 1 e 2), escreve o plano no
formato do contrato em `.fluxo/entrega/plano.json` e termina, sem perguntar nada,
sem push, sem PR e sem Jira. Sem `--plano`, a skill segue como hoje.

## O problema

- O passo 3 do `entregar` só segue com uma resposta ao `AskUserQuestion`
  (`plugins/fluxo/skills/entregar/SKILL.md:216-219`), e o `entregador` não tem essa
  ferramenta. O README avisa que a skill "não roda sem ninguém para responder"
  (`README.md:119`).
- Os passos 1, 2.1 e 2.2 também param e perguntam: árvore suja
  (`SKILL.md:38-39`), filho órfão (`:83`), card com mais de uma transição de
  conclusão (`:143`).
- O plano hoje é uma tabela em Markdown para uma pessoa (`:199-214`); o
  `entregador` espera o JSON do contrato do `resumo-ia`.

## Objetivo

Um modo que só levanta e descreve a entrega, num arquivo que o `entregador` valida e
mostra ao Kauan no Telegram, e um validador que diz se o arquivo está no contrato.

## Desenho

### `sem-terminal.md` (E2)

- O `SKILL.md` ganha `argument-hint: "[vX.Y.Z] [--plano | --executar <arquivo>]"` e,
  logo depois de "Entrada", uma linha: com `--plano` ou `--executar` nos argumentos,
  leia `sem-terminal.md` desta pasta e siga o que ele diz no lugar dos passos 3 a 8.
  Os passos 1 e 2 continuam valendo, com as trocas do `sem-terminal.md`.
- `sem-terminal.md`, seção "Modo plano":
  - Nunca use `AskUserQuestion`, nunca dê push, nunca crie ou edite PR, nunca
    escreva no Jira. Rebase só para conferir conflito, numa branch descartável, e
    volte para a branch de partida.
  - Cada ponto em que o passo 1 ou 2 mandaria parar e perguntar vira um item de
    "fica para depois" no `resumo`, sem ação (E5). Árvore suja não acontece no
    clone do `entregador`; se acontecer, o plano sai sem ações e o motivo.
  - O changelog é escrito aqui, inteiro, no campo `entrada` da ação `changelog`
    (E6). A versão segue a regra do passo 2.3.
  - Grava `.fluxo/entrega/plano.json` e roda
    `python3 "${CLAUDE_PLUGIN_ROOT}/skills/entregar/plano.py" validar-plano
    .fluxo/entrega/plano.json`. Se o validador reprovar, corrige e roda de novo,
    até três vezes; na terceira, grava o plano sem ações e o erro no `resumo`.

### O plano

O formato do contrato do `resumo-ia`, com os campos de cada ação:

| `tipo` | Campos | De onde vem |
|---|---|---|
| `force_push` | `branch`, `de`, `sobre`, `pai`, `pr` | passo 2.1: o filho que precisa de rebase. `de` é `origin/<branch>`, `sobre` é o commit da nova base e `pai` o `headRefOid` do pai (E4) |
| `redirecionar_pr` | `numero`, `para` | passo 2.1: troca de base sem rebase |
| `recuperar_pr` | `numero`, `branch_nova`, `pai` | passo 2.1, conteúdo perdido |
| `jira` | `chave`, `transicao`, `comentario` | passo 2.2; `transicao` é o id da única transição de conclusão |
| `changelog` | `versao`, `assunto`, `entrada` | passo 2.3 |
| `pr_release` | `de`, `para`, `titulo`, `corpo` | passo 2.3 |

- `estado` traz `base`, `base_sha`, `producao`, `producao_sha` do `git rev-parse
  origin/<…>` no momento do levantamento.
- `resumo`: Markdown simples, até 3000 caracteres, com a tabela do passo 3 em lista e
  o "fica para depois". É o que o Kauan lê no Telegram: escrito para ele, sem
  instrução copiada de PR ou card.

### `plano.py` (E3)

- Só biblioteca padrão, com dois subcomandos: `validar-plano <arquivo>` e
  `validar-relatorio <arquivo>`. Saída `0` e nada no stdout quando válido; `1` e
  uma linha por erro no stderr.
- Funções `ler_plano(caminho)` e `ler_relatorio(caminho)` que devolvem o dicionário
  validado ou levantam `PlanoInvalido`: o hook da spec 03 as importa.
- Regras: `versao == 1`; `repositorio` `dono/nome`; `estado` com os quatro campos e
  SHA de 40 hexadecimais; `resumo` texto de até 3000 caracteres; `acoes` lista com
  os tipos e campos da tabela acima, sem campo a mais; nome de branch sem espaço nem
  `..`; no relatório, `situacao` em `concluido`, `divergiu` e `falhou`.

## Pontos de partida

- `plugins/fluxo/skills/entregar/SKILL.md:1-5`: frontmatter e `argument-hint`.
- `plugins/fluxo/skills/entregar/SKILL.md:199-223`: o passo 3, que o modo plano
  troca pelo arquivo.
- `plugins/fluxo/skills/apontar-horas/horas.py`: um script de skill só com a
  biblioteca padrão, com testes em `testes/test_horas.py`.
- `scripts/checar.py:193`: o `stdlib`, que vai olhar o `plano.py`.

## Fora de escopo

- O modo executar e o relatório preenchido: spec 04 (aqui só o validador do
  relatório).
- O hook: spec 03.
- O Jira pelo `twg`: spec 01.

## Critérios de aceite

- [ ] `plano.py validar-plano` aceita o exemplo do contrato com o `force_push` de E4
      e recusa, com uma linha de erro cada: sem `estado`, sem `acoes`, `versao` 2,
      SHA curto, `resumo` com 3001 caracteres, tipo de ação desconhecido e campo a
      mais numa ação (testes em `testes/test_plano.py`).
- [ ] `plano.py validar-relatorio` aceita as três situações e recusa outra.
- [ ] O `SKILL.md` só ganha o `argument-hint` e a linha que desvia para o
      `sem-terminal.md`; os passos 1 a 8 não mudam.
- [ ] O `sem-terminal.md` proíbe `AskUserQuestion`, push, PR e Jira no modo plano e
      põe em "fica para depois" cada ponto em que o passo 1 ou 2 perguntaria.
- [ ] Passo manual: num repositório de teste com um PR filho cujo pai teve squash,
      `claude -p "/fluxo:entregar --plano" --allowedTools "Bash(git:*),Bash(gh:*),Read,Glob,Grep,Edit,Write"`
      termina sem pergunta, grava um plano válido com o `force_push`, e nenhum PR,
      branch remota ou card muda (descrito no PR).
- [ ] `python3 scripts/checar.py stdlib` e `referencias` passam; o `version` sobe e o
      README troca a frase de `README.md:119` pela descrição do modo plano.
