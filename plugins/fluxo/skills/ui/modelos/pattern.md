---
descricao: "<uma frase: a tela ou o fluxo que o pattern resolve>"
usa: []   # docs que ele usa, sem .md: [components/<Nome>]
---

# <Nome do pattern>

## Problema

<O que o usuário precisa fazer nessa tela e o que dá errado sem um padrão.>

## Layout

```
+------------------------------------+
| <região: cabeçalho, título, ações> |
+------------------------------------+
| <região: filtros ou apoio>         |
+------------------------------------+
| <região: conteúdo principal>       |
+------------------------------------+
```

## Comportamento

- **Carregando:** <o que a tela mostra enquanto os dados não chegam.>
- **Vazio:** <o que mostra quando não há nada, e a ação que sugere.>
- **Erro:** <como avisa da falha e como o usuário tenta de novo.>
- **Sucesso:** <o que muda na tela depois da ação e como o usuário percebe.>

## Componentes

- [<Nome>](../components/<Nome>.md): <o papel dele neste pattern.>

## Referência

- `<caminho/da/tela:linha>`: <a tela do projeto que segue este pattern.>
