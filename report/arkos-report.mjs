#!/usr/bin/env node
// ARKOS Engine — gerador do relatório local.
// Uso:  node arkos-report.mjs <conteudo.json> [--out <pasta>] [--quiet]
// Sai:  <pasta>/index.html + assets/ (css, js, fontes). Sem dependências.
// Formato do JSON: SCHEMA.md ao lado deste arquivo.
import { readFileSync, writeFileSync, mkdirSync, copyFileSync, existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const TEMPLATE = join(HERE, "template");
const VERSION = "1.0";

// ---------- texto ----------
const esc = s => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const safeUrl = u => (/^(https?:|mailto:|#|\.{0,2}\/|[\w-]+\.(html|md|pdf|png|jpg|svg)$)/i.test(u.trim()) ? u.trim() : "#");
/** Markdown de linha: **negrito**, *itálico*, `código`, [texto](url). Todo o resto é escapado. */
export function inline(s) {
  const codes = [];
  let t = esc(s).replace(/`([^`]+)`/g, (_, c) => `\u0000${codes.push(c) - 1}\u0000`);
  t = t.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, txt, url) => {
    const u = safeUrl(url.replace(/&amp;/g, "&"));
    const ext = /^https?:/i.test(u) ? ' target="_blank" rel="noopener"' : "";
    return `<a href="${esc(u)}"${ext}>${txt}</a>`;
  });
  t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
  return t.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[+i]}</code>`);
}
const paras = s => String(s ?? "").split(/\n{2,}/).map(p => p.trim()).filter(Boolean).map(p => `<p>${inline(p)}</p>`).join("");
const slug = s => String(s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60) || "secao";
const pad = n => String(n).padStart(2, "0");

// ---------- marca ----------
const BLADES = { // grade 256; versão reduzida (folga 20, chanfro 36) para ícones pequenos
  master: ["M32,32 L148,32 L148,66 L118,96 L32,96 Z", "M224,32 L224,148 L190,148 L160,118 L160,32 Z", "M224,224 L108,224 L108,190 L138,160 L224,160 Z", "M32,224 L32,108 L66,108 L96,138 L96,224 Z"],
  small: ["M32,32 L140,32 L140,60 L104,96 L32,96 Z", "M224,32 L224,140 L196,140 L160,104 L160,32 Z", "M224,224 L116,224 L116,196 L152,160 L224,160 Z", "M32,224 L32,116 L60,116 L96,152 L96,224 Z"],
};
const symbol = () => `<svg viewBox="24 24 208 208" aria-hidden="true"><path class="mark-act" d="${BLADES.master[0]}"/><path class="mark-ink" d="${BLADES.master.slice(1).join(" ")}"/></svg>`;
const STATUS = {
  done: { label: "Concluído", blades: ["#FFFFFF", "#FFFFFF", "#FFFFFF", "#FFFFFF"] },
  running: { label: "Executando", blades: ["#C6F432", "#4B5058", "#4B5058", "#4B5058"] },
  queued: { label: "Na fila", blades: ["#4B5058", "#4B5058", "#4B5058", "#4B5058"] },
  waiting: { label: "Aguardando você", blades: ["#FFFFFF", "#4B5058", "#FFFFFF", "#4B5058"] },
  error: { label: "Falhou", blades: ["#FF4D4D", "#4B5058", "#4B5058", "#4B5058"] },
};
const rotor = st => `<div class="rotor" role="img" aria-label="${esc(STATUS[st].label)}"><svg viewBox="24 24 208 208" aria-hidden="true">${STATUS[st].blades.map((c, i) => `<path fill="${c}" d="${BLADES.small[i]}"/>`).join("")}</svg></div>`;
const ICON_THEME = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><circle cx="12" cy="12" r="4.2"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6"/></svg>`;
const ICON_PRINT = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M7 9V3.5h10V9M7 17.5H4.5v-7A1.5 1.5 0 0 1 6 9h12a1.5 1.5 0 0 1 1.5 1.5v7H17"/><path d="M7 14h10v6.5H7z"/></svg>`;

// ---------- blocos ----------
let uid = 0;
const B = {
  text: b => `<div class="block prose">${paras(b.text)}</div>`,
  list: b => `<div class="block prose"><${b.ordered ? "ol" : "ul"}>${(b.items || []).map(i => `<li>${inline(i)}</li>`).join("")}</${b.ordered ? "ol" : "ul"}></div>`,
  heading: b => `<h3>${inline(b.text)}</h3>`,
  callout: b => `<div class="block callout ${["warn", "ok", "err"].includes(b.tone) ? b.tone : ""}"><p class="label">${esc(b.label || "Nota")}</p><div>${paras(b.text)}</div></div>`,
  kpis: b => `<div class="block kpis" style="--k:${Math.min((b.items || []).length, 4) || 1}">${(b.items || []).map(k => `<div class="card kpi"><b>${esc(k.value)}</b><span>${inline(k.label)}</span></div>`).join("")}</div>`,
  split: b => `<div class="block split">${(b.columns || []).map((c, i) => `<div class="card${c.dark ?? i === 0 ? " dark" : ""}"><p class="label">${esc(c.label)}</p><ul>${(c.items || []).map(x => `<li>${inline(x)}</li>`).join("")}</ul></div>`).join("")}</div>`,
  table: b => `<div class="block table-wrap"><table>${b.caption ? `<caption class="label" style="text-align:left;padding:14px 16px 0">${esc(b.caption)}</caption>` : ""}<thead><tr>${(b.columns || []).map(c => `<th scope="col">${esc(c)}</th>`).join("")}</tr></thead><tbody>${(b.rows || []).map(r => `<tr>${r.map((c, i) => `<td data-label="${esc(String((b.columns || [])[i] || "").replace(/\*/g, ""))}">${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`,
  code: b => {
    const lines = String(b.code ?? "").replace(/\n$/, "").split("\n");
    const shell = (b.lang || "").match(/^(sh|bash|shell|powershell|ps|cmd)$/i);
    const body = lines.map(l => {
      const cmd = shell && l.startsWith("$ ") ? l.slice(2) : l;
      const prompt = shell && l.startsWith("$ ") ? `<span class="p">$ </span>` : "";
      return `<span data-line="${esc(cmd)}">${prompt}${esc(cmd)}</span>`;
    }).join("\n");
    return `<div class="block code"><div class="code-h"><span>${esc(b.title || b.lang || "código")}</span><button class="copy" type="button" data-copy>Copiar</button></div><pre><code>${body}</code></pre></div>`;
  },
  steps: b => {
    let n = b.start || 1;
    const one = s => {
      const st = STATUS[s.status] ? s.status : "queued";
      const owner = s.owner === "voce" ? `<span class="tag you">Você</span>` : s.owner ? `<span class="tag">${esc(s.owner === "arkos" ? "ARKOS" : s.owner)}</span>` : "";
      const when = s.when ? `<span class="tag">${esc(s.when)}</span>` : "";
      return `<li class="card step" data-status="${st}">${rotor(st)}<div class="step-t"><span class="n">${pad(n++)}</span>${inline(s.title)}</div><div class="step-tags"><span class="tag st-${st}">${STATUS[st].label}</span>${owner}${when}</div>${s.detail ? `<div class="step-d">${paras(s.detail)}</div>` : ""}</li>`;
    };
    const phases = b.phases || [{ steps: b.items || [] }];
    return `<div class="block">${phases.map(ph => `<div class="phase">${ph.title ? `<div class="phase-h"><h3>${inline(ph.title)}</h3>${ph.note ? `<p class="label">${esc(ph.note)}</p>` : ""}</div>` : ""}<ol class="steps">${(ph.steps || []).map(one).join("")}</ol></div>`).join("")}</div>`;
  },
  checklist: b => {
    const base = `c${++uid}`;
    return `<div class="block"><p class="checks-count" aria-live="polite"></p><ul class="checks">${(b.items || []).map((x, i) => `<li><label><input type="checkbox" id="${base}-${i}-${slug(x).slice(0, 24)}"><span>${inline(x)}</span></label></li>`).join("")}</ul></div>`;
  },
  sources: b => `<div class="block"><ol class="sources">${(b.items || []).map(s => { const u = safeUrl(s.url || "#"); let host = ""; try { host = new URL(u).hostname.replace(/^www\./, ""); } catch { /* link local */ } return `<li><div><a href="${esc(u)}"${/^https?:/.test(u) ? ' target="_blank" rel="noopener"' : ""}>${inline(s.title || u)}</a><small>${esc([host, s.note].filter(Boolean).join(" · "))}</small></div></li>`; }).join("")}</ol></div>`,
};

const bar = (v, max) => `<span class="bar5" role="img" aria-label="${v} de ${max}">${Array.from({ length: max }, (_, i) => `<i class="${i < v ? "on" : ""}"></i>`).join("")}</span>`;
const lnk = (u, t) => u ? `<a href="${esc(safeUrl(u))}" target="_blank" rel="noopener">${inline(t)}</a>` : "";
B.ofertas = b => `<div class="block ofertas">${(b.items || []).map(o => `
<article class="oferta card" id="${esc(o.id)}">
  <header class="of-h">
    <span class="of-rank">${esc(o.rank)}</span>
    <div class="of-t"><h3>${inline(o.nome)}</h3><p class="of-sub">${inline(o.sub)}</p></div>
    <div class="of-nota"><b>${esc(o.nota)}</b><span>/30</span></div>
  </header>
  <dl class="of-nums">${(o.nums || []).map(n => `<div><dt>${inline(n.label)}</dt><dd>${inline(n.value)}</dd></div>`).join("")}</dl>
  <div class="of-cols">
    <div class="of-why"><p class="label">Por que está aqui</p>${paras(o.porque)}${o.risco ? `<p class="of-risco"><span class="label">Risco</span> ${inline(o.risco)}</p>` : ""}</div>
    <div class="of-blocos"><p class="label">Nota por bloco</p><ul>${(o.blocos || []).map(k => `<li><span>${esc(k.nome)}</span>${bar(k.v, 5)}<b>${k.v}/5</b></li>`).join("")}</ul>${o.perde ? `<p class="of-perde"><span class="label">Perde pontos em</span> ${inline(o.perde)}</p>` : ""}</div>
  </div>
  <div class="of-links">
    <p class="label">Links da oferta</p>
    <ul class="of-ll">${(o.links || []).map(l => `<li><span class="of-lk">${esc(l.tipo)}</span><span class="of-lv">${l.url ? lnk(l.url, l.texto || l.url) : inline(l.texto || "")}${l.nota ? `<small>${inline(l.nota)}</small>` : ""}</span></li>`).join("")}</ul>
  </div>
</article>`).join("")}</div>`;
B.placar = b => `<div class="block placar">${(b.grupos || []).map(g => `<div class="pl-g"><p class="label">${esc(g.titulo)}</p><ol class="pl-list">${(g.items || []).map(o => `<li><a class="pl-n" href="#${esc(o.id)}">${inline(o.nome)}</a><div class="pl-b">${(o.blocos || []).map(k => `<span class="pl-k"><em>${esc(k.sigla)}</em>${bar(k.v, 5)}</span>`).join("")}</div><b class="pl-t">${esc(o.nota)}</b></li>`).join("")}</ol></div>`).join("")}${b.legenda ? `<p class="pl-leg">${inline(b.legenda)}</p>` : ""}</div>`;
const block = b => (B[b.type] ? B[b.type](b) : B.text({ text: b.text ?? "" }));

// ---------- página ----------
export function renderReport(d) {
  uid = 0;
  if (!d || !d.title) throw new Error("O relatório precisa de \"title\".");
  const kind = d.kind || "Relatório";
  const year = (d.date && String(d.date).match(/\d{4}/)?.[0]) || String(new Date().getFullYear());
  const sections = (d.sections || []).map((s, i) => ({ ...s, id: s.id || slug(s.title), n: pad(i + 1) }));
  const steps = sections.flatMap(s => (s.blocks || []).filter(b => b.type === "steps").flatMap(b => (b.phases || [{ steps: b.items || [] }]).flatMap(p => p.steps || [])));
  const count = st => steps.filter(s => (STATUS[s.status] ? s.status : "queued") === st).length;
  const done = count("done");
  const run = steps.length ? `<div class="card run enter d3" aria-label="Andamento"><p class="label" style="margin:0">Andamento</p><div class="bar-track" role="progressbar" aria-valuemin="0" aria-valuemax="${steps.length}" aria-valuenow="${done}" aria-label="${done} de ${steps.length} passos concluídos"><div class="bar-fill" style="width:${Math.round((done / steps.length) * 100)}%"></div></div><div class="counts"><span><b>${done}</b> de ${steps.length} concluídos</span>${["running", "waiting", "error"].map(st => count(st) ? `<span><b>${count(st)}</b> ${STATUS[st].label.toLowerCase()}</span>` : "").join("")}</div></div>` : "";
  const meta = (d.meta || []).slice(0, 4);
  const crumbs = d.breadcrumb?.length ? d.breadcrumb : ["ARKOS Engine", kind];
  const reportId = d.id || slug(d.title);
  const desc = d.summary || d.lead || d.title;

  return `<!doctype html>
<html lang="${esc(d.lang || "pt-BR")}" data-report="${esc(reportId)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(d.title)} · ARKOS Engine</title>
<meta name="description" content="${esc(String(desc).replace(/[*`]/g, "").slice(0, 160))}">
<meta name="generator" content="ARKOS Engine ${VERSION}">
<meta name="theme-color" content="#0A0B0D">
<meta property="og:title" content="${esc(d.title)}">
<meta property="og:description" content="${esc(String(desc).replace(/[*`]/g, "").slice(0, 160))}">
<meta property="og:type" content="article">
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<link rel="preload" href="assets/fonts/InterTight.ttf" as="font" type="font/ttf" crossorigin>
<link rel="stylesheet" href="assets/report.css">
</head>
<body>
<a class="skip-link" href="#conteudo">Pular para o conteúdo</a>
<header class="wrap top"><div class="bar">
  <a class="brand" href="#topo" aria-label="ARKOS Engine, voltar ao topo">${symbol()}<span>ARKOS ENGINE</span></a>
  <div class="bar-right"><span class="chip hide-sm">${esc(kind)} · ${esc(year)}</span>
    <button class="icon-btn" type="button" onclick="window.print()" aria-label="Imprimir ou salvar em PDF">${ICON_PRINT}</button>
    <button class="icon-btn" type="button" data-theme-toggle aria-label="Trocar tema">${ICON_THEME}</button></div>
</div></header>

<main id="topo">
<div class="wrap">
  <div class="intro">
    <nav class="crumb enter" aria-label="Trilha"><ol>${crumbs.map(c => `<li>${esc(c)}</li>`).join("")}</ol></nav>
    <h1 class="enter d1">${esc(d.title)}</h1>
    ${d.lead ? `<p class="lead enter d2">${inline(d.lead)}</p>` : ""}
  </div>
  ${meta.length ? `<div class="card meta enter d3" style="--n:${meta.length}">${meta.map(m => `<div><p class="label">${esc(m.label)}</p><p>${inline(m.value)}</p></div>`).join("")}</div>` : ""}
  ${run}
  ${sections.length ? `<nav class="card toc" aria-labelledby="sumario-t"><p class="label" id="sumario-t">Sumário</p><ol>${sections.map(s => `<li><a href="#${s.id}"><span class="n">${s.n}</span><span class="t">${esc(s.title)}</span></a></li>`).join("")}</ol></nav>` : ""}

  <div class="body" id="conteudo">
    <div>
${sections.map(s => `      <section class="sec" id="${s.id}" aria-labelledby="${s.id}-t">
        <p class="sec-k">${s.n} · ${esc(s.kicker || kind)}</p>
        <h2 id="${s.id}-t">${esc(s.title)}</h2>
        ${(s.blocks || []).map(block).join("\n        ")}
      </section>`).join("\n")}
    </div>
    ${sections.length > 2 ? `<aside class="rail" aria-label="Nesta página"><p class="label">Nesta página</p><ol>${sections.map(s => `<li><a href="#${s.id}">${esc(s.title)}</a></li>`).join("")}</ol></aside>` : ""}
  </div>
</div>
</main>

<footer class="foot"><div class="wrap">
  <a class="brand" href="#topo" aria-label="Voltar ao topo">${symbol()}<span>ARKOS ENGINE</span></a>
  <p>${esc([d.date, d.run && `execução ${d.run}`, `gerado pela ARKOS Engine ${VERSION}`].filter(Boolean).join(" · "))}</p>
</div></footer>
<script src="assets/report.js" defer></script>
</body>
</html>
`;
}

// ---------- CLI ----------
function main(argv) {
  const args = argv.slice(2);
  const src = args.find(a => !a.startsWith("--"));
  const opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : undefined; };
  if (!src) { console.error("uso: node arkos-report.mjs <conteudo.json> [--out <pasta>]"); process.exit(2); }
  const data = JSON.parse(readFileSync(src, "utf8"));
  const out = resolve(opt("--out") || join(process.cwd(), "reports", data.id || slug(data.title)));
  mkdirSync(join(out, "assets", "fonts"), { recursive: true });
  writeFileSync(join(out, "index.html"), renderReport(data), "utf8");
  for (const f of ["report.css", "report.js", "favicon.svg"]) copyFileSync(join(TEMPLATE, f), join(out, "assets", f));
  for (const f of ["InterTight.ttf", "JetBrainsMono.ttf"]) {
    const dst = join(out, "assets", "fonts", f);
    if (!existsSync(dst)) copyFileSync(join(TEMPLATE, "fonts", f), dst);
  }
  writeFileSync(join(out, "report.json"), JSON.stringify(data, null, 2), "utf8"); // a fonte fica junto, para refazer
  if (!args.includes("--quiet")) console.log(join(out, "index.html"));
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main(process.argv);
