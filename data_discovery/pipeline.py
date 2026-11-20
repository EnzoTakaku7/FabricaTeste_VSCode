"""Orquestra: descobrir schema -> amostrar -> agregar -> classificar -> relatório.

Fluxo de privacidade por container (tabela/coleção):
    valores = conector.amostrar(...)         # valores reais, só em memória
    features = calcular_features(valores)    # só números
    del valores                              # descartados antes de seguir
Daqui em diante só existem metadados e estatísticas.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Callable

from .classifier import DADO_ID_TECNICO, classificar_local, termina_em_id
from .connectors.base import Conector
from .features import calcular_features
from .llm import ClassificadorGemini, ColunaParaLLM
from .models import Classificacao, ColunaInfo, ContainerSchema, ItemRelatorio, Relatorio

LIMIAR_LLM = 0.9  # abaixo disso a classificação local é considerada ambígua


def _candidatos_de_container(coluna: str) -> list[str]:
    """'cliente_id' -> ['cliente', 'clientes', 'clientees']; 'itens[].produtoId' -> produto..."""
    ultimo = coluna.replace("[]", "").split(".")[-1]
    base = ultimo
    for sufixo in ("_id", "Id", "ID", "id"):
        if base.endswith(sufixo) and len(base) > len(sufixo):
            base = base[: -len(sufixo)].rstrip("_")
            break
    base = base.lower()
    return [base, base + "s", base + "es"]


def _inferir_referencias(schema: list[ContainerSchema]) -> None:
    """Liga 'cliente_id' à coleção/tabela 'clientes' quando não há FK declarada (ex.: MongoDB)."""
    por_nome = {c.nome.lower(): c.nome for c in schema}
    for container in schema:
        novas: list[ColunaInfo] = []
        for col in container.colunas:
            if col.referencia is None and not col.chave_primaria and termina_em_id(col.nome):
                alvo = next(
                    (por_nome[n] for n in _candidatos_de_container(col.nome)
                     if n in por_nome and por_nome[n] != container.nome),
                    None,
                )
                if alvo:
                    col = replace(col, referencia=alvo, referencia_inferida=True)
            novas.append(col)
        container.colunas = novas


def _reclassificar_referencias_a_titular(itens: list[ItemRelatorio]) -> None:
    """Colunas que apontam para tabelas com dados pessoais também localizam o titular."""
    com_pessoais = {
        i.container for i in itens
        if i.classificacao.pessoal and i.classificacao.origem != "referência"
    }
    for item in itens:
        if not item.referencia or item.classificacao.dado != DADO_ID_TECNICO:
            continue
        alvo = item.referencia.split(".")[0]
        if alvo in com_pessoais:
            conf = 0.75 if item.referencia_tipo == "inferida" else 0.9
            item.classificacao = Classificacao(
                "COMUM", f"REFERÊNCIA A TITULAR ({alvo})", True, conf, "referência"
            )


def executar_data_discovery(
    conector: Conector,
    *,
    amostra: int = 30,
    llm: ClassificadorGemini | None = None,
    limiar_llm: float = LIMIAR_LLM,
    log: Callable[[str], None] = print,
) -> Relatorio:
    schema = conector.descobrir_schema()
    _inferir_referencias(schema)

    total_colunas = sum(len(c.colunas) for c in schema)
    log(f"{len(schema)} tabelas/coleções e {total_colunas} colunas/campos encontrados.")

    itens: list[ItemRelatorio] = []
    for container in schema:
        nomes = [c.nome for c in container.colunas]
        try:
            valores = conector.amostrar(container.nome, nomes, amostra)
        except Exception as erro:  # noqa: BLE001 - mensagem do driver pode conter dados
            conector.avisos.append(f"Sem amostra para {container.nome} ({type(erro).__name__}).")
            valores = {}

        parciais: list[tuple[ColunaInfo, dict[str, float], Classificacao]] = []
        for col in container.colunas:
            feats = calcular_features(valores.get(col.nome, []))
            parciais.append((col, feats, classificar_local(container.nome, col.nome, col.tipo, feats)))
        del valores  # valores reais descartados aqui

        if llm is not None and not llm.desativado:
            ambiguas = [
                ColunaParaLLM(c.nome, c.tipo, f, cl) for c, f, cl in parciais if cl.confianca < limiar_llm
            ]
            refinadas = llm.classificar_lote(container.nome, container.tipo, ambiguas)
            parciais = [(c, f, refinadas.get(c.nome, cl)) for c, f, cl in parciais]

        for col, feats, cl in parciais:
            itens.append(
                ItemRelatorio(
                    container=container.nome,
                    container_tipo=container.tipo,
                    coluna=col.nome,
                    tipo_sql=col.tipo,
                    classificacao=cl,
                    referencia=col.referencia,
                    referencia_tipo=(
                        None if not col.referencia
                        else "inferida" if col.referencia_inferida else "declarada"
                    ),
                    evidencias=feats,
                )
            )
        log(f"  - {container.nome}: {len(container.colunas)} colunas classificadas")

    _reclassificar_referencias_a_titular(itens)

    avisos = list(dict.fromkeys(conector.avisos + (llm.avisos if llm else [])))
    return Relatorio(fonte=conector.descricao, gerado_em=datetime.now(), itens=itens, avisos=avisos)
