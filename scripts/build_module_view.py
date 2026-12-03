"""Build the editable module dependency view and matching SVG/PNG previews."""
from pathlib import Path
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from html import escape

from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parents[1] / 'reports' / 'architecture-design'
W, H = 1790, 1570
INK, BLUE = '#263b47', '#17649b'
mx = ET.Element('mxfile', host='app.diagrams.net', type='device', version='26.0.0', compressed='false')
diagram = ET.SubElement(mx, 'diagram', id='11-module', name='11 SFDS MODULE VIEW')
model = ET.SubElement(diagram, 'mxGraphModel', grid='1', gridSize='10', guides='1', connect='1', arrows='1', page='1', pageScale='1', pageWidth=str(W), pageHeight=str(H), background='#ffffff')
root = ET.SubElement(model, 'root')
ET.SubElement(root, 'mxCell', id='0')
ET.SubElement(root, 'mxCell', id='1', parent='0')
svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><rect width="100%" height="100%" fill="white"/>']
scale = 1.5
im = Image.new('RGB', (int(W*scale), int(H*scale)), 'white')
draw = ImageDraw.Draw(im)
boxes = {}
edge_ids = []

def font(size, bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/' + ('arialbd.ttf' if bold else 'arial.ttf'), round(size*scale))

def line(points, color=INK, width=2, dashed=False):
    svg.append(f'<polyline points="{" ".join(f"{x},{y}" for x,y in points)}" fill="none" stroke="{color}" stroke-width="{width}"' + (' stroke-dasharray="8 6"' if dashed else '') + '/>')
    for (x1,y1),(x2,y2) in zip(points, points[1:]):
        length = math.hypot(x2-x1, y2-y1)
        if not length:
            continue
        if dashed:
            for start in range(0, math.ceil(length), 14):
                end = min(start+8, length)
                draw.line([(scale*(x1+(x2-x1)*start/length),scale*(y1+(y2-y1)*start/length)),(scale*(x1+(x2-x1)*end/length),scale*(y1+(y2-y1)*end/length))], fill=color, width=round(width*scale))
        else:
            draw.line([(x1*scale,y1*scale),(x2*scale,y2*scale)], fill=color, width=round(width*scale))

def rect(x,y,w,h,fill='white',stroke=INK,width=1.5):
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>')
    draw.rectangle((x*scale,y*scale,(x+w)*scale,(y+h)*scale), fill=fill, outline=stroke, width=round(width*scale))

def words(value,x,y,size=19,bold=False,center=False,color=INK):
    for i,part in enumerate(value.split('\n')):
        yy=y+i*(size+7)
        svg.append(f'<text x="{x}" y="{yy}" font-family="Arial, sans-serif" font-size="{size}" fill="{color}"' + (' font-weight="bold"' if bold else '') + (' text-anchor="middle"' if center else '') + f'>{escape(part)}</text>')
        draw.text((x*scale,yy*scale),part,font=font(size,bold),fill=color,anchor='ms' if center else 'ls')

def cell(id,value,x,y,w,h,style,parent='1'):
    c=ET.SubElement(root,'mxCell',id=id,value=value,parent=parent,style=style,vertex='1')
    ET.SubElement(c,'mxGeometry',x=str(x),y=str(y),width=str(w),height=str(h),attrib={'as':'geometry'})
    return c

def text(id,value,x,y,w,h,size=19,bold=False):
    cell(id,value,x,y,w,h,f'text;html=0;align=left;verticalAlign=middle;whiteSpace=wrap;strokeColor=none;fillColor=none;fontFamily=Arial;fontSize={size};fontStyle={1 if bold else 0};fontColor={INK};')
    words(value,x,y+size,size,bold)

def group(id,title,x,y,w,h):
    boxes[id]=(x,y,w,h)
    cell(id,'',x,y,w,h,'rounded=0;html=0;container=1;collapsible=0;recursiveResize=0;fillColor=white;strokeColor=#394651;strokeWidth=1.5;')
    tw=max(170,len(title)*10+24)
    cell(id+'-tab',title,0,-25,tw,25,'rounded=0;html=0;align=left;spacingLeft=10;fillColor=white;strokeColor=#394651;fontFamily=Arial;fontSize=18;fontStyle=1;',id)
    rect(x,y,w,h)
    rect(x,y-25,tw,25)
    words(title,x+10,y-6,18,True)

def node(id,value,parent,x,y,w,h=76):
    px,py,_,_=boxes[parent]
    boxes[id]=(px+x,py+y,w,h)
    cell(id,value,x,y,w,h,'rounded=0;html=0;whiteSpace=wrap;fillColor=white;strokeColor=#303b42;strokeWidth=1.6;fontFamily=Arial;fontSize=19;align=center;verticalAlign=middle;spacing=7;',parent)
    ax,ay=px+x,py+y
    rect(ax,ay,w,h)
    parts=value.split('\n')
    words(value,ax+w/2,ay+h/2-(len(parts)-1)*13+7,19,center=True)
    # UML component glyph, also retained as editable child shapes.
    for suffix,xx,yy,ww,hh in [('body',w-25,8,15,20),('top',w-30,11,8,5),('bottom',w-30,21,8,5)]:
        cell(id+'-'+suffix,'',xx,yy,ww,hh,'rounded=0;fillColor=white;strokeColor=#394651;connectable=0;movable=0;resizable=0;',id)
        rect(ax+xx,ay+yy,ww,hh,width=1)

def edge(id,source,target,points,label='',label_xy=None,http=False,callback=False):
    edge_ids.append(id)
    sx,sy,sw,sh=boxes[source]; tx,ty,tw,th=boxes[target]
    start,end=points[0],points[-1]
    color=BLUE if http else INK
    style=f'html=0;rounded=0;edgeStyle=none;endArrow={"classic" if http else "open"};endFill={1 if http else 0};endSize=11;strokeColor={color};strokeWidth=2;dashed={0 if http else 1};dashPattern=8 6;jumpStyle=arc;jumpSize=8;'
    style+=f'exitX={(start[0]-sx)/sw};exitY={(start[1]-sy)/sh};exitPerimeter=0;entryX={(end[0]-tx)/tw};entryY={(end[1]-ty)/th};entryPerimeter=0;'
    c=ET.SubElement(root,'mxCell',id=id,value='',parent='1',source=source,target=target,edge='1',style=style)
    geo=ET.SubElement(c,'mxGeometry',relative='1',attrib={'as':'geometry'})
    arr=ET.SubElement(geo,'Array',attrib={'as':'points'})
    for x,y in points[1:-1]:
        ET.SubElement(arr,'mxPoint',x=str(x),y=str(y))
    line(points,color,2,not http)
    (x0,y0),(x,y)=points[-2:]
    angle=math.atan2(y-y0,x-x0)
    arms=[(x-12*math.cos(angle-.45),y-12*math.sin(angle-.45)),(x,y),(x-12*math.cos(angle+.45),y-12*math.sin(angle+.45))]
    line(arms,color,2)
    if http:
        svg.append(f'<polygon points="{" ".join(f"{a},{b}" for a,b in arms)}" fill="{color}"/>')
        draw.polygon([(a*scale,b*scale) for a,b in arms],fill=color)
    if label and label_xy:
        lx,ly=label_xy
        lw=draw.textlength(label,font=font(16))/scale+14
        rect(lx-5,ly-18,lw,23,stroke='white',width=0)
        words(label,lx,ly,16,color=color)
        cell(id+'-label',label,lx-5,ly-20,lw,26,f'text;html=0;align=left;verticalAlign=middle;spacingLeft=5;fillColor=white;strokeColor=none;fontFamily=Arial;fontSize=16;fontColor={color};')

text('title','SFDS MODULE VIEW',40,20,1000,45,30,True)
text('subtitle','Scam Shield AI  /  Source modules and key dependencies',42,67,1200,30,19)

group('application','Application Layer',40,135,1160,145)
node('main','main.py\nFastAPI app + lifespan','application',30,40,340)
node('frontend','frontend App.jsx / pages / hooks\nReact UI + API requests','application',720,40,410)
group('routing','Routing',40,365,1160,120)
node('router','api/router.py\nFeature router assembly','routing',30,25,1100,70)
group('controllers','Controller Layer - api/routers',40,570,1160,145)
node('account','auth / accounts / history\nfeedback / account + result handlers','controllers',30,40,340)
node('scan','scans / media / email\nText, URL, image, PDF, audio/video','controllers',420,40,340)
node('admin','admin / incidents / devices\nresearch / system','controllers',810,40,320)
group('services','Application Services',40,835,1160,145)
node('history','services/history.py\nSave history + account responses','services',30,40,340)
node('analysis','services/analysis.py\nShared analysis + evidence fusion','services',420,40,340)
node('specialized','url_analysis / email_analysis\nmedia_jobs / media_analysis','services',810,40,320)
group('extraction','Analysis & Extraction',430,1090,770,145)
node('ai','ai / risk\nModels, rules + explanations','extraction',30,40,340)
node('ocr','ocr / visual / document\nOCR + QR + PDF + forensics','extraction',400,40,340)
group('infrastructure','Infrastructure & Assets',40,1350,1160,145)
node('db','db/database.py + db/models.py\nSQLAlchemy sessions + entities','infrastructure',30,40,340)
node('models','models/\nLocal model checkpoints','infrastructure',420,40,340)
node('assets','tessdata/ + uploads/\nOCR language data + files','infrastructure',790,40,340)

group('client','Client Utilities',1370,135,370,145)
node('utils','browserStorage / mediaJobs\nscanRequestGate / apiResponse','client',15,40,340)
group('contracts','Contracts & Dependencies',1370,365,370,145)
node('schemas','schemas / api/dependencies\nValidation + current-user lookup','contracts',15,40,340)
group('core','Core / Security',1370,570,370,145)
node('security','core/config.py / security.py\nSettings, JWT + password helpers','core',15,40,340)
group('external','External APIs',1370,1090,370,145)
node('providers','Gemini / Google Safe Browsing\nOptional remote AI + reputation','external',15,40,340)
group('evaluation','Evaluation',1370,1350,370,145)
node('benchmark','evaluation/benchmark.py\nresearch.py / admin quality metrics','evaluation',15,40,340)

edge('main-router','main','router',[(240,251),(240,390)],'assembles',(250,331))
edge('frontend-api','frontend','router',[(965,251),(965,390)],'HTTP / JSON',(980,331),http=True)
edge('frontend-utils','frontend','utils',[(1170,213),(1385,213)],'uses',(1235,204))
edge('router-features','router','controllers',[(630,460),(630,570)],'includes feature routers',(645,534))
edge('controllers-contracts','controllers','schemas',[(1200,590),(1270,590),(1270,443),(1385,443)],'validates / Depends',(1225,427))
edge('controllers-security','controllers','security',[(1200,660),(1385,660)],'auth + config',(1220,651))
edge('dependencies-security','schemas','security',[(1555,481),(1555,610)],'decode JWT',(1570,550))
edge('controllers-services','controllers','services',[(630,715),(630,835)],'calls application services',(645,786))
edge('specialized-history','specialized','history',[(1010,875),(1010,860),(240,860),(240,875)])
edge('specialized-analysis','specialized','analysis',[(850,913),(800,913)])
edge('history-db','history','db',[(240,951),(240,1390)],'persists',(250,1265))
edge('controllers-db','controllers','db',[(40,650),(20,650),(20,1428),(70,1428)])
edge('analysis-ai','analysis','ai',[(700,951),(700,1130)],'analyzes',(710,1046))
edge('analysis-visual','analysis','ocr',[(760,951),(760,1010),(900,1010),(900,1130)],'visual evidence',(785,1002))
edge('controllers-extract','controllers','ocr',[(1200,690),(1245,690),(1245,1040),(1100,1040),(1100,1130)],'extracts inputs',(1090,1030))
edge('ai-models','ai','models',[(630,1206),(630,1390)],'loads',(642,1303))
edge('ocr-assets','ocr','assets',[(1000,1206),(1000,1390)],'reads / writes',(1012,1303))
edge('ai-db','ai','db',[(460,1168),(360,1168),(360,1390)],'keyword rules',(370,1280))
edge('ai-external','ai','providers',[(800,1168),(815,1168),(815,1060),(1320,1060),(1320,1168),(1385,1168)],'remote adapters',(910,1080))
edge('admin-evaluation','admin','benchmark',[(1170,630),(1340,630),(1340,1000),(1760,1000),(1760,1428),(1725,1428)],'runs evaluation',(1505,990))

text('legend','Dashed open arrow: source depends on target. Blue arrow: runtime HTTP request.',40,1510,1700,26,18)
text('notes','Layer-level arrows summarize grouped modules; selected dependencies only. JWT uses Depends; CORS is HTTP middleware.',40,1540,1700,24,17)

# Validate the editable graph before touching either distribution.
cells=root.findall('mxCell'); ids=[c.get('id') for c in cells]
assert len(ids)==len(set(ids))
for c in cells:
    if c.get('edge')=='1':
        assert c.get('source') in ids and c.get('target') in ids
assert len(edge_ids)==20
ET.indent(mx,space='  ')
single=BASE/'drawio'/'11-module.drawio'
ET.ElementTree(mx).write(single,encoding='utf-8',xml_declaration=True)
svg.append('</svg>')
(BASE/'11-module.svg').write_text('\n'.join(svg),encoding='utf-8')
im.save(BASE/'11-module.png')

# Replace only this diagram; keep every other page byte-for-byte intact.
bundle=BASE/'C1SE.06_Architecture_SE50Style.drawio'
original=bundle.read_text(encoding='utf-8')
replacement=ET.tostring(diagram,encoding='unicode')
updated,count=re.subn(r'<diagram\b[^>]*\bid="11-module"[^>]*>.*?</diagram>',lambda _:replacement,original,flags=re.S)
assert count==1
ET.fromstring(updated)
bundle.write_text(updated,encoding='utf-8')
archive=BASE/'C1SE.06_Architecture_Drawio.zip'
with zipfile.ZipFile(archive) as z:
    entries={i.filename:(i,z.read(i.filename)) for i in z.infolist()}
for name,path in [('C1SE.06_Architecture_SE50Style.drawio',bundle),('diagrams/11-module.drawio',single)]:
    info,_=entries[name]
    entries[name]=(info,path.read_bytes())
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for info,data in entries.values():
        z.writestr(info,data)
print(f'Built module view: {len(edge_ids)} dependency/request arrows; standalone, combined, ZIP, SVG and PNG updated.')
