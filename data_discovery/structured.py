"""Inspeção local de JSON, Base64 e envelopes criptográficos autorizados.
Somente caminhos estruturais e estatísticas saem da função de análise.
"""
import base64
import binascii
import json
import os
import re
from collections import defaultdict
from .features import calcular_features

MAX_BYTES = 1024 * 1024
MAX_DEPTH = 12
MAX_FIELDS = 500


def chave_segura(key):
    # Chaves dinâmicas podem conter e-mail, CPF, UUID etc. Não as reproduza.
    key = str(key)
    return key if re.fullmatch(r'[A-Za-z_][A-Za-z_0-9-]{0,63}', key) else '[chave omitida]'


def expandir(valores, limite=100, chave=None, chave_aesgcm=None):
    """Retorna apenas features por caminho e contadores operacionais."""
    grupos = defaultdict(list)
    avisos = set()
    formas = defaultdict(set)
    def andar(v, path='', depth=0, modos=()):
        def aviso(msg):
            avisos.add((path + ": " if path else "") + msg)
        if depth > MAX_DEPTH or len(grupos) >= MAX_FIELDS:
            aviso('Limite de profundidade/campos atingido; cobertura parcial.')
            return
        if isinstance(v, dict):
            for k, item in v.items():
                andar(item, path + '.' + chave_segura(k), depth+1, modos+('JSON',))
            return
        if isinstance(v, (list, tuple)):
            for item in v[:limite]:
                andar(item, path+'[]', depth+1, modos+('JSON',))
            if len(v) > limite: aviso('Lista interna limitada por amostragem.')
            return
        if isinstance(v, (bytes, bytearray, memoryview)):
            if len(v)>MAX_BYTES:
                aviso('Valor binário excedeu limite de inspeção.'); return
            try: v=bytes(v).decode('utf-8')
            except UnicodeError:
                aviso('Binário opaco não inspecionado; pode estar criptografado.'); return
        if isinstance(v,str):
            if len(v)>MAX_BYTES:
                aviso('Texto excedeu limite de inspeção; analisado somente o início.')
                v=v[:MAX_BYTES]
            s=v.strip()
            if s.startswith('aesgcm:'):
                if not chave_aesgcm:
                    aviso('Envelope AES-GCM sem chave autorizada; conteúdo não inspecionado.'); return
                try:
                    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
                    key=base64.b64decode(chave_aesgcm, validate=True)
                    raw=base64.b64decode(s.removeprefix('aesgcm:'),validate=True)
                    if len(raw)<28: raise ValueError('Envelope inválido.')
                    andar(AESGCM(key).decrypt(raw[:12],raw[12:],None),path,depth+1,modos+('AES-GCM',))
                except Exception: aviso('Envelope AES-GCM não pôde ser autenticado/descriptografado.')
                return
            if s.startswith(('fernet:', 'gAAAAA')):
                if not chave:
                    aviso('Envelope Fernet encontrado sem chave autorizada; conteúdo não inspecionado.')
                    return
                try:
                    from cryptography.fernet import Fernet
                    dec=Fernet(chave.encode() if isinstance(chave,str) else chave).decrypt(s.removeprefix('fernet:').encode())
                    andar(dec,path,depth+1,modos+('FERNET',))
                except Exception:
                    aviso('Envelope Fernet não pôde ser autenticado/descriptografado.')
                return
            if s.startswith(('{','[')):
                try: obj=json.loads(s)
                except (ValueError, RecursionError): obj=None
                if isinstance(obj,(dict,list)):
                    andar(obj,path,depth+1,modos); return
            b=s.removeprefix('base64:')
            explicit=s.startswith('base64:')
            if explicit or (len(b)>=12 and re.fullmatch(r'[A-Za-z0-9+/_-]+={0,2}',b)):
                try:
                    raw=base64.b64decode(b+'='*(-len(b)%4), altchars=b'-_', validate=True)
                    decoded=raw.decode('utf-8')
                    if decoded and all(c.isprintable() or c in '\n\r\t' for c in decoded):
                        andar(decoded,path,depth+1,modos+('BASE64',)); return
                except (ValueError, UnicodeError, binascii.Error):
                    if explicit: aviso('Base64 inválido ou binário opaco; conteúdo não inspecionado.')
                    elif len(b)>=32 and len(b)%4==0: aviso('Possível Base64 binário/opaco; conteúdo não inspecionado.')
            if re.search(r'(?i)(?:^enc:|^encrypted:|^aes:|^\$2[aby]\$|^\$argon2)', s):
                aviso('Formato criptográfico/hash não suportado; conteúdo não inspecionado.'); return
        if v is not None and len(grupos[path]) < limite:
            grupos[path].append(v)
            formas[path].update(modos)
    for valor in valores[:limite]: andar(valor)
    result=[(p,calcular_features(v),sorted(formas[p])) for p,v in grupos.items() if p or formas[p]]
    grupos.clear()
    return result, sorted(avisos)
