"""Serviço compartilhado entre API própria e ferramentas do agente Vanna."""
import os
from pathlib import Path
from threading import RLock
from data_discovery.connectors import ConectorSQL, ConectorMongo, ConectorJSON, url_sqlite
from data_discovery.demo import criar_banco
from data_discovery.llm import ClassificadorGemini
from data_discovery.pipeline import executar_data_discovery
from data_discovery.report import relatorio_dict

ROOT = Path(__file__).resolve().parent

def api_key():
    k=os.getenv('GOOGLE_API_KEY') or os.getenv('GEMINI_API_KEY') or ''
    return k if k and not k.startswith('sua_chave') else None

class DiscoveryService:
    def __init__(self): self.lock=RLock(); self.report=None
    def scan(self, fonte='demo', endereco='', banco='', schema='', amostra=30, ia=False):
        with self.lock:
            if fonte=='demo':
                path=ROOT/'empresa_teste.db'
                if not path.exists(): criar_banco(path)
                con=ConectorSQL(url_sqlite(path))
            elif fonte=='sqlite': con=ConectorSQL(url_sqlite(endereco))
            elif fonte=='sql': con=ConectorSQL(endereco or os.environ['DATABASE_URL'], schema or None)
            elif fonte=='mongo': con=ConectorMongo(endereco or os.environ['MONGODB_URI'], banco or os.environ['MONGODB_DB'])
            elif fonte=='json': con=ConectorJSON(endereco)
            else: raise ValueError('Fonte inválida.')
            k=api_key()
            with con:
                llm=ClassificadorGemini(k, modelo=os.getenv('GEMINI_MODEL','gemini-2.5-flash')) if ia and k else None
                rel=executar_data_discovery(con, amostra=amostra, llm=llm, log=lambda *_:None, chave_fernet=os.getenv('DISCOVERY_FERNET_KEY'), chave_aesgcm=os.getenv('DISCOVERY_AESGCM_KEY'))
            if ia and not k: rel.avisos.append('Sem chave Gemini: classificação somente local.')
            rel.avisos.append('Amostragem não exaustiva; ausência de detecção não garante ausência de dados pessoais. Confiança heurística, não probabilidade calibrada.')
            self.report=relatorio_dict(rel)
            self.report['amostra_limite']=amostra
            import uuid
            self.report['id']=uuid.uuid4().hex
            return self.report
    def get(self):
        with self.lock: return self.report
    def ensure(self):
        with self.lock:
            if self.report is not None: return self.report
            # O agente não escolhe caminhos, URIs, chaves ou credenciais.
            if os.getenv('DATABASE_URL'): return self.scan('sql',schema=os.getenv('DATABASE_SCHEMA',''))
            if os.getenv('MONGODB_URI'): return self.scan('mongo')
            return self.scan()
