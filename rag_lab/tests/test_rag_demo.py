import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import unittest
from unittest.mock import Mock
from rag_demo import records, split_text, clean_text, filter_for, index_rows, retrieve, collection_name

class RagTests(unittest.TestCase):
    def test_overlap(self):
        self.assertEqual(split_text('abcdefghij',5,2),[(0,5,'abcde'),(3,8,'defgh'),(6,10,'ghij')])
    def test_invalid_overlap(self):
        with self.assertRaises(ValueError): split_text('a',3,3)
    def test_cookie(self):
        self.assertEqual(clean_text('Cookie管理面板\n无关\n更改递交地点\n# 中国'), '更改递交地点\n# 中国')
    def test_unknown_cookie(self):
        with self.assertRaises(ValueError): clean_text('Cookie管理面板\n无关')
    def test_corpus(self):
        rows=records(); self.assertEqual(len({r['metadata']['doc_id'] for r in rows}),4)
        self.assertEqual(len({r['id'] for r in rows}),len(rows))
        self.assertTrue(all(len(r['text'])<=400 for r in rows))
        self.assertTrue(all(r['metadata']['snapshot_date']=='2026-12-01' for r in rows))
        self.assertEqual(collection_name(rows),collection_name(records()))
    def test_filters(self):
        self.assertEqual(filter_for('general'),{'scope':'general'})
        self.assertIn('$and',filter_for('china')); self.assertIn('$or',filter_for('france'))
    def test_index_mock(self):
        rows=records()[:2]; enc=Mock(); enc.encode.return_value=[[1.,0.],[0.,1.]]; coll=Mock(); coll.count.return_value=2
        out=index_rows(rows,enc,coll); self.assertEqual(out['dimension'],2); self.assertEqual(out['stored_count'],2)
        self.assertEqual(coll.upsert.call_args.kwargs['documents'],[r['text'] for r in rows])
    def test_retrieve_mock(self):
        enc=Mock(); enc.encode.return_value=[[1.,0.]]; coll=Mock(); coll.get.return_value={'ids':['x']}
        coll.query.return_value={'ids':[['x']],'documents':[['text']],'metadatas':[[{'scope':'general'}]],'distances':[[0.2]]}
        out=retrieve('费用','general',3,enc,coll); self.assertAlmostEqual(out[0]['cosine_similarity'],0.8)
        self.assertEqual(coll.query.call_args.kwargs['n_results'],1); self.assertEqual(coll.query.call_args.kwargs['where'],{'scope':'general'})
        enc.encode.assert_called_once_with(['费用'],query=True)
    def test_no_candidates(self):
        enc=Mock(); coll=Mock(); coll.get.return_value={'ids':[]}
        self.assertEqual(retrieve('费用','china',3,enc,coll),[]); enc.encode.assert_not_called()

if __name__=='__main__': unittest.main()
