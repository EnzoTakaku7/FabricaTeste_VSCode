# Validação da entrega

Ambiente de testes: Python 3.13 no contêiner, com SQLAlchemy, FastAPI, ReportLab e cryptography disponíveis. Para rodar o projeto completo, recomenda-se Python 3.11/3.12 conforme README.

- 27 testes aprovados (`test_features_classifier.py`, `test_pipeline_privacidade.py`, `test_llm.py`, `test_extended_discovery.py`). Os testes do Gemini nesta seleção usam cliente simulado, não a API externa.
- `python -m compileall -q .`: sintaxe Python aprovada.
- `node --check frontend/app.js`: sintaxe JavaScript aprovada.
- TestClient: página inicial, mapeamento de JSON e SQLite, relatório e PDF, validação de parâmetros, bloqueio de origem externa e resposta informativa sem chave Gemini.
- PDF de exemplo gerado e renderizado com dados fictícios.

**Não executados:** suíte `test_vanna.py`, `test_mongo.py`, chamadas reais ao Gemini, navegação interativa em navegador e conexões reais PostgreSQL/MySQL/SQL Server/MongoDB. O ambiente não disponibilizou pacotes Vanna, google-genai, pymongo ou mongomock e o instalador não conseguiu obter dependências externas. A implementação Vanna segue as interfaces 2.0.2 já adotadas pelo projeto original e as assinaturas da versão consultadas. Não foi simulada aprovação desses testes. Execute a suíte integral e teste uma chave válida no ambiente de desenvolvimento antes de apresentar a integração como validada.
