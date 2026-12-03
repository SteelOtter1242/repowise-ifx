# Individual assessment presentation: specification

Status: revised scope agreed 2026-12-03; supersedes the former protected-output
policy. See [plan](plan.md) and [tasks](tasks.md).

## Purpose

Pseudonymize the person displayed in reports that could be used to assess an
individual's performance. This is a presentation feature, not access control,
data redaction, or protection against reidentification.

Git, indexes, caches, technical interfaces, and GitLab/GitHub may contain and
expose original Git author names and emails. Links from pseudonymous entries
to GitLab/GitHub profiles, commits, issues and reviews are explicitly allowed.
BYO GitHub accounts and authentication are independent of this setting.

## Presentation contract

- Keep `REPOWISE_IDENTITY_MODE=raw|pseudonymized`, with raw as the default.
- Reuse the shared HMAC presenter and workspace scope for consistent contributor
  labels. Keep key material private. Invalid presentation configuration must
  produce an actionable error, not silently produce a misleading report.
- Apply pseudonyms to contributor/owner labels in ownership, activity, quality,
  risk, knowledge and contribution assessments, including AI-SDD ownership
  reports and report-oriented UI response shapers.
- Preserve metrics, evidence, diagnostic messages, explanations, titles,
  references, classification rules and links. Do not blanket-redact prose.
- Preserve contributor navigation, search and filtering. Raw identities may
  remain in technical lookup data and links. Existing aliases may be used for
  resolution without making them the visible assessment label.
- Return new presentation values; do not mutate indexed identities or shared
  analysis caches. Resolve aliases before presenting where identity context is
  available. Name-only assessment labels must still have a pseudonymous label;
  document any ambiguity rather than dropping the assessment.
- Ordinary decision attribution is not automatically an individual assessment.
  Do not suppress signatures, sessions or narrative because of this setting.

## Capabilities that must remain unchanged

1. Hub status refresh, optional GitHub queries, BYO account visibility, branch
   comparisons, reviews, features, worktrees, versions and diagnostics.
2. Partial report refreshes, last-good report availability and independent
   provider operation. No mandatory all-workspace regeneration or policy/hash
   gate for accessing an existing report.
3. AI-SDD/AI-TDD rules, evidence, errors, census exports and ordinary metrics.
4. CLI commands, hooks, MCP tools, saved workspace metrics, search, evidence
   checklists, suspect ranking, authentication and service reuse.
5. Access to original Git data and technical caches. Do not add a blanket
   identity-mode gate, raw-search prohibition or hidden capability allowlist.

## Interface placement

Keep the small shared presenter at `repowise.core.identity_presentation`.
Use it at report/UI presentation shapers, not in Git ingestion, identity
resolution, persistence or authentication. A report-shaped HTTP response may
carry presented contributor labels; this does not authorize restricting every
technical interface or requiring all evidence to carry presentation provenance.
CLI/MCP capabilities remain available; remove restrictions and blanket
redaction without adding a second parallel technical-data interface.

The shield indicates pseudonymous assessment labels only. It must not claim
that source content, links or technical responses cannot identify people.

## Acceptance criteria

- Raw mode preserves existing behavior.
- Assessment labels are consistent pseudonyms; counts, shares, findings,
  evidence, health data and sorting by metrics are unchanged.
- GitLab/GitHub links remain usable, even when their destinations expose real
  identities.
- Enabling presentation does not disable commands, tools, reports, refreshes,
  searches, filtering, evidence or authentication.
- A partial/failed refresh does not invalidate unrelated or last-good reports.
- Hub status contains its full operational detail and honors GitHub selection.
- Tests check preserved information and capabilities, not absence of arbitrary
  names/emails anywhere in a payload.

## Non-goals

No Git rewrite, database scrub, cache scrub, narrative redaction, anonymous
analytics, universal identity-free response contract, or new access policy.
Historical report files are not retroactively rewritten by toggling the setting;
regenerate them normally when updated presentation is wanted.
