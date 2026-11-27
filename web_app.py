"""Aplicação local, single-user. Não expõe as rotas genéricas nem UI do Vanna."""
import asyncio
import os
import uuid
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from discovery_service import DiscoveryService, api_key
from data_discovery.pdf_report import gerar_pdf

ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/'.env')
class Scan(BaseModel):
    fonte: str='demo'
    endereco: str=Field(default='',max_length=4096)
    banco: str=Field(default='',max_length=255)
    schema_name: str=Field(default='',max_length=255,alias="schema")
    amostra: int=Field(default=30,ge=1,le=1000)
    ia: bool=False
class Chat(BaseModel):
    message: str=Field(min_length=1,max_length=1500)
    conversation_id: str|None=Field(default=None,max_length=100)

def create_app(service=None, llm=None):
    service=service or DiscoveryService(); app=FastAPI(title='Privacy Discovery',docs_url=None,redoc_url=None,openapi_url=None)
    lock=asyncio.Lock(); agent=None
    @app.middleware('http')
    async def local_only(req:Request, call_next):
        if req.headers.get('host','').split(':')[0] not in ('localhost','127.0.0.1','testserver'):
            return JSONResponse({'detail':'Aplicação somente local.'},403)
        if req.method=='POST' and req.headers.get('origin') and req.headers['origin'] != str(req.base_url).rstrip('/'):
            return JSONResponse({'detail':'Origem não autorizada.'},403)
        if req.method=='POST' and not req.headers.get('content-type','').startswith('application/json'):
            return JSONResponse({'detail':'Use application/json.'},415)
        res=await call_next(req);res.headers['Cache-Control']='no-store';res.headers['X-Content-Type-Options']='nosniff';res.headers['Content-Security-Policy']="default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'";return res
    @app.exception_handler(RequestValidationError)
    async def invalid(req, exc): return JSONResponse({'detail':'Parâmetros inválidos. Verifique os campos.'},422)
    @app.get('/')
    async def home(): return FileResponse(ROOT/'frontend/index.html')
    @app.get('/api/status')
    async def status(): return {'ia':bool(api_key() or llm),'report':service.get() is not None}
    @app.get('/api/report')
    async def report(): return service.get()
    @app.post('/api/scan')
    async def scan(body:Scan):
        nonlocal agent
        async with lock:
            try:
                r=await asyncio.to_thread(service.scan, **body.model_dump(by_alias=True));agent=None;return r
            except Exception as e:
                raise HTTPException(400,f'Falha na análise ({type(e).__name__}). Confira fonte, driver e permissões.') from None
    @app.get('/api/report/pdf')
    async def pdf(id: str | None = None):
        r=service.get()
        if not r: raise HTTPException(404,'Execute a análise primeiro.')
        if id and r.get('id') != id: raise HTTPException(409,'Este inventário foi substituído por uma nova análise.')
        return Response(await asyncio.to_thread(gerar_pdf,r),media_type='application/pdf',headers={'Content-Disposition':'attachment; filename="data-discovery.pdf"'})
    @app.post('/api/chat')
    async def chat(body:Chat):
        nonlocal agent
        if not api_key() and llm is None: raise HTTPException(503,'Configure GOOGLE_API_KEY no .env para ativar o chat Vanna + Gemini.')
        async with lock:
            try:
                from vanna_app import criar_agent
                from vanna_relatorio import mascarar
                from vanna.core.user.request_context import RequestContext
                from vanna.components import RichTextComponent
                if agent is None: agent=criar_agent(llm=llm,service=service)
                cid=body.conversation_id or str(uuid.uuid4()); textos=[]
                service.report_requested=False
                async for component in agent.send_message(RequestContext(),mascarar(body.message),conversation_id=cid):
                    rich=getattr(component,'rich_component',component)
                    if isinstance(rich,RichTextComponent): textos.append(mascarar(rich.content))
                if not textos: raise RuntimeError('Sem resposta do agente')
                return {'answer':'\n\n'.join(textos),'conversation_id':cid,'report':service.get(),'show_report':service.report_requested}
            except Exception:
                raise HTTPException(502,'Vanna/Gemini não respondeu. Confira a chave, modelo e conexão.') from None
    app.mount('/assets',StaticFiles(directory=ROOT/'frontend'),name='assets')
    return app
app=create_app()
