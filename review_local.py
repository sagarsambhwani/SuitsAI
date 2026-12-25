"""Launch an isolated, local demonstration. Both session keys belong to the operator."""
import os
import secrets

import uvicorn

if __name__ == "__main__":
    if not os.getenv("REVIEW_ANALYST") and not os.getenv("REVIEW_CHECKER"):
        print("Demo only. Each launch uses a new, private in-memory database.")
        os.environ["REVIEW_DATABASE"] = "sqlite+aiosqlite://"
        for role in ("ANALYST", "CHECKER"):
            key = secrets.token_urlsafe(32)
            os.environ["REVIEW_" + role] = key
            print(role, key)
    uvicorn.run("services.review.app:create_app", factory=True, host="127.0.0.1", port=8020,
                access_log=False, proxy_headers=False)
