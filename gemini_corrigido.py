from __future__ import annotations

import logging
from collections import OrderedDict
from copy import deepcopy

from google.genai import types

from vanna.core.llm import LlmStreamChunk
from vanna.integrations.google import GeminiLlmService

logger = logging.getLogger(__name__)


def _motivo(finish_reason) -> str | None:
    if finish_reason is None:
        return None
    return str(getattr(finish_reason, "name", finish_reason)).lower().split(".")[-1]

class GeminiCorrigido(GeminiLlmService):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._partes_por_chamada = OrderedDict()

    def _build_payload(self, request):
        contents, config = super()._build_payload(request)
        # O Vanna reconstrói os function_call sem os metadados do Gemini.
        # Recupera as partes originais pelo ID interno de cada chamada.
        chamadas = [call for msg in request.messages
                    for call in (getattr(msg, "tool_calls", None) or [])]
        indice = 0
        for conteudo in contents:
            if getattr(conteudo, "role", None) == "function":
                conteudo.role = "user"
            if conteudo.role != "model":
                continue
            partes = conteudo.parts or []
            funcoes = [p for p in partes if p.function_call is not None]
            if not funcoes:
                continue
            grupo = chamadas[indice:indice + len(funcoes)]
            indice += len(funcoes)
            if len(grupo) != len(funcoes) or any(
                c.name != p.function_call.name for c, p in zip(grupo, funcoes)
            ):
                raise RuntimeError("Histórico de ferramentas incompatível com Gemini. Inicie nova conversa.")
            ids = tuple(c.id for c in grupo)
            original = self._partes_por_chamada.get(ids)
            if original is not None:
                conteudo.parts = deepcopy(original)
            elif self.model_name.startswith("gemini-3"):
                raise RuntimeError("Assinatura Gemini indisponível no histórico. Inicie nova conversa.")
        # Apenas o Vanna deve executar ferramentas locais.
        config.automatic_function_calling = types.AutomaticFunctionCallingConfig(disable=True)
        return contents, config

    async def stream_request(self, request):
        contents, config = self._build_payload(request)
        chamadas = []
        partes_originais = []
        motivo = None
        emitiu_texto = False
        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=self.model_name, contents=contents, config=config
            )
            async for chunk in stream:
                texto, ferramentas = self._parse_response_chunk(chunk)
                if chunk.candidates and chunk.candidates[0].content:
                    partes = chunk.candidates[0].content.parts or []
                    partes_originais.extend(deepcopy(p) for p in partes if
                        p.function_call is not None or p.text is not None or p.thought_signature is not None)
                    # Não transmitir texto de pensamento interno ao frontend.
                    texto = "".join(p.text or "" for p in partes if not p.thought)
                if texto:
                    emitiu_texto = True
                    yield LlmStreamChunk(content=texto)
                if ferramentas:
                    chamadas.extend(ferramentas)
                if chunk.candidates and chunk.candidates[0].finish_reason:
                    motivo = _motivo(chunk.candidates[0].finish_reason)
        except Exception as erro:
            logger.error("Erro no streaming do Gemini (%s)", type(erro).__name__)
            raise

        if chamadas:
            ids = tuple(c.id for c in chamadas)
            self._partes_por_chamada[ids] = partes_originais
            self._partes_por_chamada.move_to_end(ids)
            while len(self._partes_por_chamada) > 512:
                self._partes_por_chamada.popitem(last=False)
            yield LlmStreamChunk(tool_calls=chamadas, finish_reason=motivo or "tool_calls")
        else:
            if not emitiu_texto:
                yield LlmStreamChunk(
                    content=f"O modelo não retornou conteúdo (motivo: {motivo or 'desconhecido'}). "
                    "Tente reformular a pergunta."
                )
            yield LlmStreamChunk(finish_reason=motivo or "stop")