"""Monta a versão para a internet em site/: páginas, motor e um arquivo de dados. Não leva nada do que você cadastrou.

  python publicar.py                    usa os dados que já estão em dados/cache.db
  python publicar.py --baixar           atualiza as fontes antes (é o que o GitHub faz todo dia)
  python publicar.py --com-bolsa        inclui as séries do Yahoo. Só para uso particular: ele não autoriza redistribuir
  python publicar.py --pyodide PASTA    usa uma cópia local do Pyodide em vez de baixar do npm
"""
import argparse
import gzip
import hashlib
import io
import json
import shutil
import sqlite3
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

from investlab import fontes, historico

RAIZ = Path(__file__).resolve().parent
PYODIDE = ("https://registry.npmjs.org/pyodide/-/pyodide-314.0.3.tgz", "d7f7d24f8db486c7eda7280f3b0f7517524c8e43e8b086c6ee6ae8016658b484")
DISPENSA = ("pydoc_data/", "_pyrepl/", "multiprocessing/", "xmlrpc/", "wsgiref/", "turtle", "unittest/", "pdb.py", "pydoc.py", "tarfile.py", "imaplib.py", "mailbox.py", "smtplib.py", "ftplib.py", "doctest.py", "optparse.py", "xml/")  # módulos que o lab não usa
CSP = "default-src 'self'; script-src 'self' 'wasm-unsafe-eval' blob:; connect-src 'self' blob:; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"


def pega_pyodide(pasta):
    if pasta:
        return {n: (Path(pasta) / n).read_bytes() for n in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")}
    b = urllib.request.urlopen(PYODIDE[0], timeout=120).read()
    if hashlib.sha256(b).hexdigest() != PYODIDE[1]:
        raise SystemExit("O Pyodide baixado não é o esperado. Nada foi publicado.")
    with tarfile.open(fileobj=io.BytesIO(b)) as t:
        return {n: t.extractfile("package/" + n).read() for n in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")}


def dados(com_bolsa):
    """Cópia enxuta do cache. Séries de ações que você pesquisou ficam de fora: só entra o catálogo."""
    pub = {i for i, *_ in historico.CATALOGO if i.startswith("yf:")} | {"yf:^TNX", "yf:BZ=F"} if com_bolsa else set()
    with tempfile.TemporaryDirectory() as t:
        alvo = Path(t) / "x.db"
        with fontes.con() as a:
            b = sqlite3.connect(alvo)
            a.backup(b)
        cdi, sel, td = (b.execute(q).fetchone()[0] for q in ("SELECT max(d) FROM serie WHERE id='sgs:12'", "SELECT count(*) FROM serie WHERE id='sgs:432'", "SELECT max(d) FROM tesouro"))
        if not cdi or not sel or not td or max((date.today() - date.fromisoformat(d)).days for d in (cdi, td)) > 12:
            b.close()  # no Windows, banco aberto impede apagar a pasta temporária
            raise SystemExit(f"Dados velhos ou incompletos (CDI {cdi}, Tesouro {td}). Nada foi publicado; a versão anterior continua no ar.")
        for tab, col in (("serie", "id"), ("meta", "chave")):
            for (k,) in b.execute(f"SELECT DISTINCT {col} FROM {tab} WHERE {col} LIKE 'yf:%'").fetchall():
                if k not in pub:
                    b.execute(f"DELETE FROM {tab} WHERE {col}=?", (k,))
        b.execute("DELETE FROM tesouro WHERE (tipo,venc) NOT IN (SELECT tipo,venc FROM tesouro WHERE d=?)", (td,))
        b.execute("DELETE FROM bancos WHERE situacao='I'")
        quando = min(q for (q,) in b.execute("SELECT quando FROM meta WHERE chave IN ('sgs:12','tesouro')"))
        b.execute("INSERT OR REPLACE INTO meta VALUES('web',?,?)", (time.time(), json.dumps({"quando": quando, "cdi": cdi, "tesouro": td})))
        b.commit()
        b.execute("VACUUM")
        b.close()
        return alvo.read_bytes()


def em_texto(b):
    from investlab import web
    fontes.OFFLINE = False  # importar web desliga a rede
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "y.db").write_bytes(b)
        c = sqlite3.connect(Path(t) / "y.db")
        try:
            return web.exporta(c).encode()
        finally:
            c.close()


def monta(saida, py, com_bolsa=False, artefato=False):
    saida = Path(saida)
    shutil.rmtree(saida, ignore_errors=True)
    saida.mkdir(parents=True)
    motor = {f"investlab/{p.name}": p.read_text(encoding="utf-8") for p in sorted((RAIZ / "investlab").glob("*")) if p.suffix in (".py", ".json")}
    arq = {}

    def poe(chave, nome, ext, b):
        n = f"{nome}-{hashlib.sha256(b).hexdigest()[:12]}.{ext}"
        (saida / n).write_bytes(b)
        arq[chave] = {"nome": n, "bytes": len(b)}
    z = lambda b: gzip.compress(b, 9, mtime=0)
    poe("wasm", "nucleo", "wasm", py["pyodide.asm.wasm"])
    m = json.dumps(motor, ensure_ascii=False).encode()
    if artefato:  # só texto: é o que a página do Claude entrega
        with zipfile.ZipFile(io.BytesIO(py["python_stdlib.zip"])) as x:
            poe("std", "biblioteca", "json", json.dumps({n: x.read(n).decode("utf-8") for n in x.namelist() if n.endswith(".py") and not n.startswith(DISPENSA)}, ensure_ascii=False).encode())
        poe("motor", "motor", "json", m)
        poe("dados", "dados", "json", em_texto(dados(com_bolsa)))
    else:
        poe("std", "biblioteca", "bin", py["python_stdlib.zip"])
        poe("motor", "motor", "bin", z(m))
        poe("dados", "dados", "bin", z(dados(com_bolsa)))
    trava = json.loads(py["pyodide-lock.json"])
    trava["packages"] = {}  # só a biblioteca padrão: o lab não usa pacotes
    arq["trava"] = {"bytes": 0}
    cfg = json.dumps(arq, ensure_ascii=False).replace('"trava": {"bytes": 0}', '"trava": ' + json.dumps(json.dumps(trava)))
    (saida / "config.js").write_text(f"export const ARQ = {cfg};\nObject.defineProperty(ARQ, 'trava', {{ enumerable: false }});\n", encoding="utf-8")
    for n in ("pyodide.mjs", "pyodide.asm.mjs"):
        (saida / n).write_bytes(py[n])
    for n in ("app.js", "graficos.js", "estilo.css", "ponte.js", "obreiro.js") + (() if artefato else ("sw.js",)):
        shutil.copy(RAIZ / "web" / n, saida / n)
    h = (RAIZ / "web" / "index.html").read_text(encoding="utf-8")
    h = h.replace('href="/', 'href="').replace('src="/', 'src="').replace('<script src="app.js">', '<script src="ponte.js"></script>\n<script src="app.js">')
    desc = "Compara CDB, LCI, LCA, Tesouro Direto e bolsa já sem imposto, simula cenários e acompanha vencimentos. Calculadoras, taxas de bancos e indicadores do Brasil. O que você cadastra fica no seu navegador."
    extra = f'<meta name="claude:search" content="{desc}">' if artefato else f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n<meta name="description" content="{desc}">\n<link rel="manifest" href="app.webmanifest">'
    h = h.replace("</title>", "</title>\n" + extra)
    if not artefato:
        h = h.replace('<script src="ponte.js">', '<script src="usa-sw.js"></script>\n<script src="ponte.js">')
        (saida / "usa-sw.js").write_text("window.USA_SW = true;\n")
        (saida / ".nojekyll").write_text("")
        (saida / "icone.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'><rect width='16' height='16' fill='#0b5d4b'/><path d='M3 12h3V7H3zm4 0h3V4H7zm4 0h2V9h-2z' fill='white'/></svg>")
        (saida / "app.webmanifest").write_text(json.dumps({"name": "invest-lab", "short_name": "invest-lab", "lang": "pt-BR", "start_url": "./", "display": "standalone", "background_color": "#e8efec", "theme_color": "#0b5d4b", "icons": [{"src": "icone.svg", "sizes": "any", "type": "image/svg+xml"}]}, ensure_ascii=False), encoding="utf-8")
    (saida / "index.html").write_text(h, encoding="utf-8")
    return sum(a["bytes"] for a in arq.values())


def baixa_tudo():
    from investlab import servidor
    r = servidor.atualizar()
    b = fontes.banco_hist(next(iter(fontes.bancos_busca("BANCO")), None))
    print("Histórico de bancos:", len(b), "trimestres. Falhas:", [f"{x['fonte']}: {x['erro']}" for x in r["falhas"]] or "nenhuma")
    i = fontes._meta("mercado:v3")[1] or {}
    print(f"Bancos no Open Finance: {i.get('bancos', 0)} de {i.get('consultados', 0)} com taxas. Não responderam: {len(i.get('falhou') or [])}")
    for f in i.get("falhou") or []:
        print("  -", f["marca"], "|", f["erro"])


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--baixar", action="store_true")
    a.add_argument("--com-bolsa", action="store_true")
    a.add_argument("--artefato", action="store_true", help="monta para uma página do Claude")
    a.add_argument("--pyodide")
    a.add_argument("--saida", default=str(RAIZ / "site"))
    o = a.parse_args()
    if o.baixar:
        baixa_tudo()
    n = monta(o.saida, pega_pyodide(o.pyodide), o.com_bolsa, o.artefato)
    print(f"Pronto em {o.saida}: {n / 1e6:.1f} MB")
