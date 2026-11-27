"""Data Discovery: mapeia e classifica dados pessoais em bancos SQL e NoSQL.

Exemplos:
    python main.py                                   # demo: cria/usa empresa_teste.db (SQLite)
    python main.py --sqlite meu_banco.db
    python main.py --url postgresql+psycopg://usuario:senha@host/db
    python main.py --mongo-uri mongodb://host:27017 --mongo-db minha_base
    python main.py --sem-llm                         # só o classificador local

Os valores lidos na amostragem nunca são gravados nem enviados ao Gemini.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from data_discovery.connectors import ConectorMongo, ConectorSQL, ConectorJSON, url_sqlite
from data_discovery.demo import criar_banco
from data_discovery.llm import ClassificadorGemini
from data_discovery.pipeline import executar_data_discovery
from data_discovery.report import imprimir, salvar_csv, salvar_json, salvar_markdown

BASE_DIR = Path(__file__).resolve().parent
DB_DEMO = BASE_DIR / "empresa_teste.db"
NOME_RELATORIO = "relatorio_data_discovery"


def _argumentos() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    fonte = p.add_argument_group("fonte de dados (padrão: banco SQLite de demonstração)")
    fonte.add_argument("--json", metavar="ARQUIVO", help="arquivo JSON/JSONL local")
    fonte.add_argument("--sqlite", metavar="ARQUIVO", help="caminho de um arquivo SQLite")
    fonte.add_argument("--url", metavar="URL", help="URL SQLAlchemy (ou variável DATABASE_URL)")
    fonte.add_argument("--schema", help="schema do banco relacional (ex.: public)")
    fonte.add_argument("--mongo-uri", metavar="URI", help="URI do MongoDB (ou variável MONGODB_URI)")
    fonte.add_argument("--mongo-db", metavar="NOME", help="banco MongoDB (ou variável MONGODB_DB)")
    p.add_argument("--amostra", type=int, default=30, help="linhas/documentos amostrados por coluna (padrão 30)")
    p.add_argument("--sem-llm", action="store_true", help="não usar o Gemini")
    p.add_argument("--recriar-demo", action="store_true", help="recria o banco de demonstração")
    p.add_argument("--saida", type=Path, default=BASE_DIR, help="pasta dos relatórios")
    return p.parse_args()


def _criar_conector(args: argparse.Namespace):
    if args.json: return ConectorJSON(args.json)
    mongo_uri = args.mongo_uri or os.getenv("MONGODB_URI")
    mongo_db = args.mongo_db or os.getenv("MONGODB_DB")
    url = args.url or os.getenv("DATABASE_URL")
    if args.mongo_uri or (not args.url and not args.sqlite and mongo_uri and mongo_db):
        return ConectorMongo(mongo_uri, mongo_db or "")
    if url:
        return ConectorSQL(url, schema=args.schema)
    if args.sqlite:
        caminho = Path(args.sqlite)
        if not caminho.exists():
            sys.exit(f"Arquivo SQLite não encontrado: {caminho}")
        return ConectorSQL(url_sqlite(caminho), schema=args.schema)
    if args.recriar_demo or not DB_DEMO.exists():
        criar_banco(DB_DEMO)
        print(f"Banco fictício criado: {DB_DEMO}")
    return ConectorSQL(url_sqlite(DB_DEMO))


def _criar_llm(args: argparse.Namespace) -> ClassificadorGemini | None:
    if args.sem_llm:
        return None
    chave = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not chave or chave.startswith("sua_chave"):
        print("Sem GOOGLE_API_KEY válida: usando apenas o classificador local.")
        return None
    return ClassificadorGemini(chave, modelo=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))


def main() -> int:
    load_dotenv(BASE_DIR / ".env")
    args = _argumentos()
    if not 1 <= args.amostra <= 1000:
        sys.exit("--amostra deve estar entre 1 e 1000")

    try:
        with _criar_conector(args) as conector:
            print("DATA DISCOVERY")
            print(f"Fonte: {conector.descricao}\n")
            relatorio = executar_data_discovery(conector, amostra=args.amostra, llm=_criar_llm(args), chave_fernet=os.getenv("DISCOVERY_FERNET_KEY"), chave_aesgcm=os.getenv("DISCOVERY_AESGCM_KEY"))
    except ModuleNotFoundError as erro:
        print(f"\nDriver do banco não instalado. Execute: pip install {erro.name}")
        return 1
    except Exception as erro:  # noqa: BLE001
        # Só o tipo: a mensagem do driver pode conter host/usuário ou trechos de dados.
        print(f"\nFalha ao acessar o banco ({type(erro).__name__}). Verifique a conexão e as credenciais.")
        return 1

    print()
    imprimir(relatorio)
    args.saida.mkdir(parents=True, exist_ok=True)
    salvar_csv(relatorio, args.saida / f"{NOME_RELATORIO}.csv")
    salvar_json(relatorio, args.saida / f"{NOME_RELATORIO}.json")
    salvar_markdown(relatorio, args.saida / f"{NOME_RELATORIO}.md")
    print(f"\nRelatórios salvos em: {args.saida.resolve()} ({NOME_RELATORIO}.csv/.json/.md)")
    print("Nenhum valor amostrado foi gravado ou enviado a serviços externos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
