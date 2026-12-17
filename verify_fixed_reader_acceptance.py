"""Check that the fixed-reader acceptance report cannot turn missing evidence green."""
from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from tools.qa.fixed_reader_acceptance import (
    ARCHIVE_ADVANCE_READBACK, ARCHIVE_ANNOTATION_CONFLICT, ARCHIVE_ANNOTATION_STATUS, ARCHIVE_ANNOTATION_STORAGE, ARCHIVE_COLD_OUTCOME,
    ARCHIVE_DESKTOP, ARCHIVE_DESKTOP_CITATIONS,
    ARCHIVE_DELETE_STORAGE, ARCHIVE_IMPORT_ENCODING, ARCHIVE_IMPORT_STORAGE, ARCHIVE_LAUNCH_STORAGE,
    ARCHIVE_PARENT_REVIEWS, ARCHIVE_PREVIEW, ARCHIVE_PREVIEW_IDENTITY, ARCHIVE_PREVIEW_POSITION, ARCHIVE_RECONNECT,
    ARCHIVE_PROGRESS_REGISTRATION, ARCHIVE_RESTORE_IDENTITY, ARCHIVE_RETURN_IDENTITY, ARCHIVE_REVIEW_SOURCES, ARCHIVE_STARTUP_WARNINGS, ARCHIVE_TERMINAL,
    Case, PEER_ADVANCE, PEER_IMPORT,
    SOURCE_CHECKPOINT_RESUME, SOURCE_CORRUPT_RESUME, SOURCE_LAUNCHER_SHORTCUTS,
    archive_evidence, archive_launch_restore_race_evidence, archive_open_focus_evidence, archive_peer_recheck_evidence, archive_upgrade_assets_evidence, browser_evidence, documentary_advance_cancel_evidence, documentary_advance_wait_evidence, documentary_body_evidence, documentary_cancel_receipt_evidence, documentary_model_readiness_evidence, execute, guide_evidence,
    launch_map_notices_evidence, model_config_peer_evidence, model_conflict_focus_evidence, model_connection_stamp_evidence,
    model_receipt_binding_evidence, model_save_receipt_evidence, peer_evidence, report, skipped, source_archive_evidence,
    import_file_order_evidence, import_modal_open_evidence, import_receipt_cleanup_evidence, import_receipt_order_evidence, legacy_import_pair_evidence, saved_library_evidence, saved_list_focus_evidence, saved_search_status_evidence, warm_archive_library_evidence,
    saved_tab_startup_evidence, documentary_sync_evidence, archive_progress_reload_evidence,
)


class FixedReaderAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)

    def test_documentary_sync_requires_durable_order_and_distinct_failures(self):
        source = self.out/'run'/'result.json'
        source.parent.mkdir()
        order = ['file','directory','file','file','directory','file','directory','file','directory']
        digests = [None,'first','first','first','audit','audit','second','second','answer']
        events = [dict(phase=phase,failed=i in (2,6),candidatePresent=phase=='file',visibleDigest=digests[i])
                  for i,phase in enumerate(order)]
        row = dict(engine='chromium',baseline=False,initialDirectorySynced=True,fileFailureStatus=507,
                   fileFailureRetainedReading=True,directoryFailurePublishedEntry=2,directoryFailureVisible=True,
                   annotationClearedWarning=True,annotationSaved=True,memoryWaitedForConfirmedArchive=True,coldCheckpointUnchanged=True,
                   calls=3,pageErrors=[],events=events,finalDigest='answer')

        def verify(value=row, engines=('chromium',)):
            source.write_text(json.dumps(dict(baseline=False,runs=[value])))
            return documentary_sync_evidence(self.out/'result.json',engines)

        self.assertEqual(verify()['pre_publish_status'],507)
        with self.assertRaisesRegex(RuntimeError,'every requested browser'):
            verify(engines=('chromium','webkit'))
        for field,value in (('fileFailureStatus',502),('directoryFailureVisible',False),('calls',4),('memoryWaitedForConfirmedArchive',False),
                            ('coldCheckpointUnchanged',False),('events',events[:-1])):
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                verify({**row,field:value})
        with self.assertRaisesRegex(RuntimeError,'visibility proof'):
            verify({**row,'events':events[:6]+[{**events[6],'visibleDigest':'audit'}]+events[7:]})

    def test_asset_upgrade_requires_actual_cutoff_and_both_read_only_entrances(self):
        source = self.out/'run'/'result.json'
        source.parent.mkdir()
        row = dict(engine='chromium',baseline=False,deniedAssets=[],assetCutoffStatus=404,configLoads=1,
                   comparisonLoads=2,comparedEdition='1.4.0',importDialogUsable=True,settingsUsable=True,
                   draftSurvived=True,entryAfterActions=2,apiWrites=[],uncaughtPageErrors=[],checkpointUnchanged=True)

        def verify(value=row, engines=('chromium',)):
            source.write_text(json.dumps(dict(baseline=False,runs=[value])))
            return archive_upgrade_assets_evidence(self.out/'result.json',engines)

        self.assertTrue(verify()['asset_cutoff_confirmed'])
        with self.assertRaisesRegex(RuntimeError,'every requested browser'):
            verify(engines=('chromium','firefox'))
        for field,value in (('assetCutoffStatus',200),('deniedAssets',['old.js']),('configLoads',2),('comparisonLoads',1),
                            ('draftSurvived',False),('apiWrites',[['POST','/next']]),('checkpointUnchanged',False)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                verify({**row,field:value})

    def test_archive_peer_recheck_requires_both_refusals_and_read_only_verification(self):
        source = self.out/'run'/'result.json'
        source.parent.mkdir()
        output = self.out/'result.json'
        shared = dict(engine='firefox',guardedRecovery=True,positionWhileUnresolved=1,positionAfterCheck=2,
                      positionAfterExplicitAdvance=3,blockedUntilVerified=True,checkpointUnchangedDuringReadback=True,
                      refusalAndSyncNoticesVisible=True,keyboardFocusRestored=True,
                      keptOwnAndPeerActionsSeparate=True,writesDuringReadback=0,pageErrors=[],realSeparateBackends=True)
        cursor = dict(shared,kind='cursor',guardRejectedWhilePeerWriting=False,earlierSnapshotUnavailable=True,
                      incompleteSnapshotRejected=True)
        writer = dict(shared,kind='writer',guardRejectedWhilePeerWriting=True,earlierSnapshotUnavailable=False,
                      incompleteSnapshotRejected=False)

        def verify(rows=(cursor,writer), engines=('firefox',), baseline=False, candidate_partial=False):
            source.write_text(json.dumps(dict(baseline=baseline,candidatePartial=candidate_partial,runs=rows)))
            return archive_peer_recheck_evidence(output,engines)

        self.assertEqual(verify()['writes_during_readback'],0)
        for rows,engines in (((cursor,),('firefox',)), ((cursor,writer),('firefox','webkit'))):
            with self.assertRaisesRegex(RuntimeError,'both conflicts'):
                verify(rows,engines)
        with self.assertRaisesRegex(RuntimeError,'baseline'):
            verify(baseline=True)
        with self.assertRaisesRegex(RuntimeError,'candidatePartial'):
            verify(candidate_partial=True)
        for row,field,value in ((cursor,'blockedUntilVerified',False), (cursor,'positionAfterCheck',3),
                                (cursor,'incompleteSnapshotRejected',False),
                                (cursor,'keyboardFocusRestored',False), (writer,'refusalAndSyncNoticesVisible',False),
                                (writer,'guardRejectedWhilePeerWriting',False), (writer,'writesDuringReadback',1),
                                (writer,'keptOwnAndPeerActionsSeparate',False), (writer,'realSeparateBackends',False)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                verify(({**cursor,field:value},writer) if row is cursor else (cursor,{**writer,field:value}))

    def test_model_receipt_binding_requires_actual_current_readback_and_no_duplicate_saves(self):
        source = self.out/'run'/'result.json'
        source.parent.mkdir()
        output = self.out/'result.json'
        item = dict(engine='firefox',committed503Rechecked=True,typedRejectionStillRetryable=True,
                    lateStaleSuccessSuppressed=True,missingRevisionRejected=True,wrongModelRejected=True,
                    lostConfigReadSuppressedSuccess=True,retestSucceeded=True,disconnectClearedSuccess=True,
                    configuredVaultUnchanged=True,browserPuts=2,pageErrors=[],activeModel='fixture-after',
                    savedTimeout=67,noArchivesWritten=True)

        def verify(row=item, engines=('firefox',)):
            source.write_text(json.dumps(dict(baseline=False,runs=[row])))
            return model_receipt_binding_evidence(output,engines)

        self.assertTrue(verify()['late_success_rejected'])
        with self.assertRaisesRegex(RuntimeError,'all requested browsers'):
            verify(engines=('firefox','webkit'))
        for field, value in (('committed503Rechecked',False),('lateStaleSuccessSuppressed',False),
                             ('lostConfigReadSuppressedSuccess',False),('browserPuts',3),('noArchivesWritten',False)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                verify({**item,field:value})

    def write_receipt(self, changed=True, restored_pid=22, entry=3):
        file = self.out/'browser.json'
        first = {'engine': 'chromium', 'version': 'fixture', 'entry': 3, 'pid': 11, 'pageErrors': []}
        cold = {**first, 'pid': restored_pid, 'entry': entry, 'writes': 0}
        file.write_text(json.dumps({'opened': [first], 'afterBackendRestart': [cold], 'checkpointsUnchanged': changed}))
        return file

    def test_cold_foreign_identity_requires_delivery_and_no_repeat_delete(self):
        path = self.write_receipt(entry=1)
        receipt = json.loads(path.read_text())
        first = dict(receipt['opened'][0],entry=1,coldForeignResponseDelivered=True,coldSelectionRetained=True,
                     legacyForeignPreviewRetained=True,foreignDeleteRejected=True,foreignStatusRejected=True,
                     authenticStatusRecovered=True,deleteRequests=1,checkpointUnchanged=True)
        case = Case('missing-identity','fixture')
        receipt['opened'] = [first]
        path.write_text(json.dumps(receipt))
        self.assertEqual(browser_evidence(path,['chromium'],case)[0]['restored_entry'],1)
        for key,value in (('coldForeignResponseDelivered',False),('coldSelectionRetained',False),('deleteRequests',2)):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError,key):
                receipt['opened'] = [{**first,key:value}]
                path.write_text(json.dumps(receipt))
                browser_evidence(path,['chromium'],case)

    def test_startup_failure_requires_actual_missing_assets_and_recovery(self):
        path = self.write_receipt()
        receipt = json.loads(path.read_text())
        first = dict(receipt['opened'][0],openedWithoutAdditionalAssets=True,previewedEntry=5,
                     startupFallbackRendered=True,keyboardReloadRestoredLauncher=True,importOnLaunch=True,
                     importInWorkspace=True,blockedFrontendAssets=[],sameCheckpoint=True,noExtraWrites=True,
                     deniedStartup=['/assets/index-a.js','/assets/index-b.css'],captureRetries=['startup-assets-unavailable'])
        case = Case('startup-assets','fixture')
        receipt['opened'] = [first]
        path.write_text(json.dumps(receipt))
        self.assertEqual(browser_evidence(path,['chromium'],case)[0]['restored_entry'],3)
        for key,value,error in (('startupFallbackRendered',False,'startupFallbackRendered'),
                                ('deniedStartup',['/assets/index-a.js'],'startup fault'),
                                ('captureRetries',['startup-assets-unavailable']*3,'captureRetries')):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError,error):
                receipt['opened'] = [{**first,key:value}]
                path.write_text(json.dumps(receipt))
                browser_evidence(path,['chromium'],case)

    def test_launch_storage_requires_same_archive_and_clears_only_its_marker(self):
        (self.out/'run').mkdir()
        receipt = self.out/'run'/'result.json'
        report_path = self.out/'result.json'
        evidence = dict(onlyOneLaunch=True, readOnlyAfterReload=True, checkpointUnchanged=True,
                        fallbackCleared=True, unrelatedNavigationPreserved=True, opaquePointer=True,
                        startupLinkPreservedReceipt=True)
        row = dict(engine='chromium',checkpointsUnchanged=True,
                   fixed={**evidence,'providerFixture':False,'noUnsafeLinkWithoutHelper':True},
                   documentary={**evidence,'providerFixture':True},
                   neitherStore=dict(noUnrecoverableLaunch=True, existingArchiveRestored=True))
        receipt.write_text(json.dumps([row]))
        self.assertTrue(archive_evidence(report_path,['chromium'],ARCHIVE_LAUNCH_STORAGE)['readonly_after_refresh'])
        for group,key in (('fixed','onlyOneLaunch'),('fixed','unrelatedNavigationPreserved'),
                          ('fixed','noUnsafeLinkWithoutHelper'),('documentary','startupLinkPreservedReceipt'),
                          ('documentary','fallbackCleared'),('documentary','opaquePointer'),
                          ('neitherStore','noUnrecoverableLaunch')):
            with self.subTest(group=group,key=key), self.assertRaisesRegex(RuntimeError,key):
                receipt.write_text(json.dumps([{**row,group:{**row[group],key:False}}]))
                archive_evidence(report_path,['chromium'],ARCHIVE_LAUNCH_STORAGE)

    def test_import_storage_requires_read_only_recovery_and_independent_markers(self):
        (self.out/'run').mkdir()
        receipt = self.out/'run'/'result.json'
        report_path = self.out/'result.json'
        evidence = dict(onlyOneUpload=True, readOnlyAfterReload=True, checkpointUnchanged=True,
                        clearedOwnRecoveryPointer=True, existingLocationPreserved=True, opaquePointer=True,
                        startupLinkPreservedReceipt=True)
        row = dict(engine='chromium',checkpointsUnchanged=True,fixed=evidence,documentary=evidence,
                   neitherStore=dict(noUploadWithoutRecovery=True,fileSelectionPreserved=True,existingArchivePreserved=True))
        receipt.write_text(json.dumps([row]))
        result = archive_evidence(report_path,['chromium'],ARCHIVE_IMPORT_STORAGE)
        self.assertTrue(result['independent_launch_pointer_retained'])
        self.assertTrue(result['startup_link_kept_receipt'])
        for group,key in (('fixed','onlyOneUpload'),('fixed','existingLocationPreserved'),
                          ('fixed','startupLinkPreservedReceipt'),
                          ('documentary','clearedOwnRecoveryPointer'),('documentary','opaquePointer'),
                          ('neitherStore','fileSelectionPreserved'),('neitherStore','noUploadWithoutRecovery')):
            with self.subTest(group=group,key=key), self.assertRaisesRegex(RuntimeError,key):
                receipt.write_text(json.dumps([{**row,group:{**row[group],key:False}}]))
                archive_evidence(report_path,['chromium'],ARCHIVE_IMPORT_STORAGE)

    def test_delete_storage_requires_replacement_protection_and_both_receipts(self):
        (self.out/'run').mkdir()
        receipt = self.out/'run'/'result.json'
        report_path = self.out/'result.json'
        deleted = dict(bothPendingAfterRefresh=True,readonlyChecks=2,explicitDeletes=2,replacementPreserved=True,
                       otherReceiptRetainedAfterCheck=True,clearedOwnRecoveryPointer=True,
                       independentArchiveUnchanged=True,opaquePointer=True,startupLinkPreservedReceipt=True)
        row = dict(engine='chromium',checkpointsUnchanged=True,deleted=deleted,
                   neitherStore=dict(noDeleteWithoutRecovery=True,existingArchivePreserved=True))
        receipt.write_text(json.dumps([row]))
        self.assertTrue(archive_evidence(report_path,['chromium'],ARCHIVE_DELETE_STORAGE)['replacement_preserved'])
        for group,key,bad in (('deleted','explicitDeletes',3),('deleted','replacementPreserved',False),
                              ('deleted','startupLinkPreservedReceipt',False),
                              ('deleted','otherReceiptRetainedAfterCheck',False),
                              ('neitherStore','noDeleteWithoutRecovery',False)):
            with self.subTest(group=group,key=key), self.assertRaisesRegex(RuntimeError,key):
                receipt.write_text(json.dumps([{**row,group:{**row[group],key:bad}}]))
                archive_evidence(report_path,['chromium'],ARCHIVE_DELETE_STORAGE)

    def test_annotation_storage_requires_private_read_only_recovery_and_independent_receipts(self):
        (self.out/'run').mkdir()
        receipt = self.out/'run'/'result.json'
        report_path = self.out/'result.json'
        row = dict(engine='chromium',checkpointsUnchanged=True,onePostEach=True,bothRecoveredReadOnly=True,
                   otherReceiptSurvivedRefresh=True,noPlaintextPersisted=True,independentFragmentPreserved=True,
                   checkpointUnchanged=True,noGenerationWithoutRecovery=True,draftPreserved=True,pageErrors=0)
        receipt.write_text(json.dumps([row]))
        result = archive_evidence(report_path,['chromium'],ARCHIVE_ANNOTATION_STORAGE)
        self.assertEqual(result['repeated_generation_requests'],0)
        for key in ('onePostEach','bothRecoveredReadOnly','otherReceiptSurvivedRefresh','noPlaintextPersisted',
                    'noGenerationWithoutRecovery','draftPreserved'):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError,key):
                receipt.write_text(json.dumps([{**row,key:False}]))
                archive_evidence(report_path,['chromium'],ARCHIVE_ANNOTATION_STORAGE)

    def test_required_browser_and_cold_restart_proof(self):
        case = Case('browser-reader','reader')
        valid = self.write_receipt()
        self.assertEqual(browser_evidence(valid, ['chromium'], case)[0]['restored_entry'], 3)
        with self.assertRaises(RuntimeError):
            browser_evidence(valid, ['chromium','webkit'], case)
        for invalid in ({'changed': False}, {'restored_pid': 11}, {'entry': 2}):
            with self.subTest(invalid=invalid), self.assertRaises(RuntimeError):
                browser_evidence(self.write_receipt(**invalid), ['chromium'], case)

    def test_guide_requires_backup_search_address_rejection_and_read_only_cold_restore(self):
        folder = self.out/'run'
        folder.mkdir()
        original = folder/'result.json'
        report_path = self.out/'result.json'
        manual = dict(U01=True, U02=True, U03=True, U05=True, U08=True, fullWidthYearMatches=True, localModelConfigSaved=True,
                      invalidPortRejected=True, configurationUnchangedOnRejection=True, correctedDraftSaved=True,
                      connectionFailureInjected=True, providerRequests=0, pageErrors=[],
                      exportedSavedEntryFromPreview=True, duplicateImportBlocked=True, previewCancelKeptTargetEmpty=True)
        cold = dict(U07=True, restoredEntry=2, foundArchiveByUppercaseId=True, writes=0, pageErrors=[])
        target = dict(cold)
        cleanup = dict(U06=True, U13=True, searchClearedAndFocused=True, cancelPreservedTarget=True,
                       confirmedTargetDeleteOnly=True, sourceReopenedEntry=2, writes=1, pageErrors=[])
        row = dict(engine='chromium', sameCheckpointAfterRestart=True, correctedModelConfigAfterRestart=True,
                   bothCheckpointsUnchangedOnColdRead=True, sourceUnchangedAfterTargetDelete=True,
                   manual=manual, cold=cold, coldTarget=target, cleanup=cleanup)
        original.write_text(json.dumps([row]))
        self.assertTrue(guide_evidence(report_path, ['chromium'])['invalid_port_rejected'])
        with self.assertRaisesRegex(RuntimeError, 'every requested browser'):
            guide_evidence(report_path, ['chromium','webkit'])
        for group, key, bad in ((manual,'invalidPortRejected',False), (manual,'providerRequests',1), (manual,'fullWidthYearMatches',False),
                                (manual,'exportedSavedEntryFromPreview',False), (manual,'duplicateImportBlocked',False),
                                (manual,'previewCancelKeptTargetEmpty',False), (cold,'foundArchiveByUppercaseId',False),
                                (cold,'writes',1), (target,'writes',1), (target,'restoredEntry',1),
                                (cleanup,'confirmedTargetDeleteOnly',False), (cleanup,'writes',2),
                                (row,'sourceUnchangedAfterTargetDelete',False),
                                (row,'correctedModelConfigAfterRestart',False)):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError,key):
                before = group[key]
                group[key] = bad
                try:
                    original.write_text(json.dumps([row]))
                    guide_evidence(report_path,['chromium'])
                finally:
                    group[key] = before

    def test_peer_model_config_requires_fresh_save_and_retained_key(self):
        folder = self.out/'run'
        folder.mkdir()
        original = folder/'result.json'
        report_path = self.out/'result.json'
        browser = dict(statuses=[200,409,200], draftPreserved=True, peerModelAdopted=True,
                       noKeyDisplayed=True, providerRequests=0)
        receipt = dict(staleSaveStatus=409, cipherUnchangedOnConflict=True, staleTestStatus=409, refreshedPeer=True,
                       savedAfterRebase=True, bothBackendsAgree=True, concurrentSaveStatuses=[200,409],
                       heldWriterLockProtected=True, coldReopened=True, latestPlaceholderRetained=True,
                       bothBackendsFrozen=False, browser=browser)
        original.write_text(json.dumps(receipt))
        self.assertEqual(model_config_peer_evidence(report_path)['writes_in_race'],1)
        for group, key, bad in ((receipt,'concurrentSaveStatuses',[200,200]), (receipt,'staleTestStatus',502),
                                (receipt,'latestPlaceholderRetained',False), (receipt,'coldReopened',False),
                                (browser,'draftPreserved',False), (browser,'noKeyDisplayed',False)):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError,key):
                before = group[key]
                group[key] = bad
                try:
                    original.write_text(json.dumps(receipt))
                    model_config_peer_evidence(report_path)
                finally:
                    group[key] = before

    def test_model_connection_result_requires_cancelling_stale_success_and_failure(self):
        folder = self.out/'run'
        folder.mkdir()
        original = folder/'result.json'
        receipt = self.out/'result.json'
        api = dict(staleSuccessStatus=409, staleFailureStatus=409, normalFailureStatus=502,
                   peerSaveWhileWaiting=True, sameBackendSaveBlocked=True, testedNewModel=True, vaultUnchangedByTests=True)
        row = dict(engine='chromium', baseline=False, staleResponseStatus=409, readLatestAndRetest=True,
                   sourcesReconciled=True, connectionTests=2, extraWrites=0, vaultUnchangedByTests=True, pageErrors=[])
        original.write_text(json.dumps(dict(baseline=False, api=api, runs=[row])))
        self.assertTrue(model_connection_stamp_evidence(receipt,['chromium'])['fresh_result_passed'])
        for part, field, value in (('api','staleSuccessStatus',200), ('api','staleFailureStatus',502),
                                   ('api','peerSaveWhileWaiting',False), ('runs','readLatestAndRetest',False)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                record = dict(baseline=False, api=api, runs=[row])
                record[part] = {**api,field:value} if part=='api' else [{**row,field:value}]
                original.write_text(json.dumps(record))
                model_connection_stamp_evidence(receipt,['chromium'])

    def test_model_conflict_requires_visible_feedback_and_non_stolen_focus(self):
        folder = self.out/'run'
        folder.mkdir()
        original = folder/'result.json'
        receipt = self.out/'result.json'
        row = dict(engine='chromium', baseline=False, width=320, height=420, conflictActionFocused=True,
                   conflictExplanationVisible=True, reloadAndRetestByKeyboard=True,
                   userMovedFocusPreserved=True, connectionTests=3, extraWrites=0, pageErrors=[])
        original.write_text(json.dumps(dict(baseline=False, runs=[row])))
        self.assertTrue(model_conflict_focus_evidence(receipt,['chromium'])['keyboard_recovery'])
        for field, value in (('height',844), ('conflictExplanationVisible',False),
                             ('userMovedFocusPreserved',False), ('reloadAndRetestByKeyboard',False)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                original.write_text(json.dumps(dict(baseline=False, runs=[{**row,field:value}])))
                model_conflict_focus_evidence(receipt,['chromium'])

    def test_model_save_receipt_requires_read_only_recovery_and_cold_restore(self):
        (self.out/'run').mkdir()
        source = self.out/'run'/'result.json'
        report_path = self.out/'result.json'
        row = dict(engine='chromium', timeout=74, coldTimeout=74, checkpointUnchanged=True,
                   backendCommitted=True, recheckOffered=True, recheckReadOnly=True, rejectedReadRetainsDraft=True,
                   uncommittedDraftRetained=True, malformedReplyRechecked=True, keyNotClaimed=True,
                   saveTimeoutRechecked=True, reopenPreservedPendingReview=True,
                   independentWriteStatuses=[200,200,200], browserWrites=5, providerRequests=0, pageErrors=[])
        source.write_text(json.dumps([row]))
        self.assertTrue(model_save_receipt_evidence(report_path,['chromium'])['read_only_recheck'])
        with self.assertRaisesRegex(RuntimeError,'every requested browser'):
            model_save_receipt_evidence(report_path,['chromium','firefox'])
        for key, bad in (('browserWrites',6),('recheckReadOnly',False),('coldTimeout',71),
                         ('keyNotClaimed',False),('saveTimeoutRechecked',False),('providerRequests',1)):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError,key):
                source.write_text(json.dumps([{**row,key:bad}]))
                model_save_receipt_evidence(report_path,['chromium'])

    def test_documentary_advance_wait_requires_one_post_and_reload_recovery(self):
        directory = self.out/'run'
        directory.mkdir()
        source, target = directory/'result.json', self.out/'result.json'
        row = dict(engine='chromium',activeWriteRecognized=True,stopFocusAndCheckFocus=True,otherArchiveOpened=True,
                   coldIdleStatusUnavailableUnblocked=True,coldStatusReadTimedOut=True,coldActiveStatusUnavailableStayedGuarded=True,
                   coldManualGuardedReadRecovered=True,
                   pendingRecognizedAfterReload=True,independentStatusLossRecovered=True,
                   reopenedStillGuarded=True,explicitReadOnlyRecovery=True,
                   restoredEntry=2,unchangedOnReload=True,otherArchiveUnchanged=True,advancePosts=1,pageErrors=[])
        source.write_text(json.dumps([row]))
        self.assertTrue(documentary_advance_wait_evidence(target,['chromium'])['reload_pending_receipt'])
        for field,value in (('advancePosts',2),('pendingRecognizedAfterReload',False),('otherArchiveUnchanged',False),
                            ('coldIdleStatusUnavailableUnblocked',False),('coldActiveStatusUnavailableStayedGuarded',False),
                            ('coldManualGuardedReadRecovered',False),('coldStatusReadTimedOut',False),
                            ('independentStatusLossRecovered',False),
                            ('stopFocusAndCheckFocus',False),('reopenedStillGuarded',False)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                source.write_text(json.dumps([{**row,field:value}]))
                documentary_advance_wait_evidence(target,['chromium'])

    def test_documentary_advance_cancel_requires_local_ownership_and_no_content_change(self):
        directory = self.out/'run'
        directory.mkdir()
        source,target = directory/'result.json',self.out/'result.json'
        row = dict(engine='chromium', peerCancelPrevented=True, matchedOnlyOneCancel=True,
                   ownCancelWithStatusUnavailable=True, focusReturnedToAdvance=True,
                   readingStateUnchangedAfterCancel=True, cancelAuditPreserved=True, nativeAbortReportedAsCancellation=True,
                   manualRetryReached=2, pageErrors=[])
        source.write_text(json.dumps([row]))
        self.assertEqual(documentary_advance_cancel_evidence(target,['chromium'])['cancel_requests_per_engine'],1)
        for field,value in (('peerCancelPrevented',False),('matchedOnlyOneCancel',False),('focusReturnedToAdvance',False),
                            ('ownCancelWithStatusUnavailable',False),('readingStateUnchangedAfterCancel',False),
                            ('cancelAuditPreserved',False),('nativeAbortReportedAsCancellation',False),('manualRetryReached',3)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                source.write_text(json.dumps([{**row,field:value}]))
                documentary_advance_cancel_evidence(target,['chromium'])

    def test_cancel_response_loss_requires_distinct_delivery_and_clean_terminal_views(self):
        directory = self.out/'run'
        directory.mkdir()
        source,target = directory/'result.json',self.out/'result.json'
        common = dict(staleAlert=False,pageErrors=[],finalAlert=[],writes=2,
                      provisionalText='暂未收到取消回执，仍在等待本次讲解结果。')
        delivered = dict(common,delivered=True,acceptedOnServer=True,status=409,finalEntry=1,state='cancelled')
        missing = dict(common,delivered=False,acceptedOnServer=False,status=200,finalEntry=2,state='success')
        def evidence(a,b):
            source.write_text(json.dumps([dict(engine='chromium',outcomes=[a,b])]))
            return documentary_cancel_receipt_evidence(target,['chromium'])

        self.assertEqual(evidence(delivered,missing)['saved_entries'],[1,2])
        for changed in ({'acceptedOnServer':True}, {'finalEntry':1}, {'staleAlert':True},
                        {'finalAlert':['Failed to fetch']}, {'provisionalText':'已取消'}, {'writes':3}):
            with self.subTest(changed=changed), self.assertRaisesRegex(RuntimeError,next(iter(changed))):
                evidence(delivered,{**missing,**changed})

    def test_documentary_body_requires_four_clean_retries_and_cold_recovery(self):
        directory = self.out/'run'
        directory.mkdir()
        source, target = directory/'result.json', self.out/'result.json'
        row = dict(engine='chromium', statuses=[409,200,502,200,502,200,409,200],
                   failuresShown=True, questionDraftPreserved=True,
                   existingContentPreserved=True, exactlyOneExplicitRetryEach=True, entry=2, pageErrors=[],
                   coldRecoveryUnchanged=True, fixtureCalls=8)
        source.write_text(json.dumps([row]))
        self.assertEqual(documentary_body_evidence(target,['chromium'])['empty_results_rejected_per_engine'],4)
        for field, value in (('fixtureCalls',9), ('statuses',[502,200]*3), ('coldRecoveryUnchanged',False),
                             ('existingContentPreserved',False), ('questionDraftPreserved',False)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                source.write_text(json.dumps([{**row, field:value}]))
                documentary_body_evidence(target,['chromium'])

    def test_documentary_readiness_requires_key_only_restore_and_no_model_dispatch(self):
        folder = self.out/'run'
        folder.mkdir()
        original = folder/'result.json'
        report_path = self.out/'result.json'
        row = dict(engine='chromium', repairStatusSequence=[True,False,True,False], actualArchiveEntry=1,
                   noSettingsReadAfterRepair=True, onlyFixedOpenSubmitted=True, modelStarted=False,
                   ciphertextUnchanged=True, pageErrors=[], bothBackendsFrozen=False)
        original.write_text(json.dumps([row]))
        proof = documentary_model_readiness_evidence(report_path, ['chromium'])
        self.assertTrue(proof['key_only_restore_verified'])
        with self.assertRaisesRegex(RuntimeError,'every requested browser'):
            documentary_model_readiness_evidence(report_path,['chromium','webkit'])
        for key, value in (('repairStatusSequence',[True,False]), ('noSettingsReadAfterRepair',False),
                           ('onlyFixedOpenSubmitted',False), ('modelStarted',True), ('ciphertextUnchanged',False)):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError,key):
                original.write_text(json.dumps([{**row,key:value}]))
                documentary_model_readiness_evidence(report_path,['chromium'])

    def test_archive_focus_requires_both_widths_without_stealing_modal_focus(self):
        folder = self.out/'run'
        folder.mkdir()
        original = folder/'result.json'
        report_path = self.out/'result.json'
        first = dict(summary=True, label='史料工作台 · 史料事件 1')
        reopened = dict(summary=True, label='史料工作台 · 史料事件 2')
        launcher = dict(initialMapStops=0, mapFocusRecoveredOnResize=False, overviewRestoredAfterCollapse=True,
                        configureHeadingFocused=True, selectedButtonRefocused=True, beforeLaunchWrites=0,
                        defaultVersion='2.3.26', selectedVersion='2.3.25', submittedVersion='2.3.25', savedVersion='2.3.25')
        row = dict(engine='chromium', width=390, baseline=False, first=first, reopened=reopened, returned=reopened,
                   tabReachedAdvance=True, reopenedAtSavedEntry=2, modalFocusPreserved=True, pageErrors=[],
                   launcherKeyboard=launcher,
                   writes=['/api/sessions/fixed-launch', '/api/sessions/0a123b567cde/next'])
        wide = dict(row,width=1440,launcherKeyboard=dict(launcher,initialMapStops=1,
                    mapFocusRecoveredOnResize=True,overviewRestoredAfterCollapse=False))
        original.write_text(json.dumps([row,wide]))
        checked = archive_open_focus_evidence(report_path,['chromium'])
        self.assertTrue(checked['tab_reaches_advance'])
        self.assertTrue(checked['launcher_keyboard_verified'])
        original.write_text(json.dumps([row]))
        with self.assertRaisesRegex(RuntimeError,'both widths'):
            archive_open_focus_evidence(report_path,['chromium'])
        for field, wrong, pattern in (('modalFocusPreserved',False,'modalFocusPreserved'),
                                      ('first',dict(first,label='史料工作台 · 史料事件 10'),'focus label'),
                                      ('writes',row['writes']*2,'unexpected archive writes')):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,pattern):
                original.write_text(json.dumps([row,{**wide,field:wrong}]))
                archive_open_focus_evidence(report_path,['chromium'])
        for key, wrong, pattern in (('initialMapStops',1,'initialMapStops'),
                                    ('beforeLaunchWrites',1,'beforeLaunchWrites'),
                                    ('submittedVersion','2.3.26','chosen archive edition'),
                                    ('savedVersion','2.3.26','chosen archive edition')):
            with self.subTest(launcher_field=key), self.assertRaisesRegex(RuntimeError,pattern):
                original.write_text(json.dumps([dict(row,launcherKeyboard={**launcher,key:wrong}),wide]))
                archive_open_focus_evidence(report_path,['chromium'])

    def test_home_map_acceptance_checks_geometry_at_each_width_and_recovery(self):
        folder = self.out/'run'
        folder.mkdir()
        original = folder/'result.json'
        receipt = self.out/'result.json'
        def stage(wide):
            return dict(caption=dict(x=10,y=40,w=20 if wide else 0,h=10 if wide else 0),
                        notice=dict(x=0,y=55,w=30,h=10), action=dict(x=20,y=58,w=8,h=6),
                        attr=dict(x=2,y=70,w=28,h=8), overlap=False, attributionOverlap=False, panelOverlap=False, buttonHit=True)
        def row(width):
            wide = width != 390
            side = width == 1440
            return dict(engine='chromium',width=width,wideInitial=stage(True) if side else None,
                        afterCollapse=stage(wide),offline=stage(wide),restoredFocus=True,
                        hiddenByManager=not side,mapNoticeFocusRecoveredOnResize=side,
                        legendVisibleAfterRecovery=wide,narrowMapRevealed=not wide,sessionCount=0,extraWrites=0,pageErrors=[])
        rows = [row(width) for width in (390,1024,1440)]
        original.write_text(json.dumps(rows))
        self.assertTrue(launch_map_notices_evidence(receipt,['chromium'])['restored_map_focus'])
        with self.assertRaisesRegex(RuntimeError,'three widths'):
            launch_map_notices_evidence(receipt,['chromium','webkit'])
        for field, change, error in (('offline',dict(stage(True),buttonHit=False),'offline.buttonHit'),
                                     ('offline',dict(stage(True),caption=dict(x=10,y=49,w=20,h=10)),'separated stack'),
                                     ('wideInitial',dict(stage(True),panelOverlap=True),'wideInitial.panelOverlap'),
                                     ('mapNoticeFocusRecoveredOnResize',False,'mapNoticeFocusRecoveredOnResize'),
                                     ('restoredFocus',False,'restoredFocus'),('extraWrites',1,'extraWrites')):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,error):
                original.write_text(json.dumps([*rows[:2],{**rows[2],field:change}]))
                launch_map_notices_evidence(receipt,['chromium'])

    def test_saved_tab_requires_the_initial_trusted_click_and_an_unchanged_archive(self):
        folder = self.out/'run'
        folder.mkdir()
        original = folder/'result.json'
        receipt = self.out/'result.json'
        events = [dict(name=name,id='launch-tab-recent',trusted=True) for name in ('pointerdown','pointerup','click')]
        rows = [dict(engine='firefox',width=width,shiftX=0,shiftY=0,events=events,selected=True,restoredEntry=1,
                     extraWrites=0,pageErrors=[]) for width in (390,1200,1440)]
        original.write_text(json.dumps(dict(runs=rows,checkpointUnchanged=True)))
        self.assertTrue(saved_tab_startup_evidence(receipt,['firefox'])['trusted_initial_click'])
        for field, change, error in (('shiftX',5.55,'moved while the click was held'),
                                     ('shiftY',92.75,'moved while the click was held'),
                                     ('events',[*events[:2],dict(events[2],id=None)],'expected id'),
                                     ('events',[*events[:2],dict(events[2],trusted=False)],'expected trusted'),
                                     ('extraWrites',1,'extraWrites')):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,error):
                original.write_text(json.dumps(dict(runs=[*rows[:2],{**rows[2],field:change}],checkpointUnchanged=True)))
                saved_tab_startup_evidence(receipt,['firefox'])

    def test_import_receipt_cleanup_requires_a_fresh_confirmation_and_original_source(self):
        original = self.out/'run'/'result.json'
        original.parent.mkdir()
        path = self.out/'result.json'
        healthy = dict(engine='chromium',missingReadCompleted=True,previewRetainedFocus=True,reopenIgnoredSettledTicket=True,
                       postsBeforeConfirmation=0,postsAfterConfirmation=1,openedEntry=2,sourceUnchanged=True,
                       savedCopies=1,pageErrors=[])

        def verify(row=healthy, engines=('chromium',)):
            original.write_text(json.dumps(dict(baseline=False,runs=[row])))
            return import_receipt_cleanup_evidence(path,engines)

        self.assertEqual(verify()['actual_imports_per_engine'],1)
        with self.assertRaisesRegex(RuntimeError,'every requested browser'):
            verify(engines=('chromium','webkit'))
        for field, changed in (('previewRetainedFocus',False),('reopenIgnoredSettledTicket',False),
                               ('postsBeforeConfirmation',1),('postsAfterConfirmation',2),('savedCopies',2),
                               ('sourceUnchanged',False),('pageErrors',['failed'])):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                verify({**healthy,field:changed})

    def test_import_receipt_order_requires_latest_archive_and_no_stale_prompt_in_each_store(self):
        original = self.out/'run'/'result.json'
        original.parent.mkdir()
        path = self.out/'result.json'
        rows = [dict(engine='webkit',channel=channel,latestOpened=True,entry=2,oldReceiptNotReoffered=True,
                     uploadsBeforeReload=1,uploadsAfterReload=0,twoCheckpoints=True,oldCheckpointUnchanged=True,
                     sourceUnchanged=True,clockCorrectionChecked=channel!='fallback',
                     survivedDeniedCleanup=channel=='native-retained',pageErrors=[])
                for channel in ('native','fallback','tab','native-retained')]

        def verify(runs=rows):
            original.write_text(json.dumps(dict(baseline=False,runs=runs)))
            return import_receipt_order_evidence(path,['webkit'])

        self.assertEqual(verify()['uploads_after_reload'],0)
        with self.assertRaisesRegex(RuntimeError,'all four storage conditions'):
            verify(rows[:-1])
        for field,value in (('latestOpened',False),('oldReceiptNotReoffered',False),('uploadsAfterReload',1),
                            ('survivedDeniedCleanup',False),('oldCheckpointUnchanged',False)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                verify([*rows[:-1],{**rows[-1],field:value}])

    def test_archive_launch_restore_race_requires_draft_safety_and_all_read_only_paths(self):
        original = self.out/'run'/'result.json'
        original.parent.mkdir()
        report_path = self.out/'result.json'
        common = dict(engine='webkit',writes=0)
        rows = [
            dict(common,case='late-read',draftPreserved=True,focusPreserved=True,explicitReopenEntry=2),
            dict(common,case='passive-reopen',recoveredEntry=2),
            dict(common,case='503-reconnect',recoveredEntry=2),
            dict(common,case='slow-resume-storage',savedTabPreserved=True,noAutomaticReads=True,explicitReopenEntry=2),
        ]

        def verify(receipt=rows, unchanged=True):
            original.write_text(json.dumps(dict(runs=receipt,checkpointUnchanged=unchanged)))
            return archive_launch_restore_race_evidence(report_path,['webkit'])

        self.assertEqual(verify()['cases_per_engine'],4)
        with self.assertRaisesRegex(RuntimeError,'all four cases'):
            verify(rows[:-1])
        with self.assertRaisesRegex(RuntimeError,'checkpointUnchanged'):
            verify(unchanged=False)
        for index, field, value in ((0,'focusPreserved',False),(1,'recoveredEntry',1),(2,'writes',1),
                                    (3,'noAutomaticReads',False)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                verify([*rows[:index],{**rows[index],field:value},*rows[index+1:]])

    def test_progress_reload_requires_actual_cancellation_and_reported_failure(self):
        original = self.out/'run'/'result.json'
        original.parent.mkdir()
        report_path = self.out/'result.json'
        row = dict(engine='webkit',baseline=False,entry=1,startupProgressReads=1,oldReadCancelled=True,
                   serverDisconnectionsDuringReload=1,reloadedWithNoExtraWrites=True,real503Reported=True,
                   progressResumed=True,domErrors=[],webKitNavigationDiagnostics=1,coldCheckpointUnchanged=True)

        def verify(value, engines=('webkit',)):
            original.write_text(json.dumps([value]))
            return archive_progress_reload_evidence(report_path,engines)

        self.assertEqual(verify(row)['initial_progress_reads'],1)
        with self.assertRaisesRegex(RuntimeError,'every requested browser'):
            verify(row,('chromium','webkit'))
        for field,value in (('startupProgressReads',3),('serverDisconnectionsDuringReload',0),
                            ('real503Reported',False),('domErrors',['uncaught']),('reloadedWithNoExtraWrites',False),
                            ('coldCheckpointUnchanged',False),('webKitNavigationDiagnostics',2)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                verify({**row,field:value})
        with self.assertRaisesRegex(RuntimeError,'webKitNavigationDiagnostics'):
            verify({**row,'engine':'chromium'},('chromium',))

    def test_saved_library_requires_complete_listing_and_same_downloaded_archive(self):
        directory = self.out / 'run'
        directory.mkdir()
        original = directory / 'result.json'
        report_path = self.out / 'result.json'
        row = dict(engine='chromium', width=390, rows=44, titleAndVersionMatches=36, openedEntry=67,
                   partialAndFinalEmptyDistinguished=True, idSearch=True, localFilter=True, clearRestoredFocus=True,
                   filterSurvivedRefresh=True, cancelledDelete=True, linkedFigurePreviewPreservedEntry=True,
                   backupIdMatches=True, writes=0, pageErrors=[], batches=[dict(count=37,remaining=7),
                                                                          dict(count=44,remaining=0)])
        original.write_text(json.dumps(dict(runs=[row], checkpointUnchanged=True)))
        self.assertEqual(saved_library_evidence(report_path, ['chromium'])['opened_entry'],67)
        for field, value, message in (
                ('batches', [dict(count=44,remaining=0)], 'incremental evidence'),
                ('batches', [dict(count=37,remaining=8),dict(count=44,remaining=0)], 'incremental evidence'),
                ('partialAndFinalEmptyDistinguished', False, 'partialAndFinalEmptyDistinguished'),
                ('linkedFigurePreviewPreservedEntry', False, 'linkedFigurePreviewPreservedEntry'),
                ('backupIdMatches', False, 'backupIdMatches'), ('writes', 1, 'writes')):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,message):
                original.write_text(json.dumps(dict(runs=[{**row,field:value}], checkpointUnchanged=True)))
                saved_library_evidence(report_path, ['chromium'])

    def test_warm_archive_library_requires_batching_and_unchanged_cold_recovery(self):
        directory = self.out/'run'
        directory.mkdir()
        original = directory/'result.json'
        report_path = self.out/'result.json'
        row = dict(engine='chromium', batches=[dict(visible=x,pending=5-x) for x in (3,4,5)],
                   loadedAfterListing=2, onlyChosenArchiveLoaded=True, searchRetained=True,
                   openedEntry=67, coldReopenEntry=67, archiveIdentityMatched=True,
                   checkpointsUnchanged=True, writes=[], pageErrors=[])
        original.write_text(json.dumps([row]))
        self.assertEqual(warm_archive_library_evidence(report_path,['chromium'])['late_archives'],3)
        with self.assertRaisesRegex(RuntimeError,'every requested browser'):
            warm_archive_library_evidence(report_path,['chromium','webkit'])
        for key,value in (('batches',[dict(visible=5,pending=0)]), ('loadedAfterListing',5),
                          ('searchRetained',False), ('coldReopenEntry',66), ('archiveIdentityMatched',False),
                          ('checkpointsUnchanged',False), ('writes',['POST'])):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError,key):
                original.write_text(json.dumps([{**row,key:value}]))
                warm_archive_library_evidence(report_path,['chromium'])

    def test_saved_list_focus_requires_safe_focus_after_removal_and_replacement(self):
        directory = self.out / 'run'
        directory.mkdir()
        receipt = directory / 'result.json'
        report_path = self.out / 'result.json'
        focus = dict(id='saved-library-search', tag='INPUT', archive=None)
        replacement = dict(id='', tag='BUTTON', archive='123abc')
        rows = [
            dict(engine='chromium', width=width, replacedFocus=focus, removedFocus=focus,
                 oldRowNotReused=True, replacementStillPresent=True, survivingFocusPreserved=True,
                 searchNotInterrupted=True, checkpointsUnchanged=True, browserWrites=0, pageErrors=[])
            for width in (320,1200)
        ]
        receipt.write_text(json.dumps(dict(baseline=False, runs=rows)))
        self.assertTrue(saved_list_focus_evidence(report_path, ['chromium'])['safe_focus'])
        for field, value in (('replacedFocus', replacement), ('removedFocus', replacement),
                             ('searchNotInterrupted', False), ('browserWrites', 1)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                receipt.write_text(json.dumps(dict(baseline=False, runs=[rows[0], {**rows[1],field:value}])))
                saved_list_focus_evidence(report_path, ['chromium'])

    def test_saved_search_requires_unreadable_matches_and_read_only_recovery(self):
        directory = self.out/'run'
        directory.mkdir()
        receipt, report = directory/'result.json', self.out/'result.json'
        row = dict(engine='chromium',coldAndWarmDamageIdentified=True,unknownTitleNotFinal=True,narrowNoticeFits=True,
                   mixedMatchDistinguished=True,filterRetainedAfterRepair=True,trueAbsenceDistinguished=True,
                   restoredEntry=2,checkpointsUnchanged=True,writes=0,pageErrors=[])
        receipt.write_text(json.dumps([row]))
        self.assertTrue(saved_search_status_evidence(report,['chromium'])['unreadable_number_distinguished'])
        for field, value in (('coldAndWarmDamageIdentified',False),('unknownTitleNotFinal',False),
                             ('mixedMatchDistinguished',False),('trueAbsenceDistinguished',False),
                             ('restoredEntry',1),('writes',1)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                receipt.write_text(json.dumps([{**row, field:value}]))
                saved_search_status_evidence(report,['chromium'])

    def test_import_file_order_requires_single_confirmed_import_of_visible_file(self):
        directory = self.out / 'run'
        directory.mkdir()
        receipt = directory / 'result.json'
        report_path = self.out / 'result.json'
        row = dict(engine='chromium', baseline=False, companionDeferred=True, primaryCouldBeReplaced=True,
                   discardedLocalRead=True, latePreviewDidNotReplaceSelection=True, nothingCommittedBeforeConfirm=True,
                   exactNewFileImported=True, previews=4, commits=1, originalCheckpointUnchanged=True, pageErrors=[])
        receipt.write_text(json.dumps(dict(baseline=False, runs=[row])))
        self.assertEqual(import_file_order_evidence(report_path, ['chromium'])['actual_imports_per_engine'], 1)
        for field, value in (('companionDeferred', False), ('discardedLocalRead', False),
                             ('latePreviewDidNotReplaceSelection', False), ('exactNewFileImported', False),
                             ('commits', 2)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                receipt.write_text(json.dumps(dict(baseline=False, runs=[{**row,field:value}])))
                import_file_order_evidence(report_path, ['chromium'])

    def test_legacy_import_pair_requires_confirmation_rejection_and_browser_warning(self):
        directory = self.out / 'run'
        directory.mkdir()
        receipt = directory / 'result.json'
        report_path = self.out / 'result.json'
        api = dict(rejectedInPreviewAndConfirm={'编号':422, '保存回合':422, '保存回合格式':422, '档案内容':422},
                   rawAndObjectRequests=True, rejectedPairsNotWritten=True, matchingPairRestored=True,
                   metadataOnlyWarned=True, actualImports=1,
                   rejectedFormatCases=['localV3','unknownVersion','emptyTag','nullTag','objectTag'],
                   rejectedFormatsNotWritten=True, malformedDefinitionRejected=True,
                   portableFormatsAccepted=['gentactix-session-v1','gentactix-session-v2'])
        row = dict(engine='chromium', mismatchedPreviewBlocked=True, metadataOnlyWarningVisible=True,
                   localCheckpointRejectedWithCompanion=True, unknownVersionRejectedWithCompanion=True,
                   matchingPreviewUnblocked=True, nothingWrittenBeforeConfirm=True, actualImports=1,
                   restoredTurn=1, pageErrors=[])
        receipt.write_text(json.dumps(dict(baseline=False, api=api, runs=[row])))
        self.assertEqual(legacy_import_pair_evidence(report_path, ['chromium'])['mismatches_rejected_in_preview_and_confirm'], 4)
        for area, field, value in (('api','rejectedInPreviewAndConfirm',{}),
                                   ('api','rejectedPairsNotWritten',False),
                                   ('api','rejectedFormatCases',[]), ('api','rejectedFormatsNotWritten',False),
                                   ('api','malformedDefinitionRejected',False),
                                   ('api','portableFormatsAccepted',['gentactix-session-v1']),
                                   ('runs','localCheckpointRejectedWithCompanion',False),
                                   ('runs','unknownVersionRejectedWithCompanion',False),
                                   ('runs','metadataOnlyWarningVisible',False), ('runs','actualImports',2)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                evidence = dict(baseline=False, api=api, runs=[row])
                evidence[area] = {**api, field:value} if area == 'api' else [{**row, field:value}]
                receipt.write_text(json.dumps(evidence))
                legacy_import_pair_evidence(report_path, ['chromium'])

    def test_import_modal_requires_closed_window_and_active_focus_to_remain_unchanged(self):
        directory = self.out / 'run'
        directory.mkdir()
        receipt = directory / 'result.json'
        report_path = self.out / 'result.json'
        row = dict(engine='chromium', baseline=False, openedImmediately=True, settingsShortcutIgnoredWhileImportOpen=True,
                   cancelledReadDidNotReopen=True, settingsDraftAndFocusPreserved=True,
                   reopenedTicketAccessible=True, escapedReadIgnoredAfterReopen=True, newFileFocusWhenNoTicket=True,
                   browserWrites=0, pageErrors=[])
        receipt.write_text(json.dumps(dict(baseline=False, runs=[row])))
        self.assertTrue(import_modal_open_evidence(report_path, ['chromium'])['dialog_exclusivity'])
        for field, value in (('openedImmediately',False), ('settingsDraftAndFocusPreserved',False),
                             ('escapedReadIgnoredAfterReopen',False), ('browserWrites',1)):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                receipt.write_text(json.dumps(dict(baseline=False, runs=[{**row,field:value}])))
                import_modal_open_evidence(report_path, ['chromium'])

    def test_zero_exit_without_a_receipt_still_fails(self):
        with redirect_stderr(StringIO()):
            result = execute(self.out, Case('probe','probe'), [sys.executable,'-c','pass'],
                             lambda path, _: json.loads(path.read_text()))
        self.assertEqual(result['exit_code'], 0)
        self.assertEqual(result['status'], 'failed')
        self.assertTrue((self.out/result['log']).is_file())
        self.assertNotIn('evidence', result)

    def test_map_fallback_requires_proof_the_preview_did_not_cover_the_button(self):
        case = Case('map-base-fallback','reader')
        target = self.write_receipt()
        receipt = json.loads(target.read_text())
        row = receipt['opened'][0]
        row.update(failedProviderStopped=True, timedOutProviderStopped=True, staleTilesIgnored=True,
                   manualRestore=True, partialProviderKeptOnline=True, preferencePreserved=True,
                   previewPreserved=True, actionNotCovered=True, terrainSelectedFromToolbar=True,
                   coveredPickerSkipped=True, pickerAvailableAfterDrawerClosed=True, extraWrites=0)
        target.write_text(json.dumps(receipt))
        browser_evidence(target, ['chromium'], case)
        for field in ('actionNotCovered','terrainSelectedFromToolbar','coveredPickerSkipped','pickerAvailableAfterDrawerClosed'):
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError,field):
                row[field] = False
                try:
                    target.write_text(json.dumps(receipt))
                    browser_evidence(target, ['chromium'], case)
                finally:
                    row[field] = True

    def test_narrow_map_focus_requires_both_drawers_and_resize_proof(self):
        case = Case('narrow-map-focus','reader')
        target = self.write_receipt()
        receipt = json.loads(target.read_text())
        row = receipt['opened'][0]
        row.update(narrowRightSkippedMap=True, narrowLeftSkippedMap=True, wideKeptMapAvailable=True,
                   resizeReturnedFocus=True, resizePreservedDrawerFocus=True, escapeKeptFocus=True,
                   explicitMapFocusRestored=True, resizeKeptOnlyFocusedDrawer=True, previewPreserved=True, extraWrites=0)
        target.write_text(json.dumps(receipt))
        browser_evidence(target, ['chromium'], case)
        for key in ('narrowLeftSkippedMap','resizeKeptOnlyFocusedDrawer'):
            with self.subTest(key=key):
                row[key] = False
                target.write_text(json.dumps(receipt))
                with self.assertRaisesRegex(RuntimeError, key):
                    browser_evidence(target, ['chromium'], case)
                row[key] = True

    def test_resume_mirror_requires_checked_navigation_and_no_wrong_archive_read(self):
        target = self.write_receipt()
        receipt = json.loads(target.read_text())
        first = receipt['opened'][0]
        first.update(durableRepairsMirror=True, invalidMirrorCases=2, automaticArchiveReadsBeforeChoice=0,
                     noticeWithKeyboardListAction=True, noticeClearedAfterOpen=True, manualOpenPinned=True,
                     legacyOnlyMigrates=True, progressSettledChecks=4, checkpointUnchanged=True, extraWrites=0)
        case = Case('resume-mirror','reader')
        target.write_text(json.dumps(receipt))
        browser_evidence(target,['chromium'],case)
        for field, value in (('progressSettledChecks',3), ('automaticArchiveReadsBeforeChoice',1),
                             ('checkpointUnchanged',False), ('pageErrors',['uncaught'])):
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                target.write_text(json.dumps({**receipt,'opened':[{**first,field:value}]}))
                browser_evidence(target,['chromium'],case)

    def test_reports_separate_failed_and_not_run_from_pass(self):
        rows = [{'id': 'pass', 'title': '通过项', 'status': 'passed', 'log': 'pass/console.log'},
                {'id': 'fail', 'title': '失败项', 'status': 'failed', 'log': 'fail/console.log'},
                skipped(Case('skip','未运行项'),'需要 --profile full')]
        self.assertEqual(report(self.out,'core',['chromium'],rows), {'passed':1,'failed':1,'not_run':1})
        structured = json.loads((self.out/'result.json').read_text())
        self.assertEqual(structured['cases'], rows)
        self.assertIn('M01–M09', (self.out/'summary.md').read_text())

    def test_peer_advance_requires_busy_and_no_second_submission(self):
        target = self.out/'result.json'
        run = self.out/'run'
        run.mkdir()
        source = run/'result.json'
        good = {'checkpoints_unchanged': True, 'browser': {'pageErrors': [],
            'peerWhileHeld': {'status':409,'code':'archive_writer_busy','advanceBlocked':True},
            'entries': [2,2], 'writes': 2, 'peerRecoveredAfterCommit':True,'secondCommittedWhileFirstHeld':True}}
        source.write_text(json.dumps(good))
        self.assertEqual(peer_evidence(target,PEER_ADVANCE)['held_status'],409)
        self.assertEqual(json.loads(target.read_text()),good)
        for bad in ({'writes':3}, {'peerWhileHeld':{'status':200,'advanceBlocked':False}},
                    {'peerRecoveredAfterCommit':False}, {'pageErrors':['lost state']}):
            malformed = {**good,'browser':{**good['browser'],**bad}}
            source.write_text(json.dumps(malformed))
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                peer_evidence(target,PEER_ADVANCE)

    def test_peer_import_requires_real_crash_and_exactly_one_upload(self):
        target = self.out/'result.json'
        run = self.out/'run'
        run.mkdir()
        source = run/'result.json'
        good = {'checkpoints_unchanged':True,'cold_entry':67,'browser':{'pageErrors':[],
            'peerReceipt':{'status':409,'code':'archive_writer_busy','ticketRetained':True},
            'peerReadyAfterCommit':True,'entry':67,'calls':{'preview':1,'import':1,'otherWrites':0}},
            'abrupt_exit':{'entry':67,'exit_code':-9,'after_replace_before_registration':True,
                            'cold_receipt_recovered':True,'no_resubmission':True}}
        source.write_text(json.dumps(good))
        self.assertEqual(peer_evidence(target,PEER_IMPORT)['uploads'],1)
        for bad in ({'exit_code':0}, {'cold_receipt_recovered':False}, {'no_resubmission':False}):
            source.write_text(json.dumps({**good,'abrupt_exit':{**good['abrupt_exit'],**bad}}))
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                peer_evidence(target,PEER_IMPORT)

    def check_archive_receipt(self, case, receipt, engines=()):
        run = self.out / 'run'
        run.mkdir(exist_ok=True)
        source = run / 'result.json'
        source.write_text(json.dumps(receipt), encoding='utf-8')
        return archive_evidence(self.out / 'result.json', engines, case)

    def test_resume_progress_tracker_distinguishes_current_and_retired_documents(self):
        probe = Path(__file__).resolve().parent / 'tools/qa/test_resume_progress_tracker.mjs'
        result = subprocess.run(['node',str(probe)],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_integrated_recent_browser_cases_require_behavior_and_read_only_evidence(self):
        common = dict(engine='chromium',baseline=False,checkpointsUnchanged=True,pageErrors=[])
        cases = [
            (ARCHIVE_COLD_OUTCOME, dict(common, unreadableNotice=True, preservedChoiceDuringReadFailure=True,
                narrowNoticeFits=True, recoveredEntryAfterRepair=2, confirmedMissingNotice=True,
                confirmedMissingChoiceCleared=True, openedAlternative=True,
                oldCheckpointUnchangedBeforeExplicitDeletion=True, rendererWrites=0),
             {'confirmedMissingNotice': False}),
            (ARCHIVE_REVIEW_SOURCES, dict(common, staleMatchesAfterFailure=False, duplicateAccepted=False,
                foreignIndexClosedReader=False, wrongSessionRejected=True, legacyPartialRecovery=True,
                retryRecovered=True, previewReturnedToEntry=1, checkpointWrites=0),
             {'foreignIndexClosedReader': True}),
            (ARCHIVE_PARENT_REVIEWS, dict(common, malformedNoteAccepted=False, foreignReviewClosedRoster=False,
                contradictoryStateRejected=True, legacyRetryRecovered=True, confirmedReplacementRetired=True,
                supplementalReplacementRetired=True, rendererWrites=0),
             {'supplementalReplacementRetired': False}),
            (ARCHIVE_STARTUP_WARNINGS, dict(common, warnings=[2,1,0], savedEntry=2, sameBackend=True,
                refreshKeptFocus=True, staleWorkspaceWarnings=0, pageReloads=0, writes=0),
             {'staleWorkspaceWarnings': 1}),
        ]
        for case, receipt, changed in cases:
            self.assertTrue(self.check_archive_receipt(case,[receipt],['chromium'])['checkpoints_unchanged'])
            for bad in (changed, {'checkpointsUnchanged': False}, {'pageErrors': ['uncaught']}):
                with self.subTest(case=case.key,bad=bad), self.assertRaisesRegex(RuntimeError,case.key):
                    self.check_archive_receipt(case,[dict(receipt,**bad)],['chromium'])

    def test_integrated_native_resume_cases_reject_missing_proof(self):
        log = self.out/'console.log'
        result = self.out/'result.json'
        marker = dict(artifact='source', normalExitCode=0, preservedCorruptMarkerBeforeExplicitSelection=True,
                      staleBrowserMirrorNotRead=True, bothCheckpointsUnchanged=True)
        for key, phase in (('blocked','blocked'),('chosen','choose'),('reopened','reopened'),
                           ('absentMarkerMigration','migrated'),('explicitClearHonored','cleared')):
            marker[key] = dict(phase=phase,writes=[],pageErrors=[])
        checkpoint = dict(artifact='source',normalExitCode=0,nativePointerPreservedBeforeRepair=True,
                          nativePointerClearedOnlyForMissingArchive=True,alternateCheckpointUnchanged=True)
        for key, phase in (('unreadable','unreadable'),('resumed','resume'),('alternative','missing')):
            checkpoint[key] = dict(phase=phase,rendererWrites=0,pageErrors=[])
        for case, receipt, field in ((SOURCE_CORRUPT_RESUME,marker,'staleBrowserMirrorNotRead'),
                                     (SOURCE_CHECKPOINT_RESUME,checkpoint,'nativePointerClearedOnlyForMissingArchive')):
            log.write_text(json.dumps(receipt))
            self.assertEqual(source_archive_evidence(result,log,case)['normal_exit'],0)
            for bad in ({field: False},{'normalExitCode': False},{'artifact': 'snapshot'}):
                log.write_text(json.dumps(dict(receipt,**bad)))
                with self.subTest(case=case.key,bad=bad), self.assertRaisesRegex(RuntimeError,case.key):
                    source_archive_evidence(result,log,case)

    def test_native_launcher_shortcuts_require_modal_draft_and_cold_restart_evidence(self):
        log = self.out/'console.log'
        result = self.out/'result.json'
        warm = dict(opensSettings=True, modalStayedOpen=True, reopenedCollapsedLauncher=True,
                    duplicateSettingsRead=False, settingsInputKeptFocus=True, importerStayedOpen=True,
                    stackedSettingsDialog=False, titleFocused=True, draftEditionPreserved=True, returnedToOriginalArchive=True,
                    writes=[], pageErrors=[])
        receipt = dict(artifact='source', normalExitCode=0, nativeBounds=dict(width=1440,height=900),
                       nativeShortcuts=['Ctrl+,','Ctrl+N'], warm=warm, restoredEntry=1,
                       checkpointUnchanged=True, newBackend=True, archiveWrites=0)
        log.write_text(json.dumps(receipt))
        observed = source_archive_evidence(result,log,SOURCE_LAUNCHER_SHORTCUTS)
        self.assertEqual(observed['native_shortcuts'],['Ctrl+,','Ctrl+N'])
        for bad in (dict(warm=dict(warm,modalStayedOpen=False)), dict(warm=dict(warm,draftEditionPreserved=False)),
                    dict(warm=dict(warm,duplicateSettingsRead=True)), dict(warm=dict(warm,stackedSettingsDialog=True)),
                    dict(warm=dict(warm,settingsInputKeptFocus=False)), dict(nativeShortcuts=['Ctrl+N']),
                    dict(newBackend=False), dict(archiveWrites=1),
                    dict(warm=dict(warm,writes=['POST']))):
            with self.subTest(bad=bad), self.assertRaisesRegex(RuntimeError,SOURCE_LAUNCHER_SHORTCUTS.key):
                log.write_text(json.dumps(dict(receipt,**bad)))
                source_archive_evidence(result,log,SOURCE_LAUNCHER_SHORTCUTS)

    def test_archive_late_replies_require_every_requested_engine_and_exact_cancellation(self):
        annotation = dict(newResultPreserved=True, unresolvedReceiptRetained=True, diskUnchanged=True,
                          offlineSubmissionBlocked=True, posts=1, cancelledRequests=1, pageErrors=[])
        unsent = dict(draftRestored=True, reusedRequest=True, onlyOneAnswerSaved=True,
                      offlineSubmissionBlocked=True, cancelledRequests=1, pageErrors=[])
        chrome = dict(engine='chromium', chat=annotation, review=annotation, unsent=unsent, checkpointsUnchanged=True)
        firefox = dict(chrome, engine='firefox')
        engines = ['chromium', 'firefox']
        self.assertEqual(self.check_archive_receipt(ARCHIVE_RECONNECT, [chrome, firefox], engines)['engines'], engines)
        for bad in ([chrome], [firefox, chrome], [chrome, chrome], [chrome, dict(firefox, checkpointsUnchanged=1)],
                    [chrome, dict(firefox, review=dict(annotation, posts=2))],
                    [chrome, dict(firefox, review=dict(annotation, cancelledRequests=True))],
                    [chrome, dict(firefox, unsent=dict(unsent, pageErrors=['uncaught']))]):
            with self.subTest(receipt=bad), self.assertRaisesRegex(RuntimeError, ARCHIVE_RECONNECT.key):
                self.check_archive_receipt(ARCHIVE_RECONNECT, bad, engines)

    def test_terminal_needs_matching_completed_archive_and_zero_writes_on_cold_open(self):
        walk = dict(sid='fixture', entries=12, completed=True, postedAdvances=11, finalCommitHttp=200, pageErrors=[],
                    archivePinned=True, stillReadable=True, noRunningModel=True, interiorKeyboardFocus='advance',
                    terminalKeyboardFocus='top-controls', manuallyMovedFocus='top-controls')
        cold = dict(walk, postedAdvances=0, finalCommitHttp=0)
        good = dict(walk=walk, cold=cold, sameCheckpointAfterColdRestart=True, noDuplicateOrOutOfRangeModelCalls=True)
        self.assertEqual(self.check_archive_receipt(ARCHIVE_TERMINAL, good)['entries'], 12)
        for values in (dict(sid='other'), dict(completed=False), dict(postedAdvances=1), dict(pageErrors=['uncaught'])):
            with self.subTest(values=values), self.assertRaisesRegex(RuntimeError, ARCHIVE_TERMINAL.key):
                self.check_archive_receipt(ARCHIVE_TERMINAL, dict(good, cold=dict(cold, **values)))

    def test_encoding_checks_both_inputs_cold_reopen_and_complete_read(self):
        chrome = dict(engine='chromium',invalidFilesRejectedLocally=2,invalidReadingPositionRejected=True,
                      validBomImported=True,cursor=1,
                      otherArchiveUnchanged=True,coldRecoveryUnchanged=True,finishedAfterImport=True,
                      totalEntries=12,terminalConflict=409,pageErrors=[])
        firefox = dict(chrome,engine='firefox')
        case, engines = ARCHIVE_IMPORT_ENCODING, ['chromium','firefox']
        self.assertEqual(self.check_archive_receipt(case,[chrome,firefox],engines)['final_entry'],12)
        for bad in (dict(invalidFilesRejectedLocally=1), dict(invalidReadingPositionRejected=False),
                    dict(coldRecoveryUnchanged=False),
                    dict(finishedAfterImport=False), dict(terminalConflict=200), dict(pageErrors=['uncaught'])):
            with self.subTest(receipt=bad), self.assertRaisesRegex(RuntimeError,case.key):
                self.check_archive_receipt(case,[chrome,dict(firefox,**bad)],engines)
        with self.assertRaisesRegex(RuntimeError,case.key):
            self.check_archive_receipt(case,[chrome],engines)

    def test_annotation_conflict_requires_no_cancel_or_retry_on_either_side_of_refusal(self):
        row = dict(engine='chromium',foreignCancelBeforeRefusal=False,foreignCancelAfterRefusal=False,
                   refusalPreserved=True,cancelPostsFromSecondTab=0,originalFinished=True,passiveRefresh=True,
                   automaticRetries=0,manualRetrySavedOnce=True,pageErrors=[])
        case = ARCHIVE_ANNOTATION_CONFLICT
        self.assertEqual(self.check_archive_receipt(case,[row],['chromium'])['foreign_cancellations'],0)
        for bad in (dict(foreignCancelBeforeRefusal=True), dict(foreignCancelAfterRefusal=True),
                    dict(automaticRetries=1), dict(refusalPreserved=False), dict(originalFinished=False),
                    dict(cancelPostsFromSecondTab=False), dict(manualRetrySavedOnce=False)):
            with self.subTest(receipt=bad), self.assertRaisesRegex(RuntimeError,case.key):
                self.check_archive_receipt(case,[dict(row,**bad)],['chromium'])

    def test_annotation_status_requires_known_cancellation_target_and_one_submission(self):
        row = dict(engine='chromium',cancelTerminalDisplay='cancelled',draftRestored=True,noModelFailureBanner=True,
                   cancelWorkedDuringStatusOutage=True,keyboardFocusRestored=True,operationIdBound=True,
                   unknownOperationNotCancellable=True,cancelSubmissions=1,outageControlVerifiedAt=[320,390],
                   persistedCancelStatus='cancelled',noQuestionSavedByCancel=True,nextQuestionSaved=True,pageErrors=[])
        case = ARCHIVE_ANNOTATION_STATUS
        self.assertEqual(self.check_archive_receipt(case,[row],['chromium'])['cancels_per_browser'],1)
        for bad in (dict(operationIdBound=False), dict(unknownOperationNotCancellable=False),
                    dict(cancelSubmissions=2), dict(cancelSubmissions=True), dict(outageControlVerifiedAt=[390]),
                    dict(noQuestionSavedByCancel=False), dict(persistedCancelStatus='failed')):
            with self.subTest(receipt=bad), self.assertRaisesRegex(RuntimeError,case.key):
                self.check_archive_receipt(case,[dict(row,**bad)],['chromium'])

    def test_preview_identity_requires_real_replacement_and_preservation_of_both_readers(self):
        fixed = dict(foreignPreviewClosedReader=False, originalPreviewPreserved=True, nullIdentityRejected=True,
                     wrongIdentityDigestRejected=True, unavailablePositionPreservedPreview=True,
                     oldBackendRetryAndReturn=True, guardedChecksBeforeReturn=2, savedEntry=1, writes=0, pageErrors=[])
        documentary = dict(fixed,savedEntry=2)
        replacement = dict(guardedReplacementConfirmed=True,replacementRetiredReader=True,entryAfterReopen=1,writes=0,pageErrors=[])
        case = ARCHIVE_PREVIEW_IDENTITY
        row = dict(engine='chromium',fixed=fixed,documentary=documentary,replacement=replacement,checkpointsUnchanged=True,
                   coldEntries=[1,1,3,2,1])
        self.assertTrue(self.check_archive_receipt(case,[row],['chromium'])['checkpoints_unchanged'])
        for bad in (dict(fixed=dict(fixed,foreignPreviewClosedReader=True)),
                    dict(documentary=dict(documentary,unavailablePositionPreservedPreview=False)),
                    dict(replacement=dict(replacement,guardedReplacementConfirmed=False)),dict(coldEntries=[1,1,3,2])):
            with self.subTest(bad=bad), self.assertRaisesRegex(RuntimeError,case.key):
                self.check_archive_receipt(case,[dict(row,**bad)],['chromium'])

    def test_advance_readback_requires_every_branch_to_recover_without_resubmitting(self):
        common = dict(falseReplacementShown=False,incompleteAdvanceRendered=False,unverifiedPreviousPositionPreserved=True,
                      rejectedIncorrectSavedEntryText=True,readOnlyRetryRestoredFocus=True,posts=1,
                      checkpointUnchanged=True,pageErrors=[])
        def mode(name):
            return {kind:dict(common,kind=kind,mode=name,positionAfterCheck=entry)
                    for kind,entry in (('fixed',2),('documentary',3))}
        replacement = dict(guardedConflictVerified=True,entryAfterReopen=1,posts=1,pageErrors=[])
        case = ARCHIVE_ADVANCE_READBACK
        row = dict(engine='chromium',foreign=mode('foreign'),source=mode('source'),replacement=replacement,
                   checkpointsUnchanged=True,coldEntries=[2,3,2,3,1])
        self.assertTrue(self.check_archive_receipt(case,[row],['chromium'])['checkpoints_unchanged'])
        for bad in ({'posts':2},{'readOnlyRetryRestoredFocus':False},{'rejectedIncorrectSavedEntryText':False}):
            wrong = dict(row['source'],documentary=dict(row['source']['documentary'],**bad))
            with self.subTest(bad=bad), self.assertRaisesRegex(RuntimeError, case.key):
                self.check_archive_receipt(case,[dict(row,source=wrong)],['chromium'])

    def test_progress_registration_requires_rejection_even_if_the_position_check_fails(self):
        fixed=dict(sameSessionWrongRegistrationClosedReader=False,previewPreserved=True,checkOutagePreservedPreview=True,
                   legacyStatusStillUsable=True,explicitNullRejected=True,guardedChecks=3,savedEntry=1,writes=0,pageErrors=[])
        doc=dict(fixed,savedEntry=2)
        replacement=dict(guardedReplacementConfirmed=True,entryAfterReopen=1,writes=0,pageErrors=[])
        case=ARCHIVE_PROGRESS_REGISTRATION
        row=dict(engine='chromium',fixed=fixed,documentary=doc,replacement=replacement,checkpointsUnchanged=True,
                 coldEntries=[1,1,3,2,1])
        self.assertTrue(self.check_archive_receipt(case,[row],['chromium'])['checkpoints_unchanged'])
        for bad in (dict(fixed=dict(fixed,checkOutagePreservedPreview=False)),dict(documentary=dict(doc,guardedChecks=0)),
                    dict(replacement=dict(replacement,guardedReplacementConfirmed=False))):
            with self.subTest(bad=bad), self.assertRaisesRegex(RuntimeError,case.key):
                self.check_archive_receipt(case,[dict(row,**bad)],['chromium'])

    def test_restore_identity_requires_a_guarded_recovery_and_keeps_latest_selection(self):
        fixed = dict(falseReplacementShown=False,bothMisroutedRepliesRejected=True,missingIdentityRetriedWithBinding=True,
                     selectionPreserved=True,manualChoiceSurvivedGuardedReply=True,restoredEntry=1,writes=0,pageErrors=[])
        doc = dict(fixed,restoredEntry=2)
        replacement = dict(realReplacementRejectedAutomaticOpen=True,guardedReplacementConfirmed=True,
                           entryAfterReopen=1,writes=0,pageErrors=[])
        case = ARCHIVE_RESTORE_IDENTITY
        row = dict(engine='chromium',fixed=fixed,documentary=doc,replacement=replacement,checkpointsUnchanged=True,
                   coldEntries=[1,1,3,2,1])
        self.assertTrue(self.check_archive_receipt(case,[row],['chromium'])['checkpoints_unchanged'])
        for bad in (dict(fixed=dict(fixed,selectionPreserved=False)),dict(documentary=dict(doc,missingIdentityRetriedWithBinding=False)),
                    dict(documentary=dict(doc,manualChoiceSurvivedGuardedReply=False)),
                    dict(replacement=dict(replacement,realReplacementRejectedAutomaticOpen=False))):
            with self.subTest(bad=bad), self.assertRaisesRegex(RuntimeError,case.key):
                self.check_archive_receipt(case,[dict(row,**bad)],['chromium'])

    def test_return_position_identity_requires_original_binding_and_review_focus(self):
        fixed = dict(misroutedPositionRejected=True,misroutedSnapshotRejected=True,absentBoundIdentityRejected=True,
                     previewAndCitationsPreserved=True,retryRestoredAndKeptBinding=True,unchangedCursorFullReads=0,
                     reviewSourceFocusRestored=False,savedEntry=1,writes=0,pageErrors=[])
        doc = dict(fixed,reviewSourceFocusRestored=True,savedEntry=2)
        replacement = dict(guardedReplacementConfirmed=True,replacementRetiredReader=True,entryAfterReopen=1,writes=0,pageErrors=[])
        case = ARCHIVE_RETURN_IDENTITY
        row = dict(engine='chromium',fixed=fixed,documentary=doc,replacement=replacement,checkpointsUnchanged=True,
                   coldEntries=[1,1,3,2,1])
        self.assertTrue(self.check_archive_receipt(case,[row],['chromium'])['checkpoints_unchanged'])
        for bad in (dict(fixed=dict(fixed,absentBoundIdentityRejected=False)),
                    dict(documentary=dict(doc,reviewSourceFocusRestored=False)),dict(documentary=dict(doc,writes=1)),
                    dict(replacement=dict(replacement,guardedReplacementConfirmed=False))):
            with self.subTest(bad=bad), self.assertRaisesRegex(RuntimeError,case.key):
                self.check_archive_receipt(case,[dict(row,**bad)],['chromium'])

    def test_preview_position_requires_both_readers_and_all_faults_without_a_write(self):
        fixed = dict(mode='fixed', oldEntry=1, peerSaved=2, retryRestored=2,
                     rejected=['no-source-list','short-source-list','wrong-entry-text'],
                     keyboardFocusRestored=True, searchStillAvailable=True, peerCheckpointUnchanged=True,
                     unchangedCursorFullReads=0, browserWrites=0, pageErrors=[])
        doc = dict(fixed, mode='documentary', oldEntry=2, peerSaved=3, retryRestored=3)
        envelope = dict(engine='chromium', checkpointsUnchanged=True)
        case = ARCHIVE_PREVIEW_POSITION
        engines = ['chromium']
        good = [dict(envelope, results=[fixed,doc])]
        self.assertTrue(self.check_archive_receipt(case, good, engines)['checkpoints_unchanged'])
        for results in ([fixed], [fixed,fixed], [fixed,dict(doc,browserWrites=1)],
                        [fixed,dict(doc,rejected=[])], [fixed,dict(doc,unchangedCursorFullReads=1)]):
            with self.subTest(results=results), self.assertRaisesRegex(RuntimeError, case.key):
                self.check_archive_receipt(case, [dict(envelope,results=results)], engines)

    def test_preview_fault_probe_requires_confirmed_saved_tab_and_no_writes(self):
        fixed = dict(checkpointUnchanged=True,pageErrors=0,wrongFrozenEntryRejected=True,wrongLocatorRejected=True,
                     incompletePreviewRejected=True,previousPreviewPreserved=True,explicitRetryAndReturnWorked=True,
                     returnedKeyboardFocus=True,acceptsReorderedObjectKeys=True,savedTabSelectedBeforeOpen=True,
                     savedEntry=1,writes=0)
        doc = dict(fixed,savedEntry=2)
        row = dict(engine='chromium',fixed=fixed,documentary=doc,checkpointsUnchanged=True)
        self.assertTrue(self.check_archive_receipt(ARCHIVE_PREVIEW,[row],['chromium'])['checkpoints_unchanged'])
        for bad in (dict(savedTabSelectedBeforeOpen=False), dict(writes=1), dict(wrongLocatorRejected=False)):
            with self.subTest(receipt=bad), self.assertRaisesRegex(RuntimeError,ARCHIVE_PREVIEW.key):
                self.check_archive_receipt(ARCHIVE_PREVIEW,[dict(row,documentary=dict(doc,**bad))],['chromium'])

    def test_desktop_citations_require_both_round_trips_after_a_real_forced_exit(self):
        good = dict(questionRecoveredReadOnly=True, reviewRecoveredReadOnly=True,
                    questionCitationRoundTrip=True, reviewCitationRoundTrip=True, restoredEvidenceEntry=1,
                    checkpointUnchanged=True, backendRelaunched=True, crashExitCode=-9, durableMarkersCleared=True,
                    markerIsUserOnly=True, scopedMarkerIPC=True, writes=0, pageErrors=[])
        case = ARCHIVE_DESKTOP_CITATIONS
        self.assertEqual(self.check_archive_receipt(case, good)['read_only_round_trips'], 2)
        for bad in (dict(crashExitCode=0), dict(questionCitationRoundTrip=False), dict(reviewCitationRoundTrip=False),
                    dict(restoredEvidenceEntry=2), dict(writes=1)):
            with self.subTest(bad=bad), self.assertRaisesRegex(RuntimeError, case.key):
                self.check_archive_receipt(case, dict(good, **bad))

    def test_desktop_reconnect_requires_a_new_backend_and_preserves_the_same_window(self):
        good = dict(invalidSnapshotAdopted=False, retryOffered=True, lastViewPreserved=True,
                    lateReplyCancelled=True, checkpointUnchangedOnReconnect=True, readOnlyRetryRestoredEntry=2,
                    explicitNextEntry=3, pageErrors=0, injectedSnapshots=1, actualBackendTerminated=True,
                    reconnectedToNewManagedBackend=True, desktopStayedOpen=True, originalPid=22, restartedPid=23)
        self.assertEqual(self.check_archive_receipt(ARCHIVE_DESKTOP, good)['backend_pids'], [22, 23])
        for values in (dict(restartedPid=22), dict(restartedPid=0), dict(desktopStayedOpen=False),
                       dict(actualBackendTerminated=False), dict(invalidSnapshotAdopted=True)):
            with self.subTest(values=values), self.assertRaisesRegex(RuntimeError, ARCHIVE_DESKTOP.key):
                self.check_archive_receipt(ARCHIVE_DESKTOP, dict(good, **values))

    def test_archive_report_names_only_the_enabled_scope(self):
        report(self.out, 'core', ['chromium'], [], archives=True)
        structured = json.loads((self.out / 'result.json').read_text())
        self.assertIn('documentary archive', structured['scope'])
        self.assertIn('不执行或验收路线功能', structured['not_covered'][0])

if __name__ == '__main__':
    unittest.main()
