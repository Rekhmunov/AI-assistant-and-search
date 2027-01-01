import unittest

from app.services.llm_runtime import build_llm_runtime_status


class TestLlmRuntime(unittest.TestCase):
    def test_mock_when_claude_without_key(self):
        class S:
            anthropic_api_key = ""
            deepseek_api_key = ""
            gigachat_credentials = ""

            @property
            def anthropic_configured(self):
                return False

            @property
            def deepseek_configured(self):
                return False

            @property
            def gigachat_configured(self):
                return False

        st = build_llm_runtime_status("anthropic_claude", S())  # type: ignore[arg-type]
        self.assertTrue(st["anthropic_mock_active"])
        self.assertIn("ANTHROPIC_API_KEY", st["hint"] or "")

    def test_suffix_when_key_present(self):
        class S:
            anthropic_api_key = "sk-ant-api03-abcdefghijklmnop"
            deepseek_api_key = ""
            gigachat_credentials = ""

            @property
            def anthropic_configured(self):
                return bool(self.anthropic_api_key.strip())

            @property
            def deepseek_configured(self):
                return False

            @property
            def gigachat_configured(self):
                return False

        st = build_llm_runtime_status("anthropic_claude", S())  # type: ignore[arg-type]
        self.assertEqual(st["anthropic_key_suffix"], "mnop")
        self.assertFalse(st["anthropic_mock_active"])

    def test_mock_when_deepseek_without_key(self):
        class S:
            anthropic_api_key = ""
            deepseek_api_key = ""
            gigachat_credentials = ""

            @property
            def anthropic_configured(self):
                return False

            @property
            def deepseek_configured(self):
                return False

            @property
            def gigachat_configured(self):
                return False

        st = build_llm_runtime_status("deepseek", S())  # type: ignore[arg-type]
        self.assertTrue(st["deepseek_mock_active"])
        self.assertIn("DEEPSEEK_API_KEY", st["hint"] or "")

    def test_mock_when_gigachat_without_credentials(self):
        class S:
            anthropic_api_key = ""
            deepseek_api_key = ""
            gigachat_credentials = ""

            @property
            def anthropic_configured(self):
                return False

            @property
            def deepseek_configured(self):
                return False

            @property
            def gigachat_configured(self):
                return False

        st = build_llm_runtime_status("gigachat", S())  # type: ignore[arg-type]
        self.assertTrue(st["gigachat_mock_active"])
        self.assertIn("GIGACHAT_CREDENTIALS", st["hint"] or "")

    def test_yandex_with_deepseek_key_has_no_switch_hint(self):
        class S:
            anthropic_api_key = ""
            deepseek_api_key = "sk-deepseek-abcdefgh"
            gigachat_credentials = ""
            perplexity_api_key = ""

            @property
            def anthropic_configured(self):
                return False

            @property
            def deepseek_configured(self):
                return True

            @property
            def gigachat_configured(self):
                return False

            @property
            def perplexity_configured(self):
                return False

            @property
            def yandex_configured(self):
                return True
    
        st = build_llm_runtime_status("alice_flash", S())  # type: ignore[arg-type]
        self.assertIsNone(st["hint"])
