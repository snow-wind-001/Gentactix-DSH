"""Atomic battle checkpoints, independent of SDK session memory."""
import copy
from concurrent.futures import Future
from contextlib import contextmanager
import errno
import json
import os
from pathlib import Path
import re
import stat
import sys
import threading
from contextlib import nullcontext

from . import checkpoint_codec, documentary_receipts, documentary_reviews
from .keyed_locks import KeyedLocks

try:
    import fcntl
except ImportError:  # The distributed Linux desktop uses POSIX file locks.
    fcntl = None

_WRITE_LOCKS = KeyedLocks(threading.RLock)
_ARCHIVE_WRITE_SCOPE = threading.local()
# Persistence metadata only: no world, candidate, or old trajectory is cached.
_WRITTEN = {}
CHECKPOINT_STAMP = '_local_checkpoint_stamp'
ARCHIVE_DIRECTORY_UNCONFIRMED = '_local_archive_directory_unconfirmed'
_VOLATILE_FIELDS = ('adj_spec', 'active_observer', 'progress', 'archive_cancelled_operation',
                    CHECKPOINT_STAMP, ARCHIVE_DIRECTORY_UNCONFIRMED)
_EXPANDED_DOWNLOADS = {}
_EXPANDED_DOWNLOADS_LOCK = threading.Lock()
_STRUCTURE_ERROR = '存档内容未通过当前版本的结构校验'
_LARGE_FIXED_PREFIX = b'{"format":"gentactix-session-v3","session_zlib":"'
_LARGE_FIXED_MIN_BYTES = 2 * 1024 * 1024
_ARCHIVE_RESTORE_REASONS = {
    '历史初态档案格式非法': '历史初态档案的字段与当前版本不兼容',
    '阶段史料事件字段非法': '阶段史料事件的字段与当前版本不兼容',
}

ROOT = Path(__file__).resolve().parent.parent


def directory():
    return Path(os.environ.get('GENTACTIX_SESSION_DIR', str(ROOT / '.cache' / 'sessions')))


def serializable(session):
    return copy.deepcopy({k: v for k, v in session.items() if k not in _VOLATILE_FIELDS})


def share_reader_sources(session, *, latest_only=False):
    """Reuse pinned data within one validated, privately owned fixed reader.

    Only the static source package and initial definition are shared. Cursor,
    roster and world objects stay independent. Default disk/portable decoders
    still return detached data. Compare canonical wire bytes, not dict equality,
    which conflates JSON number types and ignores key order.
    """
    if session.get('history_source_only') is not True:
        return
    snapshot = session.get('source_replay_snapshot') or {}
    pack, initial = snapshot.get('pack'), snapshot.get('initial')
    if not isinstance(pack, dict) or not session.get('trajectory'):
        return
    pack_wire = checkpoint_codec._wire(pack)
    initial_wire = checkpoint_codec._wire(initial) if initial is not None else None

    def share(world):
        if not isinstance(world, dict):
            return
        record = world.get('history_replay')
        if isinstance(record, dict):
            stored_pack = record.get('source_snapshot')
            if (stored_pack is not pack and isinstance(stored_pack, dict)
                    and checkpoint_codec._wire(stored_pack) == pack_wire):
                record['source_snapshot'] = pack
        stored_initial = world.get('historical_initial')
        if (initial_wire is not None and stored_initial is not initial and isinstance(stored_initial, dict)
                and checkpoint_codec._wire(stored_initial) == initial_wire):
            world['historical_initial'] = initial

    trajectory = session['trajectory']
    for row in trajectory[-1:] if latest_only else trajectory:
        share(row.get('before'))
        share(row.get('after'))
    share(session.get('war_state'))
    share(session.get('last_war_state'))


def archive_download(session):
    return checkpoint_codec.encode_archive_download({k: v for k, v in session.items() if k not in _VOLATILE_FIELDS})


def expanded_archive_download(session, binding, document_factory):
    """Share only the in-flight encoding of the same captured fixed-reader view."""
    if session.get('history_source_only') is not True:
        raise ValueError('只能共用固定史料的只读导出')
    # The fixed reader replaces committed objects rather than mutating them.
    # Keep field order and object identity, not just the registration or turn:
    # a newly loaded frame can reuse a cursor without using the same contents.
    key = (binding, tuple((name, id(value)) for name, value in session.items() if name not in _VOLATILE_FIELDS))
    with _EXPANDED_DOWNLOADS_LOCK:
        pending = _EXPANDED_DOWNLOADS.get(key)
        leader = pending is None
        if leader:
            pending = _EXPANDED_DOWNLOADS[key] = Future()
    if not leader:
        return pending.result()
    try:
        wire = checkpoint_codec.encode_expanded_archive_download(document_factory(), session.get('source_replay_snapshot'))
        result = (wire, checkpoint_codec._sha(wire))
        pending.set_result(result)
        return result
    except BaseException as error:
        pending.set_exception(error)
        raise
    finally:
        # Do not retain a large file beyond the original requests.
        with _EXPANDED_DOWNLOADS_LOCK:
            del _EXPANDED_DOWNLOADS[key]


def _stamp(path):
    stat=path.stat()
    return (stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)


class ArchiveWriterBusy(Exception):
    """The same archive is owned by a different writing process."""


class ArchiveLockUnavailable(OSError):
    """No write has started because the archive lock could not be acquired."""


class DocumentaryCheckpointChanged(ValueError):
    """Refuse to overwrite a later or removed source commentary checkpoint."""


def is_documentary(session):
    return bool(session and session.get('product_mode') == 'analysis'
                and session.get('simulation_mode') == 'replay'
                and session.get('execution_backend', 'narrative') == 'narrative'
                and not session.get('history_source_only')
                and session.get('source_replay_snapshot') is not None)


def _lock_archive_stream(stream, mode):
    try:
        fcntl.flock(stream.fileno(), mode | fcntl.LOCK_NB)
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EAGAIN):
            raise ArchiveWriterBusy() from exc
        raise ArchiveLockUnavailable('cannot lock archive checkpoint') from exc


@contextmanager
def read_archive_registration(session_id):
    """Recheck a possibly missing registration without creating a lock file."""
    if fcntl is None:
        yield
        return
    if not re.fullmatch(r'[a-f0-9]{12}', session_id):
        raise ValueError('会话ID不合法')
    try:
        stream = (directory()/'.archive-locks'/(session_id+'.lock')).open('rb')
    except FileNotFoundError:
        yield
        return
    except OSError as exc:
        raise ArchiveLockUnavailable('cannot read archive lock file') from exc
    with stream:
        _lock_archive_stream(stream, fcntl.LOCK_SH)
        yield


@contextmanager
def archive_writer(session_id, *, create=False):
    if not re.fullmatch(r'[a-f0-9]{12}', session_id):
        raise ValueError('会话ID不合法')
    parent = directory()
    try:
        if create:
            parent.mkdir(parents=True, exist_ok=True)
        if fcntl is None:
            if not parent.is_dir():
                raise ArchiveLockUnavailable('archive directory unavailable')
            stream = nullcontext()
        else:
            locks = parent / '.archive-locks'
            locks.mkdir(exist_ok=True)
            # Keep this inode even after deleting an archive; another process may
            # have the same lock file open. Closing the stream releases its lock.
            stream = (locks / (session_id + '.lock')).open('a+b')
    except OSError as exc:
        raise ArchiveLockUnavailable('cannot open archive lock file') from exc
    with stream:
        if fcntl is not None:
            _lock_archive_stream(stream, fcntl.LOCK_EX)
        previous = getattr(_ARCHIVE_WRITE_SCOPE, 'session_id', None)
        _ARCHIVE_WRITE_SCOPE.session_id = session_id
        try:
            yield
        finally:
            _ARCHIVE_WRITE_SCOPE.session_id = previous


def _remember_stamp(session, stamp):
    if session.get('history_source_only') is True or is_documentary(session):
        if stamp is None:
            session.pop(CHECKPOINT_STAMP, None)
        else:
            session[CHECKPOINT_STAMP] = stamp


def _signature(session,wire=None):
    value={k:v for k,v in session.items() if k not in _VOLATILE_FIELDS}
    if 'cancel_requested' not in value:
        value['cancel_requested']=False;wire=None
    return checkpoint_codec._sha(wire if wire is not None else checkpoint_codec._wire(value))


def save(session, *, publish=None):
    _write_checkpoint(session, publish=publish)


def commit_source_reading(session, *, publish=None):
    """Validate the archived reading and encode it once before the atomic replace."""
    if session.get('history_source_only') is not True:
        raise ValueError('此提交只接受固定史料阅读')
    _validate_structure(session)
    # The candidate owns its new frame and record, but can borrow old rows.
    share_reader_sources(session, latest_only=True)
    # save() captures the complete durable wire with allow_nan=False before
    # opening the temporary file. No separate JSON validation pass is needed.
    _write_checkpoint(session, publish=publish)


def _checkpoint_write_lock(path):
    # Resolve the containing directory, not a possibly replaced destination.
    # Two spellings of the same staging file still share a lock.
    return _WRITE_LOCKS.for_key(path.parent.resolve() / path.name)


def _write_checkpoint(session, *, publish=None):
    path = directory() / (session['id'] + '.json')
    needs_writer = is_documentary(session) and getattr(_ARCHIVE_WRITE_SCOPE, 'session_id', None) != session['id']
    initialise = session.get(CHECKPOINT_STAMP) is None
    with (archive_writer(session['id'], create=initialise) if needs_writer else nullcontext()), _checkpoint_write_lock(path):
        _save(session, path, publish=publish)


def fixed_checkpoint_staging(path):
    """The unpublished filename for a fixed reader guarded by archive_writer."""
    return path.with_suffix('.fixed.tmp' if fcntl is not None else '.tmp')


def discard_abandoned_archive_staging():
    """Discard only dedicated archive candidates with no active writer."""
    if fcntl is None:
        return  # No cross-process exclusion on this platform.
    location = directory()
    try:
        with os.scandir(location) as entries:
            candidates = [entry.name for entry in entries
                          if re.fullmatch(r'[a-f0-9]{12}\.(?:fixed|documentary)\.tmp', entry.name)]
    except OSError:
        return  # Startup restore reports storage failures separately.
    for name in candidates:
        sid = name[:12]
        staging = location / name
        try:
            first = staging.lstat()
            if not stat.S_ISREG(first.st_mode):
                continue
            with archive_writer(sid), _checkpoint_write_lock(location / (sid + '.json')):
                current = staging.lstat()
                if (current.st_dev, current.st_ino, current.st_ctime_ns) == (first.st_dev, first.st_ino, first.st_ctime_ns):
                    staging.unlink()
        except (OSError, ArchiveWriterBusy):
            # A peer still owns it, it was replaced, or storage is unavailable.
            continue


def _sync_archive_directory(directory_path):
    if not sys.platform.startswith('linux'):
        return
    descriptor = os.open(directory_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _confirm_archive_directory(session, path):
    try:
        _sync_archive_directory(path.parent)
    except OSError:
        # The replace has already succeeded. Keep the committed cursor and
        # flag that the directory entry sync could not be confirmed.
        session[ARCHIVE_DIRECTORY_UNCONFIRMED] = True
    else:
        session[ARCHIVE_DIRECTORY_UNCONFIRMED] = False


def _save(session, path, *, publish=None):
    def commit(action):
        if publish is None:
            action()
        else:
            publish(action)

    archive_guarded = getattr(_ARCHIVE_WRITE_SCOPE, 'session_id', None) == session['id']
    if not archive_guarded:
        path.parent.mkdir(parents=True, exist_ok=True)
    current={k:v for k,v in session.items() if k not in _VOLATILE_FIELDS}
    source_only = current.get('history_source_only') is True
    documentary = is_documentary(session)
    archive = source_only or documentary
    if source_only and 'cancel_requested' in current:
        wire, plain_capture = checkpoint_codec.capture_reading_wire(current)
    else:
        wire, plain_capture = checkpoint_codec._wire(current), None
    detached = False
    normalized = False
    # Legacy flag normalization must inspect the same captured content. A later
    # input change must not make the cache describe a different saved snapshot.
    if 'cancel_requested' not in current:
        if checkpoint_codec._plain(current):
            current=json.loads(wire)
            normalized = True
        else:
            current=serializable(session);wire=checkpoint_codec._wire(current)
        detached=True
    signature=_signature(current,wire)
    cache_key=str(path.resolve())
    saved=_WRITTEN.get(cache_key)
    stamp=_stamp(path) if path.exists() else None
    if documentary and stamp != session.get(CHECKPOINT_STAMP):
        raise DocumentaryCheckpointChanged('讲解存档已更新或移除，本次未保存')
    if saved and saved[0]==stamp and saved[1]==signature:
        commit(lambda: None)
        if archive and session.get(ARCHIVE_DIRECTORY_UNCONFIRMED) is True:
            _confirm_archive_directory(session, path)
        _remember_stamp(session,stamp)
        return
    if stamp is not None and (not saved or saved[0]!=stamp):
        try:
            previous=checkpoint_codec.decode_checkpoint_text(path.read_text(encoding='utf-8'))
        except (ValueError,TypeError,KeyError) as exc:
            raise ValueError('已有检查点无法读取，原文件保留') from exc
        if previous.get('id')!=session['id']:raise ValueError('已有检查点身份不一致，原文件保留')
        # Startup clears cancellation; an idle shutdown must not migrate or
        # reformat an otherwise untouched legacy checkpoint.
        previous['cancel_requested']=False
        if _signature(previous)==signature:
            commit(lambda: None)
            if archive and session.get(ARCHIVE_DIRECTORY_UNCONFIRMED) is True:
                _confirm_archive_directory(session, path)
            _WRITTEN[cache_key]=(stamp,signature)
            _remember_stamp(session,stamp)
            return
    checkpoint = (checkpoint_codec.compress_archive_checkpoint(current, wire, _wire_digest=signature,
                                                               _plain_capture=plain_capture)
                  if source_only and not detached else None)
    if checkpoint is None:
        # Own the exact JSON wire before packing the legacy formats. Non-string
        # mapping keys retain their previous type handling.
        if not detached:
            if checkpoint_codec._plain(current):
                current=json.loads(wire)
                normalized = True
            else:
                current=serializable(session)
                wire=checkpoint_codec._wire(current);signature=_signature(current,wire)
        if source_only:
            checkpoint = checkpoint_codec.encode_checkpoint_bytes(current, _original=wire, _normalized=normalized)
        else:
            value = checkpoint_codec.encode(current,_original=wire)
    if source_only and archive_guarded:
        temporary = fixed_checkpoint_staging(path)
    elif archive_guarded and documentary:
        temporary = path.with_suffix('.documentary.tmp')
    else:
        temporary = path.with_suffix('.tmp')
    try:
        with (temporary.open('wb') if source_only else temporary.open('w', encoding='utf-8')) as stream:
            if source_only:
                stream.write(checkpoint)
            else:
                json.dump(value, stream, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        commit(lambda: os.replace(temporary, path))
    except BaseException:
        try:temporary.unlink(missing_ok=True)
        except OSError:pass
        raise
    if archive:
        _confirm_archive_directory(session, path)
    # Fingerprint caching is optional. A metadata error after publishing
    # must not report a failed write or prevent an import receipt being used.
    try:
        written = _stamp(path)
        _WRITTEN[cache_key]=(written,signature)
        _remember_stamp(session,written)
    except OSError:
        _WRITTEN.pop(cache_key, None)
        _remember_stamp(session,None)


def _validate_structure(session):
    from gentactix import sim_clock
    if not isinstance(session, dict) or not re.fullmatch(r'[a-f0-9]{12}', str(session.get('id', ''))):
        raise ValueError('会话ID不合法')
    if session.get('execution_backend', 'narrative') not in ('narrative', 'afsim'):
        raise ValueError('会话执行后端未知，不能静默改用其他引擎')
    if session.get('product_mode') is not None:
        if session['product_mode'] not in ('analysis','historical','synthetic'):
            raise ValueError('未知使用类型')
        if (session['product_mode']=='analysis')!=(session.get('simulation_mode')=='replay'):
            raise ValueError('使用类型与史料/开放模式不一致')
    source_snapshot = session.get('source_replay_snapshot')
    source_only = session.get('history_source_only', False)
    if type(source_only) is not bool or (source_only and (
            session.get('product_mode') != 'analysis' or session.get('simulation_mode') != 'replay'
            or session.get('execution_backend', 'narrative') != 'narrative' or source_snapshot is None
            or session.get('mission_id'))):
        raise ValueError('纯史料浏览必须绑定固定回溯资料，且不启用AFSIM')
    if source_snapshot is not None and not source_only:
        from gentactix import history_replay
        if session.get('product_mode') != 'analysis' or session.get('simulation_mode') != 'replay':
            raise ValueError('固定来源包只能绑定历史回溯会话')
        source_record = history_replay.frame_pinned(source_snapshot, 0)['history_replay']
        if source_record['battle'] != session.get('battle_choice'):
            raise ValueError('固定来源包与会话战役不一致')
    historical_definition = session.get('historical_definition')
    construction=session.get('scenario_construction')
    if construction is not None and (not isinstance(construction,dict)
            or not isinstance(construction.get('id'),str) or not construction['id'].strip()):
        raise ValueError('想定构建记录缺少有效id，不能恢复会导致页面读取失败的存档')
    if historical_definition is not None:
        if not isinstance(historical_definition, dict):
            raise ValueError('历史参数化定义必须是对象，无法恢复此备份')
        from gentactix import historical_operations, synthetic_history, phase_continuity
        synthetic=bool(historical_definition.get('historical_synthetic'))
        expected = (phase_continuity.definition(historical_definition['phase_continuation']) if historical_definition.get('phase_continuation') else
                    synthetic_history.from_binding(historical_definition['historical_synthetic']) if synthetic else
                    historical_operations.from_binding(historical_definition.get('historical_calculation')))
        if (expected != historical_definition or expected['id'] != session.get('mission_id')
                or expected['battle'] != session.get('battle_choice') or session.get('product_mode') != ('synthetic' if synthetic else 'historical')
                or session.get('simulation_mode') != 'open'):
            raise ValueError('历史参数化定义与会话身份不一致')
    from gentactix import formation_runtime
    formation_runtime.validate_session(session)
    origin=session.get('branch_origin') or {}
    if not isinstance(origin,dict):raise ValueError('分支来源须为对象')
    if session.get('command_identity_origin') is not None or origin.get('identity_policy'):
        from gentactix import commands
        commands.validate_identity_origin(session)
    if session.get('command_state') is not None:
        from gentactix import commands
        commands.validate_saved(session)
    if session.get('force_organization') is not None:
        from gentactix import force_organization
        force_organization.validate(session)
    from gentactix.state import DEFAULT_SESSION_STATE
    required = set(DEFAULT_SESSION_STATE) | {'time_step', 'use_adjudicator', 'battle_choice', 'use_rag', 'use_live_intel'}
    if required - session.keys():
        raise ValueError('检查点缺少完整会话字段')
    if not isinstance(session.get('scenario_input'), str):
        raise ValueError('缺少有效想定正文')
    sim_clock.duration_seconds(session.get('time_step'))
    for field in ('turn_count', 'role_epoch'):
        value = session.get(field, 0)
        if type(value) is not int or value < 0:
            raise ValueError(f'{field}必须是非负整数')
    if documentary_receipts.FIELD in session and (not is_documentary(session) or not documentary_receipts.valid(
            session[documentary_receipts.FIELD], session.get('turn_count', 0))):
        raise ValueError('史料问答的旧请求回执格式无效')
    if documentary_receipts.REVIEW_FIELD in session and (not is_documentary(session) or not documentary_receipts.valid_reviews(
            session[documentary_receipts.REVIEW_FIELD], session.get('turn_count', 0))):
        raise ValueError('史料复盘的请求回执格式无效')
    audit = session.get('review_audit')
    if isinstance(audit, dict) and audit.get('kind') == documentary_reviews.SOURCE_REVIEW:
        source = documentary_reviews.context(session)
        receipt = documentary_receipts.visible_review(session)
        if (not is_documentary(session) or source is None
                or receipt and receipt['request_cursor'] != source['cursor']):
            raise ValueError('史料复盘与所属档案条目不一致')
    for field in ('history', 'chat_messages', 'trajectory', 'counterfactuals', 'decision_log'):
        if not isinstance(session.get(field, []), list):
            raise ValueError(f'{field}必须是列表')
    if any(not isinstance(item, str) for item in session.get('history', [])):
        raise ValueError('战报必须是文本')
    for field in ('chat_messages', 'trajectory', 'counterfactuals', 'decision_log'):
        if any(not isinstance(item, dict) for item in session.get(field, [])):
            raise ValueError(f'{field}条目必须是对象')
    for field in ('war_state', 'last_war_state'):
        world = session.get(field)
        if world is None:
            continue
        if not isinstance(world, dict) or not isinstance(world.get('current_time'), str):
            raise ValueError('战局必须包含有效时间')
        if not source_only and (source_snapshot is not None or world.get('history_replay')):
            from gentactix import history_replay
            history_replay.validate(world)
            if source_snapshot is not None:
                if (world['history_replay'].get('version') != history_replay.PINNED_VERSION
                        or world['history_replay'].get('source_snapshot') != source_snapshot['pack']
                        or world.get('historical_initial') != source_snapshot['initial']):
                    raise ValueError('来源帧与本局固定来源／部队档案不一致')
            elif world['history_replay'].get('version') == history_replay.PINNED_VERSION:
                raise ValueError('版本化来源帧缺少本局固定来源包')
            if session.get('simulation_mode') != 'replay' or (session.get('execution_backend') != 'afsim' and session.get('product_mode')!='analysis') or session.get('mission_id'):
                raise ValueError('史料帧只能存在于AFSIM严格回放会话')
            if world['history_replay']['battle'] != session.get('battle_choice'):
                raise ValueError('史料帧与会话战役不一致')
            if field == 'war_state' and world['history_replay']['cursor'] != session['turn_count']:
                raise ValueError('史料事件序号与会话不一致')
        if world.get('air_operations'):
            from . import afsim_air
            afsim_air.state(world)
        if world.get('mission'):
            from gentactix import missions
            missions.validate(world)
            if (world['mission']['definition'].get('historical_calculation') or world['mission']['definition'].get('historical_synthetic')) and world['mission']['definition'] != historical_definition:
                raise ValueError('历史参数化战局缺少本局固定计算定义')
            if session.get('mission_id') != world['mission']['id'] or session.get('simulation_mode', 'open') != 'open':
                raise ValueError('会话模式或想定身份不一致')
            if session.get('synthetic_configuration') != world['mission']['definition'].get('synthetic_configuration'):
                raise ValueError('会话自定义编制与战局定义不一致')
            if (session.get('synthetic_configuration') or {}).get('historical_basis'):
                origin=session.get('scenario_construction') or {}
                if origin.get('definition_hash')!=world['mission']['definition_hash'] or origin.get('construction',{}).get('source')!='dsh_native_skill':
                    raise ValueError('派生演习缺少一致的DSH skill构建证据')
        for team in ('red_units', 'blue_units'):
            if not isinstance(world.get(team), list) or any(not isinstance(u, dict) for u in world[team]):
                raise ValueError(f'{team}必须是单位对象列表')
    if source_only:
        from gentactix import history_replay
        history_replay.validate_source_reading_chain(session)
    if session.get('plotting_state') is not None:
        from gentactix import military_symbols
        military_symbols.validate_state(session['plotting_state'], session)


def validate(session, *, json_checked=False):
    """Validate durable state before import/restore can make it visible to the UI."""
    _validate_structure(session)
    # JSON NaN/Infinity is accepted by Python but breaks browser JSON parsing.
    if not json_checked:
        json.dumps(session, allow_nan=False)


class SessionDirectoryUnavailable(OSError):
    """The storage directory could not be enumerated reliably."""


class CheckpointUnreadable(Exception):
    """An individual checkpoint could not be decoded or validated."""


def _directory_identity(path):
    value = path.stat()
    return value.st_dev, value.st_ino


def checkpoint_unchanged(session_id, stamp):
    try:
        return _stamp(directory() / (session_id + '.json')) == stamp
    except OSError:
        return False


def current_checkpoint_stamp(session_id):
    location = directory()
    try:
        return _stamp(location / (session_id + '.json'))
    except FileNotFoundError:
        try:
            _directory_identity(location)
        except OSError as exc:
            raise SessionDirectoryUnavailable('session directory is not available') from exc
        return None
    except OSError as exc:
        raise SessionDirectoryUnavailable('cannot inspect archive checkpoint') from exc


def _large_fixed_header(path, stamp):
    if stamp[2] < _LARGE_FIXED_MIN_BYTES:
        return False
    with path.open('rb') as stream:
        return stream.read(len(_LARGE_FIXED_PREFIX)) == _LARGE_FIXED_PREFIX


def checkpoint_prefers_deferred_listing(session_id):
    """Recognize the scheduling hint without marking an archive as readable."""
    if not re.fullmatch(r'[a-f0-9]{12}', session_id):
        return False
    path = directory() / (session_id + '.json')
    try:
        return _large_fixed_header(path, _stamp(path))
    except OSError:
        # The usual discovery path reports unreadable checkpoints and handles
        # a directory disappearing during the scan.
        return False


def list_checkpoint_ids():
    """Return checkpoint IDs, observed JSON filenames and the directory identity."""
    location = directory()
    try:
        identity = _directory_identity(location)
    except FileNotFoundError:
        try:
            location.lstat()
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise SessionDirectoryUnavailable('cannot inspect session directory') from exc
        raise SessionDirectoryUnavailable('session directory target is unavailable')
    except OSError as exc:
        raise SessionDirectoryUnavailable('cannot inspect session directory') from exc
    try:
        with os.scandir(location) as entries:
            filenames = {entry.name for entry in entries if entry.name.endswith('.json')}
    except OSError as exc:
        raise SessionDirectoryUnavailable('cannot list session directory') from exc
    require_same_session_directory(identity)
    ids = {name[:-5] for name in filenames if re.fullmatch(r'[a-f0-9]{12}\.json', name)}
    return ids, filenames, identity


def require_same_session_directory(identity):
    try:
        current = _directory_identity(directory())
    except OSError as exc:
        raise SessionDirectoryUnavailable('session directory disappeared while listing') from exc
    if identity != current:
        raise SessionDirectoryUnavailable('session directory changed while listing')


def load_checkpoint(session_id, *, fixed_only=False, reader_only=False, share_fixed_sources=False):
    if not re.fullmatch(r'[a-f0-9]{12}', session_id):
        return None
    reasons = {}
    sessions, errors = load_all(require_directory=True, session_id=session_id,
                                fixed_only=fixed_only, reader_only=reader_only, failure_reasons=reasons,
                                share_fixed_sources=share_fixed_sources)
    if errors:
        raise CheckpointUnreadable(reasons[errors[0]])
    return sessions.get(session_id)


def load_all(*, failure_reasons=None, loaded_stamps=None, require_directory=False, session_id=None,
             fixed_only=False, reader_only=False, deferred_fixed=None, share_fixed_sources=False):
    sessions, errors = {}, []
    location = directory()
    try:
        identity = _directory_identity(location)
    except FileNotFoundError as exc:
        if not require_directory:
            try:
                location.lstat()
            except FileNotFoundError:
                return sessions, errors  # First use can create a new directory on save.
            except OSError as lookup_error:
                raise SessionDirectoryUnavailable('cannot inspect session directory') from lookup_error
            # Existing symbolic links with missing targets are not empty storage.
        raise SessionDirectoryUnavailable('session directory is not yet available') from exc
    except OSError as exc:
        raise SessionDirectoryUnavailable('cannot inspect session directory') from exc
    try:
        # Path.glob suppresses some directory errors, which looks like no saved sessions.
        if session_id is None:
            with os.scandir(location) as entries:
                checkpoints = [location / entry.name for entry in entries if entry.name.endswith('.json')]
        else:
            target = location / (session_id + '.json')
            checkpoints = [target] if current_checkpoint_stamp(session_id) is not None else []
    except OSError as exc:
        raise SessionDirectoryUnavailable('cannot list session directory') from exc
    for path in checkpoints:
        try:
            reason = '无法读取存档文件'
            stamp=_stamp(path)
            if (deferred_fixed is not None and re.fullmatch(r'[a-f0-9]{12}', path.stem)
                    and _large_fixed_header(path, stamp)):
                # Only a scheduling hint. No identity, progress or successful
                # restore is inferred before full validation.
                deferred_fixed.add(path.stem)
                continue
            text = path.read_text(encoding='utf-8')
            reason = '存档编码或完整性校验未通过'
            session = checkpoint_codec.decode_checkpoint_text(text)
            del text
            reason = '存档身份与文件名不一致'
            if not re.fullmatch(r'[a-f0-9]{12}', session['id']) or path.stem != session['id']:
                raise ValueError('invalid checkpoint identity')
            if fixed_only and session.get('history_source_only') is not True:
                continue
            if reader_only and session.get('history_source_only') is not True and not is_documentary(session):
                continue
            reason = _STRUCTURE_ERROR
            signature = None
            if (session.get('history_source_only') is True and session.get('cancel_requested') is False
                    and all(field not in session for field in _VOLATILE_FIELDS)):
                # The normalized signature encodes every field currently on
                # disk, including the false cancellation flag. Its strict JSON
                # encoding is also the finite-value check for this snapshot.
                _validate_structure(session)
                if share_fixed_sources:
                    share_reader_sources(session)
                    signature = checkpoint_codec.capture_reading_signature(session)
                else:
                    signature = _signature(session)
            else:
                validate(session)
                if share_fixed_sources:
                    share_reader_sources(session)
            session.pop(ARCHIVE_DIRECTORY_UNCONFIRMED, None)
            session.update(adj_spec=None, active_observer=None, progress=None, cancel_requested=False)
            reason = '读取期间存档已变化，请重新连接后再核对'
            if _stamp(path) != stamp:
                if require_directory:
                    raise SessionDirectoryUnavailable('checkpoint changed during retry')
                raise ValueError('checkpoint changed during restore')
            _WRITTEN[str(path.resolve())] = (stamp, signature if signature is not None else _signature(session))
            _remember_stamp(session,stamp)
            if loaded_stamps is not None:
                loaded_stamps[session['id']] = stamp
            sessions[session['id']] = session
        except SessionDirectoryUnavailable:
            raise
        except (ValueError, KeyError, TypeError, OSError, RecursionError) as exc:
            if require_directory and isinstance(exc, FileNotFoundError):
                raise SessionDirectoryUnavailable('checkpoint disappeared during retry') from exc
            errors.append(path.name)
            if failure_reasons is not None:
                if reason == _STRUCTURE_ERROR and isinstance(exc, ValueError):
                    reason = _ARCHIVE_RESTORE_REASONS.get(str(exc), reason)
                failure_reasons[path.name] = reason
    try:
        still_mounted = identity == _directory_identity(location)
    except OSError as exc:
        raise SessionDirectoryUnavailable('session directory disappeared while restoring') from exc
    if not still_mounted:
        raise SessionDirectoryUnavailable('session directory changed while restoring')
    return sessions, errors


def remove(session_id):
    path = directory() / (session_id+'.json')
    with _checkpoint_write_lock(path):
        cache_key=str(path.resolve())
        path.unlink(missing_ok=True)
        _WRITTEN.pop(cache_key,None)
