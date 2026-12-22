# Worktrees das specs em paralelo

Leia quando o plano tiver specs em paralelo, e quando uma execução parar com
worktrees abertas. Os passos citados são os do `SKILL.md`.

## Criar

Cada spec ganha uma worktree ao lado do repositório, em `../<repo>-<id>` (`<repo>` é
o nome da pasta da raiz; `conta-01` em `app` dá `../app-conta-01`). Crie as de uma
onda no começo dela:

1. `git worktree add -b <branch> <caminho> <ref da base>`, com a branch e a ref do
   passo 7. Branch que já existe (retomada): `git worktree add <caminho> <branch>`.
   Worktree que já existe (`git worktree list`) na branch da spec: reaproveite.
2. Copie os arquivos ignorados que o projeto lista no `.worktreeinclude`, se houver.
   O comando não cita nem mostra nenhum: um `.env` não pode ir para a conversa, e uma
   regra `deny` de `Read(.env)` barra também o `cp .env`.

   ```bash
   git ls-files -z --others --ignored --exclude-from=.worktreeinclude | tar --null -cf - -T - | tar -xf - -C <caminho>
   ```

   Copie também `.claude/fluxo.yml` e `.claude/rules/`, se o git os ignora: os
   subagentes leem da worktree.
3. Prepare as dependências como o roteiro de verificação ou o `CLAUDE.md` mandam
   (`uv sync`, `npm ci`).

Rode os comandos da spec dentro da worktree (`cd <caminho> && …`) e passe o caminho
absoluto dela a todo subagente da spec. O git não troca para uma branch que está em
outra worktree.

## Tirar

Assim que a spec foi entregue, não no fim da execução: `git worktree remove
<caminho>`. A branch fica; ela é a entrega, e as specs seguintes nascem dela.

O mesmo vale quando a execução para no meio (trava depois do segundo ciclo, o usuário
manda parar, erro), sem perder trabalho. Antes de tirar cada worktree:

1. `git -C <caminho> status --porcelain`. Se aparecer algo, faça um commit WIP na
   branch da spec, no formato dos commits e sem coautoria:
   `wip: <o que estava em andamento> [<REF>]`.
2. `git worktree remove <caminho>`, sem `--force`. Se o git recusar, deixe a worktree
   e cite o caminho no relatório.
