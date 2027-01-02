"""Round-trip small DOCX uploads through the web form without cloud credentials."""
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from docx import Document
from docx.oxml.ns import qn
from lxml import html

with (
    patch('google.cloud.tasks.CloudTasksClient'),
    patch('google.auth.default', return_value=(None, 'test')),
):
    import main


def add_run(paragraph, font, text):
    run = paragraph.add_run(text)
    run.font.name = font
    run.element.rPr.rFonts.set(qn('w:cs'), font)


class OnlineFontTests(TestCase):
    def setUp(self):
        self.client = main.app.test_client()

    def upload(self, doc, lang, choices, zipped=False):
        stream = BytesIO()
        doc.save(stream)
        stream.seek(0)
        data = {'lang': lang, 'ConvertToUnicode': 'Convert to Unicode',
                'file': (stream, 'sample.docx')}
        for source, target in choices.items():
            data['font_selected_' + source] = target
        if zipped:
            data['folder_output'] = 'on'

        # No progress thread or language identification needed for these uploads.
        with (
            patch.object(main.ExportingThread, 'start'),
            patch.dict(main.exporting_threads),
            patch.object(main, 'ProgressClass'),
            patch.object(main, 'findDocFonts', return_value=({}, {}, {})),
        ):
            response = self.client.post('/uploader/?lang=' + lang, data=data)
        self.assertEqual(response.status_code, 200)
        result = BytesIO(response.data)
        if zipped:
            with ZipFile(result) as archive:
                info = archive.read('sample_info.txt').decode()
                for source, target in choices.items():
                    self.assertIn(f'{source} -> {target}', info)
                result = BytesIO(archive.read('sample_Unicode.docx'))
        return Document(result)

    def assert_run(self, run, text, font):
        self.assertEqual(run.text, text)
        self.assertEqual(run.font.name, font)
        for slot in ('w:cs', 'w:hAnsi'):
            self.assertEqual(run.element.rPr.rFonts.get(qn(slot)), font)

    def test_form_offers_replacements_for_both_ahom_fonts(self):
        page = html.fromstring(self.client.get('/uploadlang/?lang=aho').data)
        for source in ('Ahom', 'Ahom Manuscript'):
            values = page.xpath('//select[@name=$name]/option/@value',
                                name='font_selected_' + source)
            self.assertEqual(values[:1], ['Noto Serif Ahom'])
            self.assertIn('AhomUnicode', values)

    def test_ahom_choices_in_zip(self):
        doc = Document()
        p = doc.add_paragraph()
        add_run(p, 'Ahom', 'k')
        add_run(p, 'Ahom Manuscript', 'k')
        result = self.upload(doc, 'aho', {'Ahom': 'AhomUnicode',
                                          'Ahom Manuscript': 'Noto Serif Ahom'}, zipped=True)
        first, second = result.paragraphs[0].runs
        self.assert_run(first, '\U00011700', 'AhomUnicode')
        self.assert_run(second, '\U00011700', 'Noto Serif Ahom')

    def test_ahom_empty_and_punctuation_runs_with_inherited_size(self):
        doc = Document()
        add_run(doc.add_paragraph(), 'Ahom', '')
        add_run(doc.sections[0].footer.paragraphs[0], 'Ahom', '!')
        result = self.upload(doc, 'aho', {'Ahom': 'AhomUnicode'})
        self.assert_run(result.paragraphs[0].runs[0], '', 'AhomUnicode')
        run = result.sections[0].footer.paragraphs[0].runs[0]
        self.assert_run(run, '!', 'AhomUnicode')
        self.assertIsNone(run.font.size)

    def test_mixed_lepcha_fonts_and_unrelated_text(self):
        doc = Document()
        p = doc.add_paragraph()
        add_run(p, 'Shipmoo Lepcha', 'A')
        add_run(p, 'JG Lepcha', 'A')
        add_run(p, 'Calibri', 'A')
        result = self.upload(doc, 'lep', {'Shipmoo Lepcha': 'Dawa Lepcha',
                                          'JG Lepcha': 'Mingzat'})
        first, second, other = result.paragraphs[0].runs
        self.assert_run(first, '\u1c00', 'Dawa Lepcha')
        self.assert_run(second, '\u1c23', 'Mingzat')
        self.assert_run(other, 'A', 'Calibri')

    def test_lepcha_table_and_header(self):
        doc = Document()
        add_run(doc.add_table(1, 1).cell(0, 0).paragraphs[0], 'Munsalong', 'A')
        add_run(doc.sections[0].header.paragraphs[0], 'Shipmoo Lepcha', 'A')
        result = self.upload(doc, 'lep', {'Munsalong': 'Mingzat',
                                          'Shipmoo Lepcha': 'Dawa Lepcha'})
        self.assert_run(result.tables[0].cell(0, 0).paragraphs[0].runs[0], '\u1c00', 'Mingzat')
        self.assert_run(result.sections[0].header.paragraphs[0].runs[0], '\u1c00', 'Dawa Lepcha')

    def test_missing_selection_does_not_reuse_previous_upload(self):
        doc = Document()
        add_run(doc.add_paragraph(), 'Shipmoo Lepcha', 'A')
        self.upload(doc, 'lep', {'Shipmoo Lepcha': 'Dawa Lepcha'})
        result = self.upload(doc, 'lep', {})
        self.assert_run(result.paragraphs[0].runs[0], '\u1c00', 'Mingzat')
