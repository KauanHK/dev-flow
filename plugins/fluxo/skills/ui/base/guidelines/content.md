---
descricao: "Como escrever o texto da interface: idioma, verbos, opções, erros e formatos."
paths:
  - "<frontend>/**"
---

# Conteúdo

## Regras

- O texto da interface está no idioma do produto, em toda tela, sem misturar idiomas.
- A opção diz o efeito, não o código: uma lista de escolha com "1, 2, 3" vira o que
  cada valor faz, e quem lê entende sem consultar nada.
- O botão começa por um verbo no infinitivo ou no imperativo, o mesmo em todo o
  produto: "Salvar", "Enviar", "Excluir". Nada de "OK" nem "Sim" sozinhos.
- O botão diz o que acontece, e não o que o usuário fez: "Excluir item" em vez
  de "Confirmar".
- A mensagem de erro diz o que fazer para seguir, e não só o que falhou: "Informe um
  e-mail com @" em vez de "Valor inválido".
- Sem jargão técnico: nada de código de erro, nome de campo do banco, sigla interna
  nem texto de exceção na tela. Se a causa não ajuda o usuário, a mensagem a omite.
- Rótulo e mensagem são curtos e na voz ativa; o mesmo conceito tem sempre o mesmo
  nome, em toda tela.
- Número, moeda e data aparecem no formato do país do usuário: separador decimal e
  de milhar, símbolo da moeda, ordem de dia, mês e ano.
- O formato que a tela mostra não é o que trafega entre sistemas: a conversão
  acontece na borda, e o usuário nunca vê o formato de transporte.
- Texto de vazio, de erro e de confirmação segue as mesmas regras do resto: sem
  desculpa vaga e sem culpar o usuário.
