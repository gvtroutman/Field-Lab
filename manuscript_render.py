"""Native Word and print-ready PDF from one structured paper."""
import csv
from hashlib import sha256
import json
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches,Pt,RGBColor
from PIL import Image,ImageDraw,ImageFont
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, PageBreak, Image as Picture, Table,TableStyle,Spacer

import reportlab


def font_path(bold=False):
    windows = Path('C:/Windows/Fonts')/('timesbd.ttf' if bold else 'times.ttf')
    if windows.is_file():
        return str(windows)
    return str(Path(reportlab.__file__).parent/'fonts'/('VeraBd.ttf' if bold else 'Vera.ttf'))
TEAL='#11695d'


def figure(path,values):
    im=Image.new('RGB',(1560,500),'white')
    draw=ImageDraw.Draw(im)
    font=ImageFont.truetype(font_path(),34)
    minimum=min([0]+values)
    maximum=max([0]+values)
    if minimum==maximum:maximum=1
    def y(v):return 40+370*(maximum-v)/(maximum-minimum)
    for value in sorted(set([minimum,0,maximum])):
        z=y(value)
        draw.line((190,z,1540,z),fill='#708884' if value==0 else '#d1dcd9',width=3)
        draw.text((170,z),format(value,'.4g'),fill='#203731',font=font,anchor='rm')
    if not values:
        draw.text((840,230),'No computed values',font=font,fill='black',anchor='mm')
    else:
        step=1350/len(values)
        for i,v in enumerate(values):
            x=190+(i+.5)*step
            if v==0:
                draw.line((x-step*.32,y(0),x+step*.32,y(0)),fill='#515d5d',width=6)
            else:
                draw.line((x,y(0),x,y(v)),fill=TEAL if v>0 else '#ad522d',width=int(min(110,max(2,step*.75))))
        for i in sorted(set([0,len(values)//2,len(values)-1])):
            draw.text((min(1520,190+(i+.5)*step),458),str(i+1),font=font,fill='#203731',anchor='mm')
    im.save(path)


def render(folder,pages,rows,record,*,documents_only=False):
    doc=Document()
    section=doc.sections[0]
    section.page_width=Inches(8.5)
    section.page_height=Inches(11)
    section.left_margin=section.right_margin=section.top_margin=section.bottom_margin=Inches(1)
    for name,size in [('Normal',12),('Heading 1',15),('Title',18),('Caption',10),('Header',10),('Footer',10)]:
        s=doc.styles[name]
        s.font.name='Times New Roman'
        s.font.size=Pt(size)
        s.font.color.rgb=RGBColor.from_string('172B29' if name in ('Caption','Header','Footer') else '000000')
        s.font.bold=name in ('Heading 1','Title')
        s.font.italic=False
        s.paragraph_format.space_before=Pt(6 if name=='Heading 1' else 0)
        s.paragraph_format.space_after=Pt(7)
        s.paragraph_format.line_spacing=1.12
        prop=s.element.get_or_add_pPr()
        border=prop.find(qn('w:pBdr'))
        if border is not None:prop.remove(border)
        fonts=s.element.get_or_add_rPr().find(qn('w:rFonts'))
        for key in list(fonts.attrib):
            if 'theme' in key.lower():del fonts.attrib[key]
    label='qwxrk lab     /     Research manuscript                                           DRAFT     /     For review'
    section.header.paragraphs[0].text=label
    footer=section.footer.paragraphs[0]
    footer.add_run('qwxrk lab     /     '+record['snapshot'][:16]+'                                                  ')
    field=OxmlElement('w:fldSimple')
    field.set(qn('w:instr'),'PAGE')
    footer._p.append(field)
    doc.core_properties.title=pages[0][0][1]
    doc.core_properties.author='qwxrk lab'
    for key in ('Regular','Strong'):
        pdfmetrics.registerFont(TTFont(key,font_path(key=='Strong')))
    pdf=SimpleDocTemplate(str(folder/'manuscript.pdf'),pagesize=(612,792),leftMargin=66,rightMargin=66,
                          topMargin=66,bottomMargin=66,title=pages[0][0][1],author='qwxrk lab')
    def frame(canvas,pdf):
        canvas.setFillColor(colors.HexColor(TEAL))
        canvas.setFont('Regular',10)
        canvas.drawString(72,748,'qwxrk lab     /     Research manuscript')
        canvas.drawRightString(540,748,'DRAFT     /     For review')
        canvas.drawString(72,44,'qwxrk lab     /     '+record['snapshot'][:16])
        canvas.drawRightString(540,44,str(pdf.page))
    flow=[]
    files=['manuscript.pdf','manuscript.docx','provenance.json']
    for i,page in enumerate(pages):
        if i:flow.append(PageBreak())
        for j,(kind,value) in enumerate(page):
            if kind=='profiles':
                fig='figure-2.png'
                im=Image.new('RGB',(1560,255),'white')
                draw=ImageDraw.Draw(im)
                font=ImageFont.truetype(font_path(),38)
                scale=min(48,170//max(max(v) for v in value))
                for offset,(label,v,color) in enumerate(zip(('Selected','Alternative'),value,('#ad522d',TEAL))):
                    x=offset*780+102
                    draw.rectangle((x,180,x+576,199),fill='#37484a')
                    for col,height in enumerate(v):
                        if height:draw.rectangle((x+col*48,180-scale*height,x+col*48+46,179),fill=color)
                    draw.text((x+288,226),f'{label} · {sum(h>0 for h in v)} occupied columns',font=font,fill='#203731',anchor='mm')
                im.save(folder/fig)
                files.append(fig)
                doc.add_picture(str(folder/fig),width=Inches(6.4))
                flow.append(Picture(str(folder/fig),width=460,height=75))
            elif kind=='paired_plot':
                fig=str(folder/'figure-1.png')
                doc.add_picture(fig,width=Inches(6.4))
                doc.paragraphs[-1].paragraph_format.keep_with_next=True
                flow.append(Picture(fig,width=460,height=460*190/650))
                flow[-1].keepWithNext=True
            elif kind=='plot':
                fig='figure-1.png'
                figure(folder/fig,value)
                files.append(fig)
                doc.add_picture(str(folder/fig),width=Inches(6.4))
                flow.append(Picture(str(folder/fig),width=460,height=147.4))
            elif kind=='table':
                widths=[91,52,54,45,100,114]
                table=doc.add_table(rows=len(value),cols=len(widths))
                table.autofit=False
                for col,width in zip(table.columns,widths):col.width=Pt(width)
                for k,row in enumerate(value):
                    for l,item in enumerate(row):
                        cell=table.cell(k,l)
                        cell.width=Pt(widths[l])
                        p=cell.paragraphs[0]
                        r=p.add_run(item)
                        r.font.size=Pt(10.5)
                        r.bold=k==0
                        if k==0:
                            shade=OxmlElement('w:shd')
                            shade.set(qn('w:fill'),'DEEBE8')
                            cell._tc.get_or_add_tcPr().append(shade)
                        p.paragraph_format.space_before=Pt(3)
                        p.paragraph_format.space_after=Pt(3)
                table.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
                tab=Table(value,colWidths=widths,repeatRows=1)
                tab.setStyle(TableStyle([('FONTNAME',(0,0),(-1,-1),'Regular'),('FONTNAME',(0,0),(-1,0),'Strong'),
                    ('FONTSIZE',(0,0),(-1,-1),11),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#DEEBE8')),
                    ('LINEBELOW',(0,0),(-1,-1),.4,colors.HexColor('#bbcfc9')),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
                flow.extend([tab,Spacer(1,6)])
            else:
                size={'title':18,'h':15,'p':12,'small':10,'code':10}[kind]
                style={'title':'Title','h':'Heading 1','small':'Caption'}.get(kind,'Normal')
                p=doc.add_paragraph(style=style)
                if j==0 and i:p.paragraph_format.page_break_before=True
                run=p.add_run(value)
                if kind=='code':
                    run.font.name='Courier New'
                    run.font.size=Pt(10)
                ps=ParagraphStyle(kind,fontName='Strong' if kind in ('h','title') else 'Courier' if kind=='code' else 'Regular',
                                  fontSize=size,leading=size*1.24,spaceAfter=8,spaceBefore=6 if kind=='h' else 0,
                                  keepWithNext=kind in ('title','h'))
                flow.append(Paragraph(escape(value).replace('\n','<br/>'),ps))
    doc.save(folder/'manuscript.docx')
    pdf.build(flow,onFirstPage=frame,onLaterPages=frame)
    if documents_only:
        return
    name='pairs.csv' if record['nomination'] else 'cases.csv'
    with (folder/name).open('w',newline='',encoding='utf8') as f:
        csv.writer(f).writerows(rows)
    files.append(name)
    record['files']={n:sha256((folder/n).read_bytes()).hexdigest() for n in files if n!='provenance.json'}
    (folder/'provenance.json').write_text(json.dumps(record,indent=2),encoding='utf8')
    with ZipFile(folder/'manuscript.zip','w',ZIP_DEFLATED) as z:
        for n in files:z.write(folder/n,n)
