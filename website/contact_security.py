from datetime import timedelta
from ipaddress import ip_address

import requests
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import ContactThrottle


def message_key(message):
    return salted_hmac('rojaswebs-contact-message', ' '.join(message.split()).casefold()).hexdigest()


def release_message(message):
    ContactThrottle.objects.filter(key=message_key(message)).delete()


def client_ip(request):
    peer = request.META.get('REMOTE_ADDR', '')
    # Nginx overwrites X-Real-IP; never trust forwarded headers from other peers.
    value = (request.META.get('HTTP_X_REAL_IP') or peer) if peer in settings.CONTACT_TRUSTED_PROXY_IPS else peer
    try:
        return str(ip_address(value))
    except ValueError:
        return 'unknown'


def allow_contact(request, email, message):
    now = timezone.now()
    limits = (
        ('ip', client_ip(request), 10),
        ('email', email.casefold(), 5),
        ('message', ' '.join(message.split()).casefold(), 1),
    )
    with transaction.atomic():
        ContactThrottle.objects.filter(expires_at__lte=now).delete()
        for scope, identity, maximum in limits:
            key = salted_hmac('rojaswebs-contact-' + scope, identity).hexdigest()
            ContactThrottle.objects.get_or_create(key=key, defaults={'expires_at': now + timedelta(hours=1)})
            if not ContactThrottle.objects.filter(key=key, count__lt=maximum).update(count=F('count') + 1):
                return False
    return True


def verify_turnstile(token):
    if not settings.TURNSTILE_SITE_KEY and not settings.TURNSTILE_SECRET_KEY:
        return True
    if not settings.TURNSTILE_SITE_KEY or not settings.TURNSTILE_SECRET_KEY or not token or len(token) > 2048:
        return False
    try:
        response = requests.post(
            'https://challenges.cloudflare.com/turnstile/v0/siteverify',
            data={'secret': settings.TURNSTILE_SECRET_KEY, 'response': token},
            timeout=5,
        )
        response.raise_for_status()
        result = response.json()
        return (
            isinstance(result, dict)
            and result.get('success') is True
            and result.get('hostname') in settings.TURNSTILE_HOSTNAMES
            and result.get('action') == 'contact'
        )
    except (requests.RequestException, ValueError):
        return False
