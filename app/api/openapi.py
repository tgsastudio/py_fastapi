API_DESCRIPTION = """
E-commerce backend API.

## Authentication
1. Call `POST /api/v1/auth/register` to create an account.
2. Call `POST /api/v1/auth/login` to receive an access token and a refresh token.
3. Click **Authorize** and paste the access token.
4. Access tokens expire after `ACCESS_TOKEN_EXPIRE_MINUTES` (default 30 minutes).
   Use `POST /api/v1/auth/refresh` to rotate the token pair.

## Token model
* Access tokens are signed JWTs with `sub`, `type=access`, `scopes`, `iat`, `exp`,
  and `jti`.
* Refresh tokens are opaque random strings. PostgreSQL stores only their
  SHA-256 hash.
* Refresh rotation is enforced. Replaying a revoked refresh token revokes every
  active session for that user.

## Error format
```json
{"error": {"code": "unauthorized", "message": "Invalid email or password", "details": null}}
```

Validation failures return HTTP `422` with `code=validation_error` and
structured `details`.
""".strip()

OPENAPI_TAGS = [
    {
        "name": "auth",
        "description": (
            "Registration, login, refresh-token rotation, logout, and the "
            "current-user profile."
        ),
    },
    {
        "name": "items",
        "description": (
            "Demo CRUD endpoints that illustrate the module layout, pagination, "
            "and Redis cache invalidation."
        ),
    },
    {
        "name": "health",
        "description": "Liveness and readiness probes for container orchestration.",
    },
]
