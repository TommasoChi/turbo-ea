"""Built-in calculations, seeded insert-only and never resurrected once deleted."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calculation import Calculation
from app.services.seed_markers import demo_seed_completed, mark_demo_seed_completed

APPLICATION_OWNER_FORMULA = (
    'owners = PLUCK(FILTER(relations.relOrgToApp, "rel_attributes.usageType", "owner"), "name")\n'
    "IF(COUNT(owners) > 0, owners[0], None)"
)

APPLICATION_OWNER_MARKER = "builtin_calculation_application_owner"


def application_owner_calculation() -> Calculation:
    return Calculation(
        name="Application Owner",
        description="The Organization that owns the application, from its usage relations.",
        target_type_key="Application",
        target_field_key="applicationOwner",
        formula=APPLICATION_OWNER_FORMULA,
        # The engine reads relations without CardReadScope: active, it would copy a hidden
        # Organization's name onto a readable Application. An admin turns it on on purpose.
        is_active=False,
    )


async def seed_default_calculations(db: AsyncSession) -> None:
    """Add the Application Owner calculation once. The marker, not the row, says it ran, so an
    admin who deletes it does not get it back."""
    if await demo_seed_completed(db, APPLICATION_OWNER_MARKER):
        return
    existing = await db.scalar(
        select(Calculation.id)
        .where(
            Calculation.target_type_key == "Application",
            Calculation.target_field_key == "applicationOwner",
        )
        .limit(1)
    )
    if existing is None:
        db.add(application_owner_calculation())
    await mark_demo_seed_completed(db, APPLICATION_OWNER_MARKER)
