"""
Gera um extrato bancário FICTÍCIO de 12 meses (dez/2025 a nov/2026).

Nenhum dado aqui é real: os estabelecimentos são nomes genéricos inventados,
os valores são sorteados com semente fixa e não existe pessoa por trás.
Serve só para testar e mostrar o analise.py.

Saída: exemplo/extrato_exemplo.csv, no formato que muitos bancos exportam
(separador ";", data dd/mm/aaaa e valor com vírgula; negativo = saída).

Como rodar:  python -I gerar_exemplo.py
"""
import calendar
import csv
import random
from datetime import date
from pathlib import Path

SEMENTE = 2026
MESES = [(2025, 12)] + [(2026, m) for m in range(1, 12)]
SAIDA = Path(__file__).resolve().parent / "exemplo" / "extrato_exemplo.csv"

rng = random.Random(SEMENTE)
linhas = []


def lancar(ano, mes, dia, descricao, valor):
    dia = min(dia, calendar.monthrange(ano, mes)[1])
    linhas.append((date(ano, mes, dia), descricao, round(valor, 2)))


def varias(ano, mes, minimo, maximo, descricao, menor, maior):
    """Sorteia de 'minimo' a 'maximo' compras no mês, com valor entre menor e maior."""
    ultimo_dia = calendar.monthrange(ano, mes)[1]
    for _ in range(rng.randint(minimo, maximo)):
        lancar(ano, mes, rng.randint(1, ultimo_dia), descricao, -rng.uniform(menor, maior))


for i, (ano, mes) in enumerate(MESES):
    # entradas
    lancar(ano, mes, 5, "SALARIO EMPRESA EXEMPLO LTDA", 6400.00)
    if mes == 11:
        lancar(ano, mes, 28, "13 SALARIO 1A PARCELA", 3200.00)
    if mes == 12:
        lancar(ano, mes, 18, "13 SALARIO 2A PARCELA", 2730.00)
    for _ in range(rng.randint(0, 3)):
        motivo = rng.choice(["REEMBOLSO", "FREELA", "DIVISAO CONTA"])
        lancar(ano, mes, rng.randint(1, 28), f"PIX RECEBIDO - {motivo}", rng.uniform(40, 450))

    # moradia e contas da casa
    lancar(ano, mes, 10, "PIX ENVIADO ALUGUEL", -1350.00)
    lancar(ano, mes, 10, "CONDOMINIO RES JARDIM DEB AUT", -320.00)
    verao = mes in (12, 1, 2, 3)
    lancar(ano, mes, 15, "ENERGIA ELETRICA DEB AUT", -rng.uniform(185, 240) if verao else -rng.uniform(120, 165))
    lancar(ano, mes, 18, "AGUA E ESGOTO DEB AUT", -rng.uniform(68, 96))
    lancar(ano, mes, 20, "INTERNET FIBRA PROVEDOR", -99.90)
    lancar(ano, mes, 22, "CELULAR PLANO CONTROLE", -54.99)

    # assinaturas (valor fixo; uma começa no meio do ano, outra foi cancelada)
    lancar(ano, mes, 8, "STREAMING FILMES*MENSAL", -39.90)
    lancar(ano, mes, 12, "STREAMING MUSICA*FAMILIA", -34.90)
    lancar(ano, mes, 3, "ACADEMIA BOA FORMA", -109.90)
    lancar(ano, mes, 25, "NUVEM ARMAZENAMENTO 100GB", -9.90)
    if i >= 5:
        lancar(ano, mes, 14, "CURSO ONLINE PLUS", -49.90)
    if i <= 3:
        lancar(ano, mes, 16, "APP JOGOS PREMIUM", -14.90)

    # guardar dinheiro (fica fora das contas de gasto)
    lancar(ano, mes, 6, "APLICACAO RENDA FIXA", -300.00)

    # dia a dia
    varias(ano, mes, 4, 6, "SUPERMERCADO BOM PRECO", 60, 380)
    varias(ano, mes, 0, 1, "ATACADO ECONOMIA", 250, 520)
    varias(ano, mes, 6, 12, "PADARIA SAO JOSE", 8, 35)
    varias(ano, mes, 2, 5, "RESTAURANTE SABOR CASEIRO", 25, 65)
    varias(ano, mes, 3, 8 if mes in (12, 1) else 6, "DELIVERY APP *PEDIDO", 30, 95)
    varias(ano, mes, 2, 4, "POSTO CENTRAL", 120, 250)
    varias(ano, mes, 2, 8, "UBER *TRIP", 12, 45)
    varias(ano, mes, 0, 3, "ESTACIONAMENTO CENTRO", 10, 25)
    varias(ano, mes, 1, 3, "DROGARIA SAUDE", 15, 120)
    varias(ano, mes, 0, 2, "CINEMA SHOPPING", 30, 70)
    varias(ano, mes, 0, 3, "BAR ESQUINA", 40, 140)
    varias(ano, mes, 1, 3, "MARKETPLACE *COMPRA", 40, 300)
    varias(ano, mes, 0, 1, "LIVRARIA LER MAIS", 35, 110)

    # coisas sem regra em categorias.csv (aparecem como "Sem categoria")
    varias(ano, mes, 1, 3, "PIX ENVIADO", 20, 150)
    varias(ano, mes, 0, 1, "SAQUE 24H", 50, 200)
    for _ in range(rng.randint(0, 2)):
        lancar(ano, mes, rng.randint(1, 28), f"PAG*COMERCIO {rng.randint(1000, 9999)}",
               -rng.uniform(15, 180))

# gastos sazonais e pontuais
lancar(2026, 1, 20, "IPVA LICENCIAMENTO", -1185.40)
lancar(2026, 2, 9, "MATERIAL ESCOLAR PAPELARIA", -410.00)
lancar(2026, 4, 17, "CONSULTA CLINICA VIDA", -280.00)
lancar(2026, 7, 2, "PASSAGEM AEREA VIAGEM", -980.00)
lancar(2026, 7, 14, "POUSADA MAR AZUL", -1240.00)
lancar(2026, 9, 23, "OFICINA MECANICA RODA BOA", -690.00)
lancar(2025, 12, 15, "LOJA DE ROUPAS ESTILO", -389.90)
lancar(2025, 12, 19, "MARKETPLACE *COMPRA", -612.00)
lancar(2026, 11, 27, "MARKETPLACE *COMPRA", -845.00)
lancar(2026, 11, 28, "LOJA DE ROUPAS ESTILO", -259.90)

linhas.sort(key=lambda l: (l[0], l[1]))
SAIDA.parent.mkdir(exist_ok=True)
with SAIDA.open("w", newline="", encoding="utf-8") as f:
    escritor = csv.writer(f, delimiter=";")
    escritor.writerow(["data", "descricao", "valor"])
    for dia, descricao, valor in linhas:
        escritor.writerow([dia.strftime("%d/%m/%Y"), descricao, f"{valor:.2f}".replace(".", ",")])

print(f"{len(linhas)} lançamentos fictícios gravados em {SAIDA}")
