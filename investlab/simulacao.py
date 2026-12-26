"""Simulação de Monte Carlo: juros, inflação, bolsa e calote variam; mede quem ganha e com que frequência.

Hipóteses (todas visíveis em docs/metodologia.md):
- Selic e IPCA oscilam em torno do cenário escolhido, com volta à média; correlação de 0,5 entre os choques.
- Renda variável: sorteia blocos de 6 meses do histórico real, os mesmos meses para todos os ativos, e ajusta ao retorno e à
  oscilação das premissas. Assim quedas fortes e em conjunto aparecem como aconteceram. Sem 5 anos de histórico: lognormal.
  Juros e bolsa seguem independentes.
- Calote: chance constante por ano, premissa do usuário. FGC paga até o limite após a espera, sem render nela.
"""
from math import exp, log, log1p, sqrt
from random import Random

from .calendario import du, soma_meses
from .regras import R, impostos

KAPPA, RHO, BLOCO = 0.25, 0.5, 6
BETA_PRE, BETA_REAL = 0.6, 0.4  # quanto a taxa longa acompanha o desvio da Selic


def simula(ofertas, rv, valor, g, sims=2000, vol_selic=0.03, vol_ipca=0.015, recuperacao=0.3, ja=None, semente=7):
    """ofertas: dicts do motor + 'pd' (chance de quebra por ano). rv: [{nome, classe, retorno, vol, dy, z?}]; z = meses padronizados, alinhados entre os ativos."""
    rnd = Random(semente)
    d0, d1, cen = g.d0, g.d1, g.cen
    M = 1
    while soma_meses(d0, M) < d1:
        M += 1
    M = max(1, M)
    n_du = len(g.dias)
    dpm = n_du / M
    dt = n_du / 252 / M
    meio = [soma_meses(d0, m) for m in range(M)]
    s0 = [cen.selic(d) for d in meio]
    i0 = [cen.ipca(d) for d in meio]
    tr0 = [cen.tr_mes(d) for d in meio]
    gap, dias = cen.gap, (d1 - d0).days
    lim, espera = R["fgc"]["limite_emissor"], R["fgc"]["espera_dias"] / 30.4
    ex = exp(-KAPPA * dt)
    dp = sqrt((1 - ex * ex) / (2 * KAPPA))
    prep = []
    for o in ofertas:
        venc = o.get("vencimento") or d1
        mv = min(M, max(1, round((min(venc, d1) - d0).days / dias * M)))
        prep.append((o, R["produtos"][o["tipo"]], mv, venc, du(d1, venc) / 252 if venc > d1 else 0.0, max(o.get("emissao") or d0, o.get("integralizacao") or o.get("emissao") or d0)))
    fin = [[] for _ in range(len(prep) + len(rv))]
    ref, infl = [], []
    quebras = [0] * len(prep)
    for _ in range(sims):
        x = y = 0.0
        lc, ls, li, cd = [], [], [], []
        for m in range(M):
            z1 = rnd.gauss(0, 1)
            z2 = RHO * z1 + sqrt(1 - RHO * RHO) * rnd.gauss(0, 1)
            x = x * ex + vol_selic * dp * z1
            y = y * ex + vol_ipca * dp * z2
            s = max(0.01, s0[m] + x)
            c = max(0.005, s - gap)
            cd.append((1 + c) ** (1 / 252) - 1)
            lc.append(log1p(c) * dt)
            ls.append(s)
            li.append(log1p(max(-0.02, i0[m] + y)) * dt)
        infl.append(exp(sum(li)))
        b = valor * exp(sum(lc))
        ref.append(b - sum(impostos(valor, b, "regressivo", dias, d0)[:2]))
        for k, (o, p, mv, venc, resto, emi) in enumerate(prep):
            idx, t = o["indexador"], o.get("taxa", 0.0)
            pd_ = o.get("pd", 0.0)
            mq = None
            if pd_ > 0:
                u = -log(max(1e-300, rnd.random())) / -log1p(-min(pd_, 0.99))
                if u < mv * dt:
                    mq = max(0, int(u / dt))
            ate = mq if mq is not None else mv
            if idx == "CDI_PCT":
                l = sum(dpm * log1p(cd[m] * t) for m in range(ate))
            elif idx == "CDI_MAIS":
                l = sum(lc[:ate]) + ate * dt * log1p(t)
            elif idx == "SELIC_MAIS":
                l = sum(log1p(a) for a in ls[:ate]) * dt + ate * dt * log1p(t)
            elif idx == "PRE":
                l = ate * dt * log1p(t)
            elif idx == "IPCA_MAIS":
                l = sum(li[:ate]) + ate * dt * log1p(t)
            else:  # poupança
                l = 0.0
                for m in range(int(dias / 30.4375 + 1e-6) if ate == M else ate):
                    m = min(m, M - 1)
                    q = R["poupanca"]
                    f = q["fixo_mes"] if ls[m] > q["selic_gatilho"] else (1 + q["fracao_selic"] * ls[m]) ** (1 / 12) - 1
                    tr = tr0[m] * max(0.0, (ls[m] - 0.085) / (s0[m] - 0.085)) if s0[m] > 0.085 else tr0[m]
                    l += log1p(f) + log1p(tr)
            b = valor * exp(l)
            if mq is not None:
                quebras[k] += 1
                previo = (ja or {}).get(o.get("id"), 0.0)
                cob = max(0.0, min(b, lim - previo)) if p["fgc"] else 0.0
                rec = cob + (b - cob) * recuperacao
                iof, ir, _ = impostos(valor, rec, p["trib"], max(30, int(mq * dt * 365)), emi)
                v = rec - iof - ir
                volta = mq + espera
                if volta < M:
                    r = exp(sum(lc[int(volta):]))
                    v += v * (r - 1) * 0.85
                fin[k].append(v)
                continue
            if o["tipo"] == "TESOURO":
                if resto:
                    beta = BETA_PRE if idx == "PRE" else BETA_REAL if idx == "IPCA_MAIS" else 0.0
                    b *= ((1 + t) / (1 + max(-0.02, t + o.get("spread_saida", 0.0) + beta * x))) ** resto
                ct = R["custodia_tesouro"]
                b_med = (valor + b) / 2 - (ct["isencao_selic"] if idx == "SELIC_MAIS" else 0)
                cust = max(0.0, b_med) * ct["taxa"] * mv * dt
            else:
                cust = 0.0
            iof, ir, _ = impostos(valor, b, p["trib"], max(1, round(dias * mv / M)), emi)
            v = b - iof - ir - cust
            if mv < M:
                v += v * (exp(sum(lc[mv:])) - 1) * 0.85
            fin[k].append(v)
        T = M * dt
        nz = min((len(a["z"]) for a in rv if a.get("z")), default=0)
        mes = []
        while nz and len(mes) < M:
            i = rnd.randrange(nz)
            mes += [(i + j) % nz for j in range(BLOCO)]  # circular: todo mês tem a mesma chance
        for k, a in enumerate(rv):
            cl = R["renda_variavel"][a["classe"]]
            lr = (log1p(a["retorno"]) - a["vol"] ** 2 / 2) * T + a["vol"] * (sqrt(dt) * sum(a["z"][i] for i in mes[:M]) if a.get("z") else sqrt(T) * rnd.gauss(0, 1))
            b = valor * exp(lr)
            dy = a.get("dy", 0.0) if a["classe"] == "fii" else 0.0
            preco = exp(lr) / (1 + dy) ** T  # parte que veio de preço, a única tributada em FII
            ir = valor * max(0.0, preco - 1) * cl["ir"] if dy else max(0.0, b - valor) * cl["ir"]
            if b <= cl["isencao_venda_mes"]:
                ir = 0.0
            fin[len(prep) + k].append(b - ir)
    nomes = [o["nome"] for o in ofertas] + [a["nome"] for a in rv]
    melhor = [0] * len(fin)
    for s in range(sims):
        melhor[max(range(len(fin)), key=lambda k: fin[k][s])] += 1
    T = n_du / 252
    out = []
    for k, f in enumerate(fin):
        o = sorted(f)
        q = lambda p: o[min(sims - 1, int(p * sims))]
        out.append({"nome": nomes[k], "p5": q(.05), "p25": q(.25), "p50": q(.5), "p75": q(.75), "p95": q(.95), "media": sum(f) / sims, "cauda": sum(o[:max(1, sims // 20)]) / max(1, sims // 20),
                    "aa50": (q(.5) / valor) ** (1 / T) - 1, "bate_cdi": sum(a > b for a, b in zip(f, ref)) / sims,
                    "perde_ipca": sum(a < valor * b for a, b in zip(f, infl)) / sims, "perde_nominal": sum(a < valor for a in f) / sims,
                    "melhor": melhor[k] / sims, "quebras": quebras[k] / sims if k < len(prep) else None})
    r = sorted(ref)
    return {"produtos": out, "sims": sims, "ref_cdi50": r[sims // 2], "ipca50": valor * sorted(infl)[sims // 2]}
