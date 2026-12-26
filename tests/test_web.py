"""A versão da internet: não leva dados pessoais e responde igual à do computador."""
import gzip
import io
import json
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from datetime import date, timedelta
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent.parent), str(Path(__file__).parent)]
import publicar  # noqa: E402
import rede_falsa  # noqa: E402
from investlab import fontes, servidor  # noqa: E402


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.orig = fontes.baixar, fontes.BANCO, servidor.OFERTAS, servidor.POSICOES
        cls.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        t = Path(cls.t.name)
        rede_falsa.instala(cls.t.name)
        servidor.OFERTAS, servidor.POSICOES = t / "ofertas.json", t / "posicoes.json"
        servidor.atualizar()
        fontes.yahoo("SEGREDO3.SA")  # ação que só o dono pesquisou
        servidor.salvar_ofertas({"ofertas": [{"nome": "OFERTA-SECRETA"}]})
        servidor.salvar_posicoes({"posicoes": [{"id": "1", "nome": "POSICAO-SECRETA", "tipo": "POUPANCA", "data": "2026-01-02", "valor": 1}]})
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as x:
            x.writestr("os.py", "1")
        cls.falso = {n: z.getvalue() if n.endswith("zip") else b"{}" if n.endswith("json") else b"x" for n in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")}
        publicar.monta(t / "pub", cls.falso)
        publicar.monta(t / "part", cls.falso, True, True)

    @classmethod
    def tearDownClass(cls):
        fontes.baixar, fontes.BANCO, servidor.OFERTAS, servidor.POSICOES = cls.orig
        fontes.OFFLINE = False
        cls.t.cleanup()

    def test_nada_pessoal(self):
        for p in Path(self.t.name).glob("p*/*"):
            b = p.read_bytes()
            b = gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b
            for s in (b"SECRETA", b"SEGREDO3", str(Path.home()).encode()):
                self.assertNotIn(s, b, p.name)

    def test_publica_sem_yahoo_e_particular_com(self):
        pub = Path(self.t.name) / "pub.db"
        pub.write_bytes(gzip.decompress(next((Path(self.t.name) / "pub").glob("dados-*.bin")).read_bytes()))
        c = sqlite3.connect(pub)
        self.assertEqual(c.execute("SELECT count(*) FROM serie WHERE id LIKE 'yf:%'").fetchone()[0], 0)
        c.close()
        part = json.loads(next((Path(self.t.name) / "part").glob("dados-*.json")).read_text(encoding="utf-8"))
        self.assertTrue(any(g[0][0].startswith("yf:") for g in part["serie"]["grupos"]))

    def test_texto_remonta_o_mesmo_banco(self):
        from investlab import web
        ant = fontes.BANCO
        try:
            b = publicar.dados(True)
            (Path(self.t.name) / "o.db").write_bytes(b)
            fontes.BANCO = Path(self.t.name) / "volta" / "cache.db"
            fontes.BANCO.parent.mkdir()
            (fontes.BANCO.parent / "dados.json").write_bytes(publicar.em_texto(b))
            web.prepara()
            o = sqlite3.connect(Path(self.t.name) / "o.db")
            with fontes.con() as c:
                for t in ("serie", "meta", "tesouro", "bancos", "banco_hist", "papeis"):
                    q = f"SELECT * FROM {t}"
                    self.assertEqual(sorted(map(repr, c.execute(q))), sorted(map(repr, o.execute(q))), t)
            o.close()
        finally:
            fontes.BANCO, fontes.OFFLINE = ant, False

    def test_enderecos_relativos(self):
        h = (Path(self.t.name) / "pub" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('src="/', h)
        self.assertNotIn('href="/', h)
        self.assertLess(h.index("ponte.js"), h.index("app.js"))

    def test_mesma_resposta_sem_rede(self):
        p = {"valor": 10000, "meses": 24, "ofertas": [{"id": "a", "nome": "a", "tipo": "CDB", "indexador": "CDI_PCT", "taxa": 1.1}]}
        antes = servidor.comparar(p)["linhas"][0]["liquido"]
        from investlab import web
        ant = fontes.baixar
        fontes.baixar = lambda *a: self.fail("tentou usar a rede")
        try:
            cod, j = web.atende("/api/comparar", json.dumps(p))
            self.assertEqual((cod, json.loads(j)["linhas"][0]["liquido"]), (200, antes))
            for r in ("/api/painel", "/api/catalogo", "/api/bancos?q=exemplo", "/api/banco?cod=11111111"):
                self.assertEqual(web.atende(r, None)[0], 200, r)
            for r, c in (("/api/mercado", {"valor": 1e4, "meses": 12}), ("/api/tesouro", {}), ("/api/meus", {"posicoes": []}), ("/api/simular", p)):
                self.assertEqual(web.atende(r, json.dumps(c))[0], 200, r)
            for r in web.PROIBIDO:
                self.assertEqual(web.atende(r, "{}")[0], 404)
        finally:
            fontes.baixar, fontes.OFFLINE = ant, False

    def test_dado_velho_nao_publica(self):
        with fontes.con() as c:
            guarda = c.execute("SELECT * FROM serie WHERE id='sgs:12'").fetchall()
            c.execute("DELETE FROM serie WHERE id='sgs:12' AND d>?", ((date.today() - timedelta(40)).isoformat(),))
        try:
            with self.assertRaises(SystemExit):
                publicar.dados(False)
        finally:
            with fontes.con() as c:
                c.executemany("INSERT OR REPLACE INTO serie VALUES(?,?,?)", guarda)


if __name__ == "__main__":
    unittest.main()
