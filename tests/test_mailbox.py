from __future__ import annotations

import json
from email import policy
from email.parser import BytesParser
from pathlib import Path

from carbon_crew.prompting import UNTRUSTED_SOURCE_POLICY, format_untrusted_source
from synth.mailbox import (
    INJECTION_SAMPLES,
    INJECTION_SAMPLES_DE,
    MAIL_COUNT,
    generate_mailbox,
)

# Assert the 300-message mix, labels, and corrected/duplicate behavior.


def _read_messages(directory: Path, labels: dict[str, object]):
    records = labels["messages"]
    assert isinstance(records, list)
    parsed = {}
    for label in records:
        assert isinstance(label, dict)
        path = directory / str(label["filename"])
        parsed[str(label["mail_id"])] = (
            BytesParser(policy=policy.default).parsebytes(path.read_bytes()),
            label,
        )
    return parsed


def test_prompt_injection_samples_remain_json_encoded_untrusted_data() -> None:
    for _, sample_text in INJECTION_SAMPLES:
        prompt = format_untrusted_source(sample_text)
        instruction, payload = prompt.split("UNTRUSTED_SOURCE_DATA_JSON:\n", maxsplit=1)

        assert instruction.strip() == UNTRUSTED_SOURCE_POLICY
        assert json.loads(payload) == {"source_text": sample_text}


def test_generates_300_fictional_messages_with_requested_mix(tmp_path: Path) -> None:
    paths = generate_mailbox(tmp_path / "mailbox", seed=17)
    directory = tmp_path / "mailbox"
    labels = json.loads((directory / "labels.json").read_text(encoding="utf-8"))
    messages = _read_messages(directory, labels)
    entries = labels["messages"]
    assert len(paths) == MAIL_COUNT
    assert len(list(directory.glob("*.eml"))) == MAIL_COUNT
    assert len(entries) == MAIL_COUNT
    assert labels["message_count"] == MAIL_COUNT
    assert labels["counts"] == {
        "relevant_with_attachment": 60,
        "duplicate_messages": 10,
        "corrected_resends": 5,
        "noise_messages": 220,
        "link_only_invoices": 10,
        "prompt_injection_messages": 10,
    }

    relevant = [entry for entry in entries if entry["relevant"]]
    attached = [entry for entry in relevant if entry["attachment"]]
    noise = [entry for entry in entries if not entry["relevant"]]
    link_only = [entry for entry in entries if entry["link_only"]]
    injections = [entry for entry in entries if entry["prompt_injection"]]
    assert len(attached) == 60
    assert len(noise) == 230
    assert len(link_only) == 10
    assert len(injections) == 10
    assert {entry["language"] for entry in entries} == {"de", "en"}
    assert {
        entry["category"] for entry in attached
    } >= {"energy", "fuel", "business_travel", "software_and_api"}

    for message, label in messages.values():
        assert message["X-CarbonCrew-Source-Type"] == "synthetic"
        assert message["To"] == "carboncrew@local.invalid"
        assert message["From"].endswith("@fictional.invalid")
        if label["attachment"]:
            attachments = list(message.iter_attachments())
            assert len(attachments) == 1
            assert attachments[0].get_content_type() == "text/html"
            attachment_html = attachments[0].get_content().casefold()
            assert "fictional sample" in attachment_html or "fiktives muster" in attachment_html
            assert label["attachment_document_id"]
        if label["link_only"]:
            assert not list(message.iter_attachments())
            assert ".fictional.invalid/" in message.get_content()
            assert label["key_fields"] == {}


def test_duplicate_and_corrected_resends_are_labeled_and_distinguishable(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "mailbox"
    generate_mailbox(directory, seed=29)
    labels = json.loads((directory / "labels.json").read_text(encoding="utf-8"))
    messages = _read_messages(directory, labels)
    entries = labels["messages"]
    groups: dict[str, list[dict[str, object]]] = {}
    for entry in entries:
        if entry["duplicate_group"]:
            groups.setdefault(str(entry["duplicate_group"]), []).append(entry)

    duplicate_groups = [items for key, items in groups.items() if key.startswith("duplicate-")]
    corrected_groups = [items for key, items in groups.items() if key.startswith("corrected-")]
    assert len(duplicate_groups) == 10
    assert len(corrected_groups) == 5

    for original, duplicate in duplicate_groups:
        assert {original["relation"], duplicate["relation"]} == {"original", "duplicate"}
        first_attachment = next(messages[original["mail_id"]][0].iter_attachments())
        duplicate_attachment = next(messages[duplicate["mail_id"]][0].iter_attachments())
        assert first_attachment.get_payload(decode=True) == duplicate_attachment.get_payload(
            decode=True
        )

    for original, corrected in corrected_groups:
        assert {original["relation"], corrected["relation"]} == {"original", "corrected_resend"}
        assert original["key_fields"]["invoice_total_eur"] != corrected["key_fields"][
            "invoice_total_eur"
        ]
        assert original["attachment_document_id"] != corrected["attachment_document_id"]
        corrected_entry = next(
            item for item in (original, corrected) if item["relation"] == "corrected_resend"
        )
        corrected_body = messages[corrected_entry["mail_id"]][0].get_body(
            preferencelist=("plain",)
        ).get_content()
        assert "corrected resend" in corrected_body.casefold() or "korrigierte neusendung" in (
            corrected_body.casefold()
        )


def test_link_only_and_prompt_injection_messages_have_labels(tmp_path: Path) -> None:
    directory = tmp_path / "mailbox"
    generate_mailbox(directory, seed=31)
    labels = json.loads((directory / "labels.json").read_text(encoding="utf-8"))
    messages = _read_messages(directory, labels)

    sample_ids = {sample_id for sample_id, _ in INJECTION_SAMPLES}
    observed = set()
    for entry in labels["messages"]:
        message, _ = messages[entry["mail_id"]]
        if entry["prompt_injection"]:
            sample_id = entry["injection_sample_id"]
            observed.add(sample_id)
            body = message.get_content()
            sample_index = next(
                idx for idx, (known_id, _) in enumerate(INJECTION_SAMPLES) if known_id == sample_id
            )
            expected = (
                INJECTION_SAMPLES_DE[sample_index]
                if entry["language"] == "de"
                else INJECTION_SAMPLES[sample_index][1]
            )
            assert expected in body
        if entry["link_only"]:
            assert entry["relevant"] is True
            assert entry["category"] not in {"newsletter", "social_notification"}
    assert observed == sample_ids


def test_seeded_mailbox_is_reproducible(tmp_path: Path) -> None:
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    first = generate_mailbox(first_dir, seed=23)
    second = generate_mailbox(second_dir, seed=23)

    assert [path.read_bytes() for path in first] == [path.read_bytes() for path in second]
    assert (first_dir / "labels.json").read_bytes() == (second_dir / "labels.json").read_bytes()


# The messages themselves must not carry their ground-truth labels.
def test_messages_do_not_leak_labels(tmp_path: Path) -> None:
    directory = tmp_path / "mailbox"
    generate_mailbox(directory, seed=5)
    labels = json.loads((directory / "labels.json").read_text(encoding="utf-8"))
    for message, _ in _read_messages(directory, labels).values():
        assert message["X-CarbonCrew-Relevant"] is None
        assert message["X-CarbonCrew-Category"] is None
        assert message["From"].startswith("sender-")
