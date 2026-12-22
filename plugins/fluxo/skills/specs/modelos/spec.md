---
id: <sigla>-NN              # identifica a spec nas dependências; em branch e commit, sem jira
tipo: feat                  # feat | fix | refactor: tipo da branch e dos commits
depende_de: []              # ids de outras specs, deste ou de outro grupo: [conta-01]
estimativa_h: 4             # 1, 2, 4, 6 ou 8
status: rascunho            # rascunho | aprovada | cancelada: só aprovada vai ao Jira
jira:                       # chave do card, do /fluxo:jira; vai na branch, nos commits e no PR
toca: []                    # arquivos e pastas que a spec muda: [api/conta.py, web/src/perfil/]
ui: []                      # docs de UI que a spec segue: [patterns/list-screen, components/Dialog]
issues: []                  # Issues do GitHub que o PR da spec fecha, sem o sustenido: [12, 15]
---

# Spec NN — <Título que diz o resultado>

<Se a spec muda comportamento, uma frase ou uma lista do que muda para quem usa.
Refactor puro: "Não muda comportamento.". Se depende de outra spec, diga o que ela
entrega e esta usa. Se o grupo tem `requisitos.md`, diga os requisitos que ela
atende ou prepara: "Atende R2 e R5.".>

## O problema

<O que está errado ou falta hoje, com referência ao código
(`caminho/arquivo.py:123`). Fatos conferidos no código; o que for suposição, diga
que é.>

## Objetivo

<Uma ou duas frases: como fica o sistema quando a spec estiver pronta.>

## Desenho

<Decisões de implementação, cada uma com o porquê. Nomes de classes, rotas,
tabelas e arquivos. Subseções por lado (Backend, Frontend) ou por peça. Código só
quando a forma importa: assinatura, SQL, protocolo. Diga a decisão (que tabela, que
formato de rota, que componente), não o laço: spec que dita o código linha a linha
fica velha antes do merge.>

## Pontos de partida

- `<caminho/arquivo.py:123>`: <por que olhar: o padrão a seguir ou o ponto que
  muda. Caminho conferido no código. Ponto de partida, não a lista de arquivos
  alterados, que é o `toca`.>

## Fora de escopo

- <O que fica de fora e onde vai ser tratado: outra spec, issue, orçamento futuro.>

## Critérios de aceite

- [ ] <Um comportamento por item, verificável por teste ou por um passo manual
      descrito. Inclua o que pode parecer pronto e estar errado.>

## Perguntas em aberto

- <Só numa spec em rascunho: a pergunta, para quem e o que muda nesta spec conforme
  a resposta. Remova a seção quando ficar vazia; spec aprovada não tem.>
