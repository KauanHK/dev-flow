---
id: entrega-03
tipo: feat
depende_de: [entrega-02]
estimativa_h: 4
status: aprovada
jira:
toca: [plugins/fluxo/hooks/guarda-git.py, plugins/fluxo/hooks/hooks.json, testes/test_guarda_git.py, plugins/fluxo/.claude-plugin/plugin.json, README.md, .claude/CLAUDE.md]
---

# Spec 03 — O `guarda-git` deixa passar o force push que o plano aprovado lista

Com `FLUXO_PLANO_APROVADO` apontando para um plano válido, o hook responde `allow`
ao force push que bate com uma ação `force_push` do plano, e só a ele. Sem a
variável, o hook faz o que faz hoje. O plano só vale com o hash de
`FLUXO_PLANO_SHA256`. Usa o `plano.py` da spec 02.

## O problema

- O hook responde `ask` a todo force push: `--force*`, `-f` e `+refspec`
  (`plugins/fluxo/hooks/guarda-git.py:209-219`, `:233-234`). Sem terminal, não há
  quem responda, e o force push do passo 4 do `entregar` não acontece (suposição da
  visão geral: `ask` sem terminal vira recusa).
- O hook não lê nada do ambiente além do `fluxo.yml` (`guarda-git.py:340-371`).

## Objetivo

O executar (spec 04) faz o rebase e o force push que o Kauan aprovou no Telegram,
sem pergunta, e qualquer outro force push continua barrado como hoje.

## Desenho

- No `main`, depois de `analisar`: se os únicos motivos são de force push e
  `FLUXO_PLANO_APROVADO` existe, o hook lê o arquivo uma vez, confere o SHA-256
  desses bytes contra `FLUXO_PLANO_SHA256` (E9), com `hmac.compare_digest`, e
  valida os mesmos bytes com `validar_plano` do `skills/entregar/plano.py`
  (carregado pelo caminho, a partir da pasta do próprio hook, e compilado da
  fonte, sem ler nem gravar `__pycache__`). Sem a variável, hash diferente, plano
  que não abre ou que não valida: segue o fluxo de hoje (`ask`), com o motivo
  "plano aprovado inválido".
- Um force push passa (`permissionDecision: allow`) quando, para cada destino do
  push:
  - há uma ação `force_push` com essa `branch`;
  - o comando traz `--force-with-lease=<branch>:<de>` com o `de` dessa ação
    (`--force`, `-f`, `+refspec` e lease sem valor continuam `ask`);
  - o refspec tem destino explícito, `<origem>:<branch>` ou
    `<origem>:refs/heads/<branch>` (sem `:`, o destino viria do `remote.*.push` ou
    da branch atual);
  - o destino não é protegido (`git.base`, `git.producao`, `git.protegidas` e
    também a `base` e a `producao` do `estado` do plano, presas pelo hash, porque
    o `fluxo.yml` pode ser editado durante a entrega);
  - o comando é um push só, para o remoto `origin` (E4), sem `--all`, `--mirror`,
    `--prune` nem `--delete`;
  - o `origin` aponta para o repositório do plano: o config tem exatamente uma
    `remote.origin.url`, igual a `https://github.com/<dono>/<nome>`, com `.git`
    opcional, sem usuário nem senha, onde `<dono>/<nome>` é o `repositorio` do
    plano, preso pelo hash (comparação exata, sem diferença de maiúsculas, como no
    GitHub). Só https: uma URL ssh dependeria do `~/.ssh/config` (`ProxyCommand`,
    `HostName`), que o hook não vê. Duas URLs (o git envia para as duas), outro
    repositório, outro host, ssh, caminho local ou `ext::` pedem confirmação;
  - o config efetivo (do repositório, global e do sistema, com os includes, lido
    uma vez com `git config --null --list` no diretório do comando) só tem chaves
    da lista do que é permitido (`CONFIG_PERMITIDO`), cada uma com um valor que
    segue a regra dela. A lista é a de um clone limpo mais o config global de uma
    máquina com `gh auth setup-git`, porque o `entregador` clona do zero num
    container controlado; qualquer outra chave pergunta, sem precisar saber o que
    ela faz (as revisões acharam desvios em `http.*`, `credential.helper` e
    `gpg.*` que uma lista negra deixava passar). Nomes como o `--list` os
    escreve (seção e nome em minúsculas, subseção com a caixa original):
    - `core.repositoryformatversion` (`0`/`1`), `core.filemode`,
      `core.bare` (só falso), `core.logallrefupdates` (booleano ou `always`),
      `core.ignorecase`, `core.precomposeunicode`, `core.symlinks`,
      `core.autocrlf` (booleano ou `input`), `core.eol` (`lf`, `crlf`,
      `native`), `core.safecrlf` (booleano ou `warn`);
    - `remote.origin.url` (a do plano, acima) e `remote.origin.fetch` (só
      `+refs/heads/*:refs/remotes/origin/*` ou o mesmo de uma branch);
    - `branch.<nome>.remote` (só `origin`), `branch.<nome>.merge`
      (`refs/heads/<branch>`), `branch.<nome>.rebase` (booleano);
    - `user.name`, `user.email`, `safe.directory`, `init.defaultbranch` (qualquer
      texto);
    - `credential.helper`, `credential.https://github.com.helper` e
      `credential.https://gist.github.com.helper`: só o valor vazio (que zera a
      lista de helpers), `!gh auth git-credential` e `!<caminho>/gh auth
      git-credential` com `<caminho>` exatamente um de `/usr/bin`,
      `/usr/local/bin`, `/opt/homebrew/bin` e `/home/linuxbrew/.linuxbrew/bin`,
      o que o `gh auth setup-git` grava nas instalações comuns. A comparação é de
      texto exato, sem normalizar: outro diretório (`/tmp/x/gh`,
      `~/.local/bin/gh`), `..`, `./` ou `//` no caminho perguntam, porque o
      diretório pode ser um que o agente escreve e o git roda o programa no push.
      Nenhum helper sem `!`: o git roda `git-credential-<nome>` achado no `PATH`.
      A exceção é o caminho absoluto `/usr/local/bin/git-credential-entregador`,
      do entregador do resumo-ia (instalado pelo Dockerfile dele, do root), também
      comparado como texto exato;
    - `credential.usehttppath` (booleano), que o helper do entregador precisa
      para saber o dono do repositório pelo `path=`;
    - `pull.rebase` (booleano, `merges` ou `interactive`), `pull.ff` (booleano ou
      `only`), `push.default` (`nothing`, `current`, `upstream`, `tracking`,
      `simple`, `matching`; com destino explícito ele não decide nada),
      `push.autosetupremote`, `fetch.prune`, `rebase.autostash`,
      `rebase.autosquash`, `advice.*` (booleanos);
    - `color.*` de dois níveis (booleano, `auto`, `always`, `never`) e de três
      (`color.diff.meta`…, uma cor: letras, números, `#` e espaço);
    - `gc.auto` (inteiro).
    Fora da lista, entre outras: `http.*` (com e sem `<url>`: `curloptResolve`,
    `sslVerify`, `sslCAInfo`, `proxy`, `extraHeader` desviam o push e o token
    para outro servidor), `gpg.*` e `push.gpgSign` (rodam o `gpg.program` quando
    o servidor anuncia push-cert), `url.*`, `include.*`/`includeIf.*`,
    `submodule.*`, `protocol.*`, `ssh.*`, `core.*` e `remote.*` fora das acima
    (`core.sshCommand`, `core.hooksPath`, `core.fsmonitor`, `remote.*.push`,
    `pushurl`, `receivepack`, `proxy`…), `push.followTags`,
    `push.recurseSubmodules`, `maintenance.*` (roda comandos), `filter.*` e
    `alias.*`. O `alias.push` não troca o push embutido, mas a máquina do
    `entregador` não precisa de alias, e a lista fica sem exceção;
  - o diretório de hooks do repositório (`git rev-parse --git-path hooks` no
    diretório do comando) não tem arquivo executável fora os `.sample`
    (`pre-push`, `reference-transaction`, `post-*` rodam no push);
  - o ambiente do hook não tem `GIT_CONFIG`, `GIT_CONFIG_PARAMETERS`,
    `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>` nem `GIT_CONFIG_VALUE_<n>` (que
    acrescentam config ou trocam o arquivo que só o `git config` lê), nem
    `GIT_SSH`, `GIT_SSH_COMMAND`, `GIT_PROXY_COMMAND`, `GIT_ASKPASS`,
    `SSH_ASKPASS`, `GIT_EXEC_PATH`, `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR`
    ou `GIT_NAMESPACE` (que rodam um programa no push ou trocam o repositório),
    nem nenhuma `GIT_SSL_*` (`GIT_SSL_NO_VERIFY`, `GIT_SSL_CAINFO`,
    `GIT_SSL_CAPATH`, `GIT_SSL_CERT`, `GIT_SSL_KEY`…, que mudam a verificação do
    TLS). Passam `GIT_CONFIG_GLOBAL`, `GIT_CONFIG_SYSTEM` e `GIT_CONFIG_NOSYSTEM`
    (o `--list` e o push leem o mesmo arquivo, e a lista vale para ele),
    `GIT_TEMPLATE_DIR` (só o `git init` o usa) e `HTTPS_PROXY`/`HTTP_PROXY` (o
    TLS até o GitHub continua verificado).
  Erro, timeout ou saída inesperada na leitura do config ou dos hooks: `ask`.
  Qualquer outro motivo no mesmo comando (merge, push numa protegida, coautoria)
  mantém a decisão de hoje.
- A razão do `allow` diz o que liberou: "fluxo: force push de `<branch>` aprovado no
  plano". Sem conteúdo do plano além do nome da branch.
- `analisar_push` passa a devolver também os destinos e os leases que achou, para o
  `main` comparar; a lista de motivos continua igual.
- Modelo de ameaça: a liberação não dá ao agente nada além do que as ferramentas
  já permitidas na sessão dão (no `entregador`, `Bash(git:*)` e `Write`: com elas o
  agente já edita o config, os hooks e roda o git que quiser). O que ela garante é
  que o force push liberado sem pergunta vai para o `origin` do repositório do
  plano, na branch e com o lease do plano, sem programa escolhido pelo config, pelo
  repositório ou pelo ambiente do hook, numa máquina que cumpre os requisitos dos
  limites abaixo (o `PATH` entre eles).
- Limites conhecidos:
  - o ambiente conferido é o do processo do hook, não o do shell que roda o
    comando; o Claude Code passa o mesmo ambiente aos dois, mas o hook não vê o
    que o shell acrescenta (um `export` de uma chamada anterior, um rc do shell);
  - o config e os hooks são lidos antes do push: uma mudança entre o hook e o push
    (outra chamada em paralelo) escapa;
  - o ambiente do hook é confiável: o agente não o define, e o hook não confere
    o que muda o TLS fora do git (uma CA a mais por `SSL_CERT_FILE` ou
    `CURL_CA_BUNDLE`, um proxy que intercepta o TLS com a CA da máquina);
  - o `git` do comando e o `gh` de `!gh auth git-credential` (sem caminho) são
    achados pelo `PATH`, que o hook não confere: a máquina que usa o plano tem de
    ter um `PATH` sem diretório gravável pelo agente (um `~/.local/bin` ou
    `/tmp/x` antes de `/usr/bin` deixaria plantar um `gh` ou um `git` que roda no
    push);
  - a máquina que roda a entrega sem terminal tem de ser um clone limpo: um
    ambiente que injeta config (`url.*.insteadOf` por `GIT_CONFIG_COUNT`, por
    exemplo), um config global com chaves fora da lista (aliases, `http.*`,
    `commit.gpgSign`, o `filter.lfs` do git-lfs), um `origin` em ssh ou um
    repositório com hook executável (o `pre-push` do git-lfs) nunca liberam, e o
    force push pergunta.

## Pontos de partida

- `plugins/fluxo/hooks/guarda-git.py:196-246`: `analisar_push`, onde o force push e
  os destinos são lidos.
- `plugins/fluxo/hooks/guarda-git.py:340-371`: `main`, onde a decisão é montada.
- `testes/test_guarda_git.py:50-60`: `rodar_hook`, que já aceita `env`.

## Fora de escopo

- Passar `FLUXO_PLANO_SHA256` no `entregador`: uma linha no `executor.py` do
  `resumo-ia`, num PR de lá.
- Liberar merge pelo plano: o `entregar` nunca faz merge.

## Critérios de aceite

- [x] Sem `FLUXO_PLANO_APROVADO`, os testes que já existem em
      `testes/test_guarda_git.py` passam sem nenhuma mudança neles.
- [x] Com o plano válido mas sem `FLUXO_PLANO_SHA256`, ou com outro hash, o force
      push do plano responde `ask` com "plano aprovado inválido".
- [x] Com um plano válido e o hash certo, que lista `feat/x-02` com `de` = `abc…`,
      `git push --force-with-lease=feat/x-02:abc… origin feat/x-02:feat/x-02`
      responde `allow` (`test_lease_do_plano_com_o_hash_certo_libera`).
- [x] O mesmo plano: `git push --force origin feat/x-02`, `git push -f origin
      feat/x-02`, `git push origin +feat/x-02` e `--force-with-lease` sem valor
      respondem `ask`.
- [x] Lease com outro `de`, branch fora do plano, branch protegida listada no plano
      por engano, `--all` ou `--delete` no mesmo comando respondem `ask`.
- [x] Plano que não existe ou que o `validar_plano` recusa responde `ask` com
      "plano aprovado inválido".
- [x] `git commit` com coautoria continua `deny` com o plano no ambiente.
- [x] Refspec sem destino explícito (`origin feat/x-02`, `HEAD`, `feat/x-02:HEAD`,
      destino fora de `refs/heads/`) responde `ask`
      (`test_destino_que_nao_e_explicito_pergunta`).
- [x] Remoto que não é `origin` (outro nome configurado, caminho local) responde
      `ask` (`test_remoto_que_nao_e_origin_pergunta`).
- [x] Com `remote.origin.push refs/heads/feat/x-02:refs/heads/main` no config, ou
      `remote.*.push`, `remote.origin.pushurl`, `url.*.insteadOf` ou
      `url.*.pushInsteadOf`, no config do repositório ou no global, o force push do
      plano responde `ask` (`test_config_que_desvia_o_push_pergunta`,
      `test_config_global_que_desvia_o_push_pergunta`).
- [x] Com `GIT_CONFIG_COUNT`/`KEY`/`VALUE`, `GIT_CONFIG_PARAMETERS` ou `GIT_CONFIG`
      no ambiente, ou `git -c … push`, responde `ask`
      (`test_config_no_ambiente_pergunta`); erro, aviso no stderr ou saída
      inesperada do `git config --null --list` também
      (`test_erro_ao_ler_o_config_pergunta`).
- [x] O `origin` em `https://github.com/<dono>/<nome>`, com ou sem `.git` e sem
      diferença de maiúsculas, libera (`test_origin_em_formato_aceito_libera`);
      `remote.origin.url` de outro repositório, outro host, `http://`, ssh
      (`ssh://git@github.com/…`, `git@github.com:…`), com usuário ou senha,
      caminho local, `ext::` ou duas `remote.origin.url` respondem `ask`
      (`test_origin_de_outro_repositorio_pergunta`), e `git remote remove origin`,
      com ou sem `add` de outro, também (`test_origin_removido_ou_trocado_pergunta`).
- [x] Um clone limpo com o config global do `gh auth setup-git` e preferências
      comuns (`user.*`, `init.defaultBranch`, `pull.rebase`,
      `push.autoSetupRemote`, `safe.directory`, `color.*`, `advice.*`), num HOME
      isolado, libera; uma chave a mais no global (`filter.lfs.process`) pergunta
      (`test_clone_limpo_com_gh_setup_git_libera`).
- [x] Chave fora da lista do que é permitido, ou com valor fora da regra dela,
      responde `ask`: `http.curloptResolve`, `http.sslVerify`, `http.sslCAInfo`,
      `http.sslCAPath`, `http.proxy`, `http.extraHeader` (com e sem
      `https://github.com`), `credential.helper` igual a `qualquer`, `cache`,
      `store`, `osxkeychain`, um caminho ou um comando, o `gh` fora dos
      caminhos de instalação (`!/tmp/gh auth git-credential`,
      `!/usr/bin/../../tmp/gh auth git-credential`,
      `!/home/x/.local/bin/gh auth git-credential`), helper de outro host,
      `push.gpgSign=if-asked`, `gpg.program`, `url.x.insteadOf`, `include.path`,
      `includeIf.*`, `core.sshCommand`, `core.hooksPath`, `core.fsmonitor`,
      `remote.origin.receivepack`, `remote.origin.push`, `remote.origin.fetch`
      fora do normal, outro remoto, `submodule.x.url`, `protocol.ext.allow`,
      `push.followTags`, `alias.push`, `maintenance.auto`, `branch.<b>.remote`
      que não é `origin`, `foo.bar` (`test_config_fora_da_lista_pergunta`,
      `test_config_que_desvia_o_push_pergunta`,
      `test_config_global_que_desvia_o_push_pergunta`,
      `test_remoto_que_nao_e_origin_pergunta`); as chaves da lista com valores
      aceitos liberam, o helper vazio, `!gh auth git-credential` e
      `!/usr/bin/gh auth git-credential` (e os outros três caminhos de
      instalação), o helper do entregador e `credential.useHttpPath=true`
      inclusive (`test_config_da_lista_libera`); o helper do entregador com
      argumento, `..`, outro diretório ou `!` antes de um comando pergunta.
- [x] Hook executável no diretório de hooks (`pre-push`, `reference-transaction`,
      `post-update`) responde `ask`; não executável ou `.sample`, libera; um
      `pre-push` em `core.hooksPath` responde `ask`
      (`test_hook_executavel_no_repositorio_pergunta`).
- [x] `GIT_SSH`, `GIT_SSH_COMMAND`, `GIT_PROXY_COMMAND`, `GIT_ASKPASS`,
      `SSH_ASKPASS`, `GIT_EXEC_PATH`, `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR`,
      `GIT_NAMESPACE`, `GIT_SSL_NO_VERIFY`, `GIT_SSL_CAINFO`, `GIT_SSL_CAPATH`,
      `GIT_SSL_CERT`, `GIT_SSL_KEY` ou outra `GIT_SSL_*` no ambiente do hook
      respondem `ask`; `GIT_TEMPLATE_DIR`, `HTTPS_PROXY`, `GIT_CONFIG_GLOBAL` e
      `GIT_CONFIG_NOSYSTEM`, não (`test_ambiente_que_roda_programa_no_push_pergunta`).
- [x] Branch do plano que é a `base` ou a `producao` do `estado` do plano responde
      `ask`, mesmo fora das protegidas do `fluxo.yml`
      (`test_base_e_producao_do_plano_sao_protegidas`).
- [x] O hook carrega o `plano.py` sem ler um `.pyc` plantado nem gravar
      `__pycache__` na pasta do plugin
      (`test_plano_py_carregado_sem_ler_nem_gravar_pycache`).
- [x] O `version` sobe, e o README e o `.claude/CLAUDE.md` descrevem
      `FLUXO_PLANO_APROVADO` na seção do hook.
