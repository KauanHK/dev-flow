---
id: ui-05
tipo: feat
depende_de: [ui-01, ui-04]
estimativa_h: 6
status: aprovada
jira: DEV-15
toca: [plugins/fluxo/skills/implementar/SKILL.md, plugins/fluxo/skills/revisar/SKILL.md, plugins/fluxo/agents/implementador.md, plugins/fluxo/agents/corretor.md, plugins/fluxo/agents/revisor.md, plugins/fluxo/padroes/fastapi-react/frontend.md, plugins/fluxo/padroes/README.md, plugins/fluxo/.claude-plugin/plugin.json, README.md, .claude/rules/]
---

# Spec 05 — Implementador e revisor seguem os docs de UI da etapa

O que muda para quem usa:

- A etapa que toca a interface recebe as guidelines que a cobrem, os docs do `ui:`
  da spec e os dos componentes que ela mexe.
- O revisor confere o diff contra os mesmos docs e cobra o doc que ficou para trás.
- As regras de UI saem da camada `frontend` do perfil `fastapi-react`.

Usa o `ui:` da spec e o `--ui` do check (spec 04) e o `ui.mjs` (spec 01). Projeto
sem `ui:` não muda.

## O problema

- O passo 8 do `implementar` monta só as camadas do perfil e as regras de
  `.claude/rules/` (`plugins/fluxo/skills/implementar/SKILL.md:336-349`). O
  `revisar` faz o mesmo pelo diff (`plugins/fluxo/skills/revisar/SKILL.md:70-84`).
  Doc de UI não chega a ninguém.
- O `implementar` roda o check sem `--ui`
  (`plugins/fluxo/skills/implementar/SKILL.md:54`).
- O revisor só trata como achado a convenção do `CLAUDE.md`, de `.claude/rules/` ou
  de uma camada (`plugins/fluxo/agents/revisor.md:32-35`).
- As regras de UI da camada (`plugins/fluxo/padroes/fastapi-react/frontend.md:44-58`)
  estão também na base da spec 02. Num projeto com a pasta, o implementador leria a
  mesma regra duas vezes, e um dia as duas versões divergiriam (U12).

## Objetivo

Cada etapa de UI lê só os docs de UI que a cobrem, a revisão cobra a tela que foge
do pattern e o doc que não acompanhou o código, e cada regra de UI existe num lugar
só.

## Desenho

### Docs de UI da etapa (U8)

No passo 8 do `implementar`, depois de "Padrões da etapa", vem "Docs de UI da
etapa". Ele vale só com `ui:` no `fluxo.yml` e a pasta existente. A etapa de UI é
a que tem algum arquivo coberto pelos `paths:` de uma guideline. Os docs são:

1. as guidelines cujos `paths:` cobrem algum arquivo da etapa;
2. numa etapa de UI, os itens do `ui:` da spec mais o `usa:` de cada um, só um
   nível;
3. os components cujo `codigo:` a etapa toca;
4. numa etapa que cria um doc de UI (ele está no `toca`), o modelo do tipo em
   `${CLAUDE_PLUGIN_ROOT}/skills/ui/modelos/`.

- Sem a chave, ou com ela vazia, não há docs de UI e não há aviso. Se a pasta
  configurada não existe, o relatório avisa uma vez, cita a `/fluxo:ui` e a spec
  segue sem docs. O mesmo aviso sai numa etapa que toca a camada `frontend` do
  perfil num projeto sem `ui:`, porque as regras de UI saíram da camada.
- Precedência: os docs de UI são regra do projeto e, onde divergem do padrão do
  plugin, valem eles. A spec vale mais que eles. Se a spec muda um pattern, o doc
  dele está no `toca`.
- O prompt do implementador lista os docs de UI à parte dos padrões. O corretor
  recebe os docs de UI dos arquivos dos achados, montados da mesma forma.
- O check do passo 2 recebe `--ui <ui>` quando a chave está no `fluxo.yml`.

### `revisar`

- Passo 2: a mesma lista, com os arquivos do diff no lugar dos da etapa e o `ui:`
  da spec.
- Passo 3, item novo **UI**, depois das regras do grupo e do projeto:
  - tela ou componente do diff que foge do pattern ou do doc citado (layout,
    estados, componente trocado) é `bloqueia`, com o doc citado. Se o desvio é bom
    e o doc foi atualizado no mesmo PR, não é achado (U10);
  - componente reutilizável novo sem doc é `ajuste`. Reutilizável é o que está
    na pasta de componentes compartilhados ou é usado em mais de um lugar;
  - arquivo de um `codigo:` que mudou a interface (props, variantes, estados) sem
    o doc acompanhar é `ajuste`;
  - diff que toca a pasta `ui:`: rode `node <plugin>/skills/ui/ui.mjs --check <ui>`
    na branch. Erro é `ajuste`.
- Diferente do padrão do plugin, o doc de UI é do projeto: o código que foge dele é
  achado, não `nota`.

### Agentes

- `implementador.md`, item 2: lê também os docs de UI do prompt. As guidelines
  valem para a etapa inteira, o pattern dá o layout e os estados, e o doc do
  componente dá a variante. Componente reutilizável novo ganha doc pelo modelo, e
  mudança na interface de um componente com doc atualiza o doc.
- `corretor.md`, item 1: lê também os docs de UI do prompt.
- `revisor.md`: convenção escrita num doc de UI do projeto é achado.

### Camada `frontend` (U12)

- Saem de `frontend.md:44-58` as regras que a spec 02 levou para a base: texto de
  UI, validação espelhada, não oferecer a ação e o fechamento de painel e diálogo.
- Ficam o erro pelo `code` do `ApiError`, a mensagem do backend, a data em
  `AAAA-MM-DD` e os comentários.
- Entra uma linha: "As regras de UI (texto, estados, acessibilidade, layout) ficam
  na pasta `ui:` do projeto; a `/fluxo:ui` a cria."
- `padroes/README.md`, em "Acrescentar um perfil ou uma camada": regra de UI não
  entra num perfil, vai para a pasta `ui:` do projeto.

## Pontos de partida

- `plugins/fluxo/skills/implementar/SKILL.md:336-349`: "Padrões da etapa", ao lado
  do qual entram os docs de UI.
- `plugins/fluxo/skills/implementar/SKILL.md:375-379`: o prompt do implementador.
- `plugins/fluxo/skills/implementar/SKILL.md:406-410` e `:450-455`: o que o
  corretor recebe na verificação e na correção.
- `plugins/fluxo/skills/implementar/SKILL.md:54`: o check do passo 2.
- `plugins/fluxo/skills/revisar/SKILL.md:70-84`, `:104-108` e `:157-161`: os
  padrões do diff, a regra do padrão do plugin que vira `nota` e as severidades.
- `plugins/fluxo/agents/implementador.md:14-22`,
  `plugins/fluxo/agents/corretor.md:15-17` e
  `plugins/fluxo/agents/revisor.md:32-35`: onde cada agente lê os padrões.
- `plugins/fluxo/padroes/fastapi-react/frontend.md:44-58`: as regras que saem.
- `plugins/fluxo/padroes/README.md:42-53`: a seção que ganha a regra de UI.

## Fora de escopo

- Criar ou corrigir a pasta de UI de um projeto: é a `/fluxo:ui`.
- Uma checagem automática de que a tela segue o pattern. Quem confere é o revisor,
  pelo diff e pelo doc.

## Critérios de aceite

- [ ] O passo 8 do `implementar` monta os docs de UI da etapa pelas quatro regras
      do Desenho, e o prompt do implementador os lista à parte dos padrões.
- [ ] Uma etapa sem arquivo coberto por guideline e sem `codigo:` tocado não recebe
      doc de UI.
- [ ] O corretor recebe os docs de UI dos arquivos dos achados.
- [ ] O check do passo 2 roda com `--ui` quando `ui:` está no `fluxo.yml`.
- [ ] Projeto sem `ui:`: o diff do `implementar` e do `revisar` só acrescenta
      trechos condicionados à chave, e os testes que já existem passam sem mudança.
- [ ] Pasta configurada que não existe: um aviso no relatório, e a spec segue.
- [ ] O `revisar` monta a mesma lista pelo diff e classifica assim: tela fora do
      pattern ou do doc citado é `bloqueia`; componente reutilizável novo sem doc,
      doc de componente desatualizado e `ui.mjs` com erro são `ajuste`.
- [ ] `implementador.md`, `corretor.md` e `revisor.md` citam os docs de UI.
- [ ] `frontend.md` não tem mais as regras que a spec 02 levou para a base e aponta
      para a pasta `ui:`. O `padroes/README.md` diz que regra de UI não entra em
      perfil.
- [ ] O `version` sobe. As linhas do `/fluxo:implementar` e do `/fluxo:revisar` e as
      regras do `README.md` falam dos docs de UI, e a regra de `.claude/rules/` que
      descreve as skills também.
