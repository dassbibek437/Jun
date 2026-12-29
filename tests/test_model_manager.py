from __future__ import annotations

import unittest

from jun.ai.model_manager import ModelManager, ModelNotFoundError


class FakeProvider:
    def __init__(self) -> None:
        self.model = "one"
        self.models = ["one", "two"]
        self.calls: list[tuple[str, bool]] = []

    def list_models(self) -> list[str]:
        return list(self.models)

    def chat(self, messages: object, *, stream: bool = False):
        self.calls.append((self.model, stream))
        return iter([f"response-from-{self.model}"])


class ModelManagerTests(unittest.TestCase):
    def test_chat_uses_selected_model(self) -> None:
        provider = FakeProvider()
        manager = ModelManager(provider)
        manager.select_model("two")
        chunks = list(manager.chat([{"role": "user", "content": "Hi"}], stream=True))
        self.assertEqual(chunks, ["response-from-two"])
        self.assertEqual(provider.calls, [("two", True)])

    def test_inventory_validation_and_failed_switch(self) -> None:
        provider = FakeProvider()
        manager = ModelManager(provider)
        self.assertEqual(manager.select_model("two", require_available=True), "two")
        with self.assertRaises(ModelNotFoundError):
            manager.select_model("missing", require_available=True)
        self.assertEqual(manager.model, "two")
        self.assertEqual(provider.model, "two")

    def test_switch_alias_and_invalid_names(self) -> None:
        manager = ModelManager(FakeProvider())
        self.assertEqual(manager.switch_model("two"), "two")
        with self.assertRaises(ValueError):
            manager.select_model("")
        with self.assertRaises(ValueError):
            ModelManager(FakeProvider(), model=123)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
