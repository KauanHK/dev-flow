---
name: implementar
description: Implementa uma spec ou um grupo de specs na máquina do dev — confere o grupo com o specs.mjs, roda em paralelo, cada uma na sua worktree, as specs da mesma onda que não tocam os mesmos arquivos, divide cada spec em etapas, implementa, revisa e corrige com subagentes, e entrega em branches locais ou em PRs, empilhados ou não, com o card do Jira atualizado.
argument-hint: <caminho da spec ou do grupo | chave do Jira>
disable-model-invocation: true
---

# Implementar specs

Entrada: $ARGUMENTS

Você é o orquestrador: lê as specs, apresenta o plano, divide o trabalho, chama os
subagentes e entrega. **Você não escreve o código da implementação nem da
correção:** isso é dos subagentes. Mantenha o seu contexto enxuto: leia os relatos
dos subagentes e `git diff --stat`, não os arquivos inteiros.

**Confie no relato do subagente.** O que o implementador e o corretor dizem que
fizeram e testaram, e o que o revisor achou, é a base das suas decisões. Não
confira o trabalho deles com git nem rode de novo a verificação que eles rodaram.

Merge é sempre de uma pessoa: nunca faça merge, nunca dê push em `git.base`, em
`git.producao` nem nas `git.protegidas`, e nunca dê force push numa branch que já
tem PR sem perguntar. A `git.producao` e as `git.protegidas` nunca são base de uma
spec, a não ser a que for também a `git.base`.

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
node ${CLAUDE_PLUGIN_ROOT}/skills/specs/specs.mjs --check <pasta do grupo> --raiz <specs.dir>
```

também quando a entrada é uma spec só (a pasta é a dela). Se sair com erro, mostre
os erros e pare: eles se corrigem com o `/fluxo:specs`, não aqui. Os avisos vão
para o plano numa linha cada, se mudarem algo nele.

Leia a visão geral do grupo **inteira**: decisões, regras que valem para todas as
specs e versões. Leia cada spec a entregar e as do `depende_de`, que podem estar
em outro grupo (o check lista onde).

**Referência da spec.** Branch, commits e título do PR levam a chave do card
(`jira:`), como `PES-123`. Spec sem `jira` usa o `id` no lugar, como `conta-01`. Na
branch, a referência vai em minúsculas (`pes-123`); nos commits e no título, como
está, entre colchetes no final (`[PES-123]`).

**Estado.** Para cada spec a entregar e cada dependência, procure a branch
(`git branch -a --list '*/<referência em minúsculas>-*'`; spec que ganhou `jira`
depois de começar pode estar numa branch com o `id`, então procure também
`'*/<id>-*'`) e o PR dela (`gh pr list --head <branch> --state all`). Spec com
merge feito já foi entregue: pule. Spec com PR aberto também, com duas ressalvas:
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
branches diferentes, pergunte no plano: uma branch nasce de uma base só.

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
execução. Passe do limite só se o usuário pedir, e só nesta execução; não pergunte
por conta própria se é para passar.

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
cada escolha: isso fica para o relatório.

```markdown
**Plano — <grupo ou spec>**

| Onda | Spec | Branch ← base | Revisor |
|---|---|---|---|
| 1 | conta-01 | `feat/pes-12-trocar-senha` ← `dev` | sonnet medium |
| 1 | conta-02 | `feat/pes-13-avatar` ← `dev` | opus low |
| 2 | conta-03 | `feat/pes-14-sessoes` ← conta-01 | opus medium (auth) |

Em paralelo: conta-01 ‖ conta-02, em `../app-conta-01` e `../app-conta-02`.
Fora: conta-04 aguarda o merge de #31 · conta-05 cancelada.

**Entrega?** PRs empilhados · PRs independentes · branches locais
```

- A coluna "Revisor" é a escolha do passo 11, com o motivo numa palavra quando
  não for o padrão.
- "Fora" leva, numa linha cada: aguardando merge, aguardando vaga, canceladas e os
  PRs de spec cancelada ainda abertos.
- Pergunte a entrega só se a entrada ou a conversa não a disseram. PRs
  independentes só valem quando nenhuma spec da execução depende de outra também
  da execução; se depende, diga isso em vez de oferecer.
- Pergunte a base só se `git.base` está vazio ou a branch não existe nem local nem
  em `origin`.
- Spec em `rascunho`: as perguntas em aberto dela e as duas saídas do passo 2.
- Se a verificação precisa de um arquivo ignorado que o `.worktreeinclude` não
  lista (um `.env`) e há specs em paralelo, pergunte aqui, uma vez para a execução.
  Não leia o conteúdo de `.env`.

A resposta autoriza os pushes e os PRs que o plano descreve, e nada além. Com
entrega por PRs, `gh auth status` precisa estar ok; sem ele, diga, mantenha as
branches locais e dê os comandos para depois.

**Depois da aprovação, rode até o fim sem pausar.** Pare só quando o usuário
pedir, quando algo travar (passos 8, 9 e 11) ou quando o plano precisar mudar de
verdade; aí explique e espere.

## 6. Onde cada spec roda

- **Em sequência:** no checkout principal, na branch da spec.
- **Em paralelo:** numa worktree criada por você ao lado do repositório, em
  `../<repo>-<id>` (`<repo>` é o nome da pasta da raiz; `conta-01` em `app` dá
  `../app-conta-01`). Crie as worktrees de uma onda no começo dela:
  1. `git worktree add -b <branch> <caminho> <ref da base>`, com a branch e a ref
     do passo 7. Branch que já existe (retomada): `git worktree add <caminho>
     <branch>`. Worktree que já existe (`git worktree list`) na branch da spec:
     reaproveite.
  2. Ambiente. Com `.worktreeinclude` no projeto, copie para a worktree os
     arquivos ignorados que ele lista (`git ls-files --others --ignored
     --exclude-from=.worktreeinclude`). Copie também `.claude/fluxo.yml` e
     `.claude/rules/`, se o git os ignora: os subagentes leem da worktree. Prepare
     as dependências como o roteiro de verificação ou o `CLAUDE.md` mandam
     (`uv sync`, `npm ci`).
  3. Rode os comandos da spec dentro da worktree (`cd <caminho> && …`), e passe o
     caminho absoluto dela a todo subagente da spec. O git não troca para uma
     branch que está em outra worktree.

  Não use o `isolation: worktree` do `Agent`: a worktree dele não nasce da base da
  spec nem dura de uma etapa para a outra.

**Tirar as worktrees.** Tire cada worktree assim que a spec dela foi entregue
(passo 13), não no fim da execução: `git worktree remove <caminho>`. A branch fica;
ela é a entrega, e as specs seguintes nascem dela.

O mesmo vale quando a execução para no meio (trava depois do segundo ciclo, o
usuário manda parar, erro), sem perder trabalho. Antes de tirar cada worktree:

1. `git -C <caminho> status --porcelain`. Se aparecer algo, faça um commit WIP na
   branch da spec, no formato dos commits e sem coautoria:
   `wip: <o que estava em andamento> [<REF>]`.
2. `git worktree remove <caminho>`, sem `--force`. Se o git recusar, deixe a
   worktree e cite o caminho no relatório.

## 7. Branch

Nome: `<tipo>/<referência>-<slug>`, tudo em minúsculas, com o `tipo` do
frontmatter, a referência da spec (passo 2) e o slug do nome do arquivo, sem o
número (`01-trocar-senha.md` com `jira: PES-123` dá `feat/pes-123-trocar-senha`;
sem `jira`, `feat/conta-01-trocar-senha`).

- A branch não existe: `git switch -c <branch> <ref da base>` (ou a worktree do
  passo 6). A ref é `origin/<base>`, ou `<base>` se ela só existir localmente.
- A branch já existe: é trabalho retomado. Entre nela e leia `git log <base>..HEAD`
  e os critérios já marcados antes de continuar; um commit `wip:` diz onde parou.
  O que já foi feito sai das etapas.
  - Branch numa worktree que ficou de outra execução (`git worktree list`): numa
    spec em paralelo, reaproveite a worktree; em sequência, tire a worktree como no
    passo 6 e siga no checkout principal.
  - Spec que mudou na base depois que a branch nasceu
    (`git log <branch>..origin/<git.base> -- <spec>` não vazio: uma change request
    a alterou): a versão da base vale. Pergunte no plano; o normal é refazer a
    base da branch sobre a base, para os subagentes lerem a spec nova.

**Dependência que entrou na base.** Se a branch foi empilhada sobre uma dependência
cujo PR já teve merge, ela ainda carrega os commits da dependência, que entraram
na base com outro hash (squash ou rebase). Refaça a base antes de continuar:

1. O último commit da dependência: `gh pr view <PR da dependência> --json
   headRefOid`.
2. `git rebase --onto origin/<git.base> <esse commit> <branch>`. Conflito que não
   for mecânico: pare e mostre ao usuário.
3. Se a branch já tem PR, `gh pr edit <n> --base <git.base>` e
   `git push --force-with-lease`. O hook do fluxo pede confirmação do force push:
   diga ao usuário que é a troca de base.

Card do Jira, se a spec tiver `jira`: mova para `jira.status.em_andamento` (liste as
transições do card e use a que leva a esse status). Sem transição disponível, avise
e siga.

## 8. Dividir em etapas

Leia o código que a spec toca e divida o trabalho em etapas. Cada etapa é um passo
que fica de pé sozinho, com testes passando, e lista:

- o que entrega;
- os arquivos que toca;
- os critérios de aceite que atende;
- os padrões que valem para ela (abaixo).

Spec pequena é uma etapa só; não divida por dividir. Todo critério de aceite precisa
estar em alguma etapa. Não mostre as etapas: siga.

**Padrões da etapa.** O subagente lê só os padrões das camadas que a etapa toca,
para não carregar o que não usa. Monte a lista de arquivos assim:

1. Perfil: `padroes` do `fluxo.yml`. Sem a chave, ou `nenhum`, não há camadas do
   plugin; sem a chave, avise uma vez no relatório que `/fluxo:iniciar` a
   acrescenta. As camadas são os arquivos de `${CLAUDE_PLUGIN_ROOT}/padroes/<perfil>/`.
2. Camadas da etapa: as que têm um padrão em `paths:` (no frontmatter) que cobre
   algum arquivo da etapa. Etapa que escreve teste inclui `testes`.
3. Para cada camada: o arquivo do plugin e, se existir, `.claude/rules/<camada>.md`
   do projeto. Se a regra do projeto tiver `substitui: true`, fica só ela.
4. As outras regras de `.claude/rules/` cujos `paths:` cobrem algum arquivo da
   etapa (as que não têm `paths:` valem para todas).

Use caminhos absolutos (os da worktree, numa spec em paralelo).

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

A verificação é a que o implementador da última etapa rodou e relatou. Se algum
comando falhou, chame um `fluxo:corretor` com a saída da falha, os padrões dos
arquivos que falharam e o roteiro de verificação para rodar de novo. Isso não conta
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
sozinho os padrões a partir do diff. Não passe a ele o que os outros subagentes
relataram. Revisores de specs em paralelo rodam em paralelo.

**Decidir**, pelo relatório:

- Veredito "volta para a spec": pare, como no passo 8.
- Achados `bloqueia` e `ajuste`: vão para a correção.
- `nota`: não se corrige; vai para o relatório.
- Sem `bloqueia` nem `ajuste`: siga para a entrega.

**Corrigir.** Anote o último commit da branch (`git rev-parse <branch>`) e chame um
subagente `fluxo:corretor` com o caminho da spec, a branch (e a worktree, numa spec
em paralelo), o formato dos commits (`fix: <o que muda> [<REF>]`, sem coautoria),
os achados como vieram, com `arquivo:linha` e o que fazer, os padrões das camadas
dos arquivos dos achados, montados como no passo 8, e o roteiro de verificação
para rodar no fim. Ajuste as marcações de critério que o relato mudar.

**Revisar de novo, só as correções.** A segunda revisão olha só os commits da
correção e os achados anteriores: `Entrada: <branch> --base <base> --desde <commit
anotado>`, mais os achados da revisão anterior, como vieram. Mesmo modelo e
esforço.

**Limite: 2 ciclos de correção.** Se depois da segunda correção a revisão ainda
trouxer `bloqueia`, pare a spec e chame o usuário com o relatório e o que já foi
tentado. Se sobrar só `ajuste`, siga e registre em "Notas da revisão".

## 12. Conferir a coautoria

Antes de entregar:

```bash
git log --format=%B <base>..<branch> | grep -iE '^co-authored-by:|generated with'
```

Se aparecer algo numa branch ainda sem push, reescreva as mensagens:

```bash
git rebase <base> --exec 'git commit --amend --no-edit -m "$(git log -1 --format=%B | grep -viE "^co-authored-by:|generated with")"'
```

Numa branch que já tem push, isso pede force push: pergunte antes.

## 13. Entregar

Uma spec de cada vez, com os comandos dentro da worktree dela, se houver.

### Branches locais

Sem push, sem PR e sem transição para `em_revisao`. A branch fica pronta para a
próxima spec empilhar sobre ela. Guarde para o relatório as notas que iriam no PR.

### PRs

`git push -u origin <branch>` e `gh pr create --base <base>`. Se a branch já tem PR,
não crie outro: atualize o corpo com `gh pr edit`. O título é
`<tipo>: <título da spec> [<REF>]` (`feat: trocar a senha pelo perfil [PES-123]`) e o
corpo é assim, em português, sem "Generated with" nem outra atribuição:

```markdown
Implementa a [spec NN de <grupo> — <título>](<link da spec na branch>). <Uma ou duas
frases do problema e do que muda para quem usa.> <Versão: "não abre versão; a
entrada do changelog vai num PR próprio, pelo `/fluxo:entregar`", ou "sai sozinha
na vX.Y.Z".>

<Se empilhado: "Empilhado sobre #N (spec MM): revisar e fazer merge depois dele.">

### O que muda

**<Lado ou peça>.** <Prosa: o que mudou e por quê, citando classes, rotas e
arquivos.>

### Critérios de aceite

- [x] <critério da spec> (<a evidência: qual teste, ou "conferido no código; falta
  o teste manual">)
- [ ] <critério não atendido> (<por quê>)

### Notas da revisão

<Só se sobrou achado do /fluxo:revisar sem correção: o achado e por que ficou.
Remova a seção se não houver.>

Jira: <CHAVE>
```

Se a spec tiver `jira`, no card: link remoto para o PR
(`createJiraIssueRemoteIssueLink`), comentário curto com o PR e o que ficou pendente,
e transição para `jira.status.em_revisao` se estiver configurado. Operações fora da
lista de ferramentas vêm do `discover` do Atlassian MCP.

Depois, tire a worktree da spec, se houver (passo 6).

## 14. Relatório

Quando todas as specs terminarem, no idioma do usuário:

- uma linha por spec: o que entregou, branch ou PR com a base, o revisor usado e
  os ciclos de revisão;
- com PRs empilhados, a ordem de merge, de baixo para cima, e que cada PR filho tem
  que ser redirecionado para `git.base` depois do merge do pai: o
  `/fluxo:entregar` faz isso para todas as pilhas, e rodar de novo o
  `/fluxo:implementar` na spec também;
- que, depois dos merges, o `/fluxo:entregar` escreve o changelog, abre o PR de
  release e conclui os cards que chegarem à produção;
- as specs aguardando ou de fora, e o que cada uma espera;
- as que aguardam vaga: o merge de qualquer PR de spec libera uma, e basta rodar
  de novo; se o usuário mandou passar do limite, quantos PRs de spec ficaram
  abertos;
- pontos de atenção: os achados `nota` e os `ajuste` que ficaram, suposições,
  testes que falharam ou não rodaram, e o que o usuário precisa fazer (migração,
  variável de ambiente, passo manual);
- depois de uma parada: as branches com commit WIP e as worktrees que o git não
  deixou tirar, com o caminho;
- onde o projeto segue outro jeito que o padrão do plugin sem regra que o
  registre, com a regra de `.claude/rules/` que você sugere;
- o que precisa mudar nas specs, se houver.

Relate a verificação como os subagentes a relataram: nunca diga que passou o que
ninguém rodou.
