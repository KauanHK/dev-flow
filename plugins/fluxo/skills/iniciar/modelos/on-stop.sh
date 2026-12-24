#!/usr/bin/env bash
# Hook `Stop`: na sessão da web, o Claude não termina o turno com o check vermelho.
# Sair com 2 devolve o stderr ao Claude, que corrige e tenta parar de novo.
#
# Só na web (`CLAUDE_CODE_REMOTE`), onde ninguém está olhando; no terminal, quem está
# na frente decide quando rodar o check. Depois de três tentativas seguidas ele deixa
# parar, para uma falha que o Claude não sabe corrigir não virar um laço sem fim: a
# mensagem final do Claude conta o que ficou vermelho, e o CI ainda barra o PR.
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0
cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}" || exit 0

estado="${TMPDIR:-/tmp}/check-<repo>"
mkdir -p "$estado" || exit 0

# O retrato do que está na árvore, com o nome dos arquivos novos. Sem mudança desde a
# última rodada verde, ou desde a que ele desistiu (uma pergunta, uma leitura), não há
# o que conferir de novo.
retrato="$({
  git rev-parse HEAD
  git diff HEAD
  git ls-files --others --exclude-standard
  git ls-files --others --exclude-standard -z | xargs -0 cksum --
} 2>/dev/null < /dev/null | git hash-object --stdin)"
if [ "$(cat "$estado/conferido" 2>/dev/null)" = "$retrato" ]; then
  rm -f "$estado/tentativas"
  exit 0
fi
# Nada além do que já está na base: a sessão não mudou código.
if [ -z "$(git status --porcelain)" ] && git merge-base --is-ancestor HEAD "origin/<git.base>" 2>/dev/null; then
  rm -f "$estado/tentativas"
  exit 0
fi

if saida="$(bash scripts/check.sh 2>&1)"; then
  echo "$retrato" > "$estado/conferido"
  rm -f "$estado/tentativas"
  exit 0
fi

tentativas=$(($(cat "$estado/tentativas" 2>/dev/null || echo 0) + 1))
if [ "$tentativas" -gt 3 ]; then
  rm -f "$estado/tentativas"
  echo "$retrato" > "$estado/conferido"
  echo "O scripts/check.sh segue vermelho depois de três tentativas; deixei parar." >&2
  exit 0
fi
echo "$tentativas" > "$estado/tentativas"
{
  echo "O scripts/check.sh falhou (tentativa $tentativas de 3). Corrija a causa, sem"
  echo "pular nem afrouxar teste ou check. Se a falha não for desta mudança, diga isso"
  echo "ao usuário na mensagem final."
  echo "$saida" | tail -n 80
} >&2
exit 2
