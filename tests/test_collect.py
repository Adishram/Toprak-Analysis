import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from urllib.error import HTTPError
from pypdf import PdfWriter

import collect


def pdf_bytes():
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class Response(io.BytesIO):
    status = 200
    def geturl(self):
        return 'https://example.org/report.pdf'


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.row = dict(zip(collect.FIELDS, ['sample','worldsbk','2025','Balaton','race2',
            'complete_packet','official','located_link','https://example.org/report.pdf','Balaton']))

    def test_html_is_not_saved_as_pdf(self):
        with patch('collect.urlopen', return_value=Response(b'<html>Access denied</html>')):
            result = collect.collect_one(self.row, self.root)
        self.assertEqual(result['status'], 'failed')
        self.assertFalse((self.root / 'raw').exists())

    def test_truncated_pdf_rejected(self):
        with patch('collect.urlopen', return_value=Response(b'%PDF-1.4 broken')):
            with self.assertRaises(ValueError):
                collect.fetch_pdf(self.row['source_url'])

    def test_wrong_race_session_requires_review(self):
        page = Mock()
        page.extract_text.return_value = 'WorldSBK Balaton 2025 Results Race 1'
        with patch('pypdf.PdfReader', return_value=Mock(pages=[page])):
            _, identity, _ = collect.inspect_pdf(b'unused', self.row)
        self.assertEqual(identity, 'review: Race 2')
        page.extract_text.return_value = 'WorldSBK Balaton 2025 Results Race 2'
        with patch('pypdf.PdfReader', return_value=Mock(pages=[page])):
            _, identity, _ = collect.inspect_pdf(b'unused', self.row)
        self.assertEqual(identity, 'pass')

    def test_404_is_logged_without_retry(self):
        with patch('collect.urlopen', side_effect=HTTPError(self.row['source_url'],404,'Not found',{},None)) as request:
            result = collect.collect_one(self.row, self.root)
        collect.append_log(self.root, result)
        self.assertEqual(request.call_count, 1)
        self.assertEqual(result['http_status'], 404)
        with (self.root / 'sources.csv').open() as f:
            self.assertEqual(list(csv.DictReader(f))[0]['status'], 'http_error')

    def test_motogp_grand_prix_session_not_sprint(self):
        row = dict(self.row, series='motogp', season='2026')
        page = Mock()
        page.extract_text.return_value = 'MotoGP 2026 Balaton GRAND PRIX\nCHRONOLOGICAL ANAL YSIS OF PERFORMANCES'
        with patch('pypdf.PdfReader', return_value=Mock(pages=[page])):
            self.assertEqual(collect.inspect_pdf(b'unused', row)[1], 'pass')
        page.extract_text.return_value = 'MotoGP 2026 GRAND PRIX OF HUNGARY\nBalaton SPRINT\nCHRONOLOGICAL ANAL YSIS OF PERFORMANCES'
        with patch('pypdf.PdfReader', return_value=Mock(pages=[page])):
            self.assertIn('review:', collect.inspect_pdf(b'unused', row)[1])
        page.extract_text.return_value = 'MotoGP 2026 Balaton GRAND PRIX PART 1\nCHRONOLOGICAL ANAL YSIS OF PERFORMANCES'
        with patch('pypdf.PdfReader', return_value=Mock(pages=[page])):
            self.assertIn('multipart race (Part 1)', collect.inspect_pdf(b'unused', row)[1])

    def test_resume_preserves_retrieval_and_detects_tampering(self):
        with patch('collect.fetch_pdf', return_value=(pdf_bytes(), self.row['source_url'],200)):
            first = collect.collect_one(self.row, self.root)
        self.assertEqual(first['status'], 'downloaded')
        self.assertTrue(first['identity_check'].startswith('review:'))
        collect.append_log(self.root, first)
        with patch('collect.fetch_pdf') as request:
            second = collect.collect_one(self.row, self.root)
            request.assert_not_called()
        self.assertEqual(second['status'], 'cached')
        self.assertEqual(first['retrieved_at_utc'], second['retrieved_at_utc'])
        path = self.root / first['filename']
        path.chmod(0o644)
        path.write_bytes(b'changed')
        self.assertEqual(collect.collect_one(self.row, self.root)['status'], 'integrity_error')

    def test_refresh_archives_revision(self):
        original = pdf_bytes()
        with patch('collect.fetch_pdf', return_value=(original,self.row['source_url'],200)):
            first = collect.collect_one(self.row, self.root)
        collect.append_log(self.root, first)
        # A different valid byte representation of the same blank PDF.
        revised = original + b'\n'
        with patch('collect.fetch_pdf', return_value=(revised,self.row['source_url'],200)):
            second = collect.collect_one(self.row, self.root, refresh=True)
        self.assertNotEqual(first['filename'], second['filename'])
        self.assertEqual((self.root / first['filename']).read_bytes(), original)
        self.assertEqual((self.root / second['filename']).read_bytes(), revised)

    def test_status_retains_unattempted_and_prior_series(self):
        result = {key: '' for key in collect.LOG_FIELDS}
        result.update(self.row, status='http_error', http_status=404)
        collect.append_log(self.root, result)
        other = dict(self.row, source_id='second')
        collect.write_status(self.root, [self.row, other])
        text = (self.root / 'collection-status.md').read_text()
        self.assertIn('sample | race2 | http_error', text)
        self.assertIn('second | race2 | not_attempted', text)


if __name__ == '__main__':
    unittest.main()
