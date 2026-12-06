---
id: ci-08
tipo: fix
depende_de: [ci-03]
estimativa_h: 2
status: aprovada
jira: DEV-9
toca: [scripts/checar.py, testes/test_checar.py, README.md]
---

# Spec 08 — O `checar.py versao` aceita uma cadeia de bumps

> Entrou pela CR1 (2026-12-06).

Uma branch que sobe a versão em mais de um commit passa no `convencoes.yml` quando
cada bump sai da versão em que o anterior chegou. Muda a regra do `versao` da spec
03, que já foi entregue.

## O problema

O `checar_versao` (`scripts/checar.py:292`) só lê o último commit do PR que muda o
`version` e exige nele `Bump <da base> -> <do HEAD>.` (`scripts/checar.py:318`).
Numa branch de integração cada spec sobe a versão no seu commit: a do grupo `ci`
tem `Bump 0.12.1 -> 0.12.2.` (ci-01) e `Bump 0.12.2 -> 0.13.0.` (ci-07). O check
espera `Bump 0.12.1 -> 0.13.0.` no último, e o PR #21 fica vermelho. Com a linha
que ele pede, o histórico mentiria: aquele commit sobe de 0.12.2, não de 0.12.1.

O teste `test_vale_o_ultimo_commit_que_muda_a_versao`
(`testes/test_checar.py:228`) fixa o comportamento atual, e
`test_ultimo_commit_com_a_linha_da_etapa_anterior_falha`
(`testes/test_checar.py:233`) recusa justamente a cadeia correta.

## Objetivo

O `versao` confere cada commit que muda o `version`: o `Bump` dele diz de onde saiu
e aonde chegou. Juntos, eles formam uma cadeia da versão da base à do `HEAD`.

## Desenho

- Continua igual: sem mudança em `plugins/fluxo/`, não exige nada; o `version` do
  `HEAD` tem que ser maior que o da base, comparando como números.
- Cada commit de `commits_do_pr` (sem merges, do mais antigo) cujo `version`
  difere do do pai é um elo. O elo precisa de uma linha `Bump X -> Y.` no corpo,
  com `X` a versão do pai (`<sha>^`) e `Y` a do próprio commit; com mais de uma
  linha, vale a última, como hoje. Cada elo também tem que subir (`Y > X`): uma
  volta de versão no meio da branch é erro, mesmo que o `HEAD` fique acima da base.
- Como cada elo sai da versão do pai, a cadeia fica encadeada sem checagem à
  parte: o primeiro sai da versão da base em que a branch nasceu, e cada um sai
  de onde o anterior chegou.
- O último elo tem que chegar à versão do `HEAD`. Se não chega (um merge mudou o
  `version` depois dele), é erro, dizendo a versão do último elo e a do `HEAD`.
- Um erro por elo errado, apontando o sha curto e com a linha esperada
  (`Bump <do pai> -> <do commit>.`), para que o autor corrija todos de uma vez.
- O `README.md` (seção "Qualidade (CI)", item `versao`) passa a descrever a cadeia.
  O `.claude/CLAUDE.md` não muda: o exemplo `Bump 0.1.1 -> 0.2.0.` continua certo.
- Sem bump do plugin: a mudança é só em `scripts/`, `testes/` e `README.md`.

## Pontos de partida

- `scripts/checar.py:292`: o `checar_versao` que muda.
- `scripts/checar.py:318`: o laço que guarda só o último commit que muda a versão;
  vira a conferência de cada elo.
- `scripts/checar.py:258`: `commits_do_pr`, que já devolve os commits sem merges,
  do mais antigo.
- `testes/test_checar.py:228`: os dois testes da regra antiga, que invertem.
- `README.md:299`: o item `versao` da seção "Qualidade (CI)".

## Fora de escopo

- Release das versões intermediárias: a spec 05 cria a tag da versão que chega à
  `main`, e as do meio da cadeia (0.12.2 no grupo `ci`) não viram tag.
- Exigir um bump por spec ou por PR filho: um bump só na branch continua valendo.

## Critérios de aceite

- [ ] Base 0.12.1, commits com `Bump 0.12.1 -> 0.12.2.` e `Bump 0.12.2 -> 0.13.0.`:
      `checar.py versao` sai com 0.
- [ ] Mesmos commits, com o segundo trazendo `Bump 0.12.1 -> 0.13.0.`: sai com 1, e
      a saída cita o sha do segundo e `Bump 0.12.2 -> 0.13.0.`.
- [ ] Dois elos errados na mesma branch: a saída tem um erro para cada.
- [ ] Um elo que desce (`Bump 0.12.3 -> 0.12.2.`) entre dois que sobem: sai com 1,
      mesmo com o `HEAD` acima da base.
- [ ] Um commit só, de 0.12.2 para 0.13.0 com `Bump 0.12.2 -> 0.13.0.`, continua
      passando, e sem a linha continua falhando.
- [ ] Na branch `feat/dev-1-ci`, `python3 scripts/checar.py versao --base
      origin/main` sai com 0, e o check `convencoes` do PR #21 fica verde.
- [ ] O item `versao` do `README.md` descreve a cadeia.
