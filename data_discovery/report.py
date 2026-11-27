"""Geração do relatório (CSV, JSON e Markdown) e impressão no console.

O relatório contém: nomes de tabelas/colunas, tipos, classificação, confiança e
estatísticas agregadas. Nunca contém valores de linhas.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .models import Relatorio

CABECALHO_CSV = [
    "Tabela", "Coluna", "Tipo SQL", "Categoria", "Dado identificado",
    "Dado pessoal", "Confiança", "Origem", "Referência", "Descrição",
]


def _celula(texto: object) -> str:
    """Evita injeção de fórmulas ao abrir o CSV no Excel."""
    s = "" if texto is None else str(texto)
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s


def salvar_csv(rel: Relatorio, caminho: Path) -> None:
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(CABECALHO_CSV)
        for i in rel.itens:
            c = i.classificacao
            w.writerow([_celula(x) for x in (
                i.container, i.coluna, i.tipo_sql, c.categoria, c.dado,
                "SIM" if c.pessoal else "NÃO", round(c.confianca * 100, 1), c.origem,
                i.referencia or "", i.descricao,
            )])


def relatorio_dict(rel: Relatorio) -> dict:
    dados = {
        "fonte": rel.fonte,
        "gerado_em": rel.gerado_em.isoformat(timespec="seconds"),
        "avisos": rel.avisos,
        "onde_estao_os_dados_pessoais": rel.por_tipo_de_dado(),
        "colunas": [
            {
                "tabela": i.container,
                "tipo_container": i.container_tipo,
                "coluna": i.coluna,
                "tipo_sql": i.tipo_sql,
                "categoria": i.classificacao.categoria,
                "dado": i.classificacao.dado,
                "pessoal": i.classificacao.pessoal,
                "confianca": round(i.classificacao.confianca * 100, 1),
                "origem": i.classificacao.origem,
                "referencia": i.referencia,
                "descricao": i.descricao,
                "evidencias_agregadas": i.evidencias,
            }
            for i in rel.itens
        ],
    }
    return dados


def salvar_json(rel: Relatorio, caminho: Path) -> None:
    caminho.write_text(json.dumps(relatorio_dict(rel), ensure_ascii=False, indent=2), encoding="utf-8")


def salvar_markdown(rel: Relatorio, caminho: Path) -> None:
    linhas = [
        "# Relatório de Data Discovery",
        "",
        f"- Fonte: `{rel.fonte}`",
        f"- Gerado em: {rel.gerado_em:%d/%m/%Y %H:%M}",
        f"- {rel.total_containers} tabelas/coleções, {len(rel.itens)} colunas, "
        f"{len(rel.pessoais)} com dados pessoais",
        "",
        "## Onde estão os dados pessoais",
        "",
    ]
    indice = rel.por_tipo_de_dado()
    if not indice:
        linhas.append("Nenhum dado pessoal identificado.")
    for dado, locais in indice.items():
        linhas.append(f"- **{dado}**: " + ", ".join(f"`{x}`" for x in locais))
    linhas += ["", "## Detalhamento", ""]
    for i in rel.itens:
        linhas.append(f"- {i.descricao} — confiança {i.classificacao.confianca:.0%} ({i.classificacao.origem})")
    if rel.avisos:
        linhas += ["", "## Avisos", ""] + [f"- {a}" for a in rel.avisos]
    linhas += ["", "_Este relatório não contém valores dos registros, apenas metadados._", ""]
    caminho.write_text("\n".join(linhas), encoding="utf-8")


def imprimir(rel: Relatorio) -> None:
    cab = ("Tabela", "Coluna", "Categoria", "Dado identificado", "Pessoal", "Conf.")
    linhas = [
        (i.container, i.coluna, i.classificacao.categoria, i.classificacao.dado,
         "sim" if i.classificacao.pessoal else "não", f"{i.classificacao.confianca:.0%}")
        for i in rel.itens
    ]
    larg = [max(len(str(x)) for x in col) for col in zip(cab, *linhas)]
    fmt = "  ".join(f"{{:<{w}}}" for w in larg)
    print(fmt.format(*cab))
    print(fmt.format(*("-" * w for w in larg)))
    for l in linhas:
        print(fmt.format(*l))
    print("\nOnde estão os dados pessoais:")
    for dado, locais in rel.por_tipo_de_dado().items():
        print(f"  {dado}: {', '.join(locais)}")
    for a in rel.avisos:
        print(f"Aviso: {a}")
