# Relatório de Data Discovery

- Fonte: `sqlite:////home/enzo/Downloads/FabricaTeste_VSCode-samos-67/empresa_teste.db`
- Gerado em: 20/11/2026 00:52
- 4 tabelas/coleções, 23 colunas, 12 com dados pessoais

## Onde estão os dados pessoais

- **CARGO/PROFISSÃO**: `funcionarios.cargo`
- **CPF**: `clientes.cpf`, `funcionarios.cpf`
- **DATA DE NASCIMENTO**: `clientes.data_nascimento`
- **E-MAIL**: `clientes.email`, `funcionarios.email_corporativo`
- **ENDEREÇO**: `clientes.cidade`
- **NOME**: `clientes.nome`, `funcionarios.nome`
- **REFERÊNCIA A TITULAR (clientes)**: `pedidos.cliente_id`
- **RENDA/SALÁRIO**: `funcionarios.salario`
- **TELEFONE**: `clientes.telefone`

## Detalhamento

- A coluna id da tabela clientes contém identificador técnico (não identificado como dado pessoal) — confiança 86% (local)
- A coluna nome da tabela clientes contém NOME (dado pessoal, comum) — confiança 92% (local)
- A coluna cpf da tabela clientes contém CPF (dado pessoal, comum) — confiança 99% (local)
- A coluna email da tabela clientes contém E-MAIL (dado pessoal, comum) — confiança 99% (local)
- A coluna telefone da tabela clientes contém TELEFONE (dado pessoal, comum) — confiança 99% (local)
- A coluna data_nascimento da tabela clientes contém DATA DE NASCIMENTO (dado pessoal, comum) — confiança 94% (local)
- A coluna cidade da tabela clientes contém ENDEREÇO (dado pessoal, comum) — confiança 82% (local)
- A coluna id da tabela funcionarios contém identificador técnico (não identificado como dado pessoal) — confiança 86% (local)
- A coluna nome da tabela funcionarios contém NOME (dado pessoal, comum) — confiança 92% (local)
- A coluna cargo da tabela funcionarios contém CARGO/PROFISSÃO (dado pessoal, comum) — confiança 75% (local)
- A coluna salario da tabela funcionarios contém RENDA/SALÁRIO (dado pessoal, financeiro) — confiança 95% (local)
- A coluna email_corporativo da tabela funcionarios contém E-MAIL (dado pessoal, comum) — confiança 99% (local)
- A coluna cpf da tabela funcionarios contém CPF (dado pessoal, comum) — confiança 99% (local)
- A coluna id da tabela pedidos contém identificador técnico (não identificado como dado pessoal) — confiança 86% (local)
- A coluna cliente_id da tabela pedidos contém REFERÊNCIA A TITULAR (clientes) (dado pessoal, comum) — confiança 90% (referência)
- A coluna produto_id da tabela pedidos contém identificador técnico (não identificado como dado pessoal) — confiança 86% (local)
- A coluna valor da tabela pedidos contém valor monetário (não identificado como dado pessoal) — confiança 85% (local)
- A coluna data_pedido da tabela pedidos contém data (não identificado como dado pessoal) — confiança 75% (local)
- A coluna id da tabela produtos contém identificador técnico (não identificado como dado pessoal) — confiança 86% (local)
- A coluna nome_produto da tabela produtos contém nome de entidade (não identificado como dado pessoal) — confiança 80% (local)
- A coluna preco da tabela produtos contém valor monetário (não identificado como dado pessoal) — confiança 85% (local)
- A coluna estoque da tabela produtos contém outro (não identificado como dado pessoal) — confiança 60% (local)
- A coluna categoria da tabela produtos contém outro (não identificado como dado pessoal) — confiança 60% (local)

## Avisos

- Gemini desativado (erro 404); verifique GOOGLE_API_KEY e GEMINI_MODEL. Usando só o classificador local.

_Este relatório não contém valores dos registros, apenas metadados._
