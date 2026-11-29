"""Conector para MongoDB (NoSQL de documentos).

O "schema" é inferido por amostragem ($sample), pois coleções não têm esquema fixo.
Campos aninhados viram caminhos: ``endereco.cep``; listas viram ``telefones[]``.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ..models import ColunaInfo, ContainerSchema
from .base import Conector


def achatar(valor: Any, caminho: str = "") -> Iterator[tuple[str, Any]]:
    """Gera (caminho, valor_escalar) para documentos aninhados."""
    if isinstance(valor, dict):
        for chave, v in valor.items():
            yield from achatar(v, f"{caminho}.{chave}" if caminho else str(chave))
    elif isinstance(valor, (list, tuple)):
        for item in valor:
            yield from achatar(item, f"{caminho}[]")
    else:
        yield caminho, valor


def _nome_do_tipo(valor: Any) -> str:
    return type(valor).__name__


class ConectorMongo(Conector):
    def __init__(self, uri: str | None = None, banco: str = "", cliente: Any = None,
                 amostra_schema: int = 100) -> None:
        super().__init__()
        if cliente is None:
            try:
                from pymongo import MongoClient
            except ImportError as erro:  # pragma: no cover
                raise RuntimeError("Instale o driver: pip install pymongo") from erro
            cliente = MongoClient(uri, serverSelectionTimeoutMS=8000)
        if not banco:
            raise ValueError("Informe o nome do banco MongoDB (--mongo-db).")
        self._cliente = cliente
        self._banco = cliente[banco]
        self._nome_banco = banco
        self._amostra_schema = amostra_schema
        self.avisos.append("MongoDB: esquema inferido por amostragem; campos raros podem não ser observados.")

    @property
    def descricao(self) -> str:
        # Nunca inclui a URI (pode ter usuário e senha).
        return f"mongodb://{self._nome_banco}"

    def _amostra_docs(self, colecao: str, n: int) -> list[dict]:
        return list(self._banco[colecao].aggregate([{"$sample": {"size": n}}]))

    def descobrir_schema(self) -> list[ContainerSchema]:
        resultado = []
        for nome in sorted(self._banco.list_collection_names()):
            if nome.startswith("system."):
                continue
            tipos: dict[str, set[str]] = {}
            for doc in self._amostra_docs(nome, self._amostra_schema):
                for caminho, valor in achatar(doc):
                    if caminho and valor is not None:
                        tipos.setdefault(caminho, set()).add(_nome_do_tipo(valor))
            colunas = [
                ColunaInfo(nome=c, tipo="/".join(sorted(t)), chave_primaria=(c == "_id"))
                for c, t in sorted(tipos.items())
            ]
            resultado.append(ContainerSchema(nome=nome, tipo="coleção", colunas=colunas))
        return resultado

    def amostrar(self, container: str, colunas: list[str], limite: int) -> dict[str, list[Any]]:
        """Uma única consulta $sample por coleção; distribui os valores por campo."""
        pedidas = set(colunas)
        saida: dict[str, list[Any]] = {c: [] for c in colunas}
        # Docs com campo ausente/nulo não contam; por isso pedimos mais que o limite.
        for doc in self._amostra_docs(container, max(limite * 3, limite)):
            for caminho, valor in achatar(doc):
                if caminho in pedidas and valor is not None and len(saida[caminho]) < limite:
                    saida[caminho].append(valor)
        return saida

    def fechar(self) -> None:
        close = getattr(self._cliente, "close", None)
        if close:
            close()
