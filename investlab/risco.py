"""Leitura de risco: situação do emissor, garantia do FGC e taxa fora do padrão.

Os números vêm do IF.data (BCB). Os cortes que não são norma estão marcados em regras.json.
"""
from .regras import R

SIT = {"A": "autorizada", "LE": "em liquidação extrajudicial", "LO": "em liquidação ordinária", "F": "em falência", "I": "inativa"}
# Premissas de simulação (chance de quebra por ano), ajustáveis na tela. NÃO são estimativas de mercado.
PD_PADRAO = {"bom": 0.002, "atencao": 0.01, "grave": 0.05, "sem_dado": 0.01, "soberano": 0.0}


def avalia_banco(b):
    if not b:
        return {"nivel": "sem_dado", "motivos": ["Emissor não informado: a saúde dele não entrou na conta."]}
    m, nivel = [], "bom"
    if b["situacao"] == "A" and any(x in (b["segmento"] or "") for x in ("Corretora", "Distribuidora", "Pagamento")):
        return {"nivel": "sem_dado", "motivos": [f"{b['nome'].title()} vende o papel, mas não pode emiti-lo. O banco emissor não foi informado: confira o nome no app antes de aplicar."]}
    rb = R["basileia"]
    if b["situacao"] != "A":
        return {"nivel": "grave", "motivos": [f"Instituição {SIT.get(b['situacao'], b['situacao'])} segundo o Banco Central. Não há emissão nova legítima."]}
    bas = b["basileia"]
    if bas is None:
        nivel = "sem_dado"
        m.append("O Banco Central não publica Basileia para esta instituição.")
    elif bas < rb["minimo"]:
        nivel = "grave"
        m.append(f"Basileia de {bas * 100:.1f}%, abaixo da referência de 10,5%.".replace(".", ",", 1))
    elif bas < rb["confortavel"]:
        nivel = "atencao"
        m.append(f"Basileia de {bas * 100:.1f}%: acima do mínimo, com pouca folga.".replace(".", ",", 1))
    else:
        m.append(f"Basileia de {bas * 100:.1f}%, com folga sobre os 10,5%.".replace(".", ",", 1))
    if b["lucro"] is not None and b["lucro"] < 0:
        m.append("Prejuízo no período do último balanço publicado.")
        nivel = "atencao" if nivel == "bom" else nivel
    return {"nivel": nivel, "motivos": m}


def alertas_oferta(o, res, valor, g, bancoinfo, ja_no_emissor=0.0, tesouro_ref=None):
    """Alertas de pagamento e plausibilidade. res = saída de motor.projeta."""
    p, al = R["produtos"][o["tipo"]], []
    if o["tipo"] == "TESOURO":
        al.append(("ok", "Risco soberano: quem paga é o Tesouro Nacional."))
        if res["saida_antecipada"] and o["indexador"] == "SELIC_MAIS":
            al.append(("info", "Venda antes do vencimento: o Tesouro Selic oscila pouco, e o custo da venda já está na conta."))
        elif res["saida_antecipada"]:
            al.append(("atencao", "Venda antes do vencimento: o preço depende dos juros do dia. A conta supõe juros parados mais o choque escolhido."))
        return al, "soberano", 0.0
    fora = 0.0
    if p["fgc"]:
        lim = R["fgc"]["limite_emissor"]
        saldo = res["bruto"] + ja_no_emissor
        fora = max(0.0, saldo - lim)
        if fora > 0:
            al.append(("grave" if fora > 0.2 * saldo else "atencao", f"No fim, R$ {fora:,.0f} passam do limite do FGC (R$ 250 mil por conglomerado, somando juros).".replace(",", ".")))
        else:
            al.append(("ok", "Dentro do limite do FGC de R$ 250 mil por conglomerado, juros incluídos."))
    else:
        fora = res["bruto"]
        quem = {"banco": "do banco", "securitizadora": "dos devedores por trás do papel, não da securitizadora", "empresa": "da empresa"}[p["emissor"]]
        al.append(("atencao", f"Sem FGC: o pagamento depende só {quem}."))
    nivel = "sem_dado"
    if o["tipo"] == "POUPANCA" and not bancoinfo:
        nivel = "bom"
        al.append(("info", "Vale para qualquer banco. O limite do FGC soma poupança e outros papéis no mesmo banco."))
    elif p["emissor"] == "banco":
        a = avalia_banco(bancoinfo)
        nivel = a["nivel"]
        al += [(nivel if nivel in ("grave", "atencao") else "ok" if nivel == "bom" else "info", t) for t in a["motivos"]]
    # taxa boa demais: cortes do lab, não norma
    t, idx = o.get("taxa", 0), o["indexador"]
    if p["fgc"]:
        if (idx == "CDI_PCT" and t >= 1.25) or (idx == "CDI_MAIS" and t >= 0.03):
            al.append(("atencao", "Taxa bem acima do comum para papel com FGC. Costuma ser promoção com limite de valor ou emissor que precisa pagar mais para captar."))
        if tesouro_ref is not None and idx in ("PRE", "IPCA_MAIS") and t - tesouro_ref >= 0.02:
            al.append(("atencao", f"Paga {(t - tesouro_ref) * 100:.1f} p.p. acima do Tesouro de prazo parecido. O prêmio é o preço do risco.".replace(".", ",", 1)))
    return al, nivel, fora
