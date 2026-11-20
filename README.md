# FabricaTeste — Data Discovery (LGPD)

Ferramenta que **mapeia e classifica dados pessoais em bancos de dados** para que a
empresa consiga atender pedidos de titulares (acesso/exclusão) sem busca manual.

## Regras de negócio e onde estão implementadas

| Regra | Implementação |
|---|---|
| Identificar o esquema automaticamente | `connectors/sql.py` (SQLAlchemy: tabelas, visões, colunas, PK, FK) e `connectors/mongo.py` (campos inferidos por amostragem, inclusive aninhados) |
| Classificar por **amostragem**, sem percorrer todas as linhas | `SELECT ... LIMIT n` por coluna (SQL) e `$sample` (MongoDB). Nenhum `COUNT(*)` nem varredura completa |
| Tipo geral (COMUM, SENSÍVEL, FINANCEIRO, COMPORTAMENTAL) e específico (CPF, e-mail, endereço...) | `classifier.py` (regras por conteúdo agregado + nome) e `llm.py` (Gemini só para casos ambíguos) |
| **Nunca reter ou re-armazenar o valor real** | `features.py` reduz a amostra a números e a descarta; relatório, prompts do Gemini e logs só têm metadados. Garantido por testes (`tests/test_pipeline_privacidade.py`) |
| Relatório "a coluna X da tabela Y contém CPF" | `report.py`: CSV, JSON e Markdown, com índice "onde está cada tipo de dado" |
| SQL e NoSQL | SQLite, PostgreSQL, MySQL, SQL Server (via SQLAlchemy + driver) e MongoDB |

## Instalação (Windows / VS Code)

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

A chave do Gemini é **opcional**. Sem ela (ou com `--sem-llm`) tudo funciona com o classificador local.

## Uso

```powershell
python main.py                                  # demonstração (cria empresa_teste.db, banco fictício)
python main.py --sqlite meu_banco.db
python main.py --url "postgresql+psycopg://usuario:senha@host/banco"   # instale o driver: pip install psycopg
python main.py --mongo-uri "mongodb://host:27017" --mongo-db minha_base
python main.py --amostra 50 --sem-llm --saida relatorios
```

Gera `relatorio_data_discovery.csv`, `.json` e `.md`. Em produção, use **credenciais somente leitura**.

### O que é enviado ao Gemini
Somente: nome da tabela/coluna, tipo SQL, estatísticas agregadas (ex.: "100% das amostras têm formato de e-mail")
e a sugestão local. Só colunas com confiança local abaixo de 90% são enviadas, em **uma chamada por tabela**.
O payload é validado antes do envio: qualquer característica não numérica é bloqueada.

## Interface de chat Vanna (opcional)

```powershell
pip install -r requirements-vanna.txt
python main.py          # gera o relatório
python vanna_app.py     # http://127.0.0.1:8000
```

O chat responde perguntas como "onde há CPF?" consultando **apenas o relatório**.
Ele não executa SQL nem lê registros. Se o usuário digitar CPF/e-mail/telefone no chat, o dado é mascarado antes de chegar ao modelo.

> **Por que não usar o `RunSqlTool` do Vanna?** Ele envia linhas reais ao LLM, grava o resultado das consultas
> em CSV no disco e executa qualquer SQL (inclusive `DROP`). Isso viola a regra de nunca reter valores reais.
> O servidor do Vanna também sobe por padrão em `0.0.0.0` (exposto na rede); aqui fica em `127.0.0.1`.

## Testes

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

## Limitações conhecidas

- A amostra são as primeiras *n* linhas não nulas de cada coluna (rápido, sem varrer a tabela). Dados raros que só aparecem depois dessas linhas podem passar despercebidos; aumente `--amostra` se necessário.
- Em MongoDB o esquema é inferido por `$sample`; campos muito raros podem não aparecer.
- Referências a titulares (`cliente_id`) em bancos sem FK declarada são inferidas pelo nome (marcadas como "inferida", confiança menor).
- Modelos Gemini 3.x exigem "thought signatures" em tool calling, que o Vanna 2.0.2 não repassa. Use `gemini-2.5-flash` (padrão) na interface de chat.
