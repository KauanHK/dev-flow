---
id: ci-04
tipo: feat
depende_de: [ci-03]
estimativa_h: 6
status: aprovada
jira: DEV-5
toca: [scripts/checar.py, scripts/operacoes-atlassian.txt, testes/test_checar.py, .github/workflows/convencoes.yml, README.md, .claude/CLAUDE.md, .claude/fluxo.yml]
---

# Spec 04 — Skills documentadas, caminhos que existem e operações conhecidas

O CI passa a barrar a documentação que diverge do plugin: skill sem linha no README
ou no CLAUDE.md, caminho citado que não existe e operação do Atlassian MCP fora da
lista confirmada. E avisa, sem reprovar, prosa longa e palavras sem acento. Usa o
`convencoes.yml` da spec 03.

## O problema

Hoje tudo bate, mas só por cuidado manual: as 10 skills estão na tabela do
`README.md:39` e na lista do `.claude/CLAUDE.md`, e os caminhos citados existem. A
regra "nunca inventar nome de operação" (`.claude/CLAUDE.md:213`) não tem
verificação. 16 linhas de prosa passam de 85 colunas.

## Objetivo

Subcomandos que conferem a documentação a cada PR, com erro no que quebra o plugin
e aviso no que é estilo.

## Desenho

Subcomandos novos no `checar.py`, rodados por um passo novo no job `convencoes`:

- `skills`: toda pasta `plugins/fluxo/skills/<nome>/` com `SKILL.md` aparece como
  `` `/fluxo:<nome>`` `` numa linha de tabela do `README.md` e como
  `` - `<nome>` `` na lista de skills do `.claude/CLAUDE.md`. O `name:` do
  frontmatter é igual ao nome da pasta. Erro.
- `referencias`: nos `.md` de `plugins/fluxo/`, no `README.md` e no
  `.claude/CLAUDE.md`, fora de blocos de código, confere os caminhos entre crases e
  os links relativos `[…](…)`. Só caminhos sem `<`, `*`, `{` nem espaço, que
  terminam numa extensão conhecida (`.md`, `.py`, `.mjs`, `.json`, `.yml`) ou em
  `/`. Resolução: `${CLAUDE_PLUGIN_ROOT}/…` a partir de `plugins/fluxo/`;
  `plugins/…`, `testes/…`, `scripts/…`, `docs/…` e `.claude/…` a partir da raiz;
  `modelos/…` a partir da pasta da skill; `../…` a partir do arquivo; `skills/…`,
  `agents/…`, `padroes/…` e `hooks/…` a partir de `plugins/fluxo/`. O resto é
  ignorado: caminhos do projeto consumidor, como `.claude/rules/…` ou `api/conta.py`,
  entram numa lista de exceções no próprio script. Erro.
- `operacoes`: extrai de `plugins/fluxo/**/*.md` e `.claude/CLAUDE.md` os nomes
  entre crases que casam `[a-z]\w*(Jira|Atlassian|Confluence)\w*` ou
  `execute(Read|Write|Destructive)`, e erra no que não está em
  `scripts/operacoes-atlassian.txt` (um nome por linha, com comentário `#`). A lista
  nasce com as 20 operações e as meta-operações citadas hoje. `discover` fica de
  fora da extração, porque colide com `unittest discover`.
- `estilo`: avisos, nunca erro. Prosa acima de 85 colunas, fora de frontmatter,
  blocos de código, tabelas e linhas com URL. Palavras de uma lista curta escritas
  sem acento (`nao`, `voce`, `codigo`, `sessao`, `funcao`, `especificacao`,
  `numero`, `ja`, `tambem`, `entao`), como palavra inteira, fora de crases e de
  blocos de código.

Os avisos aparecem no log e, com `GITHUB_ACTIONS`, como anotações
`::warning file=…,line=…::`, que o GitHub mostra no diff do PR. Os erros, como
`::error …::`.

O `.claude/CLAUDE.md` ganha, em "Convenções", a regra: operação nova do Atlassian
MCP entra em `scripts/operacoes-atlassian.txt` depois de confirmada pelo
`discover`.

A `verificacao` do `.claude/fluxo.yml` ganha `skills`, `referencias` e `operacoes`;
o `estilo` fica de fora, porque só avisa e não tem o que reprovar.

## Pontos de partida

- `README.md:39`: a tabela de comandos.
- `.claude/CLAUDE.md:45`: a lista de skills (`- \`iniciar\` grava …`).
- `.claude/CLAUDE.md:213`: a regra das operações do Atlassian MCP.
- `plugins/fluxo/skills/jira/SKILL.md:42`: exemplos de operações citadas.
- `plugins/fluxo/skills/implementar/SKILL.md:54`: exemplo de
  `${CLAUDE_PLUGIN_ROOT}/…`.
- `plugins/fluxo/skills/revisar/SKILL.md:77`: exemplo de caminho com `../`.

## Fora de escopo

- Corrigir as 16 linhas de prosa longa que existem: o check só avisa.
- Conferir se a operação existe no Atlassian MCP: isso exige chamar o servidor.

## Critérios de aceite

- [x] No repositório atual, `skills`, `referencias` e `operacoes` saem com 0, e
      `estilo` sai com 0 e imprime os avisos.
      (`Skills`, `Referencias` e `Operacoes.test_repositorio_atual_passa`,
      `Estilo.test_repositorio_atual_sai_com_zero_e_imprime_avisos`)
- [x] Uma pasta `plugins/fluxo/skills/nova/SKILL.md` sem linha no `README.md` faz
      `skills` sair com 1, citando o arquivo que falta (teste).
      (`Skills.test_skill_sem_linha_no_readme_falha_citando_o_arquivo`)
- [x] `` `modelos/inexistente.md` `` num `SKILL.md` faz `referencias` sair com 1;
      `` `<specs.dir>/<tema>/` `` e `` `api/conta.py` `` não (teste).
      (`Referencias.test_modelo_inexistente_falha_com_arquivo_e_linha`,
      `test_placeholder_e_caminho_do_projeto_consumidor_nao_falham`)
- [x] `` `getJiraIssueFake` `` num `SKILL.md` faz `operacoes` sair com 1;
      `` `getJiraIssue` `` não (teste).
      (`Operacoes.test_operacao_inventada_falha_com_arquivo_e_linha`,
      `test_operacao_conhecida_passa`)
- [x] Uma linha de prosa com 90 colunas e uma com `nao` geram aviso, e o código de
      saída é 0 (teste).
      (`Estilo.test_linha_de_90_colunas_gera_aviso_e_sai_com_zero`,
      `Estilo.test_nao_sem_acento_gera_aviso_e_sai_com_zero`)
- [x] No GitHub Actions, avisos e erros saem como anotações com arquivo e linha.
      (`Anotacoes.test_erro_sai_como_anotacao_com_arquivo_e_linha`,
      `Anotacoes.test_aviso_sai_como_warning`)
- [x] O `.claude/CLAUDE.md` cita o `scripts/operacoes-atlassian.txt` em
      "Convenções", e o `README.md` descreve os checks.
      (conferido no texto pelo implementador; sem teste automático)
