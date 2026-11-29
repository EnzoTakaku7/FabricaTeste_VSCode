import random

from data_discovery.classifier import classificar_local, tokens_do_nome
from data_discovery.demo import _cpf_ficticio
from data_discovery.features import calcular_features, cartao_valido, cnpj_valido, cpf_valido


def test_cpf_valido_e_invalido():
    rng = random.Random(1)
    assert all(cpf_valido(_cpf_ficticio(rng)) for _ in range(50))
    assert not cpf_valido("111.111.111-11")
    assert not cpf_valido("123.456.789-00")
    assert not cpf_valido("abc")


def test_cnpj_e_cartao():
    assert cnpj_valido("11.222.333/0001-81")
    assert not cnpj_valido("11.222.333/0001-82")
    assert cartao_valido("4111 1111 1111 1111")  # número de teste público (Luhn)
    assert not cartao_valido("4111 1111 1111 1112")


def test_features_sao_apenas_numeros():
    f = calcular_features(["a@b.com", "c@d.org", None, b"bin"])
    assert f["quantidade_amostrada"] == 2
    assert f["taxa_email"] == 1.0
    assert all(isinstance(v, float) for v in f.values())


def test_features_amostra_vazia():
    f = calcular_features([])
    assert f["quantidade_amostrada"] == 0 and f["taxa_email"] == 0.0


def test_tokens():
    assert {"data", "nascimento"} <= tokens_do_nome("dataNascimento")
    assert {"endereco", "cep"} <= tokens_do_nome("endereco.cep")
    assert "email" in tokens_do_nome("emails")


def _c(container, coluna, valores):
    return classificar_local(container, coluna, "TEXT", calcular_features(valores))


def test_cpf_por_conteudo_mesmo_com_nome_opaco():
    rng = random.Random(3)
    r = _c("t", "documento", [_cpf_ficticio(rng) for _ in range(10)])
    assert r.dado == "CPF" and r.pessoal and r.categoria == "COMUM"


def test_email_por_conteudo():
    assert _c("t", "contato", [f"u{i}@ex.com" for i in range(5)]).dado == "E-MAIL"


def test_sensivel_por_nome():
    r = _c("pacientes", "diagnostico", ["x", "y"])
    assert r.categoria == "SENSÍVEL" and r.pessoal


def test_comportamental_ip_por_conteudo():
    r = _c("acessos", "origem", ["200.10.10.1", "10.0.0.5", "8.8.8.8"])
    assert r.categoria == "COMPORTAMENTAL" and r.dado == "ENDEREÇO IP"


def test_financeiro_cartao_por_conteudo():
    r = _c("pagamentos", "numero", ["4111111111111111"] * 4)
    assert r.categoria == "FINANCEIRO" and r.dado == "NÚMERO DE CARTÃO"


def test_nome_depende_do_contexto_da_tabela():
    assert _c("clientes", "nome", ["Ana"]).pessoal
    assert not _c("produtos", "nome", ["Mouse"]).pessoal
    assert not _c("produtos", "nome_produto", ["Mouse"]).pessoal


def test_numerico_longo_nao_vira_telefone():
    r = _c("pedidos", "numero", [1234567890 + i for i in range(10)])
    assert r.dado != "TELEFONE"


def test_coluna_id_nao_e_cartao():
    assert _c("t", "card_id", [1, 2, 3]).dado == "IDENTIFICADOR TÉCNICO"
