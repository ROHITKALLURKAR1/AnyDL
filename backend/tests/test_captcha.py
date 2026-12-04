import json
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from backend.app import captcha


class CaptchaTests(unittest.TestCase):
    def setUp(self):
        with captcha._session_grants_lock:
            captcha._session_grants.clear()

    def _siteverify_response(self, payload):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(payload).encode()
        return response

    def test_valid_turnstile_response_issues_a_session_grant(self):
        with patch.object(captcha, "TURNSTILE_SECRET_KEY", "test-secret"), patch.object(
            captcha,
            "urlopen",
            return_value=self._siteverify_response({
                "success": True,
                "hostname": "localhost",
                "action": "anydl",
            }),
        ):
            captcha.verify_turnstile("valid-token", "http://localhost:5173")

        grant = captcha.issue_session_grant("client-id-12345678")
        captcha.require_session_grant(grant, "client-id-12345678")

    def test_invalid_turnstile_response_does_not_issue_a_grant(self):
        with patch.object(captcha, "TURNSTILE_SECRET_KEY", "test-secret"), patch.object(
            captcha,
            "urlopen",
            return_value=self._siteverify_response({"success": False}),
        ):
            with self.assertRaises(HTTPException) as error:
                captcha.verify_turnstile("invalid-token", "http://localhost:5173")

        self.assertEqual(error.exception.status_code, 400)
        with self.assertRaises(HTTPException) as error:
            captcha.require_session_grant("unknown-token")
        self.assertEqual(error.exception.status_code, 401)

    def test_turnstile_result_must_match_local_app_and_action(self):
        mismatched_result = self._siteverify_response({
            "success": True,
            "hostname": "localhost",
            "action": "other",
        })
        with patch.object(captcha, "TURNSTILE_SECRET_KEY", "test-secret"), patch.object(
            captcha,
            "urlopen",
            return_value=mismatched_result,
        ):
            with self.assertRaises(HTTPException) as error:
                captcha.verify_turnstile("valid-token", "http://localhost:5173")

        self.assertEqual(error.exception.status_code, 400)
        with self.assertRaises(HTTPException) as error:
            captcha.require_session_grant("unknown-token")
        self.assertEqual(error.exception.status_code, 401)

    def test_local_test_mode_accepts_only_loopback_origin(self):
        with patch.object(captcha, "TURNSTILE_TEST_MODE", True), patch.object(
            captcha, "TURNSTILE_SECRET_KEY", captcha.TURNSTILE_TEST_SECRET_KEY
        ):
            captcha.verify_turnstile("local-test", "http://localhost:8000")
            with self.assertRaises(HTTPException) as error:
                captcha.verify_turnstile("local-test", "https://example.com")

        self.assertEqual(error.exception.status_code, 403)

    def test_local_test_mode_requires_the_official_test_secret(self):
        with patch.object(captcha, "TURNSTILE_TEST_MODE", True), patch.object(
            captcha, "TURNSTILE_SECRET_KEY", "not-a-test-secret"
        ):
            with self.assertRaises(HTTPException) as error:
                captcha.verify_turnstile("local-test", "http://localhost:8000")

        self.assertEqual(error.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
