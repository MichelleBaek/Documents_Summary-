import unittest

from app.api.routes.health import health_check


class HealthCheckTest(unittest.TestCase):
    def test_health_check_returns_ok(self) -> None:
        self.assertEqual(health_check(), {"status": "ok"})