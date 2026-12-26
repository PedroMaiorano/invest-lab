# Fontes de dados

Endereços e formatos conferidos no navegador em 26/12/2026.

| Fonte | O que traz | Validade do cache | Cuidados |
|---|---|---|---|
| BCB SGS `api.bcb.gov.br/dados/serie/bcdata.sgs.{n}` | 11 Selic, 12 CDI, 432 meta, 433 IPCA, 189 IGP-M, 195 poupança, 226 TR, 1 dólar, 21619 euro | 3 a 12 h | Janela máxima de 10 anos por consulta. A 432 traz datas **futuras**: filtre por hoje. A série 7 (Ibovespa) parou em 2019 |
| BCB Focus (Olinda) | Medianas anuais e IPCA em 12 meses | 12 h | Use `baseCalculo eq 0` |
| BCB Focus detalhado (Olinda) | `ExpectativasMercadoTrimestrais`, `ExpectativaMercadoMensais`, `ExpectativasMercadoSelic` (por reunião) | 12 h | Nomes dos campos tirados da documentação, ainda sem conferência ao vivo |
| BCB IF.data (Olinda) | Situação, Basileia, lucro, patrimônio, ativos | 7 dias | Conglomerado prudencial tem código `C00...`; valores em reais; situação `LE` = liquidação extrajudicial. Sai com meses de atraso |
| Tesouro Transparente (CKAN) | Preço e taxa de todos os títulos desde 2004 | 12 h | CSV de 15 MB, preço da manhã. Não informa se o título está à venda |
| Open Finance `data.directory.openbankingbrasil.org.br/participants` + `/opendata-investments/v1/bank-fixed-incomes` de cada banco | Taxas de CDB, RDB, LCI e LCA praticadas no **mês anterior** | 24 h | Sem login. Prazo só em faixas (até 360, 361 a 1080, mais de 1080 dias). Totais declarados errados, linhas de exemplo, taxas zeradas e bancos fora do ar são comuns: ver `normaliza_of`. Formato conferido em 26/12/2026 por dois projetos públicos (`raio-x-renda-fixa` e `letras-miudas-br`), não direto nos bancos |
| Yahoo Finance `query1.finance.yahoo.com/v8/finance/chart` | Ações, FIIs, ETFs, índices, ouro, petróleo, bitcoin | 30 min | **Não oficial**: pode mudar ou bloquear. `BTC-BRL` não funciona; use `BTC-USD` |

Alternativa paga para a bolsa: brapi.dev. O plano Pro (R$ 139,99/mês em dez/2026) tem mais de 10 anos de histórico.
Oferta **do dia** de CDB, LCI e LCA: nenhuma API pública conhecida. Comparadores como Yubb e Investidor10 mostram no site.

## Certificados
Caixa, Bradesco, Inter, Sicoob e PagBank falharam no PC em 26/12/2026 com erro de certificado (ICP-Brasil). `fontes.baixar` tenta de novo com o repositório do Windows, via truststore. A verificação continua ligada.
