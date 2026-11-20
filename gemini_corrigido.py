"""GeminiLlmService do Vanna 2.0.2 com correções para uso real com tool calling.

Problemas do original corrigidos aqui:
  1. O streaming só procurava chamadas de ferramenta no ÚLTIMO chunk; se elas
     chegassem antes, o agente ficava sem responder.
  2. O streaming usava o cliente síncrono dentro de função async, bloqueando o
     servidor enquanto o Gemini respondia.
  3. Respostas de ferramenta eram enviadas com role "function"; a API atual
     espera role "user" para function_response.
  4. finish_reason saía como "finishreason.stop" (texto do enum); agora é "stop".
  5. Resposta vazia/bloqueada não gerava nenhuma mensagem; agora o motivo aparece.
"""

from __future__ import annotations

import logging

from vanna.core.llm import LlmStreamChunk
from vanna.integrations.google import GeminiLlmService

logger = logging.getLogger(__name__)


def _motivo(finish_reason) -> str | None:
    if finish_reason is None:
        return None
    return str(getattr(finish_reason, "name", finish_reason)).lower().split(".")[-1]


class GeminiCorrigido(GeminiLlmService):
    def _build_payload(self, request):
        contents, config = super()._build_payload(request)
        for conteudo in contents:
            if getattr(conteudo, "role", None) == "function":
                conteudo.role = "user"
        return contents, config

    async def stream_request(self, request):
        contents, config = self._build_payload(request)
        chamadas = []
        motivo = None
        emitiu_texto = False
        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=self.model_name, contents=contents, config=config
            )
            async for chunk in stream:
                texto, ferramentas = self._parse_response_chunk(chunk)
                if texto:
                    emitiu_texto = True
                    yield LlmStreamChunk(content=texto)
                if ferramentas:
                    chamadas.extend(ferramentas)
                if chunk.candidates and chunk.candidates[0].finish_reason:
                    motivo = _motivo(chunk.candidates[0].finish_reason)
        except Exception as erro:
            logger.error("Erro no streaming do Gemini (%s): %s", type(erro).__name__, erro)
            raise

        if chamadas:
            yield LlmStreamChunk(tool_calls=chamadas, finish_reason=motivo or "tool_calls")
        else:
            if not emitiu_texto:
                yield LlmStreamChunk(
                    content=f"O modelo não retornou conteúdo (motivo: {motivo or 'desconhecido'}). "
                    "Tente reformular a pergunta."
                )
            yield LlmStreamChunk(finish_reason=motivo or "stop")
