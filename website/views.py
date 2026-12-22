import logging

import resend
from django.conf import settings
from django.contrib import messages
from django.contrib.sitemaps.views import sitemap as django_sitemap
from django.http import HttpResponse
from django.core.paginator import Paginator
from django.db import DatabaseError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_safe

from .contact_security import allow_contact, release_message, verify_turnstile
from .forms import ContactForm
from .models import Post
from .seo import BLOG_DESCRIPTION, BLOG_TITLE, HOME_DESCRIPTION, HOME_TITLE, metadata
from .sitemaps import PostSitemap, StaticSitemap

logger = logging.getLogger(__name__)
# Keep provider timeouts below the application worker timeout.
resend.default_http_client = resend.RequestsClient(timeout=10)


@sensitive_post_parameters()
@require_http_methods(['GET', 'POST', 'HEAD'])
def home(request):
    form = ContactForm(request.POST if request.method == 'POST' else None)
    status = 200
    if request.method == 'POST':
        if not form.is_valid():
            status = 400
        elif form.cleaned_data['website']:
            messages.success(request, 'Thanks! Your message has been sent.')
            return redirect(reverse('website:home') + '#contact')
        elif not verify_turnstile(request.POST.get('cf-turnstile-response', '')):
            form.add_error(None, 'Please complete the bot check and try again.')
            status = 400
        elif not settings.RESEND_API_KEY:
            form.add_error(None, 'Messaging is temporarily unavailable. Please try again later.')
            status = 503
        else:
            data = form.cleaned_data
            try:
                allowed = allow_contact(request, data['email'], data['message'])
            except DatabaseError:
                logger.warning('Contact submission temporarily unavailable.')
                allowed = None
            if allowed is None:
                form.add_error(None, 'Messaging is temporarily unavailable. Please try again later.')
                status = 503
            elif not allowed:
                form.add_error(None, 'Too many attempts. Please try again in an hour.')
                status = 429
            else:
                try:
                    resend.api_key = settings.RESEND_API_KEY
                    result = resend.Emails.send({
                        'from': settings.CONTACT_FROM_EMAIL,
                        'to': [settings.CONTACT_TO_EMAIL],
                        'reply_to': data['email'],
                        'subject': 'RojasWebs website inquiry',
                        'text': f"Name: {data['name']}\nEmail: {data['email']}\n\nMessage:\n{data['message']}",
                    })
                    if not isinstance(result, dict) or not result.get('id'):
                        raise ValueError('No delivery acceptance.')
                except Exception:
                    # Never log provider errors, credentials, or submitted content.
                    logger.warning('Contact email delivery failed.')
                    try:
                        release_message(data['message'])
                    except DatabaseError:
                        logger.warning('Contact retry cleanup failed.')
                    form.add_error(None, 'Your message could not be sent. Please try again later.')
                    status = 503
                else:
                    messages.success(request, 'Thanks! Your message has been sent.')
                    return redirect(reverse('website:home') + '#contact')
    response = render(request, 'website/home.html', {
        'form': form, 'turnstile_site_key': settings.TURNSTILE_SITE_KEY, 'latest_posts': Post.objects.published()[:3],
        **metadata('/', HOME_TITLE, HOME_DESCRIPTION, home=True),
    }, status=status)
    response['Cache-Control'] = 'no-store'
    return response


@require_safe
def blog(request):
    posts = Paginator(Post.objects.published(), 6).get_page(request.GET.get('page'))
    suffix = f' | Page {posts.number}' if posts.number > 1 else ''
    path = reverse('website:blog') + (f'?page={posts.number}' if posts.number > 1 else '')
    return render(request, 'website/blog.html', {
        'page_obj': posts,
        **metadata(path, BLOG_TITLE + suffix, BLOG_DESCRIPTION + (f' Page {posts.number}.' if posts.number > 1 else '')),
    })


@require_safe
def post_detail(request, slug):
    post = get_object_or_404(Post.objects.published(), slug=slug)
    return render(request, 'website/post_detail.html', {
        'post': post, **metadata(post.get_absolute_url(), post.title + ' | RojasWebs', post.summary, post=post),
    })


@require_safe
def sitemap(request):
    return django_sitemap(request, sitemaps={'pages': StaticSitemap, 'posts': PostSitemap}, template_name='website/sitemap.xml')


@require_safe
def robots(request):
    return HttpResponse('User-agent: *\nDisallow: /admin/\n\nSitemap: https://rojaswebs.com/sitemap.xml\n', content_type='text/plain; charset=utf-8')
