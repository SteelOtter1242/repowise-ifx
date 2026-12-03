# Individual assessment presentation: tasks

The [specification](spec.md) supersedes the previous fail-closed output policy.
The [plan](plan.md) describes the implementation order. Checked tasks require
implementation evidence, not just documentation of an intended behavior.

- [x] Record clarified scope: pseudonymous individual assessment presentation;
  original Git/cache data and external identity links are allowed.
- [x] Restore core CLI, hooks, MCP tools and ordinary service startup/reuse.
- [x] Restore core HTTP search, evidence, metrics, narratives, health and links.
- [x] Preserve assessment pseudonyms without dropping ambiguous/name-only labels.
- [x] Remove extension evidence/rule/diagnostic redaction and export restrictions.
- [x] Restore partial refresh and last-good report availability; remove
  identity-mode provenance/hash access gates and manifest invalidation.
- [x] Restore complete Hub status, BYO accounts and GitHub selection.
- [x] Update related reference documentation, shield wording and regressions.
- [x] Run focused core, extension and Hub tests plus affected lint/type checks.
- [x] Verify and time a real running-Hub browser reload with full status detail.
- [x] Cover alternate author labels on individual ownership drilldowns.
- [x] Regenerate live assessment reports from compatible census evidence and
  verify the published pseudonymous labels.

## Verification

- Core focused Python regressions: 490 passed; the follow-up ownership/alias
  regression suite passed all 16 tests.
- Extension/Hub integrated Python regressions: 146 passed, 69 subtests passed.
- Frontend navigation regressions: 7 passed; Hub reload regression: 1 passed.
- Frontend production build, TypeScript validation and affected Python lint
  passed. The build retains two unrelated hook-dependency warnings. Standalone
  Python type-checking tools were unavailable.
- Final GitHub-inclusive browser reload: HTTP 200, 7.32 seconds end-to-end
  (6.13 seconds collection); accounts, reviews, worktrees, feature rows
  and selected repository tab retained. GitLab-only selection also survives
  reload and controls GitHub collection independently of presentation mode.
- Live owner drilldown retains its assessment narrative and metrics while
  presenting both primary and alternate author labels pseudonymously.
- Rebuilt the extension-format lifetime census and published all 108 reports
  for 26 workspace members without errors or missing artifacts. The workspace
  assessment report displays pseudonymous contributor labels in the browser;
  the member report renders its metrics and classification explanations.
- Existing immutable artifact publication and last-good retention remain
  intact; artifact filenames are not an identity-policy access requirement.

## Regression invariants

- Pseudonymized assessment + unchanged metrics, explanation, evidence and links.
- Technical commands and authentication remain usable in pseudonymized mode.
- A normal refresh can update one repository and retain last-good reports.
- Report access does not require matching presentation provenance.
- GitHub account names are not Git author assessment labels.
- No assertion that arbitrary text or technical payloads are identity-free.
