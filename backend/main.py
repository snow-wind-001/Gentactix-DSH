"""🛡️ GenTactix · dsh harness 版推演后端（FastAPI）。

薄编排层：会话状态、按钮级 REST 接口（初始化 / 下一轮 / 复盘 / 问答 / 导出）。
业务逻辑全部复用 gentactix/ 包；模型调用全部经 backend/harness_engine.py
（DeepSeek Harness · sdk-minimal · 局域网 vLLM）。

启动（conda wargame 环境）：
    conda run -n wargame python -m uvicorn backend.main:app --host 127.0.0.1 --port 8700
"""

from __future__ import annotations

import copy
import errno
import functools
import hashlib
import json
import logging
import threading
import uuid
import os
import re
from contextlib import asynccontextmanager, contextmanager, nullcontext
from pathlib import Path
from urllib.parse import quote
from weakref import WeakValueDictionary
from gentactix import notice_buffer
from gentactix.json_numbers import canonical_numbers

from fastapi import FastAPI, HTTPException, Path as PathParam, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse, FileResponse
from pydantic import BaseModel, Field, StrictBool

from gentactix import (adjudication_lib, adjudicator, anchors, battlefield, causal, geo, integrity,
                       prompts, rag, state, sim_clock, fire_control, reporting, missions, commands, history_replay,
                       historical_reviews)

from . import agent_tools, harness_engine, extensions, runtime_bridge, session_store, llm_settings, runtime_identity, unit_planning, afsim_world, afsim_turns, afsim_state
from . import documentary_receipts, documentary_reviews, documentary_roles, documentary_text
from .desktop_lifetime import watch_desktop_lifetime
from .keyed_locks import KeyedLocks

ROOT = Path(__file__).resolve().parent.parent
_LOGGER = logging.getLogger(__name__)
_ARCHIVE_EXPORT_DIGEST_HEADER = 'X-GenTactix-Archive-Sha256'
_ARCHIVE_EXPORT_IDENTITY_HEADER = 'X-GenTactix-Archive-Identity'
# 战局 → 角色会话 id 的记账索引（重启后 resume 用），只在角色会话开启时写
ROLE_INDEX_PATH = Path(os.environ.get('GENTACTIX_ROLE_INDEX', str(ROOT / '.cache' / 'gentactix-roles.json')))

_STARTUP_RESTORE_ERRORS: list[str] = []
_STARTUP_RESTORE_REASONS: dict[str, str] = {}
_STARTUP_STORAGE_PENDING = False
_STARTUP_RESTORE_LOCK = threading.Lock()
_DEFERRED_FIXED_IDS: set[str] = set()
_DEFERRED_FIXED_ROWS = {}  # sid -> (checkpoint stamp, validated row or None, issue or None)
_DEFERRED_FIXED_SCAN = threading.Lock()
_OBSERVED_SESSION_DIRECTORY: Path | None = None


@asynccontextmanager
async def lifespan(_app):
    watch_desktop_lifetime()
    session_store.discard_abandoned_archive_staging()
    _restore_startup_sessions()
    yield
    try:
        with _SESSION_LOCK:
            editable = list(_SESSIONS.values())
        _flush_editable_checkpoints(editable)
    except OSError:
        _LOGGER.warning('退出时无法写入存档，请恢复原存档目录后核对上次保存的位置。')
    finally:
        harness_engine.close_harness()


app = FastAPI(title="GenTactix dsh backend", version="3.7.6-beta.1", lifespan=lifespan)

# Electron 渲染进程（dev: vite 端口 / prod: file://）都要能访问本机后端
app.add_middleware(
    CORSMiddleware,
    allow_origins=["null"],  # Packaged file:// renderer; never serve remote pages.
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?",
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", _ARCHIVE_EXPORT_DIGEST_HEADER, _ARCHIVE_EXPORT_IDENTITY_HEADER],
)


@app.middleware('http')
async def local_browser_boundary(request: Request, call_next):
    """CORS alone cannot stop cross-site POSTs; reject them before dispatch."""
    origin = request.headers.get('origin')
    import re
    if origin and origin != 'null' and not re.fullmatch(
            r'https?://(localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?', origin):
        return JSONResponse({'detail': '本地推演服务不接受外部网站访问'}, status_code=403)
    # Reject DNS rebinding even when Origin is absent. TestClient uses testserver.
    if request.url.hostname not in ('localhost', '127.0.0.1', '::1', 'testserver'):
        return JSONResponse({'detail': '推演服务仅支持本机地址'}, status_code=403)
    with notice_buffer.request_scope():
        return await call_next(request)


@app.get('/workbench/{path:path}', include_in_schema=False)
def web_workbench(path: str):
    """Serve only the local browser build, alongside this process's existing API."""
    web = ROOT / 'frontend' / 'dist'
    headers = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'}
    if path in ('', 'index.html'):
        # This marker also distinguishes older bundles which would silently
        # use the desktop default backend address instead of the page origin.
        marker = '<!-- gentactix:same-origin-workbench -->'
        index = web / 'index.html'
        try:
            shell = index.read_text(encoding='utf8') if not index.is_symlink() else ''
        except (OSError, UnicodeError):
            shell = ''
        if shell.count(marker) != 1:
            return Response('工作台尚未构建或版本不匹配。请在项目根目录运行 npm --prefix frontend run build，'
                            '完成后刷新本页。', 503, media_type='text/plain', headers=headers)
        shell = shell.replace(marker, '<meta name="gentactix-api" content="same-origin">')
        return Response(shell, media_type='text/html', headers=headers)
    if (path not in ('startup-reload.js', 'logo.png', 'icons/gentactix.png')
            and not re.fullmatch(r'assets/[\w.-]+\.(?:js|css|png|svg|webp|woff2?)', path)):
        raise HTTPException(404)
    asset = web / path
    if asset.parent.is_symlink() or asset.is_symlink() or not asset.is_file():
        raise HTTPException(404)
    return FileResponse(asset, headers=headers)

# ==========================================
# 🗃️ 会话存储（取代 st.session_state，键名口径与 state.DEFAULT_SESSION_STATE 一致）
# ==========================================
_SESSIONS: dict[str, dict] = {}
_SESSION_LOCK = threading.Lock()
# harness 只有一个子进程（JSON-RPC 走同一条 stdio 管道），并发模型调用会互相
# 交错、串包，所以所有走模型的操作一律串行。
_OP_LOCK = threading.Lock()
# Config GET must read the same values that its opaque revision describes.
_MODEL_CONFIG_LOCK = threading.Lock()
_MODEL_CONFIG_REVISION = uuid.uuid4().hex
_MODEL_CONFIG_STAMP = harness_engine._LLM_BOOT_STAMP

# Fixed-source init/next never enter a model or simulator. Their transaction
# boundary is the saved reader, including other operations on that same ID.
_ARCHIVE_ACTIVITY_LOCK = threading.Lock()
_ARCHIVE_ACTIVITY = set()
_ARCHIVE_DELETIONS = set()  # pinned-archive deletions awaiting a filesystem result, guarded by _SESSION_LOCK
_ARCHIVE_LOAD_LOCKS = WeakValueDictionary()
_ARCHIVE_LOAD_LOCKS_GUARD = threading.Lock()
_LOCAL_ARCHIVE_INSTANCE = '_local_archive_instance'
_LOCAL_FIXED_LAUNCH = '_local_fixed_launch'
_LOCAL_DOCUMENTARY_LAUNCH = '_local_documentary_launch'
_FIXED_LAUNCH_CLAIMS = {}  # guarded by _SESSION_LOCK
_DOCUMENTARY_LAUNCH_CLAIMS = {}  # guarded by _SESSION_LOCK
_IMPORT_CLAIMS = {}  # target session -> pending receipt or None, guarded by _SESSION_LOCK
_IMPORT_TARGETS = KeyedLocks()
_IMPORT_RECEIPTS = KeyedLocks()
_FIXED_DISCOVERY_SKIPS = {}  # non-reader or uninitialized checkpoint stamps, guarded by _SESSION_LOCK
_CANCEL_PUBLISH_LOCK = threading.Lock()
_ARCHIVE_PUBLISH_LOCKS = KeyedLocks()

_CHECKPOINT_SCOPE = threading.local()


def _registration_reserved(sid):
    return sid in _FIXED_LAUNCH_CLAIMS or sid in _DOCUMENTARY_LAUNCH_CLAIMS or sid in _IMPORT_CLAIMS


def _flush_editable_checkpoints(sessions):
    # Fixed readers have no deferred edits. Registration and each advance
    # already commit their own checkpoint, so a passive flush must not write
    # a cached reader over a later advance, deletion, or replacement.
    if sessions and _session_directory_was_observed() and not session_store.directory().is_dir():
        raise session_store.ArchiveLockUnavailable('session directory disconnected')
    for session in sessions:
        if session.get('history_source_only') is not True:
            try:
                session_store.save(session)
            except (session_store.DocumentaryCheckpointChanged, session_store.ArchiveWriterBusy):
                # A passive flush cannot publish over another instance's edit.
                continue


def _storage_unavailable():
    return HTTPException(503, {'code':'saved_session_storage_unavailable',
        'message':'本机存档目录暂不可读。目录恢复后可重试，无需重启。'})


def _remember_session_directory():
    global _OBSERVED_SESSION_DIRECTORY
    _OBSERVED_SESSION_DIRECTORY = session_store.directory()


def _session_directory_was_observed():
    return _OBSERVED_SESSION_DIRECTORY == session_store.directory()


def _restore_startup_sessions(*, retry=False):
    global _STARTUP_STORAGE_PENDING
    with _STARTUP_RESTORE_LOCK:
        if retry and not _STARTUP_STORAGE_PENDING:
            return
        reasons, stamps, deferred = {}, {}, set()
        try:
            restored, errors = session_store.load_all(failure_reasons=reasons,
                loaded_stamps=stamps if retry else None, require_directory=retry, deferred_fixed=deferred,
                share_fixed_sources=True)
        except session_store.SessionDirectoryUnavailable:
            _STARTUP_STORAGE_PENDING = True
            if retry:
                raise _storage_unavailable() from None
            _STARTUP_RESTORE_ERRORS.clear()
            _STARTUP_RESTORE_REASONS.clear()
            _DEFERRED_FIXED_IDS.clear()
            _DEFERRED_FIXED_ROWS.clear()
            return
        if restored or errors or deferred or session_store.directory().is_dir():
            _remember_session_directory()
        with _SESSION_LOCK:
            if retry:
                # Files are validated outside the registration lock. Recheck
                # before adopting one so intervening changes are not reverted.
                stale = False
                for sid, saved in restored.items():
                    if sid in _SESSIONS:
                        continue
                    if _registration_reserved(sid) or not session_store.checkpoint_unchanged(sid, stamps[sid]):
                        stale = True
                        continue
                    _SESSIONS[sid] = saved
                if stale:
                    raise _storage_unavailable()
            else:
                _SESSIONS.update(restored)
            _DEFERRED_FIXED_IDS.clear()
            _DEFERRED_FIXED_IDS.update(deferred)
            _DEFERRED_FIXED_ROWS.clear()
            _STARTUP_RESTORE_ERRORS[:] = sorted(errors)
            _STARTUP_RESTORE_REASONS.clear()
            _STARTUP_RESTORE_REASONS.update(reasons)
            _STARTUP_STORAGE_PENDING = False
        for filename in errors:
            # The library reports these against its current directory scan.
            # A queued engine notice would instead appear on the next, possibly unrelated, archive.
            _LOGGER.warning('战局检查点无法恢复：%r，原文件保留', filename)



def _claim_archive(session_id, claimed):
    with _ARCHIVE_ACTIVITY_LOCK:
        session = _SESSIONS.get(session_id)
        if not session or session.get('history_source_only') is not True:
            return False
        if session_id not in claimed:
            if session_id in _ARCHIVE_ACTIVITY:
                raise HTTPException(409, '此史料存档正在处理另一项操作，请完成后重试。')
            _ARCHIVE_ACTIVITY.add(session_id)
            claimed.add(session_id)
        return True


def _archive_storage_reason(error):
    if error.errno in (errno.ENOSPC, getattr(errno, 'EDQUOT', errno.ENOSPC)):
        return 507, 'full', '存档空间或配额不足', '释放空间'
    if error.errno in (errno.EROFS, errno.EACCES, errno.EPERM):
        return 503, 'not_writable', '无法写入存档目录', '恢复目录的写入权限'
    return 502, 'write_failed', '存档写入失败', '检查存档目录'


def _archive_commit_storage_error(error):
    status, kind, title, remedy = _archive_storage_reason(error)
    code = f'archive_storage_{kind}'
    message = f'{title}，当前阅读位置已保留。请{remedy}后重试。'
    return HTTPException(status, {'code':code, 'message':f'史料重现未提交：{message}'})


def _archive_import_storage_error(session_id, error):
    status, kind, title, remedy = _archive_storage_reason(error)
    return HTTPException(status, {'code':f'import_storage_{kind}', 'session_id':session_id,
        'message':f'{title}，本次未导入，现有存档已保留。请{remedy}后再次确认导入。'})


def _archive_launch_storage_error(launch_id, error, *, documentary=False):
    status, kind, title, remedy = _archive_storage_reason(error)
    code = 'documentary_launch_not_saved' if documentary else 'fixed_launch_not_saved'
    return HTTPException(status, {'code':code, 'launch_id':launch_id, 'storage_reason':kind,
        'message':f'{title}，本次未创建档案。请{remedy}后重试。'})


@contextmanager
def _archive_write_access(session_id, *, action, create=False, launch_storage_error=None):
    try:
        # Only first use may initialise the store. If an established library
        # disappears, silently creating an empty replacement loses the user's
        # view of earlier saves and publishes new ones into a different place.
        initialise = create and not (_session_directory_was_observed() or _STARTUP_STORAGE_PENDING)
        with session_store.archive_writer(session_id, create=initialise):
            if create:
                _remember_session_directory()
            yield
    except session_store.ArchiveWriterBusy as exc:
        raise HTTPException(409, {'code':'archive_writer_busy',
            'message':'另一进程正在保存此史料存档，请完成后重试。'}) from exc
    except session_store.ArchiveLockUnavailable as exc:
        if action == '删除':
            raise HTTPException(500, {'code':'saved_session_delete_failed',
                'message':'无法删除本机存档，战局已保留；请检查存储目录权限后重试'}) from exc
        if action == '创建':
            if launch_storage_error is not None:
                # A caller retrying an earlier launch may still have a file.
                # If absence cannot be established, preserve its receipt.
                _require_missing_checkpoint(session_id)
                cause = exc.__cause__ if isinstance(exc.__cause__, OSError) else exc
                raise launch_storage_error(cause) from exc
            raise _fixed_launch_storage_unavailable() from exc
        if action == '导入史料':
            cause = exc.__cause__ if isinstance(exc.__cause__, OSError) else exc
            raise _archive_import_storage_error(session_id, cause) from exc
        if action == '导入':
            raise HTTPException(500, '无法写入本机存档，导入未完成。请检查存储目录权限。') from exc
        if action == '翻页' and isinstance(exc.__cause__, OSError):
            raise _archive_commit_storage_error(exc.__cause__) from exc
        raise HTTPException(502, '史料重现未提交：无法访问存档目录，请恢复后重试。') from exc


def _serialized(fn=None, *, checkpoint=True, archive_local=False, archive_action='翻页', guard_documentary=False,
                documentary_local=False):
    if fn is None:
        return lambda wrapped: _serialized(wrapped, checkpoint=checkpoint, archive_local=archive_local,
                                            archive_action=archive_action, guard_documentary=guard_documentary,
                                            documentary_local=documentary_local)
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        claimed = set()
        session_id = kwargs.get('session_id', args[0] if args else None) if archive_local or guard_documentary else None
        if archive_local and session_id and session_id not in _SESSIONS:
            _discover_reader_archive(session_id)
        local = archive_local and _claim_archive(session_id, claimed)
        documentary = guard_documentary and session_store.is_documentary(_SESSIONS.get(session_id))
        # Deleting a sealed commentary archive does not call the model. Only
        # opt in when the same per-file lock can exclude writes to that archive.
        use_model_lane = not (local or (documentary_local and documentary and session_store.fcntl is not None))
        if use_model_lane and not _OP_LOCK.acquire(blocking=False):
            if documentary and archive_action in ('问答', '复盘'):
                raise HTTPException(409, {'code':'documentary_annotation_busy',
                    'message':f'模型正在处理其他操作，本次{archive_action}未开始。请稍后手动重试。'})
            raise HTTPException(status_code=409, detail='模型正在工作，请完成或取消当前操作后重试')
        _CHECKPOINT_SCOPE.touched = set()
        _CHECKPOINT_SCOPE.archives = claimed
        try:
            with _archive_write_access(session_id, action=archive_action) if local or documentary else nullcontext():
                if local:
                    previous = _SESSIONS.get(session_id)
                    fresh = _refresh_fixed_archive(session_id, previous, writing=True)
                    if fresh is None:
                        raise _missing_deleted_session(session_id)
                    if (fresh.get('history_source_only') is not True
                            or fresh.get(_LOCAL_ARCHIVE_INSTANCE) != previous.get(_LOCAL_ARCHIVE_INSTANCE)
                            or _reader_archive_identity(fresh) != _reader_archive_identity(previous)):
                        raise _archive_replaced(archive_action)
                    if archive_action == '初始化' and fresh is not previous:
                        raise _archive_cursor_changed()
                if documentary:
                    previous = _SESSIONS.get(session_id)
                    if previous is not None and not session_store.is_documentary(previous):
                        raise _archive_replaced(archive_action)
                    fresh = _refresh_documentary_archive(session_id, previous, lock_held=True)
                    if fresh is None:
                        raise _missing_deleted_session(session_id)
                    if _reader_archive_identity(fresh) != _reader_archive_identity(previous):
                        raise _archive_replaced(archive_action)
                    if fresh is not previous:
                        raise _archive_cursor_changed()
                result = fn(*args, **kwargs)
                # This flush is part of the same guarded documentary write.
                for identity in (_CHECKPOINT_SCOPE.touched if checkpoint else ()):
                    session = _SESSIONS.get(identity)
                    if session is None or session.get('history_source_only') is True:
                        continue
                    try:
                        session_store.save(session)
                    except (OSError, ValueError, TypeError, session_store.ArchiveWriterBusy):
                        # The response snapshot has already collected its notices.
                        warning = {'level': 'warning', 'message': '战局检查点写入失败，请立即导出战局；当前内存态势保留'}
                        if isinstance(result, dict) and result.get('session_id') == identity:
                            result.setdefault('notices', []).append(warning)
                        else:
                            _LOGGER.warning('检查点写入失败，当前操作未返回对应会话快照')
            return result
        finally:
            del _CHECKPOINT_SCOPE.touched
            del _CHECKPOINT_SCOPE.archives
            if claimed:
                with _ARCHIVE_ACTIVITY_LOCK:
                    _ARCHIVE_ACTIVITY.difference_update(claimed)
            if use_model_lane:
                _OP_LOCK.release()
    return wrapper


def _new_session(scenario: str, time_step: str, use_adjudicator: bool,
                 battle: str | None, use_rag: bool, use_live_intel: bool,
                 use_agent_tools: bool = False, persist_roles=None, agent_mode='json') -> dict:
    session = copy.deepcopy(state.DEFAULT_SESSION_STATE)
    session.update({
        "id": uuid.uuid4().hex[:12],
        "time_step": time_step,
        "use_adjudicator": use_adjudicator,
        "battle_choice": battle or None,
        "use_rag": use_rag,
        "use_live_intel": use_live_intel,
        # 智能体回合（领域工具协议）：默认关，开启后每回合 ≤MAX_AGENT_STEPS 次往返
        "use_agent_tools": use_agent_tools,
        "adj_spec": None,
        # 每回合的决策摘要（角色会话被迫重建时回灌记忆用），上限 30 条
        "decision_log": [],
        # 重新开局递增：角色会话 id 带 epoch，新一局绝不继承旧局的 harness 记忆
        "role_epoch": 0,
        # 观测与控制：最近一次模型调用的元数据、协作式取消旗标、在途进度镜像
        "engine_last_meta": None,
        "cancel_requested": False,
        "progress": None,
        "trajectory": [], "causal_analysis": None, "counterfactuals": [],
        "active_observer": None, "persist_roles": persist_roles, "agent_mode": agent_mode,
    })
    return session


def _get(session_id: str) -> dict:
    touched = getattr(_CHECKPOINT_SCOPE, 'touched', None)
    if touched is not None:
        touched.add(session_id)
    claimed = getattr(_CHECKPOINT_SCOPE, 'archives', None)
    if claimed is not None:
        _claim_archive(session_id, claimed)
    session = _SESSIONS.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"会话不存在：{session_id}")
    return session


# ==========================================
# 🧬 角色会话接线（GENTACTIX_PERSIST_ROLES=1 时启用；默认关 = 旧单发路径原样）
# ==========================================
def _brain_role_scope(session: dict) -> str:
    scoped = f"{session['id']}e{session.get('role_epoch', 0)}"
    if session_store.is_documentary(session):
        # A restored source archive may reuse the same session id and epoch.
        # Its machine-local registration must never reuse the old DSH journal.
        scoped += '-d' + _reader_archive_instance(session)
    return scoped


def _brain_role_id(session: dict, role: str, force: bool = False) -> str | None:
    """开关关 → None（每次新会话，与既有测试口径一致）；开关开 → 稳定角色会话 id。

    智能体模式 force=True 无条件用角色会话（工具回喂必须落同一会话）。
    id 里带 role_epoch：重新开局换 epoch ⇒ 换全新 harness 会话，
    旧局记忆不会张冠李戴（DSH 没有清除会话 API，换 id 是唯一干净的做法）。
    """
    persist = session.get('persist_roles')
    if not ((harness_engine.PERSIST_ROLES if persist is None else persist) or force):
        return None
    return harness_engine.role_session_id(_brain_role_scope(session), role)


def _begin_documentary_role(session, role):
    if role is None or not session_store.is_documentary(session):
        return role, None
    try:
        return documentary_roles.begin(harness_engine.DSH_HOME, role)
    except OSError as exc:
        raise RuntimeError('无法登记史料讲解的角色记忆，尚未调用模型。请恢复本机存储后重试。') from exc


def _confirm_documentary_role(run, session):
    if run is None:
        return
    # The checkpoint writer owns the directory sync. Do not confirm a separate
    # role journal if its archive entry was not confirmed or retry it here.
    if session.get(session_store.ARCHIVE_DIRECTORY_UNCONFIRMED) is not True:
        try:
            run.confirm()
        except OSError:
            pass
        else:
            return
    # The archive is already published. The next request can use its saved
    # transcript without resuming the pending model memory.
    harness_engine.notice_sink().append({
        'level': 'warning', 'message': '史料结果已保存，下一次讲解可能从已保存的档案恢复角色记忆。',
    })


def _amnesia_prefix(session: dict, role_id: str) -> str:
    """角色会话刚被重建（resume 失败）→ 注入既往决策摘要，失忆可恢复而非静默。

    必须在 get_role_session 之后调用：失忆标记是那次调用置的，且只消费一次。
    """
    if not harness_engine.consume_role_amnesia(role_id):
        return ""
    entries = session.get("decision_log") or []
    if not entries:
        return ""
    lines = []
    for e in entries:
        line = f"- T+{e['turn']}：{e['summary']}"
        if e.get("violations"):
            line += f"（位移越界 {e['violations']} 起）"
        lines.append(line)
    return ("【系统提示：你的会话记忆已重置。以下是本局既往决策摘要，"
            "请据此保持前后连贯。】\n" + "\n".join(lines) + "\n\n")


def _consume_cancel(session: dict) -> bool:
    """Consume a legacy internal flag. The HTTP endpoint only marks its observer."""
    if session.get("cancel_requested"):
        session["cancel_requested"] = False
        return True
    return False


def _operation_cancelled(session, observer):
    return observer.cancel_requested or bool(session.get('cancel_requested'))


def _record_failed_operation(session, observer, phase, error):
    try:
        extensions.record_failure(session, observer, phase, error)
    except Exception as exc:
        harness_engine.notice_sink().append({'level': 'warning',
            'message': f'失败操作的审计记录未能写入：{type(exc).__name__}；原战局未改动'})


def _record_role_index(session: dict) -> None:
    """把战局 → 角色会话 id 记到 .cache/gentactix-roles.json（best-effort 记账）。"""
    try:
        index = {}
        if ROLE_INDEX_PATH.is_file():
            index = json.loads(ROLE_INDEX_PATH.read_text(encoding="utf-8"))
        index[session["id"]] = {
            "scenario": session.get("scenario_input", ""),
            "turn_count": session["turn_count"],
            "role_epoch": session.get("role_epoch", 0),
            "roles": [harness_engine.role_session_id(_brain_role_scope(session), r)
                      for r in ("engine", "strategist", "chat")],
        }
        ROLE_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
        ROLE_INDEX_PATH.write_text(
            json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:  # noqa: BLE001  索引只是记账，写失败绝不影响推演
        pass


# ==========================================
# ⚖️ / 📚 与 app.py 同语义的安全包装（失败必须可见，绝不静默降级）
# ==========================================
def _safe_adjudicate(session: dict, state_data, time_step, turn, params, phase):
    try:
        return adjudicator.adjudicate(state_data, time_step, turn=turn, params=params)
    except Exception as exc:  # noqa: BLE001
        harness_engine.notice_sink().append({
            "level": "warning",
            "message": (f"⚠️ 裁决内核在{phase}阶段失败（`{type(exc).__name__}: {exc}`），"
                        "本回合退回自由推演 —— 结论不可复现，请核对战局数据。"),
        })
        return None


def _retrieve_briefing(session: dict, query: str, phase: str):
    meta = {"phase": phase, "query": query, "enabled": bool(session["use_rag"]),
            "hits": [], "injected": 0, "note": ""}
    if not session["use_rag"]:
        meta["note"] = "史料检索未开启"
        return "", meta

    stats = rag.corpus_stats()
    if stats["chunks"] == 0:
        meta["note"] = f"史料库为空（{stats['dir']}），本次为模型自由发挥"
        return "", meta

    top_k, max_chars = (8, 3200) if phase == "init" else (4, 2200)
    hits = rag.search(query, top_k=top_k, battle=session["battle_choice"], phase=phase,
                      simulation_mode=session.get('simulation_mode', 'open'))
    if not hits:
        meta["note"] = rag.empty_search_note(session["battle_choice"])
        return "", meta

    text, used = rag.build_briefing(hits, max_chars=max_chars)
    meta["hits"] = [
        {
            "doc_title": hit["doc_title"],
            "section": hit["section"],
            "source": hit["source"],
            "score": hit["score"],
            "preview": hit["text"][:180] + ("…" if len(hit["text"]) > 180 else ""),
        }
        for hit in hits
    ]
    meta["injected"] = used
    if used < len(hits):
        meta["note"] = f"命中 {len(hits)} 段，受长度上限约束仅注入 {used} 段"
    return text, meta


# ==========================================
# 📦 快照：前端一次拿全渲染所需的一切
# ==========================================
def _effective_spec(session, world=None):
    world = world or session.get('war_state') or {}
    if world.get('mission'):
        definition = world['mission']['definition']
        explicit = dict(definition['geometry'])
        return adjudication_lib.BattleSpec(name=definition['title'], params={**adjudication_lib.default_params(), **explicit},
            explicit=explicit, source=missions.DATA, source_kind='local_teaching', matched_by='explicit',
            time_step_hint=definition['time_step'], validation_status='teaching_estimate',
            warnings=['局部合成地图的教学参数；不是历史地形测绘或战损率标定'])
    return adjudicator.load_battle_spec(scenario_text=session.get('scenario_input', ''), battle=session['battle_choice'])


def _archive_progress(session):
    if not session.get('history_source_only') and not session_store.is_documentary(session):
        return {}
    world = session.get('war_state') or {}
    replay = world.get('history_replay') or {}
    cursor, total = replay.get('cursor'), replay.get('total')
    progress = {}
    if type(cursor) is int and type(total) is int and 0 <= cursor < total:
        progress.update(entry=cursor + 1, total=total)
    version = (world.get('historical_initial') or {}).get('version')
    if isinstance(version, str) and version:
        progress['version'] = version
    if session.get(session_store.ARCHIVE_DIRECTORY_UNCONFIRMED) is True:
        progress['directory_sync_unconfirmed'] = True
    return {'archive_progress': progress} if progress or session.get('history_source_only') else {}


def _reader_archive_instance(session):
    instance = session.get(_LOCAL_ARCHIVE_INSTANCE)
    if not isinstance(instance, str) or not re.fullmatch(r'[a-f0-9]{32}', instance):
        # Older checkpoints have no instance marker. Their first read stays
        # stable across restarts without rewriting the original checkpoint.
        prefix = 'fixed-reader-legacy:' if session.get('history_source_only') is True else 'documentary-reader-legacy:'
        instance = hashlib.sha256((prefix + session['id']).encode()).hexdigest()[:32]
    return instance


def _reader_archive_identity(session):
    if (session is None or
            (session.get('history_source_only') is not True and not session_store.is_documentary(session))):
        return None
    replay = (session.get('war_state') or {}).get('history_replay') or {}
    digest = replay.get('dataset_hash')
    if not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest):
        return None
    return {'instance': _reader_archive_instance(session), 'dataset_hash': digest}


def _require_archive_identity(session, instance, dataset_hash, *, action='翻页'):
    if instance is None and dataset_hash is None:
        return  # Compatibility with older reader clients.
    current = _reader_archive_identity(session)
    if (current is None or (instance is not None and instance != current['instance'])
            or (dataset_hash is not None and dataset_hash != current['dataset_hash'])):
        raise _archive_replaced(action)


def _archive_replaced(action):
    return HTTPException(409, {'code':'archive_identity_changed',
        'message':f'此存档已替换，本次未{action}。请回到资料库重新打开。'})


def _archive_cursor_changed():
    return HTTPException(409, {'code':'archive_cursor_changed',
        'message':'史料帧已变化，请刷新后重试；必须提交当前帧版本'})


def _unreadable_checkpoint(reason):
    return HTTPException(409, {'code':'saved_session_checkpoint_unreadable',
        'message':f'{reason}，原文件仍在，未改动。可恢复原文件后刷新存档列表。'})


class _ArchiveLoad:
    def __init__(self):
        self.lock = threading.Lock()
        self.list_candidate = None

    def __enter__(self):
        self.lock.acquire()
        return self

    def __exit__(self, *_):
        self.lock.release()


def _archive_load_lock(sid):
    # A caller owns a strong reference for its whole wait/read. Idle entries
    # vanish without retaining every filename seen during the process lifetime.
    with _ARCHIVE_LOAD_LOCKS_GUARD:
        lock = _ARCHIVE_LOAD_LOCKS.get(sid)
        if lock is None:
            lock = _ArchiveLoad()
            _ARCHIVE_LOAD_LOCKS[sid] = lock
        return lock


def _discover_reader_archive(sid, *, issues=None, require_storage=False):
    if not re.fullmatch(r'[a-f0-9]{12}', sid):
        return None
    try:
        # The lock covers validation through adoption. A waiting window sees
        # a published snapshot instead of decoding the same checkpoint again.
        with _archive_load_lock(sid) as load:
            with _SESSION_LOCK:
                if sid in _SESSIONS or _registration_reserved(sid):
                    return _SESSIONS.get(sid)
                ignored = _FIXED_DISCOVERY_SKIPS.get(sid)
            stamp = session_store.current_checkpoint_stamp(sid)
            if stamp is None or stamp == ignored:
                return None
            candidate = load.list_candidate
            load.list_candidate = None
            if candidate is None or candidate.get(session_store.CHECKPOINT_STAMP) != stamp:
                candidate = session_store.load_checkpoint(sid, reader_only=True, share_fixed_sources=True)
            with _SESSION_LOCK:
                if sid in _SESSIONS or _registration_reserved(sid):
                    return _SESSIONS.get(sid)
                legacy_draft = (sid in _DEFERRED_FIXED_IDS and candidate is not None
                                and candidate.get('war_state') is None)
                if candidate is None or (_reader_archive_identity(candidate) is None and not legacy_draft):
                    if session_store.checkpoint_unchanged(sid, stamp):
                        _FIXED_DISCOVERY_SKIPS[sid] = stamp
                    return None
                if not session_store.checkpoint_unchanged(sid, candidate.get(session_store.CHECKPOINT_STAMP)):
                    return None
                _FIXED_DISCOVERY_SKIPS.pop(sid, None)
                _SESSIONS[sid] = candidate
                return candidate
    except session_store.CheckpointUnreadable as exc:
        if issues is not None:
            issues[sid + '.json'] = str(exc)
        if require_storage:
            raise _unreadable_checkpoint(str(exc)) from exc
        return None
    except session_store.SessionDirectoryUnavailable:
        # Do not mark unreadable files empty or memoize a temporary read fault.
        # The ordinary lookup still reports an existing disk-only checkpoint.
        return None


def _discover_new_reader_archives(issues):
    try:
        scanned = session_store.list_checkpoint_ids()
    except session_store.SessionDirectoryUnavailable as exc:
        raise _storage_unavailable() from exc
    if scanned is None:
        if _session_directory_was_observed() or _SESSIONS:
            raise _storage_unavailable()
        return None, set(), set()  # First use can create the directory on save.
    ids, filenames, directory_identity = scanned
    _remember_session_directory()
    with _SESSION_LOCK:
        for sid in _FIXED_DISCOVERY_SKIPS.keys() - ids:
            del _FIXED_DISCOVERY_SKIPS[sid]
        _DEFERRED_FIXED_IDS.intersection_update(ids)
        for sid in _DEFERRED_FIXED_ROWS.keys() - _DEFERRED_FIXED_IDS:
            del _DEFERRED_FIXED_ROWS[sid]
        unopened = ids - _SESSIONS.keys() - _FIXED_LAUNCH_CLAIMS.keys() - _DOCUMENTARY_LAUNCH_CLAIMS.keys() - _IMPORT_CLAIMS.keys()
        deferred = unopened & _DEFERRED_FIXED_IDS
        unknown = unopened - deferred
    for sid in sorted(unknown):
        if session_store.checkpoint_prefers_deferred_listing(sid):
            # A peer can publish a large fixed archive after startup. Keep
            # discovery cheap and apply the same per-list validation budget.
            with _SESSION_LOCK:
                if sid not in _SESSIONS and not _registration_reserved(sid):
                    _DEFERRED_FIXED_IDS.add(sid)
                    deferred.add(sid)
        else:
            _discover_reader_archive(sid, issues=issues)
    return directory_identity, deferred, filenames


def _saved_session_row(session):
    return {'session_id': session['id'], 'turn_count': session['turn_count'],
            'scenario': session.get('scenario_input', ''), 'initialized': isinstance(session.get('war_state'), dict),
            'archive_identity': _reader_archive_identity(session), **_archive_progress(session)}


def _read_deferred_fixed_rows(deferred, issues, *, incremental):
    """Only retain validated list metadata until a full archive is opened."""
    if not deferred:
        return [], 0
    reader = _DEFERRED_FIXED_SCAN.acquire(blocking=not incremental)
    rows, remaining, expanded = [], 0, 0
    try:
        for sid in sorted(deferred):
            with _SESSION_LOCK:
                if sid in _SESSIONS or _registration_reserved(sid):
                    continue
                cached = _DEFERRED_FIXED_ROWS.get(sid)
            filename = sid + '.json'
            try:
                stamp = session_store.current_checkpoint_stamp(sid)
                if stamp is None:
                    continue
                if cached is not None and cached[0] == stamp:
                    _, row, reason = cached
                else:
                    if not reader or (incremental and expanded):
                        remaining += 1
                        continue
                    load = _archive_load_lock(sid)
                    if not load.lock.acquire(blocking=not incremental):
                        del load
                        remaining += 1
                        continue
                    try:
                        with _SESSION_LOCK:
                            if sid in _SESSIONS or _registration_reserved(sid):
                                continue
                        expanded += 1
                        try:
                            # Another process can replace the file after the
                            # header probe. The full decoder decides whether
                            # the current checkpoint is a supported reader.
                            saved = session_store.load_checkpoint(sid, reader_only=True, share_fixed_sources=True)
                            row = _saved_session_row(saved) if saved is not None else None
                            # Only a concurrent opener holds this weakly
                            # registered slot alive after the list call.
                            load.list_candidate = saved
                            del saved
                            reason = None
                        except session_store.CheckpointUnreadable as exc:
                            row, reason = None, str(exc)
                        if not session_store.checkpoint_unchanged(sid, stamp):
                            load.list_candidate = None
                            issues[filename] = '读取期间存档已变化，请刷新后再核对'
                            continue
                        with _SESSION_LOCK:
                            if sid in _DEFERRED_FIXED_IDS:
                                _DEFERRED_FIXED_ROWS[sid] = (stamp, row, reason)
                    finally:
                        load.lock.release()
                        del load
                if reason is not None:
                    issues[filename] = reason
                elif row is not None:
                    rows.append(row)
            except session_store.SessionDirectoryUnavailable:
                issues[filename] = '暂时无法读取存档文件，请刷新后再核对'
    finally:
        if reader:
            _DEFERRED_FIXED_SCAN.release()
    return rows, remaining


def _current_saved_archive(sid, *, documentary_lock_held=False):
    known = _SESSIONS.get(sid)
    if known is None:
        known = _discover_reader_archive(sid, require_storage=True)
    if session_store.is_documentary(known):
        return _refresh_documentary_archive(sid, known, lock_held=documentary_lock_held)
    # A discovery waiter may have inherited a session admitted by an earlier
    # request. Recheck the file in case it changed before this window opened.
    return _refresh_fixed_archive(sid, known, require_storage=True)


@contextmanager
def _documentary_reload_guard(sid, *, lock_held):
    if lock_held:
        yield
    elif session_store.fcntl is not None:
        # The writer owns this file's exclusive lock. An unrelated model run
        # can continue while a changed archive is read under a shared lock.
        with _guard_archive_status_read(sid):
            yield
    else:
        if not _OP_LOCK.acquire(blocking=False):
            raise HTTPException(503, {'code':'archive_read_waiting',
                'message':'此存档已变化，暂不能核对最新内容。请稍后重试。'})
        try:
            yield
        finally:
            _OP_LOCK.release()


def _refresh_documentary_archive(sid, cached, *, lock_held=False):
    # The unchanged checkpoint can still be viewed during a write. Once it
    # changes, never return an older registration as if it were current.
    if cached is None:
        return None
    try:
        stamp = session_store.current_checkpoint_stamp(sid)
        if stamp is not None and stamp == cached.get(session_store.CHECKPOINT_STAMP):
            return cached
        with _documentary_reload_guard(sid, lock_held=lock_held):
            current = _SESSIONS.get(sid)
            if current is not cached:
                return current
            stamp = session_store.current_checkpoint_stamp(sid)
            if stamp is not None and stamp == cached.get(session_store.CHECKPOINT_STAMP):
                return cached
            fresh = session_store.load_checkpoint(sid) if stamp is not None else None
            if session_store.current_checkpoint_stamp(sid) != stamp:
                raise _storage_unavailable()
            if fresh is not None and not session_store.is_documentary(fresh):
                raise _archive_replaced('读取讲解')
            with _SESSION_LOCK:
                if _SESSIONS.get(sid) is not cached:
                    return _SESSIONS.get(sid)
                if fresh is None:
                    _SESSIONS.pop(sid, None)
                else:
                    _SESSIONS[sid] = fresh
            return fresh
    except session_store.CheckpointUnreadable as exc:
        raise _unreadable_checkpoint(str(exc)) from exc
    except session_store.SessionDirectoryUnavailable as exc:
        raise _storage_unavailable() from exc


def _refresh_fixed_archive(sid, cached, *, writing=False, require_storage=False, issues=None):
    if cached is None or cached.get('history_source_only') is not True:
        return cached
    try:
        if not writing:
            with _ARCHIVE_ACTIVITY_LOCK:
                active = sid in _ARCHIVE_ACTIVITY
            if active:
                if require_storage and session_store.current_checkpoint_stamp(sid) is None:
                    raise session_store.SessionDirectoryUnavailable('checkpoint is being changed')
                return cached
        stamp = session_store.current_checkpoint_stamp(sid)
        if stamp is not None and stamp == cached.get(session_store.CHECKPOINT_STAMP):
            return cached
        with _archive_load_lock(sid):
            with _SESSION_LOCK, _ARCHIVE_ACTIVITY_LOCK:
                cached = _SESSIONS.get(sid)
                if cached is None or cached.get('history_source_only') is not True:
                    return cached
                active = not writing and sid in _ARCHIVE_ACTIVITY
            stamp = session_store.current_checkpoint_stamp(sid)
            if active:
                if require_storage and stamp is None:
                    raise session_store.SessionDirectoryUnavailable('checkpoint is being changed')
                return cached
            if stamp is not None and stamp == cached.get(session_store.CHECKPOINT_STAMP):
                return cached
            fresh = session_store.load_checkpoint(sid, share_fixed_sources=True) if stamp is not None else None
            with _SESSION_LOCK, _ARCHIVE_ACTIVITY_LOCK:
                current = _SESSIONS.get(sid)
                if current is not cached or (not writing and sid in _ARCHIVE_ACTIVITY):
                    return current
                if session_store.current_checkpoint_stamp(sid) != stamp:
                    raise session_store.SessionDirectoryUnavailable('checkpoint changed during the read')
                if fresh is None:
                    del _SESSIONS[sid]
                else:
                    _SESSIONS[sid] = fresh
                return fresh
    except session_store.CheckpointUnreadable as exc:
        if issues is not None:
            issues[sid + '.json'] = str(exc)
        if writing or require_storage:
            raise _unreadable_checkpoint(str(exc)) from exc
        return None  # Keep the in-memory view without offering it as a verified saved row.
    except session_store.SessionDirectoryUnavailable as exc:
        if writing or require_storage:
            raise _storage_unavailable() from exc
        # A failed per-file list refresh is not a confirmed deletion.
        return cached


def _archive_read_view(session):
    # Fixed-source commits replace their frame and report lists together. Keep
    # their top-level references from one cursor even if a turn commits while
    # a GET snapshot, export, or saved-session row is being formatted.
    return session.copy() if session.get('history_source_only') is True or session_store.is_documentary(session) else session


def _cancel_publish_guard(session):
    if session.get('history_source_only') is True:
        return _ARCHIVE_PUBLISH_LOCKS.for_key(session['id'])
    return _CANCEL_PUBLISH_LOCK


def _current_history_commentary(session):
    """Expose generated text only alongside the exact archived frame it describes."""
    if (session.get('product_mode') != 'analysis' or session.get('history_source_only')
            or session.get('execution_backend') == 'afsim'):
        return None
    replay = (session.get('war_state') or {}).get('history_replay') or {}
    commentary = session.get('history_commentary')
    if not isinstance(commentary, dict) or commentary.get('scope') != 'model_commentary_on_fixed_source_frame':
        return None
    cursor = commentary.get('cursor')
    digest = commentary.get('dataset_hash')
    text = commentary.get('explanation')
    if (type(cursor) is not int or cursor != replay.get('cursor') or cursor != session.get('turn_count')
            or not isinstance(digest, str) or not digest or digest != replay.get('dataset_hash')
            or not documentary_text.has_body(text)):
        return None
    return {'cursor':cursor, 'dataset_hash':digest, 'explanation':text}


def _snapshot(session: dict) -> dict:
    session = _archive_read_view(session)
    commentary = _current_history_commentary(session)
    review_source = documentary_reviews.context(session) if session_store.is_documentary(session) else None
    from gentactix import military_symbols,sustainment,resource_readiness,air_availability
    adj_last = session['adj_last']
    if session['use_adjudicator'] and session['war_state'] and session.get('adj_spec') is None:
        session['adj_spec'] = _effective_spec(session)
    # 🐛 面板补算兜底（与 app.py 同语义）：开关开着但没有裁决结果时
    # （初始化时内核失败、或旧会话恢复），按当前战局补算一次，面板绝不空白。
    if (session["use_adjudicator"] and session["war_state"]
            and (not adj_last or adj_last.get('version') != adjudicator.ADJUDICATOR_VERSION)):
        if session.get("adj_spec") is None:
            session["adj_spec"] = _effective_spec(session)
        # A display refresh must not migrate a saved audit or rewrite an old
        # checkpoint at shutdown. Committed turns persist their own adjudication.
        adj_last = _safe_adjudicate(
            session, session["war_state"], session["time_step"],
            session["turn_count"], dict(session["adj_spec"].explicit), "面板补算")
    spec = session.get("adj_spec")
    history_timeline = history_replay.timeline_context(session['war_state'])
    return {
        "session_id": session["id"],
        **_archive_progress(session),
        'archive_identity': _reader_archive_identity(session),
        "plotting": military_symbols.view(session),
        "sustainment":sustainment.assess(session.get('war_state')),
        "resource_readiness": resource_readiness.assess(session.get('war_state')),
        "aviation_availability":air_availability.view(session.get('war_state')),
        "scenario": session["scenario_input"],
        "turn_count": session["turn_count"],
        "time_step": session["time_step"],
        "branch_origin": copy.deepcopy(session.get('branch_origin')),
        "settings": {
            **({'execution_backend':session.get('execution_backend','narrative'),'product_mode':session['product_mode']}
               if session.get('product_mode') else {'execution_backend':'afsim'} if session.get('execution_backend')=='afsim' else {}),
            "simulation_mode": session.get('simulation_mode', 'open'),
            "mission_id": session.get('mission_id'),
            **({'synthetic_configuration': copy.deepcopy(session['synthetic_configuration'])}
               if session.get('synthetic_configuration') is not None else {}),
            **({'scenario_draft_id':session['scenario_construction']['id']}
               if session.get('scenario_construction') else {}),
            **({'history_source_only': True} if session.get('history_source_only') else {}),
            "use_agent_tools": bool(session.get("use_agent_tools")),
            "persist_roles": session.get("persist_roles") if session.get("persist_roles") is not None else harness_engine.PERSIST_ROLES,
            "agent_mode": session.get("agent_mode", "json"),
            "use_live_intel": bool(session.get("use_live_intel")),
        },
        "war_state": session["war_state"],
        **({'history_commentary': commentary} if commentary is not None else {}),
        **({'history_timeline': history_timeline} if history_timeline is not None else {}),
        **({'afsim': (session.get('war_state') or {}).get('afsim')} if session.get('execution_backend') == 'afsim' else {}),
        "last_war_state": session["last_war_state"],
        "battlefield": battlefield.build_battlefield_view(session["war_state"], adj_last,
            previous=session.get('last_war_state'), trajectory=session.get('trajectory')),
        "history": session["history"],
        "review": {
            "text": session["review_text"],
            "reasoning": session["review_reasoning"],
            "audit": session.get('review_audit'),
            **documentary_receipts.visible_review(session),
            **({'archive_context':review_source} if review_source is not None else {}),
        },
        "chat_messages": documentary_receipts.visible_dialogue(session)
            if session_store.is_documentary(session) else session["chat_messages"],
        "adjudication": {
            "enabled": session["use_adjudicator"],
            "battle_choice": session["battle_choice"],
            "spec": {
                "name": spec.name,
                "summary": spec.summary_line(),
                "source": str(spec.source) if spec.source else None,
                "source_kind": spec.source_kind,
                "time_step_hint": spec.time_step_hint,
                "calibrated": spec.calibrated,
                "validation_status": spec.validation_status,
                "errors": list(spec.errors),
                "warnings": list(spec.warnings),
                "table": adjudication_lib.param_table(spec),
            } if spec else None,
            "last": adj_last,
            "violations": session["adj_violations"],
        },
        "rag": {
            "enabled": session["use_rag"],
            "last": session["rag_last"],
            "corpus": rag.corpus_stats(),
        },
        "integrity": {
            "roster": session["roster_last"],
            "numeric_flags": session["numeric_flags"],
        },
        # 观测透传：finish_reason / turns / steps / tokens / elapsed_ms
        "engine_meta": session.get("engine_last_meta"),
        "causal": {"record_count": len(session.get('trajectory', [])),
                   "latest_trace_id": (session.get('trajectory') or [{}])[-1].get('id'),
                   "runtime": {k: v for k, v in harness_engine.RUNTIME_STATUS.items() if k != 'diagnostic'},
                   "plugins": extensions.registry.describe()},
        "notices": harness_engine.drain_notices(),
    }


# ==========================================
# 🔌 接口
# ==========================================
class CreateSessionRequest(BaseModel):
    scenario: str = Field(min_length=1, max_length=16000)
    time_step: str = "30分钟"
    use_adjudicator: bool = False
    battle: str | None = None
    use_rag: bool = False
    use_live_intel: bool = False
    use_agent_tools: bool = False
    persist_roles: bool | None = None
    agent_mode: str = 'json'
    simulation_mode: str = 'open'
    mission_id: str | None = None
    execution_backend: str = 'narrative'
    synthetic_configuration: dict | None = None
    scenario_draft_id: str | None = None
    product_mode: str | None = Field(default=None,pattern=r'^(analysis|historical|synthetic)$')
    historical_parameters: dict | None = None
    historical_initial_version: str | None = Field(default=None,pattern=r'^\d+\.\d+\.\d+$')
    historical_source_version: str | None = Field(default=None,pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$')
    history_source_only: StrictBool = False


class FixedArchiveLaunchRequest(BaseModel):
    launch_id: str = Field(pattern=r'^[a-f0-9]{32}$')
    battle: str = Field(min_length=1, max_length=400)
    source_version: str | None = Field(default=None, pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$')


class DocumentaryLaunchRequest(CreateSessionRequest):
    launch_id: str = Field(pattern=r'^[a-f0-9]{32}$')


class NextTurnRequest(BaseModel):
    instruction: str = Field(default='', max_length=4000)
    batch_id: str | None = Field(default=None, min_length=1, max_length=96, pattern=r'^[a-zA-Z0-9-]+$')
    expected_turn: int | None = Field(default=None, ge=0, strict=True)
    revision: int | None = Field(default=None, ge=0, strict=True)
    world_version: str | None = None
    expected_archive_instance: str | None = Field(default=None, pattern=r'^[a-f0-9]{32}$')
    expected_dataset_hash: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')
    archive_advance_request_id: str | None = Field(default=None, pattern=r'^[a-f0-9]{32}$')


class DocumentaryAnnotationRequest(BaseModel):
    expected_archive_instance: str | None = Field(default=None, pattern=r'^[a-f0-9]{32}$')
    expected_dataset_hash: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')
    expected_turn: int | None = Field(default=None, ge=0, strict=True)


class ChatRequest(DocumentaryAnnotationRequest):
    message: str = Field(min_length=1, max_length=16000)
    question_request_id: str | None = Field(default=None, pattern=r'^[a-f0-9]{32}$')


class ReviewRequest(DocumentaryAnnotationRequest):
    review_request_id: str | None = Field(default=None, pattern=r'^[a-f0-9]{32}$')


@app.get("/api/health")
def health():
    from tools.afsim.launch import layout, status
    from . import afsim_world
    try:
        afsim_status = status(layout(Path(os.environ.get('GENTACTIX_PROJECT_ROOT', ROOT))))
    except (OSError, RuntimeError, ValueError):
        # Optional component inspection must not take down backend health,
        # and a failed inspection cannot be reported as a missing file.
        afsim_status = {'available': False, 'verified': False, 'missing': [],
                        'errors': [], 'mode': 'unknown', 'runtime_kind': None,
                        'probe_error': True}
    return {
        'afsim': afsim_status,
        'afsim_execution': {'timeout': afsim_world.afsim_timeout_status(),
                            'model_boundaries': dict(afsim_state.MODEL_BOUNDARIES)},
        "status": "ok",
        "engine": "deepseek-harness",
        "profile": "sdk-minimal",
        "model": harness_engine.LLM_MODEL,
        "base_url": harness_engine.LLM_BASE_URL,
        "dsh_home": harness_engine.DSH_HOME,
        "harness_started": harness_engine._harness is not None,
        "model_config": _saved_model_readiness(),
        "adjudicator_version": adjudicator.ADJUDICATOR_VERSION,
        "runtime": {k: v for k, v in harness_engine.RUNTIME_STATUS.items() if k != 'diagnostic'},
        "build": runtime_identity.status(),
        "session_count": len(_SESSIONS),
    }


class LlmConfigRequest(BaseModel):
    base_url: str
    model: str
    api_key: str | None = None
    max_tokens: int = 16384
    context_window: int = 262144
    timeout_seconds: int = 900
    clear_api_key: bool = False
    role_policies: dict | None = None
    max_steps: int = 8
    max_tool_calls: int = 16
    expected_configuration_revision: str | None = Field(default=None, pattern=r'^[a-f0-9]{32}$')


class LlmConnectionTestRequest(BaseModel):
    expected_configuration_revision: str | None = Field(default=None, pattern=r'^[a-f0-9]{32}$')


def _model_configuration_changed():
    return HTTPException(409, {'code': 'llm_config_revision_changed',
                               'message': '其他窗口或后端已更新模型配置。请先读取最新配置。'})


def _require_model_configuration_revision(expected, *, refreshed=False):
    if refreshed or (expected is not None and expected != _MODEL_CONFIG_REVISION):
        raise _model_configuration_changed()


def _model_writer_busy():
    return HTTPException(409, detail='另一进程正在保存模型配置。请等待保存结束后重新读取。')


def _saved_model_readiness():
    """Report whether new work can use the saved configuration, without touching an active model."""
    stamp = llm_settings.configuration_stamp()
    error = harness_engine._LLM_LOAD_ERROR
    if stamp != _MODEL_CONFIG_STAMP:
        _, error = llm_settings.read_snapshot()
        if stamp != llm_settings.configuration_stamp():
            error = '模型配置正在更新。请重新检查运行状态。'
    return {'ready': not bool(error), 'error': error}


def _refresh_model_configuration():
    """Refresh the settings snapshot under both local locks, without saving it."""
    global _MODEL_CONFIG_STAMP, _MODEL_CONFIG_REVISION
    stamp = llm_settings.configuration_stamp()
    if stamp == _MODEL_CONFIG_STAMP:
        return False
    saved, error = llm_settings.read_snapshot()
    if stamp != llm_settings.configuration_stamp():
        raise llm_settings.ConfigBusy
    # A failed publish can create a key before discovering that the unchanged
    # vault is still unreadable. Do not invalidate the user's current draft.
    if (stamp and _MODEL_CONFIG_STAMP and stamp[0] == _MODEL_CONFIG_STAMP[0]
            and error and error == harness_engine._LLM_LOAD_ERROR):
        _MODEL_CONFIG_STAMP = stamp
        llm_settings.LOAD_ERROR = error
        return False
    llm_settings.activate(harness_engine, saved or harness_engine._LLM_DEFAULT_SETTINGS, load_error=error)
    llm_settings.LOAD_ERROR = error
    _MODEL_CONFIG_STAMP = stamp
    _MODEL_CONFIG_REVISION = uuid.uuid4().hex
    return True


def _refresh_documentary_model():
    """Adopt the current saved settings before generating new public-source text."""
    with _MODEL_CONFIG_LOCK:
        try:
            _refresh_model_configuration()
        except llm_settings.ConfigBusy as exc:
            raise _model_writer_busy() from exc
        if harness_engine._LLM_LOAD_ERROR:
            raise HTTPException(503, 'DSH 模型配置无法读取，未调用模型。请修正模型配置，或选择仅浏览固定史料。')


def _local_settings_origin(request):
    origin = request.headers.get('origin')
    from urllib.parse import urlsplit
    if origin and origin != 'null' and urlsplit(origin).hostname not in ('localhost', '127.0.0.1', '[::1]', '::1'):
        raise HTTPException(status_code=403, detail='模型配置仅允许本机界面修改')


@app.get('/api/llm/config')
def get_llm_config():
    with _MODEL_CONFIG_LOCK:
        if _MODEL_CONFIG_STAMP != llm_settings.configuration_stamp():
            if not _OP_LOCK.acquire(blocking=False):
                raise HTTPException(409, detail='模型正在工作。结束后再读取最新模型配置。')
            try:
                _refresh_model_configuration()
            except llm_settings.ConfigBusy as exc:
                raise _model_writer_busy() from exc
            finally:
                _OP_LOCK.release()
        return {**llm_settings.current(harness_engine), 'configuration_revision': _MODEL_CONFIG_REVISION}


@app.put('/api/llm/config')
def put_llm_config(req: LlmConfigRequest, request: Request):
    global _MODEL_CONFIG_REVISION, _MODEL_CONFIG_STAMP
    _local_settings_origin(request)
    if not _OP_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail='模型正在工作，请完成或取消当前操作后再修改配置')
    try:
        with _MODEL_CONFIG_LOCK, llm_settings.config_writer():
            refreshed = _refresh_model_configuration()
            _require_model_configuration_revision(req.expected_configuration_revision, refreshed=refreshed)
            value = req.model_dump(exclude={'expected_configuration_revision'})
            result = llm_settings.apply(harness_engine, value)
            _MODEL_CONFIG_STAMP = llm_settings.configuration_stamp()
            _MODEL_CONFIG_REVISION = uuid.uuid4().hex
            return {**result, 'configuration_revision': _MODEL_CONFIG_REVISION}
    except llm_settings.ConfigBusy as exc:
        raise _model_writer_busy() from exc
    except llm_settings.ConfigWriteError as exc:
        raise HTTPException(503, {'code':'llm_config_write_rejected','message':str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        _OP_LOCK.release()


def _probe_llm_connection():
    from .llm_transport import model_catalog_status
    # Do not probe a default endpoint when the stored model configuration failed to load.
    catalog = 'unavailable'
    if not harness_engine._LLM_LOAD_ERROR:
        catalog = model_catalog_status(harness_engine.LLM_BASE_URL, harness_engine.LLM_MODEL, harness_engine.LLM_API_KEY)
    if catalog == 'not_listed':
        raise HTTPException(status_code=502, detail='服务的模型清单未列出当前模型 ID。请核对服务实际提供的模型，避免由默认模型代答。')
    try:
        result = harness_engine._run_brain('连接测试：不要调用工具，只回复JSON {"status":"ok"}。', None, role='connection-test')
        answer = harness_engine.parse_json_object(result.final_response)
        if answer.get('status') != 'ok':
            raise ValueError('模型未返回预期测试结果')
        return {'ok': True, 'model': harness_engine.LLM_MODEL, 'transport': 'DSH', 'finish_reason': result.finish_reason,
                'model_catalog_status': catalog}
    except harness_engine.HarnessRunError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception:
        raise HTTPException(status_code=502, detail='DSH连接测试失败，请检查接口、模型ID、密钥和服务状态；配置已保留')


@app.post('/api/llm/test')
@_serialized
def test_llm_config(request: Request, selection: LlmConnectionTestRequest | None = None):
    _local_settings_origin(request)
    # The operation lock serializes saves on this backend. A peer may save
    # to the shared vault while the provider is still responding.
    with _MODEL_CONFIG_LOCK:
        try:
            refreshed = _refresh_model_configuration()
        except llm_settings.ConfigBusy as exc:
            raise _model_writer_busy() from exc
        _require_model_configuration_revision(selection.expected_configuration_revision if selection else None, refreshed=refreshed)
        tested_stamp, tested_revision = _MODEL_CONFIG_STAMP, _MODEL_CONFIG_REVISION

    def require_current_result():
        if llm_settings.configuration_stamp() != tested_stamp:
            raise _model_configuration_changed()

    try:
        result = _probe_llm_connection()
    except HTTPException:
        require_current_result()
        raise
    require_current_result()
    return {**result, 'configuration_revision': tested_revision}


@app.get('/api/sessions')
def list_sessions(request: Request):
    if _STARTUP_STORAGE_PENDING:
        _restore_startup_sessions(retry=True)
    issues = {}
    directory_identity, deferred, filenames = _discover_new_reader_archives(issues)
    summaries, remaining = _read_deferred_fixed_rows(
        deferred, issues, incremental=request.headers.get('X-GenTactix-Session-List') == 'incremental')
    rows = []
    with _SESSION_LOCK:
        cached_sessions = list(_SESSIONS.values())
    for saved in cached_sessions:
        sid = saved['id']
        if session_store.is_documentary(saved):
            try:
                item = _refresh_documentary_archive(sid, saved)
            except HTTPException as exc:
                detail = exc.detail
                issues[sid + '.json'] = detail.get('message', '无法核对讲解存档') if isinstance(detail, dict) else str(detail)
                continue
        else:
            item = _refresh_fixed_archive(sid, saved, issues=issues)
        if item is not None:
            rows.append(_saved_session_row(_archive_read_view(item)))
    if directory_identity is not None:
        try:
            session_store.require_same_session_directory(directory_identity)
        except session_store.SessionDirectoryUnavailable as exc:
            raise _storage_unavailable() from exc
    restored_ids = {row['session_id'] for row in rows}
    rows.extend(row for row in summaries if row['session_id'] not in restored_ids)
    restored = {row['session_id'] + '.json' for row in rows}
    # Only use a successful scan of the same directory to clear a warning.
    # Startup can reject JSON with a noncanonical filename as well as a checkpoint ID.
    startup_errors = [filename for filename in _STARTUP_RESTORE_ERRORS
                      if filename in filenames and filename not in restored]
    return {'sessions': rows,
            'startup_restore_errors': startup_errors,
            'startup_restore_reasons': {filename: _STARTUP_RESTORE_REASONS[filename] for filename in startup_errors
                                        if filename in _STARTUP_RESTORE_REASONS},
            'checkpoint_issues': dict(sorted(issues.items())), 'remaining_restore_count': remaining}


@app.post('/api/sessions/checkpoint')
@_serialized
def checkpoint_sessions():
    with _SESSION_LOCK:
        sessions = list(_SESSIONS.values())
    claimed = _CHECKPOINT_SCOPE.archives
    for session in sessions:
        _claim_archive(session['id'], claimed)
    try:
        _flush_editable_checkpoints(sessions)
    except OSError as exc:
        raise HTTPException(503, {'code':'checkpoint_storage_unavailable',
            'message':'本机存档未全部保存，请检查原存档目录、写入权限和剩余空间，恢复后重试。'}) from exc
    return {'ok': True, 'sessions': len(_SESSIONS), 'build': runtime_identity.status()}


_IMPORT_TEXT_LIMIT = 64 * 1024 * 1024
_LOCAL_IMPORT_RECEIPT = '_local_import_receipt'


def _check_import_text(raw):
    if (not isinstance(raw, str) or len(raw) > _IMPORT_TEXT_LIMIT
            or (not raw.isascii() and len(raw) * 4 > _IMPORT_TEXT_LIMIT
                and len(raw.encode('utf-8')) > _IMPORT_TEXT_LIMIT)):
        raise ValueError('导入JSON必须是64 MiB以内的原始文本')


def _parse_import_json(raw):
    _check_import_text(raw)
    return json.loads(raw)


def _import_file_fingerprints(payload):
    # Text requests already carry the exact bytes selected in the dialog.
    # Hash the two parts separately so a legacy export cannot be paired with
    # a different snapshot when replaying an acknowledgement.
    files = (payload.get('document_json'), payload.get('snapshot_json'))
    fingerprints = []
    try:
        for index, raw in enumerate(files):
            if index == 1 and raw is None:
                fingerprints.append(None)
                continue
            if not isinstance(raw, str) or len(raw) > _IMPORT_TEXT_LIMIT:
                raise ValueError('invalid import text')
            encoded = raw.encode('utf-8')
            if len(encoded) > _IMPORT_TEXT_LIMIT:
                raise ValueError('invalid import text size')
            fingerprints.append(hashlib.sha256(encoded).hexdigest())
            del encoded
    except (ValueError, UnicodeError) as exc:
        raise HTTPException(422, '导入校验必须关联有效的原始文件文本') from exc
    return fingerprints


def _import_receipt(payload):
    token = payload.get('import_request_id')
    if token is None:
        return None
    if not isinstance(token, str) or not re.fullmatch(r'[a-f0-9]{32}', token):
        raise HTTPException(422, '导入请求标识无效')
    return {'id': token, 'fingerprints': _import_file_fingerprints(payload)}


def _check_legacy_import_pair(document, snapshot):
    """Compare shared fields before joining an unversioned export to its snapshot."""
    def mismatch(field):
        raise HTTPException(422, {'code':'legacy_import_pair_mismatch',
            'message':f'旧版导出和配套快照的{field}不匹配，未保存。请选择同一次保存的原会话快照。'})

    if 'session_id' in document and document['session_id'] != snapshot['session_id']:
        mismatch('存档编号')
    if 'turn_count' in snapshot:
        position = snapshot['turn_count']
        if type(position) is not int or position < 0:
            mismatch('保存回合格式')
        if position != document.get('turn_count', 0):
            mismatch('保存回合')
    if 'war_state' in snapshot and (not isinstance(snapshot['war_state'], dict)
                                    or snapshot['war_state'] != document.get('war_state')):
        mismatch('档案内容')
    # The oldest exports did not have an ID, and some retained companions
    # have only the rule metadata. A matching turn alone cannot establish
    # that they came from the same archive.
    return 'session_id' in document or 'war_state' in snapshot


def _prepare_import(payload: dict, *, warnings: list[str] | None = None):
    """One authoritative validator for read-only preview and confirmed restore."""
    owns_document = 'document_json' in payload
    if owns_document:
        try:
            payload={'export':_parse_import_json(payload['document_json']),**({'snapshot':_parse_import_json(payload['snapshot_json'])}
                if payload.get('snapshot_json') is not None else {})}
        except (ValueError,TypeError,RecursionError) as exc:
            raise HTTPException(422,'无法解析原始战局JSON：'+str(exc)) from exc
    document = payload.get('export', payload)
    if not isinstance(document, dict):
        raise HTTPException(status_code=422, detail='导出文件必须是JSON对象')
    from . import checkpoint_codec
    backup_format = document.get('format')
    portable = backup_format in (checkpoint_codec.V1, checkpoint_codec.V2)
    if portable:
        decode = checkpoint_codec.decode_owned_export if owns_document else checkpoint_codec.decode
        try:data=decode(document)
        except (ValueError,TypeError,KeyError,RecursionError) as exc:raise HTTPException(422,'无法恢复完整存档：'+str(exc)) from exc
    elif 'format' in document:
        # Legacy exports omit the key. A tagged file may duplicate legacy
        # fields, but restoring from those alone could silently discard data.
        if backup_format == checkpoint_codec.ARCHIVE_V3:
            raise HTTPException(422, {'code':'import_local_checkpoint_not_portable',
                'message':'这是本机检查点，不能作为备份直接导入。请在原程序打开该档案，选择「导出紧凑史料存档」或「导出战局」，再选择导出的文件。'})
        raise HTTPException(422, {'code':'import_format_unsupported',
            'message':'当前版本不支持此备份格式。请选择兼容的备份，或在生成该文件的程序中打开并重新导出。'})
    else:
        snapshot = payload.get('snapshot') or {}
        if not isinstance(snapshot, dict) or not snapshot.get('session_id') or not snapshot.get('scenario') or not snapshot.get('time_step'):
            raise HTTPException(status_code=422, detail='旧版导出还需要原会话快照，不能猜测场景与规则配置')
        if any(not isinstance(snapshot.get(key, {}), dict) for key in ('adjudication', 'rag')) or not isinstance(document.get('review', {}), dict):
            raise HTTPException(status_code=422, detail='旧版快照的裁决、检索与复盘字段必须是对象')
        if not _check_legacy_import_pair(document, snapshot) and warnings is not None:
            warnings.append('旧版文件没有可对照的存档编号或完整内容，无法核对两份文件是否配套。请确认这是同一次保存的原会话快照。')
        data = _new_session(snapshot['scenario'], snapshot['time_step'],
            snapshot.get('adjudication', {}).get('enabled', False),
            snapshot.get('adjudication', {}).get('battle_choice'),
            snapshot.get('rag', {}).get('enabled', False), False)
        data.update(id=snapshot['session_id'], scenario_input=snapshot['scenario'],
            war_state=document.get('war_state'), last_war_state=snapshot.get('last_war_state'),
            turn_count=document.get('turn_count', 0), history=document.get('history_logs', []),
            chat_messages=document.get('chat_messages', []), trajectory=document.get('trajectory', []),
            causal_analysis=document.get('causal_analysis'), counterfactuals=document.get('counterfactuals', []),
            review_text=document.get('review', {}).get('conclusion'),
            review_reasoning=document.get('review', {}).get('reasoning'))
    if (not isinstance(data, dict) or not isinstance(data.get('id'), str)
            or not re.fullmatch(r'[a-f0-9]{12}', data['id'])):
        raise HTTPException(status_code=422, detail='会话ID不合法')
    if not isinstance(data.get('war_state'), dict) or not isinstance(data.get('history'), list):
        raise HTTPException(status_code=422, detail='缺少完整战局或战报')
    try:
        sim_clock.duration_seconds(data.get('time_step'))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    restored = _new_session(data.get('scenario_input', ''), data['time_step'],
        data.get('use_adjudicator', False), data.get('battle_choice'), data.get('use_rag', False),
        data.get('use_live_intel', False))
    # A portable decoder owns the result, and only new local defaults are
    # added here. Legacy adapters can still borrow nested input references.
    restored.update(data if portable else copy.deepcopy(data))
    # A portable document cannot grant itself a receipt on this installation.
    restored.pop(_LOCAL_IMPORT_RECEIPT, None)
    restored.pop(_LOCAL_ARCHIVE_INSTANCE, None)
    restored.pop(_LOCAL_FIXED_LAUNCH, None)
    restored.pop(_LOCAL_DOCUMENTARY_LAUNCH, None)
    restored.pop(session_store.CHECKPOINT_STAMP, None)
    restored.pop(session_store.ARCHIVE_DIRECTORY_UNCONFIRMED, None)
    restored.update(adj_spec=None, active_observer=None, progress=None, cancel_requested=False)
    try:
        session_store.validate(restored, json_checked=portable and owns_document)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if (restored.get('product_mode') == 'analysis' and restored.get('simulation_mode') == 'replay'
            and restored.get('execution_backend', 'narrative') == 'narrative'
            and not restored.get('history_source_only') and 'history_commentary' in restored
            and _current_history_commentary(restored) is None):
        raise HTTPException(422, '讲解记录与封存史料条目不一致，无法完整恢复。请使用原始导出文件。')
    if session_store.is_documentary(restored) and next(documentary_receipts.unmatched_question_contexts(restored), None) is not None:
        raise HTTPException(422, '史料问答与所属档案条目不一致，无法完整恢复。请使用原始导出文件。')
    return restored


def _checkpoint_entry_exists(session_id):
    # Even an unreadable file or dangling link occupies this name.
    try:
        (session_store.directory() / (session_id + '.json')).lstat()
    except FileNotFoundError:
        return False
    return True


def _preview_import_conflict(sid):
    # Preview must not evict or load a session. A different process may
    # have deleted a pinned reader since this worker last displayed it.
    with _SESSION_LOCK:
        cached = _SESSIONS.get(sid)
        if (_registration_reserved(sid) or sid in _ARCHIVE_DELETIONS
                or (cached is not None and not _is_pinned_import_archive(cached))):
            return True, False
        known_library = bool(_SESSIONS) or _session_directory_was_observed()
    try:
        exists = _checkpoint_entry_exists(sid)
        if not exists and known_library:
            # A missing mount cannot establish that the archive was removed.
            exists = session_store.current_checkpoint_stamp(sid) is not None
    except (OSError, session_store.SessionDirectoryUnavailable) as exc:
        raise _storage_unavailable() from exc
    return exists, exists and cached is None


@app.post('/api/sessions/import/preview')
def preview_import_session(payload: dict):
    # Preview is read-only. A superseded upload must not block a newer
    # preview or a model operation. Confirmation rechecks disk conflicts.
    request_id = payload.get('preview_request_id')
    if request_id is not None and (not isinstance(request_id, str) or not re.fullmatch(r'[a-f0-9]{32}', request_id)):
        raise HTTPException(422, '导入校验请求标识无效')
    warnings = ['导入只恢复文件中的战局、命令与轨迹引用；不会覆盖已有同 ID 战局。']
    restored = _prepare_import(payload, warnings=warnings)
    binding = {'preview_binding': {'request_id': request_id, 'file_fingerprints': _import_file_fingerprints(payload)}} if request_id else {}
    cs = restored.get('command_state') or {}
    if cs.get('unit_agents'):
        warnings.append('DSH 原生会话日志不包含在 JSON 中；须保留原运行时日志。日志缺失时会明确拒绝续算，可手动重建单位 Agent。')
    world = restored['war_state']
    replay_record = world.get('history_replay')
    archival_preview = {}
    if replay_record:
        reader = 'dsh'
        if restored.get('history_source_only'):
            reader = 'source_only'
        elif restored.get('execution_backend') == 'afsim':
            reader = 'afsim'
        archival_preview['historical_replay'] = {
            'profile_version': (world.get('historical_initial') or {}).get('version'),
            'dataset_hash': replay_record['dataset_hash'],
            'cursor': replay_record['cursor'],
            'total': replay_record['total'],
            'date_label': replay_record['event']['date_label'],
            'reader': reader,
        }
        if session_store.is_documentary(restored):
            # Legacy narrative replays without a pinned archive do not acquire
            # a local registration that can safely be reopened by receipt.
            archival_preview['historical_replay']['durable_import_receipt'] = True
    conflict, disk_only = _preview_import_conflict(restored['id'])
    return {'session_id': restored['id'], 'scenario': restored['scenario_input'],
        'turn_count': restored['turn_count'], 'time_step': restored['time_step'],
        'simulation_mode': restored.get('simulation_mode', 'open'),
        'unit_count': sum(len(world.get(key, [])) for key in ('red_units', 'blue_units')),
        'order_count': len(cs.get('orders', [])), 'agent_count': len(cs.get('unit_agents', [])),
        'conflict': conflict, 'disk_only_conflict': disk_only,
        'warnings': warnings, **archival_preview, **binding}


def _import_receipt_owner_locked(receipt):
    if not receipt:
        return None
    for existing in list(_SESSIONS.values()):
        prior = existing.get(_LOCAL_IMPORT_RECEIPT)
        if isinstance(prior, dict) and prior.get('id') == receipt['id']:
            return existing
    return None


def _import_response(session):
    result = {'session_id': session['id'], 'turn_count': session['turn_count']}
    archive = _reader_archive_identity(session)
    if archive is not None:
        result['archive_identity'] = archive
        receipt = session.get(_LOCAL_IMPORT_RECEIPT)
        receipt_id = receipt.get('id') if isinstance(receipt, dict) else None
        if isinstance(receipt_id, str) and re.fullmatch(r'[a-f0-9]{32}', receipt_id):
            result['import_request_id'] = receipt_id
    return result


def _import_replay(owner, receipt):
    if owner is None:
        return None
    if owner[_LOCAL_IMPORT_RECEIPT] != receipt:
        raise HTTPException(409, '此导入请求已关联另一份文件。请重新选择文件并核对预览。')
    return _import_response(owner)


def _is_pinned_import_archive(session):
    return bool(session and (session.get('history_source_only') is True or session_store.is_documentary(session)))


def _commit_import(restored, receipt):
    if restored is not None:
        session_store.share_reader_sources(restored)
    sid = restored['id'] if restored is not None else None
    archive_import = _is_pinned_import_archive(restored)
    receipt_lock = _IMPORT_RECEIPTS.for_key(receipt['id']) if receipt else nullcontext()
    target_lock = _IMPORT_TARGETS.for_key(sid) if sid is not None else nullcontext()
    conflict = {'code':'import_target_exists', 'message':'会话已存在，导入不会覆盖现有战局或磁盘存档'}
    # A duplicate confirmation can wait for its original receipt without
    # holding the library lock or delaying another file's import.
    with receipt_lock, target_lock:
        with _SESSION_LOCK:
            replay = _import_replay(_import_receipt_owner_locked(receipt), receipt)
            if replay is not None or sid is None:
                return replay
            if sid in _SESSIONS or _registration_reserved(sid):
                raise HTTPException(409, conflict)
            _IMPORT_CLAIMS[sid] = receipt
        try:
            with _archive_write_access(sid, action='导入史料' if archive_import else '导入', create=True):
                # Recheck disk under the same cross-process guard used by
                # readers and deletes. Never replace an unregistered file.
                try:
                    exists = _checkpoint_entry_exists(sid)
                except OSError as exc:
                    if archive_import:
                        raise _archive_import_storage_error(sid, exc) from exc
                    raise
                if exists:
                    raise HTTPException(409, conflict)
                if receipt:
                    restored[_LOCAL_IMPORT_RECEIPT] = receipt
                if archive_import:
                    restored[_LOCAL_ARCHIVE_INSTANCE] = uuid.uuid4().hex
                try:
                    session_store.save(restored)
                except OSError as exc:
                    if archive_import:
                        raise _archive_import_storage_error(sid, exc) from exc
                    raise HTTPException(500, '无法写入本机存档，导入未完成。请检查存储空间和目录权限后重试。') from exc
                with _SESSION_LOCK:
                    _SESSIONS[sid] = restored
                return _import_response(restored)
        finally:
            with _SESSION_LOCK:
                _IMPORT_CLAIMS.pop(sid, None)


@_serialized(checkpoint=False)
def _commit_nonreader_import(restored, receipt):
    return _commit_import(restored, receipt)


@app.post('/api/sessions/import')
def import_session(payload: dict):
    """Restore an explicitly confirmed export; preview never writes a checkpoint."""
    receipt = _import_receipt(payload)
    if 'expected_preview_fingerprints' in payload:
        actual = receipt['fingerprints'] if receipt else _import_file_fingerprints(payload)
        if payload['expected_preview_fingerprints'] != actual:
            raise HTTPException(409, {'code':'import_preview_changed',
                'message':'待导入文件与已校验预览不一致，未保存。请重新校验当前文件。'})
    if receipt:
        with _SESSION_LOCK:
            owner = _import_receipt_owner_locked(receipt)
        if _is_pinned_import_archive(owner):
            _current_saved_archive(owner['id'])
            with _SESSION_LOCK:
                owner = _import_receipt_owner_locked(receipt)
                if _is_pinned_import_archive(owner):
                    return _import_replay(owner, receipt)
        if owner is not None:
            replay = _commit_nonreader_import(None, receipt)
            if replay is not None:
                return replay
    restored = _prepare_import(payload)
    if _is_pinned_import_archive(restored):
        # A validated, sealed archive imports saved content. It does not
        # generate commentary, so an independent model request need not block it.
        if receipt or _is_pinned_import_archive(_SESSIONS.get(restored['id'])):
            _current_saved_archive(restored['id'])
        try:
            return _commit_import(restored, receipt)
        except HTTPException as exc:
            if (receipt and isinstance(exc.detail, dict) and exc.detail.get('code') in (
                    'import_storage_full', 'import_storage_not_writable', 'import_storage_write_failed')):
                raise HTTPException(exc.status_code, {**exc.detail, 'import_request_id':receipt['id']},
                                    headers={**(exc.headers or {}), 'Cache-Control':'no-store'}) from exc
            raise
    return _commit_nonreader_import(restored, receipt)


def _known_import_receipt_status(session_id, request_id):
    # Resolve the local checkpoint, never requiring another portable upload
    # or treating an unrelated registration under the same ID as this import.
    _current_saved_archive(session_id)
    with _SESSION_LOCK:
        owner = _import_receipt_owner_locked({'id': request_id})
        pending_id = next((sid for sid, claim in _IMPORT_CLAIMS.items()
                           if claim is not None and claim['id'] == request_id), None)
        if owner is not None and owner['id'] == session_id:
            return {'state': 'ready', 'receipt': _import_response(owner)}
        if owner is None and pending_id == session_id:
            return {'state': 'pending'}
        if owner is not None or pending_id is not None or session_id in _SESSIONS or session_id in _IMPORT_CLAIMS:
            raise HTTPException(409, {'code':'import_receipt_conflict',
                'message':'此导入请求不对应当前存档。未打开或覆盖任何存档。'})
    return None


@app.get('/api/sessions/import/receipts/{session_id}/{request_id}')
def import_receipt_status(session_id: str = PathParam(pattern=r'^[a-f0-9]{12}$'),
                          request_id: str = PathParam(pattern=r'^[a-f0-9]{32}$')):
    result = _read_archive_registration_status(session_id, lambda: _known_import_receipt_status(session_id, request_id))
    return JSONResponse({'request_id': request_id, 'session_id': session_id, **result},
                        headers={'Cache-Control':'no-store'})


@app.get("/api/battles")
def battles():
    # 结构化列表：前端下拉框需要每场战役的建议回合跨度（time_step 提示）
    return {"battles": adjudication_lib.list_battle_details()}


@app.get('/api/missions')
def mission_catalog():
    return {'missions': [{k: v for k, v in m.items() if k != 'initial_state'} for m in missions.catalog(include_combined=True)]}


@app.get('/api/historical-initial')
def historical_initial_preview(battle: str,version: str | None=None):
    from gentactix import historical_initial
    row = next((r for r in historical_initial.catalog() if r['battle'] == battle), None)
    if row is None:
        raise HTTPException(404, '未知战役')
    if row['status'] == 'not_profiled':
        return {'battle': battle, 'status': 'not_profiled', 'initial': None, 'readiness': None}
    try:
        world = historical_initial.initial(battle,version=version)
        readiness = historical_initial.readiness(world)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {'battle': battle, 'status': 'partial', 'initial': world['historical_initial'], 'readiness': readiness,
            'versions':historical_initial.versions(battle)}


@app.get('/api/history-archives')
def historical_archive_inventory(battle: str):
    try:
        inventory = history_replay.sealed_version_inventory(battle)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if inventory is None:
        raise HTTPException(404, '未知战役')
    return inventory


@app.get('/api/history-archives/comparison')
def historical_archive_comparison(
    battle: str, bound_version: str = Query(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$'),
    window_id: str | None = Query(default=None, pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$'),
    window_version: str | None = Query(default=None, pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$'),
):
    from gentactix.historical_version_review import sealed_comparison

    try:
        comparison = sealed_comparison(battle, bound_version, window_id=window_id, window_version=window_version)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if comparison is None:
        raise HTTPException(404, '未知战役')
    return comparison


@app.get('/api/history-archives/window-entry/{entry_number}')
def historical_archive_window_entry(
    entry_number: int = PathParam(ge=1),
    window_id: str = Query(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$'),
    window_version: str = Query(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$'),
    source_version: str = Query(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$'),
    source_pack_hash: str = Query(pattern=r'^[a-f0-9]{64}$'),
):
    from gentactix.historical_version_review import sealed_window_entry

    try:
        result = sealed_window_entry(window_id, window_version, source_version, source_pack_hash, entry_number)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(409, '暂不能读取该窗口的封存条目，请重新核对版本') from exc
    if result is None:
        raise HTTPException(404, '该条目不在当前窗口的绑定阶段')
    return result


@app.get('/api/history-archives/window-shared-document/{entry_number}')
def historical_archive_window_shared_document(
    entry_number: int = PathParam(ge=1),
    window_id: str = Query(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$'),
    window_version: str = Query(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$'),
    source_version: str = Query(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$'),
    source_pack_hash: str = Query(pattern=r'^[a-f0-9]{64}$'),
    document_id: str = Query(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$'),
):
    from gentactix.historical_version_review import sealed_window_shared_document

    try:
        result = sealed_window_shared_document(window_id, window_version, source_version, source_pack_hash,
                                               entry_number, document_id)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(409, '暂不能读取新版共引文书，请重新核对版本') from exc
    if result is None:
        raise HTTPException(404, '该条号和文书编号不在当前窗口的新版对照中')
    return result


@app.get('/api/missions/{mission_id}/configuration')
def synthetic_configuration(mission_id: str):
    from gentactix import combined_arms
    try:
        return combined_arms.configuration(mission_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/corpus")
def corpus():
    return rag.corpus_stats()


def _require_definition_executor(definition, backend):
    from gentactix import movement_feedback
    if movement_feedback.continuous({'mission': {'definition': definition}}):
        movement_feedback.require_executor(missions.from_definition(definition), backend=backend)


def _build_session(req: CreateSessionRequest):
    if not req.scenario.strip():
        raise HTTPException(status_code=422, detail="场景描述不能为空")
    if req.historical_initial_version is not None and (req.product_mode!='historical' or req.simulation_mode!='open' or req.historical_parameters is None):
        raise HTTPException(422,'历史初态版本仅用于附带完整计算参数的历史战局；回溯版本使用historical_source_version')
    try:
        sim_clock.duration_seconds(req.time_step)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if req.agent_mode not in ('json', 'native'):
        raise HTTPException(status_code=422, detail='agent_mode必须为json或native')
    if req.simulation_mode not in ('open', 'replay'):
        raise HTTPException(status_code=422, detail='模式必须为open或replay')
    if req.execution_backend not in ('narrative', 'afsim'):
        raise HTTPException(status_code=422, detail='执行后端必须为narrative或afsim')
    if req.product_mode:
        if (req.product_mode=='analysis') != (req.simulation_mode=='replay'):
            raise HTTPException(422,'回溯分析使用史料重现；历史战局推演和合成演习使用开放推演')
        if req.product_mode=='synthetic' and not req.mission_id and not req.scenario_draft_id:
            raise HTTPException(422,'合成演习需要选择并验证初态配置')
    if req.historical_source_version is not None and req.product_mode!='analysis':
        raise HTTPException(422,'historical_source_version仅适用于回溯资料；开放推演版本由已验证草稿固定')
    if req.history_source_only:
        if req.product_mode != 'analysis' or req.simulation_mode != 'replay' or req.execution_backend != 'narrative':
            raise HTTPException(422, '纯史料浏览仅适用于未启用AFSIM的历史回溯')
        req.use_agent_tools = req.use_live_intel = req.persist_roles = False
    elif req.product_mode == 'analysis' and req.execution_backend == 'narrative' and harness_engine._LLM_LOAD_ERROR:
        raise HTTPException(503, 'DSH 模型配置无法读取，未创建讲解会话。请修正模型配置，或选择仅浏览固定史料。')
    historical_definition = None
    construction = None
    if req.product_mode=='synthetic' and req.scenario_draft_id:
        from . import scenario_builder
        from gentactix import synthetic_history
        try:
            candidate=scenario_builder.load(req.scenario_draft_id)
            if candidate.get('kind')=='historical_synthetic':
                if (candidate.get('execution_backend')!=req.execution_backend or req.historical_parameters is not None
                        or candidate.get('construction',{}).get('source')!='dsh_native_skill'):
                    raise ValueError('合成派生的执行引擎或已验证输入不一致')
                config=req.synthetic_configuration if req.synthetic_configuration is not None else candidate['configuration']
                if config!=candidate['configuration']:raise ValueError('合成配置已编辑，请重新装载验证')
                historical_definition=synthetic_history.definition(candidate['historical_base'],config)
                if (missions.digest(historical_definition)!=candidate['definition_hash']
                        or historical_definition['id']!=candidate['mission_id']
                        or req.battle!=historical_definition['battle']
                        or req.mission_id and req.mission_id!=candidate['mission_id']):
                    raise ValueError('合成派生与所选战役或冻结基线不一致')
                if ('time_step' in req.model_fields_set and sim_clock.duration_seconds(req.time_step)
                        !=sim_clock.duration_seconds(historical_definition['time_step'])):
                    raise ValueError('回合跨度与源历史配置不一致，请重新验证基础')
                construction=candidate;req.synthetic_configuration=config;req.mission_id=historical_definition['id']
        except (ValueError,KeyError,TypeError) as exc:
            raise HTTPException(422,str(exc)) from exc
    if req.product_mode == 'historical' and req.historical_parameters is None:
        raise HTTPException(422, '历史战局需要具名历史单位与阶段计算参数；不能使用教学代表编组或未绑定的模型初态')
    if req.historical_parameters is not None:
        if (req.product_mode != 'historical' or req.simulation_mode != 'open' or req.mission_id
                or req.synthetic_configuration is not None):
            raise HTTPException(422, '历史参数化初态须使用历史战局开放推演，不能混入教学草稿或回溯帧')
        from gentactix import historical_initial, historical_operations
        try:
            if req.scenario_draft_id:
                from . import scenario_builder
                construction = scenario_builder.load(req.scenario_draft_id)
                if (construction.get('kind') != 'historical_operation'
                        or construction.get('construction', {}).get('source') != 'dsh_native_skill'):
                    raise ValueError('历史战局不能使用教学草稿；需要具名单位DSH skill配置')
                if construction.get('execution_backend') != req.execution_backend:
                    raise ValueError('执行引擎已更改，请重新验证当前历史配置')
                if construction['initial']['definition']['battle'] != req.battle:
                    raise ValueError('历史草稿与所选战役不一致')
                if missions.digest(canonical_numbers(construction['parameters'])) != missions.digest(canonical_numbers(req.historical_parameters)):
                    raise ValueError('历史参数已修改，请重新装载验证')
                initial = construction['initial']
                if req.historical_initial_version is not None and req.historical_initial_version!=initial['version']:
                    raise ValueError('所选历史初态版本与冻结配置草稿不一致')
            else:
                initial = historical_initial.initial(req.battle, req.historical_parameters.get('phase_id'),version=req.historical_initial_version)['historical_initial']
            if construction is not None:
                # The browser's JSON numbers may lose a trailing .0. Reuse the
                # exact verified server draft after semantic/type-safe equality;
                # never persist a transport-rewritten source digest or world.
                historical_definition=historical_operations.from_binding(dict(format=historical_operations.FORMAT,
                    initial=initial,parameters=construction['parameters']))
            else:
                historical_definition = historical_operations.definition(initial, req.historical_parameters)
            if ('time_step' in req.model_fields_set and sim_clock.duration_seconds(req.time_step)
                    != sim_clock.duration_seconds(historical_definition['time_step'])):
                raise ValueError('回合跨度与已验证历史配置不一致，请重新验证当前选择；不会覆盖启动页设置')
            if construction is not None and (missions.digest(historical_definition) != construction['definition_hash']
                    or historical_definition['id'] != construction['mission_id']):
                raise ValueError('历史定义或规则已更新，请重新验证')
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        req.mission_id = historical_definition['id']
    if req.scenario_draft_id and construction is None:
        from . import scenario_builder
        try:
            construction=scenario_builder.load(req.scenario_draft_id)
            if construction['mission_id']!=req.mission_id or construction['construction'].get('source')!='dsh_native_skill':
                raise ValueError('草稿不是本战役的DSH skill生成配置')
            if construction.get('execution_backend','afsim')!=req.execution_backend:
                raise ValueError('执行引擎已更改，请重新验证当前配置')
            if req.synthetic_configuration is None:
                req.synthetic_configuration=construction['configuration']
            from gentactix import combined_arms
            variant=combined_arms.configure(req.mission_id,req.synthetic_configuration)
            canonical=variant['synthetic_configuration']
            if missions.digest(variant)!=construction['definition_hash']:
                raise ValueError('规则或模型已更新，请重新进行AFSIM装载验证')
            if missions.digest(canonical)!=missions.digest(construction['configuration']):
                raise ValueError('配置已编辑，请重新进行AFSIM装载验证')
            req.synthetic_configuration=canonical
        except (ValueError,KeyError) as exc:
            raise HTTPException(422,str(exc)) from exc
    if req.synthetic_configuration and req.synthetic_configuration.get('historical_basis') and construction is None:
        raise HTTPException(422,'史实基础派生演习需要DSH skill生成及AFSIM装载验证草稿')
    if req.synthetic_configuration is not None and not (historical_definition or {}).get('historical_synthetic'):
        if req.simulation_mode != 'open' or (req.execution_backend != 'afsim' and req.product_mode not in ('historical','synthetic')) or not str(req.mission_id or '').startswith('CA-'):
            raise HTTPException(422, '自定义编制仅适用于AFSIM合成教学演习，不能修改史料回溯或模型生成初态')
        from gentactix import combined_arms
        try:
            combined_arms.configure(req.mission_id, req.synthetic_configuration)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    if req.simulation_mode == 'replay':
        if (req.execution_backend != 'afsim' and req.product_mode!='analysis') or req.mission_id:
            raise HTTPException(422, '严格史料重现必须使用AFSIM事件回放，不能使用合成教学初态或模型叙事')
        try:
            source_snapshot = history_replay.pin(req.battle,version=req.historical_source_version) if req.product_mode == 'analysis' else None
            if source_snapshot is None:
                history_replay.dataset(req.battle)
        except (ValueError, KeyError) as exc:
            raise HTTPException(422, str(exc)) from exc
        req.use_adjudicator = False
        req.use_rag = True
        req.scenario = req.battle + '。严格史料事件重现；未载部署、钟点与逐帧损失保持未知。'
    if req.execution_backend == 'afsim':
        from tools.afsim.launch import layout, status
        value = status(layout(Path(os.environ.get('GENTACTIX_PROJECT_ROOT', ROOT))))
        if not value['available'] or not harness_engine.NATIVE_RUNTIME:
            raise HTTPException(status_code=409, detail='AFSIM本地运行组件或DSH原生插件不可用')
        if req.use_live_intel or req.use_agent_tools:
            raise HTTPException(status_code=422, detail='AFSIM执行使用原生观察；请关闭旧工具循环与实时情报选项')
    if req.mission_id:
        try:
            definition = historical_definition if historical_definition is not None else missions.definition(req.mission_id)
            _require_definition_executor(definition, req.execution_backend)
            if definition.get('combined_rules') and req.execution_backend!='afsim' and req.product_mode not in ('historical','synthetic'):
                raise ValueError('团级多兵种模型需要选择AFSIM后台执行')
            if req.use_agent_tools or req.use_live_intel:
                raise ValueError('固定局部想定使用DSH命令生成；请关闭领域工具循环和实时情报选项')
            if req.simulation_mode != 'open':
                raise ValueError('固定局部初态用于开放推演；历史回放请使用资料模式')
            if req.battle and adjudication_lib.resolve(battle=req.battle).name != definition['battle']:
                raise ValueError('局部想定与所选战役不一致')
            req.battle = definition['battle']
            req.time_step = definition['time_step']
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if req.agent_mode == 'native' and req.use_agent_tools and not harness_engine.NATIVE_RUNTIME:
        raise HTTPException(status_code=409, detail='原生运行时插件未启用，请选择JSON协议模式')
    session = _new_session(req.scenario.strip(), req.time_step,
                           req.use_adjudicator, req.battle,
                           req.use_rag, req.use_live_intel,
                           req.use_agent_tools, req.persist_roles, req.agent_mode)
    session["scenario_input"] = req.scenario.strip()
    session.update(simulation_mode=req.simulation_mode, mission_id=req.mission_id)
    if req.product_mode:session['product_mode']=req.product_mode
    if historical_definition is not None:
        session['historical_definition'] = copy.deepcopy(historical_definition)
    if req.product_mode == 'analysis':
        session['source_replay_snapshot'] = source_snapshot
        if req.history_source_only:
            session['history_source_only'] = True
            session[_LOCAL_ARCHIVE_INSTANCE] = uuid.uuid4().hex
    if req.synthetic_configuration is not None:
        session['synthetic_configuration'] = copy.deepcopy(req.synthetic_configuration)
    if construction is not None:
        session['scenario_construction'] = copy.deepcopy(construction)
        if construction.get('combat_reference'):
            from gentactix import combat_effects
            try:
                combat_effects.validate_profile(construction['combat_reference'])
            except (ValueError, TypeError, KeyError) as exc:
                raise HTTPException(422, str(exc)) from exc
            session['combat_reference'] = copy.deepcopy(construction['combat_reference'])
    if req.execution_backend == 'afsim':
        session['execution_backend'] = 'afsim'
    if session_store.is_documentary(session):
        session[_LOCAL_ARCHIVE_INSTANCE] = uuid.uuid4().hex
    return session


@app.post("/api/sessions")
def create_session(req: CreateSessionRequest):
    session = _build_session(req)
    try:
        with _archive_write_access(session['id'], action='创建', create=True), _SESSION_LOCK:
            if (session['id'] in _SESSIONS or _registration_reserved(session['id'])
                    or _checkpoint_entry_exists(session['id'])):
                raise HTTPException(409, '新会话标识已存在，原存档未改动，请重试创建。')
            # A failed first checkpoint must not publish an in-memory row
            # that cannot be reopened after a restart.
            session_store.save(session)
            _SESSIONS[session["id"]] = session
    except OSError as exc:
        raise HTTPException(500, '无法创建本机存档，未登记新会话。请检查存储空间和目录权限后重试。') from exc
    return {"session_id": session["id"]}


def _fixed_launch_conflict():
    return HTTPException(409, {'code': 'fixed_launch_conflict',
                               'message': '此打开请求与另一份存档冲突，原存档未改动。请回到资料库重新选择。'})


def _fixed_launch_storage_unavailable():
    return HTTPException(500, {'code': 'fixed_launch_not_saved',
        'message': '无法创建本机存档，未登记新会话。请检查存储空间和目录权限后重试。'})


@app.post('/api/sessions/fixed-launch')
def open_new_fixed_archive(req: FixedArchiveLaunchRequest):
    sid = req.launch_id[:12]
    storage_error = functools.partial(_archive_launch_storage_error, req.launch_id)
    _current_saved_archive(sid)
    with _SESSION_LOCK:
        existing = _SESSIONS.get(sid)
        if existing is not None:
            source = (existing.get('source_replay_snapshot') or {}).get('initial') or {}
            if (existing.get(_LOCAL_FIXED_LAUNCH) != req.launch_id or existing.get('battle_choice') != req.battle
                    or req.source_version is not None and source.get('version') != req.source_version):
                raise _fixed_launch_conflict()
            prior = _archive_read_view(existing)
        else:
            prior = None
            if _FIXED_LAUNCH_CLAIMS.get(sid) == req.launch_id:
                raise HTTPException(409, {'code': 'fixed_launch_pending', 'message': '此史料正在保存首条内容。'})
            if _registration_reserved(sid):
                raise _fixed_launch_conflict()
            _require_missing_checkpoint(sid)
            _FIXED_LAUNCH_CLAIMS[sid] = req.launch_id
    if prior is not None:
        return _snapshot(prior)
    try:
        with _archive_write_access(sid, action='创建', create=True, launch_storage_error=storage_error):
            _require_missing_checkpoint(sid)
            session = _build_session(CreateSessionRequest(scenario=req.battle, battle=req.battle,
                historical_source_version=req.source_version, product_mode='analysis',
                simulation_mode='replay', history_source_only=True))
            session.update(id=sid)
            session[_LOCAL_FIXED_LAUNCH] = req.launch_id
            # Leave the draft out of both registries until its first entry is durable.
            try:
                _history_step(session, initialize=True, snapshot=False, launch_storage_error=storage_error)
            except HTTPException as exc:
                # Never call this definitive if storage cannot confirm absence.
                _require_missing_checkpoint(sid)
                if isinstance(exc.detail, dict) and exc.detail.get('launch_id') == req.launch_id:
                    raise
                raise HTTPException(exc.status_code, {'code': 'fixed_launch_not_saved', 'message': exc.detail}) from exc
            with _SESSION_LOCK:
                _SESSIONS[sid] = session
            return _snapshot(session)
    finally:
        with _SESSION_LOCK:
            _FIXED_LAUNCH_CLAIMS.pop(sid, None)


def _known_fixed_launch_status(sid, launch_id):
    _current_saved_archive(sid)
    with _SESSION_LOCK:
        session = _SESSIONS.get(sid)
        if session is not None:
            if session.get(_LOCAL_FIXED_LAUNCH) != launch_id:
                raise _fixed_launch_conflict()
            saved = _archive_read_view(session)
        else:
            saved = None
            claim = _FIXED_LAUNCH_CLAIMS.get(sid)
            if claim == launch_id:
                return {'state': 'pending'}
            if claim is not None or sid in _IMPORT_CLAIMS:
                raise _fixed_launch_conflict()
    if saved is None:
        return None
    return {'state': 'ready', 'snapshot': _snapshot(saved)}


@app.get('/api/sessions/fixed-launch/{launch_id}')
def fixed_archive_launch_status(launch_id: str):
    if not re.fullmatch(r'[a-f0-9]{32}', launch_id):
        raise HTTPException(422, '打开请求标识不合法')
    sid = launch_id[:12]
    result = _read_archive_registration_status(sid, lambda: _known_fixed_launch_status(sid, launch_id))
    return {'launch_id': launch_id, **result}


def _documentary_launch_conflict():
    return HTTPException(409, {'code':'documentary_launch_conflict',
        'message':'此讲解打开请求与原记录不一致，未创建新的档案。'})


def _known_documentary_launch(sid, launch_id, fingerprint=None, *, lock_held=False):
    _current_saved_archive(sid, documentary_lock_held=lock_held)
    with _SESSION_LOCK:
        session = _SESSIONS.get(sid)
        if session is None:
            claim = _DOCUMENTARY_LAUNCH_CLAIMS.get(sid)
            if claim and claim['id'] == launch_id and (fingerprint is None or claim['fingerprint'] == fingerprint):
                observer = (claim.get('draft') or {}).get('active_observer')
                operation = ({'operation_id':observer.operation_id} if observer is not None
                             and not observer.archive_checkpoint_published else {})
                return {'state':'pending', **operation}
            if _registration_reserved(sid):
                raise _documentary_launch_conflict()
            return None
        receipt = session.get(_LOCAL_DOCUMENTARY_LAUNCH) or {}
        if (not session_store.is_documentary(session) or not isinstance(receipt, dict)
                or receipt.get('id') != launch_id or receipt.get('instance') != _reader_archive_instance(session)
                or (fingerprint is not None and receipt.get('fingerprint') != fingerprint)):
            raise _documentary_launch_conflict()
        saved = _archive_read_view(session)
    return {'state':'ready', 'snapshot':_snapshot(saved)}


@app.post('/api/sessions/documentary-launch')
def open_new_documentary_archive(req: DocumentaryLaunchRequest):
    if (req.product_mode != 'analysis' or req.simulation_mode != 'replay'
            or req.execution_backend != 'narrative' or req.history_source_only):
        raise HTTPException(422, '此入口仅用于封存史料的讲解档案。')
    launch_id = req.launch_id
    sid = launch_id[:12]
    storage_error = functools.partial(_archive_launch_storage_error, launch_id, documentary=True)
    settings = req.model_dump(exclude={'launch_id'})
    fingerprint = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()
    prior = _known_documentary_launch(sid, launch_id, fingerprint)
    if prior and prior['state'] == 'ready':
        return prior['snapshot']
    if prior or not _OP_LOCK.acquire(blocking=False):
        raise HTTPException(409, {'code':'documentary_launch_pending',
            'message':'模型正在处理档案。请先核对是否已保存，再决定是否重试。'})
    claimed = False
    try:
        receipt = {'id':launch_id, 'fingerprint':fingerprint}
        with _archive_write_access(sid, action='创建', create=True, launch_storage_error=storage_error):
            # A local request or another process may have published since
            # the first lookup. Discovery takes _SESSION_LOCK itself and must
            # happen before our own claim hides a disk-only registration.
            prior = _known_documentary_launch(sid, launch_id, fingerprint, lock_held=True)
            if prior and prior['state'] == 'ready':
                return prior['snapshot']
            with _SESSION_LOCK:
                if sid in _SESSIONS or _registration_reserved(sid):
                    raise _documentary_launch_conflict()
                _require_missing_checkpoint(sid)
                claim = {**receipt, 'draft':None}
                _DOCUMENTARY_LAUNCH_CLAIMS[sid] = claim
                claimed = True
            try:
                _refresh_documentary_model()
            except HTTPException as exc:
                raise HTTPException(exc.status_code, {'code':'documentary_launch_not_saved',
                    'message':exc.detail}) from exc
            session = _build_session(CreateSessionRequest(**settings))
            session.update(id=sid)
            session[_LOCAL_DOCUMENTARY_LAUNCH] = {**receipt, 'instance':_reader_archive_instance(session)}
            with _SESSION_LOCK:
                claim['draft'] = session
            try:
                # Failure diagnostics must not create the first checkpoint.
                _history_step(session, initialize=True, snapshot=False, retain_failure_on_archive=False,
                              launch_storage_error=storage_error)
            except HTTPException as exc:
                _require_missing_checkpoint(sid)
                if isinstance(exc.detail, dict) and (exc.detail.get('code') == 'documentary_launch_cancelled'
                                                     or exc.detail.get('launch_id') == launch_id):
                    raise
                raise HTTPException(exc.status_code, {'code':'documentary_launch_not_saved',
                    'message':exc.detail}) from exc
            with _SESSION_LOCK:
                _SESSIONS[sid] = session
            return _snapshot(session)
    finally:
        if claimed:
            with _SESSION_LOCK:
                _DOCUMENTARY_LAUNCH_CLAIMS.pop(sid, None)
        _OP_LOCK.release()


@app.get('/api/sessions/documentary-launch/{launch_id}')
def documentary_archive_launch_status(launch_id: str):
    if not re.fullmatch(r'[a-f0-9]{32}', launch_id):
        raise HTTPException(422, '打开请求标识不合法')
    sid = launch_id[:12]
    result = _read_archive_registration_status(sid, lambda: _known_documentary_launch(sid, launch_id))
    return {'launch_id':launch_id, **result}


@contextmanager
def _guard_archive_status_read(sid):
    try:
        with session_store.read_archive_registration(sid):
            yield
    except session_store.ArchiveWriterBusy as exc:
        raise HTTPException(409, {'code':'archive_writer_busy',
            'message':'另一进程正在写入该编号，暂不能确认是否已保存。请稍后重新核对。'},
            headers={'Cache-Control':'no-store'}) from exc
    except session_store.ArchiveLockUnavailable as exc:
        raise _storage_unavailable() from exc


def _read_archive_registration_status(sid, lookup):
    reported = lookup()
    if reported is not None:
        return reported
    with _guard_archive_status_read(sid):
        # A peer may have published between the first lookup and the lock
        # probe. Recheck the saved record before calling it missing.
        reported = lookup()
        if reported is not None:
            return reported
        _require_missing_checkpoint(sid)
    return {'state': 'missing'}


def _require_missing_checkpoint(session_id: str):
    if not re.fullmatch(r'[a-f0-9]{12}', session_id):
        return
    checkpoint = session_store.directory() / (session_id + '.json')
    try:
        checkpoint.lstat()
    except FileNotFoundError:
        if not (_session_directory_was_observed() or _SESSIONS):
            return
        try:
            if session_store.current_checkpoint_stamp(session_id) is None:
                return
        except session_store.SessionDirectoryUnavailable as exc:
            raise _storage_unavailable() from exc
    except OSError as exc:
        raise _storage_unavailable() from exc
    raise HTTPException(409, '此存档未载入，但原文件仍在。文件已保留，请检查存档恢复提示。')


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str,
                   expected_archive_instance: str | None = Query(default=None, pattern=r'^[a-f0-9]{32}$'),
                   expected_dataset_hash: str | None = Query(default=None, pattern=r'^[a-f0-9]{64}$'),
                   delete_request_id: str | None = Query(default=None, pattern=r'^[a-f0-9]{32}$')):
    if session_id not in _SESSIONS:
        _discover_reader_archive(session_id)
    if session_id not in _SESSIONS:
        # A confirmed missing file is a read-only answer. In particular a
        # retry after a lost deletion reply must not wait for the model lane.
        with _SESSION_LOCK:
            if session_id not in _SESSIONS:
                raise _missing_deleted_session(session_id)
    try:
        return _delete_saved_session(session_id, expected_archive_instance, expected_dataset_hash, delete_request_id)
    except HTTPException as exc:
        if (delete_request_id and exc.status_code == 500 and isinstance(exc.detail, dict)
                and exc.detail.get('code') == 'saved_session_delete_failed'):
            # A definitive rejection must identify the submission too. An
            # earlier failure can otherwise look current when retrying the
            # same archive after fixing the filesystem.
            raise HTTPException(500, {**exc.detail, 'session_id': session_id,
                'delete_request_id': delete_request_id}, headers={**(exc.headers or {}), 'Cache-Control':'no-store'}) from exc
        raise


def _missing_deleted_session(session_id):
    if session_id in _IMPORT_CLAIMS:
        return HTTPException(409, {'code':'saved_session_import_pending',
            'message':'此存档正在导入，尚未完成登记。请稍后刷新或核对导入结果。'})
    _require_missing_checkpoint(session_id)
    return HTTPException(404, {'code': 'saved_session_missing', 'session_id': session_id,
                               'message': f'会话不存在：{session_id}'})


def _remove_saved_checkpoint(session_id):
    try:
        session_store.remove(session_id)
    except OSError as exc:
        raise HTTPException(status_code=500, detail={
            'code': 'saved_session_delete_failed',
            'message': '无法删除本机存档，战局已保留；请检查存储目录权限后重试',
        }) from exc


@_serialized(checkpoint=False, archive_local=True, archive_action='删除', guard_documentary=True, documentary_local=True)
def _delete_saved_session(session_id: str, expected_archive_instance=None, expected_dataset_hash=None, delete_request_id=None):
    with _SESSION_LOCK:
        try:
            existing = _get(session_id)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            raise _missing_deleted_session(session_id) from exc
        _require_archive_identity(existing, expected_archive_instance, expected_dataset_hash, action='删除')
        source_only = existing.get('history_source_only') is True
        archival = source_only or session_store.is_documentary(existing)
        deleted_identity = _reader_archive_identity(existing)
        bindings = {} if archival else (existing.get('command_state') or {}).get('agent_sessions') or {}
        if archival:
            _ARCHIVE_DELETIONS.add(session_id)
        else:
            _remove_saved_checkpoint(session_id)
            _SESSIONS.pop(session_id)
    if archival:
        # The archival operation and disk writer locks still own this ID.
        # Leave the committed row registered until removal succeeds, without
        # holding the whole library while waiting on filesystem I/O.
        removed = False
        try:
            _remove_saved_checkpoint(session_id)
            removed = True
        finally:
            with _SESSION_LOCK:
                if removed and _SESSIONS.get(session_id) is existing:
                    _SESSIONS.pop(session_id)
                _ARCHIVE_DELETIONS.discard(session_id)
    # Cleanup after removing the checkpoint cannot turn that deletion into a
    # failure. Retained native journals and trace files are not deleted.
    cleanup_complete = True
    cleanup_steps = [] if archival else [(harness_engine.dispose_unit_sessions,bindings)]
    if not source_only:
        cleanup_steps.append((harness_engine.forget_role_sessions,session_id))
    for cleanup, target in cleanup_steps:
        try:
            cleanup(target)
        except Exception:
            cleanup_complete = False
    if not cleanup_complete:
        harness_engine.notice_sink().append({'level': 'warning',
            'message': '本机存档已删除，但部分运行时句柄未能清理。审计记录仍保留。'})
    return {"ok": True, "session_id": session_id, "audit_retained": True,
            "runtime_cleanup_complete": cleanup_complete,
            **({'notices':harness_engine.drain_notices()} if not cleanup_complete else {}),
            **({'delete_request_id': delete_request_id} if delete_request_id else {}),
            **({'deleted_archive_identity': deleted_identity} if deleted_identity else {})}


def _get_saved_session(session_id):
    if _STARTUP_STORAGE_PENDING and session_id not in _SESSIONS:
        _restore_startup_sessions(retry=True)
    _current_saved_archive(session_id)
    try:
        return _get(session_id)
    except HTTPException as exc:
        if exc.status_code == 404:
            raise _missing_deleted_session(session_id) from exc
        raise


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str,
                expected_archive_instance: str | None = Query(default=None, pattern=r'^[a-f0-9]{32}$'),
                expected_dataset_hash: str | None = Query(default=None, pattern=r'^[a-f0-9]{64}$'),
                check: str | None = None):
    # A receipt lookup needs an idle, committed view. Ordinary archive reads
    # can still show the last committed entry while another process publishes.
    checking_advance = check=='advance' and re.fullmatch(r'[a-f0-9]{12}',session_id)
    with _guard_archive_status_read(session_id) if checking_advance else nullcontext():
        session = _archive_read_view(_get_saved_session(session_id))
        _require_archive_identity(session, expected_archive_instance, expected_dataset_hash, action='打开')
    return _snapshot(session)


def _archive_for_browsing(session_id, dataset_hash, expected_archive_instance=None):
    documentary = session_store.is_documentary(_SESSIONS.get(session_id))
    read_session = _get_saved_session if expected_archive_instance is not None or documentary else _get
    session = _archive_read_view(read_session(session_id))
    if expected_archive_instance is not None:
        _require_archive_identity(session, expected_archive_instance, dataset_hash, action='读取史料')
    record = (session.get('war_state') or {}).get('history_replay') or {}
    if (session.get('product_mode') != 'analysis' or not session.get('source_replay_snapshot')
            or record.get('version') != history_replay.PINNED_VERSION):
        raise HTTPException(409, '请在已载入的固定档案回溯中预览条目')
    if record['dataset_hash'] != dataset_hash:
        raise HTTPException(409, '史料版本已变化，请重新打开查找')
    return session['source_replay_snapshot'], record, _reader_archive_identity(session)


def _archival_read_result(data, identity):
    return {**data, 'archive_identity': identity} if identity is not None else data


def _archival_index_response(data, session_id, identity):
    result = _archival_read_result({**data, 'session_id': session_id}, identity)
    return JSONResponse(result, headers={'Cache-Control': 'no-store'})


@app.get('/api/sessions/{session_id}/history-position')
def get_archival_position(session_id: str, dataset_hash: str = Query(pattern=r'^[a-f0-9]{64}$'),
                          expected_archive_instance: str | None = Query(default=None, pattern=r'^[a-f0-9]{32}$')):
    _, record, identity = _archive_for_browsing(session_id, dataset_hash, expected_archive_instance)
    result = {'readonly': True, 'session_id': session_id, 'dataset_hash': dataset_hash,
              'committed_cursor': record['cursor']}
    return JSONResponse(_archival_read_result(result, identity), headers={'Cache-Control': 'no-store'})


@app.get('/api/sessions/{session_id}/history-review-sources')
def get_archival_review_sources(session_id: str, dataset_hash: str = Query(pattern=r'^[a-f0-9]{64}$'),
                                expected_archive_instance: str | None = Query(default=None, pattern=r'^[a-f0-9]{32}$')):
    archive, _, identity = _archive_for_browsing(session_id, dataset_hash, expected_archive_instance)
    try:
        return _archival_index_response(history_replay.review_source_index(archive, dataset_hash), session_id, identity)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get('/api/sessions/{session_id}/history-parent-reviews')
def get_archival_parent_reviews(session_id: str, dataset_hash: str = Query(pattern=r'^[a-f0-9]{64}$'),
                                expected_archive_instance: str | None = Query(default=None, pattern=r'^[a-f0-9]{32}$')):
    archive, _, identity = _archive_for_browsing(session_id, dataset_hash, expected_archive_instance)
    try:
        return _archival_index_response(history_replay.parent_review_index(archive, dataset_hash), session_id, identity)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get('/api/sessions/{session_id}/history-events/{cursor}')
def preview_archival_event(session_id: str, cursor: int, dataset_hash: str = Query(pattern=r'^[a-f0-9]{64}$'),
                           expected_archive_instance: str | None = Query(default=None, pattern=r'^[a-f0-9]{32}$')):
    archive, record, identity = _archive_for_browsing(session_id, dataset_hash, expected_archive_instance)
    if not 0 <= cursor < record['total']:
        raise HTTPException(404, '所选史料条目不存在')
    preview = history_replay.preview_pinned(archive, cursor)
    if preview['replay']['dataset_hash'] != dataset_hash:
        raise HTTPException(409, '史料版本已变化，请重新打开查找')
    if initial := archive.get('initial'):
        event = preview['replay']['event']
        try:
            reviews = historical_reviews.read_profile(initial['profile_id'])
            note = historical_reviews.match(event, history_replay.event_citations(event), reviews,
                                            operation=preview['replay'].get('source_operation'))
        except (OSError, ValueError):
            preview['archive_review_unavailable'] = True
        else:
            if note is not None:
                preview['archive_review'] = note
        preview.update(history_replay.phase_date_review_context(
            archive['pack'], initial, preview['replay'].get('source_operation')))
    return _archival_read_result({'readonly': True, 'committed_cursor': record['cursor'], **preview}, identity)


@app.get('/api/sessions/{session_id}/progress')
def get_progress(session_id: str, check: str | None = None):
    from . import operation_status
    if check=='deletion':
        with _SESSION_LOCK:
            pending = _SESSIONS.get(session_id) if session_id in _ARCHIVE_DELETIONS else None
            view = _archive_read_view(pending) if pending is not None else None
        if view is not None:
            return {**operation_status.view(view), 'session_id': view['id'], 'archive_identity': _reader_archive_identity(view),
                    'archive_delete_pending': True}
    # A deletion can be held just before or just after unlink in a peer.
    # Read the disk under a shared guard before treating either state as final.
    checking_deletion = check=='deletion' and re.fullmatch(r'[a-f0-9]{12}',session_id)
    with _guard_archive_status_read(session_id) if checking_deletion else nullcontext():
        session = _archive_read_view(_get_saved_session(session_id))
    return {**operation_status.view(session), 'session_id': session['id'], 'archive_identity': _reader_archive_identity(session)}


def _history_step(session, initialize=False, *, snapshot=True, retain_failure_on_archive=True, advance_request_id=None,
                  launch_storage_error=None):
    """Source frames own their clock; checked prose or a native receipt commits atomically."""
    from . import afsim_history
    external=session.get('execution_backend')=='afsim'
    source_only = session.get('history_source_only', False)
    if not external and session.get('product_mode')!='analysis':
        raise HTTPException(409, '旧版模型回放不符合严格重现要求，请新建AFSIM史料重现')
    before = session.get('war_state')
    cursor = 0 if initialize else session['turn_count'] + 1
    epoch = session.get('role_epoch', 0) + int(initialize and before is not None)
    # A restarted commentary has cleared its answers and may reuse the exact
    # same source cursor. The old window must not write into the new reading.
    restart_instance = (uuid.uuid4().hex
                        if initialize and before is not None and session_store.is_documentary(session) else None)
    if not initialize and not (before or {}).get('history_replay'):
        raise HTTPException(409, '当前存档缺少审订史料帧，请重新初始化')
    observer = harness_engine.RunObserver('史料事件重现')
    if advance_request_id and not initialize and not external and session_store.is_documentary(session):
        observer.progress['archive_advance_request_id'] = advance_request_id
    session.update(active_observer=observer, progress=observer.progress)
    record = None
    cancelled = False
    attempted_commentary = False
    role_run = None
    documentary_storage_error = None

    def publish_history_checkpoint(commit):
        # Encoding and fsync stay outside the gate. A cancellation can
        # prevent publishing a candidate, but cannot undo a committed frame.
        with _cancel_publish_guard(session):
            if _operation_cancelled(session, observer):
                raise RuntimeError('已取消史料重现，原帧保留')
            commit()
            observer.archive_checkpoint_published = True

    try:
        if _consume_cancel(session):
            cancelled = True
            raise RuntimeError('已取消史料重现')
        commentary=None
        prompt='严格来源事件帧；未调用生成模型'
        if external:
            harness_engine.enable_afsim_runtime()
            world = afsim_history.execute({**session, 'war_state': None if initialize else before}, cursor,
                lambda: _operation_cancelled(session, observer), observer.progress)
        else:
            world=history_replay.frame_for_session(session,cursor)
        if not external and not source_only:
            _refresh_documentary_model()
            question=('简明说明当前封存史料条目记载了什么、出处和日期能证实的范围。'
                      '仅供课堂文献阅读，区分原文与解读，保留未知项，不补写无出处信息。'
                      '只返回讲解正文，不输出行动建议、命令、部署方案或 JSON。')
            target = {**session, 'war_state': world, 'turn_count': cursor, 'role_epoch': epoch}
            if initialize:
                target.update(history=[], trajectory=[], chat_messages=[])
                for key in ('command_identity_origin', 'formation_commits', 'branch_origin', 'force_organization'):
                    target.pop(key, None)
            if restart_instance is not None:
                target[_LOCAL_ARCHIVE_INSTANCE] = restart_instance
            target.pop('command_state', None)
            target.pop('command_proposals', None)
            prompt=history_replay.analysis_prompt(world,question,tools_available=harness_engine.NATIVE_RUNTIME)
            attempted_commentary = True
            try:
                role, role_run = _begin_documentary_role(target, _brain_role_id(target, 'chat'))
            except RuntimeError as exc:
                if launch_storage_error is not None and isinstance(exc.__cause__, OSError):
                    documentary_storage_error = exc.__cause__
                raise
            _,explanation=harness_engine.ask_xuanji([],world,[],question,
                role_id=role,observer=observer,
                native_context=afsim_state.operation_context(target))
            if not documentary_text.has_body(explanation):
                raise ValueError('模型未返回可阅读的讲解正文，本次未保存史料条目。可以稍后重试。')
            commentary={'cursor':cursor,'dataset_hash':world['history_replay']['dataset_hash'],'explanation':explanation,
                'source':'dsh_native_runtime' if harness_engine.NATIVE_RUNTIME else 'dsh_sdk',
                'scope':'model_commentary_on_fixed_source_frame'}
        if _operation_cancelled(session, observer):raise RuntimeError('已取消史料重现，原帧保留')
        if source_only:
            # Archived records are read-only. Own the two lists this commit
            # appends to while sharing frames with the previous checkpoint.
            candidate = {**session, 'history': session['history'].copy(),
                         'trajectory': session['trajectory'].copy()}
            candidate.pop('adj_spec', None)
        else:
            candidate = session_store.serializable(session)
        candidate.update(war_state=world, last_war_state=None if initialize else copy.deepcopy(before),
            turn_count=cursor, role_epoch=epoch, use_adjudicator=False,
            adj_last=None, adj_violations=[], roster_last=None, numeric_flags=[],
            causal_analysis=None, counterfactuals=[], progress=None, active_observer=None)
        if initialize:
            candidate.update(history=[], trajectory=[], decision_log=[], chat_messages=[],
                             review_text=None, review_reasoning=None, review_audit=None)
            candidate.pop(documentary_receipts.FIELD, None)
            candidate.pop(documentary_receipts.REVIEW_FIELD, None)
            for key in ('command_identity_origin','formation_commits','branch_origin','force_organization'):
                candidate.pop(key,None)
        if restart_instance is not None:
            candidate[_LOCAL_ARCHIVE_INSTANCE] = restart_instance
        candidate.pop('command_state', None)
        candidate.pop('command_proposals', None)
        if commentary:candidate['history_commentary']=commentary
        if source_only:
            candidate.pop('history_commentary', None)
        report = world['situation_report']+ ('\n\n【DSH节点分析】\n'+commentary['explanation'] if commentary else '')
        result = ({'external_execution': world['afsim']} if external else
                  {'history_source_only': True} if source_only else {'history_commentary': commentary})
        try:
            record = extensions.prepare_record(candidate, before=None if initialize else before,
                after=world, turn=cursor, epoch=epoch, prompt=prompt,
                result=result, observer=observer, report=report,
                guards={'history': {'status': 'source_frame_verified',
                    'dataset_hash': world['history_replay']['dataset_hash']}}, recover_orphan=True)
        except OSError as exc:
            if launch_storage_error is not None and session_store.is_documentary(candidate):
                documentary_storage_error = exc
            raise
        candidate['history'].insert(0, report)
        candidate['trajectory'].append(record)
        candidate['engine_last_meta'] = observer.meta()
        if source_only:
            session_store.commit_source_reading(candidate, publish=publish_history_checkpoint)
        else:
            session_store.validate(candidate)
            if external:
                session_store.save(candidate)
            else:
                if session_store.is_documentary(session) and session_store.CHECKPOINT_STAMP in session:
                    candidate[session_store.CHECKPOINT_STAMP] = session[session_store.CHECKPOINT_STAMP]
                try:
                    session_store.save(candidate, publish=publish_history_checkpoint)
                except OSError as exc:
                    if session_store.is_documentary(candidate):
                        documentary_storage_error = exc
                    raise
        session.update(candidate)
        _confirm_documentary_role(role_run, session)
        if source_only or session_store.is_documentary(session):
            # The guarded checkpoint was already published. A second wrapper
            # save can retry directory sync after this response was prepared.
            touched = getattr(_CHECKPOINT_SCOPE, 'touched', None)
            if touched is not None:
                touched.discard(session['id'])
    except Exception as exc:
        if record:
            try:
                extensions.discard_uncommitted(session, record)
            except OSError:
                harness_engine.notice_sink().append({'level':'warning', 'message':'未提交的史料过程记录暂未清理。'})
        cancelled = cancelled or _operation_cancelled(session, observer)
        documentary_advance_cancelled = cancelled and not initialize and session_store.is_documentary(session)
        storage_failure = None
        storage_error = exc if source_only and isinstance(exc, OSError) else documentary_storage_error
        if not cancelled and not observer.archive_checkpoint_published and storage_error is not None:
            if initialize and launch_storage_error is not None:
                storage_failure = launch_storage_error(storage_error)
            elif not initialize:
                storage_failure = _archive_commit_storage_error(storage_error)
        detail = (storage_failure.detail['message'] if storage_failure is not None else
                  '本次史料讲解已取消，原史料与讲解保留。' if documentary_advance_cancelled else f'史料重现未提交：{exc}')
        if source_only and cancelled:
            session['archive_cancelled_operation'] = {
                'label': observer.label, 'phase': 'history_read', 'turn': session['turn_count'],
                'status': 'not_committed', 'error': detail, 'cancelled': True,
                **observer.clock_snapshot(),
            }
        elif attempted_commentary and retain_failure_on_archive:
            _record_failed_operation(session, observer, 'history_commentary', detail)
        if cancelled and not retain_failure_on_archive:
            raise HTTPException(409, {'code':'documentary_launch_cancelled',
                'message':'首条讲解已取消，未创建档案。'}) from exc
        if documentary_advance_cancelled:
            raise HTTPException(409, {'code':'documentary_advance_cancelled', 'message':detail}) from exc
        if storage_failure is not None:
            raise storage_failure from exc
        raise HTTPException(409 if cancelled or isinstance(exc, ValueError) else 502, detail) from exc
    finally:
        session.update(active_observer=None, progress=None, cancel_requested=False)
    if snapshot:
        return _snapshot(session)


@app.post("/api/sessions/{session_id}/init")
@_serialized(archive_local=True, archive_action='初始化', guard_documentary=True)
def init_session(session_id: str, req: DocumentaryAnnotationRequest | None = None):
    session = _get(session_id)
    if session.get('simulation_mode') == 'replay':
        _require_documentary_annotation(session, req, '重新初始化')
        return _history_step(session, initialize=True)
    if session.get('mission_id'):
        try:
            definition = session.get('historical_definition') or missions.definition(session['mission_id'])
            _require_definition_executor(definition, session.get('execution_backend', 'narrative'))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    old_unit_sessions = copy.deepcopy(session.get('command_state', {}).get('agent_sessions', {}))
    scenario_input = session["scenario_input"]

    # 1. 高精坐标锚点匹配
    available_nodes = anchors.collect_available_nodes(scenario_input, battle=session["battle_choice"])

    # 2. 史料检索（初始化阶段整卡取回）
    briefing, rag_meta = _retrieve_briefing(session, scenario_input, "init")

    # 重新开局：换 epoch + 丢弃进程内旧角色会话，新一局绝不继承旧局的 harness 记忆
    init_epoch = session.get('role_epoch', 0) + int(session['war_state'] is not None)

    # 角色会话开启时，初始化就是引擎角色会话的第一轮（跨回合记忆从这里开始）
    engine_role = _brain_role_id({**session, 'role_epoch': init_epoch}, "engine")

    if _consume_cancel(session):
        raise HTTPException(status_code=409, detail="已取消：本次初始化未执行，会话未改动")
    observer = harness_engine.RunObserver("初始化")
    session["progress"] = observer.progress   # 在途进度镜像（数据通路）
    session['active_observer'] = observer

    try:
        if session.get('execution_backend') == 'afsim':
            harness_engine.enable_afsim_runtime()
        init_prompt = prompts.build_init_prompt(scenario_input, available_nodes, briefing,
                                                simulation_mode=session.get('simulation_mode', 'open'))
        if session.get('mission_id'):
            init_state = (missions.from_definition(session['historical_definition']) if session.get('historical_definition')
                          else missions.initial(session['mission_id'], configuration=session.get('synthetic_configuration')))
            init_prompt = ('历史番号与显式计算参数初态，未调用模型生成状态。定义摘要：' if session.get('historical_definition')
                           else '固定教学初态，未调用模型。定义摘要：') + init_state['mission']['definition_hash']
            if session.get('product_mode') in ('historical','synthetic') and session.get('execution_backend')!='afsim':
                init_state['dsh_execution']={'source':'dsh_native_runtime','effects_source':'dsh_model_estimate',
                    'phase':'configured_initial_state','model_skipped':True}
        else:
            init_state = harness_engine.get_ai_response_with_retry(
                init_prompt, role_id=engine_role, observer=observer,
                cancel_check=lambda: _operation_cancelled(session, observer))

        # 3. 锚点吸附 + 海军强制落水
        if not session.get('mission_id'):
            geo.sanitize_init_units(init_state, available_nodes)
        if init_state.get('combined_arms'):
            from gentactix import combat_effects
            init_state['combat_reference'] = copy.deepcopy(session.get('combat_reference') or combat_effects.reference(init_state))
        from gentactix import battle_scope
        battle_scope.validate(init_state, available_nodes)
        sim_clock.initialize(init_state)
        fire_control.enforce(init_state)
        if session.get('execution_backend') == 'afsim':
            from . import afsim_air
            aviation = afsim_air.state(init_state)
            if aviation is not None:
                init_state['air_operations'] = aviation
            # Validate actual entity load and identity roundtrip without advancing
            # the authoritative battle clock during initialization.
            from gentactix import movement_feedback
            scene = afsim_world.compile_scene(init_state, [], .001,
                native_rules=movement_feedback.continuous(init_state))
            _, evidence = afsim_world.run_scene(session, scene,
                lambda: _operation_cancelled(session, observer), observer.progress)
            init_state['afsim'] = {**evidence, 'phase': 'initial_state_validation',
                'effects_source': 'initial_checkpoint_only', 'context_strategy': 'external_world'}
        if _operation_cancelled(session, observer):
            raise RuntimeError('用户已取消，初始化不提交')

        # T+0 也裁一次：开局就能看到哪条粮道是脆的（只用于面板显示）
        if session["use_adjudicator"]:
            adj_spec = _effective_spec(session, init_state)
            adj_last = _safe_adjudicate(
                session, init_state, session["time_step"], 0,
                (init_state['mission']['definition']['geometry'] if session.get('mission_id') else dict(adj_spec.explicit)), "初始化")
        else:
            adj_spec = None
            adj_last = None

        start_time = init_state.get("current_time", "未知时间")
        initial_report = init_state.get(
            "situation_report", reporting.initial_status(init_state))
        initial_report, report_audit = reporting.render(initial_report, init_state, turn=0, adjudication=adj_last)
        init_state['situation_report'] = initial_report
        initial_note = init_state.get("source_note")
        history = [state.compose_report_entry(
            initial_report, initial_note)]

        trace_record = extensions.prepare_record(session, before=None, after=init_state,
            turn=0, epoch=init_epoch, params=dict(adj_spec.explicit) if adj_spec else {},
            prompt=init_prompt, observer=observer, report=initial_report,
            guards={'report': report_audit})

        # ✅ 原子提交：任何一步失败都不动会话，重试初始化不会留下半截战局
        session["rag_last"] = rag_meta
        session["war_state"] = init_state
        session["last_war_state"] = None
        session["turn_count"] = 0
        session["roster_last"] = None
        session["numeric_flags"] = []
        session["adj_violations"] = []
        session["adj_spec"] = adj_spec
        session["adj_last"] = adj_last
        # 复盘与对话必须是一张白纸（防上一局张冠李戴）
        session["review_text"] = None
        session["review_reasoning"] = None
        session['review_audit'] = None
        session["chat_messages"] = []
        session["history"] = history
        session["decision_log"] = []
        session["engine_last_meta"] = observer.meta()
        session["progress"] = None
        session['active_observer'] = None
        session['role_epoch'] = init_epoch
        session['trajectory'] = [trace_record]
        session['causal_analysis'] = None
        session['counterfactuals'] = []
        session.pop('command_state', None)
        session.pop('command_proposals', None)
        for key in ('command_identity_origin','formation_commits','branch_origin','force_organization'):
            session.pop(key,None)
        harness_engine.dispose_unit_sessions(old_unit_sessions)
        if engine_role:
            _record_role_index(session)
    except Exception as exc:  # noqa: BLE001
        cancelled=_operation_cancelled(session, observer)
        _record_failed_operation(session, observer, 'init', exc)
        session.update(progress=None,active_observer=None,cancel_requested=False)
        if cancelled:
            raise HTTPException(status_code=409,
                                detail="已取消：坐标反思循环在重试边界停止，会话未改动") from exc
        raise HTTPException(status_code=502, detail=f"初始化失败：{exc}") from exc

    return _snapshot(session)


@app.post("/api/sessions/{session_id}/next")
@_serialized(archive_local=True, guard_documentary=True)
def next_turn(session_id: str, req: NextTurnRequest | None = None):
    session = _get(session_id)
    if req:
        _require_archive_identity(session, req.expected_archive_instance, req.expected_dataset_hash)
    if not session["war_state"]:
        raise HTTPException(status_code=409, detail="请先初始化沙盘")
    if session.get('simulation_mode') == 'replay':
        if not req or req.expected_turn != session['turn_count']:
            raise _archive_cursor_changed()
        if req.instruction.strip() or req.batch_id:
            raise HTTPException(422, '严格史料重现不接受改写历史的命令；请创建开放教学想定')
        saved = (_history_step(session, advance_request_id=req.archive_advance_request_id)
                 if req.archive_advance_request_id and session_store.is_documentary(session) else _history_step(session))
        if session.get('history_source_only') is True and req.archive_advance_request_id:
            return {**saved, 'archive_advance_request_id': req.archive_advance_request_id}
        return saved
    prepared = None
    batch_hash = None
    if session.get('command_state') is not None or session.get('execution_backend') == 'afsim':
        if not req or not req.batch_id:
            raise HTTPException(409, '本局已启用战棋指挥，请刷新命令版本并提交批次')
        batch_hash = commands.fingerprint(req.model_dump(exclude={
            'expected_archive_instance', 'expected_dataset_hash', 'archive_advance_request_id'}))
        prior = (session.get('command_state') or commands.state(session))['batches'].get(req.batch_id)
        if prior:
            if prior['input_hash'] != batch_hash:
                raise HTTPException(409, '批次ID已用于其他命令，禁止重复扣减')
            return {**_snapshot(session), 'command_result': {'replayed': True, **prior}}
        try:
            commands.check_revision(session, req.expected_turn, req.revision, req.world_version)
            commands.assert_writable(session)
            prepared = commands.prepare(session)
        except commands.Conflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    if session.get('mission_id') and session['war_state']['mission']['status'] == 'completed':
        raise HTTPException(status_code=409, detail='目标已结算；请导出复盘或重新开局')
    instruction = req.instruction if req else ''

    time_step = session["time_step"]
    current_time_str = session["war_state"].get('current_time', '00:00')
    next_turn_num = session["turn_count"] + 1

    # 史料检索：查询拼上「哪场战役 + 当前时间 + 当前地形」
    query = " ".join(str(x) for x in (
        session.get("scenario_input", ""),
        current_time_str,
        session["war_state"].get("current_terrain", ""),
    ) if x)
    briefing, rag_meta = _retrieve_briefing(session, query, "step")

    # 推演前先裁决：war_state 仍是上一回合末的真实态势
    prev_state = session["war_state"]
    adj_params = {}
    pre_adj = None
    if session["use_adjudicator"]:
        session["adj_spec"] = _effective_spec(session)
        adj_params = (prev_state['mission']['definition']['geometry'] if session.get('mission_id') else dict(session["adj_spec"].explicit))
        pre_adj = _safe_adjudicate(
            session, prev_state, time_step, next_turn_num, adj_params, "推演前")

    # 角色会话先建立/恢复（失忆标记由这次调用置位），再决定要不要注入决策摘要。
    # 智能体模式无条件用角色会话：工具结果必须回喂同一会话。
    engine_role = _brain_role_id(session, "engine",
                                 force=bool(session.get("use_agent_tools")))
    manual_complete = prepared and all(u['name'] in {x['order']['unit'] for x in prepared['manual']}
        or not commands.available(u) for _, u in commands.iter_units(prev_state))
    if engine_role and not manual_complete and session.get('execution_backend') != 'afsim':
        harness_engine.get_role_session(engine_role)

    # 应用旗标守住提交边界；运行时连接后由原生 Agent.cancel 中断在途调用。
    if _consume_cancel(session):
        raise HTTPException(status_code=409, detail="已取消：本回合未执行，战局未改动")
    observer = harness_engine.RunObserver(f"推演 T+{next_turn_num}")
    session["progress"] = observer.progress   # 在途进度镜像（数据通路）
    session['active_observer'] = observer
    cancel_check = lambda: _operation_cancelled(session, observer)

    try:
        native_orders, native_decisions = unit_planning.plan(session, prepared, observer,
            instruction=instruction, briefing=briefing) if prepared else ([], [])
        step_prompt = '' if session.get('execution_backend') == 'afsim' else (
            (_amnesia_prefix(session, engine_role) if engine_role else "") + prompts.build_step_prompt(
                session["war_state"], next_turn_num, time_step,
                session["use_live_intel"], briefing, adjudication=pre_adj,
                simulation_mode=session.get('simulation_mode', 'open')))
        if instruction:
            step_prompt += '\n本轮指令（不得改写规则）：' + instruction
        if prepared:
            step_prompt += commands.instruction(prepared, native_orders)
        native = session.get('use_agent_tools') and session.get('agent_mode') == 'native'
        if session.get('execution_backend') == 'afsim':
            result, executed, step_prompt = afsim_turns.advance(session, prepared, observer,
                instruction=instruction, briefing=briefing, native_orders=native_orders, cancel_check=cancel_check)
        elif session.get('mission_id') and session.get('product_mode') in ('historical','synthetic'):
            from . import dsh_simulation
            result,executed,step_prompt=dsh_simulation.advance(session,prepared,observer,instruction=instruction,
                briefing=briefing,native_orders=native_orders,cancel_check=cancel_check,role_id=engine_role,adjudication=pre_adj)
        elif session.get('mission_id'):
            step_prompt = missions.prompt(prev_state, instruction, briefing)
            if prepared:
                step_prompt += commands.instruction(prepared, native_orders)
            for attempt in range(2):
                covered = {x['order']['unit'] for x in prepared['manual']} | {o['unit'] for o in native_orders} if prepared else set()
                all_covered = prepared and all(u['name'] in covered or not commands.available(u) for _, u in commands.iter_units(prev_state))
                proposal = {'orders': [], 'decisions': []} if all_covered else harness_engine.get_ai_response(
                    step_prompt, role_id=engine_role, observer=observer, cancel_check=cancel_check)
                try:
                    executed = proposal.get('orders')
                    if prepared:
                        overridden = {o['unit'] for o in native_orders}
                        executed = commands.merge_proposal(session, prepared,
                            [o for o in (executed or []) if o.get('unit') not in overridden] + native_orders)
                    candidate = missions.advance(prev_state, executed, time_step)
                    break
                except (ValueError, KeyError, TypeError) as exc:
                    if attempt:
                        raise ValueError('命令校验重试后仍失败：' + str(exc)) from exc
                    step_prompt += '\n候选命令未通过，状态未改变。请纠正后完整重发orders：' + str(exc)
            result = {'updated_state': candidate, 'report': missions.report(candidate),
                      'source_note': '教学规则' + missions.VERSION + '；候选行动经命令优先级校验，状态由程序结算。',
                      'decisions': proposal.get('decisions', [])}
        elif native:
            from . import afsim_state
            step_prompt += ('\n【原生领域工具回合】可调用已注册的只读领域工具矩阵：get_afsim_observation、get_afsim_changes、'
                            'get_observation、get_force_organization、get_campaign_lifecycle、get_campaign_objectives、'
                            'get_force_tasks、preview_force_task、preview_force_conversion、retrieve_history、evaluate_action、'
                            'inspect_trajectory、evaluate_counterfactual。按next_args分页读取当前态势、编制、任务和目标；'
                            '先核对状态和可行性；'
                            '最终直接返回updated_state/report/decisions的JSON，不使用应用层tool_calls协议。')
            result = harness_engine.get_ai_response_with_retry(step_prompt, role_id=engine_role,
                observer=observer, cancel_check=cancel_check, previous_state=prev_state,
                native_context={**afsim_state.operation_context(session),'pre_adj':pre_adj})
        elif session.get("use_agent_tools"):
            # 唯一分支点：智能体只负责**产出候选**，下游守卫链与原子提交完全共用
            result = agent_tools.run_decision_turn(
                session, step_prompt, engine_role, pre_adj=pre_adj,
                cancel_check=cancel_check, observer=observer)
        else:
            result = harness_engine.get_ai_response_with_retry(
                step_prompt, role_id=engine_role, observer=observer,
                cancel_check=cancel_check, previous_state=prev_state)

        updated_data = result.get("updated_state", result)
        sim_clock.enforce_step(prev_state, updated_data, time_step)

        # 强制洗数据（落水算法）
        if not session.get('mission_id') and session.get('execution_backend') != 'afsim':
            geo.sanitize_step_units(updated_data)

        # 名单守恒：赋值之前核对，无理由消失的按上一回合快照回填
        if isinstance(updated_data, dict) and isinstance(result, dict):
            declared = result.get("eliminated")
            if isinstance(declared, list) and declared and not updated_data.get("eliminated"):
                updated_data["eliminated"] = declared
        updated_data, roster = integrity.reconcile_roster(prev_state, updated_data)
        battlefield.carry_battlefield_state(prev_state, updated_data)
        fire_control.enforce(updated_data, prev_state)
        numeric_flags = integrity.check_numeric_integrity(prev_state, updated_data)
        next_cs = None
        if prepared:
            if not session.get('mission_id'):
                checked = commands.verify_open(session, prepared, updated_data, native_orders)
                if session.get('execution_backend') != 'afsim':
                    executed = checked
            declarations = result.get('decisions') or []
            native_keys = {(d['team'], d['unit_name']) for d in native_decisions}
            # Batch decisions refer only to batch runs, never an unrelated unit Agent's run.
            native_runs = {r for d in native_decisions for r in d['run_ids']}
            batch_runs = [r for r in observer.runs if r['id'] not in native_runs]
            declarations = [{**{k: d.get(k) for k in ('team', 'unit_name', 'action', 'rationale', 'expected_effect')},
                'source': 'model_batch', 'run_ids': [r['id'] for r in batch_runs]}
                for d in declarations if isinstance(d, dict) and (d.get('team'), d.get('unit_name')) not in native_keys] + native_decisions
            next_cs, result['decisions'] = commands.finish(session, prepared, updated_data,
                executed=executed, rationales=declarations, runs=batch_runs, instruction=instruction)
            next_cs['batches'][req.batch_id] = {'input_hash': batch_hash, 'turn': next_turn_num}
            from gentactix import force_task_execution
            task_before=force_task_execution._records(session.get('command_state') or {})
            task_after=force_task_execution._records(next_cs)
            if task_before or task_after:
                result['force_task_execution']={'version':force_task_execution.VERSION,
                    'before':copy.deepcopy(task_before),'after':copy.deepcopy(task_after)}
            result['command_context'] = {k: copy.deepcopy(prepared[k]) for k in ('world_version', 'turn', 'manual', 'blocked', 'expired')}
            result['command_context']['policies'] = {k: copy.deepcopy(prepared['state'][k]) for k in
                ('revision', 'control_team', 'director', 'no_fire', 'intent')}
        else:
            result['decisions'] = commands.complete_decisions(prev_state, updated_data, result.get('decisions'),
                observer.runs, replay=session.get('simulation_mode') == 'replay')

        report_text = result.get("report")
        if not report_text and isinstance(updated_data, dict):
            report_text = updated_data.get("report", f"【T+{next_turn_num}】系统未能成功生成文字战报，但战场态势已发生改变。")
        # 事后裁决 + 位移越界检查（只报告，不拉回坐标）
        if session["use_adjudicator"]:
            adj_last = _safe_adjudicate(
                session, updated_data, time_step, next_turn_num, adj_params, "推演后")
            violations = adjudicator.check_movement(
                prev_state, updated_data, pre_adj)
        else:
            adj_last = None
            violations = []

        report_text, report_audit = reporting.render(report_text, updated_data, prev_state,
            turn=next_turn_num, adjudication=adj_last)
        if result.get('report_preview'):report_audit['preview']=copy.deepcopy(result['report_preview'])
        # Prevent stale model prose inside the state from poisoning later prompts.
        updated_data.pop('situation_report', None)
        updated_data.pop('report', None)
        note = result.get('source_note') or updated_data.get('source_note')
        history_entry = state.compose_report_entry(report_text, note)

        if cancel_check():
            raise RuntimeError('用户已取消，候选战局不提交')
        trace_record = extensions.prepare_record(session, before=prev_state, after=updated_data,
            turn=next_turn_num, params=adj_params, prompt=step_prompt, result=result,
            observer=observer, report=report_text or '',
            guards={'roster': roster, 'numeric_flags': numeric_flags, 'movement_violations': violations,
                    'fire_geometry': {'status': 'verified'}, 'report': report_audit}, recover_orphan=True)

        # Build a detached checkpoint. A failed durable write cannot consume the queue.
        live_session = session
        session = session_store.serializable(session)
        if next_cs is not None:
            session['command_state'] = next_cs
        # ✅ 全部校验通过 → 原子提交：上面任何一步抛异常都到不了这里，
        #    战局、回合数、日志、裁决一律保持调用前原样（502 不留半截状态）。
        session["rag_last"] = rag_meta
        session["last_war_state"] = copy.deepcopy(prev_state)
        session["war_state"] = updated_data
        session["roster_last"] = roster
        session["numeric_flags"] = numeric_flags
        session["adj_last"] = adj_last
        session["adj_violations"] = violations
        if history_entry:
            session["history"].insert(0, history_entry)
        session["turn_count"] = next_turn_num
        # 决策摘要进 decision_log：角色会话被迫重建时靠它恢复跨回合连贯
        session["decision_log"].append({
            "turn": next_turn_num,
            "summary": (report_text or "").strip()[:200],
            "violations": len(violations),
            "roster": integrity.summarize(roster, numeric_flags),
        })
        if len(session["decision_log"]) > 30:
            session["decision_log"] = session["decision_log"][-30:]
        session["engine_last_meta"] = observer.meta()
        session["progress"] = None
        session['active_observer'] = None
        session.setdefault('trajectory', []).append(trace_record)
        session['causal_analysis'] = None
        try:
            session_store.validate(session)
            session_store.save(session)
        except Exception:
            extensions.discard_uncommitted(live_session, trace_record)
            session = live_session
            raise
        live_session.update(session)
        session = live_session
        if engine_role:
            _record_role_index(session)
    except Exception as exc:  # noqa: BLE001
        cancelled=_operation_cancelled(session, observer)
        _record_failed_operation(session, observer, 'next', exc)
        session.update(progress=None,active_observer=None,cancel_requested=False)
        if cancelled:
            raise HTTPException(status_code=409,
                                detail="已取消：回合在步界停止，战局未改动") from exc
        raise HTTPException(status_code=502, detail=f"本回合推演失败：{exc}") from exc

    return _snapshot(session)


def _require_documentary_annotation(session, request, action):
    if request is None or not session_store.is_documentary(session):
        return
    _require_archive_identity(session, request.expected_archive_instance, request.expected_dataset_hash, action=action)
    if request.expected_turn is not None and request.expected_turn != session['turn_count']:
        raise _archive_cursor_changed()


def _finish_annotation(session, observer, fields):
    changes = {**fields, 'engine_last_meta': observer.meta(), 'progress': None, 'active_observer': None}
    if not session_store.is_documentary(session):
        session.update(changes)
        return

    candidate = {**session, **changes, 'cancel_requested': False}

    def publish(commit):
        with _cancel_publish_guard(session):
            if _operation_cancelled(session, observer):
                raise RuntimeError('已取消，文献结果未保存')
            commit()
            observer.archive_checkpoint_published = True

    try:
        session_store.save(candidate, publish=publish)
    except (OSError, ValueError, TypeError) as exc:
        raise RuntimeError('无法保存史料结果，原存档未改动。请恢复存储后重试。') from exc
    session.update(candidate)
    touched = getattr(_CHECKPOINT_SCOPE, 'touched', None)
    if touched is not None:
        touched.discard(session['id'])


def _annotation_failure(session, observer, phase, error, *, cancelled, label):
    detail = f'{label}失败：{error}'
    recorded_error = error
    if cancelled and session_store.is_documentary(session):
        message = ('已取消史料问答，问题和答复均未保存。' if phase == 'chat'
                   else '已取消史料复盘，本次结果未保存。')
        # A native abort is expected here, not evidence of bad model settings.
        recorded_error = message
        detail = {'code':'documentary_annotation_cancelled', 'message':message}
    elif (session_store.is_documentary(session) and isinstance(error, harness_engine.HarnessRunError) and
          error.code in ('SERVER', 'TRANSPORT')):
        status = ('模型服务暂时无法完成请求' if error.code == 'SERVER' else '当前无法与模型服务保持连接')
        action = '本次问答未保存' if phase == 'chat' else '本次复盘未保存'
        recorded_error = f'{status}。{action}，可以稍后重试。'
        detail = {'code':'documentary_annotation_unavailable', 'message':f'{label}失败：{recorded_error}'}
    _record_failed_operation(session, observer, phase, recorded_error)
    session.update(progress=None,active_observer=None,cancel_requested=False)
    return HTTPException(status_code=409 if cancelled else 502, detail=detail)


@app.post("/api/sessions/{session_id}/review")
@_serialized(guard_documentary=True, archive_action='复盘')
def review(session_id: str, req: ReviewRequest | None = None):
    session = _get(session_id)
    _require_documentary_annotation(session, req, '复盘')
    if session.get('history_source_only'):
        raise HTTPException(409, '纯史料浏览会话未启用模型复盘')
    if not session["war_state"] or not session["history"]:
        raise HTTPException(status_code=409, detail="请先进行至少一轮推演，再呼叫总参谋长复盘")
    documentary = session_store.is_documentary(session)
    review_id = req.review_request_id if documentary and req is not None else None
    ledger = session.get(documentary_receipts.REVIEW_FIELD) if documentary else None
    if review_id is not None and ledger is not None and review_id in ledger['requests']:
        if ledger['requests'][review_id] != session['turn_count']:
            raise HTTPException(409, {'code':'documentary_review_conflict',
                'message':'此复盘请求已用于另一史料条目，未再次提交。'})
        _CHECKPOINT_SCOPE.touched.discard(session_id)
        return {**_snapshot(session), 'documentary_review_receipt': {
            'request_id':review_id, 'status':'current' if ledger['current'] == review_id else 'superseded',
        }}
    if documentary:
        _refresh_documentary_model()
    strategist_role = _brain_role_id(session, "strategist")
    if strategist_role and not documentary:
        harness_engine.get_role_session(strategist_role)
    observer = harness_engine.RunObserver("战略复盘")
    if review_id is not None:
        observer.progress['annotation_request_id'] = review_id
    session["progress"] = observer.progress
    session['active_observer'] = observer
    review_artifact = None
    try:
        # Refresh legacy geometry before the reviewer sees any status claims.
        _snapshot(session)
        strategist_role, role_run = _begin_documentary_role(session, strategist_role)
        if role_run is not None:
            harness_engine.get_role_session(strategist_role)
        reasoning, conclusion = harness_engine.get_strategic_review(
            session["history"], session["war_state"],
            role_id=strategist_role,
            prefix=_amnesia_prefix(session, strategist_role) if strategist_role else "",
            observer=observer, adjudication=session.get('adj_last'),
            **({'documentary_source': True} if documentary else {}),
            **({'native_context': afsim_state.operation_context(session)}
               if session.get('execution_backend') == 'afsim' or session['war_state'].get('dsh_execution')
               or session['war_state'].get('history_replay') else {}))
        if _operation_cancelled(session, observer):
            raise RuntimeError('用户已取消，复盘不提交')
        if documentary:
            conclusion, review_audit = documentary_reviews.render(conclusion, session['war_state'])
        else:
            conclusion, review_audit = reporting.render(conclusion, session['war_state'],
                session.get('last_war_state'), adjudication=session.get('adj_last'), review=True)
        review_artifact = extensions.persist_artifact(session, 'review-audit', review_audit)
        fields = {
            'review_audit': {'artifact_id': review_artifact, **extensions.safe(review_audit)},
            'review_reasoning': reasoning, 'review_text': conclusion,
        }
        if documentary and (review_id is not None or ledger is not None):
            prior_requests = ledger['requests'] if ledger is not None else {}
            requests = {**prior_requests, review_id:session['turn_count']} if review_id is not None else prior_requests
            fields[documentary_receipts.REVIEW_FIELD] = {'current':review_id, 'requests':requests}
        _finish_annotation(session, observer, fields)
        _confirm_documentary_role(role_run, session)
    except Exception as exc:  # noqa: BLE001
        if review_artifact is not None and session_store.is_documentary(session) and not observer.archive_checkpoint_published:
            try:
                extensions.discard_artifact(session, 'review-audit', review_artifact)
            except OSError:
                harness_engine.notice_sink().append({'level':'warning', 'message':'未提交的史料复盘文件暂未清理。'})
        cancelled = _operation_cancelled(session, observer)
        raise _annotation_failure(session, observer, 'review', exc, cancelled=cancelled, label='总参谋长复盘') from exc
    return _snapshot(session)


@app.post("/api/sessions/{session_id}/chat")
@_serialized(guard_documentary=True, archive_action='问答')
def chat(session_id: str, req: ChatRequest):
    session = _get(session_id)
    _require_documentary_annotation(session, req, '问答')
    if session.get('history_source_only'):
        raise HTTPException(409, '纯史料浏览会话未启用模型问答')
    if not session["war_state"]:
        raise HTTPException(status_code=409, detail="请先初始化沙盘")
    question = req.message.strip()
    if not question:
        raise HTTPException(status_code=422, detail="问题不能为空")
    user_message = {'role': 'user', 'content': question}
    documentary = session_store.is_documentary(session)
    if req.question_request_id and documentary:
        conflict = {'code':'documentary_question_conflict',
                    'message':'此问答请求已用于其他内容或史料条目，未再次提交。'}
        messages = session['chat_messages']
        for index, saved in enumerate(messages):
            if saved.get('question_request_id') != req.question_request_id:
                continue
            if (saved.get('role') != 'user' or saved.get('content') != question
                    or saved.get('question_cursor') != session['turn_count']
                    or index+1 == len(messages) or messages[index+1].get('role') != 'assistant'):
                raise HTTPException(409, conflict)
            _CHECKPOINT_SCOPE.touched.discard(session_id)
            return _snapshot(session)
        trimmed = session.get(documentary_receipts.FIELD, {}).get(req.question_request_id)
        if trimmed is not None:
            if trimmed != documentary_receipts.identity(question, session['turn_count']):
                raise HTTPException(409, conflict)
            _CHECKPOINT_SCOPE.touched.discard(session_id)
            return {**_snapshot(session), 'documentary_question_receipt': {
                'request_id': req.question_request_id, 'status': 'trimmed',
            }}
        user_message.update(question_request_id=req.question_request_id, question_cursor=session['turn_count'])
    if documentary:
        _refresh_documentary_model()
    # 问答角色会话：记忆完好时 ask_xuanji 只发问题，冷会话/失忆自带全部上下文
    chat_role = _brain_role_id(session, "chat")
    observer = harness_engine.RunObserver("璇玑问答")
    if documentary and req.question_request_id is not None:
        observer.progress['annotation_request_id'] = req.question_request_id
    session["progress"] = observer.progress
    session['active_observer'] = observer
    try:
        chat_role, role_run = _begin_documentary_role(session, chat_role)
        reasoning, answer = harness_engine.ask_xuanji(
            session["history"], session["war_state"],
            session["chat_messages"], question, role_id=chat_role, observer=observer,
            **({'native_context': afsim_state.operation_context(session)}
               if session.get('execution_backend') == 'afsim' or session['war_state'].get('dsh_execution')
               or session['war_state'].get('history_replay') else {}))
        if _operation_cancelled(session, observer):
            raise HTTPException(status_code=409, detail='已取消问答，消息未提交')
        if documentary and not documentary_text.has_body(answer):
            raise RuntimeError('模型未返回可阅读的回答，本次问答未保存。可以稍后重试。')
        message = {"role": "assistant", "content": answer, "reasoning": reasoning}
        if session.get('product_mode') == 'analysis' and session.get('source_replay_snapshot'):
            frame = session['war_state'].get('history_replay') or {}
            if session_store.is_documentary(session) and frame.get('version') == history_replay.PINNED_VERSION:
                message['archive_context'] = {'dataset_hash':frame['dataset_hash'], 'cursor':frame['cursor']}
            links = history_replay.read_evidence_links(
                session['war_state'], extensions.public_tool_results(observer, 'retrieve_history'))
            if links:
                message['archive_evidence'] = links
        # 对话记录限长，防止长时间推演后会话无限增长（与 app.py 同口径）
        messages = [*session['chat_messages'], user_message, message]
        fields = {'chat_messages': messages[-documentary_receipts.VISIBLE_MESSAGES:]}
        if documentary:
            trimmed = documentary_receipts.capture_trimmed(session, messages)
            if trimmed is not None:
                fields[documentary_receipts.FIELD] = trimmed
        _finish_annotation(session, observer, fields)
        _confirm_documentary_role(role_run, session)
    except Exception as exc:  # noqa: BLE001
        cancelled = _operation_cancelled(session, observer) or isinstance(exc, HTTPException) and exc.status_code == 409
        raise _annotation_failure(session, observer, 'chat', exc, cancelled=cancelled, label='璇玑问答') from exc
    return _snapshot(session)


class CancelRequest(BaseModel):
    operation_id: str = Field(pattern=r'^[0-9a-f]{32}$')


@app.post("/api/sessions/{session_id}/cancel")
def cancel_session(session_id: str, request: CancelRequest | None = None):
    """Cancel the matched running operation, never the next one."""
    return _cancel_session_operation(_get(session_id), request)


@app.post('/api/sessions/documentary-launch/{launch_id}/cancel')
def cancel_documentary_launch(launch_id: str, request: CancelRequest):
    if not re.fullmatch(r'[a-f0-9]{32}', launch_id):
        raise HTTPException(422, '打开请求标识不合法')
    with _SESSION_LOCK:
        claim = _DOCUMENTARY_LAUNCH_CLAIMS.get(launch_id[:12])
        draft = claim.get('draft') if claim and claim['id'] == launch_id else None
    if draft is None:
        return {"ok": True, "accepted": False, "runtime": [], "note": "本后端没有对应的生成任务可取消。可核对打开结果。"}
    return _cancel_session_operation(draft, request)


def _cancel_session_operation(session, request):
    archived = session.get('history_source_only') is True
    with _cancel_publish_guard(session):
        observer = session.get('active_observer')
        if (observer is None or (request is not None and observer.operation_id != request.operation_id)
                or observer.archive_checkpoint_published):
            return {"ok": True, "accepted": False, "runtime": [], "note": "原操作已结束，没有取消其他操作。"}
        if observer.cancel_requested:
            return {"ok": True, "accepted": True, "runtime": [], "note": "本次操作已收到取消请求。"}
        observer.cancel_requested = True
    native_result = [] if archived else harness_engine.cancel_observer(observer)
    return {"ok": True,
            "accepted": True,
            "runtime": native_result,
            "note": ("原生取消已送达运行时，正在停止本次候选提交。" if any(r.get('ok') for r in native_result)
                     else "本次操作已收到取消请求，提交前会再次检查。")}


def _expanded_export_document(session):
    return {
        "format": "gentactix-session-v1",
        "session": session_store.serializable(session),
        "turn_count": session["turn_count"],
        "war_state": session["war_state"],
        "history_logs": session["history"],
        "review": {
            "reasoning": session["review_reasoning"],
            "conclusion": session["review_text"],
            "audit": session.get('review_audit'),
        },
        "chat_messages": session["chat_messages"],
        "trajectory": session.get('trajectory', []),
        "causal_analysis": session.get('causal_analysis'),
        "counterfactuals": session.get('counterfactuals', []),
        "failed_operations": session.get('failed_operations', []),
    }


@app.get("/api/sessions/{session_id}/export")
def export_session(session_id: str, compact: bool=False,
                   expected_archive_instance: str | None = Query(default=None, pattern=r'^[a-f0-9]{32}$'),
                   expected_dataset_hash: str | None = Query(default=None, pattern=r'^[a-f0-9]{64}$')):
    guarded = expected_archive_instance is not None or expected_dataset_hash is not None
    documentary = session_store.is_documentary(_SESSIONS.get(session_id))
    session = _archive_read_view((_get_saved_session if guarded or documentary else _get)(session_id))
    _require_archive_identity(session, expected_archive_instance, expected_dataset_hash, action='导出')
    identity = _reader_archive_identity(session)
    binding = session['id']
    if identity is not None:
        binding = f"{binding}:{identity['instance']}:{identity['dataset_hash']}"
    local_fields = {_LOCAL_IMPORT_RECEIPT, _LOCAL_ARCHIVE_INSTANCE, _LOCAL_FIXED_LAUNCH, _LOCAL_DOCUMENTARY_LAUNCH}
    if local_fields.intersection(session):
        session = {key:value for key,value in session.items() if key not in local_fields}
    if session_store.is_documentary(session):
        # A checkpoint accepted by an older build can still produce a backup
        # without the unsupported link. Leave the original checkpoint intact.
        messages = documentary_receipts.visible_dialogue(session)
        if messages is not session['chat_messages']:
            session = {**session, 'chat_messages':messages}
    wire_digest = None
    if compact and session.get('history_source_only') is True:
        body = session_store.archive_download(session)
    elif compact:
        from . import checkpoint_codec
        body = json.dumps(checkpoint_codec.encode(session_store.serializable(session)),
                          ensure_ascii=False, separators=(',', ':'))
    elif session.get('history_source_only') is True:
        body, wire_digest = session_store.expanded_archive_download(session, binding, lambda: _expanded_export_document(session))
    else:
        body = json.dumps(_expanded_export_document(session), ensure_ascii=False, indent=4)
    # 与 app.py 同款文件名；中文部分走 RFC 5987，ASCII 兜底给老下载器
    suffix='_compact' if compact else ''
    ascii_name = f"GenTactix_T{session['turn_count']}{suffix}.json"
    utf8_name = quote(f"GenTactix_推演数据_T{session['turn_count']}{suffix}.json")
    wire = body if isinstance(body, bytes) else body.encode('utf-8')
    return Response(
        content=wire,
        media_type="application/json",
        headers={"Content-Disposition":
                 f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}',
                 _ARCHIVE_EXPORT_DIGEST_HEADER: wire_digest or hashlib.sha256(wire).hexdigest(),
                 _ARCHIVE_EXPORT_IDENTITY_HEADER: binding,
                 **({"Cache-Control": "no-store"} if guarded else {})},
    )


def _native_tool_dispatch(context, payload):
    if payload.get('tool')=='submit_planner_orders':
        from . import unit_order_submission
        return unit_order_submission.execute_planner(context,payload)
    if payload.get('tool')=='submit_unit_order':
        from . import unit_order_submission
        return unit_order_submission.execute(context,payload)
    if payload.get('tool')=='preview_turn_effects':
        from . import turn_preview
        return turn_preview.execute(context,payload)
    if payload.get('tool')=='amend_turn_effects':
        from . import turn_preview
        return turn_preview.amend(context,payload)
    if payload.get('tool')=='submit_turn_report':
        from . import turn_preview
        return turn_preview.submit_report(context,payload)
    if payload.get('tool')=='get_turn_preview':
        from . import turn_preview
        return turn_preview.get_preview(context,payload)
    if context.get('military_plotting'):
        from . import plotting_routes
        return plotting_routes.execute_tool(context,payload)
    if context.get('scenario_composer'):
        from . import scenario_builder
        return scenario_builder.execute_tool(context,payload)
    session = context['session']
    return agent_tools.execute_tool_call(session, session.get('war_state'), payload,
                                         pre_adj=context.get('pre_adj'))


runtime_bridge.register_dispatcher(_native_tool_dispatch)

from .analysis_routes import build_router  # Router depends on the shared operation lock/session accessor.
app.include_router(build_router(_get, _serialized))
from .scenario_routes import build_router as build_scenario_router
app.include_router(build_scenario_router(_serialized))
from .scenario_builder import build_router as build_scenario_builder
app.include_router(build_scenario_builder(_serialized))
from .phase_routes import build_router as build_phase_router
app.include_router(build_phase_router(_get, _serialized))
from .command_routes import build_router as build_command_router
app.include_router(build_command_router(_get, _serialized))
from .force_routes import build_router as build_force_router
app.include_router(build_force_router(_get, _serialized))
from .plotting_routes import build_router as build_plotting_router
app.include_router(build_plotting_router(_get, _serialized, read_session=_get_saved_session))
