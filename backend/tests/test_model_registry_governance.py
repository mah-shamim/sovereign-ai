import hashlib
import unittest
from app.governance.model_registry import (
    InMemoryRegistryStore, ModelRegistry, ModelRelease, ReleaseState,
)

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

class ModelRegistryGovernanceTests(unittest.TestCase):
    def setUp(self):
        self.store = InMemoryRegistryStore()
        self.registry = ModelRegistry(self.store)
        self.release = ModelRelease("tenant-a","risk-score","1.0.0",digest("artifact"),
            digest("prompt"),"benchmark-2026-01",True,"author-a")
        self.registry.register(self.release)

    def test_independent_approval_and_activation(self):
        approved = self.registry.approve("tenant-a","risk-score","1.0.0","approver-b")
        self.assertEqual(approved.state, ReleaseState.APPROVED)
        self.registry.activate("tenant-a","risk-score","1.0.0")
        self.assertEqual(self.store.get_active("tenant-a","risk-score"),"1.0.0")

    def test_self_approval_rejected(self):
        with self.assertRaises(ValueError):
            self.registry.approve("tenant-a","risk-score","1.0.0","author-a")

    def test_failed_benchmark_cannot_be_approved(self):
        release = ModelRelease("tenant-a","fraud","1.0.0",digest("a"),digest("p"),
            "benchmark-failed",False,"author-a")
        self.registry.register(release)
        with self.assertRaises(ValueError):
            self.registry.approve("tenant-a","fraud","1.0.0","approver-b")

    def test_tenant_isolation_and_rollback(self):
        self.registry.approve("tenant-a","risk-score","1.0.0","approver-b")
        self.registry.activate("tenant-a","risk-score","1.0.0")
        with self.assertRaises(KeyError):
            self.registry.approve("tenant-b","risk-score","1.0.0","approver-c")
        self.registry.rollback("tenant-a","risk-score","1.0.0")
        self.assertEqual(self.store.get_active("tenant-a","risk-score"),"1.0.0")

    def test_audit_hash_chain(self):
        self.registry.approve("tenant-a","risk-score","1.0.0","approver-b")
        events = self.store.audit
        self.assertEqual(events[0]["previous_hash"],"0"*64)
        self.assertEqual(events[1]["previous_hash"],events[0]["hash"])
        self.assertEqual(len(events[1]["hash"]),64)

if __name__ == "__main__":
    unittest.main()
