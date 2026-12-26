"""Leitura das regras versionadas (regras.json) e cálculo de IR e IOF."""
import json
from datetime import date
from pathlib import Path

R = json.loads((Path(__file__).parent / "regras.json").read_text(encoding="utf-8"))


def aliquota_regressiva(dias):
    for limite, aliq in R["ir_regressivo"]["faixas"]:
        if limite is None or dias <= limite:
            return aliq


def aliquota_incentivada(emissao: date):
    """emissao = data mais tardia entre emissão e integralização do título."""
    for v in R["ir_incentivado"]["vigencias"]:
        if v["emissao_ate"] is None or emissao <= date.fromisoformat(v["emissao_ate"]):
            return v["aliquota"]


def aliquota_iof(dias):
    if dias >= 30:
        return 0.0
    return R["iof_dias"][max(dias, 1) - 1] / 100


def aliquota_ir(trib, dias, emissao):
    if trib == "regressivo":
        return aliquota_regressiva(dias)
    if trib == "incentivado":
        return aliquota_incentivada(emissao)
    if trib == "isento":
        return 0.0
    raise ValueError(f"tributação desconhecida: {trib}")


def impostos(principal, bruto, trib, dias, emissao):
    """IOF incide antes do IR; ambos só sobre rendimento positivo."""
    ganho = max(0.0, bruto - principal)
    iof = ganho * aliquota_iof(dias) if trib == "regressivo" else 0.0
    aliq = aliquota_ir(trib, dias, emissao)
    return iof, (ganho - iof) * aliq, aliq
