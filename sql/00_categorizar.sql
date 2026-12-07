-- Passo 0: dá uma categoria para cada lançamento do extrato.
-- Como funciona: cada linha do extrato é comparada com todas as regras de
-- categorias.csv (JOIN com LIKE). Uma regra vale quando a palavra-chave aparece
-- em qualquer parte da descrição. As descrições e as palavras-chave já chegam
-- aqui em maiúsculas e sem acento, então "Padaria" e "PADARIA" dão no mesmo.
-- Se mais de uma regra servir, ganha a palavra-chave mais longa (a mais
-- específica); no empate, a que vem primeiro no arquivo.
-- Lançamento sem nenhuma regra fica com categoria NULL ("Sem categoria").
-- A categoria especial "Ignorar" marca o que não é gasto nem renda
-- (ex.: aplicação, transferência entre contas suas) e fica fora das contas.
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
