import uuid
from datetime import UTC, datetime, timedelta

import jwt

from caliper.config import get_settings

ALGORITHM = "HS256"


def create_dashboard_token(
    project_id: uuid.UUID, expires_in: timedelta = timedelta(days=30)
) -> str:
    now = datetime.now(UTC)
    payload = {"project_id": str(project_id), "iat": now, "exp": now + expires_in}
    return jwt.encode(payload, get_settings().jwt_secret, algorithm=ALGORITHM)


def decode_dashboard_token(token: str) -> uuid.UUID:
    payload = jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGORITHM])
    return uuid.UUID(payload["project_id"])
