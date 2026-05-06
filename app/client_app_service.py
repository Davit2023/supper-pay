"""Customer application registration: site origin normalization and validation."""

from __future__ import annotations

from urllib.parse import urlparse
from uuid import uuid4

from app.extensions import db
from app.models import ClientApp

APP_STATUS_PENDING = "pending"
APP_STATUS_APPROVED = "approved"
APP_STATUS_REJECTED = "rejected"


def normalize_site_origin(raw: str) -> str | None:
    s = (raw or "").strip()
    if not s:
        return None
    if "://" not in s:
        s = "https://" + s
    p = urlparse(s)
    if p.scheme not in ("http", "https") or not p.netloc:
        return None
    host = p.netloc.split("@")[-1]
    if not host:
        return None
    origin = f"{p.scheme}://{host}"
    return origin.rstrip("/")


def is_site_origin_in_use(
    origin: str,
    *,
    exclude_app_id: int | None = None,
    owner_user_id: int | None = None,
) -> bool:
    """If owner_user_id is set, only treat the origin as taken when that developer
    already has another pending/approved project with the same origin. If
    owner_user_id is None, the check is global (any tenant)."""
    q = ClientApp.query.filter(
        ClientApp.site_origin == origin,
        ClientApp.status.in_((APP_STATUS_PENDING, APP_STATUS_APPROVED)),
    )
    if exclude_app_id is not None:
        q = q.filter(ClientApp.id != exclude_app_id)
    if owner_user_id is not None:
        q = q.filter(ClientApp.owner_user_id == owner_user_id)
    return q.first() is not None


def try_register_client_app(
    site_url: str,
    app_name: str,
    description: str,
    *,
    owner_user_id: int | None = None,
) -> tuple[dict | None, str | None]:
    """Create a pending ClientApp. Returns (payload, error_message)."""
    from app.persistence import db_enabled

    if not db_enabled():
        return None, "Database is not configured"

    origin = normalize_site_origin(site_url)
    if not origin:
        return None, "Invalid site URL; use e.g. https://app.example.com or app.example.com"

    name = (app_name or "").strip()
    if len(name) < 2:
        return None, "App name must be at least 2 characters"
    if len(name) > 128:
        return None, "App name is too long"

    desc = (description or "").strip()
    if len(desc) > 4000:
        return None, "Description is too long (max 4000 characters)"

    if is_site_origin_in_use(origin, owner_user_id=owner_user_id):
        if owner_user_id is not None:
            return None, (
                "You already have another project with this site URL "
                "(pending or approved)."
            )
        return None, "This site is already registered or awaiting review"

    row = ClientApp(
        site_origin=origin,
        app_name=name,
        description=desc or "—",
        status=APP_STATUS_PENDING,
        owner_user_id=owner_user_id,
        integration_public_id=str(uuid4()),
    )
    db.session.add(row)
    db.session.commit()
    return {
        "id": row.id,
        "status": row.status,
        "site_origin": row.site_origin,
        "app_name": row.app_name,
    }, None
