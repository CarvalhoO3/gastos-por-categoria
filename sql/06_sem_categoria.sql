-- Pergunta: o que ficou sem categoria?
-- Agrupa pela descrição para mostrar quais regras valem a pena criar
-- em categorias.csv (as que somam mais dinheiro aparecem primeiro).
SELECT
    MIN(descricao)          AS descricao,
    tipo,
    COUNT(*)                AS lancamentos,
    ROUND(SUM(ABS(valor)), 2) AS total
FROM lancamentos
WHERE categoria IS NULL
GROUP BY descricao_busca, tipo
ORDER BY total DESC;
