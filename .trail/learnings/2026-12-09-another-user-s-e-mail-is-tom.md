---
title: "Another user's e-mail is shown only with stakeholders.view, and hiding it in one payload is not enough"
author: Tom
date: 2026-12-09
branch: fix/stakeholder-email-visibility
cost: { minutes: 142, tokens: 789728 }
id: l-697b6e31
scope: repo
status: active
src: agent
touches:
  - frontend/src/components/UserMultiSelect.tsx
---

## Decided
Another user's e-mail address leaves the server only for a caller who holds `stakeholders.view`; a caller always sees their own. Names, ids and roles of a card's stakeholders stay visible to anyone who reads the card: the owner wants a stakeholder to see who else is assigned. The key stays in the payload with `null`, because the decision people field tells a user from a stored person by the presence of that key.

## Tried and ruled out
Masking only the stakeholders inside the card payload (the VAPT finding as written): `GET /users` gave every user's e-mail to any signed-in caller, by a documented choice for the people pickers, so the card's `user_id` led straight to the address. Closing the finding as accepted was offered and the owner chose to hide the e-mail in `GET /users` too.
A new permission for e-mails: dropped for `stakeholders.view`, which every default role already holds, so nothing changes for them and no migration is needed.

## Watch out
The Excel import identifies people by e-mail only. A sheet exported without e-mails and imported again read each name as an unknown user and cleared the role. Now the export leaves the stakeholder columns out without the permission, and the import never syncs a role whose cell has an entry it cannot resolve; a truly empty cell still clears.
The users list is cached in the browser for the pickers. Its content now depends on who asked, so it is dropped at every sign-in, on logout and on View as role.

In the code: `_user_response_lite` in `backend/app/api/v1/users.py`, `_card_to_response` in `backend/app/api/v1/cards.py`, `bulk_stakeholders` in `backend/app/api/v1/stakeholders.py`, `frontend/src/features/inventory/excelImport.ts`, `invalidateUserOptions` in `frontend/src/components/UserMultiSelect.tsx`.
