import unittest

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

    def test_expired_token_raises(self):
        token = security.create_access_token("user-1", expires_minutes=-1)

        with self.assertRaises(jwt.PyJWTError):
            security.decode_access_token(token)


if __name__ == "__main__":
    unittest.main()
