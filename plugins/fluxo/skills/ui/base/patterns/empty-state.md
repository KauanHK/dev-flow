---
descricao: "Área sem nada para mostrar, em duas variantes: nada cadastrado e nada com o filtro."
usa: []
---

# Estado vazio

## Problema

Uma área sem conteúdo parece quebrada. O usuário não sabe se falta cadastrar algo,
se o filtro escondeu tudo ou se deu erro, e fica sem o próximo passo.

## Layout

```
+------------------------------------+
|                                    |
|        Título: o que falta        |
|   Uma frase que explica o motivo   |
|                                    |
|        [ Ação para seguir ]        |
|                                    |
+------------------------------------+
```

## Comportamento

- **Nada cadastrado:** vale quando não há registro nenhum. O título diz o que é a
  área, a frase diz para que ela serve, e a ação oferece criar o primeiro registro,
  com o verbo e o objeto: "Criar o primeiro item".
- **Nada com o filtro:** vale quando há registros, mas o filtro ou a busca não achou
  nenhum. O título diz que nada atende ao filtro, e a ação oferece limpar o filtro.
- **Escolha da variante:** é o filtro aplicado, e não o tamanho da lista, que decide.
  Nunca se oferece criar quando o problema é o filtro.
- **Carregando:** o estado vazio só aparece depois que a busca termina. Enquanto
  carrega, a área mostra que carrega, e não o vazio.
- **Erro:** a falha de carga não é um vazio: ela tem a mensagem e a ação de tentar
  de novo do pattern da tela.
- **Sem permissão:** se o usuário não pode criar, a ação não é oferecida, e a frase
  diz quem pode.
- **Sucesso:** ao criar o primeiro registro ou limpar o filtro, a área passa a
  mostrar o conteúdo, e o foco vai para ele.

## Componentes

- Título e frase: o que falta e por quê, em texto curto.
- Botão primário: a ação de criar, na variante de nada cadastrado.
- Botão secundário: a ação de limpar o filtro, na variante de nada com o filtro.

## Referência

- `<caminho/da/tela:linha>`: <a tela do projeto que segue este pattern.>
