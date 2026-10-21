"""Restore reviewed source crops as figures; preserve missing-audio material.

Writes a candidate catalog only. This does not invent answers, change grading,
certify semantic review, or publish to SQLite. Source PDFs remain immutable.
"""
import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

import fitz

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from scripts.extract_question_text import contains_answer_material

FIGURE_CUES=re.compile(r'右圖|下圖|如圖|附圖|右表|下表')


def restore_crops(question, source, rendered):
    pdf=source/'高二歷屆md版/原始PDF'/question['source']
    if hashlib.sha256(pdf.read_bytes()).hexdigest()!=question['source_sha256']:
        raise ValueError('Figure source hash mismatch: '+question['source_id'])
    images,proofs=[],[]
    redactions=question.get('figure_redactions') or []
    applied=set()
    rendered.mkdir(parents=True,exist_ok=True)
    with fitz.open(pdf) as doc:
        for region in question['crop_rects']:
            pn,*box=region
            if not isinstance(pn,int) or not 1<=pn<=len(doc):
                raise ValueError('Invalid source figure page')
            answer_pages=question.get('answer_page',[])
            if isinstance(answer_pages,int):answer_pages=[answer_pages]
            if pn in answer_pages:
                raise ValueError('Figure crop is on an answer page')
            page=doc[pn-1];rect=fitz.Rect(box)
            if rect.is_empty or not page.rect.contains(rect):
                raise ValueError('Figure crop falls outside the page')
            masks=[]
            for index,mask in enumerate(redactions):
                if mask[0]!=pn:continue
                cut=fitz.Rect(mask[1:])
                if cut.is_empty or not page.rect.contains(cut):raise ValueError('Invalid figure redaction')
                if not rect.intersects(cut):continue
                if not rect.contains(cut):raise ValueError('Figure redaction crosses crop boundary')
                masks.append(mask);applied.add(index)
            view=page;temporary=None
            if masks:
                temporary=fitz.open();temporary.insert_pdf(doc,from_page=pn-1,to_page=pn-1);view=temporary[0]
                for mask in masks:view.add_redact_annot(fitz.Rect(mask[1:]),fill=(1,1,1))
                view.apply_redactions(images=0,graphics=0)
            if contains_answer_material(view.get_text(clip=rect)):
                raise ValueError('Figure crop contains answer material')
            identity=json.dumps([question['source_sha256'],region]+([masks] if masks else []),sort_keys=True)
            name='figure-'+hashlib.sha256(identity.encode()).hexdigest()[:24]+'.png'
            path=rendered/name
            if not path.exists():view.get_pixmap(matrix=fitz.Matrix(2,2),clip=rect,alpha=False).save(path)
            images.append(name)
            proofs.append({'file':name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                           'source_sha256':question['source_sha256'],'regions':[region],'verification':'source_crop'})
            if masks:proofs[-1]['redactions']=masks
            if temporary is not None:temporary.close()
    if len(applied)!=len(redactions):raise ValueError('Figure redaction does not belong to a crop')
    question.update(images=images,visual_materials=proofs)


def repair(catalog,source,rendered):
    result=copy.deepcopy(catalog);restored=[];missing_audio=[];newly_quarantined=[];pending_figures=[];verified_figures=[]
    for q in result['questions']:
        if '聽力' in q['source_id'] and not q.get('audio_materials'):
            if q.get('status')=='ready':
                q.update(status='disputed',issue='聽力來源缺少完整題目／音檔，保留原卷索引待補件')
                newly_quarantined.append(q['source_id'])
            missing_audio.append(q['source_id']);continue
        if q.get('status')!='ready':continue
        if FIGURE_CUES.search(q.get('body','')):
            if q.get('crop_rects'):
                restore_crops(q,source,rendered);restored.append(q['source_id'])
            elif not q.get('images'):pending_figures.append(q['source_id'])
        if q.get('images'):
            from scripts.visual_materials import visual_problem
            if not visual_problem(q,rendered):verified_figures.append(q['source_id'])
    return result,{'restored_figures':restored,'missing_audio':missing_audio,'pending_figure_review':pending_figures,
                   'newly_quarantined_audio':newly_quarantined,'ready_with_verified_figures':verified_figures,
                   'content_review_complete':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--catalog',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--source',type=Path,default=Path('/home/ubuntu/study-source'))
    p.add_argument('--rendered',type=Path,required=True);p.add_argument('--report',type=Path,required=True)
    a=p.parse_args()
    if a.output.resolve()==a.catalog.resolve():p.error('Candidate output must differ from the live catalog')
    catalog,report=repair(json.loads(a.catalog.read_text()),a.source,a.rendered)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(catalog,ensure_ascii=False,indent=2))
    a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:len(v) if isinstance(v,list) else v for k,v in report.items()},ensure_ascii=False))


if __name__=='__main__':main()
