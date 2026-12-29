"""User preferences persistence with encrypted home/work addresses and GDPR erasure."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy import select

from backend.db.models import UserPreferenceRow
from backend.dependencies import (
    AppContainer,
    ContainerDep,
    enforce_rate_limit,
    require_local_mode,
)
from shared.constants import DistanceUnit, OfferFeature, SortBy
from shared.models import UserPreferences

router = APIRouter(
    prefix="/v1/preferences",
    tags=["preferences"],
    dependencies=[Depends(enforce_rate_limit), Depends(require_local_mode)],
)

DEFAULT_PROFILE_KEY = "default"


def _row_to_model(row: UserPreferenceRow, container: AppContainer) -> UserPreferences:
    preferred_raw = json.loads(row.preferred_providers_json)
    filters_raw = json.loads(row.filters_json)
    home = container.encryption.decrypt(row.home_address_enc) if row.home_address_enc else None
    work = container.encryption.decrypt(row.work_address_enc) if row.work_address_enc else None
    return UserPreferences(
        preferred_providers=[str(item) for item in preferred_raw],
        filters=[OfferFeature(item) for item in filters_raw],
        sort_by=SortBy(row.sort_by),
        display_currency=row.display_currency,
        distance_unit=DistanceUnit(row.distance_unit),
        home_address=home,
        work_address=work,
    )


@router.get("", response_model=UserPreferences)
async def get_preferences(container: ContainerDep) -> UserPreferences:
    with container.db.session() as session:
        row = session.execute(
            select(UserPreferenceRow).where(UserPreferenceRow.profile_key == DEFAULT_PROFILE_KEY)
        ).scalar_one_or_none()
        if row is None:
            return UserPreferences()
        return _row_to_model(row, container)


@router.put("", response_model=UserPreferences)
async def update_preferences(
    payload: UserPreferences,
    container: ContainerDep,
) -> UserPreferences:
    home_enc = container.encryption.encrypt(payload.home_address) if payload.home_address else None
    work_enc = container.encryption.encrypt(payload.work_address) if payload.work_address else None
    providers_json = json.dumps(payload.preferred_providers)
    filters_json = json.dumps([f.value for f in payload.filters])

    with container.db.session() as session:
        row = session.execute(
            select(UserPreferenceRow).where(UserPreferenceRow.profile_key == DEFAULT_PROFILE_KEY)
        ).scalar_one_or_none()
        if row is None:
            row = UserPreferenceRow(
                profile_key=DEFAULT_PROFILE_KEY,
                preferred_providers_json=providers_json,
                filters_json=filters_json,
                sort_by=payload.sort_by.value,
                display_currency=payload.display_currency,
                distance_unit=payload.distance_unit.value,
                home_address_enc=home_enc,
                work_address_enc=work_enc,
                updated_at=datetime.now(UTC),
            )
            session.add(row)
        else:
            row.preferred_providers_json = providers_json
            row.filters_json = filters_json
            row.sort_by = payload.sort_by.value
            row.display_currency = payload.display_currency
            row.distance_unit = payload.distance_unit.value
            row.home_address_enc = home_enc
            row.work_address_enc = work_enc
            row.updated_at = datetime.now(UTC)
        session.commit()
    return payload


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_preferences(container: ContainerDep) -> None:
    """GDPR right-to-erasure endpoint deleting stored preferences and encrypted addresses."""
    with container.db.session() as session:
        row = session.execute(
            select(UserPreferenceRow).where(UserPreferenceRow.profile_key == DEFAULT_PROFILE_KEY)
        ).scalar_one_or_none()
        if row is not None:
            session.delete(row)
            session.commit()
