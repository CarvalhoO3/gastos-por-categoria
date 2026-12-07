-- Pergunta: quanto entrou, quanto saiu e quanto sobrou em cada mês?
-- sobrou = entradas - gastos. O que foi para "Ignorar" (ex.: aplicação)
-- não conta como gasto, então faz parte do que sobrou; aparece à parte
-- na coluna fora_das_contas.
SELECT
    mes,
    ROUND(SUM(CASE WHEN tipo = 'entrada' AND categoria IS NOT 'Ignorar' THEN valor ELSE 0 END), 2) AS entradas,
    ROUND(SUM(CASE WHEN tipo = 'saida'   AND categoria IS NOT 'Ignorar' THEN -valor ELSE 0 END), 2) AS gastos,
    ROUND(SUM(CASE WHEN categoria IS NOT 'Ignorar' THEN valor ELSE 0 END), 2)                      AS sobrou,
    ROUND(SUM(CASE WHEN categoria = 'Ignorar' THEN -valor ELSE 0 END), 2)                         AS fora_das_contas
FROM lancamentos
GROUP BY mes
ORDER BY mes;
