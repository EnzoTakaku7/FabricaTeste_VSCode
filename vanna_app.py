"""Interface de chat (Vanna 2.x + Gemini) para consultar o relatório de data discovery.

Opcional. Primeiro gere o relatório:   python main.py
Depois:                                 python vanna_app.py

O chat consulta SOMENTE o relatório (metadados). Não executa SQL, não lê valores
de registros e não grava memória em disco. O servidor escuta apenas em 127.0.0.1.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
RELATORIO_JSON = BASE_DIR / "relatorio_data_discovery.json"


def criar_agent(llm=None, caminho_relatorio: Path = RELATORIO_JSON, service=None):
    from vanna import Agent
    from vanna.core.registry import ToolRegistry
    from vanna.integrations.local.agent_memory import DemoAgentMemory

    from vanna_relatorio import (
        ConsultarRelatorioTool, LocalUserResolver, MascararDadosPessoais, PromptDataDiscovery,
    )

    if llm is None:
        from gemini_corrigido import GeminiCorrigido

        api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        if not api_key or api_key.startswith("sua_chave"):
            raise RuntimeError("Configure GOOGLE_API_KEY no arquivo .env antes de iniciar o Vanna.")
        # temperature baixa: melhora a escolha de ferramentas e a consistência.
        llm = GeminiCorrigido(model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
                              api_key=api_key, temperature=0.2)

    registry = ToolRegistry()
    registry.register_local_tool(ConsultarRelatorioTool(service.get if service else caminho_relatorio), access_groups=["admin"])
    if service is not None:
        from vanna_relatorio import MapearFonteTool, ApresentarRelatorioTool
        registry.register_local_tool(MapearFonteTool(service), access_groups=["admin"])
        registry.register_local_tool(ApresentarRelatorioTool(service), access_groups=["admin"])

    return Agent(
        llm_service=llm,
        tool_registry=registry,
        user_resolver=LocalUserResolver(),
        agent_memory=DemoAgentMemory(),  # só em RAM; nada é persistido
        system_prompt_builder=PromptDataDiscovery(),
        lifecycle_hooks=[MascararDadosPessoais()],
    )


def main() -> int:
    import uvicorn
    from web_app import app
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("VANNA_PORT", "8000")), access_log=False)
    return 0

if __name__ == "__main__":
    sys.exit(main())
