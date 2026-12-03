# Individual assessment presentation: tasks

The [specification](spec.md) supersedes the previous fail-closed output policy.
The [plan](plan.md) describes the implementation order. Checked tasks require
implementation evidence, not just documentation of an intended behavior.

- [x] Record clarified scope: pseudonymous individual assessment presentation;
  original Git/cache data and external identity links are allowed.
- [ ] Restore core CLI, hooks, MCP tools and ordinary service startup/reuse.
- [ ] Restore core HTTP search, evidence, metrics, narratives, health and links.
- [ ] Preserve assessment pseudonyms without dropping ambiguous/name-only labels.
- [ ] Remove extension evidence/rule/diagnostic redaction and export restrictions.
- [ ] Restore partial refresh and last-good report availability; remove
  identity-mode provenance/hash access gates and manifest invalidation.
- [ ] Restore complete Hub status, BYO accounts and GitHub selection.
- [ ] Update related reference documentation, shield wording and regressions.
- [ ] Run focused core, extension and Hub tests plus affected lint/type checks.
- [ ] Verify and time a real running-Hub browser reload with full status detail.

## Regression invariants

- Pseudonymized assessment + unchanged metrics, explanation, evidence and links.
- Technical commands and authentication remain usable in pseudonymized mode.
- A normal refresh can update one repository and retain last-good reports.
- Report access does not require matching presentation provenance.
- GitHub account names are not Git author assessment labels.
- No assertion that arbitrary text or technical payloads are identity-free.
