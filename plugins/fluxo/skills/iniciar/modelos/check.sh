#!/usr/bin/env bash
# O que tem de passar antes de uma mudança contar como pronta. O CI, a `verificacao` do
# .claude/fluxo.yml e o hook de parada rodam este mesmo script: um lugar só, para o que
# passa aqui passar lá.
#
# Só entra o que é rápido (até uns dois minutos no total) e não depende de serviço no
# ar; teste de ponta a ponta fica no CI. Roda tudo mesmo com falha no meio e imprime só
# a saída do que falhou.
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

rodar "lint" <comando do lint>
rodar "tipos" <comando dos tipos>
rodar "testes" <comando dos testes rápidos>

if [ "$falhou" -ne 0 ]; then
  echo "Checks failed"
  exit 1
fi
echo "Tudo passou"
