"""Integrity checks for source-bound supplemental question figures.

A figure supplements a textual prompt. It does not certify that the question or
answer has received semantic review. Answer images have a separate access gate.
"""
import hashlib
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def visual_problem(question, rendered=None):
    images = question.get('images') or []
    evidence = question.get('visual_materials') or []
    if not images and not evidence:
        return ''
    if len(images) != len(evidence) or not evidence:
        return '題目附圖缺少來源與圖片雜湊證據'
    rendered = Path(rendered or os.environ.get('STUDY_RENDERED', ROOT/'data/rendered')).resolve()
    for image, proof in zip(images, evidence):
        if not isinstance(image, str) or Path(image).name != image or not image.endswith('.png'):
            return '題目附圖路徑不安全'
        if proof.get('file') != image or proof.get('source_sha256') != question.get('source_sha256'):
            return '題目附圖與原卷來源不一致'
        if proof.get('verification') != 'source_crop' or not proof.get('regions'):
            return '題目附圖缺少原卷範圍證據'
        sha=proof.get('sha256','')
        if not isinstance(sha,str) or not re.fullmatch(r'[0-9a-f]{64}',sha):
            return '題目附圖 SHA256 無效'
        path=rendered/image
        if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
            return '題目附圖不存在或 SHA256 不符'
    return ''
