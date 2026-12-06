---
sigla: ci
jira: DEV-1
---

# CI do plugin — visão geral e índice

Documento de entrada. Toda spec numerada abaixo pressupõe que você leu **este**
arquivo.

## Contexto

Pedido do Kauan em 2026-12-06, nesta sessão: workflows do GitHub Actions que
garantam a qualidade e os padrões do plugin `fluxo`, **sem nenhuma chamada a LLM e
sem custo**. Não há `requisitos.md` nem `estimativa.md`: a demanda é interna.

Conferido no repositório:

- Não existe `.github/`. O repositório (`KauanHK/dev-flow`) é público e a `main` não
  tem proteção de branch (`gh api …/branches/main/protection` responde 404).
- O `/fluxo:implementar` só faz merge com checks verdes e "sem check nenhum, sem
  merge": sem CI, o merge automático do fluxo não funciona neste repositório.
- A suíte roda em uns 4 s, mas um teste falha:
  `test_horas.Horas.test_corta_no_limite_do_dia` (`testes/test_horas.py:194`),
  `180 != 0`. A falha existe desde o commit que criou o teste (c4a48d9) e não
  depende do `TZ` da máquina: o `horas.py` usa `America/Sao_Paulo` explícito.
- `claude plugin validate` passa no marketplace e no plugin e roda sem login (testado
  com `HOME` vazio). No perfil `directory`, falha por falta de licença e avisa que
  falta ícone.
- O código roda desde Python 3.9 (`str.removeprefix` em
  `plugins/fluxo/hooks/guarda-git.py:241`, `zoneinfo` em
  `plugins/fluxo/skills/apontar-horas/horas.py:51`) e a suíte do Node desde a 18
  (`node:test`). Todos os imports são da biblioteca padrão ou `node:*`.
- Histórico: 13 de 15 commits que mexem em `plugins/fluxo/` sobem a versão com
  `Bump X -> Y.` no corpo (as exceções são o commit inicial e um `docs(fluxo)`), não
  há coautoria em nenhum commit, os PRs são `feat(fluxo): …`/`chore(fluxo): …` e os
  merges são merge commits. Não há tags nem releases.
- As skills citam 20 operações do Atlassian MCP, mais `discover`, `executeRead` e
  `executeWrite`, todas entre crases e sem prefixo `mcp__`.

O `node --test testes/` não acha os testes no Node 22: o comando é
`node --test testes/*.test.mjs` (respondido na spec 02).

Fora do grupo, por decisão do usuário: `anthropics/claude-code-action`, o
`/fluxo:revisar` no CI, `claude plugin eval` e qualquer outra coisa que chame LLM.

## Decisões já tomadas

| # | Decisão | Porquê |
|---|---|---|
| X1 | **Nenhuma chamada a LLM e nenhum secret além do `GITHUB_TOKEN`.** | Pedido do usuário: tudo de graça. Num repositório público, um secret também exigiria cuidado com PRs de forks. |
| X2 | **Actions de terceiros fixadas por SHA, com a versão num comentário** (`uses: actions/checkout@<sha> # v5.0.0`). | Tag é móvel; o Dependabot (spec 06) atualiza o SHA e o comentário juntos. |
| X3 | **`permissions: contents: read` no topo de cada workflow;** escrita só no job que precisa, declarada nele. | Menor privilégio; o `GITHUB_TOKEN` padrão pode ter escrita. |
| X4 | **Os scripts do CI ficam em `scripts/`, só com a biblioteca padrão do Python, com testes em `testes/`.** Um script `scripts/checar.py` com subcomandos. | Mesma regra do hook e do `horas.py`; roda igual na máquina e no CI, sem `pip install`. |
| X5 | **A matriz vai da versão mais antiga ainda suportada pelo projeto upstream (Python 3.11, Node 22) à atual (Python 3.14, Node 26).** | O código roda em versões mais antigas, mas garantir as já sem suporte não vale o custo. |
| X6 | **A janela de horas conta no dia da mensagem que a abriu, sem corte na meia-noite.** | Decisão do usuário: nenhum minuto se perde e uma janela nunca vira dois worklogs. |
| X7 | **O Claude CLI do CI é instalado do npm (`@anthropic-ai/claude-code`), numa versão fixa no `ci.yml` e na mais nova no semanal.** | A versão fixa não quebra o PR por mudança do CLI; o semanal avisa quando uma versão nova quebrar. |
| X8 | **Os checks de convenção olham só os commits do PR (`base..head`), fora os merges.** | O histórico antigo tem títulos fora do padrão e o commit inicial sem `Bump`; reprovar o passado não ajuda. |
| X9 | **O formato do título aceita `<tipo>(<escopo>)?: <descrição>`, com `[<CHAVE>]` opcional no fim.** | O repositório usa `feat(fluxo): …`, e o `/fluxo:implementar` escreve `<tipo>: … [<REF>]`; os dois têm que passar. |
| X10 | **Licença MIT, com ícone gerado por script de biblioteca padrão.** | Decisão do usuário; o validate no perfil `directory` passa a ser exigido. |

## Specs

| Spec | O que entrega | Depende de | Estimativa |
|---|---|---|---|
| [01](01-janela-no-dia-da-mensagem.md) | a janela de horas conta no dia da mensagem; a suíte fica verde | — | 2h |
| [02](02-ci-testes-e-validacao.md) | `ci.yml`: testes em matriz, `claude plugin validate` e só biblioteca padrão | ci-01 | 6h |
| [03](03-convencoes-de-versao-e-commits.md) | `convencoes.yml`: bump de versão, `Bump X -> Y.`, títulos e coautoria | ci-02 | 4h |
| [04](04-consistencia-da-documentacao.md) | skills documentadas, caminhos que existem, operações do Atlassian MCP e avisos de estilo | ci-03 | 6h |
| [05](05-release-com-tag.md) | tag `fluxo--vX.Y.Z` e GitHub Release a cada versão nova na `main` | ci-02 | 4h |
| [06](06-lint-e-manutencao-dos-workflows.md) | `actionlint` e `zizmor` nos workflows, Dependabot e validação semanal | ci-04, ci-05 | 4h |
| [07](07-licenca-e-icone.md) | licença MIT, ícone e validate no perfil `directory` | ci-02 | 2h |
| [08](08-cadeia-de-bumps.md) | o `versao` aceita uma cadeia de bumps, um por commit que muda o `version` | ci-03 | 2h |
| | **Total** | | **30h** |

## Mudanças de escopo

| CR | Data | Pedido | O que muda nas specs | Δ horas | Aditivo |
|---|---|---|---|---|---|
| CR1 | 2026-12-06 | o `checar.py versao` aceita uma cadeia de bumps, porque a branch de integração do grupo sobe a versão em dois commits e o PR #21 fica vermelho (Kauan, sessão do Claude Code, 2026-12-06) | nova 08 | +2h | — |

Total: 28h antes da CR1 → 30h depois da CR1.

## Ordem de execução

```
01 janela ─► 02 ci-testes ─┬─► 03 convencoes ─► 04 documentacao ─┐
                           ├─► 05 release ───────────────────────┴─► 06 lint
                           └─► 07 licenca-e-icone
03 convencoes ─► 08 cadeia-de-bumps
```

A 01 vem antes de tudo porque sem ela o CI nasce vermelho e nenhum PR do grupo passa
nos checks. A 02 cria o `ci.yml` e o `scripts/checar.py`, que as outras usam. A 06
vem depois da 04 e da 05 porque o lint confere os workflows delas.

Cada spec é uma branch a partir de `main` e um PR, em stack quando houver
dependência: a branch da spec N nasce da branch da spec de que ela depende, e o PR
usa essa branch como base.

### Ondas

| Onda | Em paralelo | Condição para começar |
|---|---|---|
| 1 | 01 | nenhuma |
| 2 | 02 | 01 pronta |
| 3 | 03 | 02 pronta |
| 4 | 04 | 03 pronta |
| 5 | 05 | 04 pronta (desce por tocar o `README.md` da 03 e da 04) |
| 6 | 06 | 04 e 05 prontas |
| 7 | 07 | 06 pronta (desce por tocar o `README.md` das anteriores) |
| 8 | 08 | 07 pronta (desce por tocar o `README.md` e o `testes/test_checar.py` das anteriores) |

Todas as specs da 02 em diante acrescentam um trecho à seção "Qualidade (CI)" do
`README.md`: por isso 05 e 07, que pelas dependências poderiam começar logo depois
da 02, saem uma de cada vez. O grupo é todo em sequência. A 07 vem depois da 06, e o
lint da 06 confere o `ci.yml` que a 07 muda no próprio PR dela.

A 08 entrou pela CR1, com as outras já na branch de integração `feat/dev-1-ci`. Ela
nasce dessa branch e o PR dela vai para ela, porque é o que deixa o PR #21 verde.

## Regras que valem para todas as specs

1. Nenhum passo chama LLM nem usa secret além do `GITHUB_TOKEN` (X1).
2. Actions fixadas por SHA com a versão em comentário (X2), e `permissions` mínimas
   (X3).
3. Todo workflow tem `concurrency` por workflow e ref, com
   `cancel-in-progress: true` nos de PR, e `timeout-minutes` em cada job.
4. Script novo vai em `scripts/`, só com a biblioteca padrão, com testes em
   `testes/` que chamam o script por `sys.executable` (como
   `testes/test_guarda_git.py:57`).
5. Mudança em `plugins/fluxo/**` sobe o `version` de
   `plugins/fluxo/.claude-plugin/plugin.json`, com `Bump X -> Y.` no corpo do
   commit.
6. O que cada workflow faz vai para a seção "Qualidade (CI)" do `README.md`; um
   comando novo de verificação local vai para "Comandos" do `.claude/CLAUDE.md` e
   para a `verificacao` do `.claude/fluxo.yml`.
7. Commits sem coautoria.

## Critério de pronto do conjunto

1. Um PR que só muda uma skill e não sobe a versão fica vermelho no
   `convencoes.yml`; com o bump e o `Bump X -> Y.`, fica verde.
2. Um PR com um teste quebrado, um `import yaml` no hook ou um `plugin.json`
   inválido fica vermelho no `ci.yml`.
3. O merge de um PR que sobe a versão cria a tag `fluxo--vX.Y.Z` e a release com as
   notas dos commits.
4. A `main` exige os checks do `ci.yml` e do `convencoes.yml`, e o
   `/fluxo:implementar` consegue fazer merge automático neste repositório.
5. Nenhum workflow usa secret além do `GITHUB_TOKEN`, e o `zizmor` não acusa nada.
