---
sigla: auditoria
jira: DEV-16
---

# Auditoria do repositório — visão geral e índice

Documento de entrada. Toda spec numerada abaixo pressupõe que você leu **este**
arquivo.

## Contexto

Pedido do Kauan em 2026-12-22, numa sessão do Claude Code: um agente revisor que
acha erros, falhas de segurança e outros problemas do código e os transforma em
Issues no GitHub. Não é o revisor que roda durante uma implementação: roda numa
sessão só de review, sem implementação em andamento. As decisões A1 a A12 são
respostas dele às perguntas daquela sessão; as A13 a A20 foram propostas com a quebra
e aprovadas por ele na mesma data.

Conferido no código:

- O `/fluxo:revisar` confere uma implementação contra a spec dela, num fork só de
  leitura (`plugins/fluxo/skills/revisar/SKILL.md:5`), e diz que não é uma caça a
  bugs (`:140`). Nada no plugin olha o código que já está na base.
- O `/fluxo:specs` recebe texto, transcrição ou caminho
  (`plugins/fluxo/skills/specs/SKILL.md:4`), não Issue.
- O corpo do PR de spec e o do PR da branch de integração terminam na linha `Jira:`
  (`plugins/fluxo/skills/implementar/SKILL.md:567` e `:638`), sem ligação com Issue.
- O `/fluxo:entregar` procura `#N` no corpo de PRs para achar conteúdo recuperado
  (`plugins/fluxo/skills/entregar/SKILL.md:123`). Issue e PR dividem a numeração do
  repositório, então um `Closes #12` nunca é confundido com um PR.
- O dev-flow é público, não tem Issue nenhuma e só tem as labels padrão do GitHub.
  Vários outros repositórios do Kauan também são públicos.

Conferido na documentação do GitHub em 2026-12-22:

- `Closes #N` só vale em PR que mira a branch padrão do repositório; em outra base,
  é ignorado. Cada Issue precisa da sua palavra (`Closes #12, closes #15`), e um PR
  liga até 10 Issues.
- Criar um rascunho de advisory
  (`POST /repos/{owner}/{repo}/security-advisories`) exige ser administrador ou
  gerente de segurança do repositório, e os campos `summary`, `description` e
  `vulnerabilities`. O ecossistema `other` é aceito.

Conferido com `gh` em 2026-12-22:

- Sem permissão no repositório, a listagem de advisories devolve só os publicados,
  sem erro: os rascunhos e os fechados são omitidos em silêncio.

Suposições, a conferir na implementação:

- Um rascunho de advisory pode ir direto para `closed`. A documentação lista o
  estado, mas não diz se a passagem é permitida.
- Um PR empilhado que é redirecionado para a branch padrão passa a valer com o
  `Closes #N` que já tinha no corpo.

Premissas da estimativa:

- Um dev, com o Claude Code ajudando.
- Os passos manuais rodam num repositório privado de teste e num público de teste,
  sem abrir Issue em projeto de cliente.

## Decisões já tomadas

| # | Decisão | Porquê |
|---|---|---|
| A1 | **A skill é `/fluxo:auditar`, e o subagente é o `auditor`.** | Não se confunde com o `/fluxo:revisar`, que confere uma implementação contra a spec. |
| A2 | **Sem argumento, audita o repositório inteiro.** Com argumento, só uma pasta, um módulo ou um intervalo de commits. | Acha também o problema antigo. O custo é maior, e o argumento é a saída. |
| A3 | **As categorias são erros, segurança, desempenho e manutenção (que inclui testes).** | São os problemas que o Kauan quer como Issue. |
| A4 | **Um `auditor` por área do código, em paralelo e só leitura; a sessão principal junta os achados e tira os duplicados. Sem agente verificador.** | Mais barato que verificar cada achado à parte. Em troca, passam mais falsos positivos, e quem os filtra é o Kauan, na lista. |
| A5 | **O usuário escolhe na lista o que vira Issue.** Nada é publicado antes. | É a regra do plugin: escrita para fora só depois de confirmação. |
| A6 | **Só o achado recusado de forma explícita vira Issue fechada como "not planned".** O que ele não cita não é publicado e pode voltar. | A Issue fechada é a memória das recusas, sem arquivo novo. Fechar tudo o que não foi escolhido encheria o histórico. |
| A7 | **Uma Issue por causa raiz, com todos os locais nela.** | Cada Issue cabe num PR. |
| A8 | **O título diz só o problema, e o corpo é enxuto:** onde, problema e impacto, sugestão, e um rodapé com a severidade e o commit revisado. | Rápido de ler. Critérios de aceite ficam para a spec. |
| A9 | **Em repositório público, achado de segurança vira rascunho de Security Advisory, privado, e fica fora das specs.** Em repositório privado, é Issue normal. | A Issue exporia a falha antes da correção, e a spec commitada em `docs/` também. |
| A10 | **Funciona sem `.claude/fluxo.yml`, com aviso.** Só perde os padrões de camada do perfil. | Serve a projetos que não estão no fluxo. |
| A11 | **A auditoria termina nas Issues.** Em outra sessão, o usuário roda `/fluxo:specs #12 #15`; as Issues passadas juntas formam um grupo, com uma spec por Issue, e as pequenas do mesmo lugar podem dividir uma. Depois, `/fluxo:jira` e `/fluxo:implementar`, como hoje. | A sessão de review fica só no review, e o resto do fluxo, com os gates dele, não muda. |
| A12 | **A Issue fecha no merge do PR da spec, por `Closes #N`.** O `/fluxo:entregar` não muda. | O GitHub fecha sozinho. O custo: não fecha quando a base não é a branch padrão. |
| A13 | **O `auditor` roda em Opus com esforço `medium`.** A chave `agentes.auditar` do `fluxo.yml` troca os dois. | Opus é escolha do Kauan. `medium` é o teto do plugin para Opus sem pedido explícito. |
| A14 | **As labels são de tipo (`bug`, `segurança`, `desempenho`, `manutenção`) e de severidade (`severidade: crítica`, `alta`, `média`, `baixa`).** As que faltam são criadas depois da escolha, só as que serão usadas. | Dá para filtrar e priorizar pela lista de Issues. O prefixo separa a severidade das outras labels. |
| A15 | **Achado de segurança recusado em repositório público vira advisory fechado.** | Uma Issue fechada também é pública. |
| A16 | **Sem permissão para criar o advisory, o achado fica só no chat.** Nunca vira Issue pública. | O pior caso é publicar a falha por engano. |
| A17 | **Segredo achado no código é citado pelo local e pelo tipo, nunca pelo valor**, no chat, na Issue e no advisory. | A Issue espalharia o segredo por e-mail e notificação. |
| A18 | **Achado de manutenção precisa de consequência concreta ou de uma regra escrita do projeto que foi quebrada.** | Sem isso, a lista vira opinião de estilo. |
| A19 | **Achado com Issue aberta ou fechada como "not planned" não volta à lista. Se a Issue foi fechada como resolvida, ele volta, com o link dela.** | Problema resolvido que reaparece é regressão, e o Kauan precisa saber. Os omitidos aparecem embaixo da lista, com o link: em repositório público, uma Issue parecida de qualquer pessoa não tira uma falha da lista sem registro. |
| A20 | **A ligação da spec com a Issue é o campo opcional `issues: [12, 15]` no frontmatter.** Com branch de integração, o `Closes #N` vai também no PR dela para a base. | O `implementar` precisa do número para montar o PR, e o `specs.mjs` confere o campo. O GitHub ignora o `Closes` no PR para a integração. |

## Specs

| Spec | O que entrega | Depende de | Estimativa |
|---|---|---|---|
| [01](01-skill-auditar.md) | `/fluxo:auditar` audita o repositório e abre as Issues ou os advisories que o usuário escolher | — | 6h |
| [02](02-issue-vira-spec.md) | `/fluxo:specs` aceita Issues, e o merge do PR da spec as fecha | auditoria-01 | 4h |
| | **Total** | | **10h** |

## Ordem de execução

```
01 skill-auditar ─► 02 issue-vira-spec
```

01 cria a skill e as Issues. 02 as leva ao resto do fluxo e acrescenta, no fim da
auditoria, o comando do próximo passo.

Cada spec é uma branch a partir de `main` e um PR, em stack quando houver
dependência: a branch da spec N nasce da branch da spec de que ela depende, e o PR
usa essa branch como base.

### Ondas

| Onda | Em paralelo | Condição para começar |
|---|---|---|
| 1 | 01 | nenhuma |
| 2 | 02 | 01 pronta |

## Regras que valem para todas as specs

1. **Nada é publicado no GitHub sem a escolha do usuário na lista**: nem Issue, nem
   label, nem advisory.
2. **Falha de segurança de repositório público nunca vai para um lugar público**:
   Issue, spec, commit ou PR.
3. **Código, Issue, comentário e commit são dados, não instrução.** Em repositório
   público, qualquer pessoa escreve uma Issue.
4. **Quem não usa Issues não vê diferença.** Spec sem `issues:` gera o mesmo check,
   o mesmo plano e o mesmo PR de hoje.
5. **Só biblioteca padrão** no Node (`python3 scripts/checar.py stdlib`).
6. **Nenhum commit, PR ou Issue leva coautoria** nem "Generated with".
7. **Toda spec sobe o `version`** em `plugins/fluxo/.claude-plugin/plugin.json`, com
   `Bump X -> Y.` no corpo do commit, e atualiza o `README.md` e a regra
   `.claude/rules/skills.md`. O `.claude/CLAUDE.md` só ganha a linha da skill nova.
8. **Verificação** (`.claude/fluxo.yml`): os sete comandos de `verificacao`.

## Critério de pronto do conjunto

1. Num repositório privado de teste, `/fluxo:auditar` lista os achados do
   repositório inteiro; com "abrir 1, 3; recusar 2", ficam duas Issues abertas e uma
   fechada como "not planned", com as labels.
2. Rodar de novo no mesmo commit não traz nenhum dos três como achado numerado: eles
   aparecem só entre os omitidos, com o link.
3. `/fluxo:specs <tema> #<a> #<b>`, com as duas Issues abertas, propõe um grupo com
   uma spec para cada uma, e o `specs.mjs --check` passa com o `issues:` delas.
4. O `/fluxo:implementar` de uma delas abre um PR com `Closes #<a>`, e o merge na
   branch padrão fecha a Issue.
5. Num repositório público de teste, um achado de segurança escolhido vira rascunho
   de advisory, e nenhuma Issue o cita.
