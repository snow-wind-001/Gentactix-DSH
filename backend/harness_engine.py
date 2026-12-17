"""🧠 dsh harness 调用层：推演三脑全部经 DeepSeek Harness（sdk-minimal profile）。

与旧 engine.py（OpenAI SDK 直连 DeepSeek）的差别：
- 模型调用不再由本进程直接发 HTTP，而是拉起 `dsh --profile sdk-minimal`
  子进程，由 harness 的 DeepSeek 适配器经 **局域网 vLLM**（OpenAI 兼容端点）出结果；
- dsh_home 指向项目内 `.dsh-wargame-home/`，**绝不读写 `~/.dsh`**，
  现有 dsh 全局配置（provider、profile、会话）不受任何影响；
- 坐标纠错反思循环、JSON 抽取语义与旧引擎保持一致。

连接参数（局域网 vLLM）从环境变量读取，缺省回落到仓库根目录的
`.env.wargame`（已 gitignore，密钥不入库）。
"""

from __future__ import annotations

import json
import copy
import os
import threading
import time
import uuid
import sys
from urllib.parse import urlsplit
from types import SimpleNamespace
from pathlib import Path

from deepseek_harness import DeepSeekHarness

from gentactix.config import MAX_API_RETRIES
from gentactix.geo import get_coordinate_errors
from gentactix.state import normalize_state_units
from gentactix.battlefield import CAPABILITY_NOTE
from gentactix import fire_control, reporting, notice_buffer
from . import runtime_bridge, extensions

ROOT = Path(__file__).resolve().parent.parent

# ==========================================
# ⚙️ 局域网 vLLM 接入配置
# ==========================================
def _load_dotenv() -> None:
    """把 .env.wargame 的 KEY=VALUE 载入 os.environ（不覆盖已有变量）。"""
    path = ROOT / ".env.wargame"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()

LLM_BASE_URL = os.environ.get("GENTACTIX_LLM_BASE_URL", "http://127.0.0.1:8000/v1")
LLM_API_KEY = os.environ.get("GENTACTIX_LLM_API_KEY", "")
LLM_MODEL = os.environ.get("GENTACTIX_LLM_MODEL", "qwen3.8-flash-next-iq3_s")
LLM_MAX_TOKENS = int(os.environ.get("GENTACTIX_LLM_MAX_TOKENS", "65536"))

# 独立 Harness home / workspace：与 ~/.dsh 完全隔离
DSH_HOME = os.environ.get("GENTACTIX_DSH_HOME", str(ROOT / ".dsh-wargame-home"))
DSH_WORKSPACE = os.environ.get("GENTACTIX_DSH_WORKSPACE", str(ROOT / ".dsh-wargame-workspace"))

# 局域网模型不在适配器建议目录里，显式声明上下文容量；观测层按同一数字预警。
CONTEXT_WINDOW = int(os.environ.get("GENTACTIX_CONTEXT_WINDOW", "262144"))
# 单次模型调用超时：实测大生成可到 ~10 分钟，默认 900s 容纳之（超时 ⇒ 可见失败）
REQUEST_TIMEOUT_SECONDS = float(os.environ.get("GENTACTIX_REQUEST_TIMEOUT_SECONDS", "900"))
from . import llm_settings
LLM_BASE_URL = llm_settings.migrate_endpoint(LLM_BASE_URL)
_LLM_DEFAULT_SETTINGS = {'base_url': LLM_BASE_URL, 'model': LLM_MODEL, 'api_key': LLM_API_KEY,
                         'max_tokens': LLM_MAX_TOKENS, 'context_window': CONTEXT_WINDOW,
                         'timeout_seconds': REQUEST_TIMEOUT_SECONDS,
                         'max_steps': int(os.environ.get('GENTACTIX_MAX_RUNTIME_STEPS', '8')), 'max_tool_calls': 16}
_LLM_BOOT_STAMP = llm_settings.configuration_stamp()
_saved_llm = llm_settings.load()
_LLM_LOAD_ERROR = llm_settings.LOAD_ERROR
ROLE_POLICIES = (_saved_llm or {}).get('role_policies') or {}
RUNTIME_MAX_STEPS = (_saved_llm or {}).get('max_steps', _LLM_DEFAULT_SETTINGS['max_steps'])
RUNTIME_MAX_TOOL_CALLS = (_saved_llm or {}).get('max_tool_calls', _LLM_DEFAULT_SETTINGS['max_tool_calls'])
if _saved_llm:
    LLM_BASE_URL, LLM_MODEL = (_saved_llm[k] for k in ('base_url', 'model'))
    LLM_API_KEY = _saved_llm.get('api_key') or ''
    LLM_MAX_TOKENS, CONTEXT_WINDOW = (_saved_llm[k] for k in ('max_tokens', 'context_window'))
    REQUEST_TIMEOUT_SECONDS = _saved_llm['timeout_seconds']
NATIVE_RUNTIME = os.environ.get("GENTACTIX_NATIVE_RUNTIME", "1").lower() not in ("0", "false", "no")
PLUGIN_DIR = ROOT / "plugins" / "dsh-gentactix"
RUNTIME_STATUS = {"enabled": NATIVE_RUNTIME, "connected": False, "ptc": False}
_run_policies = {}
AFSIM_RUNTIME_ENABLED = False


def enable_afsim_runtime():
    """Enable the project-local MCP overlay under the existing serialized control boundary."""
    global AFSIM_RUNTIME_ENABLED
    if not NATIVE_RUNTIME:
        raise RuntimeError('AFSIM执行需要DSH原生插件，不能通过兼容JSON模式冒充执行')
    from tools.afsim.launch import layout, status
    project = Path(os.environ.get('GENTACTIX_PROJECT_ROOT', ROOT)).resolve()
    try:
        paths = layout(project)
        value = status(paths)
    except (OSError, RuntimeError, ValueError) as exc:
        raise RuntimeError(f'AFSIM本地运行组件检查失败：{exc}') from exc
    if not value.get('available'):
        missing = [str(item) for item in (value.get('missing') or []) if item]
        errors = [str(item) for item in (value.get('errors') or []) if item]
        problems = missing + errors or [str(value.get('note') or '未报告缺失或错误项')]
        raise RuntimeError('AFSIM组件未配置：' + '；'.join(problems))
    if not AFSIM_RUNTIME_ENABLED:
        close_harness()
        AFSIM_RUNTIME_ENABLED = True


def afsim_runtime_selection():
    """Resolve the data root and the selected runtime/engine for the MCP overlay.

    Code assets (launch.py, vendor MCP) stay in the installation root while the
    project argument may be a separate data root. The child receives the exact
    selected runtime and an explicit engine so its layout cannot drift from the
    parent's choice (including GENTACTIX_AFSIM_ROOT overrides).
    """
    from tools.afsim.launch import layout
    project = Path(os.environ.get('GENTACTIX_PROJECT_ROOT', ROOT)).resolve()
    selected = layout(project)
    mode = selected.get('mode')
    kind = selected.get('runtime_kind') or (
        'linux' if mode == 'native-linux' else
        'windows' if mode == 'native-windows' or sys.platform == 'win32' else 'windows')
    engine = ('linux' if kind == 'linux' else
              'windows' if sys.platform == 'win32' else 'wine')
    if not mode:
        mode = ('native-linux' if kind == 'linux' else
                'native-windows' if sys.platform == 'win32' else 'wine-cli')
    return project, selected, mode, kind, engine


def afsim_call(tool, args, *, timeout=15):
    enable_afsim_runtime()
    get_harness()
    for _ in range(40):
        if runtime_bridge.control('/afsim/status').get('connected'):
            break
        time.sleep(.1)
    else:
        raise RuntimeError('DSH未能发现AFSIM MCP执行工具')
    return runtime_bridge.control('/afsim/execute', {'tool': tool, 'args': args}, timeout=timeout)


def role_policy(role="engine", *, tools=False, external=False, process=False, unit=False, planner=False):
    # Reasoning tokens share the output budget on vLLM. A 2048-token chat
    # default exhausted a real four-unit battle query before any final answer.
    defaults = {"engine": LLM_MAX_TOKENS, "strategist": 8192, "chat": 8192, 'connection-test': 512, 'planner': 4096,
                "causal": 8192, "counterfactual": LLM_MAX_TOKENS}
    prefix = "GENTACTIX_" + role.upper()
    saved = ROLE_POLICIES.get(role, {})
    # Medium is the product default; reasoning and final JSON share one cap.
    # Explicit saved choices, including None (inherit DSH), remain authoritative.
    default_effort = 'medium'
    value={"role": role, "max_tokens": min(LLM_MAX_TOKENS, saved.get('max_tokens', int(os.environ.get(prefix + "_MAX_TOKENS", defaults.get(role, LLM_MAX_TOKENS))))),
            "reasoning_effort": saved.get('reasoning_effort', os.environ.get(prefix + "_REASONING_EFFORT") or default_effort),
            "max_steps": RUNTIME_MAX_STEPS,
            "max_tool_calls": RUNTIME_MAX_TOOL_CALLS,
            "allowed_tools": (["read_military_plotting_skill","search_military_symbols","validate_military_plotting"] if role=='map-annotator' else ["read_scenario_skill","get_scenario_basis","update_scenario_configuration","validate_scenario_configuration"] if role=='scenario-builder' else ["get_campaign_lifecycle", "get_force_tasks", "get_campaign_objectives", "get_force_organization", "preview_force_task", "preview_force_conversion", "get_afsim_observation", "get_afsim_changes", "retrieve_history", "evaluate_action"] if external else
                ["get_campaign_lifecycle", "get_force_tasks", "get_campaign_objectives", "get_force_organization", "preview_force_task", "preview_force_conversion", "get_observation", "retrieve_history", "evaluate_action", "inspect_trajectory", "evaluate_counterfactual", "get_afsim_observation", "get_afsim_changes"]) if tools else []}
    if tools and process and role=='engine' and not external:
        # The DSH effect process has a full-effect preview. The AFSIM order /
        # legacy geometry dry-run has a different payload and is not its validator.
        value['allowed_tools']=[name for name in value['allowed_tools'] if name!='evaluate_action']
        value['allowed_tools']+=['preview_turn_effects','amend_turn_effects','submit_turn_report','get_turn_preview']
    if tools and unit and role=='engine':
        value['allowed_tools'] = [name for name in value['allowed_tools'] if name not in ('preview_turn_effects', 'amend_turn_effects', 'submit_turn_report', 'get_turn_preview')]
        value['allowed_tools'].append('submit_unit_order')
    if tools and external and planner and role=='engine' and not unit:
        value['allowed_tools'].append('submit_planner_orders')
    return value

# 项目启动补丁注销shell/文件工具；领域工具只读或修改待校验草稿，不提交战局。
DSH_PERSONA = (
    "你是 GenTactix 战棋推演引擎。严格按用户消息中的任务要求作答："
    "要求 JSON 时只输出 JSON，不输出任何解释文字；要求中文战报时只输出中文正文。"
    "禁止使用 bash、str_replace_editor、浏览器或写文件。"
    "仅当任务明确允许时调用GenTactix领域工具；草稿工具仅修改待校验配置，不能写现有战局；否则直接作答。"
    "应用层 JSON 工具协议与原生工具是不同模式，严格按当前任务要求执行。"
)

_lock = threading.Lock()
_notices_lock = threading.Lock()
_progress_lock = threading.Lock()
_harness: DeepSeekHarness | None = None

# 无 Streamlit 时引擎侧提示收集到这里，由后端转交前端显示。
ENGINE_NOTICES: list[dict] = []


def notice_sink():
    return notice_buffer.current_or(ENGINE_NOTICES)


def drain_notices() -> list[dict]:
    """取走并清空引擎/地理层积压的提示。"""
    scoped = notice_buffer.current_or(None)
    if scoped is not None:
        return scoped.drain()
    from gentactix import geo
    with _notices_lock:
        notices = ENGINE_NOTICES[:] + geo.GEO_NOTICES[:]
        ENGINE_NOTICES.clear()
        geo.GEO_NOTICES.clear()
    return notices


def get_harness() -> DeepSeekHarness:
    """惰性启动并复用单个 dsh sdk-minimal 进程（JSON-RPC over stdio）。"""
    global _harness
    if _LLM_LOAD_ERROR:
        raise HarnessRunError('模型配置读取失败：' + _LLM_LOAD_ERROR + '；未连接默认模型地址，请在模型配置中修正。')
    if _harness is not None:
        return _harness
    Path(DSH_WORKSPACE).mkdir(parents=True, exist_ok=True)
    extra_env = {}
    ready_file = Path(DSH_HOME) / f"gentactix-control-{uuid.uuid4().hex}.json"
    if NATIVE_RUNTIME:
        Path(DSH_HOME).mkdir(parents=True, exist_ok=True)
        launch_patch = Path(DSH_HOME) / "gentactix-runtime.patch.yml"
        entry = ROOT / 'plugins/dsh-afsim/index.mjs' if AFSIM_RUNTIME_ENABLED else PLUGIN_DIR / 'index.mjs'
        launch_patch.write_text((PLUGIN_DIR / 'launch.patch.yml').read_text().replace(
            '__GENTACTIX_NATIVE_PLUGIN__', json.dumps(str(entry))))
    extra_patches = json.loads(os.environ.get('GENTACTIX_DSH_PATCHES', '[]'))
    if not isinstance(extra_patches, list) or not all(isinstance(p, str) for p in extra_patches):
        raise ValueError('GENTACTIX_DSH_PATCHES必须为补丁路径的JSON数组')
    from .llm_transport import provider_overlay
    transport = provider_overlay(LLM_BASE_URL, LLM_MODEL, CONTEXT_WINDOW, LLM_MAX_TOKENS)
    if transport:
        Path(DSH_HOME).mkdir(parents=True, exist_ok=True)
        transport_patch = Path(DSH_HOME) / 'gentactix-transport.patch.json'
        transport_patch.write_text(json.dumps(transport), encoding='utf-8')
        extra_patches.insert(0, str(transport_patch))
    if AFSIM_RUNTIME_ENABLED:
        project, selected, _mode, _kind, engine = afsim_runtime_selection()
        afsim_patch = Path(DSH_HOME) / 'gentactix-afsim.patch.json'
        command_args = [str(ROOT / 'tools/afsim/launch.py'), '--mcp']
        if getattr(sys, 'frozen', False):
            command_args = ['--afsim-mcp']
        afsim_env = {'GENTACTIX_PROJECT_ROOT': str(project),
                     'GENTACTIX_AFSIM_ENGINE': engine}
        if selected.get('runtime'):
            afsim_env['GENTACTIX_AFSIM_RUNTIME_ROOT'] = str(selected['runtime'])
        afsim_patch.write_text(json.dumps([{'insert': [{'id': 'gentactix-afsim-mcp',
            'name': '@deepseek-ai/dsh-mcp-client', 'config': {'serverName': 'afsim',
            'transport': 'stdio', 'command': sys.executable, 'args': command_args,
            'env': afsim_env, 'cwd': str(project), 'toolCallTimeoutMs': 130000,
            'failOnStartupError': True}}]}]))
        extra_patches.append(str(afsim_patch))
    try:
        if NATIVE_RUNTIME:
            extra_env = runtime_bridge.launch_env(ready_file)
        _harness = DeepSeekHarness(
            provider="deepseek-official",
            model=LLM_MODEL,
            base_url=LLM_BASE_URL,
            # The DSH adapter requires a nonempty credential even for keyless vLLM.
            api_key=LLM_API_KEY or ('' if urlsplit(LLM_BASE_URL).hostname == 'api.deepseek.com' else 'EMPTY'),
            max_tokens=LLM_MAX_TOKENS,
            profile="sdk-minimal",
            patches=(*((str(launch_patch),) if NATIVE_RUNTIME else ()), *extra_patches),
            dsh_home=DSH_HOME,
            cwd=DSH_WORKSPACE,
            env={
                "DSH_SYSTEM_PROMPT": DSH_PERSONA,
                # 局域网模型不在适配器建议目录里，显式声明上下文容量
                "DSH_CONTEXT_WINDOW": str(CONTEXT_WINDOW),
                **extra_env,
            },
            request_timeout_seconds=REQUEST_TIMEOUT_SECONDS,
        )
        _harness.start()
        if NATIVE_RUNTIME:
            for _ in range(50):
                if ready_file.is_file():
                    break
                time.sleep(.02)
            status = runtime_bridge.connect(ready_file)
            RUNTIME_STATUS.update(status, enabled=True, connected=True)
            ready_file.unlink(missing_ok=True)
    except Exception:
        if hasattr(_harness, 'client') and hasattr(_harness.client, '_runtime_diagnostics'):
            try:
                RUNTIME_STATUS['diagnostic'] = _harness.client._runtime_diagnostics()
            except Exception:
                RUNTIME_STATUS.pop('diagnostic', None)
        try:
            if _harness is not None:
                _harness.close()
        except Exception:
            pass
        finally:
            _harness = None
            runtime_bridge.close()
            ready_file.unlink(missing_ok=True)
            RUNTIME_STATUS["connected"] = False
        raise
    return _harness


def close_harness() -> None:
    global _harness
    try:
        if _harness is not None:
            _harness.close()
    finally:
        _harness = None
        _role_sessions.clear()
        _role_amnesia.clear()
        runtime_bridge.close()
        RUNTIME_STATUS["connected"] = False


# ==========================================
# 🧬 持续角色会话：战局 id + 角色 → 稳定的 DSH 会话（跨回合记忆）
# ==========================================
# 默认关：旧单发路径保持「每次新会话」的既有行为与测试。
# 开启后推演/复盘/问答各自绑定一个稳定会话，harness 保留其历史；
# 智能体模式（agent_tools）不受此开关影响，无条件用角色会话。
PERSIST_ROLES = os.environ.get("GENTACTIX_PERSIST_ROLES", "0") not in ("", "0", "false", "no")

_role_sessions: dict[str, object] = {}
_role_amnesia: set[str] = set()   # 刚被重建（历史没恢复成）的角色会话


def role_session_id(battle_session_id: str, role: str) -> str:
    """战局会话 id 天然唯一 ⇒ 角色会话绝不跨战局串上下文。"""
    return f"gentactix-{battle_session_id}-{role}"


def get_role_session(role_id: str):
    """进程内已持有 → 复用；否则从磁盘恢复；恢复失败 → 新建 + 可见警告。

    绝不静默失忆：resume 失败（会话不存在、崩溃后残留 session.lock 被占用）
    会进 ENGINE_NOTICES，并由 consume_role_amnesia 通知调用方注入决策摘要。
    """
    harness = get_harness()
    session = _role_sessions.get(role_id)
    if session is not None:
        return session
    try:
        session = harness.resume_session(role_id)
    except Exception as exc:  # noqa: BLE001
        notice_sink().append({
            "level": "warning",
            "message": (f"🧬 角色会话 `{role_id}` 无法恢复（{type(exc).__name__}: {exc}），"
                        "已新建 —— 该角色跨回合记忆丢失，任务消息仍自含、推演可继续。"),
        })
        _role_amnesia.add(role_id)
        session = harness.start_session(role_id)
    _role_sessions[role_id] = session
    return session


def forget_role_sessions(battle_prefix: str) -> None:
    """重新开局：丢弃进程内该战局的旧角色会话。

    DSH 会话没有清除 API，靠 id 里的 epoch 换出新会话天然隔离；
    这里只保证旧对象不再被复用、注册表不泄漏。
    """
    for rid in tuple(_role_sessions):
        if rid.startswith(f"gentactix-{battle_prefix}"):
            _role_sessions.pop(rid, None)
            _role_amnesia.discard(rid)


def consume_role_amnesia(role_id: str) -> bool:
    """True = 该角色会话刚被重建；调用方应在下一提示前注入既往决策摘要。"""
    if role_id in _role_amnesia:
        _role_amnesia.discard(role_id)
        return True
    return False


def _role_is_warm(role_id: str) -> bool:
    """角色会话已在进程内且记忆完好（问答可只发问题，不重灌上下文）。"""
    return role_id in _role_sessions and role_id not in _role_amnesia


# ==========================================
# 👁️ 执行观测：事件流 → 可见提示 + 元数据（观测与控制层的地基）
# ==========================================
class RunObserver:
    """一次模型操作（可含多次往返）的观测器。

    - `turn/start` → info「模型开始思考」；`step/start` 每 5 步节流一条，不刷屏；
    - `assistant/message.data.usage.totalTokens` 累计，越过上下文窗口 70%
      → 一次性 warning —— 窗口溢出导致的静默截断必须提前说出口；
    - 调用结束由 main.py 取 `meta()` 存进 `session["engine_last_meta"]`，
      快照透出为 `engine_meta`，前端 caption strip 显示「finish · steps · 用时」；
    - `progress` 是可变字典，main.py 在调用前挂到 `session["progress"]`，
      观测器边跑边更新（数据通路先建，前端轮询本轮不做）。
    """

    def __init__(self, label: str):
        self.label = label
        # SDK notifications can run on a reader thread without the request context.
        self._notice_sink = notice_sink()
        self.turns = 0
        self.steps = 0
        self.total_tokens = 0
        self.last_finish = None
        self.elapsed_ms = 0.0
        self._warned_ctx = False
        self.progress: dict = {"label": label, "turns": 0, "steps": 0, "tokens": 0}
        self.operation_id = uuid.uuid4().hex
        self.started_at_ms = int(time.time()*1000)
        self._clock_started = time.monotonic()
        self.progress.update(operation_id=self.operation_id,started_at_ms=self.started_at_ms)
        self.runs = []
        self.tool_executions = []
        self.active_sessions = set()
        self._events = {}
        self.empty_recoveries = 0
        self.json_recoveries = 0
        self.cancel_requested = False
        self.archive_checkpoint_published = False
        self._runtime_sequences = {}

    def snapshot_progress(self) -> dict:
        with _progress_lock:
            return dict(self.progress)

    def _update_runtime_progress(self, sid, event):
        """Project native events only; DSH owns retry, compaction and scheduling."""
        seq = event.get('seq')
        if isinstance(seq, int) and not isinstance(seq, bool):
            if seq <= self._runtime_sequences.get(sid, -1):
                return
            self._runtime_sequences[sid] = seq
        kind = event.get('type')
        data = event.get('data') if isinstance(event.get('data'), dict) else {}
        state = {'turn/start':'thinking', 'step/start':'thinking',
                 'llm/retry':'retry_wait', 'llm/retry-started':'retrying',
                 'compaction/start':'compacting', 'compaction/end':'thinking',
                 'turn/end':'checking'}.get(kind)
        if kind == 'assistant/message' and not data.get('interrupted'):
            state = 'receiving'
        if not state:
            return
        if kind == 'compaction/end' and data.get('error'):
            state = 'compaction_failed'
        with _progress_lock:
            self.progress['runtime_state'] = state
            if kind == 'llm/retry':
                for source, target in [('retry','retry_attempt'), ('delayMs','retry_delay_ms')]:
                    value = data.get(source)
                    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                        self.progress[target] = value
            elif state not in ('retry_wait', 'retrying'):
                self.progress.pop('retry_attempt', None)
                self.progress.pop('retry_delay_ms', None)

    def record_result(self, result, *, parent=None):
        sid = str(getattr(result, 'session_id', '') or '')
        for event in getattr(result, 'events', []):
            if isinstance(event, dict) and isinstance(event.get('seq'), int):
                key = (sid, event['seq'], event.get('type'))
                if key not in self._events:
                    self.on_notification(SimpleNamespace(method='session.event', payload={'sessionId': sid, 'event': event}))
        events = [extensions.event_summary(e, sid) for e in getattr(result, 'events', []) if isinstance(e, dict)]
        seqs = [e['seq'] for e in events if isinstance(e.get('seq'), int)]
        self.runs.append({'id': f'{self.operation_id}:r{len(self.runs)+1}', 'session_id': sid,
                          'parent': parent, 'finish_reason': getattr(result, 'finish_reason', None),
                          'first_seq': min(seqs) if seqs else None, 'last_seq': max(seqs) if seqs else None,
                          'event_count': len(events), 'events': events,
                          'evidence': 'dsh_session_events' if seqs else 'no_sequence_evidence'})

    def record_failure(self, exc):
        # A recovery operation may already contain a rejected completed run.
        # Keep that attempt separate from a later transport/runtime failure.
        recorded = {(e.get('session_id'), e.get('seq'), e.get('type'))
                    for run in self.runs for e in run.get('events', [])
                    if isinstance(e.get('seq'), int)}
        events = [e for e in self._events.values()
                  if (e.get('session_id'), e.get('seq'), e.get('type')) not in recorded]
        if events:
            self.runs.append({'id': f'{self.operation_id}:r{len(self.runs)+1}', 'session_id': events[-1]['session_id'],
                              'finish_reason': 'failed', 'events': events, 'event_count': len(events),
                              'first_seq': events[0].get('seq'), 'last_seq': events[-1].get('seq'),
                              'error': extensions.safe(str(exc)[:500]), 'evidence': 'dsh_session_events'})

    def on_notification(self, notification) -> None:
        if getattr(notification, "method", None) != "session.event":
            return
        payload = getattr(notification, "payload", None) or {}
        event = payload.get("event")
        if not isinstance(event, dict):
            return
        sid = str(payload.get('sessionId') or '')
        self._update_runtime_progress(sid, event)
        row = extensions.event_summary(event, sid)
        self._events[(sid, event.get('seq', len(self._events)), event.get('type'))] = row
        etype = event.get("type")
        if etype == "turn/start":
            self.turns += 1
            self._notice_sink.append({"level": "info",
                                   "message": f"🔄 {self.label}：模型开始思考（第 {self.turns} 轮）"})
        elif etype == "step/start":
            self.steps += 1
            if self.steps % 5 == 1:  # 节流：每 5 步透一条
                self._notice_sink.append({"level": "info",
                                       "message": f"⏳ {self.label}：推理进行中（第 {self.steps} 步）"})
        elif etype == "assistant/message":
            data = event.get("data") if isinstance(event.get("data"), dict) else {}
            usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
            total = usage.get("totalTokens")
            if isinstance(total, (int, float)) and total > self.total_tokens:
                self.total_tokens = int(total)
            if (not self._warned_ctx and self.total_tokens
                    and self.total_tokens >= 0.7 * CONTEXT_WINDOW):
                self._warned_ctx = True
                self._notice_sink.append({
                    "level": "warning",
                    "message": (f"📏 上下文已用 {self.total_tokens}/{CONTEXT_WINDOW} token（超 70%），"
                                "后续回合可能被窗口溢出截断；建议尽快收尾或重新开局。")})
        self.progress.update({"turns": self.turns, "steps": self.steps,
                              "tokens": self.total_tokens})

    def clock_snapshot(self) -> dict:
        """Whole operation duration; the existing elapsed_ms counts SDK calls."""
        elapsed=max(0,int((time.monotonic()-self._clock_started)*1000))
        return dict(operation_id=self.operation_id,started_at_ms=self.started_at_ms,
                    wall_elapsed_ms=elapsed,clock_sampled_at_ms=self.started_at_ms+elapsed)

    def meta(self) -> dict:
        return {"label": self.label, "finish_reason": self.last_finish,
                "turns": self.turns, "steps": self.steps,
                "tokens": self.total_tokens, "elapsed_ms": int(self.elapsed_ms),
                "operation_id": self.operation_id, "trace_runs": len(self.runs),
                "empty_recoveries": self.empty_recoveries,
                "json_recoveries": self.json_recoveries,**self.clock_snapshot()}


class HarnessRunError(RuntimeError):
    """Public, sanitized guidance derived from a runtime finish event."""

    def __init__(self, message: str, *, code: str = ''):
        super().__init__(message)
        self.code = code


class EmptyFinalResponseError(HarnessRunError):
    """Completed run without public output; retain evidence without exposing reasoning."""

    def __init__(self, result):
        self.result = result
        self.diagnostics = empty_output_diagnostics(result)
        detail = '最后消息仅有推理块，没有正文' if self.diagnostics['reasoning_only'] else '没有可用正文'
        super().__init__(f'harness 已结束（finish_reason=completed），但{detail}；'
                         '候选未提交，原战局保留。这不等于连接失败或输出预算耗尽。')


def empty_output_diagnostics(result):
    events = [e for e in (getattr(result, 'events', None) or []) if isinstance(e, dict)]
    last = next((e.get('data') for e in reversed(events) if e.get('type') == 'assistant/message'), {})
    last = last if isinstance(last, dict) else {}
    owner = last.get('message') if isinstance(last.get('message'), dict) else last
    blocks = owner.get('content') if isinstance(owner.get('content'), list) else []
    blocks = [b for b in blocks if isinstance(b, dict) and isinstance(b.get('text'), str)]
    reasoning_chars = sum(len(b['text']) for b in blocks if b.get('type') == 'reasoning')
    text_chars = sum(len(b['text'].strip()) for b in blocks if b.get('type') == 'text')
    usage = last.get('usage') if isinstance(last.get('usage'), dict) else {}
    return {'reasoning_only': reasoning_chars > 0 and text_chars == 0,
            'reasoning_characters': reasoning_chars, 'text_characters': text_chars,
            'output_tokens': usage.get('outputTokens'),
            'compactions': sum(e.get('type') == 'compaction/end' for e in events)}


def _gate(result):
    """结束原因与空文本的统一门控（complete_ex / run_role 共用）。"""
    if result.finish_reason not in _OK_FINISH_REASONS:
        code = ''
        for event in reversed(getattr(result, 'events', []) or []):
            data = event.get('data') or {}
            reason = data.get('reason')
            error = reason.get('error') if isinstance(reason, dict) else None
            if isinstance(error,dict) and error.get('message')=='GenTactix 模型步骤预算已用尽':
                code='GENTACTIX_STEP_BUDGET'
                break
            if isinstance(error, dict) and isinstance(error.get('code'), str):
                code = error['code']
                break
            if event.get('type') == 'llm/retry' and isinstance(data.get('failure'), dict):
                code = str(data['failure'].get('code') or '')
        hints = {
            'GENTACTIX_STEP_BUDGET':'本次领域步骤预算已用尽，候选未提交；请检查工具参数反馈与分片任务，重试时保留原战局和思考强度。这不是模型连接失败。',
            'MISSING_CREDENTIAL': '当前接口缺少API Key，请打开「模型配置」填写有效密钥后测试连接。',
            'TRANSPORT': '无法连接当前LLM接口，请在「模型配置」核对API地址、服务状态和网络，并测试当前连接。',
            'AUTH': 'LLM接口鉴权失败，请在「模型配置」检查密钥。',
            'AUTHENTICATION': 'LLM接口鉴权失败，请在「模型配置」检查密钥。',
            'UNSUPPORTED_REASONING_EFFORT': ('当前模型适配器不支持所选思考强度，请在「模型配置」选择服务支持的强度或继承DSH默认；'
                                           '系统未自动降低或替换该设置。'),
            'HTTP_404': ('LLM接口返回404：当前API地址没有所需的模型路由。'
                         'DeepSeek官方Messages接口请使用 https://api.deepseek.com/anthropic；'
                         'vLLM请核对OpenAI兼容地址（通常以 /v1 结尾）。'),
        }
        hint = hints.get(code, '请打开「模型配置」测试当前连接，核对接口、模型ID、密钥和输出预算。')
        if result.finish_reason == 'max-tokens':
            usage = next(((event.get('data') or {}).get('usage') or {} for event in reversed(getattr(result, 'events', []) or [])
                          if event.get('type') == 'assistant/message'), {})
            used = usage.get('outputTokens')
            consumed = f'（本次模型输出 {used} token）' if type(used) is int else ''
            hint = (f'输出预算耗尽{consumed}，推理与最终正文共用此预算。'
                    '请在「模型配置」同时检查全局与当前角色上限（推演为战场裁决），提高预算或减少单次生成内容后重试；'
                    '失败输出不会提交，原战局保留。')
        raise HarnessRunError(
            f"harness 未完成（finish_reason={result.finish_reason}），"
            f"本次输出已拒收；{hint}", code=code)
    if not result.final_response.strip():
        raise EmptyFinalResponseError(result)
    return result


def run_role(role_id: str, prompt: str, *, on_notification=None):
    """在角色会话里跑一轮：同会话跨回合，harness 保留该角色历史。"""
    session = get_role_session(role_id)
    _configure_runtime(role_id)
    with _lock:
        result = session.run(prompt, on_notification=on_notification)
    return _gate(result)


# 实测 15 个会话里 turn/end 只出现过 completed；error / max-tokens / None
# 一律视为失败 —— 宁可报错也不放行半截 JSON（截断的 updated_state 比
# 一次可见的失败破坏力大得多）。未来出现良性结束原因时在此单点放宽。
_OK_FINISH_REASONS = {"completed"}


def complete_ex(prompt: str, *, session_id: str | None = None,
                on_notification=None):
    """单轮 harness 调用，返回完整 RunResult（结束原因与空文本门控都在这一处）。"""
    harness = get_harness()
    session_id = session_id or f"gentactix-{uuid.uuid4().hex}"
    _configure_runtime(session_id)
    with _lock:
        result = harness.run(
            prompt,
            session_id=session_id,
            on_notification=on_notification)
    return _gate(result)


def _configure_runtime(session_id):
    if NATIVE_RUNTIME and RUNTIME_STATUS.get('connected'):
        runtime_bridge.control('/configure', {'session_id': session_id,
                                             'policy': _run_policies.get(session_id) or role_policy()})


def cancel_observer(observer):
    results = []
    if observer is not None:
        observer.cancel_requested = True
        for sid in tuple(observer.active_sessions):
            try:
                results.append(runtime_bridge.control('/cancel', {'session_id': sid}))
            except Exception as exc:
                results.append({'ok': False, 'mode': 'cooperative', 'error': str(exc)[:250]})
    return results


def fork_run(parent, prompt, observer, *, role='counterfactual', context=None):
    """Native AgentRegistry fork from an exact completed DSH event prefix."""
    harness = get_harness()
    if not NATIVE_RUNTIME or not RUNTIME_STATUS.get('connected'):
        raise RuntimeError('原生分支插件未连接；不能将独立会话冒充DSH fork')
    parent_id = parent['session_id']
    if parent_id not in _role_sessions:
        # One-shot SDK runs also create live native Agents, without a Python
        # role handle. Ask the owning registry before attempting restoration:
        # resume rejects an already-live Agent. After restart require the exact
        # durable history; never replace a missing parent with an empty session.
        state = runtime_bridge.control('/session-state', {'session_id': parent_id})
        if not state.get('live'):
            _role_sessions[parent_id] = harness.resume_session(parent_id)
    sid = f'gentactix-cf-{uuid.uuid4().hex}'
    return _native_control_run(sid, '/fork-run', {
        'parent_session_id': parent['session_id'], 'boundary': parent['last_seq'],
        'session_id': sid, 'prompt': prompt,
        'policy': role_policy(role, tools=context is not None)}, observer, context=context,
        parent={'session_id': parent['session_id'], 'seq': parent['last_seq'],
                'kind': 'native_agent_factory_seed'})


def _unit_session(binding, *, context=None, namespace=None, role='engine', parent_session_id=None):
    get_harness()
    if not NATIVE_RUNTIME or not RUNTIME_STATUS.get('connected'):
        raise RuntimeError('原生单位Agent插件未连接，不回退为批量模型假身份')
    prefix = f'gentactix-unit-{namespace}-' if namespace else 'gentactix-unit-'
    sid = binding.get('session_id') if binding else prefix + uuid.uuid4().hex
    if not isinstance(sid, str) or not sid.startswith(prefix):
        raise ValueError('单位原生会话绑定与战局/单位身份不匹配，禁止恢复别的角色上下文')
    policy = role_policy(role, tools=context is not None,
        external=bool(context and context.get('session', {}).get('execution_backend') == 'afsim'),
        unit=bool(context and context.get('unit_order')),
        planner=bool(context and context.get('planner_orders')))
    try:
        lifecycle = runtime_bridge.control('/unit-session', {'operation': 'inspect', 'session_id': sid})
    except Exception:
        try:
            lifecycle = runtime_bridge.control('/unit-session', {
                'operation': 'resume' if binding else 'create', 'session_id': sid,
                'cwd': DSH_WORKSPACE,
                **({'parent_session_id':parent_session_id} if parent_session_id else {}),
                'agent_options': {'provider': 'deepseek-official', 'model': LLM_MODEL}, 'policy': policy})
        except Exception as exc:
            if binding:
                raise RuntimeError('原生单位会话无法恢复，原战局未改。可关闭该单位Agent，或在指挥面板明确重建会话记忆；不会自动新建冒充恢复。') from exc
            raise
    return sid,lifecycle,policy


def restore_unit_session(binding, *, context=None, namespace=None, role='engine', parent_session_id=None):
    """Restore the owning Native registry handle without asking the model again."""
    sid,lifecycle,_=_unit_session(binding,context=context,namespace=namespace,role=role,parent_session_id=parent_session_id)
    return {'session_id':sid,'factory':lifecycle['factory'],'persistence':'session_journal',
            **({'parent_session_id':parent_session_id} if parent_session_id else {})}


def unit_run(binding, prompt, observer, *, context=None, namespace=None, role='engine', parent_session_id=None, dispose_on_failure=False,on_session=None):
    """Native work-unit context or exact journal resume; no cloned parent chat."""
    sid,lifecycle,policy=_unit_session(binding,context=context,namespace=namespace,role=role,parent_session_id=parent_session_id)
    result_binding={'session_id':sid,'factory':lifecycle['factory'],'persistence':'session_journal',
                    **({'parent_session_id':parent_session_id} if parent_session_id else {})}
    try:
        if on_session:on_session(copy.deepcopy(result_binding))
        result = _native_control_run(sid, '/unit-run', {'session_id': sid, 'prompt': prompt,
            'policy': policy}, observer, context=context,
            parent={'session_id':parent_session_id,'kind':'native_agent_registry_child'} if parent_session_id else None)
    except Exception:
        if dispose_on_failure and not binding:dispose_unit_sessions({'failed':{'session_id':sid}})
        raise
    return result,result_binding


def dispose_unit_sessions(bindings):
    """Release only live owned native handles; journals remain available as evidence."""
    if not RUNTIME_STATUS.get('connected'):
        return
    for binding in bindings.values():
        try:
            runtime_bridge.control('/unit-session', {'operation': 'dispose', 'session_id': binding['session_id']})
        except Exception:
            notice_sink().append({'level': 'info', 'message': '旧单位Agent已不在运行时；持久化日志保留'})


def _native_control_run(sid, endpoint, body, observer, *, context=None, parent=None):
    """Shared native event/cancel/gate adapter for forks and unit Agents."""
    harness = get_harness()
    observer.active_sessions.add(sid)
    if context is not None:
        runtime_bridge.bind(sid, context)
    t0 = time.monotonic()
    subscription = harness.client.subscribe_session_notifications(sid)
    stop = threading.Event()
    def consume():
        while not stop.wait(.05):
            try:
                subscription.drain(observer.on_notification)
            except Exception:
                return
    reader = threading.Thread(target=consume, daemon=True)
    reader.start()
    try:
        if observer.cancel_requested:
            raise RuntimeError('用户已取消原生运行')
        try:
            payload = runtime_bridge.control(endpoint, body, timeout=REQUEST_TIMEOUT_SECONDS)
        except Exception:
            try:
                runtime_bridge.control('/cancel', {'session_id': sid}, timeout=5)
            except Exception:
                pass
            raise
        stop.set()
        reader.join(timeout=.5)
        subscription.drain(observer.on_notification)
        result = SimpleNamespace(**payload)
        observer.record_result(result, parent=parent)
        observer.last_finish = result.finish_reason
        try:
            return _gate(result)
        except EmptyFinalResponseError:
            if context and context.get('unit_order'):
                from . import unit_order_submission
                # Only this completed Native run can replace its empty ack.
                current = SimpleNamespace(runs=[observer.runs[-1]])
                if unit_order_submission.submitted(current, context):
                    observer.runs[-1].update(final_format='native_unit_order_tool')
                    return result
            if context and context.get('planner_orders'):
                from . import unit_order_submission
                if unit_order_submission.submitted_planner(observer, context):
                    observer.runs[-1].update(final_format='native_planner_order_tool')
                    return result
            raise
    finally:
        stop.set()
        reader.join(timeout=.5)
        subscription.close()
        observer.active_sessions.discard(sid)
        observer.elapsed_ms += (time.monotonic()-t0)*1000
        runtime_bridge.unbind(sid)


def _run_brain(prompt: str, role_id: str | None, on_notification=None,
               observer: RunObserver | None = None, role='engine', native_context=None,
               cancel_check=None):
    """三脑统一出口：有角色会话 → 同会话续写；没有 → 一次性新会话（旧行为）。

    observer 存在时：事件流挂观测器，并累计用时 / 记录结束原因（meta 单点）。
    """
    if observer is not None:
        on_notification = observer.on_notification
    sid = role_id or f'gentactix-{uuid.uuid4().hex}-{role}'
    _run_policies[sid] = role_policy(role, tools=native_context is not None,
        external=bool(native_context and native_context.get('session', {}).get('execution_backend') == 'afsim'),
        process=bool(native_context and native_context.get('turn_preview')),
        planner=bool(native_context and native_context.get('planner_orders')))
    if native_context and (native_context.get('session', {}).get('war_state') or {}).get('history_replay'):
        # Source frames expose the existing readers, never action previews or
        # proposal/submission tools, regardless of the optional executor.
        _run_policies[sid]['allowed_tools'] = [
            'get_afsim_observation', 'get_afsim_changes', 'get_observation', 'retrieve_history']
    if native_context is not None:
        runtime_bridge.bind(sid, native_context)
    if observer is not None:
        observer.active_sessions.add(sid)
    t0 = time.monotonic()
    def cancelled():
        return bool((observer is not None and observer.cancel_requested)
                    or (cancel_check is not None and cancel_check()))
    try:
        current_prompt = prompt
        for attempt in range(2):
            if cancelled():
                raise RuntimeError('用户已取消，空正文恢复未执行，战局未改动')
            try:
                if role_id:
                    result = run_role(sid, current_prompt, on_notification=on_notification)
                else:
                    result = complete_ex(current_prompt, session_id=sid, on_notification=on_notification)
            except EmptyFinalResponseError as exc:
                if observer is not None:
                    observer.last_finish = 'completed_without_text'
                    observer.record_result(exc.result)
                    if native_context and native_context.get('turn_preview'):
                        from . import turn_preview
                        if turn_preview.submitted_report(observer,native_context):
                            observer.last_finish='completed'
                            observer.runs[-1].update(final_format='native_report_tool')
                            observer.progress.pop('phase',None)
                            return exc.result
                    if native_context and native_context.get('planner_orders'):
                        from . import unit_order_submission
                        if unit_order_submission.submitted_planner(observer,native_context):
                            observer.last_finish='completed'
                            observer.runs[-1].update(final_format='native_planner_order_tool')
                            observer.progress.pop('phase',None)
                            return exc.result
                    observer.runs[-1].update(accepted=False, rejection='empty_final_response',
                                             output_diagnostics=exc.diagnostics)
                if attempt or (observer is not None and observer.empty_recoveries >= 1):
                    raise HarnessRunError('模型正常结束但仍无可用正文；本次操作的1次自动恢复额度已用完，'
                                          '原战局未提交、未推进。请稍后重试；无需因此降低思考强度或重置战局。') from exc
                if cancelled():
                    raise RuntimeError('用户已取消，不再恢复空正文，战局未改动') from exc
                if observer is not None:
                    observer.empty_recoveries += 1
                    observer.progress.update(phase='empty_output_recovery', recovery_attempt=1)
                notice_sink().append({'level': 'warning', 'message':
                    '模型结束但未给出正文，正在同一会话自动恢复1次；保留原战局、思考强度和输出预算。'})
                current_prompt = ('【空正文恢复：此前候选未提交】\n'
                    '上次调用已结束，但没有最终正文。不要只给推理或重复工具调用；'
                    '依据下面重申的任务和已提交状态，返回该任务要求的完整最终正文/JSON。'
                    '这是同一次操作的恢复，不是新的战局回合，禁止再次累加时间、伤亡或补给消耗。'
                    '不要输出内部推理。\n\n' + prompt)
                continue
            if observer is not None:
                observer.last_finish = result.finish_reason
                observer.record_result(result)
                observer.progress.pop('phase', None)
            return result
    except Exception as exc:
        if observer is not None and not isinstance(exc.__cause__, EmptyFinalResponseError):
            observer.record_failure(exc)
        raise
    finally:
        _run_policies.pop(sid, None)
        runtime_bridge.unbind(sid)
        if observer is not None:
            observer.elapsed_ms += (time.monotonic() - t0) * 1000
            observer.active_sessions.discard(sid)


def complete(prompt: str) -> str:
    """单轮 harness 调用，返回最终 assistant 文本（语义与旧版一致）。"""
    return complete_ex(prompt).final_response


def extract_reasoning(events) -> str:
    """从最后一个 assistant/message 事件里收集 type=="reasoning" 的文本块。

    思维链不在 RunResult 顶层字段，而是随事件流的 content 块到达
    （SDK 的 final_response 同形状地只取 text 块，reasoning 块由本函数取）。
    """
    for event in reversed(list(events or [])):
        if not isinstance(event, dict) or event.get("type") != "assistant/message":
            continue
        data = event.get("data")
        if not isinstance(data, dict):
            continue
        message = data.get("message")
        content_owner = message if isinstance(message, dict) else data
        content = content_owner.get("content")
        if not isinstance(content, list):
            continue
        parts = [str(block.get("text") or "") for block in content
                 if isinstance(block, dict) and block.get("type") == "reasoning"]
        return "\n\n".join(p for p in parts if p)
    return ""


class JSONOutputError(ValueError):
    """A completed public reply failed parsing, distinct from runtime failure."""

    def __init__(self, message, *, raw_text, reason, position=None):
        super().__init__(message)
        self.diagnostics = dict(characters=len(raw_text), reason=reason, position=position)


def parse_json_object(raw_text: str) -> dict:
    """从模型回复里抽取 JSON 对象（markdown 围栏 / 裸文本兜底），失败必报错。"""
    clean_text = raw_text.strip()
    if clean_text.startswith("```"):
        clean_text = clean_text.split("\n", 1)[-1].rsplit("```", 1)[0]

    start_idx = clean_text.find('{')
    end_idx = clean_text.rfind('}')

    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        try:
            return json.loads(clean_text[start_idx:end_idx + 1])
        except json.JSONDecodeError as exc:
            raise JSONOutputError(f"AI 返回的 JSON 无法解析：{exc}\n原始回复：\n{raw_text}",
                                  raw_text=raw_text, reason=exc.msg, position=exc.pos) from exc
    raise JSONOutputError(f"未能提取到有效的 JSON。AI 原始回复：\n{raw_text}",
                          raw_text=raw_text, reason='missing_complete_object')


# ==========================================
# 🧠 引擎 A：JSON 战局推演（含坐标反思循环）
# ==========================================
def json_recovery_prompt(prompt, error, observer=None, *, cancel_check=None):
    """One shared operation allowance; ask the runtime, never repair its text."""
    if (cancel_check and cancel_check()) or (observer is not None and observer.cancel_requested):
        raise RuntimeError('已取消过程推演，不再恢复最终JSON，候选未提交') from error
    if observer is not None and observer.json_recoveries>=1:
        raise ValueError('本次操作最终JSON恢复额度已用完，原战局未提交、未推进') from error
    if observer is not None:
        observer.json_recoveries+=1
        observer.progress.update(phase='json_output_recovery',recovery_attempt=1)
    notice_sink().append(dict(level='warning',message=
        '模型最终JSON不完整或格式无效，正在同一操作中恢复1次；原战局和命令未提交，保留思考强度与输出预算。'))
    return prompt+('\n【最终JSON恢复：原候选未提交】上次调用完成，但最终答复未能解析为JSON；'
        '这是同一次操作，不是新的战局回合，不再次累加时间、伤亡、任务次数或库存消耗。'
        '保留上文轮初世界、已确认命令和本次操作上下文，返回完整合法JSON，不只补写结尾。'
        '不要输出内部推理或从失败文本猜测/修复状态。解析原因：'+error.diagnostics['reason'])


def get_ai_response(prompt: str, role_id: str | None = None,
                    observer: RunObserver | None = None, native_context=None, cancel_check=None) -> dict:
    """优先读取本操作Native结构化候选；旧协议仍严格抽取JSON。"""
    result = _run_brain(prompt, role_id, observer=observer, native_context=native_context,
                        cancel_check=cancel_check)
    if observer is not None and native_context and native_context.get('turn_preview'):
        from . import turn_preview
        submitted=turn_preview.submitted_report(observer,native_context)
        if submitted:
            if observer.runs:observer.runs[-1].update(final_format='native_report_tool')
            return submitted[0]
    if observer is not None and native_context and native_context.get('planner_orders'):
        from . import unit_order_submission
        submitted=unit_order_submission.submitted_planner(observer,native_context)
        if submitted:
            observer.runs[-1].update(final_format='native_planner_order_tool')
            return submitted[0]
    try:
        value = parse_json_object(result.final_response)
        if observer is not None and native_context and native_context.get('planner_orders') and observer.runs:
            observer.runs[-1].update(final_format='legacy_planner_json')
        return value
    except JSONOutputError as exc:
        if observer is not None and observer.runs:
            observer.runs[-1].update(accepted=False, rejection='invalid_final_json',
                                    output_diagnostics=exc.diagnostics)
        raise


def get_ai_response_with_retry(prompt: str, max_retries: int = MAX_API_RETRIES,
                               role_id: str | None = None,
                               observer: RunObserver | None = None,
                               cancel_check=None, native_context=None, previous_state=None) -> dict:
    """带反思循环的推演引擎，强制纠正 AI 坐标幻觉（语义与旧 engine 一致）。

    cancel_check在重试之间生效；项目原生插件另外通过Agent.cancel取消在途调用。
    """
    current_prompt = prompt
    result_json = None

    for attempt in range(max_retries):
        if cancel_check is not None and cancel_check():
            raise RuntimeError("用户已取消，坐标反思循环停止，战局未改动")
        result_json = get_ai_response(current_prompt, role_id=role_id, observer=observer, native_context=native_context,
                                      cancel_check=cancel_check)
        # 键名归一化必须早于坐标校验（中文键 → is_naval 判不出海军的坑）
        normalize_state_units(result_json)
        state_to_check = result_json.get("updated_state", result_json)
        errors = list(get_coordinate_errors(state_to_check))
        fire_errors = fire_control.errors(state_to_check, previous_state)
        errors.extend(fire_errors)

        if not errors:
            if attempt > 0:
                notice_sink().append({"level": "success", "message": "✅ 模型已修正坐标/射击几何冲突。"})
            return result_json

        notice_sink().append({
            "level": "warning",
            "message": f"检测到坐标/射击几何冲突，正在进行第 {attempt + 1} 次重新推理。",
        })

        error_feedback = "\n\n【系统校验：坐标/射击几何冲突，候选未提交】\n刚才的JSON存在以下错误：\n"
        for err in errors:
            error_feedback += f"- {err}\n"
        error_feedback += "重新返回完整合法JSON，维持原回合时间及账本。不得伪造射击起点或扩大射程绕过验证；若允许转向，明确更新fire_sector并提供fire_sector_change.reason。固定射界不可旋转。"

        current_prompt += error_feedback

    if fire_errors:
        raise ValueError('射击几何连续校验失败，候选未提交：' + '；'.join(fire_errors))
    notice_sink().append({
        "level": "error",
        "message": f"⚠️ AI 连续 {max_retries} 次未能修正坐标错误，系统强制放行，请注意地图穿模。",
    })
    return result_json


# ==========================================
# 🧠 引擎 B：战略复盘
# ==========================================
def _history_analysis_prompt(world, question, dialogue, native_context):
    from gentactix import history_replay
    if native_context is not None:
        bound = native_context.get('session', {})
        if bound.get('war_state') != world or bound.get('turn_count') != world['history_replay']['cursor']:
            raise ValueError('历史分析工具上下文必须绑定当前目标帧，不能读取其他节点')
    return history_replay.analysis_prompt(world, question, dialogue,
                                         tools_available=native_context is not None and NATIVE_RUNTIME)


def get_strategic_review(history, current_state, role_id: str | None = None,
                         prefix: str = "", observer: RunObserver | None = None,
                         adjudication=None, native_context=None, documentary_source=False) -> tuple[str, str]:
    """首席战略推演官深度复盘。返回 (reasoning, conclusion)。

    思维链随事件流的 reasoning 内容块到达（不在 RunResult 顶层字段），
    由 extract_reasoning 取回；模型没产出思维块时才是空字符串。
    prefix 仅在角色会话失忆重建时携带既往决策摘要，任务消息本身保持自含。
    """
    if current_state.get('history_replay'):
        question = ('复核当前封存条目的文献出处、记载日期及文书能直接证实的范围。区分原文和模型解读，'
                    '未载内容保留未知，不提供行动建议或作战方案。' if documentary_source
                    else '复盘当前节点及此前来源事件的指挥意义与转折。')
        result = _run_brain(_history_analysis_prompt(current_state,
            question, (), native_context),
            role_id, observer=observer, role='strategist', native_context=native_context)
        return extract_reasoning(result.events), result.final_response
    if native_context is not None:
        from .afsim_state import analysis_prompt, analysis_facts
        prompt = analysis_prompt(native_context['session'], '依据最新态势，复盘已执行决策与结果，给出下一步建议，并说明证据与能力限制。')
        result = _run_brain(prompt, None, observer=observer, role='strategist', native_context=native_context)
        return extract_reasoning(result.events), analysis_facts(native_context['session']) + '\n\n【模型解读，需核对】\n' + result.final_response
    prompt = prefix + f"""
    {CAPABILITY_NOTE}
    {reporting.INSTRUCTION}
    你现在是最高统帅部的首席战略推演官璇玑。
    以下是本次沙盘推演从开战至今的全部战报记录：
    {json.dumps(history, ensure_ascii=False, indent=2)}

    这是当前最新的战场单位状态（包含残余兵力、位置、士气、补给）：
    {json.dumps(current_state, ensure_ascii=False, indent=2)}

    这是程序当前几何裁决（null表示未启用或不可用）：
    {json.dumps(adjudication, ensure_ascii=False, separators=(',', ':'))}
    状态中supply_routes.status只是模型的原通断声明，不能称为内核结论。
    只能使用以上程序裁决的units[].supply及supply_paths[].status描述几何通断；
    几何连通不是运达记录，更不是开火权限。当前没有弹药发数账本，禁止声称无弹可射。

    请你抛开一切 JSON 格式束缚，用极其专业的军事术语，写一份 500 字左右的【战局深度复盘】。
    要求：
    1. 分析双方在刚才几次交锋中的战略得失（谁占了便宜，谁犯了致命错误）。
    2. 评估地形对当前局势的影响。
    3. 为处于劣势的一方提供下一步的“破局建议”，为处于优势的一方提供“稳固胜势建议”。
    4. 不仅要分析战术得失，还要说明当前的战术成果是否可以影响到战略层面的得失。
    """
    result = _run_brain(prompt, role_id, observer=observer, role='strategist')
    return extract_reasoning(result.events), result.final_response


# ==========================================
# 💬 引擎 C：实时问答
# ==========================================
def ask_xuanji(history, war_state, chat_messages, question: str,
               role_id: str | None = None,
               observer: RunObserver | None = None, native_context=None) -> tuple[str, str]:
    """统帅向璇玑提问：注入战场上下文，返回 (reasoning, answer)。"""
    if war_state.get('history_replay'):
        result = _run_brain(_history_analysis_prompt(war_state, question, chat_messages, native_context),
                            role_id, observer=observer, role='chat', native_context=native_context)
        return extract_reasoning(result.events), result.final_response
    if native_context is not None:
        from .afsim_state import analysis_prompt, analysis_facts
        result = _run_brain(analysis_prompt(native_context['session'], question, chat_messages), None,
            observer=observer, role='chat', native_context=native_context)
        return extract_reasoning(result.events), analysis_facts(native_context['session']) + '\n\n【模型解读，需核对】\n' + result.final_response
    # 角色会话记忆完好时，战报/沙盘/旧对话 harness 已经记得，只发问题；
    # 一次性会话（或刚失忆重建）必须自带全部上下文 —— 任务消息保持自含。
    if role_id and _role_is_warm(role_id):
        result = _run_brain(f"{CAPABILITY_NOTE}\n[user] {question}\n请回答统帅的最新问题。", role_id,
                            observer=observer, role='chat')
        return extract_reasoning(result.events), result.final_response

    system_prompt = f"""
    {CAPABILITY_NOTE}
    你是最高统帅部的首席战略推演官璇玑。冷酷、理性，深谙军事战略。
    以下是开战至今的全部战报：{json.dumps(history, ensure_ascii=False)}
    这是当前最新沙盘状态：{json.dumps(war_state, ensure_ascii=False)}
    请直接用专业的中文军事术语回答统帅的问题，不要输出 JSON，不要有多余寒暄。
    """

    parts = [system_prompt]
    # 追加最近的对话历史（保持记忆，最多回带 5 轮，避免上下文无限膨胀）
    for m in chat_messages[-5:]:
        parts.append(f"[{m['role']}] {m.get('content') or ''}")
    parts.append(f"[user] {question}")
    parts.append("请回答统帅的最新问题。")

    result = _run_brain("\n\n".join(parts), role_id, observer=observer, role='chat')
    return extract_reasoning(result.events), result.final_response
