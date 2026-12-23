---
paths:
  - "plugins/fluxo/skills/**"
  - "plugins/fluxo/agents/**"
  - "plugins/fluxo/padroes/**"
  - "plugins/fluxo/chat.md"
---

# Ao mexer em skills, agentes e padrões

- Mudou o comportamento de uma skill: atualize a tabela de comandos e as regras do
  `README.md`. Skill nova também ganha uma linha na lista do `.claude/CLAUDE.md`
  (o `checar.py skills` confere as duas).
- O que a skill escreve no chat segue `plugins/fluxo/chat.md`, citado logo depois do
  `Entrada:` de cada uma (menos a `revisar`, cujo relatório é o resultado). Passo
  final novo lista só o que falta ao usuário e o que fugiu do esperado, nunca o que
  foi feito.
- As skills citam operações do Atlassian MCP pelo nome; a que não é ferramenta
  primária é chamada via `discover` + `execute*`. Nunca invente nome de operação: a
  nova entra em `scripts/operacoes-atlassian.txt` depois de confirmada pelo
  `discover`, senão o `checar.py operacoes` reprova o PR.
- Só humano troca o status: `requisitos.md` (`rascunho` → `validado`),
  `estimativa.md` (`enviada`, `aprovada`, `recusada`) e a spec (`rascunho` →
  `aprovada`). Estimativa aprovada não é reescrita; a mudança vira change request
  no `specs`. Spec não é apagada nem renumerada: sai como `cancelada` e nunca vira
  código.
- O repositório é dono do conteúdo; o Jira, do estado. O `jira` nunca muda status;
  só o `implementar` (andamento e revisão) e o `entregar` (concluído) movem cards.
- O `auditar` só publica o que o usuário escolher na lista. Em repositório público,
  achado de segurança só sai como rascunho de advisory (spec, commit e PR também não
  o citam); sem permissão para o advisory, ou sem saber a visibilidade, fica fora das
  Issues. Segredo achado no código é citado pelo local e pelo tipo, nunca pelo valor,
  no chat, na Issue e no advisory.
- Horas, nunca dinheiro. O `intake` não copia dados pessoais nem valores em
  dinheiro.
- O `revisar` e o `implementar` usam o mesmo `agents/revisor.md` (o `implementar`
  pelo `Agent`, apontando para o `SKILL.md`, para passar modelo e esforço): mudança
  nele vale para os dois.
- O que o relato de um subagente tem de trazer (a saída dos comandos, o achado
  contestado) é lido pelo `implementar`: mude os dois lados juntos.
- O `implementar` roda por muito tempo, e uma compactação só guarda o começo do
  `SKILL.md`: o que vale na execução inteira fica no topo dele, e o que só um caminho
  usa, num arquivo à parte (`worktrees.md`, `pr.md`, `merge.md`), lido na hora.
- Regra que não pode falhar nem uma vez vai para o hook ou para um check, não só para
  o prompt.
- Perfil de padrões não leva regra de negócio nem histórico de um projeto; isso fica
  no `.claude/rules/` do projeto. Detalhes em `plugins/fluxo/padroes/README.md`.

## Contratos entre as skills

Antes de mudar um campo ou um formato, confira quem o lê.

| Artefato | Quem grava | Quem lê |
|---|---|---|
| `.claude/fluxo.yml` | `iniciar` | todas; sem ele, `intake` e `estimator` usam `docs` e avisam |
| `ui:` do `fluxo.yml` (pasta de docs de UI, padrão `docs/ui`; vazio = sem interface) | `iniciar` (a chave); `ui` (a chave, só se faltava, e a pasta) | `ui.mjs --check <pasta>`, que confere a convenção dos modelos de `skills/ui/modelos/`; o ponto de partida sem stack, que a `/fluxo:ui` copia e adapta, é `skills/ui/base/` e passa no mesmo check; a `ui` relê a pasta numa rodada nova e só reescreve o doc que a proposta aprovada cita; o `specs` a lê no `Explore` de UI (o README primeiro) e passa `--ui <ui>` ao `specs.mjs --check`; o `implementar` e o `revisar` leem os docs dela pela etapa ou pelo diff, e o `revisar` roda o `ui.mjs --check` se o diff toca a pasta |
| Issue e rascunho de advisory no GitHub (título só com o problema; corpo no modelo de `skills/auditar/modelos/issue.md`; labels de tipo e `severidade: …`, na Issue) | `auditar` | `auditar`, na rodada seguinte: aberto ou recusado ("not planned", advisory `closed`) não volta à lista, mas aparece embaixo dela com o link; resolvido ou publicado volta; Issue duplicada segue a original |
| `requisitos.md` (`R*`, `S*`, `P*`) | `intake` | `estimator`, `specs` (cada spec diz os `R*` que atende) |
| `estimativa.md` (`quebra_h`, `calibracao`, `total_h`…) | `estimator` | `specs` (total contra `quebra_h`, aditivo das CRs), `reporter` (orçamento) |
| frontmatter da spec (`id`, `depende_de`, `toca`, `ui`, `estimativa_h`, `status`, `jira`) | `specs`; `jira` grava `jira:` | `specs.mjs`, `jira`, `implementar`, `revisar`, `entregar`, `reporter` |
| `ui:` da spec (docs de UI que ela segue, `patterns/…` e `components/…` sem `.md`; opcional) | `specs`; o doc novo que ela cria entra no `toca`, com o README da pasta de UI | `specs.mjs --check --ui <pasta>`: o item existe em `<pasta>` ou está no `toca`; sem `--ui`, só aviso. O `implementar` e o `revisar` o leem para montar os docs de UI da etapa ou do diff (as guidelines pelos `paths:`, o `ui:` da spec com o `usa:` de cada item, os components pelo `codigo:`); o `implementar` passa `--ui <ui>` ao check |
| `issues:` da spec (Issues do GitHub que o PR dela fecha, inteiros sem `#`; opcional) | `specs`; numa Issue dividida em várias specs, só na última | `specs.mjs --check`: inteiro positivo, sem `#` e cada número numa spec só do grupo, sem conferir se a Issue existe; `implementar`: `Closes` (ou `Refs`, com critério não atendido) no PR da spec e no da integração, o aviso do plano quando o merge final não é na branch padrão e, no relatório, o que passa de 10 por PR |
| `REVIEW.md` na raiz do projeto (opcional) | o usuário; o `iniciar` propõe o modelo | `revisar` (na versão da base) e `auditar`; o `/code-review` do Claude Code também o lê |
| `horas.md` (`razao`, `estimado_total_h`, `planejamento_*`, `fechado_em`) | `reporter` | `estimator`, para calibrar |
| `~/.claude/fluxo/apontamentos/<dia>.json` | `horas.py registrar` | `horas.py`: idempotência e `planejamento <tema>` para `estimator`, `reporter` e `jira` |
| `.fluxo/entrega/plano.json` e `relatorio.json` | `entregar` | o `entregador` do `resumo-ia`; o hook confia no `validar_plano` do `plano.py` |
