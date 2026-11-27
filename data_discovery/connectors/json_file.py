"""Arquivos JSON/JSONL locais, lidos com limite explícito. Nunca copiados."""
from pathlib import Path
import json
from .base import Conector
from ..models import ColunaInfo, ContainerSchema

class ConectorJSON(Conector):
    def __init__(self, caminho, amostra=100):
        super().__init__(); self.path=Path(caminho); self.n=amostra
        if self.path.suffix.lower() not in ('.json','.jsonl','.ndjson'):
            raise ValueError('Use JSON ou JSONL.')
        if not self.path.is_file(): raise ValueError('Arquivo inexistente.')
    @property
    def descricao(self): return 'Arquivo JSON local'
    def descobrir_schema(self):
        return [ContainerSchema('documentos', 'arquivo JSON', [ColunaInfo('documento','JSON')])]
    def amostrar(self, container, colunas, limite):
        if self.path.suffix.lower() != '.json':
            registros=[]
            with self.path.open(encoding='utf-8-sig') as f:
                while len(registros)<limite:
                    line=f.readline(1024*1024+1)
                    if not line: break
                    if len(line)>1024*1024: raise ValueError('Linha JSONL muito grande.')
                    if line.strip(): registros.append(json.loads(line))
            self.avisos.append('JSONL: primeiros registros não vazios; campos podem não ser representativos.')
        else:
            with self.path.open(encoding='utf-8-sig') as f:
                raw=f.read(8*1024*1024+1)
            if len(raw)>8*1024*1024: raise ValueError('JSON acima de 8 MiB; use JSONL.')
            obj=json.loads(raw); del raw
            registros=obj[:limite] if isinstance(obj,list) else [obj]
            self.avisos.append('JSON: array raiz amostrado no início; documento único inspecionado com limites internos.')
        return {'documento': registros}
