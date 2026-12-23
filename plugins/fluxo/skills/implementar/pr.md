# O PR de uma spec

Para a entrega por PRs, com ou sem merge. Leia na hora de abrir o PR (passo 13 do
`SKILL.md`).

`git push -u origin <branch>` e `gh pr create --base <base>`. Se a branch já tem PR
**aberto**, não crie outro: atualize o corpo com `gh pr edit`. Um PR fechado sem
merge fica como está, e o novo cita o número dele. O título é `<tipo>: <título da
spec> [<REF>]` (`feat: trocar a senha pelo perfil [PES-123]`) e o corpo é assim, em
português, sem "Generated with" nem outra atribuição:

```markdown
Implementa a [spec NN de <grupo> — <título>](<link da spec na branch>). <Uma ou duas
frases do problema e do que muda para quem usa.> <Versão: "não abre versão; a
entrada do changelog vai num PR próprio, pelo `/fluxo:entregar`", ou "sai sozinha
na vX.Y.Z".>

<Se empilhado: "Empilhado sobre #N (spec MM): revisar e fazer merge depois dele.">
<Com merge: "Merge automático em `<alvo>` depois dos checks, autorizado no plano
do `/fluxo:implementar`.">

### O que muda

**<Lado ou peça>.** <Prosa: o que mudou e por quê, citando classes, rotas e
arquivos.>

### Critérios de aceite

- [x] <critério da spec> (<a evidência: qual teste, ou "conferido no código; falta
  o teste manual">)
- [ ] <critério não atendido> (<por quê>)

### Verificação

- `<comando do roteiro>`: <o resultado do relato, como "217 testes, todos passaram">
- <O que ninguém rodou, e por quê.>

### Risco e como desfazer

<O que pode quebrar e quem sente. Como desfazer: "reverter o merge basta", ou o que
mais é preciso (migração, variável, dado já gravado no formato novo). Se o diff muda
o que decide se o código passa (workflow de CI, configuração de lint ou de teste,
roteiro de verificação, regra do projeto), diga aqui, para a revisão humana olhar.>

### Notas da revisão

<Só se sobrou achado do /fluxo:revisar sem correção (`ajuste` ou `nota`): o achado e
por que ficou. Remova a seção se não houver.>

<Só com `issues:` na spec: `Closes #12, closes #15`.>

Jira: <CHAVE>
```

Achado que o revisor marcou `não publicar` (falha de segurança que já estava na base)
fica fora do PR, do card e dos commits: vai só para o chat, em **Atenção**.

**Issues.** A linha do `issues:` tem uma palavra por Issue, porque o GitHub só fecha
a que tem a sua. Com critério de aceite não atendido no PR, ela vira `Refs #12, #15`,
e a Issue continua aberta. Critério a que só falta o teste manual não conta como não
atendido.

**Jira.** Se a spec tiver `jira`, no card: link remoto para o PR
(`createJiraIssueRemoteIssueLink`), comentário curto com o PR e o que ficou pendente,
e transição para `jira.status.em_revisao` se estiver configurado. Operações fora da
lista de ferramentas vêm do `discover` do Atlassian MCP.
