"""Data Discovery: mapeia e classifica dados pessoais em bancos de dados (LGPD).

Regra central: os valores reais lidos na amostragem existem apenas em memória,
durante o cálculo das características agregadas. Nunca são gravados, exibidos,
registrados em log nem enviados a nenhum serviço externo.
"""

from .models import ColunaInfo, ContainerSchema, Classificacao, ItemRelatorio, Relatorio
from .pipeline import executar_data_discovery

__all__ = [
    "ColunaInfo",
    "ContainerSchema",
    "Classificacao",
    "ItemRelatorio",
    "Relatorio",
    "executar_data_discovery",
]
