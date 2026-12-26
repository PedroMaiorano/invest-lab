"""Calculadoras: taxa equivalente, juntar todo mês, meta, viver de renda e marcação a mercado."""
from bisect import bisect_left
from datetime import date
from math import log

from .calendario import du, soma_meses
from .motor import Grade, cdb_equivalente, passo_diario
from .regras import R, impostos


# ---------- taxa equivalente ----------
def _bruto(tipo_taxa, taxa, g):
    v = 1.0
    if tipo_taxa not in ("CDI_PCT", "PRE", "IPCA_MAIS", "CDI_MAIS"):
        raise ValueError("Tipo de taxa desconhecido.")
    for i in range(len(g.dias)):
        v *= passo_diario(tipo_taxa, taxa, g, i)
    return v


def equivalencia(tipo_taxa, taxa, trib, g, emissao=None):
    """Uma taxa conhecida vira todas as outras que dariam o mesmo líquido no prazo de g."""
    emissao = emissao or g.d0
    dias, n = (g.d1 - g.d0).days, len(g.dias)
    if n == 0:
        raise ValueError("Prazo curto demais.")
    v = _bruto(tipo_taxa, taxa, g)
    iof, ir, aliq = impostos(1.0, v, trib, dias, emissao)
    ganho = v - iof - ir - 1
    out = []
    for t in ("regressivo", "incentivado", "isento"):
        i1, r1, a1 = impostos(1.0, 2.0, t, dias, emissao)
        bruto = 1 + ganho / (1 - i1 - r1)  # bruto necessário para o mesmo líquido
        out.append({"trib": t, "aliquota": a1, "cdi_pct": cdb_equivalente(ganho, 1.0, g, t, emissao), "pre": bruto ** (252 / n) - 1, "ipca": (bruto / g.ipca_acum) ** (252 / n) - 1})
    return {"bruto": v - 1, "imposto": iof + ir, "aliquota": aliq, "liquido": ganho, "liquido_aa": (1 + ganho) ** (252 / n) - 1, "linhas": out}


def equivalencia_por_prazo(tipo_taxa, taxa, trib, cen, d0, emissao=None, meses=(6, 12, 24, 36, 60)):
    out = []
    for m in meses:
        r = equivalencia(tipo_taxa, taxa, trib, Grade(cen, d0, soma_meses(d0, m)), emissao)
        out.append({"meses": m, "liquido_aa": r["liquido_aa"], "cdb": r["linhas"][0]["cdi_pct"], "lci": r["linhas"][1]["cdi_pct"]})
    return out


# ---------- juntar todo mês ----------
class Cofrinho:
    """Valor líquido de aportes mensais num investimento. Cada aporte tem seu próprio relógio de IR.

    Supõe a mesma taxa em todos os aportes e renovação automática no vencimento.
    """

    def __init__(self, o, g, meses):
        self.o, self.p, self.meses, self.g = o, R["produtos"][o["tipo"]], meses, g
        self.datas = [soma_meses(g.d0, m) for m in range(meses + 1)]
        self.idx = [1.0]
        if o["indexador"] == "POUPANCA":
            q = R["poupanca"]
            for m in range(meses):
                s = g.cen.selic(self.datas[m])
                r = q["fixo_mes"] if s > q["selic_gatilho"] else (1 + q["fracao_selic"] * s) ** (1 / 12) - 1
                self.idx.append(self.idx[-1] * (1 + r) * (1 + g.cen.tr_mes(self.datas[m])))
        else:
            # custódia do Tesouro como arrasto diário; na Selic há isenção até R$ 10 mil, então ela só pesa em saldo grande
            arrasto = 1 - R["custodia_tesouro"]["taxa"] / 252 if o["tipo"] == "TESOURO" and o["indexador"] != "SELIC_MAIS" else 1.0
            cortes = [bisect_left(g.dias, d) for d in self.datas]
            v = 1.0
            for m in range(meses):
                for i in range(cortes[m], cortes[m + 1]):
                    v *= passo_diario(o["indexador"], o.get("taxa", 0.0), g, i) * arrasto
                self.idx.append(v)
        self.ipca = [1.0]
        cortes, f = [bisect_left(g.dias, d) for d in self.datas], 1.0
        for m in range(meses):
            for i in range(cortes[m], cortes[m + 1]):
                f *= 1 + g.ipca[i]
            self.ipca.append(f)

    def valor(self, tranches, m):
        """tranches: [(mês, valor)]. Retorna (líquido, bruto, imposto) se tudo fosse sacado no mês m."""
        liq = bru = 0.0
        for k, a in tranches:
            if k > m or a == 0:
                continue
            b = a * self.idx[m] / self.idx[k]
            iof, ir, _ = impostos(a, b, self.p["trib"], max(1, (self.datas[m] - self.datas[k]).days), max(self.datas[k], self.o.get("emissao") or self.datas[k])) if m > k else (0, 0, 0)
            bru += b
            liq += b - iof - ir
        return liq, bru, bru - liq

    def tranches(self, inicial, aporte, corrige):
        return [(0, inicial)] + [(m, aporte * (self.ipca[m] if corrige else 1)) for m in range(1, self.meses + 1)]


def juntar(ofertas, g, meses, inicial, aporte, corrige=False):
    out, pontos = [], sorted({0, meses, *range(0, meses + 1, max(1, meses // 60))})
    inv = None
    for o in ofertas:
        c = Cofrinho(o, g, meses)
        tr = c.tranches(inicial, aporte, corrige)
        if inv is None:
            inv = [sum(a for k, a in tr if k <= m) for m in pontos]
        pts = [c.valor(tr, m) for m in pontos]
        liq, bru, imp = pts[-1]
        out.append({"id": o.get("id"), "nome": o["nome"], "liquido": liq, "imposto": imp, "real": liq / c.ipca[-1], "pontos": [x[0] for x in pts],
                    "fora_fgc": max(0.0, bru - R["fgc"]["limite_emissor"]) if c.p["fgc"] else None})
    return {"meses": pontos, "datas": [soma_meses(g.d0, m).isoformat() for m in pontos], "investido": inv, "linhas": out}


def _aporte_para(alvo, c, inicial, corrige):
    """O líquido é linear no aporte: basta medir com zero e com R$ 1."""
    base = c.valor([(0, inicial)], c.meses)[0]
    um = c.valor(c.tranches(0, 1.0, corrige), c.meses)[0]
    return max(0.0, (alvo - base) / um)


def meta(o, g, meses, quero, inicial, corrige=False):
    c = Cofrinho(o, g, meses)
    alvo = quero * c.ipca[-1]
    a = _aporte_para(alvo, c, inicial, corrige)
    tr = c.tranches(inicial, a, corrige)
    return {"aporte": a, "alvo": alvo, "investido": sum(v for _, v in tr), "final": c.valor(tr, meses)[0]}


def renda(o, g, meses, por_mes, inicial, anos, corrige=False, depois=None):
    """Quanto juntar para receber por_mes (em dinheiro de hoje), e quanto aplicar por mês até lá.

    depois: rendimento bruto anual na fase de renda; sem ele, usa o do investimento no fim do cenário.
    """
    c, fim, cen = Cofrinho(o, g, meses), g.d1, g.cen
    ipca, cdi, t = cen.ipca(fim), cen.cdi(fim), o.get("taxa", 0.0)
    if depois is None:
        depois = {"CDI_PCT": cdi * t, "CDI_MAIS": (1 + cdi) * (1 + t) - 1, "SELIC_MAIS": (1 + cen.selic(fim)) * (1 + t) - 1, "PRE": t, "IPCA_MAIS": (1 + ipca) * (1 + t) - 1,
                  "POUPANCA": 1.005 ** 12 * (1 + cen.tr_mes(fim)) ** 12 - 1}[o["indexador"]]
    aliq = {"regressivo": .15, "incentivado": .05, "isento": 0.0}[c.p["trib"]]  # dinheiro parado há mais de 2 anos, regra nova
    liq = depois * (1 - aliq)
    real = (1 + liq) / (1 + ipca) - 1
    rm, n = (1 + real) ** (1 / 12) - 1, int(anos * 12)
    out = {"bruto_aa": depois, "liquido_aa": liq, "ipca": ipca, "real_aa": real, "aliquota": aliq, "infl": c.ipca[-1]}
    planos = {"sempre": por_mes / rm if rm > 1e-6 else None, "prazo": por_mes * (1 - (1 + rm) ** -n) / rm if abs(rm) > 1e-9 else por_mes * n}
    for k, cap in planos.items():
        if cap is None:
            out[k] = None
            continue
        out[k] = {"capital": cap, "capital_na_data": cap * c.ipca[-1], "aporte": _aporte_para(cap * c.ipca[-1], c, inicial, corrige)}
    base = c.valor([(0, inicial)], meses)[0] / c.ipca[-1]
    out["ja_rende"] = base * rm if rm > 0 else 0.0
    return out


# ---------- marcação a mercado ----------
def marcacao(taxa_compra, taxa_venda, venc, hoje=None):
    """Quanto o preço de um título sem cupom muda se a taxa de mercado mudar hoje."""
    hoje = hoje or date.today()
    t = du(hoje, venc) / 252
    if t <= 0:
        raise ValueError("O vencimento precisa ser no futuro.")
    p = lambda y: ((1 + taxa_compra) / (1 + y)) ** t - 1
    return {"variacao": p(taxa_venda), "anos": t, "tabela": [{"choque": c / 100, "variacao": p(taxa_compra + c / 100)} for c in (-3, -2, -1, -.5, .5, 1, 2, 3)],
            "recupera": min(t, max(0.0, t * (1 - log(1 + taxa_compra) / log(1 + taxa_venda)))) if taxa_venda > taxa_compra else None}
