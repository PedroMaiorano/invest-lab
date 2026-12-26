import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent.parent), str(Path(__file__).parent)]
import rede_falsa  # noqa: E402
from investlab import fontes, historico, posicoes, servidor  # noqa: E402
from investlab.calendario import dias_uteis  # noqa: E402
from investlab.cenario import Cenario  # noqa: E402

HOJE = date.today()
iso = lambda n: (HOJE + timedelta(n)).isoformat()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.orig = fontes.baixar, fontes.BANCO, servidor.POSICOES
        cls.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        rede_falsa.instala(cls.t.name)
        fontes.tesouro_atualiza(espera=60)
        fontes.bancos_atualiza()
        servidor.POSICOES = Path(cls.t.name) / "posicoes.json"

    @classmethod
    def tearDownClass(cls):
        fontes.baixar, fontes.BANCO, servidor.POSICOES = cls.orig
        cls.t.cleanup()



class Posicoes(Base):
    def meus(self, *ps, **k):
        return servidor.meus(dict(posicoes=[dict({"id": str(i), "nome": f"p{i}"}, **p) for i, p in enumerate(ps)], **k))

    def test_cdb_bate_com_a_serie_oficial(self):
        r = self.meus({"tipo": "CDB", "indexador": "CDI_PCT", "taxa": 1.1, "data": iso(-400), "valor": 10000})
        s, v = dict(fontes.sgs(12)), 10000.0
        for d in dias_uteis(HOJE - timedelta(400), HOJE):
            v *= 1 + s[d.isoformat()] / 100 * 1.1
        x = r["linhas"][0]
        self.assertAlmostEqual(x["bruto"], v, places=4)
        self.assertAlmostEqual(x["liquido"], v - (v - 10000) * .175, places=4)  # 361 a 720 dias
        self.assertAlmostEqual(x["pct_cdi"], 1.1, delta=.02)

    def test_prefixado_e_iof(self):
        x = self.meus({"tipo": "CDB", "indexador": "PRE", "taxa": .13, "data": iso(-10), "valor": 10000})["linhas"][0]
        n = len(dias_uteis(HOJE - timedelta(10), HOJE))
        b = 10000 * 1.13 ** (n / 252)
        self.assertAlmostEqual(x["bruto"], b, places=6)
        self.assertAlmostEqual(x["iof"], (b - 10000) * .66, places=6)

    def test_lci_antiga_e_isenta(self):
        x = self.meus({"tipo": "LCI", "indexador": "CDI_PCT", "taxa": .9, "data": "2025-06-02", "valor": 10000})["linhas"][0]
        self.assertEqual((x["ir"], x["iof"]), (0, 0))

    def test_tesouro_usa_preco_de_compra_e_de_venda(self):
        h = fontes.tesouro_hist("Tesouro Prefixado", "2029-01-01")
        d, pc = h[100][0], h[100][1]
        x = self.meus({"tipo": "TESOURO", "titulo": "Tesouro Prefixado", "vencimento": "2029-01-01", "data": d, "valor": 5000})["linhas"][0]
        self.assertAlmostEqual(x["bruto"], 5000 / pc * h[-1][2], places=6)
        self.assertAlmostEqual(x["no_fim"]["bruto"], 5000 / pc * 1000, delta=5000 / pc * 3)  # vence a R$ 1.000 por título

    def test_fgc_soma_por_conglomerado_e_ve_o_pico(self):
        cdb = {"tipo": "CDB", "indexador": "CDI_PCT", "taxa": 1.0, "data": iso(-30), "vencimento": iso(900), "banco": "11111111"}
        r = self.meus(dict(cdb, valor=150000), dict(cdb, tipo="LCI", valor=80000), dict(cdb, tipo="CRI", valor=90000), dict(cdb, banco=None, valor=1000))
        g = r["fgc"][0]
        self.assertEqual((len(r["fgc"]), g["papeis"], g["fora"]), (1, 2, 0))
        self.assertGreater(g["fora_pico"], 10000)
        self.assertGreater(r["fgc_total"]["sem_banco"], 1000)

    def test_vencido_para_de_render(self):
        x = self.meus({"tipo": "CDB", "indexador": "PRE", "taxa": .12, "data": iso(-800), "vencimento": iso(-400), "valor": 1000})["linhas"][0]
        self.assertTrue(x["vencido"])
        self.assertAlmostEqual(x["bruto"], 1000 * 1.12 ** (len(dias_uteis(HOJE - timedelta(800), HOJE - timedelta(400))) / 252), places=6)

    def test_reserva_so_conta_o_que_nao_balanca(self):
        r = self.meus({"tipo": "CDB", "indexador": "CDI_PCT", "taxa": 1, "data": iso(-60), "valor": 6000, "liquidez_diaria": True}, {"tipo": "CDB", "indexador": "CDI_PCT", "taxa": 1, "data": iso(-60), "valor": 6000},
                      {"tipo": "TESOURO", "titulo": "Tesouro Prefixado", "vencimento": "2029-01-01", "data": iso(-60), "valor": 6000}, custo_mes=3000)
        self.assertTrue(6000 < r["reserva"]["valor"] < 6300)
        self.assertAlmostEqual(r["reserva"]["meses"], r["reserva"]["valor"] / 3000)

    def test_bolsa_com_isencao_e_dolar(self):
        r = self.meus({"tipo": "BOLSA", "codigo": "PETR4.SA", "classe": "acao", "quantidade": 10, "data": iso(-60), "valor": 100})["linhas"][0]
        self.assertEqual(r["ir"], 0)

    def test_erro_em_um_nao_derruba_os_outros(self):
        r = self.meus({"tipo": "BOLSA", "codigo": "NAOEXISTE.SA", "classe": "acao", "quantidade": 1, "data": iso(-60), "valor": 100}, {"tipo": "POUPANCA", "data": iso(-100), "valor": 500})
        self.assertEqual((len(r["linhas"]), len(r["erros"])), (1, 1))

    def test_trocar_pelo_mesmo_so_perde_imposto(self):
        p = {"id": "a", "nome": "a", "tipo": "CDB", "indexador": "CDI_PCT", "taxa": 1.1, "data": iso(-100), "valor": 10000, "liquidez_diaria": True}
        t = lambda taxa, **k: servidor.trocar(dict(posicao=p, nova={"tipo": "CDB", "indexador": "CDI_PCT", "taxa": taxa}, meses=24, **k))
        r = t(1.1)
        self.assertLess(r["diferenca"], 0)
        self.assertGreater(r["empate_cdi"], 1.1)
        self.assertLess(abs(t(r["empate_cdi"])["diferenca"]), .05)
        self.assertLess(t(1.1, oferta_hoje=9900)["troca"], r["troca"])

    def test_tir(self):
        self.assertAlmostEqual(posicoes.tir([(HOJE - timedelta(730), 1000), (HOJE - timedelta(365), 1000)], 1000 * 1.21 + 1100, HOJE), .1, places=6)
        self.assertIsNone(posicoes.tir([(HOJE - timedelta(5), 1000)], 1001, HOJE))

    def test_salva_e_le_e_recusa_invalido(self):
        ok = {"id": "1", "nome": "x", "tipo": "CDB", "indexador": "PRE", "taxa": .1, "data": iso(-5), "valor": 10}
        servidor.salvar_posicoes({"posicoes": [ok]})
        self.assertEqual(servidor.ler_posicoes(), [ok])
        for ruim in ({"data": None}, {"valor": -1}, {"tipo": "XX"}, {"vencimento": iso(-9)}):
            with self.assertRaises(ValueError):
                servidor.salvar_posicoes({"posicoes": [dict(ok, **ruim)]})
        self.assertEqual(servidor.ler_posicoes(), [ok])


class Correcoes(Base):
    """As quatro correções de 26/12/2026."""

    def test_saque(self):
        s = lambda dias, prazo, res, car=None: servidor.saque({"prazo": prazo, "resgate": res, "carencia": car}, dias)
        self.assertEqual(s(1096, "1081+", "vencimento"), "confirmar")  # pode ser de 5 anos
        self.assertIsNone(s(1826, "361_1080", "vencimento"))
        self.assertEqual(s(1096, "1081+", "diaria"), "sim")
        self.assertIsNone(s(181, "1081+", "carencia", "361_1080"))  # ainda preso
        self.assertEqual(s(1096, "1081+", "carencia", "1_360"), "sim")
        self.assertEqual(s(365, "1081+", "carencia"), "confirmar")  # carência desconhecida

    def test_mercado_usa_o_filtro_e_esconde_liquidacao(self):
        fontes.mercado_atualiza(espera=30)
        with fontes.con() as c:
            c.execute("INSERT INTO papeis VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", ("x", "M", "CDB", "CDI_PCT", "LIQ", "44444444000191", 1.1, 1.1, 1.1, "1081+", None, "diaria", 1, 9e12))
        r = servidor.mercado({"valor": 10000, "meses": 24})
        self.assertEqual(r["liquidados"], 1)
        self.assertTrue(all(x["saque"] in ("sim", "confirmar") and x["emissor"] != "LIQ" for x in r["linhas"]))
        with fontes.con() as c:
            c.execute("DELETE FROM papeis WHERE endpoint='x'")

    def test_selic_muda_na_reuniao(self):
        b = {"hoje": date(2026, 12, 26), "selic": .1375, "cdi": .1365, "tr_mes": .001, "ipca12": .05, "focus_selic": {"2027": .1275, "2029": .105}, "focus_ipca": {"2027": .05}, "copom": {"R4/2027": .1375, "R5/2027": .135, "R8/2027": .1275}, "tri_ipca": {"1/2027": .021753}}
        c = Cenario(b)
        self.assertEqual([round(c.selic(d), 6) for d in (date(2027, 6, 30), date(2027, 8, 4), date(2027, 8, 5), date(2027, 12, 31))], [.1375, .1375, .135, .1275])
        self.assertAlmostEqual(c.selic(date(2029, 12, 31)), .105)
        f = 1.0
        for d in dias_uteis(date(2027, 1, 1), date(2027, 4, 1)):
            f *= (1 + c.ipca(d)) ** (1 / 252)
        self.assertAlmostEqual(f - 1, .021753, places=9)

    def test_curva_devolve_o_preco_do_prefixado(self):
        """Render o CDI implícito até o vencimento tem de dar o mesmo que o prefixado."""
        b = fontes.base_cenario()
        c = Cenario(b, "curva")
        d0 = date.fromisoformat(b["curva"]["data"])
        with fontes.con() as k:
            for v, tc in k.execute("SELECT venc,tc FROM tesouro WHERE d=? AND tipo='Tesouro Prefixado'", (b["curva"]["data"],)).fetchall():
                f, ds = 1.0, dias_uteis(d0, date.fromisoformat(v))
                for d in ds:
                    f *= (1 + c.cdi(d)) ** (1 / 252)
                self.assertAlmostEqual(f, (1 + tc / 100) ** (len(ds) / 252), places=9)

    def test_blocos_preservam_media_e_oscilacao(self):
        z = historico.meses_padronizados(["yf:BOVA11.SA", "yf:IVVB11.SA"])
        a, b = z["yf:BOVA11.SA"], z["yf:IVVB11.SA"]
        self.assertEqual(len(a), len(b))
        self.assertAlmostEqual(sum(a) / len(a), 0, places=9)
        r = servidor.simular({"valor": 1e6, "meses": 12, "ofertas": [], "rv": [{"nome": "B", "ativo": "yf:BOVA11.SA", "classe": "etf", "retorno": .1, "vol": .2}]})["produtos"][0]
        self.assertTrue(r["historico"])
        self.assertAlmostEqual(r["media"], 1e6 * 1.1, delta=3e4)  # IR sobre os ganhos puxa a média um pouco para baixo

    def test_janelas(self):
        r = historico.janelas("yf:BOVA11.SA", 12)
        self.assertGreater(r["n"], 24)
        self.assertTrue(0 <= r["bate_cdi"] <= 1 and r["pior"] <= r["tipico"] <= r["melhor"])
        self.assertEqual(historico.janelas("cdi", 12)["bate_cdi"], 0)

    def test_migra_tabela_antiga(self):
        import sqlite3
        ant, fontes.BANCO = fontes.BANCO, Path(self.t.name) / "velho.db"
        try:
            c = sqlite3.connect(fontes.BANCO)
            c.execute("CREATE TABLE mercado(endpoint,marca,tipo,indexador,emissor,cnpj,tipica,minima,maxima,prazo,resgate,valor_min,coletado)")
            c.execute("INSERT INTO mercado VALUES('e','m','CDB','PRE','b','1',.1,.1,.1,'1_360','diaria',1,1)")
            c.commit(), c.close()
            with fontes.con() as c:
                self.assertEqual(c.execute("SELECT carencia,resgate FROM papeis").fetchall(), [(None, "diaria")])
        finally:
            fontes.BANCO = ant


if __name__ == "__main__":
    unittest.main()
