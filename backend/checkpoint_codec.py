"""Lossless, self-contained checkpoint factoring; never a battle-state format.

Only exactly repeated large definitions/source values are factored. Each
restored occurrence is a detached ordinary JSON value, not a shared mutable
definition. Public expanded exports and world hashes remain unchanged.
"""
import base64
import copy
import hashlib
from io import BytesIO
import json
import re
import zlib
from collections import Counter

from gentactix.observation_codec import SOURCE_FIELDS

V1='gentactix-session-v1'
V2='gentactix-session-v2'
ARCHIVE_V3 = 'gentactix-session-v3'
FIELDS=SOURCE_FIELDS|{'definition','historical_definition','historical_initial','source_replay_snapshot'}
MIN_BYTES=2048
MAX_BYTES=1024*1024*1024
ARCHIVE_COMPRESSION_MIN_BYTES = 1024 * 1024
_ARCHIVE_SOURCE_BLOCK_MIN_BYTES = 32 * 1024
_JSON_SCALAR_TYPES = (type(None), str, int, float, bool)
_EXPANDED_SOURCE_SLOT = re.compile(rb'"(__gentactix_expanded_source_[0-9]+_[0-9]+__)"')


def _wire(value):
    try:return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
    except (ValueError,TypeError,RecursionError) as exc:raise ValueError('存档须为有限、可序列化的JSON树') from exc


def _sha(wire):return hashlib.sha256(wire).hexdigest()


def _plain(value):
    if type(value) in _JSON_SCALAR_TYPES:
        return True
    if isinstance(value, dict):
        for key, child in value.items():
            if type(key) is not str or not _plain(child):
                return False
        return True
    if isinstance(value, (list, tuple)):
        for child in value:
            if not _plain(child):
                return False
        return True
    return False


def _reading_wire_parts(session, *, check_plain=False):
    """Capture canonical JSON and the verified substitutions for shared data."""
    def unshared():
        return _wire(session), (), None

    snapshot = session.get('source_replay_snapshot')
    trajectory = session.get('trajectory')
    if (type(snapshot) is not dict or type(trajectory) is not list or not trajectory
            or any(type(row) is not dict for row in trajectory)):
        return unshared()
    candidates = {}
    for key in ('pack', 'initial'):
        value = snapshot.get(key)
        if isinstance(value, dict):
            wire = _wire(value)
            if len(wire) >= _ARCHIVE_SOURCE_BLOCK_MIN_BYTES:
                candidates[key] = (value, wire, f'__gentactix_frozen_source_{key}__')
    if not candidates:
        return unshared()

    counts = dict.fromkeys(candidates, 0)

    def project(parent, field, key):
        source = candidates.get(key)
        if source is None or parent.get(field) is not source[0]:
            return parent
        counts[key] += 1
        return {**parent, field: source[2]}

    def project_world(world):
        if type(world) is not dict:
            return world
        projected = project(world, 'historical_initial', 'initial')
        record = world.get('history_replay')
        if type(record) is dict:
            replay = project(record, 'source_snapshot', 'pack')
            if replay is not record:
                return {**projected, 'history_replay': replay}
        return projected

    shell = {**session,
             'source_replay_snapshot': project(project(snapshot, 'pack', 'pack'), 'initial', 'initial'),
             'trajectory': [{**row, **{key:project_world(row[key]) for key in ('before','after') if key in row}}
                            for row in trajectory]}
    for key in ('war_state','last_war_state'):
        if key in shell:
            shell[key] = project_world(shell[key])
    if not any(count > 1 for count in counts.values()):
        return unshared()
    wire = _wire(shell)
    replacements = [(_wire(marker), block, counts[key]) for key, (_, block, marker) in candidates.items()]
    # Do not replace coincidental text within any other field or restored block.
    if any(wire.count(marker) != count or any(marker in block for _, block, _ in replacements)
           for marker, _, count in replacements):
        return unshared()
    plain = _plain(shell) and all(_plain(value) for value, _, _ in candidates.values()) if check_plain else None
    return wire, [(marker, block) for marker, block, _ in replacements], plain


def capture_reading_wire(session):
    """Emit the normal JSON while encoding exact shared reader blocks once."""
    wire, replacements, plain = _reading_wire_parts(session, check_plain=True)
    for marker, block in replacements:
        wire = wire.replace(marker, block)
    return wire, plain


def capture_reading_signature(session):
    """Hash the same finite JSON without expanding its repeated blocks in memory."""
    wire, replacements, _ = _reading_wire_parts(session)
    if not replacements:
        return _sha(wire)
    parts = dict(replacements)
    markers = b'|'.join(re.escape(marker) for marker in parts)
    digest, cursor, view = hashlib.sha256(), 0, memoryview(wire)
    for match in re.finditer(markers, wire):
        digest.update(view[cursor:match.start()])
        digest.update(parts[match.group()])
        cursor = match.end()
    digest.update(view[cursor:])
    return digest.hexdigest()


def _encode(session, original, *, normalized=False, borrow_tree=False, plain_validated=False):
    if not isinstance(session,dict):raise ValueError('存档会话须为对象')
    original=_wire(session) if original is None else original
    if not isinstance(original,bytes):raise ValueError('存档序列化结果须为字节')
    share_tree = normalized or borrow_tree
    legacy=lambda:(dict(format=V1,session=session if share_tree else copy.deepcopy(session)), None)
    # Preserve the old serializer's behavior for non-string mapping keys.
    if not (normalized or plain_validated) and not _plain(session):return legacy()
    candidates={};values={};wires={};counts=Counter()
    # Only the runtime download writer borrows immutable reader frames.
    # Compile each exact shared source once within this call, without caching
    # mutable state, detached copies or pointers across different downloads.
    snapshot = session.get('source_replay_snapshot') if borrow_tree else None
    frozen = {id(snapshot[key]) for key in ('pack','initial')
              if isinstance(snapshot.get(key), dict)} if isinstance(snapshot, dict) else set()
    compiled = {}

    def collect(value,path=()):
        if isinstance(value,dict):
            for key,row in value.items():
                if key in FIELDS and isinstance(row,(dict,list,str)):
                    object_id = id(row)
                    identity = compiled.get(object_id)
                    if identity is None:
                        raw=_wire(row)
                        if len(raw)>=MIN_BYTES:
                            identity=_sha(raw)
                            if identity in wires and wires[identity]!=raw:
                                raise ValueError('冻结定义指纹冲突')
                            values.setdefault(identity,row);wires.setdefault(identity,raw)
                            if object_id in frozen:
                                compiled[object_id]=identity
                    if identity is not None:
                        candidates[path+(key,)]=identity;counts[identity]+=1
                        continue
                if isinstance(row,(dict,list,tuple)):
                    collect(row,path+(key,))
        elif isinstance(value,(list,tuple)):
            for index,row in enumerate(value):
                if isinstance(row,(dict,list,tuple)):
                    collect(row,path+(index,))
    collect(session)
    selected={identity for identity,count in counts.items() if count>1}
    if not selected:return legacy()
    replacements = {path: identity for path, identity in candidates.items() if identity in selected}
    # Byte writers can serialize stable references instead of cloning their
    # whole input. The public object encoder still returns a detached tree.
    parents = {path[:depth] for path in replacements for depth in range(len(path))} if share_tree else set()
    def body(value,path=()):
        if path in replacements:return None
        if share_tree and path not in parents:return value
        if path in candidates:return copy.deepcopy(value)
        if isinstance(value,dict):return {k:body(v,path+(k,)) for k,v in value.items()}
        if isinstance(value,(list,tuple)):return [body(v,path+(i,)) for i,v in enumerate(value)]
        return copy.deepcopy(value)
    packed=dict(format=V2,session=body(session),
                definitions={key:values[key] if share_tree else copy.deepcopy(values[key]) for key in sorted(selected)},
                definition_refs=[dict(path=list(path),digest=identity) for path,identity in replacements.items()],
                session_digest=_sha(original),expanded_bytes=len(original))
    encoded = _wire(packed)
    return (packed, encoded) if len(encoded)+1024<len(original) else legacy()


def encode(session, *, _original=None):
    document, _ = _encode(session, _original)
    return document


def encode_checkpoint_bytes(session, *, _original, _normalized):
    """Reuse the packed wire for writes from an owned checkpoint snapshot."""
    document, encoded = _encode(session, _original, normalized=_normalized)
    return encoded if encoded is not None else _wire(document)


def encode_archive_download(session):
    """Serialize captured, immutable reader frames directly into portable bytes."""
    if session.get('history_source_only') is not True:
        raise ValueError('仅固定史料下载可复用只读帧')
    original, plain = capture_reading_wire(session)
    document, encoded = _encode(session, original, borrow_tree=True, plain_validated=plain is True)
    return encoded if encoded is not None else _wire(document)


def encode_expanded_archive_download(document, original_snapshot):
    """Produce the original pretty V1 wire without reprinting shared blocks."""
    def pretty(value):
        return json.dumps(value, ensure_ascii=False, indent=4).encode('utf-8')

    # The nested session is detached by serializable(), which preserves its
    # internal aliases. The public mirror fields still use the original tree.
    sources = {}
    for snapshot in (document['session'].get('source_replay_snapshot'), original_snapshot):
        if type(snapshot) is dict:
            for key in ('pack', 'initial'):
                source = snapshot.get(key)
                if type(source) is dict:
                    sources.setdefault(id(source), (len(sources), source))
    if not sources:
        return pretty(document)

    counts = Counter()
    positions = {}

    def shell(value, depth=0):
        source = sources.get(id(value))
        if source is not None:
            number, _ = source
            marker = f'__gentactix_expanded_source_{number}_{depth}__'
            key = marker.encode('ascii')
            counts[key] += 1
            positions[key] = (number, depth)
            return marker
        if type(value) is dict:
            return {key: shell(child, depth + 1) for key, child in value.items()}
        if type(value) in (list, tuple):
            return [shell(child, depth + 1) for child in value]
        return value

    try:
        projected = shell(document)
    except RecursionError:
        return pretty(document)
    if sum(counts.values()) <= len(sources):
        return pretty(document)
    skeleton = pretty(projected)
    patches = list(_EXPANDED_SOURCE_SLOT.finditer(skeleton))
    if Counter(match[1] for match in patches) != counts:
        # User text or object keys may contain a slot spelling. In that case
        # use the original serializer rather than guessing where to splice.
        return pretty(document)

    blocks = {number: pretty(source) for number, source in sources.values()}
    # Literal newlines in JSON strings are escaped. Reindent only the
    # structural line breaks, which is what the original serializer does.
    fragments = {key: blocks[number].replace(b'\n', b'\n' + b' ' * (4 * depth))
                 for key, (number, depth) in positions.items()}
    with BytesIO() as output:
        cursor = 0
        view = memoryview(skeleton)
        for patch in patches:
            output.write(view[cursor:patch.start()])
            output.write(fragments[patch[1]])
            cursor = patch.end()
        output.write(view[cursor:])
        return output.getvalue()


def _archive_source_offsets(wire, block):
    """Use a short search key, but accept only a complete, exact byte match."""
    prefix = block[:64]
    needle = prefix
    cursor = misses = 0
    while (offset := wire.find(needle, cursor)) >= 0:
        if needle is prefix and not wire.startswith(block, offset):
            cursor = offset + 1
            misses += 1
            # Avoid repeatedly comparing long lookalikes. For this block,
            # continue with the original exact search after several misses.
            if misses == 8:
                needle = block
            continue
        yield offset
        cursor = offset + len(block)


def _compress_repeated_source(wire, blocks):
    """Reuse DEFLATE blocks for exact byte matches in an archive's JSON wire."""
    blocks = tuple(dict.fromkeys(blocks))
    matches = []
    for index, block in enumerate(blocks):
        if len(block) < _ARCHIVE_SOURCE_BLOCK_MIN_BYTES:
            continue
        matches.extend((offset, offset + len(block), index) for offset in _archive_source_offsets(wire, block))
    spans = []
    cursor = covered = 0
    for start, stop, index in sorted(matches):
        if start >= cursor:
            spans.append((start, stop, index))
            covered += stop - start
            cursor = stop
    used = {index for _, _, index in spans}
    if covered * 2 < len(wire) or len(spans) <= len(used):
        return None

    def segment(data):
        writer = zlib.compressobj(level=1, wbits=-zlib.MAX_WBITS)
        # Align and reset the dictionary so the next raw block is independent.
        return writer.compress(data) + writer.flush(zlib.Z_FULL_FLUSH)

    # The existing V3 decoder still sees one ordinary zlib stream. Each
    # occurrence contributes its original bytes and the checksum covers all of
    # them, including the independently compressed gaps between source blocks.
    output = bytearray(zlib.compressobj(level=1).compress(b''))
    pieces = {index: segment(blocks[index]) for index in used}
    view = memoryview(wire)
    cursor = 0
    for start, stop, index in spans:
        if start > cursor:
            output.extend(segment(view[cursor:start]))
        output.extend(pieces[index])
        cursor = stop
    final = zlib.compressobj(level=1, wbits=-zlib.MAX_WBITS)
    output.extend(final.compress(view[cursor:]))
    output.extend(final.flush(zlib.Z_FINISH))
    output.extend(zlib.adler32(wire).to_bytes(4, 'big'))
    return output


def compress_archive_checkpoint(session, wire, *, _wire_digest=None, _plain_capture=None):
    """Pack a captured archive wire for local storage, or use the legacy writer."""
    if (not ARCHIVE_COMPRESSION_MIN_BYTES <= len(wire) <= MAX_BYTES
            or not (_plain(session) if _plain_capture is None else _plain_capture)):
        return None
    snapshot = session.get('source_replay_snapshot')
    blocks = (_wire(snapshot[key]) for key in ('initial', 'pack')
              if isinstance(snapshot.get(key), dict)) if isinstance(snapshot, dict) else ()
    compressed = _compress_repeated_source(wire, blocks)
    if compressed is None:
        compressed = zlib.compress(wire, level=1)
    encoded = _wire({
        'format': ARCHIVE_V3,
        'session_zlib': base64.b64encode(compressed).decode('ascii'),
        'session_digest': _sha(wire) if _wire_digest is None else _wire_digest,
        'expanded_bytes': len(wire),
    })
    return encoded if len(encoded) + 1024 < len(wire) else None


def _reject_archive_constant(value):
    raise ValueError('存档须为有限、可序列化的JSON树：' + value)


def _decode_archive_checkpoint(document, max_bytes):
    if set(document) != {'format', 'session_zlib', 'session_digest', 'expanded_bytes'}:
        raise ValueError('压缩史料存档字段非法')
    size = document['expanded_bytes']
    data = document['session_zlib']
    digest = document['session_digest']
    if type(max_bytes) is not int or type(size) is not int or not 0 < size <= max_bytes:
        raise ValueError('压缩史料存档展开大小非法或超过恢复上限')
    if (not isinstance(data, str) or not 0 < len(data) < size
            or not isinstance(digest, str) or re.fullmatch(r'[a-f0-9]{64}', digest) is None):
        raise ValueError('压缩史料存档正文或摘要非法')
    decoder = zlib.decompressobj()
    try:
        wire = decoder.decompress(base64.b64decode(data, validate=True), size + 1)
    except (ValueError, zlib.error) as exc:
        raise ValueError('压缩史料存档无法展开') from exc
    if len(wire) != size or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError('压缩史料存档不完整或展开大小不一致')
    if _sha(wire) != digest:
        raise ValueError('压缩史料存档摘要不一致')
    result = json.loads(wire, parse_constant=_reject_archive_constant)
    if not isinstance(result, dict) or result.get('history_source_only') is not True:
        raise ValueError('压缩史料存档必须包含纯史料回溯会话')
    return result


def _slot(value,path):
    if not isinstance(path,list) or not path or type(path[-1]) is not str or path[-1] not in FIELDS:
        raise ValueError('冻结定义路径非法')
    current=value
    for index,part in enumerate(path):
        if isinstance(current,dict) and type(part) is str and part in current:pass
        elif isinstance(current,list) and type(part) is int and 0<=part<len(current):pass
        else:raise ValueError('冻结定义路径不存在')
        if index==len(path)-1:return current,part
        current=current[part]


def decode(document, *, max_bytes=MAX_BYTES):
    return _decode(document, max_bytes=max_bytes, owned=False)


def decode_owned_export(document, *, max_bytes=MAX_BYTES):
    """Expand a newly parsed export in place. Do not use with a shared document."""
    return _decode(document, max_bytes=max_bytes, owned=True)


def decode_checkpoint_text(text, *, max_bytes=MAX_BYTES):
    """Restore from disk using the newly parsed body of a source-only archive."""
    document = json.loads(text)
    if isinstance(document, dict) and document.get('format') == ARCHIVE_V3:
        return _decode_archive_checkpoint(document, max_bytes)
    body = document.get('session') if isinstance(document, dict) else None
    owned = isinstance(body, dict) and body.get('history_source_only') is True
    return _decode(document, max_bytes=max_bytes, owned=owned)


def _decode(document, *, max_bytes, owned):
    if not isinstance(document,dict) or not isinstance(document.get('session'),dict):
        raise ValueError('存档缺少会话对象')
    if document.get('format')==V1:
        body = document['session']
        _wire(body)
        return body if owned else copy.deepcopy(body)
    if (document.get('format')!=V2 or set(document)!={'format','session','definitions','definition_refs','session_digest','expanded_bytes'}
            or not isinstance(document['definitions'],dict) or not document['definitions']
            or not isinstance(document['definition_refs'],list) or not document['definition_refs']):
        raise ValueError('存档版本或冻结定义字段非法')
    if type(max_bytes) is not int or max_bytes<=0:raise ValueError('恢复大小上限须为正整数')
    if type(document['expanded_bytes']) is not int or document['expanded_bytes']<=0:
        raise ValueError('展开大小非法')
    table=document['definitions'];lengths={}
    raw_definitions = {}
    for identity,value in table.items():
        if (not isinstance(identity,str) or re.fullmatch('[a-f0-9]{64}',identity) is None
                or not isinstance(value,(dict,list,str))):raise ValueError('冻结定义条目非法')
        raw=_wire(value)
        if _sha(raw)!=identity:raise ValueError('冻结定义内容与指纹不一致')
        lengths[identity]=len(raw)
        if owned:
            raw_definitions[identity] = raw
    size=len(_wire(document['session']));seen=set();used=set()
    for row in document['definition_refs']:
        if (not isinstance(row,dict) or set(row)!={'path','digest'}
                or not isinstance(row['digest'],str) or row['digest'] not in table):
            raise ValueError('冻结定义引用缺失')
        parent,key=_slot(document['session'],row['path']);path=tuple(row['path'])
        if parent[key] is not None or path in seen:raise ValueError('冻结定义位置非空或重复')
        seen.add(path);used.add(row['digest']);size+=lengths[row['digest']]-4
        if size>max_bytes:raise ValueError('存档展开后大小超过恢复上限')
    if used!=set(table) or size!=document['expanded_bytes']:raise ValueError('冻结定义集合或展开大小不一致')
    result = document['session'] if owned else copy.deepcopy(document['session'])
    for row in document['definition_refs']:
        parent, key = _slot(result, row['path'])
        identity = row['digest']
        # Each reference gets its own instance. On disk the verified wire is
        # already available and produces a detached JSON value in one parse.
        parent[key] = json.loads(raw_definitions[identity]) if owned else copy.deepcopy(table[identity])
    if _sha(_wire(result))!=document['session_digest']:raise ValueError('完整存档指纹不一致')
    return result
