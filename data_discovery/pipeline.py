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
from .structured import expandir
import os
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
        alvo = item.referencia.rsplit(".", 1)[0] if item.referencia_tipo == "declarada" else item.referencia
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
    chave_fernet: str | None = None,
    chave_aesgcm: str | None = None,
) -> Relatorio:
    if not 1 <= amostra <= 1000:
        raise ValueError("Amostra deve estar entre 1 e 1000.")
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
        extras = []
        for col in container.colunas:
            bruto = valores.get(col.nome, [])
            feats = calcular_features(bruto)
            cl = classificar_local(container.nome, col.nome, col.tipo, feats)
            parciais.append((col, feats, cl))
            def embutidos(c, f, principal, origem):
                for campo, dado in (("cpf_embutido", "CPF"), ("email_embutido", "E-MAIL")):
                    if (f.get(campo, 0) or f.get("cpf_validos" if dado == "CPF" else "email_validos", 0)) and principal.dado != dado:
                        extras.append((c, f, Classificacao("COMUM", dado, True, .95, origem + " / ocorrência")))
            derivados, avisos = expandir(bruto, amostra, chave_fernet, chave_aesgcm)
            if not derivados:
                embutidos(col, feats, cl, "local")
            for aviso in avisos:
                conector.avisos.append(f"{container.nome}.{col.nome}: {aviso}")
            for caminho, f, modos in derivados:
                c = replace(col, nome=col.nome+caminho, tipo=" / ".join(modos) or col.tipo,
                            chave_primaria=False, referencia=None)
                cl2 = classificar_local(container.nome, c.nome.split('.')[-1], c.tipo, f)
                cl2 = replace(cl2, origem="local / " + " + ".join(modos))
                extras.append((c, f, cl2))
                embutidos(c, f, cl2, cl2.origem)
            del bruto
        del valores  # valores reais descartados aqui

        if llm is not None and not llm.desativado:
            ambiguas = [
                ColunaParaLLM(c.nome, c.tipo, f, cl) for c, f, cl in parciais if cl.confianca < limiar_llm and not cl.pessoal
            ]
            refinadas = llm.classificar_lote(container.nome, container.tipo, ambiguas)
            parciais = [(c, f, refinadas.get(c.nome, cl)) for c, f, cl in parciais]

        combinadas = parciais + extras
        identificadas = {c.nome for c, _, cl in combinadas if cl.pessoal}
        for col, feats, cl in combinadas:
            if cl.dado == "OUTRO" and col.nome in identificadas:
                continue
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
    avisos.append("Cobertura por amostragem; confiança heurística e ausência de achado não provam ausência de dados.")
    return Relatorio(fonte=conector.descricao, gerado_em=datetime.now(), itens=itens, avisos=avisos)
