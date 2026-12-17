---
id: ui-03
tipo: feat
depende_de: [ui-01, ui-02]
estimativa_h: 4
status: aprovada
jira: DEV-13
toca: [plugins/fluxo/skills/ui/SKILL.md, plugins/fluxo/skills/iniciar/SKILL.md, plugins/fluxo/.claude-plugin/plugin.json, README.md, .claude/CLAUDE.md, .claude/rules/]
---

# Spec 03 — `/fluxo:ui` cria e mantém a pasta de UI do projeto

Comando novo: `/fluxo:ui [foco]`. Num projeto sem a pasta, ele explora o frontend,
propõe os docs numa mensagem e grava depois do ok. Se a pasta já existe, acrescenta
o que falta e aponta o que ficou para trás do código. Usa os modelos e o `ui.mjs`
da spec 01 e a base da spec 02. O `iniciar` passa a sugerir o comando.

## O problema

- Extrair o padrão de UI de um projeto é exploração. É preciso levantar os
  componentes compartilhados, os tokens, as telas que se repetem e as fontes que já
  existem. O notas-fiscais tem `backend/docs/superpowers/specs/*-ui-design.md`. O
  moda-em-foco-crm tem a receita de tela em
  `.claude/skills/novo-modulo/SKILL.md:40-50` e os componentes e tokens descritos em
  `frontend/CLAUDE.md:40-55`.
- O `iniciar` só configura e é rápido
  (`plugins/fluxo/skills/iniciar/SKILL.md:17-55`); não é o lugar disso (U9).
- A base diz o que vale em geral, e o projeto às vezes faz diferente. O
  moda-em-foco-crm mostra erro de carga em `toast`
  (`frontend/src/pages/leads/LeadsPage.tsx:114-115`), e a lista da base mostra o
  erro no lugar do conteúdo. Copiar a base sem olhar o código grava uma regra que o
  projeto não segue.

## Objetivo

Com `/fluxo:ui`, a pasta `ui:` do projeto nasce da base adaptada ao código dele, e
uma rodada nova a mantém em dia, sempre com a proposta aprovada antes de gravar.

## Desenho

### Entrada

- Lê `.claude/fluxo.yml`; sem ele, roda o `iniciar` antes. Com `ui:` vazio ou sem a
  chave, pergunta se o projeto tem interface. Se tiver, a proposta inclui gravar
  `ui: docs/ui` no `fluxo.yml`.
- O argumento opcional é um foco (`components`, `patterns/form`, uma pasta do
  frontend) e limita a rodada a ele.
- Lê o `CLAUDE.md` do projeto e os do frontend.

### Explorar

Com subagentes `Explore` em `haiku`, em paralelo, como no passo 1 do `specs`:
conclusões com `caminho:linha`, "não encontrado" em vez de chute e o caminho
conferido antes de citado. Uma pergunta por subagente:

- os tokens e o tema (cores, espaço, fonte, raio) e onde ficam;
- os componentes compartilhados: as variantes de cada um e dois usos;
- as telas que se repetem (lista, formulário, painel ou diálogo, vazio, carregando e
  erro), com a mais completa de cada tipo;
- o que já existe sobre UI: o `CLAUDE.md` do frontend, as skills e as regras do
  projeto, as specs de tela.

### Propor

Numa mensagem só, sem `AskUserQuestion`, como o passo 5 do `specs`:

- a pasta e os docs por seção, cada um com a origem (o doc da base, o componente ou
  a tela, com o caminho) e uma linha do que diz;
- onde a base e o projeto divergem, e qual vale. O padrão é o projeto;
- os componentes que ficam sem doc (usados num lugar só), com o porquê.

Espere o ok ou as mudanças antes de gravar.

### Gravar

- Copie a base e adapte. Os `paths:` passam a ser os do projeto, "Componentes" e
  `usa:` passam a citar os componentes dele, e "Referência" passa a apontar para a
  tela real. A regra que o projeto não segue, e que a proposta aprovada manda tirar,
  é reescrita ou removida.
- Um doc por componente aprovado, no modelo, com `codigo:` e "Exemplo" reais e o
  nome de U4.
- `guidelines/principles.md`: o que é o produto e para quem, o tom e as decisões de
  layout que se repetem (densidade, navegação, onde fica a ação principal), tirados
  do código e do `CLAUDE.md`. O que não deu para conferir fica marcado como
  suposição.
- O `README.md` no modelo.
- Rode `node "${CLAUDE_PLUGIN_ROOT}/skills/ui/ui.mjs" --check <ui>` e corrija até
  passar. Aviso que fica vai para o resumo, com o porquê.
- Grave só dentro da pasta `ui:` e, se a proposta incluiu, a chave no `fluxo.yml`.
  Nada no código.
- Sugira a branch `docs/ui` a partir de `git.base` e um PR
  `docs(ui): docs de UI do projeto`. O commit e o PR saem só se o usuário pedir.

### Rodada nova

Com a pasta já existente:

- Rode o `ui.mjs --check` primeiro.
- Compare o código com a pasta: componente compartilhado sem doc, `codigo:` que não
  existe mais ou cuja interface mudou, "Referência" que não existe mais, doc da base
  que o projeto não tem.
- A proposta traz só o que muda. Doc existente só é reescrito se estiver na
  proposta aprovada: a pasta é do projeto (U1).
- Branch `docs/ui-<AAAA-MM-DD>`.

### `iniciar`

Num projeto com interface sem a pasta, o resumo do `iniciar` sugere `/fluxo:ui`.

## Pontos de partida

- `plugins/fluxo/skills/specs/SKILL.md:38-68`: a exploração com `Explore` em `haiku`,
  que a skill segue.
- `plugins/fluxo/skills/specs/SKILL.md:113-127`: propor numa mensagem e esperar o ok.
- `plugins/fluxo/skills/iniciar/SKILL.md:88-98`: o resumo do `iniciar`, onde entra a
  sugestão.
- `frontend/src/components/primitives.tsx:17-207`, no notas-fiscais: dez primitivas
  num arquivo só, o caso dos docs com o nome do export.
- `frontend/src/components/shared/`, no moda-em-foco-crm: um componente por
  arquivo, o caso dos docs com o nome do arquivo.

## Fora de escopo

- O `ui:` nas specs: spec 04.
- O `implementar` e o `revisar`: spec 05.
- Apagar ou migrar as fontes antigas, como os `*-ui-design.md` do notas-fiscais. A
  skill as lê, e o que fazer com elas é do projeto.

## Critérios de aceite

- [ ] `plugins/fluxo/skills/ui/SKILL.md` tem `name: ui`. O `README.md` ganha a
      linha `/fluxo:ui` na tabela de comandos e o `.claude/CLAUDE.md` o item
      `` - `ui` ``. `checar.py skills` passa.
- [ ] A skill explora com `Explore` em `haiku`, em paralelo, e propõe numa mensagem,
      sem `AskUserQuestion`, antes de gravar qualquer arquivo.
- [ ] A proposta dá a origem de cada doc e mostra onde a base e o projeto divergem.
- [ ] A skill só grava dentro da pasta `ui:`, e a chave no `fluxo.yml` quando ela
      faltava. Ela roda o `ui.mjs --check` e só termina com ele sem erro.
- [ ] Numa pasta que já existe, a proposta traz só o que falta ou ficou para trás, e
      nenhum doc fora dela é reescrito.
- [ ] Commit e PR só a pedido, na branch `docs/ui` ou `docs/ui-<AAAA-MM-DD>`.
- [ ] O `iniciar` sugere `/fluxo:ui` num projeto com interface sem a pasta.
- [ ] Passo manual, descrito no PR: no notas-fiscais, `/fluxo:ui` propõe as
      guidelines e os patterns de lista, formulário e vazio, com referência em
      `ClientsListPage.tsx` e `ClientForm.tsx`, e um doc por primitiva usada em mais
      de uma tela. A pasta gravada passa no `ui.mjs --check`. Nada vai para o git
      do notas-fiscais sem o Kauan pedir.
- [ ] O `version` sobe, e a regra de `.claude/rules/` que descreve as skills ganha
      a `ui`.
