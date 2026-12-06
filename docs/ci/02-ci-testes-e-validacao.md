---
id: ci-02
tipo: feat
depende_de: [ci-01]
estimativa_h: 6
status: aprovada
jira: DEV-3
toca: [.github/workflows/ci.yml, scripts/checar.py, testes/test_checar.py, .claude/fluxo.yml, README.md, .claude/CLAUDE.md]
---

# Spec 02 — CI com testes em matriz, validação do plugin e só biblioteca padrão

Todo PR e todo push na `main` rodam a suíte em mais de uma versão de Python, Node e
fuso, validam o manifesto e os componentes do plugin e barram dependência fora da
biblioteca padrão. Usa a suíte verde da spec 01.

## O problema

Não há `.github/`: nada roda sozinho, e os três comandos de `verificacao`
(`.claude/fluxo.yml:26`) dependem de alguém lembrar. A regra "só biblioteca padrão"
existe só no `.claude/CLAUDE.md`. O `/fluxo:implementar` não faz merge sem checks,
então o merge automático não funciona neste repositório.

## Objetivo

Um `ci.yml` com os checks que a `main` passa a exigir, e um `scripts/checar.py` que
as próximas specs ampliam.

## Desenho

### `scripts/checar.py`

- CLI com `argparse` e subcomandos; cada um imprime `erro:`/`aviso:` com
  `caminho:linha` e sai com 1 se houver erro. Esta spec cria o subcomando `stdlib`.
- `stdlib`: lê com `ast` os imports de `plugins/fluxo/hooks/*.py`,
  `plugins/fluxo/skills/**/*.py` e `scripts/*.py`, e erra no módulo de topo que não
  está em `sys.stdlib_module_names`. Lê com regex os `import … from '…'`, os
  `import('…')` e os `require('…')` de `plugins/fluxo/**/*.mjs` e `*.js`, e erra no
  especificador que não começa com `node:` nem com `.`.
- Entra na `verificacao` do `.claude/fluxo.yml` como `python3 scripts/checar.py
  stdlib`.

### `.github/workflows/ci.yml`

- Gatilhos: `pull_request` e `push` na `main`.
- Job `testes`, com matriz por `include`:

  | SO | Python | Node | TZ |
  |---|---|---|---|
  | ubuntu-latest | 3.11 | 22 | America/Sao_Paulo |
  | ubuntu-latest | 3.14 | 26 | UTC |
  | macos-latest | 3.14 | 26 | America/Sao_Paulo |

  Roda os comandos da `verificacao`, com o `TZ` no `env` do job. `fail-fast: false`.
- Job `plugin`: instala o CLI com `npm i -g @anthropic-ai/claude-code@2.1.337`
  (X7) e roda `claude plugin validate .` e `claude plugin validate plugins/fluxo`.
  Sem `ANTHROPIC_API_KEY` nem login.
- Os nomes dos jobs são estáveis (`testes (…)`, `plugin`), porque a proteção da
  `main` os cita.

### Proteção da `main`

A seção "Qualidade (CI)" do `README.md` traz o comando `gh api -X PUT
repos/{owner}/{repo}/branches/main/protection` com os checks exigidos e
`enforce_admins: false`, para o dono ainda dar push direto numa emergência. Quem
aplica é o usuário, depois do merge: mudar a configuração do repositório não é
tarefa do implementador.

## Pontos de partida

- `.claude/fluxo.yml:26`: os comandos de `verificacao`.
- `plugins/fluxo/hooks/guarda-git.py:27`: imports do hook, só biblioteca padrão.
- `plugins/fluxo/skills/specs/specs.mjs:26`: imports `node:*`.
- `testes/test_guarda_git.py:57`: chamar o script por `sys.executable`.
- `README.md:230`: seção do hook; a "Qualidade (CI)" entra antes de "Próximos
  passos" (`README.md:263`).
- `.claude/CLAUDE.md:16`: "Comandos", que ganha o `checar.py`, e a frase "Não há
  build nem lint", que passa a citar o CI.

## Fora de escopo

- Os checks de convenção (specs 03 e 04), o release (05), o lint dos workflows e o
  semanal (06) e o perfil `directory` do validate (07).
- Aplicar a proteção da `main`: fica com o usuário.

## Critérios de aceite

- [ ] `python3 scripts/checar.py stdlib` sai com 0 no repositório atual.
- [ ] Com um `import yaml` num arquivo de `plugins/fluxo/hooks/`, sai com 1 e cita
      `caminho:linha` (teste em `testes/test_checar.py`).
- [ ] Com `import x from "lodash"` num `.mjs` do plugin, sai com 1; com
      `"node:fs"` ou `"./a.mjs"`, sai com 0 (teste).
- [ ] O `ci.yml` roda nos três casos da matriz, com o `TZ` de cada um, e o job
      `plugin` valida o marketplace e o plugin.
- [ ] Nenhum passo usa secret além do `GITHUB_TOKEN`; actions fixadas por SHA;
      `permissions: contents: read`.
- [ ] A `verificacao` do `.claude/fluxo.yml`, os "Comandos" do `.claude/CLAUDE.md`
      e o `README.md` citam o `checar.py stdlib`, e o `README.md` traz o comando da
      proteção da `main`.

## Nota para a implementação

- `node --test testes/` acha `testes/specs.test.mjs` no Node 22, que passou a tratar
  o argumento como glob? Não deu para conferir localmente (Node 26). Se não achar, o
  comando vira `node --test testes/*.test.mjs` na `verificacao`, no `ci.yml` e nos
  "Comandos" do `.claude/CLAUDE.md`. Responde quem implementa, rodando no CI.
