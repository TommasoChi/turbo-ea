---
title: "The instance logo and favicon are checked by their bytes at upload and by their stored type when served, because the workspace import writes them unchecked"
author: Tom
date: 2026-12-10
branch: docs/uploads-rule-instance-logo
id: l-1137a92f
scope: repo
status: active
src: agent
touches:
  - backend/app/api/v1/settings.py
  - backend/app/services/attachment_validation.py
  - backend/app/services/workspace_io/applier.py
  - backend/tests/api/test_settings_extended.py
---

## Decided

The instance logo and favicon uploads trusted the content type the client declared, stored that string and read the whole body before the size check. They go by the bytes: a bounded read, the type taken from the leading bytes, that type stored. The public GETs also refuse a stored row whose type is outside PNG, JPEG, GIF and WebP and redirect to the default image, and every served image carries `nosniff`.

## Tried and ruled out

Checking only at upload: a row that reaches the table another way would still be served with whatever type it carries. The workspace import copies the logo and favicon bytes and their type without looking at the bytes, so the check on the GET side is what keeps that path safe.

## Watch out

The GET check reads the stored type, not the bytes. A row stored before this change with a raster type and other bytes is still served, under that raster type and with `nosniff`, so a browser will not run it as a page; it shows as a broken image until an admin uploads the logo again.

The workspace import is the one writer of these two columns that does not sniff the bytes.

In the code: `backend/app/api/v1/settings.py` (`_read_branding_image`, `get_logo`, `get_favicon`), `backend/app/services/attachment_validation.py::sniff_raster_image`, `backend/app/services/workspace_io/applier.py` (the `custom_logo` / `custom_favicon` copy), `backend/tests/api/test_settings_extended.py`. Shipped in TommasoChi/turbo-ea#135.
