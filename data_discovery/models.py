"""Estruturas de dados do Data Discovery. Nenhuma guarda valores reais."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

# Tipos gerais de dado (regra de negócio).
CATEGORIAS = ("COMUM", "SENSÍVEL", "FINANCEIRO", "COMPORTAMENTAL")


@dataclass(frozen=True)
class ColunaInfo:
    """Metadados de uma coluna (SQL) ou campo (NoSQL)."""

    nome: str
    tipo: str
    chave_primaria: bool = False
    referencia: str | None = None  # "tabela.coluna" quando é chave estrangeira
    referencia_inferida: bool = False  # True quando deduzida pelo nome (sem FK declarada)


@dataclass
class ContainerSchema:
    """Uma tabela/visão (SQL) ou coleção (NoSQL) e suas colunas/campos."""

    nome: str
    tipo: str  # "tabela" | "visão" | "coleção"
    colunas: list[ColunaInfo] = field(default_factory=list)


@dataclass(frozen=True)
class Classificacao:
    categoria: str  # um de CATEGORIAS
    dado: str  # tipo específico: CPF, E-MAIL, ENDEREÇO...
    pessoal: bool  # identifica ou se refere a uma pessoa natural
    confianca: float  # 0..1
    origem: str  # "local" | "gemini" | "referência"


@dataclass
class ItemRelatorio:
    container: str
    container_tipo: str
    coluna: str
    tipo_sql: str
    classificacao: Classificacao
    referencia: str | None = None
    referencia_tipo: str | None = None  # "declarada" (FK) | "inferida" (pelo nome)
    # Apenas estatísticas agregadas (taxas, médias). Nunca valores.
    evidencias: dict[str, float] = field(default_factory=dict)

    @property
    def descricao(self) -> str:
        c = self.classificacao
        base = f"A coluna {self.coluna} da {self.container_tipo} {self.container} apresenta indícios de "
        if c.pessoal:
            return f"{base}{c.dado} (dado pessoal, {c.categoria.lower()})"
        return f"{base}{c.dado.lower()} (não identificado como dado pessoal)"


@dataclass
class Relatorio:
    fonte: str
    gerado_em: datetime
    itens: list[ItemRelatorio] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def total_containers(self) -> int:
        return len({i.container for i in self.itens})

    @property
    def pessoais(self) -> list[ItemRelatorio]:
        return [i for i in self.itens if i.classificacao.pessoal]

    def por_tipo_de_dado(self) -> dict[str, list[str]]:
        """Índice 'CPF' -> ['clientes.cpf', 'funcionarios.cpf']."""
        indice: dict[str, list[str]] = {}
        for i in self.itens:
            if i.classificacao.pessoal:
                indice.setdefault(i.classificacao.dado, []).append(f"{i.container}.{i.coluna}")
        return dict(sorted(indice.items()))


Valor = Any  # valor bruto lido do banco; vive só dentro de features.calcular_features
