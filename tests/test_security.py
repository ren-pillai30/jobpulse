import unittest

from jobpulse.config import validate_discord_webhook


class SecurityTests(unittest.TestCase):
    def test_rejects_bad_scheme_and_host(self):
        self.assertFalse(validate_discord_webhook("http://discord.com/api/webhooks/1/a"))
        self.assertFalse(validate_discord_webhook("https://evil.example/api/webhooks/1/a"))

    def test_rejects_credentials_and_wrong_path(self):
        self.assertFalse(validate_discord_webhook("https://user@discord.com/api/webhooks/1/a"))
        self.assertFalse(validate_discord_webhook("https://discord.com/not-webhooks/1/a"))


if __name__ == "__main__":
    unittest.main()
