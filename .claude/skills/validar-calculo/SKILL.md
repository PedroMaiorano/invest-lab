---
name: validar-calculo
description: Confere um resultado do invest-lab contra conta manual ou fonte externa. Use quando o usuário achar um número estranho, trouxer o extrato ou a simulação da corretora, ou depois de mudar motor, cenário, simulação ou histórico. NÃO use para mudar alíquota ou prazo legal (use atualizar-regras).
allowed-tools: Read, Edit, Write, Bash, Grep, WebFetch
---

# Validar cálculo

1. Anote a entrada exata: valor, datas, indexador, taxa, cenário. Sem isso, peça.
2. Refaça a conta por outro caminho, em script curto que **não** importe `motor.py`.
3. Compare em ordem: dias úteis, bruto, IOF, IR, custódia, líquido. Pare na primeira diferença: ela explica as seguintes.
4. Causas frequentes: feriado; data de liquidação (compra do Tesouro é D+2); CDI projetado contra CDI realizado; taxa em % onde se espera fração; emissão contra integralização.
5. Erro do lab: escreva o teste que falha, corrija, rode a suíte. Diferença de premissa: explique e não mexa no código.

Saída: tabela lab × conferência × diferença, a causa e o que foi feito. Se os dados não bastam para concluir, diga isso.
