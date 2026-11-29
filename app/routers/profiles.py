"""Family profile routes."""

from __future__ import annotations

from typing import Any

from database import add_family_profile, get_family_profiles, remove_family_profile, update_family_profile
from fastapi import APIRouter, Depends, HTTPException

from app.models import ProfileInput
from app.state import _current_user, logger

router = APIRouter()


@router.get("/api/profiles")
def list_profiles(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    try:
        return {"profiles": get_family_profiles(user["id"])}
    except RuntimeError as error:
        logger.exception("Profile loading failed")
        raise HTTPException(
            status_code=500,
            detail="Your household profiles could not be loaded. Check the server log and try again.",
        ) from error


@router.post("/api/profiles")
def create_profile(
    payload: ProfileInput,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    try:
        profile_id = add_family_profile(
            user["id"],
            payload.member_name,
            payload.age,
            payload.city,
            payload.state,
            payload.medical_notes,
            payload.relationship,
            payload.gender,
        )
        return {
            "profile_id": profile_id,
            "message": f"{payload.member_name.strip()} has been added to your family.",
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        logger.exception("Profile creation failed")
        raise HTTPException(
            status_code=500,
            detail="That family profile could not be saved. Check the server log and try again.",
        ) from error


@router.put("/api/profiles/{profile_id}")
def edit_profile(
    profile_id: int,
    payload: ProfileInput,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    try:
        existing = next(
            (item for item in get_family_profiles(user["id"]) if item["id"] == profile_id),
            None,
        )
        updated = update_family_profile(
            user["id"],
            profile_id,
            payload.member_name,
            payload.age,
            payload.city,
            payload.state,
            payload.medical_notes,
            payload.relationship,
            payload.gender,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="That family profile could not be found.")
        self_profile = bool(existing and existing.get("is_primary"))
        return {"message": "Your profile updated." if self_profile else "Family profile updated."}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        logger.exception("Profile update failed")
        raise HTTPException(
            status_code=500,
            detail="That family profile could not be saved. Check the server log and try again.",
        ) from error


@router.delete("/api/profiles/{profile_id}")
def delete_profile(
    profile_id: int,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, str]:
    if not remove_family_profile(user["id"], profile_id):
        raise HTTPException(
            status_code=400,
            detail="The primary profile cannot be removed, or the selected profile was not found.",
        )
    return {"message": "Family profile removed."}
