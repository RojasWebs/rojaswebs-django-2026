from datetime import timedelta
from html.parser import HTMLParser
import json
from xml.etree import ElementTree

from django.test import TestCase
from django.utils import timezone

from .models import Post


class HeadParser(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.canonicals = []
        self.metadata = {}
        self.schemas = []
        self.schema_text = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'link' and attrs.get('rel') == 'canonical':
            self.canonicals.append(attrs['href'])
        if tag == 'meta':
            self.metadata[attrs.get('property', attrs.get('name'))] = attrs.get('content')
        if tag == 'script' and attrs.get('type') == 'application/ld+json':
            self.schema_text = ''

    def handle_data(self, data):
        if self.schema_text is not None:
            self.schema_text += data

    def handle_endtag(self, tag):
        if tag == 'script' and self.schema_text is not None:
            self.schemas.append(json.loads(self.schema_text))
            self.schema_text = None


class SEOTests(TestCase):
    def setUp(self):
        self.post = Post.objects.create(title='A Django project', slug='django-project', excerpt='A practical project.', body='Public text.', status='published')
        self.draft = Post.objects.create(title='Private draft', slug='private-draft', body='Private text.')
        self.future = Post.objects.create(title='Future post', slug='future-post', body='Future text.', status='published', published_at=timezone.now() + timedelta(days=1))

    def test_public_pages_have_consistent_metadata_on_alias_and_tracking_urls(self):
        for path, canonical in [('/?utm_source=test', '/'), ('/blog/?page=1', '/blog/'), (self.post.get_absolute_url(), self.post.get_absolute_url())]:
            response = self.client.get(path, HTTP_HOST='www.rojaswebs.com')
            self.assertEqual(response.status_code, 200)
            head = HeadParser(response.content.decode())
            self.assertEqual(head.canonicals, ['https://rojaswebs.com' + canonical])
            self.assertEqual(head.metadata['og:url'], head.canonicals[0])
            self.assertTrue(head.metadata['description'])
            self.assertEqual(head.metadata['og:description'], head.metadata['description'])
            self.assertEqual(len(head.schemas), 1)
        article = head.schemas[0]
        self.assertEqual(article['@type'], 'BlogPosting')
        self.assertEqual(article['headline'], self.post.title)
        self.assertEqual(article['datePublished'], self.post.published_at.isoformat())
        self.assertEqual(article['dateModified'], self.post.updated_at.isoformat())
        self.assertEqual(article['author']['name'], 'Edgar Rojas')

    def test_paginated_blog_has_its_own_canonical(self):
        for i in range(6):
            Post.objects.create(title=f'Post {i}', slug=f'post-{i}', body='Text.', status='published')
        response = self.client.get('/blog/?page=2&utm_source=test')
        head = HeadParser(response.content.decode())
        self.assertEqual(head.canonicals, ['https://rojaswebs.com/blog/?page=2'])
        self.assertContains(response, 'Page 2</title>')

    def test_structured_data_cannot_close_script_or_break_meta_attributes(self):
        self.post.title = 'A </script><script>alert(1)</script> & "quoted" title'
        self.post.excerpt = 'A "quoted" description & more.'
        self.post.save()
        response = self.client.get(self.post.get_absolute_url())
        self.assertNotContains(response, '<script>alert(1)</script>')
        head = HeadParser(response.content.decode())
        self.assertEqual(head.schemas[0]['headline'], self.post.title)
        self.assertEqual(head.metadata['description'], self.post.excerpt)

    def test_sitemap_contains_only_public_canonical_pages_and_real_modification_dates(self):
        response = self.client.get('/sitemap.xml', HTTP_HOST='www.rojaswebs.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/xml')
        root = ElementTree.fromstring(response.content)
        ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
        locations = [e.text for e in root.findall('s:url/s:loc', ns)]
        self.assertCountEqual(locations, ['https://rojaswebs.com/', 'https://rojaswebs.com/blog/', 'https://rojaswebs.com' + self.post.get_absolute_url()])
        self.assertEqual(len(root.findall('s:url/s:lastmod', ns)), 1)
        self.assertEqual(self.client.get(self.draft.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get(self.future.get_absolute_url()).status_code, 404)

    def test_empty_blog_sitemap_and_crawler_routes(self):
        self.post.delete()
        response = self.client.get('/sitemap.xml')
        ElementTree.fromstring(response.content)
        robots = self.client.get('/robots.txt')
        self.assertContains(robots, 'Sitemap: https://rojaswebs.com/sitemap.xml')
        self.assertContains(robots, 'Disallow: /admin/')
        self.assertEqual(self.client.head('/sitemap.xml').status_code, 200)
        self.assertEqual(self.client.post('/sitemap.xml').status_code, 405)
        self.assertEqual(self.client.post('/robots.txt').status_code, 405)
