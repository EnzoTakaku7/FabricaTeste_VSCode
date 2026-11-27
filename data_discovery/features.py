"""Cálculo de características agregadas de uma amostra de valores.

PRIVACIDADE: ``calcular_features`` recebe valores reais e devolve somente
números (taxas e médias). Os valores não são guardados em nenhuma estrutura
que sobreviva à chamada, não são logados e não aparecem no retorno.
"""

from __future__ import annotations

import ipaddress
import re
import uuid
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

_MAX_CHARS = 1024 * 1024  # limita custo de regex em textos enormes

_RE_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_RE_CPF_FORMATADO = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
_RE_CPF_QUALQUER = re.compile(r"[0-9]{3}\.?[0-9]{3}\.?[0-9]{3}-?[0-9]{2}")
_RE_CNPJ = re.compile(r"\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}")
_RE_TELEFONE = re.compile(r"(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}-?\d{4}")
_RE_CEP = re.compile(r"\d{5}-\d{3}")
_RE_DATA_ISO = re.compile(
    r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?"
)
_RE_DATA_BR = re.compile(r"\d{2}/\d{2}/\d{4}")
_RE_CARTAO = re.compile(r"[\d -]{13,23}")


def cpf_valido(texto: str) -> bool:
    """Valida CPF pelos dígitos verificadores (aceita com ou sem máscara)."""
    if not _RE_CPF_QUALQUER.fullmatch(texto):
        return False
    d = [int(c) for c in texto if c.isdigit()]
    if len(set(d)) == 1:
        return False
    for n in (9, 10):
        soma = sum(d[i] * (n + 1 - i) for i in range(n))
        if (soma * 10) % 11 % 10 != d[n]:
            return False
    return True


def cnpj_valido(texto: str) -> bool:
    if not _RE_CNPJ.fullmatch(texto):
        return False
    d = [int(c) for c in texto if c.isdigit()]
    if len(set(d)) == 1:
        return False
    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos2 = [6] + pesos1

    def digito(base: list[int], pesos: list[int]) -> int:
        resto = sum(a * b for a, b in zip(base, pesos)) % 11
        return 0 if resto < 2 else 11 - resto

    return digito(d[:12], pesos1) == d[12] and digito(d[:13], pesos2) == d[13]


def cartao_valido(texto: str) -> bool:
    """Número de cartão: 13 a 19 dígitos e checksum de Luhn."""
    if not _RE_CARTAO.fullmatch(texto):
        return False
    d = [int(c) for c in texto if c.isdigit()]
    if not 13 <= len(d) <= 19 or len(set(d)) == 1:
        return False
    soma = 0
    for i, n in enumerate(reversed(d)):
        if i % 2:
            n *= 2
            if n > 9:
                n -= 9
        soma += n
    return soma % 10 == 0


def _ip(texto: str) -> bool:
    try:
        ipaddress.ip_address(texto)
        return True
    except ValueError:
        return False


def _uuid(texto: str) -> bool:
    try:
        uuid.UUID(texto)
        return len(texto) in (32, 36)
    except ValueError:
        return False


def _como_texto(valor: Any) -> str | None:
    if valor is None or isinstance(valor, (bytes, bytearray, memoryview)):
        return None  # binários não são classificados por conteúdo
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    return str(valor)


def calcular_features(valores: Iterable[Any]) -> dict[str, float]:
    """Resume uma amostra em números. Descarta os valores ao terminar."""
    textos: list[str] = []
    numericos = booleanos = total = 0
    for v in valores:
        t = _como_texto(v)
        if t is None:
            continue
        total += 1
        textos.append(t)
        if isinstance(v, bool):
            booleanos += 1
        elif isinstance(v, (int, float, Decimal)):
            numericos += 1

    def taxa(pred) -> float:
        if not total:
            return 0.0
        return round(sum(1 for t in textos if pred(t[:_MAX_CHARS])) / total, 2)

    resultado = {
        "quantidade_amostrada": float(total),
        "cpf_validos": float(sum(1 for t in textos if cpf_valido(t[:_MAX_CHARS]))),
        "email_validos": float(sum(1 for t in textos if _RE_EMAIL.fullmatch(t[:_MAX_CHARS]))),
        "cpf_embutido": float(sum(1 for t in textos if any(cpf_valido(m.group()) for m in re.finditer(r"(?<![0-9])[0-9]{3}\.?[0-9]{3}\.?[0-9]{3}-?[0-9]{2}(?![0-9])", t[:_MAX_CHARS])) and not cpf_valido(t))),
        "email_embutido": float(sum(1 for t in textos if re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", t[:_MAX_CHARS]) and not _RE_EMAIL.fullmatch(t))),
        "taxa_email": taxa(lambda x: _RE_EMAIL.fullmatch(x) is not None),
        "taxa_cpf_formatado": taxa(lambda x: _RE_CPF_FORMATADO.fullmatch(x) is not None),
        "taxa_cpf_valido": taxa(cpf_valido),
        "taxa_cnpj_valido": taxa(cnpj_valido),
        "taxa_cartao_valido": taxa(cartao_valido),
        "taxa_telefone": taxa(lambda x: _RE_TELEFONE.fullmatch(x) is not None),
        "taxa_cep": taxa(lambda x: _RE_CEP.fullmatch(x) is not None),
        "taxa_ip": taxa(_ip),
        "taxa_uuid": taxa(_uuid),
        "taxa_data": taxa(
            lambda x: _RE_DATA_ISO.fullmatch(x) is not None or _RE_DATA_BR.fullmatch(x) is not None
        ),
        "taxa_numerico": round(numericos / total, 2) if total else 0.0,
        "taxa_booleano": round(booleanos / total, 2) if total else 0.0,
        "taxa_valores_distintos": round(len(set(textos)) / total, 2) if total else 0.0,
        "media_tamanho_texto": round(sum(map(len, textos)) / total, 1) if total else 0.0,
    }
    textos.clear()
    return resultado
