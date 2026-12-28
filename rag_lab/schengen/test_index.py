"""Run from project root using the RAG virtual environment."""
import hashlib
import json
import unittest
import numpy as np
from travel_agent.schengen_rag import ROOT, load_index, rank, COUNTRIES, retrieve


class CountryIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta,cls.vec=load_index()

    def test_provenance(self):
        docs=json.loads((ROOT/"approved.json").read_text(encoding="utf8"))
        self.assertEqual(docs,self.meta["documents"])
        for code,doc in docs.items():
            text=(ROOT/"snapshots"/(doc["sha256"]+".txt")).read_bytes()
            self.assertEqual(hashlib.sha256(text).hexdigest(),doc["sha256"])
            self.assertTrue(doc["url"].startswith("https://"))
            for row in self.meta["chunks"]:
                if row["doc_id"]==code:
                    self.assertEqual(row["text"],text.decode()[row["start"]:row["end"]])

    def test_verified_windows(self):
        from travel_agent.schengen_rag import evidence_window
        for row in self.meta["chunks"]:
            result=evidence_window(row,self.meta["documents"])
            self.assertIn(row["text"],result["text"])
            self.assertEqual(row["doc_id"],result["doc_id"])
            self.assertTrue(0<=row["start"]-result["start"]<=200)
            self.assertTrue(0<=result["end"]-row["end"]<=420)

    def test_scope(self):
        self.assertEqual(len(COUNTRIES),29)
        self.assertTrue(np.allclose(np.linalg.norm(self.vec,axis=1),1,atol=.001))
        for code in COUNTRIES:
            hits=rank(self.meta,self.vec,self.vec[0],code,{"passport"},2)
            expected={"EU",code} if code in self.meta["documents"] else {"EU"}
            self.assertEqual({h["country"] for h in hits},expected)
            self.assertTrue(all(h["country"]==h["source"]["country"] for h in hits))

    def test_uk_excluded(self):
        with self.assertRaises(ValueError):
            retrieve("GB","passport")