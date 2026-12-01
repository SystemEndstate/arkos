"""Monta o relatório no padrão ARKOS (cartão por oferta + placar em barras) e gera o site.

Uso: python montar.py --placar placar.json --ofertas ofertas.json [--funil funil.json] --textos textos.json
                      --saida relatorio.json [--gerar <pasta-do-site>]

textos.json (escrito pelo Claude só com fatos da coleta e da pesquisa; estimativa marcada):
{
  "titulo": "...", "lead": "...", "data": "01/12/2026", "paises": {"BR": "Brasil", "US": "Estados Unidos"},
  "resumo": "veredito, líder de cada país, preço recomendado, o que fazer agora",
  "ofertas": {"<page_id>": {"nome"?, "nicho"?, "preco": "R$37,90 → manter", "faturamento": "R$12 mil / 89 mil / 356 mil",
                             "vendas": "~1.560 · 11.456 (C)", "porque": "...", "risco": "..."}},
  "fora": {"BR": "quem quase entrou e por quê"},
  "mercado": "tamanho dos nichos, preço mais anunciado, criativo vencedor",
  "metodo": "de onde veio cada número, o que é estimativa, o que recoletar",
  "custo_apify": "US$ 2,40"
}
"""
import argparse
import html
import json
import os
import pathlib
import re
import subprocess
import sys


try:  # console do Windows (cp1252) não imprime ≈, → e acentos
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = pathlib.Path(__file__).resolve().parent
REGUA = json.loads((AQUI.parent / "regua-30.json").read_text(encoding="utf-8"))
BLOCOS = [(b["sigla"], b["nome"]) for b in REGUA["blocos"]]
NAO_VE = "Não aparecem sem comprar: essas páginas só abrem depois do pagamento. Para mapear, comprar o produto de entrada no teste."


def _sem_http(u):
    return re.sub(r"^https?://(www\.)?", "", u).rstrip("/")


def num(n):
    return f"{n:,}".replace(",", ".") if isinstance(n, int) else (str(n) if n not in (None, "") else "não lido")


def data_br(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso and len(iso) >= 10 else ""


def links_oferta(o, f, data):
    L = [{"tipo": "Biblioteca de Anúncios", "url": o["biblioteca"], "texto": f"Todos os anúncios ativos de {o.get('pagina') or 'esta página'}",
          "nota": f"{o['amostra']} anúncios lidos em {data}; {o['copias_agrupadas']} cópias agrupadas pela Meta"}]
    for k, a in enumerate(o.get("top_anuncios", []), 1):
        a = {**a, "copias": a.get("copias", a.get("colla", 1))}  # aceita o formato antigo (colla)
        t = a.get("texto") or "ver anúncio"
        L.append({"tipo": f"Anúncio mais escalado #{k}", "url": a["link"], "texto": t[:110] + ("…" if len(t) > 110 else ""),
                  "nota": f"{a['copias']} cópia{'s' if a['copias'] > 1 else ''} do mesmo criativo · {a['dias']} dias no ar · {a['formato']}"})
    tot = o.get("amostra") or 1
    for d, c in (o.get("destinos") or [])[:3]:
        tipo = "Contato (WhatsApp)" if "whatsapp" in d or "wa.me" in d else ("Perfil" if "instagram" in d else "Página de venda")
        L.append({"tipo": tipo, "url": d, "texto": _sem_http(d), "nota": f"{c} de {tot} anúncios lidos levam aqui"})
    vistos, ck = set(), []
    for c in (html.unescape(x) for x in f.get("checkout", [])):
        base = c if "upsell" in c.lower() else c.split("?")[0]
        if base not in vistos:
            vistos.add(base)
            ck.append(c)
    for c in ck[:3]:
        up = "upsell" in c.lower()
        L.append({"tipo": "Checkout com upsell" if up else "Checkout", "url": c, "texto": _sem_http(c)[:80],
                  "nota": "o link do checkout traz o parâmetro de upsell: há oferta extra na compra" if up else ""})
    for c in f.get("funil", [])[:4]:
        low = c.lower()
        tipo = "Downsell" if "down" in low else ("Obrigado" if ("obrigad" in low or "thank" in low) else "Upsell / oferta extra")
        L.append({"tipo": tipo, "url": c, "texto": _sem_http(c)[:80]})
    bump = next((b for b in f.get("bump", []) if len(b) > 20), None)
    if bump:
        L.append({"tipo": "Order bump", "texto": f"Sim: o checkout mostra “{bump[:140]}”"})
    if not f.get("funil") and not any("upsell" in c.lower() for c in ck):
        L.append({"tipo": "Upsell, downsell, obrigado", "texto": NAO_VE})
    if not ck and not any("whatsapp" in d or "wa.me" in d for d, _ in (o.get("destinos") or [])[:3]):
        L.append({"tipo": "Checkout", "texto": "Botão de compra carregado por script; link não exposto no HTML." if f else "Funil não lido."})
    return L


def cartao(p, o, f, t, pais, data):
    dias = o.get("dias_max")
    fmts = ", ".join(f"{v} {k}" for k, v in sorted((o.get("formatos") or {}).items(), key=lambda x: -x[1]))
    nums = [
        {"label": "Preço atual → recomendado", "value": t.get("preco") or "não lido"},
        {"label": "Anúncios ativos na página", "value": num(p.get("ativos") or o.get("ativos_total"))},
        {"label": "Curtidas da página", "value": num(p.get("curtidas"))},
        {"label": "Anúncio mais antigo no ar", "value": f"{dias} dias" + (f" (desde {data_br(o.get('mais_antigo'))})" if o.get("mais_antigo") else "") if dias is not None else "não lido"},
        {"label": "Criativos novos nos últimos 30 dias", "value": f"{o['criativos_30d']} de {o['amostra']} lidos" if o.get("amostra") else "não lido"},
        {"label": "Formato dos anúncios lidos", "value": fmts or "não lido"},
        {"label": "Faturamento mensal (baixo / médio / alto) · estimativa", "value": t.get("faturamento") or "sem estimativa"},
        {"label": "Vendas/mês (médio) · teto declarado", "value": t.get("vendas") or "sem estimativa"},
    ]
    cid = f"of-{pais.lower()}-{p['posicao']}"
    nome = t.get("nome") or p.get("nome") or o.get("pagina")
    nicho = t.get("nicho") or p.get("nicho") or ""
    return cid, {
        "id": cid, "rank": p["posicao"], "nome": nome, "sub": " · ".join(x for x in (nicho, f"página {o.get('pagina') or p.get('pagina') or ''}".strip()) if x and x != "página"),
        "nota": p["total"], "nums": nums, "porque": t.get("porque", ""), "risco": t.get("risco", ""),
        "blocos": [{"nome": f"{s} · {n}", "v": p["blocos"][s]} for s, n in BLOCOS],
        "perde": "; ".join(p["perde"]) + "." if p["perde"] else "",
        "links": links_oferta(o, f, data),
    }


def montar(placar, ofertas, funil, textos):
    data = textos.get("data", "")
    paises = textos.get("paises") or {}
    secoes, grupos = [], []
    if textos.get("resumo"):
        secoes.append({"title": "Resumo", "kicker": "Veredito", "blocks": [{"type": "text", "text": textos["resumo"]}]})
    for pais, g in placar.items():
        nome_pais = paises.get(pais, pais)
        cards, itens = [], []
        for p in g["top"]:
            cid, c = cartao(p, ofertas.get(p["page_id"], {"biblioteca": "", "amostra": 0, "copias_agrupadas": 0}),
                            funil.get(p["page_id"], {}), (textos.get("ofertas") or {}).get(p["page_id"], {}), pais, data)
            cards.append(c)
            itens.append({"id": cid, "nome": c["nome"], "nota": p["total"], "blocos": [{"sigla": s, "v": p["blocos"][s]} for s, _ in BLOCOS]})
        blocks = [{"type": "ofertas", "items": cards}]
        fora = (textos.get("fora") or {}).get(pais)
        if fora:
            blocks.append({"type": "callout", "label": "Fora do top", "text": fora})
        secoes.append({"title": f"Top {len(cards)} · {nome_pais}", "kicker": "Ofertas", "blocks": blocks})
        grupos.append({"titulo": nome_pais, "items": itens})
    secoes.append({"title": "Placar", "kicker": "Comparativo", "blocks": [
        {"type": "text", "text": "Cada barra mostra quantos dos 5 critérios do bloco a oferta cumpre. Clique no nome para abrir o cartão, com o que ela perde critério por critério."},
        {"type": "placar", "grupos": grupos, "legenda": " · ".join(f"{s} {n}" for s, n in BLOCOS) + "."}]})
    if textos.get("mercado"):
        secoes.append({"title": "Mercado", "kicker": "Contexto", "blocks": [{"type": "text", "text": textos["mercado"]}]})
    metodo = textos.get("metodo", "")
    if textos.get("custo_apify"):
        metodo += f"\n\nCusto da coleta na Apify: {textos['custo_apify']}."
    if metodo:
        secoes.append({"title": "Método e limites", "kicker": "Como foi feito", "blocks": [{"type": "text", "text": metodo.strip()}]})
    meta = [{"label": "Países", "value": ", ".join(paises.get(p, p) for p in placar)}]
    if data:
        meta.append({"label": "Data da coleta", "value": data})
    return {"kind": "Pesquisa", "title": textos.get("titulo", "Produtos que escalam nos anúncios"), "lead": textos.get("lead", ""),
            "breadcrumb": ["ARKOS", "Produto pelos anúncios"], "meta": meta, "date": data, "lang": "pt-BR", "sections": secoes}


def gerador():
    for d in (os.environ.get("ARKOS_CLI_DIR"), AQUI.parents[3]):
        if d:
            for c in (pathlib.Path(d, "report", "arkos-report.mjs"), pathlib.Path(d).parent / "engine" / "report" / "arkos-report.mjs"):
                if c.exists():
                    return c
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--placar", required=True)
    ap.add_argument("--ofertas", required=True)
    ap.add_argument("--funil")
    ap.add_argument("--textos", required=True)
    ap.add_argument("--saida", default="relatorio.json")
    ap.add_argument("--gerar", help="pasta do site; roda o gerador da ARKOS")
    a = ap.parse_args(argv)
    ler = lambda p: json.loads(pathlib.Path(p).read_text(encoding="utf-8")) if p and pathlib.Path(p).exists() else {}
    d = montar(ler(a.placar), ler(a.ofertas), ler(a.funil), ler(a.textos))
    pathlib.Path(a.saida).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok", a.saida, sum(len(b.get("items", [])) for s in d["sections"] for b in s["blocks"] if b["type"] == "ofertas"), "cartões")
    if a.gerar:
        g = gerador()
        if not g:
            sys.exit("gerador do relatório não encontrado (report/arkos-report.mjs)")
        subprocess.run(["node", str(g), a.saida, "--out", a.gerar], check=True, creationflags=0x08000000 if sys.platform == "win32" else 0)
        print("site:", pathlib.Path(a.gerar, "index.html"))


if __name__ == "__main__":
    main()
