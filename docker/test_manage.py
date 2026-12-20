"""Check Serve ownership and removal decisions without touching a tailnet."""

import unittest
from unittest.mock import patch

import manage


class ServeTests(unittest.TestCase):
    def setUp(self):
        self.route = {
            "host": "books.example.com",
            "https": 443,
            "service": None,
            "target": "http://127.0.0.1:8787",
        }
        self.config = {
            "TCP": {"443": {"HTTPS": True}},
            "Web": {
                "books.example.com:443": {
                    "Handlers": {"/": {"Proxy": self.route["target"]}}
                }
            },
        }

    def test_own_rule(self):
        with patch.object(manage, "ts_json", return_value=self.config):
            self.assertTrue(manage.installed(self.route))

    def test_unrelated_port(self):
        with patch.object(manage, "ts_json", return_value=self.config):
            self.assertFalse(manage.installed({**self.route, "https": 8443}))

    def test_refuse_different_target_or_extra_paths(self):
        with patch.object(manage, "ts_json", return_value=self.config):
            with self.assertRaises(SystemExit):
                manage.installed({**self.route, "target": "http://127.0.0.1:9000"})
            self.config["Web"]["books.example.com:443"]["Handlers"]["/other"] = {
                "Text": "other"
            }
            with self.assertRaises(SystemExit):
                manage.installed(self.route)

    def test_refuse_funnel(self):
        self.config["AllowFunnel"] = {"books.example.com:443": True}
        with (
            patch.object(manage, "ts_json", return_value=self.config),
            self.assertRaises(SystemExit),
        ):
            manage.installed(self.route)

    def test_named_service(self):
        status = {"BackendState": "Running", "Self": {"DNSName": "node.example.com."}}
        with patch.object(manage, "ts_json", return_value=status):
            with self.assertRaises(SystemExit):
                manage.route_for(8787, "books", 443)
            status["Self"]["Tags"] = ["tag:server"]
            route = manage.route_for(8787, "books", 443)
        self.assertEqual(route["host"], self.route["host"])
        with patch.object(
            manage, "ts_json", return_value={"Services": {"svc:books": self.config}}
        ):
            self.assertTrue(manage.installed(route))
        with patch.object(manage, "run") as run:
            manage.serve(route, False)
            run.assert_called_once_with(
                manage.TS, "serve", "--https=443", "--service=svc:books", "off"
            )


if __name__ == "__main__":
    unittest.main()
