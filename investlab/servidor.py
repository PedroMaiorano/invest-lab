"""Servidor local: só escuta em 127.0.0.1 e serve o painel e a API."""
import json
import threading
import traceback
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import calculadoras, fontes, historico, posicoes, risco, simulacao, tesouro
from .calendario import dias_uteis, soma_meses
from .cenario import Cenario
from .motor import Grade, INDEXADORES, cdb_equivalente, projeta, rotulo, valida
from .regras import R

WEB = fontes.RAIZ / "web"
OFERTAS = fontes.RAIZ / "dados" / "ofertas.json"
POSICOES = fontes.RAIZ / "dados" / "posicoes.json"
ESTATICOS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/graficos.js": ("graficos.js", "text/javascript"), "/estilo.css": ("estilo.css", "text/css")}
SEM_CUPOM = {"Tesouro Selic": "SELIC_MAIS", "Tesouro Prefixado": "PRE", "Tesouro IPCA+": "IPCA_MAIS"}


def _d(s):
    return date.fromisoformat(s) if s else None


def _num(x, nome, lo=None, hi=None):
    try:
        x = float(x)
    except (TypeError, ValueError):
        raise ValueError(f"Preencha {nome} com um número.")
    if x != x or (lo is not None and x < lo) or (hi is not None and x > hi):
        raise ValueError(f"{nome}: use um valor entre {lo} e {hi}.")
    return x


def monta(p):
    """Cenário e grade a partir do corpo da requisição."""
    base = fontes.base_cenario()
    c = p.get("cenario") or {}
    modo = c.get("modo", "focus")
    cen = Cenario(base, modo, _num(c.get("choque", 0), "o choque de juros", -0.1, 0.2),
                  _num(c["selic_final"], "a Selic final", 0, 0.5) if modo == "personalizado" else None, _num(c.get("anos_ate", 2), "os anos até a Selic final", 0.1, 30),
                  _num(c["ipca"], "o IPCA", -0.05, 0.5) if modo == "personalizado" else None)
    d0 = _d(p.get("inicio")) or date.today()
    d1 = _d(p.get("fim")) or soma_meses(d0, int(_num(p.get("meses", 24), "o prazo em meses", 1, 480)))
    if d1 <= d0 or not dias_uteis(d0, d1):
        raise ValueError("A data final precisa ser depois da inicial, com ao menos um dia útil no meio.")
    if d1 > soma_meses(d0, 480):
        raise ValueError("Prazo máximo: 40 anos.")
    return base, cen, Grade(cen, d0, d1)


def oferta(o):
    if o.get("tipo") not in R["produtos"] or o.get("indexador") not in INDEXADORES:
        raise ValueError(f"Oferta inválida: {o.get('nome')}")
    return {"id": o.get("id"), "nome": o.get("nome") or R["produtos"][o["tipo"]]["nome"], "tipo": o["tipo"], "indexador": o["indexador"],
            "taxa": _num(o.get("taxa") or 0, f"a taxa de {o.get('nome')}", -0.05, 5), "vencimento": _d(o.get("vencimento")), "emissao": _d(o.get("emissao")),
            "integralizacao": _d(o.get("integralizacao")), "liquidez_diaria": bool(o.get("liquidez_diaria")), "banco": o.get("banco") or None,
            "ja": _num(o.get("ja") or 0, "o valor já aplicado no emissor", 0, 1e12), "spread_saida": _num(o.get("spread_saida") or 0, "o spread", 0, 0.05)}


def ref_tesouro(o, titulos, d1):
    tipo = {"PRE": "Tesouro Prefixado", "IPCA_MAIS": "Tesouro IPCA+"}.get(o["indexador"])
    c = [t for t in titulos if t["tipo"] == tipo and t["taxa_compra"]]
    if not c:
        return None
    alvo = o["vencimento"] or d1
    return min(c, key=lambda t: abs((_d(t["venc"]) - alvo).days))["taxa_compra"] / 100


def comparar(p):
    base, cen, g = monta(p)
    valor = _num(p.get("valor"), "o valor", 1, 1e12)
    reinv, choque = _num(p.get("reinv", 1.0), "a reaplicação", 0, 2), _num(p.get("choque_saida", 0), "o choque na venda", -0.1, 0.2)
    titulos = fontes.tesouro_atual()["titulos"]
    ref_cdb = valor * g.cdi_acum - valor
    linhas = []
    for bruta in p.get("ofertas", []):
        o = oferta(bruta)
        ok, al = valida(o, valor, g.d0, g.d1)
        if any("anterior" in t for _, t in al):
            linhas.append({"id": o["id"], "nome": o["nome"], "rotulo": rotulo(o), "elegivel": False, "alertas": al})
            continue
        r = projeta(o, valor, g, reinv, choque)
        b = fontes.banco(o["banco"]) if o["banco"] else None
        al2, nivel, fora = risco.alertas_oferta(o, r, valor, g, b, o["ja"], ref_tesouro(o, titulos, g.d1))
        r.update(id=o["id"], nome=o["nome"], tipo=o["tipo"], tipo_nome=R["produtos"][o["tipo"]]["nome"], rotulo=rotulo(o), elegivel=ok, alertas=al + al2, nivel=nivel, fora_fgc=fora,
                 fgc=R["produtos"][o["tipo"]]["fgc"], vencimento=o["vencimento"], pct_cdi=r["ganho"] / ref_cdb if ref_cdb else None, cdb_equiv=cdb_equivalente(r["ganho"], valor, g),
                 pontos=[[d.isoformat(), v] for d, v in r["pontos"]])
        linhas.append(r)
    linhas.sort(key=lambda x: (not x["elegivel"], -x.get("liquido", 0)))
    return {"linhas": linhas, "inicio": g.d0, "fim": g.d1, "ipca_acum": g.ipca_acum - 1, "cdi_acum": g.cdi_acum - 1, "du": len(g.dias), "cenario": cen.resumo(g.d1), "da_semente": base["da_semente"]}


def vol_historica():
    """Oscilação anual da Selic e do IPCA, medida nos últimos 10 anos."""
    from math import sqrt
    out = {"selic": 0.03, "ipca": 0.015, "medido": False}
    s = fontes.sgs(432)
    lim = date.today().isoformat()
    m = {d[:7]: v for d, v in s if d <= lim}
    v = [m[k] for k in sorted(m)][-132:]
    dif = [(b - a) / 100 for a, b in zip(v, v[12:])]
    x = [y for _, y in fontes.sgs(433)][-132:]
    if len(dif) >= 60 and len(x) >= 72:
        ac = []
        for i in range(12, len(x) + 1):
            f = 1.0
            for y in x[i - 12:i]:
                f *= 1 + y / 100
            ac.append(f - 1)
        dif2 = [b - a for a, b in zip(ac, ac[12:])]
        rms = lambda z: sqrt(sum(i * i for i in z) / len(z))
        out = {"selic": round(rms(dif), 4), "ipca": round(rms(dif2), 4), "medido": True}
    return out


def simular(p):
    base, cen, g = monta(p)
    valor = _num(p.get("valor"), "o valor", 1, 1e12)
    if (g.d1 - g.d0).days < 30:
        raise ValueError("A simulação precisa de pelo menos 1 mês.")
    ofs, ja, fora = [], {}, []
    for bruta in p.get("ofertas", []):
        o = oferta(bruta)
        ok, al = valida(o, valor, g.d0, g.d1)
        if not ok:
            fora.append({"nome": o["nome"], "motivo": al[0][1]})
            continue
        b = fontes.banco(o["banco"]) if o["banco"] else None
        nivel = "soberano" if o["tipo"] == "TESOURO" else risco.avalia_banco(b)["nivel"]
        pd_ = bruta.get("pd")
        o["pd"] = _num(pd_, f"a chance de quebra de {o['nome']}", 0, 0.9) if pd_ not in (None, "") else risco.PD_PADRAO[nivel]
        o["id"] = o["id"] or o["nome"]
        ja[o["id"]] = o["ja"]
        ofs.append(o)
    rv = []
    for a in p.get("rv", []):
        if a.get("classe") not in ("acao", "etf", "fii", "cripto"):
            raise ValueError("Classe de renda variável inválida.")
        vol = a.get("vol")
        if vol in (None, ""):
            if not a.get("ativo"):
                raise ValueError(f"Informe a oscilação de {a['nome']}.")
            vol = historico.vol_anual(a["ativo"])
            if vol is None:
                raise ValueError(f"{a['nome']} tem menos de 2 anos de histórico: informe a oscilação à mão.")
        rv.append({"nome": a["nome"], "classe": a["classe"], "retorno": _num(a["retorno"], f"o retorno de {a['nome']}", -0.5, 2), "vol": _num(vol, f"a oscilação de {a['nome']}", 0, 2),
                   "dy": _num(a.get("dy") or 0, "os dividendos", 0, 0.5), "ativo": a.get("ativo")})
    zs = historico.meses_padronizados([a["ativo"] for a in rv if a["ativo"]]) if rv else {}
    for a in rv:
        a["z"] = zs.get(a["ativo"])
    if not ofs and not rv:
        raise ValueError("Nenhum investimento válido para este prazo.")
    vh = vol_historica()
    meses = len(g.dias) / 21
    sims = 3000 if meses <= 60 else 1500 if meses <= 150 else 600
    vs = p.get("vol_selic")
    r = simulacao.simula(ofs, rv, valor, g, sims, _num(vs, "a oscilação da Selic", 0, 0.2) if vs not in (None, "") else vh["selic"], vh["ipca"], _num(p.get("recuperacao", 0.3), "a recuperação", 0, 1), ja)
    for x, o in zip(r["produtos"], ofs):
        x["pd"] = o["pd"]
    for x, a in zip(r["produtos"][len(ofs):], rv):
        x["vol"], x["historico"] = a["vol"], bool(a["z"])
    r.update(fora=fora, vol_selic=vs if vs not in (None, "") else vh["selic"], medido=vh["medido"], inicio=g.d0, fim=g.d1, da_semente=base["da_semente"])
    return r


def aquece():
    """Busca as fontes do painel em paralelo; as seguintes já leem do cache."""
    from concurrent.futures import ThreadPoolExecutor
    tarefas = [lambda c=c: fontes.sgs(c) for c in fontes.SGS] + [fontes.focus, fontes.focus_detalhe] + [lambda x=x: fontes.yahoo(x) for x in ("^BVSP", "^GSPC", "^IXIC", "^TNX", "GC=F", "BZ=F", "BTC-USD")]
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(lambda f: f(), tarefas))


def painel():
    if not fontes.OFFLINE:
        aquece()
    b = fontes.base_cenario()
    tiles = []

    def tile(nome, valor, fmt, data, fonte, serie=None, nota=None, var=None):
        if valor is not None:
            tiles.append({"nome": nome, "valor": valor, "fmt": fmt, "data": data, "fonte": fonte, "serie": serie, "nota": nota, "var": var})
    hoje = date.today().isoformat()
    corte = (date.today() - timedelta(days=730)).isoformat()
    s432 = [x for x in fontes.sgs(432) if corte <= x[0] <= hoje]
    sem = "semente" if b["da_semente"] else None
    tile("Selic meta", b["selic"], "pct", b["datas"]["selic"] or sem, "Banco Central", s432[::15])
    tile("CDI ao ano", b["cdi"], "pct", b["datas"]["cdi"] or sem, "Banco Central")
    for cod, nome in ((433, "IPCA em 12 meses"), (189, "IGP-M em 12 meses")):
        s = fontes.sgs(cod)
        if len(s) > 36:
            tile(nome, fontes.acum12(s), "pct", s[-1][0], "IBGE via BCB" if cod == 433 else "FGV via BCB", [(s[i - 1][0], fontes.acum12(s[:i]) * 100) for i in range(len(s) - 24, len(s) + 1)])
    tile("Juro real esperado", (1 + b["cdi"]) / (1 + b["ipca12"]) - 1, "pct", b["datas"]["focus"] or sem, "CDI de hoje contra IPCA do Focus", nota="12 meses à frente, antes de imposto")
    s = fontes.sgs(195)
    if s:
        d, v = fontes.ultimo(s)
        tile("Poupança no mês", v / 100, "pct4", d, "Banco Central")
    for cod, nome in ((1, "Dólar"), (21619, "Euro")):
        s = fontes.sgs(cod)
        d, v = fontes.ultimo(s)
        tile(nome, v, "brl4", d, "Banco Central", [x for x in s if x[0] >= corte][::10] if s else None, var=v / s[-2][1] - 1 if len(s) > 1 else None)
    for sim, nome, fmt in (("^BVSP", "Ibovespa", "pts"), ("^GSPC", "S&P 500", "pts"), ("^IXIC", "Nasdaq", "pts"), ("^TNX", "Juro dos EUA, 10 anos", "pct_y"), ("GC=F", "Ouro (US$/onça)", "usd"), ("BZ=F", "Petróleo Brent (US$)", "usd"), ("BTC-USD", "Bitcoin (US$)", "usd")):
        y = fontes.yahoo(sim)
        if y and y["preco"]:
            v = y["preco"] / 100 if fmt == "pct_y" else y["preco"]
            tile(nome, v, "pct" if fmt == "pct_y" else fmt, y["serie"][-1][0] if y["serie"] else None, "Yahoo (não oficial)", [x for x in y["serie"] if x[0] >= corte][::10],
                 var=y["preco"] / y["anterior"] - 1 if y.get("anterior") and fmt != "pct_y" else None)
    t = fontes.tesouro_atual()
    return {"focus_det": fontes.focus_detalhe(), "tiles": tiles, "focus": fontes.focus(), "tesouro": t, "falhas": falhas_legiveis(), "da_semente": b["da_semente"], "inflacao_implicita": implicita(t["titulos"])}


def implicita(tit):
    pre = [t for t in tit if t["tipo"] == "Tesouro Prefixado"]
    real = [t for t in tit if t["tipo"] == "Tesouro IPCA+"]
    out = []
    for a in pre:
        if not real:
            break
        b = min(real, key=lambda t: abs((_d(t["venc"]) - _d(a["venc"])).days))
        if abs((_d(b["venc"]) - _d(a["venc"])).days) <= 550:
            out.append({"venc": a["venc"], "real_venc": b["venc"], "valor": (1 + a["taxa_compra"] / 100) / (1 + b["taxa_compra"] / 100) - 1})
    return out


def falhas_legiveis():
    conhecidos = {i for i, *_ in historico.CATALOGO} | {"yf:^TNX", "yf:BZ=F"}  # código digitado errado não é falha de fonte
    n = {"mercado:v3": "Open Finance (taxas dos bancos)", "focus": "Boletim Focus", "focus_det": "Focus por trimestre", "tesouro": "Tesouro Direto", "bancos": "IF.data (bancos)"}
    return [{"fonte": n.get(k) or (fontes.SGS[int(k[4:])][0] if k.startswith("sgs:") else k.replace("yf:", "Yahoo ")), "erro": v["erro"]} for k, v in fontes.falhas.copy().items() if (not k.startswith(("yf:", "ifhist:")) or k in conhecidos)]


def catalogo():
    t = fontes.tesouro_atual(2)
    tem = lambda i: not (fontes.OFFLINE and i.startswith("yf:")) or fontes.yahoo(i[3:])
    return {"web": fontes.OFFLINE, "dados_de": fontes._meta("web")[1] if fontes.OFFLINE else None, "ativos": [{"id": i, "nome": n, "grupo": g} for i, n, g, _ in historico.CATALOGO if tem(i)] +
            [{"id": f"td:{x['tipo']}:{x['venc']}", "nome": f"{x['tipo']} {x['venc'][:4]}", "grupo": "Tesouro Direto"} for x in t["titulos"] if x["tipo"] in SEM_CUPOM],
            "tesouro": [dict(x, indexador=SEM_CUPOM[x["tipo"]]) for x in t["titulos"] if x["tipo"] in SEM_CUPOM], "tesouro_data": t["data"], "tesouro_baixando": t["baixando"],
            "produtos": R["produtos"], "indexadores": INDEXADORES, "regras": {k: v for k, v in R.items() if k not in ("produtos", "iof_dias")}, "ofertas": ler_ofertas(), "posicoes": ler_posicoes(), "hoje": date.today(), "pd_padrao": risco.PD_PADRAO}


def banco_completo(cod):
    """Tudo que há sobre um emissor: números, evolução, empresas do grupo e papéis que ele emite."""
    b = fontes.banco(cod)
    if not b:
        raise ValueError("Instituição não encontrada no Banco Central.")
    grupo = fontes.grupo_do_banco(b)
    cods = {b["cod"]} | {x["cod"] for x in grupo}
    papeis = [dict(x, rotulo=rotulo({"indexador": x["indexador"], "taxa": x["tipica"]}), do_proprio=x["cnpj"][:8] == cod) for x in fontes.mercado()["linhas"] if x["cnpj"][:8] in cods]
    papeis.sort(key=lambda x: (not x["do_proprio"], x["tipo"], x["indexador"], -x["tipica"]))
    h = fontes.banco_hist(b)
    return {"banco": dict(b, avaliacao=risco.avalia_banco(b), situacao_nome=risco.SIT.get(b["situacao"], b["situacao"])), "grupo": [dict(x, situacao_nome=risco.SIT.get(x["situacao"], x["situacao"])) for x in grupo],
            "historico": h, "papeis": papeis, "falhou": any(k.startswith("ifhist:") for k in fontes.falhas)}


def posicao(p):
    """Confere e normaliza um investimento cadastrado."""
    t, nome = p.get("tipo"), str(p.get("nome") or "").strip()[:80] or "Sem nome"
    if t != "BOLSA" and t not in R["produtos"]:
        raise ValueError(f"{nome}: tipo desconhecido.")
    o = {"id": str(p.get("id") or nome), "nome": nome, "tipo": t, "data": _d(p.get("data")), "valor": _num(p.get("valor"), f"o valor de {nome}", 0.01, 1e12), "vencimento": _d(p.get("vencimento"))}
    if not o["data"]:
        raise ValueError(f"{nome}: preencha a data da aplicação.")
    if o["vencimento"] and o["vencimento"] <= o["data"]:
        raise ValueError(f"{nome}: o vencimento precisa ser depois da aplicação.")
    if t == "BOLSA":
        cod = str(p.get("codigo") or "").strip().upper()[:20]
        if not cod or p.get("classe") not in R["renda_variavel"]:
            raise ValueError(f"{nome}: preencha o código e a classe.")
        o.update(codigo=cod, classe=p["classe"], quantidade=_num(p.get("quantidade"), f"a quantidade de {nome}", 1e-9, 1e12), vencimento=None)
    elif t == "TESOURO":
        if not p.get("titulo") or not o["vencimento"]:
            raise ValueError(f"{nome}: escolha o título do Tesouro.")
        o["titulo"] = p["titulo"]
    else:
        idx = "POUPANCA" if t == "POUPANCA" else p.get("indexador")
        if idx not in INDEXADORES:
            raise ValueError(f"{nome}: escolha como ele rende.")
        o.update(indexador=idx, taxa=_num(p.get("taxa") or 0, f"a taxa de {nome}", -0.05, 5), liquidez_diaria=bool(p.get("liquidez_diaria")), banco=p.get("banco") or None, emissao=_d(p.get("emissao")))
    return {k: v.isoformat() if isinstance(v, date) else v for k, v in o.items()}


def meus(p):
    ps = p.get("posicoes")
    if not isinstance(ps, list) or len(ps) > 300:
        raise ValueError("Lista de investimentos inválida.")
    base, cen, _ = monta({"meses": 12, "cenario": p.get("cenario")})
    return dict(posicoes.resumo([posicao(x) for x in ps], cen, base, _num(p.get("custo_mes") or 0, "o gasto por mês", 0, 1e9)), da_semente=base["da_semente"])


def trocar(p):
    base, cen, g = monta(p)
    v = p.get("oferta_hoje")
    return posicoes.trocar(posicao(p["posicao"]), oferta(p["nova"]), cen, base, g.d1, _num(v, "o valor de venda", 0.01, 1e12) if v not in (None, "") else None)


def _grava(arq, dados):
    arq.parent.mkdir(exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(arq)
    return {"ok": True}


def salvar_posicoes(p):
    if not isinstance(p.get("posicoes"), list) or len(p["posicoes"]) > 300:
        raise ValueError("Lista de investimentos inválida.")
    [posicao(x) for x in p["posicoes"]]
    return _grava(POSICOES, p["posicoes"])


def ler_posicoes():
    try:
        return json.loads(POSICOES.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []


def ler_ofertas():
    try:
        return json.loads(OFERTAS.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


DIAS_FAIXA = {"1_360": (1, 360), "361_1080": (361, 1080), "1081+": (1081, 10 ** 6)}


def saque(x, dias):
    """Dá para ter o dinheiro no fim do prazo? 'sim', 'confirmar' (os bancos só publicam faixas) ou None (não serve).

    Folga de 45 dias nas divisas das faixas: 36 meses são 1.096 dias, e o papel "de 3 anos" pode estar dos dois lados de 1.080.
    """
    lo, hi = DIAS_FAIXA[x["prazo"]]
    if hi < dias - 45:
        return None  # vence bem antes
    if x["resgate"] == "diaria":
        return "sim" if lo >= dias or hi > 10 ** 5 else "confirmar"
    if x["resgate"] == "carencia":
        if not x["carencia"]:
            return "confirmar"
        clo, chi = DIAS_FAIXA[x["carencia"]]
        if clo > dias + 45:
            return None  # ainda preso
        if chi <= dias and (lo >= dias or hi > 10 ** 5):
            return "sim"
        return "confirmar"
    return "confirmar" if lo - 45 <= dias else None  # só paga no vencimento, e a data não é publicada


def mercado(p):
    """Taxas do Open Finance já projetadas para o valor e o prazo do usuário."""
    base, cen, g = monta(p)
    valor = _num(p.get("valor"), "o valor", 1, 1e12)
    m = fontes.mercado(float(p.get("espera") or 0))
    c0 = base["cdi"]
    # acima disso costuma ser promoção com limite, sobra de mercado secundário ou erro. Cortes do lab, não norma
    teto = {False: {"CDI_PCT": fontes.TETO_CDI[False], "PRE": c0 + .025, "IPCA_MAIS": .10}, True: {"CDI_PCT": fontes.TETO_CDI[True], "PRE": c0 + .005, "IPCA_MAIS": .08}}
    dias, feito, bancos_, out, liquidados = (g.d1 - g.d0).days, {}, {}, [], 0
    for x in m["linhas"]:
        s = saque(x, dias)
        if not s or (x["valor_min"] and x["valor_min"] > valor * 1.0001):
            continue
        o = {"tipo": x["tipo"], "indexador": x["indexador"], "taxa": x["tipica"], "nome": x["emissor"], "vencimento": None, "emissao": None}
        if not valida(o, valor, g.d0, g.d1)[0]:
            continue
        cod = x["cnpj"][:8]
        if cod not in bancos_:
            bancos_[cod] = fontes.banco(cod) if len(x["cnpj"]) == 14 else None
        b = bancos_[cod]
        if b and b["situacao"] != "A":
            liquidados += 1  # banco em liquidação não emite: é sobra de quem já tinha
            continue
        k = (x["tipo"], x["indexador"], x["tipica"])
        if k not in feito:
            r = projeta(o, valor, g)
            feito[k] = dict({i: r[i] for i in ("ganho", "aa", "ir", "aliquota")}, cdb_equiv=cdb_equivalente(r["ganho"], valor, g))
        out.append(dict(x, **feito[k], saque=s, rotulo=rotulo(o), banco=cod if b else None, banco_nome=b["nome"] if b else None, avaliacao=risco.avalia_banco(b),
                        fora_do_comum=x["tipica"] >= teto[x["tipo"] in ("LCI", "LCA")][x["indexador"]], liquidez_diaria=x["resgate"] == "diaria"))
    out.sort(key=lambda x: -x["ganho"])
    falha = next((f["erro"] for f in falhas_legiveis() if f["fonte"].startswith("Open Finance")), None)
    return {"linhas": out, "total": len(out), "liquidados": liquidados, "publicadas": len(m["linhas"]), "quando": m["quando"], "info": m["info"], "baixando": m["baixando"], "falha": falha, "da_semente": base["da_semente"], "fim": g.d1}


def salvar_ofertas(p):
    if not isinstance(p.get("ofertas"), list) or len(p["ofertas"]) > 200:
        raise ValueError("Lista de ofertas inválida.")
    return _grava(OFERTAS, p["ofertas"])


def calc(p):
    k = p.get("qual")
    if k == "marcacao":
        return calculadoras.marcacao(_num(p["compra"], "a taxa de compra", 0, 1), _num(p["venda"], "a nova taxa", -0.02, 1), _d(p["venc"]))
    _, cen, g = monta(p)
    if k == "equivalencia":
        t, emi = _num(p["taxa"], "a taxa", 0, 5), _d(p.get("emissao"))
        r = calculadoras.equivalencia(p["tipo_taxa"], t, p["trib"], g, emi)
        r["prazos"] = calculadoras.equivalencia_por_prazo(p["tipo_taxa"], t, p["trib"], cen, g.d0, emi)
        return r
    meses = int(_num(p.get("meses"), "os meses", 1, 480))
    ini, cor = _num(p.get("inicial") or 0, "o valor inicial", 0, 1e12), bool(p.get("corrige"))
    ofs = [oferta(o) for o in (p.get("ofertas") or [])[:6]]
    if not ofs:
        raise ValueError("Escolha ao menos um investimento.")
    if k == "juntar":
        return calculadoras.juntar(ofs, g, meses, ini, _num(p.get("aporte") or 0, "o aporte", 0, 1e9), cor)
    if k == "meta":
        return calculadoras.meta(ofs[0], g, meses, _num(p["quero"], "a meta", 1, 1e12), ini, cor)
    if k == "renda":
        d = p.get("depois")
        return calculadoras.renda(ofs[0], g, meses, _num(p["por_mes"], "a renda", 1, 1e9), ini, _num(p.get("anos", 30), "os anos de renda", 1, 80), cor, _num(d, "o rendimento", 0, 1) if d not in (None, "") else None)
    raise ValueError("Calculadora desconhecida.")


def bancos(q):
    r = fontes.bancos_busca(q)
    for b in r:
        b["avaliacao"] = risco.avalia_banco(b)
        b["situacao_nome"] = risco.SIT.get(b["situacao"], b["situacao"])
    return {"bancos": r, "falhas": falhas_legiveis()}


def atualizar(_=None):
    fontes.falhas.clear()
    for c in fontes.SGS:
        fontes.sgs(c, True)
    fontes.focus(True)
    fontes.focus_detalhe(True)
    fontes.tesouro_atualiza(True, 400)
    fontes.bancos_atualiza(True)
    fontes.mercado_atualiza(True, 400)
    for i, *_ in historico.CATALOGO:
        if i.startswith("yf:"):
            fontes.yahoo(i[3:], True)
    return {"ok": True, "falhas": falhas_legiveis()}


POST = {"/api/comparar": comparar, "/api/simular": simular, "/api/mercado": mercado, "/api/tesouro": lambda p: tesouro.lista(_num(p.get("valor", 10000), "o valor", 1, 1e12)), "/api/tesouro_hist": lambda p: tesouro.historico(p["tipo"], p["venc"]), "/api/calc": calc, "/api/ofertas": salvar_ofertas, "/api/atualizar": atualizar, "/api/meus": meus, "/api/trocar": trocar, "/api/posicoes": salvar_posicoes,
        "/api/janelas": lambda p: {"linhas": [historico.janelas(a, int(_num(p.get("meses"), "o prazo", 6, 120)), _num(p.get("valor", 10000), "o valor", 1, 1e12)) for a in p["ativos"][:8] if a not in ("ipca", "igpm")]},
        "/api/historico": lambda p: historico.compara(p["ativos"][:8], p["inicio"], p["fim"], _num(p.get("valor", 10000), "o valor", 1, 1e12)),
        "/api/carteira": lambda p: historico.carteira({k: _num(v, "o peso", 0, 1000) for k, v in p["pesos"].items()}, p["inicio"], p["fim"], p.get("rebal", "anual"))}


GET = {"/api/painel": lambda q: painel(), "/api/catalogo": lambda q: catalogo(), "/api/bancos": lambda q: bancos(q.get("q", "")[:80]), "/api/banco": lambda q: banco_completo(q.get("cod", "")[:20])}


def atende(rota, corpo=None):
    """Porta única da API, usada pelo servidor local e pela versão web. Retorna (código, resposta)."""
    from urllib.parse import parse_qsl, urlparse
    u = urlparse(rota)
    f = (GET if corpo is None else POST).get(u.path)
    if not f:
        return 404, {"erro": "não encontrado"}
    try:
        return 200, f(dict(parse_qsl(u.query)) if corpo is None else corpo)
    except (ValueError, KeyError, TypeError) as e:
        if isinstance(e, TypeError):
            traceback.print_exc()
        return 400, {"erro": str(e) if type(e) is ValueError else f"Faltou o campo {e}." if isinstance(e, KeyError) else "Algum campo veio num formato que o lab não entende."}
    except Exception as e:
        traceback.print_exc()
        return 500, {"erro": f"Erro interno: {type(e).__name__}. Veja o terminal."}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _ok_host(self):
        return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

    def _manda(self, cod, corpo, tipo="application/json"):
        if not isinstance(corpo, bytes):
            corpo = json.dumps(corpo, ensure_ascii=False, default=str).encode()
        self.send_response(cod)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:")
        self.end_headers()
        self.wfile.write(corpo)

    def _roda(self, rota, corpo=None):
        try:
            self._manda(*atende(rota, corpo))
        except (ConnectionError, BrokenPipeError):
            pass

    def do_GET(self):
        if not self._ok_host():
            return self._manda(403, {"erro": "acesso só local"})
        est = ESTATICOS.get(self.path.split("?")[0])
        if est:
            return self._manda(200, (WEB / est[0]).read_bytes(), est[1])
        self._roda(self.path)

    def do_POST(self):
        # exigir JSON impede que outra página aberta no navegador dispare ações aqui
        if not self._ok_host() or "application/json" not in self.headers.get("Content-Type", ""):
            return self._manda(403, {"erro": "acesso só local"})
        n = int(self.headers.get("Content-Length") or 0)
        if self.path not in POST or n > 1_000_000:
            return self._manda(404, {"erro": "não encontrado"})
        try:
            p = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._manda(400, {"erro": "JSON inválido"})
        self._roda(self.path, p if isinstance(p, dict) else {})


def serve(porta=8765, abrir=True):
    s = ThreadingHTTPServer(("127.0.0.1", porta), H)
    url = f"http://127.0.0.1:{porta}"
    print(f"invest-lab em {url}  (Ctrl+C para parar)")
    threading.Thread(target=aquece, daemon=True).start()
    fontes.mercado_atualiza()
    if abrir:
        import webbrowser
        threading.Timer(0.6, webbrowser.open, (url,)).start()
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrado.")
