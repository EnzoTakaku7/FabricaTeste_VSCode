"""Conector para bancos relacionais via SQLAlchemy (SQLite, PostgreSQL, MySQL, SQL Server...).

Instale o driver do seu banco (ex.: ``psycopg``, ``pymysql``, ``pyodbc``).
Use uma credencial SOMENTE LEITURA em produção.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import column, create_engine, event, inspect, select, table
from sqlalchemy.engine import Engine

from ..models import ColunaInfo, ContainerSchema
from .base import Conector


def url_sqlite(caminho: str | Path) -> str:
    return f"sqlite:///{Path(caminho).resolve().as_posix()}"


class ConectorSQL(Conector):
    def __init__(self, url: str, schema: str | None = None) -> None:
        super().__init__()
        self._schema = schema
        self._engine: Engine = create_engine(url)
        if self._engine.dialect.name == "sqlite":
            # Garantia extra: nenhuma escrita acidental no banco inspecionado.
            @event.listens_for(self._engine, "connect")
            def _somente_leitura(dbapi_con, _):  # pragma: no cover - exercitado via engine
                dbapi_con.execute("PRAGMA query_only = ON")

    @property
    def descricao(self) -> str:
        return self._engine.url.render_as_string(hide_password=True)

    def descobrir_schema(self) -> list[ContainerSchema]:
        insp = inspect(self._engine)
        resultado: list[ContainerSchema] = []
        nomes = [(n, "tabela") for n in insp.get_table_names(schema=self._schema)]
        nomes += [(n, "visão") for n in insp.get_view_names(schema=self._schema)]
        for nome, tipo in sorted(nomes):
            if nome.startswith("sqlite_"):
                continue
            pks: set[str] = set()
            refs: dict[str, str] = {}
            if tipo == "tabela":
                pks = set(insp.get_pk_constraint(nome, schema=self._schema).get("constrained_columns") or [])
                for fk in insp.get_foreign_keys(nome, schema=self._schema):
                    for col, ref_col in zip(fk["constrained_columns"], fk["referred_columns"]):
                        refs[col] = f"{fk['referred_table']}.{ref_col}"
            colunas = [
                ColunaInfo(
                    nome=c["name"],
                    tipo=str(c["type"]) or "DESCONHECIDO",
                    chave_primaria=c["name"] in pks,
                    referencia=refs.get(c["name"]),
                )
                for c in insp.get_columns(nome, schema=self._schema)
            ]
            resultado.append(ContainerSchema(nome=nome, tipo=tipo, colunas=colunas))
        return resultado

    def amostrar(self, container: str, colunas: list[str], limite: int) -> dict[str, list[Any]]:
        tabela = table(container, schema=self._schema)
        saida: dict[str, list[Any]] = {}
        with self._engine.connect() as con:
            for nome in colunas:
                col = column(nome)
                consulta = select(col).select_from(tabela).where(col.is_not(None)).limit(limite)
                try:
                    saida[nome] = list(con.execute(consulta).scalars())
                except Exception as erro:
                    # Só o TIPO do erro: a mensagem do driver pode conter trechos de dados.
                    self.avisos.append(
                        f"Sem amostra para {container}.{nome} ({type(erro).__name__})."
                    )
                    saida[nome] = []
        return saida

    def fechar(self) -> None:
        self._engine.dispose()
