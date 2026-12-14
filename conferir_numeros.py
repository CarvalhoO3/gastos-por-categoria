"""
Confere se cada número escrito em README.md, README.en.md e linkedin.txt (se existir)
aparece em algum arquivo de resultados/ (numeros.json ou os CSVs).

Ignora blocos de código, datas, meses (dez/25), anos e alguns números de método
listados em METODO (3 meses seguidos, 95%, 10.000 reamostragens etc.).

Como rodar:  python -I conferir_numeros.py      (sai com código 1 se algo não bater)
"""
import csv
import json
import re
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent
RESULTADOS = PASTA / "resultados"
# números de método ou de instrução, que não são resultado da análise
METODO = {2.5, 3, 5, 10, 12, 15, 95, 97.5, 10000, 2025, 2026}

PT = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?")
EN = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")


def numero(token: str, idioma: str) -> float:
    if idioma == "pt":
        return float(token.replace(".", "").replace(",", "."))
    return float(token.replace(",", ""))


def referencias() -> set[float]:
    ref: set[float] = set()

    def juntar(valor) -> None:
        if isinstance(valor, bool):
            return
        if isinstance(valor, (int, float)):
            ref.add(abs(float(valor)))
        elif isinstance(valor, str):
            for t in PT.findall(valor):
                ref.add(numero(t, "pt"))
        elif isinstance(valor, dict):
            for v in valor.values():
                juntar(v)
        elif isinstance(valor, list):
            for v in valor:
                juntar(v)

    juntar(json.loads((RESULTADOS / "numeros.json").read_text(encoding="utf-8")))
    for arquivo in RESULTADOS.glob("*.csv"):
        with arquivo.open(encoding="utf-8-sig") as f:
            for linha in csv.DictReader(f):
                for v in linha.values():
                    try:
                        ref.add(abs(float(v)))
                    except (TypeError, ValueError):
                        juntar(v)
    return ref


def bate(valor: float, casas: int, ref: set[float]) -> bool:
    return any(round(r, casas) == round(valor, casas) for r in ref)


def conferir(caminho: Path, idioma: str, ref: set[float]) -> list[str]:
    texto = caminho.read_text(encoding="utf-8")
    texto = re.sub(r"```.*?```", " ", texto, flags=re.S)
    texto = re.sub(r"`[^`]*`", " ", texto)
    texto = re.sub(r"\(https?://[^)]*\)|https?://\S+|\]\([^)]*\)", " ", texto)
    texto = re.sub(r"\d{1,2}/\d{1,2}/\d{2,4}", " ", texto)             # datas
    texto = re.sub(r"[A-Za-z]{3}/\d{2}\b", " ", texto)                 # dez/25
    texto = re.sub(r"\b(?:\d{2}|0[0-7])_\w+", " ", texto)               # nomes de arquivo
    texto = re.sub(r"Python \d+\.\d+", " ", texto)
    padrao = PT if idioma == "pt" else EN
    soltos = []
    for token in padrao.findall(texto):
        valor = numero(token, idioma)
        sep = "," if idioma == "pt" else "."
        casas = len(token.split(sep)[1]) if sep in token else 0
        if valor in METODO or bate(valor, casas, ref):
            continue
        # contagens pequenas (13º salário, "3 ou 4 bancos") passam se forem inteiros <= 13
        if casas == 0 and valor <= 13:
            continue
        soltos.append(token)
    return soltos


def main() -> None:
    ref = referencias()
    alvos = [(PASTA / "README.md", "pt"), (PASTA / "README.en.md", "en"),
             (PASTA / "linkedin.txt", "pt")]
    erro = False
    for caminho, idioma in alvos:
        if not caminho.exists():
            continue
        soltos = conferir(caminho, idioma, ref)
        if soltos:
            erro = True
            print(f"{caminho.name}: números sem origem em resultados/: {', '.join(soltos)}")
        else:
            print(f"{caminho.name}: todos os números batem com resultados/")
    sys.exit(1 if erro else 0)


if __name__ == "__main__":
    main()
