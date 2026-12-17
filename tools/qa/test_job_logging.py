"""Host-side logging tests with empty inputs, injected process statuses and temporary files."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tracemalloc
import unittest
from unittest.mock import patch

from backend import afsim_world as world, harness_engine
from tools.afsim import launch


class JobLoggingTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.logs = self.root/'state'
        self.logs.mkdir()
        self.jobs = self.root/'workspace'/'jobs'
        self.scene = world.compile_scene({}, [], 1)
        self.assertEqual(self.scene['entities'],{})
        self.paths = {'state':self.logs,'workspace':self.jobs.parent}
        layout = patch.object(launch,'layout',return_value=self.paths)
        layout.start()
        self.addCleanup(layout.stop)

    def failure(self, code=124, **extra):
        record = dict(status='failed',returncode=code,**extra)

        def dispatch(_tool,args):
            if args.get('action')=='status':
                return {'dispatch_id':'status','payload':record}
            return {'dispatch_id':'fixture','payload':{'process_id':'clock'}}

        with patch.object(harness_engine,'afsim_call',side_effect=dispatch), self.assertRaises(RuntimeError) as error:
            world.run_scene({},self.scene)
        job, = self.jobs.iterdir()
        report = json.loads((job/'failure.json').read_text())
        self.assertFalse((job/'result.json').exists())
        self.assertEqual(report['returncode'],code)
        self.assertIn(report['diagnostic'],str(error.exception))
        return report['diagnostic']

    def test_cancel_before_start_does_not_allocate_a_job(self):
        with patch.object(harness_engine,'afsim_call',side_effect=AssertionError('unexpected process')):
            with self.assertRaisesRegex(RuntimeError,'取消'):
                world.run_scene({}, self.scene, cancel_check=lambda: True)
        self.assertFalse(self.jobs.exists())

    def test_cancel_during_file_preparation_never_starts_a_process(self):
        def cancelled():
            return self.jobs.exists() and any(self.jobs.glob('*/entities.json'))

        with patch.object(harness_engine,'afsim_call',side_effect=AssertionError('unexpected process')):
            with self.assertRaisesRegex(RuntimeError,'取消'):
                world.run_scene({},self.scene,cancel_check=cancelled)
        self.assertFalse(list(self.jobs.iterdir()))

    def test_failed_staging_does_not_remove_previous_evidence(self):
        prior = self.jobs/'prior'
        prior.mkdir(parents=True)
        sentinel = prior/'events.evt'
        sentinel.write_bytes(b'already archived')
        original = Path.write_text

        def full(path, data, **kwargs):
            if path.name == 'entities.json':
                path.write_bytes(b'partial')
                raise OSError('out of space')
            return original(path, data, **kwargs)

        with patch.object(Path,'write_text',full), patch.object(harness_engine,'afsim_call') as dispatch:
            with self.assertRaisesRegex(OSError,'out of space'):
                world.run_scene({}, self.scene)
            dispatch.assert_not_called()
        self.assertEqual(list(self.jobs.iterdir()),[prior])
        self.assertEqual(sentinel.read_bytes(),b'already archived')

    def test_timeout_at_stderr_tail_is_not_hidden_by_startup_messages(self):
        err = self.logs/'stderr'
        err.write_bytes(b'ordinary warning\n'+b'X'*200000+b'\n'+'AFSIM 命令行运行超时；本次运行未被标记为成功。'.encode())
        self.assertIn('超时',self.failure(stderr_path=str(err)))

    def test_exit_124_is_explained_even_without_stderr(self):
        self.assertIn('超时',self.failure())

    def test_large_failure_log_is_not_loaded_whole(self):
        log = self.logs/'stdout'
        with log.open('wb') as stream:
            stream.seek(8*1024*1024)
            stream.write(b'\nERROR: failed to save\n')
        tracemalloc.start()
        try:
            message = self.failure(1,stdout_path=str(log))
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertIn('failed to save',message)
        self.assertLess(peak,2*1024*1024)
        print('8 MiB failure log peak traced bytes',peak,flush=True)

    def test_diagnostics_do_not_read_unrelated_file(self):
        outside = self.root/'outside'
        outside.write_text('unrelated external text')
        link = self.logs/'stderr'
        link.symlink_to(outside)
        self.assertNotIn('unrelated',self.failure(1,stderr_path=str(link)))

    def test_unreadable_stdout_cannot_hide_stderr(self):
        out = self.logs/'stdout'
        out.write_text('stub')
        err = self.logs/'stderr'
        err.write_text('storage error')
        original = Path.open

        def guarded(path,*args,**kwargs):
            if path==out:
                raise PermissionError('unavailable')
            return original(path,*args,**kwargs)

        with patch.object(Path,'open',guarded):
            self.assertIn('storage error',self.failure(1,stdout_path=str(out),stderr_path=str(err)))

    def test_invalid_and_boundary_configurations_match_health_check(self):
        with patch.dict(os.environ,{}):
            os.environ.pop(launch.TIMEOUT_ENV,None)
            self.assertEqual(world.afsim_timeout_seconds(),120)
            for bad in ('', ' ', '-1', '0', 'NaN','inf','604800.01','invalid'):
                os.environ[launch.TIMEOUT_ENV] = bad
                with self.subTest(bad=bad):
                    with self.assertRaises(ValueError):
                        launch.configured_timeout_seconds()
                    self.assertTrue(world.afsim_timeout_status()['error'])
            for value in ('0.125','1801','604800'):
                os.environ[launch.TIMEOUT_ENV] = value
                self.assertEqual(world.afsim_timeout_status()['seconds'],float(value))
                self.assertEqual(launch.configured_timeout_seconds(),float(value))

    def test_extra_logging_requires_explicit_opt_in(self):
        for value in ('0','1','', 'false', 'unknown'):
            with self.subTest(value=value),patch.dict(os.environ,{world.EVENT_LOG_ENV:value}):
                script = world.compile_scene({},[],1)['script']
                self.assertEqual('events.evt' in script,value=='1')
                self.assertEqual('enable all' in script,value=='1')
                self.assertIn('log_file mission.log',script)
