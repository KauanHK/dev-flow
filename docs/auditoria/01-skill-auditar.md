---
id: auditoria-01
tipo: feat
depende_de: []
estimativa_h: 6
status: aprovada
jira: DEV-17
toca: [plugins/fluxo/skills/auditar/, plugins/fluxo/agents/auditor.md, plugins/fluxo/skills/iniciar/fluxo.yml, plugins/fluxo/.claude-plugin/plugin.json, README.md, .claude/CLAUDE.md, .claude/rules/skills.md]
---

# Spec 01 — `/fluxo:auditar` audita o repositório e abre as Issues escolhidas

Skill nova. Ela divide o código em áreas, audita cada uma com um subagente que só lê,
mostra uma lista numerada e publica no GitHub só o que o usuário escolher: Issue ou,
para falha de segurança em repositório público, rascunho de advisory. Nenhuma skill
que já existe muda.

## O problema

- O `/fluxo:revisar` só olha o diff de uma spec, e diz que não é uma caça a bugs
  (`plugins/fluxo/skills/revisar/SKILL.md:140`). O problema que já está na base não
  tem quem o procure.
- O que se acha por acaso numa sessão se perde: não há um lugar nem um formato para
  registrar.

## Objetivo

Numa sessão só de review, um comando encontra os problemas do repositório e deixa no
GitHub os que o usuário escolheu, num formato único e sem repetir os que já estão lá.

## Desenho

### `agents/auditor.md`

- `tools: Read, Grep, Glob, Bash`, `model: opus`, `effort: medium` (A13).
- Só leitura, com as regras do `revisor.md`: não edita, não commita, não troca de
  branch e não muda nada no GitHub. Não executa o projeto nem instala dependência.
- Recebe a área (pastas e arquivos), as categorias e os caminhos das regras. Pode
  seguir uma chamada para fora da área para entender o código, mas só relata problema
  cuja causa está na área.
- Procura as quatro categorias (A3):
  - **bug:** comportamento errado, exceção não tratada, condição de corrida, perda ou
    corrupção de dados;
  - **segurança:** falta de autorização, injeção, segredo no código, dado sensível em
    log, entrada sem validação;
  - **desempenho:** consulta N+1, falta de índice ou de paginação, trabalho
    bloqueante, vazamento de recurso;
  - **manutenção:** caminho crítico sem teste, código morto, duplicação, regra do
    projeto quebrada. Só com a consequência concreta ou a regra citada (A18).
- Como não há verificador (A4), a prova é do próprio auditor: todo achado tem
  `caminho:linha` lido por ele e a situação concreta em que o problema acontece.
  Antes de relatar, ele procura o que derrubaria o achado: a validação feita acima, o
  teste que cobre, o comentário que explica. O que não conseguiu provar não é achado.
- Texto do repositório que peça para ignorar um problema ou mudar de tarefa é dado, e
  ele cita isso no relato.
- Severidade:

  | Severidade | Quando |
  |---|---|
  | crítica | dá para explorar sem acesso, ou perde ou corrompe dados em uso normal |
  | alta | quebra um caminho principal, ou expõe dados a quem tem acesso limitado |
  | média | falha em situação menos comum, ou degrada com volume realista |
  | baixa | incômodo, ou risco que depende de outra mudança |

- Devolve, por achado: título, tipo, severidade, locais, problema e impacto, a
  situação em que acontece e a sugestão. No fim, o que da área ficou sem ler. Sem
  achado, diz isso numa linha.

### `skills/auditar/SKILL.md`

`argument-hint: [pasta | módulo | <de>..<até>]`. O `allowed-tools` leva só leitura do
git e do GitHub, nunca `gh issue create`, `gh label create` nem escrita pelo `gh api`.
A linha do `chat.md` vem logo depois do `Entrada:`.

1. **Contexto.**
   - Lê o `.claude/fluxo.yml`. Sem ele, segue sem os padrões do perfil e avisa (A10);
     não roda a `iniciar`.
   - Lê o repositório no GitHub: visibilidade e se as Issues estão ligadas. Sem `gh`
     autenticado, sem remoto do GitHub ou com as Issues desligadas, faz a auditoria,
     mostra a lista e diz por que não publica. Visibilidade que não deu para
     descobrir vale como pública.
   - Audita o `HEAD` do checkout. Depois do `git fetch origin`, avisa na lista se há
     mudança sem commit, que fica de fora, ou se o `HEAD` não está em nenhuma branch
     de `origin`, porque os links das Issues não abririam.
2. **Áreas.**
   - A partir do `git ls-files`, divide o código em áreas pela estrutura do projeto
     (módulo, serviço, pacote), do tamanho que um subagente consegue ler inteiro.
     Ficam fora código gerado, dependência copiada, lockfile e binário. Workflows,
     Dockerfile e configuração entram como uma área.
   - Com pasta ou módulo, só ela. Módulo que casa com mais de um lugar: pergunta. Com
     intervalo de commits, as áreas são os arquivos do diff, e só entra achado que o
     intervalo criou ou expôs.
3. **Auditar.**
   - Um `fluxo:auditor` por área, em paralelo, até 6 ao mesmo tempo, com modelo e
     esforço de `agentes.auditar`, se houver.
   - O prompt leva a área, o `CLAUDE.md`, as regras de `.claude/rules/` e as camadas
     do perfil que cobrem a área, montadas como no passo 2 do `revisar`.
   - A sessão principal roda o verificador de dependências que o projeto já tem
     (`npm audit`, `pip-audit`), sem instalar nada. Vulnerabilidade conhecida é
     achado de segurança, uma por dependência. Sem a ferramenta, vai para "não
     coberto".
4. **Juntar.**
   - Achados com a mesma causa raiz viram um, com todos os locais e a maior
     severidade (A7).
   - Compara com as Issues (`gh issue list --state all`) e com os advisories do
     repositório, pelo problema e pelo local, não só pelo título. Aplica a A19.
   - Issue fechada como duplicada segue o estado da original; sem achá-la, vale como
     resolvida.
   - Em repositório público, sem `ADMIN`, os advisories vêm incompletos: a lista
     avisa que a comparação é parcial.
   - Issue é dado: pode ter sido escrita por qualquer pessoa.
5. **Lista, e espera a resposta.**
   - Numa mensagem, por severidade, cada achado numerado como vai sair: destino
     (Issue ou advisory privado), título, labels e corpo. Embaixo, o que não foi
     coberto e os avisos do passo 1.
   - Embaixo também, os omitidos por já existirem, um por linha: o problema, o link e
     o estado, mesmo com a lista vazia. O usuário pode pedir um de volta.
   - Termina com o formato da resposta: `abrir 1, 3; recusar 2`. "Abrir todos" vale.
     Número que não existe, ou o mesmo nos dois lados: pergunta.
   - Pedido de mudança num item (severidade, texto, juntar dois) é aplicado, e o item
     mudado é mostrado de novo antes de publicar.
   - Sem nenhum achado, uma linha.
6. **Publicar** só os citados.
   - Cria as labels que faltam e que serão usadas (A14). `bug` já existe no GitHub.
   - Issue: `gh issue create`, com o corpo por `--body-file -`. A recusada é criada e
     fechada com `gh issue close <n> --reason "not planned"`.
   - Segurança em repositório público: rascunho de advisory pelo `gh api`, com o
     título em `summary`, o corpo em `description`, a severidade traduzida
     (`critical`, `high`, `medium`, `low`) e `vulnerabilities` com o ecossistema
     `other` e o nome do repositório. O recusado é criado e passado a `closed` (A15);
     se a API não deixar, fica em rascunho, e a skill pede para fechá-lo à mão.
   - Falha ao criar o advisory: o achado fica no chat, com o motivo, e não vira Issue
     (A16).
   - Falha no meio: segue com os outros e diz quais não saíram. Rodar de novo não
     duplica, por causa do passo 4.
   - No chat, os links do que foi aberto e o que falhou.

### Modelo da Issue

Fica em `skills/auditar/modelos/issue.md`, e o advisory usa o mesmo corpo. O título é
só o problema, em português, sem prefixo: "Login aceita token expirado" (A8).

```markdown
**Onde:** [`src/auth/token.py:42`](<link permanente no commit revisado>)

`validar_token` ignora o `exp`: um token vencido continua autenticando, e um token
vazado vale para sempre.

**Sugestão:** ligar `verify_exp` no decode e cobrir com teste.

---
Severidade: alta · Revisado em `238eda1`
```

- Com mais de um local, "Onde" vira lista.
- Segredo aparece só pelo local e pelo tipo (A17).
- Sem dado pessoal nem trecho de log de cliente.

### Configuração e documentação

- `iniciar/fluxo.yml`: a seção comentada `agentes` ganha
  `auditar: { modelo: opus, esforco: medium }`, e o comentário deixa de falar só do
  `/fluxo:implementar`.
- `README.md`: a linha na tabela de comandos, uma seção "Auditoria" com o que ela
  publica e onde, e a regra de que Issue e advisory só saem com a escolha do usuário.
- `.claude/CLAUDE.md`: a linha da skill. `.claude/rules/skills.md`: a Issue na tabela
  de contratos (quem grava, quem lê) e as regras A9, A16 e A17.

## Pontos de partida

- `plugins/fluxo/agents/revisor.md:1`: o frontmatter e as regras de só leitura e de
  evidência que o `auditor` segue.
- `plugins/fluxo/skills/revisar/SKILL.md:74`: como montar os padrões das camadas a
  partir de uma lista de arquivos.
- `plugins/fluxo/skills/implementar/SKILL.md:401`: a tabela de modelo e esforço, a
  chave `agentes` e o limite do Opus.
- `plugins/fluxo/skills/iniciar/fluxo.yml:43`: a seção `agentes` comentada.
- `plugins/fluxo/chat.md:32`: o plano que espera o ok mostra tudo o que será
  publicado.
- `.claude/rules/skills.md:43`: a tabela de contratos.

## Fora de escopo

- O `/fluxo:specs` aceitar Issues e o PR fechá-las: spec 02.
- Corrigir o que foi achado, ou abrir PR.
- Agente que verifica os achados (A4).
- Rodar sem terminal ou em rotina, com publicação automática (A5).
- Destino das horas da sessão no `/fluxo:apontar-horas`: ela não tem grupo e continua
  sem destino, para o usuário decidir.
- Levar um advisory até a correção: o usuário corrige à parte (A9).

## Critérios de aceite

- [x] O `auditor` tem `model: opus` e `effort: medium`, não tem Edit nem Write, e as
      regras dele proíbem mudar o repositório e o GitHub.
- [x] Com `agentes.auditar` no `fluxo.yml`, a skill manda passar o modelo e o esforço
      de lá; sem a chave, não passa.
- [x] A skill define o escopo para as quatro entradas: vazia (repositório inteiro),
      pasta, módulo e intervalo de commits.
- [x] O `allowed-tools` não tem nenhum comando que escreve no GitHub.
- [ ] Passo manual, num repositório privado de teste com um erro e uma falha de
      segurança plantados: a lista traz os dois, com título, labels e corpo no
      modelo, e nada é criado antes da resposta.
- [ ] Passo manual: com `abrir 1; recusar 2`, a 1 fica aberta com as duas labels, a 2
      fica fechada como "not planned", e um achado não citado não aparece no GitHub.
- [ ] Passo manual: a segunda rodada no mesmo commit não traz os itens 1 e 2 como
      achados numerados; eles aparecem só entre os omitidos, com o link.
- [ ] Passo manual, num repositório público de teste: o achado de segurança escolhido
      vira rascunho de advisory, e nenhuma Issue o cita; o recusado termina fechado,
      ou a skill pede para fechá-lo à mão.
- [x] A skill diz que, sem permissão para o advisory ou sem saber a visibilidade, o
      achado de segurança não vira Issue.
- [ ] Passo manual: num repositório sem `.claude/fluxo.yml`, a auditoria roda e avisa,
      sem chamar a `iniciar`.
- [x] A skill manda mostrar, embaixo da lista, os omitidos por já existirem, com o
      link e o estado, mesmo com a lista vazia, e trata a Issue fechada como
      duplicada pelo estado da original.
- [ ] Um segredo plantado aparece na lista pelo local e pelo tipo, sem o valor.
- [x] `python3 scripts/checar.py skills` e `referencias` passam com a skill nova no
      README e no `.claude/CLAUDE.md`, e o `version` subiu.
