# Merge dos PRs de spec

Leia quando a resposta ao plano autorizar o merge, ou com `--merge <branch>` na
entrada, antes de montar o plano. Os passos citados são os do `SKILL.md`.

## Base de cada spec

Não há pilha: a base de toda spec é o alvo do merge, e uma dependência só libera a
spec depois do merge dela no alvo. Uma onda começa quando os PRs da anterior tiveram
merge ou pararam, e as specs dela nascem do alvo atualizado: rode `git fetch origin`
antes de criar cada branch.

| Situação da dependência | Com merge |
|---|---|
| merge no alvo, ou numa branch que já chegou a ele | ok; segue |
| PR desta execução | a spec espera o merge dele e nasce do alvo atualizado |
| PR aberto fora desta execução, ou merge que não chegou ao alvo | a spec fica aguardando |
| só branch, sem PR | se está nesta execução, como PR desta execução; senão, pare |
| sem branch nem PR, e fora desta execução | pare |

## Merge na produção

Se o usuário escolher a `git.producao`, não comece: pergunte de novo, numa segunda
mensagem, e espere um sim explícito:

```markdown
**Confirma o merge automático direto na `main`?** Cada merge publica: o push na
`main` dispara `deploy.yml` (Deploy: imagens no GHCR e deploy na VPS). O hook
vai pedir confirmação em cada merge.
```

Cite cada workflow que o push nela dispara, com o que ele faz (leia os jobs); sem
nenhum, diga isso. Resposta que não é um sim claro: sem merge, ou o outro alvo que
o usuário der. A `git.producao` nunca vem do argumento: com `--merge <git.producao>`,
diga no plano que a produção só vale com as duas confirmações na conversa, e o
plano segue sem merge.

## Branch de integração

Com merge numa branch de integração que ainda não existe em `origin`, crie-a antes da
primeira spec: `git push origin origin/<git.base>:refs/heads/<integração>`.

## De cada PR ao merge

Abra o PR para o alvo, como no `pr.md`. Uma spec feita em sequência, no checkout
principal, ganha uma worktree quando algo depois do PR pede mudança nela (conflito,
CI) e o checkout principal já está na spec seguinte:
`git worktree add ../<repo>-<id> <branch>`, com o preparo do `worktrees.md`. Se ele
ainda está nela, trabalhe ali: o git não abre a mesma branch em dois lugares. Os PRs
de uma onda são acompanhados em paralelo, e cada um passa por:

1. **Conflito.** `gh pr view <n> --json mergeable` (com `UNKNOWN`, espere alguns
   segundos e repita). Com `CONFLICTING`, que acontece quando outra spec entrou
   antes no alvo, chame um `fluxo:corretor` para fazer `git merge origin/<alvo>` na
   branch e resolver o conflito, sem rebase. Conflito que não for mecânico: pare a
   spec. Revise a resolução (abaixo), dê push, sem force, e siga. Com conflito, o
   GitHub não roda os checks do PR.
2. **Checks.** Espere em segundo plano (Bash com `run_in_background`), por até
   15 min, `gh pr checks <n> --watch --fail-fast`, e siga com as outras specs
   enquanto isso. Os checks levam alguns segundos para aparecer: se o `gh` disser
   que não há checks, tente de novo por até 2 min antes de concluir que não há.
   Depois, `gh pr checks <n> --json name,bucket,link` decide:
   - todos `pass` ou `skipping`, com ao menos um `pass`: passo 4;
   - algum `fail` ou `cancel`: passo 3;
   - nenhum check: sem merge. O PR fica aberto, e o relatório diz que falta CI
     que rode em PR;
   - algum `pending` depois dos 15 min: sem merge. O PR fica aberto, e o
     relatório diz qual check não terminou.
3. **CI falhou.** Pegue o log da falha: o id do run está no `link` do check, e
   `gh run view <run> --log-failed` dá o log (passe ao corretor só o trecho que
   mostra o erro). Chame um `fluxo:corretor` como no passo 11, com o log no lugar
   dos achados, revise a correção (abaixo), dê push e volte ao passo 1. São no
   máximo 2 correções de CI por spec, à parte dos ciclos de revisão; na terceira
   falha, pare a spec, deixe o PR aberto e chame o usuário com o log.
4. **Merge.** Rode `gh pr merge <n> --merge --match-head-commit <sha>`, com o commit
   dos checks verdes, que tem de estar revisado (abaixo). Se a branch andou depois
   dele, o GitHub recusa: volte ao passo 1 com os commits novos. É sempre
   merge commit: ele preserva os commits da spec, e o `/fluxo:entregar` acha o PR
   pela história. Com o alvo na `git.base`, na `git.producao` ou numa das
   `git.protegidas`, o hook pergunta antes de cada merge.
5. **Limpeza**, só depois de `gh pr view <n> --json state --jq .state` responder
   `MERGED`; com outro estado, a worktree e a branch ficam, porque o trabalho ainda
   depende delas.
   - Tire a worktree da spec, se houver (`worktrees.md`). Se o checkout principal
     está nesta branch (`git branch --show-current`), saia dela com
     `git switch --detach`; se já está na spec seguinte, não mexa: soltar o `HEAD`
     tiraria os commits dela da branch.
   - Apague a branch: `git push origin --delete <branch>`, que falha sem problema se
     o GitHub já a apagou, e `git branch -D <branch>`. Não use o `--delete-branch` do
     `gh pr merge`: com o `HEAD` solto ele falha depois de já ter feito o merge.
   - `git fetch origin`: as specs que esperavam este merge nascem do alvo atualizado.

**Revisar o que mudou depois da revisão.** A revisão vale para o commit que ela leu.
Conflito resolvido e correção de CI são código que ninguém revisou: antes do push,
chame o `fluxo:revisor` como na segunda revisão do passo 11 (`--desde <último commit
revisado>`), com o log ou o conflito no lugar dos achados. `bloqueia` volta ao
corretor, dentro do mesmo limite de 2 correções. Commit que só marca critério na spec
não pede revisão.

Spec com `ajuste` que sobrou da revisão também tem merge, com o achado nas "Notas
da revisão" do PR. Spec parada (revisão, CI, conflito, checks) não tem merge: o PR
fica aberto, e as que dependem dela aguardam.

## PR da branch de integração

Quando toda spec do grupo que não está `cancelada` tiver merge na branch de
integração, ou já estiver na `git.base`, abra o PR dela:
`gh pr create --base <git.base> --head <integração>`, com o título
`<tipo>: <título do grupo> [<ÉPICO>]` (sem épico, sem a chave) e o corpo:

```markdown
Integra o grupo [<título>](<link da visão geral na branch>) na `<git.base>`. As
specs tiveram merge aqui depois da revisão do fluxo e dos checks; o merge deste
PR é seu.

### Specs

- #N <título do PR da spec> [<CHAVE>]

### Onde olhar

<Os PRs que pedem os olhos de uma pessoa, com o porquê: spec de risco (a coluna
"Revisor" do plano diz qual), mudança em workflow de CI, em configuração de lint ou
de teste ou em regra do projeto, critério que ninguém testou. Sem nenhum, diga isso.>

### Como desfazer

<"Reverter o merge basta", ou o que mais é preciso, juntando o "Risco e como
desfazer" dos PRs das specs.>

### Notas da revisão

<Os achados que sobraram nos PRs das specs, com o PR de cada um. Remova a seção se
não houver.>

<Só se alguma spec do PR tem `issues:`: `Closes #12, closes #15`, com as Issues das
specs que estão nele e cujo PR não ficou com `Refs`.>

Jira: <ÉPICO>
```

Se o PR já existe, atualize o corpo. Você nunca faz o merge dele. Com specs do
grupo faltando, não abra: o relatório diz quais faltam.
