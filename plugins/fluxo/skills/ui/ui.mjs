#!/usr/bin/env node
// Confere uma pasta de docs de UI contra a convenção do fluxo.
//
//   node ui.mjs --check <pasta> [--raiz <raiz do repositório>]
//
// A pasta tem um `README.md` (o índice) e, no máximo, as subpastas `guidelines/`,
// `patterns/` e `components/`, com um `.md` por doc e o frontmatter dos modelos de
// `modelos/`. Sem `--raiz`, os caminhos do `codigo:` dos components valem a partir
// do diretório atual; rode da raiz do repositório, como o `specs.mjs`.
//
// Erro: pasta sem README; doc sem frontmatter, com um que não dá para ler ou sem
// `descricao`; guideline sem `paths:`; component sem `codigo:` ou com caminho que não
// existe; item de `usa:` que não é um doc da pasta; doc que o README não cita, cita
// duas vezes, ou link do README para um arquivo que não existe.
//
// Aviso: chave de frontmatter fora das do tipo; seção do modelo faltando ou fora de
// ordem; guideline com mais de 40 linhas de corpo; nome de guideline ou pattern fora
// do kebab-case; `.md` ou subpasta fora da convenção.
//
// Sai com 1 se houver erro e com 2 sem argumentos. Só usa a biblioteca padrão do
// Node.

import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, posix, resolve } from "node:path";
import { argv, exit, stdout } from "node:process";

import { ehPrincipal, lerFrontmatter, lerSecoes } from "../specs/specs.mjs";

// Uma subpasta por tipo de doc: o tipo, as chaves de frontmatter que ele aceita e as
// seções `##` do modelo, na ordem.
const PASTAS = {
  guidelines: {
    tipo: "guideline",
    chaves: ["descricao", "paths"],
    secoes: ["Regras"],
  },
  patterns: {
    tipo: "pattern",
    chaves: ["descricao", "usa"],
    secoes: ["Problema", "Layout", "Comportamento", "Componentes", "Referência"],
  },
  components: {
    tipo: "component",
    chaves: ["descricao", "codigo"],
    secoes: [
      "Quando usar",
      "Quando não usar",
      "Variantes",
      "Estados",
      "Acessibilidade",
      "Texto",
      "Exemplo",
    ],
  },
};
const SECOES_README = ["Guidelines", "Patterns", "Components"];
const LIMITE_GUIDELINE = 40;
const KEBAB = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const RE_LINK = /\[[^\]\n]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g;

function comoLista(valor) {
  if (Array.isArray(valor)) return valor;
  return valor ? [valor] : [];
}

function listar(pasta) {
  try {
    return readdirSync(pasta, { withFileTypes: true })
      .filter((e) => !e.name.startsWith("."))
      .sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  } catch {
    return null;
  }
}

// Confere as seções `##` do modelo: as que faltam e a ordem das que há.
function conferirSecoes(texto, esperadas, caminho, avisos) {
  const nomes = lerSecoes(texto).map((s) => s.nome);
  for (const nome of esperadas) {
    if (!nomes.includes(nome)) avisos.push(`${caminho}: falta a seção "## ${nome}"`);
  }
  const vistas = [...new Set(nomes.filter((n) => esperadas.includes(n)))];
  const ordem = esperadas.filter((n) => vistas.includes(n));
  if (vistas.join("|") !== ordem.join("|")) {
    avisos.push(`${caminho}: seções fora da ordem do modelo: ${ordem.join(", ")}`);
  }
}

function validarDoc(doc, ids, raiz, erros, avisos) {
  const { caminho, fm, texto, pasta } = doc;
  const { chaves, secoes } = PASTAS[pasta];
  if (!fm) {
    erros.push(`${caminho}: sem frontmatter YAML`);
  } else {
    if (typeof fm.descricao !== "string" || !fm.descricao.trim()) {
      erros.push(`${caminho}: falta a \`descricao\` no frontmatter`);
    }
    for (const chave of Object.keys(fm)) {
      if (!chaves.includes(chave)) {
        avisos.push(`${caminho}: chave \`${chave}\` fora das de ${doc.tipo} (${chaves.join(", ")})`);
      }
    }
    if (doc.tipo === "guideline" && !comoLista(fm.paths).length) {
      erros.push(`${caminho}: guideline sem \`paths:\` (uma lista de globs, não vazia)`);
    }
    if (doc.tipo === "component") {
      const codigo = comoLista(fm.codigo);
      if (!codigo.length) erros.push(`${caminho}: component sem \`codigo:\``);
      for (const arquivo of codigo) {
        if (!existsSync(resolve(raiz, arquivo))) {
          erros.push(`${caminho}: \`codigo:\` "${arquivo}" não existe a partir da raiz`);
        }
      }
    }
    if (doc.tipo === "pattern") {
      for (const item of comoLista(fm.usa)) {
        if (!ids.has(item)) {
          erros.push(`${caminho}: \`usa:\` "${item}" não é o caminho, sem .md, de um doc desta pasta`);
        }
      }
    }
  }
  conferirSecoes(texto, secoes, caminho, avisos);

  if (doc.tipo === "guideline") {
    const corpo = texto.replace(/^\uFEFF?---\r?\n[\s\S]*?\r?\n---\r?\n?/, "");
    const linhas = corpo.split(/\r?\n/).filter((l) => l.trim()).length;
    if (linhas > LIMITE_GUIDELINE) {
      avisos.push(`${caminho}: guideline com ${linhas} linhas de corpo (limite ${LIMITE_GUIDELINE}): ela entra em toda etapa de UI`);
    }
  }
  if (doc.tipo !== "component" && !KEBAB.test(doc.id.split("/")[1])) {
    avisos.push(`${caminho}: nome de ${doc.tipo} fora do kebab-case`);
  }
}

// Os destinos dos links relativos do README, fora de blocos de código.
function linksDoIndice(texto) {
  const alvos = [];
  let cerca = false;
  for (const linha of texto.split(/\r?\n/)) {
    if (/^\s*(```|~~~)/.test(linha)) cerca = !cerca;
    if (cerca) continue;
    for (const m of linha.matchAll(RE_LINK)) {
      let alvo = m[1];
      if (alvo.startsWith("#") || /^[a-z][a-z0-9+.-]*:/i.test(alvo)) continue;
      alvo = alvo.split(/[#?]/)[0];
      try {
        alvo = decodeURIComponent(alvo);
      } catch {
        // fica como está
      }
      if (alvo) alvos.push(posix.normalize(alvo));
    }
  }
  return alvos;
}

export function checarUi(pasta, { raiz = "." } = {}) {
  const erros = [];
  const avisos = [];
  const docs = [];
  const entradas = listar(pasta);
  if (!entradas) {
    erros.push(`${pasta}: a pasta não existe`);
    return { erros, avisos, docs };
  }

  for (const e of entradas) {
    const caminho = join(pasta, e.name);
    if (e.isDirectory() && Object.hasOwn(PASTAS, e.name)) {
      for (const f of listar(caminho) || []) {
        if (f.isDirectory()) {
          avisos.push(`${join(caminho, f.name)}/: subpasta desconhecida, os docs ficam direto em ${e.name}/`);
        } else if (f.name.endsWith(".md")) {
          const arquivo = join(caminho, f.name);
          const texto = readFileSync(arquivo, "utf8");
          const problemas = [];
          const fm = lerFrontmatter(texto, problemas);
          for (const p of problemas) {
            if (p.chave === null || PASTAS[e.name].chaves.includes(p.chave)) {
              erros.push(`${arquivo}: ${p.texto}`);
            }
          }
          docs.push({
            id: `${e.name}/${f.name.slice(0, -3)}`,
            arquivo,
            pasta: e.name,
            tipo: PASTAS[e.name].tipo,
            fm,
            texto,
          });
        }
      }
    } else if (e.isDirectory()) {
      avisos.push(`${caminho}/: subpasta desconhecida (a convenção tem guidelines/, patterns/ e components/)`);
    } else if (e.name.endsWith(".md") && e.name !== "README.md") {
      avisos.push(`${caminho}: .md fora de guidelines/, patterns/ e components/`);
    }
  }

  const ids = new Set(docs.map((d) => d.id));
  for (const doc of docs) {
    // Nas mensagens, o arquivo; no resultado, o caminho sem `.md`.
    validarDoc({ ...doc, caminho: doc.arquivo }, ids, raiz, erros, avisos);
  }

  const arquivoIndice = join(pasta, "README.md");
  let indice = null;
  try {
    indice = readFileSync(arquivoIndice, "utf8");
  } catch {
    erros.push(`${pasta}: falta o README.md (o índice da pasta)`);
  }
  if (indice !== null) {
    conferirSecoes(indice, SECOES_README, arquivoIndice, avisos);
    const citacoes = new Map();
    for (const alvo of linksDoIndice(indice)) {
      if (!existsSync(join(pasta, alvo))) {
        erros.push(`${arquivoIndice}: link para "${alvo}", que não existe`);
      } else if (alvo.endsWith(".md")) {
        const id = alvo.slice(0, -3);
        citacoes.set(id, (citacoes.get(id) || 0) + 1);
      }
    }
    for (const doc of docs) {
      const n = citacoes.get(doc.id) || 0;
      if (n === 0) erros.push(`${doc.arquivo}: o README não cita este doc`);
      else if (n > 1) erros.push(`${doc.arquivo}: o README cita este doc ${n} vezes`);
    }
  }

  return {
    erros,
    avisos,
    docs: docs.map((d) => ({ caminho: d.id, tipo: d.tipo, fm: d.fm })),
  };
}

function imprimir(pasta, r, escrever) {
  if (r.erros.length) {
    escrever("ERROS\n");
    for (const e of r.erros) escrever(`- ${e}\n`);
  }
  if (r.avisos.length) {
    escrever("AVISOS\n");
    for (const a of r.avisos) escrever(`- ${a}\n`);
  }
  if (r.erros.length) return;
  escrever(`UI ${pasta}: ok\n`);
  for (const [nome, { tipo }] of Object.entries(PASTAS)) {
    escrever(`${nome}: ${r.docs.filter((d) => d.tipo === tipo).length}\n`);
  }
}

const USO = "uso: node ui.mjs --check <pasta> [--raiz <raiz do repositório>]\n";

function main(args) {
  const valor = (nome) => {
    const j = args.indexOf(nome);
    return j >= 0 ? args[j + 1] ?? "" : undefined;
  };
  const pasta = valor("--check");
  const raiz = valor("--raiz");
  if (!pasta || pasta.startsWith("--") || raiz === "") {
    stdout.write(USO);
    return 2;
  }
  const r = checarUi(pasta, { raiz });
  imprimir(pasta, r, (t) => stdout.write(t));
  return r.erros.length ? 1 : 0;
}

if (ehPrincipal(import.meta.url)) {
  exit(main(argv.slice(2)));
}
