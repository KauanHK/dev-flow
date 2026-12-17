---
id: ui-02
tipo: feat
depende_de: [ui-01]
estimativa_h: 4
status: aprovada
jira: DEV-12
toca: [plugins/fluxo/skills/ui/base/, testes/ui.test.mjs, plugins/fluxo/.claude-plugin/plugin.json, .claude/rules/]
---

# Spec 02 — O plugin traz um ponto de partida de guidelines e patterns

Não muda comportamento: a base só passa a ser lida pela `/fluxo:ui`, na spec 03.
Esta spec segue os modelos da spec 01 e passa no `ui.mjs` dela.

## O problema

- Sem uma base, cada projeto começa do zero, e as regras de UI que já valem
  (`plugins/fluxo/padroes/fastapi-react/frontend.md:44-58`) não chegam à pasta dele.
- Os dois projetos não têm doc de UI, mas repetem os mesmos tipos de tela. A lista
  tem carregando, erro e vazio no notas-fiscais
  (`frontend/src/pages/clients/ClientsListPage.tsx:61-68`). O estado vazio tem duas
  variantes no moda-em-foco-crm (`frontend/src/pages/turmas/TurmasPage.tsx:189-191`,
  com `frontend/src/components/shared/EmptyState.tsx:12`). O painel fecha no clique
  fora (`frontend/src/components/invoices/EmissionPanel.tsx:168-176`, no
  notas-fiscais).
- Os stacks diferem. Uma base que cite `tokens.css`, `primitives.tsx` ou classes do
  Tailwind serve a um projeto e atrapalha o outro (U6).

## Objetivo

`plugins/fluxo/skills/ui/base/` é uma pasta de UI completa, que passa no
`ui.mjs --check`, sem nada de projeto, pronta para a `/fluxo:ui` copiar e adaptar.

## Desenho

### Arquivos

| Arquivo | O que diz |
|---|---|
| `README.md` | o índice, no modelo, com os seis docs |
| `guidelines/content.md` | o texto de UI está no idioma do produto; a opção diz o efeito (um select "1, 2, 3" vira o que cada um faz); o botão começa por um verbo; a mensagem de erro diz o que fazer; sem jargão técnico; número, moeda e data no formato do país |
| `guidelines/accessibility.md` | foco visível; tudo é alcançável pelo teclado; todo campo tem rótulo; contraste mínimo; ícone sozinho tem nome acessível; cor nunca é o único sinal; painel e diálogo prendem o foco e o devolvem ao gatilho |
| `guidelines/interaction.md` | a ação que daria erro não é oferecida: fica desabilitada, com o motivo; painel e diálogo fecham no Esc e no clique fora (no celular, no voltar) e não fecham com requisição em andamento; ação destrutiva pede confirmação e diz o que se perde; toda ação tem retorno, de sucesso ou de erro |
| `patterns/form.md` | rótulo acima do campo; obrigatório marcado; a validação do servidor é espelhada com o mesmo limite, e o servidor decide; o erro aparece junto do campo; enviar fica desabilitado durante o envio; o que foi digitado não se perde num erro |
| `patterns/list-screen.md` | cabeçalho com título e ação principal, filtros, conteúdo em tabela ou cartões, paginação; os estados carregando, erro, vazio sem filtro e vazio com filtro |
| `patterns/empty-state.md` | duas variantes: nada cadastrado (diz o que é e oferece criar) e nada com o filtro (oferece limpar o filtro) |

`principles.md` não entra. Os princípios são a identidade do produto, e a
`/fluxo:ui` os escreve com o projeto.

### As regras que vêm da camada `frontend`

| Regra em `frontend.md:44-58` | Vai para |
|---|---|
| textos de UI em português; a opção diz o que faz | `guidelines/content.md` |
| validação do backend espelhada no formulário, com o mesmo limite | `patterns/form.md` |
| enquanto carrega, não oferecer a ação; desabilitado, com o motivo | `guidelines/interaction.md` |
| painel e diálogo fecham no Esc e no clique fora, devolvem o foco, não fecham com requisição em andamento | `guidelines/interaction.md` e `guidelines/accessibility.md` |

As outras regras ficam na camada, porque são de código: erro pelo `code` do
`ApiError`, mensagem do backend, data em `AAAA-MM-DD` e comentários. A camada não
muda neste PR; a remoção é da spec 05 (U12).

### Sem stack e sem projeto (U6)

- O corpo fala de comportamento. Nenhum nome de componente, classe, token ou
  biblioteca. O que depende da plataforma diz as duas.
- O que a `/fluxo:ui` adapta fica como `<…>`: os `paths:` das guidelines (um glob
  de exemplo, `"<frontend>/**"`), a seção "Referência" dos patterns e os nomes em
  "Componentes", que dizem o papel ("botão primário", "campo com rótulo").
- Patterns sem `usa:`: a base não tem components.
- Cada guideline tem até 40 linhas de corpo.

### Teste

O `testes/ui.test.mjs` ganha um caso que roda o `checarUi` na base e espera zero
erros e zero avisos. A base não apodrece sem o teste reprovar.

## Pontos de partida

- `plugins/fluxo/padroes/fastapi-react/frontend.md:44-58`: as regras que a base
  recebe.
- `plugins/fluxo/skills/ui/modelos/`: os modelos que a spec 01 cria; cada doc da
  base segue o do seu tipo.
- `frontend/src/pages/clients/ClientsListPage.tsx:61-68`, no notas-fiscais: os três
  estados de uma lista.
- `frontend/src/pages/turmas/TurmasPage.tsx:189-191`, no moda-em-foco-crm: o vazio
  sem registros e o vazio com filtro.
- `frontend/src/components/invoices/EmissionPanel.tsx:168-176`, no notas-fiscais:
  painel com `role="dialog"` que fecha no clique fora.

## Fora de escopo

- Tirar as regras da camada `frontend`: spec 05.
- Docs de `components/` na base. Componente é do projeto e nasce do código dele, na
  `/fluxo:ui`.
- Copiar a base para um projeto: spec 03.

## Critérios de aceite

- [x] `ui.mjs --check plugins/fluxo/skills/ui/base` sai `0`, sem erro nem aviso
      (teste em `testes/ui.test.mjs`).
- [x] Cada regra da tabela "As regras que vêm da camada `frontend`" está no doc que
      a tabela indica.
- [x] Nenhum doc da base cita componente, classe, token, biblioteca, tela ou cliente.
      O que depende da plataforma traz a web e o celular.
- [x] `patterns/list-screen.md` cobre carregando, erro, vazio sem filtro e vazio com
      filtro, e o esboço em ASCII marca cabeçalho, filtros, conteúdo e paginação.
- [x] Cada guideline tem até 40 linhas de corpo.
- [x] `plugins/fluxo/padroes/fastapi-react/frontend.md` não muda neste PR.
- [x] `checar.py referencias` passa e o `estilo` não ganha aviso novo. O `version`
      sobe, e a regra de `.claude/rules/` que descreve as skills cita a base.
