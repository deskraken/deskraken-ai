"""Pruebas unitarias de la integración con OpenCode y el autocompletado."""
import unittest

from deskraken.integrations import _model_metadata, _parse_credentials, _parse_models_output
from deskraken.ui.slash import SlashCompleter


class ParseModelsTest(unittest.TestCase):
    def test_provider_prefix_only_once(self):
        rows = _parse_models_output("nvidia/nvidia/nemotron-3.5-lightning\nopencode/big-pickle\n")
        self.assertEqual(rows[0]["provider"], "nvidia")
        self.assertEqual(rows[0]["id"], "nvidia/nemotron-3.5-lightning")
        self.assertEqual(rows[1]["provider"], "opencode")
        self.assertEqual(rows[1]["id"], "big-pickle")

    def test_ignores_blank_and_noise(self):
        self.assertEqual(_parse_models_output("\n# comment\nsin-slash\n"), [])


class CredentialsTest(unittest.TestCase):
    def test_key_and_oauth(self):
        raw = """[
          {"integrationID":"nvidia","label":"Nvidia","active":true,"value":{"type":"key","key":"nv-1"}},
          {"integrationID":"opencode","label":"Personal","active":true,
           "value":{"type":"oauth","access":"acc-1","expires":9999999999}},
          {"integrationID":"groq","label":"API key","active":false,"value":{"type":"key","key":"bad"}}
        ]"""
        data = _parse_credentials(raw)
        self.assertEqual(data["nvidia"]["key"], "nv-1")
        self.assertEqual(data["opencode"]["key"], "acc-1")
        self.assertNotIn("groq", data)

    def test_warnings_around_json(self):
        raw = 'aviso\n[{"integrationID":"xai","active":true,"value":{"type":"key","key":"x-1"}}]\n'
        self.assertEqual(_parse_credentials(raw)["xai"]["key"], "x-1")

    def test_invalid(self):
        self.assertEqual(_parse_credentials("no json"), {})


class MetadataTest(unittest.TestCase):
    def test_free_and_tools(self):
        meta = {
            "name": "Modelo", "type": "chat",
            "limit": {"context": 200000, "output": 32000},
            "cost": {"text": {"input": {"price": 0}, "output": {"price": 0}}},
            "capabilities": {"tools": {"supported": True}},
            "api": {"chat-completions": {"base_url": "https://example/v1"}},
        }
        out = _model_metadata(meta)
        self.assertTrue(out["free"])
        self.assertTrue(out["tools"])
        self.assertEqual(out["context"], 200000)
        self.assertEqual(out["base_url"], "https://example/v1")

    def test_paid(self):
        meta = {"cost": {"text": {"input": {"price": 0.5}, "output": {"price": 2}}}}
        self.assertFalse(_model_metadata(meta)["free"])


class FakeApp:
    def __init__(self):
        self.all_agents = {"general": {"icon": "🐙", "title": "General", "description": "demo"}}
        self.cfg = {"provider": "nvidia", "models": {}, "keys": {}}

    def current_models(self):
        return [{"id": "nvidia/nemotron-3.5-lightning-30b-a3b", "free": True,
                 "tools": True, "context": 262144, "input_price": 0, "output_price": 0}]


class SlashCompleterTest(unittest.TestCase):
    def setUp(self):
        self.completer = SlashCompleter(FakeApp())

    def _texts(self, text):
        from prompt_toolkit.document import Document
        return [c.text for c in self.completer.get_completions(Document(text), None)]

    def test_command_menu(self):
        texts = self._texts("/")
        self.assertIn("pentest ", texts)
        self.assertIn("model ", texts)
        self.assertIn("opencode ", texts)

    def test_command_filter(self):
        texts = self._texts("/mo")
        self.assertEqual(texts, ["model ", "models "])

    def test_model_argument(self):
        texts = self._texts("/model nemotron")
        self.assertEqual(texts, ["nvidia/nemotron-3.5-lightning-30b-a3b"])

    def test_provider_argument(self):
        texts = self._texts("/provider nv")
        self.assertIn("nvidia", texts)


if __name__ == "__main__":
    unittest.main()
