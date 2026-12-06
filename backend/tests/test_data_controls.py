import unittest
from app.security.data_controls import redact_unstructured_text, LineageChain

class DataControlsTests(unittest.TestCase):
    def test_redacts_sensitive_values(self):
        text = "email ariful@example.com phone +8801712345678 password=abc123"
        output = redact_unstructured_text(text)
        self.assertNotIn("ariful@example.com", output)
        self.assertNotIn("+8801712345678", output)
        self.assertNotIn("abc123", output)
    def test_lineage_chain_verifies(self):
        chain = LineageChain()
        chain.append(tenant_id="t1",dataset_id="d1",action="ingest",source_ref="sha256:abc",actor_id="u1")
        chain.append(tenant_id="t1",dataset_id="d1",action="classify",source_ref="sha256:def",actor_id="u2")
        self.assertTrue(chain.verify())
        self.assertEqual(chain.events[1].previous_hash,chain.events[0].event_hash)
    def test_lineage_requires_actor(self):
        with self.assertRaises(ValueError):
            LineageChain().append(tenant_id="t",dataset_id="d",action="ingest",source_ref="x",actor_id="")

if __name__ == "__main__":
    unittest.main()
