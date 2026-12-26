import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from investlab.calculadoras import equivalencia, juntar, marcacao, meta, renda  # noqa: E402
from investlab.calendario import dias_uteis, du, eh_util, soma_meses  # noqa: E402
from investlab.cenario import Cenario  # noqa: E402
from investlab.motor import Grade, cdb_equivalente, projeta, valida  # noqa: E402
from investlab.regras import aliquota_incentivada, aliquota_iof, aliquota_regressiva, impostos  # noqa: E402
from investlab.simulacao import simula  # noqa: E402

BASE = {"hoje": date(2026, 12, 28), "selic": .1375, "cdi": .1365, "tr_mes": .001686, "ipca12": .055,
        "focus_selic": {"2027": .1275, "2028": .11}, "focus_ipca": {"2027": .05, "2028": .04}}


def grade(d0=date(2026, 12, 28), d1=date(2028, 12, 28), modo="constante", **k):
    return Grade(Cenario(BASE, modo, **k), d0, d1)


def of(tipo="CDB", idx="CDI_PCT", taxa=1.0, **k):
    return dict(tipo=tipo, indexador=idx, taxa=taxa, nome="x", **k)


class Calendario(unittest.TestCase):
    def test_pus_reais_do_tesouro(self):
        """Preços oficiais de 23/12/2026. Compra liquida em D+2, venda em D+0. Confere calendário e desconto ao centavo."""
        d = date(2026, 12, 23)
        d2 = dias_uteis(d, date(2027, 1, 10))[2]
        for venc, tc, tv, pc, pv in ((date(2027, 1, 1), .1348, .1360, 997.99, 996.96), (date(2028, 1, 1), .1354, .1366, 879.41, 877.58), (date(2029, 1, 1), .1347, .1359, 777.06, 774.64),
                                     (date(2031, 1, 1), .1369, .1381, 599.78, 596.65), (date(2032, 1, 1), .1379, .1391, 525.25, 521.96)):
            self.assertAlmostEqual(1000 / (1 + tc) ** (du(d2, venc) / 252), pc, delta=.011)
            self.assertAlmostEqual(1000 / (1 + tv) ** (du(d, venc) / 252), pv, delta=.011)

    def test_feriados(self):
        for d in (date(2026, 2, 16), date(2026, 2, 17), date(2026, 4, 3), date(2026, 6, 4), date(2026, 11, 20), date(2027, 1, 1)):
            self.assertFalse(eh_util(d), d)
        self.assertTrue(eh_util(date(2023, 11, 20)))

    def test_du_igual_lista(self):
        for a, b in ((date(2026, 1, 1), date(2031, 7, 9)), (date(2026, 3, 3), date(2026, 3, 3)), (date(2026, 5, 2), date(2026, 5, 30))):
            self.assertEqual(du(a, b), len(dias_uteis(a, b)))


class Impostos(unittest.TestCase):
    def test_faixas(self):
        self.assertEqual([aliquota_regressiva(d) for d in (180, 181, 360, 361, 720, 721)], [.225, .2, .2, .175, .175, .15])

    def test_iof(self):
        self.assertEqual([aliquota_iof(d) for d in (1, 15, 29, 30)], [.96, .5, .03, 0])

    def test_lei_15588(self):
        self.assertEqual(aliquota_incentivada(date(2026, 12, 31)), 0)
        self.assertEqual(aliquota_incentivada(date(2027, 1, 1)), .05)

    def test_iof_antes_do_ir(self):
        iof, ir, _ = impostos(1000, 1010, "regressivo", 10, date(2026, 1, 1))
        self.assertAlmostEqual(iof, 6.6)
        self.assertAlmostEqual(ir, 3.4 * .225)

    def test_sem_imposto_em_prejuizo(self):
        self.assertEqual(impostos(1000, 900, "regressivo", 10, date(2026, 1, 1))[:2], (0, 0))


class Motor(unittest.TestCase):
    def test_cdb_100_conta_na_mao(self):
        g = grade()
        r = projeta(of(), 10000, g)
        bruto = 10000 * 1.1365 ** (len(g.dias) / 252)
        self.assertAlmostEqual(r["bruto"], bruto, places=4)
        self.assertAlmostEqual(r["liquido"], bruto - (bruto - 10000) * .15, places=4)

    def test_lci_emitida_antes_e_depois(self):
        g = grade()
        a, b = projeta(of("LCI", taxa=.9), 1000, g), projeta(of("LCI", taxa=.9), 1000, grade(date(2027, 1, 4), date(2029, 1, 4)))
        self.assertEqual((a["ir"], b["aliquota"]), (0, .05))
        # emitida em 2026 mas paga em 2027: tributa
        c = projeta(of("LCI", taxa=.9, emissao=date(2026, 12, 20), integralizacao=date(2027, 1, 4)), 1000, g)
        self.assertEqual(c["aliquota"], .05)

    def test_lci_antiga_no_secundario_segue_isenta(self):
        self.assertEqual(projeta(of("LCA", taxa=.9, emissao=date(2026, 6, 1)), 1000, grade(date(2027, 3, 1), date(2028, 3, 1)))["ir"], 0)

    def test_equivalente_fecha(self):
        g = grade()
        r = projeta(of("LCI", taxa=.85), 1000, g)
        self.assertAlmostEqual(projeta(of(taxa=cdb_equivalente(r["ganho"], 1000, g)), 1000, g)["ganho"], r["ganho"], places=4)

    def test_so_rende_em_dia_util(self):
        """De sexta a segunda há um dia útil; Natal e Ano-Novo não rendem."""
        for a, b, n in ((date(2027, 1, 8), date(2027, 1, 11), 1), (date(2026, 12, 24), date(2026, 12, 28), 1), (date(2026, 12, 31), date(2027, 1, 4), 1), (date(2027, 1, 9), date(2027, 1, 12), 1)):
            self.assertAlmostEqual(projeta(of(), 1000, grade(a, b))["bruto"], 1000 * 1.1365 ** (n / 252), places=6)

    def test_poupanca(self):
        r = projeta(of("POUPANCA", "POUPANCA", 0), 1000, grade())
        self.assertAlmostEqual(r["liquido"], 1000 * (1.001686 * 1.005) ** 24, places=6)

    def test_poupanca_selic_baixa(self):
        r = projeta(of("POUPANCA", "POUPANCA", 0), 1000, grade(choque=-.0675))  # Selic 7%
        self.assertAlmostEqual(r["liquido"], 1000 * (1 + .7 * .07) ** 2, places=4)

    def test_tesouro_pre_no_vencimento_e_antes(self):
        v = date(2030, 12, 30)
        a = projeta(of("TESOURO", "PRE", .13, vencimento=v), 1000, grade(d1=v))
        self.assertAlmostEqual(a["bruto"], 1000 * 1.13 ** (du(date(2026, 12, 28), v) / 252), places=4)
        g = grade()
        b = projeta(of("TESOURO", "PRE", .13, vencimento=v), 1000, g, choque_saida=.02)
        self.assertAlmostEqual(b["bruto"], 1000 * 1.13 ** (du(g.d0, v) / 252) / 1.15 ** (du(g.d1, v) / 252), places=4)

    def test_custodia_isenta_ate_10_mil_na_selic(self):
        v = date(2031, 3, 1)
        self.assertEqual(projeta(of("TESOURO", "SELIC_MAIS", 0, vencimento=v), 5000, grade())["custodia"], 0)
        self.assertGreater(projeta(of("TESOURO", "PRE", .13, vencimento=v), 5000, grade())["custodia"], 20)

    def test_vence_antes_reaplica(self):
        g = grade()
        m = date(2027, 12, 28)
        r = projeta(of(vencimento=m), 1000, g)
        p1 = projeta(of(), 1000, grade(d1=m))["liquido"]
        p2 = projeta(of(), p1, Grade(g.cen, m, g.d1))["liquido"]
        self.assertAlmostEqual(r["liquido"], p2, places=4)
        self.assertLess(r["liquido"], projeta(of(), 1000, g)["liquido"])

    def test_pontos_terminam_no_liquido(self):
        for o in (of(), of(vencimento=date(2027, 12, 28)), of("POUPANCA", "POUPANCA", 0), of("TESOURO", "IPCA_MAIS", .07, vencimento=date(2032, 8, 15))):
            r = projeta(o, 1000, grade())
            self.assertAlmostEqual(r["pontos"][-1][1], r["liquido"], places=6)
            self.assertEqual(len({d for d, _ in r["pontos"]}), len(r["pontos"]))

    def test_papel_que_nao_existe(self):
        d0 = date(2026, 12, 28)
        self.assertFalse(valida(of("LCI", vencimento=date(2027, 3, 28)), 1000, d0, date(2027, 3, 28))[0])
        self.assertFalse(valida(of("LCI", "IPCA_MAIS", .06, vencimento=date(2028, 12, 28)), 1000, d0, date(2028, 12, 28))[0])
        self.assertTrue(valida(of("LCA", vencimento=date(2027, 6, 28)), 1000, d0, date(2027, 6, 28))[0])
        self.assertFalse(valida(of(vencimento=date(2030, 1, 2)), 1000, d0, date(2028, 1, 2))[0])

    def test_focus_interpola(self):
        c = Cenario(BASE)
        self.assertAlmostEqual(c.selic(date(2027, 12, 31)), .1275)
        self.assertTrue(.11 < c.selic(date(2028, 6, 30)) < .1275)
        self.assertEqual(c.selic(date(2040, 1, 1)), .11)


class Simulacao(unittest.TestCase):
    def test_sem_incerteza_vira_projecao(self):
        g = grade()
        os = [of(taxa=1.1), of("LCI", taxa=.9), of("POUPANCA", "POUPANCA", 0), of("TESOURO", "PRE", .13, vencimento=date(2032, 1, 1), spread_saida=.0012), of("CDB", "IPCA_MAIS", .07)]
        r = simula(os, [], 10000, g, 20, 0, 0)["produtos"]
        for o, x in zip(os, r):
            self.assertAlmostEqual(x["p50"] / projeta(o, 10000, g)["liquido"], 1, delta=.002)

    def test_vencimento_no_meio(self):
        g = grade()
        o = of(vencimento=date(2027, 12, 28))
        self.assertAlmostEqual(simula([o], [], 10000, g, 5, 0, 0)["produtos"][0]["p50"] / projeta(o, 10000, g)["liquido"], 1, delta=.006)

    def test_frequencia_de_quebra(self):
        r = simula([dict(of(), pd=.1)], [], 1000, grade(), 6000)["produtos"][0]
        self.assertAlmostEqual(r["quebras"], 1 - .9 ** 2, delta=.02)

    def test_fgc_protege_so_ate_o_limite(self):
        p, m = [simula([dict(of(), pd=.5)], [], v, grade(), 1500, recuperacao=0)["produtos"][0]["p5"] / v for v in (100000, 1000000)]
        self.assertGreater(p, 1)
        self.assertLess(m, .3)

    def test_calote_raro_aparece_na_cauda(self):
        """2% de calote some no percentil 5; a média dos 5% piores precisa mostrar."""
        r = simula([dict(of("CRA", "PRE", .14), pd=.01), of(taxa=1.0)], [], 10000, grade(), 4000)["produtos"]
        self.assertGreater(r[0]["p5"], r[1]["p5"])
        self.assertLess(r[0]["cauda"], r[1]["cauda"])

    def test_media_da_bolsa(self):
        r = simula([], [dict(nome="b", classe="etf", retorno=.15, vol=.2)], 1000, grade(), 20000)["produtos"][0]
        self.assertAlmostEqual(r["media"], 1000 * 1.15 ** (len(grade().dias) / 252), delta=60)  # imposto tira um pouco


class Calculadoras(unittest.TestCase):
    def test_equivalencia_lci(self):
        """LCI antiga (isenta) de 85% por mais de 720 dias empata com CDB de perto de 100%; a nova precisa de mais."""
        g = grade(date(2027, 1, 4), date(2029, 1, 4))
        a = equivalencia("CDI_PCT", .85, "incentivado", g, date(2026, 12, 31))["linhas"]
        b = equivalencia("CDI_PCT", .85, "incentivado", g, date(2027, 1, 4))["linhas"]
        self.assertAlmostEqual(a[1]["cdi_pct"], .85, places=6)
        self.assertTrue(b[0]["cdi_pct"] < a[0]["cdi_pct"] < 1.0)
        # ida e volta: o CDB equivalente rende o mesmo líquido
        r = equivalencia("CDI_PCT", a[0]["cdi_pct"], "regressivo", g)
        self.assertAlmostEqual(r["liquido"], equivalencia("CDI_PCT", .85, "incentivado", g, date(2026, 12, 31))["liquido"], places=8)

    def test_juntar_sem_aporte_e_a_projecao(self):
        g = grade()
        for o in (of(taxa=1.1), of("LCI", taxa=.9), of("POUPANCA", "POUPANCA", 0), of("CDB", "IPCA_MAIS", .07)):
            self.assertAlmostEqual(juntar([o], g, 24, 1000, 0)["linhas"][0]["liquido"], projeta(o, 1000, g)["liquido"], places=4)

    def test_cada_aporte_tem_seu_ir(self):
        """Um aporte por mês, conta refeita à mão: soma de projeções independentes."""
        g = grade()
        o, esperado = of(taxa=1.0), projeta(of(taxa=1.0), 1000, g)["liquido"]
        for m in range(1, 25):
            d = soma_meses(g.d0, m)
            esperado += projeta(o, 100, Grade(g.cen, d, g.d1))["liquido"] if d < g.d1 else 100
        self.assertAlmostEqual(juntar([o], g, 24, 1000, 100)["linhas"][0]["liquido"], esperado, places=4)

    def test_lci_paga_5_so_nos_aportes_de_2027(self):
        g = grade()
        r = juntar([of("LCI", taxa=.9)], g, 24, 1000, 0)["linhas"][0]
        self.assertEqual(r["imposto"], 0)
        self.assertGreater(juntar([of("LCI", taxa=.9)], g, 24, 1000, 100)["linhas"][0]["imposto"], 0)

    def test_meta_fecha(self):
        g = grade(d1=date(2036, 12, 28))
        r = meta(of(taxa=1.1), g, 120, 100000, 5000)
        self.assertAlmostEqual(r["final"], r["alvo"], places=2)

    def test_renda_se_sustenta(self):
        """Com o capital calculado, sacar a renda todo mês mantém o poder de compra (ou zera no fim do prazo)."""
        g = grade(d1=date(2036, 12, 28))
        r = renda(of(taxa=1.0), g, 120, 5000, 0, 20)
        rm = (1 + r["real_aa"]) ** (1 / 12) - 1
        c = r["sempre"]["capital"]
        self.assertAlmostEqual(c * (1 + rm) - 5000, c, places=4)
        c = r["prazo"]["capital"]
        for _ in range(240):
            c = c * (1 + rm) - 5000
        self.assertAlmostEqual(c, 0, places=2)
        self.assertLess(r["prazo"]["capital"], r["sempre"]["capital"])
        self.assertIsNone(renda(of("CDB", "PRE", .03), g, 120, 5000, 0, 20)["sempre"])  # perde da inflação: não dá para viver só do rendimento

    def test_marcacao(self):
        r = marcacao(.13, .13, date(2036, 1, 2), date(2026, 1, 2))
        self.assertAlmostEqual(r["variacao"], 0)
        self.assertLess(r["tabela"][-1]["variacao"], -.2)
        self.assertEqual(soma_meses(date(2026, 1, 31), 1), date(2026, 2, 28))


class Tesouro(unittest.TestCase):
    H = date(2026, 12, 23)

    def test_precos_oficiais_com_cupom_e_renda(self):
        """PUs de venda de 23/12/2026. Pré com juros: R$ 1.000. Títulos de IPCA: o valor nominal é comum a todos, tirado do IPCA+ 2029."""
        from investlab import tesouro as t
        for venc, y, pu in ((date(2029, 1, 1), .1347, 991.81), (date(2031, 1, 1), .1377, 941.35), (date(2035, 1, 1), .1403, 867.74), (date(2037, 1, 1), .1403, 845.37)):
            self.assertAlmostEqual(t.preco(t.fluxos("Tesouro Prefixado com Juros Semestrais", venc, self.H), y, self.H) * 1000, pu, delta=.6)
        vna = 4086.43 * 1.0704 ** (du(self.H, date(2029, 5, 15)) / 252)
        for tipo, venc, y, pu in (("Tesouro IPCA+ com Juros Semestrais", date(2035, 5, 15), .0745, 4427.57), ("Tesouro IPCA+ com Juros Semestrais", date(2060, 8, 15), .0730, 4160.05),
                                  ("Tesouro Educa+", date(2035, 12, 15), .0748, 3024.11), ("Tesouro Renda+ Aposentadoria Extra", date(2084, 12, 15), .0729, 180.97)):
            self.assertAlmostEqual(t.preco(t.fluxos(tipo, venc, self.H), y, self.H) * vna / pu, 1, delta=.004)

    def test_cupom_liquido_plausivel(self):
        from investlab import tesouro as t
        c = Cenario(BASE, "constante")
        for v in (date(2027, 7, 1), date(2029, 1, 1), date(2035, 1, 1)):
            x = t.liquido_cupom("Tesouro Prefixado com Juros Semestrais", v, .1366, c, date(2026, 12, 28))
            self.assertTrue(.098 < x < .1366 * .86, (v, x))


if __name__ == "__main__":
    unittest.main()
