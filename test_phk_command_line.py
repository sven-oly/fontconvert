import shutil
import tempfile
import unittest
from pathlib import Path

from docx import Document

import command_line


class PhakeCommandLineTests(unittest.TestCase):
    def test_converts_table_with_inherited_fonts(self):
        fixture = Path(__file__).parent / 'test_data' / 'phk_docx' / 'PHK_test_1031_103c.docx'
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / fixture.name
            shutil.copyfile(fixture, source)
            command_line.convertThisDoc('phk', str(source))
            output = Document(source.with_name(source.stem + '_Unicode.docx'))

        table = output.tables[0]
        label = table.cell(0, 0).paragraphs[0].runs[0]
        self.assertEqual(label.text, 'Text number')
        self.assertIsNone(label.font.name)
        expected = command_line.converters['phk'].convertText('e[pa', input_font='Phake Script')
        self.assertNotEqual(expected, 'e[pa')
        self.assertIn(expected, table.cell(4, 1).text)

    def test_matching_table_font_gets_the_same_formatting_as_body_text(self):
        doc = Document()
        body = doc.add_paragraph().add_run('body')
        cell = doc.add_table(rows=1, cols=1).cell(0, 0)
        entry = cell.paragraphs[0].add_run('entry')
        body.font.name = entry.font.name = 'PhakeRamayanaUnicode'

        command_line.checkComplex('phk', None, document=doc)

        self.assertTrue(body.font.complex_script)
        self.assertTrue(entry.font.complex_script)
        self.assertEqual(entry.font.name, body.font.name)
