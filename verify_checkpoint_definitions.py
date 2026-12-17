"""Lossless single-file checkpoints; fixtures are not historical battle runs."""
from concurrent.futures import ThreadPoolExecutor
import copy
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import patch


def fixture_session():
    from backend import main
    from tools.qa.turn_preview_page_fixture import session
    inputs=session();world=inputs['war_state'];definition=world['mission']['definition']
    value=main._new_session('完整22单位存档夹具，不是实际模型推演','1小时',False,
                            definition['battle'],False,False,agent_mode='native')
    value.update(war_state=world,last_war_state=copy.deepcopy(world),mission_id=world['mission']['id'],
                 historical_definition=copy.deepcopy(definition),product_mode='historical',simulation_mode='open')
    return value


class CheckpointDefinitionTests(unittest.TestCase):
    def source(self):
        definition=dict(id='fixture-v1',source='大规模夹具定义，不代表历史实有量。'*400,
                        values=[None,False,0,1.0,.125,-0.0])
        return dict(id='a'*12,historical_definition=copy.deepcopy(definition),
                    war_state=dict(mission=dict(definition=copy.deepcopy(definition)),units=[dict(id='A',people=5)]),
                    trajectory=[dict(before=dict(mission=dict(definition=copy.deepcopy(definition))),
                                     after=dict(mission=dict(definition=copy.deepcopy(definition))))])

    def test_checkpoint_lock_matches_directory_aliases_but_not_other_files(self):
        from backend import session_store
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            location = root/'store'
            location.mkdir()
            alias = root/'alias'
            alias.symlink_to(location,target_is_directory=True)
            own = session_store._checkpoint_write_lock(location/'a.json')
            self.assertIs(own,session_store._checkpoint_write_lock(alias/'a.json'))
            self.assertIsNot(own,session_store._checkpoint_write_lock(location/'b.json'))

    def test_checkpoint_save_and_remove_are_isolated_by_file(self):
        from backend import session_store
        a, b = 'a' * 12, 'b' * 12
        ready, release, waiting = Event(), Event(), Event()

        def held(action):
            ready.set()
            if not release.wait(timeout=10):
                raise AssertionError('Test did not release the checkpoint')
            action()

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':directory}):
            a_path, b_path = (Path(directory)/(sid+'.json') for sid in (a,b))
            original_lock = session_store._checkpoint_write_lock

            def observe(path):
                lock = original_lock(path)
                if path==a_path and ready.is_set():
                    waiting.set()
                return lock

            with patch.object(session_store,'_checkpoint_write_lock',side_effect=observe), ThreadPoolExecutor(3) as pool:
                first = pool.submit(session_store.save,{'id':a,'cancel_requested':False},publish=held)
                try:
                    self.assertTrue(ready.wait(timeout=5))
                    same = pool.submit(session_store.remove,a)
                    self.assertTrue(waiting.wait(timeout=5))
                    pool.submit(session_store.save,{'id':b,'cancel_requested':False}).result(timeout=5)
                    self.assertTrue(b_path.is_file())
                    pool.submit(session_store.remove,b).result(timeout=5)
                    self.assertFalse(b_path.exists())
                    self.assertFalse(same.done())
                    self.assertTrue(a_path.with_suffix('.tmp').is_file())
                finally:
                    release.set()
                first.result(timeout=5)
                same.result(timeout=5)
            self.assertFalse(a_path.exists())
            self.assertFalse(a_path.with_suffix('.tmp').exists())

    @unittest.skipUnless(sys.platform.startswith('linux'), 'directory sync is a Linux filesystem check')
    def test_source_save_syncs_file_then_replaces_then_syncs_directory(self):
        from backend import session_store
        sequence = []
        original_sync, original_replace = os.fsync, os.replace

        def sync(fd):
            sequence.append('directory-sync' if stat.S_ISDIR(os.fstat(fd).st_mode) else 'file-sync')
            return original_sync(fd)

        def replace(a,b):
            sequence.append('replace')
            return original_replace(a,b)

        value = {'id':'a'*12,'cancel_requested':False,'history_source_only':True}
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':directory}):
            with patch.object(session_store.os,'fsync',side_effect=sync), patch.object(session_store.os,'replace',side_effect=replace):
                session_store.save(value)
                self.assertEqual(sequence,['file-sync','replace','directory-sync'])
                self.assertFalse(value[session_store.ARCHIVE_DIRECTORY_UNCONFIRMED])

    def test_directory_sync_failure_keeps_the_published_checkpoint_and_retry_never_replaces_it(self):
        from backend import checkpoint_codec as codec, session_store
        value = {'id':'a'*12,'cancel_requested':False,'history_source_only':True,'history':['原文']}
        flag = session_store.ARCHIVE_DIRECTORY_UNCONFIRMED
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':directory}):
            path = Path(directory)/(value['id']+'.json')
            with patch.object(session_store,'_sync_archive_directory',side_effect=OSError('fixture directory sync failure')):
                session_store.save(value)
            published = path.read_bytes()
            self.assertTrue(value[flag])
            durable = session_store.serializable(value)
            self.assertEqual(codec.decode_checkpoint_text(published),durable)
            self.assertNotIn(flag,durable)
            archived = codec.decode_checkpoint_text(session_store.archive_download(value))
            self.assertNotIn(flag,archived)
            with patch.object(session_store.os,'replace',side_effect=AssertionError('unchanged checkpoint replaced')):
                session_store.save(value)
            self.assertFalse(value[flag])
            self.assertEqual(path.read_bytes(),published)

    def test_file_sync_failure_does_not_replace_or_attempt_directory_sync(self):
        from backend import session_store
        value = {'id':'a'*12,'cancel_requested':False,'history_source_only':True,'history':['原文']}
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':directory}):
            path = Path(directory)/(value['id']+'.json')
            session_store.save(value)
            before = path.read_bytes()
            with patch.object(session_store.os,'fsync',side_effect=OSError('fixture file sync failure')), \
                    patch.object(session_store, '_sync_archive_directory') as parent_sync:
                with self.assertRaises(OSError):
                    session_store.save({**value,'history':['未提交']})
                parent_sync.assert_not_called()
            self.assertEqual(path.read_bytes(),before)
            self.assertFalse(path.with_suffix('.tmp').exists())

    def test_json_save_owns_wire_snapshot_without_transactional_deepcopy(self):
        from backend import session_store as s,checkpoint_codec as c
        value=self.source();saved=copy.deepcopy(value)
        with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':directory}):
            with patch.object(s,'serializable',side_effect=AssertionError('JSON save must not clone the transaction again')):
                s.save(value)
            document=json.loads((Path(directory)/(value['id']+'.json')).read_text())
            restored=c.decode(document)
            self.assertEqual(json.dumps(restored,ensure_ascii=False),json.dumps(saved,ensure_ascii=False))
            self.assertEqual(value,saved)

    def test_source_checkpoint_reuses_compact_encoding_and_preserves_export_contract(self):
        from backend import checkpoint_codec as codec, session_store
        for value in (self.source(), {'id': 'b' * 12, 'history': ['简短档案']}):
            value.update(history_source_only=True, cancel_requested=False)
            expected = codec.encode(value)
            with (self.subTest(format=expected['format']), tempfile.TemporaryDirectory() as directory,
                  patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': directory}),
                  patch.object(session_store.json, 'dump', side_effect=AssertionError('Archive bytes already encoded'))):
                session_store.save(value)
                path = Path(directory) / (value['id'] + '.json')
                original_bytes = path.read_bytes()
                saved = json.loads(original_bytes)
                self.assertEqual(saved, expected)
                self.assertEqual(codec.decode(saved), session_store.serializable(value))
                with patch('backend.session_store.os.replace', side_effect=OSError('fixture replace failure')):
                    with self.assertRaises(OSError):
                        session_store.save({**value, 'fixture_note': '待提交内容'})
                self.assertEqual(path.read_bytes(), original_bytes)
                self.assertFalse(path.with_suffix('.tmp').exists())

    def test_large_archive_checkpoint_is_compressed_and_legacy_export_stays_portable(self):
        from backend import checkpoint_codec as codec, session_store

        archive = self.source()
        archive.update(history_source_only=True, cancel_requested=False,
                       history=['史料正文与出处 ' * 160] * 500)
        export = codec.encode(archive)
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': directory}):
            path = Path(directory) / (archive['id'] + '.json')
            path.write_bytes(codec._wire(export))
            previous = path.read_bytes()
            session_store.save(archive)
            self.assertEqual(path.read_bytes(), previous)

            expected = {**archive, 'history': ['新增阅读条目', *archive['history']]}
            with patch('backend.session_store.os.replace', side_effect=OSError('fixture replace failure')):
                with self.assertRaises(OSError):
                    session_store.save(expected)
            self.assertEqual(path.read_bytes(), previous)
            self.assertFalse(path.with_suffix('.tmp').exists())
            session_store.save(expected)
            encoded = path.read_bytes()
            self.assertEqual(json.loads(encoded)['format'], 'gentactix-session-v3')
            self.assertLess(len(encoded), len(previous) // 8)
            portable = session_store.serializable(expected)
            self.assertEqual(codec._wire(codec.decode_checkpoint_text(encoded)), codec._wire(portable))
            self.assertEqual(codec._wire(codec.decode(codec.encode(portable))), codec._wire(portable))
            self.assertEqual(codec.encode(portable)['format'], codec.V2)

    def test_source_compression_uses_the_captured_wire_digest(self):
        from backend import checkpoint_codec as codec, session_store

        archive = self.source()
        archive.update(history_source_only=True, cancel_requested=False, history=['公开史料' * 250_000])
        original = codec._sha
        large_hashes = []

        def count(raw):
            if len(raw) >= codec.ARCHIVE_COMPRESSION_MIN_BYTES:
                large_hashes.append(len(raw))
            return original(raw)

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': directory}):
            with patch.object(codec, '_sha', side_effect=count):
                session_store.save(archive)
            self.assertEqual(len(large_hashes), 1)
            path = Path(directory) / (archive['id'] + '.json')
            self.assertEqual(json.loads(path.read_bytes())['format'], codec.ARCHIVE_V3)
            self.assertEqual(codec.decode_checkpoint_text(path.read_bytes()), session_store.serializable(archive))

    def test_plain_tree_check_preserves_the_legacy_key_and_scalar_rules(self):
        from backend import checkpoint_codec as codec

        class CustomInt(int):
            pass

        class CustomKey(str):
            pass

        self.assertTrue(codec._plain({'items': [True, 1, 0.5, None, ('x',)]}))
        for invalid in ({'nested': {1: 'not a text key'}}, [CustomInt(1)], {CustomKey('a'): 1}, {'a': {1, 2}}):
            with self.subTest(value=repr(invalid)):
                self.assertFalse(codec._plain(invalid))

    def test_compressed_archive_checks_bounds_digest_and_complete_stream(self):
        import base64
        from backend import checkpoint_codec as codec, session_store

        archive = self.source()
        archive.update(history_source_only=True, cancel_requested=False, history=['体积夹具 ' * 180] * 720)
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': directory}):
            session_store.save(archive)
            encoded = (Path(directory) / (archive['id'] + '.json')).read_bytes()
            document = json.loads(encoded)
        payload = base64.b64decode(document['session_zlib'])
        broken = (
            {'session_zlib': '!invalid!'},
            {'session_zlib': base64.b64encode(payload[:-4]).decode('ascii')},
            {'session_zlib': base64.b64encode(payload + b'X').decode('ascii')},
            {'session_digest': '0' * 64},
            {'expanded_bytes': document['expanded_bytes'] // 2},
            {'expanded_bytes': True},
        )
        for patch_fields in broken:
            with self.subTest(fields=tuple(patch_fields)), self.assertRaises(ValueError):
                codec.decode_checkpoint_text(codec._wire({**document, **patch_fields}))
        with self.assertRaises(ValueError):
            codec.decode_checkpoint_text(encoded, max_bytes=document['expanded_bytes'] - 1)

    def test_repeated_archive_blocks_produce_the_same_v3_json_wire(self):
        import base64
        import zlib
        from backend import checkpoint_codec as codec

        initial = {'definition': ['固定编制参考 ' * 9000, 1.0, -0.0]}
        pack = {'notes': ['原文及公开出处 ' * 8500], 'order': [False, 0]}
        episode = {'historical_initial': initial, 'history_replay': {'source_snapshot': pack}}
        session = {
            'history_source_only': True,
            'source_replay_snapshot': {'initial': initial, 'pack': pack},
            'trajectory': [{'before': episode, 'after': episode, 'turn': index} for index in range(8)],
        }
        wire = codec._wire(session)
        blocks = [codec._wire(initial), codec._wire(pack)]
        for raw in (wire, b'prefix'+wire+b'suffix', blocks[0] * 8):
            with self.subTest(size=len(raw)):
                packed = codec._compress_repeated_source(raw, blocks)
                self.assertIsNotNone(packed)
                self.assertEqual(zlib.decompress(packed), raw)
        self.assertIsNone(codec._compress_repeated_source(b'x' * 100000 + blocks[0], blocks))

        encoded = codec.compress_archive_checkpoint(session, wire)
        document = json.loads(encoded)
        self.assertEqual(document['format'], codec.ARCHIVE_V3)
        self.assertEqual(zlib.decompress(base64.b64decode(document['session_zlib'])), wire)
        self.assertEqual(codec._wire(codec.decode_checkpoint_text(encoded)), wire)

    def test_repeated_archive_compression_falls_back_with_no_exact_matching_block(self):
        from backend import checkpoint_codec as codec

        session = {'history_source_only': True, 'source_replay_snapshot': {'pack': {'notes': '甲' * 30_000}},
                   'history': ['乙' * 300_000] * 5}
        wire = codec._wire(session)
        with patch.object(codec.zlib, 'compress', wraps=codec.zlib.compress) as standard:
            encoded = codec.compress_archive_checkpoint(session, wire)
        standard.assert_called_once_with(wire, level=1)
        self.assertEqual(codec._wire(codec.decode_checkpoint_text(encoded)), wire)

    def test_archive_source_scan_rejects_long_prefix_lookalikes_before_exact_repeats(self):
        import zlib
        from backend import checkpoint_codec as codec

        block = b'{"text":"' + b'z' * 40_000 + b'A"}'
        lookalike = block[:-3] + b'B"}'
        # Exercise both short-key rejection and the exact-search fallback.
        for false_matches in (1, 9):
            with self.subTest(false_matches=false_matches):
                head = lookalike * false_matches
                wire = head + block * 12 + lookalike
                expected = [len(head) + i * len(block) for i in range(12)]
                self.assertEqual(list(codec._archive_source_offsets(wire, block)), expected)
                self.assertEqual(zlib.decompress(codec._compress_repeated_source(wire, [block])), wire)
        self.assertEqual(list(codec._archive_source_offsets(lookalike * 12, block)), [])

    @staticmethod
    def _capture_fixture():
        pack = {'text':'封存正文 ' * 9000, 'values':[False, 0, 1.0, -0.0]}
        initial = {'definition':{'text':'封存字段 ' * 9000}}
        world = {'history_replay':{'source_snapshot':pack}, 'historical_initial':initial}
        return {'history_source_only':True, 'source_replay_snapshot':{'pack':pack,'initial':initial},
                'trajectory':[{'turn':i,'before':world,'after':world} for i in range(4)], 'war_state':world}

    def test_reader_wire_capture_keeps_order_and_serializes_each_shared_block_once(self):
        from backend import checkpoint_codec as codec
        session = self._capture_fixture()
        # An equal but detached definition is preserved independently. This
        # also lets us change order without changing the underlying values.
        frame = session['war_state']
        pack = frame['history_replay']['source_snapshot']
        detached = dict(reversed(tuple(pack.items())))
        session['last_war_state'] = {**frame, 'history_replay':{'source_snapshot':detached}}
        expected = codec._wire(session)
        with patch.object(codec,'_wire',wraps=codec._wire) as wire:
            capture, plain = codec.capture_reading_wire(session)
        self.assertTrue(plain)
        self.assertEqual(capture, expected)
        self.assertIs(session['last_war_state']['history_replay']['source_snapshot'], detached)
        self.assertEqual(sum(args.args[0] is pack for args in wire.call_args_list), 1)
        self.assertFalse(any(args.args[0] is session for args in wire.call_args_list))
        encoded = codec.compress_archive_checkpoint(session,capture,_plain_capture=plain)
        self.assertEqual(codec._wire(codec.decode_checkpoint_text(encoded)), expected)

    def test_reader_wire_capture_falls_back_on_real_text_equal_to_a_placeholder(self):
        from backend import checkpoint_codec as codec
        for slot in ('ordinary field', 'shared source'):
            with self.subTest(slot=slot):
                session = self._capture_fixture()
                marker = '__gentactix_frozen_source_initial__'
                if slot == 'ordinary field':
                    session['history'] = [marker]
                else:
                    session['source_replay_snapshot']['pack']['reference'] = marker
                capture, plain = codec.capture_reading_wire(session)
                self.assertIsNone(plain)
                self.assertEqual(capture, codec._wire(session))
                self.assertIn(codec._wire(marker), capture)

    def test_reader_wire_capture_does_not_pack_non_string_mapping_keys(self):
        from backend import checkpoint_codec as codec
        for slot in ('ordinary field', 'shared source'):
            with self.subTest(slot=slot):
                session = self._capture_fixture()
                if slot == 'ordinary field':
                    session['reference'] = {12:'legacy key'}
                else:
                    session['source_replay_snapshot']['pack'][12] = 'legacy key'
                capture, plain = codec.capture_reading_wire(session)
                self.assertIs(plain, False)
                self.assertEqual(capture, codec._wire(session))
                self.assertIsNone(codec.compress_archive_checkpoint(session,capture,_plain_capture=plain))

    def test_owned_checkpoint_reuses_unmodified_data_without_copying_or_mutating_it(self):
        from backend import checkpoint_codec as codec
        source = self.source()
        source['trajectory'][0]['unchanged'] = [dict(note='非引用条目', count=1)] * 32
        for value in (source, {'history': ['简短档案']}):
            original = codec._wire(value)
            owned = json.loads(original)
            expected = codec._wire(codec.encode(owned))
            with self.subTest(format=json.loads(expected)['format']), \
                    patch.object(codec.copy, 'deepcopy', side_effect=AssertionError('已独占的快照无须再次复制')):
                encoded = codec.encode_checkpoint_bytes(owned, _original=original, _normalized=True)
            self.assertEqual(encoded, expected)
            self.assertEqual(codec._wire(owned), original)
            self.assertEqual(codec._wire(codec.decode(json.loads(encoded))), original)

    def test_unchanged_save_does_not_clone_or_encode(self):
        from backend import session_store as s,checkpoint_codec as c
        value=self.source()
        with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':directory}):
            s.save(value);path=Path(directory)/(value['id']+'.json')
            before=(path.read_bytes(),path.stat().st_mtime_ns)
            with patch.object(s,'serializable',side_effect=AssertionError('No-op save must not clone history')), \
                 patch.object(c,'encode',side_effect=AssertionError('No-op save must not re-encode')):
                s.save(value)
            self.assertEqual((path.read_bytes(),path.stat().st_mtime_ns),before)

    def test_owned_snapshot_survives_later_input_mutation(self):
        from backend import session_store as s,checkpoint_codec as c
        value=self.source();saved=copy.deepcopy(value);encode=c.encode
        def changing_input(current,**kwargs):
            value['war_state']['units'][0]['people']=99
            return encode(current,**kwargs)
        with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':directory}):
            with patch.object(c,'encode',side_effect=changing_input):s.save(value)
            restored=c.decode(json.loads((Path(directory)/(value['id']+'.json')).read_text()))
            self.assertEqual(value['war_state']['units'][0]['people'],99)
            self.assertEqual(restored,saved)

    def test_cache_signature_uses_captured_wire_when_legacy_input_changes(self):
        from backend import session_store as s,checkpoint_codec as c
        value=self.source();signature=s._signature
        def changing_input(current,wire=None):
            value['war_state']['units'][0]['people']=99
            return signature(current,wire)
        with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':directory}):
            with patch.object(s,'_signature',side_effect=changing_input):s.save(value)
            # The first snapshot preceded the input change. The next save must
            # persist that change rather than mistake it for the saved content.
            s.save(value)
            restored=c.decode(json.loads((Path(directory)/(value['id']+'.json')).read_text()))
            self.assertEqual(restored['war_state']['units'][0]['people'],99)

    def test_non_string_mapping_keys_keep_the_legacy_checkpoint_format(self):
        from backend import session_store as s,checkpoint_codec as c
        value=self.source();value['legacy']={1:'one'};saved=copy.deepcopy(value)
        with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':directory}):
            s.save(value);document=json.loads((Path(directory)/(value['id']+'.json')).read_text())
            self.assertEqual(document['format'],c.V1)
            self.assertEqual(c.decode(document),json.loads(json.dumps(saved)))
            self.assertEqual(value,saved)

    def test_non_json_candidate_preserves_the_previous_durable_checkpoint(self):
        from backend import session_store as s
        value=self.source()
        with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':directory}):
            s.save(value);path=Path(directory)/(value['id']+'.json')
            before=(path.read_bytes(),path.stat().st_mtime_ns)
            candidate=copy.deepcopy(value);candidate['unsupported']={1,2}
            with self.assertRaises(ValueError):s.save(candidate)
            self.assertEqual((path.read_bytes(),path.stat().st_mtime_ns),before)

    def test_single_file_roundtrip_preserves_order_types_and_values(self):
        from backend import checkpoint_codec as c
        original=self.source();saved=copy.deepcopy(original);packed=c.encode(original)
        self.assertEqual(packed['format'],'gentactix-session-v2')
        self.assertEqual(len(packed['definitions']),1)
        self.assertLess(len(json.dumps(packed,ensure_ascii=False)),len(json.dumps(original,ensure_ascii=False))*.6)
        restored=c.decode(json.loads(json.dumps(packed)))
        self.assertEqual(json.dumps(restored,ensure_ascii=False),json.dumps(original,ensure_ascii=False))
        self.assertEqual(original,saved)

    def test_decoded_definitions_are_independent_mutable_objects(self):
        from backend import checkpoint_codec as c
        packed=c.encode(self.source());before=copy.deepcopy(packed);restored=c.decode(packed)
        restored['war_state']['mission']['definition']['values'][0]=123
        self.assertIsNone(restored['historical_definition']['values'][0])
        self.assertIsNone(restored['trajectory'][0]['after']['mission']['definition']['values'][0])
        self.assertEqual(packed,before)

    def test_archival_disk_decode_uses_an_owned_body_with_independent_definitions(self):
        from backend import checkpoint_codec as codec
        source = {**self.source(), 'history_source_only': True}
        for document in (codec.encode(source), {'format': codec.V1, 'session': source}):
            checkpoint = json.dumps(document, ensure_ascii=False)
            with self.subTest(format=document['format']):
                with patch.object(codec.copy, 'deepcopy', side_effect=AssertionError('Archive owns the parsed JSON')):
                    restored = codec.decode_checkpoint_text(checkpoint)
                    another = codec.decode_checkpoint_text(checkpoint)
                self.assertEqual(codec._wire(restored), codec._wire(source))
                restored['war_state']['mission']['definition']['values'][0] = 123
                self.assertIsNone(restored['historical_definition']['values'][0])
                self.assertIsNone(restored['trajectory'][0]['after']['mission']['definition']['values'][0])
                self.assertEqual(codec._wire(another), codec._wire(source))

    def test_unique_short_and_legacy_data_keep_v1_without_reserved_marker_rules(self):
        from backend import checkpoint_codec as c
        for original in (dict(id='a'*12,definition=dict(x=1)),
                         dict(id='a'*12,definition=dict(note='unique'*3000)),
                         dict(id='a'*12,custom={'$definition':'literal','definition_refs':None})):
            with self.subTest(original=original['id']):
                packed=c.encode(original);self.assertEqual(packed['format'],'gentactix-session-v1')
                self.assertEqual(c.decode(packed),original)

    def test_unequal_numeric_types_or_key_order_are_never_coalesced(self):
        from backend import checkpoint_codec as c
        original=self.source();different=copy.deepcopy(original['historical_definition'])
        different['values'][3]=1
        original['last_war_state']=dict(mission=dict(definition=different))
        original['extra']={'definition':dict(reversed(list(original['historical_definition'].items())))}
        self.assertEqual(json.dumps(c.decode(c.encode(original))),json.dumps(original))

    def test_corrupt_body_table_digest_paths_and_unused_definitions_are_refused(self):
        from backend import checkpoint_codec as c
        for kind in ('body','definition','digest','missing','duplicate','path','nonempty','unused'):
            value=c.encode({**self.source(), 'history_source_only': True});ref=value['definition_refs'][0]
            if kind=='body':value['session']['id']='b'*12
            elif kind=='definition':next(iter(value['definitions'].values()))['values'][0]=1
            elif kind=='digest':value['session_digest']='0'*64
            elif kind=='missing':value['definitions'].clear()
            elif kind=='duplicate':value['definition_refs'].append(copy.deepcopy(ref))
            elif kind=='path':ref['path']=['unknown','definition']
            elif kind=='nonempty':value['session']['historical_definition']={}
            else:value['definitions']['0'*64]={'unused':1}
            with self.subTest(kind=kind),self.assertRaises(ValueError):c.decode(value)
            with self.subTest(kind=kind, from_disk=True),self.assertRaises(ValueError):
                c.decode_checkpoint_text(json.dumps(value))

    def test_restore_size_is_checked_before_large_reference_expansion(self):
        from backend import checkpoint_codec as c
        source={**self.source(), 'history_source_only': True};packed=c.encode(source)
        with self.assertRaisesRegex(ValueError,'大小|上限'):c.decode(packed,max_bytes=1000)
        with self.assertRaisesRegex(ValueError,'大小|上限'):
            c.decode_checkpoint_text(json.dumps(packed),max_bytes=1000)
        self.assertEqual(c.decode(packed),source)

    def test_nonfinite_data_does_not_create_an_encoded_document(self):
        from backend import checkpoint_codec as c
        for value in (float('nan'),float('inf')):
            original=self.source();original['invalid']=value
            with self.assertRaises(ValueError):c.encode(original)

    def test_legacy_python_tuple_has_the_same_json_representation(self):
        from backend import checkpoint_codec as c
        original=self.source();original['coordinates']=(1.0,None,False)
        packed=c.encode(original);self.assertEqual(packed['format'],'gentactix-session-v2')
        restored=c.decode(json.loads(json.dumps(packed)))
        self.assertEqual(json.dumps(restored),json.dumps(original))
        self.assertIs(type(original['coordinates']),tuple)

    def test_malformed_json_reference_types_are_validation_errors(self):
        from backend import checkpoint_codec as c
        for kind in ('digest','path','part','last','size'):
            packed=c.encode(self.source());row=packed['definition_refs'][0]
            if kind=='digest':row['digest']=[]
            elif kind=='path':row['path']='not a path'
            elif kind=='part':row['path']=[False,'definition']
            elif kind=='last':row['path']=[[]]
            else:packed['expanded_bytes']=True
            with self.subTest(kind=kind),self.assertRaises(ValueError):c.decode(packed)

    def test_all45_frozen_catalogue_versions_retain_exact_ordered_data(self):
        from backend import checkpoint_codec as c
        from gentactix import historical_initial
        count=0;catalogue=historical_initial.catalog()
        for row in catalogue:
            for path in sorted((Path('data/historical_initial')/row['profile_id']).glob('*.json')):
                source=json.loads(path.read_text());world=dict(mission=dict(definition=source))
                original=dict(war_state=world,last_war_state=copy.deepcopy(world))
                with self.subTest(profile=row['profile_id'],version=path.stem):
                    restored=c.decode(json.loads(json.dumps(c.encode(original))))
                    self.assertEqual(json.dumps(restored),json.dumps(original));count+=1
        self.assertEqual(len(catalogue),45);self.assertGreaterEqual(count,57)

    def test_store_writes_compact_and_restores_complete_session_and_hashes(self):
        from backend import session_store,checkpoint_codec as c
        from gentactix import missions
        current=fixture_session();saved=copy.deepcopy(current)
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':folder}):
            session_store.save(current);path=Path(folder)/(current['id']+'.json')
            document=json.loads(path.read_text());self.assertEqual(document['format'],'gentactix-session-v2')
            self.assertEqual(c.decode(document),session_store.serializable(current))
            restored,errors=session_store.load_all();self.assertFalse(errors)
            self.assertEqual(session_store.serializable(restored[current['id']]),session_store.serializable(current))
            self.assertEqual(missions.digest(restored[current['id']]['war_state']),missions.digest(current['war_state']))
        self.assertEqual(current,saved)

    def test_unchanged_legacy_checkpoint_is_not_reformatted_or_migrated(self):
        from backend import session_store
        current=fixture_session();current.pop('cancel_requested',None)
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':folder}):
            path=Path(folder)/(current['id']+'.json')
            raw=json.dumps(dict(format='gentactix-session-v1',session=session_store.serializable(current)),ensure_ascii=False,indent=3)+'\n'
            path.write_text(raw);stamp=path.stat().st_mtime_ns
            restored,errors=session_store.load_all();self.assertFalse(errors)
            session_store.save(restored[current['id']])
            self.assertEqual(path.read_text(),raw);self.assertEqual(path.stat().st_mtime_ns,stamp)
            restored[current['id']]['history'].append('仅测试用户明确修改后的保存')
            session_store.save(restored[current['id']]);self.assertEqual(json.loads(path.read_text())['format'],'gentactix-session-v2')

    def test_unreadable_existing_checkpoint_is_preserved_on_save(self):
        from backend import session_store
        current=fixture_session()
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':folder}):
            path=Path(folder)/(current['id']+'.json');path.write_text('original invalid data')
            with self.assertRaises(ValueError):session_store.save(current)
            self.assertEqual(path.read_text(),'original invalid data')

    def test_verified_unchanged_file_does_not_require_reexpanding_previous_state(self):
        from backend import session_store,checkpoint_codec as c
        current=fixture_session()
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':folder}):
            session_store.save(current)
            with patch.object(c,'decode_checkpoint_text',side_effect=AssertionError('Do not re-expand an unchanged verified file')):
                session_store.save(current)
                current['history'].append('storage-only changed fixture')
                session_store.save(current)
            restored,errors=session_store.load_all();self.assertFalse(errors)
            self.assertEqual(restored[current['id']]['history'],current['history'])

    def test_external_file_change_invalidates_the_persistence_fingerprint(self):
        from backend import session_store
        current=fixture_session()
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':folder}):
            session_store.save(current);path=Path(folder)/(current['id']+'.json');stamp=path.stat()
            bad=b'x'*stamp.st_size;path.write_bytes(bad)
            os.utime(path,ns=(stamp.st_atime_ns,stamp.st_mtime_ns+1000000))
            with self.assertRaises(ValueError):session_store.save(current)
            self.assertEqual(path.read_bytes(),bad)

    def test_failed_replace_keeps_previous_checkpoint_and_removes_temporary(self):
        from backend import session_store
        current=fixture_session()
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':folder}):
            session_store.save(current);path=Path(folder)/(current['id']+'.json');raw=path.read_bytes()
            current['history'].append('changed')
            with patch('backend.session_store.os.replace',side_effect=OSError('fixture disk failure')):
                with self.assertRaises(OSError):session_store.save(current)
            self.assertEqual(path.read_bytes(),raw);self.assertFalse(path.with_suffix('.tmp').exists())

    def test_compact_document_uses_same_import_and_preview_validator(self):
        from backend import checkpoint_codec as c,main
        from fastapi.testclient import TestClient
        current=fixture_session();document=c.encode(main.session_store.serializable(current))
        self.assertEqual(main._prepare_import(document)['war_state'],current['war_state'])
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'GENTACTIX_SESSION_DIR':folder}),patch.dict(main._SESSIONS,{},clear=True):
            client = TestClient(main.app)
            with patch.object(c, 'decode', side_effect=AssertionError('parsed text should not be cloned on decode')):
                response=client.post('/api/sessions/import/preview',json=dict(document_json=json.dumps(document)))
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['unit_count'],22)
            damaged = {**document, 'session_digest': 'f' * 64}
            rejected = client.post('/api/sessions/import/preview', json={'document_json': json.dumps(damaged)})
            self.assertEqual(rejected.status_code, 422)
            self.assertFalse(main._SESSIONS);self.assertFalse(list(Path(folder).iterdir()))

    def test_raw_import_limit_measures_utf8_bytes_for_each_file(self):
        from backend import main
        from fastapi.testclient import TestClient

        limit = 32
        small_primary = json.dumps({}, ensure_ascii=False)
        over_limit = json.dumps({'正文': '汉' * 12}, ensure_ascii=False)
        self.assertLess(len(over_limit), limit)
        self.assertGreater(len(over_limit.encode('utf-8')), limit)
        with patch.object(main, '_IMPORT_TEXT_LIMIT', limit):
            for payload in ({'document_json': over_limit},
                            {'document_json': small_primary, 'snapshot_json': over_limit}):
                response = TestClient(main.app).post('/api/sessions/import/preview', json=payload)
                self.assertEqual(response.status_code, 422)
                self.assertIn('64 MiB以内', response.json()['detail'])

    def test_import_disk_failure_explains_retry_and_does_not_register_the_session(self):
        from backend import checkpoint_codec as codec, main, session_store
        from fastapi.testclient import TestClient

        fixture = fixture_session()
        payload = {'document_json': codec._wire(codec.encode(session_store.serializable(fixture))).decode('utf-8')}
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'GENTACTIX_SESSION_DIR': folder}), \
                patch.dict(main._SESSIONS, {}, clear=True):
            client = TestClient(main.app)
            with patch.object(session_store.os, 'replace', side_effect=OSError('fixture disk failure')):
                rejected = client.post('/api/sessions/import', json=payload)
            self.assertEqual(rejected.status_code, 500)
            self.assertIn('导入未完成', rejected.json()['detail'])
            self.assertEqual(client.get('/api/sessions').json()['sessions'], [])
            # A per-archive lock inode may outlive the attempt. It is not a
            # committed checkpoint or an uncleaned temporary file.
            self.assertEqual(set(Path(folder).iterdir()) - {Path(folder) / '.archive-locks'}, set())
            retry = client.post('/api/sessions/import', json=payload)
            self.assertEqual(retry.status_code, 200, retry.text)
            self.assertEqual(retry.json()['session_id'], fixture['id'])

    def test_fixed_archive_download_matches_existing_encoder_without_cloning(self):
        from backend import checkpoint_codec as codec, main, session_store
        from fastapi.testclient import TestClient

        stable = self.source()
        stable.update(history_source_only=True, turn_count=5, active_observer=object(),
                      history=['固定史料阅读夹具'], cancel_requested=False)
        portable = session_store.serializable(stable)
        expected = codec._wire(codec.encode(portable))
        with patch.dict(main._SESSIONS, {stable['id']: stable}, clear=True), \
                patch.object(codec.copy, 'deepcopy', side_effect=AssertionError('stable archive should serialize without a copy')):
            response = TestClient(main.app).get('/api/sessions/' + stable['id'] + '/export?compact=true')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.content, expected)
        self.assertNotIn('active_observer', response.json()['session'])
        self.assertEqual(session_store.serializable(stable), portable)

    def test_long_download_compiles_shared_source_once_per_call_and_keeps_wire(self):
        from backend import checkpoint_codec as codec
        stable = self._capture_fixture()
        pinned = stable['source_replay_snapshot']
        expected = codec._wire(codec.encode(stable))
        with patch.object(codec,'_wire',wraps=codec._wire) as encoded:
            downloaded = codec.encode_archive_download(stable)
        self.assertEqual(downloaded, expected)
        # Both shared blocks are encoded once for the original digest. Only
        # historical_initial is also a repeated definition in the V2 schema.
        calls = lambda source: sum(call.args[0] is source for call in encoded.call_args_list)
        self.assertEqual(calls(pinned['pack']), 1)
        self.assertEqual(calls(pinned['initial']), 2)
        refs = json.loads(downloaded)['definition_refs']
        self.assertGreater(sum(ref['path'][-1]=='historical_initial' for ref in refs), 1)
        pinned['pack']['values'].append('另一次独立下载')
        updated = codec.encode_archive_download(stable)
        self.assertNotEqual(updated, downloaded)
        self.assertEqual(updated, codec._wire(codec.encode(stable)))
        self.assertEqual(codec._wire(codec.decode_checkpoint_text(updated)), codec._wire(stable))

    def test_expanded_reader_keeps_exact_indentation_in_detached_and_public_trees(self):
        from backend import checkpoint_codec as codec, session_store
        stable = self._capture_fixture()
        pack = stable['source_replay_snapshot']['pack']
        pack.update(note='文本含换行\n\t与引号"及斜线\\', newline='\u2028')
        world = stable['war_state']
        detached = dict(reversed(tuple(pack.items())))
        stable['last_war_state'] = {'history_replay':{'source_snapshot':detached}}
        document = dict(format=codec.V1,session=session_store.serializable(stable),
                        war_state=world,trajectory=stable['trajectory'],extra=(world,{'references':[world]}))
        expected = json.dumps(document,ensure_ascii=False,indent=4).encode('utf-8')
        with patch.object(codec.json,'dumps',wraps=json.dumps) as encode:
            wire = codec.encode_expanded_archive_download(document,stable['source_replay_snapshot'])
        self.assertEqual(wire,expected)
        self.assertEqual(sum(call.args[0] is pack for call in encode.call_args_list),1)
        self.assertFalse(any(call.args[0] is document for call in encode.call_args_list))
        self.assertIs(stable['last_war_state']['history_replay']['source_snapshot'],detached)

    def test_expanded_reader_preserves_literal_slots_in_ordinary_text_or_keys(self):
        from backend import checkpoint_codec as codec, session_store
        stable = self._capture_fixture()
        pinned = stable['source_replay_snapshot']
        literal = '__gentactix_expanded_source_0_3__'
        for colliding in (literal,{literal:'ordinary key'},f'escaped "{literal}"'):
            with self.subTest(colliding=colliding):
                document = dict(format=codec.V1,session=session_store.serializable(stable),
                                trajectory=stable['trajectory'],comment=colliding)
                expected = json.dumps(document,ensure_ascii=False,indent=4).encode('utf-8')
                wire = codec.encode_expanded_archive_download(document,pinned)
                self.assertEqual(wire,expected)
                self.assertEqual(json.loads(wire)['comment'],colliding)

    def test_default_export_remains_expanded_and_compact_option_is_complete(self):
        from backend import checkpoint_codec as c,main
        from fastapi.testclient import TestClient
        current=fixture_session();before=copy.deepcopy(current)
        with patch.dict(main._SESSIONS,{current['id']:current},clear=True):
            client=TestClient(main.app);base='/api/sessions/'+current['id']+'/export'
            expanded=client.get(base);compact=client.get(base+'?compact=true')
            self.assertEqual(expanded.status_code,200);self.assertEqual(compact.status_code,200)
            self.assertEqual(expanded.json()['format'],'gentactix-session-v1')
            self.assertEqual(compact.json()['format'],'gentactix-session-v2')
            self.assertEqual(c.decode(compact.json()),expanded.json()['session'])
            self.assertLess(len(compact.content),len(expanded.content))
            self.assertEqual(current,before)


if __name__=='__main__':unittest.main()
