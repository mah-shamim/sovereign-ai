import unittest

from tools.synthetic_load import ProbeConfig, validate_config


class SyntheticLoadSafetyTests(unittest.TestCase):
    def test_allows_loopback_http(self):
        for url in ("http://localhost:8000/health", "http://127.0.0.1/health", "http://[::1]:8000/health"):
            validate_config(ProbeConfig(url))

    def test_rejects_remote_hosts(self):
        for url in ("https://127.0.0.1/health", "http://example.com/health", "http://192.168.1.10/health"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_config(ProbeConfig(url))

    def test_rejects_embedded_credentials(self):
        with self.assertRaises(ValueError):
            validate_config(ProbeConfig("http://user:pass@localhost:8000/health"))

    def test_enforces_hard_caps(self):
        invalid = (
            ProbeConfig("http://localhost", concurrency=21),
            ProbeConfig("http://localhost", duration_seconds=61),
            ProbeConfig("http://localhost", max_requests=1001),
            ProbeConfig("http://localhost", timeout_seconds=6),
        )
        for config in invalid:
            with self.subTest(config=config), self.assertRaises(ValueError):
                validate_config(config)


if __name__ == "__main__":
    unittest.main()
