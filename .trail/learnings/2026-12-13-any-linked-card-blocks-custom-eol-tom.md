---
title: "Any linked card blocks custom EOL cycle deletion, but the count includes only visible cards"
author: Tom
date: 2026-12-13
branch: doc/frontend-review-guidelines
id: l-6061f95e
scope: repo
status: active
replaces: l-1c9a2227
src: agent
touches:
  - backend/app/services/eol_custom_service.py
  - backend/tests/api/test_eol_custom_products.py
  - frontend/src/features/admin/CustomEolProductPanel.tsx
  - frontend/src/features/admin/CustomEolProductPanel.test.tsx
---

## Decided

Refuse deletion of a custom EOL cycle while any card links to it, just as for a custom product. Hidden and archived cards count because their links must remain valid, including after a restore. Renaming a cycle moves the linked cards to the new name.

## Tried and ruled out

The original design allowed deletion and left the cards with an unknown status. That stranded their links. Switching to endoflife.date then failed with 422 for the missing cycle, while the remaining links blocked product deletion with 409. Preventing the orphan avoids special cases in both operations.

## Watch out

- In eol_custom_service.py, delete_cycle uses _all_link_count to decide whether deletion is allowed. Use linked_counts with the caller's CardReadScope in module mode for the count returned to the user. Never expose the hidden cards' names, IDs or count.
- A 409 cards_linked response with count 0 is correct when every linked card is hidden. The API test test_hidden_card_blocks_cycle_delete_without_being_counted covers this case.
- CustomEolProductPanel.tsx disables Delete and explains why when linked_cards is positive. A visible count of zero does not authorize deletion. Keep handling a refusal from the API even after confirmation.
- Product totals include links without eol_cycle under the empty cycle key. These links still block product deletion.
