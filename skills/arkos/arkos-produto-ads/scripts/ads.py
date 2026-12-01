"""Coleta na Biblioteca de Anúncios da Meta via Apify, para achar produto/oferta escalando.

Etapas (cada uma lê e grava JSON na pasta de trabalho --pasta):
  custo     estima o gasto de uma etapa antes de rodar
  varrer    frases exatas por país -> raw_<PAIS>_<n>.json
  agregar   junta por anunciante -> agregado_<PAIS>.json
  totais    total de anúncios ativos por página ou por nicho -> totais_<modo>.json
  anuncios  até N anúncios de cada finalista -> anuncios/<page_id>.json
  ofertas   números e links por finalista -> ofertas.json
  funil     página de venda e checkout públicos -> funil.json (GET simples, sem login, sem dado pessoal)

Token: variável APIFY_TOKEN (aceita vários separados por vírgula, usados em rodízio). Nunca grava o token.
Teto de gasto: etapa que passa de US$ 5 (estimado) só roda com --confirmo-custo. Quem decide é o prestador.
"""
import argparse
import collections
import concurrent.futures as cf
import datetime as dt
import json
import os
import pathlib
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request


try:  # console do Windows (cp1252) não imprime ≈, → e acentos
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ATOR = "curious_coder~facebook-ads-library-scraper"
US_POR_ANUNCIO = 0.001  # estimativa conservadora (~US$ 1 por mil anúncios); conferir no painel da Apify
TETO_US = 5.0
LIB = "https://www.facebook.com/ads/library/?"


# ---------- links ----------
def url_busca(pais, q, dias=90, exata=True, hoje=None):
    ini = (hoje or dt.date.today()) - dt.timedelta(days=dias)
    p = {"active_status": "active", "ad_type": "all", "country": pais, "q": f'"{q}"' if exata else q, "media_type": "all",
         "search_type": "keyword_exact_phrase" if exata else "keyword_unordered", "start_date[min]": ini.isoformat()}
    return LIB + urllib.parse.urlencode(p)


def url_pagina(pais, pid):
    return LIB + urllib.parse.urlencode({"active_status": "active", "ad_type": "all", "country": pais, "view_all_page_id": pid,
                                         "media_type": "all", "search_type": "page"})


def url_anuncio(aid):
    return f"https://www.facebook.com/ads/library/?id={aid}"


# ---------- Apify ----------
def tokens():
    t = [x.strip() for x in (os.environ.get("APIFY_TOKEN") or os.environ.get("APIFY_API_TOKEN") or "").split(",") if x.strip()]
    if not t:
        sys.exit("Falta o token da Apify: defina APIFY_TOKEN (conta do próprio prestador).")
    return t


def guarda(n_anuncios, confirmo):
    est = n_anuncios * US_POR_ANUNCIO
    print(f"custo estimado: até {n_anuncios} anúncios ≈ US$ {est:.2f}", flush=True)
    if est > TETO_US and not confirmo:
        sys.exit(f"Passa de US$ {TETO_US:.0f}. Confirme com o prestador e rode de novo com --confirmo-custo.")


def apify(tok, urls, limite):
    body = json.dumps({"urls": [{"url": u} for u in urls], "limitPerSource": limite, "count": limite * len(urls)}).encode()
    r = urllib.request.Request(f"https://api.apify.com/v2/acts/{ATOR}/run-sync-get-dataset-items?timeout=290", body,
                               {"Content-Type": "application/json", "Authorization": f"Bearer {tok}"})
    with urllib.request.urlopen(r, timeout=320) as f:
        return json.load(f)


# ---------- etapas ----------
def varrer(a):
    frases = [l.strip() for l in pathlib.Path(a.frases).read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    guarda(len(frases) * a.limite, a.confirmo_custo)
    tok, pasta = tokens(), pathlib.Path(a.pasta)
    pasta.mkdir(parents=True, exist_ok=True)

    def job(i):
        q = frases[i]
        try:
            d = apify(tok[i % len(tok)], [url_busca(a.pais, q, a.dias)], a.limite)
        except Exception as e:
            print("ERRO", a.pais, q, e, flush=True)
            return
        for x in d:
            x["_frase"] = q
        (pasta / f"raw_{a.pais}_{i}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        print("ok", a.pais, q, len(d), "total da busca:", d[0].get("total") if d else None, flush=True)

    with cf.ThreadPoolExecutor(min(8, len(frases) or 1)) as ex:
        list(ex.map(job, range(len(frases))))


def agrupar(anuncios):
    pages = {}
    for x in anuncios:
        pid, s = x.get("page_id"), x.get("snapshot") or {}
        if not pid:
            continue
        p = pages.setdefault(pid, {"pagina": x.get("page_name"), "ads": set(), "copias": 0, "curtidas": s.get("page_like_count"),
                                   "dominios": collections.Counter(), "primeiro": "9999", "textos": [], "frases": set()})
        if x.get("ad_archive_id") in p["ads"]:
            continue
        p["ads"].add(x.get("ad_archive_id"))
        p["copias"] += x.get("collation_count") or 1
        u = s.get("link_url") or ""
        if u:
            p["dominios"][urllib.parse.urlparse(u).netloc.replace("www.", "")] += 1
        d = str(x.get("start_date_formatted") or "")[:10]
        if d and d < p["primeiro"]:
            p["primeiro"] = d
        if x.get("_frase"):
            p["frases"].add(x["_frase"])
        t = (s.get("body") or {}).get("text") if isinstance(s.get("body"), dict) else s.get("title")
        if t and len(p["textos"]) < 2:
            p["textos"].append(re.sub(r"\s+", " ", t)[:220])
    rows = sorted(pages.items(), key=lambda kv: (-len(kv[1]["ads"]), -kv[1]["copias"]))
    return [{"page_id": pid, "pagina": p["pagina"], "anuncios_amostra": len(p["ads"]), "copias": p["copias"], "curtidas": p["curtidas"],
             "dominios": p["dominios"].most_common(3), "primeiro": p["primeiro"] if p["primeiro"] != "9999" else None,
             "frases": sorted(p["frases"]), "texto": p["textos"]} for pid, p in rows]


def agregar(a):
    pasta = pathlib.Path(a.pasta)
    tudo = [x for f in sorted(pasta.glob(f"raw_{a.pais}_*.json")) for x in json.loads(f.read_text(encoding="utf-8"))]
    out = agrupar(tudo)[: a.top]
    (pasta / f"agregado_{a.pais}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in out[:40]:
        print(r["anuncios_amostra"], r["copias"], r["curtidas"], "|", r["pagina"], "|", r["dominios"][:2], "|", (r["texto"] or [""])[0][:100])
    print(f"{len(out)} anunciantes em agregado_{a.pais}.json. Peneire à mão o que não é do tipo pedido -> candidatos.json")


def totais(a):
    itens = json.loads(pathlib.Path(a.entrada).read_text(encoding="utf-8"))  # [{"pais", "page_id"} | {"pais", "q"}]
    urls = [url_pagina(i["pais"], i["page_id"]) if a.modo == "pagina" else url_busca(i["pais"], i["q"], a.dias, exata=False) for i in itens]
    guarda(len(urls) * 10, a.confirmo_custo)
    d = apify(tokens()[0], urls, 10)
    por_url = {}
    for x in d:
        por_url.setdefault(x.get("url") or "", x.get("total"))
    out = []
    for i, u in zip(itens, urls):
        tot = por_url.get(u)
        if tot is None:
            chave = i.get("page_id") or urllib.parse.quote_plus(i.get("q", ""))
            tot = next((v for k, v in por_url.items() if chave and chave in k), None)
        out.append({**i, "total_ativos": tot})
        print(i.get("q") or i.get("page_id"), i["pais"], tot)
    pathlib.Path(a.pasta, f"totais_{a.modo}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def anuncios(a):
    fin = json.loads(pathlib.Path(a.finalistas).read_text(encoding="utf-8"))  # [{"pais", "page_id", "pagina"}]
    guarda(len(fin) * a.limite, a.confirmo_custo)
    tok, dest = tokens(), pathlib.Path(a.pasta, "anuncios")
    dest.mkdir(parents=True, exist_ok=True)

    def job(i):
        f = fin[i]
        try:
            d = apify(tok[i % len(tok)], [url_pagina(f["pais"], f["page_id"])], a.limite)
        except Exception as e:
            print("ERRO", f["page_id"], e, flush=True)
            return
        (dest / f"{f['page_id']}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        print("ok", f.get("pagina"), len(d), flush=True)

    with cf.ThreadPoolExecutor(min(8, len(fin) or 1)) as ex:
        list(ex.map(job, range(len(fin))))


def _dia(x):
    for k in ("start_date_formatted", "start_date"):
        v = x.get(k)
        if not v:
            continue
        try:
            return dt.datetime.utcfromtimestamp(v).date() if isinstance(v, (int, float)) else dt.date.fromisoformat(str(v)[:10])
        except Exception:
            pass
    return None


def _destino(u):
    if not u:
        return ""
    u = u.split("?")[0].split("#")[0]
    return u.rstrip("/") + "/" if u.count("/") <= 3 else u


def _texto(s):
    b = s.get("body") or {}
    t = b.get("text") if isinstance(b, dict) else str(b)
    if not t and s.get("cards"):
        t = (s["cards"][0] or {}).get("body") or ""
    return re.sub(r"\s+", " ", re.sub(r"\{\{.*?\}\}", "", t or "")).strip()


def escala(copias, dias):
    """Escala de um anúncio = cópias agrupadas do mesmo criativo × (1 + dias no ar / 30)."""
    return (copias or 1) * (1 + (dias or 0) / 30)


def resumo_pagina(f, ads, hoje):
    vistos, rows = set(), []
    for x in ads:
        if not isinstance(x, dict) or not x.get("ad_archive_id") or x["ad_archive_id"] in vistos:
            continue
        vistos.add(x["ad_archive_id"])
        s, d = x.get("snapshot") or {}, _dia(x)
        fmt = (s.get("display_format") or "").upper()
        rows.append({"id": x["ad_archive_id"], "copias": x.get("collation_count") or 1, "inicio": d.isoformat() if d else None,
                     "dias": (hoje - d).days if d else None,
                     "formato": "vídeo" if "VIDEO" in fmt or s.get("videos") else ("carrossel" if "CAROUSEL" in fmt or "DCO" in fmt else "imagem"),
                     "destino": _destino(s.get("link_url") or ((s.get("cards") or [{}])[0] or {}).get("link_url")),
                     "texto": _texto(s)[:220], "plataformas": x.get("publisher_platform") or []})
    for r in rows:
        r["escala"] = escala(r["copias"], r["dias"])
    top = sorted(rows, key=lambda r: (-r["escala"], -(r["dias"] or 0)))[:3]
    dias = [r["dias"] for r in rows if r["dias"] is not None]
    return {"pais": f["pais"], "pagina": f.get("pagina"), "page_id": f["page_id"], "biblioteca": url_pagina(f["pais"], f["page_id"]),
            "ativos_total": next((x.get("total") for x in ads if isinstance(x, dict) and x.get("total")), None), "amostra": len(rows),
            "copias_agrupadas": sum(r["copias"] for r in rows), "criativos_30d": sum(1 for d in dias if d <= 30),
            "dias_mediana": int(statistics.median(dias)) if dias else None, "dias_max": max(dias) if dias else None,
            "mais_antigo": min((r["inicio"] for r in rows if r["inicio"]), default=None),
            "formatos": dict(collections.Counter(r["formato"] for r in rows)),
            "plataformas": dict(collections.Counter(p for r in rows for p in r["plataformas"]).most_common(4)),
            "destinos": collections.Counter(r["destino"] for r in rows if r["destino"]).most_common(6),
            "top_anuncios": [{**r, "link": url_anuncio(r["id"])} for r in top]}


def ofertas(a):
    hoje = dt.date.fromisoformat(a.hoje) if a.hoje else dt.date.today()
    fin = json.loads(pathlib.Path(a.finalistas).read_text(encoding="utf-8"))
    out = {}
    for f in fin:
        arq = pathlib.Path(a.pasta, "anuncios", f"{f['page_id']}.json")
        if arq.exists():
            out[f["page_id"]] = o = resumo_pagina(f, json.loads(arq.read_text(encoding="utf-8")), hoje)
            print(o["pagina"], o["ativos_total"], o["amostra"], o["dias_max"], [t["copias"] for t in o["top_anuncios"]])
    pathlib.Path(a.pasta, "ofertas.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------- funil público ----------
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
CHECKOUT = re.compile(r"(pay\.hotmart|hotmart\.com/.*checkout|pay\.kiwify|kiwify\.app|checkout\.|cakto|ticto|kirvano|greenn|eduzz|perfectpay|payt\.|lastlink|hub\.la|hubla|pepper|yampi|buy\.stripe|samcart|thrivecart|clickfunnels|digistore24|clickbank|paykickstart|gumroad|payhip|sendowl|podia|kajabi|teachable|thinkific|/cart|/checkout|lojaintegrada|nuvemshop)", re.I)
FUNIL = re.compile(r"(upsell|downsell|oto|one-?time|upgrade|order.?bump|obrigad|thank|special-offer|oferta-especial)", re.I)
BUMP = re.compile(r"(order bump|orderbump|order_bump|adicione tamb[eé]m|leve tamb[eé]m|aproveite e leve|sim, eu quero|yes, add|add to my order|one-time offer|oferta [úu]nica)", re.I)
ARQUIVO = re.compile(r"\.(js|png|jpe?g|webp|css|svg|gif|woff2?)(\?|$)", re.I)


def _get(u):
    r = urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "pt-BR,en;q=0.8"})
    with urllib.request.urlopen(r, timeout=25) as f:
        return f.geturl(), f.read(1_500_000).decode("utf-8", "replace")


def ler_funil(base, html):
    """Extrai de um HTML os links de checkout, funil e WhatsApp, textos de bump e preços."""
    r = {"checkout": set(), "funil": set(), "whatsapp": set(), "bump": [], "precos": set()}
    achados = {urllib.parse.urljoin(base, h) for h in re.findall(r"""href\s*=\s*["']([^"'#][^"']*)["']""", html, re.I)}
    achados |= set(re.findall(r"https?://[^\s\"'<>\\)]+", html))
    for l in achados:
        if ARQUIVO.search(l) or l.startswith(("mailto:", "tel:", "javascript:")):
            continue
        if "wa.me" in l or "whatsapp" in l:
            r["whatsapp"].add(l)
        elif CHECKOUT.search(l):
            r["checkout"].add(l)
        elif FUNIL.search(urllib.parse.urlparse(l).path):
            r["funil"].add(l)
    for m in BUMP.finditer(html):
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html[max(0, m.start() - 120): m.end() + 160])).strip()
        if not re.search(r'[{}"_=;]', t):
            r["bump"].append(t[:240])
    r["precos"] = set(re.findall(r"(?:R\$|US\$|\$)\s?\d{1,4}(?:[.,]\d{2})?", re.sub(r"<[^>]+>", " ", html)))
    return r


def funil(a):
    ent = json.loads(pathlib.Path(a.entrada).read_text(encoding="utf-8"))  # [{"key": page_id, "urls": [...]}]
    res = {}
    for item in ent:
        acc = {"paginas": [], "checkout": set(), "funil": set(), "whatsapp": set(), "bump": [], "precos": set(), "erros": []}
        for u in item["urls"][:3]:
            try:
                fu, html = _get(u)
            except Exception as e:
                acc["erros"].append(f"{u}: {e}")
                continue
            acc["paginas"].append(fu)
            for k, v in ler_funil(fu, html).items():
                acc[k] = acc[k] | v if isinstance(v, set) else acc[k] + v
            time.sleep(1)
        for c in sorted(acc["checkout"])[:2]:  # bump costuma estar no checkout
            try:
                fu, html = _get(c)
                x = ler_funil(fu, html)
                acc["bump"] += x["bump"]
                acc["precos"] |= x["precos"]
                acc["funil"] |= x["funil"]
            except Exception as e:
                acc["erros"].append(f"checkout {c}: {e}")
            time.sleep(1)
        res[item["key"]] = {k: (sorted(v)[:15] if isinstance(v, set) else v[:15]) for k, v in acc.items()}
        print(item["key"], len(acc["checkout"]), len(acc["funil"]), len(acc["bump"]), acc["erros"][:1], flush=True)
    pathlib.Path(a.pasta, "funil.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


def custo(a):
    est = a.anuncios * US_POR_ANUNCIO
    print(f"{a.anuncios} anúncios ≈ US$ {est:.2f} (estimativa; teto sem confirmação: US$ {TETO_US:.0f})")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="etapa", required=True)
    s = sub.add_parser("custo"); s.add_argument("--anuncios", type=int, required=True); s.set_defaults(f=custo)
    s = sub.add_parser("varrer"); s.add_argument("--pais", required=True); s.add_argument("--frases", required=True)
    s.add_argument("--dias", type=int, default=90); s.add_argument("--limite", type=int, default=400); s.set_defaults(f=varrer)
    s = sub.add_parser("agregar"); s.add_argument("--pais", required=True); s.add_argument("--top", type=int, default=150); s.set_defaults(f=agregar)
    s = sub.add_parser("totais"); s.add_argument("modo", choices=["pagina", "nicho"]); s.add_argument("--entrada", required=True)
    s.add_argument("--dias", type=int, default=90); s.set_defaults(f=totais)
    s = sub.add_parser("anuncios"); s.add_argument("--finalistas", required=True); s.add_argument("--limite", type=int, default=60); s.set_defaults(f=anuncios)
    s = sub.add_parser("ofertas"); s.add_argument("--finalistas", required=True); s.add_argument("--hoje"); s.set_defaults(f=ofertas)
    s = sub.add_parser("funil"); s.add_argument("--entrada", required=True); s.set_defaults(f=funil)
    for p in sub.choices.values():
        p.add_argument("--pasta", default=".")
        p.add_argument("--confirmo-custo", action="store_true")
    a = ap.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
