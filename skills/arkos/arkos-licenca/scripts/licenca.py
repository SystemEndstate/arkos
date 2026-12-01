"""arkos-licenca: emite, verifica e revoga a licença do prestador (papel + clientes + validade).

Formato atual: CHAVE CURTA de 12 caracteres (ex.: K7M4QX9P2HTD), única, sem significado. O servidor guarda
o registro (lid, prestador, plano, validade...) indexado por HMAC(segredo, chave): a chave acompanha toda
requisição e é ela que decide o que a resposta entrega. Registro: ARKOS_CHAVES (padrão: chaves.json do painel).
Formato antigo (ainda aceito):

Formato: ARK1.<payload base64url>.<assinatura base64url>
payload = {"lid", "prestador", "papel", "plano", "clientes", "emitida", "expira", "base"}
plano: "vip" (tudo) ou "membro" (sem e-commerce, TikTok Shop, UGC, VSL e advertorial). Sem campo = membro.
O plano vai dentro do payload assinado: trocar "membro" por "vip" invalida a assinatura.

O segredo de assinatura NUNCA fica em arquivo do repositório nem no pacote: vem de ARKOS_LICENCA_SEGREDO
(só na máquina do dono / no servidor da arkos-base). O prestador só guarda a licença (~/.arkos/licenca.txt).

Uso:
  python licenca.py emitir    --prestador ana --papel prestador --plano membro --clientes clinica-a,loja-b --dias 90 [--dono-confirma]
  python licenca.py verificar --licenca ARK1...  [--revogadas revogadas.json] [--cliente X]
  python licenca.py revogar   --lid L --revogadas revogadas.json --motivo "..." [--dono-confirma]
Saída: 0 ok · 2 recusa · 3 exceção tratada · verificar inválida = 401 no JSON e código 4.
"""
import argparse, base64, hashlib, hmac, json, os, re, secrets, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

PAPEIS = ("prestador", "revisor", "dono")
PLANOS = ("vip", "membro")
ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sem 0/O, 1/I/L: dá para ditar e digitar
TAM_CHAVE = 12
_CURTA = re.compile(rf"[{ALFABETO}]{{{TAM_CHAVE}}}")


def normalizar(chave):
    """Aceita com espaço, hífen ou minúscula: 'k7m4-qx9p-2htd' -> 'K7M4QX9P2HTD'."""
    return re.sub(r"[\s-]", "", str(chave or "")).upper()


def eh_curta(chave):
    return bool(_CURTA.fullmatch(normalizar(chave)))


def nova_chave():
    return "".join(secrets.choice(ALFABETO) for _ in range(TAM_CHAVE))


def digest(chave):
    """Índice da chave no registro: HMAC com o segredo (o registro vazado sozinho não revela nem gera chave)."""
    return hmac.new(segredo(), b"arkos-chave-v1:" + normalizar(chave).encode(), hashlib.sha256).hexdigest()


_cache_reg = {}


def ler_registro(arq=None):
    """{h: payload} a partir do registro {lid: payload-com-h}. Relido só quando o arquivo muda."""
    f = Path(arq or os.environ.get("ARKOS_CHAVES") or "chaves.json")
    try:
        m = f.stat().st_mtime_ns
    except OSError:
        return {}
    c = _cache_reg.get(str(f))
    if c and c[0] == m:
        return c[1]
    try:
        reg = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return c[1] if c else {}
    idx = {p["h"]: {**p, "lid": lid} for lid, p in reg.items() if isinstance(p, dict) and p.get("h")}
    _cache_reg[str(f)] = (m, idx)
    return idx


def plano_de(p):
    """Plano efetivo do payload já verificado: só "vip" explícito é vip; ausente ou qualquer outro valor = membro."""
    return "vip" if (p or {}).get("plano") == "vip" else "membro"


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def segredo():
    s = os.environ.get("ARKOS_LICENCA_SEGREDO", "")
    if len(s) < 32:
        raise SystemExit("ARKOS_LICENCA_SEGREDO ausente ou curto (mínimo 32 caracteres). Só o dono tem.")
    return s.encode()


def agora():
    return datetime.now(timezone.utc).replace(microsecond=0)


def _validar(prestador, papel, clientes, dias, dono_confirma, plano):
    if not dono_confirma:
        return None, "recusado: só o dono emite licença (passe --dono-confirma depois de revisar papel e clientes)"
    if papel not in PAPEIS:
        return None, f"papel inválido: {papel} (opções: {', '.join(PAPEIS)})"
    if papel != "dono" and not clientes:
        return None, "licença de prestador/revisor precisa de pelo menos 1 cliente"
    if plano not in PLANOS:
        return None, f"plano inválido: {plano} (opções: {', '.join(PLANOS)})"
    if not 1 <= dias <= 365:
        return None, "validade entre 1 e 365 dias"
    if not all(re.fullmatch(r"[a-z0-9][a-z0-9-]*", c) for c in clientes):
        return None, "cliente precisa ser slug"
    return True, None


def emitir_curta(prestador, papel, clientes, dias, dono_confirma, base="https://base.arkos.local", plano="membro", existentes=()):
    """(chave de 12, payload com 'h'). Quem chama grava o payload no registro (painel: chaves.json)."""
    ok, erro = _validar(prestador, papel, clientes, dias, dono_confirma, plano)
    if not ok:
        return None, erro
    usados = set(existentes)
    while True:
        chave = nova_chave()
        h = digest(chave)
        if h not in usados:
            break
    t = agora()
    p = {"lid": secrets.token_hex(8), "prestador": prestador, "papel": papel, "plano": plano, "clientes": sorted(set(clientes)),
         "emitida": t.isoformat(), "expira": (t + timedelta(days=dias)).isoformat(), "base": base, "h": h}
    return chave, p


def emitir(prestador, papel, clientes, dias, dono_confirma, base="https://base.arkos.local", plano="membro"):
    ok, erro = _validar(prestador, papel, clientes, dias, dono_confirma, plano)
    if not ok:
        return None, erro
    t = agora()
    p = {"lid": secrets.token_hex(8), "prestador": prestador, "papel": papel, "plano": plano, "clientes": sorted(set(clientes)),
         "emitida": t.isoformat(), "expira": (t + timedelta(days=dias)).isoformat(), "base": base}
    corpo = b64(json.dumps(p, separators=(",", ":"), sort_keys=True).encode())
    sig = b64(hmac.new(segredo(), corpo.encode(), hashlib.sha256).digest())
    return f"ARK1.{corpo}.{sig}", p


def verificar(lic, revogadas=None, cliente=None, quando=None, registro=None):
    """Devolve (ok, motivo, payload). Chave curta: busca no registro do servidor. ARK1: assinatura em tempo constante."""
    if eh_curta(lic):
        p = ler_registro(registro).get(digest(lic))
        if not p:
            return False, "chave desconhecida", None
        return _regras(p, revogadas, cliente, quando)
    try:
        pre, corpo, sig = lic.strip().split(".")
        if pre != "ARK1":
            return False, "formato desconhecido", None
        esperado = b64(hmac.new(segredo(), corpo.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(esperado, sig):
            return False, "assinatura inválida (licença alterada ou de outra base)", None
        p = json.loads(unb64(corpo))
    except (ValueError, json.JSONDecodeError):
        return False, "licença malformada", None
    return _regras(p, revogadas, cliente, quando)


def _regras(p, revogadas, cliente, quando):
    if (quando or agora()) >= datetime.fromisoformat(p["expira"]):
        return False, "licença vencida", p
    if p["lid"] in set(revogadas or []):
        return False, "licença revogada", p
    if cliente and p["papel"] != "dono" and cliente not in p["clientes"]:
        return False, f"cliente {cliente} fora da licença", p
    return True, "ok", p


def ler_revogadas(arq):
    f = Path(arq) if arq else None
    if not f or not f.exists():
        return {}
    return json.loads(f.read_text(encoding="utf-8"))


def revogar(lid, arq, motivo, dono_confirma):
    if not dono_confirma:
        return "recusado: só o dono revoga (passe --dono-confirma)"
    if not motivo:
        return "motivo obrigatório (vai para a auditoria)"
    r = ler_revogadas(arq)
    r[lid] = {"quando": agora().isoformat(), "motivo": motivo}
    Path(arq).parent.mkdir(parents=True, exist_ok=True)
    Path(arq).write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    return None


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8"); sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["emitir", "verificar", "revogar"])
    for o in ("--prestador", "--papel", "--plano", "--clientes", "--licenca", "--revogadas", "--cliente", "--lid", "--motivo", "--base", "--registro"):
        ap.add_argument(o)
    ap.add_argument("--formato", choices=["curta", "ark1"], default="curta")
    ap.add_argument("--dias", type=int, default=90); ap.add_argument("--dono-confirma", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "emitir":
        clientes = [c for c in (a.clientes or "").split(",") if c]
        if a.formato == "ark1":
            lic, p = emitir(a.prestador, a.papel, clientes, a.dias, a.dono_confirma, a.base or "https://base.arkos.local", a.plano or "membro")
        else:  # chave curta: grava no registro que o servidor lê
            arq = Path(a.registro or os.environ.get("ARKOS_CHAVES") or "chaves.json")
            reg = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
            lic, p = emitir_curta(a.prestador, a.papel, clientes, a.dias, a.dono_confirma, a.base or "https://base.arkos.local",
                                  a.plano or "membro", existentes=[v.get("h") for v in reg.values() if isinstance(v, dict)])
            if lic:
                reg[p["lid"]] = {k: v for k, v in p.items() if k != "lid"}
                arq.parent.mkdir(parents=True, exist_ok=True)
                tmp = arq.with_suffix(".tmp"); tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8"); os.replace(tmp, arq)
        if not lic:
            print(p, file=sys.stderr); return 2
        print(json.dumps({"licenca": lic, "payload": {k: v for k, v in p.items() if k != "h"}}, ensure_ascii=False)); return 0
    if a.cmd == "verificar":
        ok, motivo, p = verificar(a.licenca or "", ler_revogadas(a.revogadas), a.cliente, registro=a.registro)
        print(json.dumps({"status": 200 if ok else 401, "motivo": motivo, "papel": (p or {}).get("papel"), "plano": plano_de(p) if ok else None}, ensure_ascii=False))
        return 0 if ok else 4
    erro = revogar(a.lid, a.revogadas, a.motivo, a.dono_confirma)
    if erro:
        print(erro, file=sys.stderr); return 2
    print(json.dumps({"revogada": a.lid}, ensure_ascii=False)); return 0


if __name__ == "__main__":
    sys.exit(main())
