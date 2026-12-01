from __future__ import annotations

import asyncio
import secrets

from app.config import get_settings
from app.db import session_scope
from app.services.auth import create_user_with_token


async def main() -> None:
    settings = get_settings()
    token = settings.demo_api_token or settings.researchbridge_api_token
    token = token or secrets.token_urlsafe(32)
    async with session_scope() as session:
        user = await create_user_with_token(session, email=settings.demo_email, token=token)
        print(f"user_id={user.id}")
        print(f"email={user.email}")
        print(f"api_token={token}")


if __name__ == "__main__":
    asyncio.run(main())
