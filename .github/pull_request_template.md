## Summary

<!-- What does this PR do and why? Keep it brief (1-3 sentences). -->

## Merge assessment

<!-- For the person who merges. Say what you know and what you do not. -->

- **Verdict**: <!-- Safe to merge / Merge after the checks below / Do not merge yet -->
- **Impact**: <!-- What behaves differently after this, and for whom. Name any change to data, schema, API, permissions or dependencies. -->
- **Verified**: <!-- What you ran or observed, and the result. -->
- **Not verified**: <!-- What you could not run or see (a browser, the dark theme, a real integration …). "Nothing" only if true. -->
- **Check by hand before merging**: <!-- Concrete steps, or "Nothing". -->
- **Decisions taken**: <!-- Choices made without asking: what, the alternative, why. -->

## Type

<!-- Check all that apply. -->

- [ ] feature
- [ ] fix
- [ ] refactor
- [ ] docs
- [ ] chore (CI / build / dependency / housekeeping)
- [ ] security

## Changes

<!-- Bulleted list of the key changes. -->

-

## Test Plan

<!-- How did you verify this works? Be specific — "ran the tests" is not enough. List the concrete steps you took, the data you used, and the result. CI runs automatically on every PR. -->

-

- [ ] All CI checks pass (backend lint, backend tests, frontend lint, frontend build, frontend tests, mutation tests)
- [ ] Manually tested the affected feature
- [ ] Added/updated tests for new or changed behavior
- [ ] Mutation gate — Pending CI
<!-- At PR creation, leave this unchecked. If mutation testing does not apply, replace “Pending CI” with “Not applicable” and give the reason. List any new `no mutate` or `Stryker disable` pragmas and their reasons below. Agents report scores and surviving mutants in chat after CI and update this description only at the user's request. -->

## Checklist

- [ ] My changes follow the conventions in `CLAUDE.md`
- [ ] I verified that writes enforce permissions for the action and target resource and that reads expose only the sensitive data the caller may access, following the [authorization rules](https://github.com/TommasoChi/turbo-ea/blob/main/CONTRIBUTING.md#while-you-code).
- [ ] I created an Alembic migration for any schema changes
- [ ] I did not introduce hardcoded card types or fields (metamodel is data-driven)
- [ ] I used `async def` for all new route handlers and DB operations
- [ ] I did not expose sensitive fields (password hashes, encrypted secrets) in API responses
- [ ] If this PR changes the running product, I bumped `/VERSION` and added a `CHANGELOG.md` entry following the [release rules](https://github.com/TommasoChi/turbo-ea/blob/main/CONTRIBUTING.md#releases).
- [ ] I added translations for new UI strings in all 10 locales (if applicable)
- [ ] I updated user documentation in `docs/` (if UI or feature change)
- [ ] Screenshots attached for UI changes (if applicable)
