import unittest
from unittest.mock import patch, MagicMock
import requests
from travel_agent import visa_sources as v

class VisaSourceTests(unittest.TestCase):
    def test_registry(self):
        r = v.discover('法国')
        self.assertEqual(r['status'], 'ok')
        self.assertEqual(len(r['data']['candidates']), 3)
        self.assertFalse(r['verified'])
        self.assertEqual(r['sources'], [])
        self.assertEqual(v.discover('德国')['status'], 'unsupported')

    def test_whitelist(self):
        for url in ['https://france-visas.gouv.fr.evil.test/a','http://france-visas.gouv.fr/a','https://user@france-visas.gouv.fr/a','https://france-visas.gouv.fr:123/a','https://france-visas.gouv.fr/a?x=1']:
            self.assertFalse(v.allowed(url))
        self.assertTrue(v.allowed(v.SOURCES['france_china']['url']))

    def test_source_aliases_are_exact(self):
        overview = v.SOURCES['eu_schengen']['url']
        self.assertEqual(v.normalize_source_url(overview + '?prefLang=en'),
                         (overview, 'eu_overview_english_preference'))
        self.assertEqual(v.normalize_source_url(v.CHINA_ANNEX_URL + '#page=2'),
                         (v.CHINA_ANNEX_URL, 'china_annex_page_fragment'))
        rejected = {
            overview + '?prefLang=fr': 'query',
            overview + '?prefLang=en&sid=private': 'query',
            overview + '?prefLang=en&prefLang=en': 'query',
            overview + '?prefLang=%65n': 'query',
            overview + '?prefLang=en#part': 'query',
            overview + '/other?prefLang=en': 'query',
            v.CHINA_ANNEX_URL + '#page=6': 'fragment',
            v.CHINA_ANNEX_URL + '#page=2&other=private': 'fragment',
            'https://france-visas.gouv.fr/en/chine?prefLang=en': 'query',
            'https://home-affairs.ec.europa.eu.evil.test/a?prefLang=en': 'host_not_allowed',
            'https://user@home-affairs.ec.europa.eu/a?prefLang=en': 'userinfo',
        }
        for url, reason in rejected.items():
            self.assertEqual(v.normalize_source_url(url), (url, None))
            self.assertEqual(v.url_rejection_reason(url), reason)

    @patch.object(v.requests, 'Session')
    def test_fetch_uses_canonical_source_but_does_not_normalize_redirects(self, session):
        overview = v.SOURCES['eu_schengen']['url']
        alias = overview + '?prefLang=en'
        self.response(session, body=('<main>' + 'Example evidence only. '*30 + '</main>').encode())
        get = session.return_value.__enter__.return_value.get
        result = v.fetch_url(alias)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['sources'][0]['url_normalization'], 'eu_overview_english_preference')
        self.assertEqual(get.call_args.args[0], overview)
        get.reset_mock()
        self.response(session, status=302, headers={'Location': alias})
        result = v.fetch_url(overview)
        self.assertEqual(result['status'], 'blocked_redirect')
        self.assertEqual(result['data']['url_rejection_reason'], 'query')
        get.assert_called_once()

    def test_unknown_id_no_network(self):
        with patch.object(v.requests, 'Session') as session:
            self.assertEqual(v.fetch('https://evil.test')['status'], 'invalid_source')
            session.assert_not_called()

    def response(self, session, status=200, headers=None, body=b''):
        resp = session.return_value.__enter__.return_value.get.return_value.__enter__.return_value
        resp.status_code = status
        resp.headers = headers or {'Content-Type': 'text/html; charset=utf-8'}
        resp.encoding = 'utf-8'
        resp.iter_content.return_value = [body]
        return resp

    @patch.object(v.requests, 'Session')
    def test_fetch_success(self, session):
        body = ('<html><nav>ignore me</nav><main><p>' + 'Example evidence only. '*30 + '</p></main></html>').encode()
        self.response(session, body=body)
        result = v.fetch('eu_schengen')
        self.assertEqual(result['status'], 'ok')
        self.assertFalse(result['verified'])
        self.assertTrue(result['data']['source_identity_checked'])
        self.assertIn('retrieved_at', result['sources'][0])
        self.assertNotIn('ignore me', result['data']['text'])

    @patch.object(v.requests, 'Session')
    def test_redirect_blocked(self, session):
        self.response(session, status=302, headers={'Location': 'https://evil.test/'})
        self.assertEqual(v.fetch('eu_schengen')['status'], 'blocked_redirect')
        self.assertEqual(session.return_value.__enter__.return_value.get.call_count, 1)

    @patch.object(v.requests, 'Session')
    def test_redirect_malformed(self, session):
        self.response(session, status=302, headers={'Location': 'https://[invalid/a'})
        self.assertEqual(v.fetch('eu_schengen')['status'], 'blocked_redirect')
        self.assertEqual(session.return_value.__enter__.return_value.get.call_count, 1)

    @patch.object(v.requests, 'Session')
    def test_http_error(self, session):
        self.response(session, status=403)
        result = v.fetch('eu_schengen')
        self.assertEqual(result['status'], 'http_error')
        self.assertEqual(result['data']['http_status'], 403)

    @patch.object(v.requests, 'Session')
    def test_timeout(self, session):
        session.return_value.__enter__.return_value.get.side_effect = requests.exceptions.Timeout()
        self.assertEqual(v.fetch('eu_schengen')['status'], 'timeout')

    @patch.object(v.requests, 'Session')
    def test_no_content(self, session):
        self.response(session, body=b'<html><main>tiny</main></html>')
        self.assertEqual(v.fetch('eu_schengen')['status'], 'no_content')

    @patch('pypdf.PdfReader')
    def test_china_annex_reads_only_general_and_tourism(self, reader):
        pages = [MagicMock() for _ in range(5)]
        reader.return_value.is_encrypted = False
        reader.return_value.pages = pages
        pages[0].extract_text.return_value = 'European Commission C(2024) 6135'
        pages[1].extract_text.return_value = (
            'List of supporting documents to be submitted by applicants in China for short-stay visas '
            '1. General requirements irrespective of the purpose of travel '
            + 'Financial evidence and proof of residence. ' * 4
        )
        pages[2].extract_text.return_value = (
            'a. Individual tourism Flight reservation: round-trip reservation '
            'b. Business visit or short professional training Confidential fixture'
        )
        text = v.extract_china_annex(b'%PDF-fixture')
        self.assertIn('round-trip reservation', text)
        self.assertNotIn('Confidential fixture', text)
        pages[0].extract_text.return_value = 'Different decision'
        self.assertIsNone(v.extract_china_annex(b'%PDF-fixture'))

    @patch.object(v.requests, 'Session')
    def test_china_annex_redirect_is_not_followed(self, session):
        self.response(session, status=302, headers={'Location': v.SOURCES['eu_schengen']['url']})
        self.assertEqual(v.fetch_url(v.CHINA_ANNEX_URL)['status'], 'blocked_redirect')
        self.assertEqual(session.return_value.__enter__.return_value.get.call_count, 1)

    @patch.object(v.requests, 'Session')
    def test_large_body(self, session):
        self.response(session, body=b'x'*(v.MAX_BYTES+1))
        self.assertEqual(v.fetch('eu_schengen')['status'], 'too_large')
