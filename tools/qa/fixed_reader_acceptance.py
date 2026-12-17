"""Run offline fixed-reader, settings, and optional archive acceptance checks with evidence."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[2]
ENGINES = ('chromium', 'firefox', 'webkit')


@dataclass(frozen=True)
class Case:
    key: str
    title: str
    options: tuple[str, ...] = ()


CORE = (
    Case('browser-reader', '固定史料启动、翻页、预览和冷重开'),
    Case('advance-receipt', '翻页请求与回执隔离', ('--advance-response-binding',)),
    Case('import-preview', '导入预览与确认绑定', ('--import-preview-binding',)),
    Case('export-identity', '导出文件与档案身份核对', ('--export-identity',)),
    Case('delete-receipt', '删除回执与只读核对', ('--delete-receipt-binding',)),
    Case('missing-identity', '错档 404 与最近选择保护', ('--missing-session-identity',)),
    Case('progress-identity', '后台状态错档与真实换档区分', ('--progress-session-binding',)),
)
EXTENDED = (
    Case('complete-reader', '完整 67 条阅读、末条焦点、备份与冷重开', ('--complete-reader',)),
    Case('paused-receipt', '实际暂停后端后的末条只读核对', ('--paused-receipt',)),
    Case('startup-assets', '入口资源失败与恢复', ('--history-panel-load',)),
    Case('resume-mirror', '浏览器恢复记录损坏与手动选择', ('--resume-mirror',)),
    Case('saved-list-retry', '存档列表故障、超时与键盘重试', ('--saved-list-retry',)),
    Case('saved-list-stall', '存档列表分批核验停滞与恢复', ('--saved-list-stall',)),
    Case('archive-versions', '档案版本目录读取失败与重试', ('--inventory-retry',)),
    Case('source-comparison', '档案出处核对、超时与版本切换', ('--archive-comparison',)),
    Case('narrow-controls', '320 像素阅读控件与进度断线', ('--narrow-controls',)),
    Case('narrow-map-focus', '窄屏史料抽屉不让焦点进入被遮住的地图', ('--narrow-map-focus', 'fixed')),
    Case('map-base', '在线底图延迟、离线切换与键盘焦点', ('--map-base-keyboard',)),
    Case('map-base-fallback', '固定史料底图自动离线及预览旁重试', ('--map-base-fallback', 'fixed')),
)
TRANSFER = Case('compact-roundtrip', '完整档案真实下载、重复导入阻止与明确恢复')
USER_GUIDE = Case('user-guide', '按中文手册走查史料、跨库交接及冷恢复与模型地址校验')
ARCHIVE_UPGRADE_ASSETS = Case('archive-upgrade-assets', '网页升级后旧资源不可用时仍可读档、核对出处和打开设置')
IMPORT_FILE_ORDER = Case('import-file-order', '导入主备份与配套快照的选择顺序、取消和迟到预览')
IMPORT_MODAL_OPEN = Case('import-modal-open', '导入记录慢读时保持弹窗互斥，取消后不抢焦点')
IMPORT_RECEIPT_CLEANUP = Case('import-receipt-cleanup', '旧导入回执清理不打断新备份，也不在重开时重新提示')
IMPORT_RECEIPT_ORDER = Case('import-receipt-order', '多份本机记录不一致时只核对最新导入，旧记录不复现')
LEGACY_IMPORT_PAIR = Case('legacy-import-pair', '不可移植或未知格式的拒绝、旧版备份配对和恢复')
ARCHIVE_OPEN_FOCUS = Case('archive-open-focus', '从首页用键盘选版和开档，保留保存位置与弹窗焦点')
ARCHIVE_LAUNCH_RESTORE_RACE = Case('archive-launch-restore-race', '迟到的启动恢复不打断首页操作，主动重连不重复写入')
ARCHIVE_PROGRESS_RELOAD = Case('archive-progress-reload', '开档仅查询一次状态，刷新取消在途读请求并区分真实断线')
LAUNCH_MAP_NOTICES = Case('launch-map-notices', '首页底图故障提示与地图图例分行，离线恢复后保留键盘焦点')
SAVED_TAB_STARTUP = Case('saved-tab-startup', '首页资料目录到达时稳定存档标签，不中断正在执行的点击')
SAVED_LIST_FOCUS = Case('saved-list-focus', '刷新时存档消失或换为同编号新档，键盘不误操作')
SAVED_SEARCH_STATUS = Case('saved-search-status', '按编号搜索时区分暂不可读与确实无匹配')
SAVED_LIBRARY = Case('saved-library', '44 份存档冷启动，按编号查找、打开并核对备份')
WARM_ARCHIVE_LIBRARY = Case('warm-archive-library', '后到的大档案分批核验，保留搜索并冷重开')
MODEL_CONFIG_PEER = Case('model-config-peer', '双后端模型配置版本冲突、草稿核对和冷重开')
MODEL_CONNECTION_STAMP = Case('model-connection-stamp', '连接测试进行中另一后端保存配置，拒绝旧测试结果')
MODEL_CONFLICT_FOCUS = Case('model-conflict-focus', '窄窗口下配置冲突后的提示可见与键盘焦点')
MODEL_SAVE_RECEIPT = Case('model-save-receipt', '模型配置保存回执丢失后只读核对')
MODEL_RECEIPT_BINDING = Case('model-receipt-binding', '模型设置的网关异常与迟到连接回执按当前配置核对')
DOCUMENTARY_MODEL_READINESS = Case('documentary-model-readiness', '双后端修复模型配置后从首页恢复讲解入口')
DOCUMENTARY_BODY = Case('documentary-body-output', '拒绝不可见讲解、问答和复盘，明确重试并冷恢复')
DOCUMENTARY_SYNC = Case('documentary-checkpoint-sync', '文书存档区分写入前故障与发布后的目录同步未确认')
DOCUMENTARY_ADVANCE_WAIT = Case('documentary-advance-wait', '讲解翻页仍在后台时可停止等待，刷新及换档后只读核对')
DOCUMENTARY_ADVANCE_CANCEL = Case('documentary-advance-cancel', '文书翻页取消不误伤另一窗口，状态失联时可取消已确认任务')
DOCUMENTARY_CANCEL_RECEIPT = Case('documentary-cancel-receipt', '文书翻页取消回执丢失后，按实际终态清除待确认提示')
DESKTOP = Case('source-desktop', 'Linux 源码桌面退出与导入、删除回执冷恢复', (
    '--verify-fixed-import-reopen', '--verify-fixed-delete-reopen'))
PEER_LAUNCH = Case('peer-launch', '双后端核对首条写入与强退恢复', ('--expect-busy',))
PEER_ADVANCE = Case('peer-advance', '双后端核对尚在写入的翻页', (
    '--expect-independent', '--browser', '--peer-receipt', '--expect-peer-busy'))
ARCHIVE_PEER_RECHECK = Case('archive-peer-recheck', '固定档案的跨窗口翻页被拒后，先只读核对位置')
PEER_IMPORT = Case('peer-import', '双后端紧凑导入回执与落盘后强退', (
    '--expect-independent', '--browser', '--peer-receipt', '--expect-peer-busy', '--abrupt-exit'))
PEER_DELETE = Case('peer-delete', '双后端删除核对与移除后强退', (
    '--expect-independent', '--browser', '--peer-receipt', '--expect-peer-busy', '--abrupt-exit'))
PEER_TOOLS = {
    PEER_LAUNCH: 'fixed_launch_crash', PEER_ADVANCE: 'archive_parallel_commits',
    PEER_IMPORT: 'archive_import_parallel', PEER_DELETE: 'archive_delete_isolation',
}
ARCHIVE_OPEN = Case('archive-snapshot-open', '残缺存档响应与只读重开')
ARCHIVE_COMMIT = Case('archive-snapshot-commit', '导入及首条回执丢失后只读核对', ('--commits',))
ARCHIVE_LAUNCH_STORAGE = Case('archive-launch-storage', '标签页存储不可用时恢复首次开档回执', ('--storage-launch',))
ARCHIVE_IMPORT_STORAGE = Case('archive-import-storage', '标签页存储不可用时恢复备份导入回执', ('--storage-import',))
ARCHIVE_DELETE_STORAGE = Case('archive-delete-storage', '标签页存储不可用时恢复删除回执并保留同编号新档', ('--storage-delete',))
ARCHIVE_ANNOTATION_STORAGE = Case('archive-annotation-storage', '标签页存储不可用时只读找回问答和复盘', ('--storage-annotations',))
ARCHIVE_ADVANCE = Case('archive-snapshot-advance', '错误翻页回执不改变可见位置', ('--advance',))
ARCHIVE_ADVANCE_READBACK = Case('archive-advance-readback', '翻页恢复拒绝错登记及残缺封存内容', ('--advance-readback',))
ARCHIVE_DELAY = Case('archive-snapshot-delayed', '换档或断线后忽略旧翻页响应', ('--delayed',))
ARCHIVE_PREVIEW = Case('archive-snapshot-preview', '封存正文与出处预览错配核对', ('--preview',))
ARCHIVE_PREVIEW_IDENTITY = Case('archive-preview-identity', '史料预览错送与真实替换的独立核对', ('--preview-identity',))
ARCHIVE_PREVIEW_POSITION = Case('archive-preview-position', '跨窗口同步残缺快照时保留史料预览', ('--preview-position',))
ARCHIVE_RETURN_IDENTITY = Case('archive-return-identity', '返回位置时拒绝错送或无登记的档案回复', ('--return-identity',))
ARCHIVE_ANNOTATION = Case('archive-snapshot-annotation', '问答和复盘回执丢失后核对', ('--annotations',))
ARCHIVE_RECONNECT = Case('archive-snapshot-reconnect', '重连期间隔离迟到的问答和复盘', ('--annotation-reconnect',))
ARCHIVE_IMPORT_ENCODING = Case('archive-import-encoding', '拒绝损坏编码和条号，有效备份读到末条', ('--encoding',))
ARCHIVE_ANNOTATION_CONFLICT = Case('archive-annotation-conflict', '同档双窗问答的拒绝、取消和只读同步',
                                   ('--parallel-question', '--after-conflict'))
ARCHIVE_ANNOTATION_STATUS = Case('archive-annotation-status', '进度接口失联时只取消已确认的本次问答',
                                 ('--cancel-question', '--progress-loss-cancel'))
ARCHIVE_COLD_OUTCOME = Case('archive-cold-outcome', '冷恢复区分存档不可读与已删除', ('--cold-outcome',))
ARCHIVE_RESTORE_IDENTITY = Case('archive-restore-identity', '冷重开时核对原存档登记及错送响应', ('--restore-identity',))
ARCHIVE_PROGRESS_REGISTRATION = Case('archive-progress-registration', '后台状态同编号错登记不打断阅读', ('--progress-registration',))
ARCHIVE_REVIEW_SOURCES = Case('archive-review-sources', '补充出处拒绝重复、陈旧和错档响应', ('--review-sources',))
ARCHIVE_PARENT_REVIEWS = Case('archive-parent-reviews', '名单复核与真正替换的独立核对', ('--parent-reviews',))
ARCHIVE_STARTUP_WARNINGS = Case('archive-startup-warnings', '移出坏档后核对存档列表的启动告警')
ARCHIVE_TERMINAL = Case('documentary-terminal', 'Chromium 公开文书读至末条及冷恢复')
ARCHIVE_DESKTOP = Case('desktop-documentary-reconnect', 'Linux 源码桌面后端强退与讲解重连', ('--backend-reconnect',))
ARCHIVE_DESKTOP_CITATIONS = Case('desktop-documentary-citations', '桌面强退后找回问答和复盘并往返出处',
                                 ('--annotations', '--evidence-navigation'))
ARCHIVE_DESKTOP_CASES = (ARCHIVE_DESKTOP, ARCHIVE_DESKTOP_CITATIONS)
SOURCE_CORRUPT_RESUME = Case('desktop-corrupt-resume', 'Linux 桌面损坏的恢复记录与明确重选',
                            ('--verify-corrupt-resume-marker',))
SOURCE_CHECKPOINT_RESUME = Case('desktop-checkpoint-resume', 'Linux 桌面存档不可读和已删除的冷恢复',
                               ('--verify-checkpoint-resume-outcomes',))
SOURCE_LAUNCHER_SHORTCUTS = Case('desktop-launcher-shortcuts', 'Linux 桌面菜单快捷键展开、弹窗保护及原档恢复',
                                 ('--verify-launcher-shortcuts',))
SOURCE_ARCHIVE_CASES = (SOURCE_CORRUPT_RESUME, SOURCE_CHECKPOINT_RESUME, SOURCE_LAUNCHER_SHORTCUTS)
ARCHIVE_BROWSER = (ARCHIVE_OPEN, ARCHIVE_COMMIT, ARCHIVE_LAUNCH_STORAGE, ARCHIVE_IMPORT_STORAGE, ARCHIVE_DELETE_STORAGE, ARCHIVE_ANNOTATION_STORAGE,
                   ARCHIVE_ADVANCE, ARCHIVE_ADVANCE_READBACK, ARCHIVE_DELAY, ARCHIVE_PREVIEW, ARCHIVE_PREVIEW_IDENTITY, ARCHIVE_PREVIEW_POSITION, ARCHIVE_RETURN_IDENTITY,
                   ARCHIVE_ANNOTATION, ARCHIVE_RECONNECT, ARCHIVE_IMPORT_ENCODING, ARCHIVE_ANNOTATION_CONFLICT,
                   ARCHIVE_ANNOTATION_STATUS, ARCHIVE_COLD_OUTCOME, ARCHIVE_RESTORE_IDENTITY, ARCHIVE_PROGRESS_REGISTRATION,
                   ARCHIVE_REVIEW_SOURCES, ARCHIVE_PARENT_REVIEWS,
                   ARCHIVE_STARTUP_WARNINGS)
ARCHIVE_BROWSER_TOOLS = {ARCHIVE_IMPORT_ENCODING:'fixed_import_rejection',
                         ARCHIVE_ANNOTATION_CONFLICT:'documentary_question_retry',
                         ARCHIVE_ANNOTATION_STATUS:'documentary_question_retry',
                         ARCHIVE_STARTUP_WARNINGS:'archive_startup_warnings'}
OUT_OF_SCOPE = (
    'M01–M09 多路径点、节点操作及课堂路线。本套件不执行或验收路线功能。',
    'DSH / AFSIM 实际推演、Qwen 实际调用、系统输入法、真机 Safari、整机重启和安装包验收。',
)


def execute(out, case, command, validator=None, *, env=None):
    folder = out / case.key
    folder.mkdir()
    log = folder / 'console.log'
    errlog = folder / 'stderr.log'
    started = time.monotonic()
    result = {'id': case.key, 'title': case.title, 'command': command,
              'status': 'failed', 'log': str(log.relative_to(out)), 'stderr': str(errlog.relative_to(out))}
    try:
        with log.open('w') as stdout, errlog.open('w') as stderr:
            process = subprocess.run(command, cwd=ROOT, stdout=stdout, stderr=stderr, check=False, env=env)
        result['exit_code'] = process.returncode
        if process.returncode:
            raise RuntimeError(f'command exited with {process.returncode}')
        if validator:
            path = folder / 'result.json'
            evidence = validator(path, log)
            result['evidence'] = str(path.relative_to(out))
            result['observed'] = evidence
        result['status'] = 'passed'
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as reason:
        result['reason'] = str(reason)
    result['seconds'] = round(time.monotonic() - started, 2)
    print(f"{case.key} {result['status']} ({result['seconds']}s)", file=sys.stderr, flush=True)
    return result


def browser_evidence(path, engines, case):
    receipt = json.loads(path.read_text())
    opened, cold = receipt['opened'], receipt['afterBackendRestart']
    if not receipt['checkpointsUnchanged'] or [row['engine'] for row in opened] != list(engines) or [
            row['engine'] for row in cold] != list(engines):
        raise RuntimeError('The browser receipt does not cover every requested engine and unchanged checkpoint')
    for first, restored in zip(opened, cold):
        if (first['pid'] == restored['pid'] or first['entry'] != restored['entry'] or restored['writes'] or
                first.get('pageErrors') or restored.get('pageErrors')):
            raise RuntimeError(f"Cold recovery evidence failed for {first['engine']}")
        if case.key == 'complete-reader' and (first['entry'] != 67 or first['advanced']['advances'] != 66 or
                                               not first['complete']['completed'] or not first['backup']['bytes']):
            raise RuntimeError(f"Full reading or download evidence is missing for {first['engine']}")
        if case.key == TRANSFER.key and (first['entry'] != 67 or not first['importedWithoutOverwriting'] or
                                         not first['duplicateBlocked']):
            raise RuntimeError(f"Backup round trip evidence is missing for {first['engine']}")
        if case.key == 'map-base-fallback':
            require_fields(first, dict(failedProviderStopped=True, timedOutProviderStopped=True,
                           staleTilesIgnored=True, manualRestore=True, partialProviderKeptOnline=True,
                           preferencePreserved=True, previewPreserved=True, actionNotCovered=True,
                           terrainSelectedFromToolbar=True, coveredPickerSkipped=True, pickerAvailableAfterDrawerClosed=True,
                           extraWrites=0, pageErrors=[]), first['engine'])
        if case.key == 'narrow-map-focus':
            require_fields(first, dict(narrowRightSkippedMap=True, narrowLeftSkippedMap=True, wideKeptMapAvailable=True,
                           resizeReturnedFocus=True, resizePreservedDrawerFocus=True, escapeKeptFocus=True,
                           explicitMapFocusRestored=True, resizeKeptOnlyFocusedDrawer=True, previewPreserved=True,
                           extraWrites=0, pageErrors=[]), first['engine'])
        if case.key == 'resume-mirror':
            require_fields(first, dict(durableRepairsMirror=True, invalidMirrorCases=2, automaticArchiveReadsBeforeChoice=0,
                           noticeWithKeyboardListAction=True, noticeClearedAfterOpen=True, manualOpenPinned=True,
                           legacyOnlyMigrates=True, progressSettledChecks=4, checkpointUnchanged=True,
                           extraWrites=0, pageErrors=[]), first['engine'])
        if case.key == 'missing-identity':
            require_fields(first, dict(entry=1,coldForeignResponseDelivered=True,coldSelectionRetained=True,
                           legacyForeignPreviewRetained=True,foreignDeleteRejected=True,foreignStatusRejected=True,
                           authenticStatusRecovered=True,deleteRequests=1,checkpointUnchanged=True,pageErrors=[]), first['engine'])
        if case.key == 'progress-identity':
            require_fields(first, dict(foreignStatusIgnored=True,legacyStatusVerifiedReadOnly=True,
                foreignDeleteStatusIgnored=True,sameIdForeignDeleteStatusIgnored=True,genuineReplacementDetected=True,
                manualOpenRecovered=True,deleteRequests=1,pageErrors=[]),first['engine'])
        if case.key == 'startup-assets':
            require_fields(first, dict(entry=3,openedWithoutAdditionalAssets=True,previewedEntry=5,
                           startupFallbackRendered=True,keyboardReloadRestoredLauncher=True,importOnLaunch=True,
                           importInWorkspace=True,blockedFrontendAssets=[],sameCheckpoint=True,noExtraWrites=True,
                           pageErrors=[]), first['engine'])
            denied, retries = first.get('deniedStartup'), first.get('captureRetries')
            captures = ('startup-assets-unavailable','history-without-assets')
            if (not isinstance(denied,list) or not all(isinstance(asset,str) for asset in denied) or
                    not all(any(asset.endswith(suffix) for asset in denied) for suffix in ('.js','.css')) or
                    not isinstance(retries,list) or any(name not in captures for name in retries) or
                    any(retries.count(name)>2 for name in captures) or (first['engine']!='chromium' and retries)):
                raise RuntimeError(f"{first['engine']}: startup fault or captureRetries evidence is incomplete")
    return [{'engine': item['engine'], 'version': item['version'], 'restored_entry': item['entry']} for item in cold]


def desktop_evidence(path, log):
    receipt = json.loads(log.read_text())
    imported, deleted = receipt['desktopFixedImportReopen'], receipt['desktopFixedDeleteReopen']
    if (receipt['artifact'] != 'source' or not receipt['checkpointUnchangedAcrossExits'] or
            not imported['lookupOnly'] or not imported['pendingMarkerCleared'] or not imported['checkpointUnchanged'] or
            not deleted['lookupOnly'] or not deleted['pendingMarkerCleared'] or not deleted['survivorUnchanged']):
        raise RuntimeError('The isolated desktop receipt is incomplete')
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    return {'import_entry': imported['entry'], 'delete_checks_read_only': deleted['lookupOnly'],
            'normal_exit': receipt['normalExitCode'], 'forced_exit': receipt['crashExitCode']}


def peer_evidence(path, case):
    original = path.parent/'run'/'result.json'
    receipt = json.loads(original.read_text())
    busy = {'status':409,'code':'archive_writer_busy'}
    if case == PEER_LAUNCH:
        status = receipt['peerBeforePublish']
        good = (status=={'http':409,'state':None,'code':'archive_writer_busy'} and receipt['earlyExit']==-9 and
                receipt['entry']==1 and receipt['writes']==1 and not receipt['pageErrors'] and
                all(receipt[key] for key in ('readOnlyCheckBeforeRetry','sameRequestRetried','stagingRemoved',
                                             'priorTracePreservedSeparately','peerReadAfterRetry')))
        observed = {'entry':receipt['entry'],'forced_exit':receipt['earlyExit'],'writes':receipt['writes']}
    else:
        browser = receipt['browser']
        good = not browser['pageErrors']
        observed = {}
        if case == PEER_ADVANCE:
            good = (good and browser['peerWhileHeld']=={**busy,'advanceBlocked':True} and browser['entries']==[2,2] and
                    browser['writes']==2 and browser['peerRecoveredAfterCommit'] and
                    browser['secondCommittedWhileFirstHeld'] and receipt['checkpoints_unchanged'])
            observed = {'entries':browser['entries'],'writes':browser['writes']}
        elif case == PEER_IMPORT:
            fault = receipt['abrupt_exit']
            good = (good and browser['peerReceipt']=={**busy,'ticketRetained':True} and browser['peerReadyAfterCommit'] and
                    browser['entry']==receipt['cold_entry']==fault['entry']==67 and
                    browser['calls']=={'preview':1,'import':1,'otherWrites':0} and receipt['checkpoints_unchanged'] and
                    fault['exit_code']==-9 and fault['after_replace_before_registration'] and
                    fault['cold_receipt_recovered'] and fault['no_resubmission'])
            observed = {'entry':browser['entry'],'uploads':browser['calls']['import'],'forced_exit':fault['exit_code']}
        elif case == PEER_DELETE:
            fault = receipt['abrupt_exit']
            good = (good and browser['peerWhileHeld']=={**busy,'retryBlocked':True} and browser['failedDeletionRetained'] and
                    browser['explicitRetrySucceeded'] and browser['otherOpenedAndAdvanced'] and receipt['untouched_on_failure'] and
                    receipt['deleted_not_resurrected'] and fault['exit_code']==-9 and fault['after_unlink_before_receipt'] and
                    fault['peerWhileHeld']==busy and fault['peerConfirmedAfterRestart'] and fault['no_resubmission'])
            observed = {'other_entry':browser['otherEntry'],'forced_exit':fault['exit_code'],
                        'peer_confirmed_after_restart':fault['peerConfirmedAfterRestart']}
        else:
            good = False
    if not good:
        raise RuntimeError(f'Missing or invalid dual-backend proof for {case.key}')
    path.write_text(original.read_text(encoding='utf-8'), encoding='utf-8')
    return {**observed, 'browser':'chromium', 'held_status':409, 'detailed_receipt':'run/result.json'}


def require_fields(record, expected, context):
    for dotted, value in expected.items():
        actual = record
        for part in dotted.split('.'):
            actual = actual.get(part) if isinstance(actual, dict) else None
        if type(actual) is not type(value) or actual != value:
            raise RuntimeError(f'{context}: expected {dotted} = {value!r}')


def nested_fields(group, fields):
    return {f'{group}.{key}': value for key, value in fields.items()}


def guide_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(original)
    if not isinstance(rows, list) or [item['engine'] for item in rows] != list(engines):
        raise RuntimeError('Guide walkthrough did not cover every requested browser')
    expected = dict(sameCheckpointAfterRestart=True, correctedModelConfigAfterRestart=True,
                    bothCheckpointsUnchangedOnColdRead=True, sourceUnchangedAfterTargetDelete=True)
    expected.update(nested_fields('manual', dict(U01=True, U02=True, U03=True, U05=True, U08=True,
        fullWidthYearMatches=True,
        localModelConfigSaved=True, invalidPortRejected=True, configurationUnchangedOnRejection=True,
        correctedDraftSaved=True, connectionFailureInjected=True, providerRequests=0, pageErrors=[],
        exportedSavedEntryFromPreview=True, duplicateImportBlocked=True, previewCancelKeptTargetEmpty=True)))
    for group in ('cold', 'coldTarget'):
        expected.update(nested_fields(group, dict(U07=True, restoredEntry=2, foundArchiveByUppercaseId=True,
                                                  writes=0, pageErrors=[])))
    expected.update(nested_fields('cleanup', dict(U06=True, U13=True, searchClearedAndFocused=True,
        cancelPreservedTarget=True, confirmedTargetDeleteOnly=True, sourceReopenedEntry=2, writes=1, pageErrors=[])))
    for item in rows:
        require_fields(item, expected, f'guide walkthrough {item["engine"]}')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'restored_entry':2, 'invalid_port_rejected':True, 'provider_requests':0,
            'full_width_year_matches':True,
            'saved_entry_exported_from_preview':True, 'duplicate_import_blocked':True,
            'archive_found_by_uppercase_id':True, 'independent_libraries_reopened_read_only':True,
            'only_target_copy_deleted':True}


def archive_upgrade_assets_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt,dict(baseline=False),ARCHIVE_UPGRADE_ASSETS.key)
    rows = receipt.get('runs')
    if not isinstance(rows,list) or [row.get('engine') if isinstance(row,dict) else None for row in rows] != list(engines):
        raise RuntimeError('Asset replacement must cover every requested browser')
    expected = dict(baseline=False,deniedAssets=[],assetCutoffStatus=404,configLoads=1,comparisonLoads=2,
                    comparedEdition='1.4.0',importDialogUsable=True,settingsUsable=True,draftSurvived=True,
                    entryAfterActions=2,apiWrites=[],uncaughtPageErrors=[],checkpointUnchanged=True)
    for row in rows:
        require_fields(row,expected,f'{ARCHIVE_UPGRADE_ASSETS.key} {row["engine"]}')
    path.write_text(original,encoding='utf-8')
    return {'engines':list(engines),'asset_cutoff_confirmed':True,'settings_loaded_only_on_request':True,
            'comparison_entrances':2,'writes':0}


def archive_open_focus_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(original)
    expected = [(engine,width) for engine in engines for width in (390,1440)]
    if not isinstance(rows,list) or [(row['engine'],row['width']) for row in rows] != expected:
        raise RuntimeError('Archive focus must cover each requested browser at both widths')
    for row in rows:
        context = f'{row["engine"]} {row["width"]}'
        require_fields(row, dict(baseline=False, tabReachedAdvance=True, reopenedAtSavedEntry=2,
                                 modalFocusPreserved=True, pageErrors=[]), context)
        narrow = row['width'] == 390
        require_fields(row, nested_fields('launcherKeyboard', dict(initialMapStops=0 if narrow else 1,
                       mapFocusRecoveredOnResize=not narrow, overviewRestoredAfterCollapse=narrow,
                       configureHeadingFocused=True, selectedButtonRefocused=True, beforeLaunchWrites=0)), context)
        keyboard = row['launcherKeyboard']
        edition = keyboard.get('selectedVersion')
        default = keyboard.get('defaultVersion')
        if (not isinstance(default, str) or not isinstance(edition, str) or not edition or not default
                or edition == default or keyboard.get('submittedVersion') != edition or keyboard.get('savedVersion') != edition):
            raise RuntimeError(f'{context}: chosen archive edition was not submitted and stored')
        for phase, entry in (('first',1), ('reopened',2), ('returned',2)):
            focus = row[phase]
            require_fields(focus,dict(summary=True),f'{context} {phase}')
            label = focus.get('label')
            if not isinstance(label, str) or f'史料事件 {entry}' not in label.split(' · '):
                raise RuntimeError(f'{context} {phase}: missing saved position in the focus label')
        writes = row['writes']
        if (not isinstance(writes, list) or len(writes)!=2 or writes[0]!='/api/sessions/fixed-launch'
                or not isinstance(writes[1], str) or not re.fullmatch(r'/api/sessions/[0-9a-f]{12}/next', writes[1])):
            raise RuntimeError(f'{context}: unexpected archive writes')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'viewports':[390,1440], 'launcher_keyboard_verified':True,
            'tab_reaches_advance':True, 'open_modal_preserved':True}


def launch_map_notices_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(original)
    widths = (390, 1024, 1440)
    if not isinstance(rows, list) or [(row['engine'], row['width']) for row in rows] != [
            (engine, width) for engine in engines for width in widths]:
        raise RuntimeError('Home map notices must cover every requested browser at all three widths')
    for row in rows:
        context = f'{row["engine"]} {row["width"]}'
        wide = row['width'] != 390
        has_side_space = row['width'] == 1440
        require_fields(row, dict(restoredFocus=True, legendVisibleAfterRecovery=wide, narrowMapRevealed=not wide,
                                 hiddenByManager=not has_side_space, mapNoticeFocusRecoveredOnResize=has_side_space,
                                 sessionCount=0, extraWrites=0, pageErrors=[]), context)
        stages = ['afterCollapse', 'offline']
        if has_side_space:
            stages.insert(0, 'wideInitial')
        else:
            require_fields(row, dict(wideInitial=None), context)
        for stage in stages:
            require_fields(row, nested_fields(stage, dict(overlap=False, attributionOverlap=False, panelOverlap=False,
                                                          buttonHit=True)), context)
            boxes = row[stage]
            names = ('caption', 'notice', 'action', 'attr')
            for name in names:
                box = boxes.get(name)
                if not isinstance(box, dict) or any(type(box.get(axis)) not in (int,float) for axis in ('x','y','w','h')):
                    raise RuntimeError(f'{context}: missing {stage}.{name} bounds')
                visible = box['w'] > 0 and box['h'] > 0
                if visible != (name != 'caption' or wide):
                    raise RuntimeError(f'{context}: unexpected {stage}.{name} visibility')
            if (wide and boxes['caption']['y'] + boxes['caption']['h'] > boxes['notice']['y'] + .5
                    or boxes['notice']['y'] + boxes['notice']['h'] > boxes['attr']['y'] + .5):
                raise RuntimeError(f'{context}: {stage} rectangles do not form a separated stack')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'viewports':list(widths), 'uncovered_action':True, 'restored_map_focus':True,
            'archive_writes':0}


def saved_library_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(checkpointUnchanged=True), 'Saved library')
    rows = receipt.get('runs')
    if not isinstance(rows, list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Saved library must cover every requested browser')
    for row in rows:
        context = f'{row["engine"]} saved library'
        require_fields(row, dict(width=390, rows=44, titleAndVersionMatches=36, openedEntry=67,
                                 partialAndFinalEmptyDistinguished=True, idSearch=True, localFilter=True,
                                 clearRestoredFocus=True, filterSurvivedRefresh=True, cancelledDelete=True,
                                 linkedFigurePreviewPreservedEntry=True, backupIdMatches=True, writes=0, pageErrors=[]), context)
        counts = [(batch['count'], batch['remaining']) for batch in row['batches']]
        if (len(counts) < 2 or counts[0][1] <= 0 or counts[-1] != (44, 0)
                or any(count + remaining != 44 for count, remaining in counts)):
            raise RuntimeError(f'{context}: missing complete incremental evidence')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'archives':44, 'opened_entry':67, 'archive_writes':0}


def warm_archive_library_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(original)
    if not isinstance(rows,list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Warm library must cover every requested browser')
    batches = [dict(visible=visible,pending=5-visible) for visible in (3,4,5)]
    for row in rows:
        require_fields(row, dict(batches=batches, loadedAfterListing=2, onlyChosenArchiveLoaded=True,
            searchRetained=True, openedEntry=67, coldReopenEntry=67, archiveIdentityMatched=True,
            checkpointsUnchanged=True, writes=[], pageErrors=[]), f'{row["engine"]} warm archive library')
    path.write_text(original,encoding='utf-8')
    return {'engines':list(engines),'late_archives':3,'opened_entry':67,'archive_writes':0}


def import_modal_open_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(baseline=False), 'Import modal open')
    rows = receipt.get('runs')
    if not isinstance(rows, list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Import modal open must cover every requested browser')
    for row in rows:
        require_fields(row, dict(baseline=False, openedImmediately=True, settingsShortcutIgnoredWhileImportOpen=True,
                                 cancelledReadDidNotReopen=True, settingsDraftAndFocusPreserved=True,
                                 reopenedTicketAccessible=True, escapedReadIgnoredAfterReopen=True,
                                 newFileFocusWhenNoTicket=True, browserWrites=0, pageErrors=[]),
                       f'{row["engine"]} import modal open')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'stale_native_read_ignored':True, 'dialog_exclusivity':True, 'writes':0}


def legacy_import_pair_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(baseline=False), 'Legacy import pair')
    require_fields(receipt['api'], dict(rejectedInPreviewAndConfirm={
        '编号':422, '保存回合':422, '保存回合格式':422, '档案内容':422,
    }, rawAndObjectRequests=True, rejectedPairsNotWritten=True, matchingPairRestored=True,
        metadataOnlyWarned=True, actualImports=1,
        rejectedFormatCases=['localV3','unknownVersion','emptyTag','nullTag','objectTag'],
        rejectedFormatsNotWritten=True, malformedDefinitionRejected=True,
        portableFormatsAccepted=['gentactix-session-v1','gentactix-session-v2']),
        'Legacy import pair API')
    rows = receipt.get('runs')
    if not isinstance(rows, list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Legacy import pair must cover every requested browser')
    for row in rows:
        require_fields(row, dict(mismatchedPreviewBlocked=True, metadataOnlyWarningVisible=True,
                                 localCheckpointRejectedWithCompanion=True, unknownVersionRejectedWithCompanion=True,
                                 matchingPreviewUnblocked=True, nothingWrittenBeforeConfirm=True,
                                 actualImports=1, restoredTurn=1, pageErrors=[]), f'{row["engine"]} legacy import pair')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'mismatches_rejected_in_preview_and_confirm':4,
            'invalid_formats_rejected_in_preview_and_confirm':5,
            'actual_imports_per_engine':1, 'metadata_only_warning':True}


def import_file_order_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(baseline=False), 'Import file selection')
    rows = receipt.get('runs')
    if not isinstance(rows, list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Import file selection must cover every requested browser')
    for row in rows:
        require_fields(row, dict(baseline=False, companionDeferred=True, primaryCouldBeReplaced=True,
                                 discardedLocalRead=True, latePreviewDidNotReplaceSelection=True,
                                 nothingCommittedBeforeConfirm=True, exactNewFileImported=True, previews=4, commits=1,
                                 originalCheckpointUnchanged=True, pageErrors=[]),
                       f'{row["engine"]} import file selection')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'late_preview_ignored':True, 'actual_imports_per_engine':1}


def import_receipt_cleanup_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(baseline=False), IMPORT_RECEIPT_CLEANUP.key)
    rows = receipt.get('runs')
    if not isinstance(rows,list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Import receipt cleanup must cover every requested browser')
    for row in rows:
        require_fields(row, dict(missingReadCompleted=True, previewRetainedFocus=True, reopenIgnoredSettledTicket=True,
                                 postsBeforeConfirmation=0, postsAfterConfirmation=1, openedEntry=2,
                                 sourceUnchanged=True,savedCopies=1,pageErrors=[]), row['engine']+' import receipt cleanup')
    path.write_text(original,encoding='utf-8')
    return {'engines':list(engines),'stale_cleanup_ignored':True,'actual_imports_per_engine':1}


def import_receipt_order_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(baseline=False), IMPORT_RECEIPT_ORDER.key)
    rows = receipt.get('runs')
    channels = ('native','fallback','tab','native-retained')
    if not isinstance(rows,list) or [(row['engine'],row['channel']) for row in rows] != [
            (engine,channel) for engine in engines for channel in channels]:
        raise RuntimeError('Import receipt ordering must cover all four storage conditions in every requested browser')
    for row in rows:
        require_fields(row, dict(latestOpened=True,entry=2,oldReceiptNotReoffered=True,uploadsBeforeReload=1,
                                 uploadsAfterReload=0,twoCheckpoints=True,oldCheckpointUnchanged=True,
                                 sourceUnchanged=True,clockCorrectionChecked=row['channel']!='fallback',
                                 survivedDeniedCleanup=row['channel']=='native-retained',pageErrors=[]),
                       f'{row["engine"]} {row["channel"]} import receipt order')
    path.write_text(original,encoding='utf-8')
    return {'engines':list(engines),'storage_conditions':list(channels),'uploads_after_reload':0}


def archive_launch_restore_race_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(checkpointUnchanged=True), ARCHIVE_LAUNCH_RESTORE_RACE.key)
    checks = {
        'late-read': dict(draftPreserved=True, focusPreserved=True, explicitReopenEntry=2),
        'passive-reopen': dict(recoveredEntry=2),
        '503-reconnect': dict(recoveredEntry=2),
        'slow-resume-storage': dict(savedTabPreserved=True, noAutomaticReads=True, explicitReopenEntry=2),
    }
    rows = receipt.get('runs')
    if not isinstance(rows, list) or [(row['engine'], row['case']) for row in rows] != [
            (engine, case) for engine in engines for case in checks]:
        raise RuntimeError('Archive launch recovery must cover all four cases on each requested browser')
    for row in rows:
        require_fields(row, dict(writes=0, **checks[row['case']]), f'{row["engine"]} {row["case"]}')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'cases_per_engine':len(checks), 'checkpoint_changed':False}


def archive_progress_reload_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(original)
    if not isinstance(rows,list) or [row.get('engine') if isinstance(row,dict) else None for row in rows] != list(engines):
        raise RuntimeError('Progress reload must cover every requested browser')
    for row in rows:
        context = f'{ARCHIVE_PROGRESS_RELOAD.key} {row["engine"]}'
        require_fields(row,dict(baseline=False,entry=1,startupProgressReads=1,oldReadCancelled=True,
                                reloadedWithNoExtraWrites=True,real503Reported=True,progressResumed=True,
                                domErrors=[],coldCheckpointUnchanged=True),context)
        disconnected = row.get('serverDisconnectionsDuringReload')
        if type(disconnected) is not int or disconnected < 1:
            raise RuntimeError(f'{context}: expected serverDisconnectionsDuringReload >= 1')
        notes = row.get('webKitNavigationDiagnostics')
        if type(notes) is not int or notes not in ((0,1) if row['engine']=='webkit' else (0,)):
            raise RuntimeError(f'{context}: unexpected webKitNavigationDiagnostics')
    path.write_text(original,encoding='utf-8')
    return {'engines':list(engines),'initial_progress_reads':1,'recovered_entry':1,
            'real_transport_failure_shown':True,'checkpoint_changed':False}


def saved_search_status_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(original)
    if not isinstance(rows, list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Saved search must cover every requested browser')
    for row in rows:
        require_fields(row, dict(coldAndWarmDamageIdentified=True, unknownTitleNotFinal=True, narrowNoticeFits=True,
                                 mixedMatchDistinguished=True, filterRetainedAfterRepair=True,
                                 trueAbsenceDistinguished=True, restoredEntry=2, checkpointsUnchanged=True,
                                 writes=0, pageErrors=[]), row['engine']+' saved search')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'unreadable_number_distinguished':True, 'restored_entry':2}


def saved_list_focus_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(baseline=False), 'Saved list focus')
    rows = receipt.get('runs')
    widths = (320, 1200)
    if not isinstance(rows, list) or [(row['engine'], row['width']) for row in rows] != [
            (engine, width) for engine in engines for width in widths]:
        raise RuntimeError('Saved list focus must cover each engine at both widths')
    for row in rows:
        require_fields(row, {
            'replacedFocus.id':'saved-library-search', 'replacedFocus.tag':'INPUT', 'replacedFocus.archive':None,
            'removedFocus.id':'saved-library-search', 'removedFocus.tag':'INPUT', 'removedFocus.archive':None,
            'oldRowNotReused':True, 'replacementStillPresent':True, 'survivingFocusPreserved':True,
            'searchNotInterrupted':True, 'checkpointsUnchanged':True, 'browserWrites':0, 'pageErrors':[],
        }, f'{row["engine"]} {row["width"]} saved list focus')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'widths':list(widths), 'safe_focus':True, 'archive_writes':0}


def saved_tab_startup_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(checkpointUnchanged=True), 'Saved tab during catalog loading')
    rows = receipt.get('runs')
    widths = (390, 1200, 1440)
    if not isinstance(rows, list) or [(row['engine'], row['width']) for row in rows] != [
            (engine, width) for engine in engines for width in widths]:
        raise RuntimeError('Saved tab must cover every requested browser at all three widths')
    expected_events = [dict(name=name, id='launch-tab-recent', trusted=True)
                       for name in ('pointerdown', 'pointerup', 'click')]
    for row in rows:
        context = f'{row["engine"]} {row["width"]}'
        require_fields(row, dict(selected=True, restoredEntry=1, extraWrites=0, pageErrors=[]), context)
        events = row.get('events')
        if not isinstance(events,list) or len(events)!=len(expected_events):
            raise RuntimeError(f'{context}: missing trusted click events')
        for actual, expected in zip(events,expected_events):
            require_fields(actual,expected,context)
        for axis in ('shiftX','shiftY'):
            shift = row.get(axis)
            if type(shift) not in (int, float) or not 0 <= shift <= .5:
                raise RuntimeError(f'{context}: saved tab moved while the click was held ({axis})')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'viewports':list(widths), 'trusted_initial_click':True, 'checkpoint_changed':False}


def model_config_peer_evidence(path):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    expected = dict(staleSaveStatus=409, cipherUnchangedOnConflict=True, staleTestStatus=409, refreshedPeer=True,
                    savedAfterRebase=True, bothBackendsAgree=True, concurrentSaveStatuses=[200,409],
                    heldWriterLockProtected=True, coldReopened=True, latestPlaceholderRetained=True,
                    bothBackendsFrozen=False)
    expected.update(nested_fields('browser', dict(statuses=[200,409,200], draftPreserved=True, peerModelAdopted=True,
                                                  noKeyDisplayed=True, providerRequests=0)))
    require_fields(receipt, expected, MODEL_CONFIG_PEER.key)
    path.write_text(original, encoding='utf-8')
    return {'browser':'chromium', 'stale_save':409, 'stale_test':409, 'writes_in_race':1, 'cold_reopen':True}


def model_conflict_focus_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(baseline=False), 'Model conflict focus')
    rows = receipt.get('runs')
    if not isinstance(rows, list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Model conflict focus must cover every requested browser')
    for row in rows:
        require_fields(row, dict(baseline=False, width=320, height=420, conflictActionFocused=True,
                                 conflictExplanationVisible=True, reloadAndRetestByKeyboard=True,
                                 userMovedFocusPreserved=True, connectionTests=3, extraWrites=0, pageErrors=[]),
                       f'{row["engine"]} model conflict focus')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'viewport':[320,420], 'keyboard_recovery':True, 'voluntary_focus_preserved':True}


def model_connection_stamp_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(baseline=False), 'Model connection result')
    require_fields(receipt['api'], dict(staleSuccessStatus=409, staleFailureStatus=409, normalFailureStatus=502,
                                        peerSaveWhileWaiting=True, sameBackendSaveBlocked=True, testedNewModel=True,
                                        vaultUnchangedByTests=True), 'Model connection result API')
    rows = receipt.get('runs')
    if not isinstance(rows, list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Model connection result must cover every requested browser')
    for row in rows:
        require_fields(row, dict(baseline=False, staleResponseStatus=409, readLatestAndRetest=True,
                                 sourcesReconciled=True, connectionTests=2, extraWrites=0,
                                 vaultUnchangedByTests=True, pageErrors=[]), f'{row["engine"]} model connection result')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'stale_success_and_failure_rejected':True, 'fresh_result_passed':True}


def model_save_receipt_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(original)
    if not isinstance(rows, list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Model save receipt did not cover every requested browser')
    for row in rows:
        require_fields(row, dict(timeout=74, coldTimeout=74, checkpointUnchanged=True, backendCommitted=True,
                                recheckOffered=True, recheckReadOnly=True, rejectedReadRetainsDraft=True,
                                uncommittedDraftRetained=True, malformedReplyRechecked=True, keyNotClaimed=True,
                                saveTimeoutRechecked=True, reopenPreservedPendingReview=True,
                                independentWriteStatuses=[200,200,200], browserWrites=5, providerRequests=0,
                                pageErrors=[]), f'{MODEL_SAVE_RECEIPT.key} {row["engine"]}')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'read_only_recheck':True, 'draft_preserved':True, 'cold_reopen':True,
            'provider_requests':0}


def model_receipt_binding_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(baseline=False), MODEL_RECEIPT_BINDING.key)
    rows = receipt.get('runs')
    if not isinstance(rows,list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Model receipt binding must cover all requested browsers')
    for row in rows:
        require_fields(row, dict(committed503Rechecked=True,typedRejectionStillRetryable=True,
                                 lateStaleSuccessSuppressed=True,missingRevisionRejected=True,wrongModelRejected=True,
                                 lostConfigReadSuppressedSuccess=True,retestSucceeded=True,disconnectClearedSuccess=True,
                                 configuredVaultUnchanged=True,browserPuts=2,pageErrors=[],activeModel='fixture-after',
                                 savedTimeout=67,noArchivesWritten=True), f'{row["engine"]} {MODEL_RECEIPT_BINDING.key}')
    path.write_text(original,encoding='utf-8')
    return {'engines':list(engines),'ambiguous_save_rechecked':True,'late_success_rejected':True}


def archive_peer_recheck_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    require_fields(receipt, dict(baseline=False,candidatePartial=False), ARCHIVE_PEER_RECHECK.key)
    rows = receipt.get('runs')
    expected = [(engine,kind) for engine in engines for kind in ('cursor','writer')]
    if not isinstance(rows,list) or not all(isinstance(row,dict) for row in rows) or [
            (row.get('engine'),row.get('kind')) for row in rows] != expected:
        raise RuntimeError('Archive peer recheck needs both conflicts in all requested browsers')
    for row in rows:
        kind = row['kind']
        require_fields(row, dict(guardedRecovery=True,positionWhileUnresolved=1,positionAfterCheck=2,
                                 positionAfterExplicitAdvance=3,blockedUntilVerified=True,
                                 checkpointUnchangedDuringReadback=True,keptOwnAndPeerActionsSeparate=True,
                                 refusalAndSyncNoticesVisible=True,keyboardFocusRestored=True,
                                 guardRejectedWhilePeerWriting=kind=='writer',earlierSnapshotUnavailable=kind=='cursor',
                                 incompleteSnapshotRejected=kind=='cursor',
                                 writesDuringReadback=0,pageErrors=[],realSeparateBackends=True),
                       f'{row["engine"]} {ARCHIVE_PEER_RECHECK.key}/{kind}')
    path.write_text(original,encoding='utf-8')
    return {'engines':list(engines),'separate_backends':True,'conflicts':['cursor','writer'],
            'manual_advance_only_after_readback':True,'writes_during_readback':0}


def documentary_model_readiness_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(original)
    if not isinstance(rows, list) or [item['engine'] for item in rows] != list(engines):
        raise RuntimeError('Documentary readiness probe did not cover every requested browser')
    for row in rows:
        require_fields(row, dict(repairStatusSequence=[True,False,True,False], actualArchiveEntry=1,
                                 noSettingsReadAfterRepair=True, onlyFixedOpenSubmitted=True, modelStarted=False,
                                 ciphertextUnchanged=True, pageErrors=[], bothBackendsFrozen=False), row['engine'])
        if any(type(ready) is not bool for ready in row['repairStatusSequence']):
            raise RuntimeError(f'{row["engine"]}: readiness status must be boolean')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'peer_repair_verified':True, 'key_only_restore_verified':True,
            'fixed_entry_while_config_unavailable':1, 'model_started':False}


def archive_case_fields(case):
    fields = {'checkpointsUnchanged': True}
    unchanged = dict(checkpointUnchanged=True, pageErrors=0)
    if case == ARCHIVE_OPEN:
        fields.update(manualOpenRecoverable=True, feedbackFocused=True, previousReaderPreserved=True,
                      incompleteColdOpenOffersNoResume=True, coldRetryRestoredSelection=True,
                      manualRetrySwitchedSelection=True, badResponses=['adjudication', 'rag', 'war_state',
                                                                     'chat_messages'],
                      checkpointWrites=0, pageErrors=0)
    elif case == ARCHIVE_COMMIT:
        for group, submit in (('import', 'onlyOneImport'), ('fixed', 'onlyOneLaunch'),
                              ('documentary', 'onlyOneLaunch')):
            fields.update(nested_fields(group, {submit: True, 'readOnlyAfterReload': True, 'checkpointUnchanged': True}))
        fields['import.originalPositionPreserved'] = True
    elif case == ARCHIVE_LAUNCH_STORAGE:
        for group in ('fixed','documentary'):
            fields.update(nested_fields(group, dict(onlyOneLaunch=True, readOnlyAfterReload=True,
                checkpointUnchanged=True, fallbackCleared=True, unrelatedNavigationPreserved=True, opaquePointer=True,
                startupLinkPreservedReceipt=True, providerFixture=group=='documentary')))
        fields['fixed.noUnsafeLinkWithoutHelper'] = True
        fields.update(nested_fields('neitherStore', dict(noUnrecoverableLaunch=True, existingArchiveRestored=True)))
    elif case == ARCHIVE_IMPORT_STORAGE:
        for group in ('fixed','documentary'):
            fields.update(nested_fields(group, dict(onlyOneUpload=True, readOnlyAfterReload=True,
                checkpointUnchanged=True, clearedOwnRecoveryPointer=True, existingLocationPreserved=True,
                opaquePointer=True, startupLinkPreservedReceipt=True)))
        fields.update(nested_fields('neitherStore', dict(noUploadWithoutRecovery=True, fileSelectionPreserved=True,
                                                       existingArchivePreserved=True)))
    elif case == ARCHIVE_DELETE_STORAGE:
        fields.update(nested_fields('deleted', dict(bothPendingAfterRefresh=True, readonlyChecks=2, explicitDeletes=2,
                replacementPreserved=True, otherReceiptRetainedAfterCheck=True, clearedOwnRecoveryPointer=True,
                independentArchiveUnchanged=True, opaquePointer=True, startupLinkPreservedReceipt=True)))
        fields.update(nested_fields('neitherStore', dict(noDeleteWithoutRecovery=True, existingArchivePreserved=True)))
    elif case == ARCHIVE_ANNOTATION_STORAGE:
        fields.update(onePostEach=True,bothRecoveredReadOnly=True,otherReceiptSurvivedRefresh=True,
                      noPlaintextPersisted=True,independentFragmentPreserved=True,checkpointUnchanged=True,
                      noGenerationWithoutRecovery=True,draftPreserved=True,pageErrors=0)
    elif case == ARCHIVE_ADVANCE:
        for group, entry in (('fixed', 2), ('documentary', 3)):
            fields.update(nested_fields(group, dict(unchanged, unverifiedPreviousPositionPreserved=True,
                               readOnlyRetryWithFocus=True, posts=1, positionAfterCheck=entry)))
    elif case == ARCHIVE_ADVANCE_READBACK:
        for mode in ('foreign','source'):
            for kind,entry in (('fixed',2),('documentary',3)):
                fields.update(nested_fields(mode+'.'+kind,dict(mode=mode,kind=kind,falseReplacementShown=False,
                    incompleteAdvanceRendered=False,unverifiedPreviousPositionPreserved=True,
                    rejectedIncorrectSavedEntryText=True,readOnlyRetryRestoredFocus=True,posts=1,
                    positionAfterCheck=entry,checkpointUnchanged=True,pageErrors=[])))
        fields.update(nested_fields('replacement',dict(guardedConflictVerified=True,entryAfterReopen=1,posts=1,pageErrors=[])))
        fields['coldEntries'] = [2,3,2,3,1]
    elif case == ARCHIVE_DELAY:
        for group, entry in (('replacedArchive', 1), ('desktopStatusReconnect', 3)):
            fields.update(nested_fields(group, dict(unchanged, savedEntry=entry, visibleEntry=entry,
                               ignoredOldReply=True, proxyFulfilledOldReply=True, cancelledRequests=1, browserPosts=1)))
    elif case == ARCHIVE_PREVIEW:
        for group, entry in (('fixed', 1), ('documentary', 2)):
            fields.update(nested_fields(group, dict(unchanged, wrongFrozenEntryRejected=True,
                               wrongLocatorRejected=True, incompletePreviewRejected=True, previousPreviewPreserved=True,
                               explicitRetryAndReturnWorked=True, returnedKeyboardFocus=True,
                               acceptsReorderedObjectKeys=True, savedTabSelectedBeforeOpen=True, savedEntry=entry, writes=0)))
    elif case == ARCHIVE_PREVIEW_IDENTITY:
        for group, entry in (('fixed', 1), ('documentary', 2)):
            fields.update(nested_fields(group, dict(foreignPreviewClosedReader=False, originalPreviewPreserved=True,
                               nullIdentityRejected=True, wrongIdentityDigestRejected=True,
                               unavailablePositionPreservedPreview=True, oldBackendRetryAndReturn=True,
                               guardedChecksBeforeReturn=2, savedEntry=entry, writes=0, pageErrors=[])))
        fields.update(nested_fields('replacement',dict(guardedReplacementConfirmed=True, replacementRetiredReader=True,
                                                       entryAfterReopen=1, writes=0, pageErrors=[])))
        fields['coldEntries'] = [1,1,3,2,1]
    elif case == ARCHIVE_PREVIEW_POSITION:
        for mode, entry in (('fixed', 2), ('documentary', 3)):
            fields.update(nested_fields(mode, dict(mode=mode, oldEntry=entry-1, peerSaved=entry, retryRestored=entry,
                               rejected=['no-source-list','short-source-list','wrong-entry-text'],
                               keyboardFocusRestored=True, searchStillAvailable=True, peerCheckpointUnchanged=True,
                               unchangedCursorFullReads=0, browserWrites=0, pageErrors=[])))
    elif case == ARCHIVE_RETURN_IDENTITY:
        for group,entry in (('fixed',1),('documentary',2)):
            fields.update(nested_fields(group,dict(misroutedPositionRejected=True,misroutedSnapshotRejected=True,
                               absentBoundIdentityRejected=True,previewAndCitationsPreserved=True,
                               retryRestoredAndKeptBinding=True,unchangedCursorFullReads=0,
                               reviewSourceFocusRestored=group=='documentary',savedEntry=entry,writes=0,pageErrors=[])))
        fields.update(nested_fields('replacement',dict(guardedReplacementConfirmed=True,replacementRetiredReader=True,
                                                       entryAfterReopen=1,writes=0,pageErrors=[])))
        fields['coldEntries'] = [1,1,3,2,1]
    elif case == ARCHIVE_RESTORE_IDENTITY:
        for group,entry in (('fixed',1),('documentary',2)):
            fields.update(nested_fields(group,dict(falseReplacementShown=False,bothMisroutedRepliesRejected=True,
                missingIdentityRetriedWithBinding=True,selectionPreserved=True,manualChoiceSurvivedGuardedReply=True,
                restoredEntry=entry,writes=0,pageErrors=[])))
        fields.update(nested_fields('replacement',dict(realReplacementRejectedAutomaticOpen=True,
            guardedReplacementConfirmed=True,entryAfterReopen=1,writes=0,pageErrors=[])))
        fields['coldEntries'] = [1,1,3,2,1]
    elif case == ARCHIVE_PROGRESS_REGISTRATION:
        for group,entry in (('fixed',1),('documentary',2)):
            fields.update(nested_fields(group,dict(sameSessionWrongRegistrationClosedReader=False,previewPreserved=True,
                checkOutagePreservedPreview=True,legacyStatusStillUsable=True,explicitNullRejected=True,
                guardedChecks=3,savedEntry=entry,writes=0,pageErrors=[])))
        fields.update(nested_fields('replacement',dict(guardedReplacementConfirmed=True,entryAfterReopen=1,
            writes=0,pageErrors=[])))
        fields['coldEntries'] = [1,1,3,2,1]
    elif case == ARCHIVE_ANNOTATION:
        for group in ('chat', 'review', 'chatUnconfirmed', 'reviewUnconfirmed'):
            retried = group.endswith('Unconfirmed')
            fields.update(nested_fields(group, dict(unchanged, recoveredOriginalResult=True,
                               explicitRetryReusedRequest=retried, receiptReads=1, posts=2 if retried else 1)))
    elif case == ARCHIVE_RECONNECT:
        for group in ('chat', 'review', 'unsent'):
            fields.update(nested_fields(group, dict(offlineSubmissionBlocked=True, cancelledRequests=1, pageErrors=[])))
        for group in ('chat', 'review'):
            fields.update(nested_fields(group, dict(newResultPreserved=True, unresolvedReceiptRetained=True,
                               diskUnchanged=True, posts=1)))
        fields.update(nested_fields('unsent', dict(draftRestored=True, reusedRequest=True, onlyOneAnswerSaved=True)))
    elif case == ARCHIVE_IMPORT_ENCODING:
        fields = dict(invalidFilesRejectedLocally=2, invalidReadingPositionRejected=True,
                      validBomImported=True, cursor=1, otherArchiveUnchanged=True,
                      coldRecoveryUnchanged=True, finishedAfterImport=True, totalEntries=12, terminalConflict=409, pageErrors=[])
    elif case == ARCHIVE_ANNOTATION_CONFLICT:
        fields = dict(foreignCancelBeforeRefusal=False, foreignCancelAfterRefusal=False, refusalPreserved=True,
                      cancelPostsFromSecondTab=0, originalFinished=True, passiveRefresh=True, automaticRetries=0,
                      manualRetrySavedOnce=True, pageErrors=[])
    elif case == ARCHIVE_ANNOTATION_STATUS:
        fields = dict(cancelTerminalDisplay='cancelled', draftRestored=True, noModelFailureBanner=True,
                      cancelWorkedDuringStatusOutage=True, keyboardFocusRestored=True, operationIdBound=True,
                      unknownOperationNotCancellable=True, cancelSubmissions=1, outageControlVerifiedAt=[320,390],
                      persistedCancelStatus='cancelled', noQuestionSavedByCancel=True, nextQuestionSaved=True, pageErrors=[])
    elif case == ARCHIVE_COLD_OUTCOME:
        fields.update(baseline=False, unreadableNotice=True, preservedChoiceDuringReadFailure=True,
                      narrowNoticeFits=True, recoveredEntryAfterRepair=2, confirmedMissingNotice=True,
                      confirmedMissingChoiceCleared=True, openedAlternative=True,
                      oldCheckpointUnchangedBeforeExplicitDeletion=True, rendererWrites=0, pageErrors=[])
    elif case == ARCHIVE_REVIEW_SOURCES:
        fields.update(baseline=False, staleMatchesAfterFailure=False, duplicateAccepted=False,
                      foreignIndexClosedReader=False, wrongSessionRejected=True, legacyPartialRecovery=True,
                      retryRecovered=True, previewReturnedToEntry=1, checkpointWrites=0, pageErrors=[])
    elif case == ARCHIVE_PARENT_REVIEWS:
        fields.update(baseline=False, malformedNoteAccepted=False, foreignReviewClosedRoster=False,
                      contradictoryStateRejected=True, legacyRetryRecovered=True, confirmedReplacementRetired=True,
                      supplementalReplacementRetired=True, rendererWrites=0, pageErrors=[])
    elif case == ARCHIVE_STARTUP_WARNINGS:
        fields.update(warnings=[2,1,0], savedEntry=2, sameBackend=True, refreshKeptFocus=True,
                      staleWorkspaceWarnings=0, pageReloads=0, writes=0, pageErrors=[])
    else:
        raise RuntimeError(f'Unknown archive regression: {case.key}')
    return fields


def documentary_body_evidence(path, engines):
    payload = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(payload)
    if not isinstance(rows, list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Documentary output check must cover every requested browser')
    for row in rows:
        require_fields(row, dict(statuses=[409,200,502,200,502,200,409,200],
                                 failuresShown=True, questionDraftPreserved=True,
                                 existingContentPreserved=True, exactlyOneExplicitRetryEach=True,
                                 entry=2, pageErrors=[], coldRecoveryUnchanged=True, fixtureCalls=8),
                       row['engine']+' documentary result')
    path.write_text(payload, encoding='utf-8')
    return {'engines':list(engines), 'empty_results_rejected_per_engine':4, 'cold_entry':2}


def documentary_sync_evidence(path, engines):
    payload = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    receipt = json.loads(payload)
    require_fields(receipt,dict(baseline=False),DOCUMENTARY_SYNC.key)
    rows = receipt.get('runs')
    if not isinstance(rows,list) or [row.get('engine') if isinstance(row,dict) else None for row in rows] != list(engines):
        raise RuntimeError('Documentary checkpoint sync must cover every requested browser')
    expected = dict(baseline=False,initialDirectorySynced=True,fileFailureStatus=507,fileFailureRetainedReading=True,
                    directoryFailurePublishedEntry=2,directoryFailureVisible=True,annotationClearedWarning=True,
                    annotationSaved=True,memoryWaitedForConfirmedArchive=True,coldCheckpointUnchanged=True,calls=3,pageErrors=[])
    order = ['file','directory','file','file','directory','file','directory','file','directory']
    for row in rows:
        context = f'{DOCUMENTARY_SYNC.key} {row["engine"]}'
        require_fields(row,expected,context)
        events = row.get('events')
        if (not isinstance(events,list) or not all(isinstance(event,dict) for event in events) or
                [event.get('phase') for event in events]!=order):
            raise RuntimeError(f'{context}: file and directory sync order must match every actual commit')
        for index,event in enumerate(events):
            require_fields(event,dict(failed=index in (2,6),candidatePresent=order[index]=='file'),context)
        if (events[0].get('visibleDigest') is not None or not events[1].get('visibleDigest') or
                events[2].get('visibleDigest')!=events[1]['visibleDigest'] or
                events[6].get('visibleDigest')==events[5].get('visibleDigest') or
                not row.get('finalDigest') or events[-1].get('visibleDigest')!=row['finalDigest']):
            raise RuntimeError(f'{context}: checkpoint visibility proof is missing')
    path.write_text(payload,encoding='utf-8')
    return {'engines':list(engines),'pre_publish_status':507,'post_publish_entry':2,'cold_identical':True}


def documentary_advance_wait_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(original)
    if not isinstance(rows, list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('The pending documentary advance must cover every requested browser')
    for row in rows:
        require_fields(row, dict(activeWriteRecognized=True, stopFocusAndCheckFocus=True, otherArchiveOpened=True,
                                 coldIdleStatusUnavailableUnblocked=True, coldStatusReadTimedOut=True,
                                 coldActiveStatusUnavailableStayedGuarded=True,
                                 coldManualGuardedReadRecovered=True,
                                 pendingRecognizedAfterReload=True, independentStatusLossRecovered=True,
                                 reopenedStillGuarded=True, explicitReadOnlyRecovery=True,
                                 restoredEntry=2, unchangedOnReload=True, otherArchiveUnchanged=True,
                                 advancePosts=1, pageErrors=[]), row['engine']+' pending documentary advance')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'restored_entry':2, 'posts_per_engine':1, 'reload_pending_receipt':True}


def documentary_advance_cancel_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(original)
    if not isinstance(rows,list) or [row['engine'] for row in rows] != list(engines):
        raise RuntimeError('Documentary advance cancellation must cover every requested browser')
    for row in rows:
        require_fields(row, dict(peerCancelPrevented=True, matchedOnlyOneCancel=True, ownCancelWithStatusUnavailable=True,
                                 focusReturnedToAdvance=True, readingStateUnchangedAfterCancel=True,
                                 cancelAuditPreserved=True, nativeAbortReportedAsCancellation=True,
                                 manualRetryReached=2, pageErrors=[]),
                       row['engine']+' documentary advance cancellation')
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'cancel_requests_per_engine':1, 'peer_can_finish':True,
            'native_abort_reported_as_cancellation':True, 'retry_entry':2}


def documentary_cancel_receipt_evidence(path, engines):
    original = (path.parent/'run'/'result.json').read_text(encoding='utf-8')
    rows = json.loads(original)
    if (not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows) or
            [row.get('engine') for row in rows] != list(engines)):
        raise RuntimeError('Documentary cancel receipt loss must cover every requested browser')
    for row in rows:
        outcomes = row.get('outcomes')
        if not isinstance(outcomes,list) or len(outcomes)!=2 or any(not isinstance(item,dict) for item in outcomes):
            raise RuntimeError(f"{row['engine']}: both cancel delivery outcomes are required")
        for item, delivered, status, entry, state in zip(outcomes,(True,False),(409,200),(1,2),('cancelled','success')):
            require_fields(item, dict(delivered=delivered,acceptedOnServer=delivered,status=status,finalEntry=entry,state=state,
                                      staleAlert=False,pageErrors=[],finalAlert=[],writes=2,
                                      provisionalText='暂未收到取消回执，仍在等待本次讲解结果。'),
                           f"{row['engine']} cancel response loss (delivered={delivered})")
    path.write_text(original, encoding='utf-8')
    return {'engines':list(engines), 'terminal_statuses':[409,200], 'saved_entries':[1,2],
            'stale_alerts_per_engine':0, 'cancel_requests_per_outcome':1}


def archive_evidence(path, engines, case):
    original = (path.parent / 'run' / 'result.json').read_text(encoding='utf-8')
    receipt = json.loads(original)
    if case == ARCHIVE_TERMINAL:
        fields = dict(sameCheckpointAfterColdRestart=True, noDuplicateOrOutOfRangeModelCalls=True)
        for phase, writes, status in (('walk', 11, 200), ('cold', 0, 0)):
            fields.update(nested_fields(phase, dict(entries=12, completed=True, postedAdvances=writes,
                               finalCommitHttp=status, archivePinned=True, stillReadable=True, noRunningModel=True,
                               pageErrors=[])))
        fields.update(nested_fields('walk', dict(interiorKeyboardFocus='advance', terminalKeyboardFocus='top-controls',
                                                 manuallyMovedFocus='top-controls')))
        require_fields(receipt, fields, case.key)
        sid = receipt['walk'].get('sid')
        if not isinstance(sid, str) or not sid or sid != receipt['cold'].get('sid'):
            raise RuntimeError(f'{case.key}: cold reopen must match the walked archive')
        observed = {'browser': 'chromium', 'entries': 12, 'advances': 11, 'cold_advances': 0}
    elif case == ARCHIVE_DESKTOP:
        require_fields(receipt, dict(invalidSnapshotAdopted=False, retryOffered=True, lastViewPreserved=True,
                       lateReplyCancelled=True, checkpointUnchangedOnReconnect=True, readOnlyRetryRestoredEntry=2,
                       explicitNextEntry=3, pageErrors=0, injectedSnapshots=1, actualBackendTerminated=True,
                       reconnectedToNewManagedBackend=True, desktopStayedOpen=True), case.key)
        pids = [receipt.get(key) for key in ('originalPid', 'restartedPid')]
        if any(type(pid) is not int or pid <= 0 for pid in pids) or len(set(pids)) != 2:
            raise RuntimeError(f'{case.key}: evidence must show different live backend processes')
        observed = {'backend_pids': pids, 'restored_entry': 2, 'manual_next_entry': 3}
    elif case == ARCHIVE_DESKTOP_CITATIONS:
        require_fields(receipt, dict(questionRecoveredReadOnly=True, reviewRecoveredReadOnly=True,
                       questionCitationRoundTrip=True, reviewCitationRoundTrip=True, restoredEvidenceEntry=1,
                       checkpointUnchanged=True, backendRelaunched=True, crashExitCode=-9, durableMarkersCleared=True,
                       markerIsUserOnly=True, scopedMarkerIPC=True, writes=0, pageErrors=[]), case.key)
        observed = {'restored_entry': 1, 'read_only_round_trips': 2, 'writes': 0, 'forced_exit': -9}
    else:
        if (not isinstance(receipt, list) or any(not isinstance(row, dict) for row in receipt) or
                [row.get('engine') for row in receipt] != list(engines)):
            raise RuntimeError(f'{case.key}: receipt must match all requested engines in order')
        fields = archive_case_fields(case)
        for row in receipt:
            context = f"{case.key}/{row['engine']}"
            fields_row = row
            if case == ARCHIVE_PREVIEW_POSITION:
                results = row.get('results')
                if not isinstance(results, list) or any(not isinstance(item, dict) for item in results) or [
                        item.get('mode') for item in results] != ['fixed', 'documentary']:
                    raise RuntimeError(f'{context}: missing fixed and documentary reader results')
                fields_row = {**row, **{item['mode']:item for item in results}}
            require_fields(fields_row, fields, context)
        observed = {'engines': list(engines)}
        if case in (ARCHIVE_LAUNCH_STORAGE,ARCHIVE_IMPORT_STORAGE,ARCHIVE_DELETE_STORAGE):
            observed['startup_link_kept_receipt'] = True
        if case == ARCHIVE_LAUNCH_STORAGE:
            observed.update(one_launch_per_reader=True, readonly_after_refresh=True, existing_archive_restored=True)
        elif case == ARCHIVE_IMPORT_STORAGE:
            observed.update(one_import_per_reader=True, readonly_after_refresh=True, independent_launch_pointer_retained=True)
        elif case == ARCHIVE_DELETE_STORAGE:
            observed.update(readonly_checks_per_engine=2, explicit_deletes_per_engine=2, replacement_preserved=True,
                            independent_delete_receipts=True)
        elif case == ARCHIVE_ANNOTATION_STORAGE:
            observed.update(readonly_checks_per_engine=2, repeated_generation_requests=0,
                            separate_receipts_preserved=True, question_body_not_persisted=True)
        elif case == ARCHIVE_IMPORT_ENCODING:
            observed.update(local_rejections_per_browser=2, invalid_reading_position_rejected=True,
                            restored_entry=2, final_entry=12, terminal_conflict=409)
        elif case == ARCHIVE_ANNOTATION_CONFLICT:
            observed.update(foreign_cancellations=0, automatic_retries=0, manual_retry_saved_once=True)
        elif case == ARCHIVE_ANNOTATION_STATUS:
            observed.update(cancels_per_browser=1, verified_widths=[320,390], saved_by_cancel=False)
        else:
            observed['checkpoints_unchanged'] = True
    path.write_text(original, encoding='utf-8')
    return observed


def source_archive_evidence(path, log, case):
    original = log.read_text(encoding='utf-8')
    receipt = json.loads(original)
    fields = {'artifact': 'source', 'normalExitCode': 0}
    if case == SOURCE_CORRUPT_RESUME:
        fields.update(preservedCorruptMarkerBeforeExplicitSelection=True,
                      staleBrowserMirrorNotRead=True, bothCheckpointsUnchanged=True)
        for group, phase in (('blocked','blocked'), ('chosen','choose'), ('reopened','reopened'),
                             ('absentMarkerMigration','migrated'), ('explicitClearHonored','cleared')):
            fields.update(nested_fields(group, dict(phase=phase, writes=[], pageErrors=[])))
        observed = {'stale_archive_read': False, 'legacy_migration_verified': True, 'explicit_clear_verified': True}
    elif case == SOURCE_CHECKPOINT_RESUME:
        fields.update(nativePointerPreservedBeforeRepair=True, nativePointerClearedOnlyForMissingArchive=True,
                      alternateCheckpointUnchanged=True)
        for group, phase in (('unreadable','unreadable'), ('resumed','resume'), ('alternative','missing')):
            fields.update(nested_fields(group, dict(phase=phase, rendererWrites=0, pageErrors=[])))
        observed = {'unreadable_pointer_preserved': True, 'confirmed_missing_pointer_cleared': True}
    elif case == SOURCE_LAUNCHER_SHORTCUTS:
        fields.update(nativeShortcuts=['Ctrl+,','Ctrl+N'], restoredEntry=1, checkpointUnchanged=True,
                      newBackend=True, archiveWrites=0)
        fields.update(nested_fields('nativeBounds', dict(width=1440,height=900)))
        fields.update(nested_fields('warm',dict(opensSettings=True,modalStayedOpen=True,reopenedCollapsedLauncher=True,
                      duplicateSettingsRead=False,settingsInputKeptFocus=True,importerStayedOpen=True,
                      stackedSettingsDialog=False,titleFocused=True,draftEditionPreserved=True,
                      returnedToOriginalArchive=True,writes=[],pageErrors=[])))
        observed = {'native_shortcuts': ['Ctrl+,','Ctrl+N'], 'modal_preserved': True, 'draft_edition_preserved': True,
                    'duplicate_settings_reads':0, 'modal_stacking_prevented':True,
                    'restored_entry':1, 'archive_writes':0}
    else:
        raise RuntimeError(f'Unknown source desktop archive case: {case.key}')
    require_fields(receipt, fields, case.key)
    path.write_text(original, encoding='utf-8')
    return {**observed, 'normal_exit': 0}


def skipped(case, reason):
    return {'id': case.key, 'title': case.title, 'status': 'not_run', 'reason': reason}


def report(out, profile, engines, results, *, archives=False):
    counts = {state: sum(row['status'] == state for row in results) for state in ('passed', 'failed', 'not_run')}
    scope = 'offline fixed-source reader and documentary archive' if archives else 'offline fixed-source reader only'
    if profile == 'full':
        scope = scope.removesuffix(' only') + ' with model-settings checks'
    data = {'scope': scope, 'profile': profile, 'engines': list(engines),
            'counts': counts, 'cases': results, 'not_covered': OUT_OF_SCOPE}
    (out / 'result.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    lines = ['# 固定史料与公开文书功能验收' if archives else '# 固定史料功能验收', '',
             f"模式 `{profile}` · 浏览器 {', '.join(engines)}", '',
             f"通过 {counts['passed']} · 失败 {counts['failed']} · 本次未运行 {counts['not_run']}", '',
             '| 项目 | 结果 | 证据 |', '| --- | --- | --- |']
    names = {'passed': '通过', 'failed': '失败', 'not_run': '未运行'}
    for row in results:
        evidence = row.get('evidence') or row.get('log')
        if row['status']=='failed' and row.get('stderr'):
            link = f"[标准输出]({row['log']}) · [错误日志]({row['stderr']})"
        else:
            link = f'[记录]({evidence})' if evidence else row['reason'].replace('|', '\\|')
        lines.append(f"| {row['title']} | {names[row['status']]} | {link} |")
    lines += ['', '## 不在本次范围内', '', *(f'- {item}' for item in OUT_OF_SCOPE), '']
    (out / 'summary.md').write_text('\n'.join(lines), encoding='utf-8')
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='New directory for evidence from this run')
    parser.add_argument('--profile', choices=('core','full'), default='core')
    parser.add_argument('--engines', nargs='+', choices=ENGINES, default=ENGINES)
    parser.add_argument('--browser-cache', type=Path, help='Existing Playwright browser installation')
    parser.add_argument('--desktop', action='store_true', help='Also exercise isolated source Electron on Linux')
    parser.add_argument('--multiprocess', action='store_true',
                        help='On Linux, add dual-backend archive, model settings and launch readiness checks')
    parser.add_argument('--archival-regressions', action='store_true',
                        help='Add offline receipt, encoding, concurrency and terminal documentary checks')
    parser.add_argument('--jobs', type=int, default=2, help='Concurrent acceptance cases, use 1 on memory-limited machines')
    args = parser.parse_args()
    if len(set(args.engines)) != len(args.engines):
        parser.error('--engines must not contain duplicates')
    if args.jobs < 1:
        parser.error('--jobs must be at least 1')
    if args.multiprocess and args.profile != 'full':
        parser.error('--multiprocess needs --profile full to produce the private completed import fixture')
    missing = [name for name in ('fastapi', 'uvicorn', 'httpx') if find_spec(name) is None]
    if missing:
        parser.error(f"API test dependencies missing: {', '.join(missing)}. "
                     'Use the API runtime environment with requirements.txt and requirements-dsh.txt installed.')
    out = args.out.resolve()
    if out.exists():
        parser.error('--out must be a new directory')
    out.mkdir(parents=True)
    py = sys.executable
    suite = 'verify_historical_replay_v2.HistoricalInitialApiTests.'
    checks = (
        (Case('typecheck', '前端类型检查'), ['npm','--prefix','frontend','run','typecheck']),
        (Case('build', '前端生产构建'), ['npm','--prefix','frontend','run','build']),
        (Case('ui-contract', '固定史料界面契约'), [py,'verify_history_replay_ui_contract.py']),
        (Case('acceptance-report-contract', '统一验收报告的证据校验'), [py,'verify_fixed_reader_acceptance.py']),
        (Case('storage-contract', '存档目录、并发读取与重连'), [py,'verify_archive_storage_reconnect.py']),
        (Case('receipt-contract', '回执、文件身份及写入边界'), [py,'-m','unittest','-v', *(suite + test for test in (
            'test_fixed_advance_echoes_request_only_after_commit','test_import_confirmation_binds_to_exact_preview_file_texts',
            'test_fixed_import_write_failure_is_not_published_and_can_retry',
            'test_fixed_launch_never_overwrites_advanced_or_reimported_archive',
            'test_archive_export_digest_matches_exact_wire_bytes_in_both_formats',
            'test_guarded_delete_cannot_remove_a_replacement_with_the_same_id',
            'test_imported_fixed_reader_with_null_legacy_command_state_can_be_deleted',
        )), 'verify_history_commentary.HistoryCommentaryTests.test_first_documentary_launch_is_atomic_and_retryable_by_receipt']),
    )
    if args.archival_regressions:
        checks += ((Case('documentary-config-freshness', '公开文书新任务采用最新配置并保留已保存结果'),
                    [py,'-m','unittest','verify_documentary_config_freshness']),)
    results = [execute(out,case,command) for case,command in checks]
    build_ok = next(r for r in results if r['id']=='build')['status']=='passed'
    planned = list(CORE + EXTENDED) if args.profile=='full' else list(CORE)
    optional_full = (USER_GUIDE,ARCHIVE_UPGRADE_ASSETS,IMPORT_FILE_ORDER,IMPORT_MODAL_OPEN,IMPORT_RECEIPT_CLEANUP,IMPORT_RECEIPT_ORDER,
                     LEGACY_IMPORT_PAIR,ARCHIVE_OPEN_FOCUS,ARCHIVE_LAUNCH_RESTORE_RACE,ARCHIVE_PROGRESS_RELOAD,
                     LAUNCH_MAP_NOTICES,SAVED_TAB_STARTUP,
                     SAVED_LIST_FOCUS,SAVED_SEARCH_STATUS,MODEL_SAVE_RECEIPT,MODEL_RECEIPT_BINDING,DOCUMENTARY_BODY,DOCUMENTARY_SYNC,DOCUMENTARY_ADVANCE_WAIT,
                     DOCUMENTARY_ADVANCE_CANCEL,DOCUMENTARY_CANCEL_RECEIPT)
    failed_to_run = [] if args.profile=='full' else [skipped(case,'需要 --profile full')
                                                   for case in EXTENDED + (TRANSFER, SAVED_LIBRARY, WARM_ARCHIVE_LIBRARY, *optional_full)]
    peer_runnable = args.multiprocess and build_ok and sys.platform.startswith('linux')
    if not peer_runnable:
        reason = ('未指定 --multiprocess' if not args.multiprocess else
                  '生产构建失败，没有运行旧产物' if not build_ok else '双后端回执检查需要 Linux')
        failed_to_run.extend(skipped(case,reason) for case in (
            *PEER_TOOLS, ARCHIVE_PEER_RECHECK, MODEL_CONFIG_PEER, MODEL_CONNECTION_STAMP, MODEL_CONFLICT_FOCUS,
            DOCUMENTARY_MODEL_READINESS))
    if args.profile=='full' and not build_ok:
        failed_to_run.extend(skipped(case, '生产构建失败，没有运行旧产物') for case in optional_full)
    qa_env = {**os.environ,'PLAYWRIGHT_BROWSERS_PATH':str(args.browser_cache.resolve())} if args.browser_cache else None

    def run_browser(case, extra=()):
        command = [py,'-m','tools.qa.full_fixed_reader_browser','--out',str(out/case.key),'--engines',*args.engines]
        if args.browser_cache:
            command += ['--browser-cache',str(args.browser_cache.resolve())]
        return execute(out, case, command + list(case.options) + list(extra),
                       lambda path, _: browser_evidence(path,args.engines,case))

    def run_peer(case, source=()):
        command = [py,'-m','tools.qa.'+PEER_TOOLS[case],'--out',str(out/case.key/'run'),*case.options,*source]
        return execute(out,case,command,lambda path, _:peer_evidence(path,case),env=qa_env)

    def run_settings(case, module, validator, *, options=()):
        command = [py,'-m','tools.qa.'+module,'--out',str(out/case.key/'run'),
                   '--frontend',str(ROOT/'frontend'/'dist'),*options]
        if args.browser_cache:
            command += ['--browser-cache',str(args.browser_cache.resolve())]
        return execute(out,case,command,validator,env=qa_env)

    def run_archive(case):
        module = ('documentary_terminal' if case == ARCHIVE_TERMINAL else
                  'desktop_documentary_launch_reopen' if case in ARCHIVE_DESKTOP_CASES else
                  ARCHIVE_BROWSER_TOOLS.get(case, 'archive_open_snapshot'))
        command = [py, '-m', 'tools.qa.' + module, '--out', str(out / case.key / 'run'),
                   '--frontend', str(ROOT / 'frontend' / 'dist'), *case.options]
        if case in ARCHIVE_BROWSER:
            command += ['--engines', *args.engines]
            if args.browser_cache and module != 'documentary_question_retry':
                command += ['--browser-cache', str(args.browser_cache.resolve())]
        return execute(out, case, command, lambda path, _: archive_evidence(path, args.engines, case), env=qa_env)

    archive_plan = (*ARCHIVE_BROWSER, ARCHIVE_TERMINAL) if args.archival_regressions else ()
    if archive_plan and not build_ok:
        failed_to_run.extend(skipped(case, '生产构建失败，没有运行旧产物') for case in archive_plan)
    runnable = []
    for case in planned:
        if not build_ok:
            failed_to_run.append(skipped(case,'生产构建失败，没有运行旧产物'))
        elif case.key=='paused-receipt' and not sys.platform.startswith('linux'):
            failed_to_run.append(skipped(case,'需在 Linux 运行进程暂挂核对'))
        else:
            runnable.append(case)
    # The longest case starts first. Each nested runner owns its own ports and profile.
    runnable.sort(key=lambda case: case.key != 'complete-reader')
    outcomes = {}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(run_browser,case):case for case in runnable}
        if peer_runnable:
            futures.update({pool.submit(run_peer,case):case for case in PEER_TOOLS if case != PEER_IMPORT})
            futures[pool.submit(run_settings,ARCHIVE_PEER_RECHECK,'archive_peer_recheck',
                                lambda path, _: archive_peer_recheck_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = ARCHIVE_PEER_RECHECK
            futures[pool.submit(run_settings,MODEL_CONFIG_PEER,'model_config_peer',
                                lambda path, _: model_config_peer_evidence(path))] = MODEL_CONFIG_PEER
            futures[pool.submit(run_settings,MODEL_CONNECTION_STAMP,'model_connection_stamp',
                                lambda path, _: model_connection_stamp_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = MODEL_CONNECTION_STAMP
            futures[pool.submit(run_settings,MODEL_CONFLICT_FOCUS,'model_conflict_focus',
                                lambda path, _: model_conflict_focus_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = MODEL_CONFLICT_FOCUS
            futures[pool.submit(run_settings,DOCUMENTARY_MODEL_READINESS,'documentary_launch_readiness',
                                lambda path, _: documentary_model_readiness_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = DOCUMENTARY_MODEL_READINESS
        if args.profile=='full' and build_ok:
            futures[pool.submit(run_settings,DOCUMENTARY_BODY,'documentary_body_output',
                                lambda path, _: documentary_body_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = DOCUMENTARY_BODY
            futures[pool.submit(run_settings,DOCUMENTARY_SYNC,'documentary_sync',
                                lambda path, _: documentary_sync_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = DOCUMENTARY_SYNC
            futures[pool.submit(run_settings,DOCUMENTARY_ADVANCE_WAIT,'documentary_advance_wait',
                                lambda path, _: documentary_advance_wait_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = DOCUMENTARY_ADVANCE_WAIT
            futures[pool.submit(run_settings,DOCUMENTARY_ADVANCE_CANCEL,'documentary_advance_wait',
                                lambda path, _: documentary_advance_cancel_evidence(path,args.engines),
                                options=('--cancel-mode','verify','--engines',*args.engines))] = DOCUMENTARY_ADVANCE_CANCEL
            futures[pool.submit(run_settings,DOCUMENTARY_CANCEL_RECEIPT,'documentary_advance_wait',
                                lambda path, _: documentary_cancel_receipt_evidence(path,args.engines),
                                options=('--cancel-receipt','verify','--engines',*args.engines))] = DOCUMENTARY_CANCEL_RECEIPT
            futures[pool.submit(run_settings,USER_GUIDE,'user_guide_walkthrough',
                                lambda path, _: guide_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = USER_GUIDE
            futures[pool.submit(run_settings,ARCHIVE_UPGRADE_ASSETS,'archive_upgrade_assets',
                                lambda path, _: archive_upgrade_assets_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = ARCHIVE_UPGRADE_ASSETS
            futures[pool.submit(run_settings,IMPORT_FILE_ORDER,'import_file_order',
                                lambda path, _: import_file_order_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = IMPORT_FILE_ORDER
            futures[pool.submit(run_settings,IMPORT_MODAL_OPEN,'import_modal_open',
                                lambda path, _: import_modal_open_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = IMPORT_MODAL_OPEN
            futures[pool.submit(run_settings,IMPORT_RECEIPT_CLEANUP,'import_receipt_cleanup',
                                lambda path, _: import_receipt_cleanup_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = IMPORT_RECEIPT_CLEANUP
            futures[pool.submit(run_settings,IMPORT_RECEIPT_ORDER,'import_receipt_order',
                                lambda path, _: import_receipt_order_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = IMPORT_RECEIPT_ORDER
            futures[pool.submit(run_settings,LEGACY_IMPORT_PAIR,'legacy_import_pairing',
                                lambda path, _: legacy_import_pair_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = LEGACY_IMPORT_PAIR
            futures[pool.submit(run_settings,ARCHIVE_OPEN_FOCUS,'archive_open_focus',
                                lambda path, _: archive_open_focus_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = ARCHIVE_OPEN_FOCUS
            futures[pool.submit(run_settings,ARCHIVE_LAUNCH_RESTORE_RACE,'archive_launch_restore_race',
                                lambda path, _: archive_launch_restore_race_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = ARCHIVE_LAUNCH_RESTORE_RACE
            futures[pool.submit(run_settings,ARCHIVE_PROGRESS_RELOAD,'archive_progress_reload',
                                lambda path, _: archive_progress_reload_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = ARCHIVE_PROGRESS_RELOAD
            futures[pool.submit(run_settings,LAUNCH_MAP_NOTICES,'launch_map_notices',
                                lambda path, _: launch_map_notices_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = LAUNCH_MAP_NOTICES
            futures[pool.submit(run_settings,SAVED_TAB_STARTUP,'saved_tab_startup',
                                lambda path, _: saved_tab_startup_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = SAVED_TAB_STARTUP
            futures[pool.submit(run_settings,SAVED_LIST_FOCUS,'saved_list_focus',
                                lambda path, _: saved_list_focus_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = SAVED_LIST_FOCUS
            futures[pool.submit(run_settings,SAVED_SEARCH_STATUS,'saved_archive_search_status',
                                lambda path, _: saved_search_status_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = SAVED_SEARCH_STATUS
            futures[pool.submit(run_settings,MODEL_SAVE_RECEIPT,'model_save_receipt',
                                lambda path, _: model_save_receipt_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = MODEL_SAVE_RECEIPT
            futures[pool.submit(run_settings,MODEL_RECEIPT_BINDING,'model_receipt_binding',
                                lambda path, _: model_receipt_binding_evidence(path,args.engines),
                                options=('--engines',*args.engines))] = MODEL_RECEIPT_BINDING
        if build_ok:
            futures.update({pool.submit(run_archive,case):case for case in archive_plan})
        for future in as_completed(futures):
            row = future.result()
            outcomes[row['id']] = row
    results.extend(outcomes[case.key] for case in planned if case.key in outcomes)
    results.extend(outcomes[case.key] for case in PEER_TOOLS if case.key in outcomes)
    results.extend(outcomes[case.key] for case in (*optional_full, ARCHIVE_PEER_RECHECK, MODEL_CONFIG_PEER, MODEL_CONNECTION_STAMP,
                                                  MODEL_CONFLICT_FOCUS, DOCUMENTARY_MODEL_READINESS)
                   if case.key in outcomes)
    results.extend(outcomes[case.key] for case in archive_plan if case.key in outcomes)
    if args.profile=='full':
        complete = outcomes.get('complete-reader',{})
        if complete.get('status')=='passed':
            receipt = json.loads((out/complete['evidence']).read_text())
            statefile = out/'complete-reader'/receipt['evidence']/'sessions'/(receipt['opened'][0]['id']+'.json')
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                transfer = pool.submit(run_browser,TRANSFER,('--transfer-source',str(statefile)))
                library = pool.submit(run_settings,SAVED_LIBRARY,'saved_library',
                                      lambda path, _: saved_library_evidence(path,args.engines),
                                      options=('--source',str(statefile),'--engines',*args.engines))
                warm_library = pool.submit(run_settings,WARM_ARCHIVE_LIBRARY,'warm_archive_library',
                                           lambda path, _: warm_archive_library_evidence(path,args.engines),
                                           options=('--source',str(statefile),'--engines',*args.engines))
                imported = pool.submit(run_peer,PEER_IMPORT,('--source',str(statefile))) if peer_runnable else None
                results.append(transfer.result())
                results.append(library.result())
                results.append(warm_library.result())
                if imported:
                    results.append(imported.result())
        else:
            failed_to_run.append(skipped(TRANSFER,'未取得本轮完整阅读的测试备份源'))
            failed_to_run.append(skipped(SAVED_LIBRARY,'未取得本轮完整阅读的测试备份源'))
            failed_to_run.append(skipped(WARM_ARCHIVE_LIBRARY,'未取得本轮完整阅读的测试备份源'))
            if peer_runnable:
                failed_to_run.append(skipped(PEER_IMPORT,'未取得本轮完整阅读的测试备份源'))

    if not args.desktop:
        failed_to_run.append(skipped(DESKTOP,'未指定 --desktop'))
    elif not build_ok:
        failed_to_run.append(skipped(DESKTOP,'生产构建失败，没有运行旧产物'))
    elif not sys.platform.startswith('linux'):
        failed_to_run.append(skipped(DESKTOP,'源码桌面回归需要 Linux'))
    else:
        results.append(execute(out,DESKTOP,[py,'-m','tools.qa.desktop_exit_lifecycle',str(out/DESKTOP.key),
                                           *DESKTOP.options],desktop_evidence,env=qa_env))
    if args.archival_regressions:
        for case in ARCHIVE_DESKTOP_CASES + SOURCE_ARCHIVE_CASES:
            if not args.desktop:
                failed_to_run.append(skipped(case, '未指定 --desktop'))
            elif not build_ok:
                failed_to_run.append(skipped(case, '生产构建失败，没有运行旧产物'))
            elif not sys.platform.startswith('linux'):
                failed_to_run.append(skipped(case, '源码桌面档案回归需要 Linux'))
            elif case in SOURCE_ARCHIVE_CASES:
                command = [py,'-m','tools.qa.desktop_exit_lifecycle',str(out/case.key/'run'),*case.options]
                results.append(execute(out,case,command,
                                       lambda path, log: source_archive_evidence(path,log,case),env=qa_env))
            else:
                results.append(run_archive(case))
    results.extend(failed_to_run)
    counts = report(out,args.profile,args.engines,results,archives=args.archival_regressions)
    print(json.dumps({'evidence': str(out/'result.json'), **counts}, ensure_ascii=False))
    required_peer_keys = {case.key for case in (*PEER_TOOLS, ARCHIVE_PEER_RECHECK, MODEL_CONFIG_PEER, MODEL_CONNECTION_STAMP,
                                               MODEL_CONFLICT_FOCUS, DOCUMENTARY_MODEL_READINESS)}
    unverified_peer = args.multiprocess and any(row['status']=='not_run' and row['id'] in required_peer_keys for row in results)
    required_archives = {case.key for case in archive_plan}
    if args.desktop and args.archival_regressions:
        required_archives.update(case.key for case in ARCHIVE_DESKTOP_CASES + SOURCE_ARCHIVE_CASES)
    unverified_archive = any(row['status'] == 'not_run' and row['id'] in required_archives for row in results)
    return 1 if counts['failed'] or unverified_peer or unverified_archive else 0


if __name__ == '__main__':
    raise SystemExit(main())
