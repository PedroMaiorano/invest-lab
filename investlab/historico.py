"""Rentabilidade passada, já com o que foi pago de fato, e carteiras com rebalanceamento."""
from bisect import bisect_right
from datetime import date
from math import sqrt

from . import fontes
from .regras import R, aliquota_regressiva, impostos

CATALOGO = [
    ("cdi", "CDB 100% do CDI", "Renda fixa", None), ("selic", "Selic", "Renda fixa", None), ("poupanca", "Poupança", "Renda fixa", "isento"),
    ("ipca", "IPCA (inflação)", "Referência", None), ("igpm", "IGP-M", "Referência", None), ("dolar", "Dólar", "Moeda", "cripto"),
    ("yf:^BVSP", "Ibovespa", "Bolsa Brasil", "etf"), ("yf:BOVA11.SA", "BOVA11 (Ibovespa)", "Bolsa Brasil", "etf"), ("yf:SMAL11.SA", "SMAL11 (small caps)", "Bolsa Brasil", "etf"),
    ("yf:DIVO11.SA", "DIVO11 (dividendos)", "Bolsa Brasil", "etf"), ("yf:XFIX11.SA", "XFIX11 (fundos imobiliários)", "Bolsa Brasil", "fii"),
    ("yf:IVVB11.SA", "IVVB11 (S&P 500 em reais)", "Mundo", "etf"), ("yf:^GSPC", "S&P 500, só preço, em reais", "Mundo", "etf"), ("yf:^IXIC", "Nasdaq, só preço, em reais", "Mundo", "etf"),
    ("yf:URTH", "Bolsas desenvolvidas (URTH), em reais", "Mundo", "etf"), ("yf:GC=F", "Ouro, em reais", "Mundo", "etf"), ("yf:BTC-USD", "Bitcoin, em reais", "Cripto", "cripto"),
]
NOMES = {i: n for i, n, _, _ in CATALOGO}
TRIB = {"cdi": "regressivo", "selic": "regressivo", "poupanca": "isento", "ipca": None, "igpm": None}


def _acumula(serie, desde=None):
    """Série de taxas em % vira índice: o valor na data já inclui a taxa daquele dia."""
    out, f = [], 1.0
    for d, v in serie:
        f *= 1 + v / 100
        out.append((d, f))
    return out


def _mensal_no_fim(serie):
    """Índices mensais do BCB vêm datados no dia 1º, mas só se completam no fim do mês."""
    out, f = [], 1.0
    for d, v in serie:
        out.append((d, f))
        f *= 1 + v / 100
    if serie:
        a, m = int(serie[-1][0][:4]), int(serie[-1][0][5:7])
        out.append((f"{a + m // 12}-{m % 12 + 1:02d}-01", f))
    return out


def _poupanca(serie):
    """Rendimento de cada aniversário: aplica a taxa do dia do depósito e pula um mês."""
    d = dict(serie)
    if not d:
        return []
    from .calendario import soma_meses
    datas = sorted(d)
    ini = next((date.fromisoformat(x) for x in datas if x[8:] == "01"), None)
    out, f, k = [], 1.0, 0
    while ini:
        at = soma_meses(ini, k)
        out.append((at.isoformat(), f))
        if at.isoformat() not in d or soma_meses(ini, k + 1) > date.today():
            break
        f *= 1 + d[at.isoformat()] / 100
        k += 1
    return out


def _sob_medida(aid):
    """rf:<CDB|LCI>:<CDI_PCT|PRE|IPCA_MAIS>:<taxa>. Papel imaginário com taxa fixa por todo o período."""
    from .motor import rotulo
    _, papel, idx, taxa = aid.split(":")
    t = float(taxa)
    if papel not in ("CDB", "LCI") or not -0.05 <= t <= 5:
        raise ValueError("Renda fixa inválida.")
    NOMES[aid] = f"{papel} {rotulo({'indexador': idx, 'taxa': t})}"
    cdi = fontes.sgs(12)
    if idx == "CDI_PCT":
        return _acumula([(d, v * t) for d, v in cdi])
    dia = (1 + t) ** (1 / 252)
    if idx == "PRE":
        return [(d, dia ** i) for i, (d, _) in enumerate(cdi)]
    if idx == "IPCA_MAIS":
        ip = _mensal_no_fim(fontes.sgs(433))
        ds = [d for d, _ in ip]
        return [(d, ip[max(0, bisect_right(ds, d) - 1)][1] * dia ** i) for i, (d, _) in enumerate(cdi)]
    raise ValueError("Indexador inválido.")


def aliquota_ativo(aid, dias):
    """Alíquota sobre o ganho, pelas regras de hoje. None = não é investimento (índice de inflação)."""
    if aid in ("ipca", "igpm"):
        return None
    if aid == "poupanca" or aid.startswith("rf:LCI"):
        return 0.0
    if aid in ("cdi", "selic") or aid.startswith(("td:", "rf:")):
        return aliquota_regressiva(dias)
    cl = next((c for i, _, _, c in CATALOGO if i == aid), None) or "acao"
    return R["renda_variavel"][cl]["ir"]


def serie_ativo(aid):
    """Índice de retorno total em reais: [(iso, valor)]."""
    if aid == "cdi":
        return _acumula(fontes.sgs(12))
    if aid == "selic":
        return _acumula(fontes.sgs(11))
    if aid == "ipca":
        return _mensal_no_fim(fontes.sgs(433))
    if aid == "igpm":
        return _mensal_no_fim(fontes.sgs(189))
    if aid == "poupanca":
        return _poupanca(fontes.sgs(195))
    if aid == "dolar":
        return fontes.sgs(1)
    if aid.startswith("yf:"):
        y = fontes.yahoo(aid[3:])
        if not y or not y["serie"]:
            raise ValueError(f"A versão na internet não traz {aid[3:]}. No lab do computador funciona qualquer código." if fontes.OFFLINE else f"Sem dados para {aid[3:]}. Confira o código (ações da B3 terminam em .SA).")
        NOMES.setdefault(aid, y.get("nome") or aid[3:])
        if y["moeda"] == "BRL":
            return y["serie"]
        if y["moeda"] != "USD":
            raise ValueError(f"{aid[3:]} é cotado em {y['moeda']}; o lab só converte dólar.")
        dol = fontes.sgs(1)
        ds = [x for x, _ in dol]
        out = []
        for d, v in y["serie"]:
            i = bisect_right(ds, d) - 1
            if i >= 0:
                out.append((d, v * dol[i][1]))
        return out
    if aid.startswith("rf:"):
        return _sob_medida(aid)
    if aid.startswith("td:"):
        _, tipo, venc = aid.split(":")
        h = fontes.tesouro_hist(tipo, venc)
        NOMES[aid] = f"{tipo} {venc[:4]}"
        return [(d, pv) for d, pc, pv, _, _ in h]
    raise ValueError(f"ativo desconhecido: {aid}")


def alinha(ids, ini, fim):
    """Alinha séries nas datas úteis do CDI, preenchendo com o último valor conhecido. Corta no trecho comum."""
    s = {}
    for a in ids:
        x = serie_ativo(a)
        if not x:
            raise ValueError(f"Sem dados para {NOMES.get(a, a)}. Atualize os dados no Painel.")
        s[a] = x
    comeco = max([ini] + [x[0][0] for x in s.values()])
    final = min([fim] + [x[-1][0] for a, x in s.items() if a not in ("ipca", "igpm", "poupanca")])
    ref = [d for d, _ in (fontes.sgs(12) or max(s.values(), key=len)) if comeco <= d <= final]
    if len(ref) < 20:
        raise ValueError("Menos de 20 dias úteis em comum entre os ativos nesse período.")
    out = {}
    for a, x in s.items():
        ds, col = [d for d, _ in x], []
        for d in ref:
            col.append(x[max(0, bisect_right(ds, d) - 1)][1])
        out[a] = [v / col[0] for v in col]
    return ref, out


def _rets(v):
    return [b / a - 1 for a, b in zip(v, v[1:])]


def _dp(x):
    if len(x) < 2:
        return 0.0
    m = sum(x) / len(x)
    return sqrt(sum((i - m) ** 2 for i in x) / (len(x) - 1))


def metricas(v, n_dias, cdi=None, ipca=None):
    r = _rets(v)
    anos = n_dias / 252
    pico, queda = v[0], 0.0
    for x in v:
        pico = max(pico, x)
        queda = min(queda, x / pico - 1)
    aa = v[-1] ** (1 / anos) - 1
    vol = _dp(r) * sqrt(252)
    out = {"total": v[-1] - 1, "aa": aa, "vol": vol, "queda_max": queda}
    if cdi:
        exc = [a - b for a, b in zip(r, _rets(cdi))]
        s = _dp(exc)
        out["sharpe"] = (sum(exc) / len(exc)) / s * sqrt(252) if s > 1e-5 else None
        out["pct_cdi"] = (v[-1] - 1) / (cdi[-1] - 1) if cdi[-1] > 1 else None
    if ipca:
        out["real_aa"] = (v[-1] / ipca[-1]) ** (1 / anos) - 1
    return out


def liquido_total(aid, total, ini, fim, valor):
    """Retorno líquido se tudo fosse vendido no fim."""
    dias = (date.fromisoformat(fim) - date.fromisoformat(ini)).days
    b = valor * (1 + total)
    t = "isento" if aid.startswith("rf:LCI") else "regressivo" if aid.startswith(("td:", "rf:")) else TRIB.get(aid, "rv")
    if t is None:
        return None
    if t == "rv":
        cl = next((c for i, _, _, c in CATALOGO if i == aid), None) or "acao"  # código livre: trata como ação
        rv = R["renda_variavel"][cl]
        if aid == "dolar" or b <= rv["isencao_venda_mes"]:
            return total
        return total - max(0, total) * rv["ir"]
    iof, ir, _ = impostos(valor, b, t, dias, date.fromisoformat(ini))
    return (b - iof - ir) / valor - 1


def amostra(ref, col, n=400):
    p = max(1, len(ref) // n)
    ix = list(range(0, len(ref), p))
    if ix[-1] != len(ref) - 1:
        ix.append(len(ref) - 1)
    return [ref[i] for i in ix], {a: [c[i] for i in ix] for a, c in col.items()}


def compara(ids, ini, fim, valor=10000.0):
    extra = [a for a in ("cdi", "ipca") if a not in ids]
    ref, col = alinha(list(ids) + extra, ini, fim)
    # Tesouro: quem compra paga o preço de compra, maior que o de venda
    for a in ids:
        if a.startswith("td:"):
            _, tipo, venc = a.split(":")
            h = {d: (pc, pv) for d, pc, pv, _, _ in fontes.tesouro_hist(tipo, venc)}
            pc, pv = h.get(ref[0], (None, None))
            if pc:
                col[a] = [1.0] + [x * pv / pc for x in col[a][1:]]
    linhas = []
    for a in ids:
        m = metricas(col[a], len(ref) - 1, col["cdi"] if a != "cdi" else None, col["ipca"] if a != "ipca" else None)
        m.update(id=a, nome=NOMES.get(a, a), liquido=liquido_total(a, m["total"], ref[0], ref[-1], valor))
        if a == "ipca":
            m["vol"] = m["queda_max"] = None
        if a == "poupanca":
            m["vol"] = None
        if a in ("ipca", "igpm", "poupanca") or a.startswith("rf:"):
            m["sharpe"] = None
        linhas.append(m)
    d, c = amostra(ref, {a: col[a] for a in ids})
    return {"inicio": ref[0], "fim": ref[-1], "cortado": (date.fromisoformat(ref[0]) - date.fromisoformat(ini)).days > 7, "linhas": linhas, "datas": d, "series": c}


def carteira(pesos, ini, fim, rebal="anual"):
    ids = list(pesos)
    tot = sum(pesos.values())
    if tot <= 0 or any(p < 0 for p in pesos.values()):
        raise ValueError("Os pesos precisam ser positivos.")
    w = {a: p / tot for a, p in pesos.items()}
    ref, col = alinha(ids + [a for a in ("cdi", "ipca") if a not in ids], ini, fim)
    cotas = dict(w)
    v, giros = [1.0], 0
    dia0 = date.fromisoformat(ref[0])
    custo, imposto = dict(w), 0.0  # custo médio de cada posição, para estimar o IR
    aliq = lambda a, i: aliquota_ativo(a, (date.fromisoformat(ref[i]) - dia0).days) or 0.0
    for i in range(1, len(ref)):
        tot_i = sum(cotas[a] * col[a][i] for a in ids)
        v.append(tot_i)
        vira = (rebal == "anual" and ref[i][:4] != ref[i - 1][:4]) or (rebal == "mensal" and ref[i][:7] != ref[i - 1][:7])
        if vira:
            for a in ids:
                antes, depois = cotas[a] * col[a][i], tot_i * w[a]
                if depois < antes:  # venda: paga IR sobre a fatia do ganho
                    fr = 1 - depois / antes
                    imposto += max(0.0, antes - custo[a]) * fr * aliq(a, i)
                    custo[a] *= 1 - fr
                else:
                    custo[a] += depois - antes
            cotas = {a: tot_i * w[a] / col[a][i] for a in ids}
            giros += 1
    col["__c"] = v
    m = metricas(v, len(ref) - 1, col["cdi"], col["ipca"])
    m["rebalanceamentos"] = giros
    fim_i = len(ref) - 1
    imposto += sum(max(0.0, cotas[a] * col[a][-1] - custo[a]) * aliq(a, fim_i) for a in ids)
    m["liquido"], m["imposto"] = m["total"] - imposto, imposto
    m["liquido_aa"] = max(1e-9, 1 + m["liquido"]) ** (252 / fim_i) - 1
    dias_t = (date.fromisoformat(ref[-1]) - dia0).days
    m["cdi_liquido"] = (col["cdi"][-1] - 1) * (1 - aliquota_regressiva(dias_t))
    comp = [dict(metricas(col[a], len(ref) - 1, col["cdi"] if a != "cdi" else None, col["ipca"]), id=a, nome=NOMES.get(a, a), peso=w[a],
                 peso_final=cotas[a] * col[a][-1] / v[-1]) for a in ids]
    # correlação de retornos semanais (diária sofre com fusos diferentes)
    sem = {a: _rets(col[a][::5]) for a in ids}

    def corr(x, y):
        mx, my, sx, sy = sum(x) / len(x), sum(y) / len(y), _dp(x), _dp(y)
        return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (len(x) - 1) / sx / sy if sx > 1e-9 and sy > 1e-9 else None
    d, c = amostra(ref, {"__c": v, "cdi": col["cdi"], "ipca": col["ipca"]})
    return {"inicio": ref[0], "fim": ref[-1], "carteira": m, "componentes": comp, "correlacao": [[corr(sem[a], sem[b]) for b in ids] for a in ids],
            "datas": d, "series": c, "cortado": (date.fromisoformat(ref[0]) - date.fromisoformat(ini)).days > 7}


def vol_anual(aid, anos=10):
    """Volatilidade mensal anualizada, para a simulação."""
    x = serie_ativo(aid)
    fim_mes = {d[:7]: v for d, v in x}
    v = [fim_mes[k] for k in sorted(fim_mes)][-(anos * 12 + 1):]
    return _dp(_rets(v)) * sqrt(12) if len(v) > 24 else None


def _mensal(aid):
    fim = {d[:7]: v for d, v in serie_ativo(aid)}
    return {k: fim[k] for k in sorted(fim) if k < date.today().isoformat()[:7]}


def meses_padronizados(aids, minimo=60, maximo=180):
    """{ativo: [retorno mensal em desvios-padrão]} nos meses comuns aos ativos com histórico. Preserva quedas fortes e simultâneas."""
    from math import log
    ms = {}
    for a in aids:
        try:
            m = _mensal(a)
        except ValueError:
            continue
        if len(m) > minimo:
            ms[a] = m
    if not ms:
        return {}
    comuns = sorted(set.intersection(*(set(m) for m in ms.values())))[-maximo - 1:]
    if len(comuns) <= minimo:
        return {}
    out = {}
    for a, m in ms.items():
        r = [log(m[y] / m[x]) for x, y in zip(comuns, comuns[1:])]
        md, dp = sum(r) / len(r), _dp(r)
        out[a] = [(x - md) / dp for x in r]
    return out


def janelas(aid, meses, valor=10000.0):
    """Todas as entradas possíveis: quem aplicou em cada mês e ficou `meses`, ganhou do CDB de 100% do CDI? Já sem IR."""
    a, c, i = _mensal(aid), _mensal("cdi"), _mensal("ipca")
    ks = [k for k in sorted(a) if k in c and k in i]
    if len(ks) < meses + 24:
        raise ValueError(f"{NOMES.get(aid, aid)} tem histórico curto para janelas de {meses} meses. Escolha um prazo menor.")
    out = []
    for x, y in zip(ks, ks[meses:]):
        d0, d1 = x + "-28", y + "-28"
        t = liquido_total(aid, a[y] / a[x] - 1, d0, d1, valor)
        if t is None:
            raise ValueError("Escolha um investimento, não um índice de inflação.")
        out.append((d1, t, liquido_total("cdi", c[y] / c[x] - 1, d0, d1, valor), i[y] / i[x] - 1))
    o = sorted(t for _, t, _, _ in out)
    n, aa = len(out), lambda t: max(1e-9, 1 + t) ** (12 / meses) - 1
    pior = min(out, key=lambda z: z[1])
    return {"id": aid, "nome": NOMES.get(aid, aid), "n": n, "desde": ks[0], "bate_cdi": sum(t > z for _, t, z, _ in out) / n, "bate_ipca": sum(t > z for _, t, _, z in out) / n, "prejuizo": sum(t < 0 for t in o) / n,
            "pior": aa(o[0]), "tipico": aa(o[n // 2]), "melhor": aa(o[-1]), "pior_total": o[0], "pior_fim": pior[0], "independentes": max(1, n // meses)}
