---
paths:
  - "plugins/fluxo/hooks/**"
  - "plugins/fluxo/skills/entregar/plano.py"
  - "testes/test_guarda_git.py"
  - "testes/test_plano.py"
---

# Ao mexer no hook `guarda-git.py`

O comportamento visível está na seção "Hook de proteção do git" do `README.md`; o
desenho da liberação do force push, na spec
`docs/entrega-sem-terminal/03-guarda-git-aceita-o-plano.md`. O que uma mudança tem
de preservar:

- Registrado em `plugins/fluxo/hooks/hooks.json` como `PreToolUse` de `Bash`. Só age
  se achar `.claude/fluxo.yml`, inclusive na worktree principal (para
  `claude --worktree` e as worktrees do `implementar`).
- `permissionDecision: ask` para `gh pr merge` cuja base (pelo `gh pr view`, com
  timeout abaixo do do hook) é protegida, não deu para descobrir ou com `--admin`;
  para o merge e a mudança de branch protegida pela API; para push em
  `git.base`/`git.producao` (padrão `main`/`master`) ou numa das `git.protegidas`
  (lista inline, em bloco ou valor único; um item pode ser padrão `fnmatch`, como
  `release/*`) ou num destino que só o shell sabe; para force push e
  `--all`/`--mirror`/`--prune`/`*`. O merge numa branch não protegida passa em
  silêncio.
- YAML da seção `git:` que ele não sabe ler pergunta: nunca siga como se a chave não
  existisse.
- `permissionDecision: deny` para `git commit`, `git merge` e `gh pr
  create`/`edit`/`merge` com coautoria, no comando ou no arquivo do `-F`. A regex é a
  mesma do `scripts/checar.py`, e um teste confere: mude as duas juntas.
- `deny` nos subagentes do fluxo (`agent_type` igual a `fluxo:<nome>`) para o que a
  definição deles proíbe: `GIT_DO_ORQUESTRADOR` para todos e, para os de só leitura,
  o que não está em `GIT_QUE_LE`; no `gh`, o que não está em `LEITURA_GH`. Mudou o
  que um agente pode fazer em `agents/`, mude aqui também. Nada disso vale na sessão
  principal nem em outro agente, e comando que não dá para analisar só pergunta
  quando tem push ou merge, para não parar um agente que só lê.
- O `Leitor` separa o comando em comandos simples, com as substituições e os
  heredocs dentro deles; a `Analise` percorre a árvore com os `Estado`s possíveis
  (diretório, variáveis, branch trocada no comando) e confere cada comando em todos:
  o que pode não rodar, ou pode falhar, soma um estado em vez de trocar o que havia.
  Ela tira o que vem antes do programa
  (`LANCADORES`) e entra no `bash -c` e no `eval`. O que só o shell sabe é uma
  `Palavra` `incerta`: num destino, pergunta; num `cd`, vale o diretório anterior.
  Erro de análise pergunta quando há push ou merge.
- Falso positivo também é defeito: um hook que pergunta à toa é desligado. Caso novo
  que pergunta ganha ao lado, no teste, o parecido que passa.
- As consultas ao `gh` param no `FIM_DO_PRAZO`, abaixo do timeout do `hooks.json`: um
  hook que estoura o tempo não pergunta.

## Entrega sem terminal: o `allow` do force push

Só existe com `FLUXO_PLANO_APROVADO` (o `plano.json` aprovado) e
`FLUXO_PLANO_SHA256`. Sem a primeira, nada muda.

- O SHA-256 é conferido com `hmac.compare_digest` sobre os mesmos bytes que o
  `validar_plano` do `plano.py` valida. O `plano.py` é carregado pelo caminho a
  partir da pasta do hook e compilado da fonte, sem `__pycache__`: mudar o
  `validar_plano` muda o que o hook libera.
- Sem hash, hash diferente ou plano que não abre ou não valida: `ask` com "plano
  aprovado inválido".
- Só motivos de force push viram `allow`; qualquer outro no mesmo comando (merge,
  protegida, `--all`, coautoria) mantém a decisão de sempre.
- O push liberado é um `git push` sozinho, sem nada que o shell interprete, para o
  `origin`, com refspecs de destino explícito (`<origem>:<branch>` ou
  `<origem>:refs/heads/<branch>`) e `--force-with-lease=<branch>:<de>` para cada
  destino, cada um uma `branch` do plano com esse `de`; fora das protegidas (as do
  `fluxo.yml` e a base e a produção do `estado` do plano), sem apagar, e nenhuma
  opção além de `-q`/`-v`/`-u`/`--porcelain`/`--progress`.
- Uma `remote.origin.url` só, igual à URL do GitHub do `repositorio` do plano, só
  em https (`https://github.com/<dono>/<nome>`, `.git` opcional; ssh depende do
  `~/.ssh/config`).
- O config efetivo é lido uma vez com `git config --null --list` e só passa com as
  chaves de `CONFIG_PERMITIDO` (a de um clone limpo mais o global do
  `gh auth setup-git`, cada chave com a regra do valor); qualquer outra, como
  `http.*`, `gpg.*`, `alias.*` ou helper sem `!`, pergunta. O helper só vazio ou
  `!gh auth git-credential` sem caminho ou com um dos caminhos exatos de
  `GH_PERMITIDOS`, sem normalizar.
- Nenhum hook executável fora os `.sample` (`git rev-parse --git-path hooks`) e,
  no ambiente, nada de `AMBIENTE_DE_CONFIG`, `AMBIENTE_PROIBIDO` nem `GIT_SSL_*`
  (`AMBIENTE_DE_TLS`). Erro em qualquer dessas leituras pergunta.
- Limites conhecidos (na spec entrega-03): o ambiente do hook é confiável (o agente
  não o define), o `PATH` não tem diretório gravável pelo agente (o `git` e o `gh`
  sem caminho vêm dele) e uma mudança no config entre o hook e o push escapa. A
  máquina da entrega tem de ser um clone limpo: config fora da lista, inclusive o
  injetado pelo ambiente, ou git-lfs nunca recebem o `allow`.

## Testes

`testes/test_guarda_git.py` cria repositórios git temporários e um `gh` falso no
`PATH` para a base do PR. Um caso novo de comando vira um teste ali.
