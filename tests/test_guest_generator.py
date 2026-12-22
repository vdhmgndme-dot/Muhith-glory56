import asyncio
import json
import os
import stat
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad

import app
import guest_generator
from guest_generator import AccountGenerator, GarenaClient, _save_account_record


class _Response:
    def __init__(self, status_code, payload=None, content=b""):
        self.status_code = status_code
        self._payload = payload or {}
        self.content = content

    def json(self):
        return self._payload


class _Session:
    def __init__(self, status_code=200, payload=None, content=b""):
        self.status_code = status_code
        self.payload = payload or {}
        self.content = content
        self.calls = []

    def post(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return _Response(self.status_code, self.payload, self.content)

    def get(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return _Response(self.status_code, self.payload, self.content)


class GeneratorTests(unittest.TestCase):
    def test_batch_rejects_unsupported_count_without_network(self):
        for count in (0, 5, -1, True):
            with self.subTest(count=count):
                with self.assertRaises(ValueError):
                    AccountGenerator.generate_batch(count=count)

    def test_invalid_region_does_not_make_requests(self):
        with patch.object(GarenaClient, "register_account") as register:
            self.assertIsNone(AccountGenerator.create_one(region="NOT-A-REGION"))
            register.assert_not_called()

    def test_tls_validation_is_enabled_by_default(self):
        client = GarenaClient()
        self.assertTrue(client.session.verify)

    def test_registration_failure_has_safe_diagnostic(self):
        client = GarenaClient(_Session(429))
        self.assertIsNone(client.register_account("pw", "", ""))
        self.assertEqual(client.last_error, "registration HTTP 429")

    def test_generation_failure_callback_includes_upstream_reason(self):
        messages = []
        previous_error = AccountGenerator.last_error
        try:
            AccountGenerator.last_error = "registration HTTP 403"
            with patch.object(AccountGenerator, "create_one", return_value=None):
                self.assertEqual(AccountGenerator.generate_batch(count=1, callback=messages.append), [])
            self.assertTrue(any("registration HTTP 403" in message for message in messages))
        finally:
            AccountGenerator.last_error = previous_error

    def test_release_version_is_passed_to_registration_and_token_grant(self):
        registration_session = _Session(200, {"data": {"uid": 123}})
        client = GarenaClient(registration_session)
        with patch("guest_generator.time.time", return_value=1797936375):
            self.assertEqual(client.register_account("pw", "", guest_generator.Config.GAME_VERSION, release_version="OB56"), 123)
        registration_headers = registration_session.calls[0][1]["headers"]
        self.assertEqual(registration_headers["ReleaseVersion"], "OB56")
        self.assertEqual(registration_headers["X-GA-SV"], "1797936375")

        token_session = _Session(200, {"data": {"open_id": "open", "access_token": "token"}})
        token_client = GarenaClient(token_session)
        with patch("guest_generator.time.time", return_value=1797936375):
            self.assertEqual(token_client.grant_token(123, "pw", "", guest_generator.Config.GAME_VERSION, release_version="OB56")["open_id"], "open")
        token_headers = token_session.calls[0][1]["headers"]
        self.assertEqual(token_headers["ReleaseVersion"], "OB56")
        self.assertEqual(token_headers["X-GA-SV"], "1797936375")

    def test_version_config_uses_current_remote_release_and_urls(self):
        guest_generator._VERSION_CONFIG_CACHE.clear()
        session = _Session(200, {
            "latest_release_version": "OB56",
            "remote_version": "1.50.1",
            "server_url": "https://login.example.test/",
            "gop_url": "https://connect.example.test",
        })
        try:
            result = guest_generator.fetch_version_config("BD", session)
            requested_url = session.calls[0][0][0]
        finally:
            guest_generator._VERSION_CONFIG_CACHE.clear()
        self.assertIn("version=1.135.1", requested_url)
        self.assertEqual(result, ("OB56", "1.50.1", "https://login.example.test/", "https://connect.example.test", "1.135.1"))

    def test_version_config_missing_remote_version_uses_current_remote_fallback(self):
        guest_generator._VERSION_CONFIG_CACHE.clear()
        try:
            result = guest_generator.fetch_version_config("BD", _Session(200, {"code": 2, "latest_release_version": "OB56"}))
        finally:
            guest_generator._VERSION_CONFIG_CACHE.clear()
        self.assertEqual(result[0], "OB56")
        self.assertEqual(result[1], "1.135.6")
        self.assertEqual(result[4], "1.135.1")

    def test_app_version_config_uses_current_query_and_tls_validation(self):
        calls = {}
        response = _Response(200, {
            "latest_release_version": "OB56",
            "remote_version": "1.135.6",
            "server_url": "https://login.example.test/",
        })

        class _AsyncClient:
            def __init__(self, **kwargs):
                calls["client_kwargs"] = kwargs

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def get(self, url):
                calls["url"] = url
                return response

        app._VER_CACHE = None
        app._VER_CACHE_TIME = 0.0
        try:
            with patch.object(app.httpx, "AsyncClient", _AsyncClient):
                result = asyncio.run(app._get_version_config_cached())
        finally:
            app._VER_CACHE = None
            app._VER_CACHE_TIME = 0.0
        self.assertIn("version=1.135.1", calls["url"])
        self.assertTrue(calls["client_kwargs"]["verify"])
        self.assertEqual(result, ("OB56", "1.135.6", "https://login.example.test/"))

    def test_login_payload_uses_current_client_build_code_and_remote_game_version(self):
        login_payload, _ = guest_generator.build_login_and_data_payloads(
            "access-token", "open-id", 4, guest_generator.Config.REMOTE_VERSION, region="BD",
            client_ip="103.145.210.140", device_id="Google|unit-test"
        )
        plaintext = unpad(AES.new(guest_generator.Config.AES_KEY, AES.MODE_CBC, guest_generator.Config.AES_IV).decrypt(login_payload), AES.block_size)
        fields = guest_generator.decode_protobuf_dict(plaintext)
        self.assertEqual(fields["7"]["data"], guest_generator.Config.REMOTE_VERSION)
        self.assertEqual(fields["83"]["data"], "2019121489")

    def test_account_file_is_atomic_private_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            filename = os.path.join(directory, "accounts.json")
            record = {"uid": "123", "password": "sensitive", "token": "secret"}
            _save_account_record(record, filename)
            _save_account_record(record, filename)
            with open(filename, encoding="utf-8") as f:
                self.assertEqual(json.load(f), [record])
            self.assertEqual(stat.S_IMODE(os.stat(filename).st_mode), 0o600)
            self.assertEqual(os.listdir(directory), ["accounts.json"])


class GuestStartApiTests(unittest.IsolatedAsyncioTestCase):
    async def _call(self, payload):
        class Request:
            async def json(self):
                return payload

        return await app.api_start_guild(Request())

    async def test_invalid_count_is_rejected_before_credit_deduction(self):
        user = {"credits": 10, "guilds": []}
        with patch.object(app, "_current_user", return_value={"username": "test"}), \
             patch.object(app, "load_users", return_value={"test": user}) as load_users, \
             patch.object(app, "save_users") as save_users, \
             patch.object(app.asyncio, "create_task") as create_task:
            response = await self._call({"clan_id": "12345", "count": -1, "region": "BD"})
            self.assertEqual(response.status, 200)
            self.assertIn("Count must be from 1 to 4", json.loads(response.text)["error"])
            load_users.assert_not_called()
            save_users.assert_not_called()
            create_task.assert_not_called()
            self.assertEqual(user["credits"], 10)

    async def test_valid_request_keeps_response_contract_and_deducts_exact_credits(self):
        user = {"credits": 5, "guilds": []}
        with patch.object(app, "_current_user", return_value={"username": "test"}), \
             patch.object(app, "load_users", return_value={"test": user}), \
             patch.object(app, "save_users"), \
             patch.object(app, "create_four_accounts", new_callable=AsyncMock) as create_accounts:
            response = await self._call({"clan_id": "12345", "count": 2, "region": "BD"})
            body = json.loads(response.text)
            self.assertEqual(body, {"ok": True, "credits_left": 3})
            self.assertEqual(user["credits"], 3)
            self.assertEqual(user["guilds"][-1]["count"], 2)
            await asyncio.sleep(0)
            create_accounts.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
