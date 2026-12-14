"""
Gastos por categoria a partir do extrato do banco (CSV).

O que faz:
1. Lê o extrato (data, descrição, valor), confere e carrega num banco SQLite em memória.
2. Categoriza cada lançamento com as regras de categorias.csv (sql/00_categorizar.sql).
3. Roda as consultas da pasta sql/ e salva cada resultado em CSV.
4. Mede quanto do gasto mensal já vem comprometido com cobranças fixas, com intervalo
   de confiança por bootstrap, e testa se o gasto variável mudou entre as metades do
   extrato (teste de permutação).
5. Gera gráficos, numeros.json, conclusoes.md e um painel HTML com o resumo de cada mês.

Como rodar:
    python -I analise.py                      (usa o extrato fictício de exemplo/)
    python -I analise.py meu_extrato.csv      (usa o seu extrato)

Com o extrato de exemplo, a saída vai para resultados/, graficos/ e painel.html.
Com o seu extrato, vai tudo para extratos/relatorio_<nome do arquivo>/, pasta que
o .gitignore deixa fora do Git.
"""
import calendar
import csv
import html
import json
import sqlite3
import sys
import unicodedata
from pathlib import Path
from string import Template

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

PASTA = Path(__file__).resolve().parent
SQL = PASTA / "sql"
REGRAS = PASTA / "categorias.csv"
EXEMPLO = PASTA / "exemplo" / "extrato_exemplo.csv"

# cores (paleta validada: azul/laranja para entradas x gastos, azul/vermelho para sobra x falta)
AZUL = "#257de0"
LARANJA = "#f47230"
VERMELHO = "#ec4647"
CINZA = "#8a8a8a"
TINTA = "#191919"
TINTA_2 = "#666666"
GRADE = "#e7e7e7"
MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()

# estatística: semente fixa para o bootstrap e a permutação darem o mesmo resultado sempre
SEMENTE = 1412
REPETICOES = 10_000

# nomes de coluna aceitos (comparados em minúsculas e sem acento)
COLUNAS = {
    "data": ["data", "data lancamento", "data do lancamento", "date"],
    "descricao": ["descricao", "historico", "lancamento", "estabelecimento", "description"],
    "valor": ["valor", "valor (r$)", "valor r$", "amount"],
}

plt.rcParams.update({
    "font.size": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#c2c2c2",
    "axes.titlesize": 13,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.titlepad": 12,
    "text.color": TINTA,
    "axes.labelcolor": TINTA_2,
    "xtick.color": TINTA_2,
    "ytick.color": TINTA_2,
})


# ---------- formatação no padrão brasileiro ----------

def br(valor: float, casas: int = 1) -> str:
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def reais(valor: float, casas: int = 2) -> str:
    sinal = "-" if valor < 0 else ""
    return f"{sinal}R$ {br(abs(valor), casas)}"


def rotulo_mes(mes: str) -> str:
    ano, numero = mes.split("-")
    return f"{MESES[int(numero) - 1]}/{ano[2:]}"


def sem_acento(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in texto if not unicodedata.combining(c))


def para_busca(texto: str) -> str:
    """Maiúsculas, sem acento e com espaços simples: é assim que regra e descrição são comparadas."""
    return " ".join(sem_acento(texto).upper().split())


# ---------- 1. leitura e conferência do extrato ----------

def ler_valor(texto: str) -> float | None:
    """Aceita '-45,90', '-1.234,56', '1234.56', 'R$ -45,90' e '(45,90)'."""
    t = str(texto).strip().replace("R$", "").replace(" ", "").replace(" ", "")
    if not t or t.lower() == "nan":
        return None
    negativo = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    if "," in t and "." in t:
        # o separador que aparece por último é o decimal
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    try:
        valor = float(t)
    except ValueError:
        return None
    return -abs(valor) if negativo else valor


def ler_data(serie: pd.Series) -> pd.Series:
    """Tenta os formatos mais comuns de extrato; o que não casar vira NaT."""
    resultado = pd.Series(pd.NaT, index=serie.index)
    for formato in ["%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%Y", "%d.%m.%Y"]:
        faltando = resultado.isna()
        resultado[faltando] = pd.to_datetime(serie[faltando].str.strip().str[:10],
                                             format=formato, errors="coerce")
    return pd.to_datetime(resultado)


def achar_coluna(colunas: list[str], nome: str) -> str:
    normalizadas = {sem_acento(c).strip().lower(): c for c in colunas}
    for apelido in COLUNAS[nome]:
        if apelido in normalizadas:
            return normalizadas[apelido]
    raise SystemExit(
        f"Não achei a coluna '{nome}' no extrato. Colunas encontradas: {', '.join(colunas)}.\n"
        "O arquivo precisa ter as colunas data, descricao e valor (veja o README).")


def ler_extrato(caminho: Path) -> pd.DataFrame:
    if not caminho.exists():
        raise SystemExit(f"Arquivo não encontrado: {caminho}")
    bruto = caminho.read_bytes()
    texto = None
    for codificacao in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = bruto.decode(codificacao)
            break
        except UnicodeDecodeError:
            continue
    try:
        separador = csv.Sniffer().sniff(texto[:5000], delimiters=";,\t").delimiter
    except csv.Error:
        separador = ";"

    df = pd.read_csv(caminho, sep=separador, dtype=str, encoding=codificacao,
                     keep_default_na=False)
    df = df.rename(columns={
        achar_coluna(list(df.columns), "data"): "data",
        achar_coluna(list(df.columns), "descricao"): "descricao",
        achar_coluna(list(df.columns), "valor"): "valor",
    })[["data", "descricao", "valor"]]

    print("Conferência do extrato")
    print(f"  arquivo: {caminho.name} (separador '{separador}', {codificacao})")
    print(f"  linhas lidas: {br(len(df), 0)}")
    df["data"] = ler_data(df["data"])
    df["valor"] = df["valor"].map(ler_valor)
    df["descricao"] = df["descricao"].str.strip()

    data_ruim = df["data"].isna()
    valor_ruim = df["valor"].isna()
    if data_ruim.any() or valor_ruim.any():
        print(f"  descartadas: {int(data_ruim.sum())} com data inválida, "
              f"{int(valor_ruim.sum())} com valor inválido "
              "(ex.: linhas de saldo ou rodapé do banco)")
    df = df[~data_ruim & ~valor_ruim]
    zerados = int((df["valor"] == 0).sum())
    if zerados:
        print(f"  descartadas: {zerados} com valor zero")
    df = df[df["valor"] != 0].copy()
    if df.empty:
        raise SystemExit("Nenhuma linha válida no extrato.")

    repetidas = int(df.duplicated().sum())
    print(f"  linhas válidas: {br(len(df), 0)}, de {df['data'].min():%d/%m/%Y} "
          f"a {df['data'].max():%d/%m/%Y}")
    print(f"  linhas idênticas (mesma data, descrição e valor): {repetidas} "
          "(mantidas: duas compras iguais no mesmo dia acontecem)")
    print(f"  entradas: {int((df['valor'] > 0).sum())}, saídas: {int((df['valor'] < 0).sum())}")
    return df.sort_values("data").reset_index(drop=True)


def meses_parciais(df: pd.DataFrame) -> list[str]:
    """Primeiro ou último mês que o extrato só cobre em parte (começa depois do dia 3
    ou termina antes de 3 dias do fim do mês)."""
    parciais = []
    inicio, fim = df["data"].min(), df["data"].max()
    if inicio.day > 3:
        parciais.append(inicio.strftime("%Y-%m"))
    if fim.day < calendar.monthrange(fim.year, fim.month)[1] - 3:
        parciais.append(fim.strftime("%Y-%m"))
    return sorted(set(parciais))


def ler_regras() -> pd.DataFrame:
    regras = pd.read_csv(REGRAS, dtype=str, encoding="utf-8-sig").fillna("")
    regras.columns = [sem_acento(c).strip().lower() for c in regras.columns]
    regras["palavra_chave"] = regras["palavra_chave"].map(para_busca)
    regras["categoria"] = regras["categoria"].str.strip()
    regras = regras[(regras["palavra_chave"] != "") & (regras["categoria"] != "")]
    regras["ordem"] = range(1, len(regras) + 1)
    # % e _ são curingas no LIKE; aqui viram texto comum
    regras["palavra_chave_like"] = (regras["palavra_chave"].str.replace("\\", "\\\\", regex=False)
                                    .str.replace("%", "\\%", regex=False)
                                    .str.replace("_", "\\_", regex=False))
    repetidas = regras[regras.duplicated("palavra_chave", keep=False)]
    if len(repetidas):
        print("  aviso: palavras-chave repetidas em categorias.csv (vale a primeira): "
              + ", ".join(sorted(set(repetidas["palavra_chave"]))))
    print(f"  regras de categoria: {len(regras)} palavras-chave, "
          f"{regras['categoria'].nunique()} categorias")
    return regras


# ---------- 2. banco e consultas ----------

def montar_banco(df: pd.DataFrame, regras: pd.DataFrame) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    transacoes = pd.DataFrame({
        "id": range(1, len(df) + 1),
        "data": df["data"].dt.strftime("%Y-%m-%d"),
        "mes": df["data"].dt.strftime("%Y-%m"),
        "descricao": df["descricao"],
        "descricao_busca": df["descricao"].map(para_busca),
        "valor": df["valor"].round(2),
    })
    transacoes.to_sql("transacoes", con, index=False)
    regras[["palavra_chave", "palavra_chave_like", "categoria", "ordem"]].to_sql(
        "regras", con, index=False)
    con.executescript((SQL / "00_categorizar.sql").read_text(encoding="utf-8"))
    return con


def rodar_consultas(con: sqlite3.Connection, destino: Path) -> dict[str, pd.DataFrame]:
    destino.mkdir(parents=True, exist_ok=True)
    resultados = {}
    for arquivo in sorted(SQL.glob("*.sql")):
        if arquivo.stem.startswith("00_"):
            continue
        df = pd.read_sql_query(arquivo.read_text(encoding="utf-8"), con)
        df.to_csv(destino / f"{arquivo.stem}.csv", index=False, encoding="utf-8-sig")
        resultados[arquivo.stem] = df
        print(f"\n{arquivo.name}\n{df.head(20).to_string(index=False)}")
    resultados["lancamentos"] = pd.read_sql_query(
        "SELECT * FROM lancamentos ORDER BY data, id", con)
    return resultados


# ---------- 3. gráficos ----------

def formato_reais(v: float, _pos: object = None) -> str:
    return reais(v, 0)


def salvar(fig: plt.Figure, pasta: Path, nome: str) -> None:
    fig.tight_layout()
    fig.savefig(pasta / nome, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def grafico_categorias(df: pd.DataFrame, pasta: Path) -> None:
    df = df.iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, 0.42 * len(df) + 1.2))
    cores = [CINZA if c == "Sem categoria" else LARANJA for c in df["categoria"]]
    ax.barh(df["categoria"], df["media_mensal"], color=cores, height=0.68)
    for y, (media, pct) in enumerate(zip(df["media_mensal"], df["pct_do_total"])):
        ax.text(media, y, f"  {reais(media, 0)}/mês ({br(pct)}%)", va="center", fontsize=10,
                parse_math=False)
    ax.set_xlim(0, df["media_mensal"].max() * 1.45)
    ax.xaxis.set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.set_title("Gasto médio por mês em cada categoria")
    salvar(fig, pasta, "gastos_por_categoria.png")


def grafico_entradas_gastos(df: pd.DataFrame, pasta: Path) -> None:
    fig, ax = plt.subplots(figsize=(11, 4.2))
    x = range(len(df))
    largura = 0.38
    ax.bar([i - largura / 2 for i in x], df["entradas"], width=largura - 0.02,
           color=AZUL, label="Entrou")
    ax.bar([i + largura / 2 for i in x], df["gastos"], width=largura - 0.02,
           color=LARANJA, label="Gastou")
    ax.set_xticks(list(x))
    ax.set_xticklabels([rotulo_mes(m) for m in df["mes"]])
    ax.yaxis.set_major_formatter(FuncFormatter(formato_reais))
    ax.grid(axis="y", color=GRADE)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper left", ncol=2)
    ax.set_ylim(0, max(df["entradas"].max(), df["gastos"].max()) * 1.18)
    ax.set_title("Quanto entrou e quanto foi gasto em cada mês")
    salvar(fig, pasta, "entradas_e_gastos.png")


def grafico_sobrou(df: pd.DataFrame, pasta: Path) -> None:
    fig, ax = plt.subplots(figsize=(11, 3.8))
    cores = [AZUL if v >= 0 else VERMELHO for v in df["sobrou"]]
    ax.bar(range(len(df)), df["sobrou"], color=cores, width=0.62)
    for i, v in enumerate(df["sobrou"]):
        ax.text(i, v, reais(v, 0), ha="center", va="bottom" if v >= 0 else "top",
                fontsize=9, color=TINTA, parse_math=False)
    ax.axhline(0, color="#c2c2c2", linewidth=1)
    ax.set_xticks(range(len(df)))
    ax.set_xticklabels([rotulo_mes(m) for m in df["mes"]])
    ax.yaxis.set_major_formatter(FuncFormatter(formato_reais))
    ax.grid(axis="y", color=GRADE)
    ax.set_axisbelow(True)
    topo = max(df["sobrou"].max(), 0)
    fundo = min(df["sobrou"].min(), 0)
    folga = (topo - fundo) * 0.15
    ax.set_ylim(fundo - folga, topo + folga)
    ax.set_title("Quanto sobrou em cada mês (entradas menos gastos)")
    salvar(fig, pasta, "sobrou_por_mes.png")


def grafico_recorrentes(df: pd.DataFrame, pasta: Path) -> None:
    df = df[df["ativa"] == 1].sort_values("valor_mensal")
    if df.empty:
        return
    fig, ax = plt.subplots(figsize=(9, 0.42 * len(df) + 1.2))
    ax.barh(df["descricao"], df["valor_mensal"], color=LARANJA, height=0.65)
    for y, (v, anual) in enumerate(zip(df["valor_mensal"], df["custo_em_12_meses"])):
        ax.text(v, y, f"  {reais(v)}/mês  ({reais(anual, 0)} em 12 meses)", va="center",
                fontsize=10, parse_math=False)
    ax.set_xlim(0, df["valor_mensal"].max() * 1.9)
    ax.xaxis.set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.set_title("Gastos que se repetem todo mês com o mesmo valor (ainda ativos)")
    salvar(fig, pasta, "recorrentes.png")


# ---------- 4. estatística ----------

def estatistica(com: pd.DataFrame) -> dict:
    """Intervalo de 95% por bootstrap para a fatia fixa do gasto mensal e para o gasto
    variável médio, e teste de permutação comparando o gasto variável da primeira metade
    dos meses com o da segunda. Cada mês conta como uma observação."""
    n = len(com)
    pct = com["pct_fixo"].to_numpy(float)
    var = com["variaveis"].to_numpy(float)
    rng = np.random.default_rng(SEMENTE)
    e = {"n_meses": n, "repeticoes": REPETICOES, "semente": SEMENTE,
         "pct_fixo_medio": float(pct.mean()),
         "pct_fixo_min": float(pct.min()), "pct_fixo_max": float(pct.max()),
         "pct_fixo_mes_min": com["mes"].iloc[int(pct.argmin())],
         "pct_fixo_mes_max": com["mes"].iloc[int(pct.argmax())],
         "pct_fixo_ponderado": float(100 * com["fixos"].sum() / com["gastos"].sum()),
         "variaveis_media": float(var.mean()),
         "fixos_media": float(com["fixos"].mean()),
         "fixos_min": float(com["fixos"].min()), "fixos_max": float(com["fixos"].max())}
    if n < 3:
        return e
    amostras = rng.integers(0, n, size=(REPETICOES, n))
    e["pct_fixo_ic"] = [float(v) for v in np.percentile(pct[amostras].mean(axis=1), [2.5, 97.5])]
    e["variaveis_ic"] = [float(v) for v in np.percentile(var[amostras].mean(axis=1), [2.5, 97.5])]
    if n < 6:
        return e
    meio = n // 2
    a, b = var[:meio], var[meio:]
    dif = float(b.mean() - a.mean())
    difs_perm = np.empty(REPETICOES)
    for i in range(REPETICOES):
        p = rng.permutation(var)
        difs_perm[i] = p[meio:].mean() - p[:meio].mean()
    p_valor = (np.sum(np.abs(difs_perm) >= abs(dif)) + 1) / (REPETICOES + 1)
    boot_a = a[rng.integers(0, len(a), size=(REPETICOES, len(a)))].mean(axis=1)
    boot_b = b[rng.integers(0, len(b), size=(REPETICOES, len(b)))].mean(axis=1)
    e.update({
        "metade_1": [com["mes"].iloc[0], com["mes"].iloc[meio - 1]],
        "metade_2": [com["mes"].iloc[meio], com["mes"].iloc[-1]],
        "variaveis_media_1": float(a.mean()),
        "variaveis_media_2": float(b.mean()),
        "dif_metades": dif,
        "dif_metades_ic": [float(v) for v in np.percentile(boot_b - boot_a, [2.5, 97.5])],
        "p_valor": float(p_valor),
    })
    return e


def texto_estatistica(e: dict) -> dict:
    """Versão formatada (padrão brasileiro) dos números de estatistica()."""
    t = {
        "pct_fixo_medio": br(e["pct_fixo_medio"]),
        "pct_fixo_min": br(e["pct_fixo_min"]),
        "pct_fixo_max": br(e["pct_fixo_max"]),
        "pct_fixo_mes_min": rotulo_mes(e["pct_fixo_mes_min"]),
        "pct_fixo_mes_max": rotulo_mes(e["pct_fixo_mes_max"]),
        "pct_fixo_ponderado": br(e["pct_fixo_ponderado"]),
        "variaveis_media": reais(e["variaveis_media"]),
        "fixos_media": reais(e["fixos_media"]),
        "fixos_min": reais(e["fixos_min"]),
        "fixos_max": reais(e["fixos_max"]),
        "repeticoes": br(e["repeticoes"], 0),
    }
    if "pct_fixo_ic" in e:
        t["pct_fixo_ic_min"], t["pct_fixo_ic_max"] = (br(v) for v in e["pct_fixo_ic"])
        t["variaveis_ic_min"], t["variaveis_ic_max"] = (reais(v) for v in e["variaveis_ic"])
    if "p_valor" in e:
        t.update({
            "metade_1": f"{rotulo_mes(e['metade_1'][0])} a {rotulo_mes(e['metade_1'][1])}",
            "metade_2": f"{rotulo_mes(e['metade_2'][0])} a {rotulo_mes(e['metade_2'][1])}",
            "variaveis_media_1": reais(e["variaveis_media_1"]),
            "variaveis_media_2": reais(e["variaveis_media_2"]),
            "dif_metades": reais(e["dif_metades"]),
            "dif_metades_ic_min": reais(e["dif_metades_ic"][0]),
            "dif_metades_ic_max": reais(e["dif_metades_ic"][1]),
            "p_valor": br(e["p_valor"], 2) if e["p_valor"] >= 0.01 else "< 0,01",
        })
    return t


# ---------- 5. números e conclusões ----------

def calcular_numeros(r: dict[str, pd.DataFrame], parciais: list[str],
                     te: dict) -> tuple[dict, list[str]]:
    cat = r["01_gasto_por_categoria"]
    res = r["03_resumo_mensal"]
    rec = r["04_recorrentes"]
    top = r["05_maiores_gastos"]
    sem = r["06_sem_categoria"]

    entradas = res["entradas"].sum()
    gastos = res["gastos"].sum()
    sobrou = res["sobrou"].sum()
    n_meses = len(res)
    cat_real = cat[cat["categoria"] != "Sem categoria"]
    lider = cat_real.iloc[0]
    sem_cat = cat[cat["categoria"] == "Sem categoria"]
    pct_sem = float(sem_cat["pct_do_total"].sum())
    ativas = rec[rec["ativa"] == 1]
    vermelho = res[res["sobrou"] < 0]
    pior = res.loc[res["sobrou"].idxmin()]
    melhor = res.loc[res["sobrou"].idxmax()]
    mais_gasto = res.loc[res["gastos"].idxmax()]
    maior = top.iloc[0]

    t = {
        "periodo": f"{rotulo_mes(res['mes'].iloc[0])} a {rotulo_mes(res['mes'].iloc[-1])}",
        "meses": n_meses,
        "lancamentos": br(len(r["lancamentos"]), 0),
        "entradas": reais(entradas),
        "gastos": reais(gastos),
        "sobrou": reais(sobrou),
        "pct_sobrou": br(100 * sobrou / entradas) if entradas else "0,0",
        "gasto_medio_mes": reais(gastos / n_meses),
        "fora_das_contas": reais(res["fora_das_contas"].sum()),
        "cat_lider": lider["categoria"],
        "cat_lider_pct": br(lider["pct_do_total"]),
        "cat_lider_media": reais(lider["media_mensal"]),
        "top3_cat": ", ".join(cat_real["categoria"].head(3)),
        "top3_cat_pct": br(cat_real["pct_do_total"].head(3).sum()),
        "meses_no_vermelho": len(vermelho),
        "meses_vermelho_lista": ", ".join(rotulo_mes(m) for m in vermelho["mes"]) or "nenhum",
        "pior_mes": rotulo_mes(pior["mes"]),
        "pior_mes_sobrou": reais(pior["sobrou"]),
        "melhor_mes": rotulo_mes(melhor["mes"]),
        "melhor_mes_sobrou": reais(melhor["sobrou"]),
        "mes_mais_gasto": rotulo_mes(mais_gasto["mes"]),
        "mes_mais_gasto_valor": reais(mais_gasto["gastos"]),
        "recorrentes_ativas": len(ativas),
        "recorrentes_mes": reais(ativas["valor_mensal"].sum()),
        "recorrentes_12m": reais(ativas["custo_em_12_meses"].sum()),
        "recorrentes_canceladas": int((rec["ativa"] == 0).sum()),
        "maior_gasto": maior["descricao"],
        "maior_gasto_valor": reais(maior["valor"]),
        "maior_gasto_data": pd.to_datetime(maior["data"]).strftime("%d/%m/%Y"),
        "pct_sem_categoria": br(pct_sem),
        "sem_categoria_valor": reais(float(sem_cat["total"].sum())),
        "sem_categoria_descricoes": len(sem),
        "meses_parciais": ", ".join(rotulo_mes(m) for m in parciais) or "nenhum",
    }
    t.update({f"est_{k}": v for k, v in te.items()})

    if sobrou >= 0:
        saldo = f"Sobraram {t['sobrou']}, ou {t['pct_sobrou']}% do que entrou."
        if res["fora_das_contas"].sum() > 0:
            saldo += (f" Desse valor, {t['fora_das_contas']} saíram da conta para o que está"
                      " marcado como Ignorar (aplicação, por exemplo).")
    else:
        saldo = f"Faltaram {reais(-sobrou)}: os gastos passaram as entradas."
    canceladas = t["recorrentes_canceladas"]
    if canceladas == 0:
        texto_canceladas = "Nenhuma parou de aparecer antes do último mês."
    elif canceladas == 1:
        texto_canceladas = "Uma outra parou de aparecer antes do último mês."
    else:
        texto_canceladas = f"Outras {canceladas} pararam de aparecer antes do último mês."
    vermelho_txt = (f"{t['meses_no_vermelho']} ({t['meses_vermelho_lista']})"
                    if t["meses_no_vermelho"] else "nenhum")

    conclusoes = [
        f"Em {n_meses} meses entraram {t['entradas']} e foram gastos "
        f"{t['gastos']}. {saldo}",
        f"{t['cat_lider']} é a maior categoria, com "
        f"{t['cat_lider_pct']}% dos gastos ({t['cat_lider_media']} por mês). "
        f"{t['top3_cat']} somam {t['top3_cat_pct']}%.",
        f"{t['mes_mais_gasto'].capitalize()} teve o maior gasto ({t['mes_mais_gasto_valor']}). "
        f"O pior saldo foi em {t['pior_mes']} ({t['pior_mes_sobrou']}) e o melhor em "
        f"{t['melhor_mes']} ({t['melhor_mes_sobrou']}). Meses em que saiu mais do que "
        f"entrou: {vermelho_txt}.",
        f"{t['recorrentes_ativas']} cobranças se repetem todo mês com o mesmo "
        f"valor e continuam ativas, somando {t['recorrentes_mes']} por mês "
        f"({t['recorrentes_12m']} em 12 meses). {texto_canceladas}",
        f"Ficaram sem categoria {t['pct_sem_categoria']}% dos gastos ({t['sem_categoria_valor']})"
        f", que não bateram com nenhuma regra, em {t['sem_categoria_descricoes']} descrições "
        "diferentes. O maior gasto pontual (fora os fixos) foi "
        f"{t['maior_gasto']} ({t['maior_gasto_valor']}, em {t['maior_gasto_data']}).",
    ]
    if "pct_fixo_ic_min" in te:
        conclusoes.insert(0,
            f"Em média, {te['pct_fixo_medio']}% do gasto de cada mês foi para cobranças fixas "
            f"(intervalo de 95%: {te['pct_fixo_ic_min']}% a {te['pct_fixo_ic_max']}%), "
            f"de {te['pct_fixo_min']}% em {te['pct_fixo_mes_min']} a {te['pct_fixo_max']}% "
            f"em {te['pct_fixo_mes_max']}. O gasto variável ficou em {te['variaveis_media']} "
            f"por mês ({te['variaveis_ic_min']} a {te['variaveis_ic_max']}).")
    if "p_valor" in te:
        conclusoes.append(
            f"O gasto variável médio foi de {te['variaveis_media_1']} ({te['metade_1']}) para "
            f"{te['variaveis_media_2']} ({te['metade_2']}), diferença de {te['dif_metades']} "
            f"(intervalo de 95%: {te['dif_metades_ic_min']} a {te['dif_metades_ic_max']}; "
            f"p = {te['p_valor']} no teste de permutação). Com {t['meses']} meses, o teste "
            "só pegaria uma mudança grande.")
    return t, conclusoes


# ---------- 6. painel ----------

def dados_painel(r: dict[str, pd.DataFrame], t: dict, conclusoes: list[str],
                 parciais: list[str], exemplo: bool) -> dict:
    """Tudo o que o painel desenha: os CSVs de resultados/, os números de numeros.json
    e os gastos lançamento a lançamento (para a busca e o filtro por categoria)."""
    lanc = r["lancamentos"]
    res = r["03_resumo_mensal"]
    por_mes = r["02_gasto_categoria_mes"]
    cat = r["01_gasto_por_categoria"]
    gastos = lanc[(lanc["tipo"] == "saida") & (lanc["categoria"] != "Ignorar")].copy()
    gastos["gasto"] = -gastos["valor"]
    gastos["categoria"] = gastos["categoria"].fillna("Sem categoria")
    # mesma regra de "pontual" de sql/05_maiores_gastos.sql: fixo = se repete em 3+ meses
    meses_por_par = gastos.groupby(["descricao_busca", "valor"])["mes"].transform("nunique")
    gastos["fixo"] = (meses_por_par >= 3).astype(int)

    meses = []
    for _, linha in res.iterrows():
        m = linha["mes"]
        cats = por_mes[por_mes["mes"] == m]
        meses.append({
            "mes": m,
            "rotulo": rotulo_mes(m),
            "parcial": m in parciais,
            "entradas": float(linha["entradas"]),
            "gastos": float(linha["gastos"]),
            "sobrou": float(linha["sobrou"]),
            "fora": float(linha["fora_das_contas"]),
            "categorias": {c: float(v) for c, v in zip(cats["categoria"], cats["gasto"])},
        })
    return {
        "exemplo": exemplo,
        "periodo": t["periodo"],
        "meses": meses,
        "categorias": cat.to_dict(orient="records"),
        "recorrentes": r["04_recorrentes"].to_dict(orient="records"),
        "sem_categoria": r["06_sem_categoria"].to_dict(orient="records"),
        "gastos": [[d, desc, c, round(float(v), 2), int(f)] for d, desc, c, v, f in
                   gastos[["data", "descricao", "categoria", "gasto", "fixo"]]
                   .itertuples(index=False)],
        "texto": t,
        "conclusoes": conclusoes,
    }


def respostas_curtas(t: dict) -> dict[str, str]:
    """A resposta de cada pergunta do painel em uma frase, só com números de numeros.json."""
    if t["sobrou"].startswith("-"):
        saldo = f"Faltaram {t['sobrou'][1:]} em {t['meses']} meses: os gastos passaram as entradas."
    else:
        saldo = (f"Sobraram {t['sobrou']} em {t['meses']} meses, "
                 f"{t['pct_sobrou']}% de tudo o que entrou.")
    if t["meses_no_vermelho"]:
        meses = (f"Em {t['meses_no_vermelho']} dos {t['meses']} meses ({t['meses_vermelho_lista']}) "
                 f"saiu mais do que entrou; o pior foi {t['pior_mes']}, com {t['pior_mes_sobrou']}.")
    else:
        meses = f"Em nenhum dos {t['meses']} meses saiu mais do que entrou."
    return {
        "saldo": saldo,
        "categorias": (f"{t['cat_lider']} fica com {t['cat_lider_pct']}% dos gastos, e as três "
                       f"maiores categorias ({t['top3_cat']}) somam {t['top3_cat_pct']}%."),
        "meses": meses,
        "maiores": (f"Fora as contas fixas, o maior gasto foi {t['maior_gasto']}: "
                    f"{t['maior_gasto_valor']} em {t['maior_gasto_data']}."),
        "fixos": (f"{t['recorrentes_ativas']} cobranças fixas ativas somam {t['recorrentes_mes']} "
                  f"por mês, ou {t['recorrentes_12m']} em 12 meses."),
        "sem": (f"{t['pct_sem_categoria']}% dos gastos ({t['sem_categoria_valor']}) não bateram "
                f"com nenhuma regra, em {t['sem_categoria_descricoes']} descrições diferentes."),
    }


def gerar_painel(dados: dict, destino: Path, com: pd.DataFrame) -> None:
    """Preenche painel_modelo.html. Os números do período já vão escritos no HTML (a página
    funciona sem JavaScript); o JavaScript usa o JSON embutido para os filtros e gráficos."""
    modelo = Template((PASTA / "painel_modelo.html").read_text(encoding="utf-8"))
    # o JSON vai dentro de <script>; "</" escapado impede fechar a tag por engano
    json_seguro = json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")
    t = dados["texto"]
    campos = {k: html.escape(str(v)) for k, v in t.items()}
    # o "word joiner" (U+2060) depois do sinal de menos impede quebrar a linha em "-|R$"
    campos.update({f"r_{k}": html.escape(v).replace("-R$", "-⁠R$")
                   for k, v in respostas_curtas(t).items()})
    for chave in ("pct_fixo_ic_min", "pct_fixo_ic_max"):
        campos.setdefault(f"est_{chave}", "n/d")
    if "est_pct_fixo_ic_min" in t:
        r_comp = (f"Em média, {t['est_pct_fixo_medio']}% do gasto de cada mês foi para cobranças "
                  f"fixas, de {t['est_pct_fixo_min']}% em {t['est_pct_fixo_mes_min']} a "
                  f"{t['est_pct_fixo_max']}% em {t['est_pct_fixo_mes_max']}. As fixas ficaram entre "
                  f"{t['est_fixos_min']} e {t['est_fixos_max']} por mês, então a fatia sobe e "
                  f"desce com o gasto variável, que teve média de {t['est_variaveis_media']}.")
    else:
        r_comp = "O extrato tem poucos meses para calcular um intervalo."
    if "est_p_valor" in t:
        r_teste = (f"O gasto variável médio foi de {t['est_variaveis_media_1']} "
                   f"({t['est_metade_1']}) para {t['est_variaveis_media_2']} ({t['est_metade_2']}). "
                   f"O intervalo de 95% da diferença vai de {t['est_dif_metades_ic_min']} a "
                   f"{t['est_dif_metades_ic_max']} e o teste de permutação deu p = "
                   f"{t['est_p_valor']}: com {t['meses']} meses, não dá para dizer que mudou.")
    else:
        r_teste = "Com menos de 6 meses, a comparação entre as metades do extrato não é feita."
    com_linhas = []
    for linha in com.itertuples(index=False):
        dif = linha.variaveis_vs_mes_anterior
        com_linhas.append(
            f"<tr><td>{html.escape(rotulo_mes(linha.mes))}</td>"
            f"<td class=\"n col-cat\">{reais(linha.gastos)}</td>"
            f"<td class=\"n\">{reais(linha.fixos)}</td>"
            f"<td class=\"n\"><span class=\"fatia\" style=\"--p:{linha.pct_fixo:.2f}\" "
            f"aria-hidden=\"true\"></span>{br(linha.pct_fixo)}%</td>"
            f"<td class=\"n\">{reais(linha.variaveis)}</td>"
            f"<td class=\"n col-cat\">{'' if pd.isna(dif) else reais(dif).replace('-R$', '-⁠R$')}</td>"
            f"<td class=\"n col-cat\">{reais(linha.variaveis_media_3m)}</td></tr>")
    extenso = {6: "Seis", 7: "Sete", 8: "Oito"}
    n_consultas = len([a for a in SQL.glob("*.sql") if not a.stem.startswith("00_")])
    campos.update(
        abertura_resumo=html.escape(
            f"Antes de qualquer compra do dia a dia, aluguel, condomínio, internet e assinaturas "
            f"já levam uma parte do mês. Esta página separa o extrato "
            f"({t['periodo']}, {t['lancamentos']} lançamentos) em categorias com SQL e mede "
            f"essa parte. Escolha um mês ou uma categoria e os números de baixo mudam junto."),
        r_comprometido=html.escape(r_comp).replace("R$ ", "R$\u00a0"),
        r_teste=html.escape(r_teste).replace("R$ ", "R$\u00a0"),
        com_html="\n".join(com_linhas),
        n_conclusoes=len(dados["conclusoes"]),
        n_consultas_extenso=extenso.get(n_consultas, str(n_consultas)),
        dados=json_seguro,
        titulo="Dados fictícios" if dados["exemplo"] else "Meu extrato",
        n_consultas=n_consultas,
        conclusoes_html="\n".join(f"<li>{html.escape(c)}</li>" for c in dados["conclusoes"]),
        sobrou_classe=" neg" if t["sobrou"].startswith("-") else "",
        sobrou_ctx=(f"<b>{campos['pct_sobrou']}%</b> do que entrou."
                    + (f" Inclui {campos['fora_das_contas']} que foram para aplicação."
                       if t["fora_das_contas"] != reais(0) else "")),
        sem_html="\n".join(
            f"<tr><td class=\"desc\">{html.escape(s['descricao'])}</td>"
            f"<td class=\"n\">{s['lancamentos']}</td>"
            f"<td class=\"n\">{html.escape(reais(s['total']))}</td><td class=\"so-js\"></td></tr>"
            for s in dados["sem_categoria"]),
        selo=("O extrato foi gerado pelo gerar_exemplo.py, com "
              "estabelecimentos inventados e valores sorteados. Nenhum lançamento é de uma "
              "pessoa real." if dados["exemplo"] else
              "Relatório do seu extrato. Este arquivo fica só no seu computador: "
              "não suba para a internet."),
        fonte=(f"Extrato fictício <code>exemplo/extrato_exemplo.csv</code>, criado pelo "
               f"<code>gerar_exemplo.py</code> com semente fixa: {campos['lancamentos']} "
               f"lançamentos de {campos['periodo']}. Como os dados são gerados pelo próprio "
               "projeto, não há licença de terceiros envolvida." if dados["exemplo"] else
               f"Seu extrato: {campos['lancamentos']} lançamentos de {campos['periodo']}."),
    )
    destino.write_text(modelo.substitute(campos), encoding="utf-8")


# ---------- principal ----------

def main() -> None:
    if len(sys.argv) > 2:
        raise SystemExit("Uso: python -I analise.py [caminho_do_extrato.csv]")
    exemplo = len(sys.argv) == 1
    if exemplo:
        caminho = EXEMPLO
        if not caminho.exists():
            raise SystemExit("Extrato de exemplo não encontrado. Rode antes: python -I gerar_exemplo.py")
        saida = PASTA
    else:
        caminho = Path(sys.argv[1]).expanduser().resolve()
        # extrato real: tudo dentro de extratos/, que o .gitignore deixa fora do Git
        saida = PASTA / "extratos" / f"relatorio_{caminho.stem}"
    resultados_dir = saida / "resultados"
    graficos_dir = saida / "graficos"
    graficos_dir.mkdir(parents=True, exist_ok=True)

    df = ler_extrato(caminho)
    parciais = meses_parciais(df)
    if parciais:
        print("  aviso: meses cobertos só em parte pelo extrato: "
              + ", ".join(rotulo_mes(m) for m in parciais))
    regras = ler_regras()
    con = montar_banco(df, regras)
    r = rodar_consultas(con, resultados_dir)
    con.close()

    grafico_categorias(r["01_gasto_por_categoria"], graficos_dir)
    grafico_entradas_gastos(r["03_resumo_mensal"], graficos_dir)
    grafico_sobrou(r["03_resumo_mensal"], graficos_dir)
    grafico_recorrentes(r["04_recorrentes"], graficos_dir)

    est = estatistica(r["07_comprometido_por_mes"])
    t, conclusoes = calcular_numeros(r, parciais, texto_estatistica(est))
    (resultados_dir / "numeros.json").write_text(
        json.dumps({"texto": t, "estatistica": est, "conclusoes": conclusoes},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")
    (resultados_dir / "conclusoes.md").write_text(
        "\n".join(f"{i}. {c}" for i, c in enumerate(conclusoes, start=1)) + "\n",
        encoding="utf-8")
    painel = saida / "painel.html"
    gerar_painel(dados_painel(r, t, conclusoes, parciais, exemplo), painel,
                 r["07_comprometido_por_mes"])

    print("\nConclusões")
    for i, c in enumerate(conclusoes, start=1):
        print(f"  {i}. {c}")
    print(f"\nPronto. Abra o painel no navegador: {painel}")


if __name__ == "__main__":
    main()
