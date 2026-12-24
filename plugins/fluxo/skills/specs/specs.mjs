#!/usr/bin/env node
// Valida um grupo de specs do fluxo e imprime as ondas de execução.
//
//   node specs.mjs --check <pasta do grupo> [--pular id1,id2] [--raiz <specs.dir>] [--estrito] [--ui <pasta>]
//   node specs.mjs --self-check
//
// A pasta tem `00-VISAO-GERAL.md` e um `NN-<slug>.md` por spec, com o frontmatter
// dos modelos de `modelos/`. Sem `--raiz`, as specs de outros grupos (citadas no
// `depende_de`) são procuradas nas pastas irmãs da pasta do grupo.
//
// `--pular` tira das ondas as specs já entregues ou com PR aberto: elas contam
// como dependência satisfeita.
//
// O corpo de cada spec não cancelada é conferido contra `modelos/spec.md`: seções
// obrigatórias, cheias, sem repetir e na ordem do modelo, critérios de aceite em
// checklist. Com `--estrito` (a skill `specs`, ao escrever), é erro nas specs em
// rascunho, as que estão sendo escritas ou editadas; no resto, e sem a opção, é
// aviso, porque há specs escritas antes do modelo atual. Spec aprovada com
// "Perguntas em aberto" é erro sempre.
//
// `--ui <pasta>` (relativa à raiz do repositório, ou seja, ao diretório de onde se
// roda) é a pasta de docs de UI do projeto. Com ela, cada item do `ui:` de uma spec
// não cancelada (`patterns/list-screen`, `components/Dialog`) tem de existir como
// `<pasta>/<item>.md`, ou estar no `toca` da spec, que o cria. Sem ela, a spec com
// `ui:` ganha um aviso. O `ui:` só aceita `patterns/` e `components/`.
//
// O `issues:` de uma spec não cancelada (as Issues que o PR dela fecha) leva inteiros
// positivos, sem `#`, e cada número fica numa spec só do grupo. Se a Issue existe não
// é conferido: não há rede.
//
// O que o leitor de frontmatter não entende numa chave do modelo (linha solta, lista
// sem `]`, chave repetida) é erro: ignorado, a dependência ou o arquivo sumiria das
// ondas.
//
// `--self-check` roda os casos embutidos num diretório temporário.
//
// Sai com 1 se houver erro, e não imprime ondas nesse caso. Só usa a biblioteca
// padrão do Node.

import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, posix, relative, resolve, sep } from "node:path";
import { argv, exit, stdout } from "node:process";
import { fileURLToPath } from "node:url";

const TIPOS = new Set(["feat", "fix", "refactor", "perf", "docs", "test", "chore", "build", "ci"]);
const STATUS = new Set(["rascunho", "aprovada", "cancelada"]);
const ESCALA = new Set([1, 2, 4, 6, 8]);
const ARQUIVO_SPEC = /^(\d{2})-[a-z0-9]+(?:-[a-z0-9]+)*\.md$/;
const CHAVE_JIRA = /^[A-Z][A-Z0-9]+-\d+$/;
// Seções `##` do modelo, na ordem, e se são obrigatórias. Outras seções são do
// estilo do projeto e passam.
const SECOES = [
  ["O problema", false],
  ["Objetivo", true],
  ["Desenho", true],
  ["Pontos de partida", true],
  ["Fora de escopo", true],
  ["Critérios de aceite", true],
  ["Perguntas em aberto", false],
];
const NOMES_SECOES = SECOES.map(([nome]) => nome);

// Chaves do frontmatter de uma spec que são listas: vazias, continuam lista.
const CHAVES_LISTA = new Set(["depende_de", "toca", "ui", "issues"]);
const CHAVES_SPEC = new Set(["id", "tipo", "estimativa_h", "status", "jira", ...CHAVES_LISTA]);

// Percorre `texto` e chama `ver(c, i)` em cada caractere fora de aspas, até ela
// devolver `true`. Aspas só abrem no começo de um valor ou de um item, para o
// apóstrofo de `copo d'água` não contar.
function foraDeAspas(texto, ver) {
  let aspas = "";
  let antes = "";
  for (let i = 0; i < texto.length; i += 1) {
    const c = texto[i];
    if (aspas) {
      if (c === "\\" && aspas === '"') i += 1;
      else if (c === aspas) aspas = "";
      continue;
    }
    if ((c === '"' || c === "'") && /^[:[,-]?$/.test(antes)) {
      aspas = c;
      antes = c;
      continue;
    }
    if (ver(c, i)) return;
    if (c.trim()) antes = c;
  }
}

const COMENTARIO = /^#/;
// No `issues:`, um `#` colado num número é erro de quem escreveu, não comentário.
const COMENTARIO_DE_ISSUES = /^#(?!\d)/;

function tirarComentario(linha, comentario) {
  let fim = linha.length;
  foraDeAspas(linha, (c, i) => {
    if (c !== "#" || (i && !/\s/.test(linha[i - 1])) || !comentario.test(linha.slice(i))) return false;
    fim = i;
    return true;
  });
  return linha.slice(0, fim).trimEnd();
}

// O que está entre o `[` do começo e o `]` que o fecha, e o que vem depois dele;
// `null` se a lista não fecha. Um `[id]` no meio de um caminho não fecha a lista.
function abrirLista(texto) {
  let nivel = 0;
  let fim = -1;
  foraDeAspas(texto, (c, i) => {
    if (c === "[") nivel += 1;
    if (c === "]") nivel -= 1;
    if (nivel) return false;
    fim = i;
    return true;
  });
  return fim < 0 ? null : { dentro: texto.slice(1, fim), depois: texto.slice(fim + 1).trim() };
}

function separarItens(dentro) {
  const itens = [];
  let inicio = 0;
  foraDeAspas(dentro, (c, i) => {
    if (c !== ",") return false;
    itens.push(dentro.slice(inicio, i));
    inicio = i + 1;
    return false;
  });
  itens.push(dentro.slice(inicio));
  return itens.map(limpar).filter(Boolean);
}

// Frontmatter YAML simples: `chave: valor`, listas inline `[a, b]`, em uma ou mais
// linhas, ou em bloco, com ou sem recuo. O que não dá para ler não some em silêncio:
// vai para `problemas` como `{ chave, texto }`, com a chave em que aconteceu.
export function lerFrontmatter(texto, problemas = [], comentario = COMENTARIO) {
  const achado = texto.match(/^\uFEFF?---\r?\n([\s\S]*?)\r?\n---\r?\n?/);
  if (!achado) return null;
  const dados = {};
  let chave = null;
  let emBloco = false;
  const linhas = achado[1].split(/\r?\n/).map((l) => tirarComentario(l, comentario));
  for (let i = 0; i < linhas.length; i += 1) {
    const linha = linhas[i];
    if (!linha.trim()) continue;
    const item = linha.match(/^\s*-\s*(.*)$/);
    if (item && emBloco) {
      if (!Array.isArray(dados[chave])) dados[chave] = [];
      const valor = limpar(item[1]);
      if (valor) dados[chave].push(valor);
      continue;
    }
    const par = linha.match(/^([A-Za-z_][\w-]*):(?:\s+(.*))?$/);
    if (!par && /^\s/.test(linha) && typeof dados[chave] === "string" && dados[chave]) {
      dados[chave] += ` ${linha.trim()}`; // texto que continua na linha de baixo
      continue;
    }
    if (!par) {
      problemas.push({ chave, texto: `linha do frontmatter que não entendi: "${linha.trim()}"` });
      continue;
    }
    chave = par[1];
    let valor = (par[2] || "").trim();
    if (Object.hasOwn(dados, chave)) {
      problemas.push({ chave, texto: `\`${chave}\` repetida no frontmatter` });
    }
    emBloco = valor === "";
    if (!valor.startsWith("[")) {
      dados[chave] = limpar(valor);
      continue;
    }
    let lista = abrirLista(valor);
    // A lista segue nas linhas de baixo até o `]`; uma chave nova quer dizer que ele
    // falta.
    while (!lista && i + 1 < linhas.length && !/^[A-Za-z_][\w-]*:(\s|$)/.test(linhas[i + 1])) {
      i += 1;
      valor += ` ${linhas[i].trim()}`;
      lista = abrirLista(valor);
    }
    if (!lista || lista.depois) {
      const motivo = lista ? `sobra "${lista.depois}" depois do \`]\`` : "falta o `]`";
      problemas.push({ chave, texto: `\`${chave}\`: ${motivo} da lista` });
    }
    dados[chave] = separarItens(lista ? lista.dentro : valor.slice(1));
  }
  for (const nome of CHAVES_LISTA) {
    if (dados[nome] === "") dados[nome] = [];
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
    // Um ou dois dígitos no começo é uma spec, mesmo com o resto do nome errado.
    if (nome === "00-VISAO-GERAL.md" || !/^\d{1,2}(?!\d).*\.md$/.test(nome)) continue;
    const caminho = join(pasta, nome);
    const achado = nome.match(ARQUIVO_SPEC);
    if (!achado) {
      erros.push(`${caminho}: nome fora do padrão NN-<slug>.md (kebab-case, sem acento)`);
      continue;
    }
    const texto = readFileSync(caminho, "utf8");
    const problemas = [];
    const fm = lerFrontmatter(texto, problemas);
    if (!fm) {
      erros.push(`${caminho}: sem frontmatter YAML`);
      continue;
    }
    // Numa chave do projeto, fora do modelo, o valor pode ser qualquer YAML. Os do
    // `issues:` são do `validarIssues`, que o lê com outra regra de comentário.
    for (const p of problemas) {
      if (p.chave === "issues") continue;
      if (p.chave === null || CHAVES_SPEC.has(p.chave)) erros.push(`${caminho}: ${p.texto}`);
    }
    specs.push({ caminho, nome, nn: achado[1], fm, sigla, texto });
  }
  return { pasta, visao, textoVisao, sigla, specs };
}

function validarSpec(spec, erros, avisos) {
  const { caminho, fm, nn, sigla } = spec;
  for (const chave of ["id", "tipo", "depende_de", "estimativa_h", "status", "jira"]) {
    if (!(chave in fm)) erros.push(`${caminho}: falta \`${chave}\` no frontmatter`);
    else if (["id", "tipo", "status"].includes(chave) && !fm[chave].length) {
      erros.push(`${caminho}: \`${chave}\` vazio no frontmatter`);
    }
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
  spec.ui = comoLista(fm.ui);
}

// Caminho com barras `/`, sem `./` no começo nem barra no fim.
function normalizar(caminho) {
  const limpo = posix.normalize(caminho.split(sep).join("/")).replace(/\/+$/, "");
  return limpo === "." ? "" : limpo;
}

// O `toca` cobre o arquivo se é ele, uma pasta que o contém ou um glob que o alcança.
function tocaCobre(toca, alvo) {
  return toca.some((t) => sobrepoe(t, alvo));
}

// Confere o `ui:` de uma spec não cancelada: só `patterns/` e `components/`, e cada
// item existe em `<ui>` ou é criado pela spec (está no `toca`).
function validarUi(spec, ui, erros, avisos) {
  if (spec.status === "cancelada" || !spec.ui.length) return;
  const { caminho } = spec;
  const uiRelativa = ui === undefined ? "" : normalizar(relative(process.cwd(), resolve(ui)));
  for (const bruto of spec.ui) {
    const item = normalizar(bruto);
    if (!/^(patterns|components)\/./.test(item)) {
      if (/^guidelines(\/|$)/.test(item)) {
        avisos.push(`${caminho}: ui "${bruto}": as guidelines entram pelos \`paths:\``);
      } else {
        erros.push(`${caminho}: ui "${bruto}" não é de patterns/ nem de components/`);
      }
      continue;
    }
    if (ui === undefined) continue;
    const alvo = posix.join(uiRelativa, `${item}.md`);
    if (existsSync(resolve(ui, `${item}.md`)) || tocaCobre(spec.toca, alvo)) continue;
    erros.push(`${caminho}: ui "${bruto}" não existe em ${ui}`);
  }
  if (ui === undefined) avisos.push(`${caminho}: \`ui\` não conferido: falta \`--ui\``);
}

// Itens do `issues:` como estão escritos na spec. O comentário comum do
// `lerFrontmatter` não serve: ele corta a linha em ` #`, e `[12, #15]` viraria `[12]`
// em silêncio. Aqui, um `#` colado num número não abre comentário.
function itensDeIssues(texto, problemas) {
  const lidos = [];
  const { issues } = lerFrontmatter(texto, lidos, COMENTARIO_DE_ISSUES);
  problemas.push(...lidos.filter((p) => p.chave === "issues").map((p) => p.texto));
  return comoLista(issues);
}

// Confere o `issues:` de uma spec não cancelada. `donas` guarda, por número, a spec
// do grupo que já o tem: em duas, o primeiro merge fecharia a Issue com trabalho
// faltando.
function validarIssues(spec, donas, erros) {
  if (spec.status === "cancelada") return;
  const { caminho } = spec;
  const problemas = [];
  const itens = itensDeIssues(spec.texto, problemas);
  for (const p of problemas) erros.push(`${caminho}: ${p}`);
  for (const item of itens) {
    if (item.includes("#")) {
      erros.push(`${caminho}: issues "${item}": tire o \`#\`, vai só o número`);
    } else if (!/^[1-9]\d*$/.test(item)) {
      erros.push(`${caminho}: issues "${item}" não é um inteiro positivo`);
    } else if (!donas.has(item)) {
      donas.set(item, caminho);
    } else if (donas.get(item) !== caminho) {
      erros.push(`issues: ${item} está em duas specs: ${donas.get(item)} e ${caminho}`);
    }
  }
}

// Seções `##` do corpo, fora de blocos de código: [{ nome, linhas }].
export function lerSecoes(texto) {
  const corpo = texto.replace(/^\uFEFF?---\r?\n[\s\S]*?\r?\n---\r?\n?/, "");
  const secoes = [];
  let cerca = false;
  for (const linha of corpo.split(/\r?\n/)) {
    if (/^\s*(```|~~~)/.test(linha)) cerca = !cerca;
    const titulo = !cerca && linha.match(/^##\s+(.+?)\s*#*\s*$/);
    if (titulo) secoes.push({ nome: titulo[1].normalize("NFC"), linhas: [] });
    else if (secoes.length) secoes.at(-1).linhas.push(linha);
  }
  return secoes;
}

function validarCorpo(spec, erros, avisos, estrito) {
  if (spec.status === "cancelada") return;
  const { caminho } = spec;
  const secoes = lerSecoes(spec.texto);
  const problemas = [];
  const vistas = [];
  for (const s of secoes) {
    if (!NOMES_SECOES.includes(s.nome)) continue;
    if (vistas.includes(s.nome)) problemas.push(`seção "## ${s.nome}" repetida`);
    else vistas.push(s.nome);
  }
  for (const [nome, obrigatoria] of SECOES) {
    const secao = secoes.find((s) => s.nome === nome);
    if (!secao) {
      if (obrigatoria) problemas.push(`falta a seção "## ${nome}"`);
    } else if (!secao.linhas.some((l) => l.trim())) {
      problemas.push(`seção "## ${nome}" vazia`);
    }
  }
  const ordem = NOMES_SECOES.filter((n) => vistas.includes(n));
  if (vistas.join("|") !== ordem.join("|")) {
    problemas.push(`seções fora da ordem do modelo: ${ordem.join(", ")}`);
  }
  const criterios = secoes.find((s) => s.nome === "Critérios de aceite");
  if (criterios && !criterios.linhas.some((l) => /^\s*- \[[ xX]\] \S/.test(l))) {
    problemas.push('"## Critérios de aceite" sem nenhum item "- [ ] …"');
  }
  const severo = estrito && spec.status === "rascunho";
  for (const p of problemas) (severo ? erros : avisos).push(`${caminho}: ${p}`);

  const perguntas = secoes.find((s) => s.nome === "Perguntas em aberto");
  if (spec.status === "aprovada" && perguntas?.linhas.some((l) => l.trim())) {
    erros.push(`${caminho}: aprovada com "## Perguntas em aberto": responda e tire a seção, ou volte para rascunho`);
  }
}

// Dois caminhos se sobrepõem se um é o outro ou está dentro do outro. Um glob vale
// pelo texto antes do primeiro curinga (`api/rota*.py` alcança o que começa por
// `api/rota`): na dúvida, as duas specs vão em sequência. A raiz sobrepõe tudo.
function sobrepoe(a, b) {
  const [x, y] = [normalizar(a), normalizar(b)];
  const [px, py] = [x.split(/[*?[{]/)[0], y.split(/[*?[{]/)[0]];
  if (!px || !py) return true;
  if (px.startsWith(`${y}/`) || py.startsWith(`${x}/`)) return true;
  if (px !== x && py.startsWith(px)) return true;
  if (py !== y && px.startsWith(py)) return true;
  return x === y;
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
    // Só os números das specs: o destino de um link e as horas ficam de fora, e
    // `01 a 03`, com ou sem a sigla, são três.
    const texto = celulas[2]
      .replace(/\]\([^)]*\)/g, "")
      .replace(/\[/g, "")
      .replace(/\d{4}-\d{2}-\d{2}|\d+(?: ?[-–] ?| a )\d+ ?h\b/g, "")
      .replace(/\b(\d{2})(?: (?:a|até|–|-) (?:[a-z][a-z0-9-]*-)?|[-–])(\d{2})\b/g, (tudo, de, ate) => {
        const nns = [];
        for (let n = Number(de); n <= Number(ate); n++) nns.push(String(n).padStart(2, "0"));
        return nns.length ? nns.join(" ") : tudo;
      });
    for (const nn of texto.match(/\b\d{2}\b(?! ?h\b)/g) || []) mapa.set(nn, Number(celulas[1]));
  }
  return mapa.size ? mapa : null;
}

export function checar(pastaGrupo, { pular = [], raiz, estrito = false, ui } = {}) {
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
  const donasDeIssues = new Map();
  for (const g of grupos) {
    for (const spec of g.specs) {
      validarSpec(spec, g === grupo ? erros : [], g === grupo ? avisos : []);
      if (g === grupo) validarCorpo(spec, erros, avisos, estrito);
      if (g === grupo) validarUi(spec, ui, erros, avisos);
      if (g === grupo) validarIssues(spec, donasDeIssues, erros);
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

  // Spec de outro grupo que depende de uma cancelada deste: o erro só apareceria no
  // check do outro.
  for (const g of grupos.slice(1)) {
    for (const spec of g.specs) {
      if (spec.status === "cancelada") continue;
      for (const dep of spec.depende) {
        const alvo = porId.get(dep);
        if (alvo?.status === "cancelada" && doGrupo.includes(alvo)) {
          avisos.push(`${dep} está cancelada, e ${spec.caminho} depende dela`);
        }
      }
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
  const motivos = new Map(); // id -> motivo, para não refazer o caminho das comuns
  const acharMotivo = (s) => {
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
  const motivo = (s) => {
    if (!motivos.has(s.id)) motivos.set(s.id, acharMotivo(s));
    return motivos.get(s.id);
  };
  for (const spec of agenda) {
    const m = motivo(spec);
    if (m) travadas.set(spec.id, m);
  }

  const daVisao = ondasDaVisao(grupo.textoVisao);
  if (daVisao && !pular.length) {
    const diferentes = agenda.filter((s) => daVisao.has(s.nn) && daVisao.get(s.nn) !== onda.get(s.id));
    for (const s of diferentes) {
      avisos.push(`a visão geral põe ${s.id} na onda ${daVisao.get(s.nn)}; pelo depende_de e pelo toca, é a ${onda.get(s.id)}`);
    }
    for (const s of agenda) {
      if (!daVisao.has(s.nn)) avisos.push(`a tabela de ondas da visão geral não tem a ${s.id}, que é da onda ${onda.get(s.id)}`);
    }
    const numeros = new Set(agenda.map((s) => s.nn));
    for (const nn of daVisao.keys()) {
      if (!numeros.has(nn)) avisos.push(`a tabela de ondas da visão geral cita a ${nn}, que está cancelada ou não existe`);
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

const USO =
  "uso: node specs.mjs --check <pasta do grupo> [--pular id1,id2] [--raiz <specs.dir>] [--estrito] [--ui <pasta>]\n" +
  "     node specs.mjs --self-check\n";

// Casos embutidos: um grupo válido e um com um erro de cada tipo, num diretório
// temporário. Confere o próprio validador onde não há a suíte de testes.
function autoChecagem(escrever) {
  const raiz = mkdtempSync(join(tmpdir(), "specs-self-"));
  const corpo = [
    "# Spec",
    "",
    "## Objetivo",
    "x",
    "## Desenho",
    "x",
    "## Pontos de partida",
    "- `a.py:1`: x",
    "## Fora de escopo",
    "- x",
    "## Critérios de aceite",
    "- [ ] x",
    "",
  ].join("\n");
  const gravar = (pasta, sigla, specs) => {
    mkdirSync(pasta, { recursive: true });
    writeFileSync(join(pasta, "00-VISAO-GERAL.md"), `---\nsigla: ${sigla}\njira:\n---\n`);
    for (const [nome, fm, texto = corpo] of specs) {
      const campos = { id: `${sigla}-${nome.slice(0, 2)}`, tipo: "feat", depende_de: "[]", estimativa_h: 4, status: "rascunho", jira: "", toca: "[]", ...fm };
      const yaml = Object.entries(campos).map(([k, v]) => `${k}: ${v}`).join("\n");
      writeFileSync(join(pasta, nome), `---\n${yaml}\n---\n\n${texto}`);
    }
    return pasta;
  };
  const falhas = [];
  try {
    const ok = checar(
      gravar(join(raiz, "ok"), "ok", [
        ["01-a.md", { toca: "[api/a.py]" }],
        ["02-b.md", { toca: "[api/b.py]" }],
        ["03-c.md", { depende_de: "[ok-01]", toca: "[api/a.py]" }],
        ["04-d.md", { status: "cancelada" }, "# Cancelada\n"],
      ]),
      { estrito: true },
    );
    if (ok.erros.length) falhas.push(`grupo válido com erros:\n  ${ok.erros.join("\n  ")}`);
    else {
      const ondas = JSON.stringify(ok.ondas.map((o) => o.map((s) => s.id)));
      if (ondas !== '[["ok-01","ok-02"],["ok-03"]]') falhas.push(`ondas do grupo válido: ${ondas}`);
    }

    const ruim = gravar(join(raiz, "ruim"), "ruim", [
      ["01-a.md", { id: "ruim-1", tipo: "feature", status: "pronta", jira: "x1" }],
      ["02-b.md", { depende_de: "[ruim-09]" }],
      ["03-c.md", { depende_de: "[ruim-04]" }],
      ["04-d.md", { depende_de: "[ruim-03]" }],
      ["05-e.md", {}, "## Desenho\nx\n## Objetivo\nx\n## Critérios de aceite\nfunciona\n"],
      ["06-f.md", { status: "aprovada" }, `${corpo}## Perguntas em aberto\n- x?\n`],
    ]);
    const erros = checar(ruim, { estrito: true }).erros.join("\n");
    for (const esperado of [
      'id "ruim-1" devia ser "ruim-01"',
      'tipo "feature"',
      'status "pronta"',
      'jira "x1"',
      '"ruim-09" não existe',
      "ciclo no depende_de",
      'falta a seção "## Pontos de partida"',
      "fora da ordem do modelo",
      "sem nenhum item",
      "aprovada com",
    ]) {
      if (!erros.includes(esperado)) falhas.push(`erro esperado não apareceu: ${esperado}`);
    }
    const brando = checar(ruim);
    if (brando.erros.some((e) => e.includes("Pontos de partida"))) {
      falhas.push("sem --estrito, seção faltando devia ser aviso");
    }

    // `ui:` e `--ui`: um grupo bom (doc existente, doc criado pela spec, spec
    // cancelada) e um ruim (doc inexistente, pasta fora de patterns/ e components/).
    const origem = process.cwd();
    try {
      process.chdir(raiz);
      mkdirSync(join(raiz, "docs", "ui", "patterns"), { recursive: true });
      writeFileSync(join(raiz, "docs", "ui", "patterns", "list-screen.md"), "# x\n");
      const uiBom = checar(
        gravar(join(raiz, "ui-bom"), "uib", [
          ["01-a.md", { ui: "[patterns/list-screen, components/Novo, guidelines/x]", toca: "[docs/ui/components/]" }],
          ["02-b.md", { ui: "[outra/x]", status: "cancelada" }, "# Cancelada\n"],
        ]),
        { estrito: true, ui: "docs/ui" },
      );
      if (uiBom.erros.length) falhas.push(`ui: bom com erros:\n  ${uiBom.erros.join("\n  ")}`);
      if (!uiBom.avisos.some((a) => a.includes("as guidelines entram pelos"))) {
        falhas.push("ui: guidelines/ devia dar aviso");
      }
      const uiRuim = checar(
        gravar(join(raiz, "ui-ruim"), "uir", [
          ["01-a.md", { ui: "[patterns/nao-existe, outra/x]" }],
        ]),
        { estrito: true, ui: "docs/ui" },
      ).erros.join("\n");
      for (const esperado of ['ui "patterns/nao-existe" não existe em docs/ui', 'ui "outra/x" não é de']) {
        if (!uiRuim.includes(esperado)) falhas.push(`erro esperado não apareceu: ${esperado}`);
      }
      const semUi = checar(join(raiz, "ui-bom"), { estrito: true }).avisos;
      if (!semUi.some((a) => a.includes("falta `--ui`"))) falhas.push("ui: sem --ui devia dar aviso");
    } finally {
      process.chdir(origem);
    }

    // `issues:`: um grupo bom (inline, em bloco, `#` só no comentário e número
    // repetido numa cancelada) e um ruim (não inteiro, com `#` e em duas specs).
    const issuesBom = checar(
      gravar(join(raiz, "issues-bom"), "isb", [
        ["01-a.md", { issues: "[12, 15]  # fecha a #12 e a #15" }],
        ["02-b.md", { issues: "  # ver a #12\n  - 16  # a #15\n  - 17" }],
        ["03-c.md", { issues: "[12, #x]", status: "cancelada" }, "# Cancelada\n"],
      ]),
      { estrito: true },
    );
    if (issuesBom.erros.length) falhas.push(`issues: bom com erros:\n  ${issuesBom.erros.join("\n  ")}`);
    const issuesRuim = checar(
      gravar(join(raiz, "issues-ruim"), "isr", [
        ["01-a.md", { issues: "[abc, 12, #15]" }],
        ["02-b.md", { issues: "\n  - #16\n  - 12" }],
        ["03-c.md", { issues: "#17" }],
      ]),
      { estrito: true },
    ).erros;
    for (const esperado of [
      'issues "abc" não é um inteiro positivo',
      'issues "#15": tire o `#`',
      'issues "#16": tire o `#`',
      'issues "#17": tire o `#`',
      "issues: 12 está em duas specs",
    ]) {
      if (!issuesRuim.some((e) => e.includes(esperado))) falhas.push(`erro esperado não apareceu: ${esperado}`);
    }
    if (issuesRuim.length !== 5) falhas.push(`issues: um erro por problema:\n  ${issuesRuim.join("\n  ")}`);
  } finally {
    rmSync(raiz, { recursive: true, force: true });
  }
  for (const f of falhas) escrever(`FALHA ${f}\n`);
  escrever(falhas.length ? `${falhas.length} falha(s)\n` : "self-check: ok\n");
  return falhas.length ? 1 : 0;
}

function main(args) {
  if (args.includes("--self-check")) return autoChecagem((t) => stdout.write(t));
  const i = args.indexOf("--check");
  const pasta = i >= 0 ? args[i + 1] : undefined;
  if (!pasta) {
    stdout.write(USO);
    return 2;
  }
  const valor = (nome) => {
    const j = args.indexOf(nome);
    return j >= 0 ? args[j + 1] : undefined;
  };
  const pular = (valor("--pular") || "").split(",").map((s) => s.trim()).filter(Boolean);
  const r = checar(pasta, { pular, raiz: valor("--raiz"), estrito: args.includes("--estrito"), ui: valor("--ui") });
  imprimir(r, (t) => stdout.write(t));
  return r.erros.length ? 1 : 0;
}

// Se o módulo de `url` é o script que o Node foi chamado para rodar. Compara os
// caminhos reais: o plugin pode estar instalado atrás de um symlink ou numa pasta com
// espaço ou acento, que o `import.meta.url` traz codificados.
export function ehPrincipal(url) {
  try {
    return realpathSync(argv[1]) === realpathSync(fileURLToPath(url));
  } catch {
    return false; // sem script (`node -e`, REPL)
  }
}

if (ehPrincipal(import.meta.url)) {
  exit(main(argv.slice(2)));
}
