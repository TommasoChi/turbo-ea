"""The upload policy for extension-owned files (``services/resource_service``)."""

from __future__ import annotations

import pytest

from app.models.app_settings import AppSettings
from app.services.attachment_validation import MAX_ATTACHMENT_BYTES, InvalidAttachmentError
from app.services.resource_service import ResourcePolicyError, validate_file_upload

PDF = b"%PDF-1.7\n"


async def _refusal(db, *, name: str, data: bytes) -> ResourcePolicyError:
    with pytest.raises(ResourcePolicyError) as err:
        await validate_file_upload(db, name=name, data=data)
    return err.value


def test_the_error_carries_status_and_detail():
    err = ResourcePolicyError(418, "no")
    assert (err.status_code, err.detail, str(err), err.args) == (418, "no", "no", ("no",))
    assert isinstance(err, ValueError)


async def test_a_valid_file_returns_the_canonical_mime(db):
    assert await validate_file_upload(db, name="plan.pdf", data=PDF) == "application/pdf"


async def test_disabled_uploads_are_403_before_any_other_check(db):
    db.add(AppSettings(id="default", general_settings={"fileUploadsEnabled": False}))
    await db.flush()
    too_big = b"x" * (MAX_ATTACHMENT_BYTES + 1)
    err = await _refusal(db, name="tool.exe", data=too_big)
    assert (err.status_code, err.detail) == (403, "File uploads are disabled by the administrator")


async def test_the_size_cap_is_inclusive(db):
    at_cap = PDF + b"x" * (MAX_ATTACHMENT_BYTES - len(PDF))
    assert await validate_file_upload(db, name="big.pdf", data=at_cap) == "application/pdf"
    err = await _refusal(db, name="big.pdf", data=at_cap + b"x")
    assert (err.status_code, err.detail) == (400, "File exceeds maximum size of 20 MB")


async def test_content_that_contradicts_the_name_is_400_with_the_validators_reason(db):
    err = await _refusal(db, name="plan.pdf", data=b"MZ not a pdf")
    assert err.status_code == 400
    assert isinstance(err.__cause__, InvalidAttachmentError)
    assert err.detail == str(err.__cause__)
    assert err.detail not in ("", "None")
