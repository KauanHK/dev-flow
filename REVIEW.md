# O que a revisão olha neste repositório

O produto é texto que instrui o Claude em projetos de outras pessoas, mais quatro
programas. Uma frase ambígua numa skill é bug tanto quanto uma condição errada.

- **Falha grave aqui é** algo sair sem a confirmação do usuário: push na base, na
  produção ou numa protegida, force push, merge, escrita no Jira. Também é o hook
  travar ou calar num comando que devia perguntar, e o `horas.py` lançar tempo em
  dobro ou perder tempo. Isso sempre bloqueia.
- Quem muda um lado de um contrato entre skills confere o outro: o formato do
  arquivo, a chave do `fluxo.yml`, o nome do campo. Os contratos estão em
  `.claude/rules/skills.md`.
- Quem muda o hook ou o `plano.py` traz um teste do caso novo, e confere as formas
  parecidas do mesmo comando (`git -C`, `env`, `bash -c`, opção abreviada).
- Comando citado numa skill foi rodado, com a saída que o texto descreve. Diga o que
  não deu para rodar.
- Afirmação sobre comportamento traz `arquivo:linha`. Um achado que se repete é um só,
  com todos os lugares.
- Em achado de segurança, o repositório é público: ele vai ao dono em particular, e
  não em Issue, spec, commit ou PR.
- Fora da revisão: o que o `scripts/check.sh` e o job `convencoes` já conferem, e o
  `fluxo.json`, que é um desenho.
- Estilo e nome: no máximo cinco observações por revisão. Na segunda rodada, só o que
  mudou desde a primeira.
