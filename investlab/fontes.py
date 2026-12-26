"""Coleta e cache local (SQLite). Só bibliotecas padrão.

Fontes: BCB/SGS, BCB/Focus, BCB/IF.data, Tesouro Transparente (oficiais) e Yahoo Finance (não oficial).
Se a rede falhar, devolve o que está no cache e registra a falha em `falhas`.
"""
import csv
import io
import json
import sqlite3
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BANCO = RAIZ / "dados" / "cache.db"
SEMENTE = json.loads((Path(__file__).parent / "semente.json").read_text(encoding="utf-8"))
falhas = {}
OFFLINE = False  # na versão web os dados vêm prontos, num arquivo gerado por publicar.py
_trava = threading.RLock()
_travas_chave = {}
UA = {"User-Agent": "Mozilla/5.0 (invest-lab; uso pessoal)", "Accept": "*/*"}

SGS = {  # código: (nome, periodicidade, validade do cache em horas)
    11: ("Selic diária", "d", 6), 12: ("CDI diário", "d", 6), 432: ("Selic meta", "d", 6), 1: ("Dólar comercial (venda)", "d", 3),
    21619: ("Euro (venda)", "d", 6), 433: ("IPCA mensal", "m", 12), 189: ("IGP-M mensal", "m", 12), 195: ("Poupança", "d", 12), 226: ("TR", "d", 12),
}


def baixar(url, espera=60):
    """GET. Se o Python não reconhece o certificado, confere de novo pelo repositório do sistema.

    Caixa, Bradesco, Inter e outros usam ICP-Brasil, que o Windows conhece e o Python não carrega.
    A verificação nunca é desligada: se o sistema também recusar, a consulta falha.
    """
    ped = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(ped, timeout=espera) as r:
            return r.read()
    except urllib.error.URLError as e:
        if not isinstance(e.reason, ssl.SSLCertVerificationError):
            raise
        try:
            from .terceiros import truststore
        except ImportError:  # Python 3.9
            raise e
        with urllib.request.urlopen(ped, timeout=espera, context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)) as r:
            return r.read()


def _json(url):
    return json.loads(baixar(url).decode("utf-8"))


@contextmanager
def con():
    """Conexão que grava ao sair e sempre fecha (no Windows, conexão aberta trava o arquivo)."""
    BANCO.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(BANCO, timeout=60)
    c.executescript("""
      CREATE TABLE IF NOT EXISTS serie(id TEXT, d TEXT, v REAL, PRIMARY KEY(id,d)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS meta(chave TEXT PRIMARY KEY, quando REAL, valor TEXT);
      CREATE TABLE IF NOT EXISTS tesouro(tipo TEXT, venc TEXT, d TEXT, tc REAL, tv REAL, pc REAL, pv REAL, PRIMARY KEY(tipo,venc,d)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS bancos(cod TEXT PRIMARY KEY, nome TEXT, situacao TEXT, segmento TEXT, tcb TEXT, sr TEXT, uf TEXT, congl TEXT, ref TEXT,
        basileia REAL, lucro REAL, pl REAL, ativo REAL, captacoes REAL, credito REAL);
      CREATE TABLE IF NOT EXISTS banco_hist(cod TEXT, ref TEXT, basileia REAL, lucro REAL, pl REAL, ativo REAL, captacoes REAL, credito REAL, PRIMARY KEY(cod,ref)) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS papeis(endpoint TEXT, marca TEXT, tipo TEXT, indexador TEXT, emissor TEXT, cnpj TEXT, tipica REAL, minima REAL, maxima REAL,
        prazo TEXT, carencia TEXT, resgate TEXT, valor_min REAL, coletado REAL);
      CREATE INDEX IF NOT EXISTS papeis_ep ON papeis(endpoint);
    """)
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='mercado'").fetchone():
        with _trava, c:  # versão anterior da tabela, sem carência
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='mercado'").fetchone():
                c.execute("INSERT INTO papeis SELECT endpoint,marca,tipo,indexador,emissor,cnpj,tipica,minima,maxima,prazo,NULL,resgate,valor_min,coletado FROM mercado")
                c.execute("DROP TABLE mercado")
    try:
        with c:
            yield c
    finally:
        c.close()


def _meta(chave):
    with con() as c:
        r = c.execute("SELECT quando, valor FROM meta WHERE chave=?", (chave,)).fetchone()
    return (r[0], json.loads(r[1])) if r else (0, None)


def _grava_meta(c, chave, valor=None):
    c.execute("INSERT OR REPLACE INTO meta VALUES(?,?,?)", (chave, time.time(), json.dumps(valor)))


def _se_velho(chave, horas, func, forcar=False):
    """Executa func se o cache passou da validade. Falha de rede não derruba: registra e segue com o cache."""
    if OFFLINE:
        return
    with _trava:
        t = _travas_chave.setdefault(chave, threading.Lock())
    with t:
        if not forcar and time.time() - _meta(chave)[0] < horas * 3600:
            return
        f = falhas.get(chave)
        if f and not forcar and time.time() - f["quando"] < 120:
            return
        try:
            func()
            falhas.pop(chave, None)
        except Exception as e:  # rede, formato ou HTTP: qualquer um vira aviso no painel
            falhas[chave] = {"quando": time.time(), "erro": f"{type(e).__name__}: {e}"[:200]}


# ---------- Banco Central: SGS ----------
def _br(s):
    return datetime.strptime(s, "%d/%m/%Y").date()


def sgs(cod, forcar=False):
    """Série completa desde 2000 como lista [(iso, valor)]."""
    chave = f"sgs:{cod}"

    def busca():
        with con() as c:
            ult = c.execute("SELECT max(d) FROM serie WHERE id=?", (chave,)).fetchone()[0]
        ini = min(date.fromisoformat(ult), date.today()) - timedelta(days=45) if ult else date(2000, 1, 1)
        linhas = []
        while ini <= date.today():
            fim = min(date(ini.year + 9, 12, 31), date.today())
            u = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{cod}/dados?formato=json&dataInicial={ini:%d/%m/%Y}&dataFinal={fim:%d/%m/%Y}"
            for tent in range(3):
                try:
                    linhas += [(chave, _br(x["data"]).isoformat(), float(x["valor"])) for x in _json(u) if x.get("valor") not in (None, "")]
                    break
                except urllib.error.HTTPError as e:
                    if e.code == 404:  # janela sem dados
                        break
                    if tent == 2:
                        raise
                    time.sleep(1 + tent)
            ini = fim + timedelta(days=1)
        if not linhas and not ult:
            raise ValueError("série vazia")
        with con() as c:
            c.executemany("INSERT OR REPLACE INTO serie VALUES(?,?,?)", linhas)
            _grava_meta(c, chave)

    _se_velho(chave, SGS[cod][2], busca, forcar)
    with con() as c:
        return c.execute("SELECT d,v FROM serie WHERE id=? ORDER BY d", (chave,)).fetchall()


def ultimo(serie, ate=None):
    ate = (ate or date.today()).isoformat()
    for d, v in reversed(serie):
        if d <= ate:
            return d, v
    return None, None


# ---------- Banco Central: Focus ----------
def focus(forcar=False):
    base = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"

    def busca():
        out = {}
        for ind in ("Selic", "IPCA", "Câmbio", "PIB Total", "IGP-M"):
            filtro = urllib.parse.quote(f"Indicador eq '{ind}' and baseCalculo eq 0")
            v = _json(f"{base}ExpectativasMercadoAnuais?$top=8&$orderby=Data%20desc&$format=json&$filter={filtro}")["value"]
            if v:
                ref = v[0]["Data"]
                out[ind] = {"data": ref, "anos": {x["DataReferencia"]: [x["Mediana"], x["DesvioPadrao"]] for x in v if x["Data"] == ref}}
        filtro = urllib.parse.quote("Indicador eq 'IPCA' and baseCalculo eq 0 and Suavizada eq 'N'")
        x = _json(f"{base}ExpectativasMercadoInflacao12Meses?$top=1&$orderby=Data%20desc&$format=json&$filter={filtro}")["value"][0]
        out["IPCA12"] = {"data": x["Data"], "mediana": x["Mediana"]}
        with con() as c:
            _grava_meta(c, "focus", out)

    _se_velho("focus", 12, busca, forcar)
    return _meta("focus")[1]


def focus_detalhe(forcar=False):
    """Focus aberto por ano, trimestre e mês (Selic: por reunião do Copom). Cada ponto: [mediana, mínimo, máximo]."""
    base = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
    pedidos = [("ano", i, "ExpectativasMercadoAnuais", 8) for i in ("Selic", "IPCA", "IGP-M", "PIB Total", "Câmbio")] + \
              [("trimestre", i, "ExpectativasMercadoTrimestrais", 14) for i in ("IPCA", "PIB Total", "Câmbio")] + \
              [("mes", i, "ExpectativaMercadoMensais", 28) for i in ("IPCA", "IGP-M", "Câmbio")] + [("mes", "Selic", "ExpectativasMercadoSelic", 24)]

    def ordem(vista, r):
        """'2027' | '1/2027' (trimestre) | '01/2027' (mês) | 'R1/2027' (reunião) -> chave ordenável."""
        p = r.replace("R", "").split("/")
        return (int(p[-1]), int(p[0]) if len(p) > 1 else 0)

    def busca():
        from concurrent.futures import ThreadPoolExecutor

        def um(x):
            vista, ind, ent, top = x
            f = urllib.parse.quote(f"Indicador eq '{ind}' and baseCalculo eq 0")
            try:
                v = _json(f"{base}{ent}?$top={top}&$orderby=Data%20desc&$format=json&$filter={f}")["value"]
                dia = v[0]["Data"]
                pts = {str(y.get("DataReferencia") or y.get("Reuniao")): [y["Mediana"], y["Minimo"], y["Maximo"]] for y in v if y["Data"] == dia}
                return vista, ind, dia, sorted(pts.items(), key=lambda k: ordem(vista, k[0]))
            except Exception:
                return vista, ind, None, []
        out = {"ano": {}, "trimestre": {}, "mes": {}, "data": None}
        with ThreadPoolExecutor(5) as ex:
            for vista, ind, dia, pts in ex.map(um, pedidos):
                if pts:
                    out[vista][ind] = pts
                    out["data"] = max(out["data"] or dia, dia)
        if not out["ano"]:
            raise ValueError("Focus sem resposta")
        # Selic no fim do trimestre = decisão da última reunião dele (são 8 por ano: R2, R4, R6 e R8)
        out["trimestre"]["Selic"] = [(f"{int(r[1:].split('/')[0]) // 2}/{r.split('/')[1]}", v) for r, v in out["mes"].get("Selic", []) if int(r[1:].split("/")[0]) % 2 == 0]
        with con() as c:
            _grava_meta(c, "focus_det", out)

    _se_velho("focus_det", 12, busca, forcar)
    d = _meta("focus_det")[1]
    if not d:
        return None
    h = date.today()
    corte = {"ano": (h.year, 0), "trimestre": (h.year, (h.month - 1) // 3 + 1), "mes": (h.year, h.month)}
    for vista in corte:
        for ind, pts in list(d[vista].items()):
            c = (h.year, 0) if vista == "mes" and ind == "Selic" else corte[vista]
            d[vista][ind] = [p for p in pts if ordem(vista, p[0]) >= c]
    return d


# ---------- Tesouro Direto ----------
CKAN = "https://www.tesourotransparente.gov.br/ckan/api/3/action/package_show?id=taxas-dos-titulos-ofertados-pelo-tesouro-direto"


_baixando = threading.Event()


def tesouro_atualiza(forcar=False, espera=0.0):
    """O arquivo tem 15 MB. Baixa em segundo plano; quem chama espera no máximo `espera` segundos."""
    def busca():
        rec = next(r for r in _json(CKAN)["result"]["resources"] if r["format"].upper() == "CSV")
        txt = baixar(rec["url"], 300).decode("utf-8", "replace")
        n = lambda s: float(s.replace(".", "").replace(",", ".")) if s.strip() else None
        iso = lambda s: "-".join(reversed(s.split("/")))
        linhas = csv.DictReader(io.StringIO(txt), delimiter=";")
        with con() as c:
            c.executemany("INSERT OR REPLACE INTO tesouro VALUES(?,?,?,?,?,?,?)", (
                (x["Tipo Titulo"], iso(x["Data Vencimento"]), iso(x["Data Base"]), n(x["Taxa Compra Manha"]), n(x["Taxa Venda Manha"]),
                 n(x["PU Compra Manha"]), n(x["PU Venda Manha"])) for x in linhas))
            _grava_meta(c, "tesouro")

    def roda():
        try:
            _se_velho("tesouro", 12, busca, forcar)
        finally:
            _baixando.clear()
    if OFFLINE or (not forcar and time.time() - _meta("tesouro")[0] < 12 * 3600):
        return
    _baixando.set()
    t = threading.Thread(target=roda, daemon=True)
    t.start()
    t.join(espera)


def tesouro_atual(espera=0.0):
    tesouro_atualiza(espera=espera)
    with con() as c:
        d = c.execute("SELECT max(d) FROM tesouro").fetchone()[0]
        r = c.execute("SELECT tipo,venc,tc,tv,pc,pv FROM tesouro WHERE d=? AND venc>? ORDER BY tipo,venc", (d, date.today().isoformat())).fetchall() if d else []
    return {"data": d, "baixando": _baixando.is_set(), "titulos": [dict(zip(("tipo", "venc", "taxa_compra", "taxa_venda", "pu_compra", "pu_venda"), x)) for x in r]}


def tesouro_hist(tipo, venc):
    tesouro_atualiza(espera=180)
    with con() as c:
        return c.execute("SELECT d,pc,pv,tc,tv FROM tesouro WHERE tipo=? AND venc=? AND pv>0 ORDER BY d", (tipo, venc)).fetchall()


# ---------- IF.data (saúde dos bancos) ----------
def bancos_atualiza(forcar=False):
    base = "https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata/"

    def busca():
        a, m = date.today().year, (date.today().month - 1) // 3 * 3
        vals = []
        for _ in range(5):
            if m == 0:
                a, m = a - 1, 12
            ref = f"{a}{m:02d}"
            vals = _json(f"{base}IfDataValores(AnoMes=@AnoMes,TipoInstituicao=@TipoInstituicao,Relatorio=@Relatorio)"
                         f"?@AnoMes={ref}&@TipoInstituicao=1&@Relatorio='1'&$format=json")["value"]
            if vals:
                break
            m -= 3
        if not vals:
            raise ValueError("IF.data sem trimestre publicado")
        col = {"Índice de Basileia": "basileia", "Lucro Líquido": "lucro", "Patrimônio Líquido": "pl", "Ativo Total": "ativo", "Captações": "captacoes", "Carteira de Crédito": "credito"}
        num = {}
        for x in vals:
            k = col.get(x["NomeColuna"].strip())
            if k:
                num.setdefault(x["CodInst"], {})[k] = x["Saldo"]
        cad = _json(f"{base}IfDataCadastro(AnoMes=@AnoMes)?@AnoMes={ref}&$format=json")["value"]
        linhas = []
        for x in cad:
            if x["Td"] != "I":  # só instituições individuais; o conglomerado entra pelos números
                continue
            v = num.get(x["CodConglomeradoPrudencial"]) or num.get(x["CodInst"]) or {}
            linhas.append((x["CodInst"], x["NomeInstituicao"], x["Situacao"], x["SegmentoTb"], x["Tcb"], x["Sr"], x["Uf"], x["CodConglomeradoPrudencial"], ref,
                           *(v.get(k) for k in ("basileia", "lucro", "pl", "ativo", "captacoes", "credito"))))
        with con() as c:
            c.execute("DELETE FROM bancos")
            c.executemany("INSERT OR REPLACE INTO bancos VALUES(" + ",".join("?" * 15) + ")", linhas)
            _grava_meta(c, "bancos")
    _se_velho("bancos", 24 * 7, busca, forcar)


COLS = ("cod", "nome", "situacao", "segmento", "tcb", "sr", "uf", "congl", "ref", "basileia", "lucro", "pl", "ativo", "captacoes", "credito")


def bancos_busca(q, limite=25):
    bancos_atualiza()
    termos = [t for t in q.upper().split() if t]
    with con() as c:
        r = c.execute("SELECT " + ",".join(COLS) + " FROM bancos WHERE situacao<>'I' " + "AND nome LIKE ? " * len(termos) + "ORDER BY coalesce(ativo,0) DESC LIMIT ?",
                      (*(f"%{t}%" for t in termos), limite)).fetchall()
    return [dict(zip(COLS, x)) for x in r]


def banco(cod):
    bancos_atualiza()
    with con() as c:
        r = c.execute("SELECT " + ",".join(COLS) + " FROM bancos WHERE cod=?", (cod,)).fetchone()
    return dict(zip(COLS, r)) if r else None


def banco_hist(b, trimestres=8):
    """Últimos trimestres do banco (ou do conglomerado). Baixa cada trimestre fechado uma única vez, para todos os bancos."""
    from concurrent.futures import ThreadPoolExecutor
    if not b or not b["ref"]:
        return []
    a, m, refs = int(b["ref"][:4]), int(b["ref"][4:]), []
    for _ in range(trimestres):
        refs.append(f"{a}{m:02d}")
        a, m = (a, m - 3) if m > 3 else (a - 1, 12)
    col = {"Índice de Basileia": "basileia", "Lucro Líquido": "lucro", "Patrimônio Líquido": "pl", "Ativo Total": "ativo", "Captações": "captacoes", "Carteira de Crédito": "credito"}
    base = "https://olinda.bcb.gov.br/olinda/servico/IFDATA/versao/v1/odata/"

    def um(ref):
        def busca():
            v = _json(f"{base}IfDataValores(AnoMes=@AnoMes,TipoInstituicao=@TipoInstituicao,Relatorio=@Relatorio)"
                      f"?@AnoMes={ref}&@TipoInstituicao=1&@Relatorio='1'&$format=json")["value"]
            num = {}
            for x in v:
                k = col.get(x["NomeColuna"].strip())
                if k:
                    num.setdefault(x["CodInst"], {})[k] = x["Saldo"]
            if not num:
                raise ValueError("trimestre vazio")
            with con() as c:
                c.executemany("INSERT OR REPLACE INTO banco_hist VALUES(?,?,?,?,?,?,?,?)", [(k, ref, *(z.get(i) for i in ("basileia", "lucro", "pl", "ativo", "captacoes", "credito"))) for k, z in num.items()])
                _grava_meta(c, f"ifhist:{ref}")
        _se_velho(f"ifhist:{ref}", 24 * 365, busca)
    if not OFFLINE:
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(um, refs))
    with con() as c:
        r = c.execute(f"SELECT ref,basileia,lucro,pl,ativo,captacoes,credito FROM banco_hist WHERE cod=? AND ref IN ({','.join('?' * len(refs))}) ORDER BY ref", (b["congl"] or b["cod"], *refs)).fetchall()
    return [dict(zip(("ref", "basileia", "lucro", "pl", "ativo", "captacoes", "credito"), x)) for x in r]


def grupo_do_banco(b):
    with con() as c:
        r = c.execute("SELECT cod,nome,segmento,situacao FROM bancos WHERE congl=? AND cod<>? ORDER BY coalesce(ativo,0) DESC, nome", (b["congl"], b["cod"])).fetchall() if b["congl"] else []
    return [dict(zip(("cod", "nome", "segmento", "situacao"), x)) for x in r]


# ---------- Yahoo Finance (não oficial) ----------
def yahoo(simbolo, forcar=False):
    """Fechamento ajustado por proventos, diário. Retorna {moeda, preco, serie[(iso,v)]}."""
    chave = f"yf:{simbolo}"

    def busca():
        q = urllib.parse.quote(simbolo)
        j = _json(f"https://query1.finance.yahoo.com/v8/finance/chart/{q}?period1=946684800&period2={int(time.time()) + 86400}&interval=1d&events=div")
        r = j["chart"]["result"][0]
        aj = (r["indicators"].get("adjclose") or [{}])[0].get("adjclose") or r["indicators"]["quote"][0]["close"]
        fuso = r["meta"].get("gmtoffset", 0)
        linhas = [(chave, datetime.fromtimestamp(t + fuso, timezone.utc).date().isoformat(), v) for t, v in zip(r["timestamp"], aj) if v]
        fech = [v for v in r["indicators"]["quote"][0]["close"] if v]
        with con() as c:
            c.execute("DELETE FROM serie WHERE id=?", (chave,))
            c.executemany("INSERT OR REPLACE INTO serie VALUES(?,?,?)", linhas)
            _grava_meta(c, chave, {"moeda": r["meta"].get("currency"), "preco": r["meta"].get("regularMarketPrice"), "nome": r["meta"].get("longName") or r["meta"].get("shortName") or simbolo,
                                   "hora": r["meta"].get("regularMarketTime"), "anterior": fech[-2] if len(fech) > 1 else None})
    _se_velho(chave, 0.5, busca, forcar)
    m = _meta(chave)[1]
    if not m:
        return None
    with con() as c:
        m["serie"] = c.execute("SELECT d,v FROM serie WHERE id=? ORDER BY d", (chave,)).fetchall()
    return m


# ---------- Open Finance: taxas de CDB, RDB, LCI e LCA ----------
DIRETORIO_OF = "https://data.directory.openbankingbrasil.org.br/participants"
FAMILIA_OF = "opendata-investments_bank-fixed-incomes"
INDEX_OF = {"CDI": "CDI_PCT", "DI": "CDI_PCT", "PRE_FIXADO": "PRE", "IPCA": "IPCA_MAIS"}
PLAUSIVEL = {"CDI_PCT": (0.5, 4.0), "PRE": (0.02, 0.4), "IPCA_MAIS": (0.0001, 0.2)}  # fora disso é erro de digitação do banco
TETO_CDI = {False: 1.25, True: 1.02}  # % do CDI fora do comum: False = CDB e RDB, True = LCI e LCA. Corte do lab, não norma
CNPJ_EXEMPLO = "13456789000112"  # linha de exemplo da especificação, publicada por engano por alguns bancos
_mercado_baixando = threading.Event()


def _f(x):
    if isinstance(x, dict):
        x = x.get("amount", x.get("value"))
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def normaliza_of(it):
    """Uma linha do Open Finance vira tupla da tabela mercado, ou None se não serve para pessoa física."""
    d = lambda x: x if isinstance(x, dict) else {}
    ix, cond = d(it.get("index")), d(it.get("investmentConditions"))
    idx, rem = INDEX_OF.get(ix.get("indexer")), d(ix.get("issueRemunerationRate"))
    cnpj = "".join(c for c in str(it.get("issuerInstitutionCnpjNumber") or "") if c.isdigit())
    if it.get("targetAudience") != "PESSOA_NATURAL" or not idx or it.get("investmentType") not in ("CDB", "RDB", "LCI", "LCA") or cnpj == CNPJ_EXEMPLO:
        return None
    faixas = [(_f(d(p).get("value")), _f(d(p).get("operationRate")) or 0) for p in (rem.get("prices") if isinstance(rem.get("prices"), list) else [])]
    faixas = sorted((v, w) for v, w in faixas if v is not None and w > 0)
    if not faixas:
        return None  # sem operação no mês: só tabela, ninguém contratou
    meta, acc, tip = sum(w for _, w in faixas) / 2, 0.0, faixas[-1][0]
    for v, w in faixas:
        acc += w
        if acc >= meta - 1e-9:
            tip = v
            break
    mi, ma = _f(rem.get("minimum")), _f(rem.get("maximum"))
    lo, hi = PLAUSIVEL[idx]
    if not lo <= tip <= hi or (mi is not None and tip < mi - 1e-6) or (ma is not None and tip > ma + 1e-6):
        return None
    prazo = cond.get("expirationPeriod")
    if prazo not in ("1_360", "361_1080", "1081+"):
        return None
    res = str(cond.get("redemptionTerm") or "").upper()
    res = "carencia" if "CARENCIA" in res else "diaria" if res.startswith(("DIARI", "DIÁRI")) else "vencimento"
    car = cond.get("gracePeriod") if cond.get("gracePeriod") in ("1_360", "361_1080", "1081+") else None
    return it["investmentType"], idx, str(it.get("issuerInstitutionName") or "").strip(), cnpj, tip, mi, ma, prazo, car, res, _f(cond.get("minimumAmount"))


def _baixa_of(ep):
    """Pagina até vir página vazia ou repetida: o total declarado por alguns bancos está errado."""
    linhas, vistas = [], set()
    for tam in (1000, 25):
        try:
            for pag in range(1, 81):
                bruto = baixar(f"{ep['url']}{'&' if '?' in ep['url'] else '?'}page={pag}&page-size={tam}", 40)
                j = json.loads(bruto.decode("utf-8"))
                dados = j.get("data") or []
                marca = json.dumps(dados, sort_keys=True)
                if not dados or marca in vistas:
                    break
                vistas.add(marca)
                linhas += dados
                if pag >= int((j.get("meta") or {}).get("totalPages") or 1):
                    break
            return linhas
        except Exception:
            if tam == 25:
                raise
            linhas, vistas = [], set()


def mercado_atualiza(forcar=False, espera=0.0):
    """Taxas praticadas no mês anterior por banco. Em segundo plano, como o Tesouro."""
    def busca():
        from concurrent.futures import ThreadPoolExecutor
        eps = {}
        for org in _json(DIRETORIO_OF):
            for srv in org.get("AuthorisationServers") or []:
                for api in srv.get("ApiResources") or []:
                    if api.get("ApiFamilyType") == FAMILIA_OF:
                        for e in api.get("ApiDiscoveryEndpoints") or []:
                            u = e.get("ApiEndpoint") or ""
                            if u.startswith("https://"):
                                eps.setdefault(u, {"url": u, "marca": srv.get("CustomerFriendlyName") or org.get("OrganisationName") or u})
        falhou, ok = [], 0

        def um(ep):
            try:
                return ep, [x for x in map(normaliza_of, _baixa_of(ep)) if x], None
            except Exception as e:
                return ep, [], f"{type(e).__name__}: {e}"[:120]
        with ThreadPoolExecutor(8) as ex:
            res = list(ex.map(um, eps.values()))
        with con() as c:
            for ep, linhas, erro in res:
                if erro:
                    falhou.append({"marca": ep["marca"], "erro": erro})
                    continue  # mantém o que havia desse banco por até 7 dias
                ok += bool(linhas)
                c.execute("DELETE FROM papeis WHERE endpoint=?", (ep["url"],))
                c.executemany("INSERT INTO papeis VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [(ep["url"], ep["marca"], *x, time.time()) for x in set(linhas)])
            c.execute("DELETE FROM papeis WHERE coletado<?", (time.time() - 7 * 86400,))
            if ok:
                _grava_meta(c, "mercado:v3", {"bancos": ok, "consultados": len(eps), "falhou": falhou})
        if not ok:
            raise ValueError(f"nenhum dos {len(eps)} bancos respondeu com taxas")

    def roda():
        try:
            _se_velho("mercado:v3", 24, busca, forcar)
        finally:
            _mercado_baixando.clear()
    if OFFLINE or (not forcar and time.time() - _meta("mercado:v3")[0] < 24 * 3600):
        return
    _mercado_baixando.set()
    t = threading.Thread(target=roda, daemon=True)
    t.start()
    t.join(espera)


def mercado(espera=0.0):
    """Papéis agrupados: mesmo vendedor, emissor, tipo, indexador, prazo e resgate viram uma linha.

    A XP, por exemplo, publica milhares de linhas, uma por título. A taxa do grupo é a mediana; mínima e máxima mostram a dispersão.
    """
    from statistics import median_low
    mercado_atualiza(espera=espera)
    with con() as c:
        r = c.execute("SELECT marca,tipo,indexador,emissor,cnpj,tipica,minima,maxima,prazo,carencia,resgate,valor_min FROM papeis").fetchall()
    quando, info = _meta("mercado:v3")
    if not info:  # atualização em andamento: mostra a coleta anterior
        quando, info = _meta("mercado:v2")
    info = info or {"bancos": len({x[0] for x in r}), "consultados": 0, "falhou": []}
    g = {}
    for marca, tipo, idx, emi, cnpj, t, mi, ma, prazo, car, res, vm in r:
        promo = idx == "CDI_PCT" and t >= TETO_CDI[tipo in ("LCI", "LCA")]  # promoção não se mistura com a taxa normal
        x = g.setdefault((marca, tipo, idx, cnpj, prazo, car, res, promo), {"emissor": emi, "t": [], "lo": [], "hi": [], "vm": []})
        x["t"].append(t)
        x["lo"].append(t if mi is None else mi)
        x["hi"].append(t if ma is None else ma)
        x["vm"].append(vm or 0)
    junta = {}
    for (marca, tipo, idx, cnpj, prazo, car, res, _), x in g.items():
        k = (tipo, idx, cnpj, prazo, car, res, round(median_low(x["t"]), 6), min(x["lo"]), max(x["hi"]), len(x["t"]))
        y = junta.setdefault(k, {"emissor": x["emissor"], "marcas": set(), "valor_min": min(x["vm"])})
        y["marcas"].add(marca)  # marcas do mesmo grupo repetem a mesma lista
    cols = ("tipo", "indexador", "cnpj", "prazo", "carencia", "resgate", "tipica", "minima", "maxima", "papeis")
    return {"linhas": [dict(zip(cols, k), emissor=v["emissor"], valor_min=v["valor_min"], marcas=sorted(v["marcas"], key=lambda m: (len(m), m))) for k, v in junta.items()],
            "quando": quando, "info": info, "baixando": _mercado_baixando.is_set()}


# ---------- base para cenários ----------
def acum12(serie):
    v = [x for _, x in serie[-12:]]
    if len(v) < 12:
        return None
    f = 1.0
    for x in v:
        f *= 1 + x / 100
    return f - 1


def curva_tesouro(selic, cdi):
    """Juros futuros embutidos nos preços do Tesouro: [(vencimento, CDI entre este vencimento e o anterior)] e a inflação de empate."""
    from .calendario import du
    with con() as c:
        d = c.execute("SELECT max(d) FROM tesouro").fetchone()[0]
        if not d or cdi is None:
            return None
        q = "SELECT venc,tc FROM tesouro WHERE d=? AND tipo=? AND tc>0 ORDER BY venc"
        pre, real = c.execute(q, (d, "Tesouro Prefixado")).fetchall(), c.execute(q, (d, "Tesouro IPCA+")).fetchall()
    hoje, nos, t0, f0 = date.fromisoformat(d), [], 0.0, 1.0
    for v, tc in pre:
        t = du(hoje, date.fromisoformat(v)) / 252
        if t < 0.25:
            continue
        f = (1 + tc / 100) ** t
        nos.append((v, (f / f0) ** (1 / (t - t0)) - 1))
        t0, f0 = t, f
    if not nos or not real:
        return None
    imp = []
    for v, tc in pre:
        w, tr = min(real, key=lambda x: abs((date.fromisoformat(x[0]) - date.fromisoformat(v)).days))
        if abs((date.fromisoformat(w) - date.fromisoformat(v)).days) <= 550:
            imp.append((1 + tc / 100) / (1 + tr / 100) - 1)
    return {"data": d, "nos": nos, "ipca": sum(imp) / len(imp)} if imp else None


def base_cenario():
    """Taxas de hoje. Campo a campo: cache/API e, na falta, a semente (marcada em 'da_semente')."""
    s, falta = SEMENTE, []
    dsel, sel = ultimo(sgs(432))
    dcdi, cdi = ultimo(sgs(12))
    _, tr = ultimo(sgs(226))
    f, det = focus() or {}, focus_detalhe() or {}
    tri = det.get("trimestre") or {}

    def ou(v, chave):
        if v is None:
            falta.append(chave)
            return s[chave]
        return v
    return {
        "hoje": date.today(),
        "selic": ou(sel / 100 if sel is not None else None, "selic"),
        "cdi": ou((1 + cdi / 100) ** 252 - 1 if cdi is not None else None, "cdi"),
        "tr_mes": ou(tr / 100 if tr is not None else None, "tr_mes"),
        "ipca12": ou(f["IPCA12"]["mediana"] / 100 if f.get("IPCA12") else None, "ipca12"),
        "focus_selic": ou({k: v[0] / 100 for k, v in f["Selic"]["anos"].items()} if f.get("Selic") else None, "focus_selic"),
        "focus_ipca": ou({k: v[0] / 100 for k, v in f["IPCA"]["anos"].items()} if f.get("IPCA") else None, "focus_ipca"),
        "copom": {r: v[0] / 100 for r, v in (det.get("mes") or {}).get("Selic", [])}, "tri_ipca": {r: v[0] / 100 for r, v in tri.get("IPCA", [])}, "curva": curva_tesouro(s["selic"] if sel is None else sel / 100, cdi and (1 + cdi / 100) ** 252 - 1),
        "da_semente": falta, "datas": {"selic": dsel, "cdi": dcdi, "focus": (f.get("Selic") or {}).get("data")},
    }
