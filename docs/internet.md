# invest-lab na internet

A versão da internet não tem servidor. O navegador baixa o motor Python (Pyodide) e um arquivo de dados, e calcula tudo no aparelho. Por isso não há mensalidade, não "dorme" e não cai com muito acesso. O que você cadastra fica no navegador de cada aparelho.

| | Página do Claude | GitHub Pages |
|---|---|---|
| Quem abre | Só você, com a sua conta | Qualquer pessoa com o endereço |
| Dados | Parados no dia em que foi gerada | Novos todo dia útil, às 8h17 |
| Bolsa e cripto | Sim | Não: o Yahoo não autoriza redistribuir |
| Abre sem internet | Não | Sim, depois da primeira visita |

## Ligar o GitHub Pages

1. Em github.com/new, crie um repositório **público** chamado `invest-lab`, vazio.
2. Envie o conteúdo desta pasta para ele (o `.gitignore` já deixa `dados/` de fora). O arquivo `.github/workflows/publicar.yml` é o que atualiza o site todo dia.
3. No repositório: Settings, Pages, Source: **GitHub Actions**.
4. Em Actions, abra Publicar e clique em Run workflow. O endereço fica `https://SEU-USUARIO.github.io/invest-lab/`.

## Cuidados

- O GitHub desliga tarefas agendadas depois de 60 dias sem mudança no repositório. Ele avisa por e-mail; basta clicar em Enable.
- A coleta roda em Windows porque o Linux do GitHub não reconhece os certificados de Caixa, Bradesco, Sicoob e outros. Banco que falhar aparece no registro da execução. Se o CDI ou o Tesouro passarem de 12 dias, nada é publicado e a versão anterior continua no ar.
- Limpar os dados do navegador apaga o que você cadastrou. "Levar para outro aparelho" gera uma cópia.
