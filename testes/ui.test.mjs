// Testes do validador de pastas de UI do fluxo.
//
// Rode da raiz do repositório: `node --test testes/*.test.mjs`.

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, beforeEach, test } from "node:test";
import { fileURLToPath } from "node:url";

import { checarUi } from "../plugins/fluxo/skills/ui/ui.mjs";

const SKILL = join(dirname(fileURLToPath(import.meta.url)), "..", "plugins", "fluxo", "skills", "ui");
const SCRIPT = join(SKILL, "ui.mjs");
const MODELOS = join(SKILL, "modelos");
const BASE = join(SKILL, "base");

let raiz;
let pasta;

beforeEach(() => {
  raiz = mkdtempSync(join(tmpdir(), "ui-"));
  pasta = join(raiz, "docs", "ui");
});

afterEach(() => {
  rmSync(raiz, { recursive: true, force: true });
});

const INDICE = [
  "# Produto: padrão de UI",
  "",
  "Índice da pasta.",
  "",
  "## Guidelines",
  "",
  "| Arquivo | Quando ler |",
  "|---|---|",
  "| [guidelines/content.md](guidelines/content.md) | Texto da tela |",
  "",
  "## Patterns",
  "",
  "| Arquivo | Quando ler |",
  "|---|---|",
  "| [patterns/list-screen.md](patterns/list-screen.md) | Tela de lista |",
  "",
  "## Components",
  "",
  "| Arquivo | Quando ler |",
  "|---|---|",
  "| [components/Field.md](components/Field.md) | Campo de formulário |",
  "",
].join("\n");

const GUIDELINE = [
  "---",
  "descricao: Texto que diz o efeito da ação.",
  "paths:",
  '  - "**/telas/**"',
  "---",
  "",
  "# Conteúdo",
  "",
  "## Regras",
  "",
  "- O botão diz o que acontece.",
  "",
].join("\n");

const PATTERN = [
  "---",
  "descricao: Tela que lista registros.",
  "usa: [components/Field]",
  "---",
  "",
  "# Tela de lista",
  "",
  "## Problema",
  "x",
  "## Layout",
  "x",
  "## Comportamento",
  "x",
  "## Componentes",
  "x",
  "## Referência",
  "x",
  "",
].join("\n");

const COMPONENT = [
  "---",
  "descricao: Campo de formulário com rótulo.",
  "codigo: src/Field.tsx",
  "---",
  "",
  "# Field",
  "",
  ...["Quando usar", "Quando não usar", "Variantes", "Estados", "Acessibilidade", "Texto", "Exemplo"].flatMap((s) => [`## ${s}`, "x", ""]),
].join("\n");

// Grava a pasta de UI e o código que o component cita. `mudancas` troca ou, com
// `null`, tira um arquivo da pasta (o caminho é relativo a ela).
function montar(mudancas = {}) {
  const arquivos = {
    "README.md": INDICE,
    "guidelines/content.md": GUIDELINE,
    "patterns/list-screen.md": PATTERN,
    "components/Field.md": COMPONENT,
    ...mudancas,
  };
  mkdirSync(join(raiz, "src"), { recursive: true });
  writeFileSync(join(raiz, "src", "Field.tsx"), "export const Field = 1;\n");
  for (const [caminho, texto] of Object.entries(arquivos)) {
    if (texto === null) continue;
    mkdirSync(dirname(join(pasta, caminho)), { recursive: true });
    writeFileSync(join(pasta, caminho), texto);
  }
  return pasta;
}

function checar(mudancas) {
  return checarUi(montar(mudancas), { raiz });
}

function cli(...args) {
  return spawnSync("node", [SCRIPT, ...args], { encoding: "utf8" });
}

function cliCheck(mudancas) {
  return cli("--check", montar(mudancas), "--raiz", raiz);
}

test("pasta montada com os modelos preenchidos sai 0", () => {
  const r = checar();
  assert.deepEqual(r.erros, []);
  assert.deepEqual(r.avisos, []);
  assert.deepEqual(r.docs.map((d) => [d.caminho, d.tipo]), [
    ["components/Field", "component"],
    ["guidelines/content", "guideline"],
    ["patterns/list-screen", "pattern"],
  ]);
  assert.equal(r.docs.find((d) => d.tipo === "component").fm.codigo, "src/Field.tsx");

  const p = cliCheck();
  assert.equal(p.status, 0, p.stdout);
  assert.match(p.stdout, /^UI .*docs\/ui: ok$/m);
  assert.match(p.stdout, /^guidelines: 1$/m);
  assert.match(p.stdout, /^patterns: 1$/m);
  assert.match(p.stdout, /^components: 1$/m);
  assert.doesNotMatch(p.stdout, /ERROS|AVISOS/);
});

test("os modelos do plugin, com os <…> preenchidos, passam sem erro nem aviso", () => {
  const preencher = (arquivo) => readFileSync(join(MODELOS, arquivo), "utf8").replace(/<[^>]*>/g, "x");
  montar({
    "README.md": preencher("README.md"),
    "guidelines/content.md": null,
    "patterns/list-screen.md": null,
    "components/Field.md": null,
    "guidelines/x.md": preencher("guideline.md"),
    "patterns/x.md": preencher("pattern.md"),
    "components/x.md": preencher("component.md"),
  });
  writeFileSync(join(raiz, "x"), "");
  const r = checarUi(pasta, { raiz });
  assert.deepEqual(r.erros, []);
  assert.deepEqual(r.avisos, []);
  assert.equal(r.docs.length, 3);
});

test("a base do plugin passa sem erro nem aviso", () => {
  const r = checarUi(BASE, { raiz: "." });
  assert.deepEqual(r.erros, []);
  assert.deepEqual(r.avisos, []);
  assert.deepEqual(r.docs.map((d) => d.caminho), [
    "guidelines/accessibility",
    "guidelines/content",
    "guidelines/interaction",
    "patterns/empty-state",
    "patterns/form",
    "patterns/list-screen",
  ]);

  const p = cli("--check", BASE);
  assert.equal(p.status, 0, p.stdout);
  assert.doesNotMatch(p.stdout, /ERROS|AVISOS/);
});

test("os modelos têm o frontmatter e as seções da convenção", () => {
  const modelo = (arquivo) => readFileSync(join(MODELOS, arquivo), "utf8");
  const secoes = (texto) => [...texto.replace(/```[\s\S]*?```/g, "").matchAll(/^## (.+)$/gm)].map((m) => m[1]);
  const chaves = (texto) => [...texto.match(/^---\n([\s\S]*?)\n---/)[1].matchAll(/^([a-z]+):/gm)].map((m) => m[1]);

  assert.equal(modelo("README.md").match(/^---/), null);
  assert.deepEqual(secoes(modelo("README.md")), ["Guidelines", "Patterns", "Components"]);
  assert.match(modelo("README.md"), /\| Arquivo \| Quando ler \|/);

  assert.deepEqual(chaves(modelo("guideline.md")), ["descricao", "paths"]);
  assert.deepEqual(secoes(modelo("guideline.md")), ["Regras"]);

  assert.deepEqual(chaves(modelo("pattern.md")), ["descricao", "usa"]);
  assert.deepEqual(secoes(modelo("pattern.md")), ["Problema", "Layout", "Comportamento", "Componentes", "Referência"]);

  assert.deepEqual(chaves(modelo("component.md")), ["descricao", "codigo"]);
  assert.deepEqual(secoes(modelo("component.md")), [
    "Quando usar",
    "Quando não usar",
    "Variantes",
    "Estados",
    "Acessibilidade",
    "Texto",
    "Exemplo",
  ]);
});

// Cada caso muda a pasta válida num ponto e espera uma linha de erro, saída 1.
const ERROS = {
  "sem README": [{ "README.md": null }, /falta o README\.md/],
  "doc sem frontmatter": [{ "components/Field.md": "# Field\n" }, /Field\.md: sem frontmatter/],
  "frontmatter com chave repetida": [
    { "components/Field.md": COMPONENT.replace("descricao:", "descricao: outra\ndescricao:") },
    /Field\.md: `descricao` repetida/,
  ],
  "doc sem descricao": [
    { "components/Field.md": COMPONENT.replace(/descricao:.*\n/, "") },
    /Field\.md: falta a `descricao`/,
  ],
  "guideline sem paths": [
    { "guidelines/content.md": GUIDELINE.replace(/paths:\n.*\n/, "") },
    /content\.md: guideline sem `paths:`/,
  ],
  "guideline com paths vazio": [
    { "guidelines/content.md": GUIDELINE.replace(/paths:\n.*\n/, "paths: []\n") },
    /content\.md: guideline sem `paths:`/,
  ],
  "component sem codigo": [
    { "components/Field.md": COMPONENT.replace(/codigo:.*\n/, "") },
    /Field\.md: component sem `codigo:`/,
  ],
  "component com codigo que não existe": [
    { "components/Field.md": COMPONENT.replace("src/Field.tsx", "src/Nada.tsx") },
    /`codigo:` "src\/Nada\.tsx" não existe/,
  ],
  "component com um dos codigos que não existe": [
    { "components/Field.md": COMPONENT.replace("codigo: src/Field.tsx", "codigo: [src/Field.tsx, src/Nada.tsx]") },
    /`codigo:` "src\/Nada\.tsx" não existe/,
  ],
  "usa para doc que não existe": [
    { "patterns/list-screen.md": PATTERN.replace("[components/Field]", "[components/Nada]") },
    /`usa:` "components\/Nada" não é o caminho/,
  ],
  "usa com .md": [
    { "patterns/list-screen.md": PATTERN.replace("[components/Field]", "[components/Field.md]") },
    /`usa:` "components\/Field\.md" não é o caminho/,
  ],
  "doc fora do índice": [{ "patterns/form.md": PATTERN }, /patterns\/form\.md: o README não cita este doc/],
  "doc citado duas vezes": [
    { "README.md": INDICE.replace("| Tela de lista |", "| Tela de lista, ver [de novo](patterns/list-screen.md) |") },
    /list-screen\.md: o README cita este doc 2 vezes/,
  ],
  "link do índice para arquivo que não existe": [
    { "README.md": `${INDICE}| [components/Campo.md](components/Campo.md) | Campo que sumiu |\n` },
    /README\.md: link para "components\/Campo\.md", que não existe/,
  ],
};

for (const [nome, [mudancas, esperado]] of Object.entries(ERROS)) {
  test(`erro: ${nome}`, () => {
    const r = checar(mudancas);
    assert.equal(r.erros.filter((e) => esperado.test(e)).length, 1, r.erros.join("\n"));

    const p = cliCheck(mudancas);
    assert.equal(p.status, 1, p.stdout);
    assert.match(p.stdout, /^ERROS$/m);
    assert.doesNotMatch(p.stdout, /: ok$/m);
  });
}

test("erro: uma só linha por caso quando o resto está certo", () => {
  for (const [nome, [mudancas]] of Object.entries(ERROS)) {
    rmSync(raiz, { recursive: true, force: true });
    mkdirSync(raiz, { recursive: true });
    const r = checar(mudancas);
    assert.equal(r.erros.length, 1, `${nome}: ${r.erros.join(" | ")}`);
  }
});

test("erro: pasta que não existe", () => {
  const p = cli("--check", join(raiz, "nada"));
  assert.equal(p.status, 1);
  assert.match(p.stdout, /a pasta não existe/);
});

// Cada caso muda a pasta válida num ponto e espera um aviso, saída 0.
const AVISOS = {
  "chave desconhecida": [
    { "components/Field.md": COMPONENT.replace("descricao:", "autor: x\ndescricao:") },
    /Field\.md: chave `autor` fora das de component/,
  ],
  "seção do modelo faltando": [
    { "components/Field.md": COMPONENT.replace("## Texto\nx\n\n", "") },
    /Field\.md: falta a seção "## Texto"/,
  ],
  "seção fora de ordem": [
    { "patterns/list-screen.md": PATTERN.replace("## Layout\nx\n## Comportamento\nx\n", "## Comportamento\nx\n## Layout\nx\n") },
    /list-screen\.md: seções fora da ordem do modelo/,
  ],
  "seção faltando no índice": [
    { "README.md": INDICE.replace("## Guidelines", "## Regras") },
    /README\.md: falta a seção "## Guidelines"/,
  ],
  "guideline com 41 linhas de corpo": [
    { "guidelines/content.md": GUIDELINE + Array.from({ length: 41 - 3 }, (_, i) => `- Regra ${i}.`).join("\n") + "\n" },
    /content\.md: guideline com 41 linhas de corpo \(limite 40\)/,
  ],
  "pattern em snake_case": [
    {
      "patterns/list-screen.md": null,
      "patterns/list_screen.md": PATTERN,
      "README.md": INDICE.replace("list-screen", "list_screen").replace("list-screen", "list_screen"),
    },
    /list_screen\.md: nome de pattern fora do kebab-case/,
  ],
  "guideline em CamelCase": [
    {
      "guidelines/content.md": null,
      "guidelines/Content.md": GUIDELINE,
      "README.md": INDICE.replace("guidelines/content.md", "guidelines/Content.md").replace("guidelines/content.md", "guidelines/Content.md"),
    },
    /Content\.md: nome de guideline fora do kebab-case/,
  ],
  ".md solto na pasta": [{ "notas.md": "# Notas\n" }, /notas\.md: \.md fora de guidelines\/, patterns\/ e components\//],
  "subpasta desconhecida": [{ "assets/x.md": "# x\n" }, /assets\/: subpasta desconhecida/],
  "subpasta dentro de uma das três": [{ "patterns/forms/x.md": "# x\n" }, /patterns\/forms\/: subpasta desconhecida/],
};

for (const [nome, [mudancas, esperado]] of Object.entries(AVISOS)) {
  test(`aviso: ${nome}`, () => {
    const r = checar(mudancas);
    assert.deepEqual(r.erros, []);
    assert.equal(r.avisos.filter((a) => esperado.test(a)).length, 1, r.avisos.join("\n"));

    const p = cliCheck(mudancas);
    assert.equal(p.status, 0, p.stdout);
    assert.match(p.stdout, /^AVISOS$/m);
    assert.match(p.stdout, /^UI .*: ok$/m);
  });
}

test("guideline com 40 linhas de corpo não avisa", () => {
  const r = checar({ "guidelines/content.md": GUIDELINE + Array.from({ length: 40 - 3 }, (_, i) => `- Regra ${i}.`).join("\n") + "\n" });
  assert.deepEqual(r.erros, []);
  assert.deepEqual(r.avisos, []);
});

test("component não precisa de nome em kebab-case", () => {
  const r = checar({ "components/Field.md": COMPONENT });
  assert.deepEqual(r.avisos, []);
});

test("sem argumentos, mostra o uso e sai 2", () => {
  const p = cli();
  assert.equal(p.status, 2);
  assert.match(p.stdout, /^uso: node ui\.mjs --check <pasta>/);
  assert.equal(cli("--check").status, 2);
  assert.equal(cli("--check", pasta, "--raiz").status, 2);
});
