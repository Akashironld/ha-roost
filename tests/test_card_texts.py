"""Every reason a day's saving can be rejected for has a text in the card, in each language (03-12-2026: a new reason
showed as its raw code)."""
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), "..", "custom_components", "roost")


def test_every_saving_reason_has_a_card_text_in_each_language():
    src = open(os.path.join(ROOT, "savings.py"), encoding="utf-8").read()
    card = open(os.path.join(ROOT, "frontend", "roost-card.js"), encoding="utf-8").read()
    reasons = set(re.findall(r'reasons\.append\("([a-z_]+)"\)', src)) | set(re.findall(r'reasons\.append\(\'([a-z_]+)\'\)', src))
    assert "calibration_limit" in reasons and len(reasons) >= 5, reasons
    for r in sorted(reasons):
        assert card.count(f'"{r}":') >= 4, r


if __name__ == "__main__":
    test_every_saving_reason_has_a_card_text_in_each_language()
