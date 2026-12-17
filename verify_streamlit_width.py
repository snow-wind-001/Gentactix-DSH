"""Render the legacy app's width settings with the installed Streamlit version."""

import ast
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import streamlit
from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parent


class StreamlitWidthTests(unittest.TestCase):
    def test_app_landing_page_renders(self):
        with patch('gentactix.engine.get_client', side_effect=AssertionError('Startup called the model')) as model:
            app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=45).run()
            model.assert_not_called()
        self.assertFalse(app.exception, [item.message for item in app.exception])
        self.assertTrue(any('GenTactix' in item.value for item in app.title))

    def test_full_width_widgets_render(self):
        expected_version = os.environ.get('GENTACTIX_QA_STREAMLIT_VERSION')
        if expected_version:
            self.assertEqual(streamlit.__version__, expected_version)
        source = (ROOT / 'app.py').read_text(encoding='utf-8')
        needed = {'_streamlit_version_tuple', '_stretch_kwargs', '_render_full_width_dataframe'}
        parts = [ast.get_source_segment(source, node) for node in ast.parse(source).body
                 if isinstance(node, ast.FunctionDef) and node.name in needed]
        self.assertEqual(len(parts), len(needed))
        logo = repr(str(ROOT / 'frontend/public/icons/gentactix.png'))
        program = '\n\n'.join(['import streamlit as st', *parts, f'''\
st.sidebar.image({logo}, **_stretch_kwargs(st.sidebar.image))
st.image({logo}, **_stretch_kwargs(st.image))
_render_full_width_dataframe([{{'公开资料': '课堂记录'}}])
st.button('普通按钮', **_stretch_kwargs(st.button))
st.download_button('下载示例', b'text', **_stretch_kwargs(st.download_button))
st.write('显示完成')
'''])
        with TemporaryDirectory() as temporary:
            script = Path(temporary) / 'width-test.py'
            script.write_text(program, encoding='utf-8')
            app = AppTest.from_file(str(script)).run()
            self.assertFalse(app.exception, [item.message for item in app.exception])
            self.assertEqual(len(app.dataframe), 1)
            self.assertEqual(len(app.button), 1)
            self.assertEqual(len(app.get('download_button')), 1)
            self.assertTrue(any(item.value == '显示完成' for item in app.markdown))


if __name__ == '__main__':
    unittest.main(verbosity=2)
