"""Offline checks for bounded public MCP retries."""
import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import autosxchange_mcp as mcp


class Response(io.BytesIO):
    headers = {"Content-Type": "application/json"}


class RetryTest(unittest.TestCase):
    def test_one_retry_for_service_unavailable(self):
        error = HTTPError(mcp.URL, 503, "unavailable", {}, None)
        response = Response(b'{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
        responses = [error, response]
        def open_or_raise(*args, **kwargs):
            item = responses.pop(0)
            if isinstance(item, Exception): raise item
            return item
        opener = type("Opener", (), {"open": staticmethod(open_or_raise)})()
        with patch.object(mcp, "build_opener", return_value=opener), patch.object(mcp.time, "sleep") as sleep:
            self.assertEqual(mcp.call("initialize", {})["ok"], True)
        sleep.assert_called_once_with(5)
        self.assertEqual(responses, [])

    def test_rate_limit_is_not_retried(self):
        error = HTTPError(mcp.URL, 429, "rate limited", {}, None)
        opener = type("Opener", (), {"open": lambda self, *args, **kwargs: (_ for _ in ()).throw(error)})()
        with patch.object(mcp, "build_opener", return_value=opener), patch.object(mcp.time, "sleep") as sleep:
            with self.assertRaises(HTTPError): mcp.call("initialize", {})
        sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
