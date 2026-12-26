# Estado da arte e onde o lab está (26/12/2026)

Comparação feita por páginas públicas, sem testar os aplicativos.

| Prática | Referência | No lab |
|---|---|---|
| Rendimento que considera quando o dinheiro entrou (MWR) | Portfolio Performance, Ghostfolio | Feito em Meus investimentos |
| Rendimento que ignora aportes (TWR) | Portfolio Performance, Ghostfolio | Falta: exige registrar resgates e compras parciais |
| Comparar com CDI, IPCA, Ibovespa | Kinvo | Feito |
| Quanto está coberto pelo FGC | Kinvo | Feito, por grupo e com os juros até o vencimento |
| Importar posições sozinho | Kinvo, Gorila (B3 e corretoras) | Falta. Exige ligar contas; o lab evita de propósito |
| Fundos e previdência | Kinvo, Gorila | Falta |
| Simulação com quedas reais em blocos | Literatura de aposentadoria (block bootstrap) | Feito |
| Juros e bolsa sorteados juntos | Modelos correlacionados | Falta: hoje são independentes |
| Previsão separada do prêmio de risco | Estudos do BCB e da FGV sobre a curva brasileira | Feito em parte: dois cenários lado a lado, sem estimar o prêmio |
| Testar todas as datas de entrada | Janelas móveis históricas | Feito em Histórico |
| Taxas de vários bancos comparadas sem IR no mesmo prazo | App Renda Fixa e buscadores | Feito, com dados oficiais do mês anterior |

## Fontes
- Kinvo e Gorila: borainvestir.b3.com.br, exame.com, renovainvest.com.br
- Ghostfolio e Portfolio Performance: github.com/ghostfolio/ghostfolio, allinvestview.com
- Blocos do histórico: earlyretirementnow.com (2019), Pension Research Council, Wharton
- Prêmio de risco: periodicos.fgv.br (Conjuntura Econômica), bcb.gov.br (Relatório de Inflação, dez/2022)
- FGC em 2026 (limites mantidos): agenciabrasil.ebc.com.br, abr/2026
