# CarbonCrew business review (1 December 2026)

For Vimal and Nikhil. Draft for discussion, written with Claude.
Tags: **[checked]** read from the cited page on 1 Dec; **[search]** search summary only,
verify before a slide; **[vendor]** a company's own claim; **[assumption]** / **[hypothesis]** ours.

## 1. The five biggest holes

1. **For Scope 1 and 2, there may be almost nothing to automate.** A small office with one
   electricity and one gas bill a year types two numbers: perhaps 10 minutes [assumption].
   "No manual data entry" is then worth very little against free ecocockpit. It matters only
   with many documents (fuel receipts, several sites, many clients). [hypothesis]
2. **The deck says six agents; the code has a pipeline.** What exists: one model call that reads a
   bill, a quote check, a calculation. No Intake, Strategist, Report Writer or Chase agent, and no
   CrewAI or n8n. Say so before someone asks.
3. **No customer evidence.** No conversation, named organization, real bill or tested price.
4. **The novelty claim is weak.** cubemos and dcycle advertise AI invoice reading [vendor], and the
   Greek AICoSME project targets VSME B3 [search].
5. **"Agents as employees" was misread in deck #1.** It used the phrase for product agents. The
   feedback meant agents that help run your company.

Also: the "70-80% of footprint" figure on slide 4 has no source (remove it), and slide 2 still
leads with the CSRD cascade the feedback asked you to re-check.

## 2. ecocockpit and "state funds"

ecocockpit is not winning a pot of money you can take. It comes through the IHK climate network,
funded by the National Climate Initiative, with DIHK Service GmbH as the project body [search].
Users pay nothing. Do not pitch "we replace it".

| | ecocockpit | CarbonCrew today |
|---|---|---|
| Price | free to members [search] | none set |
| Coverage | Scopes 1, 2, 3 [search] | electricity and gas only |
| Input | manual; one older IHK deck says no interfaces [search] | reads text PDFs; no scans |
| Trust | public institutions | traceable per number; untested on real bills |

**A second free offer you have not mentioned.** Lower Saxony's climate agency (KEAN) offers a free
consultation worth 900 EUR that roughly quantifies main emission sources [checked].
[Offer page](https://www.klimaschutz-niedersachsen.de/energieberatung/unternehmen/Transformationsberatung-klimaneutralitaet.php).
It requires IHK or chamber-of-crafts membership, under 250 employees plus turnover limits, and more
than 10,000 EUR energy costs in the previous year. So smaller energy users, and probably many
non-profits, are not served by it. They also have the fewest bills (hole 1).

## 3. Who could pay (pick one to test)

| Option | For | Against |
|---|---|---|
| A. Advisors with many clients (tax advisors, energy consultants, KEAN's consultant pool) | Volume makes automation worth something; one sale covers many organizations | Unknown whether they want it; they carry liability |
| B. Document-heavy small firms (trades with vehicles, several sites) | Many receipts a year | Fuel receipts are not implemented; harder to reach |
| C. Self-serve small offices (deck #1) | Easy to describe | Fewest documents, free alternatives, used once a year |

**Decided 1 December: test A.** Contacts, drafts, questions and the decision rule are in
[ADVISOR_TEST.md](ADVISOR_TEST.md). The recommendation behind it: test A first. Position as "turns client documents into checked VSME B3 inputs
and lists what is missing". That is a hypothesis, not a finding. Drop the free-tier subscription:
a yearly report fits a per-client fee better.

Kill test: if three advisors say collecting and typing takes under an hour per client, or they
would not pay about 200 EUR per client, change the idea.

## 4. Economics

All inputs are assumptions except token counts. Reviewer 30 EUR/h; 3 h to win a customer;
1 EUR compute and hosting per report.

**Model cost is negligible.** Measured about 550 input and 240 output tokens per synthetic bill
(local models). At Claude list prices that is roughly 0.21 USD (Sonnet 5.5) or 0.42 USD
(Opus 5.5) for 60 documents. Real bills are longer. Human time and sales are the cost.

| Price per report | Review time | Year 1 margin | Renewal margin |
|---|---|---|---|
| 99 EUR | 1 h | -22 | 68 |
| 199 EUR | 1 h | 78 | 168 |
| 490 EUR | 1 h | 369 | 459 |
| 490 EUR | 2 h | 339 | 429 |

**Paying two founders 2,000 EUR a month each** plus 100 EUR costs (49,200 EUR a year), 1 h review,
all new customers:

| Price | Hours to win one | Customers a year needed |
|---|---|---|
| 199 EUR | 3 | 631 |
| 199 EUR | 10 | never (loses 132 EUR each) |
| 490 EUR | 3 | 134 |
| 490 EUR | 10 | 310 |

Reading: direct sales at low prices does not work. It needs a channel that brings many clients, or
a much higher price. Price points seen for VSME software run from about 590 EUR a year to 99-199
EUR a month [search, vendor].

## 5. Funding for you (not ecocockpit's)

- **exist Gründungsstipendium** [checked, [page](https://exist.de/programm/gruendungsstipendium/)]:
  students (at least half the degree done) 1,000 EUR/month, graduates 2,500; 12 months; up to
  30,000 EUR materials for teams; apply any time through the university. **Likely blockers today:**
  it requires a clear unique selling point and excludes combinations of existing products without
  substantial innovation; the team should not be mostly students; at least one member needs a degree.
- **starting business (Leibniz Uni + hannoverimpuls)** [checked, [page](https://starting-business.de/beratung)]:
  free advice for students; names competitions up to 50,000 EUR and a Gründungsstipendium
  Niedersachsen (terms not read). Book this first. International founders meetup on 4 Dec [search].
- **Residence permit.** If either of you is on a non-EU student permit, self-employment needs
  approval from the immigration office [search]. Ask before taking money from anyone.

## 6. Progress since status update #1

| Deck #1 said | Now |
|---|---|
| Extraction v0, one electricity bill with source line | Done for electricity and gas, synthetic only |
| Calculation engine, one region's factors | Done for electricity (location-based) and gas, UBA 2.1; not yet checked against a manual spreadsheet |
| Hand-labelled set of real bills | **Not done** |
| Line up one real organization | **Not done** |
| Stretch: document in, small report out | Partly: structured result with audit trail, no report |
| Open: toolchain | Plain Python with a swappable model; local models tested |
| Open: factor table | Chosen: UBA 2.1 |
| Open: VSME format | Field map pinned to EFRAG VS 2.0.0 |

Measured: after one round of fixes, two local models and a rules baseline each read 94/94 fields on
26 new synthetic bills from the same templates. First try: 0/80 and 68/80. Not real-world accuracy.
The models also did not beat simple rules on these templates.

| Feedback asked (6 Nov) | In deck #1 | Now |
|---|---|---|
| Re-check demand argument | No | Rewrite needed; facts available |
| Compare with ecocockpit | One line | Section 2; hands-on test still to do |
| Dated targets | No | Section 8 (proposal) |
| Real organizations | No | Still none |
| Company-side agents | No | Still none |
| Division of work | No | Section 8 (proposal) |

## 7. Slides for Thursday

1. Since update #1: what we promised, what happened (table above, including "not done")
2. What we learned: fewer documents means little to automate
3. Revised customer hypothesis and kill test
4. Landscape: ecocockpit, KEAN, paid tools
5. Demo: recorded, synthetic bill to emission with source line
6. Results, and the invented-value failure we caught
7. Economics
8. Risks: no real bills, accuracy, liability, privacy, residence permit
9. Dated targets and owners

## 8. Proposed targets and owners (edit these)

| By | Target | Owner |
|---|---|---|
| 3 Dec | 3 advisors contacted; names on the slide only with consent | Nikhil |
| 3 Dec | Time one entry of the same bill in ecocockpit | Nikhil |
| 3 Dec | Recorded demo; hand-check two calculations in a spreadsheet | Vimal |
| 11 Dec | 3 conversations logged; 10 real documents with consent | Nikhil |
| 11 Dec | Accuracy on those real documents, with N | Vimal |
| 11 Dec | One company-side agent: lists advisors with sources and drafts outreach for approval | Vimal |
| 18 Dec | Decide on the kill test | Both |

Interview questions: How many documents per client? How long does collecting and typing take? What
is missing most often? Who asked for a footprint? Have you used ecocockpit or KEAN? What would you
pay, per client, and who signs?
