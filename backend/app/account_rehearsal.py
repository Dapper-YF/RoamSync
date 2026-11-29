"""Review and rehearse explicit legacy ownership assignments on a restored copy."""

import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text, update

from app.auth.models import AuthAccount, AuthEnvironment
from app.database import AssistantSession, SavedIntention, Trip, session_factory
from app.drafts.repository import drafts
from app.place_content.repository import favorites
from app.proactive.models import ProactiveTripState, TripUpdate
from app.travel_preferences.service import preferences


class OwnershipManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    database: str = Field(pattern=r"^roamsync_rehearsal_[a-z0-9_]+$", max_length=63)
    account_id: UUID
    legacy_owner: str = Field(min_length=1, max_length=200)
    trips: set[UUID] = Field(default_factory=set)
    conversations: set[UUID] = Field(default_factory=set)
    drafts: set[UUID] = Field(default_factory=set)
    favorite_places: set[UUID] = Field(default_factory=set)
    include_preferences: bool = False


async def rehearse(db, manifest: OwnershipManifest, *, apply: bool) -> dict[str, int]:
    database = await db.scalar(text("SELECT current_database()"))
    if database != manifest.database or not re.fullmatch(r"roamsync_rehearsal_[a-z0-9_]+", database):
        raise ValueError("The manifest must name the connected rehearsal database.")
    if await db.get(AuthEnvironment, 1) is not None:
        raise ValueError("An active account-test database cannot be used for this rehearsal.")
    account = await db.get(AuthAccount, manifest.account_id)
    if account is None:
        raise ValueError("Precreate the explicitly designated account in the rehearsal copy.")
    owner = str(account.id)
    if owner == manifest.legacy_owner:
        raise ValueError("Use distinct legacy and rehearsal account identifiers.")
    allowed = (None, account.id)

    conversations = (await db.scalars(select(AssistantSession).where(
        AssistantSession.id.in_(manifest.conversations)).order_by(AssistantSession.id).with_for_update())).all()
    trips = (await db.scalars(select(Trip).where(
        Trip.id.in_(manifest.trips)).order_by(Trip.id).with_for_update())).all()
    if len(trips) != len(manifest.trips) or any(trip.owner_id not in allowed for trip in trips):
        raise ValueError("A selected trip is missing or belongs to another account.")
    if len(conversations) != len(manifest.conversations):
        raise ValueError("A selected conversation is missing.")
    for row in conversations:
        prior = (row.applied_actions or {}).get("conversation-owner")
        if (
            row.owner_id not in allowed or prior not in (None, manifest.legacy_owner, owner)
            or (row.trip_id is not None and row.trip_id not in manifest.trips)
        ):
            raise ValueError("A selected conversation or its parent trip has an incompatible owner.")
    omitted = await db.scalar(select(func.count()).select_from(AssistantSession).where(
        AssistantSession.trip_id.in_(manifest.trips), AssistantSession.id.not_in(manifest.conversations)))
    if omitted:
        raise ValueError("A selected trip has unreviewed conversations. Review the whole group before assigning it.")

    owned_tables = ((drafts, drafts.c.id, manifest.drafts),
                    (favorites, favorites.c.place_id, manifest.favorite_places))
    for table, column, selected in owned_tables:
        rows = (await db.execute(select(column, table.c.owner_id).where(
            column.in_([str(key) for key in selected]), table.c.owner_id.in_((manifest.legacy_owner, owner))
        ).with_for_update())).all()
        if len(rows) != len(selected):
            raise ValueError("A selected draft or favorite is missing or already exists for both identities.")

    if manifest.include_preferences:
        count = (await db.scalars(select(preferences.c.owner_id).where(
            preferences.c.owner_id.in_((manifest.legacy_owner, owner))).with_for_update())).all()
        if len(count) != 1:
            raise ValueError("Preferences are missing or already exist for both identities.")

    for model in (ProactiveTripState, TripUpdate):
        conflicts = await db.scalar(select(func.count()).select_from(model).where(
            model.trip_id.in_(manifest.trips), model.owner_id.not_in((manifest.legacy_owner, owner))))
        if conflicts:
            raise ValueError("A trip update has an incompatible owner.")

    if apply:
        for trip in trips:
            if trip.owner_id != account.id:
                # Ownership bookkeeping must not reorder travel history.
                await db.execute(update(Trip).where(Trip.id == trip.id).values(
                    owner_id=account.id, updated_at=Trip.updated_at,
                ))
        for row in conversations:
            actions = row.applied_actions or {}
            if row.owner_id != account.id or actions.get("conversation-owner") != owner:
                await db.execute(update(AssistantSession).where(AssistantSession.id == row.id).values(
                    owner_id=account.id, updated_at=AssistantSession.updated_at,
                    applied_actions={**actions, "conversation-owner": owner},
                ))
        await db.execute(update(SavedIntention).where(
            SavedIntention.scope_session_id.in_(manifest.conversations), SavedIntention.owner_id.is_(None)
        ).values(owner_id=account.id))
        for table, column, selected in owned_tables:
            await db.execute(update(table).where(
                column.in_([str(key) for key in selected]), table.c.owner_id == manifest.legacy_owner
            ).values(owner_id=owner))
        if manifest.include_preferences:
            await db.execute(update(preferences).where(
                preferences.c.owner_id == manifest.legacy_owner).values(owner_id=owner))
        for model in (ProactiveTripState, TripUpdate):
            await db.execute(update(model).where(model.trip_id.in_(manifest.trips),
                model.owner_id == manifest.legacy_owner).values(owner_id=owner))

    return {
        "trips": len(trips),
        "conversations": len(conversations),
        "drafts": len(manifest.drafts),
        "favorites": len(manifest.favorite_places),
        "preferences": int(manifest.include_preferences),
    }


async def run(manifest: OwnershipManifest, *, apply: bool) -> dict[str, int]:
    async with session_factory() as db, db.begin():
        if not apply:
            # Use the same ownership validation and lock ordering in both modes.
            return await rehearse(db, manifest, apply=False)
        return await rehearse(db, manifest, apply=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--apply", action="store_true", help="assign owners in the named rehearsal copy")
    args = parser.parse_args()
    if not os.environ.get("DATABASE_URL"):
        parser.error("Set DATABASE_URL explicitly to the restored rehearsal database.")
    try:
        manifest = OwnershipManifest.model_validate_json(args.manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        parser.error("Invalid ownership manifest.")
    selector = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    try:
        with asyncio.Runner(loop_factory=selector) as runner:
            counts = runner.run(run(manifest, apply=args.apply))
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps({"mode": "applied" if args.apply else "review", **counts}))


if __name__ == "__main__":
    main()
