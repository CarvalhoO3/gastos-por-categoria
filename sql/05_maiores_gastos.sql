-- Pergunta: quais foram os 15 maiores gastos pontuais do período?
-- "Pontual" = fora os gastos fixos: tira o que tem a mesma descrição e o
-- mesmo valor em 3 meses ou mais (aluguel, assinaturas), que já aparecem
-- em 04_recorrentes e iam ocupar a lista inteira.
WITH fixos AS (
    SELECT descricao_busca, valor
    FROM lancamentos
    WHERE tipo = 'saida'
    GROUP BY descricao_busca, valor
    HAVING COUNT(DISTINCT mes) >= 3
)
SELECT
    l.data,
    l.descricao,
    COALESCE(l.categoria, 'Sem categoria') AS categoria,
    ROUND(-l.valor, 2)                     AS valor
FROM lancamentos l
LEFT JOIN fixos f
       ON f.descricao_busca = l.descricao_busca AND f.valor = l.valor
WHERE l.tipo = 'saida'
  AND l.categoria IS NOT 'Ignorar'
  AND f.descricao_busca IS NULL
ORDER BY l.valor ASC
LIMIT 15;
