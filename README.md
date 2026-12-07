# Gastos por categoria a partir do extrato do banco

Ferramenta de uso pessoal: você exporta o extrato do banco em CSV, roda um comando e recebe os gastos separados por categoria, os gastos fixos de todo mês, o que sobrou em cada mês e um painel para abrir no navegador.

**[Ver o painel de exemplo](https://carvalhoo3.github.io/gastos-por-categoria/painel.html)**

![Gasto médio por mês em cada categoria](graficos/gastos_por_categoria.png)

> **Os dados deste repositório são fictícios.** O extrato em `exemplo/` foi gerado pelo `gerar_exemplo.py`, com estabelecimentos inventados e valores sorteados. Nenhum lançamento é de uma pessoa real.

## Pergunta

Para onde vai o meu dinheiro todo mês?

1. Quanto gastei em cada categoria, no período e em cada mês.
2. Quanto entrou, quanto saiu e quanto sobrou em cada mês.
3. Quais cobranças se repetem todo mês com o mesmo valor (assinaturas e contas fixas).
4. Quais foram os maiores gastos fora dos fixos.
5. O que ficou sem categoria e merece uma regra nova.

## Dados

- **Exemplo (o que está no repositório):** `exemplo/extrato_exemplo.csv`, 687 lançamentos fictícios de dez/2025 a nov/2026, criados pelo `gerar_exemplo.py` com semente fixa (rodar de novo gera o mesmo arquivo). Tem salário, 13º, Pix recebidos, aluguel, contas da casa, assinaturas (uma começa no meio do ano e outra é cancelada), mercado, padaria, delivery, posto, `UBER *TRIP`, uma viagem em julho, IPVA em janeiro e alguns lançamentos sem regra de propósito. Como os dados são gerados pelo próprio projeto, não há licença de terceiros envolvida.
- **Seu extrato (fica só no seu computador):** qualquer CSV com as colunas `data`, `descricao` e `valor`. Detalhes em "Usar com o seu extrato".

## O que foi feito

1. **Leitura e conferência:** o `analise.py` descobre sozinho o separador (`;`, `,` ou tab) e a codificação, aceita valor no formato brasileiro (`-1.234,56`) ou com ponto (`-1234.56`) e datas em `dd/mm/aaaa` ou `aaaa-mm-dd`. Mostra quantas linhas leu, quantas descartou (linha de saldo ou rodapé do banco, sem data ou sem valor) e avisa quando o primeiro ou o último mês só aparece em parte.
2. **Banco SQLite em memória** com duas tabelas: `transacoes` (o extrato) e `regras` (o `categorias.csv`).
3. **Categorização em SQL** (`sql/00_categorizar.sql`): um `JOIN` com `LIKE '%palavra%'` liga cada lançamento a todas as regras cuja palavra-chave aparece na descrição. Antes, descrição e palavra-chave passam para maiúsculas e sem acento, então `Padaria` e `PADARIA` dão no mesmo. Se mais de uma regra servir, `ROW_NUMBER()` fica com a palavra-chave mais longa, que é a mais específica. O que não bate com nenhuma regra fica como "Sem categoria".
4. **6 consultas SQL comentadas** em [`sql/`](sql/):
   - `01_gasto_por_categoria.sql`: total, média por mês e fatia de cada categoria
   - `02_gasto_categoria_mes.sql`: gasto de cada categoria em cada mês
   - `03_resumo_mensal.sql`: entradas, gastos e quanto sobrou por mês
   - `04_recorrentes.sql`: cobranças com a mesma descrição e o mesmo valor todo mês
   - `05_maiores_gastos.sql`: 15 maiores gastos, fora os fixos
   - `06_sem_categoria.sql`: o que ficou sem categoria, do maior valor para o menor
5. **Gráficos** em [`graficos/`](graficos/) (matplotlib) e resultados de cada consulta em CSV na pasta `resultados/`.
6. **Painel** [`painel.html`](painel.html): um arquivo só, gerado pelo `analise.py` com os resultados embutidos, que abre direto no navegador e funciona no celular. Dá para escolher o mês (ou o período inteiro) e a categoria, e a página toda muda junto: quanto entrou, foi gasto e sobrou, os gastos por categoria comparados com a média, o gráfico mês a mês, a lista de gastos com busca e ordenação, as cobranças fixas com o total por mês ou em 12 meses e o que ficou sem categoria para revisar. Sem JavaScript, a página mostra os números do período e os gráficos em PNG.

### Por que SQL e não pandas na categorização

Dava para fazer em pandas, com um laço que testa cada palavra-chave com `str.contains`. Escolhi SQL porque a regra fica escrita num lugar só, em poucas linhas, e o "ganha a palavra mais longa" vira um `ROW_NUMBER()` em vez de um laço. Para um extrato pessoal (centenas ou poucos milhares de linhas), o `JOIN` com `LIKE` compara todas as linhas com todas as regras e mesmo assim roda em menos de um segundo. O pandas fica com o que ele faz melhor: ler o CSV do banco, que vem em formatos variados, e montar os gráficos.

### Cuidados nas contas

- **Sinal do valor:** negativo é saída e positivo é entrada. Se o seu banco exporta tudo positivo com uma coluna "D/C", é preciso ajustar o arquivo antes (veja abaixo).
- **Categoria "Ignorar":** serve para o que não é gasto nem renda, como aplicação ou transferência entre contas suas. Esses lançamentos ficam fora de "gastos" e de "entradas" e aparecem à parte no painel. Por isso o que foi para a aplicação conta dentro do "sobrou".
- **Gasto fixo:** mesma descrição (sem diferença de maiúscula ou acento), mesmo valor, uma vez por mês, por 3 meses seguidos ou mais. Se o preço muda (reajuste), a série se quebra em duas. Contas que variam um pouco todo mês, como luz e água, não entram nessa lista.
- **Maiores gastos:** tiram os fixos (mesma descrição e valor em 3 meses ou mais), senão o aluguel ocuparia a lista inteira.
- **Média por categoria:** divide pelo número de meses do extrato, contando os meses em que a categoria não apareceu.
- **Linhas repetidas** (mesma data, descrição e valor) são mantidas: duas compras iguais no mesmo dia acontecem. O script só avisa quantas são.

## Conclusões do exemplo

Números gerados pelo `analise.py` com o extrato fictício (também em `resultados/conclusoes.md`):

<!-- CONCLUSOES:INICIO -->
1. Saldo do período: em 12 meses entraram R$ 85.589,14 e foram gastos R$ 77.932,37. Sobraram R$ 7.656,77, ou 8,9% do que entrou. Desse valor, R$ 3.600,00 saíram da conta para o que está marcado como Ignorar (aplicação, por exemplo).
2. Para onde vai o dinheiro: Moradia é a maior categoria, com 25,7% dos gastos (R$ 1.670,00 por mês). Moradia, Mercado, Transporte somam 57,0%.
3. Meses: nov/26 teve o maior gasto (R$ 8.065,21). O pior saldo foi em jul/26 (-R$ 1.485,67) e o melhor em nov/26 (R$ 1.835,70). Meses em que saiu mais do que entrou: 2 (jan/26, jul/26).
4. Gastos fixos: 9 cobranças se repetem todo mês com o mesmo valor e continuam ativas, somando R$ 2.069,39 por mês (R$ 24.832,68 em 12 meses). Uma outra parou de aparecer antes do último mês.
5. Sem categoria: 6,2% dos gastos (R$ 4.844,16) não bateram com nenhuma regra, em 13 descrições diferentes. O maior gasto pontual (fora os fixos) foi POUSADA MAR AZUL (R$ 1.240,00, em 14/07/2026).
<!-- CONCLUSOES:FIM -->

![Quanto sobrou em cada mês](graficos/sobrou_por_mes.png)

![Gastos fixos ainda ativos](graficos/recorrentes.png)

## Como rodar

Precisa de Python 3.10 ou mais novo, com pandas e matplotlib:

```
python -m pip install pandas matplotlib
```

O `-I` nos comandos abaixo faz o Python ignorar pacotes instalados só para o seu usuário e o diretório atual (mais seguro ao ler arquivos de fora). Se aparecer "No module named pandas", instale num ambiente virtual (`python -m venv .venv`, ative e rode o pip de novo) ou rode sem o `-I`.

Com o exemplo fictício:

```
python -I gerar_exemplo.py     # só se quiser recriar exemplo/extrato_exemplo.csv
python -I analise.py
```

O comando gera `graficos/`, `resultados/` e `painel.html`.

## Usar com o seu extrato

1. No app ou site do banco, exporte o extrato em CSV (alguns bancos chamam de "exportar para planilha").
2. Crie a pasta `extratos/` dentro do projeto e salve o arquivo lá, por exemplo `extratos/meu_extrato.csv`.
3. Rode:

```
python -I analise.py extratos/meu_extrato.csv
```

O resultado vai para `extratos/relatorio_meu_extrato/` (painel, gráficos e CSVs). Abra o `painel.html` dessa pasta no navegador.

**Formato do arquivo:** uma linha de cabeçalho e três colunas.

| coluna | aceita | exemplo |
|---|---|---|
| `data` | `dd/mm/aaaa`, `aaaa-mm-dd`, `dd/mm/aa` | `05/11/2026` |
| `descricao` | qualquer texto (também aceita o nome `historico` ou `lancamento`) | `PADARIA SAO JOSE` |
| `valor` | negativo = saída, positivo = entrada; vírgula ou ponto nos centavos | `-12,50` |

Exemplo:

```
data;descricao;valor
05/11/2026;SALARIO EMPRESA;6400,00
06/11/2026;PADARIA SAO JOSE;-12,50
08/11/2026;STREAMING FILMES;-39,90
```

Colunas a mais (saldo, documento) são ignoradas. Se o seu banco separa "valor" de "débito/crédito", deixe as saídas negativas antes de rodar.

**Ajustar as categorias:** abra o `categorias.csv` em qualquer editor ou planilha. Cada linha é `palavra_chave,categoria`. Olhe a parte "Sem categoria" do painel, crie as regras que faltam e rode de novo. Para tirar algo das contas (aplicação, transferência entre contas suas), use a categoria `Ignorar`.

**Privacidade:** nunca suba o seu extrato real para o GitHub. A pasta `extratos/` está no `.gitignore`, então o arquivo e o relatório gerado a partir dele ficam fora do Git, desde que fiquem dentro dela. Tudo roda no seu computador; nada é enviado para a internet.

## Ferramentas

SQL (SQLite), Python, pandas, matplotlib, HTML/CSS/JavaScript sem bibliotecas externas (só a fonte vem do Google Fonts).
