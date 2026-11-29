"""Classificador local (regras): usa só nomes e características agregadas.

Classifica em dois níveis, como pede a regra de negócio:
  * tipo geral   -> COMUM | SENSÍVEL | FINANCEIRO | COMPORTAMENTAL
  * tipo específico -> CPF, E-MAIL, ENDEREÇO, ...
e indica se o dado é pessoal (identifica ou se refere a uma pessoa natural).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace

from .models import Classificacao

LIMIAR_CONTEUDO = 0.7

DADO_ID_TECNICO = "IDENTIFICADOR TÉCNICO"
DADO_OUTRO = "OUTRO"


def tokens_do_nome(nome: str) -> set[str]:
    """'dataNascimento', 'data_nascimento' e 'endereco.cep' viram conjuntos de palavras."""
    nome = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", nome)
    nome = unicodedata.normalize("NFD", nome)
    nome = "".join(c for c in nome if not unicodedata.combining(c)).lower()
    toks = {t for t in re.split(r"[^a-z0-9]+", nome) if t}
    toks |= {t[:-1] for t in toks if len(t) > 3 and t.endswith("s")}  # plural simples
    return toks


# (palavras-gatilho, categoria, dado específico, pessoal, confiança)
# A ordem importa: a primeira regra que casar vence.
_REGRAS_NOME: list[tuple[set[str], str, str, bool, float]] = [
    # --- sensíveis (LGPD, art. 5º, II) ---
    ({"saude", "doenca", "cid", "diagnostico", "medicamento", "deficiencia", "laudo"},
     "SENSÍVEL", "DADO DE SAÚDE", True, 0.88),
    ({"religiao", "crenca"}, "SENSÍVEL", "RELIGIÃO", True, 0.9),
    ({"raca", "etnia"}, "SENSÍVEL", "ORIGEM RACIAL/ÉTNICA", True, 0.9),
    ({"biometria", "biometrico", "genetico", "genetica"},
     "SENSÍVEL", "DADO BIOMÉTRICO/GENÉTICO", True, 0.9),
    ({"sindicato", "sindical", "sindicalizado"}, "SENSÍVEL", "FILIAÇÃO SINDICAL", True, 0.9),
    ({"partido", "politico"}, "SENSÍVEL", "OPINIÃO POLÍTICA", True, 0.88),
    ({"sexual"}, "SENSÍVEL", "ORIENTAÇÃO SEXUAL", True, 0.9),
    # --- identificadores diretos ---
    ({"cpf"}, "COMUM", "CPF", True, 0.92),
    ({"cnpj"}, "COMUM", "CNPJ", False, 0.92),
    ({"rg", "identidade"}, "COMUM", "RG", True, 0.9),
    ({"cnh"}, "COMUM", "CNH", True, 0.92),
    ({"passaporte"}, "COMUM", "PASSAPORTE", True, 0.92),
    ({"email", "mail"}, "COMUM", "E-MAIL", True, 0.94),
    ({"telefone", "celular", "fone", "whatsapp", "phone", "tel"}, "COMUM", "TELEFONE", True, 0.94),
    ({"nascimento", "nasc", "aniversario", "birth", "birthday"},
     "COMUM", "DATA DE NASCIMENTO", True, 0.94),
    ({"endereco", "logradouro", "rua", "bairro", "cep", "address"},
     "COMUM", "ENDEREÇO", True, 0.9),
    ({"cidade", "municipio", "uf"}, "COMUM", "ENDEREÇO", True, 0.82),
    ({"latitude", "longitude", "lat", "lng", "geolocalizacao", "gps"},
     "COMUM", "GEOLOCALIZAÇÃO", True, 0.88),
    ({"genero", "sexo"}, "COMUM", "GÊNERO", True, 0.85),
    ({"profissao", "cargo", "ocupacao"}, "COMUM", "CARGO/PROFISSÃO", True, 0.75),
    # --- financeiros ---
    ({"salario", "remuneracao", "renda", "rendimento"}, "FINANCEIRO", "RENDA/SALÁRIO", True, 0.95),
    ({"cartao", "card"}, "FINANCEIRO", "NÚMERO DE CARTÃO", True, 0.85),
    ({"agencia", "iban", "pix", "saldo"}, "FINANCEIRO", "DADO BANCÁRIO", True, 0.88),
    ({"valor", "preco", "price", "amount", "custo", "desconto", "receita", "fatura"},
     "FINANCEIRO", "VALOR MONETÁRIO", False, 0.85),
    # --- comportamentais ---
    ({"ip"}, "COMPORTAMENTAL", "ENDEREÇO IP", True, 0.9),
    ({"navegacao", "preferencia", "interesse", "clique", "click", "cookie",
      "sessao", "dispositivo", "device", "agent"},
     "COMPORTAMENTAL", "COMPORTAMENTO ONLINE", True, 0.8),
]

_PALAVRAS_NOME = {"nome", "name", "sobrenome", "apelido"}
_NOME_PROPRIO_COMPOSTO = {"sobrenome", "completo", "mae", "pai", "social", "apelido"}
_ENTIDADES_NAO_PESSOA = {
    "produto", "categoria", "empresa", "fantasia", "arquivo", "campanha", "servico",
    "marca", "loja", "departamento", "setor", "pedido", "item", "cargo", "banco",
}
_TABELAS_DE_PESSOA = {
    "cliente", "funcionario", "usuario", "pessoa", "titular", "paciente", "aluno",
    "candidato", "contato", "lead", "colaborador", "socio", "responsavel", "motorista",
    "user", "customer", "employee", "person", "patient", "member", "membro",
}


def termina_em_id(nome: str) -> bool:
    """'cliente_id', 'clienteId', '_id' e 'pedidos[].produto_id' apontam para registros."""
    nome = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", nome).lower()
    return re.search(r"(?:^|[^a-z0-9])id$", nome) is not None


def _por_nome(container: str, coluna: str) -> Classificacao | None:
    if termina_em_id(coluna):
        return Classificacao("COMUM", DADO_ID_TECNICO, False, 0.86, "local")
    t = tokens_do_nome(coluna)
    for gatilhos, categoria, dado, pessoal, conf in _REGRAS_NOME:
        if t & gatilhos:
            return Classificacao(categoria, dado, pessoal, conf, "local")

    if t & _PALAVRAS_NOME:
        if t & _ENTIDADES_NAO_PESSOA:
            return Classificacao("COMUM", "NOME DE ENTIDADE", False, 0.8, "local")
        t_tab = tokens_do_nome(container)
        if t & _NOME_PROPRIO_COMPOSTO or t_tab & _TABELAS_DE_PESSOA:
            return Classificacao("COMUM", "NOME", True, 0.92, "local")
        if t_tab & _ENTIDADES_NAO_PESSOA:
            return Classificacao("COMUM", "NOME DE ENTIDADE", False, 0.8, "local")
        # Ambíguo: assume pessoal (mais seguro na LGPD) e deixa o LLM refinar.
        return Classificacao("COMUM", "NOME", True, 0.6, "local")

    if "id" in t or "uuid" in t:
        return Classificacao("COMUM", DADO_ID_TECNICO, False, 0.86, "local")
    return None


def _por_conteudo(f: dict[str, float]) -> Classificacao | None:
    if not f.get("quantidade_amostrada"):
        return None
    lim = LIMIAR_CONTEUDO
    if max(f["taxa_cpf_valido"], f["taxa_cpf_formatado"]) >= lim:
        return Classificacao("COMUM", "CPF", True, 0.99, "local")
    if f["taxa_cnpj_valido"] >= lim:
        return Classificacao("COMUM", "CNPJ", False, 0.97, "local")
    if f["taxa_cartao_valido"] >= lim:
        return Classificacao("FINANCEIRO", "NÚMERO DE CARTÃO", True, 0.96, "local")
    if f["taxa_email"] >= lim:
        return Classificacao("COMUM", "E-MAIL", True, 0.98, "local")
    # Colunas numéricas com 10+ dígitos (ids, pedidos) imitam telefone: só por nome.
    if f["taxa_telefone"] >= lim and f["taxa_numerico"] < lim:
        return Classificacao("COMUM", "TELEFONE", True, 0.97, "local")
    if f["taxa_cep"] >= lim:
        return Classificacao("COMUM", "ENDEREÇO", True, 0.95, "local")
    if f["taxa_ip"] >= lim:
        return Classificacao("COMPORTAMENTAL", "ENDEREÇO IP", True, 0.93, "local")
    if f["taxa_uuid"] >= lim:
        return Classificacao("COMUM", DADO_ID_TECNICO, False, 0.9, "local")
    return None


def classificar_local(
    container: str, coluna: str, tipo_sql: str, features: dict[str, float]
) -> Classificacao:
    """Combina evidência de conteúdo (agregada) e de nome."""
    conteudo = _por_conteudo(features)
    nome = _por_nome(container, coluna)

    if conteudo and nome:
        if conteudo.dado == nome.dado:
            conf = round(min(0.99, max(conteudo.confianca, nome.confianca) + 0.02), 2)
            return replace(conteudo, confianca=conf)
        # Conteúdo prevalece sobre o nome, mas com confiança menor por haver conflito.
        return replace(conteudo, confianca=round(conteudo.confianca * 0.9, 2))
    if conteudo:
        return conteudo
    if nome:
        if features.get("quantidade_amostrada", 0) == 0:  # coluna vazia: só o nome
            return replace(nome, confianca=round(max(nome.confianca - 0.1, 0.3), 2))
        return nome
    if features.get("taxa_data", 0) >= LIMIAR_CONTEUDO:
        return Classificacao("COMUM", "DATA", False, 0.75, "local")
    return Classificacao("COMUM", DADO_OUTRO, False, 0.6, "local")
