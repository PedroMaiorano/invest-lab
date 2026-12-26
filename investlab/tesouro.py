"""Raio-x de cada título do Tesouro: líquido até o vencimento, sensibilidade a juros e posição da taxa no histórico."""
from datetime import date, timedelta

from . import fontes
from .calendario import du, soma_meses
from .cenario import Cenario
from .motor import Grade, cdb_equivalente, projeta
from .regras import R, aliquota_regressiva

ZERO = {"Tesouro Selic": "SELIC_MAIS", "Tesouro Prefixado": "PRE", "Tesouro IPCA+": "IPCA_MAIS"}
CUPOM = {"Tesouro Prefixado com Juros Semestrais": ("PRE", 0.10), "Tesouro IPCA+ com Juros Semestrais": ("IPCA_MAIS", 0.06)}
RENDA = {"Tesouro Renda+ Aposentadoria Extra": 240, "Tesouro Educa+": 60}
EXPLICA = {
    "Tesouro Selic": "Acompanha os juros do dia. É o que menos oscila se você vender antes.",
    "Tesouro Prefixado": "Taxa travada hoje. Se vender antes do vencimento, o preço pode ter caído.",
    "Tesouro IPCA+": "Inflação mais uma taxa travada. Protege o poder de compra; oscila bastante no caminho.",
    "Tesouro Prefixado com Juros Semestrais": "Taxa travada, com pagamento de juros a cada 6 meses.",
    "Tesouro IPCA+ com Juros Semestrais": "Inflação mais taxa, com pagamento de juros a cada 6 meses.",
    "Tesouro IGPM+ com Juros Semestrais": "Corrigido pelo IGP-M. Não é mais vendido; só recompra.",
    "Tesouro Renda+ Aposentadoria Extra": "Junta agora e recebe uma renda mensal corrigida pela inflação por 20 anos.",
    "Tesouro Educa+": "Junta agora e recebe parcelas mensais corrigidas pela inflação por 5 anos.",
}


def fluxos(tipo, venc, hoje):
    """[(data, fração do valor nominal)] para títulos sem cupom, com cupom e de renda. Em termos reais quando indexado."""
    if tipo in RENDA:
        n = RENDA[tipo]
        return [(d, 1 / n) for d in (soma_meses(venc, -i) for i in range(n - 1, -1, -1)) if d > hoje]
    if tipo in CUPOM:
        c = (1 + CUPOM[tipo][1]) ** .5 - 1
        ds, k = [], 0
        while soma_meses(venc, -6 * k) > hoje:
            ds.append(soma_meses(venc, -6 * k))
            k += 1
        return [(d, c + (d == venc)) for d in reversed(ds)]
    return [(venc, 1.0)]


def preco(fl, y, hoje):
    return sum(v / (1 + y) ** (du(hoje, d) / 252) for d, v in fl)


def tir(pago, fl, hoje):
    """Taxa anual (base 252) que iguala o que se paga ao que se recebe."""
    a, b = -0.5, 2.0
    for _ in range(60):
        m = (a + b) / 2
        a, b = (m, b) if preco(fl, m, hoje) > pago else (a, m)
    return (a + b) / 2


def liquido_cupom(tipo, venc, y, cen, hoje):
    """TIR líquida de um título com cupom: IR em cada pagamento pela tabela do dia, custódia de 0,20% ao ano."""
    idx, _ = CUPOM[tipo]
    fl = fluxos(tipo, venc, hoje)
    p0 = preco(fl, y, hoje)
    # quem compra no meio do semestre paga pelos juros já corridos e só é tributado pela parte que é sua
    ult = soma_meses(fl[0][0], -6)
    minha = du(hoje, fl[0][0]) / max(1, du(ult, fl[0][0]))
    limpo = p0 - ((1 + CUPOM[tipo][1]) ** .5 - 1) * (1 - minha)
    infl, d0, liq = 1.0, hoje, []
    for d, v in fl:
        if idx == "IPCA_MAIS":
            infl *= (1 + cen.ipca(d0 + (d - d0) / 2)) ** (du(d0, d) / 252)
        juro = v - (1.0 if d == venc else 0.0)
        nominal = v * infl
        ganho = juro * infl * (minha if d == fl[0][0] else 1.0) + (max(0.0, infl - limpo) if d == venc else 0.0)  # no fim, tributa também a correção e o deságio
        cust = R["custodia_tesouro"]["taxa"] * (d - d0).days / 365 * infl * p0
        liq.append((d, nominal - ganho * aliquota_regressiva((d - hoje).days) - cust))
        d0 = d
    return tir(p0, liq, hoje)


def lista(valor, base=None):
    base = base or fontes.base_cenario()
    hoje, t = date.today(), fontes.tesouro_atual()
    cen, out = Cenario(base), []
    if not t["data"]:
        return {"data": None, "baixando": t["baixando"], "titulos": []}
    d5 = (hoje - timedelta(1826)).isoformat()
    with fontes.con() as c:
        hist = {}
        for tipo, venc, d, tc in c.execute("SELECT tipo,venc,d,tc FROM tesouro WHERE d>=? AND venc>? AND tc IS NOT NULL ORDER BY d", (d5, hoje.isoformat())):
            hist.setdefault((tipo, venc), []).append((d, tc))
    ha30, ha365 = (hoje - timedelta(30)).isoformat(), (hoje - timedelta(365)).isoformat()
    grades = {}
    for x in t["titulos"]:
        tipo, venc = x["tipo"], date.fromisoformat(x["venc"])
        y = (x["taxa_compra"] or 0) / 100
        h = hist.get((tipo, x["venc"]), [])
        antes = lambda corte: next((v for d, v in reversed(h) if d <= corte), None)
        z = dict(x, explica=EXPLICA.get(tipo, ""), anos=(venc - hoje).days / 365.25, var30=None, var365=None, posicao=None, liquido_aa=None, cdb_equiv=None, ganho=None, minimo=None,
                 renda_de=None, renda_ate=None, cupom=tipo in CUPOM or "IGPM" in tipo)
        for k, corte in (("var30", ha30), ("var365", ha365)):
            v = antes(corte)
            z[k] = x["taxa_compra"] - v if v is not None else None
        if len(h) > 120:
            z["posicao"] = sum(v <= x["taxa_compra"] for _, v in h) / len(h)
        z["dias_hist"] = len(h)
        if tipo in RENDA:
            z["renda_de"], z["renda_ate"] = venc.year - RENDA[tipo] // 12 + 1, venc.year
        if "IGPM" not in tipo:
            fl = fluxos(tipo, venc, hoje)
            z["sens1"] = preco(fl, y + .01, hoje) / preco(fl, y, hoje) - 1
        else:
            z["sens1"] = None
        if tipo == "Tesouro Selic":
            z["sens1"] = 0.0  # rende o juro do dia: a alta da Selic não derruba o preço
        z["minimo"] = max(1.0, x["pu_compra"] * .01) if x["pu_compra"] else None  # compra mínima: 1% de um título
        if (venc - hoje).days > 30 and (tipo in ZERO or tipo in CUPOM):
            g = grades.setdefault(venc, None) or Grade(cen, hoje, venc)
            grades[venc] = g
            if tipo in ZERO:
                r = projeta({"tipo": "TESOURO", "indexador": ZERO[tipo], "taxa": y, "vencimento": venc}, valor, g)
                z["liquido_aa"], z["ganho"] = r["aa"], r["ganho"]
                z["cdb_equiv"] = cdb_equivalente(r["ganho"], valor, g)
            else:
                z["liquido_aa"] = liquido_cupom(tipo, venc, y, cen, hoje)
                z["cdb_equiv"] = cdb_equivalente(valor * ((1 + z["liquido_aa"]) ** (len(g.dias) / 252) - 1), valor, g)
        out.append(z)
    return {"data": t["data"], "baixando": t["baixando"], "titulos": out}


def historico(tipo, venc):
    h = [(d, tc) for d, _, _, tc, _ in fontes.tesouro_hist(tipo, venc) if tc is not None]
    p = max(1, len(h) // 400)
    return {"pontos": h[::p] + ([h[-1]] if h and (len(h) - 1) % p else [])}
