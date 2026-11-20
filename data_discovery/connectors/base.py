"""Contrato dos conectores de banco de dados."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..models import ContainerSchema


class Conector(ABC):
    """Abstrai SQL e NoSQL para o pipeline.

    O conector só LÊ. ``amostrar`` devolve valores reais que o chamador deve
    consumir e descartar imediatamente (ver ``features.calcular_features``).
    """

    def __init__(self) -> None:
        # Avisos operacionais (sem valores de dados) que vão para o relatório.
        self.avisos: list[str] = []

    @property
    @abstractmethod
    def descricao(self) -> str:
        """Identificação da fonte SEM credenciais (vai para o relatório)."""

    @abstractmethod
    def descobrir_schema(self) -> list[ContainerSchema]:
        """Tabelas/visões ou coleções com suas colunas/campos."""

    @abstractmethod
    def amostrar(self, container: str, colunas: list[str], limite: int) -> dict[str, list[Any]]:
        """Até ``limite`` valores não nulos por coluna, sem varrer a tabela inteira."""

    def fechar(self) -> None:  # pragma: no cover - opcional
        return None

    def __enter__(self) -> "Conector":
        return self

    def __exit__(self, *exc) -> None:
        self.fechar()
