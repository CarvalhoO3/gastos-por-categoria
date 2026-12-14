# Gastos por categoria a partir do extrato do banco

Você exporta o extrato do banco em CSV, roda um comando e recebe os gastos separados por categoria, as cobranças fixas de todo mês e quanto sobrou em cada mês, num painel que abre no navegador. No extrato de exemplo, de 12 meses, a ferramenta achou 9 cobranças fixas ainda ativas que somam R$ 2.069,39 por mês, e Moradia, Mercado e Transporte levam 57,0% dos gastos.

O extrato de exemplo é fictício (detalhes mais abaixo). Painel com ele: [carvalhoo3.github.io/gastos-por-categoria/painel.html](https://carvalhoo3.github.io/gastos-por-categoria/painel.html).

![Gasto médio por mês em cada categoria](graficos/gastos_por_categoria.png)

## Começar com o seu extrato

Precisa de Python 3.10 ou mais novo, com pandas e matplotlib (`python -m pip install pandas matplotlib`).

1. No app ou site do banco, exporte o extrato em CSV (alguns bancos chamam de "exportar para planilha").
2. Crie a pasta `extratos/` dentro do projeto e salve o arquivo lá, por exemplo `extratos/meu_extrato.csv`.
3. Rode:

```
python -I analise.py extratos/meu_extrato.csv
```

4. Abra no navegador o `painel.html` de `extratos/relatorio_meu_extrato/`, onde também ficam os gráficos e os CSVs.

Se aparecer "No module named pandas", rode sem o `-I` ou instale os pacotes num ambiente virtual.

A pasta `extratos/` está no `.gitignore`: o extrato real e o relatório feito a partir dele ficam fora do Git, desde que fiquem dentro dela. O script roda só no seu computador e não usa a internet.

## O CSV que a ferramenta aceita

Uma linha de cabeçalho e três colunas. Colunas a mais (saldo, documento) são ignoradas.

| coluna | aceita | exemplo |
|---|---|---|
| `data` | `dd/mm/aaaa`, `aaaa-mm-dd`, `dd/mm/aa` | `05/11/2026` |
| `descricao` | qualquer texto (também aceita o nome `historico` ou `lancamento`) | `PADARIA SAO JOSE` |
| `valor` | negativo = saída, positivo = entrada; vírgula ou ponto nos centavos | `-12,50` |

```
data;descricao;valor
05/11/2026;SALARIO EMPRESA;6400,00
06/11/2026;PADARIA SAO JOSE;-12,50
08/11/2026;STREAMING FILMES;-39,90
```

O `analise.py` descobre sozinho o separador (`;`, `,` ou tab) e a codificação, e aceita valor como `-1.234,56` ou `-1234.56`. No fim da leitura ele diz quantas linhas leu, quantas descartou (linha de saldo ou rodapé do banco, sem data ou sem valor) e se o primeiro ou o último mês aparece só em parte.

## Ensinar categorias novas

As regras ficam no `categorias.csv`, uma por linha, no formato `palavra_chave,categoria`. Depois da primeira rodada, a parte "Sem categoria" do painel mostra o que não bateu com nenhuma regra; é só criar as que faltam e rodar de novo. Aplicação e transferência entre contas suas vão para a categoria `Ignorar`, que fica fora das contas.

A categorização é a consulta [`sql/00_categorizar.sql`](sql/00_categorizar.sql). Cada lançamento é comparado com todas as regras por `LIKE`, já com descrição e palavra-chave em maiúsculas e sem acento, e quando mais de uma regra serve, `ROW_NUMBER()` fica com a palavra-chave mais longa:

```sql
CREATE TABLE lancamentos AS
WITH candidatas AS (
    SELECT
        t.id,
        r.categoria,
        ROW_NUMBER() OVER (
            PARTITION BY t.id
            ORDER BY LENGTH(r.palavra_chave) DESC, r.ordem
        ) AS posicao
    FROM transacoes t
    JOIN regras r
      ON t.descricao_busca LIKE '%' || r.palavra_chave_like || '%' ESCAPE '\'
)
SELECT
    t.id,
    t.data,
    t.mes,
    t.descricao,
    t.descricao_busca,
    t.valor,
    CASE WHEN t.valor > 0 THEN 'entrada' ELSE 'saida' END AS tipo,
    c.categoria
FROM transacoes t
LEFT JOIN candidatas c
       ON c.id = t.id AND c.posicao = 1;
```

Dava para fazer em pandas, com um laço que testa cada palavra-chave com `str.contains`. Escolhi SQL porque a regra fica escrita num lugar só, em poucas linhas, e o "ganha a palavra mais longa" vira um `ROW_NUMBER()` em vez de um laço. Para um extrato pessoal (centenas ou poucos milhares de linhas), o `JOIN` com `LIKE` compara todas as linhas com todas as regras e mesmo assim roda em menos de um segundo. O pandas ficou com o que faz melhor: ler o CSV do banco, que vem em formatos variados, e montar os gráficos.

As outras seis consultas, em [`sql/`](sql/), rodam num SQLite em memória com as tabelas `transacoes` (o extrato) e `regras` (o `categorias.csv`):

| Consulta | Devolve |
|---|---|
| `01_gasto_por_categoria.sql` | total, média por mês e fatia de cada categoria |
| `02_gasto_categoria_mes.sql` | gasto de cada categoria em cada mês |
| `03_resumo_mensal.sql` | entradas, gastos e quanto sobrou por mês |
| `04_recorrentes.sql` | cobranças com a mesma descrição e o mesmo valor todo mês |
| `05_maiores_gastos.sql` | os 15 maiores gastos, fora os fixos |
| `06_sem_categoria.sql` | o que ficou sem categoria, do maior valor para o menor |

## Como cada número é contado

Valor negativo é saída e positivo é entrada. O que está em `Ignorar` não entra em gastos nem em entradas e aparece à parte no painel, então o dinheiro que foi para a aplicação conta dentro do "sobrou".

Uma cobrança é fixa quando tem a mesma descrição (sem diferença de maiúscula ou acento) e o mesmo valor, uma vez por mês, por 3 meses seguidos ou mais. A lista de maiores gastos tira essas cobranças, senão o aluguel ocuparia a lista inteira.

A média de cada categoria divide pelo número de meses do extrato, contando os meses em que ela não apareceu.

## O painel

Um arquivo só, gerado pelo `analise.py` com os resultados embutidos, que abre direto no navegador e funciona no celular. Ao escolher um mês (ou o período inteiro) e uma categoria, a página toda muda junto: quanto entrou, foi gasto e sobrou, os gastos por categoria comparados com a média, o gráfico mês a mês, a lista de gastos com busca e ordenação, as cobranças fixas com o total por mês ou em 12 meses e o que ficou sem categoria. Com o JavaScript desligado, a página mostra os números do período e os gráficos em PNG.

## O extrato de exemplo

O arquivo `exemplo/extrato_exemplo.csv` tem 687 lançamentos fictícios de dez/2025 a nov/2026, criados pelo `gerar_exemplo.py` com semente fixa (rodar de novo gera o mesmo arquivo) e estabelecimentos inventados. Tem salário, 13º, Pix recebidos, aluguel, contas da casa, assinaturas (uma começa no meio do ano e outra é cancelada), mercado, padaria, delivery, posto, `UBER *TRIP`, uma viagem em julho, IPVA em janeiro e alguns lançamentos sem regra de propósito. Como os dados foram gerados pelo próprio projeto, não há licença de terceiros.

Para refazer tudo com ele:

```
python -I gerar_exemplo.py     # só se quiser recriar exemplo/extrato_exemplo.csv
python -I analise.py
```

Resumo que o `analise.py` grava em `resultados/conclusoes.md`:

<!-- CONCLUSOES:INICIO -->
1. Em 12 meses entraram R$ 85.589,14 e foram gastos R$ 77.932,37. Sobraram R$ 7.656,77, ou 8,9% do que entrou. Desse valor, R$ 3.600,00 saíram da conta para o que está marcado como Ignorar (aplicação, por exemplo).
2. Moradia é a maior categoria, com 25,7% dos gastos (R$ 1.670,00 por mês). Moradia, Mercado, Transporte somam 57,0%.
3. Nov/26 teve o maior gasto (R$ 8.065,21). O pior saldo foi em jul/26 (-R$ 1.485,67) e o melhor em nov/26 (R$ 1.835,70). Meses em que saiu mais do que entrou: 2 (jan/26, jul/26).
4. 9 cobranças se repetem todo mês com o mesmo valor e continuam ativas, somando R$ 2.069,39 por mês (R$ 24.832,68 em 12 meses). Uma outra parou de aparecer antes do último mês.
5. Ficaram sem categoria 6,2% dos gastos (R$ 4.844,16), que não bateram com nenhuma regra, em 13 descrições diferentes. O maior gasto pontual (fora os fixos) foi POUSADA MAR AZUL (R$ 1.240,00, em 14/07/2026).
<!-- CONCLUSOES:FIM -->

![Quanto sobrou em cada mês](graficos/sobrou_por_mes.png)

![Gastos fixos ainda ativos](graficos/recorrentes.png)

## Onde a ferramenta pode errar

- Banco que exporta tudo positivo, com uma coluna separada de débito e crédito, precisa ter as saídas deixadas negativas no arquivo antes de rodar.
- Conta que varia um pouco todo mês, como luz e água, não entra na lista de fixas. Assinatura com reajuste vira duas séries, uma antes e outra depois do preço novo.
- Uma regra vale quando a palavra-chave aparece em qualquer parte da descrição. Palavra curta demais pode pegar lançamento de outra categoria.
- Linhas repetidas (mesma data, descrição e valor) são mantidas, porque duas compras iguais no mesmo dia acontecem. O script só avisa quantas são.

Feito com SQL (SQLite), Python, pandas, matplotlib e HTML/CSS/JavaScript sem bibliotecas externas (só a fonte vem do Google Fonts).
