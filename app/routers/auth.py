"""Authentication and account routes: register, login, recovery, logout."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from database import (
    consume_password_reset,
    create_account,
    create_auth_session,
    create_password_reset,
    delete_auth_session,
    get_account_recovery_question,
    get_password_reset_owner,
    invalidate_password_resets,
    record_password_reset_failure,
    set_user_password,
    set_user_recovery_question,
    sign_in,
    verify_recovery_answer,
    verify_user_password,
)
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from security import create_reset_token

from app.models import (
    LoginInput,
    RecoveryAnswerInput,
    RecoveryQuestionInput,
    RegisterInput,
    ResetPasswordInput,
)
from app.state import (
    _AUTH_FAILURES,
    _AUTH_IP_FAILURES,
    _RECOVERY_IP_REQUESTS,
    _RECOVERY_REQUESTS,
    LOGIN_IP_MAX_FAILURES,
    LOGIN_MAX_FAILURES,
    LOGIN_WINDOW_SECONDS,
    RECOVERY_ANSWER_LIMIT,
    RECOVERY_IP_REQUEST_LIMIT,
    RECOVERY_REQUEST_LIMIT,
    RECOVERY_REQUEST_WINDOW_SECONDS,
    SESSION_COOKIE,
    _check_rate_limit,
    _clear_rate_limit,
    _client_key,
    _current_user,
    _delete_session_cookie,
    _perform_dummy_password_check,
    _record_rate_limit,
    _request_key,
    _session_payload,
    _set_session_cookie,
    logger,
)

router = APIRouter()


@router.post("/api/auth/register")
def register(payload: RegisterInput, response: Response) -> dict[str, Any]:
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="The passwords do not match.")
    try:
        user_id = create_account(
            payload.username,
            payload.display_name,
            payload.password,
            payload.age,
            payload.city,
            payload.state,
            payload.medical_notes,
            payload.recovery_question,
            payload.recovery_answer,
        )
        user = {
            "id": user_id,
            "username": payload.username.strip().lower(),
            "display_name": payload.display_name.strip(),
        }
        token, _ = create_auth_session(user_id, remember_me=True)
        _set_session_cookie(response, token, True)
        return {"user": _session_payload(user), "message": "Your account has been created."}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        logger.exception("Account creation failed")
        raise HTTPException(
            status_code=500, detail="Your account could not be saved. Check the server log and try again."
        ) from error


@router.post("/api/auth/login")
def login(payload: LoginInput, request: Request, response: Response) -> dict[str, Any]:
    user_key = _request_key(request, payload.username)
    ip_key = _client_key(request)
    _check_rate_limit(
        _AUTH_FAILURES,
        user_key,
        limit=LOGIN_MAX_FAILURES,
        window_seconds=LOGIN_WINDOW_SECONDS,
        message="Too many sign-in attempts. Wait 15 minutes before trying again.",
    )
    _check_rate_limit(
        _AUTH_IP_FAILURES,
        ip_key,
        limit=LOGIN_IP_MAX_FAILURES,
        window_seconds=LOGIN_WINDOW_SECONDS,
        message="Too many sign-in attempts. Wait 15 minutes before trying again.",
    )
    user = sign_in(payload.username, payload.password)
    if user is None:
        _perform_dummy_password_check(payload.password)
        _record_rate_limit(_AUTH_FAILURES, user_key)
        _record_rate_limit(_AUTH_IP_FAILURES, ip_key)
        raise HTTPException(status_code=401, detail="The username or password is incorrect.")
    _clear_rate_limit(_AUTH_FAILURES, user_key)
    token, _ = create_auth_session(user["id"], remember_me=payload.remember_me)
    _set_session_cookie(response, token, payload.remember_me)
    return {"user": _session_payload(user), "message": "You are signed in."}


@router.post("/api/auth/recovery-question")
def recovery_question(payload: RecoveryQuestionInput, request: Request) -> dict[str, Any]:
    """Start a password reset by returning the account's recovery question."""
    key = _request_key(request, payload.username)
    ip_key = _client_key(request)
    _check_rate_limit(
        _RECOVERY_REQUESTS,
        key,
        limit=RECOVERY_REQUEST_LIMIT,
        window_seconds=RECOVERY_REQUEST_WINDOW_SECONDS,
        message="Too many recovery requests. Wait 15 minutes before trying again.",
    )
    _check_rate_limit(
        _RECOVERY_IP_REQUESTS,
        ip_key,
        limit=RECOVERY_IP_REQUEST_LIMIT,
        window_seconds=RECOVERY_REQUEST_WINDOW_SECONDS,
        message="Too many recovery requests. Wait 15 minutes before trying again.",
    )
    _record_rate_limit(_RECOVERY_REQUESTS, key)
    _record_rate_limit(_RECOVERY_IP_REQUESTS, ip_key)
    account = get_account_recovery_question(payload.username)
    if account is None:
        raise HTTPException(
            status_code=404,
            detail="No recovery question is set for that username. Sign in and add one in Settings & Privacy.",
        )
    token = create_reset_token()
    create_password_reset(account["id"], token, datetime.now(UTC) + timedelta(minutes=15))
    return {
        "question": account["question"],
        "reset_token": token,
        "message": "Answer your recovery question to choose a new password.",
    }


@router.post("/api/auth/reset-password")
def reset_password(payload: ResetPasswordInput, response: Response) -> dict[str, Any]:
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="The passwords do not match.")
    user_id = get_password_reset_owner(payload.token)
    if user_id is None:
        raise HTTPException(
            status_code=400,
            detail="This reset session is invalid or has expired. Request your recovery question again.",
        )
    if not verify_recovery_answer(user_id, payload.answer):
        remaining = record_password_reset_failure(payload.token, RECOVERY_ANSWER_LIMIT)
        if remaining <= 0:
            raise HTTPException(
                status_code=429,
                detail="Too many incorrect answers. Request a new recovery session after 15 minutes.",
            )
        raise HTTPException(
            status_code=400,
            detail=f"That recovery answer is incorrect. {remaining} attempt{'s' if remaining != 1 else ''} remaining.",
        )
    consumed_user_id = consume_password_reset(payload.token)
    if consumed_user_id is None:
        raise HTTPException(
            status_code=400,
            detail="This reset session is invalid or has expired. Request your recovery question again.",
        )
    set_user_password(consumed_user_id, payload.password)
    _delete_session_cookie(response)
    return {"message": "Your password has been reset. Sign in with your new password."}


@router.post("/api/account/recovery-question")
def save_recovery_question(
    payload: RecoveryAnswerInput,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    if not verify_user_password(user["id"], payload.current_password):
        raise HTTPException(status_code=400, detail="Your current password is incorrect.")
    try:
        question = set_user_recovery_question(user["id"], payload.question, payload.answer)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    invalidate_password_resets(user["id"])
    return {"question": question, "message": "Your recovery question has been saved."}


@router.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict[str, str]:
    delete_auth_session(request.cookies.get(SESSION_COOKIE))
    _delete_session_cookie(response)
    return {"message": "You have signed out."}


@router.get("/api/me")
def current_account(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    return {"user": _session_payload(user)}
