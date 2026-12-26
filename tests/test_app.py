import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent.parent), str(Path(__file__).parent)]
import rede_falsa  # noqa: E402
from investlab import fontes, historico, servidor  # noqa: E402

HOJE = date.today()
HA5 = (HOJE - timedelta(1826)).isoformat()


class App(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.orig = fontes.baixar, fontes.BANCO, servidor.OFERTAS
        cls.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory()
        rede_falsa.instala(cls.t.name)
        fontes.tesouro_atualiza(espera=60)
        servidor.OFERTAS = Path(cls.t.name) / "ofertas.json"

    @classmethod
    def tearDownClass(cls):
        fontes.baixar, fontes.BANCO, servidor.OFERTAS = cls.orig
        cls.t.cleanup()

    def test_base_vem_da_api(self):
        b = fontes.base_cenario()
        self.assertEqual(b["da_semente"], [])
        self.assertAlmostEqual(b["cdi"], .1365, places=5)
        self.assertAlmostEqual(b["selic"], .1375)

    def test_comparar(self):
        r = servidor.comparar({"valor": 300000, "meses": 24, "ofertas": [
            {"id": "a", "nome": "CDB", "tipo": "CDB", "indexador": "CDI_PCT", "taxa": 1.1, "banco": "33333333"}, {"id": "b", "nome": "LCI curta", "tipo": "LCI", "indexador": "CDI_PCT", "taxa": .9, "vencimento": (HOJE + timedelta(60)).isoformat()}]})
        a, b = r["linhas"]
        self.assertEqual((a["id"], a["nivel"], b["elegivel"]), ("a", "grave", False))
        self.assertGreater(a["fora_fgc"], 50000)
        fontes.bancos_atualiza()

    def test_liquidacao_e_grave(self):
        b = servidor.bancos("LIQUIDAÇÃO")["bancos"][0]
        self.assertEqual(b["avaliacao"]["nivel"], "grave")

    def test_historico_cdi_confere(self):
        r = historico.compara(["cdi", "poupanca", "yf:PETR4.SA", "dolar", "td:Tesouro Prefixado:2029-01-01"], (HOJE - timedelta(700)).isoformat(), HOJE.isoformat())
        c = next(x for x in r["linhas"] if x["id"] == "cdi")
        f = 1.0
        for d, v in fontes.sgs(12):
            if r["inicio"] < d <= r["fim"]:
                f *= 1 + v / 100
        self.assertAlmostEqual(c["total"], f - 1, places=9)
        self.assertTrue(.06 < next(x for x in r["linhas"] if x["id"] == "poupanca")["aa"] < .09)

    def test_carteira_de_um_ativo_e_o_ativo(self):
        r = historico.carteira({"cdi": 100}, HA5, HOJE.isoformat())
        self.assertAlmostEqual(r["carteira"]["total"], r["componentes"][0]["total"], places=9)

    def test_carteira_sem_rebalancear_e_media(self):
        r = historico.carteira({"cdi": 50, "yf:BOVA11.SA": 50}, HA5, HOJE.isoformat(), "nunca")
        self.assertAlmostEqual(r["carteira"]["total"], sum(c["total"] for c in r["componentes"]) / 2, places=9)

    def test_simular_mede_vol(self):
        r = servidor.simular({"valor": 10000, "meses": 12, "ofertas": [{"id": "a", "nome": "CDB", "tipo": "CDB", "indexador": "CDI_PCT", "taxa": 1}], "rv": [{"nome": "B", "ativo": "yf:BOVA11.SA", "classe": "etf", "retorno": .15}]})
        self.assertTrue(.12 < r["produtos"][1]["vol"] < .3)
        self.assertTrue(r["medido"])

    def test_painel_e_catalogo(self):
        self.assertGreaterEqual(len(servidor.painel()["tiles"]), 14)
        self.assertEqual(servidor.painel()["falhas"], [])
        self.assertTrue(servidor.catalogo()["tesouro"])

    def test_rede_caida_usa_semente_e_avisa(self):
        b, x = fontes.BANCO, fontes.baixar
        try:
            fontes.BANCO, fontes.baixar = Path(self.t.name) / "vazio.db", lambda *a: (_ for _ in ()).throw(OSError("sem rede"))
            r = servidor.comparar({"valor": 1000, "meses": 12, "ofertas": [{"nome": "x", "tipo": "CDB", "indexador": "CDI_PCT", "taxa": 1}]})
            self.assertIn("cdi", r["da_semente"])
            self.assertTrue(servidor.painel()["falhas"])
        finally:
            fontes.BANCO, fontes.baixar = b, x
            fontes.falhas.clear()

    def test_mercado(self):
        fontes.mercado_atualiza(True, 30)
        r = servidor.mercado({"valor": 10000, "meses": 24})
        self.assertEqual((r["info"]["bancos"], r["info"]["consultados"], len(r["info"]["falhou"])), (2, 3, 1))
        tx = sorted((x["tipo"], round(x["tipica"], 4)) for x in r["linhas"])
        self.assertEqual(tx, [("CDB", .08), ("CDB", 1.0), ("CDB", 1.05), ("CDB", 1.18), ("CDB", 2.0), ("LCA", .12), ("LCI", .93)])  # PJ, exemplo, sem operação, erro de unidade e prazo errado ficam fora
        self.assertEqual({tuple(x["marcas"]) for x in r["linhas"]}, {("Corretora Y", "Banco Grande")})
        por = {round(x["tipica"], 4): x for x in r["linhas"]}
        self.assertTrue(por[2.0]["fora_do_comum"] and not por[1.05]["fora_do_comum"])
        self.assertEqual((por[1.18]["avaliacao"]["nivel"], por[1.05]["avaliacao"]["nivel"]), ("grave", "bom"))
        c = servidor.comparar({"valor": 10000, "meses": 24, "ofertas": [{"nome": "x", "tipo": "CDB", "indexador": "CDI_PCT", "taxa": 1.05}]})["linhas"][0]
        self.assertAlmostEqual(c["ganho"], por[1.05]["ganho"])
        self.assertEqual(servidor.mercado({"valor": 500, "meses": 24})["total"], 0)

    def test_mercado_agrupa(self):
        """Milhares de linhas do mesmo emissor viram uma, com mediana e faixa."""
        with fontes.con() as c:
            c.executemany("INSERT INTO papeis VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [("e", m, "CDB", "PRE", "Z", "22222222000199", t, t, t, "361_1080", None, "vencimento", 1000, 9e12) for m in ("M1", "M1 Empresas") for t in (.13, .14, .16)])
        try:
            z = [x for x in fontes.mercado()["linhas"] if x["emissor"] == "Z"]
            self.assertEqual([(x["tipica"], x["minima"], x["maxima"], x["papeis"], x["marcas"]) for x in z], [(.14, .13, .16, 3, ["M1", "M1 Empresas"])])
        finally:
            with fontes.con() as c:
                c.execute("DELETE FROM papeis WHERE endpoint='e'")

    def test_corretora_nao_e_emissor(self):
        from investlab.risco import avalia_banco
        a = avalia_banco({"nome": "X", "situacao": "A", "segmento": "Sociedade Corretora de TVM", "basileia": .3, "lucro": 1})
        self.assertEqual(a["nivel"], "sem_dado")

    def test_focus_detalhe(self):
        d = fontes.focus_detalhe()
        self.assertEqual([r for r, _ in d["trimestre"]["Selic"]], [f"{q}/{HOJE.year + 1}" for q in (1, 2, 3, 4)])
        self.assertEqual(d["trimestre"]["Selic"][3][1][0], 12.75)  # última reunião do ano
        self.assertTrue(all(int(r.split("/")[1]) >= HOJE.year for r, _ in d["trimestre"]["IPCA"]))

    def test_emissor_completo(self):
        fontes.mercado_atualiza(espera=30)
        r = servidor.banco_completo("11111111")
        self.assertEqual((r["banco"]["avaliacao"]["nivel"], bool(r["papeis"]), bool(r["historico"])), ("bom", True, True))
        with self.assertRaises(ValueError):
            servidor.banco_completo("99999999")

    def test_carteira_110_do_cdi(self):
        r = historico.carteira({"rf:CDB:CDI_PCT:1.1": 100}, HA5, HOJE.isoformat())
        f = 1.0
        for d, v in fontes.sgs(12):
            if r["inicio"] < d <= r["fim"]:
                f *= 1 + v * 1.1 / 100
        self.assertAlmostEqual(r["carteira"]["total"], f - 1, places=9)
        self.assertAlmostEqual(r["carteira"]["liquido"], (f - 1) * .85, places=9)

    def test_ir_da_carteira_com_e_sem_rebalanceamento(self):
        """Rebalancear só antecipa o IR sobre o mesmo ganho: a soma fica igual quando não há prejuízo."""
        a = historico.carteira({"cdi": 50, "rf:CDB:PRE:0.13": 50}, HA5, HOJE.isoformat(), "nunca")["carteira"]
        self.assertAlmostEqual(a["imposto"], a["total"] * .15, places=9)
        b = historico.carteira({"cdi": 50, "rf:CDB:PRE:0.13": 50}, HA5, HOJE.isoformat(), "anual")["carteira"]
        self.assertTrue(b["total"] * .15 <= b["imposto"] < b["total"] * .2)

    def test_tesouro_lista(self):
        r = servidor.tesouro.lista(10000)
        self.assertTrue(all(x["liquido_aa"] and .05 < x["liquido_aa"] < .13 for x in r["titulos"]))
        self.assertTrue(servidor.tesouro.historico("Tesouro Prefixado", "2029-01-01")["pontos"])

    def test_http(self):
        s = ThreadingHTTPServer(("127.0.0.1", 0), servidor.H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        u = f"http://127.0.0.1:{s.server_port}"
        ab = lambda *a, **k: urllib.request.urlopen(urllib.request.Request(*a, **k))

        def cod(*a, **k):
            try:
                return ab(*a, **k).status
            except urllib.error.HTTPError as e:
                e.close()
                return e.code
        try:
            js = {"Content-Type": "application/json"}
            self.assertEqual(cod(u + "/"), 200)
            self.assertEqual(cod(u + "/../investlab/regras.json"), 404)
            self.assertEqual(cod(u + "/", headers={"Host": "mau.exemplo"}), 403)
            self.assertEqual(cod(u + "/api/atualizar", data=b"{}", headers={"Content-Type": "text/plain"}), 403)
            self.assertEqual(cod(u + "/api/comparar", data=b'{"valor":"abc"}', headers=js), 400)
            self.assertEqual(cod(u + "/api/ofertas", data=json.dumps({"ofertas": [{"nome": "É"}]}).encode(), headers=js), 200)
            self.assertEqual(servidor.ler_ofertas(), [{"nome": "É"}])
        finally:
            s.shutdown()
            s.server_close()
            servidor.OFERTAS.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
