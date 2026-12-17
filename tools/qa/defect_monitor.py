"""Read-only project audit. Write local, time-stamped reports and evidence state."""
import argparse
from collections import Counter
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
TZ = ZoneInfo('Asia/Shanghai')
EXPECTED = {f'{p}{i:02d}' if p == 'L' else f'{p}{i}' for p, total in
            [('O', 8), ('C', 2), ('H', 22), ('M', 12), ('L', 10), ('N', 17)] for i in range(1, total+1)} | {'R03'}
SOURCE_DIRS = ('gentactix', 'backend', 'frontend/src', 'frontend/electron', 'docker', 'plugins', 'tools', 'src')
SUFFIXES = {'.py', '.js', '.mjs', '.cjs', '.ts', '.vue', '.css', '.html', '.json', '.yml', '.sh'}
IGNORE = {'node_modules', '__pycache__', 'dist', 'assets', 'vendor', 'wheels', 'packaging-env',
          'desktop', 'project', 'sessions', 'session_dir', 'traces', 'dsh-home', 'dsh-workspace'}
STATES = ('✅', '🟡', '🔴', '⚪')
MAX_RECEIPT_BYTES = 8_000_000


def sha(path):
    if path.is_symlink() or not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open('rb') as file:
        for chunk in iter(lambda: file.read(262144), b''):
            h.update(chunk)
    return h.hexdigest()


def publish(path, text):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', encoding='utf8', delete=False) as file:
        try:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
            os.replace(file.name, path)
        finally:
            Path(file.name).unlink(missing_ok=True)


def read_registry(out):
    issues = {}
    for line in (out/'WORKLIST.md').read_text(encoding='utf8').splitlines():
        if not re.match(r'^\| [A-Z]\d+ ', line):
            continue
        key, status, label, paths = [x.strip() for x in line.strip('|').split('|')]
        if key in issues or status not in STATES:
            raise ValueError('重复编号或状态无效 ' + key)
        issues[key] = (status, label, paths.split())
    if not EXPECTED <= issues.keys():
        raise ValueError('原审核条目缺失 ' + str(EXPECTED - issues.keys()))
    return issues


def files(base, depth=20):
    for parent, dirs, names in os.walk(base):
        directory = Path(parent)
        dirs[:] = [d for d in dirs if d not in IGNORE and not d.startswith('.') and
                   len(directory.relative_to(base).parts) < depth]
        for name in names:
            if not name.startswith('.') and not (directory/name).is_symlink():
                yield directory/name


def historical_input_digest(folder):
    """Pin every public version by relative name and bytes, including added versions."""
    if folder.is_symlink() or not folder.is_dir():
        return None
    manifest = {}
    for path in folder.glob('*/*.json'):
        if path.parent.is_symlink() or not (digest := sha(path)):
            return None
        manifest[str(path.relative_to(folder))] = digest
    if manifest:
        return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()


def source_state(root, issues):
    names = {name for _, _, paths in issues.values() for name in paths}
    names.update(p.name for p in root.iterdir() if p.is_file() and p.suffix in SUFFIXES)
    for folder in SOURCE_DIRS:
        names.update(str(p.relative_to(root)) for p in files(root/folder) if p.suffix in SUFFIXES)
    for name in names:
        if not re.fullmatch(r'[\w./+-]+', name) or not (root/name).resolve().is_relative_to(root):
            raise ValueError('无效源码路径')
    return {name:historical_input_digest(root/name) if name == 'data/historical_initial' else sha(root/name)
            for name in sorted(names)}


def json_failure(row, *, reviewed=False):
    """Inspect test collections only. Other records may describe expected failures."""
    if not isinstance(row, dict) or not row:
        return reviewed
    status = str(row.get('status', '')).strip().lower()
    if (row.get('passed') is False or status in ('fail', 'failed', 'error', 'timeout')
            or row.get('failed') or row.get('pageErrors') or row.get('errors')
            or row.get('exit_code', 0) not in (0, None)):
        return True
    if reviewed and (type(row.get('exit_code', 0)) is not int or row.get('passed', True) is not True
                     or row.get('unittest_cases') == 0 or row.get('error')
                     or row.get('unittest_skipped') or row.get('skipped')
                     or status in ('skipped', 'running', 'pending', 'cancelled', 'canceled', 'incomplete')):
        return True
    for field in ('results', 'runs', 'cases'):
        if field not in row:
            continue
        group = row[field]
        if not isinstance(group, list) or not group:
            if reviewed:
                return True
        elif any(json_failure(case, reviewed=reviewed) for case in group):
            return True
    return False


def json_completed(row):
    """Recognize explicit results and the existing browser recovery receipts."""
    if not isinstance(row, dict):
        return False
    groups = [row[k] for k in ('results', 'cases', 'runs') if k in row]
    if groups:
        return all(isinstance(group, list) and group and all(map(json_completed, group)) for group in groups)
    return (row.get('passed') is True or row.get('exit_code') == 0
            or str(row.get('status', '')).strip().lower() in ('passed', 'pass', 'success')
            or (row.get('healedBothStores') is True and row.get('onlyChosenArchiveRead') is True)
            or (row.get('actualBackendTerminated') is True and row.get('reconnectedToNewManagedBackend') is True)
            or (row.get('committedRecoveredWithoutReload') is True and row.get('commitPosts') == 1))


def receipt_state(qa, registered=(), *, completed=None):
    candidates = list(qa.glob('verify_*.log')) + [qa/'results.json']
    for folder in qa.iterdir():
        if folder.is_symlink() or not folder.is_dir() or folder.name == 'defect-monitor':
            continue
        # Recent standalone results and grouped commercial acceptance receipts.
        if folder.name.startswith(('commercial-', 'offline-', 'regression-', 'monitor-')):
            candidates.extend(p for p in files(folder, 4)
                              if p.name in ('results.json','result.json') or p.suffix == '.log')
        else:
            candidates.extend([folder/'result.json', folder/'results.json'])
    # Explicitly registered results may use names outside the discovery patterns.
    candidates.extend(qa/name for name in registered if Path(name).suffix in ('.log', '.json')
                      and (qa/name).resolve().is_relative_to(qa.resolve()))
    found = {}
    for p in dict.fromkeys(candidates):
        name = str(p.relative_to(qa))
        if not re.fullmatch(r'[\w./+-]+', name):
            continue
        try:
            if p.is_symlink() or not p.is_file() or p.stat().st_size > MAX_RECEIPT_BYTES:
                continue
            data = p.read_bytes()
        except FileNotFoundError:
            continue  # A temporary test workspace was removed between listing and reading.
        failed = name in registered and not data.strip()
        finished = False
        if p.suffix == '.log':
            failed = failed or bool(re.search(
                rb'^(?:FAILED\b|FAIL: |ERROR: test_|Traceback \(most recent call last\):|.*timed out after \d+'
                rb'|=+ .*?\b[1-9]\d* (?:failed|errors?)\b'
                rb'|### Error\s*$|.*\berror TS\d+:'
                rb'|(?:Error|TypeError|AssertionError) \[ERR_[A-Z_]+\]:|# fail [1-9]\d*\b)',
                data if name in registered else data[-64000:], re.M))
            if name in registered and re.search(
                    rb'^(?:Ran 0 tests?\b|OK \((?:skipped|expected failures)=[1-9]'
                    rb'|no tests ran\b|(?:=+ )?.*?\b[1-9]\d* (?:skipped|failed|errors?)\b.*? in [0-9.]+s)', data, re.M):
                failed = True
            if name in registered:
                finished = bool(re.search(
                    rb'^Ran [1-9]\d* tests?[^\n]*\n\s*OK\b|^PASS |\b[1-9]\d* passed\b|: pass\s*$'
                    rb'|[1-9]\d* ' + '项通过'.encode(), data, re.M))
            # A log being written may not have a summary yet. Only enforce
            # completion when a specific result has been submitted for review.
            if name in registered and re.search(rb'^test_\w+ \([^)]+\) \.\.\. ', data, re.M):
                last = data.rfind(b'\ntest_')
                failed |= not bool(re.search(rb'^Ran [1-9]\d* tests? in [^\n]+\n\s*OK\b',
                                              data[max(0, last):], re.M))
        else:
            try:
                obj = json.loads(data)
                row = {'results':obj} if isinstance(obj, list) else obj
                failed = json_failure(row, reviewed=name in registered)
                finished = name in registered and not failed and json_completed(row)
                if (name in registered and isinstance(row, dict)
                        and {'results','cases','runs'}.intersection(row) and not finished):
                    failed = True
            except (ValueError, RecursionError):
                # An unreviewed result could be mid-write. A reviewed digest must parse.
                failed = name in registered
        found[name] = [hashlib.sha256(data).hexdigest(), failed]
        if completed is not None and finished and not failed:
            completed.add(name)
    return found


def offline_index(qa, sources):
    expected = {Path(n).stem for n in sources if '/' not in n and n.startswith('verify_') and n.endswith('.py')}
    expected.discard('verify_all')
    try:
        path = qa/'results.json'
        if path.is_symlink() or path.stat().st_size > MAX_RECEIPT_BYTES:
            raise ValueError('统一回执无法安全读取')
        rows = json.loads(path.read_bytes())['results']
        if not isinstance(rows, list) or not rows:
            raise ValueError('统一回执为空')
        counts = Counter(r['name'] for r in rows)
        failures = {r['name'] for r in rows if r['name'] in expected
                    and (type(r.get('exit_code')) is not int or r['exit_code'] != 0 or json_failure(r))}
        clean = {r['name'] for r in rows if r['name'] in expected and counts[r['name']] == 1
                 and r['name'] not in failures and not json_failure(r, reviewed=True)}
        skips = sum(int(r.get('unittest_skipped', 0)) for r in rows)
        missing = len(expected - counts.keys())
        return (f'根目录有 {len(expected)+1} 个验证脚本，含总入口。统一回执列有 {len(rows)} 项，'
                f'缺当前子脚本 {missing} 项，重复名 {len(rows)-len(counts)} 个，跳过 {skips} 个用例，'
                f'当前同名脚本失败 {len(failures)} 项。未确认统一回执与当前源码完全一致。'), failures, clean
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return '统一回执缺失或无法解析，全量结果待核。', None, set()


def checked_status(root, key, entry, sources, proof, receipts, completed):
    status, label, paths = entry
    if key == 'O8' and os.path.lexists(root/'-'):
        return '🔴', '异常文件再次出现'
    if not proof or not proof.get('receipts'):
        return ('⚪', '缺少已核回执') if status == '✅' else (status, '')
    if set(paths) != set(proof['sources']) or any(
            (not digest and n != '-') or sources[n] != digest for n,digest in proof['sources'].items()):
        return ('🟡' if status == '✅' else status), '关联源码已变，旧证据待复测'
    if proof.get('label') != label:
        return ('🟡' if status == '✅' else status), '核查范围已改'
    for name, digest in proof['receipts'].items():
        path = root/'.cache/qa'/name
        if (not path.resolve().is_relative_to(root/'.cache/qa') or not digest or sha(path) != digest):
            return ('🟡' if status == '✅' else status), '登记回执缺失或摘要变化'
        if path.suffix in ('.json', '.log') and receipts.get(name, [None])[0] != digest:
            return ('🟡' if status == '✅' else status), '登记回执未能完整读取 ' + name
    if key == 'O8':
        # The isolated file is an artifact, not a test log. Verify its transfer record.
        manifest = next((n for n in proof['receipts'] if Path(n).name == 'workspace-cleanup.json'), None)
        if not manifest or receipts[manifest][1]:
            return '🟡', '缺少有效的隔离记录'
        record = json.loads((root/'.cache/qa'/manifest).read_bytes())
        if not isinstance(record, dict) or record.get('sha256') not in proof['receipts'].values():
            return '🟡', '隔离记录与文件不一致'
    elif not completed.intersection(proof['receipts']):
        return ('🟡' if status == '✅' else status), '登记回执缺少完成依据 ' + compact(proof['receipts'])
    if status == '✅' and proof.get('verified') is not True:
        return '🟡', '仅有部分回执'
    return status, ''


def compact(items, limit=25):
    values = sorted(items, key=lambda item: [int(s) if s.isdigit() else s for s in re.split(r'(\d+)', item)])
    return '、'.join(values[:limit]) + (f' 等 {len(values)} 项' if len(values)>limit else '') if values else '无'


def storage_state(root):
    """Collect sizes only, without reading or deleting any job content."""
    state = {}
    try:
        disk = os.statvfs(root)
        state.update(free=disk.f_bavail * disk.f_frsize, total=disk.f_blocks * disk.f_frsize)
    except OSError:
        pass
    jobs = root/'vendor/afsim/local/afsim/workspace/jobs'
    if jobs.is_symlink():
        return state
    count = size = events = event_bytes = 0
    try:
        with os.scandir(jobs) as entries:
            for entry in entries:
                if not entry.is_dir(follow_symlinks=False):
                    continue
                count += 1
                with os.scandir(entry.path) as contents:
                    for item in contents:
                        if not item.is_file(follow_symlinks=False):
                            continue
                        length = item.stat(follow_symlinks=False).st_size
                        size += length
                        if item.name == 'events.evt':
                            events += 1
                            event_bytes += length
    except OSError:
        # A partial scan does not establish that usage dropped.
        return state
    state.update(jobs=count, job_bytes=size, events=events, event_bytes=event_bytes)
    return state


def storage_summary(current, prior, alerts):
    def delta(key, divisor=1):
        if key not in prior:
            return '首次测量'
        difference = current[key] - prior[key]
        return f'{difference:+d}' if divisor == 1 else f'{difference / divisor:+.2f} MiB'

    lines = []
    if current.get('total'):
        free = current['free']
        percent = free * 100 / current['total']
        lines.append(f'项目所在卷可用 {free / 2**30:.2f} GiB（{percent:.2f}%），变化 {delta("free", 2**20)}。')
        if free < 2 * 2**30:
            alerts.add('项目所在卷可用空间不足 2 GiB，存档和报告可能无法写入')
        elif percent < 5:
            lines.append('可用空间低于 5%，请留意存档与测试输出增长。')
    else:
        lines.append('项目所在卷可用空间暂无法读取。')
    if 'jobs' in current:
        lines.append(f'默认运行目录共 {current["jobs"]} 个作业（{delta("jobs")}），'
                     f'直接文件 {current["job_bytes"]/2**20:.2f} MiB（{delta("job_bytes", 2**20)}）。'
                     f'其中额外事件日志 {current["events"]} 份（{delta("events")}），'
                     f'共 {current["event_bytes"]/2**20:.2f} MiB（{delta("event_bytes", 2**20)}）。')
    else:
        lines.append('默认运行目录未找到或未能完整测量。')
    return ' '.join(lines)


def audit(root, now):
    out = root/'docs/qa-monitor'
    qa = root/'.cache/qa'
    state_file = qa/'defect-monitor/state.json'
    issues = read_registry(out)
    evidence = json.loads((out/'evidence.json').read_text(encoding='utf8'))
    previous = json.loads(state_file.read_text(encoding='utf8')) if state_file.exists() else {}
    added = issues.keys() - previous.get('statuses', {}).keys() if previous else set()
    proof_hashes = {k:hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest()
                    for k,v in evidence.items()}
    sources = source_state(root, issues)
    registered = {name for proof in evidence.values() for name in proof.get('receipts', {})}
    completed = set()
    receipts = receipt_state(qa, registered, completed=completed)
    summary, failures, clean = offline_index(qa, sources)
    unreadable = failures is None
    failures = failures or set()
    stamp = now.strftime('%Y%m%d-%H%M%S-%f')
    filename = stamp + '.md'
    def delta(kind, current):
        old = previous.get(kind, {})
        return {k for k in old.keys() | current.keys() if old.get(k) != current.get(k)} if previous else set()
    changed = delta('sources', sources)
    reviewed_changes = delta('proof_hashes', proof_hashes) if 'proof_hashes' in previous else set()
    # Parser improvements must not present unchanged historic logs as new test runs.
    updates = {p for p in delta('receipts', receipts)
               if previous['receipts'].get(p, [None])[0] != receipts.get(p, [None])[0]}
    reproductions = {n:d for proof in evidence.values() for n,d in proof.get('reproductions', {}).items()}
    new_failures = {name for name in updates if receipts.get(name, [None,False])[1]
                    and reproductions.get(name) != receipts[name][0]}
    checks = {k:checked_status(root, k, entry, sources, evidence.get(k), receipts, completed)
              for k,entry in issues.items()}
    reviewed = {p:d for key,proof in evidence.items() if key in issues and not checks[key][1]
                for p,d in proof.get('receipts', {}).items()}
    contradictory = {p for proof in evidence.values() for p,d in proof.get('receipts', {}).items()
                     if receipts.get(p) == [d, True]}
    pending = set(previous.get('pending', [])) | new_failures | contradictory
    # Passing output alone cannot clear a regression. Require reviewed evidence
    # for the exact replacement receipt or explicit acknowledgement of the failure.
    pending = {p for p in pending if not (p in reviewed and receipts.get(p) == [reviewed[p], False])
               and not (p in reproductions and receipts.get(p) == [reproductions[p], True])}
    pending.update(contradictory)  # A reproduction cannot also serve as proof of success.
    failed_scripts = set(previous.get('failed_scripts', [])) | failures
    # Removing, overwriting or skipping a failed row does not close the issue.
    # Only a reviewed, clean replacement with the same script name can clear it.
    if receipts.get('results.json') == [reviewed.get('results.json'), False]:
        failed_scripts.difference_update(clean)
    # A failure signal is a review candidate. Never promote a status on a log name or exit code alone.
    alerts = set()
    statuses, rows, transitions, affected = {}, [], [], []
    for key, (status, label, paths) in issues.items():
        proof = evidence.get(key)
        current, reason = checks[key]
        if reason.startswith(('登记回执未能完整读取', '登记回执缺少完成依据')):
            alerts.add(key + ' ' + reason)
        scripts = {Path(p).stem for p in paths if p.startswith('verify_')}
        if (scripts.intersection(failed_scripts) or any(Path(p).stem in scripts for p in pending)
                or pending.intersection((proof or {}).get('receipts', {}))):
            reason = '发现失败或不完整的回执，需复核版本及用例'
            if current == '✅':
                current = '🟡'
        if previous and (key in reviewed_changes or changed.intersection(paths) or previous.get('labels', {}).get(key) != label
                         or updates.intersection((proof or {}).get('receipts', {}))):
            affected.append(key)
        prior = previous.get('statuses', {}).get(key)
        if key in added:
            transitions.append(f'{key} 新登记 → {current}')
        elif prior and prior != current:
            transitions.append(f'{key} {prior} → {current}')
        if key.startswith('C') and current != '✅':
            alerts.add(key + ' 严重项尚未取得完整验收证据')
        if current == '🔴' and (key.startswith('H') or key == 'O8'):
            alerts.add(key + ' ' + label)
        if prior == '✅' and current != '✅' and reason.startswith(('发现','登记')):
            alerts.add(key + ' ' + reason)
        statuses[key] = current
        refs = ' '.join(f'[回执{i}](../../.cache/qa/{n})' for i,n in enumerate((proof or {}).get('receipts', {}),1))
        refs += ''.join(f' [复现](../../.cache/qa/{n})' for n in (proof or {}).get('reproductions', {}))
        rows.append(f'| {key} | {current} | {label} | {reason} {refs} |')
    alerts.update('待核实的失败回执 ' + name for name in pending)
    alerts.update(item for item in previous.get('alerts', []) if '登记回执缺失或摘要变化' in item
                  and statuses.get(item.split()[0]) != '✅')
    alerts.update('统一回执失败 ' + name for name in failures)
    alerts.update('统一回执曾失败，复测待核 ' + name for name in failed_scripts - failures)
    seen_unified = ('results.json' in receipts or 'results.json' in previous.get('receipts', {})
                    or previous.get('seen_unified', False) or os.path.lexists(qa/'results.json'))
    if unreadable and seen_unified:
        alerts.add('统一回执无法解析，需要查明原因' if os.path.lexists(qa/'results.json')
                   else '统一回执已移除，需要查明原因')
    storage = storage_state(root)
    usage = storage_summary(storage, previous.get('storage', {}), alerts)
    new_alerts = sorted((alerts - set(previous.get('alerts', []))) |
                        {'待核实的失败回执 ' + name for name in new_failures})
    def ids(*states):
        return compact([key for key,state in statuses.items() if state in states], 100)
    prev = previous.get('file')
    report = [f'# 软件缺陷增量审核 · {now:%Y-%m-%d %H:%M:%S} 北京时间', '',
              f'[上一轮]({prev})' if prev else '首轮以用户提交的复核清单及已核回执为基线。',
              '', f'本轮检查 {len(sources)} 个源码及测试路径、{len(receipts)} 份候选回执、{len(issues)} 个登记项。{summary}',
              '仅比对工作树、登记的专项证据和新增失败信号。本轮未自动运行产品、模型或全套测试。完整推演及商业整体验收仍待独立证明。', '',
              '## 已修复并验证的问题', '', ids('✅'), '',
              '## 已修改但尚未验证的问题', '', ids('🟡'), '包含已有局部证据、整体仍待复测的项目。', '',
              '## 仍未解决的问题', '', '已知残留 ' + ids('🔴'), '', '证据不足 ' + ids('⚪'), '',
              '## 新增缺陷及回归问题', '',
              '新增登记 ' + compact(f'{k} {statuses[k]} {issues[k][1]}' for k in added), '',
              '新增失败线索 ' + compact(new_failures), '',
              '优先提示 ' + compact(alerts), '', '## 与上次审核相比的变化', '',
              '状态变化 ' + compact(transitions), '', '涉及条目 ' + compact(affected), '', usage, '',
              '人工复核记录变更 ' + (compact(reviewed_changes) if 'proof_hashes' in previous else '本轮建立摘要基线'), '',
              '本轮识别到的已核失败复现记录 ' + compact(n for n in updates if n in receipts and
                  receipts[n][1] and reproductions.get(n) == receipts[n][0]), '',
              '源码或测试变动 ' + compact(changed), '', '回执增删改 ' + compact(updates), '',
              '## 下一轮修复优先级', '',
              '1. 优先核对 ' + compact(new_alerts or alerts) + '。' if alerts else '1. 先复核本轮受变更影响的项目。',
              '2. 复核已知残留和数据一致性，涉及 ' + ids('🔴') + '。',
              '3. 补齐待验项目的运行回执，核对统一回归与当前版本。保留多路径点与完整流程的独立验收门槛。', '',
              '## 逐项审核依据', '', '下表的核查说明来自登记时点。以当前状态及证据变化栏为准。', '',
              '| 编号 | 当前 | 记录范围 | 证据变化及原始记录 |', '| --- | --- | --- | --- |', *rows, '']
    body = '\n'.join(report)
    if (out/filename).exists():
        raise FileExistsError(filename)
    publish(out/filename, body)
    publish(out/'latest.md', body)
    publish(out/'ALERTS.md', f'# 当前优先提示 · [{stamp}]({filename})\n\n' +
            ('\n'.join('- ' + text for text in sorted(alerts)) or '暂无严重告警。') + '\n')
    state = dict(file=filename, sources=sources, receipts=receipts, statuses=statuses, alerts=sorted(alerts), pending=sorted(pending),
                 failed_scripts=sorted(failed_scripts), proof_hashes=proof_hashes, storage=storage, seen_unified=seen_unified,
                 labels={k:v[1] for k,v in issues.items()})
    publish(state_file, json.dumps(state, ensure_ascii=False, sort_keys=True))
    return filename, new_alerts


def run_audit(root, now):
    """Surface an interrupted scan without discarding the last complete comparison."""
    try:
        return audit(root, now), True
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        out = root/'docs/qa-monitor'
        stamp = now.strftime('%Y%m%d-%H%M%S-%f')
        name = stamp + '-incomplete.md'
        message = f'本轮审核未完成（{type(exc).__name__}），请优先检查工作列表、证据文件和服务日志。'
        # Exception text may contain local file contents. Keep it out of alerts.
        previous_alerts = out/'ALERTS.md'
        prior = previous_alerts.read_text(encoding='utf8') if previous_alerts.exists() else ''
        retained = [s for s in prior.splitlines() if s.startswith('- ') and not s.startswith('- 本轮审核未完成')]
        body = (f'# 软件缺陷增量审核中断 · {now:%Y-%m-%d %H:%M:%S} 北京时间\n\n'
                f'{message}\n\n本轮没有形成新的通过结论。下轮将与最近一次完整审核比较。\n\n'
                '上轮保留提示\n\n' + '\n'.join(retained) + '\n')
        publish(out/name, body)
        publish(out/'latest.md', body)
        publish(previous_alerts, f'# 当前优先提示 · [{stamp}]({name})\n\n- {message}\n' +
                '\n'.join(retained) + '\n')
        return (name, [] if message in prior else [message]), False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--notify', action='store_true')
    args = parser.parse_args()
    folder = ROOT/'.cache/qa/defect-monitor'
    folder.mkdir(exist_ok=True, parents=True)
    with (folder/'run.lock').open('a') as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        (name, alerts), complete = run_audit(ROOT, datetime.now(TZ))
    print(name, '新增优先项', len(alerts))
    if alerts and args.notify:
        try:
            subprocess.run(['/usr/bin/notify-send','-u','critical','GenTactix 缺陷审核',
                            compact(alerts, 3) + '。详见 docs/qa-monitor/ALERTS.md'], timeout=6, check=True)
        except (OSError, subprocess.SubprocessError):
            print('桌面通知不可用。已写入本地告警文件。')
    if not complete:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
