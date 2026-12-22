from types import SimpleNamespace

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Post


class CanonicalSitemap(Sitemap):
    protocol = 'https'

    def get_urls(self, page=1, site=None, protocol=None):
        return super().get_urls(page=page, site=SimpleNamespace(domain='rojaswebs.com'), protocol='https')


class StaticSitemap(CanonicalSitemap):
    def items(self):
        return ['website:home', 'website:blog']

    def location(self, item):
        return reverse(item)


class PostSitemap(CanonicalSitemap):
    def items(self):
        return Post.objects.published()

    def lastmod(self, item):
        return item.updated_at
