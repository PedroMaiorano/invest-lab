"""Rede simulada, no mesmo formato das APIs reais (lido em 26/12/2026). Os números são SINTÉTICOS."""
import json
import math
import random
import re
import urllib.parse
from datetime import date, timedelta

from investlab import fontes
from investlab.calendario import dias_uteis, du

HOJE = date.today()


def _sgs(cod, a, b):
    f = lambda d, v: {"data": f"{d:%d/%m/%Y}", "valor": v}
    selic = lambda d: 9.5 + 4.25 * math.sin((d.toordinal() - 736000) / 900) if d < HOJE - timedelta(400) else 13.75
    if cod in (433, 189):
        out, d = [], date(a.year, a.month, 1)
        while d <= b and d < date(HOJE.year, HOJE.month, 1):
            out.append(f(d, f"{0.42 + 0.25 * math.sin(d.month + d.year):.2f}"))
            d = date(d.year + d.month // 12, d.month % 12 + 1, 1)
        return out
    if cod in (195, 226, 432):
        n = (b - a).days + 1
        return [f(a + timedelta(i), {195: "0.6694", 226: "0.1686", 432: f"{selic(a + timedelta(i)):.2f}"}[cod]) for i in range(n)]
    ds = dias_uteis(a, b + timedelta(1))
    if cod in (11, 12):
        return [f(d, f"{((1 + (selic(d) - .1) / 100) ** (1 / 252) - 1) * 100:.6f}") for d in ds]
    base = 5.6 if cod == 1 else 6.0
    return [f(d, f"{base * math.exp(-(HOJE - d).days / 9000 + 0.08 * math.sin(d.toordinal() / 150)):.4f}") for d in ds]


REAIS = [("Tesouro Selic", 2029, 3, 1, .06, .07), ("Tesouro Selic", 2031, 3, 1, .11, .12), ("Tesouro Prefixado", 2028, 1, 1, 13.54, 13.66), ("Tesouro Prefixado", 2029, 1, 1, 13.47, 13.59),
         ("Tesouro Prefixado", 2032, 1, 1, 13.79, 13.91), ("Tesouro IPCA+", 2029, 5, 15, 6.92, 7.04), ("Tesouro IPCA+", 2032, 8, 15, 7.39, 7.51), ("Tesouro IPCA+", 2040, 8, 15, 7.22, 7.34),
         ("Tesouro IPCA+ com Juros Semestrais", 2035, 5, 15, 7.33, 7.45)]


def _tesouro():
    L = ["Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;PU Compra Manha;PU Venda Manha;PU Base Manha"]
    c = lambda x: f"{x:.2f}".replace(".", ",")
    for t, a, m, d, tc, tv in REAIS:
        v = date(a, m, d)
        for b in dias_uteis(HOJE - timedelta(900), HOJE):
            y = tc + math.sin(b.toordinal() / 90) * (0 if b >= HOJE - timedelta(5) or "Selic" in t else .6)
            cres = 1.0 if t == "Tesouro Prefixado" else 1.1 ** ((b - HOJE).days / 365) * (18 if "Selic" in t else 4.5)
            pu = lambda x: 1000 * cres / (1 + x / 100) ** (du(b, v) / 252)
            L.append(f"{t};{v:%d/%m/%Y};{b:%d/%m/%Y};{c(y)};{c(y + tv - tc)};{c(pu(y))};{c(pu(y + tv - tc))};{c(pu(y + tv - tc))}")
    return "\r\n".join(L)


BANCOS = [("BANCO EXEMPLO GRANDE S.A.", "11111111", "C1", "A", .156, 4.3e8, 7.8e9, 1.05e11), ("BANCO EXEMPLO MÉDIO S.A.", "22222222", "C2", "A", .118, 5e7, 9e8, 1.1e10),
          ("BANCO EXEMPLO FRÁGIL S.A.", "33333333", None, "A", .092, -4e7, 2e8, 4e9), ("BANCO EXEMPLO S.A. - EM LIQUIDAÇÃO EXTRAJUDICIAL", "44444444", None, "LE", None, None, None, None)]


def baixar(url, espera=60):
    u = urllib.parse.unquote(url)
    if "bcdata.sgs" in u:
        a, b = [date(*map(int, reversed(x.split("/")))) for x in re.findall(r"data(?:Inicial|Final)=([\d/]+)", u)]
        return json.dumps(_sgs(int(re.search(r"sgs\.(\d+)", u)[1]), a, b)).encode()
    if "Inflacao12Meses" in u:
        return json.dumps({"value": [{"Data": "2026-12-18", "Mediana": 5.5593}]}).encode()
    if "ExpectativasMercadoTrimestrais" in u:
        return json.dumps({"value": [{"Data": "2026-12-18", "DataReferencia": f"{q}/{a}", "Mediana": 1 + q / 10, "Minimo": .5, "Maximo": 2} for a in (HOJE.year, HOJE.year + 1) for q in (1, 2, 3, 4)]}).encode()
    if "ExpectativaMercadoMensais" in u:
        return json.dumps({"value": [{"Data": "2026-12-18", "DataReferencia": f"{m:02d}/{HOJE.year + 1}", "Mediana": .3 + m / 100, "Minimo": .1, "Maximo": .9} for m in range(1, 13)]}).encode()
    if "ExpectativasMercadoSelic" in u:
        return json.dumps({"value": [{"Data": "2026-12-18", "Reuniao": f"R{r}/{HOJE.year + 1}", "Mediana": 13.75 - r / 8, "Minimo": 11, "Maximo": 15} for r in range(8, 0, -1)]}).encode()
    if "ExpectativasMercadoAnuais" in u:
        ind = re.search(r"Indicador eq '([^']+)'", u)[1]
        t = {"Selic": [12.75, 11, 10.5, 10, 10], "IPCA": [5.3765, 4.0728, 4, 3.95, 3.9], "Câmbio": [5.55, 5.6, 5.61, 5.7, 5.75], "PIB Total": [1.8, 1.9, 2, 2, 2], "IGP-M": [4.7, 4, 4, 4, 4]}[ind]
        return json.dumps({"value": [{"Data": "2026-12-18", "DataReferencia": str(HOJE.year + 1 + i), "Mediana": x, "DesvioPadrao": .6, "Minimo": x - 1, "Maximo": x + 1} for i, x in enumerate(t)]}).encode()
    if "package_show" in u:
        return json.dumps({"result": {"resources": [{"format": "PDF", "url": "x"}, {"format": "CSV", "url": "http://falso/t.csv"}]}}).encode()
    if u.endswith("t.csv"):
        return _tesouro().encode()
    if "IfDataValores" in u:
        if re.search(r"@AnoMes=(\d+)", u)[1] > "202609":
            return b'{"value":[]}'
        nomes = ("Índice de Basileia", "Lucro Líquido", "Patrimônio Líquido", "Ativo Total")
        return json.dumps({"value": [{"CodInst": b[2] or b[1], "NomeColuna": n, "Saldo": x} for b in BANCOS for n, x in zip(nomes, b[4:]) if x is not None]}).encode()
    if "IfDataCadastro" in u:
        return json.dumps({"value": [{"CodInst": b[1], "NomeInstituicao": b[0], "Situacao": b[3], "SegmentoTb": "Banco Múltiplo", "Tcb": "B1", "Sr": "S3", "Uf": "SP", "CodConglomeradoPrudencial": b[2], "Td": "I"} for b in BANCOS]}).encode()
    if "directory.openbanking" in u:
        api = lambda m, x: {"CustomerFriendlyName": m, "ApiResources": [{"ApiFamilyType": fontes.FAMILIA_OF, "ApiDiscoveryEndpoints": [{"ApiEndpoint": f"https://{x}.falso/bank-fixed-incomes"}]}]}
        return json.dumps([{"OrganisationName": "Org", "AuthorisationServers": [api("Banco Grande", "a"), api("Corretora Y", "b"), api("Banco Fora do Ar", "c")]}]).encode()
    if ".falso/bank-fixed-incomes" in u:
        if "//c." in u:
            raise OSError("HTTP 403")
        def linha(t, ix, taxa, cnpj, prazo="361_1080", res="DATA_VENCIMENTO", pub="PESSOA_NATURAL", ops=1.0, nome="Banco Exemplo Grande S.A."):
            return {"issuerInstitutionName": nome, "issuerInstitutionCnpjNumber": cnpj, "investmentType": t, "targetAudience": pub, "investmentConditions": {"minimumAmount": "1000.00", "expirationPeriod": prazo, "gracePeriod": prazo, "redemptionTerm": res},
                    "index": {"indexer": ix, "issueRemunerationRate": {"minimum": str(taxa * .9), "maximum": str(taxa * 1.1), "prices": [{"interval": "1_FAIXA", "value": str(taxa * .95), "operationRate": str(ops * .3)}, {"interval": "2_FAIXA", "value": str(taxa), "operationRate": str(ops * .7)}]}}}
        G, F = "11111111000191", "33333333000191"
        L = [linha("CDB", "CDI", 1.05, G), linha("LCI", "CDI", .93, G), linha("LCA", "PRE_FIXADO", .12, G), linha("CDB", "IPCA", .08, G), linha("CDB", "DI", 1.0, G, res="DIARIA"), linha("CDB", "CDI", 2.0, G), linha("CDB", "CDI", 1.18, F, nome="Banco Exemplo Frágil S.A."),
             linha("CDB", "CDI", 1.4, G, pub="PESSOA_JURIDICA"), linha("CDB", "CDI", 1.4, fontes.CNPJ_EXEMPLO), linha("CDB", "CDI", 1.4, G, ops=0), linha("CDB", "CDI", 110, G), linha("CDB", "CDI", 1.3, G, prazo="1_360")]
        pag = int(re.search(r"page=(\d+)", u)[1])
        return json.dumps({"data": L[:6] if pag == 1 else L[6:], "meta": {"totalPages": 2}}).encode()
    if "finance/chart" in u:
        s = u.split("/chart/")[1].split("?")[0]
        if s == "NAOEXISTE.SA":
            raise OSError("HTTP 404")
        r = random.Random(s)
        vol, mu, p = (.6, .3, 9000) if "BTC" in s else (.2, .1, 100)
        ds = dias_uteis(HOJE - timedelta(3700), HOJE)
        v = []
        for _ in ds:
            p *= math.exp((mu - vol ** 2 / 2) / 252 + vol / math.sqrt(252) * r.gauss(0, 1))
            v.append(p)
        ts = [(d - date(1970, 1, 1)).days * 86400 + 50400 for d in ds]
        return json.dumps({"chart": {"result": [{"meta": {"currency": "BRL" if s.endswith(".SA") or s == "^BVSP" else "USD", "regularMarketPrice": v[-1], "gmtoffset": -10800, "shortName": s}, "timestamp": ts,
                                                 "indicators": {"adjclose": [{"adjclose": v}], "quote": [{"close": v}]}}]}}).encode()
    raise OSError(f"URL não simulada: {url}")


def instala(pasta):
    from pathlib import Path
    fontes.baixar, fontes.BANCO = baixar, Path(pasta) / "cache.db"
    fontes.falhas.clear()
