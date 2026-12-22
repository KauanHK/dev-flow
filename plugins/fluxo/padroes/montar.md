# Que regras cobrem um conjunto de arquivos

O `implementar`, o `revisar` e o `auditar` montam aqui a lista de regras de um
conjunto de arquivos: os da **etapa**, os do **diff** ou os da **área**. Cada
subagente lê só as que cobrem os arquivos dele, para não carregar o que não usa.

## Padrões

1. **Perfil:** `padroes` do `.claude/fluxo.yml`. Sem a chave, ou `nenhum`, não há
   camadas do plugin. As camadas são os arquivos de `<perfil>/`, ao lado deste
   arquivo.
2. **Camadas:** as que têm um padrão em `paths:` (no frontmatter) que cobre algum dos
   arquivos. Etapa que escreve teste inclui `testes`.
3. **Para cada camada:** o arquivo do plugin e, se existir,
   `.claude/rules/<camada>.md` do projeto. Se a regra do projeto tiver `substitui:
   true`, fica só ela.
4. **As outras regras** de `.claude/rules/` cujos `paths:` cobrem algum dos arquivos,
   e as que não têm `paths:`.

Onde o padrão do plugin e a regra do projeto divergem, vale a do projeto.

## Docs de UI

Só com `ui:` no `fluxo.yml` e a pasta existente; é uma lista à parte dos padrões:

1. as guidelines de `<ui>/guidelines/` cujos `paths:` cobrem algum dos arquivos;
2. com alguma guideline na lista, os itens do `ui:` da spec (`patterns/…` e
   `components/…`, sem `.md`, relativos a `<ui>`) mais o `usa:` de cada um, só um
   nível: não desça ao `usa:` dos docs trazidos pelo `usa:`;
3. os components de `<ui>/components/` cujo `codigo:` cobre algum dos arquivos.

Conjunto sem arquivo coberto por guideline e sem `codigo:` tocado não tem docs de UI,
mesmo que a spec tenha `ui:`: uma etapa só de backend não carrega a pasta.

Doc de UI é regra do projeto: onde diverge do padrão do plugin, vale ele. A spec vale
mais que ele.
