"""Keep model commentary tied to the source frame it actually reviewed."""

import re

from .documentary_text import has_body


SOURCE_REVIEW = 'documentary_source_review'


def render(text, world):
    if not has_body(text):
        raise ValueError('模型未返回可阅读的复盘正文，本次复盘未保存。可以稍后重试。')
    frame = world['history_replay']
    return text.strip(), {'kind': SOURCE_REVIEW, 'archive_context': {
        'dataset_hash':frame['dataset_hash'], 'cursor':frame['cursor'],
    }}


def context(session):
    audit = session.get('review_audit')
    world = session.get('war_state')
    if not isinstance(audit, dict) or audit.get('kind') != SOURCE_REVIEW or not isinstance(world, dict):
        return None
    origin, frame = audit.get('archive_context'), world.get('history_replay')
    if not isinstance(origin, dict) or origin.keys() != {'dataset_hash', 'cursor'} or not isinstance(frame, dict):
        return None
    digest, cursor, turn = origin['dataset_hash'], origin['cursor'], session.get('turn_count')
    if (not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest)
            or digest != frame.get('dataset_hash') or type(cursor) is not int or type(turn) is not int or not 0 <= cursor <= turn):
        return None
    return origin
