# Gastos por categoria a partir do extrato do banco

[English version](README.en.md)

Quanto do mês já começa gasto antes da primeira compra do dia a dia? Esta ferramenta lê o extrato do banco em CSV, separa os gastos por categoria com SQL e responde isso. No extrato de exemplo, de 12 meses, **em média, 32,3% do gasto do mês foi para cobranças fixas** (intervalo de 95% da média: 29,7% a 34,8%; de 25,6% a 40,0% conforme o mês). São 9 cobranças ainda ativas, que somam R$ 2.069,39 por mês.

O extrato de exemplo é fictício, gerado pelo próprio projeto (detalhes em [O extrato de exemplo](#o-extrato-de-exemplo)). Painel feito com ele: [carvalhoo3.github.io/gastos-por-categoria/painel.html](https://carvalhoo3.github.io/gastos-por-categoria/painel.html).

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

O `-I` isola o Python das pastas do projeto; se ele não achar o pandas, rode sem o `-I`.

A pasta `extratos/` está no `.gitignore`: o extrato real e o relatório feito a partir dele ficam fora do Git, desde que fiquem dentro dela. O script roda só no seu computador, e o painel não busca nada na internet (nem fonte).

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
    t.id, t.data, t.mes, t.descricao, t.descricao_busca, t.valor,
    CASE WHEN t.valor > 0 THEN 'entrada' ELSE 'saida' END AS tipo,
    c.categoria
FROM transacoes t
LEFT JOIN candidatas c
       ON c.id = t.id AND c.posicao = 1;
```

## Como a parte fixa do mês é medida

Uma cobrança é fixa quando tem a mesma descrição (sem diferença de maiúscula ou acento) e o mesmo valor, uma vez por mês, por 3 meses seguidos ou mais. A consulta [`sql/07_comprometido_por_mes.sql`](sql/07_comprometido_por_mes.sql) acha essas séries, soma o que elas cobraram em cada mês e compara com o resto do gasto. As duas janelas do fim mostram quanto o gasto variável andou em relação ao mês anterior e a média dele nos últimos 3 meses:

```sql
WITH saidas AS (
    SELECT mes, descricao_busca, -valor AS valor,
           CAST(substr(mes, 1, 4) AS INTEGER) * 12 + CAST(substr(mes, 6, 2) AS INTEGER) AS mes_num
    FROM lancamentos
    WHERE tipo = 'saida' AND categoria IS NOT 'Ignorar'
),
series_fixas AS (
    SELECT descricao_busca, valor
    FROM saidas
    GROUP BY descricao_busca, valor
    HAVING COUNT(*) >= 3
       AND COUNT(*) = COUNT(DISTINCT mes)
       AND COUNT(*) = MAX(mes_num) - MIN(mes_num) + 1
),
por_mes AS (
    SELECT s.mes,
           SUM(s.valor) AS gastos,
           SUM(CASE WHEN f.descricao_busca IS NOT NULL THEN s.valor ELSE 0 END) AS fixos
    FROM saidas s
    LEFT JOIN series_fixas f
           ON f.descricao_busca = s.descricao_busca AND f.valor = s.valor
    GROUP BY s.mes
)
SELECT
    mes,
    ROUND(gastos, 2)                 AS gastos,
    ROUND(fixos, 2)                  AS fixos,
    ROUND(gastos - fixos, 2)         AS variaveis,
    ROUND(100.0 * fixos / gastos, 2) AS pct_fixo,
    ROUND((gastos - fixos) - LAG(gastos - fixos) OVER (ORDER BY mes), 2) AS variaveis_vs_mes_anterior,
    ROUND(AVG(gastos - fixos) OVER (ORDER BY mes ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS variaveis_media_3m
FROM por_mes
ORDER BY mes;
```

No exemplo, as fixas ficaram entre R$ 2.019,49 e R$ 2.069,39 por mês, e a fatia delas foi de 25,6% (dez/25) a 40,0% (out/26). Como a parte fixa quase não se mexe, a fatia fica menor nos meses de gasto alto: dez/25, jul/26 e nov/26, os três meses que mais gastaram, são também os três de menor fatia fixa.

### Quanto dá para confiar no número

Os 32,3% são a média das 12 fatias mensais. O intervalo de 95% (29,7% a 34,8%) vem de um bootstrap: o `analise.py` sorteia 12 meses com reposição 10.000 vezes, com semente fixa, e pega os percentis 2,5 e 97,5 das médias. Se eu somar todas as fixas do ano e dividir pelo gasto total, dá 31,6%, dentro do intervalo.

Também testei se o gasto variável mudou ao longo do ano. A média foi de R$ 4.396,06 (dez/25 a mai/26) para R$ 4.485,54 (jun/26 a nov/26), uma diferença de R$ 89,49 com intervalo de 95% de -R$ 994,63 a R$ 1.167,74. O teste de permutação deu p = 0,88. Com 12 meses, só uma mudança grande apareceria, e esta não apareceu.

Limites desses números:

- Cada mês é uma observação, e 12 é pouco. Os meses também não são independentes (o aluguel de um mês é o do outro), o que o bootstrap simples ignora.
- No exemplo, os valores saíram de um gerador que sorteia o gasto do dia a dia em faixas quase iguais o ano todo. O intervalo e o teste descrevem esse gerador, e com um extrato real os números serão outros.
- Conta que varia um pouco todo mês, como luz e água, fica no variável. A parte fixa medida aqui é um piso.

## As outras consultas

Todas rodam num SQLite em memória com as tabelas `transacoes` (o extrato) e `regras` (o `categorias.csv`), e cada uma grava um CSV em `resultados/`:

| Consulta | Devolve |
|---|---|
| `01_gasto_por_categoria.sql` | total, média por mês e fatia de cada categoria |
| `02_gasto_categoria_mes.sql` | gasto de cada categoria em cada mês |
| `03_resumo_mensal.sql` | entradas, gastos e quanto sobrou por mês |
| `04_recorrentes.sql` | cobranças com a mesma descrição e o mesmo valor todo mês |
| `05_maiores_gastos.sql` | os 15 maiores gastos, fora os fixos |
| `06_sem_categoria.sql` | o que ficou sem categoria, do maior valor para o menor |
| `07_comprometido_por_mes.sql` | fixo e variável de cada mês, com `LAG` e média de 3 meses |

Valor negativo é saída e positivo é entrada. O que está em `Ignorar` não entra em gastos nem em entradas e aparece à parte no painel, então o dinheiro que foi para a aplicação conta dentro do "sobrou". A média de cada categoria divide pelo número de meses do extrato, contando os meses em que ela não apareceu.

## O painel

Um arquivo só, gerado pelo `analise.py` com os resultados embutidos, que abre direto no navegador e funciona no celular. No topo fica a fatia fixa do mês com o intervalo. Ao escolher um mês (ou o período inteiro) e uma categoria, a página muda junto: quanto entrou, foi gasto e sobrou, os gastos por categoria comparados com a média, o gráfico mês a mês, a lista de gastos com busca e ordenação, as cobranças fixas com o total por mês ou em 12 meses e o que ficou sem categoria. A tabela de fixo e variável mostra sempre o período inteiro. Com o JavaScript desligado, a página mostra os números do período e os gráficos em PNG.

O visual imita um extrato impresso: papel de bobina, títulos com serifa e valores em fonte monoespaçada. Usei só fontes do sistema para o painel funcionar sem internet.

## O extrato de exemplo

O arquivo `exemplo/extrato_exemplo.csv` tem 687 lançamentos fictícios de dez/2025 a nov/2026, criados pelo `gerar_exemplo.py` com semente fixa (rodar de novo gera o mesmo arquivo) e estabelecimentos inventados. Tem salário, 13º, Pix recebidos, aluguel, contas da casa, assinaturas (uma começa no meio do ano e outra é cancelada), mercado, padaria, delivery, posto, `UBER *TRIP`, uma viagem em julho, IPVA em janeiro e alguns lançamentos sem regra de propósito. Nenhum lançamento é de uma pessoa real. Como os dados foram gerados pelo próprio projeto, não há base de terceiros nem licença de dados a respeitar; o código, o gerador e o extrato de exemplo estão sob a licença MIT do repositório.

Para refazer tudo com ele:

```
python -I gerar_exemplo.py     # só se quiser recriar exemplo/extrato_exemplo.csv
python -I analise.py
python -I conferir_numeros.py  # confere se cada número dos READMEs está em resultados/
```

Resumo que o `analise.py` grava em `resultados/conclusoes.md`:

<!-- CONCLUSOES:INICIO -->
1. Em média, 32,3% do gasto de cada mês foi para cobranças fixas (intervalo de 95%: 29,7% a 34,8%), de 25,6% em dez/25 a 40,0% em out/26. O gasto variável ficou em R$ 4.440,80 por mês (R$ 3.918,53 a R$ 5.006,43).
2. Em 12 meses entraram R$ 85.589,14 e foram gastos R$ 77.932,37. Sobraram R$ 7.656,77, ou 8,9% do que entrou. Desse valor, R$ 3.600,00 saíram da conta para o que está marcado como Ignorar (aplicação, por exemplo).
3. Moradia é a maior categoria, com 25,7% dos gastos (R$ 1.670,00 por mês). Moradia, Mercado, Transporte somam 57,0%.
4. Nov/26 teve o maior gasto (R$ 8.065,21). O pior saldo foi em jul/26 (-R$ 1.485,67) e o melhor em nov/26 (R$ 1.835,70). Meses em que saiu mais do que entrou: 2 (jan/26, jul/26).
5. 9 cobranças se repetem todo mês com o mesmo valor e continuam ativas, somando R$ 2.069,39 por mês (R$ 24.832,68 em 12 meses). Uma outra parou de aparecer antes do último mês.
6. Ficaram sem categoria 6,2% dos gastos (R$ 4.844,16), que não bateram com nenhuma regra, em 13 descrições diferentes. O maior gasto pontual (fora os fixos) foi POUSADA MAR AZUL (R$ 1.240,00, em 14/07/2026).
7. O gasto variável médio foi de R$ 4.396,06 (dez/25 a mai/26) para R$ 4.485,54 (jun/26 a nov/26), diferença de R$ 89,49 (intervalo de 95%: -R$ 994,63 a R$ 1.167,74; p = 0,88 no teste de permutação). Com 12 meses, o teste só pegaria uma mudança grande.
<!-- CONCLUSOES:FIM -->

![Quanto sobrou em cada mês](graficos/sobrou_por_mes.png)

![Gastos fixos ainda ativos](graficos/recorrentes.png)

## Escolhas que fiz

Categorizei em SQL em vez de pandas. Em pandas seria um laço testando cada palavra-chave com `str.contains`; em SQL a regra fica escrita num lugar só e o "ganha a palavra mais longa" vira um `ROW_NUMBER()`. Para um extrato pessoal (centenas ou poucos milhares de linhas), o `JOIN` com `LIKE` compara todas as linhas com todas as regras e mesmo assim roda em menos de um segundo. O pandas ficou com a leitura do CSV do banco, que vem em formatos variados, e com os gráficos.

Defini fixo como "mesmo valor todo mês". Assim a regra pega aluguel e assinatura sem ninguém marcar nada, mas deixa luz e água de fora. Preferi um piso que eu sei explicar a uma regra com tolerância de valor, que poderia juntar compras de valor parecido por acaso.

Para o intervalo usei bootstrap e para a comparação usei permutação. Os dois funcionam só com numpy, sem supor que o gasto mensal segue uma curva normal, e com 12 pontos e um mês de viagem eu não queria depender disso.

Usei a média das fatias mensais como número principal, porque a pergunta é sobre um mês típico. A razão das somas (31,6%) fica ao lado para mostrar que a escolha não muda a conclusão.

Tirei a fonte do Google Fonts do painel. O relatório de um extrato real abre no computador da pessoa, e eu não queria que ele fizesse nenhuma requisição para fora.

## Onde a ferramenta pode errar

- Banco que exporta tudo positivo, com uma coluna separada de débito e crédito, precisa ter as saídas deixadas negativas no arquivo antes de rodar.
- Assinatura com reajuste vira duas séries, uma antes e outra depois do preço novo, e uma série com menos de 3 meses não conta como fixa.
- Uma regra vale quando a palavra-chave aparece em qualquer parte da descrição. Palavra curta demais pode pegar lançamento de outra categoria.
- Linhas repetidas (mesma data, descrição e valor) são mantidas, porque duas compras iguais no mesmo dia acontecem. O script só avisa quantas são.
- Pix enviado para pessoa física fica sem categoria, porque a descrição do banco não diz para que foi.

## Próximos passos

- Aceitar tolerância no valor (por exemplo, 5%) como opção, para luz, água e assinaturas reajustadas entrarem na parte fixa, e mostrar o número com e sem essa regra.
- Ler a fatura do cartão de crédito junto com o extrato, sem contar duas vezes o pagamento da fatura.
- Testar com extratos exportados de três ou quatro bancos diferentes e guardar exemplos anonimizados dos formatos em testes automáticos.
- Trocar o bootstrap simples por um bootstrap em blocos de meses, que respeita a dependência entre meses vizinhos.

## Licença

Código e extrato de exemplo sob a [licença MIT](LICENSE).

Feito com SQL (SQLite), Python, pandas, numpy, matplotlib e HTML/CSS/JavaScript sem bibliotecas externas.
