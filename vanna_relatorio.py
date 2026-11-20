"""Peças do Vanna para conversar sobre o RELATÓRIO de data discovery (só metadados).

Por que não usar RunSqlTool aqui: ele envia linhas reais ao LLM, grava o resultado
em CSV no disco e executa qualquer SQL (inclusive DROP). Isso viola a regra de
nunca reter nem re-armazenar valores reais. Esta ferramenta lê apenas o relatório.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, List, Optional, Type

from pydantic import BaseModel, Field

from vanna.components import RichTextComponent, SimpleTextComponent, UiComponent
from vanna.core.lifecycle import LifecycleHook
from vanna.core.system_prompt import SystemPromptBuilder
from vanna.core.tool import Tool, ToolContext, ToolResult
from vanna.core.user import User, UserResolver
from vanna.core.user.request_context import RequestContext

LIMITE_LINHAS = 200


def _norm(texto: str) -> str:
    s = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


class ConsultaRelatorioArgs(BaseModel):
    # Sem Optional/None de propósito: o esquema Optional do Pydantic (anyOf) é
    # descartado pelo conversor do Vanna e o Gemini rejeita parâmetro sem "type".
    tipo_dado: str = Field(default="", description="Tipo de dado específico, ex.: CPF, E-MAIL, TELEFONE, NOME, ENDEREÇO. Vazio = todos.")
    tabela: str = Field(default="", description="Nome da tabela ou coleção. Vazio = todas.")
    categoria: str = Field(default="", description="COMUM, SENSÍVEL, FINANCEIRO ou COMPORTAMENTAL. Vazio = todas.")
    apenas_pessoais: bool = Field(default=True, description="Se verdadeiro, lista só colunas com dados pessoais.")


class ConsultarRelatorioTool(Tool[ConsultaRelatorioArgs]):
    def __init__(self, caminho_json: Path) -> None:
        self._caminho = Path(caminho_json)

    @property
    def name(self) -> str:
        return "consultar_relatorio_discovery"

    @property
    def description(self) -> str:
        return (
            "Consulta o relatório de data discovery e informa em quais tabelas/colunas estão "
            "cada tipo de dado pessoal (ex.: onde há CPF). Retorna só metadados; não acessa "
            "nem retorna valores dos registros."
        )

    def get_args_schema(self) -> Type[ConsultaRelatorioArgs]:
        return ConsultaRelatorioArgs

    async def execute(self, context: ToolContext, args: ConsultaRelatorioArgs) -> ToolResult:
        if not self._caminho.exists():
            msg = "Relatório não encontrado. Peça ao usuário para executar: python main.py"
            return ToolResult(success=False, result_for_llm=msg, error=msg)
        try:
            dados = json.loads(self._caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            msg = "O relatório está ilegível. Execute novamente: python main.py"
            return ToolResult(success=False, result_for_llm=msg, error=msg)

        colunas: List[dict[str, Any]] = dados.get("colunas", [])
        if args.apenas_pessoais:
            colunas = [c for c in colunas if c.get("pessoal")]
        if args.tipo_dado:
            colunas = [c for c in colunas if _norm(args.tipo_dado) in _norm(c.get("dado", ""))]
        if args.tabela:
            colunas = [c for c in colunas if _norm(c.get("tabela", "")) == _norm(args.tabela)]
        if args.categoria:
            colunas = [c for c in colunas if _norm(c.get("categoria", "")) == _norm(args.categoria)]

        cab = f"Fonte: {dados.get('fonte', '?')} | gerado em {dados.get('gerado_em', '?')}"
        if not colunas:
            texto = f"{cab}\nNenhuma coluna encontrada com esses filtros."
        else:
            linhas = [
                f"- {c['tabela']}.{c['coluna']}: {c['dado']} ({c['categoria']}, "
                f"{'dado pessoal' if c.get('pessoal') else 'não pessoal'}, confiança {c['confianca']}%)"
                for c in colunas[:LIMITE_LINHAS]
            ]
            extra = [f"... e mais {len(colunas) - LIMITE_LINHAS}"] if len(colunas) > LIMITE_LINHAS else []
            texto = "\n".join([cab, f"{len(colunas)} coluna(s):"] + linhas + extra)
        ui = UiComponent(
            rich_component=RichTextComponent(content=texto),
            simple_component=SimpleTextComponent(text=texto),
        )
        return ToolResult(success=True, result_for_llm=texto, ui_component=ui)


_PROMPT = """Você é o assistente de uma ferramenta de data discovery para a LGPD.
Sua função é responder onde estão os dados pessoais nos bancos da empresa, usando a ferramenta
consultar_relatorio_discovery. Responda em português do Brasil, de forma objetiva.

Regras obrigatórias:
- Use sempre a ferramenta para responder; não invente tabelas ou colunas.
- Você só conhece METADADOS (nomes de tabelas/colunas, tipo de dado, categoria, confiança).
  Não tem acesso aos valores dos registros e não deve pedi-los.
- Se o usuário pedir para ver, buscar ou conferir valores reais (ex.: "mostre os CPFs"),
  explique que a ferramenta nunca lê nem guarda valores e indique em quais colunas o dado está.
- Se o usuário colar um dado pessoal real, não o repita na resposta.
- Estilo de resposta: "a coluna X da tabela Y contém CPF".
"""


class PromptDataDiscovery(SystemPromptBuilder):
    async def build_system_prompt(self, user: User, tools: list) -> Optional[str]:
        return _PROMPT


_PADROES_PII = [
    (re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"), "[CPF]"),
    (re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+"), "[E-MAIL]"),
    (re.compile(r"(?<!\d)(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}-?\d{4}(?!\d)"), "[TELEFONE]"),
]


def mascarar(texto: str) -> str:
    for padrao, rotulo in _PADROES_PII:
        texto = padrao.sub(rotulo, texto)
    return texto


class MascararDadosPessoais(LifecycleHook):
    """Se o usuário colar CPF/e-mail/telefone no chat, mascara antes de chegar ao LLM e ao histórico."""

    async def before_message(self, user: User, message: str) -> Optional[str]:
        mascarada = mascarar(message)
        return mascarada if mascarada != message else None


class LocalUserResolver(UserResolver):
    async def resolve_user(self, request_context: RequestContext) -> User:
        return User(id="usuario_local", username="admin", email="admin@localhost",
                    group_memberships=["admin"])
