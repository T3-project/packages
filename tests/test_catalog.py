import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github/scripts"))
import registry
import sync


class Catalog(unittest.TestCase):
    def test_contract(self):
        app = dict(tier="balanced", category="productivity", platforms=["arch", "deb"],
                   channels=["rolling"], display_name="Notes", description="Ghi chú", paused=False)
        registry.validate_catalog(app)
        for override in [dict(tier="invalid"), dict(platforms=["arch", "arch"]),
                         dict(platforms=["windows"]), dict(channels=["stable"]),
                         dict(paused=1), dict(display_name=" "), dict(category="../")]:
            with self.assertRaises(ValueError):
                registry.validate_catalog(dict(app, **override))
        with self.assertRaises(ValueError):
            registry.validate_catalog({"display_name": "incomplete"})

    def test_pause_does_not_fetch_or_remove_last_known_release(self):
        archived = {"version": "0.1.7.3-1"}
        with patch.object(sync, "source") as source:
            self.assertEqual(sync.resolve("notes", {"paused": True}, [(archived, {})]), (archived, False))
            self.assertEqual(sync.resolve("notes", {"paused": True}, []), (None, False))
            source.assert_not_called()
