import unittest
from datetime import UTC, datetime, timedelta

import jwt

from app.core import security


class SecurityTests(unittest.TestCase):
    def test_password_hash_and_verify(self):
        hashed = security.hash_password("s3cret")

        self.assertNotEqual(hashed, "s3cret")
        self.assertTrue(security.verify_password("s3cret", hashed))
        self.assertFalse(security.verify_password("wrong", hashed))

    def test_access_token_roundtrip(self):
        token = security.create_access_token("user-1", scopes=["items:read"])

        payload = security.decode_access_token(token)

        self.assertEqual(payload["sub"], "user-1")
        self.assertEqual(payload["scopes"], ["items:read"])
        self.assertEqual(payload["type"], security.ACCESS_TOKEN_TYPE)
        self.assertIn("jti", payload)
        self.assertIn("iat", payload)
        self.assertIn("exp", payload)

    def test_expired_token_raises(self):
        token = security.create_access_token("user-1", expires_minutes=-1)

        with self.assertRaises(jwt.PyJWTError):
            security.decode_access_token(token)

    def test_token_with_wrong_type_is_rejected(self):
        token = security.create_access_token("user-1")

        with self.assertRaises(jwt.PyJWTError):
            security.decode_token(token, expected_type="refresh")

    def test_admin_access_token_is_rejected_as_member_token(self):
        token = security.create_access_token(
            "admin-1",
            scopes=["catalog:write"],
            token_type=security.ADMIN_ACCESS_TOKEN_TYPE,
        )

        with self.assertRaises(jwt.PyJWTError):
            security.decode_access_token(token)

        payload = security.decode_admin_access_token(token)
        self.assertEqual(payload["sub"], "admin-1")

    def test_member_access_token_is_rejected_as_admin_token(self):
        token = security.create_access_token("user-1", scopes=["items:read"])
        with self.assertRaises(jwt.PyJWTError):
            security.decode_admin_access_token(token)

    def test_token_without_type_claim_is_rejected(self):
        now = datetime.now(UTC)
        token = jwt.encode(
            {
                "sub": "user-1",
                "iat": now,
                "jti": "some-jti-token",
                "exp": now + timedelta(minutes=5),
            },
            security.settings.jwt_secret_key.get_secret_value(),
            algorithm=security.settings.jwt_algorithm,
        )

        with self.assertRaises(jwt.PyJWTError):
            security.decode_access_token(token)

    def test_refresh_token_hash_is_deterministic_and_not_plaintext(self):
        token = security.generate_refresh_token()

        self.assertNotEqual(token, security.hash_refresh_token(token))
        self.assertEqual(
            security.hash_refresh_token(token), security.hash_refresh_token(token)
        )
        self.assertEqual(len(security.hash_refresh_token(token)), 64)

    def test_verify_password_or_dummy_returns_false_for_missing_account(self):
        self.assertFalse(security.verify_password_or_dummy("anything", None))


if __name__ == "__main__":
    unittest.main()
