"""Snapshot-bound outstanding material inventory, independent of repair events.

This identifies missing evidence; it never fabricates answers, certifies content,
activates questions or changes their grading. Categories may overlap.
"""
import argparse
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

from scripts.question_quality import quality_problem
from scripts.visual_materials import visual_problem
from scripts.repair_question_materials import FIGURE_CUES

ANSWER_PENDING='原卷答案範圍尚待核對'
ANSWER_MISSING='來源未附答案或評分原則，仍待補件'
AUDIO_MISSING='含聽力題，來源未附音檔'


def content_hash(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def paper_flags(item):
    flags=[f for f in item.get('material_flags',[]) if f not in (ANSWER_PENDING,ANSWER_MISSING,'原卷答案附頁位置尚待核對')]
    status=item.get('answer_status','unconfirmed')
    if status=='not_supplied':flags.append(ANSWER_MISSING)
    elif status!='source_attached':flags.append(ANSWER_PENDING)
    return list(dict.fromkeys(flags))


def paper_asset_name(name,status):
    if '完整原卷' not in name:return name
    if status=='not_supplied':return '完整原卷（來源未附答案）'
    if status!='source_attached':return '完整原卷（答案範圍待核對）'
    return '完整原卷（含來源所附答案）'


def sync_papers(papers,catalog,evidence):
    result=copy.deepcopy(papers)
    missing_audio={q['source_sha256'] for q in catalog['questions'] if q.get('source_sha256') and '聽力' in q['source_id'] and not q.get('audio_materials')}
    for item in result:
        sha=item.get('source_sha256');proof=evidence.get(sha)
        if proof:
            if proof.get('source_filename')!=item['source_filename']:raise ValueError('Paper evidence source mismatch')
            if 'answer_status' in proof:
                status=proof['answer_status'];pages=proof.get('answer_pages',[])
                if status not in ('source_attached','not_supplied','unconfirmed'):raise ValueError('Invalid answer evidence status')
                maximum=max((a.get('pages',0) for a in item['assets']),default=0)
                if any(not isinstance(p,int) or isinstance(p,bool) or not 1<=p<=maximum for p in pages):raise ValueError('Invalid reviewed answer page')
                if status=='source_attached' and not pages or status=='not_supplied' and pages:raise ValueError('Answer evidence pages contradict status')
                item.update(answer_status=status,answer_page_hints=pages)
            if 'audio_status' in proof and proof['audio_status'] not in ('missing','not_required','supplied'):
                raise ValueError('Invalid audio evidence status')
            if proof.get('audio_status') in ('not_required','supplied') and sha in missing_audio:
                raise ValueError('Audio evidence contradicts missing question materials')
        # Absence from an incomplete question index cannot resolve a paper-level
        # missing-audio finding. Only source-bound evidence can clear it.
        item['material_flags']=paper_flags(item)
        audio_status=(proof or {}).get('audio_status')
        if audio_status in ('not_required','supplied'):
            item['material_flags']=[f for f in item['material_flags'] if f!=AUDIO_MISSING]
        if audio_status=='missing' and AUDIO_MISSING not in item['material_flags']:
            item['material_flags'].append(AUDIO_MISSING)
        for note in (proof or {}).get('notes',[]):
            if note not in item['material_flags']:item['material_flags'].append(note)
        if sha in missing_audio and AUDIO_MISSING not in item['material_flags']:item['material_flags'].append(AUDIO_MISSING)
        for asset in item['assets']:asset['name']=paper_asset_name(asset['name'],item.get('answer_status'))
    return result


def inventory(catalog,papers,rendered):
    questions=catalog['questions'];ids=[q['source_id'] for q in questions]
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate source IDs in material inventory')
    gaps={key:[] for key in ('missing_audio','ready_figure_candidates','pending_figure_candidates',
          'choice_key_unverified','reference_text_missing','ready_content_review_pending','ready_visual_integrity_failures')}
    verified=[];figured=[]
    for q in questions:
        sid=q['source_id'];ready=q.get('status')=='ready'
        if '聽力' in sid and not q.get('audio_materials'):gaps['missing_audio'].append(sid)
        valid_figure=bool(q.get('images')) and not visual_problem(q,rendered)
        if ready and valid_figure:figured.append(sid)
        if ready and q.get('images') and not valid_figure:gaps['ready_visual_integrity_failures'].append(sid)
        if FIGURE_CUES.search(q.get('body','')) and not valid_figure:
            gaps['ready_figure_candidates' if ready else 'pending_figure_candidates'].append(sid)
        if q.get('kind') in ('single','multiple') and not q.get('correct'):gaps['choice_key_unverified'].append(sid)
        if not str(q.get('answer') or '').strip():gaps['reference_text_missing'].append(sid)
        if ready:
            if quality_problem(q,True,rendered):gaps['ready_content_review_pending'].append(sid)
            else:verified.append(sid)
    for values in gaps.values():values.sort()
    by_id={q['source_id']:q for q in questions}
    originals=sorted({q['original_source_id'] for q in questions if q.get('content_origin')=='adapted'
        and q.get('original_source_id') in by_id and by_id[q['original_source_id']].get('status')!='ready'
        and q['source_id'] in verified})
    sources=[]
    for item in papers:
        sha=item.get('source_sha256');group=[q['source_id'] for q in questions if sha and q.get('source_sha256')==sha]
        sources.append({'id':item['id'],'source_filename':item.get('source_filename',''),'source_sha256':sha,
                        'answer_status':item.get('answer_status','unconfirmed'),
                        'question_count':item.get('question_count',0),
                        'missing_audio_questions':sorted(set(group)&set(gaps['missing_audio'])),
                        'material_flags':item.get('material_flags',[])})
    status=Counter(q.get('status','unknown') for q in questions)
    counts={'questions':len(questions),'ready':status['ready'],'pending':len(questions)-status['ready'],
            'verified_content':len(verified),'ready_with_verified_figures':len(figured),
            'retired_originals_with_verified_adaptations':len(originals),
            **{key:len(value) for key,value in gaps.items()},
            'ready_choice_key_unverified':sum(by_id[s].get('status')=='ready' for s in gaps['choice_key_unverified']),
            'term_papers':len(papers),'term_indexed_records':sum(p.get('question_count',0) for p in papers),
            'source_answers_missing':sum(p.get('answer_status')=='not_supplied' for p in papers),
            'source_answer_scope_unconfirmed':sum(p.get('answer_status','unconfirmed')=='unconfirmed' for p in papers)}
    return {'schema_version':1,'catalog_content_sha256':content_hash(catalog),'term_content_sha256':content_hash(papers),
            'content_review_complete':False,'scope':'Practice catalog and term paper source materials; categories may overlap.',
            'counts':counts,'gaps':gaps,'verified_content':sorted(verified),'ready_with_verified_figures':sorted(figured),
            'retired_originals_with_verified_adaptations':originals,'papers':sources}


def validate_inventory(catalog,papers,report,rendered,audit=None):
    if report!=inventory(catalog,papers,rendered):raise ValueError('Material inventory does not match the current snapshot')
    if audit and (report['counts']['questions']!=audit['active_questions'] or report['counts']['ready']!=audit['ready_questions']):
        raise ValueError('Material inventory disagrees with the imported database')


def refresh_exam_report(report,papers,coverage=None,gsat=None):
    result=copy.deepcopy(report);counts=result.setdefault('counts',{})
    counts.update(term_papers=len(papers),term_indexed_records=sum(p.get('question_count',0) for p in papers))
    if coverage and coverage.get('passed') and 'markdown_questions' in coverage:
        counts['term_markdown_questions']=coverage['markdown_questions']
    if gsat is not None:
        counts.update(gsat_papers=len(gsat),gsat_indexed_questions=sum(p.get('question_count',0) for p in gsat))
    for key,items in (
        ('term_answer_scope_unconfirmed',[p for p in papers if p.get('answer_status','unconfirmed')=='unconfirmed']),
        ('term_missing_source_answers',[p for p in papers if p.get('answer_status')=='not_supplied']),
        ('term_papers_missing_audio',[p for p in papers if AUDIO_MISSING in p.get('material_flags',[])])):
        result[key]=[p['source_filename'] for p in items];counts[key]=len(items)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for flag in ('catalog','private','rendered','output'):parser.add_argument('--'+flag,type=Path,required=True)
    parser.add_argument('--term-output',type=Path)
    parser.add_argument('--exam-report-output',type=Path)
    args=parser.parse_args();catalog=json.loads(args.catalog.read_text());term=args.private/'term.json';papers=json.loads(term.read_text())
    proof=args.private/'exam-paper-evidence.json';evidence=json.loads(proof.read_text()) if proof.exists() else {}
    if args.term_output:
        if args.term_output.resolve()==term.resolve():parser.error('Paper candidate must differ from the input collection')
        papers=sync_papers(papers,catalog,evidence);args.term_output.write_text(json.dumps(papers,ensure_ascii=False,indent=2))
    if args.exam_report_output:
        existing=args.private/'exam-materials-report.json'
        if args.exam_report_output.resolve()==existing.resolve():parser.error('Report candidate must differ from the input report')
        coverage=args.private/'term-import-coverage.json';gsat=args.private/'gsat.json'
        report=refresh_exam_report(json.loads(existing.read_text()) if existing.exists() else {},papers,
                json.loads(coverage.read_text()) if coverage.exists() else None,
                json.loads(gsat.read_text()) if gsat.exists() else None)
        args.exam_report_output.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    report=inventory(catalog,papers,args.rendered);args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(report['counts'],ensure_ascii=False))


if __name__=='__main__':main()
