import os
import unittest
from unittest.mock import patch
import requests
from travel_agent import web_search as w
from travel_agent import visa_sources as v

@patch.dict(os.environ, {"SEARCH_PROVIDER": "tavily"})
class WebSearchTests(unittest.TestCase):
    def mock_response(self, post, results=None, status=200):
        r = post.return_value.__enter__.return_value
        r.status_code = status
        r.content = b'fixture'
        r.json.return_value = {'results': results or []}
        return r

    @patch.dict(os.environ, {'TAVILY_API_KEY': ''})
    @patch.object(w.requests, 'post')
    def test_missing_key(self, post):
        self.assertEqual(w.search_web('French visa')['status'], 'missing_config')
        post.assert_not_called()

    @patch.dict(os.environ, {'TAVILY_API_KEY': 'fixture-key'})
    @patch.object(w.requests, 'post')
    def test_dynamic_result_and_filtering(self, post):
        new_url = 'https://www.france-visas.gouv.fr/en/fixture-new-page'
        self.assertNotIn(new_url, [i['url'] for i in v.SOURCES.values()])
        self.mock_response(post, [{'url': new_url, 'title': 'fixture', 'content': 'search excerpt'},
                                  {'url': 'https://www.france-visas.gouv.fr.fake.test/a'},
                                  {'url': 'http://www.france-visas.gouv.fr/a'},
                                  {'url': new_url}, {'url': None}])
        result = w.search_web('France tourism visa China')
        self.assertEqual(result['status'], 'ok')
        self.assertEqual([c['url'] for c in result['data']['candidates']], [new_url])
        self.assertFalse(result['verified'])
        self.assertEqual(result['sources'], [])
        self.assertFalse(result['data']['snippet_is_policy_evidence'])
        self.assertEqual(post.call_args.kwargs['json']['query'], 'France tourism visa China')
        self.assertFalse(post.call_args.kwargs['allow_redirects'])

    @patch.dict(os.environ, {'TAVILY_API_KEY': 'fixture-key'})
    @patch.object(w.requests, 'post')
    def test_no_results(self, post):
        self.mock_response(post, [{'url': 'https://example.com/a'}])
        self.assertEqual(w.search_web('France visa')['status'], 'no_results')

    @patch.dict(os.environ, {'TAVILY_API_KEY': 'fixture-key'})
    @patch.object(w.requests, 'post')
    def test_timeout(self, post):
        post.side_effect = requests.exceptions.Timeout()
        self.assertEqual(w.search_web('France visa')['status'], 'timeout')

    @patch.dict(os.environ, {'TAVILY_API_KEY': 'fixture-key'})
    @patch.object(w.requests, 'post')
    def test_http_error(self, post):
        self.mock_response(post, status=429)
        self.assertEqual(w.search_web('France visa')['status'], 'search_http_error')

    @patch.dict(os.environ, {'TAVILY_API_KEY': 'fixture-key'})
    @patch.object(w.requests, 'post')
    def test_invalid_json(self, post):
        r = self.mock_response(post)
        r.json.side_effect = ValueError('fixture invalid JSON')
        self.assertEqual(w.search_web('France visa')['status'], 'search_error')

    @patch.object(v.requests, 'Session')
    def test_fetch_new_url(self, session):
        url = 'https://home-affairs.ec.europa.eu/fixture-new-page'
        r = session.return_value.__enter__.return_value.get.return_value.__enter__.return_value
        r.status_code = 200
        r.headers = {'Content-Type': 'text/html'}
        r.iter_content.return_value = [('<main>'+'fixture evidence '*30+'</main>').encode()]
        result = v.fetch_url(url)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['sources'][0]['url'], url)
        self.assertFalse(result['verified'])
        self.assertIn('fixture evidence', result['data']['text'])

    @patch.object(v.requests, 'Session')
    def test_reject_arbitrary_url(self, session):
        for url in ('https://127.0.0.1/', 'https://evil.test/', 'https://www.france-visas.gouv.fr/a?x=1', 'https://www.france-visas.gouv.fr\\@evil.test/a'):
            self.assertEqual(v.fetch_url(url)['status'], 'invalid_url')
        session.assert_not_called()
