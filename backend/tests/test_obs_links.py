import unittest

from obs_links import relay_url


class RelayUrlTest(unittest.TestCase):
    def test_addresses(self):
        for addr, url in {
            "192.168.1.50": "ws://192.168.1.50:8080/ws",
            " 192.168.1.50:9000 ": "ws://192.168.1.50:9000/ws",
            "http://192.168.1.50:8080/controller.html?room=abc": "ws://192.168.1.50:8080/ws",
            "ws://192.168.1.50:8080/ws/": "ws://192.168.1.50:8080/ws",
            "wss://relay.example.com/ws": "wss://relay.example.com/ws",
        }.items():
            self.assertEqual(relay_url(addr), url)

    def test_not_an_address(self):
        for addr in ("", "http://", "ws://", "1.2.3.4&calc", "ws://1.2.3.4/ws|calc"):
            self.assertIsNone(relay_url(addr), addr)


if __name__ == "__main__":
    unittest.main()
