"""Refinamento opcional da classificação com o Gemini.

PRIVACIDADE: o que sai para a API é APENAS
  * nome da tabela/coleção e da coluna/campo,
  * tipo SQL declarado,
  * estatísticas agregadas (taxas e médias numéricas),
  * a sugestão do classificador local.
Valores de linhas nunca fazem parte do payload; ``validar_payload`` garante
que toda característica enviada é numérica.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable

from .models import CATEGORIAS, Classificacao

_ERROS_PERMANENTES = {400, 401, 403, 404}


@dataclass(frozen=True)
class ColunaParaLLM:
    coluna: str
    tipo_sql: str
    features: dict[str, float]
    sugestao_local: Classificacao


def validar_payload(payload: dict[str, Any]) -> None:
    """Falha se qualquer característica não for número (defesa contra vazamento)."""
    for col in payload["colunas"]:
        for chave, valor in col["caracteristicas_agregadas"].items():
            if isinstance(valor, bool) or not isinstance(valor, (int, float)):
                raise ValueError(f"Característica não numérica bloqueada: {chave}")


def montar_payload(container: str, tipo_container: str, colunas: list[ColunaParaLLM]) -> dict[str, Any]:
    payload = {
        "container": container,
        "tipo_container": tipo_container,
        "colunas": [
            {
                "coluna": c.coluna,
                "tipo_sql": c.tipo_sql,
                "caracteristicas_agregadas": c.features,
                "sugestao_local": {
                    "categoria": c.sugestao_local.categoria,
                    "dado": c.sugestao_local.dado,
                    "pessoal": c.sugestao_local.pessoal,
                    "confianca": c.sugestao_local.confianca,
                },
            }
            for c in colunas
        ],
    }
    validar_payload(payload)
    return payload


_PROMPT = (
    "Você classifica colunas de bancos de dados para uma ferramenta de data discovery (LGPD). "
    "Não há valores reais no conteúdo: apenas nomes, tipos e estatísticas agregadas.\n"
    "Para cada coluna informe:\n"
    '  "coluna": o nome exato recebido;\n'
    '  "categoria": COMUM | SENSÍVEL | FINANCEIRO | COMPORTAMENTAL;\n'
    '  "dado": tipo específico curto em maiúsculas (ex.: CPF, E-MAIL, ENDEREÇO, NOME, TELEFONE);\n'
    '  "pessoal": true se identifica ou se refere a uma pessoa natural;\n'
    '  "confianca": número de 0 a 1.\n'
    "Responda SOMENTE com um array JSON, um objeto por coluna recebida.\n\n"
)


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c))


def interpretar_resposta(texto: str, esperadas: set[str]) -> dict[str, Classificacao]:
    """Valida a resposta do modelo; entradas inválidas são ignoradas (cai no local)."""
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", (texto or "").strip())
    bruto = json.loads(texto)
    if isinstance(bruto, dict):
        bruto = bruto.get("colunas", [])
    validas = {_sem_acento(c): c for c in CATEGORIAS}
    saida: dict[str, Classificacao] = {}
    for obj in bruto:
        try:
            coluna = str(obj["coluna"])
            if coluna not in esperadas:
                continue
            cat = _sem_acento(str(obj["categoria"]).upper().strip())
            if cat == "PESSOAL":  # o modelo pode usar o rótulo antigo
                cat = "COMUM"
            if cat not in validas:
                continue
            dado = str(obj["dado"]).strip().upper()[:60] or "OUTRO"
            pessoal = obj["pessoal"] if isinstance(obj["pessoal"], bool) else str(obj["pessoal"]).lower() == "true"
            conf = max(0.0, min(1.0, float(obj["confianca"])))
            saida[coluna] = Classificacao(validas[cat], dado, pessoal, round(conf, 2), "gemini")
        except (KeyError, TypeError, ValueError):
            continue
    return saida


class ClassificadorGemini:
    def __init__(
        self,
        api_key: str,
        modelo: str = "gemini-2.5-flash",
        cliente: Any = None,
        tentativas: int = 3,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self.modelo = modelo
        self.tentativas = tentativas
        self._dormir = dormir
        self.desativado = False  # vira True após erro permanente (chave inválida etc.)
        self.avisos: list[str] = []
        if cliente is None:
            from google import genai

            cliente = genai.Client(api_key=api_key)
        self._cliente = cliente

    def classificar_lote(
        self, container: str, tipo_container: str, colunas: list[ColunaParaLLM]
    ) -> dict[str, Classificacao]:
        if self.desativado or not colunas:
            return {}
        from google.genai import types

        payload = montar_payload(container, tipo_container, colunas)
        prompt = _PROMPT + json.dumps(payload, ensure_ascii=False)
        config = types.GenerateContentConfig(response_mime_type="application/json", temperature=0)

        for tentativa in range(1, self.tentativas + 1):
            try:
                resp = self._cliente.models.generate_content(
                    model=self.modelo, contents=prompt, config=config
                )
                return interpretar_resposta(resp.text, {c.coluna for c in colunas})
            except Exception as erro:  # noqa: BLE001
                codigo = getattr(erro, "code", None)
                if codigo in _ERROS_PERMANENTES:
                    self.desativado = True
                    self.avisos.append(
                        f"Gemini desativado (erro {codigo}); verifique GOOGLE_API_KEY e GEMINI_MODEL. "
                        "Usando só o classificador local."
                    )
                    return {}
                if tentativa == self.tentativas:
                    self.avisos.append(
                        f"Gemini indisponível para {container} ({type(erro).__name__}); usado o classificador local."
                    )
                    return {}
                self._dormir(2 ** (tentativa - 1))
        return {}
