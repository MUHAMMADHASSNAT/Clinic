import hmac

from fastapi import APIRouter, HTTPException, status
from pymongo.errors import DuplicateKeyError

from ..config import get_settings
from ..db import get_db
from ..models.schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ..security import CurrentUser, create_access_token, hash_password, verify_password
from ..utils import now, serialize

router = APIRouter(prefix="/auth", tags=["auth"])

# Pre-computed hash so failed logins for unknown emails take the same time.
_DUMMY_HASH = hash_password("dummy-password-1")


def _user_out(user: dict) -> UserOut:
    u = serialize(user)
    return UserOut(id=u["id"], name=u["name"], email=u["email"], role=u["role"], created_at=u.get("created_at"))


@router.post("/register", response_model=TokenOut, status_code=201)
async def register(body: RegisterIn):
    s = get_settings()
    if body.role == "doctor" and s.doctor_invite_code:
        if not body.invite_code or not hmac.compare_digest(body.invite_code, s.doctor_invite_code):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "A valid clinic invite code is required to register as a doctor")
    doc = {
        "name": body.name,
        "email": body.email.lower(),
        "password_hash": hash_password(body.password),
        "role": body.role,
        "created_at": now(),
    }
    try:
        res = await get_db().users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    doc["_id"] = res.inserted_id
    token = create_access_token(str(res.inserted_id), body.role, body.name)
    return TokenOut(access_token=token, user=_user_out(doc))


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn):
    user = await get_db().users.find_one({"email": body.email.lower()})
    if not user:
        verify_password(body.password, _DUMMY_HASH)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    token = create_access_token(str(user["_id"]), user["role"], user["name"])
    return TokenOut(access_token=token, user=_user_out(user))


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser):
    return _user_out(user)
