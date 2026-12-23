#!/usr/bin/env bash
# O que tem de passar antes de uma mudança contar como pronta. É o mesmo roteiro da
# `verificacao` do .claude/fluxo.yml, do CI e do hook de parada (.claude/hooks/on-stop.sh):
# um lugar só, para o que passa aqui passar lá.
#
# Uso: bash scripts/check.sh
#
# Roda tudo mesmo com falha no meio, para uma rodada mostrar todos os problemas, e
# imprime só a saída do que falhou.
cd "$(dirname "$0")/.." || exit 1

falhou=0
rodar() {
  local nome="$1" saida
  shift
  if saida="$("$@" 2>&1)"; then
    echo "ok: $nome"
  else
    echo "FALHOU: $nome ($*)"
    echo "$saida"
    falhou=1
  fi
}

rodar "skills" python3 scripts/checar.py skills
rodar "referências" python3 scripts/checar.py referencias
rodar "operações do Jira" python3 scripts/checar.py operacoes
rodar "biblioteca padrão" python3 scripts/checar.py stdlib
rodar "specs.mjs embutido" node plugins/fluxo/skills/specs/specs.mjs --self-check
rodar "testes em Node" node --test testes/*.test.mjs
rodar "testes em Python" python3 scripts/testes.py

if [ "$falhou" -ne 0 ]; then
  echo "Checks failed"
  exit 1
fi
echo "Tudo passou"
