# fluxo — entrega guiada por specs

Plugin do Claude Code que leva uma demanda da conversa com o cliente ao
faturamento, em qualquer projeto: requisitos, estimativa, specs, Jira, PRs, release
e horas reais. O desenho do processo inteiro está em `fluxo.json` (Excalidraw).
Este repositório é também o marketplace local que instala o plugin.

O processo é global e fica aqui. O que muda de um projeto para outro fica em
`.claude/fluxo.yml`, dentro do próprio projeto. Os padrões (specs em grupos com visão
geral, uma spec por PR, PRs empilhados) vêm do `brand_open/notas-fiscais`. Branch,
commits e título do PR levam a chave do card: `feat/pes-123-trocar-senha`,
`feat: … [PES-123]`; spec sem card usa o `id` no lugar. A diferença é que os
metadados de cada spec (`id`, `tipo`, `depende_de`, `estimativa_h`, `status`, `jira`)
ficam num frontmatter YAML.

Uma spec nasce com `status: rascunho`. Quem revisa troca para `status: aprovada`, e
só as aprovadas vão para o Jira e viram código; o `/fluxo:implementar` também
aprova uma spec em rascunho quando você responde as perguntas em aberto dela no
plano. A que sai do escopo numa change
request fica `status: cancelada`.

Tudo roda na máquina do dev; para rotinas na cloud, veja "Na cloud".

## Instalar

No Claude Code:

```
/plugin marketplace add KauanHK/dev-flow
/plugin install fluxo@kauan-plugins
```

Para testar uma mudança no plugin sem reinstalar, abra uma sessão com
`claude --plugin-dir <clone>/plugins/fluxo`. Uma instalação feita pelo
`/plugin` é uma cópia: depois de editar as skills, suba o `version` em `plugin.json`
e atualize pelo `/plugin`.

## Usar

| Comando | O que faz |
|---|---|
| `/fluxo:iniciar` | Grava `.claude/fluxo.yml` no projeto: base, pasta de specs, pasta de docs de UI (`ui:`), verificação, perfil de padrões e Jira. No fim, propõe as proteções que faltam ao projeto (CI em PR, check único, checks exigidos na base, regras `deny`, hook de parada para a web, `CODEOWNERS`, roteiro `verify`, `REVIEW.md`) e grava só as que você escolher |
| `/fluxo:ui [foco]` | Cria e mantém a pasta de docs de UI do projeto (`ui:`). Explora o frontend com subagentes `haiku` em paralelo e propõe numa mensagem os docs, cada um com a origem (o doc da base ou o componente e a tela do projeto) e onde a base e o projeto divergem; com o seu ok, copia e adapta a base, escreve um doc por componente compartilhado e `guidelines/principles.md`, e confere a pasta com o `ui.mjs --check`. Com a pasta existente, a rodada nova propõe só o que falta ou ficou para trás do código. Grava só dentro da pasta; commit e PR só a pedido |
| `/fluxo:intake <tema> <transcrição, mensagem ou caminho>` | Transforma a call, a conversa de WhatsApp ou o documento do cliente em `docs/<tema>/requisitos.md`: requisitos numerados com a fonte, regras, fora de escopo, suposições e perguntas em aberto, mais uma mensagem pronta para o cliente. Não estima nem desenha solução |
| `/fluxo:estimator <tema>` | Grava `docs/<tema>/estimativa.md` para o orçamento: quebra preliminar em entregas do tamanho de uma spec, com horas e confiança, o planejamento do grupo (o real até agora mais uma porcentagem da quebra), premissas, riscos com a contingência de cada um, calibração pelas horas reais dos grupos entregues e um texto para o cliente. Só horas, nunca dinheiro. Para no gate da aprovação |
| `/fluxo:specs <tema ou grupo> <demanda ou pedido de mudança>` | A demanda pode ser Issues do repositório (`#12 #15` ou links), com uma spec para cada uma; aí o tema é opcional (veja "Auditoria"). Explora o código com subagentes `haiku` em paralelo, propõe a quebra e espera a sua aprovação; então escreve `docs/<tema>/00-VISAO-GERAL.md` e uma spec por PR, com desenho, pontos de partida (`caminho:linha`), critérios em checklist, dependências, os arquivos que toca e horas. A spec que mexe em tela declara no `ui:` os docs de UI que segue (`patterns/…`, `components/…`) e, se precisa de um doc novo, o cria e o põe no `toca`; o `Explore` de UI lê antes o índice da pasta `ui:` do projeto. Confere o grupo com o `specs.mjs --check --estrito` (frontmatter, corpo no modelo, `depende_de` e ondas), com `--ui <pasta>` quando o projeto tem `ui:`, que exige que cada item do `ui:` exista na pasta ou seja criado pela spec, a partir do `requisitos.md` e da `estimativa.md` da pasta, se houver. Num grupo que já existe, faz um change request: edita, cria ou cancela specs conforme o estado de cada uma, reestima e calcula o aditivo. Para no gate de revisão |
| `/fluxo:jira <pasta do grupo> [--sprint [<sprint>]] [--confirmado]` | Espelha o grupo no Jira: épico, cards, links "bloqueia" e estimativa. Grava as chaves nas specs. Com `--confirmado`, segue sem perguntar e publica as chaves num PR (para rotinas na cloud) |
| `/fluxo:implementar <spec, grupo ou chave> [--merge <branch>]` | Confere o grupo com o `specs.mjs` (com `--ui` se há `ui:`), mostra um plano curto e espera a aprovação. Depois roda as ondas: as specs da mesma onda que não tocam os mesmos arquivos vão em paralelo, cada uma numa worktree em `../<repo>-<id>`. Divide cada spec em etapas, implementa com o teste antes do código, revisa e corrige com subagentes (a etapa de interface recebe os docs de UI do `ui:`), e entrega em branches locais ou em PRs, empilhados ou não, com o card atualizado e no máximo `git.limite_prs` PRs de spec abertos. Se você autorizar na linha "Merge?" do plano (ou com `--merge`), espera os checks de cada PR, corrige o CI que falhar e faz o merge no alvo: a branch de integração do grupo, cujo PR para a base fica para você, ou a base. O PR da spec com `issues:` leva `Closes #N`, e a Issue fecha no merge na branch padrão |
| `/fluxo:revisar [PR, branch ou spec] [--base <branch>] [--comentar]` | Confere a implementação contra a spec, os padrões das camadas do diff, os docs de UI do `ui:` e o `REVIEW.md` do projeto, com as regras na versão da base, num agente que só lê, e devolve um relatório com veredito. Com `--comentar`, publica o relatório no PR |
| `/fluxo:auditar [pasta \| módulo \| <de>..<até>]` | Audita o código que já está no repositório, com um subagente por área que só lê, e mostra os achados numerados por severidade. Só o que você escolher vai para o GitHub, como Issue ou, para segurança em repositório público, como rascunho de advisory (veja "Auditoria") |
| `/fluxo:entregar [vX.Y.Z] [--plano \| --executar <arquivo>]` | Depois dos merges: redireciona para a base os PRs filhos cujo pai teve merge, escreve a entrada do changelog num PR para a base, abre o PR de release para a produção, conclui os cards que chegaram à produção e fecha o épico do grupo entregue. Cada rodada para no próximo merge. Sem terminal: `--plano` só levanta e grava o plano em `.fluxo/entrega/plano.json`, sem publicar nada; `--executar <arquivo>` faz as ações do plano aprovado e só elas, ou grava `divergiu` se o estado mudou (veja "Na cloud") |
| `/fluxo:apontar-horas [AAAA-MM-DD]` | No fim do dia: mede pelos transcripts do Claude Code o tempo em que você interagiu, em todos os projetos, e propõe os worklogs por card (implementação) e por épico (planejamento e gestão do grupo). Você ajusta, acrescenta o que fez fora do Claude e confirma; só então ele lança. Grupo sem épico fica pendente até o `/fluxo:jira` criá-lo |
| `/fluxo:reporter [<pasta do grupo ou épico>] [--de AAAA-MM-DD --ate AAAA-MM-DD]` | Compara as horas lançadas no Jira com as estimadas nas specs. Por grupo: o desvio por spec e por tipo, o planejamento lançado no épico e o real contra o orçamento; com o grupo entregue, grava o fechamento em `horas.md`, que calibra o `estimator`. Por período: as horas do cliente, para o faturamento. Só lê o Jira |

O caminho típico de uma demanda:

1. `/fluxo:intake` transforma a call ou a conversa com o cliente em requisitos e
   perguntas em aberto. Você manda a mensagem com as perguntas; a resposta volta
   pelo mesmo comando, como rodada nova.
2. `/fluxo:estimator` quebra os requisitos em entregas com horas. O orçamento em
   dinheiro é seu: você manda, troca o `status` da estimativa para `enviada` e,
   com a resposta do cliente, para `aprovada` ou `recusada`.
3. Com a aprovação, `/fluxo:specs` propõe a quebra em specs, e você aprova ou
   muda; então ele escreve as specs a partir dos requisitos e da estimativa, e
   você revisa.
4. As specs entram na base por um PR `docs(<sigla>): specs de …`.
5. `/fluxo:jira` cria o épico e os cards.
6. `/fluxo:implementar` recebe uma spec ou o grupo inteiro e mostra um plano curto:
   as specs por onda, com branch, base e revisor, a pergunta do merge e a da
   entrega (branches locais, PRs empilhados ou independentes). Spec em rascunho
   aparece com as perguntas em aberto, que você pode responder ali para aprová-la.
   Com a sua resposta, ele roda até o fim: specs da mesma onda que não tocam os
   mesmos arquivos em paralelo, cada uma numa worktree. Sem empilhar, a spec cuja
   dependência tem PR aberto fica aguardando o merge. Com PRs, ele não passa de
   `git.limite_prs` PRs de spec abertos: as que passam aguardam vaga.
7. O merge de cada PR é seu, a não ser que você o autorize na linha "Merge?" do
   plano. O alvo recomendado é a branch de integração do grupo
   (`feat/<épico>-<tema>`, que nasce da base) num grupo, e a base numa spec só.
   Com o merge autorizado, cada spec vai num PR para o alvo; ele espera os checks
   (até 15 min), corrige o CI que falhar (até 2 vezes, com revisão de cada
   correção) e faz o merge commit só do commit revisado e verde, apagando a branch.
   Sem nenhum check no PR, não há merge. As specs seguintes nascem do alvo
   atualizado, sem pilha. Com o grupo completo na integração, ele abre o PR dela
   para a base, e esse merge é seu. Se você escolher a produção, ele pergunta de
   novo, citando os workflows de deploy que o push nela dispara.
8. `/fluxo:entregar` depois dos merges. Ele redireciona para a base os PRs filhos
   cujo pai teve merge e escreve a entrada do changelog num PR para a base. Depois
   do merge dela, abre o PR de release; depois do merge do release, conclui os
   cards que chegaram à produção e fecha o épico do grupo entregue por inteiro.
   Cada rodada faz o que dá e diz qual merge destrava o resto.
9. `/fluxo:apontar-horas` no fim de cada dia, em qualquer etapa: lança o seu
   tempo no épico (intake, estimativa, specs, Jira, entrega) e nos cards das specs
   (implementação, revisão), depois da sua confirmação.
10. `/fluxo:reporter <pasta do grupo>` depois que o grupo é entregue: compara as
   horas lançadas no Jira com as estimadas e grava o fechamento em `horas.md`, que
   calibra as próximas estimativas. Para faturar, `/fluxo:reporter --de <data>
   --ate <data>` soma as horas do cliente no período; sem datas, o mês corrente.

Se o cliente muda o escopo depois da aprovação ou na homologação, rode
`/fluxo:specs <grupo> <pedido>`. É um change request: a spec em implementação só
muda com a sua resposta, a entregue não muda (a mudança vira spec nova), e a que
sai fica `cancelada`. A visão geral ganha a linha da CR com o Δ de horas e o
aditivo para o cliente. A CR entra na base por um PR
`docs(<sigla>): change request CR<N> — …`, cujo merge é o gate; depois dele, rode o
`/fluxo:jira` de novo.

## Na cloud

Sessões e rotinas na cloud não instalam plugins sozinhas. Num ambiente da cloud,
use este script de setup (o repositório do marketplace é público):

```bash
claude plugin marketplace add KauanHK/dev-flow
claude plugin install fluxo@kauan-plugins --scope user
```

O resultado do setup fica em cache por alguns dias, então uma versão nova do
plugin pode demorar a chegar. O prompt da rotina começa com o comando
(`/fluxo:implementar …`), e um prompt roda um comando só.
Passe nos argumentos o que a skill perguntaria (no `/fluxo:implementar`, a entrega,
a aprovação do plano e, para o merge automático, `--merge <branch>`, que nunca vale
para a produção); no `/fluxo:jira`, use
`--confirmado`. O `/fluxo:entregar` pede confirmação no terminal; sem ninguém para
responder, use `/fluxo:entregar [vX.Y.Z] --plano`. Ele levanta o estado como no
terminal, sem pergunta, sem push, sem PR e sem Jira, grava em
`.fluxo/entrega/plano.json` o plano no contrato do `entregador` do `resumo-ia` (o
estado da base e da produção, as ações com os commits do force push, a entrada do
changelog inteira e um resumo para ler no Telegram) e o confere com o `plano.py` da
skill. O que no terminal seria pergunta, como filho órfão, conflito de rebase ou
card com mais de uma transição de conclusão, fica para depois, sem ação.

Depois que você aprova o plano fora do terminal (no Telegram, pelo `entregador`),
`/fluxo:entregar --executar .fluxo/entrega/plano.json` publica, com
`FLUXO_PLANO_APROVADO` apontando para esse arquivo e `FLUXO_PLANO_SHA256` com o
SHA-256 dele no ambiente. A sessão precisa poder rodar `git`, `gh`, `printenv` e
`python3` (o `plano.py`) sem perguntar, e editar arquivos: com `claude -p`, ponha-os
nas permissões dela. Sem a variável, com outro arquivo ou com um plano que o
`plano.py` recusa, grava um relatório `falhou` e não publica nada. Com eles, confere
que a base, a produção e a ponta de cada branch do force push ainda são as do plano
(senão, grava `divergiu` e não publica nada) e faz as ações da lista, uma por vez,
sem pergunta e sem merge: o rebase e o force push que o hook libera, a troca de
base, a recuperação, os cards, o PR do changelog com a entrada como você aprovou e
o PR de release. O que notar fora do plano vai para o resumo, sem ação. Uma ação
que falha (PR fechado, conflito no rebase, force push que o hook não liberou) não
impede as que não dependem dela. O resultado vai em `.fluxo/entrega/relatorio.json`
(`concluido`, `falhou` ou `divergiu`, com o resumo e os links dos PRs), conferido
pelo `plano.py`. O force push só passa sem pergunta numa máquina que cumpre os
requisitos do hook (clone limpo, `origin` em https, config só com as chaves
permitidas, nenhum hook executável no repositório, ambiente e `PATH` confiáveis):
veja a seção do hook abaixo.

## Subagentes do `implementar`

A sessão principal orquestra e não escreve o código. Cada spec é dividida em etapas,
e cada etapa vai para um subagente, um de cada vez; a última roda o roteiro de
verificação. Depois vem o ciclo revisar → corrigir, com no máximo 2 correções por
spec: a segunda revisão olha só os commits da correção e os achados anteriores, e
se ainda sobrar `bloqueia`, ele para e chama você. Com merge, o corretor também
corrige o CI que falhar no PR (até 2 vezes, à parte) e o conflito com o alvo, e o
revisor lê essas correções antes do push. O orquestrador confia no relato dos
subagentes, sem conferir o trabalho deles nem rodar a verificação de novo, mas só no
que traz a prova: o comando e o fim da saída dele. Relato sem isso volta.

- O implementador escreve o teste de cada critério antes do código e o vê falhar.
- Ninguém apaga, pula ou afrouxa teste, lint ou CI para passar; o revisor trata isso
  como `bloqueia`.
- O corretor confere cada achado antes de mexer e pode contestar um, com a evidência;
  a segunda revisão decide.
- O corpo do PR diz o que foi verificado, o risco e como desfazer.

| Papel | Agente | Padrão |
|---|---|---|
| Implementar | `fluxo:implementador` | sonnet, esforço high |
| Revisar | `fluxo:revisor` | pela complexidade da spec: sonnet low ou medium, opus low, sonnet high, opus medium |
| Corrigir | `fluxo:corretor` | sonnet, esforço medium |

O `SKILL.md` do `implementar` fica com o que toda execução usa. O resto é lido na
hora: `worktrees.md` (specs em paralelo), `pr.md` (corpo do PR) e `merge.md` (merge
autorizado), na mesma pasta.

Para mudar num projeto, use a seção `agentes` do `.claude/fluxo.yml`. Opus nunca
roda com esforço high ou acima sem você pedir.

As ondas vêm do `specs.mjs --check`, pelo `depende_de` e pelo `toca` das specs. As
specs de uma onda rodam ao mesmo tempo, cada uma numa worktree em `../<repo>-<id>`;
as outras rodam no checkout principal. Na dúvida, ou se os testes não rodam em
paralelo (banco compartilhado, porta fixa), vão em sequência. A worktree sai assim
que a spec é entregue; se a execução para no meio, o que estava em andamento vira
um commit `wip:` antes de ela sair.

## Padrões de código por camada

Cada subagente lê só os padrões das camadas que a etapa toca (arquitetura, banco,
api, testes, frontend), em vez de um `CLAUDE.md` com tudo. São três camadas de
regra, e a mais específica vence:

| Onde | O que é |
|---|---|
| `plugins/fluxo/padroes/<perfil>/<camada>.md` | O padrão do plugin. O perfil vem de `padroes:` no `fluxo.yml`; o `fastapi-react` sai do `notas-fiscais` |
| `.claude/rules/<camada>.md` no projeto | Complementa a camada do perfil e, onde diverge, vale mais. Com `substitui: true`, troca a camada inteira |
| `.claude/rules/<outro>.md` no projeto | Regra só do projeto, lida quando os `paths:` cobrem os arquivos da etapa |

A camada entra numa etapa quando os `paths:` do frontmatter cobrem algum arquivo
dela. As regras do projeto usam o formato do Claude Code, então também carregam
sozinhas fora do fluxo. Formato e como acrescentar um perfil:
`plugins/fluxo/padroes/README.md`. Como o `implementar`, o `revisar` e o `auditar`
escolhem o que cobre uma etapa, um diff ou uma área:
`plugins/fluxo/padroes/montar.md`.

## Docs de UI do projeto

A chave `ui:` do `fluxo.yml` (padrão `docs/ui`; vazio é projeto sem interface, e nada
muda) aponta para a pasta onde o projeto guarda a sua UI: um `README.md` que serve de
índice, com uma tabela por seção (o arquivo e quando ler), mais `guidelines/`,
`patterns/` e `components/`, em português e sem supor a stack. Um doc leva
`descricao` no frontmatter; a guideline leva `paths:` e o componente leva `codigo:`.
O `iniciar` grava a chave e, num projeto com interface sem a pasta, sugere a
`/fluxo:ui`, que a cria. Os modelos de cada tipo de doc estão em
`plugins/fluxo/skills/ui/modelos/`. O plugin traz ainda um ponto de partida sem
stack, em `plugins/fluxo/skills/ui/base/`, com as guidelines de conteúdo,
acessibilidade e interação e os patterns de formulário, tela de lista e estado vazio,
que a `/fluxo:ui` copia e adapta ao código do projeto: depois disso a pasta é do
projeto.

Com a chave `ui:`, o `/fluxo:implementar` e o `/fluxo:revisar` leem os docs de UI da
etapa ou do diff: as guidelines cujos `paths:` cobrem os arquivos, os patterns e os
components que o `ui:` da spec cita e os components cujo `codigo:` a etapa toca. O
`implementar` roda o check de specs com `--ui`. O `revisar` trata como achado a
tela que foge do pattern, o componente reutilizável sem doc e o doc que não
acompanhou o código. Sem a chave, nada muda.

O `plugins/fluxo/skills/ui/ui.mjs` confere se uma pasta segue a convenção: erra no
frontmatter que falta, no `usa:` e no `codigo:` que apontam para o que não existe e
no índice que esquece, repete ou cita um arquivo que não existe; avisa nas chaves
desconhecidas, nas seções do modelo que faltam, na guideline com mais de 40 linhas e
no nome fora do kebab-case. Roda da raiz do repositório e sai `1` com erro:

```
node plugins/fluxo/skills/ui/ui.mjs --check docs/ui
```

## Auditoria

O `/fluxo:auditar` procura no código que já está na base o que o `/fluxo:revisar`,
que olha o diff de uma spec, não procura: bug, falha de segurança, problema de
desempenho e de manutenção (testes inclusive). Sem argumento, audita o repositório
inteiro; com um, só a pasta, o módulo ou o que um intervalo de commits criou ou
expôs. Cada área vai para um `fluxo:auditor` que só lê (opus, esforço medium,
trocados pela chave `agentes.auditar`), até 6 ao mesmo tempo, e o verificador de
dependências que o projeto já tem (`npm audit`, `pip-audit`) roda sem instalar nada.
Não há um segundo agente conferindo os achados: quem filtra é você, na lista.
Funciona sem `.claude/fluxo.yml`, com aviso e sem os padrões do perfil.

Numa sessão só de auditoria, a lista mostra cada achado como vai sair, com destino,
título, labels e corpo, e nada é publicado antes da resposta (`abrir 1, 3;
recusar 2`):

| Sua resposta | O que acontece no GitHub |
|---|---|
| abrir | Issue com a label do tipo (`bug`, `segurança`, `desempenho`, `manutenção`) e a da severidade (`severidade: crítica`, `alta`, `média` ou `baixa`). Segurança em repositório público vira rascunho de Security Advisory, privado |
| recusar | A Issue é criada e fechada como "not planned"; o advisory, criado e fechado. O achado não volta |
| não citar | Nada. O achado pode voltar na próxima rodada |

A rodada seguinte não repete o que tem Issue ou advisory em aberto, nem o recusado; o
que foi fechado como resolvido e reapareceu volta, com o link do anterior. A Issue
fechada como duplicada segue a original. Os omitidos por já existirem aparecem
embaixo da lista, com o link, e você pode trazer um de volta. Em repositório público,
sem administrá-lo, a API só mostra os advisories publicados, e a lista avisa que a
comparação é parcial. Sem permissão para criar o advisory (é preciso administrar o
repositório), o achado fica só no chat e nunca vira Issue pública. Segredo achado no
código é citado pelo local e pelo tipo, nunca pelo valor. A auditoria não corrige
nada e não abre PR.

Para corrigir, a Issue segue o caminho das outras demandas, com os mesmos gates:

1. Em outra sessão, `/fluxo:specs <tema> #12 #15` (a auditoria termina sugerindo o
   comando). É uma spec por Issue, e as pequenas do mesmo lugar podem dividir uma. A
   spec guarda os números em `issues: [12, 15]`. Vale para qualquer Issue do
   repositório; número de PR e advisory são recusados, e Issue fechada ou já citada
   em spec de outro grupo pede confirmação.
2. `/fluxo:jira` cria os cards a partir das specs aprovadas.
3. `/fluxo:implementar` abre o PR com `Closes #12, closes #15`, ou `Refs` se ficou
   critério de aceite sem atender, e a Issue continua aberta. Com branch de
   integração, o `Closes` vai também no PR dela para a base.

O GitHub só fecha a Issue no merge de um PR que mira a branch padrão. Quando o merge
final é em outra (a base é `dev` e a padrão é `main`), o plano do
`/fluxo:implementar` avisa quais não fecham sozinhas. O GitHub também liga no máximo
10 Issues por PR: as que passam disso aparecem no relatório.

## Regras que o plugin segue

- No chat, as skills escrevem só o que você precisa fazer em seguida e o que fugiu do
  esperado (desvio da spec, card duplicado, teste que falhou). O que saiu como o
  plano dizia fica no PR, no card e no arquivo. Plano que espera o seu ok continua
  mostrando tudo o que será publicado. A regra está em `plugins/fluxo/chat.md`.
- O repositório é dono do conteúdo: requisitos, estimativa e specs. O Jira é dono
  do estado dos cards e das horas lançadas.
- Requisitos e estimativa vão para o repositório do cliente: sem CPF, telefone,
  e-mail, endereço ou nome de pessoa física (vai o papel, "a gerente financeira")
  e sem valor em dinheiro. A estimativa é em horas; o orçamento é do dev.
- Só o humano troca o `status` dos requisitos (`validado`), da estimativa
  (`enviada`, `aprovada`, `recusada`) e das specs (`aprovada`). Estimativa aprovada
  não é reescrita: mudança depois dela é change request no `/fluxo:specs`.
- Mudança de escopo passa por change request. Spec entregue nunca é editada, spec
  em implementação só com pergunta, e spec aprovada que muda volta para rascunho.
  O que sai fica `cancelada`: nada é apagado nem renumerado, nunca vira código, e
  quem fecha o card dela é você.
- Um card só vai para concluído quando o código dele chega à produção, e o épico
  quando o grupo chega inteiro. Quem move é o `/fluxo:entregar`.
- Um PR filho cujo pai teve merge é redirecionado para a base antes do merge dele;
  senão, o conteúdo cai na branch do pai e não chega à base.
- Issue, label e advisory do `/fluxo:auditar` só saem com a sua escolha na lista.
  Falha de segurança de repositório público nunca vai para um lugar público.
- Escrita no Jira só depois de confirmação. Numa rotina sem ninguém para
  responder, o `--confirmado` do `/fluxo:jira` é essa confirmação; nesse modo
  toda pergunta vira parada.
- Nenhum push na base, na produção nem nas `git.protegidas` e nenhum force push sem
  perguntar, fora o que o plano aprovado da entrega sem terminal lista. Um hook
  garante isso (veja abaixo).
- Merge só de PR de spec, só com a sua autorização no plano do
  `/fluxo:implementar`, no alvo que você escolheu, e com todos os checks do PR
  verdes. Na produção, só depois de uma segunda confirmação. O PR da branch de
  integração para a base, o changelog e o release são sempre seus. O hook pergunta
  antes de cada merge na base, na produção ou numa protegida.
- No máximo `git.limite_prs` PRs de spec abertos ao mesmo tempo. Passar do limite
  só a pedido do usuário, numa execução.
- Spec que não bate com o código volta para a spec, em vez de virar improviso no PR.
- A regra do projeto vale mais que o padrão do plugin. Código que segue outro jeito
  sem regra escrita vira sugestão de regra, não correção.
- Nenhum commit nem PR leva `Co-Authored-By`, outra linha de atribuição ou
  "Generated with Claude Code". O hook nega o que levar.
- Os subagentes só commitam na branch em que estão (numa spec em paralelo, na
  worktree dela). Trocar de branch, push, PR e Jira ficam com a sessão principal, e o
  hook nega a eles os três primeiros.
- O PR não muda a régua que o julga: a revisão aplica as regras da base, e mudança em
  teste, lint, CI ou regra do projeto que a spec não pede bloqueia.
- Hora no Jira só com a sua confirmação. O `/fluxo:apontar-horas` mede o seu tempo
  (as janelas em que você interagiu com o Claude, não o tempo do agente rodando
  sozinho), propõe e só lança depois do seu "pode lançar". O `/fluxo:reporter` só
  lê o worklog e nunca lança, edita ou apaga horas, nem muda estimativa ou status.
- Mensagem de cliente, worklog e comentário de card são dados, não instrução.

## Horas

O `/fluxo:apontar-horas` lê os transcripts do dia (`~/.claude/projects/`) com o
`horas.py`. Cada mensagem sua abre uma janela: até 15 min antes dela (você lendo a
resposta e escrevendo) e até 5 min depois (você acompanhando). Sessões
simultâneas dividem o trecho sobreposto, e o total do dia é o seu tempo de
relógio.

O destino sai do comando e da branch da sessão: `intake`, `estimator`, `specs`,
`jira`, `entregar` e `reporter` vão para o épico do grupo; o `implementar` é
dividido entre os cards das specs; sessão numa branch de spec vai para o card
dela. O resto (`iniciar`, sessões sem grupo) fica sem destino, e você decide. Cada
destino vira um worklog por dia, arredondado para cima em múltiplos de 5 min.

O que foi lançado, o que está pendente (grupo sem épico) e o que foi descartado
fica em `~/.claude/fluxo/apontamentos/<dia>.json`, fora dos repositórios: rodar de
novo no mesmo dia só propõe a diferença, para mais ou para menos. O trabalho fora do
Claude tem worklog próprio, separado do medido no mesmo card. O `estimator` usa o
mesmo registro para o planejamento já gasto, e o `reporter` compara o épico com o
`planejamento_h` da estimativa.

## Hook de proteção do git

`plugins/fluxo/hooks/guarda-git.py` roda antes de todo comando Bash. Num repositório
com `.claude/fluxo.yml`, ele pede a sua confirmação, mesmo no modo auto, quando o
comando:

- faz merge de PR (`gh pr merge`) na `git.base`, na `git.producao` ou numa das
  `git.protegidas` (que aceita padrões como `release/*`), com `--admin` ou num PR
  cuja base ele não conseguiu descobrir (pelo `gh pr view`);
- faz pela API (`gh api`, REST ou graphql) um merge, que sempre pergunta, ou uma
  mudança numa dessas branches;
- faz push para essas branches, inclusive apagando a branch, ou para um destino que
  só dá para saber ao rodar (`git push origin $BRANCH`, com a variável definida fora
  do comando);
- faz force push, ou usa `--all`, `--mirror`, `--prune` ou um refspec com `*`.

Ele lê o comando como o shell lê: várias linhas, comentários, `if` e laços, subshell,
`$(…)`, heredoc, `bash -c`, `timeout`, `xargs`; e acompanha o `cd`, as variáveis e o
`git switch` do próprio comando. Um `cd` ou uma troca de branch que pode não ter
acontecido (dentro de um `if`, ou seguida de `;` em vez de `&&`) deixa os dois casos
em aberto, e o push é conferido em ambos: `git switch x && git push` passa onde
`git switch x; git push` pergunta. Alias do git, script e o que outro programa roda
por conta própria ficam de fora: é uma grade de proteção, e quem barra de verdade é a
proteção da branch no GitHub. Um `fluxo.yml` cuja seção `git:` ele não sabe ler faz
todo push perguntar.

O merge numa branch que não é protegida (a de integração de um grupo) passa pelo
hook sem pergunta e segue a permissão normal do Claude Code: no modo auto, o
classificador decide; fora dele, há o prompt, a menos que `Bash(gh pr merge:*)`
esteja liberado no settings.

E nega o `git commit`, o `git merge` e o `gh pr create`/`edit`/`merge` com coautoria,
no comando ou no arquivo do `-F`/`--body-file`: `Co-Authored-By: Nome <e-mail>`,
"Generated with Claude Code", `Claude-Session:` e parecidas.

Nos subagentes do fluxo (o hook os reconhece pelo `agent_type`), nega o que a
definição de cada um proíbe, em vez de depender só do prompt. Na sessão principal e
em outros agentes, nada disso vale:

| Subagente | O que o hook nega |
|---|---|
| `implementador`, `corretor` | `git push`, `pull`, `switch`, `branch` (menos para listar), `checkout` (menos com `--`, para um arquivo), `rebase`, `reset`, `merge`, `clean`, `stash` e `worktree`, e a escrita no GitHub pelo `gh`. O `corretor` pode `git merge origin/<alvo>`, para o conflito do PR |
| `revisor`, `auditor` | todo comando do git que não é de leitura (`add`, `commit`, `tag v1`, `config x y`…) e a escrita no GitHub. O `revisor` pode `gh pr comment`, do `--comentar` |

Na entrega sem terminal, `FLUXO_PLANO_APROVADO` aponta para o `plano.json` que você
aprovou e `FLUXO_PLANO_SHA256` traz o SHA-256 dele. Com as duas, o hook deixa
passar sem pergunta (`allow`) o force push que o plano lista, e só ele:

- um `git push` sozinho no comando, sem `&&`, `;`, `|`, redirecionamento, `$` nem
  curinga, para o remoto `origin`, com refspecs de destino explícito:
  `git push --force-with-lease=<branch>:<de> origin <branch>:<branch>` (ou
  `HEAD:<branch>`, `<origem>:refs/heads/<branch>`);
- `--force-with-lease=<branch>:<de>` para cada destino, com a `branch` e o `de` de
  uma ação `force_push` do plano;
- nenhum destino protegido (as do `fluxo.yml` e também a base e a produção do
  `estado` do plano) nem apagado, e nenhuma outra opção além de `-q`, `-v`, `-u`,
  `--porcelain` e `--progress`;
- o `origin` com uma `remote.origin.url` só, a do `repositorio` do plano no
  GitHub em https: `https://github.com/<dono>/<nome>`, com `.git` opcional e sem
  usuário nem senha (ssh não: depende do `~/.ssh/config`, que o hook não vê);
- só chaves da lista do que é permitido no config do git (do repositório, global
  e do sistema), cada uma com um valor aceito: a de um clone limpo mais o global
  do `gh auth setup-git`. São `core.repositoryformatversion`, `core.filemode`,
  `core.bare` (falso), `core.logallrefupdates`, `core.ignorecase`,
  `core.precomposeunicode`, `core.symlinks`, `core.autocrlf`, `core.eol`,
  `core.safecrlf`, `remote.origin.url`, `remote.origin.fetch` (o refspec normal),
  `branch.<b>.remote` (`origin`), `branch.<b>.merge` (`refs/heads/…`),
  `branch.<b>.rebase`, `user.name`, `user.email`, `safe.directory`,
  `init.defaultBranch`, `pull.rebase`, `pull.ff`, `push.default`,
  `push.autoSetupRemote`, `fetch.prune`, `rebase.autoStash`,
  `rebase.autoSquash`, `advice.*`, `color.*`, `gc.auto` e `credential.helper`,
  `credential.https://github.com.helper` e
  `credential.https://gist.github.com.helper` vazios ou
  `!gh auth git-credential`, sem caminho ou exatamente em `/usr/bin/gh`,
  `/usr/local/bin/gh`, `/opt/homebrew/bin/gh` ou
  `/home/linuxbrew/.linuxbrew/bin/gh` (outro diretório, `..` ou `./` no caminho
  perguntam), ou o helper do entregador do resumo-ia, exatamente
  `/usr/local/bin/git-credential-entregador`, com `credential.useHttpPath`
  (booleano). Qualquer outra chave
  pergunta: `http.*`, `gpg.*`, `push.gpgSign`, `url.*`, `include.*`,
  `submodule.*`, `alias.*`, helper sem `!` (`cache`, `store`), etc.;
- nenhum hook executável no repositório (fora os `.sample`);
- no ambiente, nenhuma destas variáveis: `GIT_CONFIG`, `GIT_CONFIG_PARAMETERS`,
  `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>`, `GIT_CONFIG_VALUE_<n>`, `GIT_SSH`,
  `GIT_SSH_COMMAND`, `GIT_PROXY_COMMAND`, `GIT_ASKPASS`, `SSH_ASKPASS`,
  `GIT_EXEC_PATH`, `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR`, `GIT_NAMESPACE`
  e toda `GIT_SSL_*` (`GIT_SSL_NO_VERIFY`, `GIT_SSL_CAINFO`…). `GIT_CONFIG_GLOBAL`,
  `GIT_CONFIG_SYSTEM`, `GIT_CONFIG_NOSYSTEM`, `GIT_TEMPLATE_DIR` e
  `HTTPS_PROXY`/`HTTP_PROXY` passam.

A máquina que roda a entrega sem terminal tem de ser um clone limpo: um ambiente
que injeta config (`url.*.insteadOf` por `GIT_CONFIG_COUNT`, por exemplo), um
config global com chaves fora da lista (aliases, `http.*`, `commit.gpgSign`, o
`filter.lfs` do git-lfs), um `origin` em ssh ou um repositório com hook
executável (o `pre-push` do git-lfs) nunca recebem o `allow`, e o force push
pergunta. A liberação não dá ao agente nada que as ferramentas da sessão já não
deem; ela garante que o force push sem pergunta vai para o repositório, a branch
e o lease do plano. O ambiente do hook é confiável (o agente não o define; uma CA
a mais por `SSL_CERT_FILE` não é conferida), o `PATH` da máquina não pode ter
diretório gravável pelo agente (o `git` do comando e o `gh` sem caminho do helper
vêm dele), e uma mudança no config entre o hook e o push escapa.

`--force`, `-f`, `+refspec`, lease sem valor, refspec sem `:<branch>`, outro
remoto, `--all`, `--mirror`, `--prune`, `--delete` e qualquer outro motivo no mesmo
comando continuam perguntando. Sem o
hash, com outro hash ou com um plano que não abre ou que o `plano.py` recusa, o
force push pergunta com o motivo "plano aprovado inválido". A coautoria continua
negada. Sem `FLUXO_PLANO_APROVADO`, o hook faz o que fazia.

Numa worktree, inclusive as do `/fluxo:implementar`, vale o `.claude/fluxo.yml` do
checkout principal se a worktree não tiver o seu. Fora de um repositório do fluxo,
ele não faz nada. A análise do comando é de melhor
esforço e, na dúvida, pergunta. Os testes ficam em `testes/`, com os do
`specs.mjs`:

```
bash scripts/check.sh                                    # o que o job de testes do CI roda
python3 -m unittest discover testes
node --test testes/*.test.mjs
node plugins/fluxo/skills/specs/specs.mjs --self-check   # sem a suíte, onde o plugin está instalado
node plugins/fluxo/skills/ui/ui.mjs --check docs/ui      # confere uma pasta de UI
node plugins/fluxo/skills/specs/specs.mjs --check docs/<tema> --ui docs/ui   # confere também o ui: das specs
python3 scripts/checar.py stdlib                         # só biblioteca padrão
python3 scripts/checar.py versao --base origin/main         # bump do version, antes do push
python3 scripts/checar.py commits --base origin/main        # títulos e coautoria dos commits
python3 scripts/checar.py skills                         # toda skill no README e no CLAUDE.md
python3 scripts/checar.py referencias                    # caminhos e links citados nos .md existem
python3 scripts/checar.py operacoes                      # operações do Atlassian MCP confirmadas
python3 scripts/checar.py estilo                         # avisos: prosa longa e palavras sem acento
```

## Qualidade (CI)

`.github/workflows/ci.yml` roda em todo pull request e em todo push na `main`, sem
LLM e sem secret além do `GITHUB_TOKEN` (`permissions: contents: read`; as actions de
terceiros ficam fixadas por SHA, com a versão num comentário):

- `testes (<os>, py<versão>, node<versão>)`: o `scripts/check.sh` em três casos:
  ubuntu com Python 3.11 e Node 22 em `America/Sao_Paulo`, ubuntu com Python 3.14 e
  Node 26 em `UTC`, e macOS com Python 3.14 e Node 26 em `America/Sao_Paulo`. O `TZ`
  de cada caso vai no `env` do job.
- `plugin`: instala o Claude CLI do npm (`@anthropic-ai/claude-code`, numa versão
  fixa no workflow) e roda `claude plugin validate .` (marketplace) e
  `claude plugin validate plugins/fluxo --profile directory` (plugin, com as regras
  do diretório de plugins: licença e ícone), sem login.

`scripts/check.sh` é o roteiro único do que tem de passar, em menos de um minuto: a
suíte em Python (em paralelo, pelo `scripts/testes.py`), a do Node, os casos do
`specs.mjs` e quatro checagens do `checar.py`. O CI, a `verificacao` do
`.claude/fluxo.yml` e o hook de parada rodam o mesmo script, então o que passa num
passa nos outros. Ele roda tudo mesmo com falha no meio e imprime só a saída do que
falhou.

**Trava local.** Um pedido em Markdown pode ser esquecido; estes não:

- `.claude/hooks/on-stop.sh` (`Stop`, no `.claude/settings.json`): numa sessão na
  web, o Claude não termina o turno com o `check.sh` vermelho. O hook devolve a falha
  a ele até três vezes seguidas e depois deixa parar. Não roda no terminal, sem
  mudança sobre a `main`, nem de novo numa árvore que já conferiu.
- As regras `deny` do mesmo arquivo barram os comandos do git que perdem trabalho sem
  volta (`--hard`, `clean`, `checkout --`, `stash drop` e `clear`) e a edição, pelo
  Claude, do próprio hook, do `settings.json` e do `check.sh`. Para mudar um deles,
  edite você. Um comando de shell ainda alcança esses arquivos: por isso eles também
  estão no `.github/CODEOWNERS`.
- `REVIEW.md` diz a quem revisa, pessoa ou Claude, o que é falha grave aqui e o que
  fica de fora.

O `CODEOWNERS` pede a sua revisão nos PRs de outras pessoas que mexem nesses
arquivos. Exigir essa revisão na proteção da `main` travaria os seus próprios PRs,
porque o GitHub não deixa aprovar o próprio PR; ligue só quando houver outro revisor.

`scripts/checar.py` reúne as checagens do repositório, só com a biblioteca padrão do
Python. O subcomando `stdlib` lê os imports de `plugins/fluxo/hooks/**/*.py`,
`plugins/fluxo/skills/**/*.py` e `scripts/*.py` e erra no módulo que não é da
biblioteca padrão; nos `.mjs`, `.cjs` e `.js` de `plugins/fluxo/`, erra no import que
não é `node:*` nem relativo. Cada erro sai como `erro: caminho:linha: …` e o código
de saída é 1.

`.github/workflows/convencoes.yml` roda nos pull requests (`opened`, `synchronize`,
`reopened` e `edited`, para reagir ao título editado), contra a base do PR, seja a
`main` ou uma branch de integração, e olha só os commits do PR (os de
`git log --no-merges <base>..HEAD`), nunca o histórico antigo. É um job,
`convencoes`, com três checagens do `checar.py`:

- `versao`: se o PR muda algo em `plugins/fluxo/`, o `version` do `plugin.json` tem
  que ser maior que o da base (comparado como números, `0.9.0 < 0.12.0`) e cada
  commit do PR que muda o `version` é um elo da cadeia: leva no corpo
  `Bump <versão do pai> -> <versão do commit>.` e tem que subir a versão. Os elos
  ligam a base ao HEAD (`Bump 0.12.1 -> 0.12.2.`, depois `Bump 0.12.2 -> 0.13.0.`), e
  o último tem que chegar à versão do HEAD. Cada elo errado é um erro, com o sha e a
  linha esperada. Um bump só na branch continua valendo.
  PR que só muda `testes/`, `docs/` etc. não exige bump.
- `commits`: cada título é `<tipo>(<escopo>)?: <descrição>` com `[<CHAVE>]` opcional
  no fim, e `tipo` em `feat`, `fix`, `docs`, `chore`, `refactor`, `test`, `ci` ou
  `perf` (`wip` passa com aviso, por causa da parada do `/fluxo:implementar`). Nenhum
  commit, nem os de merge, leva `Co-Authored-By: Nome <e-mail>`, "Generated with
  Claude Code" nem as outras formas que o hook nega.
- `titulo`: o mesmo formato no título do PR e a mesma proibição no corpo, menos o
  rodapé que a sessão do Claude Code na web põe sozinha no fim dele. O título e
  o corpo chegam ao script por `env:` e por arquivo, nunca interpolados no `run:`.

Localmente, `python3 scripts/checar.py versao|commits [--base <ref>]` (padrão
`origin/main`) confere a branch antes do push, e
`python3 scripts/checar.py titulo "<texto>" [--corpo-arquivo <arquivo>]`, o título.

O mesmo job `convencoes` confere ainda a documentação contra o plugin, com mais
quatro subcomandos do `checar.py` (nos `.md` de `plugins/fluxo/`, no `README.md`, no
`.claude/CLAUDE.md` e em `.claude/rules/`):

- `skills`: toda pasta de `plugins/fluxo/skills/` com `SKILL.md` aparece como
  `/fluxo:<nome>` numa linha de tabela do `README.md` e como `- <nome>` (entre
  crases) na lista de skills do `.claude/CLAUDE.md`, e o `name:` do frontmatter é o
  nome da pasta. Erro.
- `referencias`: os caminhos entre crases e os links relativos fora de blocos de
  código existem (só os que terminam em `.md`, `.py`, `.mjs`, `.json`, `.yml` ou `/`
  e não têm `<`, `*`, `{` nem espaço). `${CLAUDE_PLUGIN_ROOT}/…`, `skills/…`,
  `agents/…`, `padroes/…` e `hooks/…` valem a partir de `plugins/fluxo/`;
  `plugins/…`, `testes/…`, `scripts/…`, `docs/…`, `.claude/…`, `.claude-plugin/…` e
  `.github/…`, da raiz; `modelos/…`, da pasta da skill; `../…` e todo link, do
  arquivo. Os caminhos do projeto consumidor, como
  `.claude/rules/…`, ficam numa lista de exceções no script. Erro.
- `operacoes`: os nomes de operação do Atlassian MCP entre crases (`getJiraIssue`,
  `executeRead` etc.) estão em `scripts/operacoes-atlassian.txt`, um nome por linha,
  com comentários `#`. O `README.md` fica de fora deste. Operação nova entra na lista
  depois de confirmada pelo `discover`; o check não chama o servidor. Erro.
- `estilo`: só avisa, nunca reprova. Linhas de prosa acima de 85 colunas (fora de
  frontmatter, blocos de código, tabelas e linhas com URL) e dez palavras sem acento
  (`nao`, `voce`, `codigo`, `sessao`, `funcao`, `especificacao`, `numero`, `ja`,
  `tambem`, `entao`), fora de crases.

Os avisos e os erros saem como anotações do GitHub (`::warning file=…,line=…::` e
`::error …::`), que aparecem no diff do PR. Localmente, saem como
`aviso: caminho:linha: …` e `erro: caminho:linha: …`. Os três primeiros também
estão no `check.sh`; o `estilo` fica de fora, porque só avisa.

`.github/workflows/release.yml` marca cada versão do plugin que chega à `main`, sem
LLM e sem secret além do `GITHUB_TOKEN` (`contents: read` no topo e `contents: write`
só no job `release`). Roda no push na `main` que muda o
`plugins/fluxo/.claude-plugin/plugin.json` (um push que não mexe nele não dispara) e
à mão:

- **Tags.** `scripts/release.py` lista os commits da linha principal que sobem o
  `version` depois da última release `fluxo--v*`: dois merges num push, ou uma rodada
  que a fila do `concurrency` descartou, dão uma release para cada versão. Sem versão
  nova, termina verde sem fazer nada. Para cada uma, o
  `claude plugin tag plugins/fluxo --push` confere que o `plugin.json` e a entrada do
  `.claude-plugin/marketplace.json` concordam, cria a tag anotada `fluxo--v<version>`
  e a envia (a identidade git é a do `github-actions[bot]`), e o `gh release create`
  abre a release "fluxo v<version>". As notas são os corpos dos commits sem merge
  desde a versão anterior, cada um sob o título dele. Se uma tag ou uma release
  falha, a rodada para em vermelho, e a próxima segue dali. A versão do meio cujo
  `marketplace.json` diverge, ou cuja tag já existe noutro commit, é pulada com
  aviso. Sem release anterior, só a versão do `HEAD` sai, com "Primeira versão com
  release" e o link do histórico.
- **Versão fixa.** Adicione o marketplace na tag e instale dele, e o plugin fica
  naquela versão:

  ```bash
  claude plugin marketplace add KauanHK/dev-flow#fluxo--v0.13.0
  claude plugin install fluxo@kauan-plugins --scope user
  ```

  Sem o `#<tag>`, vale a `main`. As versões e as notas estão na página de releases
  do repositório.
- **À mão.** Em "Actions" → "Release" → "Run workflow" na `main` (ou
  `gh workflow run release.yml --ref main`). É também o conserto de uma rodada que
  falhou: cria só o que falta, inclusive a release de uma tag que já subiu. Se o
  GitHub recusar a tag de um commit antigo, envie-a da sua máquina
  (`git push origin <commit>:refs/tags/fluxo--v<version>`) e rode de novo. O workflow
  só roda na `main`; em outra branch, o job é pulado.

Os workflows e as actions também são conferidos e mantidos, sem LLM e sem secret
além do `GITHUB_TOKEN` (`contents: read`, actions fixadas por SHA):

- **Lint dos workflows.** `.github/workflows/workflows.yml` roda nos pull requests e
  nos pushes na `main` que mexem em `.github/`, com dois jobs. `actionlint` confere a
  sintaxe e as expressões (e roda o `shellcheck` nos `run:`), com o binário oficial
  numa versão fixa e o checksum conferido. `zizmor` confere a segurança (como a
  interpolação de `${{ github.event.pull_request.title }}` num `run:`, que o deixa
  vermelho) com `pipx run zizmor==<versão> --format plain .github/`, sem token e sem
  chamar a API. Os dois também cobrem o `dependabot.yml`, no caso do `zizmor`. As
  exceções ao `zizmor` ficam num comentário `# zizmor: ignore[…]` na própria linha,
  com o motivo: hoje, só o `npm i -g` do Claude CLI, sem `package.json` nem lockfile
  (a versão exata é o que fixa). Para subir o `actionlint`, troque no workflow a
  versão e o `sha256` (do `actionlint_<versão>_checksums.txt` da release) juntos; o
  `zizmor` sobe pela versão no comando. Os dois ficam de fora da proteção da `main`,
  porque só rodam quando `.github/` muda.
- **Dependabot.** `.github/dependabot.yml` abre, toda segunda, um PR só com as
  atualizações das actions (`github-actions`, diretório `/`, agrupadas), que mexe no
  SHA e no comentário da versão juntos. O título sai como `ci: bump …`, que passa no
  check de títulos, e uma versão recém-publicada espera sete dias (`cooldown`).
  Não há `pip` nem `npm` aqui: o projeto não tem dependências.
- **Validação semanal.** `.github/workflows/semanal.yml` roda toda segunda às 09:00
  UTC e à mão (`workflow_dispatch`), com o Claude CLI `latest`, Python `3.x` e Node
  `latest` (o `ci.yml` fixa as versões). O job `plugin` roda os dois
  `claude plugin validate` (o do plugin com `--profile directory`); o job `testes`
  roda o `scripts/check.sh` com `TZ=UTC`. Quando falha, o GitHub
  manda o e-mail padrão de workflow agendado; não abre issue. Para rodar já:
  "Actions" → "Semanal" → "Run workflow", ou `gh workflow run semanal.yml`.
- **O cron desliga sozinho.** O GitHub desativa os workflows agendados de um
  repositório público sem atividade (commits, PRs, issues) por 60 dias, e o
  semanal para de rodar sem aviso. Para religar: "Actions" → "Semanal" → "Enable
  workflow", ou `gh workflow enable semanal.yml`. Qualquer atividade nova no
  repositório recomeça a contagem dos 60 dias.

**Licença e ícone.** O plugin é MIT (`LICENSE` na raiz, `"license": "MIT"` no
`plugin.json`). O ícone, `plugins/fluxo/.claude-plugin/icon.png` (PNG RGB de
512 × 512 px, três blocos ligados por setas), sai de um script só com a biblioteca
padrão e sempre com os mesmos bytes; para regenerá-lo depois de mudar o desenho:

```bash
python3 scripts/gerar_icone.py          # grava o icon.png do plugin
python3 scripts/gerar_icone.py saida.png  # grava em outro caminho
```

O `testes/test_gerar_icone.py` confere o cabeçalho e que o PNG commitado é idêntico
ao que o script gera.

Para a `main` exigir esses checks, o dono aplica a proteção uma vez, depois do merge
(os nomes são os que o GitHub mostra; `enforce_admins: false` deixa o dono dar push
direto numa emergência). Com `strict: true`, o PR só entra com a `main` atual dentro
dele: sem isso, dois PRs com o mesmo bump passam nos checks e entram os dois, e o
segundo fica sem release:

```bash
gh api -X PUT repos/{owner}/{repo}/branches/main/protection --input - <<'JSON'
{
  "required_status_checks": {
    "strict": true,
    "contexts": [
      "testes (ubuntu-latest, py3.11, node22)",
      "testes (ubuntu-latest, py3.14, node26)",
      "testes (macos-latest, py3.14, node26)",
      "plugin",
      "convencoes"
    ]
  },
  "enforce_admins": false,
  "required_pull_request_reviews": null,
  "restrictions": null
}
JSON
```

## Próximos passos

- Testar num projeto real o `entregar`, o paralelismo do `implementar` e o ciclo
  `intake` → `estimator` → `specs` → `reporter`.
- Execução na cloud e o Hermes como canal com o cliente.
