# invest-lab

Compara investimentos já descontando imposto e taxas, simula cenários e mostra o risco de cada emissor.

**Para abrir:** dê dois cliques em `iniciar.bat`, ou rode `python run.py`. Precisa só do Python 3.9 ou mais novo; não há nada para instalar.

Na primeira vez, o lab baixa cerca de 15 MB do Tesouro e as séries do Banco Central. Os títulos do Tesouro aparecem sozinhos quando o download termina.

| Tela | Responde |
|---|---|
| Meus investimentos | Quanto vale hoje o que você tem, quando vence, limite do FGC, reserva, vender ou segurar |
| Comparar | Da sua lista, qual papel deixa mais dinheiro na mão, e o que pode dar errado |
| Ofertas | Que taxas os bancos praticaram em CDB, RDB, LCI e LCA no mês passado (Open Finance) |
| Tesouro Direto | Os títulos um por um: líquido, histórico da taxa e risco de vender antes |
| Simular o futuro | O que tende a render mais sob suas premissas, com juros, bolsa e calote variando |
| Histórico | Quanto cada investimento rendeu entre duas datas |
| Carteira | Como uma mistura teria ido |
| Painel | Selic, CDI, IPCA, dólar, Focus, Tesouro, bolsas, ouro, bitcoin |
| Calculadoras | Taxa equivalente, juntar todo mês, chegar a um valor, viver de renda, vender antes da hora |
| Bancos emissores | O banco é autorizado? Como estão os números, a evolução e os papéis dele? |
| Como é calculado | Regras usadas e limites |

As taxas da tela Ofertas são as do mês anterior. A oferta de hoje da sua corretora você digita em Comparar. Nada sai do seu computador além das consultas às fontes de dados.

**Na internet:** `python publicar.py` monta uma versão que roda inteira no navegador. Passo a passo em `docs/internet.md`.

O lab calcula e compara; não recomenda investimentos.
