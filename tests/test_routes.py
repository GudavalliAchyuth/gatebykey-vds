"""The systemd worker must use the same per-host DNS answers as nftables."""
import json
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from gate_connector import executor


class Routes(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, GATEBYKEY_NETWORK_PLAN="1"))
        self.routes = self.enterContext(patch.object(Path, "read_bytes"))
        self.tcp = self.enterContext(patch("socket.create_connection"))
        self.conn = executor.https_connection("api.stripe.com", timeout=10)
        self.addCleanup(self.conn.close)

    def test_rotated_dns_uses_approved_address_with_original_tls_host(self):
        self.routes.return_value = json.dumps({"api.stripe.com": ["8.8.8.8"],
                                               "gatebykey.com": ["1.1.1.1"]}).encode()
        with patch("socket.getaddrinfo", side_effect=AssertionError("second DNS lookup")), \
                patch.object(self.conn._context, "wrap_socket") as tls:
            self.conn.connect()
        self.assertEqual(self.tcp.call_args.args[0], ("8.8.8.8", 443))
        self.assertEqual(tls.call_args.kwargs["server_hostname"], "api.stripe.com")
        self.assertTrue(self.conn._context.check_hostname)

    def test_missing_plan_or_invalid_dynamic_route_cannot_fallback(self):
        for bad in [[], ["127.0.0.1"], ["::ffff:8.8.8.8"], ["8.8.8.8", "10.0.0.1"], ["bad"]]:
            self.routes.return_value = json.dumps({"api.stripe.com": bad}).encode()
            with self.assertRaises(ValueError):
                self.conn.connect()
        self.routes.side_effect = FileNotFoundError()
        with self.assertRaises(FileNotFoundError):
            self.conn.connect()
        self.tcp.assert_not_called()

    def test_approved_unreachable_does_not_fallback_to_dns(self):
        self.routes.return_value = b'{"api.stripe.com":["8.8.8.8"]}'
        self.tcp.side_effect = TimeoutError()
        with self.assertRaises(OSError):
            self.conn.connect()
        self.tcp.assert_called_once()
        self.assertEqual(self.tcp.call_args.args[0], ("8.8.8.8", 443))

    def test_static_pins_still_use_resolver(self):
        self.routes.return_value = b'{"gatebykey.com":["1.1.1.1"]}'
        with patch.object(self.conn._context, "wrap_socket"):
            self.conn.connect()
        self.assertEqual(self.tcp.call_args.args[0], ("api.stripe.com", 443))
