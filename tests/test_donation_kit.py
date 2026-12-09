from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_donation_kit_covers_bilingual_consent_redaction_and_deletion() -> None:
    kit = (ROOT / "docs/DONATION_KIT.md").read_text(encoding="utf-8").casefold()

    assert "### english" in kit
    assert "### deutsch" in kit
    assert "not legal advice" in kit
    assert "keine rechtsberatung" in kit
    assert "deletion date" in kit
    assert "löschdatum" in kit or "loeschdatum" in kit
    assert "iban" in kit
    assert "qr codes" in kit
    assert "barcodes" in kit
    assert "local handoff" in kit
    assert "terms-file" in kit


def test_donation_checklist_and_invitation_templates_are_present() -> None:
    kit = (ROOT / "docs/DONATION_KIT.md").read_text(encoding="utf-8").casefold()

    for wanted in (
        "electricity bill",
        "gas bill",
        "heating-cost statement",
        "fuel receipt",
        "rail ticket",
        "flight ticket",
        "saas or software invoice",
        "cloud or api invoice",
        "phone or internet invoice",
        "classmates",
        "friends",
    ):
        assert wanted in kit
    assert "stromrechnung" in kit
    assert "gasrechnung" in kit
    assert "heizkostenabrechnung" in kit
    assert "telefon- oder internetrechnung" in kit
