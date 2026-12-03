# Individual assessment presentation: implementation plan

Contract: [specification](spec.md). Progress: [tasks](tasks.md).

## 1. Record scope before implementation

Commit the revised specification, plan and tasks independently of the existing
uncommitted implementation. Preserve unrelated work in both feature worktrees.
Do not treat the former generated specification as approval for access gates.

## 2. Restore capabilities and content

- Core: remove root CLI allowlisting, hook blocking, preview-only startup
  constraints, MCP feature gates, saved-metrics gates and HTTP feature gates.
- Restore commit/change titles, health, evidence, labels, issue/forge links,
  decision attribution, episodes and finding explanations.
- Extensions: remove provenance-only publication/serving gates, all-member
  requirements, manifest invalidation, diagnostic/rule suppression and census
  export restrictions. Preserve normal last-good and partial-refresh behavior.
- Hub: restore full live status and BYO account display independently of
  presentation mode; remove branch-only protected collection/projection.

## 3. Keep a small presentation module

Reuse HMAC contributor presentation and existing UI/report shapers. Preserve
the on/off setting, ownership calculations, navigation and external links.
Replace dropped assessment identities with resolved pseudonyms, or name-only
pseudonyms where originating identity context is unavailable. Do not introduce
middleware scrubbing, a new policy framework or duplicate raw-data endpoints.
Remove stale protected-mode claims from directly related documentation/tests.

## 4. Verify actual behavior

Run focused core, extension and Hub regressions covering pseudonymous assessment
labels alongside unchanged evidence and technical capabilities. Run affected
lint/type checks. Verify the running Hub returns complete status, displays the
BYO account, preserves GitHub selection and completes a real reload. Measure
elapsed time and report connectivity problems explicitly rather than hiding
them by skipping requested status details.

## Delivery

Keep work local. No push or upstream PR is authorized by this refactor.
Validate core and extensions before any later fork validation. Commit only
coherent scoped changes, preserving unrelated existing development.
