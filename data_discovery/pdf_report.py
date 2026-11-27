"""PDF determinístico: conteúdo exclusivamente do inventário de metadados."""
from io import BytesIO
from xml.sax.saxutils import escape
from collections import Counter

def gerar_pdf(r):
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.enums import TA_LEFT
    b=BytesIO(); doc=SimpleDocTemplate(b,pagesize=A4,rightMargin=32,leftMargin=32,topMargin=48,bottomMargin=40)
    styles=getSampleStyleSheet(); styles['Title'].textColor=colors.HexColor('#122b3c'); styles['Title'].alignment=TA_LEFT
    small=ParagraphStyle('cell',fontName='Helvetica',fontSize=8,leading=11,splitLongWords=True)
    header=ParagraphStyle('header',parent=small,textColor=colors.white,fontName='Helvetica-Bold')
    def p(t,style=small): return Paragraph(escape(str(t)),style)
    rows=r.get('colunas',[]); pessoais=[x for x in rows if x['pessoal']]
    story=[p('Relatório de Data Discovery',styles['Title']),p('Inventário de privacidade | LGPD',styles['Heading2']),p(f"Fonte: {r['fonte']} | Gerado: {r['gerado_em']}"),Spacer(1,12),p(f"Origens: {len(set(x['tabela'] for x in rows))}  |  Achados: {len(rows)}  |  Pessoais: {len(pessoais)}",styles['Heading2']),p('Categorias de achados pessoais: '+', '.join(f'{k}: {v}' for k,v in Counter(x['categoria'] for x in pessoais).items())),Spacer(1,12),p('Localização e classificação',styles['Heading2'])]
    data=[[p(x,header) for x in ('Tabela / campo','Dado específico','Categoria','Pessoal','Conf. / origem')]]
    for x in rows:
        data.append([p(x['tabela']+' / '+x['coluna']),p(x['dado']),p(x['categoria']),p('Sim' if x['pessoal'] else 'Não'),p(f"{x['confianca']}% / {x['origem']}")])
    t=LongTable(data,colWidths=[146,108,83,52,120],repeatRows=1,hAlign='LEFT'); t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#143c4c')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#eff5f6')]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]));story += [t,Spacer(1,14),p('Cobertura e limitações',styles['Heading2'])]
    for a in r.get('avisos',[]): story.append(p('• '+a));story.append(Spacer(1,4))
    story.append(p('Este inventário contém somente metadados e classificações estimadas. Não comprova ausência de dados nem substitui revisão humana.'))
    def page(c,d):
        c.setFillColor(colors.HexColor('#143c4c'));c.rect(0,A4[1]-12,A4[0],12,fill=1,stroke=0);c.setFont('Helvetica',8);c.drawString(32,22,'PRIVACY DISCOVERY  |  METADADOS');c.drawRightString(A4[0]-32,22,str(d.page))
    doc.build(story,onFirstPage=page,onLaterPages=page); return b.getvalue()
