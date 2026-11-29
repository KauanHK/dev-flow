#!/usr/bin/env node
// Valida um grupo de specs do fluxo e imprime as ondas de execução.
//
//   node specs.mjs --check <pasta do grupo> [--pular id1,id2] [--raiz <specs.dir>]
//
// A pasta tem `00-VISAO-GERAL.md` e um `NN-<slug>.md` por spec, com o frontmatter
// dos modelos de `modelos/`. Sem `--raiz`, as specs de outros grupos (citadas no
// `depende_de`) são procuradas nas pastas irmãs da pasta do grupo.
//
// `--pular` tira das ondas as specs já entregues ou com PR aberto: elas contam
// como dependência satisfeita.
//
// Sai com 1 se houver erro, e não imprime ondas nesse caso. Só usa a biblioteca
// padrão do Node.

import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { argv, exit, stdout } from "node:process";

const TIPOS = new Set(["feat", "fix", "refactor", "perf", "docs", "test", "chore", "build", "ci"]);
const STATUS = new Set(["rascunho", "aprovada", "cancelada"]);
const ESCALA = new Set([1, 2, 4, 6, 8]);
const ARQUIVO_SPEC = /^(\d{2})-[a-z0-9]+(?:-[a-z0-9]+)*\.md$/;
const CHAVE_JIRA = /^[A-Z][A-Z0-9]+-\d+$/;

// Frontmatter YAML simples: `chave: valor`, listas inline `[a, b]` ou em bloco.
export function lerFrontmatter(texto) {
  const achado = texto.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?/);
  if (!achado) return null;
  const dados = {};
  let lista = null;
  for (const bruta of achado[1].split(/\r?\n/)) {
    const linha = bruta.replace(/(^|\s)#.*$/, "").trimEnd();
    if (!linha.trim()) continue;
    const item = linha.match(/^\s+-\s*(.*)$/);
    if (item && lista) {
      dados[lista].push(limpar(item[1]));
      continue;
    }
    lista = null;
    const par = linha.match(/^([A-Za-z_][\w-]*):\s*(.*)$/);
    if (!par) continue;
    const [, chave, valor] = par;
    if (valor.startsWith("[")) {
      dados[chave] = valor.replace(/^\[|\]$/g, "").split(",").map(limpar).filter(Boolean);
    } else if (valor === "") {
      lista = chave;
      dados[chave] = [];
    } else {
      dados[chave] = limpar(valor);
    }
  }
  // Chave vazia sem itens embaixo é valor vazio, não lista.
  for (const [chave, valor] of Object.entries(dados)) {
    if (Array.isArray(valor) && !valor.length && !["depende_de", "toca"].includes(chave)) {
      dados[chave] = "";
    }
  }
  return dados;
}

function limpar(valor) {
  return valor.trim().replace(/^(['"])(.*)\1$/, "$2");
}

function comoLista(valor) {
  if (Array.isArray(valor)) return valor;
  return valor ? [valor] : [];
}

function pastasDeSpecs(raiz) {
  let nomes;
  try {
    nomes = readdirSync(raiz);
  } catch {
    return [];
  }
  return nomes
    .map((nome) => join(raiz, nome))
    .filter((caminho) => {
      try {
        return statSync(join(caminho, "00-VISAO-GERAL.md")).isFile();
      } catch {
        return false;
      }
    });
}

function lerGrupo(pasta, erros) {
  const visao = join(pasta, "00-VISAO-GERAL.md");
  let textoVisao;
  try {
    textoVisao = readFileSync(visao, "utf8");
  } catch {
    erros.push(`${pasta}: falta o 00-VISAO-GERAL.md`);
    return null;
  }
  const meta = lerFrontmatter(textoVisao) || {};
  const sigla = meta.sigla || "";
  if (!sigla) erros.push(`${visao}: falta a sigla no frontmatter`);
  if (meta.jira && !CHAVE_JIRA.test(meta.jira)) {
    erros.push(`${visao}: jira "${meta.jira}" não é uma chave do Jira`);
  }
  const specs = [];
  for (const nome of readdirSync(pasta).sort()) {
    if (nome === "00-VISAO-GERAL.md" || !/^\d{2}-.*\.md$/.test(nome)) continue;
    const caminho = join(pasta, nome);
    const achado = nome.match(ARQUIVO_SPEC);
    if (!achado) {
      erros.push(`${caminho}: nome fora do padrão NN-<slug>.md (kebab-case, sem acento)`);
      continue;
    }
    const fm = lerFrontmatter(readFileSync(caminho, "utf8"));
    if (!fm) {
      erros.push(`${caminho}: sem frontmatter YAML`);
      continue;
    }
    specs.push({ caminho, nome, nn: achado[1], fm, sigla });
  }
  return { pasta, visao, textoVisao, sigla, specs };
}

function validarSpec(spec, erros, avisos) {
  const { caminho, fm, nn, sigla } = spec;
  for (const chave of ["id", "tipo", "depende_de", "estimativa_h", "status", "jira"]) {
    if (!(chave in fm)) erros.push(`${caminho}: falta \`${chave}\` no frontmatter`);
  }
  if (sigla && fm.id && fm.id !== `${sigla}-${nn}`) {
    erros.push(`${caminho}: id "${fm.id}" devia ser "${sigla}-${nn}"`);
  }
  if (fm.tipo && !TIPOS.has(fm.tipo)) {
    erros.push(`${caminho}: tipo "${fm.tipo}" não é um de ${[...TIPOS].join(", ")}`);
  }
  if (fm.status && !STATUS.has(fm.status)) {
    erros.push(`${caminho}: status "${fm.status}" não é rascunho, aprovada nem cancelada`);
  }
  if ("estimativa_h" in fm) {
    const horas = Number(fm.estimativa_h);
    if (!Number.isFinite(horas) || horas <= 0) {
      erros.push(`${caminho}: estimativa_h "${fm.estimativa_h}" não é um número de horas`);
    } else if (!ESCALA.has(horas)) {
      avisos.push(`${caminho}: estimativa_h ${horas} fora da escala 1, 2, 4, 6, 8`);
    }
  }
  if (fm.jira && !CHAVE_JIRA.test(fm.jira)) {
    erros.push(`${caminho}: jira "${fm.jira}" não é uma chave do Jira`);
  }
  spec.id = fm.id;
  spec.status = fm.status;
  spec.depende = comoLista(fm.depende_de);
  spec.toca = comoLista(fm.toca);
}

// Dois caminhos se sobrepõem se um é o outro ou está dentro do outro. Um glob vale
// pela parte antes do primeiro curinga.
function base(caminho) {
  return caminho.split(/[*?[{]/)[0].replace(/\/+$/, "");
}

function sobrepoe(a, b) {
  const [x, y] = [base(a), base(b)];
  if (!x || !y) return true;
  return x === y || x.startsWith(`${y}/`) || y.startsWith(`${x}/`);
}

function arquivosEmComum(a, b) {
  return a.toca.filter((x) => b.toca.some((y) => sobrepoe(x, y)));
}

// Ondas da tabela "### Ondas" da visão geral: NN -> onda.
function ondasDaVisao(texto) {
  const secao = texto.split(/^###\s+Ondas\s*$/m)[1];
  if (!secao) return null;
  const mapa = new Map();
  for (const linha of secao.split(/^#{2,3}\s/m)[0].split("\n")) {
    const celulas = linha.split("|").map((c) => c.trim());
    if (celulas.length < 4 || !/^\d+$/.test(celulas[1])) continue;
    for (const nn of celulas[2].match(/\b\d{2}\b/g) || []) mapa.set(nn, Number(celulas[1]));
  }
  return mapa.size ? mapa : null;
}

export function checar(pastaGrupo, { pular = [], raiz } = {}) {
  const erros = [];
  const avisos = [];
  const pasta = resolve(pastaGrupo);
  const grupo = lerGrupo(pasta, erros);
  if (!grupo) return { erros, avisos };

  // Todas as specs do specs.dir, para resolver o depende_de entre grupos.
  const porId = new Map();
  const outrasPastas = pastasDeSpecs(resolve(raiz || dirname(pasta))).filter((p) => p !== pasta);
  const grupos = [grupo];
  for (const outra of outrasPastas) {
    const lido = lerGrupo(outra, []);
    if (lido) grupos.push(lido);
  }
  for (const g of grupos) {
    for (const spec of g.specs) {
      validarSpec(spec, g === grupo ? erros : [], g === grupo ? avisos : []);
      if (!spec.id) continue;
      if (porId.has(spec.id)) {
        erros.push(`id "${spec.id}" repetido: ${porId.get(spec.id).caminho} e ${spec.caminho}`);
      } else {
        porId.set(spec.id, spec);
      }
    }
  }

  const doGrupo = grupo.specs.filter((s) => s.id);
  const externas = new Map();
  for (const spec of doGrupo) {
    for (const dep of spec.depende) {
      const alvo = porId.get(dep);
      if (dep === spec.id) erros.push(`${spec.caminho}: depende de si mesma`);
      else if (!alvo) erros.push(`${spec.caminho}: depende_de "${dep}" não existe`);
      else if (alvo.status === "cancelada" && spec.status !== "cancelada") {
        erros.push(`${spec.caminho}: depende_de "${dep}", que está cancelada`);
      } else if (!doGrupo.includes(alvo)) externas.set(dep, alvo);
    }
  }

  // Ciclos no grafo inteiro alcançável a partir do grupo.
  const estado = new Map();
  const visitar = (id, caminho) => {
    if (estado.get(id) === "feito") return;
    if (estado.get(id) === "aberto") {
      erros.push(`ciclo no depende_de: ${[...caminho.slice(caminho.indexOf(id)), id].join(" → ")}`);
      return;
    }
    estado.set(id, "aberto");
    for (const dep of porId.get(id)?.depende || []) {
      if (porId.has(dep)) visitar(dep, [...caminho, id]);
    }
    estado.set(id, "feito");
  };
  for (const spec of doGrupo) visitar(spec.id, []);

  for (const id of pular) {
    if (!porId.has(id)) erros.push(`--pular: "${id}" não é uma spec`);
  }
  if (erros.length) return { erros, avisos };

  // Ondas: uma spec entra na onda seguinte à da última dependência dela. Duas specs
  // que tocam os mesmos arquivos (`toca:`) não ficam na mesma onda: a de número
  // maior desce.
  const pulados = new Set(pular);
  const agenda = doGrupo.filter((s) => s.status !== "cancelada" && !pulados.has(s.id));
  const naAgenda = new Set(agenda.map((s) => s.id));
  const onda = new Map();
  const sequencia = [];
  const pendentes = [...agenda];
  while (pendentes.length) {
    const i = pendentes.findIndex((s) => s.depende.every((d) => !naAgenda.has(d) || onda.has(d)));
    const spec = pendentes.splice(i, 1)[0];
    let n = Math.max(0, ...spec.depende.filter((d) => naAgenda.has(d)).map((d) => onda.get(d))) + 1;
    for (;;) {
      const conflito = agenda.find((o) => onda.get(o.id) === n && arquivosEmComum(spec, o).length);
      if (!conflito) break;
      sequencia.push(`${spec.id} depois de ${conflito.id}: ambas tocam ${arquivosEmComum(spec, conflito).join(", ")}`);
      n += 1;
    }
    onda.set(spec.id, n);
  }

  // Rascunho trava a si e às que dependem dela, direta ou indiretamente.
  const travadas = new Map();
  for (const spec of agenda) {
    const motivo = (s) => {
      if (s.status === "rascunho") return s.id;
      for (const d of s.depende) {
        const alvo = porId.get(d);
        if (naAgenda.has(d)) {
          const m = motivo(alvo);
          if (m) return m;
        } else if (!pulados.has(d) && alvo.status === "rascunho") return d;
      }
      return null;
    };
    const m = motivo(spec);
    if (m) travadas.set(spec.id, m);
  }

  const daVisao = ondasDaVisao(grupo.textoVisao);
  if (daVisao && !pular.length) {
    const diferentes = agenda.filter((s) => daVisao.has(s.nn) && daVisao.get(s.nn) !== onda.get(s.id));
    for (const s of diferentes) {
      avisos.push(`a visão geral põe ${s.id} na onda ${daVisao.get(s.nn)}; pelo depende_de e pelo toca, é a ${onda.get(s.id)}`);
    }
  }
  for (const s of agenda) {
    if (!s.toca.length) avisos.push(`${s.caminho}: sem \`toca\`; o paralelismo com ela não foi conferido`);
  }

  const ondas = [];
  for (const spec of agenda) {
    const n = onda.get(spec.id);
    (ondas[n - 1] ||= []).push(spec);
  }
  return {
    erros,
    avisos,
    sigla: grupo.sigla,
    ondas,
    travadas,
    sequencia,
    externas,
    canceladas: doGrupo.filter((s) => s.status === "cancelada"),
    puladas: doGrupo.filter((s) => pulados.has(s.id)),
  };
}

function imprimir(r, escrever) {
  if (r.erros.length) {
    escrever("ERROS\n");
    for (const e of r.erros) escrever(`- ${e}\n`);
  }
  if (r.avisos.length) {
    escrever("AVISOS\n");
    for (const a of r.avisos) escrever(`- ${a}\n`);
  }
  if (r.erros.length) return;
  escrever(`GRUPO ${r.sigla}: ok\n`);
  escrever("ONDAS\n");
  r.ondas.forEach((specs, i) => {
    const itens = specs.map((s) => {
      const marca = r.travadas.has(s.id)
        ? s.status === "rascunho" ? " (rascunho)" : ` (travada por ${r.travadas.get(s.id)})`
        : "";
      return `${s.id}${marca}`;
    });
    escrever(`${i + 1}: ${itens.join(", ")}\n`);
  });
  if (!r.ondas.length) escrever("(nenhuma spec a fazer)\n");
  if (r.sequencia.length) {
    escrever("EM SEQUÊNCIA POR ARQUIVOS EM COMUM\n");
    for (const s of r.sequencia) escrever(`- ${s}\n`);
  }
  if (r.externas.size) {
    escrever("DEPENDÊNCIAS DE OUTROS GRUPOS\n");
    for (const [id, s] of r.externas) escrever(`- ${id} (${s.status}): ${s.caminho}\n`);
  }
  if (r.puladas.length) escrever(`PULADAS: ${r.puladas.map((s) => s.id).join(", ")}\n`);
  if (r.canceladas.length) escrever(`CANCELADAS: ${r.canceladas.map((s) => s.id).join(", ")}\n`);
}

function main(args) {
  const i = args.indexOf("--check");
  const pasta = i >= 0 ? args[i + 1] : undefined;
  if (!pasta) {
    stdout.write("uso: node specs.mjs --check <pasta do grupo> [--pular id1,id2] [--raiz <specs.dir>]\n");
    return 2;
  }
  const valor = (nome) => {
    const j = args.indexOf(nome);
    return j >= 0 ? args[j + 1] : undefined;
  };
  const pular = (valor("--pular") || "").split(",").map((s) => s.trim()).filter(Boolean);
  const r = checar(pasta, { pular, raiz: valor("--raiz") });
  imprimir(r, (t) => stdout.write(t));
  return r.erros.length ? 1 : 0;
}

if (resolve(argv[1] || "") === resolve(new URL(import.meta.url).pathname)) {
  exit(main(argv.slice(2)));
}
