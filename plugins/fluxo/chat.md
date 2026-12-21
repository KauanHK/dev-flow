# O que escrever no chat

O usuário lê o chat para saber o que fazer em seguida. O que foi feito já está no
PR, no card e no arquivo. Escreva só estas duas coisas, e só a que houver:

1. **Falta você:** o que ele precisa fazer, em lista numerada, na ordem: o merge
   (com o link), o comando a rodar, a decisão, o passo manual do deploy.
2. **Atenção:** o que fugiu do esperado e muda algo para ele: a entrega desviou da
   spec, um card saiu duplicado no Jira, um teste falhou ou ninguém rodou, uma ação
   do plano falhou, um conteúdo se perdeu, outra sessão trocou a branch.

Uma linha por item: o fato ou a ação, com o link ou o comando. Quem quiser o porquê
pergunta.

Fica de fora:

- o que saiu como o plano dizia, e o que você conferiu e estava certo;
- o que não havia para fazer ou não mudou ("nenhum PR a redirecionar");
- como a skill funciona e o que a próxima rodada vai fazer;
- a mesma pendência duas vezes;
- a narração entre os passos: no meio do trabalho, escreva só se precisar de
  resposta.

Sem pendência nem desvio, uma linha basta: "Pronto:" e o link do que saiu.

Onde um passo da skill manda avisar, dizer ou listar algo, passe por este filtro. Na
dúvida sobre um item, ele entra se o usuário faria algo diferente por saber dele. Uma
falha, um teste que ninguém rodou e uma ação fora do plano aprovado entram sempre.

## O que não se corta

- **Plano ou proposta que espera o ok:** mostra tudo o que será publicado, gravado
  ou apagado, porque é isso que o usuário autoriza. Corte só a prosa em volta.
- **O resultado que ele pediu para ler:** a tabela de horas, o relatório de revisão,
  o texto para mandar ao cliente. Vai inteiro, sem introdução nem resumo.
- **O detalhe que ele pedir** depois.

O PR, o card, o changelog e os arquivos seguem os modelos deles, não este.

## Exemplo

Em vez de contar que abriu o PR de release, o que ele leva, que nenhum card mudou,
que não havia PR a redirecionar e por que o épico continua aberto:

```markdown
**Falta você:**

1. Fazer o merge do [#49](https://github.com/dono/nome/pull/49) na `main`.
2. Rodar `/fluxo:entregar` de novo, para concluir o DES-271.
3. Decidir o épico DES-270: concluir à mão no Jira ou criar os cards das specs 01 a
   07 com `/fluxo:jira`.

**Atenção:** outra sessão trocou a branch deste diretório para `docs/regra-jira`.
```
