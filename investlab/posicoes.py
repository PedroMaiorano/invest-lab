"""Meus investimentos: quanto vale hoje, quanto sobra sem IR, quando vence, limite do FGC e vender ou segurar.

Cada posição: {id, nome, tipo, data, valor, ...}. tipo é um produto de regras.json, "TESOURO" (com titulo e vencimento) ou "BOLSA" (com codigo e quantidade).
"""
from bisect import bisect_left, bisect_right
from datetime import date, timedelta

from . import fontes, historico
from .calendario import dias_uteis, du, soma_meses
from .motor import Grade, cdb_equivalente, projeta
from .regras import R, impostos

INDEX_TD = {"Tesouro Selic": "SELIC_MAIS", "Tesouro Prefixado": "PRE", "Tesouro IPCA+": "IPCA_MAIS"}


def _indice_diario(cod, taxa_hoje):
    """{dia útil: fator do dia} do CDI ou da Selic, com o último valor nos dias ainda não publicados."""
    s = {d: 1 + v / 100 for d, v in fontes.sgs(cod)}
    ult = s[max(s)] if s else (1 + taxa_hoje) ** (1 / 252)
    return s, ult


def _fator_ipca(d0, d1, ipca12):
    """IPCA publicado entre as datas, pro rata nos meses quebrados; mês sem número usa a expectativa de 12 meses."""
    pub, f = {d[:7]: v / 100 for d, v in fontes.sgs(433)}, 1.0
    m = date(d0.year, d0.month, 1)
    while m < d1:
        prox = soma_meses(m, 1)
        ini, fim = max(m, d0), min(prox, d1)
        tot = du(m, prox)
        taxa = pub.get(m.isoformat()[:7], (1 + ipca12) ** (1 / 12) - 1)
        f *= (1 + taxa) ** (du(ini, fim) / tot)
        m = prox
    return f


def bruto_hoje(p, base, hoje):
    """Valor bruto da posição hoje. Retorna (valor, observação)."""
    d0, v, t = date.fromisoformat(p["data"]), p["valor"], p.get("taxa") or 0.0
    if d0 > hoje:
        raise ValueError(f"{p['nome']}: a data da aplicação está no futuro.")
    fim = min(hoje, date.fromisoformat(p["vencimento"])) if p.get("vencimento") else hoje
    if p["tipo"] == "BOLSA":
        y = fontes.yahoo(p["codigo"])
        if not y or not y["preco"]:
            raise ValueError(f"{p['nome']}: " + (f"a versão na internet não traz a cotação de {p['codigo']}. No lab do computador funciona." if fontes.OFFLINE else f"sem cotação para {p['codigo']}."))
        preco = y["preco"]
        if y["moeda"] == "USD":
            _, dol = fontes.ultimo(fontes.sgs(1))
            if not dol:
                raise ValueError(f"{p['nome']}: sem cotação do dólar.")
            preco *= dol
        elif y["moeda"] != "BRL":
            raise ValueError(f"{p['nome']} é cotado em {y['moeda']}; o lab só converte dólar.")
        return preco * p["quantidade"], "Só o preço: dividendos já recebidos não entram."
    if p["tipo"] == "TESOURO":
        h = fontes.tesouro_hist(p["titulo"], p["vencimento"])
        ds = [x[0] for x in h]
        i = bisect_right(ds, p["data"]) - 1
        if not h or i < 0:
            raise ValueError(f"{p['nome']}: não achei esse título na data da compra.")
        return v * h[-1][2] / (h[i][1] or h[i][2]), f"Preço de venda de {ds[-1][8:]}/{ds[-1][5:7]}/{ds[-1][:4]}."
    idx = p["indexador"]
    if idx == "POUPANCA":
        s, k = dict(fontes.sgs(195)), 0
        ult = s[max(s)] if s else 0.6
        while soma_meses(d0, k + 1) <= fim:
            v *= 1 + s.get(soma_meses(d0, k).isoformat(), ult) / 100
            k += 1
        return v, "Rende só no aniversário do depósito."
    if idx in ("CDI_PCT", "CDI_MAIS"):
        s, ult = _indice_diario(12, base["cdi"])
        extra = (1 + t) ** (1 / 252) if idx == "CDI_MAIS" else 1.0
        for d in dias_uteis(d0, fim):
            f = s.get(d.isoformat(), ult)
            v *= 1 + (f - 1) * t if idx == "CDI_PCT" else f * extra
        return v, None
    n = du(d0, fim)
    if idx == "PRE":
        return v * (1 + t) ** (n / 252), None
    if idx == "IPCA_MAIS":
        return v * _fator_ipca(d0, fim, base["ipca12"]) * (1 + t) ** (n / 252), "Mês sem IPCA publicado usa a expectativa do Focus."
    raise ValueError(f"{p['nome']}: tipo de taxa desconhecido.")


def _trib(p):
    if p["tipo"] == "BOLSA":
        return None
    return R["produtos"][p["tipo"]]["trib"]


def liquida(p, bruto, hoje):
    """(líquido, IR, IOF, alíquota) se a posição fosse encerrada em `hoje`."""
    d0 = date.fromisoformat(p["data"])
    if p["tipo"] == "BOLSA":
        rv = R["renda_variavel"][p.get("classe") or "acao"]
        ir = 0.0 if bruto <= rv["isencao_venda_mes"] else max(0.0, bruto - p["valor"]) * rv["ir"]
        return bruto - ir, ir, 0.0, rv["ir"] if ir else 0.0
    emi = max(d0, date.fromisoformat(p["emissao"])) if p.get("emissao") and p["emissao"] > p["data"] else (date.fromisoformat(p["emissao"]) if p.get("emissao") else d0)
    iof, ir, aliq = impostos(p["valor"], bruto, _trib(p), max(1, (hoje - d0).days), emi)
    cust = 0.0
    if p["tipo"] == "TESOURO":
        ct = R["custodia_tesouro"]
        medio = (p["valor"] + bruto) / 2 - (ct["isencao_selic"] if p["titulo"] == "Tesouro Selic" else 0)
        cust = max(0.0, medio) * ct["taxa"] * (hoje - d0).days / 365
    return bruto - iof - ir - cust, ir, iof, aliq


def _oferta(p):
    """Posição vista pelo motor de projeção."""
    return {"tipo": p["tipo"], "indexador": INDEX_TD.get(p.get("titulo")) if p["tipo"] == "TESOURO" else p["indexador"], "taxa": p.get("taxa") or 0.0, "nome": p["nome"],
            "vencimento": date.fromisoformat(p["vencimento"]) if p.get("vencimento") else None, "emissao": None}


def _bruto_futuro(p, bruto, g):
    """Bruto da posição em g.d1, partindo do valor de hoje e do mesmo rendimento contratado."""
    o = _oferta(p)
    if p["tipo"] == "TESOURO":
        # hoje o título vale a taxa de venda do dia: é ela que rende daqui até o vencimento
        h = fontes.tesouro_hist(p["titulo"], p["vencimento"])
        o["taxa"], o["spread_saida"] = (h[-1][4] or 0) / 100, 0.0
    return projeta(o, bruto, g)["bruto"]


def tir(fluxos, final, hoje):
    """Rendimento anual do seu dinheiro, considerando quando cada aporte entrou (MWR). fluxos: [(data, valor)]."""
    dias = [((hoje - d).days / 365, v) for d, v in fluxos]
    if not dias or max(t for t, _ in dias) < 30 / 365:
        return None
    f = lambda r: sum(v * (1 + r) ** t for t, v in dias) - final
    a, b = -0.99, 10.0
    if f(a) > 0 or f(b) < 0:
        return None
    for _ in range(80):
        m = (a + b) / 2
        a, b = (m, b) if f(m) < 0 else (a, m)
    return (a + b) / 2


def resumo(posicoes, cen, base, custo_mes=0.0):
    hoje = base["hoje"]
    linhas, erros = [], []
    cdi_s, cdi_u = _indice_diario(12, base["cdi"])
    datas = sorted(cdi_s)
    ac, f = [1.0], 1.0
    for d in datas:
        f *= cdi_s[d]
        ac.append(f)

    def cdi_desde(d0, d1):
        i, j = bisect_left(datas, d0.isoformat()), bisect_left(datas, d1.isoformat())
        extra = du(max(d0, date.fromisoformat(datas[-1]) + timedelta(1)), d1) if datas else du(d0, d1)
        return ac[j] / ac[i] * cdi_u ** extra
    for p in posicoes:
        try:
            b, obs = bruto_hoje(p, base, hoje)
            liq, ir, iof, aliq = liquida(p, b, hoje)
        except ValueError as e:
            erros.append({"id": p.get("id"), "nome": p["nome"], "erro": str(e)})
            continue
        d0 = date.fromisoformat(p["data"])
        venc = date.fromisoformat(p["vencimento"]) if p.get("vencimento") else None
        ref = p["valor"] * cdi_desde(d0, min(hoje, venc) if venc else hoje) - p["valor"]
        prod = R["produtos"].get(p["tipo"], {})
        x = dict(p, bruto=b, liquido=liq, ir=ir, iof=iof, aliquota=aliq, ganho=b - p["valor"], obs=obs, pct_cdi=(b - p["valor"]) / ref if ref > p["valor"] * .001 else None, fgc=prod.get("fgc", False),
                 vencido=bool(venc and venc <= hoje), dias=(venc - hoje).days if venc else None, no_fim=None, grupo=None)
        x["saca_hoje"] = p["tipo"] in ("POUPANCA", "TESOURO", "BOLSA") or bool(p.get("liquidez_diaria")) or x["vencido"]
        # o que segura a reserva: saca hoje E não balança
        x["serve_reserva"] = p["tipo"] == "POUPANCA" or (p["tipo"] == "TESOURO" and p["titulo"] == "Tesouro Selic") or (p["tipo"] not in ("TESOURO", "BOLSA") and x["saca_hoje"])
        if venc and venc > hoje and p["tipo"] != "BOLSA" and (p["tipo"] != "TESOURO" or p["titulo"] in INDEX_TD):
            g = Grade(cen, hoje, venc)
            fim_b = _bruto_futuro(p, b, g)
            fim_l = liquida(p, fim_b, venc)[0]
            x["no_fim"] = {"bruto": fim_b, "liquido": fim_l}
        bk = fontes.banco(p["banco"]) if p.get("banco") else None
        if x["fgc"]:
            x["grupo"] = (bk["congl"] or bk["cod"]) if bk else None
            x["banco_real"] = bk["nome"] if bk else None
        linhas.append(x)
    # FGC por grupo, hoje e no pico
    lim, grupos, sem_banco = R["fgc"]["limite_emissor"], {}, 0.0
    for x in linhas:
        if not x["fgc"] or x["vencido"]:
            continue
        if not x["grupo"]:
            sem_banco += x["bruto"]
            continue
        z = grupos.setdefault(x["grupo"], {"nome": x["banco_real"], "hoje": 0.0, "pico": 0.0, "papeis": 0})
        z["hoje"] += x["bruto"]
        z["pico"] += max(x["bruto"], x["no_fim"]["bruto"] if x["no_fim"] else 0)
        z["papeis"] += 1
    fg = [dict(z, grupo=k, fora=max(0.0, z["hoje"] - lim), fora_pico=max(0.0, z["pico"] - lim), cabe=max(0.0, lim - z["pico"])) for k, z in grupos.items()]
    fg.sort(key=lambda z: -z["hoje"])
    coberto = sum(min(z["hoje"], lim) for z in fg)
    tot = {k: sum(x[k] for x in linhas) for k in ("valor", "bruto", "liquido", "ir", "iof")}
    ref = sum(x["valor"] * cdi_desde(date.fromisoformat(x["data"]), hoje) - x["valor"] for x in linhas)
    res = sum(x["liquido"] for x in linhas if x["serve_reserva"])
    por = {}
    for x in linhas:
        k = "Bolsa e cripto" if x["tipo"] == "BOLSA" else {"PRE": "Prefixado", "IPCA_MAIS": "Inflação (IPCA+)", "POUPANCA": "Poupança"}.get(_oferta(x)["indexador"] if x["tipo"] != "BOLSA" else "", "Juros do dia (CDI e Selic)")
        por[k] = por.get(k, 0) + x["bruto"]
    return {"linhas": linhas, "erros": erros, "total": tot, "pct_cdi": (tot["bruto"] - tot["valor"]) / ref if ref > tot["valor"] * .001 else None, "aa": tir([(date.fromisoformat(x["data"]), x["valor"]) for x in linhas], tot["liquido"], hoje),
            "fgc": fg, "fgc_total": {"coberto": min(coberto, R["fgc"]["limite_global_4_anos"]), "passa_global": max(0.0, coberto - R["fgc"]["limite_global_4_anos"]), "sem_banco": sem_banco},
            "reserva": {"valor": res, "meses": res / custo_mes if custo_mes > 0 else None}, "por_tipo": sorted(por.items(), key=lambda k: -k[1]), "hoje": hoje}


def trocar(p, nova, cen, base, fim, oferta_hoje=None):
    """Segurar até `fim` ou sair hoje e reaplicar em `nova`? Os dois lados já líquidos.

    oferta_hoje: quanto a corretora paga hoje pela posição (bruto). Sem isso, usa o valor na curva, que em papel sem liquidez é otimista.
    """
    hoje = base["hoje"]
    if p["tipo"] == "BOLSA" or (p["tipo"] == "TESOURO" and p["titulo"] not in INDEX_TD):
        raise ValueError("Esta conta ainda só cobre renda fixa sem pagamento de juros no caminho.")
    b, _ = bruto_hoje(p, base, hoje)
    venc = date.fromisoformat(p["vencimento"]) if p.get("vencimento") else None
    if venc and venc <= hoje:
        raise ValueError("Este papel já venceu.")
    if fim <= hoje + timedelta(20):
        raise ValueError("Escolha uma data final com pelo menos um mês à frente.")
    g = Grade(cen, hoje, fim)
    # segurar
    corte = min(venc, fim) if venc else fim
    gc = Grade(cen, hoje, corte)
    fica = liquida(p, _bruto_futuro(p, b, gc), corte)[0]
    if corte < fim:  # vence no caminho: o líquido vai para um CDB de 100% do CDI
        fica = projeta({"tipo": "CDB", "indexador": "CDI_PCT", "taxa": 1.0, "nome": "x"}, fica, Grade(cen, corte, fim))["liquido"]
    # trocar
    sai_b = oferta_hoje if oferta_hoje else b
    sai, ir, iof, _ = liquida(p, sai_b, hoje)
    r = projeta(nova, sai, g)
    # que taxa a nova precisa pagar para empatar
    alvo = fica - sai
    emp = cdb_equivalente(alvo, sai, g, R["produtos"][nova["tipo"]]["trib"])
    return {"fica": fica, "troca": r["liquido"], "sai_hoje": sai, "imposto_agora": ir + iof, "bruto_hoje": sai_b, "diferenca": r["liquido"] - fica, "empate_cdi": emp if emp < 4.99 else None,
            "preso": p["tipo"] not in ("POUPANCA", "TESOURO") and not p.get("liquidez_diaria"), "usou_curva": not oferta_hoje and p["tipo"] != "TESOURO", "fim": fim, "vence_antes": corte < fim}
