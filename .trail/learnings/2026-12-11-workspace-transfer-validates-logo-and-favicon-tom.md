---
title: Workspace Transfer validates logo and favicon during import
author: Tom
date: 2026-12-11
branch: fix/workspace-transfer-local-data
id: l-d86d5645
scope: repo
status: active
replaces: l-1137a92f
src: agent
touches:
  - "backend/app/services/workspace_io/applier.py#_apply_branding_setting"
  - backend/app/services/attachment_validation.py
  - backend/app/api/v1/settings.py
  - backend/tests/services/test_workspace_applier_exact.py
  - backend/tests/api/test_settings_extended.py
---

## Decided

Workspace Transfer validates the logo and favicon during preview and import because the ZIP is another path that can replace images served publicly. The importer enforces the shared 2 MiB limit, detects PNG, JPEG, GIF or WebP from the bytes and checks any explicit MIME against the detected type. A rejected image is reported as a row conflict and the previous bytes and MIME are preserved. When the incoming image has no MIME, the importer uses the detected type.

## Tried and ruled out

Relying only on direct upload validation left imported images unchecked. The public image endpoints check the stored MIME and send nosniff, but those read-side controls did not enforce the upload size limit or establish that the stored bytes match the MIME.

## Watch out

The direct upload and workspace import paths share the size limit and raster detection. An import that changes only the MIME checks the existing bytes before writing. Public GETs still check the stored MIME, redirect to the default image for unsupported types and send nosniff. This change does not rewrite existing images on its own.

In the code: backend/app/services/workspace_io/applier.py (_apply_branding_setting), backend/app/services/attachment_validation.py (MAX_BRANDING_IMAGE_BYTES, sniff_raster_image), backend/app/api/v1/settings.py (_read_branding_image, get_logo, get_favicon), backend/tests/services/test_workspace_applier_exact.py and backend/tests/api/test_settings_extended.py.
