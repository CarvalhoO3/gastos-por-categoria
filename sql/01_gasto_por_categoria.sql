-- Pergunta: para onde foi o dinheiro no período todo?
-- Gasto = saídas do extrato (valor negativo), em reais positivos.
-- Fica de fora o que foi marcado como "Ignorar".
-- media_mensal divide pelo número de meses do extrato, mesmo nos meses
-- em que a categoria não apareceu.
WITH gastos AS (
    SELECT mes, COALESCE(categoria, 'Sem categoria') AS categoria, -valor AS valor
    FROM lancamentos
    WHERE tipo = 'saida'
      AND categoria IS NOT 'Ignorar'
)
SELECT
    categoria,
    COUNT(*)                                                         AS lancamentos,
    ROUND(SUM(valor), 2)                                             AS total,
    ROUND(SUM(valor) / (SELECT COUNT(DISTINCT mes) FROM lancamentos), 2) AS media_mensal,
    ROUND(100.0 * SUM(valor) / (SELECT SUM(valor) FROM gastos), 1)   AS pct_do_total
FROM gastos
GROUP BY categoria
ORDER BY total DESC;
