from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from xml.etree import ElementTree


ROOT_DIR = Path(__file__).resolve().parents[1]
DIST_DIR = ROOT_DIR / 'dist'
sys.path.insert(0, str(ROOT_DIR))

from build import (  # noqa: E402
    BASE_URL,
    DEFAULT_OG_IMAGE_URL,
    PAGE_BREADCRUMBS,
    PAGE_PRIORITIES,
    PAGE_ROUTES,
    PAGE_SOCIAL_METADATA,
)


SITEMAP_NAMESPACE = {'sitemap': 'http://www.sitemaps.org/schemas/sitemap/0.9'}


EFOR_MESSAGE = 'Merhaba, Efor EF340 / EF341 hakkında bilgi almak istiyorum.'


def fail(message: str) -> None:
    raise AssertionError(message)


def assert_exists(path: Path) -> None:
    if not path.is_file():
        fail(f'Missing build output: {path.relative_to(ROOT_DIR)}')


def get_route_output(public_path: str) -> Path:
    if public_path == '/':
        return DIST_DIR / 'index.html'
    return DIST_DIR / public_path.strip('/') / 'index.html'


def verify_route_outputs() -> None:
    for source_file, public_path in PAGE_ROUTES.items():
        assert_exists(ROOT_DIR / source_file)
        assert_exists(get_route_output(public_path))

    assert_exists(DIST_DIR / '404.html')
    assert_exists(DIST_DIR / 'robots.txt')
    assert_exists(DIST_DIR / 'sitemap.xml')
    assert_exists(DIST_DIR / 'css' / 'style.css')


def verify_sitemap() -> None:
    sitemap = ElementTree.parse(DIST_DIR / 'sitemap.xml')
    locations = [
        element.text
        for element in sitemap.findall('sitemap:url/sitemap:loc', SITEMAP_NAMESPACE)
    ]
    expected = [f'{BASE_URL}{public_path}' for public_path in PAGE_ROUTES.values()]

    if locations != expected:
        fail('Sitemap URLs do not match the configured public routes.')
    if len(locations) != len(set(locations)):
        fail('Sitemap contains duplicate URLs.')

    robots_text = (DIST_DIR / 'robots.txt').read_text(encoding='utf-8')
    if f'Sitemap: {BASE_URL}/sitemap.xml' not in robots_text:
        fail('robots.txt does not point to the generated sitemap.')


def verify_vercel_routes() -> None:
    configuration = json.loads((ROOT_DIR / 'vercel.json').read_text(encoding='utf-8'))
    rewrites = {rule['source'] for rule in configuration.get('rewrites', [])}
    redirects = {
        rule['source']: rule
        for rule in configuration.get('redirects', [])
    }

    for source_file, public_path in PAGE_ROUTES.items():
        if public_path != '/' and public_path not in rewrites:
            fail(f'Missing Vercel rewrite for {public_path}.')
        if source_file != 'index.html':
            redirect = redirects.get(f'/{source_file}')
            if not redirect or redirect.get('destination') != public_path:
                fail(f'Missing legacy redirect for /{source_file}.')
        if public_path == '/':
            continue
        slash_redirect = redirects.get(f'{public_path}/')
        if (
            not slash_redirect
            or slash_redirect.get('destination') != public_path
            or slash_redirect.get('permanent') is not True
        ):
            fail(f'Missing permanent trailing-slash redirect for {public_path}.')


def verify_ataker_brand_and_redirect() -> None:
    """The pump brand is Ataker; the old misspelled product URL must keep redirecting."""
    old_path = '/urunler/atiker-apm-0300-deterjan-parlatici-pompasi'
    new_path = '/urunler/ataker-apm-0300-deterjan-parlatici-pompasi'
    rules = (ROOT_DIR / 'cloudflare' / '_redirects').read_text(encoding='utf-8').splitlines()
    configuration = json.loads((ROOT_DIR / 'vercel.json').read_text(encoding='utf-8'))
    vercel_rules = {rule['source']: rule for rule in configuration.get('redirects', [])}
    for source in (old_path, f'{old_path}/'):
        if f'{source} {new_path} 301' not in rules:
            fail(f'Missing Cloudflare redirect from {source}.')
        if vercel_rules.get(source, {}).get('destination') != new_path:
            fail(f'Missing Vercel redirect from {source}.')
    for public_path in PAGE_ROUTES.values():
        html = get_route_output(public_path).read_text(encoding='utf-8')
        if 'Atiker' in html or old_path in html:
            fail(f'Misspelled pump brand or old product URL remains on {public_path}.')


def verify_canonical_host_redirect() -> None:
    configuration = json.loads((ROOT_DIR / 'vercel.json').read_text(encoding='utf-8'))
    expected_source = '/:path*'
    expected_destination = f'{BASE_URL}/:path*'
    for rule in configuration.get('redirects', []):
        host_conditions = rule.get('has', [])
        if (
            rule.get('source') == expected_source
            and rule.get('destination') == expected_destination
            and rule.get('permanent') is True
            and any(
                condition.get('type') == 'host'
                and condition.get('value') == 'www.dozatech.com.tr'
                for condition in host_conditions
            )
        ):
            return
    fail('Missing permanent www-to-apex redirect that preserves the path and query.')


def verify_business_service_copy() -> None:
    homepage = get_route_output('/').read_text(encoding='utf-8')
    required_copy = (
        'yaklaşık 30 yıllık teknik deneyimimizle',
        'Dozaj pompalarının montaj, bakım ve onarım hizmetini',
        'Endüstriyel bulaşık makineleri de satıyoruz.',
    )
    for phrase in required_copy:
        if phrase not in homepage:
            fail(f'Missing business service boundary copy: {phrase}')
    if 'Kimyasal israfını sıfırlayan' in homepage:
        fail('Unsupported zero-waste claim remains in generated homepage copy.')
    generated_html = '\n'.join(
        path.read_text(encoding='utf-8')
        for path in DIST_DIR.rglob('*.html')
    ).casefold()
    unsupported_claims = (
        'enerji tasarrufu sağlar',
        'enerji tüketimi azalır',
        'enerji verimli',
        'tasarruf sağlayan',
        'maliyetlerini düşürecek',
        '"pricerange"',
    )
    for claim in unsupported_claims:
        if claim in generated_html:
            fail(f'Unsupported price or savings claim remains: {claim}')


def verify_homepage_commercial_priority() -> None:
    homepage = get_route_output('/').read_text(encoding='utf-8')
    headings = re.findall(r'<h3\b[^>]*>(.*?)</h3>', homepage)
    priority_headings = (
        'Endüstriyel Bulaşık Makinesi Kimyasalları',
        'Dozaj Pompaları ve Otomasyon',
        'Endüstriyel Bulaşık Makineleri',
    )
    positions = [headings.index(heading) if heading in headings else -1 for heading in priority_headings]
    if -1 in positions or positions != sorted(positions):
        fail('Homepage product cards do not follow chemical, pump, then dishwasher priority.')


def verify_chemical_offer_copy() -> None:
    homepage = get_route_output('/').read_text(encoding='utf-8')
    category = get_route_output('/urunler/kimyasallar').read_text(encoding='utf-8')
    chemical_groups = (
        'Endüstriyel bulaşık makinesi deterjanı',
        'Parlatıcı',
        'Yağ sökücü',
        'Kireç sökücü',
    )
    for group in chemical_groups:
        if group.casefold() not in homepage.casefold():
            fail(f'Missing homepage chemical group: {group}.')
        if group.casefold() not in category.casefold():
            fail(f'Missing chemical category group: {group}.')

    required_offer_copy = (
        'Düzenli Kimyasal Tedarikinde Pompa ve Bakım Desteği',
        'Tedarik ve Destek Koşullarını Görüşelim',
        'desteğin kapsam ve koşullarını görüşmede netleştiriyoruz',
    )
    for phrase in required_offer_copy:
        if phrase.casefold() not in homepage.casefold():
            fail(f'Missing qualified chemical support copy: {phrase}.')

    support_links = re.findall(r'<a\b[^>]*href="([^"]*wa\.me/[^"]*)"[^>]*>(.*?)</a>', homepage, re.DOTALL)
    if not any(
        'Düzenli Kimyasal Tedarikinde Pompa ve Bakım Desteği'.casefold() in link_text.casefold()
        or 'Tedarik ve Destek Koşullarını Görüşelim'.casefold() in link_text.casefold()
        for _, link_text in support_links
    ):
        fail('The support CTA must use the existing WhatsApp number and a prepared message.')
    if not any('905322063859' in href and 'whatsapp_click' in homepage for href, _ in support_links):
        fail('The prepared WhatsApp support CTA is missing or does not retain WhatsApp event tracking.')
    prepared_messages = [
        parse_qs(urlparse(href).query).get('text', [''])[0]
        for href, link_text in support_links
        if 'Tedarik ve Destek Koşullarını Görüşelim'.casefold() in link_text.casefold()
    ]
    expected_message = 'Merhaba, düzenli kimyasal tedariki ve pompa desteği koşulları hakkında görüşmek istiyorum.'
    if expected_message not in prepared_messages:
        fail('The support WhatsApp message is missing or incorrectly URL encoded.')

    for html in (homepage, category):
        forbidden_claims = ('ücretsiz kargo', 'sınırsız ücretsiz bakım', 'türkiye geneli servis', 'ücretsiz teslimat')
        if any(claim in html.casefold() for claim in forbidden_claims):
            fail('An unsupported delivery or unconditional service claim remains.')


def verify_chemical_category_cards() -> None:
    category = get_route_output('/urunler/kimyasallar').read_text(encoding='utf-8')
    cards = re.findall(r'<article\b[^>]*>(.*?)</article>', category, flags=re.DOTALL)
    expected_products = {
        'Endüstriyel bulaşık makinesi deterjanı': (
            'Endüstriyel bulaşık makinelerinde kullanılan Efor EF340 deterjan. Ambalaj: 20 L bidon.',
            'Merhaba, Efor EF340 / EF341 hakkında bilgi almak istiyorum.',
        ),
        'Parlatıcı': (
            'Bulaşık yıkama sürecinin durulama aşaması için Efor EF341 parlatıcı. Ambalaj: 20 L bidon.',
            'Merhaba, Efor EF340 / EF341 hakkında bilgi almak istiyorum.',
        ),
        'Yağ sökücü': (
            'Yağlı kirlerin temizliğine yönelik ayrı bir kimyasal ürün grubudur.',
            'Merhaba, yağ sökücü tedariki hakkında görüşmek istiyorum.',
        ),
        'Kireç sökücü': (
            'Kireç birikimlerinin giderilmesine yönelik kimyasal ürün grubudur.',
            'Merhaba, kireç sökücü tedariki hakkında görüşmek istiyorum.',
        ),
    }
    if len(cards) != 4:
        fail(f'Expected four chemical category cards, found {len(cards)}.')

    for card, (product, (description, expected_message)) in zip(cards, expected_products.items()):
        if product.casefold() not in card.casefold():
            fail(f'Chemical category card is missing the {product} heading.')
        description_match = re.search(r'<p\b[^>]*>(.*?)</p>', card, flags=re.DOTALL)
        if not description_match or re.sub(r'<[^>]+>', '', description_match.group(1)).strip() != description:
            fail(f'The {product} card needs the expected concise purpose description.')

        links = re.findall(r'<a\b[^>]*href="([^"]*wa\.me/[^"]*)"[^>]*>(.*?)</a>', card, re.DOTALL)
        if len(links) != 1:
            fail(f'The {product} card must have one WhatsApp offer link.')
        href, link_text = links[0]
        if '905322063859' not in href or 'Teklif' not in link_text:
            fail(f'The {product} card WhatsApp CTA does not preserve the number or offer label.')
        message = parse_qs(urlparse(href).query).get('text', [''])[0].casefold()
        if message != expected_message.casefold():
            fail(f'The {product} card has the wrong or unencoded WhatsApp message.')

    if '/assets/images/kirecsokucu.webp' not in cards[3]:
        fail('The existing kireç sökücü product photo must remain on its category card.')
    if '/urunler/endustriyel-kirec-sokucu' not in cards[3]:
        fail('The kireç sökücü detail page link was removed.')
    degreaser_card = cards[2].casefold()
    if 'bulaşık makinesinin içine' in degreaser_card or 'makineye dozaj' in degreaser_card:
        fail('The degreaser card must not present the product as being dosed into a dishwasher.')

    required_support = (
        'Düzenli Kimyasal Tedarikinde Pompa ve Bakım Desteği',
        'ücretsiz pompa temini ve pompa bakım desteği sunulabilir',
        'Desteğin kapsam ve koşullarını görüşmede netleştiriyoruz',
        'Tedarik ve Destek Koşullarını Görüşelim',
    )
    for phrase in required_support:
        if phrase.casefold() not in category.casefold():
            fail(f'The chemical category page is missing aligned support copy: {phrase}.')

    css_source = (ROOT_DIR / 'src' / 'css' / 'input.css').read_text(encoding='utf-8')
    if '.chemical-category-page .whatsapp-float' not in css_source:
        fail('The mobile floating WhatsApp button must not cover the chemical card content.')


def verify_homepage_heading_and_share_metadata() -> None:
    homepage = get_route_output('/').read_text(encoding='utf-8')
    if '<h1' not in homepage or 'Endüstriyel Temizlik Kimyasalları ve Dozaj Sistemleri' not in homepage:
        fail('Homepage H1 does not describe the confirmed chemical and dosing offer.')
    if 'İstanbul için' in homepage or 'İstanbul’daki restoran' in homepage or "İstanbul'daki restoran" in homepage:
        fail('Homepage metadata or hero copy still restricts the offer to Istanbul.')
    expected_description = 'Restoran, otel ve kafeler için deterjan, parlatıcı, yağ sökücü ve kireç sökücü tedariki; dozaj pompası satışı, montajı, bakımı ve onarımı. Teklif alın.'
    for marker in ('name="description"', 'property="og:description"', 'name="twitter:description"'):
        match = re.search(rf'<meta\s+{re.escape(marker)}\s+content="([^"]*)"', homepage)
        if not match or match.group(1) != expected_description:
            fail(f'Homepage {marker} does not match the confirmed offer description.')
    for restrictive in ('ana pazarımızdır', 'kapsamına göre değerlendirilir', 'tamir veya bakım hizmeti sunmuyoruz', 'tamiri ve onarımı yapmıyoruz', 'her bölgesine ulaşıyoruz'):
        if restrictive in homepage:
            fail(f'Restrictive or negative service copy must not appear on the homepage: {restrictive}')


def verify_canonical_url_origins() -> None:
    for public_path in PAGE_ROUTES.values():
        html = get_route_output(public_path).read_text(encoding='utf-8')
        canonical_urls = re.findall(r'<link rel="canonical" href="([^"]+)"', html)
        social_urls = re.findall(r'<meta property="og:url" content="([^"]+)"', html)
        expected_url = f'{BASE_URL}{public_path}'
        if canonical_urls != [expected_url]:
            fail(f'Canonical URL is missing, duplicated, or incorrect on {public_path}.')
        if social_urls != [expected_url]:
            fail(f'Open Graph URL is missing, duplicated, or incorrect on {public_path}.')
        site_urls = re.findall(r'https?://(?:www\.)?dozatech\.com\.tr[^"\s<]*', html)
        if any(not url.startswith(BASE_URL) for url in site_urls):
            fail(f'Generated metadata or structured data uses a non-canonical origin on {public_path}.')


def verify_default_branch_ci() -> None:
    workflow = (ROOT_DIR / '.github' / 'workflows' / 'main.yml').read_text(encoding='utf-8')
    if 'name: DOZATECH Web CI' not in workflow:
        fail('The repository build workflow is not named DOZATECH Web CI.')
    for event_name in ('push', 'pull_request'):
        match = re.search(
            rf'(?m)^  {event_name}:\s*\n    branches:\s*\[([^\]]+)\]',
            workflow,
        )
        if not match or 'главно' not in {branch.strip() for branch in match.group(1).split(',')}:
            fail(f'DOZATECH Web CI does not run on {event_name} for the default branch главно.')


def verify_vercel_build_config() -> None:
    configuration = json.loads((ROOT_DIR / 'vercel.json').read_text(encoding='utf-8'))
    if configuration.get('buildCommand') != 'npm run build':
        fail('Vercel build command must run npm run build.')
    if configuration.get('outputDirectory') != 'dist':
        fail('Vercel output directory must be dist/.')
    if configuration.get('installCommand') != 'npm ci':
        fail('Vercel must install from the lockfile with npm ci.')


def verify_generated_html() -> None:
    for public_path in PAGE_ROUTES.values():
        html = get_route_output(public_path).read_text(encoding='utf-8')
        if 'href="dist/css/style.css"' in html:
            fail(f'Root-relative CSS path was not generated for {public_path}.')


def verify_analytics_injection() -> None:
    for public_path in PAGE_ROUTES.values():
        html = get_route_output(public_path).read_text(encoding='utf-8')
        analytics_script_count = html.count('googletagmanager.com/gtag/js?id=G-QBSSV93GCS')
        if analytics_script_count != 1:
            fail(f'Expected one GA4 loader on {public_path}, found {analytics_script_count}.')
        if html.count("window.gtag('config', 'G-QBSSV93GCS')") != 1:
            fail(f'Expected one GA4 config call on {public_path}.')
        if "sendEvent('cta_click'" not in html:
            fail(f'CTA tracking handler is missing on {public_path}.')
        if 'connect-src' not in html or 'https://formspree.io' not in html:
            fail(f'Formspree is not allowed by the generated CSP on {public_path}.')

    home_html = get_route_output('/').read_text(encoding='utf-8')
    for required_handler in ("sendEvent('form_start'", "sendEvent('form_success'", "sendEvent('form_error'"):
        if required_handler not in home_html:
            fail(f'Missing form analytics handler: {required_handler}.')


def verify_seo_enrichment() -> None:
    for source_file, metadata in PAGE_SOCIAL_METADATA.items():
        html = get_route_output(PAGE_ROUTES[source_file]).read_text(encoding='utf-8')
        for marker in ('og:type', 'og:url', 'og:title', 'og:description', 'og:image'):
            if marker not in html:
                fail(f'Missing social metadata {marker} on {PAGE_ROUTES[source_file]}.')
        if 'twitter:card' not in html or 'twitter:image' not in html:
            fail(f'Missing Twitter metadata on {PAGE_ROUTES[source_file]}.')

    for source_file in PAGE_BREADCRUMBS:
        html = get_route_output(PAGE_ROUTES[source_file]).read_text(encoding='utf-8')
        if '"BreadcrumbList"' not in html:
            fail(f'Missing BreadcrumbList schema on {PAGE_ROUTES[source_file]}.')


def verify_mobile_and_security_output() -> None:
    for public_path in PAGE_ROUTES.values():
        html = get_route_output(public_path).read_text(encoding='utf-8')
        if html.count('id="mobile-menu-btn"') != 1 or html.count('id="mobile-menu"') != 1:
            fail(f'Expected one accessible mobile menu on {public_path}.')
        if 'aria-controls="mobile-menu"' not in html or 'aria-expanded="false"' not in html:
            fail(f'Mobile menu accessibility attributes are missing on {public_path}.')
        blank_links = re.findall(r'<a\b[^>]*target="_blank"[^>]*>', html, flags=re.IGNORECASE)
        if any('rel=' not in anchor.lower() for anchor in blank_links):
            fail(f'External blank link without rel protection on {public_path}.')
        image_tags = re.findall(r'<img\b[^>]*>', html, flags=re.IGNORECASE)
        if any('decoding="async"' not in image.lower() for image in image_tags):
            fail(f'Image decoding hint is missing on {public_path}.')
        if 'fonts.googleapis.com' in html and 'rel="preconnect"' not in html:
            fail(f'Font preconnect hint is missing on {public_path}.')

    css = (DIST_DIR / 'css' / 'style.css').read_text(encoding='utf-8')
    if 'prefers-reduced-motion' not in css:
        fail('Reduced-motion CSS support is missing.')


def verify_mobile_detail_navigation() -> None:
    detail_paths = (
        '/cozumler/restoranlar-icin-bulasik-yikama-ve-dozaj-sistemleri',
        '/urunler/seko-pr4-deterjan-pompasi',
    )
    for public_path in detail_paths:
        html = get_route_output(public_path).read_text(encoding='utf-8')
        match = re.search(
            r'<nav\b[^>]*aria-label="Ana menü"[^>]*class="([^"]+)"',
            html,
        )
        if not match or 'hidden' not in match.group(1) or 'md:flex' not in match.group(1):
            fail(f'Header navigation is not desktop-only on {public_path}.')


def verify_seko_faq_alignment() -> None:
    public_path = '/urunler/seko-pr4-deterjan-pompasi'
    html = get_route_output(public_path).read_text(encoding='utf-8')
    expected_question = 'Montaj öncesi hangi bilgi gerekir?'
    if f'"name":"{expected_question}"' not in html:
        fail(f'Seko FAQ schema is not aligned with visible content on {public_path}.')


def verify_pump_page_content() -> None:
    public_path = '/urunler/dozaj-pompalari'
    html = get_route_output(public_path).read_text(encoding='utf-8')

    title_match = re.search(r'<title>(.*?)</title>', html)
    if not title_match or len(title_match.group(1)) > 60:
        fail(f'Pump page title is missing or longer than 60 characters on {public_path}.')

    description_match = re.search(r'<meta name="description"\s+content="([^"]*)"', html)
    if not description_match:
        fail(f'Pump page meta description is missing on {public_path}.')
    description = description_match.group(1)
    if not 150 <= len(description) <= 160:
        fail(f'Pump page meta description must be 150-160 characters, found {len(description)}.')
    for keyword in ('dozaj pompası', 'bulaşık makinesi', 'montaj'):
        if keyword not in description.casefold():
            fail(f'Pump page meta description is missing the keyword: {keyword}.')

    required_headings = (
        'Dozaj Pompası Nedir?',
        'Hangi Pompa Bana Uygun?',
        'Sık Sorulan Sorular',
        'Pompa için teklif alın',
    )
    for heading in required_headings:
        if heading not in html:
            fail(f'Pump page is missing the section or CTA: {heading}.')

    visible_faq = re.findall(
        r'<details\b[^>]*>\s*<summary[^>]*>(.*?)</summary>\s*<p[^>]*>(.*?)</p>\s*</details>',
        html,
        flags=re.DOTALL,
    )
    faq_schemas = [
        json.loads(block)
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, flags=re.DOTALL)
        if '"FAQPage"' in block
    ]
    if len(visible_faq) != 4 or len(faq_schemas) != 1:
        fail('Pump page must have four visible FAQ items and one FAQPage schema.')
    schema_items = [
        (entry['name'], entry['acceptedAnswer']['text'])
        for entry in faq_schemas[0]['mainEntity']
    ]
    if visible_faq != schema_items:
        fail('Pump page FAQPage schema does not match the visible FAQ text.')

    forbidden_phrases = (
        'tamir',
        'hizmet vermiyoruz',
        'garanti',
        'en iyi',
        'istanbul',
        'ücretsiz',
    )
    casefolded = html.casefold()
    for phrase in forbidden_phrases:
        if phrase in casefolded:
            fail(f'Pump page contains a forbidden phrase: {phrase}.')


def verify_service_page_content() -> None:
    public_path = '/hizmetler/dozaj-pompasi-montaj-bakim-onarim'
    html = get_route_output(public_path).read_text(encoding='utf-8')

    title_match = re.search(r'<title>(.*?)</title>', html)
    if not title_match or title_match.group(1) != 'Dozaj Pompası Montajı, Bakımı ve Onarımı | DOZATECH':
        fail(f'Service page title is missing or incorrect on {public_path}.')
    if len(title_match.group(1)) > 60:
        fail(f'Service page title is longer than 60 characters on {public_path}.')

    description_match = re.search(r'<meta name="description"\s+content="([^"]*)"', html)
    if not description_match or not 150 <= len(description_match.group(1)) <= 160:
        fail(f'Service page meta description must be 150-160 characters on {public_path}.')

    required_copy = (
        '<h1 class="text-4xl font-extrabold primary-text mb-4">Dozaj Pompası Montajı, Bakımı ve Onarımı</h1>',
        '>Montaj</h2>',
        '>Bakım</h2>',
        '>Onarım</h2>',
        '>İlgili Sayfalar</h2>',
        '>Sık Sorulan Sorular</h2>',
        'Düzenli kimyasal tedarikini Dozatech’ten yapan müşterilere ücretsiz pompa temini ve pompa bakım desteği sunulabilir. Desteğin kapsam ve koşullarını görüşmede netleştiriyoruz.',
        'Montaj veya bakım için yazın',
        'tel:+905322063859',
        '/assets/images/montaj_korumali_hortum.webp',
        '/assets/images/montaj_pompa_setleri.webp',
    )
    for phrase in required_copy:
        if phrase not in html:
            fail(f'Service page is missing required copy or element: {phrase[:60]}.')

    internal_links = (
        '/urunler/dozaj-pompalari',
        '/urunler/seko-pr4-deterjan-pompasi',
        '/urunler/ataker-apm-0300-deterjan-parlatici-pompasi',
        '/urunler/kimyasallar',
    )
    for link in internal_links:
        if f'href="{link}"' not in html:
            fail(f'Service page is missing internal link: {link}.')

    if 'wa.me/905322063859' not in html:
        fail(f'Service page CTA does not use the WhatsApp number on {public_path}.')

    visible_faq = re.findall(
        r'<details\b[^>]*>\s*<summary[^>]*>(.*?)</summary>\s*<p[^>]*>(.*?)</p>\s*</details>',
        html,
        flags=re.DOTALL,
    )
    schemas = [
        json.loads(block)
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, flags=re.DOTALL)
    ]
    faq_schemas = [schema for schema in schemas if schema.get('@type') == 'FAQPage']
    service_schemas = [schema for schema in schemas if schema.get('@type') == 'Service']
    if len(visible_faq) != 4 or len(faq_schemas) != 1:
        fail('Service page must have four visible FAQ items and one FAQPage schema.')
    schema_items = [
        (entry['name'], entry['acceptedAnswer']['text'])
        for entry in faq_schemas[0]['mainEntity']
    ]
    if visible_faq != schema_items:
        fail('Service page FAQPage schema does not match the visible FAQ text.')
    if len(service_schemas) != 1 or service_schemas[0].get('provider', {}).get('@id') != 'https://dozatech.com.tr/#organization':
        fail('Service page Service schema must reference the Organization by its @id.')

    casefolded = html.casefold()
    for phrase in ('tamir', 'servis', 'hizmet vermiyoruz', 'garanti', 'en iyi', 'istanbul', '30 yıl'):
        if phrase in casefolded:
            fail(f'Service page contains a forbidden phrase: {phrase}.')
    if casefolded.count('ücretsiz') != 1:
        fail('Service page must mention free pump support exactly once, in the qualified support sentence.')

    home_html = get_route_output('/').read_text(encoding='utf-8')
    if home_html.count(f'href="{public_path}"') < 2:
        fail('Homepage must link to the service page from the service card and the footer.')
    pump_html = get_route_output('/urunler/dozaj-pompalari').read_text(encoding='utf-8')
    if f'href="{public_path}"' not in pump_html:
        fail('Pump page must link to the service page.')


def verify_target_metadata() -> None:
    expected_metadata = {
        '/': (
            'Endüstriyel Temizlik Kimyasalı ve Dozaj Pompası | DOZATECH',
            'Restoran, otel ve kafeler için deterjan, parlatıcı, yağ sökücü ve kireç sökücü tedariki; dozaj pompası satışı, montajı, bakımı ve onarımı. Teklif alın.',
        ),
        '/urunler': (
            'Endüstriyel Kimyasal ve Dozaj Pompası Ürünleri | DOZATECH',
            'Restoran, otel ve kafeler için endüstriyel deterjan, parlatıcı, yağ sökücü ve kireç sökücü tedariki; dozaj pompası satışı ve montajı.',
        ),
        '/urunler/bulasik-makineleri': (
            'Endüstriyel Bulaşık Makineleri | DOZATECH',
            'Electrolux, Öztiryakiler ve giyotin tip endüstriyel bulaşık makineleri. Restoranlar, oteller ve toplu yemekhaneler için yıkama çözümleri.',
        ),
        '/urunler/kimyasallar': (
            'Bulaşık Makinesi Kimyasalları: Efor EF340, EF341 | DOZATECH',
            'Endüstriyel bulaşık makinesi deterjanı Efor EF340 ve parlatıcı Efor EF341 (20 L). Sipariş için WhatsApp\'tan yazın.',
        ),
    }
    for public_path, (title, description) in expected_metadata.items():
        html = get_route_output(public_path).read_text(encoding='utf-8')
        if f'<title>{title}</title>' not in html:
            fail(f'Target title is not generated for {public_path}.')
        if f'<meta name="description" content="{description}">' not in html:
            fail(f'Target description is not generated for {public_path}.')

    homepage_metadata = PAGE_SOCIAL_METADATA['index.html']
    if homepage_metadata[1:3] != expected_metadata['/']:
        fail('Homepage build.py social metadata differs from the expected title and description.')

    for public_path, source_file in (('/', 'index.html'), ('/urunler/kimyasallar', 'urunler_kimyasallar.html')):
        source = (ROOT_DIR / source_file).read_text(encoding='utf-8')
        generated = get_route_output(public_path).read_text(encoding='utf-8')
        metadata = PAGE_SOCIAL_METADATA[source_file]
        expected_title = metadata[1]
        expected_description = metadata[2]
        if f'<title>{expected_title}</title>' not in source:
            fail(f'Source title differs from build.py metadata on {public_path}.')
        for tag in ('og:title', 'twitter:title'):
            if not re.search(rf'<meta\s+(?:property|name)="{tag}"\s+content="{re.escape(expected_title)}"', source):
                fail(f'Source {tag} differs from build.py metadata on {public_path}.')
        for tag in ('og:description', 'twitter:description'):
            if not re.search(rf'<meta\s+(?:property|name)="{tag}"\s+content="{re.escape(expected_description)}"', source):
                fail(f'Source {tag} differs from build.py metadata on {public_path}.')
        for tag in ('og:title', 'twitter:title'):
            if not re.search(rf'<meta\s+(?:property|name)="{tag}"\s+content="{re.escape(expected_title)}"', generated):
                fail(f'Generated {tag} differs from build.py metadata on {public_path}.')
        for tag in ('og:description', 'twitter:description'):
            if not re.search(rf'<meta\s+(?:property|name)="{tag}"\s+content="{re.escape(expected_description)}"', generated):
                fail(f'Generated {tag} differs from build.py metadata on {public_path}.')

    category = get_route_output('/urunler/kimyasallar').read_text(encoding='utf-8')
    item_lists = [
        json.loads(block)
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', category, re.DOTALL)
        if '"@type": "ItemList"' in block
    ]
    if not item_lists or [item.get('name') for item in item_lists[0].get('itemListElement', [])] != [
        'Efor EF340 Endüstriyel bulaşık makinesi deterjanı',
        'Efor EF341 Parlatıcı',
        'Yağ sökücü',
        'Kireç sökücü',
    ]:
        fail('Chemical category structured data does not list exactly the confirmed groups.')


def verify_efor_product_copy() -> None:
    category = get_route_output('/urunler/kimyasallar').read_text(encoding='utf-8')
    visible_text = re.sub(r'<script\b.*?</script>', ' ', category, flags=re.DOTALL | re.IGNORECASE)
    visible_text = re.sub(r'<[^>]+>', ' ', visible_text)

    for phrase in (
        'Efor EF340',
        'Efor EF341',
        '20 L',
        'Bulaşık Makinesi Kimyasalları: Efor EF340, EF341',
    ):
        if phrase not in category:
            fail(f'Chemicals page is missing the Efor product copy: {phrase}.')
    if 'Bulaşık Makinesi Kimyasalları' not in category:
        fail('Chemicals page title must contain Bulaşık Makinesi Kimyasalları.')
    for phrase in (
        'Teslimat',
        'aynı gün veya ertesi gün',
        'Minimum sipariş',
        '2 adet Efor EF340 deterjan ve 1 adet Efor EF341 parlatıcı',
    ):
        if phrase not in visible_text:
            fail(f'Chemicals page is missing the delivery or minimum order copy: {phrase}.')

    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', category, flags=re.DOTALL):
        schema = json.loads(block)
        if schema.get('@type') == 'Product':
            fail('Chemicals page must not emit incomplete Product structured data without offers or reviews.')

    wa_hrefs = re.findall(r'<a\b[^>]*href="([^"]*wa\.me/[^"]*)"', category)
    prepared_messages = [
        parse_qs(urlparse(href).query).get('text', [''])[0]
        for href in wa_hrefs
        if '905322063859' in href
    ]
    if prepared_messages.count(EFOR_MESSAGE) < 3:
        fail('Both Efor product cards and the order CTA must use the prepared WhatsApp message.')

    lowered = visible_text.casefold()
    forbidden = (
        'tek adreste',
        'maksimum',
        'en kaliteli',
        'en iyi',
        'konum',
        'yakın',
        'tamir',
        'servis',
        'bakım yapmıyoruz',
        'sertifika',
        'klor',
        'konsantrasyon',
    )
    for phrase in forbidden:
        if phrase in lowered:
            fail(f'Chemicals page contains a forbidden phrase: {phrase}.')
    if re.search(r'\bph\b', lowered):
        fail('Chemicals page contains an unverified pH claim.')
    for symbol in ('\u2014', '\u2013', '!'):
        if symbol in visible_text:
            fail(f'Chemicals page contains a forbidden punctuation mark: {symbol!r}.')

    for public_path in ('/', '/urunler'):
        html = get_route_output(public_path).read_text(encoding='utf-8')
        if 'Efor EF340' not in html or 'Efor EF341' not in html:
            fail(f'Product names are not consistent on {public_path}.')
        for phrase in (
            'tek adreste',
            'maksimum',
            'en kaliteli',
            'bulaşık makinesi tamir',
            'bulaşık makinelerinin tamir',
            'bulaşık makinesi bakım',
            'bulaşık makinelerinin bakım',
            'bakım yapmıyoruz',
        ):
            if phrase in html.casefold():
                fail(f'{public_path} contains a forbidden phrase: {phrase}.')


def verify_category_schema_types() -> None:
    category_paths = (
        '/urunler/bulasik-makineleri',
        '/urunler/kimyasallar',
        '/urunler/dozaj-pompalari',
    )
    for public_path in category_paths:
        html = get_route_output(public_path).read_text(encoding='utf-8')
        schemas = [
            json.loads(block)
            for block in re.findall(
                r'<script type="application/ld\+json">(.*?)</script>',
                html,
                flags=re.DOTALL,
            )
        ]
        item_lists = [schema for schema in schemas if schema.get('@type') == 'ItemList']
        if not item_lists:
            fail(f'Missing ItemList schema on {public_path}.')
        if any(
            item.get('@type') == 'Product'
            for schema in item_lists
            for item in schema.get('itemListElement', [])
        ):
            fail(f'Category ItemList contains Product rich-result items on {public_path}.')
        if not any(schema.get('@type') == 'BreadcrumbList' for schema in schemas):
            fail(f'BreadcrumbList schema was lost on {public_path}.')


def verify_vercel_headers() -> None:
    configuration = json.loads((ROOT_DIR / 'vercel.json').read_text(encoding='utf-8'))
    header_rules = configuration.get('headers', [])
    security_keys = {
        header['key']
        for rule in header_rules
        for header in rule.get('headers', [])
    }
    required_keys = {
        'Strict-Transport-Security',
        'X-Content-Type-Options',
        'X-Frame-Options',
        'Referrer-Policy',
        'Permissions-Policy',
        'Content-Security-Policy',
    }
    if not required_keys.issubset(security_keys):
        fail('Vercel security headers are incomplete.')

    asset_rules = [rule for rule in header_rules if rule.get('source') in {'/assets/(.*)', '/css/(.*)'}]
    if len(asset_rules) != 2:
        fail('Immutable cache rules for assets and CSS are incomplete.')


def verify_new_routes_sitemap_and_breadcrumbs() -> None:
    expected_new_routes = {
        'urun_yag_sokucu.html': ('/urunler/endustriyel-yag-sokucu', '0.7'),
        'rehber_dozaj_ayari.html': ('/rehber/bulasik-makinesi-deterjan-dozaji-nasil-ayarlanir', '0.6'),
        'rehber_peristaltik_pompa.html': ('/rehber/peristaltik-dozaj-pompasi-nedir', '0.6'),
        'rehber_kirec.html': ('/rehber/bulasik-makinesinde-kirec-nasil-onlenir', '0.6'),
    }
    for source_file, (public_path, priority) in expected_new_routes.items():
        if PAGE_ROUTES.get(source_file) != public_path:
            fail(f'Missing or incorrect PAGE_ROUTES entry for {source_file}.')
        if PAGE_PRIORITIES.get(source_file) != priority:
            fail(f'Incorrect PAGE_PRIORITIES entry for {source_file}.')
        if source_file not in PAGE_SOCIAL_METADATA:
            fail(f'Missing PAGE_SOCIAL_METADATA entry for {source_file}.')
        if source_file not in PAGE_BREADCRUMBS:
            fail(f'Missing PAGE_BREADCRUMBS entry for {source_file}.')

    sitemap = ElementTree.parse(DIST_DIR / 'sitemap.xml')
    sitemap_entries = {
        url.findtext('sitemap:loc', default='', namespaces=SITEMAP_NAMESPACE): url.findtext(
            'sitemap:priority', default='', namespaces=SITEMAP_NAMESPACE
        )
        for url in sitemap.findall('sitemap:url', SITEMAP_NAMESPACE)
    }
    for public_path, priority in expected_new_routes.values():
        full_url = f'{BASE_URL}{public_path}'
        if sitemap_entries.get(full_url) != priority:
            fail(f'Sitemap entry or priority is invalid for {full_url}.')

    for source_file, expected_crumbs in PAGE_BREADCRUMBS.items():
        public_path = PAGE_ROUTES[source_file]
        html = get_route_output(public_path).read_text(encoding='utf-8')
        schemas = [
            json.loads(block)
            for block in re.findall(
                r'<script type="application/ld\+json">(.*?)</script>',
                html,
                flags=re.DOTALL,
            )
        ]
        breadcrumb_schemas = [
            schema for schema in schemas if schema.get('@type') == 'BreadcrumbList'
        ]
        if not breadcrumb_schemas:
            fail(f'Missing BreadcrumbList JSON-LD on {public_path}.')
        elements = breadcrumb_schemas[0].get('itemListElement', [])
        if len(elements) != len(expected_crumbs):
            fail(f'Breadcrumb item count mismatch on {public_path}.')
        for index, ((expected_name, expected_path), item) in enumerate(zip(expected_crumbs, elements), start=1):
            if item.get('position') != index or item.get('name') != expected_name:
                fail(f'Breadcrumb entry {index} mismatch on {public_path}.')
            expected_item_url = f'{BASE_URL}{expected_path}' if expected_path is not None else None
            if item.get('item') != expected_item_url:
                fail(f'Breadcrumb URL mismatch at position {index} on {public_path}.')


def verify_homepage_schema_and_navigation() -> None:
    homepage = get_route_output('/').read_text(encoding='utf-8')
    json_ld_blocks = [
        json.loads(block)
        for block in re.findall(
            r'<script type="application/ld\+json">(.*?)</script>',
            homepage,
            flags=re.DOTALL,
        )
    ]
    graph_nodes = [
        node
        for block in json_ld_blocks
        for node in (block.get('@graph', []) if '@graph' in block else [block])
    ]
    local_businesses = [node for node in graph_nodes if node.get('@type') == 'LocalBusiness']
    if len(local_businesses) != 1:
        fail('Homepage must define exactly one LocalBusiness JSON-LD node.')
    business = local_businesses[0]
    if 'address' in business or 'PostalAddress' in homepage:
        fail('Homepage JSON-LD must not contain PostalAddress.')
    if 'openingHoursSpecification' in business or 'openingHoursSpecification' in homepage:
        fail('Homepage JSON-LD must not contain openingHoursSpecification.')
    if business.get('founder', {}).get('name') != 'Ahmet Durmuş' or not business.get('founder', {}).get('sameAs'):
        fail('Homepage LocalBusiness JSON-LD must retain the founder and sameAs fields.')
    if business.get('areaServed', {}).get('@type') not in {'AdministrativeArea', 'City'} or business.get('areaServed', {}).get('name') != 'İstanbul':
        fail('Homepage LocalBusiness areaServed must be AdministrativeArea/City İstanbul.')
    if not business.get('telephone') or not business.get('makesOffer'):
        fail('Homepage LocalBusiness JSON-LD must retain telephone and makesOffer.')

    for required_href in (
        '/cozumler',
        '/hizmetler/dozaj-pompasi-montaj-bakim-onarim',
        '#cozumler',
        '#hakkimizda',
        '#iletisim',
        '/rehber/bulasik-makinesi-deterjan-dozaji-nasil-ayarlanir',
        '/rehber/peristaltik-dozaj-pompasi-nedir',
        '/rehber/bulasik-makinesinde-kirec-nasil-onlenir',
    ):
        if f'href="{required_href}"' not in homepage:
            fail(f'Homepage is missing required navigation or guide link: {required_href}.')


def verify_catalog_and_dishwasher_pages() -> None:
    catalog_html = get_route_output('/urunler').read_text(encoding='utf-8')
    for required_link in (
        '/urunler/kimyasallar',
        '/urunler/dozaj-pompalari',
        '/urunler/bulasik-makineleri',
        '/urunler/endustriyel-kirec-sokucu',
        '/urunler/endustriyel-yag-sokucu',
        '/hizmetler/dozaj-pompasi-montaj-bakim-onarim',
        '/cozumler',
    ):
        if f'href="{required_link}"' not in catalog_html:
            fail(f'Catalog page /urunler is missing required internal link: {required_link}.')

    dishwasher_html = get_route_output('/urunler/bulasik-makineleri').read_text(encoding='utf-8')
    lowered_dishwasher = dishwasher_html.casefold()
    if 'yalnızca' not in lowered_dishwasher or 'satışı' not in lowered_dishwasher:
        fail('Dishwasher page must state that only machine sales are offered.')
    if 'tamiri veya bakımı' not in lowered_dishwasher or 'ayrı bir hizmettir' not in lowered_dishwasher:
        fail('Dishwasher page must state that machine repair/maintenance is not offered and pump installation is separate.')


def read_png_dimensions(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if len(data) < 24 or data[:8] != b'\x89PNG\r\n\x1a\n':
        fail(f'File is not a valid PNG: {path.relative_to(ROOT_DIR)}')
    return struct.unpack('>II', data[16:24])


def verify_og_and_favicons() -> None:
    og_path = DIST_DIR / 'assets' / 'images' / 'og-dozatech.png'
    assert_exists(og_path)
    if read_png_dimensions(og_path) != (1200, 630):
        fail(f'OG image must be 1200x630, found {read_png_dimensions(og_path)}.')

    root_ico = DIST_DIR / 'favicon.ico'
    icons_dir = DIST_DIR / 'assets' / 'icons'
    assert_exists(root_ico)
    assert_exists(icons_dir / 'favicon.ico')
    if root_ico.read_bytes()[:4] != b'\x00\x00\x01\x00':
        fail('dist/favicon.ico does not have a valid ICO header.')

    expected_png_icons = {
        'favicon-16x16.png': (16, 16),
        'favicon-32x32.png': (32, 32),
        'apple-touch-icon.png': (180, 180),
        'android-chrome-192x192.png': (192, 192),
        'android-chrome-512x512.png': (512, 512),
    }
    for filename, expected_size in expected_png_icons.items():
        icon_path = icons_dir / filename
        assert_exists(icon_path)
        actual_size = read_png_dimensions(icon_path)
        if actual_size != expected_size:
            fail(f'{filename} must be {expected_size}, found {actual_size}.')

    manifest_path = icons_dir / 'site.webmanifest'
    assert_exists(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest_icons = manifest.get('icons', [])
    if len(manifest_icons) < 2:
        fail('site.webmanifest must declare 192x192 and 512x512 icons.')
    for icon in manifest_icons:
        src = icon.get('src', '').lstrip('/')
        assert_exists(DIST_DIR / src)

    required_icon_markers = (
        '<link rel="icon" href="/favicon.ico" sizes="any">',
        'href="/assets/icons/favicon-32x32.png"',
        'href="/assets/icons/favicon-16x16.png"',
        'href="/assets/icons/apple-touch-icon.png"',
        'href="/assets/icons/site.webmanifest"',
        '<meta name="theme-color" content="#002B49">',
    )
    all_outputs = [get_route_output(path) for path in PAGE_ROUTES.values()] + [DIST_DIR / '404.html']
    for output_path in all_outputs:
        html = output_path.read_text(encoding='utf-8')
        rel = output_path.relative_to(DIST_DIR)
        for marker in required_icon_markers:
            if marker not in html:
                fail(f'Missing favicon marker {marker} in {rel}.')
        if 'rel="icon" type="image/webp" href="/assets/images/dozatech_logo.webp"' in html:
            fail(f'Legacy logo webp favicon remains in {rel}.')

    for source_file, metadata in PAGE_SOCIAL_METADATA.items():
        html = get_route_output(PAGE_ROUTES[source_file]).read_text(encoding='utf-8')
        if 'property="og:image" content="https://dozatech.com.tr/assets/images/dozatech_logo.webp"' in html:
            fail(f'Logo fallback remains in og:image on {PAGE_ROUTES[source_file]}.')
        if 'name="twitter:image" content="https://dozatech.com.tr/assets/images/dozatech_logo.webp"' in html:
            fail(f'Logo fallback remains in twitter:image on {PAGE_ROUTES[source_file]}.')
        if metadata[3] == DEFAULT_OG_IMAGE_URL:
            for marker in (
                f'<meta property="og:image" content="{DEFAULT_OG_IMAGE_URL}">',
                '<meta property="og:image:width" content="1200">',
                '<meta property="og:image:height" content="630">',
                f'<meta name="twitter:image" content="{DEFAULT_OG_IMAGE_URL}">',
            ):
                if marker not in html:
                    fail(f'Missing default OG image tag {marker} on {PAGE_ROUTES[source_file]}.')


def verify_contact_form() -> None:
    source_home = (ROOT_DIR / 'index.html').read_text(encoding='utf-8')
    stale_comments = (
        'örnek olarak',
        'babaminfirmasi.com',
        'yapıştırmanız gereken',
        'artık gerekli değildir',
    )
    lowered_source = source_home.casefold()
    for phrase in stale_comments:
        if phrase in lowered_source:
            fail(f'Stale Formspree placeholder comment remains in index.html: {phrase}')

    home_html = get_route_output('/').read_text(encoding='utf-8')
    required_form_markers = (
        '<form id="contact-form" method="POST" action="https://formspree.io/f/xpprledl">',
        'name="_subject"',
        'name="_gotcha"',
        'tabindex="-1"',
        'id="name"',
        'id="email"',
        'autocorrect="off"',
        'autocapitalize="none"',
        'spellcheck="false"',
        'id="phone"',
        'id="message"',
        'id="contact-message"',
        'aria-live="polite"',
        'fetch(form.action',
    )
    for marker in required_form_markers:
        if marker not in home_html:
            fail(f'Contact form is missing required markup or handler: {marker}')


def verify_mobile_cta_bar() -> None:
    expected_phone = 'tel:+905322063859'
    expected_whatsapp_prefix = 'https://wa.me/905322063859?text='
    for public_path in PAGE_ROUTES.values():
        html = get_route_output(public_path).read_text(encoding='utf-8')
        bars = re.findall(r'<nav\b[^>]*class="mobile-cta-bar"[^>]*>.*?</nav>', html, flags=re.DOTALL)
        if len(bars) != 1:
            fail(f'Expected one mobile bottom contact bar on {public_path}, found {len(bars)}.')
        bar = bars[0]

        phone_links = re.findall(r'href="(tel:[^"]*)"', bar)
        if phone_links != [expected_phone]:
            fail(f'Mobile bar phone link is wrong on {public_path}: {phone_links}.')

        whatsapp_links = re.findall(r'href="(https://wa\.me/[^"]*)"', bar)
        if len(whatsapp_links) != 1 or not whatsapp_links[0].startswith(expected_whatsapp_prefix):
            fail(f'Mobile bar WhatsApp link is wrong on {public_path}: {whatsapp_links}.')

        if '>Ara</a>' not in bar or ">WhatsApp'tan Yaz</a>" not in bar:
            fail(f'Mobile bar labels are wrong on {public_path}.')
        if len(re.findall(r'<a\b[^>]*aria-label="[^"]+"', bar)) != 2:
            fail(f'Mobile bar buttons need aria-label on {public_path}.')
        if bar.count('data-cta-position="mobile_bar"') != 2:
            fail(f'Mobile bar analytics position is missing on {public_path}.')

    css = (DIST_DIR / 'css' / 'style.css').read_text(encoding='utf-8')
    mobile_media = re.search(r'@media \(max-width:767px\)\{(.*?)\}\}', css, flags=re.DOTALL)
    if not mobile_media:
        fail('Mobile-only media query for the bottom bar is missing from the CSS.')
    if '.mobile-cta-bar{display:flex}' not in mobile_media.group(1).replace(' ', ''):
        fail('Mobile bottom bar is not shown below md in the CSS.')
    if '.whatsapp-float{display:none}' not in mobile_media.group(1).replace(' ', ''):
        fail('Floating WhatsApp button is not hidden on mobile in the CSS.')
    if 'env(safe-area-inset-bottom)' not in css:
        fail('Safe-area inset is missing from the bottom bar CSS.')
    if 'min-height:44px' not in css.replace(' ', ''):
        fail('Mobile bar buttons do not meet the 44px touch target.')


def verify_gsc_rich_schema_validity() -> None:
    def walk_nodes(obj):
        if isinstance(obj, dict):
            yield obj
            for val in obj.values():
                yield from walk_nodes(val)
        elif isinstance(obj, list):
            for item in obj:
                yield from walk_nodes(item)

    for public_path in PAGE_ROUTES.values():
        html = get_route_output(public_path).read_text(encoding='utf-8')
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, flags=re.DOTALL):
            data = json.loads(block)
            for node in walk_nodes(data):
                node_type = node.get('@type')
                if node_type == 'Product' and not any(k in node for k in ('offers', 'review', 'aggregateRating')):
                    fail(f'Incomplete Product JSON-LD (triggers GSC invalid Product snippet) on {public_path}: {node.get("name")}')
                if node_type == 'BreadcrumbList':
                    elements = node.get('itemListElement', [])
                    for idx, elem in enumerate(elements):
                        is_last = idx == len(elements) - 1
                        item_url = elem.get('item')
                        if not is_last and (not isinstance(item_url, str) or not item_url.startswith('https://')):
                            fail(f'BreadcrumbList non-final item missing canonical URL on {public_path}: {elem}')


def main() -> None:
    verify_route_outputs()
    verify_sitemap()
    verify_vercel_routes()
    verify_canonical_host_redirect()
    verify_ataker_brand_and_redirect()
    verify_generated_html()
    verify_business_service_copy()
    verify_homepage_commercial_priority()
    verify_chemical_offer_copy()
    verify_chemical_category_cards()
    verify_efor_product_copy()
    verify_homepage_heading_and_share_metadata()
    verify_canonical_url_origins()
    verify_default_branch_ci()
    verify_vercel_build_config()
    verify_analytics_injection()
    verify_seo_enrichment()
    verify_og_and_favicons()
    verify_contact_form()
    verify_mobile_and_security_output()
    verify_mobile_detail_navigation()
    verify_seko_faq_alignment()
    verify_pump_page_content()
    verify_service_page_content()
    verify_target_metadata()
    verify_category_schema_types()
    verify_new_routes_sitemap_and_breadcrumbs()
    verify_homepage_schema_and_navigation()
    verify_catalog_and_dishwasher_pages()
    verify_vercel_headers()
    verify_mobile_cta_bar()
    verify_gsc_rich_schema_validity()
    print('Build verification passed: routes, sitemap, redirects, and output assets are valid.')


if __name__ == '__main__':
    main()
