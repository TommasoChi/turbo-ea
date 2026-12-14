"""Keep cached native data tied to the Exchange document that produced it."""

import hashlib
import hmac
import json
from typing import Literal

from fastapi import HTTPException

from app.core.security import derive_key
from app.models.diagram import Diagram

_THUMBNAIL_XML = "_thumbnail_xml_sha256"


def _xml_digest(data: dict) -> str:
    payload = json.dumps([data.get("xml", ""), data.get("thumbnail")], ensure_ascii=False)
    return hmac.new(
        derive_key(b"archimate-thumbnail-v1"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def native_response_data(data: dict) -> dict:
    result = dict(data)
    result.pop("card_refs", None)
    result.pop("archimate_version", None)
    attestation = result.pop(_THUMBNAIL_XML, None)
    thumbnail = result.get("thumbnail")
    if (
        not isinstance(data.get("xml"), str)
        or not isinstance(thumbnail, str)
        or not thumbnail
        or not isinstance(attestation, str)
        or not hmac.compare_digest(attestation.encode("utf-8"), _xml_digest(data).encode("ascii"))
    ):
        result.pop("thumbnail", None)
    return result


def prepare_native_data(data: dict, previous: dict | None = None) -> dict:
    result = dict(data)
    result.pop("card_refs", None)
    result.pop(_THUMBNAIL_XML, None)
    thumbnail = result.get("thumbnail")
    if not isinstance(data.get("xml"), str) or not isinstance(thumbnail, str) or not thumbnail:
        result.pop("thumbnail", None)
        return result
    if previous is not None and thumbnail == previous.get("thumbnail"):
        # An editor may echo its last preview after a failed thumbnail export.
        if (
            data.get("xml") != previous.get("xml")
            or native_response_data(previous).get("thumbnail") != thumbnail
        ):
            result.pop("thumbnail", None)
    if result.get("thumbnail"):
        result[_THUMBNAIL_XML] = _xml_digest(result)
    return result


def stored_version(diagram: Diagram) -> Literal["3.2"]:
    if diagram.archimate_version != "3.2":
        raise HTTPException(409, "archimate_version_unavailable")
    return "3.2"
