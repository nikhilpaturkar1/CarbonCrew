"""Draft requests for missing documents, and check every draft in code before anyone sees it.

The investigator decides what is missing. A drafting agent (later the Claude API; a template here)
only writes the wording. Code then rejects a draft that gets the dates wrong, adds figures or
contact details that are not in the finding, or is not marked as a draft. Nothing is ever sent.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from carbon_crew.investigate import Finding, Investigation

DRAFT_MARKERS = ("ENTWURF", "DRAFT")
CATEGORY_WORDS = {
    "electricity": ("strom", "electricity"),
    "natural_gas": ("gas",),
}


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: str
    language: Literal["de", "en"]
    to: str
    subject: str
    body: str


def _german(value) -> str:
    return value.strftime("%d.%m.%Y")


def needs_request(investigation: Investigation) -> list[Finding]:
    return [f for f in investigation.findings if f.action == "request"]


def template_drafts(findings: list[Finding], organisation: str = "our organisation") -> list[DraftRequest]:
    """Plain fallback wording, one German and one English draft per finding."""
    drafts = []
    for finding in findings:
        start, end = _german(finding.start), _german(finding.end)
        de_kind = "Strom" if finding.category == "electricity" else "Gas"
        en_kind = "electricity" if finding.category == "electricity" else "gas"
        drafts.append(DraftRequest(
            finding_id=finding.id, language="de", to=finding.holder or "Energieversorger",
            subject=f"ENTWURF: Bitte um {de_kind}rechnung {start} bis {end}",
            body=(f"Guten Tag,\n\nfür {organisation} fehlt uns die {de_kind}rechnung für den "
                  f"Zeitraum {start} bis {end}. Könnten Sie uns eine Kopie zusenden?\n\n"
                  "Vielen Dank und freundliche Grüße\n\n(ENTWURF, vor dem Senden prüfen)"),
        ))
        drafts.append(DraftRequest(
            finding_id=finding.id, language="en", to=finding.holder or "the energy supplier",
            subject=f"DRAFT: Request for {en_kind} bill {start} to {end}",
            body=(f"Hello,\n\nwe are missing the {en_kind} bill for {organisation} covering "
                  f"{start} to {end}. Could you send us a copy?\n\nThank you and kind regards\n\n"
                  "(DRAFT, review before sending)"),
        ))
    return drafts


def check_draft(draft: DraftRequest, finding: Finding) -> list[str]:
    """Return the problems with a draft; an empty list means it may be shown to a person."""
    problems = []
    text = f"{draft.subject}\n{draft.body}"
    if not any(marker in text.upper() for marker in DRAFT_MARKERS):
        problems.append("not marked as a draft")
    allowed_numbers: set[str] = set()
    if finding.start and finding.end:
        dates = [_german(finding.start), _german(finding.end),
                 finding.start.isoformat(), finding.end.isoformat()]
        if not any(d in text for d in dates[:1] + dates[2:3]) or not any(
            d in text for d in dates[1:2] + dates[3:4]
        ):
            problems.append("does not state the missing period's start and end dates")
        for value in dates:
            allowed_numbers.update(re.findall(r"\d+", value))
    figures = set(re.findall(r"\d+", text)) - allowed_numbers
    if figures:
        problems.append(f"contains figures that are not in the finding: {sorted(figures)}")
    if re.search(r"@|https?://|www\.", text):
        problems.append("contains an email address or link")
    if not any(word in text.casefold() for word in CATEGORY_WORDS.get(finding.category, ())):
        problems.append("does not name the energy type")
    return problems


def load_drafts(path: Path) -> list[DraftRequest]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [DraftRequest.model_validate(item) for item in data["drafts"]]


def review(drafts: list[DraftRequest], findings: list[Finding]) -> list[dict]:
    by_id = {f.id: f for f in findings}
    out = []
    for draft in drafts:
        finding = by_id.get(draft.finding_id)
        problems = ["refers to no open request"] if finding is None else check_draft(draft, finding)
        out.append({"draft": draft.model_dump(), "problems": problems, "accepted": not problems})
    missing = {f.id for f in findings} - {d.finding_id for d in drafts}
    for finding_id in sorted(missing):
        out.append({"draft": None, "problems": [f"no draft for {finding_id}"], "accepted": False})
    return out


def export_brief(findings: list[Finding], path: Path, organisation: str) -> None:
    """Write the input a drafting agent receives: only the facts it may use."""
    payload = {
        "organisation": organisation,
        "requests": [
            {"finding_id": f.id, "category": f.category, "start": _german(f.start),
             "end": _german(f.end), "holder": f.holder, "detail": f.detail}
            for f in findings
        ],
    }
    Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("investigation", type=Path, help="investigation.json")
    parser.add_argument("--organisation", default="our organisation")
    parser.add_argument("--export-brief", type=Path, help="write the drafting agent's input")
    parser.add_argument("--drafts", type=Path, help="drafts JSON from a drafting agent to check")
    parser.add_argument("--out", type=Path, help="write the checked drafts as JSON")
    args = parser.parse_args()

    investigation = Investigation.model_validate_json(args.investigation.read_text("utf-8"))
    findings = needs_request(investigation)
    if args.export_brief:
        export_brief(findings, args.export_brief, args.organisation)
        print(f"brief for {len(findings)} request(s): {args.export_brief}")
        return
    drafts = load_drafts(args.drafts) if args.drafts else template_drafts(findings, args.organisation)
    checked = review(drafts, findings)
    for item in checked:
        draft = item["draft"]
        label = f"{draft['finding_id']} {draft['language']}" if draft else "-"
        print(f"{'ACCEPTED' if item['accepted'] else 'REJECTED'} {label} {item['problems'] or ''}")
    if args.out:
        args.out.write_text(json.dumps(checked, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
