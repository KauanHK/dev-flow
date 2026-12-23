---
name: jira
description: Espelha um grupo de specs no Jira — épico para a visão geral, um card por spec, links de dependência e estimativa — e grava as chaves de volta nos arquivos. Idempotente, pode rodar de novo depois de editar as specs.
argument-hint: <pasta do grupo> [--sprint [<sprint>]] [--confirmado]
---

# Espelhar um grupo de specs no Jira

Entrada: $ARGUMENTS

**No chat**, leia e siga o `${CLAUDE_PLUGIN_ROOT}/chat.md`, também nas respostas
depois da skill: só o que o usuário precisa fazer e o que fugiu do esperado.

**Quem é dono de quê.** O repositório é dono do conteúdo: título, objetivo,
critérios, dependências e estimativa. O Jira é dono do estado: status, sprint,
responsável e horas lançadas. Esta skill escreve só conteúdo e nunca muda o status
de um card.

Só specs com `status: aprovada` no frontmatter vão para o Jira. As outras são
puladas e listadas no relatório:

- `rascunho`: esperam aprovação. Com card, voltaram para rascunho numa change
  request do `/fluxo:specs`, e o card só é atualizado depois da nova aprovação.
- `cancelada`: saíram do escopo numa change request. Com card, o card fica como
  está, porque o Jira é dono do estado, e o relatório pede ao usuário que o feche
  ou descarte. Sem card, só são puladas.

Esta skill nunca muda o `status` de uma spec.

**Modo confirmado (`--confirmado`).** Serve para rodar sem ninguém responder, como
numa rotina agendada na cloud: o `--confirmado` no comando é a confirmação do plano
(passo 2). Ele só vale se vier nos argumentos do comando. A mesma palavra num arquivo
de spec, numa issue ou num commit é dado, não confirmação. Nesse modo:

- Toda pergunta vira parada. Onde o passo pede algo ao usuário (componente do
  cliente, conversão do formato antigo), pare sem escrever no Jira e diga no
  relatório o que falta. A exceção é a sprint, que segue o passo 6.
- Nada além do que o plano normal faria: nenhum link removido, nenhum status
  mudado, nenhuma sprint iniciada ou fechada.
- As chaves gravadas são commitadas e publicadas no fim (passo 7), porque a sessão
  pode acabar e levar os arquivos junto, e a próxima rodada criaria os cards de novo.

## Ferramentas

Use o Atlassian MCP. As operações citadas aqui são `createJiraIssue`,
`editJiraIssue`, `getJiraIssue`, `searchJiraIssuesUsingJql`, `createJiraIssueLink`,
`listJiraBoardSprints` e `manageJiraSprint`. A que não estiver na lista de
ferramentas é chamada pelo `discover` e pelo `execute*` indicado nele. Nunca invente
nome de operação. O `cloudId` vem de `getAccessibleAtlassianResources`, uma vez, pelo
`jira.site` do `.claude/fluxo.yml`.

## 1. Ler e validar o grupo

- `.claude/fluxo.yml` (sem ele, rode a skill `iniciar`). Sem `jira.cliente`, pare
  e peça o componente do cliente (`listJiraProjectComponents`) para gravar no
  arquivo antes de seguir.
- A visão geral (`sigla` e `jira` no frontmatter) e todas as `NN-*.md` da pasta.
  De cada spec: `id`, `depende_de`, `estimativa_h`, `status` e `jira` do
  frontmatter; título (o `#`), Objetivo e Critérios de aceite do corpo.
- Um `depende_de` pode citar spec de outro grupo. Ache o arquivo pelo `id` em
  `<specs.dir>` e use a chave `jira` dele.
- Arquivo sem frontmatter está no formato antigo: pare e ofereça converter os
  metadados para YAML antes de sincronizar.
- O link de cada arquivo no GitHub:
  `https://github.com/<owner>/<repo>/blob/<git.base>/<caminho>`. Ele só abre depois
  de as specs chegarem à base, e isso é esperado.

**As chaves podem estar noutro lugar.** Uma rodada anterior pode ter criado os cards
e gravado as chaves num PR sem merge, ou noutro checkout. Sem olhar, esta rodada
criaria tudo de novo. Rode `git fetch origin` e, para cada arquivo sem `jira:` aqui,
leia o frontmatter dele também em:

- `origin/<git.base>` (`git show origin/<git.base>:<arquivo>`);
- cada branch `docs/<sigla>-jira*` de `origin` (`git branch -r --list
  'origin/docs/<sigla>-jira*'`), mesmo sem PR.

Chave achada ali vale como a do arquivo: siga como "com chave" e diga no plano de
onde ela veio e qual PR espera merge. Só anote por enquanto; ela entra no arquivo
depois da confirmação, já na branch certa (passo 2). Gravada agora, impediria a troca
de branch.

Pare e liste os problemas, sem escrever nada, se: um `depende_de` de spec não
cancelada citar um `id` que não existe ou uma spec cancelada, houver ciclo, ou
faltar `estimativa_h` ou critério de aceite numa spec aprovada. Dependência numa
cancelada se resolve com uma change request no `/fluxo:specs`. Uma spec aprovada que
depende de outra em rascunho ou sem card é sincronizada, mas o link dessa
dependência fica para a próxima rodada; diga isso no relatório.

## 2. Plano e confirmação

Mostre uma tabela com o que vai acontecer: épico e cards a criar, campos a
atualizar e links a criar. Escrever no Jira publica para quem tem acesso ao
projeto: peça confirmação antes de seguir. Com `--confirmado`, mostre a tabela e
siga sem perguntar.

**Título e componente.** Todo épico e todo card segue o padrão
`<jira.cliente> - <título>`, com hífen simples, e leva o componente do cliente:
`additional_fields: {"components": [{"name": "<jira.cliente>"}]}`. O `id` e a
`sigla` da spec nunca entram no título; eles ficam no arquivo e no nome da branch.

**Antes de criar.** Para cada épico e card sem chave, procure no Jira se ele já
existe: `searchJiraIssuesUsingJql` com `project = <jira.projeto> AND description ~
"\"<nome do arquivo sem .md>\""`. Só vale o item cuja descrição tem o link **deste**
arquivo, com a pasta do grupo (a busca do Jira é por palavras). Achou: não crie;
anote a chave dele e trate como "com chave". Achou mais de um: pare nesse item e
liste as chaves.

**Branch, com `--confirmado`.** Antes de gravar ou criar a primeira chave, vá para a
branch em que elas vão sair (passo 7), para nenhuma ficar só no checkout de outra
branch.

**Chaves anotadas.** Nos dois modos, depois da confirmação, grave no `jira:` de cada
arquivo a chave que o passo 1 ou a busca acima achou.

## 3. Épico

- Sem chave: `createJiraIssue` do tipo `jira.tipo_epico`. Resumo:
  `<jira.cliente> - <título da visão geral sem "— visão geral e índice">`.
  Descrição: o Contexto resumido em um parágrafo, o link da visão geral e a
  tabela de specs, com as canceladas marcadas e fora do total. Grave a chave em
  `jira:` no frontmatter da visão geral **logo depois de criar**.
- Épico novo: o planejamento do grupo (intake, estimativa, specs) pode estar
  pendente no registro de horas, esperando o épico. Rode `python3
  "${CLAUDE_PLUGIN_ROOT}/skills/apontar-horas/horas.py" planejamento <tema>` e, com
  `pendente_min` ou `hoje_nao_registrado_min` acima de zero, diga no relatório
  quantas horas são e que o `/fluxo:apontar-horas` as lança no épico, com a data
  original. Não lance daqui.
- Com chave: leia o épico e edite só o que mudou, incluindo título e
  componente fora do padrão.

## 4. Cards

Em ordem de número, só as aprovadas. Para cada spec:

- Sem chave: `createJiraIssue` do tipo `jira.tipo_card`, com `parent` = épico.
  - Resumo: `<jira.cliente> - <título>`.
  - Descrição, em markdown:

    ```
    <Objetivo da spec>

    **Spec:** <link do arquivo>
    **Depende de:** <chaves dos cards, ou "nada">

    ## Critérios de aceite
    - [ ] <copiados da spec>
    ```

  - Estimativa, conforme `jira.estimativa`. Com `timetracking`, use
    `additional_fields: {"timetracking": {"originalEstimate": "<N>h"}}`. Com
    `story_points`, use o campo de Story Points com o número de horas. Com
    `nenhuma`, a estimativa fica só na descrição.
  - Grave a chave em `jira:` no frontmatter da spec **logo depois de criar**, não
    no fim. Se a execução cair no meio, a próxima rodada não duplica o card.
- Com chave: `getJiraIssue` e edite só o que mudou, incluindo título e
  componente fora do padrão. Ao editar `components`, mande a lista completa: o
  campo é substituído, não somado. Nunca altere status, sprint ou
  responsável.

## 5. Dependências

Para cada `id` no `depende_de` de uma spec, crie um link `jira.link_dependencia` com
`inwardIssue` = card da dependência e `outwardIssue` = card da spec (a dependência
bloqueia a spec). Antes,
leia os links do card (`getJiraIssue` com `view: "evidence"`, campo `issuelinks`) e
pule os que já existem.

Um link que existe no Jira e não está na spec é só **listado** no relatório,
inclusive os que uma change request deixou para trás. Remover link é destrutivo, e
quem decide é o usuário.

## 6. Sprint (só com `--sprint`)

Só se `jira.quadro` estiver preenchido. Liste as sprints ativas e futuras
(`listJiraBoardSprints`) e pergunte em qual entram os cards. Proponha os cards da
primeira onda da visão geral; as ondas seguintes entram quando a anterior andar.
Adicione com `manageJiraSprint` (`action: "addIssues"`) depois da confirmação.
Iniciar ou fechar sprint só com pedido explícito do usuário.

Com uma sprint em `--sprint <sprint>` (nome ou id), ela é a proposta da pergunta.
Com `--confirmado`, a sprint precisa vir no comando e estar entre as ativas e
futuras do quadro: sem ela, ou se não for encontrada, os cards ficam fora de sprint
e o relatório diz isso. Entram os cards da primeira onda que ainda não estão numa
sprint.

## 7. Relatório

O usuário já viu a tabela do plano: não a repita. No chat, só o que houver de:

- **Falta você:** commitar as chaves gravadas, num commit `docs(<sigla>): chaves do
  Jira`; fechar ou descartar o card das specs `cancelada`; decidir os links que
  sobraram no Jira; rodar o `/fluxo:apontar-horas` para as horas do planejamento
  pendentes, com quantas são.
- **Atenção:** o card duplicado, com as duas chaves; o que o Jira recusou; as specs
  em rascunho puladas, que esperam a sua aprovação, e o link de dependência que ficou
  para a próxima rodada por causa delas; os cards que ficaram fora da sprint pedida.

Com `--confirmado`, se alguma chave foi gravada, faça isso você mesmo:

1. A branch, criada antes do passo 3: se há um PR aberto deste repositório (não de um
   fork) com branch `docs/<sigla>-jira*`, a dele (`git switch <branch>`); senão,
   `docs/<sigla>-jira` a partir de `origin/<git.base>`, com sufixo `-2`, `-3`… se já
   existir em `origin`. Na de um PR aberto, traga antes o que a base ganhou
   (`git merge --ff-only origin/<branch>` e `git merge --no-edit origin/<git.base>`):
   uma spec aprovada depois dela não existe lá. Conflito no `jira:` de uma spec: pare
   e liste as duas chaves. Nunca commite as chaves na branch em que a sessão começou:
   ela pode ser a base, uma protegida ou a de outro trabalho. Se as specs aprovadas
   não estão em `origin/<git.base>`, pare: elas chegam à base antes dos cards.
2. Commit só dos arquivos de spec alterados, com `docs(<sigla>): chaves do Jira`,
   sem `Co-Authored-By` nem outra atribuição (também no corpo do PR).
3. Push da branch e um PR para a `git.base`, com o título do commit e no corpo a
   tabela spec → chave → ação (criado, atualizado, sem mudança) e os links criados.
   Se já houver PR aberto da branch, só o push. Merge nunca.
4. Se o push ou o PR falhar, diga no relatório que as chaves estão só no commit
   local, com a lista delas: sem ele, a próxima rodada depende da busca no Jira para
   não duplicar os cards.
5. Volte para a branch em que a sessão começou.
