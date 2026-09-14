"""Produce contact sheets for checking EVERY released crop, including shared stems."""
import json
from pathlib import Path
import fitz
ROOT=Path(__file__).resolve().parents[1]
qs=json.loads((ROOT/'data/catalog.json').read_text())['questions']
items=[]
for q in qs:
    for i,image in enumerate(q['images']):items.append((q['source_id'],i,image))
out=ROOT/'data/review';out.mkdir(exist_ok=True)
for offset in range(0,len(items),12):
    doc=fitz.open();page=doc.new_page(width=1200,height=1800)
    for i,(qid,part,name) in enumerate(items[offset:offset+12]):
        x=(i%2)*600;y=(i//2)*300
        page.insert_text((x+8,y+16),qid.encode('ascii','replace').decode()+f' part {part+1}',fontsize=12)
        page.insert_image(fitz.Rect(x+5,y+23,x+595,y+295),filename=str(ROOT/'data/rendered'/name),keep_proportion=True)
        page.draw_rect(fitz.Rect(x,y,x+600,y+300),color=(.8,.8,.8),width=.5)
    page.get_pixmap().save(out/f'contact-{offset//12:02}.png')
    doc.close()
print('contact sheets:',(len(items)+11)//12)
