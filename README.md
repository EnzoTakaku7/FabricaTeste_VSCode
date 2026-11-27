# Privacy Discovery | LGPD

Aplicação local para descoberta e classificação de dados pessoais, construída sobre o **Agent e ToolRegistry do Vanna 2.0.2**, com Gemini, FastAPI e interface própria em HTML/CSS/JS. O projeto mantém o pipeline e os testes da versão anterior, mas substitui a interface genérica do Vanna por um fluxo específico de privacidade. O agente não tem ferramenta de SQL arbitrário nem acesso a registros reais.

## 1. Executar no VS Code (Windows)

Recomendado: Python 3.11 ou 3.12. Abra esta pasta no VS Code e, no terminal PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-vanna.txt
Copy-Item .env.example .env
```

Abra `.env` e preencha `GOOGLE_API_KEY` com uma chave do Google AI Studio (não compartilhe a chave). `GEMINI_MODEL=gemini-2.5-flash` é configurável. Em seguida:

```powershell
python vanna_app.py
```

Abra http://127.0.0.1:8000. Selecione **SQLite · demonstração**, clique em **Mapear dados** e faça perguntas. O inventário e PDF funcionam sem chave; o chat de IA requer uma chave válida e acesso à API. Para habilitar também o refinamento de classificações ambíguas, marque **Refinar com Gemini**. Não cole dados pessoais reais no chat.

No Linux/macOS, use `python3 -m venv .venv`, `source .venv/bin/activate` e `cp .env.example .env`. Alternativa: `uvicorn web_app:app --host 127.0.0.1 --port 8000 --no-access-log`.

## 2. Arquitetura e integração com Vanna

```text
Frontend próprio -> FastAPI -> Agent Vanna -> Gemini
                         |          |-> mapear_fonte_configurada
                         |          |-> consultar_relatorio_discovery
                         |          |-> apresentar_relatorio
                         v                     |
                    DiscoveryService <--------+
                         |
             conectores SQL / Mongo / JSON
                         |
              amostragem local + features
                         |
                heurísticas + IA opcional
                         |
              inventário em RAM -> chat/PDF
```

- `vanna_app.py`: construção do agente, registro das ferramentas, adaptação Gemini e inicialização da interface própria.
- `vanna_relatorio.py`: ferramentas de descoberta, consulta e apresentação do inventário; prompt LGPD e máscara de padrões pessoais.
- `web_app.py`: endpoints próprios, sem rotas genéricas Vanna, validação e coordenação das operações.
- `discovery_service.py`: serviço utilizado tanto pela interface quanto pelas ferramentas Vanna. A IA nunca decide caminhos, credenciais ou consultas SQL arbitrárias; sem mapa, pode mapear apenas a fonte configurada no servidor (ou demo).
- `data_discovery/`: classificação local, conectores, expansão JSON/Base64, descriptografia autorizada e PDF.
- `frontend/`: layout responsivo, conversa com contexto, sugestões, filtros, métricas, avisos e download PDF.

## 3. Fontes e exemplos

| Fonte | Como conectar |
|---|---|
| SQLite | Caminho local existente; demo cria somente banco fictício |
| PostgreSQL | `postgresql+psycopg://usuario:senha@localhost:5432/banco` (`pip install psycopg[binary]`) |
| MySQL/MariaDB | `mysql+pymysql://usuario:senha@localhost:3306/banco` (`pip install pymysql`) |
| SQL Server | `mssql+pyodbc://usuario:senha@localhost/banco?driver=ODBC+Driver+18+for+SQL+Server` (`pip install pyodbc`, driver ODBC instalado no sistema) |
| MongoDB | URI e nome do banco (`pymongo` instalado pelas dependências) |
| JSON/JSONL | Caminho local, por exemplo `exemplos/dados_ficticios.json` |

Para bancos SQL, deixe schema em branco para o padrão, informe um schema específico ou `*` para tentar os schemas não sistêmicos acessíveis. Use um usuário com permissões de leitura, inclusive em NoSQL; URLs com caracteres especiais em senhas precisam de percent-encoding. `.env` também permite `DATABASE_URL`, `DATABASE_SCHEMA`, `MONGODB_URI`, `MONGODB_DB`.

## 4. Novas detecções

- JSON em colunas SQL: percorre objetos e listas, identificando caminhos como `payload.contatos[].email` (JSON nativo ou texto JSON).
- Arquivo JSON/JSONL: lê localmente sem criar cópia. JSON convencional até 8 MiB de caracteres, com amostra dos primeiros elementos do array raiz; JSONL lê os primeiros registros até o limite. Objetos únicos são analisados com limites internos.
- CPF e e-mail dentro de textos: pesquisa ocorrências, inclusive após os primeiros 512 caracteres, com validação dos dígitos do CPF. Pode registrar vários tipos de dado no mesmo campo.
- Base64: padrão convencional e URL-safe, com ou sem prefixo `base64:`; decodifica texto UTF-8 e JSON de forma limitada, localmente.
- Criptografia: Fernet (`fernet:<token>` ou token iniciado por `gAAAAA`) e AES-GCM (`aesgcm:<base64(nonce de 12 bytes + ciphertext + tag de 16 bytes)>`, sem AAD). Configure respectivamente `DISCOVERY_FERNET_KEY` (chave Fernet) e `DISCOVERY_AESGCM_KEY` (chave AES de 16/24/32 bytes codificada em Base64) no `.env`, somente se autorizado. Chaves incorretas, hashes e formatos opacos geram aviso; não existe quebra de criptografia ou descoberta garantida de ciphertext desconhecido. Criptografia transparente do banco depende de acesso legítimo pelo driver.

### Testar a criptografia com dados fictícios

```python
from cryptography.fernet import Fernet
chave = Fernet.generate_key()
token = Fernet(chave).encrypt(b'demo@exemplo.test')
# Use chave.decode() em DISCOVERY_FERNET_KEY e "fernet:" + token.decode()
# como valor de um campo de um JSON exclusivamente fictício.
```

## 5. Regras de privacidade e cobertura

Amostras existem transitoriamente em RAM, e os relatórios guardam apenas metadados, categorias e estatísticas. Não se escreve amostra, conteúdo decodificado/descriptografado, credencial ou chave em relatório. O modelo externo recebe nomes de estruturas, tipos, estatísticas/classificações e texto da pergunta; a máscara de CPF/e-mail/telefone é apenas uma defesa parcial, não um anonimização de texto livre. Não use nomes de pessoas ou outros identificadores em perguntas ou como chaves/nomes de campos; o projeto assume nomes de estruturas sem dados pessoais. Chaves JSON fora do padrão de identificador são omitidas. Metadados podem ser confidenciais; autorize o envio à API antes de habilitá-la. A classificação é estimativa; categorias financeiro e comportamental são categorias de negócio, não equivalem automaticamente a dados sensíveis legais.

Amostragem SQL: consulta limitada por coluna, não necessariamente aleatória, pode haver custo de varredura no banco para localizar não nulos. MongoDB: esquema inferido por amostragem, portanto não exaustivo. Limites de texto (1 MiB de caracteres), níveis (12), campos derivados (500) e arrays internos evitam expansão descontrolada; valores além dos limites ou criptografia não suportada podem escapar. O inventário mostra achados, não uma certificação de ausência nem uma busca de pessoa específica. Revise resultados antes de tomar decisões LGPD.

Aplicação local, monousuário, sem autenticação de produção. Não exponha a rede; para implantar em empresa, adicione autenticação, autorização por fonte, isolamento de sessão, TLS, política de metadados e revisão de segurança. O histórico de chat e relatório ficam em memória até reiniciar; o navegador não usa armazenamento local. Ao mapear outra fonte, a conversa do agente é reiniciada e PDFs de relatórios antigos são invalidados. O PDF é gerado em memória e baixado apenas mediante ação do usuário.

## 6. CLI e testes

A CLI original continua disponível:

```bash
python main.py --sem-llm
python main.py --json exemplos/dados_ficticios.json --sem-llm
python main.py --sqlite banco.db --amostra 50 --sem-llm
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

A CLI exporta metadados em CSV, JSON e Markdown; interface web produz PDF. Os testes incluem classificação, privacidade, JSON, texto longo, Base64, Fernet, AES-GCM, API e PDF. A suíte Vanna usa modelo simulado; a integração real exige dependências, chave e conexão. Ver `VALIDACAO.md` para resultados da entrega.
