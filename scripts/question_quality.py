"""Content-bound review records. Evidence lives only in the private review ledger."""
import hashlib
import json

FIELDS = ('source_id', 'original_source_id', 'source_sha256', 'subject', 'year', 'number',
          'body', 'stem', 'kind', 'question_type', 'options', 'correct', 'answer',
          'explanation', 'grading', 'images', 'answer_images', 'passage_text',
          'option_a', 'option_b', 'option_c', 'option_d', 'option_e',
          'content_origin', 'source_summary')


def fingerprint(question):
    content = {key: question.get(key) for key in FIELDS}
    if question.get('visual_materials'):
        content['visual_materials']=question['visual_materials']
    return hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode()).hexdigest()


def quality_problem(question, required=False, rendered=None):
    review = question.get('quality_review')
    if not review:
        return '尚未完成題幹與答案校對' if required else ''
    if review.get('status') != 'verified':
        return '尚未完成題幹與答案校對'
    if review.get('fingerprint') != fingerprint(question):
        return '校對後內容已變更，需重新核對'
    if question.get('answer_images'):
        return '校對題目仍依賴答案圖片'
    if question.get('images'):
        from scripts.visual_materials import visual_problem
        problem=visual_problem(question, rendered)
        if problem:return problem
    if question.get('content_origin') not in ('original', 'adapted', 'authored'):
        return '缺少題目來源類型'
    return ''
