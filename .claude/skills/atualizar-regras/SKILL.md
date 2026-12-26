---
name: atualizar-regras
description: Confere e atualiza as regras fiscais e de mercado do invest-lab (IR, IOF, FGC, prazos mínimos, custódia, poupança) em investlab/regras.json. Use quando mudar lei, medida provisória ou norma do CMN, quando o usuário perguntar se uma regra ainda vale, ou quando atualizado_em tiver mais de 60 dias. NÃO use para taxas de mercado (vêm das APIs) nem para corrigir fórmula (use validar-calculo).
allowed-tools: Read, Edit, WebSearch, WebFetch, Bash, Grep
---

# Atualizar regras

1. Leia `investlab/regras.json` e liste o que tem `conferido` nulo ou com mais de 60 dias.
2. Pesquise cada item. Ordem de confiança: Planalto, Receita, Banco Central, CVM, B3, FGC; depois imprensa. Separe o que é **lei em vigor**, **MP** (pode caducar) e **projeto** (não muda nada).
3. Regra nova com data de início entra como nova vigência. Não apague a antiga: título já emitido pode seguir a regra velha.
4. Atualize `conferido` com data e fonte, e `atualizado_em`. Fontes em conflito: registre as duas e diga qual foi usada.
5. Some um teste para cada mudança em `tests/test_motor.py`, com o dia anterior e o dia da vigência.
6. Rode `python -m unittest discover -s tests`. Só termine com tudo passando.

Saída: tabela com regra, valor antigo, valor novo, vigência e fonte; depois, quais ofertas do usuário mudam de posição.

Armadilha conhecida: textos de 2025 citam alíquota única de 17,5% e 5% para LCI a partir de 2026. Eram da MP 1.303, que caducou.
