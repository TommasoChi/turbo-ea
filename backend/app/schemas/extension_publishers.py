"""Community catalogue, publisher trust and installed extension contracts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class EntitlementOut(BaseModel):
    state: str  # active | grace | expired | unlicensed | free
    expires_at: datetime | None = None
    grace_until: datetime | None = None
    # Whether the backing store subscription renews at period end; None on
    # manual/offline licenses and licenses issued before the flag existed.
    auto_renew: bool | None = None
    # Store-issued trial entitlement (no grace window; labelled in the UI).
    trial: bool | None = None


class RevokedOut(BaseModel):
    reason: str


class ExtensionOut(BaseModel):
    key: str
    name: str
    version: str
    status: str
    enabled: bool
    capabilities: list[str] = []
    last_error: str | None = None
    # Same-origin URL of the bundle's own logo artwork, when it ships one.
    # This response, not /extensions/ui-manifest, is the carrier: the
    # ui-manifest covers only enabled + entitled *UI* plugins, and a content
    # pack or a lapsed extension still has a logo worth rendering.
    logo_url: str | None = None
    # Who signed it: the vendor, an operator key from
    # EXTENSION_LOCAL_PUBLIC_KEYS ("local" — a self-built extension), a trusted
    # publisher's key ("publisher"), or the community key ("community").
    # Read off the key (and the configured publisher names), which install and
    # every boot hold to the signer.
    origin: Literal["vendor", "local", "publisher", "community"] = "vendor"
    # The publisher of a "publisher" or "community" extension.
    publisher: str | None = None
    # Whether that publisher's key counts now; None unless origin is
    # "publisher". False means the extension, still running after its
    # publisher's trust was removed, will not load at the next start.
    publisher_trusted: bool | None = None
    # Set when the community catalogue revoked this extension (read from its
    # cached index — the list never touches the network). Nothing is disabled
    # automatically; the administrator decides.
    revoked: RevokedOut | None = None
    entitlement: EntitlementOut
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CommunityItemOut(BaseModel):
    key: str
    tier: Literal["data", "code"]
    publisher: str
    name: str
    summary: str
    description: str = ""
    version: str
    core_min: str
    capabilities: list[str]
    size: int
    published_at: str
    installed_version: str | None = None
    update_available: bool = False
    compatible: bool = True
    # Code entries: "trusted" (the publisher is configured here with exactly
    # this key), "untrusted" (not configured) or "key_mismatch". Null on data.
    publisher_trust: Literal["trusted", "untrusted", "key_mismatch"] | None = None
    # Where that publisher's key was trusted, also on a "key_mismatch": "server"
    # (EXTENSION_LOCAL_PUBLIC_KEYS) or "app" (this page). Null when it is not.
    publisher_trust_source: Literal["server", "app"] | None = None
    publisher_key: str | None = None
    publisher_key_fingerprint: str | None = None
    # ``<publisher>=<publisher_key>``, the entry to add to EXTENSION_LOCAL_PUBLIC_KEYS.
    trust_line: str | None = None
    source_url: str | None = None
    report_url: str | None = None


class CommunityCatalogOut(BaseModel):
    enabled: bool
    status: Literal["ok", "unreachable", "invalid"] = "ok"
    # True when the download failed and the last good copy is served.
    stale: bool = False
    fetched_at: str | None = None
    repo_url: str | None = None
    # False while this build carries no community signing key: data entries
    # are then left out of ``items``.
    data_tier_available: bool = False
    # Whether a publisher can be trusted on this page
    # (EXTENSION_IN_APP_PUBLISHER_TRUST).
    in_app_trust: bool = False
    items: list[CommunityItemOut] = []


class PublisherExtensionOut(BaseModel):
    key: str
    name: str
    version: str


class TrustedPublisherOut(BaseModel):
    publisher: str
    fingerprint: str
    source: Literal["server", "app"]
    # Snapshots of the display name and time; null for a server entry.
    trusted_by: str | None = None
    trusted_at: str | None = None
    extensions: list[PublisherExtensionOut] = []


class TrustedPublishersOut(BaseModel):
    in_app_trust: bool
    items: list[TrustedPublisherOut] = []


class TrustPublisherIn(BaseModel):
    # The catalogue entry whose publisher to trust. There is no field for the
    # key: it is read from the catalogue, and the fingerprint the administrator
    # was shown only confirms it.
    key: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9-]{1,63}$")
    fingerprint: str = Field(min_length=1, max_length=100)
