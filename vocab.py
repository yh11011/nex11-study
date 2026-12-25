"""Junior high basic 1200 English vocabulary schema, quiz engine, and REST API."""
from __future__ import annotations

import hashlib
import json
import random
import sqlite3
import time
import uuid
from datetime import date as _date
from typing import Any, Literal

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field


VOCAB_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS study_users (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL DEFAULT '',
    display_name TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'student',
    last_seen REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS vocab_words (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    word TEXT NOT NULL UNIQUE COLLATE NOCASE,
    pos TEXT NOT NULL DEFAULT '',
    pos_zh TEXT NOT NULL DEFAULT '',
    meaning_zh TEXT NOT NULL,
    example_en TEXT NOT NULL DEFAULT '',
    example_zh TEXT NOT NULL DEFAULT '',
    topic_group TEXT NOT NULL,
    group_order INTEGER NOT NULL DEFAULT 0,
    level TEXT NOT NULL DEFAULT 'moe_1200',
    source TEXT NOT NULL DEFAULT 'moe_word_db',
    created_at REAL NOT NULL DEFAULT (strftime('%s', 'now')),
    updated_at REAL NOT NULL DEFAULT (strftime('%s', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_vocab_words_group ON vocab_words(topic_group, group_order, word);
CREATE INDEX IF NOT EXISTS idx_vocab_words_level ON vocab_words(level, group_order);

CREATE TABLE IF NOT EXISTS vocab_user_progress (
    user_id TEXT NOT NULL,
    word_id INTEGER NOT NULL REFERENCES vocab_words(id) ON DELETE CASCADE,
    mastery_level INTEGER NOT NULL DEFAULT 0 CHECK(mastery_level BETWEEN 0 AND 5),
    seen_count INTEGER NOT NULL DEFAULT 0,
    correct_count INTEGER NOT NULL DEFAULT 0,
    wrong_count INTEGER NOT NULL DEFAULT 0,
    streak INTEGER NOT NULL DEFAULT 0,
    is_starred INTEGER NOT NULL DEFAULT 0 CHECK(is_starred IN (0, 1)),
    last_result TEXT NOT NULL DEFAULT '' CHECK(last_result IN ('', 'correct', 'wrong', 'unsure')),
    next_review_at REAL NOT NULL DEFAULT 0,
    last_reviewed_at REAL NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL DEFAULT (strftime('%s', 'now')),
    PRIMARY KEY (user_id, word_id)
);
CREATE INDEX IF NOT EXISTS idx_vocab_progress_user_review ON vocab_user_progress(user_id, next_review_at);
CREATE INDEX IF NOT EXISTS idx_vocab_progress_user_wrong ON vocab_user_progress(user_id, wrong_count DESC, last_reviewed_at DESC);
CREATE INDEX IF NOT EXISTS idx_vocab_progress_user_mastery ON vocab_user_progress(user_id, mastery_level);

CREATE TABLE IF NOT EXISTS vocab_quiz_attempts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    session_id TEXT NOT NULL DEFAULT '',
    word_id INTEGER NOT NULL REFERENCES vocab_words(id) ON DELETE CASCADE,
    question_mode TEXT NOT NULL DEFAULT 'en_to_zh' CHECK(question_mode IN ('en_to_zh', 'zh_to_en', 'listening', 'spelling', 'example_cloze', 'flashcard')),
    user_answer TEXT NOT NULL DEFAULT '',
    correct_answer TEXT NOT NULL DEFAULT '',
    is_correct INTEGER NOT NULL DEFAULT 0 CHECK(is_correct IN (0, 1)),
    uncertain INTEGER NOT NULL DEFAULT 0 CHECK(uncertain IN (0, 1)),
    elapsed_ms INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL DEFAULT (strftime('%s', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_vocab_attempts_user_time ON vocab_quiz_attempts(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_vocab_attempts_session ON vocab_quiz_attempts(session_id, word_id);
CREATE INDEX IF NOT EXISTS idx_vocab_attempts_user_word ON vocab_quiz_attempts(user_id, word_id, created_at DESC);

CREATE TABLE IF NOT EXISTS vocab_sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    assigned_by TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'user' CHECK(source IN ('user', 'ai', 'admin')),
    title TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    topic_group TEXT NOT NULL DEFAULT '',
    question_mode TEXT NOT NULL DEFAULT 'en_to_zh' CHECK(question_mode IN ('en_to_zh', 'zh_to_en', 'listening', 'mixed')),
    questions TEXT NOT NULL DEFAULT '[]',
    answers TEXT NOT NULL DEFAULT '{}',
    total_questions INTEGER NOT NULL DEFAULT 0,
    answered_count INTEGER NOT NULL DEFAULT 0,
    correct_count INTEGER NOT NULL DEFAULT 0,
    completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0, 1)),
    scheduled_date TEXT NOT NULL DEFAULT '',
    idempotency_key TEXT NOT NULL DEFAULT '',
    request_hash TEXT NOT NULL DEFAULT '',
    reviewed INTEGER NOT NULL DEFAULT 0 CHECK(reviewed IN (0, 1)),
    review_note TEXT NOT NULL DEFAULT '',
    reviewed_at REAL NOT NULL DEFAULT 0,
    created_at REAL NOT NULL DEFAULT (strftime('%s', 'now')),
    submitted_at REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_vocab_sessions_user ON vocab_sessions(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_vocab_sessions_user_idem ON vocab_sessions(user_id, idempotency_key);
"""

SRM_INTERVALS_SEC = (
    60 * 10,         # level 0 -> 10 min
    60 * 60 * 12,    # level 1 -> 12 hr
    86400 * 1,       # level 2 -> 1 day
    86400 * 3,       # level 3 -> 3 days
    86400 * 7,       # level 4 -> 7 days
    86400 * 14,      # level 5 -> 14 days
)


def ensure_vocab_schema(conn: sqlite3.Connection) -> None:
    """Idempotently create vocabulary tables, indexes, and migrate older constraints."""
    conn.executescript(VOCAB_SCHEMA_SQL)
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='vocab_quiz_attempts'"
    ).fetchone()
    if row and row[0] and "'listening'" not in row[0]:
        conn.executescript(
            """
            CREATE TABLE vocab_quiz_attempts_new (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                session_id TEXT NOT NULL DEFAULT '',
                word_id INTEGER NOT NULL REFERENCES vocab_words(id) ON DELETE CASCADE,
                question_mode TEXT NOT NULL DEFAULT 'en_to_zh' CHECK(question_mode IN ('en_to_zh', 'zh_to_en', 'listening', 'spelling', 'example_cloze', 'flashcard')),
                user_answer TEXT NOT NULL DEFAULT '',
                correct_answer TEXT NOT NULL DEFAULT '',
                is_correct INTEGER NOT NULL DEFAULT 0 CHECK(is_correct IN (0, 1)),
                uncertain INTEGER NOT NULL DEFAULT 0 CHECK(uncertain IN (0, 1)),
                elapsed_ms INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL DEFAULT (strftime('%s', 'now'))
            );
            INSERT INTO vocab_quiz_attempts_new
                SELECT id, user_id, session_id, word_id, question_mode, user_answer,
                       correct_answer, is_correct, uncertain, elapsed_ms, created_at
                FROM vocab_quiz_attempts;
            DROP TABLE vocab_quiz_attempts;
            ALTER TABLE vocab_quiz_attempts_new RENAME TO vocab_quiz_attempts;
            CREATE INDEX IF NOT EXISTS idx_vocab_attempts_user_time ON vocab_quiz_attempts(user_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_vocab_attempts_session ON vocab_quiz_attempts(session_id, word_id);
            CREATE INDEX IF NOT EXISTS idx_vocab_attempts_user_word ON vocab_quiz_attempts(user_id, word_id, created_at DESC);
            """
        )


def record_study_user(
    conn: sqlite3.Connection,
    user_id: str,
    username: str = '',
    display_name: str = '',
    role: str = 'student',
) -> None:
    """Upsert a non-guest user into study_users for admin visibility and lookup."""
    uid = str(user_id or '').strip()
    if not uid or uid.startswith('guest_'):
        return
    now = time.time()
    conn.execute(
        """
        INSERT INTO study_users(user_id, username, display_name, role, last_seen)
        VALUES(?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            username = CASE WHEN excluded.username != '' THEN excluded.username ELSE study_users.username END,
            display_name = CASE WHEN excluded.display_name != '' THEN excluded.display_name ELSE study_users.display_name END,
            role = CASE WHEN excluded.role != '' THEN excluded.role ELSE study_users.role END,
            last_seen = excluded.last_seen
        """,
        (uid, username.strip(), display_name.strip(), role.strip() or 'student', now),
    )


POS_ZH_TO_EN = {
    '名詞': 'n.',
    '動詞': 'v.',
    '形容詞': 'adj.',
    '副詞': 'adv.',
    '介系詞': 'prep.',
    '連接詞': 'conj.',
    '代名詞': 'pron.',
    '冠詞': 'art.',
    '助動詞': 'aux.',
    '感歎詞': 'int.',
    '感嘆詞': 'int.',
    '縮寫': 'abbr.',
    '片語': 'phr.',
    '縮短形': 'contr.',
    '數詞': 'num.',
}


def normalize_pos(pos_zh: str) -> str:
    """Convert Traditional Chinese POS labels (e.g. '動詞/名詞') to compact tags ('v./n.')."""
    if not pos_zh:
        return ''
    parts = [p.strip() for p in pos_zh.replace('／', '/').split('/') if p.strip()]
    mapped = [POS_ZH_TO_EN.get(p, p) for p in parts]
    return '/'.join(dict.fromkeys(mapped))


def _theme_of(topic_group: str) -> str:
    parts = (topic_group or '').rsplit(' ', 1)
    if len(parts) == 2 and parts[1].isdigit():
        return parts[0]
    return topic_group or ''


def _apply_progress_update(
    conn: sqlite3.Connection,
    user_id: str,
    word_id: int,
    result: Literal['correct', 'wrong', 'unsure'],
    now: float,
) -> dict[str, Any]:
    existing = conn.execute(
        'SELECT * FROM vocab_user_progress WHERE user_id=? AND word_id=?',
        (user_id, word_id),
    ).fetchone()
    if existing:
        mastery = int(existing['mastery_level'])
        seen = int(existing['seen_count']) + 1
        correct = int(existing['correct_count'])
        wrong = int(existing['wrong_count'])
        streak = int(existing['streak'])
        starred = int(existing['is_starred'])
    else:
        mastery = 0
        seen = 1
        correct = 0
        wrong = 0
        streak = 0
        starred = 0

    if result == 'correct':
        correct += 1
        streak += 1
        mastery = min(5, mastery + 1)
        next_review = now + SRM_INTERVALS_SEC[mastery]
    elif result == 'wrong':
        wrong += 1
        streak = 0
        mastery = max(0, mastery - 1)
        next_review = now + SRM_INTERVALS_SEC[0]
    else:
        streak = 0
        next_review = now + 3600

    conn.execute(
        """
        INSERT INTO vocab_user_progress(
            user_id, word_id, mastery_level, seen_count, correct_count, wrong_count,
            streak, is_starred, last_result, next_review_at, last_reviewed_at, updated_at
        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id, word_id) DO UPDATE SET
            mastery_level=excluded.mastery_level,
            seen_count=excluded.seen_count,
            correct_count=excluded.correct_count,
            wrong_count=excluded.wrong_count,
            streak=excluded.streak,
            last_result=excluded.last_result,
            next_review_at=excluded.next_review_at,
            last_reviewed_at=excluded.last_reviewed_at,
            updated_at=excluded.updated_at
        """,
        (
            user_id, word_id, mastery, seen, correct, wrong,
            streak, starred, result, next_review, now, now,
        ),
    )
    return {
        'word_id': word_id,
        'mastery_level': mastery,
        'seen_count': seen,
        'correct_count': correct,
        'wrong_count': wrong,
        'streak': streak,
        'is_starred': bool(starred),
        'last_result': result,
        'next_review_at': next_review,
        'last_reviewed_at': now,
    }


def _build_quiz_questions(
    conn: sqlite3.Connection,
    user_id: str,
    *,
    topic_group: str = '',
    theme: str = '',
    word_ids: list[int] | None = None,
    wrong_only: bool = False,
    wrong_first: bool = False,
    question_mode: Literal['en_to_zh', 'zh_to_en', 'listening', 'mixed'] = 'en_to_zh',
    count: int = 10,
) -> list[dict[str, Any]]:
    all_words = [
        dict(r)
        for r in conn.execute(
            'SELECT id, word, pos, pos_zh, meaning_zh, example_en, example_zh, topic_group, group_order '
            'FROM vocab_words ORDER BY group_order, id'
        ).fetchall()
    ]
    if not all_words:
        raise ValueError('單字庫尚未匯入任何單字')

    by_id = {w['id']: w for w in all_words}
    progress_rows = conn.execute(
        'SELECT word_id, mastery_level, wrong_count, last_result FROM vocab_user_progress WHERE user_id=?',
        (user_id,),
    ).fetchall()
    prog_by_wid = {int(r['word_id']): dict(r) for r in progress_rows}

    def is_wrong_book(wid: int) -> bool:
        p = prog_by_wid.get(wid)
        return bool(p and p['wrong_count'] > 0 and (p['last_result'] == 'wrong' or p['mastery_level'] < 3))

    selected: list[dict[str, Any]] = []
    if word_ids:
        seen_ids: set[int] = set()
        missing: list[int] = []
        for wid in word_ids:
            if wid in seen_ids:
                continue
            seen_ids.add(wid)
            w = by_id.get(int(wid))
            if not w:
                missing.append(wid)
            else:
                selected.append(w)
        if missing:
            raise ValueError('找不到單字 ID: ' + ', '.join(str(x) for x in missing))
    else:
        pool = all_words
        if topic_group:
            pool = [w for w in pool if w['topic_group'] == topic_group]
            if not pool:
                raise ValueError(f'找不到單字分組：{topic_group}')
        elif theme:
            pool = [w for w in pool if _theme_of(w['topic_group']) == theme]
            if not pool:
                raise ValueError(f'找不到主題：{theme}')

        if wrong_only:
            wrong_pool = [w for w in pool if is_wrong_book(w['id'])]
            if not wrong_pool:
                raise ValueError('目前錯字本沒有可練習的單字')
            wrong_pool.sort(
                key=lambda w: (-prog_by_wid[w['id']]['wrong_count'], prog_by_wid[w['id']]['mastery_level'], random.random())
            )
            selected = wrong_pool[:count]
        elif wrong_first:
            wrong_pool = [w for w in pool if is_wrong_book(w['id'])]
            other_pool = [w for w in pool if not is_wrong_book(w['id'])]
            wrong_pool.sort(
                key=lambda w: (-prog_by_wid[w['id']]['wrong_count'], prog_by_wid[w['id']]['mastery_level'], random.random())
            )
            random.shuffle(other_pool)
            selected = (wrong_pool + other_pool)[:count]
        else:
            shuffled = list(pool)
            random.shuffle(shuffled)
            selected = shuffled[:count]

    if not selected:
        raise ValueError('沒有符合條件的單字可出題')

    modes_cycle = ['en_to_zh', 'zh_to_en', 'listening']
    labels = ['A', 'B', 'C', 'D']
    questions: list[dict[str, Any]] = []

    for idx, target in enumerate(selected):
        qmode = modes_cycle[idx % len(modes_cycle)] if question_mode == 'mixed' else question_mode
        same_group_pos = [
            w for w in all_words
            if w['id'] != target['id']
            and w['word'].lower() != target['word'].lower()
            and w['meaning_zh'] != target['meaning_zh']
            and w['topic_group'] == target['topic_group']
            and (not target['pos'] or w['pos'] == target['pos'])
        ]
        same_pos = [
            w for w in all_words
            if w['id'] != target['id']
            and w['word'].lower() != target['word'].lower()
            and w['meaning_zh'] != target['meaning_zh']
            and (not target['pos'] or w['pos'] == target['pos'])
        ]
        fallback = [
            w for w in all_words
            if w['id'] != target['id']
            and w['word'].lower() != target['word'].lower()
            and w['meaning_zh'] != target['meaning_zh']
        ]
        random.shuffle(same_group_pos)
        random.shuffle(same_pos)
        random.shuffle(fallback)

        distractors: list[dict[str, Any]] = []
        used_words = {target['word'].lower()}
        used_meanings = {target['meaning_zh']}
        for cand in same_group_pos + same_pos + fallback:
            if len(distractors) >= 3:
                break
            if cand['word'].lower() in used_words or cand['meaning_zh'] in used_meanings:
                continue
            used_words.add(cand['word'].lower())
            used_meanings.add(cand['meaning_zh'])
            distractors.append(cand)

        option_words = [target] + distractors
        random.shuffle(option_words)

        options = []
        correct_label = 'A'
        correct_text = ''
        for opt_idx, ow in enumerate(option_words):
            lbl = labels[opt_idx]
            text = ow['meaning_zh'] if qmode == 'en_to_zh' else ow['word']
            options.append({'label': lbl, 'text': text})
            if ow['id'] == target['id']:
                correct_label = lbl
                correct_text = text

        if qmode == 'en_to_zh':
            prompt = target['word']
        elif qmode == 'zh_to_en':
            prompt = target['meaning_zh']
        else:
            prompt = '請點擊播放鍵，聽發音選出正確的英文單字'

        questions.append({
            'index': idx,
            'word_id': target['id'],
            'word': target['word'],
            'pos': target['pos'],
            'pos_zh': target['pos_zh'],
            'meaning_zh': target['meaning_zh'],
            'topic_group': target['topic_group'],
            'question_mode': qmode,
            'prompt': prompt,
            'audio_word': target['word'],
            'options': options,
            'correct_label': correct_label,
            'correct_text': correct_text,
        })

    return questions


def create_vocab_session_for_user(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    assigned_by: str = '',
    source: Literal['user', 'ai', 'admin'] = 'user',
    title: str = '',
    note: str = '',
    topic_group: str = '',
    theme: str = '',
    word_ids: list[int] | None = None,
    wrong_only: bool = False,
    wrong_first: bool = False,
    question_mode: Literal['en_to_zh', 'zh_to_en', 'listening', 'mixed'] = 'en_to_zh',
    count: int = 10,
    scheduled_date: str = '',
    idempotency_key: str = '',
) -> tuple[dict[str, Any], bool]:
    """Create (or idempotently return) a vocab quiz session for a specific user."""
    if scheduled_date:
        try:
            _date.fromisoformat(scheduled_date)
        except ValueError:
            raise ValueError('scheduled_date 格式須為 YYYY-MM-DD') from None

    norm_word_ids = [int(w) for w in (word_ids or [])]
    payload = {
        'user_id': user_id,
        'title': title.strip(),
        'note': note.strip(),
        'topic_group': topic_group.strip(),
        'theme': theme.strip(),
        'word_ids': norm_word_ids,
        'wrong_only': bool(wrong_only),
        'wrong_first': bool(wrong_first),
        'question_mode': question_mode,
        'count': count,
        'scheduled_date': scheduled_date,
    }
    req_hash = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode('utf-8')
    ).hexdigest()

    if idempotency_key:
        prior = conn.execute(
            'SELECT * FROM vocab_sessions WHERE user_id=? AND idempotency_key=? AND idempotency_key!=?',
            (user_id, idempotency_key, ''),
        ).fetchone()
        if prior:
            if prior['request_hash'] != req_hash:
                raise ValueError('此冪等鍵已用於不同單字測驗')
            return format_vocab_session(prior, reveal_answers=bool(prior['completed'])), True

    questions = _build_quiz_questions(
        conn,
        user_id,
        topic_group=topic_group.strip(),
        theme=theme.strip(),
        word_ids=norm_word_ids or None,
        wrong_only=wrong_only,
        wrong_first=wrong_first,
        question_mode=question_mode,
        count=count,
    )

    mode_titles = {
        'en_to_zh': '看英選中',
        'zh_to_en': '看中選英',
        'listening': '聽音選字',
        'mixed': '綜合測驗',
    }
    final_title = title.strip()
    if not final_title:
        if wrong_only:
            final_title = f'錯字本重練 · {mode_titles[question_mode]}'
        elif topic_group.strip():
            final_title = f'{topic_group.strip()} · {mode_titles[question_mode]}'
        elif theme.strip():
            final_title = f'{theme.strip()} · {mode_titles[question_mode]}'
        else:
            final_title = f'國中 1200 單字 · {mode_titles[question_mode]}'

    sid = str(uuid.uuid4())
    now = time.time()
    conn.execute(
        """
        INSERT INTO vocab_sessions(
            id, user_id, assigned_by, source, title, note, topic_group, question_mode,
            questions, answers, total_questions, answered_count, correct_count,
            completed, scheduled_date, idempotency_key, request_hash, created_at
        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', ?, 0, 0, 0, ?, ?, ?, ?)
        """,
        (
            sid, user_id, assigned_by, source, final_title, note.strip(),
            topic_group.strip(), question_mode,
            json.dumps(questions, ensure_ascii=False),
            len(questions), scheduled_date, idempotency_key, req_hash, now,
        ),
    )
    row = conn.execute('SELECT * FROM vocab_sessions WHERE id=?', (sid,)).fetchone()
    return format_vocab_session(row, reveal_answers=False), False


def format_vocab_session(row: sqlite3.Row, *, reveal_answers: bool = False) -> dict[str, Any]:
    raw_questions = json.loads(row['questions'] or '[]')
    answers = json.loads(row['answers'] or '{}')
    completed = bool(row['completed'])
    show = reveal_answers or completed
    questions_out = []
    for q in raw_questions:
        key = str(q['word_id'])
        user_ans = answers.get(key, answers.get(str(q['index']), ''))
        item: dict[str, Any] = {
            'index': q['index'],
            'word_id': q['word_id'],
            'pos': q.get('pos', ''),
            'pos_zh': q.get('pos_zh', ''),
            'topic_group': q.get('topic_group', ''),
            'question_mode': q['question_mode'],
            'prompt': q['prompt'],
            'audio_word': q['audio_word'],
            'options': q['options'],
        }
        if q['question_mode'] == 'en_to_zh':
            item['word'] = q['word']
        elif q['question_mode'] == 'zh_to_en':
            item['meaning_zh'] = q['meaning_zh']
        if show:
            item['word'] = q['word']
            item['meaning_zh'] = q['meaning_zh']
            item['correct_label'] = q['correct_label']
            item['correct_text'] = q['correct_text']
            item['user_answer'] = user_ans
            item['is_correct'] = (user_ans == q['correct_label']) if user_ans else False
        questions_out.append(item)

    total = int(row['total_questions'] or len(raw_questions))
    correct = int(row['correct_count'] or 0)
    return {
        'id': row['id'],
        'user_id': row['user_id'],
        'assigned_by': row['assigned_by'],
        'source': row['source'],
        'title': row['title'],
        'note': row['note'],
        'topic_group': row['topic_group'],
        'question_mode': row['question_mode'],
        'total_questions': total,
        'answered_count': int(row['answered_count'] or 0),
        'correct_count': correct,
        'accuracy': round(correct / total * 100) if (completed and total > 0) else None,
        'completed': completed,
        'scheduled_date': row['scheduled_date'],
        'reviewed': bool(row['reviewed']),
        'review_note': row['review_note'],
        'created_at': row['created_at'],
        'submitted_at': row['submitted_at'],
        'questions': questions_out,
    }


def get_vocab_overview_data(conn: sqlite3.Connection, user_id: str) -> dict[str, Any]:
    now = time.time()
    total_words = conn.execute('SELECT count(*) FROM vocab_words').fetchone()[0]
    stats_row = conn.execute(
        """
        SELECT
            SUM(CASE WHEN seen_count > 0 THEN 1 ELSE 0 END) AS seen_words,
            SUM(CASE WHEN mastery_level >= 3 THEN 1 ELSE 0 END) AS mastered_words,
            SUM(CASE WHEN wrong_count > 0 AND (last_result = 'wrong' OR mastery_level < 3) THEN 1 ELSE 0 END) AS wrong_book_count,
            SUM(CASE WHEN is_starred = 1 THEN 1 ELSE 0 END) AS starred_count,
            SUM(CASE WHEN next_review_at > 0 AND next_review_at <= ? THEN 1 ELSE 0 END) AS due_count
        FROM vocab_user_progress
        WHERE user_id = ?
        """,
        (now, user_id),
    ).fetchone()

    group_rows = conn.execute(
        """
        SELECT
            w.topic_group,
            MIN(w.group_order) AS group_order,
            COUNT(w.id) AS word_count,
            SUM(CASE WHEN COALESCE(p.seen_count, 0) > 0 THEN 1 ELSE 0 END) AS seen_count,
            SUM(CASE WHEN COALESCE(p.mastery_level, 0) >= 3 THEN 1 ELSE 0 END) AS mastered_count,
            SUM(CASE WHEN COALESCE(p.wrong_count, 0) > 0 AND (COALESCE(p.last_result, '') = 'wrong' OR COALESCE(p.mastery_level, 0) < 3) THEN 1 ELSE 0 END) AS wrong_count
        FROM vocab_words w
        LEFT JOIN vocab_user_progress p
            ON p.word_id = w.id AND p.user_id = ?
        GROUP BY w.topic_group
        ORDER BY MIN(w.group_order), w.topic_group
        """,
        (user_id,),
    ).fetchall()

    groups = []
    themes: list[str] = []
    seen_themes: set[str] = set()
    for r in group_rows:
        wc = int(r['word_count'] or 0)
        mc = int(r['mastered_count'] or 0)
        theme = _theme_of(r['topic_group'])
        if theme and theme not in seen_themes:
            seen_themes.add(theme)
            themes.append(theme)
        groups.append({
            'topic_group': r['topic_group'],
            'theme': theme,
            'group_order': int(r['group_order'] or 0),
            'word_count': wc,
            'seen_count': int(r['seen_count'] or 0),
            'mastered_count': mc,
            'wrong_count': int(r['wrong_count'] or 0),
            'mastery_pct': round(mc / wc * 100) if wc else 0,
        })

    assigned_rows = conn.execute(
        """
        SELECT id, title, note, topic_group, question_mode, total_questions, answered_count,
               correct_count, completed, scheduled_date, source, assigned_by, created_at, submitted_at
        FROM vocab_sessions
        WHERE user_id = ? AND source IN ('ai', 'admin')
        ORDER BY completed ASC, scheduled_date DESC, created_at DESC
        LIMIT 20
        """,
        (user_id,),
    ).fetchall()
    assigned_sessions = []
    for r in assigned_rows:
        total = int(r['total_questions'] or 0)
        correct = int(r['correct_count'] or 0)
        completed = bool(r['completed'])
        assigned_sessions.append({
            'id': r['id'],
            'title': r['title'],
            'note': r['note'],
            'topic_group': r['topic_group'],
            'question_mode': r['question_mode'],
            'total_questions': total,
            'answered_count': int(r['answered_count'] or 0),
            'correct_count': correct,
            'accuracy': round(correct / total * 100) if (completed and total > 0) else None,
            'completed': completed,
            'scheduled_date': r['scheduled_date'],
            'source': r['source'],
            'assigned_by': r['assigned_by'],
            'created_at': r['created_at'],
            'submitted_at': r['submitted_at'],
        })

    return {
        'total_words': total_words,
        'seen_words': int(stats_row['seen_words'] or 0),
        'mastered_words': int(stats_row['mastered_words'] or 0),
        'wrong_book_count': int(stats_row['wrong_book_count'] or 0),
        'starred_count': int(stats_row['starred_count'] or 0),
        'due_count': int(stats_row['due_count'] or 0),
        'mastery_pct': round(int(stats_row['mastered_words'] or 0) / total_words * 100) if total_words else 0,
        'themes': themes,
        'groups': groups,
        'assigned_sessions': assigned_sessions,
    }


def query_vocab_words_for_user(
    conn: sqlite3.Connection,
    user_id: str,
    *,
    topic_group: str = '',
    theme: str = '',
    q: str = '',
    word_filter: Literal['all', 'wrong', 'starred', 'unseen', 'due', 'mastered'] = 'all',
    offset: int = 0,
    limit: int = 50,
) -> dict[str, Any]:
    clauses = ['1=1']
    params: list[Any] = [user_id]
    if topic_group:
        clauses.append('w.topic_group = ?')
        params.append(topic_group)
    elif theme:
        clauses.append('(w.topic_group = ? OR w.topic_group LIKE ?)')
        params.extend([theme, f'{theme} %'])
    if q.strip():
        like = f'%{q.strip()}%'
        clauses.append('(w.word LIKE ? OR w.meaning_zh LIKE ? OR w.topic_group LIKE ?)')
        params.extend([like, like, like])
    if word_filter == 'wrong':
        clauses.append("COALESCE(p.wrong_count, 0) > 0 AND (COALESCE(p.last_result, '') = 'wrong' OR COALESCE(p.mastery_level, 0) < 3)")
    elif word_filter == 'starred':
        clauses.append('COALESCE(p.is_starred, 0) = 1')
    elif word_filter == 'unseen':
        clauses.append('COALESCE(p.seen_count, 0) = 0')
    elif word_filter == 'due':
        clauses.append('COALESCE(p.next_review_at, 0) > 0 AND p.next_review_at <= ?')
        params.append(time.time())
    elif word_filter == 'mastered':
        clauses.append('COALESCE(p.mastery_level, 0) >= 3')

    where_sql = ' AND '.join(clauses)
    order_sql = (
        'COALESCE(p.wrong_count, 0) DESC, COALESCE(p.last_reviewed_at, 0) DESC, w.id'
        if word_filter == 'wrong'
        else 'w.group_order, w.id'
    )
    total = conn.execute(
        f"""
        SELECT COUNT(*)
        FROM vocab_words w
        LEFT JOIN vocab_user_progress p ON p.word_id = w.id AND p.user_id = ?
        WHERE {where_sql}
        """,
        params,
    ).fetchone()[0]

    rows = conn.execute(
        f"""
        SELECT
            w.id, w.word, w.pos, w.pos_zh, w.meaning_zh, w.example_en, w.example_zh,
            w.topic_group, w.group_order, w.level,
            COALESCE(p.mastery_level, 0) AS mastery_level,
            COALESCE(p.seen_count, 0) AS seen_count,
            COALESCE(p.correct_count, 0) AS correct_count,
            COALESCE(p.wrong_count, 0) AS wrong_count,
            COALESCE(p.streak, 0) AS streak,
            COALESCE(p.is_starred, 0) AS is_starred,
            COALESCE(p.last_result, '') AS last_result,
            COALESCE(p.next_review_at, 0) AS next_review_at,
            COALESCE(p.last_reviewed_at, 0) AS last_reviewed_at
        FROM vocab_words w
        LEFT JOIN vocab_user_progress p ON p.word_id = w.id AND p.user_id = ?
        WHERE {where_sql}
        ORDER BY {order_sql}
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    items = []
    for r in rows:
        d = dict(r)
        d['is_starred'] = bool(d['is_starred'])
        items.append(d)

    return {
        'items': items,
        'total': total,
        'next_offset': offset + len(items) if offset + len(items) < total else None,
    }


class VocabReviewBody(BaseModel):
    word_id: int = Field(ge=1)
    result: Literal['correct', 'wrong', 'unsure']
    question_mode: Literal['flashcard', 'en_to_zh', 'zh_to_en', 'listening', 'spelling'] = 'flashcard'
    user_answer: str = Field(default='', max_length=200)
    elapsed_ms: int = Field(default=0, ge=0, le=300000)


class VocabStarBody(BaseModel):
    starred: bool | None = None


class VocabSessionCreateBody(BaseModel):
    title: str = Field(default='', max_length=120)
    topic_group: str = Field(default='', max_length=100)
    theme: str = Field(default='', max_length=100)
    word_ids: list[int] = Field(default_factory=list, max_length=50)
    wrong_only: bool = False
    wrong_first: bool = False
    question_mode: Literal['en_to_zh', 'zh_to_en', 'listening', 'mixed'] = 'en_to_zh'
    count: int = Field(default=10, ge=1, le=50)


class VocabSessionSubmitBody(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict, max_length=100)
    elapsed_ms: int = Field(default=0, ge=0, le=3600000)


def install(app, db, user):
    with db() as c:
        ensure_vocab_schema(c)

    @app.get('/study/api/vocab/overview')
    def vocab_overview(uid=Depends(user)):
        with db() as c:
            return get_vocab_overview_data(c, uid)

    @app.get('/study/api/vocab/words')
    def vocab_words(
        topic_group: str = Query(default='', max_length=100),
        theme: str = Query(default='', max_length=100),
        q: str = Query(default='', max_length=100),
        filter: Literal['all', 'wrong', 'starred', 'unseen', 'due', 'mastered'] = 'all',
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=200),
        uid=Depends(user),
    ):
        with db() as c:
            return query_vocab_words_for_user(
                c, uid,
                topic_group=topic_group,
                theme=theme,
                q=q,
                word_filter=filter,
                offset=offset,
                limit=limit,
            )

    @app.post('/study/api/vocab/review')
    def vocab_review(body: VocabReviewBody, uid=Depends(user)):
        now = time.time()
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            word_row = c.execute(
                'SELECT id, word, meaning_zh FROM vocab_words WHERE id=?',
                (body.word_id,),
            ).fetchone()
            if not word_row:
                raise HTTPException(404, '找不到單字')
            progress = _apply_progress_update(c, uid, body.word_id, body.result, now)
            c.execute(
                """
                INSERT INTO vocab_quiz_attempts(
                    id, user_id, session_id, word_id, question_mode, user_answer,
                    correct_answer, is_correct, uncertain, elapsed_ms, created_at
                ) VALUES(?, ?, '', ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    uid,
                    body.word_id,
                    body.question_mode,
                    body.user_answer.strip(),
                    word_row['meaning_zh'],
                    1 if body.result == 'correct' else 0,
                    1 if body.result == 'unsure' else 0,
                    body.elapsed_ms,
                    now,
                ),
            )
            return progress

    @app.patch('/study/api/vocab/words/{word_id}/star')
    def vocab_toggle_star(word_id: int, body: VocabStarBody, uid=Depends(user)):
        now = time.time()
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute('SELECT 1 FROM vocab_words WHERE id=?', (word_id,)).fetchone():
                raise HTTPException(404, '找不到單字')
            existing = c.execute(
                'SELECT is_starred FROM vocab_user_progress WHERE user_id=? AND word_id=?',
                (uid, word_id),
            ).fetchone()
            new_val = int(body.starred) if body.starred is not None else (0 if (existing and existing['is_starred']) else 1)
            c.execute(
                """
                INSERT INTO vocab_user_progress(user_id, word_id, is_starred, updated_at)
                VALUES(?, ?, ?, ?)
                ON CONFLICT(user_id, word_id) DO UPDATE SET
                    is_starred=excluded.is_starred,
                    updated_at=excluded.updated_at
                """,
                (uid, word_id, new_val, now),
            )
            return {'word_id': word_id, 'is_starred': bool(new_val)}

    @app.get('/study/api/vocab/sessions')
    def vocab_sessions_list(
        assigned_only: bool = False,
        limit: int = Query(default=30, ge=1, le=100),
        uid=Depends(user),
    ):
        with db() as c:
            if assigned_only:
                rows = c.execute(
                    "SELECT * FROM vocab_sessions WHERE user_id=? AND source IN ('ai','admin') "
                    "ORDER BY completed ASC, scheduled_date DESC, created_at DESC LIMIT ?",
                    (uid, limit),
                ).fetchall()
            else:
                rows = c.execute(
                    'SELECT * FROM vocab_sessions WHERE user_id=? '
                    'ORDER BY completed ASC, created_at DESC LIMIT ?',
                    (uid, limit),
                ).fetchall()
            out = []
            for r in rows:
                s = format_vocab_session(r, reveal_answers=bool(r['completed']))
                s.pop('questions', None)
                out.append(s)
            return out

    @app.post('/study/api/vocab/sessions')
    def vocab_session_create(body: VocabSessionCreateBody, uid=Depends(user)):
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            try:
                sess, _ = create_vocab_session_for_user(
                    c,
                    user_id=uid,
                    source='user',
                    title=body.title,
                    topic_group=body.topic_group,
                    theme=body.theme,
                    word_ids=body.word_ids,
                    wrong_only=body.wrong_only,
                    wrong_first=body.wrong_first,
                    question_mode=body.question_mode,
                    count=body.count,
                )
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
            return sess

    @app.get('/study/api/vocab/sessions/{sid}')
    def vocab_session_get(sid: str, uid=Depends(user)):
        with db() as c:
            row = c.execute(
                'SELECT * FROM vocab_sessions WHERE id=? AND user_id=?',
                (sid, uid),
            ).fetchone()
            if not row:
                raise HTTPException(404, '找不到單字測驗')
            return format_vocab_session(row, reveal_answers=bool(row['completed']))

    @app.post('/study/api/vocab/sessions/{sid}/submit')
    def vocab_session_submit(sid: str, body: VocabSessionSubmitBody, uid=Depends(user)):
        now = time.time()
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            row = c.execute(
                'SELECT * FROM vocab_sessions WHERE id=? AND user_id=?',
                (sid, uid),
            ).fetchone()
            if not row:
                raise HTTPException(404, '找不到單字測驗')
            if row['completed']:
                return format_vocab_session(row, reveal_answers=True)

            questions = json.loads(row['questions'] or '[]')
            normalized_answers: dict[str, str] = {}
            answered = 0
            correct = 0
            per_q_ms = (body.elapsed_ms // len(questions)) if questions else 0

            for q in questions:
                wkey = str(q['word_id'])
                ikey = str(q['index'])
                raw_ans = str(body.answers.get(wkey, body.answers.get(ikey, '')) or '').strip().upper()
                if raw_ans:
                    answered += 1
                    normalized_answers[wkey] = raw_ans
                is_ok = (raw_ans == q['correct_label'])
                if is_ok:
                    correct += 1
                result: Literal['correct', 'wrong'] = 'correct' if is_ok else 'wrong'
                _apply_progress_update(c, uid, int(q['word_id']), result, now)
                c.execute(
                    """
                    INSERT INTO vocab_quiz_attempts(
                        id, user_id, session_id, word_id, question_mode, user_answer,
                        correct_answer, is_correct, uncertain, elapsed_ms, created_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        uid,
                        sid,
                        int(q['word_id']),
                        q['question_mode'],
                        raw_ans,
                        q['correct_label'],
                        1 if is_ok else 0,
                        per_q_ms,
                        now,
                    ),
                )

            c.execute(
                """
                UPDATE vocab_sessions
                SET answers=?, answered_count=?, correct_count=?, completed=1, submitted_at=?
                WHERE id=? AND user_id=?
                """,
                (
                    json.dumps(normalized_answers, ensure_ascii=False),
                    answered,
                    correct,
                    now,
                    sid,
                    uid,
                ),
            )
            updated_row = c.execute('SELECT * FROM vocab_sessions WHERE id=?', (sid,)).fetchone()
            return format_vocab_session(updated_row, reveal_answers=True)
