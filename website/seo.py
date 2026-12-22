import json

from django.templatetags.static import static


SITE_URL = 'https://rojaswebs.com'
HOME_TITLE = 'Edgar Rojas | Web Creator & Django Projects | RojasWebs'
HOME_DESCRIPTION = 'Explore Edgar Rojas’s Django websites, Python projects, and practical web development notes. Open to website projects and entry-level opportunities.'
BLOG_TITLE = 'Django & Web Development Blog | RojasWebs'
BLOG_DESCRIPTION = 'Follow Edgar Rojas’s projects and practical lessons in Django, Python, website security, and building websites with AI assistance.'


def metadata(path, title, description, *, post=None, home=False):
    url = SITE_URL + path
    description = ' '.join(description.split())
    author = {'@type': 'Person', '@id': SITE_URL + '/#edgar', 'name': 'Edgar Rojas', 'url': SITE_URL + '/'}
    if post:
        schema = {
            '@type': 'BlogPosting', '@id': url + '#article', 'url': url,
            'headline': post.title, 'description': description,
            'mainEntityOfPage': {'@type': 'WebPage', '@id': url},
            'datePublished': post.published_at.isoformat(),
            'dateModified': post.updated_at.isoformat(),
            'author': author, 'publisher': author, 'inLanguage': 'en',
        }
    elif home:
        schema = {'@graph': [
            {'@type': 'WebSite', '@id': SITE_URL + '/#website', 'name': 'RojasWebs', 'url': url, 'description': description, 'inLanguage': 'en', 'publisher': author},
            {**author, 'sameAs': ['https://github.com/rojaswebs']},
        ]}
    else:
        schema = {'@type': 'CollectionPage', 'name': title, 'url': url, 'description': description, 'inLanguage': 'en', 'isPartOf': {'@type': 'WebSite', '@id': SITE_URL + '/#website', 'name': 'RojasWebs', 'url': SITE_URL + '/'}}
    schema['@context'] = 'https://schema.org'
    # Safe to embed in a script element even when author-entered text contains HTML.
    encoded = json.dumps(schema, ensure_ascii=False).replace('&', '\\u0026').replace('<', '\\u003C').replace('>', '\\u003E')
    return {'seo': {
        'title': title, 'description': description, 'url': url,
        'type': 'article' if post else 'website',
        'image': SITE_URL + static('website/images/rw-mark-red.png'),
        'schema_json': encoded,
        'published_at': post.published_at if post else None,
        'modified_at': post.updated_at if post else None,
    }}
