"""Projeção de renda fixa: bruto, IOF, IR, custódia e líquido.

Convenções: taxas anuais em fração (0.1365), base 252 dias úteis; IR e IOF por dias corridos.
"""
from datetime import date, timedelta

from .calendario import dias_uteis, du, soma_meses
from .regras import R, aliquota_regressiva, impostos

INDEXADORES = {"CDI_PCT": "% do CDI", "CDI_MAIS": "CDI +", "SELIC_MAIS": "Selic +", "PRE": "prefixado", "IPCA_MAIS": "IPCA +", "POUPANCA": "poupança"}


class Grade:
    """Fatores diários do cenário entre d0 e d1, compartilhados por todos os produtos."""

    def __init__(self, cen, d0, d1):
        self.cen, self.d0, self.d1 = cen, d0, d1
        self.dias = dias_uteis(d0, d1)
        self.cdi = [(1 + cen.cdi(d)) ** (1 / 252) - 1 for d in self.dias]
        self.selic = [(1 + cen.selic(d)) ** (1 / 252) - 1 for d in self.dias]
        self.ipca = [(1 + cen.ipca(d)) ** (1 / 252) - 1 for d in self.dias]
        f = g = 1.0
        for i, c in zip(self.ipca, self.cdi):
            f *= 1 + i
            g *= 1 + c
        self.ipca_acum, self.cdi_acum = f, g

    def marcos(self, n=60):
        meses, k = [], 1
        while soma_meses(self.d0, k) < self.d1:
            meses.append(soma_meses(self.d0, k))
            k += 1
        passo = max(1, len(meses) // n)
        return meses[passo - 1::passo] + [self.d1]


def passo_diario(idx, taxa, g, i):
    if idx == "CDI_PCT":
        return 1 + g.cdi[i] * taxa
    if idx == "CDI_MAIS":
        return (1 + g.cdi[i]) * (1 + taxa) ** (1 / 252)
    if idx == "SELIC_MAIS":
        return (1 + g.selic[i]) * (1 + taxa) ** (1 / 252)
    if idx == "PRE":
        return (1 + taxa) ** (1 / 252)
    if idx == "IPCA_MAIS":
        return (1 + g.ipca[i]) * (1 + taxa) ** (1 / 252)
    raise ValueError(f"indexador desconhecido: {idx}")


def valida(o, valor, d0, d1):
    """Checa se o papel poderia existir e se dá para sair na data pedida. Retorna (elegivel, alertas)."""
    p, al, ok = R["produtos"][o["tipo"]], [], True
    venc = o.get("vencimento") or d1
    idx = o["indexador"]
    chave = "prazo_min_meses_ipca" if idx == "IPCA_MAIS" and "prazo_min_meses_ipca" in p else "prazo_min_meses"
    minimo = p.get(chave)
    inicio = min(d0, o.get("emissao") or d0)
    if minimo and venc < soma_meses(inicio, minimo) - timedelta(days=5):
        al.append(("grave", f"Este papel não deveria existir: {p['nome']} {'corrigida pelo IPCA ' if 'ipca' in chave else ''}tem prazo mínimo de {minimo} meses."))
        ok = False
    if p.get("valor_min") and valor < p["valor_min"]:
        al.append(("grave", f"{p['nome']} exige aplicação mínima de R$ {p['valor_min']:,.0f}.".replace(",", ".")))
        ok = False
    if venc <= d0:
        al.append(("grave", "O vencimento é anterior à data da aplicação."))
        ok = False
    if o["tipo"] == "POUPANCA" and idx != "POUPANCA":
        raise ValueError("poupança só aceita o indexador poupança")
    if venc > d1 and o["tipo"] not in ("TESOURO", "POUPANCA") and not o.get("liquidez_diaria"):
        al.append(("grave", f"Vence em {venc:%d/%m/%Y}, depois do seu prazo, e não tem liquidez diária: você não conseguiria resgatar na data."))
        ok = False
    return ok, al


def projeta(o, valor, g, reinv_cdi=1.0, choque_saida=0.0):
    """Projeta uma oferta até g.d1. Se vencer antes, o líquido é reaplicado a reinv_cdi do CDI (tributado)."""
    p = R["produtos"][o["tipo"]]
    d0, d1, idx, taxa = g.d0, g.d1, o["indexador"], o.get("taxa", 0.0)
    venc = min(o.get("vencimento") or d1, date(2100, 1, 1))
    emissao = max(o.get("emissao") or d0, o.get("integralizacao") or o.get("emissao") or d0)
    fim = min(venc, d1)
    marcos = g.marcos()
    tes = o["tipo"] == "TESOURO"
    y1 = taxa + o.get("spread_saida", 0.0) + (choque_saida if idx != "SELIC_MAIS" else 0.0)

    def preco_saida(v, d):
        if tes and d < venc:
            return v * ((1 + taxa) / (1 + y1)) ** (du(d, venc) / 252)
        return v

    def fecha(v, cust, d):
        b = preco_saida(v, d)
        iof, ir, aliq = impostos(valor, b, p["trib"], (d - d0).days, emissao)
        return b, iof, ir, aliq, b - iof - ir - cust

    pontos, v, cust, k = [(d0, valor)], valor, 0.0, 0
    if idx == "POUPANCA":
        serie, n, d = [], 1, soma_meses(d0, 1)
        while d <= d1:
            ini = soma_meses(d0, n - 1)
            s, tr = g.cen.selic(ini), g.cen.tr_mes(ini)
            q = R["poupanca"]
            rend = q["fixo_mes"] if s > q["selic_gatilho"] else (1 + q["fracao_selic"] * s) ** (1 / 12) - 1
            v *= (1 + tr) * (1 + rend)
            serie.append((d, v))
            n += 1
            d = soma_meses(d0, n)
        for m in marcos:
            pontos.append((m, max([valor] + [x for dd, x in serie if dd <= m])))
        res = (v, 0.0, 0.0, 0.0, v)
    else:
        i = 0
        ct = R["custodia_tesouro"]
        res = None
        principal2 = v2 = None
        for i, d in enumerate(g.dias):
            while marcos[k] <= d and marcos[k] < fim:
                pontos.append((marcos[k], fecha(v, cust, marcos[k])[4]))
                k += 1
            if d >= fim:
                break
            if tes:
                cust += max(0.0, v - (ct["isencao_selic"] if idx == "SELIC_MAIS" else 0)) * ct["taxa"] / 252
            v *= passo_diario(idx, taxa, g, i)
        res = fecha(v, cust, fim)
        if fim == d1:
            pontos.append((d1, res[4]))
        else:  # venceu antes: reaplica o líquido
            principal2 = v2 = res[4]
            liq2 = lambda dd: v2 - (v2 - principal2) * aliquota_regressiva((dd - fim).days) * (v2 > principal2)
            for j in range(i, len(g.dias)):
                if g.dias[j] < fim:
                    continue
                while k < len(marcos) and marcos[k] <= g.dias[j]:
                    if marcos[k] >= fim:
                        pontos.append((marcos[k], liq2(marcos[k])))
                    k += 1
                v2 *= 1 + g.cdi[j] * reinv_cdi
            pontos.append((d1, liq2(d1)))
            ir2 = v2 - liq2(d1)
            res = (res[0] + v2 - principal2, res[1], res[2] + ir2, res[3], liq2(d1))
    bruto, iof, ir, aliq, liq = res
    n = max(1, len(g.dias))
    aa = (liq / valor) ** (252 / n) - 1
    return {"bruto": bruto, "iof": iof, "ir": ir, "aliquota": aliq, "custodia": cust, "liquido": liq,
            "ganho": liq - valor, "aa": aa, "real_aa": (liq / valor / g.ipca_acum) ** (252 / n) - 1,
            "pontos": pontos, "reaplicado": venc < d1 and idx != "POUPANCA", "saida_antecipada": tes and venc > d1}


def cdb_equivalente(ganho_liq, valor, g, trib="regressivo", emissao=None):
    """Qual % do CDI um CDB pagaria para render o mesmo líquido até d1."""
    def liq(p):
        v = valor
        for c in g.cdi:
            v *= 1 + c * p
        iof, ir, _ = impostos(valor, v, trib, (g.d1 - g.d0).days, emissao or g.d0)
        return v - iof - ir - valor
    if ganho_liq <= 0:
        return 0.0
    a, b = 0.0, 5.0
    for _ in range(40):
        m = (a + b) / 2
        a, b = (m, b) if liq(m) < ganho_liq else (a, m)
    return (a + b) / 2


def rotulo(o):
    t = o.get("taxa", 0) * 100
    n = lambda x: f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return {"CDI_PCT": f"{n(t)}% do CDI", "CDI_MAIS": f"CDI + {n(t)}%", "SELIC_MAIS": f"Selic + {n(t)}%",
            "PRE": f"{n(t)}% ao ano", "IPCA_MAIS": f"IPCA + {n(t)}%", "POUPANCA": "regra da poupança"}[o["indexador"]]
