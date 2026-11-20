from vanna.integrations.google import GeminiLlmService
from vanna.core.llm import LlmStreamChunk


class GeminiCorrigido(GeminiLlmService):

    async def stream_request(self, request):
        contents, config = self._build_payload(request)

        stream = self._client.models.generate_content_stream(
            model=self.model_name,
            contents=contents,
            config=config,
        )

        chamadas = []
        motivo_final = None

        for chunk in stream:
            texto, ferramentas = self._parse_response_chunk(chunk)

            if texto:
                yield LlmStreamChunk(content=texto)

            if ferramentas:
                chamadas.extend(ferramentas)

            if chunk.candidates:
                motivo_final = str(
                    chunk.candidates[0].finish_reason
                ).lower()

        if chamadas:
            yield LlmStreamChunk(
                tool_calls=chamadas,
                finish_reason=motivo_final,
            )
        else:
            yield LlmStreamChunk(
                finish_reason=motivo_final or "stop"
            )
