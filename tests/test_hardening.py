"""Size and rate limits, hidden API docs, and chat deletion."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("TURN_RATE_LIMIT", "100000")

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402


class Hardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(api.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def device(self, n):
        tok = self.client.post("/auth/device", json={"device_id": f"{n}f8e7d6c-5b4a-4938-8271-605948372615"}).json()
        return {"Authorization": f"Bearer {tok['access_token']}"}

    def test_docs_are_off(self):
        for path in ("/docs", "/redoc", "/openapi.json"):
            r = self.client.get(path)
            self.assertNotIn("swagger", r.text.lower())
            self.assertNotIn('"paths"', r.text)

    def test_large_body_is_refused(self):
        r = self.client.post("/api/translate", json={"text": "a" * 100_000, "target_language": "hi-IN"})
        self.assertEqual(r.status_code, 413)

    def test_long_translation_is_refused(self):
        r = self.client.post("/api/translate", json={"text": "a" * 7000, "target_language": "hi-IN"})
        self.assertEqual(r.status_code, 422)

    def test_address_limit(self):
        old, api._IP_LIMIT = api._IP_LIMIT, 3
        api._IP_HITS.clear()
        try:
            codes = [self.client.post("/api/update/run").status_code for _ in range(5)]
        finally:
            api._IP_LIMIT = old
            api._IP_HITS.clear()
        self.assertEqual(codes, [200, 200, 200, 429, 429])

    def test_only_the_owner_can_delete_a_chat(self):
        mine, other = self.device(1), self.device(2)
        sid = self.client.post("/api/sessions/new", json={"mode": "dynamic"}, headers=mine).json()["session_id"]
        self.client.post(f"/api/session/{sid}/turn", json={"message": "fine for no helmet"}, headers=mine)
        self.assertIn(self.client.delete(f"/api/sessions/{sid}", headers=other).status_code, (401, 403, 404))
        self.assertEqual(self.client.delete(f"/api/sessions/{sid}", headers=mine).status_code, 200)
        self.assertEqual(self.client.get(f"/api/sessions/{sid}/history", headers=mine).status_code, 404)


class ModelFallback(unittest.TestCase):
    def test_gives_up_quickly_and_backs_off(self):
        import llm_provider
        from scenario import translate
        seen = []
        def dead(*a, **k):
            seen.append(k.get("timeout"))
            raise llm_provider.LLMOfflineError("down")
        old, old_p = llm_provider.ollama_chat, llm_provider.provider
        llm_provider.ollama_chat, llm_provider.provider = dead, lambda: "ollama"
        translate._down_until = 0.0
        try:
            assert translate.to_english("helmet nahi pehna tha") is None
            assert translate.to_english("helmet nahi pehna tha") is None
        finally:
            llm_provider.ollama_chat, llm_provider.provider = old, old_p
            translate._down_until = 0.0
        assert seen == [8.0], seen


if __name__ == "__main__":
    unittest.main()
