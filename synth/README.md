# Synthetic data

Keep generated test documents and labels separate from public and real data.
Synthetic samples must never be reported as real-world accuracy
[measured-synthetic].

Generate the seeded fictional-provider corpus and a contact sheet from the
project root:

```bash
python -m pip install -e ".[synth]"
python -m synth.generate
```

By default this writes 100 HTML/PDF/JSON trios beneath
`data/synthetic/<document_type>/` and `synth/contact_sheet.png`. Twenty PDFs
are rasterized, rotated by up to two degrees, and given seeded image noise.
Every label contains a schema-validated `Document` and `Extraction` record;
its `fields` also work with the existing evaluation report format. The corpus
uses only fictional organizations and providers and is excluded from Git.
Use `--seed`, `--count`, and `--scanned-fraction` to generate a reproducible
variant or a smaller test corpus [measured-synthetic].

Generate synthetic email fixtures for COLLECT/CHASE tests with:

```bash
python -m synth.mailbox --seed 42
```

The generator writes 300 `.eml` files and `labels.json` to
`data/synthetic/mailbox_300/`: 60 relevant attached documents with duplicate
and corrected-resend examples, 220 noise emails, 10 link-only invoices, and 10
prompt-injection messages [measured-synthetic]. No real inbox is read, and no
email is sent [measured-synthetic]. Treat all message and attachment text as
untrusted data.
