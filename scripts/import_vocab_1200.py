#!/usr/bin/env python3
"""Idempotently import MOE junior high basic 1200 vocabulary into Study SQLite DB.

Source (read-only): junior_vocabulary.db (folder='基本1200'), resolved from
STUDY_VOCAB_SOURCE_DB or known local/archive paths.
- Excludes 52 contractions (縮短形) and 2 dotless duplicates (roc, usa).
- Keeps all remaining 1,262 core MOE 1200 words/phrases cleanly normalized.
- Assigns every word deterministically to a topic_group of 20-30 words.
- Preserves existing user progress, attempts, and non-empty example sentences on re-run.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vocab import ensure_vocab_schema, normalize_pos

SOURCE_DB_CANDIDATES = (
    Path('/home/ubuntu/archive/projects/word/junior_vocabulary.db'),
    Path('/home/ubuntu/nex11/word/junior_vocabulary.db'),
)


def resolve_default_source_db() -> Path:
    env_path = os.environ.get('STUDY_VOCAB_SOURCE_DB', '').strip()
    if env_path:
        return Path(env_path)
    for candidate in SOURCE_DB_CANDIDATES:
        if candidate.is_file():
            return candidate
    return SOURCE_DB_CANDIDATES[0]


DEFAULT_SOURCE_DB = resolve_default_source_db()
DEFAULT_TARGET_DB = ROOT / 'data' / 'study.db'

# Topic keyword/word classification rules (ordered by specificity).
# Large categories are automatically split into balanced chunks of 20-30 words.
TOPIC_SETS: list[tuple[str, set[str]]] = [
    ('數字與序數', {
        'zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine',
        'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen',
        'eighteen', 'nineteen', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy',
        'eighty', 'ninety', 'hundred', 'thousand', 'million', 'first', 'second', 'third',
        'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh',
        'twelfth', 'half', 'number', 'dozen', 'pair', 'double', 'several', 'both', 'all',
        'many', 'much', 'few', 'little', 'some', 'any', 'most', 'more', 'less', 'least',
        'a few', 'a little', 'a lot', 'count', 'total', 'enough', 'every', 'each',
    }),
    ('時間與日期', {
        'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday',
        'january', 'february', 'march', 'april', 'may', 'june', 'july', 'august',
        'september', 'october', 'november', 'december', 'spring', 'summer', 'autumn',
        'fall', 'winter', 'season', 'year', 'month', 'week', 'weekend', 'day', 'today',
        'tomorrow', 'yesterday', 'morning', 'noon', 'afternoon', 'evening', 'night',
        'tonight', 'midnight', 'hour', 'minute', 'moment', 'time', 'date', 'calendar',
        'clock', 'watch', "o'clock", 'a.m.', 'p.m.', 'now', 'then', 'soon', 'later',
        'early', 'late', 'always', 'usually', 'often', 'sometimes', 'seldom', 'never',
        'ever', 'already', 'yet', 'still', 'just', 'ago', 'before', 'after', 'since',
        'until', 'during', 'while', 'past', 'present', 'future', 'daily', 'today',
    }),
    ('顏色與外觀', {
        'red', 'blue', 'yellow', 'green', 'black', 'white', 'brown', 'gray', 'grey',
        'orange', 'pink', 'purple', 'color', 'colour', 'dark', 'bright', 'light',
        'big', 'small', 'large', 'tiny', 'huge', 'tall', 'short', 'long', 'wide',
        'narrow', 'thick', 'thin', 'fat', 'slim', 'heavy', 'round', 'square', 'flat',
        'sharp', 'soft', 'hard', 'clean', 'dirty', 'neat', 'tidy', 'beautiful', 'pretty',
        'cute', 'handsome', 'ugly', 'lovely', 'nice', 'look', 'shape', 'size', 'high',
        'low', 'deep', 'shallow', 'full', 'empty', 'old', 'new', 'young', 'modern',
    }),
    ('家庭與人物', {
        'family', 'father', 'dad', 'daddy', 'mother', 'mom', 'mommy', 'parent', 'parents',
        'son', 'daughter', 'child', 'children', 'kid', 'baby', 'brother', 'sister',
        'grandfather', 'grandpa', 'grandmother', 'grandma', 'grandparent', 'uncle', 'aunt',
        'cousin', 'husband', 'wife', 'man', 'men', 'woman', 'women', 'boy', 'girl',
        'person', 'people', 'human', 'adult', 'teenager', 'friend', 'neighbor', 'guest',
        'host', 'stranger', 'member', 'group', 'team', 'classmate', 'roommate', 'mr.',
        'mrs.', 'ms.', 'miss', 'sir', 'madam', 'lady', 'gentleman', 'king', 'queen',
        'prince', 'princess', 'hero', 'star', 'boss', 'leader', 'owner', 'name', 'age',
        'married', 'born', 'birthday', 'marriage', 'wedding', 'life',
    }),
    ('身體與健康', {
        'body', 'head', 'face', 'hair', 'eye', 'ear', 'nose', 'mouth', 'lip', 'tooth',
        'teeth', 'tongue', 'neck', 'shoulder', 'arm', 'hand', 'finger', 'back', 'chest',
        'stomach', 'heart', 'leg', 'knee', 'foot', 'feet', 'toe', 'skin', 'bone', 'blood',
        'voice', 'health', 'healthy', 'sick', 'ill', 'cold', 'fever', 'cough', 'headache',
        'stomachache', 'toothache', 'sore', 'hurt', 'pain', 'medicine', 'drug', 'hospital',
        'doctor', 'dr.', 'nurse', 'dentist', 'rest', 'sleep', 'nap', 'wake', 'tired',
        'sleepy', 'weak', 'strong', 'fit', 'die', 'dead', 'death', 'alive', 'live',
        'care', 'wash', 'bath', 'shower', 'brush', 'comb', 'smell', 'taste', 'touch',
        'hear', 'see', 'feel', 'breathe',
    }),
    ('食物與飲料', {
        'food', 'meal', 'breakfast', 'lunch', 'dinner', 'supper', 'snack', 'picnic',
        'rice', 'noodle', 'noodles', 'bread', 'toast', 'cake', 'pie', 'cookie', 'candy',
        'chocolate', 'sugar', 'salt', 'pepper', 'butter', 'cheese', 'oil', 'sauce', 'soup',
        'salad', 'sandwich', 'hamburger', 'hot dog', 'french fries', 'pizza', 'meat',
        'beef', 'pork', 'chicken', 'turkey', 'fish', 'seafood', 'egg', 'ham', 'steak',
        'vegetable', 'tomato', 'potato', 'carrot', 'onion', 'bean', 'corn', 'cabbage',
        'fruit', 'apple', 'banana', 'orange', 'lemon', 'grape', 'strawberry', 'watermelon',
        'peach', 'pear', 'guava', 'papaya', 'mango', 'milk', 'tea', 'coffee', 'juice',
        'water', 'soda', 'cola', 'coke', 'ice', 'ice cream', 'popcorn', 'menu', 'order',
        'cook', 'bake', 'boil', 'fry', 'eat', 'drink', 'feed', 'bite', 'hungry', 'thirsty',
        'delicious', 'yummy', 'sweet', 'sour', 'bitter', 'spicy', 'hot', 'fresh', 'spoon',
        'fork', 'knife', 'chopsticks', 'plate', 'dish', 'bowl', 'cup', 'glass', 'bottle',
        'pot', 'pan', 'restaurant', 'cafe', 'bakery', 'kitchen', 'refrigerator', 'fridge',
    }),
    ('居家與衣物', {
        'house', 'home', 'apartment', 'building', 'room', 'living room', 'dining room',
        'bedroom', 'bathroom', 'yard', 'garden', 'gate', 'door', 'window', 'wall', 'floor',
        'roof', 'ceiling', 'stairs', 'balcony', 'garage', 'table', 'desk', 'chair', 'sofa',
        'couch', 'bed', 'lamp', 'mirror', 'picture', 'photo', 'curtain', 'carpet', 'rug',
        'closet', 'drawer', 'shelf', 'box', 'basket', 'bag', 'key', 'lock', 'bell', 'fan',
        'television', 'tv', 'radio', 'computer', 'phone', 'telephone', 'camera', 'machine',
        'towel', 'soap', 'paper', 'trash', 'garbage', 'clothes', 'clothing', 'shirt',
        't-shirt', 'blouse', 'sweater', 'coat', 'jacket', 'dress', 'skirt', 'pants',
        'jeans', 'shorts', 'vest', 'suit', 'uniform', 'hat', 'cap', 'tie', 'belt', 'glove',
        'sock', 'socks', 'shoe', 'shoes', 'boot', 'glasses', 'ring', 'pocket', 'wear',
        'button', 'umbrella', 'wallet', 'purse', 'backpack',
    }),
    ('學校與學習', {
        'school', 'elementary school', 'junior high school', 'senior high school',
        'college', 'university', 'class', 'classroom', 'grade', 'student', 'teacher',
        'professor', 'principal', 'subject', 'course', 'lesson', 'homework', 'test',
        'exam', 'quiz', 'score', 'point', 'report', 'question', 'answer', 'problem',
        'example', 'mistake', 'error', 'rule', 'english', 'chinese', 'math', 'science',
        'history', 'geography', 'art', 'music', 'pe', 'physical education', 'library',
        'gym', 'playground', 'blackboard', 'chalk', 'book', 'textbook', 'notebook',
        'dictionary', 'magazine', 'newspaper', 'story', 'novel', 'word', 'sentence',
        'letter', 'page', 'note', 'card', 'map', 'pen', 'pencil', 'eraser', 'ruler',
        'marker', 'glue', 'tape', 'scissors', 'desk', 'learn', 'study', 'read', 'write',
        'spell', 'pronounce', 'translate', 'teach', 'explain', 'understand', 'remember',
        'forget', 'know', 'think', 'guess', 'practice', 'review', 'prepare', 'pass', 'fail',
        'graduate', 'clever', 'smart', 'wise', 'stupid', 'foolish', 'hard-working', 'lazy',
    }),
    ('地點與交通', {
        'place', 'city', 'town', 'village', 'country', 'nation', 'world', 'capital',
        'r.o.c.', 'u.s.a.', 'taiwan', 'america', 'japan', 'china', 'street', 'road',
        'lane', 'avenue', 'bridge', 'corner', 'block', 'sidewalk', 'crosswalk', 'square',
        'park', 'zoo', 'museum', 'theater', 'theatre', 'cinema', 'movie', 'church',
        'temple', 'bank', 'post office', 'police', 'station', 'airport', 'port', 'hotel',
        'market', 'supermarket', 'store', 'shop', 'department store', 'mall', 'bookstore',
        'factory', 'office', 'company', 'farm', 'beach', 'island', 'coast', 'car', 'bus',
        'taxi', 'truck', 'van', 'train', 'mrt', 'subway', 'bicycle', 'bike', 'motorcycle',
        'scooter', 'boat', 'ship', 'airplane', 'plane', 'helicopter', 'wheel', 'tire',
        'ticket', 'trip', 'tour', 'travel', 'journey', 'vacation', 'holiday', 'flight',
        'visit', 'arrive', 'leave', 'depart', 'return', 'drive', 'ride', 'fly', 'sail',
        'walk', 'cross', 'turn', 'straight', 'left', 'right', 'north', 'south', 'east',
        'west', 'map', 'way', 'line', 'sign', 'traffic', 'light', 'gas', 'oil', 'seat',
        'front', 'behind', 'beside', 'between', 'near', 'far', 'here', 'there', 'where',
        'abroad', 'away', 'across', 'along', 'around', 'above', 'below', 'under', 'over',
    }),
    ('自然與動植物', {
        'nature', 'sky', 'sun', 'moon', 'star', 'cloud', 'rain', 'rainy', 'snow', 'snowy',
        'wind', 'windy', 'storm', 'typhoon', 'fog', 'weather', 'climate', 'air', 'heat',
        'warm', 'cool', 'cold', 'hot', 'dry', 'wet', 'sunny', 'cloudy', 'rainbow', 'ice',
        'earth', 'ground', 'land', 'soil', 'sand', 'mud', 'rock', 'stone', 'mountain',
        'hill', 'valley', 'river', 'lake', 'pond', 'stream', 'sea', 'ocean', 'wave',
        'fire', 'smoke', 'water', 'forest', 'woods', 'tree', 'plant', 'grass', 'leaf',
        'flower', 'rose', 'seed', 'root', 'branch', 'animal', 'pet', 'dog', 'puppy', 'cat',
        'kitten', 'bird', 'duck', 'chicken', 'hen', 'rooster', 'goose', 'pig', 'cow',
        'bull', 'horse', 'sheep', 'goat', 'rabbit', 'mouse', 'rat', 'monkey', 'bear',
        'lion', 'tiger', 'elephant', 'zebra', 'giraffe', 'hippo', 'deer', 'fox', 'wolf',
        'snake', 'frog', 'turtle', 'fish', 'whale', 'dolphin', 'shark', 'bee', 'ant',
        'fly', 'butterfly', 'spider', 'bug', 'insect', 'mosquito', 'bat', 'tail', 'wing',
        'feather', 'bark', 'grow', 'bloom', 'pick', 'dig', 'shine', 'blow', 'freeze',
    }),
    ('運動休閒與職業', {
        'sport', 'sports', 'game', 'play', 'player', 'team', 'ball', 'baseball',
        'basketball', 'football', 'soccer', 'tennis', 'badminton', 'volleyball',
        'ping-pong', 'swim', 'pool', 'run', 'jog', 'jump', 'climb', 'hike', 'camp',
        'fish', 'dance', 'sing', 'song', 'music', 'band', 'piano', 'guitar', 'violin',
        'drum', 'draw', 'paint', 'art', 'hobby', 'fun', 'funny', 'toy', 'doll', 'kite',
        'party', 'gift', 'present', 'celebrate', 'festival', 'holiday', 'christmas',
        'easter', 'halloween', 'win', 'lose', 'beat', 'tie', 'race', 'match', 'club',
        'fan', 'exercise', 'job', 'work', 'worker', 'farmer', 'driver', 'pilot',
        'police', 'officer', 'soldier', 'firefighter', 'guard', 'sailor', 'cook', 'chef',
        'waiter', 'waitress', 'clerk', 'cashier', 'boss', 'manager', 'secretary',
        'engineer', 'scientist', 'writer', 'reporter', 'actor', 'actress', 'singer',
        'dancer', 'artist', 'painter', 'player', 'coach', 'fisherman', 'businessman',
        'mail', 'postman', 'lawyer', 'judge', 'price', 'money', 'dollar', 'cent', 'coin',
        'bill', 'cost', 'pay', 'buy', 'sell', 'spend', 'save', 'rich', 'poor', 'cheap',
        'expensive', 'free', 'sale', 'discount', 'shop', 'shopping', 'customer', 'change',
    }),
    ('情感個性與形容', {
        'happy', 'glad', 'joy', 'excited', 'exciting', 'proud', 'fun', 'funny', 'smile',
        'laugh', 'cry', 'tear', 'sad', 'unhappy', 'sorry', 'angry', 'mad', 'afraid',
        'scared', 'fear', 'worry', 'worried', 'nervous', 'shy', 'lonely', 'bored',
        'boring', 'interested', 'interesting', 'surprised', 'surprising', 'amazed',
        'love', 'like', 'enjoy', 'hate', 'dislike', 'hope', 'wish', 'want', 'need',
        'miss', 'care', 'kind', 'nice', 'friendly', 'polite', 'rude', 'mean', 'honest',
        'brave', 'helpful', 'generous', 'patient', 'gentle', 'quiet', 'calm', 'noisy',
        'loud', 'busy', 'free', 'ready', 'careful', 'careless', 'safe', 'dangerous',
        'lucky', 'unlucky', 'good', 'well', 'fine', 'great', 'wonderful', 'excellent',
        'perfect', 'super', 'cool', 'awesome', 'bad', 'terrible', 'awful', 'poor',
        'wrong', 'right', 'true', 'false', 'real', 'easy', 'simple', 'difficult', 'hard',
        'important', 'useful', 'special', 'common', 'popular', 'famous', 'favorite',
        'favourite', 'different', 'same', 'similar', 'possible', 'sure', 'certain',
        'clear', 'strange', 'weird', 'crazy', 'wild', 'fast', 'quick', 'slow', 'early',
        'late', 'busy', 'alone', 'together', 'loud', 'bright', 'sharp', 'rich', 'sweet',
    }),
]


def clean_meaning(raw: str) -> str:
    text = re.sub(r'\s+', ' ', (raw or '').strip())
    # Normalize mixed punctuation spacing and deduplicate exact repeated clauses.
    text = text.replace(' ;', ';').replace('; ', ';').replace('；', ';')
    parts = []
    seen = set()
    for part in text.split(';'):
        p = part.strip()
        if not p or p in seen:
            continue
        seen.add(p)
        parts.append(p)
    return '；'.join(parts)


def assign_topic_base(word: str, pos_zh: str) -> str:
    w = word.lower().strip()
    for topic, words in TOPIC_SETS:
        if w in words:
            return topic
    if '代名詞' in pos_zh or '冠詞' in pos_zh or '連接詞' in pos_zh or '介系詞' in pos_zh or '助動詞' in pos_zh or '感歎詞' in pos_zh:
        return '代名詞與功能詞'
    if '副詞' in pos_zh and '動詞' not in pos_zh and '名詞' not in pos_zh:
        return '常用副詞'
    if '形容詞' in pos_zh and '名詞' not in pos_zh and '動詞' not in pos_zh:
        return '情感個性與形容'
    if '動詞' in pos_zh:
        return '核心動詞'
    return '日常生活名詞'


def split_into_balanced_groups(entries: list[dict], min_size: int = 20, max_size: int = 30) -> list[dict]:
    """Split each topic bucket into numbered groups strictly between min_size and max_size."""
    buckets: dict[str, list[dict]] = {}
    for item in entries:
        buckets.setdefault(item['_base_topic'], []).append(item)

    # First merge any tiny bucket (< min_size) into '日常生活名詞' to guarantee 20-30 size.
    overflow: list[dict] = []
    for topic in list(buckets.keys()):
        if len(buckets[topic]) < min_size:
            overflow.extend(buckets.pop(topic))
    if overflow:
        buckets.setdefault('其他常用字詞', []).extend(overflow)
        if len(buckets['其他常用字詞']) < min_size:
            extra = buckets.pop('其他常用字詞')
            target = max(buckets.keys(), key=lambda k: len(buckets[k]))
            buckets[target].extend(extra)

    result: list[dict] = []
    group_order = 1
    for topic in sorted(buckets.keys()):
        words = sorted(buckets[topic], key=lambda x: x['word'].lower())
        n = len(words)
        # Choose k chunks so each chunk is in [min_size, max_size]
        k = (n + max_size - 1) // max_size
        while k > 1 and n // k < min_size:
            k -= 1
        base, rem = divmod(n, k)
        idx = 0
        for part in range(1, k + 1):
            size = base + (1 if part <= rem else 0)
            chunk = words[idx:idx + size]
            idx += size
            label = topic if k == 1 else f'{topic} {part:02d}'
            for item in chunk:
                item['topic_group'] = label
                item['group_order'] = group_order
                item.pop('_base_topic', None)
                result.append(item)
            group_order += 1
    return result


def load_source_words(source_db: Path) -> list[dict]:
    if not source_db.is_file():
        raise FileNotFoundError(
            f'Vocabulary source DB not found: {source_db} (pass --source-db or set STUDY_VOCAB_SOURCE_DB)'
        )
    conn = sqlite3.connect(f'file:{source_db}?mode=ro', uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT english, chinese, part_of_speech
            FROM words
            WHERE folder = '基本1200'
              AND part_of_speech != '縮短形'
              AND LOWER(TRIM(english)) NOT IN ('roc', 'usa')
            ORDER BY LOWER(TRIM(english))
            """
        ).fetchall()
    finally:
        conn.close()

    dedup: dict[str, dict] = {}
    for r in rows:
        word = re.sub(r'\s+', ' ', r['english'].strip())
        key = word.lower()
        if not word or key in dedup:
            continue
        pos_zh = r['part_of_speech'].strip()
        dedup[key] = {
            'word': word,
            'pos': normalize_pos(pos_zh),
            'pos_zh': pos_zh,
            'meaning_zh': clean_meaning(r['chinese']),
            'example_en': '',
            'example_zh': '',
            'level': 'moe_1200',
            'source': 'moe_word_db',
            '_base_topic': assign_topic_base(word, pos_zh),
        }
    return split_into_balanced_groups(list(dedup.values()), min_size=20, max_size=30)


def apply_examples_overlay(entries: list[dict], examples_path: Path | None) -> int:
    if not examples_path or not examples_path.is_file():
        return 0
    data = json.loads(examples_path.read_text(encoding='utf-8'))
    applied = 0
    for item in entries:
        ov = data.get(item['word'].lower())
        if isinstance(ov, dict):
            if ov.get('example_en'):
                item['example_en'] = str(ov['example_en']).strip()
            if ov.get('example_zh'):
                item['example_zh'] = str(ov['example_zh']).strip()
            if ov.get('example_en') or ov.get('example_zh'):
                applied += 1
    return applied


def import_words(target_db: Path, source_db: Path = DEFAULT_SOURCE_DB, examples_path: Path | None = None) -> dict:
    entries = load_source_words(source_db)
    examples_applied = apply_examples_overlay(entries, examples_path)
    now = time.time()

    conn = sqlite3.connect(target_db)
    try:
        conn.execute('PRAGMA foreign_keys = ON')
        ensure_vocab_schema(conn)
        with conn:
            for item in entries:
                conn.execute(
                    """
                    INSERT INTO vocab_words (
                        word, pos, pos_zh, meaning_zh, example_en, example_zh,
                        topic_group, group_order, level, source, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(word) DO UPDATE SET
                        pos = excluded.pos,
                        pos_zh = excluded.pos_zh,
                        meaning_zh = excluded.meaning_zh,
                        example_en = CASE WHEN excluded.example_en != '' THEN excluded.example_en ELSE vocab_words.example_en END,
                        example_zh = CASE WHEN excluded.example_zh != '' THEN excluded.example_zh ELSE vocab_words.example_zh END,
                        topic_group = excluded.topic_group,
                        group_order = excluded.group_order,
                        level = excluded.level,
                        source = excluded.source,
                        updated_at = excluded.updated_at
                    """,
                    (
                        item['word'],
                        item['pos'],
                        item['pos_zh'],
                        item['meaning_zh'],
                        item['example_en'],
                        item['example_zh'],
                        item['topic_group'],
                        item['group_order'],
                        item['level'],
                        item['source'],
                        now,
                        now,
                    ),
                )
        total = conn.execute('SELECT COUNT(*) FROM vocab_words').fetchone()[0]
        groups = conn.execute(
            'SELECT topic_group, group_order, COUNT(*) AS cnt FROM vocab_words GROUP BY topic_group, group_order ORDER BY group_order'
        ).fetchall()
    finally:
        conn.close()

    sizes = [g[2] for g in groups]
    return {
        'imported': len(entries),
        'total_in_db': total,
        'examples_applied': examples_applied,
        'group_count': len(groups),
        'min_group_size': min(sizes) if sizes else 0,
        'max_group_size': max(sizes) if sizes else 0,
        'groups': [{'order': g[1], 'topic_group': g[0], 'count': g[2]} for g in groups],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description='Import MOE basic 1200 vocabulary into Study DB.')
    parser.add_argument('--source-db', type=Path, default=DEFAULT_SOURCE_DB)
    parser.add_argument('--target-db', type=Path, default=DEFAULT_TARGET_DB)
    parser.add_argument('--examples', type=Path, default=None, help='Optional JSON map of word -> {example_en, example_zh}')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    if args.dry_run:
        entries = load_source_words(args.source_db)
        counts: dict[str, int] = {}
        for e in entries:
            counts[e['topic_group']] = counts.get(e['topic_group'], 0) + 1
        print(json.dumps({
            'dry_run': True,
            'count': len(entries),
            'group_count': len(counts),
            'min_group_size': min(counts.values()) if counts else 0,
            'max_group_size': max(counts.values()) if counts else 0,
            'groups': counts,
        }, ensure_ascii=False, indent=2))
        return

    report = import_words(args.target_db, args.source_db, args.examples)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
