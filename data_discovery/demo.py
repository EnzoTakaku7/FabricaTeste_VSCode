"""Banco SQLite FICTÍCIO para demonstração e testes (nenhum dado real)."""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

_SCHEMA = """
DROP TABLE IF EXISTS pedidos;
DROP TABLE IF EXISTS funcionarios;
DROP TABLE IF EXISTS produtos;
DROP TABLE IF EXISTS clientes;

CREATE TABLE clientes (
    id INTEGER PRIMARY KEY, nome TEXT, cpf TEXT, email TEXT,
    telefone TEXT, data_nascimento TEXT, cidade TEXT
);
CREATE TABLE funcionarios (
    id INTEGER PRIMARY KEY, nome TEXT, cargo TEXT, salario REAL,
    email_corporativo TEXT, cpf TEXT
);
CREATE TABLE produtos (
    id INTEGER PRIMARY KEY, nome_produto TEXT, preco REAL, estoque INTEGER, categoria TEXT
);
CREATE TABLE pedidos (
    id INTEGER PRIMARY KEY, cliente_id INTEGER, produto_id INTEGER, valor REAL, data_pedido TEXT,
    FOREIGN KEY(cliente_id) REFERENCES clientes(id),
    FOREIGN KEY(produto_id) REFERENCES produtos(id)
);
"""


def _cpf_ficticio(rng: random.Random) -> str:
    """CPF sintético com dígitos verificadores válidos (sorteado, não pertence a ninguém de propósito)."""
    base = [rng.randint(0, 9) for _ in range(9)]
    for n in (9, 10):
        soma = sum(base[i] * (n + 1 - i) for i in range(n))
        base.append((soma * 10) % 11 % 10)
    d = "".join(map(str, base))
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"


def criar_banco(caminho: Path, semente: int = 42) -> None:
    rng = random.Random(semente)
    con = sqlite3.connect(caminho)
    try:
        con.executescript(_SCHEMA)
        cidades = ["Marília", "Bauru", "Campinas", "Londrina", "Curitiba"]
        cargos = ["Analista", "Desenvolvedor", "Gerente", "Designer", "Suporte"]
        nomes = ["Pessoa Alfa", "Pessoa Beta", "Pessoa Gama", "Pessoa Delta", "Pessoa Épsilon",
                 "Pessoa Zeta", "Pessoa Eta", "Pessoa Teta", "Pessoa Iota", "Pessoa Kappa"]
        for i, nome in enumerate(nomes, 1):
            con.execute("INSERT INTO clientes VALUES (?,?,?,?,?,?,?)", (
                i, nome, _cpf_ficticio(rng), f"pessoa{i}@exemplo.test", f"(11) 90000-{1000 + i:04d}",
                str(date(1985, 1, 1) + timedelta(days=i * 503)), rng.choice(cidades)))
        for i in range(1, 7):
            con.execute("INSERT INTO funcionarios VALUES (?,?,?,?,?,?)", (
                i, f"Funcionario {i}", rng.choice(cargos), round(rng.uniform(2500, 11000), 2),
                f"func{i}@empresa.test", _cpf_ficticio(rng)))
        produtos = [("Notebook", 4200, 12, "Tecnologia"), ("Mouse", 120, 55, "Tecnologia"),
                    ("Cadeira", 900, 8, "Escritório"), ("Monitor", 1350, 18, "Tecnologia")]
        for i, p in enumerate(produtos, 1):
            con.execute("INSERT INTO produtos VALUES (?,?,?,?,?)", (i, *p))
        for i in range(1, 21):
            pid = rng.randint(1, 4)
            con.execute("INSERT INTO pedidos VALUES (?,?,?,?,?)", (
                i, rng.randint(1, 10), pid, produtos[pid - 1][1],
                str(date.today() - timedelta(days=rng.randint(1, 180)))))
        con.commit()
    finally:
        con.close()
