"""Trajetória de Selic, CDI e IPCA usada em projeções.

focus:         medianas do Boletim Focus: Selic muda na data de cada reunião do Copom enquanto houver previsão, depois em linha reta até cada fim de ano; IPCA de cada trimestre ou ano
curva:         juros e inflação embutidos nos preços do Tesouro de hoje, o que o mercado paga e não o que diz
constante:     Selic de hoje e IPCA esperado em 12 meses, para sempre
personalizado: Selic vai em linha reta até o valor escolhido no prazo escolhido; IPCA fixo
"""
from bisect import bisect_right
from datetime import date

from .calendario import du
from .regras import R


class Cenario:
    def __init__(self, base, modo="focus", choque=0.0, selic_final=None, anos_ate=2.0, ipca=None):
        """base: dict com selic, cdi, tr_mes, ipca12, focus_selic{ano: taxa}, focus_ipca{ano: taxa}, hoje."""
        self.modo, self.b = modo, base
        hoje = base["hoje"]
        self.gap = base["selic"] - base["cdi"]
        nos = [(hoje, base["selic"])]
        self.ipca_tri, self.degraus = {}, None
        if modo == "focus":
            reun = sorted((self._reuniao(r), t) for r, t in (base.get("copom") or {}).items())
            for d, t in reun:
                if d > hoje:
                    nos += [(date.fromordinal(d.toordinal() - 1), nos[-1][1]), (d, t + choque)] if (d - nos[-1][0]).days > 1 else [(d, t + choque)]
            if len(nos) > 1:  # a taxa da última reunião prevista vale até o fim daquele ano
                nos.append((date(nos[-1][0].year, 12, 31), nos[-1][1]))
            for a, t in sorted(base["focus_selic"].items()):
                fim = date(int(a), 12, 31)
                if (fim - max(hoje, nos[-1][0])).days > 20:
                    nos.append((fim, t + choque))
            for r, t in (base.get("tri_ipca") or {}).items():
                q, a = map(int, r.split("/"))
                self.ipca_tri[(a, q)] = (1 + t) ** (252 / max(1, du(date(a, 3 * q - 2, 1), date(a + q // 4, 3 * q % 12 + 1, 1)))) - 1
        elif modo == "curva":
            if not base.get("curva"):
                raise ValueError("A curva do Tesouro ainda não foi baixada. Tente de novo em um minuto ou use a previsão do mercado.")
            self.degraus = [(date.fromisoformat(v), t + choque) for v, t in base["curva"]["nos"]]
        elif modo == "personalizado":
            nos.append((date.fromordinal(hoje.toordinal() + max(1, int(365 * anos_ate))), selic_final))
        elif modo == "constante":
            nos = [(hoje, base["selic"] + choque)]
        else:
            raise ValueError("cenário desconhecido")
        self.nos = nos
        self._x = [d.toordinal() for d, _ in nos]
        self.ipca_fixo = ipca if modo == "personalizado" else base["curva"]["ipca"] if modo == "curva" else (base["ipca12"] if modo == "constante" else None)
        self.fi = {int(k): v for k, v in base["focus_ipca"].items()}

    @staticmethod
    def _reuniao(r):
        """'R3/2027' -> primeiro dia em que a decisão vale."""
        n, a = map(int, r[1:].split("/"))
        cal = {int(k): v for k, v in R["copom"].items() if k.isdigit()}
        d = date.fromisoformat(cal.get(a, cal[max(cal)])[n - 1])
        return date.fromordinal(date(a, d.month, d.day).toordinal() + 1)

    def selic(self, d):
        if self.degraus:
            return next((t for v, t in self.degraus if d < v), self.degraus[-1][1]) + self.gap
        x, i = d.toordinal(), bisect_right(self._x, d.toordinal())
        if i == 0:
            return self.nos[0][1]
        if i == len(self.nos):
            return self.nos[-1][1]
        (d0, a), (d1, b) = self.nos[i - 1], self.nos[i]
        return a + (b - a) * (x - d0.toordinal()) / (d1.toordinal() - d0.toordinal())

    def cdi(self, d):
        return max(0.0, self.selic(d) - self.gap)

    def ipca(self, d):
        if self.ipca_fixo is not None:
            return self.ipca_fixo
        t = self.ipca_tri.get((d.year, (d.month - 1) // 3 + 1))
        if t is not None:
            return t
        if d.year <= self.b["hoje"].year or not self.fi:
            return self.b["ipca12"]
        return self.fi.get(d.year, self.fi[max(self.fi)])

    def tr_mes(self, d):
        """Hipótese do lab: a TR encolhe em linha reta até zero quando a Selic cai a 8,5%."""
        s0 = self.b["selic"]
        if s0 <= 0.085:
            return self.b["tr_mes"]
        return self.b["tr_mes"] * max(0.0, (self.selic(d) - 0.085) / (s0 - 0.085))

    def resumo(self, ate):
        anos = sorted({self.b["hoje"].year + i for i in range(0, min(12, ate.year - self.b["hoje"].year) + 1)})
        def ano(a):  # inflação do ano inteiro, mesmo quando o cenário é por trimestre
            f = 1.0
            for q in range(1, 5):
                f *= (1 + self.ipca(date(a, 3 * q, 15))) ** .25
            return f - 1
        return [{"ano": a, "selic": self.selic(date(a, 12, 31)), "ipca": ano(a)} for a in anos]
