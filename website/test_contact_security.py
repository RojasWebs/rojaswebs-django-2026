from unittest.mock import Mock, patch

import requests
from django.test import RequestFactory, SimpleTestCase, override_settings

from .contact_security import client_ip, verify_turnstile


class ClientIPTests(SimpleTestCase):
    def test_only_trusted_proxy_can_supply_real_ip(self):
        factory = RequestFactory()
        for peer, expected in [('127.0.0.1', '192.0.2.1'), ('198.51.100.1', '198.51.100.1')]:
            request = factory.post('/', REMOTE_ADDR=peer, HTTP_X_REAL_IP='192.0.2.1', HTTP_X_FORWARDED_FOR='192.0.2.99')
            self.assertEqual(client_ip(request), expected)

    def test_invalid_header_does_not_crash(self):
        self.assertEqual(client_ip(RequestFactory().get('/', REMOTE_ADDR='127.0.0.1', HTTP_X_REAL_IP='invalid')), 'unknown')


@override_settings(TURNSTILE_SITE_KEY='site', TURNSTILE_SECRET_KEY='secret')
class TurnstileTests(SimpleTestCase):
    @patch('website.contact_security.requests.post')
    def test_validation_checks_success_hostname_and_action(self, post):
        valid = {'success': True, 'hostname': 'rojaswebs.com', 'action': 'contact'}
        post.return_value = Mock()
        for result, expected in [(valid, True), ({**valid, 'success': False}, False), ({**valid, 'hostname': 'other.example'}, False), ({**valid, 'action': 'login'}, False), ([], False)]:
            post.return_value.json.return_value = result
            self.assertEqual(verify_turnstile('token'), expected)
        self.assertEqual(post.call_args.kwargs['timeout'], 5)

    @patch('website.contact_security.requests.post', side_effect=requests.Timeout)
    def test_outage_rejects_submission(self, post):
        self.assertFalse(verify_turnstile('token'))

    @patch('website.contact_security.requests.post')
    def test_missing_or_oversized_token_never_calls_cloudflare(self, post):
        self.assertFalse(verify_turnstile(''))
        self.assertFalse(verify_turnstile('x' * 2049))
        post.assert_not_called()

    @override_settings(TURNSTILE_SECRET_KEY='')
    def test_partial_configuration_fails_closed(self):
        self.assertFalse(verify_turnstile('token'))
