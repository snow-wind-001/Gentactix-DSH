"""Local DSH model settings. Secrets are never included in API responses."""
from contextlib import contextmanager
import errno
import json
import os
import stat
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from cryptography.fernet import Fernet, InvalidToken

try:
    import fcntl
except ImportError:  # The distributed Linux desktop uses POSIX file locks.
    fcntl = None

ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = Path(os.environ.get('GENTACTIX_PROJECT_ROOT', str(ROOT))).expanduser().resolve()
CONFIG_PATH = Path(os.environ.get('GENTACTIX_LLM_CONFIG', str(PROJECT_ROOT / '.gentactix-llm.enc')))
KEY_PATH = Path(os.environ.get('GENTACTIX_VAULT_KEY_FILE', str(
    Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'GenTactix-DSH' / 'vault.key')))
HEADER = b'GENTACTIX-LLM-VAULT-v1\n'
LOAD_ERROR = ''
ROLES = ('engine', 'strategist', 'chat', 'planner', 'causal', 'counterfactual', 'connection-test', 'scenario-builder', 'map-annotator')
PRESETS = [
    {'id': 'vllm', 'label': '本地 vLLM / OpenAI兼容', 'base_url': 'http://127.0.0.1:8000/v1', 'model': 'qwen3.8-flash-next-iq3_s'},
    {'id': 'deepseek', 'label': 'DeepSeek Flash（兼容V4）', 'base_url': 'https://api.deepseek.com/anthropic', 'model': 'deepseek-flash'},
]


class ConfigWriteError(OSError):
    """The replacement could not be published and the active config is unchanged."""


class ConfigBusy(RuntimeError):
    """A concurrent writer is publishing the model configuration."""


def _storage_rejection(error, otherwise):
    if getattr(error, 'errno', None) in (errno.ENOSPC, errno.EDQUOT):
        return ConfigWriteError('模型配置磁盘空间或配额不足。原配置未改动，请释放空间后重新保存。')
    return ConfigWriteError(otherwise)


def _file_stamp(path):
    try:
        state = path.stat()
    except FileNotFoundError:
        return None
    except OSError:
        return ('unavailable',)
    return (state.st_dev, state.st_ino, state.st_size, state.st_mtime_ns, state.st_ctime_ns)


def configuration_stamp():
    """Identify the vault and its key without exposing or hashing either one."""
    vault = _file_stamp(CONFIG_PATH)
    return None if vault is None else (vault, _file_stamp(KEY_PATH))


@contextmanager
def _private_writer(path):
    """Use a stable sibling lock across publication and inode replacement."""
    if fcntl is None:
        yield
        return
    try:
        lock_path = path.with_name(path.name + '.lock')
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as exc:
        raise _storage_rejection(exc, '无法锁定加密模型配置。原配置未改动，请检查写入权限后重试。') from exc
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in (errno.EAGAIN, errno.EACCES):
                raise ConfigBusy from exc
            raise ConfigWriteError('无法锁定加密模型配置。原配置未改动，请稍后重试。') from exc
        yield
    finally:
        os.close(fd)


@contextmanager
def config_writer():
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise _storage_rejection(exc, '无法创建模型配置目录。原配置未改动，请检查写入权限后重试。') from exc
    with _private_writer(CONFIG_PATH):
        yield


def migrate_endpoint(url):
    """Map legacy official Chat-Completions roots to the DSH Messages root."""
    parsed = urlsplit(url)
    if parsed.scheme == 'https' and parsed.hostname == 'api.deepseek.com' and parsed.port is None \
            and parsed.path.rstrip('/') in ('', '/v1'):
        return 'https://api.deepseek.com/anthropic'
    return url


def validate(value):
    value = dict(value)
    url = str(value.get('base_url', '')).strip().rstrip('/')
    invalid_address = 'API地址须为有效的HTTP/HTTPS地址，不得包含空格、用户名、密码、查询参数或片段'
    if any(c.isspace() or ord(c) < 32 or c in '\\?#\x7f' for c in url):
        raise ValueError(invalid_address)
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise ValueError(invalid_address) from exc
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or '@' in parsed.netloc:
        raise ValueError(invalid_address)
    if parsed.netloc.startswith('['):
        suffix = parsed.netloc.partition(']')[2]
        if suffix and not suffix.startswith(':'):
            raise ValueError(invalid_address)
    invalid_port = 'API地址的端口须为1–65535之间的整数。未指定端口时请省略冒号。'
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError(invalid_port) from exc
    if port == 0 or parsed.netloc.endswith(':'):
        raise ValueError(invalid_port)
    url = migrate_endpoint(url)
    if not str(value.get('model', '')).strip():
        raise ValueError('请填写服务实际提供的模型ID')
    for key, low, high in (('max_tokens', 128, 262144), ('context_window', 1024, 2000000), ('timeout_seconds', 10, 1800)):
        val = value.get(key)
        if isinstance(val, bool) or not isinstance(val, int) or not low <= val <= high:
            raise ValueError(f'{key}须为{low}–{high}之间的整数')
    if value['max_tokens'] > value['context_window']:
        raise ValueError('输出token上限不能超过上下文容量')
    value.update(base_url=url, model=str(value['model']).strip())
    if any(c in value['model'] for c in '\r\n'):
        raise ValueError('模型ID不得包含换行')
    key = value.get('api_key')
    if key is not None and (not isinstance(key, str) or '\n' in key or '\r' in key):
        raise ValueError('API Key格式不合法')
    policies = value.get('role_policies')
    if policies is not None:
        if not isinstance(policies, dict) or set(policies) - set(ROLES):
            raise ValueError('角色配置包含未知角色')
        for role, policy in policies.items():
            if not isinstance(policy, dict) or set(policy) - {'max_tokens', 'reasoning_effort'}:
                raise ValueError(f'{role}角色配置不合法')
            budget = policy.get('max_tokens')
            if isinstance(budget, bool) or not isinstance(budget, int) or not 128 <= budget <= 262144:
                raise ValueError(f'{role}输出上限须为128–262144之间的整数')
            if policy.get('reasoning_effort') not in (None, 'low', 'medium', 'high', 'xhigh'):
                raise ValueError(f'{role}推理强度不合法')
    for name, default, low, high in (('max_steps', 8, 1, 64), ('max_tool_calls', 16, 0, 128)):
        item = value.setdefault(name, default)
        if isinstance(item, bool) or not isinstance(item, int) or not low <= item <= high:
            raise ValueError(f'{name}须为{low}–{high}之间的整数')
    if not isinstance(value.get('clear_api_key', False), bool):
        raise ValueError('清除密钥选项不合法')
    return value


def _cipher(create=False):
    if not create:
        return Fernet(KEY_PATH.read_bytes().strip())
    try:
        raw = KEY_PATH.read_bytes()
    except FileNotFoundError:
        raw = None
    if raw:
        return Fernet(raw.strip())
    # Several project vaults can share this key. The per-vault lock alone
    # cannot serialize its initialization across projects.
    KEY_PATH.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with _private_writer(KEY_PATH):
        try:
            raw = KEY_PATH.read_bytes()
        except FileNotFoundError:
            _replace_private_file(KEY_PATH, Fernet.generate_key(), create_only=True)
            raw = KEY_PATH.read_bytes()
        if not raw:
            old = KEY_PATH.lstat()
            # Recover the empty placeholder left by an older first save, but
            # never replace a key for an existing vault or a linked path.
            if (stat.S_ISREG(old.st_mode) and old.st_size == 0 and stat.S_IMODE(old.st_mode) == 0o600
                    and (not hasattr(os, 'geteuid') or old.st_uid == os.geteuid())
                    and not os.path.lexists(CONFIG_PATH)):
                _replace_private_file(KEY_PATH, Fernet.generate_key())
                raw = KEY_PATH.read_bytes()
            else:
                raise ConfigWriteError('本机密钥文件为空。原配置未改动，请恢复正确的本机密钥后重试。')
    return Fernet(raw.strip())


def read_snapshot():
    """Read saved settings and their diagnostic without changing the active state."""
    try:
        if not stat.S_ISREG(CONFIG_PATH.stat().st_mode):
            return None, '加密配置路径不是普通文件，原路径不会被自动替换。'
        data = CONFIG_PATH.read_bytes()
    except FileNotFoundError:
        return None, ''
    except OSError:
        return None, '加密配置无法读取。请检查配置文件是否可访问，原文件不会被自动替换。'
    try:
        if not data.startswith(HEADER):
            raise ValueError('vault format')
        plaintext = _cipher().decrypt(data[len(HEADER):])
    except (OSError, ValueError, InvalidToken):
        # Keep the UI usable to replace credentials; never silently delete an unreadable vault.
        return None, '加密配置无法读取：文件损坏或本机密钥缺失。请恢复密钥，或重新填写并保存配置。'
    try:
        value = json.loads(plaintext)
    except (ValueError, UnicodeError):
        return None, '配置已解密，但内容不是有效JSON；原文件保留，请恢复有效配置。'
    try:
        return validate(value), ''
    except (ValueError, TypeError):
        return None, '配置已解密，但字段校验失败；可能由程序版本较旧、不支持新增角色或参数造成。请更新程序或修正配置，原文件保留。'


def load():
    global LOAD_ERROR
    saved, LOAD_ERROR = read_snapshot()
    return saved


def _replace_private_file(path, content, *, create_only=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if not create_only:
            os.replace(temporary, path)
            return
        try:
            os.link(temporary, path)
        except FileExistsError:
            return
        except OSError as exc:
            if exc.errno not in (errno.EPERM, errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP):
                raise
            # The caller holds the key's stable lock. Filesystems without
            # hard links can still use a same-directory atomic replacement.
            if not os.path.lexists(path):
                os.replace(temporary, path)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def save(value):
    global LOAD_ERROR
    payload = json.dumps(validate(value), ensure_ascii=False).encode('utf-8')
    try:
        encrypted = HEADER + _cipher(create=True).encrypt(payload)
        try:
            existing_stat = CONFIG_PATH.lstat()
        except FileNotFoundError:
            existing_stat = None
        if existing_stat is not None and not stat.S_ISREG(existing_stat.st_mode):
            raise ConfigWriteError('加密配置路径不是普通文件，原路径不会被自动替换。')
        if LOAD_ERROR and existing_stat is not None:
            # Copy the unreadable bytes. Moving the live file first leaves an
            # empty vault if the final rename fails and the backend restarts.
            _replace_private_file(CONFIG_PATH.with_suffix('.enc.unreadable'), CONFIG_PATH.read_bytes())
        _replace_private_file(CONFIG_PATH, encrypted)
    except ConfigWriteError:
        raise
    except (OSError, ValueError) as exc:
        raise _storage_rejection(exc, '无法保存加密模型配置。原配置未改动，请检查磁盘、写入权限或本机密钥后重试。') from exc
    LOAD_ERROR = ''


def current(h):
    provider = 'deepseek' if urlsplit(h.LLM_BASE_URL).hostname == 'api.deepseek.com' else 'vllm'
    presets = [dict(row) for row in PRESETS]
    if provider == 'vllm':
        # Keep the configured local endpoint, including the container host gateway.
        next(row for row in presets if row['id'] == 'vllm')['base_url'] = h.LLM_BASE_URL
    return {'base_url': h.LLM_BASE_URL, 'model': h.LLM_MODEL, 'max_tokens': h.LLM_MAX_TOKENS,
            'context_window': h.CONTEXT_WINDOW, 'timeout_seconds': int(h.REQUEST_TIMEOUT_SECONDS),
            'api_key_configured': bool(h.LLM_API_KEY), 'presets': presets,
            'provider': provider,
            'role_policies': {role: {k: h.role_policy(role)[k] for k in ('max_tokens', 'reasoning_effort')} for role in ROLES} if hasattr(h, 'role_policy') else {},
            'max_steps': getattr(h, 'RUNTIME_MAX_STEPS', 8), 'max_tool_calls': getattr(h, 'RUNTIME_MAX_TOOL_CALLS', 16),
            'storage': {'path': str(CONFIG_PATH), 'encrypted': True, 'format': 'Fernet authenticated encryption',
                        'key_location': '用户配置目录（与项目分离）', 'error': LOAD_ERROR}}


def activate(h, value, *, load_error=''):
    """Adopt a published snapshot while the local model lane is idle."""
    h.close_harness()
    h.LLM_BASE_URL, h.LLM_MODEL, h.LLM_API_KEY = value['base_url'], value['model'], value.get('api_key') or ''
    h.LLM_MAX_TOKENS, h.CONTEXT_WINDOW = value['max_tokens'], value['context_window']
    h.REQUEST_TIMEOUT_SECONDS = value['timeout_seconds']
    h.ROLE_POLICIES = value.get('role_policies') or {}
    h._LLM_LOAD_ERROR = load_error
    h.RUNTIME_MAX_STEPS, h.RUNTIME_MAX_TOOL_CALLS = value['max_steps'], value['max_tool_calls']


def apply(h, value):
    value = validate(value)
    clear_key = value.pop('clear_api_key', False)
    if clear_key and value.get('api_key'):
        raise ValueError('填写新密钥与清除已有密钥不能同时提交。原配置未改动。')
    # A blank key retains the existing secret only for the exact same endpoint.
    value['api_key'] = '' if clear_key else (value.get('api_key') or (h.LLM_API_KEY if value['base_url'] == h.LLM_BASE_URL else ''))
    if value.get('role_policies') is None:
        value['role_policies'] = getattr(h, 'ROLE_POLICIES', {})
    save(value)
    activate(h, value)
    return current(h)
