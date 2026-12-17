"""Keep deduplication receipts after documentary dialogue leaves its recent window."""

import hashlib
import re


FIELD = 'trimmed_documentary_question_receipts'
REVIEW_FIELD = 'documentary_review_receipts'
VISIBLE_MESSAGES = 40
_REQUEST_ID = re.compile(r'[a-f0-9]{32}')
_DIGEST = re.compile(r'[a-f0-9]{64}')


def identity(question, cursor):
    return {'question_sha256': hashlib.sha256(question.encode('utf-8')).hexdigest(), 'cursor': cursor}


def capture_trimmed(session, messages):
    """Record only questions leaving the dialogue, never the old prose itself."""
    new = {}
    previous = session.get(FIELD, {})
    for index, item in enumerate(messages[:-VISIBLE_MESSAGES]):
        token, text, cursor = item.get('question_request_id'), item.get('content'), item.get('question_cursor')
        if (item.get('role') == 'user' and isinstance(token, str) and _REQUEST_ID.fullmatch(token)
                and token not in previous and isinstance(text, str) and type(cursor) is int
                and 0 <= cursor <= session['turn_count']
                and messages[index + 1].get('role') == 'assistant'):
            new[token] = identity(text, cursor)
    return {**previous, **new} if new else None


def valid(receipts, turn):
    return isinstance(receipts, dict) and all(
        isinstance(token, str) and _REQUEST_ID.fullmatch(token) and isinstance(value, dict)
        and value.keys() == {'question_sha256', 'cursor'}
        and isinstance(value['question_sha256'], str) and _DIGEST.fullmatch(value['question_sha256'])
        and type(value['cursor']) is int and 0 <= value['cursor'] <= turn
        for token, value in receipts.items()
    )


def valid_reviews(receipts, turn):
    if not isinstance(receipts, dict) or receipts.keys() != {'current', 'requests'}:
        return False
    requests, current = receipts['requests'], receipts['current']
    return (isinstance(requests, dict)
            and all(isinstance(token, str) and _REQUEST_ID.fullmatch(token)
                    and type(cursor) is int and 0 <= cursor <= turn for token, cursor in requests.items())
            and (current is None or isinstance(current, str) and current in requests))


def visible_review(session):
    receipts = session.get(REVIEW_FIELD)
    current = receipts.get('current') if receipts else None
    return {} if current is None else {'request_id':current, 'request_cursor':receipts['requests'][current]}


def unmatched_question_contexts(session):
    """Find declared question origins that contradict the archive or question frame."""
    messages = session['chat_messages']
    frame = (session.get('war_state') or {}).get('history_replay') or {}
    digest, turn = frame.get('dataset_hash'), session['turn_count']
    for index, message in enumerate(messages):
        if 'archive_context' not in message:
            continue
        origin = message['archive_context']
        question = messages[index - 1] if index else {}
        if (message.get('role') != 'assistant' or question.get('role') != 'user'
                or not isinstance(origin, dict) or origin.keys() != {'dataset_hash','cursor'}
                or not isinstance(digest, str) or not _DIGEST.fullmatch(digest) or origin['dataset_hash'] != digest
                or type(origin['cursor']) is not int or not 0 <= origin['cursor'] <= turn
                or ('question_cursor' in question and (type(question['question_cursor']) is not int
                        or question['question_cursor'] != origin['cursor']))):
            yield index


def visible_dialogue(session):
    messages = session['chat_messages']
    unmatched = set(unmatched_question_contexts(session))
    if not unmatched:
        return messages
    # Checkpoints accepted by an older version keep their transcript. Only
    # contradictory source links are withheld, without rewriting the archive.
    return [{key:value for key,value in message.items() if key != 'archive_context'}
            if index in unmatched else message for index,message in enumerate(messages)]
