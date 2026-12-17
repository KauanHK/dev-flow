---
id: ui-01
tipo: feat
depende_de: []
estimativa_h: 6
status: aprovada
jira: DEV-11
toca: [plugins/fluxo/skills/ui/modelos/, plugins/fluxo/skills/ui/ui.mjs, testes/ui.test.mjs, plugins/fluxo/skills/iniciar/SKILL.md, plugins/fluxo/skills/iniciar/fluxo.yml, scripts/checar.py, testes/test_checar.py, plugins/fluxo/.claude-plugin/plugin.json, README.md, .claude/CLAUDE.md, .claude/rules/]
---

# Spec 01 — A pasta de UI tem chave no `fluxo.yml`, modelos e validador

O `iniciar` passa a gravar a chave `ui:` no `fluxo.yml`. As outras skills não
mudam. A spec entrega a convenção (U2 a U5), os modelos de cada tipo de doc e o
`ui.mjs` (U7), que as specs 02 a 05 usam.

## O problema

- Não existe lugar para a UI do projeto. As regras de UI estão na camada
  `frontend` do perfil, junto com a estrutura do código
  (`plugins/fluxo/padroes/fastapi-react/frontend.md:44-58`), e valem igual para todo
  projeto do perfil.
- O modelo do `fluxo.yml` não tem chave para a pasta
  (`plugins/fluxo/skills/iniciar/fluxo.yml:25-26`), e o `iniciar` não a procura
  (`plugins/fluxo/skills/iniciar/SKILL.md:35-53`).
- Uma pasta de docs não se confere sozinha. O índice esquece um arquivo, o `usa:`
  aponta para um doc renomeado, o `codigo:` aponta para um componente que mudou de
  lugar.
- O `checar.py referencias` reprova `docs/ui/…` entre crases nos `.md` do plugin
  (`INICIOS_DA_RAIZ` e `EXCECOES_REFERENCIAS` em `scripts/checar.py`).

## Objetivo

O modelo do `fluxo.yml` e o `iniciar` conhecem a chave `ui:`, o plugin traz um
modelo por tipo de doc, e o `ui.mjs --check <pasta>` diz se uma pasta de UI segue a
convenção.

## Desenho

### Chave `ui:` (U2)

- No modelo do `fluxo.yml`, logo depois de `specs:`:
  `ui: docs/ui  # docs de UI do projeto (/fluxo:ui); vazio = projeto sem interface`.
- No `iniciar`, um item **UI:** depois de **Specs:**:
  - com `docs/ui/README.md`, `ui: docs/ui`;
  - com outra pasta que tem `README.md` e uma de `guidelines/`, `patterns/` ou
    `components/`, proponha essa pasta;
  - sem pasta e com interface (`package.json` com React, Vue, Svelte ou Angular;
    `pubspec.yaml`; `app.json` do Expo), `ui: docs/ui` e o aviso de que a pasta
    ainda não existe;
  - sem interface, vazio.
- Um `fluxo.yml` antigo sem a chave cai na regra que o `iniciar` já tem para chave
  que falta (`plugins/fluxo/skills/iniciar/SKILL.md:13-15`). O passo 3 marca no fim
  da linha que `ui:` vazio é projeto sem interface.

### Modelos (U3 a U5)

Em `plugins/fluxo/skills/ui/modelos/`, um arquivo por tipo. O que o projeto
preenche fica como `<…>`.

| Modelo | Frontmatter | Seções `##`, nesta ordem |
|---|---|---|
| `README.md` | — | `Guidelines`, `Patterns`, `Components`, cada uma com a tabela `\| Arquivo \| Quando ler \|` e o arquivo como link relativo |
| `guideline.md` | `descricao`, `paths` | `Regras`: regras curtas em lista, uma por item |
| `pattern.md` | `descricao`, `usa` | `Problema`, `Layout` (esboço em ASCII com as regiões da tela), `Comportamento` (carregando, vazio, erro, sucesso), `Componentes`, `Referência` (a tela do projeto que segue o pattern, `caminho:linha`) |
| `component.md` | `descricao`, `codigo` | `Quando usar`, `Quando não usar`, `Variantes`, `Estados`, `Acessibilidade`, `Texto`, `Exemplo` (um uso real, `caminho:linha`) |

No topo, o README do modelo diz em uma frase o que a pasta é e que o agente lê o
índice antes dos docs.

### `ui.mjs` (U7)

- Em `plugins/fluxo/skills/ui/ui.mjs`, Node só com biblioteca padrão. Ele importa
  `lerFrontmatter` e `lerSecoes` de `../specs/specs.mjs` e roda da raiz do
  repositório, como o `specs.mjs`.
- `--check <pasta>` faz a conferência. Sem argumento, mostra o uso e sai `2`. A
  saída tem o formato da do `specs.mjs` (`ERROS`, `AVISOS` e, sem erro,
  `UI <pasta>: ok` com o número de docs por seção). Sai `1` com erro e `0` sem erro.
- Exporta `checarUi(pasta, { raiz })`, que devolve `{ erros, avisos, docs }`. Cada
  item de `docs` traz o caminho sem `.md`, o tipo e o frontmatter lido. É o que os
  testes usam.
- **Erro:**
  - pasta sem `README.md`;
  - doc em `guidelines/`, `patterns/` ou `components/` sem frontmatter ou sem
    `descricao`;
  - guideline sem `paths:`, ou com a lista vazia;
  - component sem `codigo:`, ou com um caminho que não existe a partir da raiz;
  - item de `usa:` que não é o caminho, sem `.md`, de um doc que existe;
  - doc que o README não cita, doc citado duas vezes, ou link do README para um
    arquivo que não existe.
- **Aviso:**
  - chave de frontmatter fora das do tipo;
  - seção do modelo que falta ou está fora de ordem (o projeto pode adaptar);
  - guideline com mais de 40 linhas de corpo (ela entra em toda etapa de UI);
  - nome de guideline ou pattern fora do kebab-case (U4);
  - `.md` fora das três pastas e do README, ou subpasta desconhecida.

### `checar.py`

`docs/ui/` entra em `EXCECOES_REFERENCIAS` (`scripts/checar.py`), com uma linha no
comentário, como o `docs/nfse/`. É o caminho padrão que as skills citam, e ele
fica no projeto consumidor, não neste repositório.

## Pontos de partida

- `plugins/fluxo/skills/specs/specs.mjs:50-83`: `lerFrontmatter`, com lista inline
  e em bloco. Na linha 78, uma lista vazia vira `""`, e `comoLista` (`:89-92`)
  devolve a lista.
- `plugins/fluxo/skills/specs/specs.mjs:179`: `lerSecoes`, para conferir as seções
  do modelo.
- `plugins/fluxo/skills/specs/specs.mjs:388` e `:507-523`: o formato da saída e a
  leitura das opções, que o `ui.mjs` segue.
- `testes/specs.test.mjs:19-46`: diretório temporário e helper que monta um grupo,
  o modelo do `testes/ui.test.mjs`.
- `plugins/fluxo/skills/iniciar/SKILL.md:35-38`: o item **Specs:**, ao lado do qual
  entra o **UI:**.
- `plugins/fluxo/skills/iniciar/SKILL.md:88-98`: o passo 3, com as notas no fim da
  linha.
- `plugins/fluxo/padroes/fastapi-react/frontend.md:1-8`: o `paths:` que a
  guideline copia.
- `scripts/checar.py`, `EXCECOES_REFERENCIAS` e o comentário acima dela: as
  exceções do `referencias`.

## Fora de escopo

- O ponto de partida com os docs: spec 02.
- A skill que cria a pasta: spec 03.
- O `ui:` da spec e o `--ui` do `specs.mjs`: spec 04.
- O `implementar` e o `revisar` lendo os docs: spec 05.

## Critérios de aceite

- [x] O modelo do `fluxo.yml` tem `ui: docs/ui` com o comentário. O `iniciar` grava
      `docs/ui` com `docs/ui/README.md`. Num projeto com interface sem a pasta,
      grava `docs/ui` e avisa. Sem interface, grava vazio.
- [x] Os quatro modelos existem em `plugins/fluxo/skills/ui/modelos/`, com o
      frontmatter e as seções da tabela do Desenho.
- [x] `ui.mjs --check` aceita uma pasta montada com os modelos preenchidos e sai `0`
      (teste em `testes/ui.test.mjs`).
- [x] `ui.mjs --check` recusa cada um destes casos com uma linha de erro e sai `1`:
      sem README, doc sem `descricao`, guideline sem `paths:`, component com
      `codigo:` que não existe, `usa:` para doc que não existe, doc fora do índice,
      doc citado duas vezes e link do índice para arquivo que não existe (testes).
- [x] Avisa sem reprovar: chave desconhecida, seção do modelo faltando, guideline
      com 41 linhas de corpo, pattern em snake_case (testes).
- [x] Sem argumentos, `ui.mjs` mostra o uso e sai `2`.
- [x] `checar.py referencias` aceita `` `docs/ui/README.md` `` num `.md` do plugin,
      com teste em `testes/test_checar.py`, e `checar.py stdlib` passa com o
      `ui.mjs`.
- [x] Os testes que já existem passam sem mudança.
- [x] O `version` sobe. O `README.md` e a regra de `.claude/rules/` que descreve
      as skills falam da chave `ui:` e do `ui.mjs`, e o `.claude/CLAUDE.md` só
      ganha o comando do `ui.mjs` na seção "Comandos".
