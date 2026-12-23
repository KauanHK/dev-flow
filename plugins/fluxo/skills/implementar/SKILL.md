---
name: implementar
description: Implementa uma spec ou um grupo de specs na máquina do dev — confere o grupo com o specs.mjs, roda em paralelo, cada uma na sua worktree, as specs da mesma onda que não tocam os mesmos arquivos, divide cada spec em etapas, implementa, revisa e corrige com subagentes, e entrega em branches locais ou em PRs, empilhados ou não, com o card do Jira atualizado. Com a autorização do usuário no plano, espera os checks de cada PR e faz o merge no alvo escolhido, a branch de integração do grupo ou a base.
argument-hint: <caminho da spec ou do grupo | chave do Jira> [--merge <branch>]
---

# Implementar specs

Entrada: $ARGUMENTS

**No chat**, leia e siga o `${CLAUDE_PLUGIN_ROOT}/chat.md`, também nas respostas
depois da skill: só o que o usuário precisa fazer e o que fugiu do esperado.

Você é o orquestrador: lê as specs, apresenta o plano, divide o trabalho, chama os
subagentes e entrega. **Você não escreve o código da implementação nem da
correção:** isso é dos subagentes. Mantenha o seu contexto enxuto: leia os relatos
dos subagentes e `git diff --stat`, não os arquivos inteiros.

**Confie no relato que traz a prova.** O que o implementador e o corretor dizem que
fizeram e testaram, e o que o revisor achou, é a base das suas decisões. Não confira
o trabalho deles com git nem rode de novo a verificação que eles rodaram. Em troca,
"os testes passam" só vale com o comando e o fim da saída dele: relato sem isso
volta uma vez ao mesmo subagente (`SendMessage`), pedindo a saída. O que seguir sem
prova conta como não verificado.

**Arquivos desta pasta.** Leia cada um na hora em que o passo manda, não antes:
`worktrees.md` (com specs em paralelo), `merge.md` (com merge autorizado) e `pr.md`
(ao abrir um PR), em `${CLAUDE_PLUGIN_ROOT}/skills/implementar/`. Se a conversa for
compactada no meio da execução, releia este `SKILL.md` antes de seguir: só o começo
dele sobrevive.

**Merge só com autorização.** Você só faz merge de PR de spec, só no alvo que o
usuário escolheu na linha "Merge?" do plano (passo 5) e só com os checks do PR
verdes (`merge.md`). Sem essa resposta, o merge é de uma pessoa, e o do PR da branch
de integração para a base é sempre dela. Nunca dê push em `git.base`, em
`git.producao` nem nas `git.protegidas`, e nunca dê force push numa branch que já
tem PR sem perguntar. A `git.producao` e as `git.protegidas` nunca são base de uma
spec, a não ser a que for também a `git.base` ou o alvo de um merge autorizado.

**Sem coautoria.** Nenhum commit leva `Co-Authored-By` nem outra linha de
atribuição, e nenhum PR leva "Generated with Claude Code". Isso vale para você e
para os subagentes, e o hook do fluxo nega o commit ou o PR que levar.

## 1. Pré-condições

- `.claude/fluxo.yml` existe (sem ele, rode a skill `iniciar`).
- `git status --porcelain` está vazio. Se não estiver, pare e pergunte: guardar
  (`stash`), commitar ou desistir. Nunca descarte o trabalho em andamento.
- Rode `git fetch origin`.

## 2. Ler e conferir as specs

Descubra o que será entregue:

| Entrada | O que entregar |
|---|---|
| arquivo de spec | essa spec |
| pasta de um grupo | as specs do grupo |
| chave do Jira | o arquivo que tem essa chave em `jira:`; se for um `00-VISAO-GERAL.md` (épico), o grupo; senão, a spec |

Para achar o arquivo de uma chave: `grep -rlE '^jira: *<CHAVE>( |$)' <specs.dir>`.

**Conferir o grupo.** Da raiz do repositório, rode

```bash
node "${CLAUDE_PLUGIN_ROOT}/skills/specs/specs.mjs" --check <pasta do grupo> --raiz <specs.dir>
```

também quando a entrada é uma spec só (a pasta é a dela). Com `ui:` no `fluxo.yml`,
acrescente `--ui <ui>` ao comando: cada item do `ui:` das specs tem de existir em
`<ui>` ou ser criado pela própria spec. Se sair com erro, mostre
os erros e pare: eles se corrigem com o `/fluxo:specs`, não aqui. Os avisos vão
para o plano numa linha cada, se mudarem algo nele.

Leia a visão geral do grupo **inteira**: decisões, regras que valem para todas as
specs e versões. Leia cada spec a entregar e as do `depende_de`, que podem estar
em outro grupo (o check lista onde).

**As specs estão na base?** As branches nascem de `origin/<git.base>` (passo 7), e os
subagentes leem a spec de lá. Se `git diff --quiet origin/<git.base> -- <pasta do
grupo>` acha diferença, veja de que lado está o que falta:

- **A base está na frente** (`git log HEAD..origin/<git.base> -- <pasta do grupo>`
  não vazio): o merge das specs foi feito no GitHub, e este checkout ficou para trás.
  Vale a versão da base. Atualize e leia de novo: na `git.base`,
  `git merge --ff-only origin/<git.base>`; noutra branch, com a árvore limpa,
  `git switch --detach origin/<git.base>`.
- **Aqui está na frente** (`git log origin/<git.base>..HEAD -- <pasta do grupo>` ou
  `git status --porcelain -- <pasta do grupo>` não vazio): a aprovação ou a edição
  ainda não chegou à base. Diga no plano o que mudou e ofereça fazer antes o merge do
  PR das specs (recomendado) ou levar os arquivos do grupo no primeiro commit de cada
  branch, `docs: specs do grupo [<REF>]`. Nesse caso, diga ao revisor, no prompt, que
  o usuário escolheu isso.
- **Os dois**: num repositório com squash, os commits daqui já podem estar na base
  num só. Com a árvore limpa, se `git diff --quiet HEAD <commit> -- <pasta do grupo>`
  dá 0 para algum `<commit>` de
  `git log --format=%H origin/<git.base> -- <pasta do grupo>`, a base só está na
  frente: siga o primeiro caso. Senão, pare e mostre: levar os arquivos daqui
  desfaria o que a base ganhou, como uma aprovação ou uma chave do Jira.

**Referência da spec.** Branch, commits e título do PR levam a chave do card
(`jira:`), como `PES-123`. Spec sem `jira` usa o `id` no lugar, como `conta-01`. Na
branch, a referência vai em minúsculas (`pes-123`); nos commits e no título, como
está, entre colchetes no final (`[PES-123]`).

**Estado.** Para cada spec a entregar e cada dependência, procure a branch
(`git branch -a --list '*/<referência em minúsculas>-*'`; spec que ganhou `jira`
depois de começar pode estar numa branch com o `id`, então procure também
`'*/<id>-*'`) e o PR dela (`gh pr list --head <branch> --state all --json
number,state,baseRefName,headRefOid,mergeCommit,isCrossRepository`, sem os de fork,
que têm `isCrossRepository: true`). Spec com merge feito já foi entregue: pule. PR
fechado sem merge não é entrega: a spec segue como se não tivesse PR, retomando a
branch, e o plano cita o #N numa linha, porque alguém pode tê-lo recusado. Spec com
PR aberto também é pulada, com duas ressalvas:
se uma dependência dela teve merge, refaça a base (passo 7) e pare nisso; se a
entrada é só essa spec, pergunte no plano se é para retomar o trabalho.

Rode o check de novo com `--pular <ids>`, os das specs puladas. **As ondas e as
specs em sequência são as que ele imprime: não as recalcule.**

- Spec `cancelada` nunca vira código: o check já a tira das ondas, e o plano a
  cita numa linha. Entrada de uma spec só cancelada: diga isso e pare.
- Spec `rascunho` (o check marca, e marca as que ela trava): mostre no plano as
  perguntas em aberto dela, a seção "Perguntas em aberto" da spec e as da visão
  geral que a citam, e ofereça duas saídas:
  - **responder agora:** com as respostas do usuário, atualize a spec, tire as
    perguntas respondidas, troque para `status: aprovada` (a resposta dele no plano
    é a aprovação humana; nunca aprove sem ela) e rode o check de novo. A mudança
    vai num commit `docs: responde as perguntas em aberto [<REF>]`, o primeiro da
    branch da spec (passo 7), e sai no mesmo PR que o código;
  - **deixar de fora:** ela e as que dependem dela ficam para outra execução.

## 3. Base de cada spec

A base de uma spec depende do estado das dependências e da entrega:

| Situação da dependência | Branches locais | PRs empilhados | PRs independentes |
|---|---|---|---|
| PR com merge feito | ok; segue | ok; segue | ok; segue |
| PR aberto | sobre a branch dela | sobre a branch dela | a spec fica aguardando |
| só branch, sem PR | sobre a branch dela | se está nesta execução, sobre a branch dela; senão, pergunte no plano | se está nesta execução, a spec fica aguardando; senão, pergunte no plano |
| sem branch nem PR, e fora desta execução | pare | pare | pare |

Sem dependência aberta, a base é `git.base`. Com **duas** dependências abertas em
branches diferentes, pergunte no plano: uma branch nasce de uma base só. O merge
de uma dependência só conta como feito para uma base se o `mergeCommit` está nela
(`git merge-base --is-ancestor <mergeCommit> origin/<base>`); o merge numa branch
de integração que ainda não chegou à base vale como PR aberto dessa branch.

**Com merge** (passo 5), não há pilha: toda spec nasce do alvo do merge, e a que
depende de outra espera o merge dela. As bases estão no `merge.md`.

**Spec aguardando:** ela e as que dependem dela não são feitas nesta execução.
Siga com as outras e liste as aguardando no relatório, dizendo qual merge cada uma
espera e que basta rodar de novo depois dele.

**Limite de PRs abertos.** Só com entrega por PRs e `git.limite_prs` preenchido.
Conte os PRs de spec abertos no repositório
(`gh pr list --state open --limit 100 --json number,headRefName`): os cuja branch
é `<tipo>/<referência>-<slug>` com a referência de uma spec de `<specs.dir>`,
empilhados ou não, de qualquer grupo. PRs `docs/*`, de changelog, de release e
avulsos não contam, nem o de spec `cancelada`, que espera o usuário fechá-lo:
cite-o no plano. As vagas são o limite menos essa conta, e as specs, na ordem das
ondas, ocupam as vagas. Spec retomada que já tem PR aberto não ocupa vaga nova. As
que passam do limite aguardam vaga: elas e as que dependem delas não começam nesta
execução, a não ser com merge, em que o merge de um PR desta execução libera a
vaga dele para a próxima spec. Passe do limite só se o usuário pedir, e só nesta
execução; não pergunte por conta própria se é para passar.

## 4. Paralelismo

As specs de uma mesma onda rodam em paralelo, cada uma na sua worktree, porque o
check garante que não dependem uma da outra e põe em sequência as que tocam os
mesmos arquivos (`toca:`). Rode em sequência, mesmo na mesma onda, quando:

- uma spec não tem `toca` e o Desenho dela mostra arquivos em comum com outra da
  onda (lockfile, numeração de migração, registro ou tabela de rotas compartilhada
  contam como o mesmo arquivo);
- o roteiro de verificação ou o `CLAUDE.md` mostram que os testes não rodam em
  paralelo (banco compartilhado sem isolamento, porta fixa);
- houver dúvida. Nunca force o paralelismo.

Dentro de uma spec, as etapas são sempre uma de cada vez, na mesma branch.

## 5. Plano (uma mensagem, depois espere)

Apresente o plano numa mensagem curta e direta, só com o essencial, e espere a
resposta. Não use `AskUserQuestion`. Não detalhe etapas, padrões nem o porquê de
cada escolha; quem quiser pergunta.

```markdown
**Plano — <grupo ou spec>**

| Onda | Spec | Branch ← base | Revisor |
|---|---|---|---|
| 1 | conta-01 | `feat/pes-12-trocar-senha` ← `dev` | sonnet medium |
| 1 | conta-02 | `feat/pes-13-avatar` ← `dev` | opus low |
| 2 | conta-03 | `feat/pes-14-sessoes` ← conta-01 | opus medium (auth) |

Em paralelo: conta-01 ‖ conta-02, em `../app-conta-01` e `../app-conta-02`.
Fora: conta-04 aguarda o merge de #31 · conta-05 cancelada.

**Merge?** não · em `feat/pes-11-conta` (recomendado: nasce da `dev`; com o grupo
completo, PR para a `dev`, cujo merge é seu) · em `dev` (o push dispara Deploy
Staging; o hook pergunta a cada merge)
**Entrega, sem merge?** PRs empilhados · PRs independentes · branches locais
```

- A coluna "Revisor" é a escolha do passo 11, com o motivo numa palavra quando
  não for o padrão.
- A coluna "Branch ← base" mostra a base sem merge. Com merge, toda spec nasce do
  alvo (passo 3); não repita a tabela por isso.
- "Fora" leva, numa linha cada: aguardando merge, aguardando vaga, canceladas e os
  PRs de spec cancelada ainda abertos.
- A linha "Merge?" vai sempre, a não ser com `--merge <branch>` na entrada, que
  responde a ela: aí ela diz `**Merge:** em <branch> (do argumento)`. Ela é a
  única autorização de merge da execução.
- Pergunte a entrega só se a entrada ou a conversa não a disseram, e só para o
  caso sem merge: com merge, a entrega é sempre por PRs, sem pilha. PRs
  independentes só valem quando nenhuma spec da execução depende de outra também
  da execução; se depende, diga isso em vez de oferecer.
- Pergunte a base só se `git.base` está vazio ou a branch não existe nem local nem
  em `origin`.
- Spec em `rascunho`: as perguntas em aberto dela e as duas saídas do passo 2.
- Se a verificação precisa de um arquivo ignorado que o `.worktreeinclude` não
  lista (um `.env`) e há specs em paralelo, pergunte aqui, uma vez para a execução.
  Não leia o conteúdo de `.env`.
- Só com `issues:` em alguma spec da execução: veja a branch padrão do repositório,
  o do `origin` (`gh repo view <dono>/<nome> --json defaultBranchRef`). Se a que
  recebe o merge final (a `git.base`, também com branch de integração, ou o outro
  alvo do `--merge`) não é ela, uma linha diz que as Issues não fecham sozinhas e
  quais são.

**A linha "Merge?"** oferece "não" e os alvos, com o recomendado primeiro:

- **Branch de integração do grupo:** recomendada quando a entrada é um grupo com
  mais de uma spec a entregar. O nome é `<tipo>/<épico em minúsculas>-<tema>`,
  com o `jira:` da visão geral e o nome da pasta do grupo (`feat/pes-11-conta`);
  sem épico, `<tipo>/<tema>`. O tipo é `feat`, ou o de todas as specs do grupo,
  se for um só. Ela nasce de `git.base` e, com o grupo completo, vira um PR para
  a `git.base` que você abre e não mergeia (passo 13). Se já existe, diga "já
  existe" no lugar de "nasce da".
- **`git.base`:** recomendada quando a entrada é uma spec só.
- A `git.producao` não entra como opção. O usuário pode digitar outra branch. Se há
  `issues:` e ela não é a padrão do repositório, diga antes de começar quais Issues
  não fecham sozinhas.

Em cada alvo, diga o que o push nele dispara: os workflows de
`.github/workflows/` cujo `on.push.branches` casa com a branch (pelo `name:`
deles), e que o hook pergunta a cada merge quando o alvo é a `git.base`, a
`git.producao` ou uma das `git.protegidas`. Se nenhum workflow roda em
`pull_request` (ou `pull_request_target`), acrescente à linha: "nenhum workflow
roda em PR: sem checks, os PRs ficam abertos, sem merge".

A resposta que não fala do merge é "não". O alvo não pode ser uma branch de spec
desta execução.

Com um alvo na resposta, leia o `merge.md` antes de começar. A `git.producao` pede
uma segunda confirmação, que está lá, e nunca vale pelo argumento.

A resposta autoriza os pushes e os PRs que o plano descreve e, com merge, a
branch de integração, o merge dos PRs de spec no alvo e o PR da integração para a
base. Nada além. Com entrega por PRs, `gh auth status` precisa estar ok; sem ele,
diga, mantenha as branches locais e dê os comandos para depois.

**Depois da aprovação, rode até o fim sem pausar.** Pare só quando o usuário
pedir, quando algo travar (passos 8, 9 e 11 e o `merge.md`) ou quando o plano
precisar mudar de verdade; aí explique e espere.

## 6. Onde cada spec roda

- **Em sequência:** no checkout principal, na branch da spec.
- **Em paralelo:** numa worktree ao lado do repositório, em `../<repo>-<id>`. Leia o
  `worktrees.md` antes de criar a primeira: ele diz como criar, preparar o ambiente e
  tirar cada uma, também quando a execução para no meio.

Não use o `isolation: worktree` do `Agent`: a worktree dele não nasce da base da
spec nem dura de uma etapa para a outra. Tire cada worktree assim que a spec dela
foi entregue (passo 13), e nunca sem antes guardar num commit WIP o que estiver
solto nela.

## 7. Branch

Nome: `<tipo>/<referência>-<slug>`, tudo em minúsculas, com o `tipo` do
frontmatter, a referência da spec (passo 2) e o slug do nome do arquivo, sem o
número (`01-trocar-senha.md` com `jira: PES-123` dá `feat/pes-123-trocar-senha`;
sem `jira`, `feat/conta-01-trocar-senha`).

- A branch não existe: `git switch -c <branch> <ref da base>` (ou a worktree do
  passo 6). A ref é `origin/<base>`, ou `<base>` se ela só existir localmente.
  Com merge, a base é o alvo, e a branch de integração pode ter de ser criada antes
  (`merge.md`).
- A branch já existe: é trabalho retomado. Entre nela e leia `git log <base>..HEAD`
  e os critérios já marcados antes de continuar; um commit `wip:` diz onde parou.
  O que já foi feito sai das etapas.
  - A branch também está em `origin`: compare as duas (`git rev-list --left-right
    --count <branch>...origin/<branch>`). Atrás: `git merge --ff-only
    origin/<branch>`. As duas com commits próprios: pare essa spec e mostre os de
    cada lado; seguir por cima perderia o trabalho de alguém no force push.
  - Branch numa worktree que ficou de outra execução (`git worktree list`): numa
    spec em paralelo, reaproveite a worktree; em sequência, tire a worktree como no
    `worktrees.md` e siga no checkout principal.
  - Spec que mudou na base depois que a branch nasceu
    (`git log <branch>..origin/<git.base> -- <spec>` não vazio: uma change request
    a alterou): a versão da base vale. Pergunte no plano; o normal é refazer a
    base da branch sobre a base, para os subagentes lerem a spec nova.

**Dependência que entrou na base.** Se a branch foi empilhada sobre uma dependência
cujo PR já teve merge, ela ainda carrega os commits da dependência, que entraram
na base com outro hash (squash ou rebase). Refaça a base antes de continuar:

1. Há um PR aberto com base nesta branch? Não refaça aqui: o filho ficaria com os
   commits antigos. O `/fluxo:entregar` refaz a pilha de PRs inteira; diga isso e
   pare essa spec. Filha que só existe aqui, sem PR, ele não vê: refaça-a você, no
   item 5.
2. O último commit da dependência que a branch carrega: `gh pr view <PR da
   dependência> --json headRefOid`, `git fetch origin pull/<PR>/head` e
   `git merge-base <headRefOid> <branch>`. Não é sempre o `headRefOid`: a dependência
   pode ter andado depois que a branch nasceu. Se `git cherry <headRefOid> <branch>`
   traz alguma linha com `-`, a dependência foi refeita: use o corte de "Refazer a
   base", no `/fluxo:entregar`.
3. `git rebase --onto origin/<git.base> <esse commit> <branch>`. Conflito que não for
   mecânico: pare e mostre ao usuário. Se a branch tinha commits de merge, confira
   com o `git merge-tree`, como no passo 4 do `/fluxo:entregar`: o rebase descarta em
   silêncio o que foi ajustado neles.
4. Se a branch já tem PR, `gh pr edit <n> --base <git.base>` e
   `git push --force-with-lease=<branch>:<commit de origin/<branch> antes do rebase>
   origin <branch>`: com o valor, o que um colega empurrou no meio não se perde. O
   hook do fluxo pede confirmação do force push:
   diga ao usuário que é a troca de base.
5. As filhas locais, na ordem da pilha:
   `git rebase --onto <branch> <ponta de <branch> antes do rebase> <filha>`.

Card do Jira, se a spec tiver `jira`: mova para `jira.status.em_andamento` (liste as
transições do card e use a que leva a esse status). Sem transição disponível, avise
e siga.

## 8. Dividir em etapas

Leia o código que a spec toca e divida o trabalho em etapas. Cada etapa é um passo
que fica de pé sozinho, com testes passando, e lista:

- o que entrega;
- os arquivos que toca;
- os critérios de aceite que atende;
- os padrões que valem para ela (abaixo);
- os docs de UI que valem para ela, se houver (abaixo).

Spec pequena é uma etapa só; não divida por dividir. Todo critério de aceite precisa
estar em alguma etapa. Não mostre as etapas: siga.

**Padrões e docs de UI da etapa.** O subagente lê só os que cobrem os arquivos da
etapa. Monte as duas listas como em `${CLAUDE_PLUGIN_ROOT}/padroes/montar.md`, com
caminhos absolutos (os da worktree, numa spec em paralelo). Numa etapa que cria um
doc de UI (o doc está no `toca` da spec), acrescente o modelo do tipo, de
`${CLAUDE_PLUGIN_ROOT}/skills/ui/modelos/` (`guideline.md`, `pattern.md` ou
`component.md`). Se a spec muda um pattern, o doc dele está no `toca`, e a etapa o
atualiza.

Vão para o relatório (passo 14), uma vez cada:

- sem a chave `padroes`: `/fluxo:iniciar` a acrescenta;
- pasta `ui:` configurada que não existe: a spec segue sem docs de UI, e a
  `/fluxo:ui` cria a pasta;
- etapa que toca a camada `frontend` do perfil num projeto sem `ui:`: o mesmo aviso,
  porque as regras de UI ficam na pasta `ui:` do projeto, não na camada.

**Spec errada volta para a spec.** Se o código contradiz o que a spec afirma (o
arquivo não existe, a função faz outra coisa, o desenho não fecha), pare essa spec.
Descreva a divergência e proponha a correção da spec ao usuário. Não improvise um
desenho novo dentro da branch.

## 9. Implementar

Para cada etapa, na ordem, chame um subagente `fluxo:implementador` com a ferramenta
`Agent` e espere terminar antes de chamar a próxima etapa da mesma spec. Specs em
paralelo: várias chamadas `Agent` na mesma mensagem, uma por spec, cada uma com a
etapa da vez da sua spec; quando uma termina, chame a etapa seguinte dela.

**Modelo e esforço.** Os padrões estão na definição de cada agente:

| Papel | Agente | Padrão | Chave no `fluxo.yml` |
|---|---|---|---|
| implementar | `fluxo:implementador` | sonnet, high | `agentes.implementar` |
| revisar | `fluxo:revisor` | pela complexidade (passo 11) | `agentes.revisar` |
| corrigir | `fluxo:corretor` | sonnet, medium | `agentes.corrigir` |

Se a chave do papel tiver `modelo` ou `esforco`, passe o valor nos parâmetros `model`
e `effort` do `Agent`. Sem a chave, não passe esses parâmetros, menos no revisor.
Nunca rode `opus` com esforço `high` ou acima (`high`, `xhigh`, `max`) sem o
usuário pedir; `opus` pedido sem esforço vai com `medium`.

**O prompt do implementador** traz, porque ele começa sem contexto:

- o caminho da spec e da visão geral, e os das specs do `depende_de`;
- a etapa: o que entrega, arquivos e critérios;
- os padrões da etapa (passo 8), dizendo quais são do plugin e quais do projeto;
- os docs de UI da etapa (passo 8), numa lista à parte dos padrões e dizendo de qual
  regra vem cada um (guideline, pattern do `ui:`, `usa:`, component ou modelo). Sem
  docs de UI na etapa, o prompt não traz a lista;
- o que as etapas anteriores já fizeram;
- a branch em que ele está e, numa spec em paralelo, a worktree: "Você trabalha na
  worktree `<caminho>`, na branch `<branch>`. Comece todo comando Bash com
  `cd <caminho> &&` e use caminhos absolutos dentro dela.";
- o formato dos commits: `<tipo>: <o que muda> [<REF>]`, com a referência da spec,
  **sem `Co-Authored-By` nem outra linha de atribuição**;
- o comando para testar a etapa, se a verificação do projeto indicar um;
- na última etapa da spec, o roteiro de `verificacao` da config (o caminho do
  arquivo ou a lista de comandos), para ele rodar inteiro e relatar o resultado de
  cada comando;
- se esta spec pode mexer no changelog: só se a seção de versões da visão geral
  disser que ela sai sozinha numa versão. PR de spec não abre versão.

**Depois de cada etapa**, pelo relato:

- concluída: siga para a próxima etapa;
- spec diverge: pare a spec, como no passo 8;
- travada: pare a spec e chame o usuário em vez de insistir.

Spec parada numa onda em paralelo: as outras da onda terminam; depois, chame o
usuário com o que parou e espere. A onda seguinte não começa as specs que dependem
da parada.

## 10. Verificação e critérios

A verificação é a que o implementador da última etapa rodou e relatou, com o fim da
saída de cada comando do roteiro. Se algum
comando falhou, chame um `fluxo:corretor` com a saída da falha, os padrões dos
arquivos que falharam, os docs de UI deles (montados como no passo 8, à parte dos
padrões) e o roteiro de verificação para rodar de novo. Isso não conta
como ciclo de revisão. Se o corretor relatar que não resolveu, pare a spec e chame
o usuário.

O que ninguém conseguiu verificar (teste de integração sem banco, teste manual de
tela) vira nota explícita no PR ou no relatório. Nunca marque como feito o que o
relato não dá como verificado.

Marque `[x]` na spec os critérios que os relatos dão como atendidos, com o teste
que prova. Commit: `docs: marca critérios de aceite [<REF>]`.

## 11. Revisar e corrigir

**O revisor pela complexidade.** Escolha modelo e esforço por spec, nesta ordem, da
mais simples para a mais complexa, e mostre a escolha no plano:

| Spec | Modelo e esforço |
|---|---|
| docs, config, texto ou mudança trivial | `sonnet`, `low` |
| mudança pequena e localizada, numa camada (até ~2h) | `sonnet`, `medium` |
| mudança comum, em mais de uma camada ou vários arquivos | `opus`, `low` |
| lógica intrincada: regras com muitos casos, cálculo, estado, integração externa | `sonnet`, `high` |
| risco: auth ou permissão, dados de cliente ou de outro tenant, migração, dinheiro, concorrência, contrato de API pública | `opus`, `medium`, com o risco nomeado no prompt |

Com `agentes.revisar` no `fluxo.yml`, vale ele, para todas as specs.

**Revisar.** Chame um subagente `fluxo:revisor` com a ferramenta `Agent`, com o
`model` e o `effort` escolhidos, e este prompt: `Leia
${CLAUDE_PLUGIN_ROOT}/skills/revisar/SKILL.md e siga. Os padrões do plugin estão
em ${CLAUDE_PLUGIN_ROOT}/padroes. Entrada: <branch> --base <base>`. Numa spec em
paralelo, antes da entrada: "A branch está na worktree `<caminho>`." Numa spec de
risco, acrescente: "Esta spec mexe em <risco>: confira isso com rigor." Ele monta
sozinho os padrões, e os docs de UI com `ui:`, a partir do diff. Não passe a ele o
que os outros subagentes relataram. Revisores de specs em paralelo rodam em paralelo.

**Decidir**, pelo relatório:

- Veredito "volta para a spec": pare, como no passo 8.
- Achados `bloqueia` e `ajuste`: vão para a correção.
- `nota`: não se corrige; vai para as "Notas da revisão" do PR, menos a marcada `não
  publicar`, que vai só para o chat.
- Sem `bloqueia` nem `ajuste`: siga para a entrega.

**Corrigir.** Anote o último commit da branch (`git rev-parse <branch>`) e chame um
subagente `fluxo:corretor` com o caminho da spec, a branch (e a worktree, numa spec
em paralelo), o formato dos commits (`fix: <o que muda> [<REF>]`, sem coautoria),
os achados como vieram, com `arquivo:linha` e o que fazer, os padrões das camadas
dos arquivos dos achados, montados como no passo 8, os docs de UI desses arquivos,
montados da mesma forma e listados à parte dos padrões, e o roteiro de verificação
para rodar no fim. Ajuste as marcações de critério que o relato mudar.

O corretor confere cada achado no código antes de mexer e pode contestar um, com a
evidência. Contestado não é resolvido: quem decide é a segunda revisão.

**Revisar de novo, só as correções.** A segunda revisão olha só os commits da
correção e os achados anteriores: `Entrada: <branch> --base <base> --desde <commit
anotado>`, mais os achados da revisão anterior, como vieram, e a contestação do
corretor, se houver. Mesmo modelo e esforço. Anote o último commit que ela leu: com
merge, o que vier depois dele pede outra revisão.

**Limite: 2 ciclos de correção.** Se depois da segunda correção a revisão ainda
trouxer `bloqueia`, pare a spec e chame o usuário com os `bloqueia` que sobraram, o
que já foi tentado e a decisão que falta. Se sobrar só `ajuste`, siga e registre em
"Notas da revisão".

## 12. Conferir a coautoria

Antes de entregar:

```bash
git log --format=%B <ref da base>..<branch> | grep -iE '^(co-authored-by|claude-session|assisted-by):|generated (with|by) .*claude code'
```

A `<ref da base>` é a do passo 7 (`origin/<base>`, ou `<base>` se ela só existe
aqui). A `<base>` local pode estar atrás, e o comando abaixo reescreveria commits
que já são da base.

Se aparecer algo numa branch ainda sem push, reescreva as mensagens:

```bash
FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch -f --msg-filter "grep -viE '^(co-authored-by|claude-session|assisted-by):|generated (with|by) .*claude code' | git stripspace" -- <ref da base>..<branch>
```

Muda só a mensagem: o conteúdo de cada commit fica igual, inclusive o de um merge que
resolveu conflito com o alvo, que um rebase refaria.

Numa branch que já tem push, isso pede force push: pergunte antes.

## 13. Entregar

Uma spec de cada vez, com os comandos dentro da worktree dela, se houver.

### Branches locais

Sem push, sem PR e sem transição para `em_revisao`. A branch fica pronta para a
próxima spec empilhar sobre ela. Guarde para o relatório os achados que iriam nas
"Notas da revisão" do PR.

### PRs

Leia o `pr.md` e siga: push, PR com o corpo do modelo, `Closes` das `issues:` e o
card do Jira. Depois, tire a worktree da spec, se houver.

### PRs com merge

O PR é o mesmo, com o alvo do merge na base, e segue o `merge.md`: conflito, checks,
correção do CI, merge e, com o grupo completo, o PR da branch de integração. A
worktree fica até o merge, porque o CI pode pedir correção.

## 14. Relatório

Quando todas as specs terminarem, no idioma do usuário. O que cada spec entregou, o
revisor, os ciclos e as notas da revisão estão no PR: não os conte. No chat, só o que
houver de:

**Falta você**, na ordem:

- os PRs que esperam o merge do usuário, com o link, na ordem do merge. Empilhados,
  de baixo para cima, com o `/fluxo:entregar` depois de cada um: ele redireciona o PR
  filho para a `git.base`, senão o conteúdo não chega a ela. Com merge, o PR da
  branch de integração. Em branches locais, as branches;
- a decisão que destrava cada spec parada, e o que precisa mudar na spec;
- só com `issues:`: num PR para a branch padrão com mais de 10 Issues, o GitHub liga
  só 10. Leia as ligadas (`gh pr view <n> --json closingIssuesReferences`) e liste as
  outras da linha `Closes`, para o usuário fechar depois do merge;
- o passo manual: migração, variável de ambiente, teste de tela;
- rodar o `/fluxo:implementar` de novo, e depois de qual merge, para as specs que
  aguardam dependência ou vaga ou que faltam para o PR da integração;
- depois do último merge, o `/fluxo:entregar`;
- a regra de `.claude/rules/` que você sugere, onde o projeto segue outro jeito que o
  padrão do plugin sem regra que o registre.

**Atenção:**

- onde a entrega desviou da spec, e a suposição que muda o comportamento;
- o teste que falhou ou que ninguém rodou;
- a falha de segurança que o revisor marcou `não publicar`, com o `arquivo:linha`;
- o achado `ajuste` que ficou sem correção; em branches locais, também a `nota`, que
  não tem PR onde ficar;
- com merge, o PR que ficou aberto e por quê (sem checks, check que não terminou, CI
  que falhou três vezes, conflito);
- depois de uma parada, as branches com commit WIP e as worktrees que o git não
  deixou tirar, com o caminho;
- o aviso dos docs de UI (passo 8), uma vez: a pasta `ui:` que não existe, ou a etapa
  de `frontend` num projeto sem `ui:`, com a `/fluxo:ui` que a cria;
- a chave `padroes` que falta no `fluxo.yml` (passo 8), com o `/fluxo:iniciar`.

Relate a verificação como os subagentes a relataram: nunca diga que passou o que
ninguém rodou.
