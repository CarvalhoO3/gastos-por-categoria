-- Pergunta: quais gastos se repetem todo mês com o mesmo valor
-- (assinaturas e contas fixas)?
-- Regra: mesma descrição (sem diferença de maiúscula ou acento) e mesmo
-- valor, uma vez por mês, em pelo menos 3 meses seguidos, sem pular
-- nenhum mês entre a primeira e a última vez.
-- ativa = 1 quando apareceu no último mês do extrato.
-- Limite: se o preço mudar (reajuste), a série se quebra em duas.
WITH saidas AS (
    SELECT descricao, descricao_busca, -valor AS valor, mes, categoria,
           CAST(substr(mes, 1, 4) AS INTEGER) * 12 + CAST(substr(mes, 6, 2) AS INTEGER) AS mes_num
    FROM lancamentos
    WHERE tipo = 'saida'
      AND categoria IS NOT 'Ignorar'
)
SELECT
    MIN(descricao)                                              AS descricao,
    COALESCE(MAX(categoria), 'Sem categoria')                   AS categoria,
    valor                                                       AS valor_mensal,
    COUNT(*)                                                    AS meses,
    MIN(mes)                                                    AS primeiro_mes,
    MAX(mes)                                                    AS ultimo_mes,
    CASE WHEN MAX(mes) = (SELECT MAX(mes) FROM lancamentos) THEN 1 ELSE 0 END AS ativa,
    ROUND(valor * 12, 2)                                        AS custo_em_12_meses
FROM saidas
GROUP BY descricao_busca, valor
HAVING COUNT(*) >= 3
   AND COUNT(*) = COUNT(DISTINCT mes)
   AND COUNT(*) = MAX(mes_num) - MIN(mes_num) + 1
ORDER BY ativa DESC, valor DESC;
