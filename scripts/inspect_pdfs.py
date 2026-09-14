"""Generate source page contact sheets and text/geometry for explicit crop review."""
import json
from pathlib import Path
import fitz

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path('/home/ubuntu/study-source/高二歷屆md版/原始PDF')
OUT=ROOT/'data/review'
OUT.mkdir(parents=True,exist_ok=True)
for year in (112,113,114):
    for subject,name in [('math','數學高二數A'),('physics','物理高二'),('chemistry','化學高二')]:
        doc=fitz.open(SOURCE/f'「{year}11{name}.pdf」的副本.pdf')
        key=f'{subject}-{year}'
        lines=[]
        sheet=fitz.open()
        for i,page in enumerate(doc):
            dest=sheet.new_page(width=page.rect.width,height=page.rect.height)
            dest.show_pdf_page(dest.rect,doc,i)
            dest.insert_text((5,15),f'{key} PDF page {i+1}',fontsize=12,color=(1,0,0))
            dest.get_pixmap(matrix=fitz.Matrix(1,1)).save(OUT/f'{key}-{i+1}.png')
            for block in page.get_text('dict')['blocks']:
                for line in block.get('lines',[]):
                    text=''.join(s['text'] for s in line['spans'])
                    lines.append({'page':i+1,'bbox':[round(v,1) for v in line['bbox']],'text':text})
        (OUT/f'{key}.json').write_text(json.dumps(lines,ensure_ascii=False,indent=2))
        doc.close();sheet.close()
