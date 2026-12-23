---
name: iniciar
description: Configura o plugin fluxo num repositório. Descobre a branch base, as branches protegidas, a pasta de specs, a pasta de docs de UI, o roteiro de verificação, o perfil de padrões de código e o projeto do Jira, e grava `.claude/fluxo.yml`. Use quando o usuário pedir para iniciar, configurar ou preparar o fluxo num projeto, ou quando outra skill do fluxo não encontrar `.claude/fluxo.yml`.
---

# Iniciar o fluxo num repositório

**No chat**, leia e siga o `${CLAUDE_PLUGIN_ROOT}/chat.md`, também nas respostas
depois da skill: só o que o usuário precisa fazer e o que fugiu do esperado.

O plugin é global; o que muda de um projeto para outro fica em `.claude/fluxo.yml`,
na raiz do repositório. Esta skill escreve esse arquivo a partir do modelo
`fluxo.yml` desta pasta. Os comentários do modelo explicam cada chave.

Se `.claude/fluxo.yml` já existir, mostre o conteúdo e pergunte o que mudar em vez
de reescrever. Chave do modelo que falta no arquivo (como `padroes`, `ui` ou
`git.protegidas`, de uma versão mais nova do plugin): descubra o valor como abaixo
e proponha acrescentá-la.

## 1. Repositório

- `git remote get-url origin` precisa apontar para o GitHub, e `gh auth status`
  precisa estar ok. Sem isso o `/fluxo:implementar` não abre PR: avise e siga.
- **Base:** se existir `dev` (local ou em `origin`), `git.base = dev` e
  `git.producao = main`. Senão, as duas são a branch padrão
  (`gh repo view --json defaultBranchRef`). Confira para onde os últimos PRs com
  merge foram (`gh pr list --state merged --limit 30 --json baseRefName`): se a
  maioria vai para outra branch (uma `staging` que sobe para a `main`), é ela a
  `git.base`; pergunte.
- **Protegidas:** as branches protegidas no GitHub
  (`gh api repos/{owner}/{repo}/branches --paginate -q '.[] | select(.protected) | .name'`)
  e as de `origin` com nome de longa duração (`staging`, `homolog*`, `hml`,
  `release/*`), menos a base e a produção. Proponha o resto em `git.protegidas` e
  confirme com o usuário; sem nenhuma, `[]`. O hook pede confirmação antes de push
  direto nelas, e o `/fluxo:entregar` não as trata como pai de pilha.
- **Limite de PRs:** não pergunte. Use o `limite_prs` do modelo.
- **Specs:** procure `*/00-VISAO-GERAL.md` abaixo de `docs/`. A pasta que contém os
  grupos é `specs.dir`. Sem nenhum, use `docs`.
- **UI:** com `docs/ui/README.md`, `ui: docs/ui`. Sem ele, procure outra pasta com
  `README.md` e uma de `guidelines/`, `patterns/` ou `components/` e proponha essa.
  Sem pasta e com interface (`package.json` com React, Vue, Svelte ou Angular,
  `pubspec.yaml` ou o `app.json` do Expo), `ui: docs/ui`, e avise que a pasta ainda
  não existe: quem a cria é o `/fluxo:ui`. Sem interface, deixe vazio.
- **Verificação:** se existir `.claude/skills/verify/SKILL.md`, use o caminho dele.
  Senão, monte a lista de comandos de lint, type-check, testes e build a partir do
  `CLAUDE.md` e dos manifestos (`package.json`, `pyproject.toml`, `Makefile`).
  Confirme a lista com o usuário.
- **Changelog:** `CHANGELOG.md` na raiz, se existir e o `CLAUDE.md` descrever a
  regra de versão. Senão, deixe vazio.
- **Padrões:** os perfis são as pastas de `${CLAUDE_PLUGIN_ROOT}/padroes/`, e o
  `README.md` de lá diz a stack de cada um. Escolha pelo que os manifestos
  mostram: `fastapi-react` com FastAPI no `pyproject.toml` e React no
  `package.json` (um projeto só com o backend também serve, sem a camada
  `frontend`). Nenhum perfil serve: `nenhum`, e avise que o fluxo segue só o
  `CLAUDE.md` e as regras do projeto. Confirme o perfil com o usuário. Depois,
  liste as regras que o projeto já tem em `.claude/rules/` e, para cada camada do
  perfil, se os `paths:` dela acham arquivos no projeto (`git ls-files` com o
  padrão). Camada sem arquivo correspondente com estrutura parecida em outro
  lugar: sugira uma regra do projeto com os `paths:` certos. Não crie regras sem o
  usuário pedir.
- **Agentes:** não pergunte. Mantenha a seção `agentes` comentada, com os padrões do
  modelo, a menos que o usuário peça outro modelo ou esforço.

## 2. Jira

Use as ferramentas do Atlassian MCP. Se uma operação citada aqui não estiver na
lista de ferramentas, ache o nome exato com `discover`; nunca invente um.

1. `getAccessibleAtlassianResources`: o site vai para `jira.site`.
2. Liste os projetos visíveis e pergunte qual é o deste repositório
   (`AskUserQuestion`). A chave vai para `jira.projeto`.
3. Cliente (`listJiraProjectComponents`): o projeto costuma ser compartilhado
   entre clientes, e o componente diz de quem é o card. Pergunte qual componente
   é o cliente deste repositório. O nome exato vai para `jira.cliente`: ele é o
   componente de todo épico e card, e o prefixo do título (`<cliente> - <título>`).
4. Tipos de issue do projeto (`listJiraProjectIssueTypesMetadata` ou
   `getJiraProjectIssueTypesMetadata`): escolha o tipo de épico e o de card. Em
   projeto em português eles costumam ser `Epic` e `Tarefa`. Pergunte se houver
   mais de um candidato a card (`Task`, `Story`, `História`).
5. Link de dependência (`listJiraIssueLinkTypes`): o tipo cujo sentido é
   "bloqueia". Quase sempre é `Blocks`.
6. Estimativa: se o tipo de card tiver o campo `timetracking`, use
   `timetracking`. Senão, se tiver Story Points, `story_points`. Senão,
   `nenhuma`.
7. Statuses (`listJiraStatuses`): o status de "em andamento" e o de "em
   revisão". O de revisão nem sempre tem esse nome (no DES é
   `Implantação/Testes`): mostre ao usuário os outros statuses da categoria "em
   andamento" e pergunte qual recebe o card quando o PR abre. Se nenhum servir,
   deixe `status.em_revisao` vazio. O de concluído é o da categoria "done" (no
   DES, `Concluído`); com mais de um, pergunte. Ele recebe o card quando o código
   chega à produção e o épico quando o grupo chega inteiro.
8. Quadro (`listJiraBoards`): se o projeto tiver um board scrum, grave o id em
   `jira.quadro`. Sem board scrum, deixe vazio, e o fluxo não mexe em sprint.

## 3. Gravar

Escreva `.claude/fluxo.yml` com os valores descobertos, na ordem do modelo, mas sem
os comentários dele: as skills já dizem o que cada chave faz. Mantenha só a linha
de cabeçalho
(`# Configuração do plugin fluxo. O modelo do plugin explica cada chave.`) e uma
nota curta no fim da linha onde o valor muda o comportamento de um jeito que o nome
não diz: `quadro` e `status.em_revisao` vazios, `limite_prs` vazio (sem limite),
`padroes` (regra em `.claude/rules/<camada>.md` complementa a camada do perfil) e
`ui` vazio (projeto sem interface). A seção `agentes` só entra se o usuário pedir
outro modelo ou esforço.

No chat, o link do arquivo, para o usuário conferir e commitar, e uma linha para cada
valor que você escolheu sem perguntar e que muda o comportamento (o `limite_prs`, o
perfil de `padroes`). Não repita o arquivo.

Com `ui` preenchido e a pasta ainda inexistente, sugira
`/fluxo:ui`, que explora o frontend e cria os docs de UI com a sua aprovação. Projeto
sem interface (`ui` vazio) ou com a pasta já criada não recebe a sugestão.

## 4. Proteções do projeto

O que uma skill pede ainda depende do modelo. O que não pode falhar nem uma vez fica
fora dele: numa regra `deny`, num check do CI ou na proteção da branch. Veja o que
falta no projeto e proponha, na mesma mensagem do link, uma lista numerada só com o
que falta. Grave só o que o usuário escolher, sem commit; o que já existe não
aparece.

| Proteção | Falta quando | O que propor |
|---|---|---|
| CI em PR | nenhum workflow de `.github/workflows/` roda em `pull_request` | um workflow que roda os comandos da `verificacao` em todo PR, sem `if:` no job (job pulado conta como aprovado) e sem secret de deploy. Sem ele, o `/fluxo:implementar` nunca faz merge |
| Check único | os comandos do CI e os da `verificacao` são listas separadas, ou não há um script que rode os dois | criar o `scripts/check.sh` pelo `modelos/check.sh`, com os comandos rápidos que o projeto já tem, e fazer o CI e a `verificacao` o chamarem. Rode antes de propor: check que já nasce vermelho não entra |
| Checks exigidos na `git.base` | `gh api repos/{owner}/{repo}/rules/branches/<base>` e `…/branches/<base>/protection` não exigem nenhum | exigir PR e o job do CI pelo nome, no GitHub. É o usuário quem aplica: dê o comando. Se a API responder que o plano do repositório não tem a proteção, não proponha |
| Regras `deny` | o `.claude/settings.json` não cobre os itens de `modelos/settings.json` | juntar os que faltam ao arquivo, sem tirar nada dele, mais os arquivos ignorados com segredo (pelo nome, sem ler: `git ls-files --others --ignored --exclude-standard --directory`) e os comandos sem volta dos scripts do projeto (`npm publish`, deploy) |
| Hook de parada | há o check único, o projeto é aberto na web ou em rotinas, e o `.claude/settings.json` não tem hook `Stop` | gravar o `.claude/hooks/on-stop.sh` pelo `modelos/on-stop.sh` e o hook `Stop` no `settings.json`, abaixo. Na web, o Claude não termina o turno com o check vermelho; desiste depois de três tentativas |
| Donos dos arquivos que decidem o que passa | há mais de uma pessoa no projeto e nenhum `CODEOWNERS` (na raiz, em `.github/` ou em `docs/`) | criar o `.github/CODEOWNERS` com `.claude/settings.json`, `.claude/hooks/`, `.github/` e o check, e o login que o usuário disser. Só trava o merge se a proteção da branch exigir a revisão dos donos |
| Roteiro `verify` | há aplicação para subir e não há `.claude/skills/verify/SKILL.md` | rodar `/verify` uma vez, que é comando do usuário: ele sobe a aplicação e grava o roteiro. Depois, a `verificacao` pode apontar para ele |
| `REVIEW.md` | não existe na raiz | criar pelo `modelos/REVIEW.md`, perguntando ao usuário qual é a falha grave do projeto. O `/fluxo:revisar` e o `/code-review` o leem |

O hook de parada entra assim no `.claude/settings.json`, com o `<git.base>` e o nome
do repositório preenchidos no script e o caminho do check, se não for
`scripts/check.sh`:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "bash \"${CLAUDE_PROJECT_DIR}/.claude/hooks/on-stop.sh\"",
            "timeout": 300
          }
        ]
      }
    ]
  }
}
```

Prove antes de dar por pronto, com `CLAUDE_CODE_REMOTE=true` no ambiente: o script
sai com 0 na árvore verde e com 2 com um teste quebrado de propósito; desfaça a
quebra. Com o hook no lugar, ofereça também o `deny` de `Edit` para ele, o
`settings.json` e o check, que passam a ser do usuário.

As regras `deny` valem para todos e nem o usuário as libera na conversa. Por isso
ficam de fora o `gh pr merge` e o push, em que o hook do fluxo pergunta, e o
`git restore`, que os subagentes usam para desfazer um arquivo.
