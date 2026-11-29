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
        self._locais = {}
        self._engine: Engine = create_engine(url, hide_parameters=True)
        if self._engine.dialect.name == "sqlite" and self._engine.url.database not in (None, ":memory:"):
            if not Path(self._engine.url.database).is_file():
                self._engine.dispose()
                raise ValueError("Arquivo SQLite inexistente.")
        if self._engine.dialect.name == "sqlite":
            # Garantia extra: nenhuma escrita acidental no banco inspecionado.
            @event.listens_for(self._engine, "connect")
            def _somente_leitura(dbapi_con, _):  # pragma: no cover - exercitado via engine
                dbapi_con.execute("PRAGMA query_only = ON")

    @property
    def descricao(self) -> str:
        return f"Banco relacional ({self._engine.dialect.name})"

    def descobrir_schema(self) -> list[ContainerSchema]:
        insp = inspect(self._engine)
        resultado: list[ContainerSchema] = []
        schemas = [self._schema]
        if self._schema == "*":
            schemas = [x for x in insp.get_schema_names() if x.lower() not in {"information_schema", "pg_catalog", "sys", "mysql", "performance_schema"} and not x.startswith(("pg_toast", "pg_temp"))]
        for schema in schemas:
            try:
                resultado.extend(self._descobrir_schema(insp, schema))
            except Exception as erro:
                if self._schema != "*": raise
                self.avisos.append(f"Schema não inspecionado ({type(erro).__name__}).")
        return resultado

    def _descobrir_schema(self, insp, schema):
        resultado = []
        nomes = [(n, "tabela") for n in insp.get_table_names(schema=schema)]
        nomes += [(n, "visão") for n in insp.get_view_names(schema=schema)]
        for nome, tipo in sorted(nomes):
            if nome.startswith("sqlite_"):
                continue
            pks: set[str] = set()
            refs: dict[str, str] = {}
            if tipo == "tabela":
                pks = set(insp.get_pk_constraint(nome, schema=schema).get("constrained_columns") or [])
                for fk in insp.get_foreign_keys(nome, schema=schema):
                    for col, ref_col in zip(fk["constrained_columns"], fk["referred_columns"]):
                        prefix = (fk.get("referred_schema") or schema or "") + "." if self._schema == "*" else ""
                        refs[col] = f"{prefix}{fk['referred_table']}.{ref_col}"
            colunas = [
                ColunaInfo(
                    nome=c["name"],
                    tipo=str(c["type"]) or "DESCONHECIDO",
                    chave_primaria=c["name"] in pks,
                    referencia=refs.get(c["name"]),
                )
                for c in insp.get_columns(nome, schema=schema)
            ]
            identificador = f"{schema}.{nome}" if self._schema == "*" else nome
            self._locais[identificador] = (nome, schema)
            resultado.append(ContainerSchema(nome=identificador, tipo=tipo, colunas=colunas))
        return resultado

    def amostrar(self, container: str, colunas: list[str], limite: int) -> dict[str, list[Any]]:
        nome_real, schema = self._locais.get(container, (container, self._schema))
        tabela = table(nome_real, schema=schema)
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
                    con.rollback()
        return saida

    def fechar(self) -> None:
        self._engine.dispose()
