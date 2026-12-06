---
id: ci-07
tipo: feat
depende_de: [ci-02]
estimativa_h: 2
status: aprovada
jira: DEV-8
toca: [LICENSE, plugins/fluxo/.claude-plugin/plugin.json, plugins/fluxo/.claude-plugin/icon.png, scripts/gerar_icone.py, testes/test_gerar_icone.py, .github/workflows/ci.yml, .github/workflows/semanal.yml, testes/test_checar.py, README.md]
---

# Spec 07 — Licença MIT, ícone e validação no perfil `directory`

O plugin passa a ter licença MIT e ícone, e o CI valida com as regras do diretório
de plugins. Usa o job `plugin` do `ci.yml` da spec 02.

## O problema

`claude plugin validate plugins/fluxo` acusa que o diretório de plugins recusaria o
envio por falta de licença (`LICENSE_MISSING`) e avisa que falta ícone
(`ICON_MISSING`). O repositório é público e não diz sob que termos o código pode ser
usado.

## Objetivo

`LICENSE` MIT na raiz, `license` no `plugin.json`, um ícone PNG gerado por script, e
o CI com `--profile directory`, para não regredir.

## Desenho

- `LICENSE` na raiz com o texto MIT, ano 2026 e "Kauan" como titular, como no
  `author` do `plugin.json`. O validate aceita a licença na raiz do repositório para
  um plugin numa subpasta.
- `"license": "MIT"` no `plugin.json`, com bump de versão (regra 5).
- `scripts/gerar_icone.py`: só biblioteca padrão (`zlib`, `struct`), escreve um PNG
  RGB de 512 × 512 px com um desenho geométrico simples (setas ou blocos em fluxo,
  duas cores), em `plugins/fluxo/.claude-plugin/icon.png`, onde o validate procura.
  O script é determinístico: rodar de novo gera os mesmos bytes, e o PNG gerado é
  commitado.
- No `ci.yml`, `claude plugin validate plugins/fluxo --profile directory`. O
  marketplace continua no validate comum.
- O `README.md` diz a licença e como regenerar o ícone.

## Pontos de partida

- `plugins/fluxo/.claude-plugin/plugin.json:3`: o `version`, e o `author` usado no
  `LICENSE`.
- `.github/workflows/ci.yml` (spec 02): o job `plugin`.
- `claude plugin validate --help`: o `--profile directory` e os caminhos aceitos
  para o ícone (`.claude-plugin/icon.png`, de 512 a 2048 px, menos de 2 MB, PNG ou
  JPEG).

## Fora de escopo

- Enviar o plugin ao diretório de plugins.
- Ícone desenhado à mão ou por ferramenta externa.

## Critérios de aceite

- [x] `claude plugin validate plugins/fluxo --profile directory` sai com 0, sem
      erro de licença nem aviso de ícone.
      (CLI 2.1.337 local: "Validation passed", sem `LICENSE_MISSING` nem
      `ICON_MISSING`)
- [x] `python3 scripts/gerar_icone.py` gera um PNG de 512 × 512 px idêntico, byte a
      byte, ao commitado (teste em `testes/test_gerar_icone.py`, que lê o cabeçalho
      `IHDR` e compara os bytes).
      (`testes/test_gerar_icone.py`: IHDR 512×512 e bytes iguais ao commitado;
      duas execuções dão os mesmos bytes)
- [x] `LICENSE` com o texto MIT na raiz e `"license": "MIT"` no `plugin.json`, com
      `Bump X -> Y.` no commit.
      (commit `feat: licencia o plugin sob MIT [DEV-8]`, `Bump 0.12.2 -> 0.13.0.`;
      `checar.py versao` sai com 0)
- [x] O job `plugin` do `ci.yml` usa `--profile directory` no plugin.
      (teste novo em `testes/test_checar.py`)
- [x] O `README.md` cita a licença e o comando para regenerar o ícone.
      (conferido no texto pelo implementador)
