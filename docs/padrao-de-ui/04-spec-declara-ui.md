---
id: ui-04
tipo: feat
depende_de: [ui-01]
estimativa_h: 4
status: aprovada
jira: DEV-14
toca: [plugins/fluxo/skills/specs/modelos/spec.md, plugins/fluxo/skills/specs/specs.mjs, testes/specs.test.mjs, plugins/fluxo/skills/specs/SKILL.md, plugins/fluxo/.claude-plugin/plugin.json, README.md, .claude/rules/]
---

# Spec 04 — A spec declara os docs de UI que segue, e o check confere

Uma spec que mexe em tela ganha `ui: [patterns/list-screen, components/Dialog]` no
frontmatter. `specs.mjs --check --ui <pasta>` confere que cada item existe, e o
`Explore` de UI do `specs` lê o índice antes do código. Sem `--ui` e sem `ui:` na
spec, a saída é a de hoje. Usa a convenção da spec 01.

## O problema

- O subagente de UI do `specs` redescobre no código, a cada grupo, as telas e os
  componentes a seguir (`plugins/fluxo/skills/specs/SKILL.md:52`).
- A spec não tem onde dizer o pattern que segue
  (`plugins/fluxo/skills/specs/modelos/spec.md:1-9`), e o implementador não tem
  como saber.
- O `specs.mjs` aceita chave desconhecida em silêncio
  (`plugins/fluxo/skills/specs/specs.mjs:147-176`). Ele também não sabe onde fica a
  pasta de UI, porque não lê o `fluxo.yml` (`:507-523`).
- Com `specs.dir: docs` e `ui: docs/ui`, um grupo com o tema `ui` cairia dentro da
  pasta de UI. O `specs` confere só se o tema já é um grupo
  (`plugins/fluxo/skills/specs/SKILL.md:15-21`).

## Objetivo

A spec diz os docs de UI que segue, um item que não existe é erro no gate, e quem
escreve a spec parte do índice da pasta.

## Desenho

### Frontmatter

- No modelo de spec, depois de `toca`:
  `ui: []  # docs de UI que a spec segue: [patterns/list-screen, components/Dialog]`.
  O item é o caminho relativo à pasta `ui:`, sem `.md` (U4).
- Só `patterns/` e `components/`. As guidelines entram pelos `paths:` (U8).
- A chave é opcional: spec sem `ui:` vale como `[]`, e ela não entra nas
  obrigatórias (`specs.mjs:149`), por causa das specs antigas.

### `specs.mjs`

- Opção `--ui <pasta>`, relativa à raiz do repositório, passada a
  `checar(pasta, { ui })`.
- `ui` entra na lista da linha 78: vazia, continua lista.
- Para cada spec do grupo que não está cancelada:
  - item que não começa por `patterns/` nem `components/`: com `guidelines/`, aviso
    ("as guidelines entram pelos `paths:`"); outro, erro;
  - item cujo `<ui>/<item>.md` não existe e não está no `toca` da spec: erro
    `` ui "<item>" não existe em <ui> ``. O doc que a própria spec cria está no
    `toca` e passa (U11);
  - `ui:` com itens e sem `--ui`: aviso "`ui` não conferido: falta `--ui`".
- O `--self-check` ganha um grupo com `ui:` bom e um ruim.

### `SKILL.md` do `specs`

- Passo 1: lê `ui:` do `fluxo.yml`. A pergunta de UI do `Explore` (`:52`) começa
  pelo `<ui>/README.md` e pelos docs que ele indica, e vai ao código depois. Sem
  pasta, a pergunta fica como hoje.
- Antes dos dois modos: um tema cuja pasta `<specs.dir>/<tema>` é a pasta `ui:`, ou
  fica dentro dela, é recusado, e a skill pede outro tema.
- Passo 3: spec que mexe em tela declara `ui:`. Se ela precisa de um componente ou
  pattern novo, cria o doc pelo modelo de `${CLAUDE_PLUGIN_ROOT}/skills/ui/modelos/`
  e põe o doc e o `<ui>/README.md` no `toca` (U11). A regra das ondas já separa as
  duas specs que criam docs.
- Passo 7: com `ui:` no `fluxo.yml`, o check roda com `--ui <ui>`.

## Pontos de partida

- `plugins/fluxo/skills/specs/specs.mjs:76-81`: a lista vazia que vira `""`.
- `plugins/fluxo/skills/specs/specs.mjs:147-176`: `validarSpec`, onde a lista é
  lida.
- `plugins/fluxo/skills/specs/specs.mjs:257-275`: `checar`, que valida o corpo só
  das specs do grupo; a conferência do `ui:` segue o mesmo corte.
- `plugins/fluxo/skills/specs/specs.mjs:428-505` e `:507-523`: o `--self-check` e
  as opções.
- `testes/specs.test.mjs:27-46` e `:152-160`: o helper `grupo` e a chamada pela
  linha de comando.
- `plugins/fluxo/skills/specs/modelos/spec.md:1-9`: o frontmatter do modelo.
- `plugins/fluxo/skills/specs/SKILL.md:15-21`, `:52`, `:76-98` e `:150-157`: os dois
  modos, a pergunta de UI, a quebra e o gate.

## Fora de escopo

- O `implementar` passando `--ui` e lendo o `ui:` da spec: spec 05.
- Validar o conteúdo dos docs de UI: é o `ui.mjs` da spec 01.

## Critérios de aceite

- [ ] O modelo de spec tem `ui: []` com o comentário.
- [ ] Com `ui: [patterns/list-screen]`, `--check --ui docs/ui` passa quando o arquivo
      existe e dá uma linha de erro quando não existe (testes em
      `testes/specs.test.mjs`).
- [ ] Um item que não existe mas cujo `docs/ui/<item>.md` está no `toca` passa
      (teste).
- [ ] Item `guidelines/x` é aviso e item `outra/x` é erro (testes).
- [ ] `ui:` com itens e sem `--ui` dá aviso. Spec cancelada não é conferida (teste).
- [ ] Spec sem `ui:` e check sem `--ui` dão a saída de hoje: os testes que já
      existem passam sem mudança.
- [ ] O `--self-check` tem os casos novos e passa.
- [ ] No `SKILL.md` do `specs`, o `Explore` de UI lê o índice primeiro. A spec
      declara `ui:` e cria o doc novo, com ele e o README no `toca`. O gate passa
      `--ui`, e o tema que cai na pasta de UI é recusado.
- [ ] O `version` sobe. A linha do `/fluxo:specs` no `README.md` e a regra de
      `.claude/rules/` que descreve o `specs` falam do `ui:`.
