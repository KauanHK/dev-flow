---
descricao: "Tela que lista registros, com filtros, paginação e os estados da busca."
usa: []
---

# Tela de lista

## Problema

O usuário procura, confere e age sobre um conjunto de registros. Sem um padrão, a
tela fica em branco enquanto carrega, esconde a falha, e o "nada aqui" não diz se
não há registros ou se o filtro não achou nenhum.

## Layout

```
+------------------------------------------+
| Título da lista            [ Ação ]      |  <- cabeçalho
+------------------------------------------+
| [ busca ]  [ filtro ]  [ filtro ]        |  <- filtros
+------------------------------------------+
| Coluna A     | Coluna B     | Coluna C   |  <- conteúdo
| ------------ | ------------ | ---------- |     (tabela ou cartões)
| item         | item         | item       |
| item         | item         | item       |
+------------------------------------------+
|              < 1 2 3 >                   |  <- paginação
+------------------------------------------+
```

## Comportamento

- **Cabeçalho:** o título e a ação principal da tela, como "Novo registro". A ação
  fica desabilitada, com o motivo, enquanto algo necessário carrega.
- **Conteúdo:** tabela onde há muitas colunas para comparar, e cartões onde cada
  item é lido sozinho, em especial no celular.
- **Carregando:** o cabeçalho e os filtros aparecem, e a área do conteúdo mostra que
  carrega, sem pular de tamanho quando os dados chegam.
- **Erro:** a área do conteúdo diz que a lista não carregou e o que fazer, com a ação
  "Tentar de novo". Os filtros ficam como estão.
- **Vazio sem filtro:** ainda não há registros. Aparece o estado vazio de nada
  cadastrado, que diz o que a lista guarda e oferece criar o primeiro.
- **Vazio com filtro:** há registros, mas nenhum atende ao filtro. Aparece o estado
  vazio com filtro, que oferece limpar o filtro.
- **Paginação:** aparece quando há mais de uma página, mostra a página atual e
  mantém os filtros ao mudar de página. Mudar um filtro volta para a primeira.
- **Sucesso:** depois de criar, editar ou excluir, a lista se atualiza e o usuário
  recebe o retorno da ação.

## Componentes

- Botão primário: a ação principal do cabeçalho.
- Campo de busca e filtros: com rótulo, no formato do pattern de formulário.
- Tabela ou cartões: o conteúdo, com a ação de cada item.
- Controle de paginação: a página atual e a navegação entre páginas.
- Estado vazio: o pattern `patterns/empty-state`, nas duas variantes.

## Referência

- `<caminho/da/tela:linha>`: <a tela do projeto que segue este pattern.>
