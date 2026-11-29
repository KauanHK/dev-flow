// Testes do validador de specs do fluxo.
//
// Rode da raiz do repositório: `node --test testes/`.

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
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

test("--self-check passa", () => {
  const saida = execFileSync("node", [SCRIPT, "--self-check"], { encoding: "utf8" });
  assert.match(saida, /self-check: ok/);
});
