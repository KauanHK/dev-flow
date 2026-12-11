---
id: entrega-03
tipo: feat
depende_de: [entrega-02]
estimativa_h: 4
status: aprovada
jira:
toca: [plugins/fluxo/hooks/guarda-git.py, testes/test_guarda_git.py, plugins/fluxo/.claude-plugin/plugin.json, README.md, .claude/CLAUDE.md]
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
  `FLUXO_PLANO_APROVADO` existe, o hook lê o plano com `ler_plano` do
  `skills/entregar/plano.py` (importado pelo caminho, a partir da pasta do próprio
  hook). Antes de ler, confere o SHA-256 do arquivo contra `FLUXO_PLANO_SHA256`
  (E9), com `hmac.compare_digest`. Sem a variável, hash diferente, plano que não
  abre ou que não valida: segue o fluxo de hoje (`ask`), com o motivo "plano
  aprovado inválido".
- Um force push passa (`permissionDecision: allow`) quando, para cada destino do
  push:
  - há uma ação `force_push` com essa `branch`;
  - o comando traz `--force-with-lease=<branch>:<de>` com o `de` dessa ação
    (`--force`, `-f`, `+refspec` e lease sem valor continuam `ask`);
  - o destino não é protegido (`git.base`, `git.producao`, `git.protegidas`);
  - o comando é um push só, sem `--all`, `--mirror`, `--prune` nem `--delete`.
  Qualquer outro motivo no mesmo comando (merge, push numa protegida, coautoria)
  mantém a decisão de hoje.
- A razão do `allow` diz o que liberou: "fluxo: force push de `<branch>` aprovado no
  plano". Sem conteúdo do plano além do nome da branch.
- `analisar_push` passa a devolver também os destinos e os leases que achou, para o
  `main` comparar; a lista de motivos continua igual.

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

- [ ] Sem `FLUXO_PLANO_APROVADO`, os testes que já existem em
      `testes/test_guarda_git.py` passam sem nenhuma mudança neles.
- [ ] Com o plano válido mas sem `FLUXO_PLANO_SHA256`, ou com outro hash, o force
      push do plano responde `ask` com "plano aprovado inválido".
- [ ] Com um plano válido e o hash certo, que lista `feat/x-02` com `de` = `abc…`,
      `git push --force-with-lease=feat/x-02:abc… origin feat/x-02` responde `allow`.
- [ ] O mesmo plano: `git push --force origin feat/x-02`, `git push -f origin
      feat/x-02`, `git push origin +feat/x-02` e `--force-with-lease` sem valor
      respondem `ask`.
- [ ] Lease com outro `de`, branch fora do plano, branch protegida listada no plano
      por engano, `--all` ou `--delete` no mesmo comando respondem `ask`.
- [ ] Plano que não existe ou que o `ler_plano` recusa responde `ask` com "plano
      aprovado inválido".
- [ ] `git commit` com coautoria continua `deny` com o plano no ambiente.
- [ ] O `version` sobe, e o README e o `.claude/CLAUDE.md` descrevem
      `FLUXO_PLANO_APROVADO` na seção do hook.
