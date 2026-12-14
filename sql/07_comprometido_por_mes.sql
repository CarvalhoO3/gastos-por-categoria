-- Pergunta: quanto do gasto de cada mês já estava comprometido com cobranças
-- fixas, e como o resto (o gasto variável) andou de um mês para o outro?
-- Fixa = a mesma regra de 04_recorrentes: mesma descrição e mesmo valor, uma
-- vez por mês, em 3 meses seguidos ou mais. Aqui entram também as séries que
-- pararam antes do fim do extrato, mas só nos meses em que foram cobradas.
-- Variável = tudo o que sobra do gasto do mês depois de tirar as fixas.
-- As duas janelas no fim comparam cada mês com o anterior (LAG) e com a
-- média dos últimos 3 meses (AVG com ROWS).
WITH saidas AS (
    SELECT mes, descricao_busca, -valor AS valor,
           CAST(substr(mes, 1, 4) AS INTEGER) * 12 + CAST(substr(mes, 6, 2) AS INTEGER) AS mes_num
    FROM lancamentos
    WHERE tipo = 'saida'
      AND categoria IS NOT 'Ignorar'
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
    SELECT
        s.mes,
        SUM(s.valor)                                                         AS gastos,
        SUM(CASE WHEN f.descricao_busca IS NOT NULL THEN s.valor ELSE 0 END) AS fixos
    FROM saidas s
    LEFT JOIN series_fixas f
           ON f.descricao_busca = s.descricao_busca AND f.valor = s.valor
    GROUP BY s.mes
)
SELECT
    mes,
    ROUND(gastos, 2)                                  AS gastos,
    ROUND(fixos, 2)                                   AS fixos,
    ROUND(gastos - fixos, 2)                          AS variaveis,
    ROUND(100.0 * fixos / gastos, 2)                  AS pct_fixo,
    ROUND((gastos - fixos)
          - LAG(gastos - fixos) OVER (ORDER BY mes), 2) AS variaveis_vs_mes_anterior,
    ROUND(AVG(gastos - fixos) OVER (
              ORDER BY mes ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS variaveis_media_3m
FROM por_mes
ORDER BY mes;
