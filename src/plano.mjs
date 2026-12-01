// Plano da chave (engine/REGRAS-ACESSO-E-SIGILO.md e FLUXOS-POR-PLANO-E-NOTAS.md): vip | membro.
// Chave curta (12 caracteres): não carrega nada; o plano vem do servidor da base (GET /plano) e fica em
// ~/.arkos/plano.json. Chave antiga ARK1: lido do payload sem conferir a assinatura. Em qualquer caso é só
// para escolher o catálogo de fluxos, o limite B e o bloqueio de tema: o servidor confere a cada consulta.
// Sem licença (ou sem resposta do servidor) = membro.
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { homedir } from "node:os";

const casa = () => process.env.ARKOS_HOME || join(homedir(), ".arkos");

export function planoLocal(arq = join(casa(), "licenca.txt")) {
  try {
    const chave = readFileSync(arq, "utf8").trim();
    const partes = chave.split(".");
    if (partes.length === 3 && partes[0] === "ARK1") {
      const p = JSON.parse(Buffer.from(partes[1].replace(/-/g, "+").replace(/_/g, "/"), "base64").toString("utf8"));
      return p && p.plano === "vip" ? "vip" : "membro";
    }
    const c = JSON.parse(readFileSync(join(casa(), "plano.json"), "utf8").replace(/^﻿/, ""));
    return c && c.plano === "vip" && c.status !== "suspensa" ? "vip" : "membro";
  } catch { return "membro"; }
}

// Pergunta ao servidor o plano da chave atual e guarda em ~/.arkos/plano.json. Devolve o objeto ou { erro }.
export async function atualizarPlano({ ms = 4000 } = {}) {
  let chave = "", base = process.env.ARKOS_BASE_URL || "";
  try { chave = readFileSync(join(casa(), "licenca.txt"), "utf8").trim(); } catch { return { erro: "sem chave" }; }
  if (!base) { try { base = JSON.parse(readFileSync(join(casa(), "config.json"), "utf8").replace(/^﻿/, "")).base?.url || ""; } catch {} }
  if (!chave || !base) return { erro: "sem chave ou sem endereço da base" };
  try {
    const ac = new AbortController(), t = setTimeout(() => ac.abort(), ms);
    const r = await fetch(new URL("/plano", base).href, { headers: { authorization: `Bearer ${chave}` }, signal: ac.signal }).finally(() => clearTimeout(t));
    const j = await r.json().catch(() => ({}));
    if (r.status === 401 || r.status === 403) {
      mkdirSync(casa(), { recursive: true });
      writeFileSync(join(casa(), "plano.json"), JSON.stringify({ plano: "membro", status: "recusada", motivo: j.erro || "", visto: new Date().toISOString() }, null, 2));
      return { erro: j.erro || "chave recusada" };
    }
    if (!r.ok) return { erro: `HTTP ${r.status}` };
    const c = { plano: j.plano === "vip" ? "vip" : "membro", status: j.status || "ativa", expira: j.expira, visto: new Date().toISOString() };
    mkdirSync(casa(), { recursive: true });
    writeFileSync(join(casa(), "plano.json"), JSON.stringify(c, null, 2));
    return c;
  } catch (e) { return { erro: `base fora do ar (${e.name === "AbortError" ? "tempo esgotado" : e.message})` }; }
}

// pedido do membro em área do plano VIP (mesma lista de engine/fluxos/acesso.mjs e do servidor da base)
export const TEMA_VIP = /(\bvsls?\b|video ?sales ?letter|advertorial|pre-?sell|\bugc\b|tiktok ?shop|\be-?commerce\b|loja (virtual|online)|\bshopify\b|mercado ?livre|\bshopee\b|marketplace|dropship)/i;
export const MSG_VIP = "Isso faz parte do plano VIP.";
