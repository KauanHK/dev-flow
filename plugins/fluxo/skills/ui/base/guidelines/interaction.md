---
descricao: "Como a interface reage ao usuário: ações indisponíveis, fechar, confirmar e retornar."
paths:
  - "<frontend>/**"
---

# Interação

## Regras

- A ação que daria erro não é oferecida. Enquanto um dado necessário carrega, ou
  quando falta uma condição, o controle fica desabilitado e diz o motivo, visível na
  web e acessível no celular: "Escolha uma opção para continuar".
- Painel e diálogo fecham na web com a tecla Esc e com o clique fora, e no celular
  com o gesto ou o botão de voltar. Fechar devolve o foco ao gatilho.
- Painel e diálogo não fecham enquanto há uma requisição em andamento: nem Esc, nem
  clique fora, nem voltar. O botão de fechar também espera, ou avisa o motivo.
- Ação destrutiva, que apaga ou não se desfaz, pede confirmação e diz o que se
  perde: o nome do item e as consequências, e não só "Tem certeza?".
- O botão de confirmar uma ação destrutiva repete o verbo da ação, e o de cancelar é
  o que recebe o foco primeiro.
- Toda ação tem retorno: de sucesso, que diz o que mudou, ou de erro, que diz o que
  fazer. Silêncio depois de um clique é bug.
- Enquanto a ação roda, o controle mostra que está ocupado e não aceita um segundo
  envio.
- O retorno aparece perto de onde o usuário agiu, e some sozinho só quando é de
  sucesso e não pede decisão; o erro fica até o usuário resolver ou dispensar.
- O que o usuário digitou ou escolheu não se perde por causa de um erro ou de um
  fechamento sem querer.
