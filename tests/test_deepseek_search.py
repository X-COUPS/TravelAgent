import json
import os
import unittest
from unittest.mock import patch
import requests
from travel_agent import web_search as w

@patch.dict(os.environ, {'SEARCH_PROVIDER':'deepseek','OPENAI_API_KEY':'test-only','OPENAI_BASE_URL':'https://api.deepseek.com','DEEPSEEK_API_KEY':''})
class DeepSeekTests(unittest.TestCase):
    def response(self, post, body, status=200):
        r=post.return_value.__enter__.return_value
        r.status_code=status
        r.content=json.dumps(body).encode()
        r.json.return_value=body
        return r
    @patch.object(w.requests, 'post')
    def test_france_china_sections_preserve_distinct_content(self, post):
        page = 'https://france-visas.gouv.fr/zh/chine'
        self.response(post, {'results': [
            {'url': page + '#1', 'content': 'region'},
            {'url': page + '#2', 'content': 'material instructions'},
            {'url': page + '#3', 'content': 'private'},
            {'url': page + '?session=private#1'},
            {'url': 'https://france-visas.gouv.fr.evil.test/zh/chine#2'},
        ]})
        result = w.search_deepseek('France visa', need_content=True)['data']
        candidate, = result['candidates']
        self.assertEqual(candidate['url'], page)
        self.assertEqual(candidate['source_sections'], ['1', '2'])
        self.assertEqual(candidate['content'], 'region\n\nmaterial instructions')
        self.assertNotIn('private', str(result))
        self.assertEqual(result['filter_counts'], {'duplicate': 1, 'fragment': 1,
                                                   'query': 1, 'host_not_allowed': 1})

    @patch.object(w.requests,'post')
    def test_success_filter(self, post):
        url='https://france-visas.gouv.fr/en/visa-de-court-sejour'
        self.response(post, {'results':[{'url':url,'title':'Fixture','snippet':'sample','content':'not evidence'}, {'url':url}, {'url':'https://france-visas.gouv.fr.fake.test/a'}]})
        r=w.search_web('France tourist visa China site:france-visas.gouv.fr')
        self.assertEqual(r['status'],'ok')
        self.assertEqual(r['data']['accepted_count'],1)
        self.assertEqual(r['data']['candidates'][0]['url'],url)
        self.assertFalse(r['verified'])
        self.assertEqual(r['sources'],[])
        self.assertFalse(post.call_args.kwargs['json']['need_content'])
        self.assertEqual(post.call_args.kwargs['json']['count'],5)
        self.assertFalse(post.call_args.kwargs.get('stream',False))
        self.assertEqual(r['data']['stage'],'done')
        self.assertFalse(post.call_args.kwargs['allow_redirects'])
        self.assertEqual(post.call_args.args[0],w.DEEPSEEK_SEARCH_URL)
    @patch.object(w.requests,'post')
    def test_filter_diagnostics_exclude_private_url_parts(self, post):
        url = 'https://france-visas.gouv.fr/zh/chine'
        urls = [url, url, url + '?token=private_query', url + '#private_fragment',
                url.replace('https:', 'http:'), 'https://france-visas.gouv.fr.evil.test/a',
                'https://private_user:private_pass@france-visas.gouv.fr/a',
                'https://france-visas.gouv.fr:8443/a', 'https://france-visas.gouv.fr:bad/a',
                'https://%66rance-visas.gouv.fr/a', None]
        self.response(post, {'results': [{'url': u} for u in urls]})
        result = w.search_web('France visa')
        data = result['data']
        self.assertEqual(data['raw_count'], 11)
        self.assertEqual(data['accepted_count'], 1)
        self.assertEqual(data['candidates'][0]['url'], url)
        self.assertEqual(data['filter_counts'], {
            'duplicate': 1, 'query': 1, 'fragment': 1, 'non_https': 1,
            'host_not_allowed': 1, 'userinfo': 1, 'nonstandard_port': 1,
            'malformed_url': 1, 'encoded_authority': 1, 'not_string': 1,
        })
        self.assertNotIn('private_', str(result))
        self.assertNotIn('evil.test', str(result))

    @patch.object(w.requests,'post')
    def test_verified_aliases_are_counted_and_deduplicated(self, post):
        from travel_agent.visa_sources import CHINA_ANNEX_URL, SOURCES

        overview = SOURCES['eu_schengen']['url']
        urls = [overview + '?prefLang=en', overview,
                overview + '?prefLang=en&token=private', CHINA_ANNEX_URL + '#page=2']
        self.response(post, {'results': [{'url': u} for u in urls]})
        data = w.search_web('France visa')['data']
        self.assertEqual([c['url'] for c in data['candidates']], [overview, CHINA_ANNEX_URL])
        self.assertEqual(data['filter_counts'], {'duplicate': 1, 'query': 1})
        self.assertEqual(data['normalization_counts'], {
            'eu_overview_english_preference': 1, 'china_annex_page_fragment': 1,
        })
        self.assertNotIn('private', str(data))

    @patch.object(w.requests,'post')
    def test_timeout(self,post):
        post.side_effect=requests.exceptions.Timeout()
        self.assertEqual(w.search_web('France visa')['status'],'timeout')
    @patch.object(w.requests,'post')
    def test_http(self,post):
        self.response(post,{},429)
        self.assertEqual(w.search_web('France visa')['status'],'search_http_error')
    @patch.object(w.requests,'post')
    def test_empty(self,post):
        self.response(post,{'results':[]})
        self.assertEqual(w.search_web('France visa')['status'],'no_results')
    @patch.object(w.requests,'post')
    def test_long(self,post):
        self.assertEqual(w.search_web('a'*129)['status'],'invalid_query')
        post.assert_not_called()
    @patch.dict(os.environ,{'OPENAI_BASE_URL':'https://example.com'})
    @patch.object(w.requests,'post')
    def test_wrong_provider_key(self,post):
        self.assertEqual(w.search_web('France visa')['status'],'missing_config')
        post.assert_not_called()
    @patch.object(w.requests,'post')
    def test_bad_body(self,post):
        self.response(post,{'unexpected':True})
        self.assertEqual(w.search_web('France visa')['status'],'search_error')

    @patch.object(w.requests,'post')
    def test_connect_error_diagnostic(self,post):
        post.side_effect=requests.exceptions.ConnectionError('private request details')
        r=w.search_web('France visa')
        self.assertEqual(r['status'],'search_error')
        self.assertEqual(r['data']['stage'],'request')
        self.assertEqual(r['data']['error_type'],'ConnectionError')
        self.assertNotIn('http_status',r['data'])
        self.assertNotIn('private request details',str(r))

    @patch.object(w.requests,'post')
    def test_json_error_diagnostic(self,post):
        response=self.response(post,{})
        response.json.side_effect=ValueError('private body')
        r=w.search_web('France visa')
        self.assertEqual(r['status'],'search_error')
        self.assertEqual(r['data']['stage'],'json_decode')
        self.assertEqual(r['data']['http_status'],200)
        self.assertNotIn('private body',str(r))

    @patch.object(w.requests,'post')
    def test_size_limit(self,post):
        response=self.response(post,{})
        response.content=b'x'*2_000_001
        r=w.search_web('France visa')
        self.assertEqual(r['status'],'too_large')
        response.json.assert_not_called()
