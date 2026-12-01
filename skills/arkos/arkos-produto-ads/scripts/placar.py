"""Nota de 0 a 30 (régua produto-ads-30) e corte do top N por país.

Uso: python placar.py candidatos.json [--ofertas ofertas.json] [--top 10] [--saida placar.json]

candidatos.json: lista de
  {"page_id", "pais", "nome", "nicho", "ativos", "curtidas", "prova_declarada"?, "nicho_ativos"?,
   "julgamento": {"A1": 1, "A2": 0, ... "F30": 1}, "justificativa"?: {"A1": "..."}}
O bloco B NÃO vem do julgamento: sai dos números (ativos, nicho, dias no ar, cópias, curtidas/prova).
Dias no ar e cópias vêm de ofertas.json (etapa "ofertas" do ads.py) quando existir; senão de "dias_max",
"copias" e "amostra" no próprio candidato. Critério sem julgamento conta 0 e aparece em "sem_julgamento".
"""
import argparse
import json
import pathlib
import sys


try:  # console do Windows (cp1252) não imprime ≈, → e acentos
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

AQUI = pathlib.Path(__file__).resolve().parent
REGUA = json.loads((AQUI.parent / "regua-30.json").read_text(encoding="utf-8"))
BLOCOS = REGUA["blocos"]
NOMES = {c["id"]: c["nome"] for b in BLOCOS for c in b["criterios"]}


def bloco_b(c, o=None):
    o = o or {}
    ativos = c.get("ativos") or o.get("ativos_total") or 0
    dias = o.get("dias_max", c.get("dias_max")) or 0
    copias = o.get("copias_agrupadas", c.get("copias")) or 0
    amostra = o.get("amostra", c.get("amostra")) or 0
    nicho = c.get("nicho_ativos")
    return {"B6": int(ativos >= 50),
            "B7": int(bool(c.get("nicho_grande")) or (nicho is not None and nicho >= 8000)),
            "B8": int(dias >= 90),
            "B9": int(bool(amostra) and copias / amostra > 1.2),
            "B10": int((c.get("curtidas") or 0) >= 1000 or (c.get("prova_declarada") or 0) >= 10000)}


def pontuar(c, o=None):
    j = {k: int(bool(v)) for k, v in (c.get("julgamento") or {}).items() if k in NOMES and not k.startswith("B")}
    crit = {**j, **bloco_b(c, o)}
    sem = [cid for cid in NOMES if cid not in crit]
    blocos = {b["sigla"]: sum(crit.get(x["id"], 0) for x in b["criterios"]) for b in BLOCOS}
    return {**{k: c[k] for k in c if k != "julgamento"}, "criterios": crit, "blocos": blocos, "total": sum(blocos.values()),
            "perde": [NOMES[cid] for cid in NOMES if not crit.get(cid)], "sem_julgamento": sem}


def ranquear(cands, ofertas=None, top=10):
    ofertas = ofertas or {}
    out = [pontuar(c, ofertas.get(c.get("page_id"))) for c in cands]
    res = {}
    for pais in dict.fromkeys(o["pais"] for o in out):
        L = sorted([o for o in out if o["pais"] == pais], key=lambda o: (-o["total"], -(o.get("ativos") or 0)))
        for i, o in enumerate(L, 1):
            o["posicao"] = i
        res[pais] = {"top": L[:top], "fora": L[top:]}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("candidatos")
    ap.add_argument("--ofertas")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--saida", default="placar.json")
    a = ap.parse_args(argv)
    cands = json.loads(pathlib.Path(a.candidatos).read_text(encoding="utf-8"))
    of = json.loads(pathlib.Path(a.ofertas).read_text(encoding="utf-8")) if a.ofertas else {}
    res = ranquear(cands, of, a.top)
    pathlib.Path(a.saida).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for pais, g in res.items():
        print("==", pais)
        for o in g["top"]:
            aviso = f"  (sem julgamento: {len(o['sem_julgamento'])})" if o["sem_julgamento"] else ""
            print(o["total"], o["blocos"], o.get("ativos"), o.get("nome", "")[:50] + aviso)


if __name__ == "__main__":
    main()
