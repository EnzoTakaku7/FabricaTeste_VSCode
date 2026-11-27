import base64, json, sqlite3, random
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from data_discovery.demo import _cpf_ficticio
from data_discovery.connectors import ConectorSQL, ConectorJSON, url_sqlite
from data_discovery.pipeline import executar_data_discovery
from data_discovery.report import relatorio_dict
from data_discovery.pdf_report import gerar_pdf
from fastapi.testclient import TestClient
from web_app import create_app

CPF=_cpf_ficticio(random.Random(123))
EMAIL='privado@exemplo.test'
def test_nested_and_long_and_encoded(tmp_path):
    db=tmp_path/'x.db'; k=Fernet.generate_key(); aes=AESGCM.generate_key(bit_length=256); nonce=b'123456789012'
    cipher='aesgcm:'+base64.b64encode(nonce+AESGCM(aes).encrypt(nonce,EMAIL.encode(),None)).decode()
    f='fernet:'+Fernet(k).encrypt(CPF.encode()).decode(); b64=base64.b64encode(json.dumps({'email':EMAIL}).encode()).decode()
    with sqlite3.connect(db) as c:
        c.execute('create table dados(payload text, nota text, codificado text, protegido text, aes text)')
        c.execute('insert into dados values (?,?,?,?,?)',(json.dumps({'pessoa':{'cpf':CPF},'contatos':[{'email':EMAIL}]}),'x'*3000+' '+CPF+' '+EMAIL,b64,f,cipher))
    with ConectorSQL(url_sqlite(db)) as c:
        r=relatorio_dict(executar_data_discovery(c,chave_fernet=k.decode(),chave_aesgcm=base64.b64encode(aes).decode(),log=lambda *_:None))
    found={(x['coluna'],x['dado']) for x in r['colunas'] if x['pessoal']}
    assert {('payload.pessoa.cpf','CPF'),('payload.contatos[].email','E-MAIL'),('nota','CPF'),('nota','E-MAIL'),('codificado.email','E-MAIL'),('protegido','CPF'),('aes','E-MAIL')}<=found
    for secret in [CPF,EMAIL,f,b64,cipher,k.decode()]: assert secret not in json.dumps(r)
    pdf=gerar_pdf(r); assert pdf.startswith(b'%PDF')
    with ConectorSQL(url_sqlite(db)) as c:
        r=executar_data_discovery(c,log=lambda *_:None)
    assert any('sem chave' in a.lower() for a in r.avisos)
    assert not any(x.coluna=='protegido' and x.classificacao.dado=='CPF' for x in r.itens)

def test_json_and_jsonl(tmp_path):
    for ext in ['json','jsonl']:
        p=tmp_path/f'a.{ext}';p.write_text(json.dumps({'cliente':{'cpf':CPF}}),encoding='utf8')
        r=executar_data_discovery(ConectorJSON(p),log=lambda *_:None)
        assert 'documentos.documento.cliente.cpf' in r.por_tipo_de_dado()['CPF']
        assert CPF not in json.dumps(relatorio_dict(r))

def test_web_scan_report_pdf_and_validation(tmp_path):
    p=tmp_path/'a.json';p.write_text(json.dumps({'cpf':CPF}),encoding='utf8')
    with TestClient(create_app()) as c:
        assert c.get('/').status_code==200
        assert c.get('/api/report/pdf').status_code==404
        r=c.post('/api/scan',json={'fonte':'json','endereco':str(p),'amostra':2}); assert r.status_code==200,r.text
        assert CPF not in r.text and 'CPF' in r.text
        assert c.get('/api/report/pdf').content.startswith(b'%PDF')
        assert c.get('/api/report/pdf?id=invalido').status_code==409
        assert c.post('/api/scan',json={'amostra':0}).status_code==422
        assert c.post('/api/scan',json={},headers={'origin':'https://outro.site'}).status_code==403
