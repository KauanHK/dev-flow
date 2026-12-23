// Testes do validador de specs do fluxo.
//
// Rode da raiz do repositório: `node --test testes/`.

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, beforeEach, test } from "node:test";
import { fileURLToPath } from "node:url";

import { checar, lerFrontmatter } from "../plugins/fluxo/skills/specs/specs.mjs";

const SCRIPT = join(dirname(fileURLToPath(import.meta.url)), "..", "plugins", "fluxo", "skills", "specs", "specs.mjs");

let raiz;

beforeEach(() => {
  raiz = mkdtempSync(join(tmpdir(), "specs-"));
});

afterEach(() => {
  rmSync(raiz, { recursive: true, force: true });
});

function grupo(nome, sigla, specs, visao = "") {
  const pasta = join(raiz, nome);
  mkdirSync(pasta, { recursive: true });
  writeFileSync(join(pasta, "00-VISAO-GERAL.md"), `---\nsigla: ${sigla}\njira:\n---\n\n# Visão geral\n${visao}`);
  for (const [arquivo, fm] of Object.entries(specs)) {
    const campos = {
      id: `${sigla}-${arquivo.slice(0, 2)}`,
      tipo: "feat",
      depende_de: "[]",
      estimativa_h: 4,
      status: "aprovada",
      jira: "",
      toca: "[]",
      ...fm,
    };
    const yaml = Object.entries(campos).map(([k, v]) => `${k}: ${v}`).join("\n");
    writeFileSync(join(pasta, arquivo), `---\n${yaml}\n---\n\n# Spec\n`);
  }
  return pasta;
}

function ondas(r) {
  return r.ondas.map((specs) => specs.map((s) => s.id));
}

test("lê listas inline, em bloco e valores com comentário", () => {
  const fm = lerFrontmatter("---\nid: conta-01   # id\ndepende_de:\n  - conta-02\n  - 'x-01'\ntoca: [api/, web/src/*]\njira:\n---\n");
  assert.deepEqual(fm, { id: "conta-01", depende_de: ["conta-02", "x-01"], toca: ["api/", "web/src/*"], jira: "" });
});

test("lê lista em bloco sem recuo, inline em várias linhas e aspas com vírgula e #", () => {
  const problemas = [];
  const fm = lerFrontmatter(
    "\uFEFF---\ndepende_de:\n- a-01\n- a-02 # nota\ntoca: [api/a.py,  # nota\n  'b, c.py', app/[id]/x.ts,\n]\n" +
      "ui: []\ntitulo: \"a # b\"\ncopo: d'água # nota\ntexto: uma frase\n  que continua\n---\n",
    problemas,
  );
  assert.deepEqual(problemas, []);
  assert.deepEqual(fm, {
    depende_de: ["a-01", "a-02"],
    toca: ["api/a.py", "b, c.py", "app/[id]/x.ts"],
    ui: [],
    titulo: "a # b",
    copo: "d'água",
    texto: "uma frase que continua",
  });
});

test("frontmatter que não dá para ler é erro, e não some das ondas", () => {
  const erros = (fm) => checar(grupo("c", "c", { "01-a.md": {}, "02-b.md": fm })).erros.join("\n");
  assert.match(erros({ depende_de: "[c-01" }), /02-b\.md: `depende_de`: falta o `\]` da lista/);
  assert.match(erros({ depende_de: "\n  c-01" }), /02-b\.md: linha do frontmatter que não entendi: "c-01"/);
  assert.match(erros({ depende_de: "[c-99]\ndepende_de: []" }), /02-b\.md: `depende_de` repetida/);
  assert.match(erros({ toca: "[a] b" }), /sobra "b" depois do `\]`/);
  assert.match(erros({ issues: "[12" }), /`issues`: falta o `\]`/);
  // Numa chave do projeto, qualquer YAML passa.
  assert.equal(erros({ extra: "\n  a:\n    - b: c" }), "");
});

test("depende_de, toca e issues em várias linhas valem para as ondas", () => {
  const r = checar(
    grupo("c", "c", {
      "01-a.md": { toca: "[api/a.py]" },
      "02-b.md": { toca: "[web/b.ts,\n  api/a.py]" },
      "03-c.md": { depende_de: "\n- c-01", toca: "[x]" },
    }),
  );
  assert.deepEqual(ondas(r), [["c-01"], ["c-02", "c-03"]]);
  const repetida = checar(grupo("d", "d", { "01-a.md": { issues: "[12,\n  15]" }, "02-b.md": { issues: "[15]" } }));
  assert.match(repetida.erros.join("\n"), /issues: 15 está em duas specs/);
});

test("id, tipo e status vazios são erro", () => {
  const { erros } = checar(grupo("c", "c", { "01-a.md": { id: "" }, "02-b.md": { status: "", tipo: "" } }));
  for (const chave of ["01-a.md: `id`", "02-b.md: `status`", "02-b.md: `tipo`"]) {
    assert.ok(erros.some((e) => e.includes(`${chave} vazio`)), chave);
  }
});

test("nome de spec com um dígito ou sem hífen é erro", () => {
  const pasta = grupo("c", "c", { "01-a.md": {}, "4-y.md": {}, "05_z.md": {} });
  writeFileSync(join(pasta, "2026-notas.md"), "# Notas\n");
  const { erros } = checar(pasta);
  assert.equal(erros.length, 2, erros.join("\n"));
  assert.match(erros.join("\n"), /05_z\.md: nome fora do padrão[^]*4-y\.md: nome fora do padrão/);
});

test("toca com curinga no meio do nome, `./` e a raiz conflita com o mesmo arquivo", () => {
  for (const [a, b, conflita] of [
    ["api/rota*.py", "api/rotas.py", true],
    ["./api/rotas.py", "api/rotas.py", true],
    ["./", "web/x.ts", true],
    ["web/src/**", "web/src", true],
    ["web", "web/src/*.ts", true],
    ["api/rota*.py", "api/modelos.py", false],
    ["api/rotas.py", "api/rotas.pyi", false],
    ["api", "api2/x.py", false],
  ]) {
    for (const [x, y] of [[a, b], [b, a]]) {
      const r = checar(grupo("c", "c", { "01-a.md": { toca: `["${x}"]` }, "02-b.md": { toca: `["${y}"]` } }));
      assert.equal(r.ondas.length, conflita ? 2 : 1, `${x} e ${y}`);
    }
  }
});

test("avisa de spec cancelada de que outro grupo depende", () => {
  const pasta = grupo("c", "c", { "01-a.md": { status: "cancelada" }, "02-b.md": { toca: "[b]" } });
  grupo("nota", "nota", { "01-a.md": { depende_de: "\n  - c-01" } });
  assert.ok(checar(pasta).avisos.some((a) => /c-01 está cancelada, e .*nota.01-a\.md depende dela/.test(a)));
});

test("a linha de comando roda atrás de symlink e em pasta com espaço e acento", () => {
  const skills = join(dirname(SCRIPT), "..");
  const copia = join(raiz, "joão da silva");
  for (const nome of ["specs/specs.mjs", "ui/ui.mjs"]) cpSync(join(skills, nome), join(copia, nome));
  const atalho = join(raiz, "atalho");
  symlinkSync(copia, atalho);
  for (const pasta of [copia, atalho]) {
    for (const nome of ["specs/specs.mjs", "ui/ui.mjs"]) {
      assert.throws(
        () => execFileSync("node", [join(pasta, nome), "--check", join(raiz, "nada")], { encoding: "utf8" }),
        (e) => e.status === 1 && /ERROS/.test(e.stdout),
        join(pasta, nome),
      );
    }
  }
});

test("ondas pelo depende_de", () => {
  const pasta = grupo("conta", "conta", {
    "01-a.md": { toca: "[api/a.py]" },
    "02-b.md": { toca: "[api/b.py]" },
    "03-c.md": { depende_de: "[conta-01]", toca: "[api/c.py]" },
    "04-d.md": { depende_de: "[conta-02, conta-03]", toca: "[web/]" },
  });
  const r = checar(pasta);
  assert.deepEqual(r.erros, []);
  assert.deepEqual(ondas(r), [["conta-01", "conta-02"], ["conta-03"], ["conta-04"]]);
});

test("specs que tocam os mesmos arquivos vão em sequência", () => {
  const pasta = grupo("conta", "conta", {
    "01-a.md": { toca: "[api/rotas.py]" },
    "02-b.md": { toca: "[api/]" },
    "03-c.md": { toca: "[web/src/**]" },
  });
  const r = checar(pasta);
  assert.deepEqual(ondas(r), [["conta-01", "conta-03"], ["conta-02"]]);
  assert.match(r.sequencia[0], /conta-02 depois de conta-01/);
});

test("puladas contam como dependência satisfeita", () => {
  const pasta = grupo("conta", "conta", {
    "01-a.md": { toca: "[a]" },
    "02-b.md": { depende_de: "[conta-01]", toca: "[b]" },
  });
  const r = checar(pasta, { pular: ["conta-01"] });
  assert.deepEqual(ondas(r), [["conta-02"]]);
});

test("canceladas saem das ondas", () => {
  const pasta = grupo("conta", "conta", {
    "01-a.md": { status: "cancelada", toca: "[a]" },
    "02-b.md": { toca: "[b]" },
  });
  const r = checar(pasta);
  assert.deepEqual(ondas(r), [["conta-02"]]);
  assert.deepEqual(r.canceladas.map((s) => s.id), ["conta-01"]);
});

test("rascunho trava a si e às que dependem dela", () => {
  const pasta = grupo("conta", "conta", {
    "01-a.md": { status: "rascunho", toca: "[a]" },
    "02-b.md": { depende_de: "[conta-01]", toca: "[b]" },
    "03-c.md": { toca: "[c]" },
  });
  const r = checar(pasta);
  assert.equal(r.travadas.get("conta-01"), "conta-01");
  assert.equal(r.travadas.get("conta-02"), "conta-01");
  assert.equal(r.travadas.has("conta-03"), false);
});

test("dependência de outro grupo é resolvida e listada", () => {
  grupo("nfse", "nfse", { "01-x.md": { toca: "[x]" } });
  const pasta = grupo("conta", "conta", { "01-a.md": { depende_de: "[nfse-01]", toca: "[a]" } });
  const r = checar(pasta);
  assert.deepEqual(r.erros, []);
  assert.deepEqual([...r.externas.keys()], ["nfse-01"]);
});

test("erros de frontmatter, dependência e ciclo", () => {
  const pasta = grupo("conta", "conta", {
    "01-a.md": { id: "conta-1", tipo: "feature", status: "pronta", jira: "pes123" },
    "02-b.md": { depende_de: "[conta-09]" },
    "03-c.md": { depende_de: "[conta-04]" },
    "04-d.md": { depende_de: "[conta-03]" },
    "05-e.md": { status: "cancelada" },
    "06-f.md": { depende_de: "[conta-05]" },
  });
  const erros = checar(pasta).erros.join("\n");
  assert.match(erros, /id "conta-1" devia ser "conta-01"/);
  assert.match(erros, /tipo "feature"/);
  assert.match(erros, /status "pronta"/);
  assert.match(erros, /jira "pes123"/);
  assert.match(erros, /"conta-09" não existe/);
  assert.match(erros, /ciclo no depende_de/);
  assert.match(erros, /"conta-05", que está cancelada/);
});

test("avisa quando a tabela de ondas da visão geral diverge", () => {
  const visao = "\n### Ondas\n\n| Onda | Em paralelo | Condição |\n|---|---|---|\n| 1 | 01 · 02 | nenhuma |\n";
  const pasta = grupo(
    "conta",
    "conta",
    { "01-a.md": { toca: "[a]" }, "02-b.md": { depende_de: "[conta-01]", toca: "[b]" } },
    visao,
  );
  const r = checar(pasta);
  assert.ok(r.avisos.some((a) => /põe conta-02 na onda 1; .* é a 2/.test(a)));
});

test("a tabela de ondas com link, horas, nota e intervalo não gera aviso falso", () => {
  const specs = { "01-a.md": { toca: "[a]" }, "02-b.md": { toca: "[b]" }, "03-c.md": { toca: "[c]" } };
  for (const celula of ["01 (24 h), 02, 03", "[01](01-fase-20.md), 02 e 03", "01 a 03", "01–03", "conta-01, conta-02, conta-03, 24h", "(01, 02) e 03", "01 (com 02), 03", "conta-01 a conta-03", "[01](01-a.md) a [03](03-c.md)", "01-03 (24 h)", "01 — 16 h, 02, 03", "01 (16-24 h), 02, 03", "01 (16 a 24 h), 02, 03", "01 (2026-12-23), 02, 03"]) {
    const visao = `\n### Ondas\n\n| Onda | Specs | Nota |\n|---|---|---|\n| 1 | ${celula} | |\n`;
    const avisos = checar(grupo("conta", "conta", specs, visao)).avisos.filter((a) => a.includes("ondas"));
    assert.deepEqual(avisos, [], celula);
  }
});

test("avisa quando a tabela de ondas não tem uma spec ou cita uma cancelada", () => {
  const visao = "\n### Ondas\n\n| Onda | Em paralelo | Condição |\n|---|---|---|\n| 1 | 01 | — |\n| 2 | 03 | — |\n";
  const pasta = grupo(
    "c",
    "c",
    { "01-a.md": { toca: "[a]" }, "02-b.md": { toca: "[b]" }, "03-c.md": { status: "cancelada" } },
    visao,
  );
  const avisos = checar(pasta).avisos.filter((a) => a.includes("tabela de ondas"));
  assert.equal(avisos.length, 2, avisos.join("\n"));
  assert.match(avisos[0], /não tem a c-02, que é da onda 1/);
  assert.match(avisos[1], /cita a 03, que está cancelada/);
});

test("a linha de comando sai com 1 em erro e imprime as ondas em sucesso", () => {
  const ok = grupo("conta", "conta", { "01-a.md": { toca: "[a]" } });
  const saida = execFileSync("node", [SCRIPT, "--check", ok], { encoding: "utf8" });
  assert.match(saida, /ONDAS\n1: conta-01\n/);

  const ruim = grupo("x", "x", { "01-a.md": { depende_de: "[nada-01]" } });
  assert.throws(() => execFileSync("node", [SCRIPT, "--check", ruim], { encoding: "utf8" }), (e) => {
    assert.equal(e.status, 1);
    assert.match(e.stdout, /ERROS/);
    return true;
  });
});

const CORPO = [
  "# Spec 01 — Algo",
  "",
  "## O problema",
  "x",
  "## Objetivo",
  "x",
  "## Desenho",
  "```md",
  "## Não é seção",
  "```",
  "## Pontos de partida",
  "- `api/a.py:10`: x",
  "## Fora de escopo",
  "- x",
  "## Critérios de aceite",
  "- [ ] responde 422",
  "",
].join("\n");

function comCorpo(pasta, arquivo, corpo) {
  const caminho = join(pasta, arquivo);
  const texto = readFileSync(caminho, "utf8").replace(/\n# Spec\n$/, `\n${corpo}`);
  writeFileSync(caminho, texto);
}

test("corpo no modelo passa no modo estrito", () => {
  const pasta = grupo("conta", "conta", { "01-a.md": { status: "rascunho", toca: "[a]" } });
  comCorpo(pasta, "01-a.md", CORPO);
  const r = checar(pasta, { estrito: true });
  assert.deepEqual(r.erros, []);
  assert.deepEqual(r.avisos, []);
});

test("corpo fora do modelo: erro no estrito em rascunho, aviso no resto", () => {
  const pasta = grupo("conta", "conta", {
    "01-a.md": { status: "rascunho", toca: "[a]" },
    "02-b.md": { toca: "[b]" },
  });
  comCorpo(pasta, "02-b.md", "## Objetivo\nx\n");
  comCorpo(pasta, "01-a.md", "## Desenho\nx\n## Objetivo\nx\n## Fora de escopo\n\n## Critérios de aceite\n- funciona\n");
  const estrito = checar(pasta, { estrito: true }).erros.join("\n");
  assert.match(estrito, /falta a seção "## Pontos de partida"/);
  assert.match(estrito, /seção "## Fora de escopo" vazia/);
  assert.match(estrito, /fora da ordem do modelo/);
  assert.match(estrito, /sem nenhum item/);
  assert.doesNotMatch(estrito, /02-b\.md/);
  const brando = checar(pasta);
  assert.deepEqual(brando.erros, []);
  assert.ok(brando.avisos.some((a) => /Pontos de partida/.test(a)));
});

test("cancelada não tem o corpo conferido", () => {
  const pasta = grupo("conta", "conta", { "01-a.md": { status: "cancelada" } });
  assert.deepEqual(checar(pasta, { estrito: true }).erros, []);
});

test("aprovada com perguntas em aberto é erro mesmo sem estrito", () => {
  const pasta = grupo("conta", "conta", {
    "01-a.md": { toca: "[a]" },
    "02-b.md": { status: "rascunho", toca: "[b]" },
  });
  comCorpo(pasta, "01-a.md", `${CORPO}## Perguntas em aberto\n- Qual?\n`);
  comCorpo(pasta, "02-b.md", `${CORPO}## Perguntas em aberto\n- Qual?\n`);
  const erros = checar(pasta).erros;
  assert.equal(erros.length, 1);
  assert.match(erros[0], /01-a\.md: aprovada com "## Perguntas em aberto"/);
});

// `--ui` é relativa ao diretório de onde se roda, e o `toca` é relativo à raiz do
// repositório: os testes de `ui:` rodam com a pasta temporária como raiz.
function naRaiz(fn) {
  const origem = process.cwd();
  process.chdir(raiz);
  try {
    return fn();
  } finally {
    process.chdir(origem);
  }
}

// Os corpos de `grupo` são um esboço: os avisos de seção faltando não interessam.
// Sem o caminho: o nome aleatório da pasta temporária pode ter "ui" no meio.
const doUi = (avisos) => avisos.filter((a) => a.replaceAll(raiz, "").includes("ui"));

function docUi(...itens) {
  for (const item of itens) {
    const arquivo = join(raiz, "docs", "ui", `${item}.md`);
    mkdirSync(dirname(arquivo), { recursive: true });
    writeFileSync(arquivo, "# Doc\n");
  }
}

test("ui: o doc existe passa, o que não existe é um erro de uma linha", () => {
  const pasta = grupo("conta", "conta", { "01-a.md": { toca: "[a]", ui: "[patterns/list-screen]" } });
  docUi("patterns/list-screen");
  assert.deepEqual(naRaiz(() => checar(pasta, { ui: "docs/ui" })).erros, []);

  rmSync(join(raiz, "docs", "ui", "patterns", "list-screen.md"));
  const { erros } = naRaiz(() => checar(pasta, { ui: "docs/ui" }));
  assert.equal(erros.length, 1);
  assert.match(erros[0], /01-a\.md: ui "patterns\/list-screen" não existe em docs\/ui$/);
});

test("ui: item que não existe mas está no toca da spec passa", () => {
  docUi("patterns/outro");
  const pasta = grupo("conta", "conta", {
    "01-a.md": { toca: "[docs/ui/patterns/novo.md]", ui: "[patterns/novo]" },
    "02-b.md": { toca: "[docs/ui/components/]", ui: "[components/Dialog]" },
    "03-c.md": { toca: "[docs/ui/patterns/outro.md]", ui: "[patterns/novo]" },
  });
  const erros = naRaiz(() => checar(pasta, { ui: "docs/ui" })).erros;
  assert.equal(erros.length, 1);
  assert.match(erros[0], /03-c\.md: ui "patterns\/novo" não existe/);
});

test("ui: guidelines/ é aviso e outra pasta é erro", () => {
  docUi("patterns/list-screen");
  const pasta = grupo("conta", "conta", { "01-a.md": { toca: "[a]", ui: "[patterns/list-screen, guidelines/cores]" } });
  const r = naRaiz(() => checar(pasta, { ui: "docs/ui" }));
  assert.deepEqual(r.erros, []);
  assert.equal(doUi(r.avisos).length, 1);
  assert.match(doUi(r.avisos)[0], /ui "guidelines\/cores": as guidelines entram pelos `paths:`/);

  const ruim = grupo("x", "x", { "01-a.md": { toca: "[a]", ui: "[outra/x]" } });
  const { erros } = naRaiz(() => checar(ruim, { ui: "docs/ui" }));
  assert.equal(erros.length, 1);
  assert.match(erros[0], /ui "outra\/x" não é de patterns\/ nem de components\//);
});

test("ui: com itens e sem --ui dá um aviso por spec, e a cancelada não é conferida", () => {
  const pasta = grupo("conta", "conta", {
    "01-a.md": { toca: "[a]", ui: "[patterns/a, components/B]" },
    "02-b.md": { toca: "[b]", ui: "[]" },
    "03-c.md": { toca: "[c]", ui: "[outra/x, patterns/nao-existe]", status: "cancelada" },
  });
  const semUi = checar(pasta);
  assert.deepEqual(semUi.erros, []);
  const avisos = semUi.avisos.filter((a) => a.includes("`ui` não conferido: falta `--ui`"));
  assert.equal(avisos.length, 1);
  assert.match(avisos[0], /01-a\.md/);

  const comUi = naRaiz(() => checar(pasta, { ui: "docs/ui" }));
  assert.equal(comUi.erros.length, 2);
  assert.ok(comUi.erros.every((e) => e.includes("01-a.md")));
  assert.ok(comUi.avisos.every((a) => !a.includes("falta `--ui`")));
});

test("ui: sem a chave na spec e sem --ui, a saída é a de hoje", () => {
  const pasta = grupo("conta", "conta", { "01-a.md": { toca: "[a]" } });
  const r = checar(pasta);
  assert.deepEqual(r.erros, []);
  assert.deepEqual(doUi(r.avisos), []);
  assert.deepEqual(naRaiz(() => checar(pasta, { ui: "docs/ui" })).avisos, r.avisos);
});

test("ui: lista vazia continua lista no frontmatter", () => {
  assert.deepEqual(lerFrontmatter("---\nui: []\n---\n"), { ui: [] });
});

test("ui: a linha de comando aceita --ui, relativa ao diretório de onde roda", () => {
  docUi("patterns/list-screen");
  const pasta = grupo("conta", "conta", {
    "01-a.md": { toca: "[a]", ui: "[patterns/list-screen]" },
    "02-b.md": { toca: "[b]", ui: "[components/Dialog]" },
  });
  const rodar = (...extra) => execFileSync("node", [SCRIPT, "--check", pasta, ...extra], { encoding: "utf8", cwd: raiz });
  assert.throws(() => rodar("--ui", "docs/ui"), (e) => {
    assert.equal(e.status, 1);
    assert.match(e.stdout, /02-b\.md: ui "components\/Dialog" não existe em docs\/ui/);
    return true;
  });
  docUi("components/Dialog");
  assert.match(rodar("--ui", "docs/ui"), /ONDAS\n1: conta-01, conta-02\n/);
  assert.match(rodar(), /01-a\.md: `ui` não conferido: falta `--ui`\n/);
});

test("issues: lista de números passa, e o que não é inteiro positivo é um erro por item", () => {
  const bom = grupo("conta", "conta", { "01-a.md": { toca: "[a]", issues: "[12, 15]" } });
  assert.deepEqual(checar(bom).erros, []);

  const ruim = grupo("x", "x", { "01-a.md": { toca: "[a]", issues: "[abc, 0, -3, 1.5, 12]" } });
  const { erros } = checar(ruim);
  assert.equal(erros.length, 4);
  for (const [i, item] of ["abc", "0", "-3", "1.5"].entries()) {
    assert.ok(erros[i].endsWith(`01-a.md: issues "${item}" não é um inteiro positivo`), erros[i]);
  }
});

test("issues: número com # dá um erro que manda tirar o #", () => {
  const casos = {
    "[12, #15]": ["#15"],
    "[#12]": ["#12"],
    "[12,#15]": ["#15"],
    '["#12", 15]': ["#12"],
    "[#12, #15]": ["#12", "#15"],
    "#12": ["#12"],
    "12 #15": ["12 #15"],
    "\n  - 12\n  - #15  # login": ["#15"],
  };
  for (const [valor, itens] of Object.entries(casos)) {
    const pasta = grupo("conta", "conta", { "01-a.md": { toca: "[a]", issues: valor } });
    const { erros } = checar(pasta);
    assert.equal(erros.length, itens.length, `${valor}: ${erros.join("; ")}`);
    itens.forEach((item, i) => {
      assert.ok(erros[i].endsWith(`01-a.md: issues "${item}": tire o \`#\`, vai só o número`), erros[i]);
    });
  }
});

test("issues: # no comentário não é erro", () => {
  for (const valor of [
    "[12]  # fecha a #15",
    "[]  # ex.: #12",
    "12  # fecha a #15",
    "  # sem o #\n  # 12 é a do login\n  - 12  # e a #15\n\n  - 15",
  ]) {
    const pasta = grupo("conta", "conta", { "01-a.md": { toca: "[a]", issues: valor } });
    assert.deepEqual(checar(pasta).erros, [], valor);
  }
});

test("issues: o mesmo número em duas specs do grupo é erro, menos com uma cancelada", () => {
  grupo("outro", "outro", { "01-x.md": { toca: "[x]", issues: "[12]" } });
  const pasta = grupo("conta", "conta", {
    "01-a.md": { toca: "[a]", issues: "[12, 12]" },
    "02-b.md": { toca: "[b]", issues: "[12, 15]" },
  });
  const { erros } = checar(pasta);
  assert.equal(erros.length, 1);
  assert.match(erros[0], /^issues: 12 está em duas specs: .*01-a\.md e .*02-b\.md$/);

  const cancelada = grupo("x", "x", {
    "01-a.md": { toca: "[a]", issues: "[12, #abc]", status: "cancelada" },
    "02-b.md": { toca: "[b]", issues: "[12]" },
  });
  assert.deepEqual(checar(cancelada).erros, []);
});

test("issues: sem a chave e com [] a saída é a mesma", () => {
  const rodar = (campos) => {
    const pasta = grupo("conta", "conta", { "01-a.md": { toca: "[a]", ...campos } });
    return execFileSync("node", [SCRIPT, "--check", pasta], { encoding: "utf8" });
  };
  const semChave = rodar({});
  assert.match(semChave, /ONDAS\n1: conta-01\n/);
  assert.equal(rodar({ issues: "[]" }), semChave);
});

test("issues: lista vazia continua lista no frontmatter", () => {
  assert.deepEqual(lerFrontmatter("---\nissues: []\n---\n"), { issues: [] });
});

test("issues: a linha do modelo de spec passa no check", () => {
  const modelo = readFileSync(join(dirname(SCRIPT), "modelos", "spec.md"), "utf8");
  const valor = modelo.match(/^issues: (.*)$/m)[1];
  const pasta = grupo("conta", "conta", { "01-a.md": { toca: "[a]", issues: valor } });
  assert.deepEqual(checar(pasta).erros, []);
});

test("--self-check passa", () => {
  const saida = execFileSync("node", [SCRIPT, "--self-check"], { encoding: "utf8" });
  assert.match(saida, /self-check: ok/);
});
