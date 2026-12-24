---
descricao: "O mínimo de acessibilidade de toda tela: foco, teclado, rótulo, contraste e cor."
paths:
  - "<frontend>/**"
---

# Acessibilidade

## Regras

- O foco é sempre visível: quem navega pelo teclado, ou por um leitor de tela no
  celular, vê onde está.
- Tudo o que o mouse ou o toque alcança também se alcança pelo teclado, na ordem em
  que a tela se lê, sem armadilha de foco.
- Todo campo tem rótulo, ligado a ele de modo que o leitor de tela o anuncie. O texto
  de exemplo dentro do campo não substitui o rótulo.
- O contraste do texto e dos controles contra o fundo atende o mínimo da WCAG 2.1
  nível AA: 4,5 para 1 no texto normal e 3 para 1 no texto grande e nos controles.
- O alvo de toque no celular e de clique na web é grande o bastante para acertar com
  o dedo, e tem espaço em volta.
- Ícone sozinho, sem texto, tem nome acessível que diz a ação, não o desenho.
- Cor nunca é o único sinal: erro, sucesso, obrigatório e estado selecionado também
  aparecem em texto, ícone ou forma.
- Painel e diálogo prendem o foco enquanto estão abertos, de modo que o teclado não
  sai deles, e o devolvem ao gatilho que os abriu quando fecham.
- Ao abrir um painel ou diálogo, o foco vai para o primeiro controle útil ou para o
  título, e o leitor de tela anuncia o que abriu.
- A mensagem de erro e o retorno de uma ação chegam ao leitor de tela sem o usuário
  procurar por eles.
