-- Pergunta: quanto foi para cada categoria em cada mês?
-- Uma linha por mês e categoria (formato longo, fácil de virar tabela).
SELECT
    mes,
    COALESCE(categoria, 'Sem categoria') AS categoria,
    ROUND(SUM(-valor), 2)                AS gasto
FROM lancamentos
WHERE tipo = 'saida'
  AND categoria IS NOT 'Ignorar'
GROUP BY mes, COALESCE(categoria, 'Sem categoria')
ORDER BY mes, gasto DESC;
