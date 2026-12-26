# Metodologia

## Renda fixa
- Rendimento composto por dia útil, base 252. `% do CDI`: `1 + ((1+CDI)^(1/252) − 1) × %`, dia a dia.
- IOF (até 29 dias corridos) sai antes do IR. IR sobre o ganho, por dias corridos.
- LCI, LCA, CRI, CRA e LIG: isentos se emitidos **e** integralizados até 31/12/2026; 5% depois (Lei 15.588/2026).
- Poupança: rende só nos aniversários. A TR futura é hipótese do lab: encolhe em linha reta até zero quando a Selic chega a 8,5%.
- Título que vence antes do prazo: o líquido é reaplicado a um % do CDI, com IR contado do zero.

## Tesouro Direto
- No comparador entram os sem cupom (Selic, Prefixado, IPCA+). Compra pela taxa de compra do último arquivo.
- Venda antes do vencimento: `fator = (1+taxa de compra)^T ÷ (1+taxa de saída)^t`. A taxa de saída é a de compra, mais o spread de venda do dia, mais o choque escolhido.
- Custódia de 0,20% ao ano sobre o saldo; na Selic, só acima de R$ 10 mil. Não é abatida da base do IR (hipótese conservadora).
- O teste `test_pus_reais_do_tesouro` reproduz ao centavo dez preços oficiais de 23/12/2026. A compra liquida em D+2 e a venda em D+0.

- Com juros semestrais (tela Tesouro): TIR líquida do fluxo. O primeiro cupom só é tributado na parte do semestre em que você tinha o título; no fim, tributa também a correção e o deságio.
- Renda+ e Educa+: fluxo de 240 e 60 parcelas iguais. O teste reproduz os preços oficiais com erro abaixo de 0,4%. O líquido não é calculado.

## Ofertas dos bancos
- Linhas do mesmo vendedor, emissor, tipo, taxa, prazo e resgate viram uma só, com a mediana. Promoções (% do CDI alto) ficam em grupo separado.
- Se o CNPJ publicado é de corretora, distribuidora ou instituição de pagamento, o emissor real é desconhecido e a tela diz isso.

### Dá para sacar no prazo?
Os bancos publicam só faixas (até 360, 361 a 1.080, 1.081 dias ou mais). O papel "paga com certeza" se tem resgate diário, ou carência já vencida, e o prazo todo passa do seu. Se só paga no vencimento, aparece como "Confirme a data". Folga de 45 dias nas divisas, porque 36 meses são 1.096 dias. Papel de banco em liquidação fica de fora.

## Meus investimentos
- Valor hoje: CDI e IPCA publicados desde a data da aplicação; dia ainda sem número repete o último. Tesouro: preço de venda de hoje sobre o preço de compra do dia da aplicação.
- Rendimento por ano: taxa interna de retorno, que considera quando cada valor entrou.
- FGC: soma por conglomerado prudencial do Banco Central, com os juros. O pico usa o valor no vencimento, no cenário escolhido. Conta conjunta divide o limite entre os titulares, e o lab não trata isso.
- Reserva: só poupança, Tesouro Selic e papel com resgate diário.
- Vender ou segurar: os dois lados até a mesma data, já sem imposto. Sem proposta da corretora, usa o valor acumulado, que é otimista para papel sem resgate.

## Calculadoras
- Juntar todo mês: cada aporte é um investimento separado, com IR contado da sua data. Supõe a mesma taxa sempre e renovação no vencimento sem reiniciar o IR.
- Viver de renda: rendimento líquido (IR de 15%, 5% ou zero) menos a inflação do fim do cenário. "Só do rendimento" preserva o poder de compra; "gastar tudo" zera no prazo.

## Carteira
- O IR é estimado com custo médio por ativo, cobrado nas vendas de rebalanceamento e no fim. Sem isenção mensal nem compensação de prejuízo.

## Cenários
- **Focus**: a Selic muda no dia seguinte a cada reunião do Copom, pela mediana daquela reunião (hoje, 16 reuniões à frente). Depois, linha reta até a mediana de cada fim de ano. IPCA por trimestre enquanto houver, depois por ano. Depois do último ano, repete o valor.
- **Preços do Tesouro**: CDI embutido nos prefixados à venda, trecho a trecho, e a inflação que empata prefixado e IPCA+. Inclui prêmio de risco: costuma ficar acima do que os economistas preveem. Não é previsão.
- **Tudo como hoje**: Selic atual e IPCA esperado em 12 meses.
- **Meu cenário**: linha reta até a Selic escolhida.

## Simulação
- Selic e IPCA têm desvios com volta à média (força 0,25 ao ano), correlação 0,5. O tamanho vem da variação em 12 meses observada nos últimos 10 anos.
- Taxa prefixada longa acompanha 60% do desvio da Selic; a real, 40%. São hipóteses, não estimativas.
- Bolsa: sorteia blocos de 6 meses do histórico real, os mesmos meses para todos os ativos, ajustados ao retorno e à oscilação das premissas. Preserva quedas fortes e simultâneas. Precisa de 5 anos em comum; sem isso, lognormal. Segue independente dos juros.
- Calote: chance constante por ano, premissa editável. O FGC cobre até R$ 250 mil por conglomerado e paga 62 dias depois, sem render no intervalo. Fora do FGC, recupera 30% (premissa).
- "Média dos 5% piores" existe porque um calote de 2% não aparece no percentil 5.
- As quebras de bancos diferentes são sorteadas de forma independente, e o teto de R$ 1 milhão em 4 anos do FGC não entra.

## Histórico
- Yahoo: fechamento ajustado por proventos. Ativo em dólar é convertido pelo dólar do BCB. Índices americanos só de preço ignoram dividendos.
- Tesouro: entra pelo preço de compra e sai pelo de venda.
- IPCA do mês em curso ainda não existe; o último valor publicado é repetido.
- Líquido usa as regras de hoje, também para o passado.
- Código digitado à mão é tributado como ação, mesmo que seja FII.

### Janelas móveis
Uma entrada por mês, mesma permanência, comparada com CDB de 100% do CDI nas mesmas datas, sem IR. As janelas se sobrepõem: a tela avisa quando há menos de 5 períodos independentes.

## Fora do escopo por enquanto
Títulos com juros semestrais no comparador, líquido de Renda+ e Educa+, fundos com come-cotas, previdência, debêntures e CRI/CRA a preço de mercado, compensação de prejuízo, investimento direto no exterior, FGCoop (cooperativas).
