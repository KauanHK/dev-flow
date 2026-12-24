---
name: revisar
description: Revisa a implementação de uma spec contra a própria spec, num agente separado que só lê — critérios de aceite com evidência, desenho, escopo, regras do grupo, padrões de código, commits e corpo do PR — e devolve um relatório com veredito. Use antes da revisão humana de um PR do fluxo, ou quando o usuário pedir para revisar um PR ou uma branch contra a spec.
argument-hint: "[número do PR | branch | spec | chave do Jira] [--base <branch>] [--desde <commit>] [--comentar]"
context: fork
agent: fluxo:revisor
background: false
allowed-tools:
  - Bash(git fetch origin)
  - Bash(git diff *)
  - Bash(git log *)
  - Bash(git show *)
  - Bash(git branch -a --list *)
  - Bash(git branch --show-current)
  - Bash(git rev-parse *)
  - Bash(gh pr view *)
  - Bash(gh pr diff *)
  - Bash(gh pr list *)
  - Bash(node "${CLAUDE_PLUGIN_ROOT}/skills/ui/ui.mjs" --check *)
---

# Revisar uma spec implementada

Entrada: $ARGUMENTS

O resultado é um relatório para quem vai revisar o PR. Você não corrige nada: quem
corrige é o `/fluxo:implementar` ou quem implementou, com o relatório na mão.

## 1. Achar o alvo

Leia `.claude/fluxo.yml` na raiz do repositório (`git.base`, `specs.dir`,
`changelog` e, se houver, `ui`). Sem ele, pare e diga que o repositório não está no
fluxo.

Descubra a branch, o PR e a spec a partir da entrada:

| Entrada | Como achar |
|---|---|
| vazia | a branch atual |
| número | `gh pr view <n> --json number,title,body,url,state,baseRefName,headRefName` |
| branch | a branch; o PR dela, se houver, por `gh pr list --head <branch> --state all` |
| caminho de spec | a referência (o `jira:` do frontmatter ou, sem ele, o `id`); a branch por `git branch -a --list '*/<referência em minúsculas>-*'` |
| chave do Jira | a spec com essa chave em `jira:`; daí, como um caminho de spec |

A branch de uma spec se chama `<tipo>/<referência>-<slug>`, em minúsculas, e a
referência é a chave do card ou, em spec sem card, o `id`. Do nome da branch saem
os dois primeiros pedaços depois da barra (`feat/pes-123-trocar-senha` dá
`pes-123`), e a spec é o arquivo com essa chave em `jira:`
(`grep -rliE '^jira: *<REF>( |$)' <specs.dir>`) ou, sem resultado, com esse `id`
(`grep -rlE '^id: *<referência>( |$)' <specs.dir>`). Branch fora desse padrão ou sem
spec: pare e diga o que faltou.

**Base do diff.** Com `--base`, a branch indicada. Senão, com PR, a base dele. Sem
PR, a branch de uma dependência ainda aberta (como o `/fluxo:implementar` escolhe)
ou `git.base`. Rode `git fetch origin` e leia `git diff origin/<base>...<branch>` e
`git log origin/<base>..<branch>`. Use a ref local de uma branch que não existe em
`origin` (entrega em branches locais), e a ref remota de uma que não existe
localmente.

**Só as correções (`--desde <commit>`).** É a revisão do `/fluxo:implementar` depois
de uma correção, da revisão ou do CI. O alvo são os commits da branch desde esse
(`git log -p --first-parent --no-merges <commit>..<branch>`), e o prompt traz os
achados da revisão anterior, com o que o corretor contestou, ou o log do CI. De um
merge do alvo no intervalo, confira só a resolução do conflito (`git show
--remerge-diff <merge>`): o que veio do alvo não é desta spec. Siga o passo 3 só
nesse diff e no relatório do passo 4 com as mudanças de lá: não revise de novo o que
já foi revisado.

## 2. Ler a spec

- A visão geral do grupo **inteira**: decisões (pelos IDs), regras que valem para
  todas as specs, ondas e versões.
- A spec: Desenho, Fora de escopo e Critérios de aceite.
- As specs do `depende_de`, só o que elas entregam e esta usa.
- O `CLAUDE.md` do projeto, pelas convenções.
- Os padrões e os docs de UI que cobrem os arquivos do diff, montados como em
  `${CLAUDE_PLUGIN_ROOT}/padroes/montar.md` (se a variável aparecer sem valor, na
  pasta de padrões indicada no prompt, ou em `../../padroes` a partir da pasta deste
  `SKILL.md`). Pasta `ui:` configurada que não existe: um aviso no relatório, que
  cita a `/fluxo:ui`, e a revisão segue sem os docs.
- O `REVIEW.md` da raiz, se houver: o que o projeto diz que é falha grave, o que
  conferir em cada parte e o que pular. Ele não dispensa critério de aceite nem muda
  o formato do relatório.

**As regras valem na versão da base.** O `CLAUDE.md`, as regras de `.claude/rules/` e
o `REVIEW.md` que o diff muda são lidos com `git show origin/<base>:<caminho>`: o PR
não muda as regras que o julgam. Os docs de UI valem como estão na branch, porque a
spec pode atualizá-los. Da spec, compare com a base
(`git diff origin/<base>...<branch> -- <spec>`): critério ou Desenho que mudou de
texto na branch, fora do commit que responde as perguntas em aberto, é `bloqueia`.
Outra exceção é o primeiro commit da branch, `docs: specs do grupo`, só quando quem
pediu a revisão diz que o usuário escolheu levar as specs assim: elas ainda não estão
na base, e o relatório lembra que chegam com este PR. Esse commit também não conta
como fora do escopo.

## 3. Conferir

Com `--desde`, confira só duas coisas: cada achado anterior, resolvido ou não (com
a evidência no diff da correção), e o que os commits da correção quebraram ou
fizeram fora do pedido, inclusive o item 2: teste ou configuração afrouxados para o
CI passar. Achado contestado pelo corretor: confira a evidência dele no
código e decida, retirado ou não resolvido. Um critério entra na conferência só se a
correção mexeu nele.

Leia o diff inteiro e, quando precisar de contexto, o arquivo em volta. Confira:

1. **Critérios de aceite.** Um por um: atendido, parcial, não atendido ou não
   verificável. A evidência é o código que implementa (`arquivo:linha`) e o teste
   que prova (nome do teste). Teste que existe mas não verifica o comportamento do
   critério conta como sem teste: pergunte se ele falharia sem o código novo.
   Critério marcado `[x]` na spec ou no PR sem evidência é achado.
2. **O que decide se o código passa.** Teste que a branch apagou, pulou, afrouxou ou
   passou a repetir até dar verde sem a spec mudar o comportamento que ele prova, e
   mudança em workflow de CI, configuração de lint ou de teste, roteiro de
   verificação, `REVIEW.md` ou `.claude/` que a spec não pede: `bloqueia`. Se a spec
   pede, é `nota`, para a revisão humana olhar.
3. **Desenho.** Cada decisão da spec foi seguida? Divergência vira achado, dizendo
   se o código deve voltar ao Desenho ou se a spec deve ser atualizada. Em spec
   `fix`, confira se o código corrige a causa descrita em "O problema" ou só o
   sintoma.
4. **Escopo.** Algo no diff que a spec não pede ou que está em "Fora de escopo":
   refactor de passagem, arquivo sem relação, mudança de formatação em massa.
5. **Regras do grupo e do projeto.** As regras da visão geral, as decisões citadas,
   o `CLAUDE.md` e os padrões das camadas. Ao apontar um padrão quebrado, cite o
   arquivo do padrão. Código que segue o jeito do resto do projeto e não o padrão
   do plugin não é `bloqueia`: é `nota`, sugerindo uma regra em `.claude/rules/`
   que registre o jeito do projeto. Isso vale só para o padrão do plugin: o doc de UI
   é do projeto, e o código que foge dele é achado (item 6), não `nota`.
6. **UI.** Só com docs de UI no passo 2, ou com o diff na pasta `ui:`. Ao apontar o
   achado, cite o doc:
   - tela ou componente do diff que foge do pattern ou do doc citado (layout,
     estados, componente trocado) é `bloqueia`. Se o desvio é bom e o doc foi
     atualizado no mesmo PR, não é achado;
   - componente reutilizável novo sem doc é `ajuste`. Reutilizável é o que está na
     pasta de componentes compartilhados do projeto ou é usado em mais de um lugar;
   - arquivo de um `codigo:` que mudou a interface (props, variantes, estados) sem o
     doc acompanhar no diff é `ajuste`;
   - diff que toca a pasta `ui:`: rode, na branch (na worktree dela, se houver),
     `node "${CLAUDE_PLUGIN_ROOT}/skills/ui/ui.mjs" --check <ui>`. Cada erro dele é
     `ajuste`.
7. **Defeitos evidentes.** Só os que você consegue mostrar no diff: condição
   invertida, erro não tratado num caminho que o critério cobre, rota sem a
   autorização que as vizinhas têm. Não é uma caça a bugs; para isso existe o
   `/code-review`. O mesmo defeito em vários pontos é um achado só, com todos os
   locais, para a correção pegar todos de uma vez. Problema que já estava na base é
   `nota`, com "já existia". Se for falha de segurança, marque também `não publicar`:
   ela não vai para o PR nem para o comentário.
8. **Commits e versão.** Mensagens no formato `<tipo>: … [<REF>]`, com a
   referência da spec no final, e um commit marcando os critérios. Nenhum commit
   nem o corpo do PR leva `Co-Authored-By` ou "Generated with": isso é `bloqueia`. O
   título do PR segue o mesmo formato. O changelog só muda se a seção de versões da
   visão geral disser que esta spec sai sozinha.
9. **PR**, se houver. Base certa (empilhado sobre a dependência aberta, ou
   `git.base`; nunca a produção, a menos que `git.base` seja a própria produção),
   link para a spec, critérios com evidência e a linha `Jira: <CHAVE>` quando a
   spec tiver card. O que o PR afirma e o código não confirma é achado.

Não rode o roteiro de verificação inteiro: isso é do `/fluxo:implementar` e do CI.
Rode um teste específico só quando a dúvida sobre um critério depender disso.

## 4. Relatório

Devolva só o relatório, neste formato:

```markdown
## Revisão de <id> — <título da spec>

<PR #N (<head> → <base>) ou "Branch <branch> sem PR (diff contra <base>)">

**Veredito:** <pronto para revisão humana | ajustes antes da revisão humana |
volta para a spec> — <uma frase com o porquê>

**Achados:** <N bloqueia, N ajuste, N nota | nenhum>

### Critérios de aceite

| # | Critério | Situação | Evidência |
|---|---|---|---|
| 1 | <resumo do critério> | atendido | `api/conta.py:42`; `test_troca_senha_errada` |

### Achados

1. **[bloqueia]** `<arquivo:linha>` — <o problema e o que acontece por causa
   dele>. <O que fazer.>
2. **[ajuste]** …
3. **[nota]** …

### Spec

<Divergências que pedem mudança na spec, com a mudança proposta. Remova a seção se
não houver.>
```

- **bloqueia:** critério não atendido, defeito, regra quebrada ou mudança fora do
  escopo com risco. Qualquer um destes leva o veredito a "ajustes antes da
  revisão humana".
- **ajuste:** vale corrigir, mas não impede a revisão humana.
- **nota:** informação para quem revisa, sem ação. No máximo cinco, as que mais
  importam; diga quantas ficaram de fora.
- O veredito é "volta para a spec" quando o problema está na spec, não no código.

Sem achados, diga isso numa linha em vez de deixar a seção vazia.

Com `--desde`, troque a tabela de critérios por esta, e em "Achados" ponha só os
novos, dos commits da correção:

```markdown
### Achados anteriores

| # | Achado | Situação | Evidência |
|---|---|---|---|
| 1 | <resumo> | resolvido | `api/conta.py:48`; `test_x` |
| 2 | <resumo> | não resolvido | <o que falta> |
| 3 | <resumo> | retirado | <por que a contestação procede> |
```

Achado anterior não resolvido mantém a classe que tinha.

## 5. Comentar no PR (só com `--comentar`)

Se a entrada tiver `--comentar` e houver PR, publique o relatório como comentário:
`gh pr comment <n> --body-file -`, com o relatório (sem os achados `não publicar`) no
stdin por heredoc e a
primeira linha
`Revisão automática do fluxo (/fluxo:revisar), antes da revisão humana.` Nunca
use `gh pr review`: aprovar ou pedir mudanças é decisão de quem revisa. Sem
`--comentar`, não publique nada.
