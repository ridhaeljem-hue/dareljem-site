"""Référencement Google et moteurs d'IA : génère à la publication des pages HTML
complètes, lisibles sans JavaScript (lancé par scripts/build.py, dans _site/).

- /index.html et /en/index.html : l'accueil avec tout son contenu déjà écrit
  (expériences, tarifs, avis, FAQ, chroniques) et les balises de langue ;
- /experiences/<id>.html et /en/experiences/<id>.html : une fiche par expérience ;
- /chroniques/<id>.html et /en/chroniques/<id>.html : une page par article ;
- données structurées Schema.org, sitemap.xml complet et llms.txt.

Les textes viennent de assets/js/app.js et de content/chroniques/ : rien à
modifier ici pour mettre à jour le contenu.
"""
import datetime
import html
import json
import re
import subprocess
from pathlib import Path

from bs4 import BeautifulSoup

SITE = 'https://www.dareljem.com'
WA_NUM = '21628797817'
PHONE = '+216 28 797 817'
EMAIL = 'info@dareljem.com'
SOCIALS = [
    'https://www.instagram.com/dar_eljem/',
    'https://www.facebook.com/Dar.Eljem',
    'https://www.tiktok.com/@dareljem',
    'https://www.youtube.com/@DarEljemTV',
]
LANGS = ('fr', 'en')

# Textes propres aux pages générées
P = {
    'fr': {
        'title': 'Dar El Jem · Vivez la culture romaine à El Jem, Tunisie',
        'desc': 'Musée et ateliers de mosaïque, restaurant romain et tunisien, cooking show et café romain, à deux pas de l’amphithéâtre d’El Jem en Tunisie.',
        'locale': 'fr_FR', 'home': 'Accueil', 'exps': 'Expériences', 'blog': 'Chroniques',
        'back': '← Retour au site', 'other': 'English', 'keys': 'Durée et tarif',
        'wa': 'Écrire sur WhatsApp', 'others': 'Les autres expériences', 'info': 'Infos pratiques',
        'exp_suffix': 'Dar El Jem, El Jem (Tunisie)', 'skip': 'Aller au contenu',
        'blog_suffix': 'Les Chroniques de Ridus · Dar El Jem',
        'months': ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août',
                   'septembre', 'octobre', 'novembre', 'décembre'],
    },
    'en': {
        'title': 'Dar El Jem · Experience Roman culture in El Jem, Tunisia',
        'desc': 'Mosaic museum and workshops, Roman and Tunisian restaurant, cooking show and Roman café, a short walk from the El Jem amphitheatre in Tunisia.',
        'locale': 'en_GB', 'home': 'Home', 'exps': 'Experiences', 'blog': 'Chronicles',
        'back': '← Back to site', 'other': 'Français', 'keys': 'Duration and price',
        'wa': 'Message us on WhatsApp', 'others': 'Other experiences', 'info': 'Plan your visit',
        'exp_suffix': 'Dar El Jem, El Jem (Tunisia)', 'skip': 'Skip to content',
        'blog_suffix': 'The Chronicles of Ridus · Dar El Jem',
        'months': ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                   'September', 'October', 'November', 'December'],
    },
}


# ------------------------------------------------------------------ outils
def load_data(root):
    out = subprocess.run(['node', str(root / 'scripts' / 'extract_data.cjs')],
                         capture_output=True, text=True, check=True, encoding='utf-8')
    return json.loads(out.stdout)


def pre(lang):
    return '/en/' if lang == 'en' else '/'


def L(o, lang):
    return o.get(lang) or o['fr']


def esc(s, lang):
    s = html.escape(str(s), quote=True).replace('&#x27;', "'")
    return re.sub(r' ([:;!?»])', ' \\1', s) if lang == 'fr' else s


def fmt_date(d, lang):
    y, m, day = (int(x) for x in d[:10].split('-'))
    month = P[lang]['months'][m - 1]
    return f'{day} {month} {y}'


def frag(markup):
    return BeautifulSoup(markup, 'html.parser')


def fill(soup, el_id, markup):
    el = soup.find(id=el_id)
    if el is not None:
        el.clear()
        el.append(frag(markup))


def absolutize(soup):
    """Liens relatifs → absolus, pour les pages servies depuis un sous-dossier."""
    for tag in soup.find_all(True):
        for attr in ('href', 'src', 'poster'):
            v = tag.get(attr)
            if not v or v.startswith(('#', '/', 'http:', 'https:', 'mailto:', 'tel:', 'data:')):
                continue
            tag[attr] = '/' + re.sub(r'^\./', '', v)


def prices(x):
    """Tarifs chiffrés d'une expérience : [(montant, libellé de formule ou None)]."""
    if x.get('tiers'):
        found = []
        for r in x['tiers']:
            m = re.search(r'(\d+)\s*(?:DT|TND)', r['price']['fr'])
            if m:
                found.append((int(m.group(1)), r))
        return found
    if isinstance(x.get('price'), (int, float)) and x['price'] > 0:
        return [(x['price'], None)]
    m = re.search(r'(\d+)\s*(?:DT|TND)', (x.get('priceLabel') or {}).get('fr', ''))
    return [(int(m.group(1)), None)] if m else []


class Ctx:
    def __init__(self, data, posts, lang):
        self.d, self.posts, self.lang = data, posts, lang
        self.T = data['T']

    def t(self, k):
        return self.T[self.lang].get(k, self.T['fr'].get(k, k))

    def price_txt(self, x):
        if x.get('priceLabel'):
            return L(x['priceLabel'], self.lang)
        if x.get('price') == 0:
            return self.t('free')
        return f"{self.t('from') + ' ' if x.get('from') else ''}{x['price']} {self.t('cur')}"

    def exp_url(self, x):
        return f"{pre(self.lang)}experiences/{x['id']}.html"

    def post_url(self, p):
        return f"{pre(self.lang)}chroniques/{p['id']}.html"


# ------------------------------------------------------------------ rendu (identique à app.js)
def card(c, x):
    lg, e = c.lang, lambda s: esc(s, c.lang)
    pp = f' <small style="font-weight:400;color:var(--ink-soft)">{c.t("pp")}</small>' if x.get('perPerson') else ''
    return (f'<a class="xcard" href="{c.exp_url(x)}" data-id="{x["id"]}">'
            f'<span class="ph"><img src="/assets/img/{x["img"]}" alt="{e(L(x, lg)["t"])}" loading="lazy">'
            f'<img class="ic" src="/assets/icons/{x["icon"]}.png" alt="">'
            f'<span class="over"><span class="num">{x["n"]}</span><h3>{e(L(x, lg)["t"])}</h3></span></span>'
            f'<span class="meta"><span>{e(L(x["dur"], lg))}</span><b>{e(c.price_txt(x))}{pp}</b></span>'
            f'<p>{e(L(x, lg)["tag"])}</p><span class="more">{c.t("exp.more")} →</span></a>')


def post_card(c, p):
    e = lambda s: esc(s, c.lang)
    cat = L(c.d['CATS'].get(p['cat'], c.d['CATS']['vie']), c.lang)
    return (f'<a class="post" href="{c.post_url(p)}" data-post="{p["id"]}">'
            f'<span class="ph"><img src="/{e(p["img"])}" alt="{e(L(p, c.lang)["t"])}" loading="lazy"></span>'
            f'<span class="cat">{e(cat)}</span><h3>{e(L(p, c.lang)["t"])}</h3><p>{e(L(p, c.lang)["x"])}</p>'
            f'<span class="rd">{fmt_date(p["date"], c.lang)} · {p["min"]} {c.t("art.min")}</span></a>')


def render_home_containers(soup, c):
    d, lg, e = c.d, c.lang, lambda s: esc(s, c.lang)
    exps = d['EXP']
    fill(soup, 'xgrid', ''.join(card(c, x) for x in exps))
    fill(soup, 'mapList', ''.join(
        f'<button class="mrow" type="button" data-id="{x["id"]}"><span class="num">{x["n"]}</span>'
        f'<span><b>{e(L(x, lg)["t"])}</b><small>{e(L(x, lg)["s"])} · {e(c.price_txt(x))}</small></span>'
        f'<span class="go">→</span></button>' for x in exps))
    quotes = []
    for q in d['QUOTES']:
        x = next((y for y in exps if y['id'] == q.get('exp')), None)
        trad = f'<span class="trad">{c.t("tm.fromfr" if q["orig"] == "fr" else "tm.fromen")}</span>' if q['orig'] != lg else ''
        xs = f' · <span class="exp">{e(L(x, lg)["t"])}</span>' if x else ''
        quotes.append(f'<figure class="quote"><span class="stars" aria-label="5/5">★★★★★</span>'
                      f'<blockquote>{e(q[lg])}</blockquote>{trad}<figcaption><i>{q["n"][0]}</i>'
                      f'<span><b>{e(q["n"])}</b>{e(q["meta"])}{xs}</span></figcaption></figure>')
    fill(soup, 'quotes', ''.join(quotes))
    fill(soup, 'bonus', f'<img src="/assets/img/{d["BONUS"]["img"]}" alt="{e(c.t("bonus.t"))}"><div>'
                        f'<div class="tag">{c.t("bonus.tag")}</div><p><b>{e(c.t("bonus.t"))}</b> · {e(c.t("bonus.x"))}</p></div>')
    chips = ''.join(f'<label class="chip"><input type="checkbox" name="exp" value="{x["id"]}">'
                    f'<span><b>{x["n"]}</b>{e(L(x, lg)["t"])}</span></label>' for x in exps)
    fill(soup, 'bookChips', chips)
    fill(soup, 'proChips', chips)
    fill(soup, 'faq', ''.join(f'<details><summary>{e(q)}</summary><p>{e(a)}</p></details>' for q, a in d['FAQ'][lg]))
    fill(soup, 'proGrid', ''.join(f'<div><span class="num">{["I", "II", "III", "IV"][i]}</span><h3>{e(h)}</h3><p>{e(p)}</p></div>'
                                  for i, (h, p) in enumerate(d['PRO'][lg])))
    posts = ''.join(post_card(c, p) for p in c.posts)
    fill(soup, 'blogTeaser', posts)
    fill(soup, 'blogAll', posts)
    cats = [('all', c.t('blp.all'))] + [(k, L(v, lg)) for k, v in d['CATS'].items()]
    fill(soup, 'cats', ''.join(f'<button type="button" data-cat="{k}" aria-pressed="{str(k == "all").lower()}">{e(v)}</button>' for k, v in cats))


def apply_static(soup, c):
    for el in soup.select('[data-t]'):
        el.string = c.t(el['data-t'])
    for el in soup.select('[data-th]'):
        el.clear()
        el.append(frag(c.t(el['data-th'])))
    for el in soup.select('[data-tp]'):
        el['placeholder'] = c.t(el['data-tp'])
    for el in soup.select('[data-ta-alt]'):
        el['alt'] = c.t(el['data-ta-alt'])
    for b in soup.select('.lang button'):
        b['aria-pressed'] = str(b.get('data-lang') == c.lang).lower()
    soup.html['lang'] = c.lang
    soup.html['data-lang'] = c.lang


# ------------------------------------------------------------------ <head>
def set_head(soup, lang, title, desc, url, alternates, ld, og_type='website', og_image=None):
    head = soup.head
    head.title.string = title

    def meta(attr, key, value):
        tag = head.find('meta', attrs={attr: key})
        if tag is None:
            tag = soup.new_tag('meta', attrs={attr: key})
            head.append(tag)
        tag['content'] = value

    meta('name', 'description', desc)
    meta('property', 'og:type', og_type)
    meta('property', 'og:title', title)
    meta('property', 'og:description', desc)
    meta('property', 'og:url', url)
    meta('property', 'og:locale', P[lang]['locale'])
    alt_locale = head.find('meta', attrs={'property': 'og:locale:alternate'})
    if alt_locale is not None:
        alt_locale['content'] = P['en' if lang == 'fr' else 'fr']['locale']
    if og_image:
        meta('property', 'og:image', og_image)
    canon = head.find('link', rel='canonical')
    if canon is None:
        canon = soup.new_tag('link', rel='canonical')
        head.append(canon)
    canon['href'] = url
    for old in head.find_all('link', rel='alternate'):
        old.decompose()
    for hl, href in alternates.items():
        canon.insert_after(soup.new_tag('link', rel='alternate', hreflang=hl, href=href))
    for old in head.find_all('script', type='application/ld+json'):
        old.decompose()
    tag = soup.new_tag('script', type='application/ld+json')
    tag.string = json.dumps(ld, ensure_ascii=False, indent=1)
    head.append(tag)


# Horaires : tous les jours, de 7 h à minuit (« 23:59 » = minuit pour Google)
HOURS = [{'@type': 'OpeningHoursSpecification',
          'dayOfWeek': ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
          'opens': '07:00', 'closes': '23:59'}]


# Position de l'entrée de Dar El Jem (Google Maps)
LAT, LNG = 35.298430, 10.705468
GEO = {'@type': 'GeoCoordinates', 'latitude': LAT, 'longitude': LNG}
MAP_URL = f'https://www.google.com/maps/search/?api=1&query={LAT},{LNG}'


def org_ref():
    return {'@id': f'{SITE}/#dareljem'}


def address():
    return {'@type': 'PostalAddress', 'streetAddress': 'Avenue Farhat Hached',
            'addressLocality': 'El Jem', 'addressCountry': 'TN'}


def offers(c, x):
    out = []
    for amount, tier in prices(x):
        name = L(x, c.lang)['t'] + (f" · {L(tier['dur'], c.lang)}" if tier else '')
        o = {'@type': 'Offer', 'name': name, 'price': str(amount), 'priceCurrency': 'TND',
             'url': SITE + c.exp_url(x)}
        if tier:
            o['description'] = L(tier['who'], c.lang)
        out.append(o)
    return out


def home_ld(c):
    lg = c.lang
    attraction = {
        '@type': ['TouristAttraction', 'LocalBusiness'], '@id': f'{SITE}/#dareljem',
        'name': 'Dar El Jem', 'description': c.t('ft.about') + ' ' + c.t('intro.text'),
        'url': SITE + pre(lg), 'image': f'{SITE}/assets/img/og-image.jpg',
        'logo': f'{SITE}/assets/img/logo.png', 'telephone': PHONE.replace(' ', ''), 'email': EMAIL,
        'address': address(), 'geo': GEO, 'hasMap': MAP_URL, 'openingHoursSpecification': HOURS, 'isAccessibleForFree': False, 'publicAccess': True,
        'availableLanguage': ['fr', 'en', 'ar'], 'currenciesAccepted': 'TND', 'sameAs': SOCIALS,
        'makesOffer': [o for x in c.d['EXP'] for o in offers(c, x)],
    }
    resto = next(x for x in c.d['EXP'] if x['id'] == 'restaurant')
    restaurant = {
        '@type': 'Restaurant', '@id': f'{SITE}/#restaurant', 'name': f"{L(resto, lg)['t']} · Dar El Jem",
        'description': L(resto, lg)['d'], 'url': SITE + c.exp_url(resto),
        'image': f"{SITE}/assets/img/{resto['img']}", 'telephone': PHONE.replace(' ', ''),
        'address': address(), 'geo': GEO, 'hasMap': MAP_URL, 'openingHoursSpecification': HOURS, 'acceptsReservations': True,
        'servesCuisine': ['Cuisine romaine antique', 'Cuisine tunisienne'] if lg == 'fr' else ['Ancient Roman', 'Tunisian'],
        'containedInPlace': org_ref(),
    }
    faq = {'@type': 'FAQPage', 'mainEntity': [
        {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in c.d['FAQ'][lg]]}
    website = {'@type': 'WebSite', '@id': f'{SITE}/#website', 'url': f'{SITE}/', 'name': 'Dar El Jem',
               'inLanguage': ['fr', 'en'], 'publisher': org_ref()}
    return {'@context': 'https://schema.org', '@graph': [website, attraction, restaurant, faq]}


def crumbs_ld(items):
    return {'@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': SITE + u} for i, (n, u) in enumerate(items)]}


# ------------------------------------------------------------------ pages
def build_home(index_html, c):
    soup = BeautifulSoup(index_html, 'html.parser')
    apply_static(soup, c)
    render_home_containers(soup, c)
    ra = soup.select_one('img[src$="resto-convives.webp"]')
    if ra is not None:
        ra['data-ta-alt'] = 'pro.alt'
        ra['alt'] = c.t('pro.alt')
    alts = {lg: SITE + pre(lg) for lg in LANGS}
    alts['x-default'] = SITE + '/'
    set_head(soup, c.lang, P[c.lang]['title'], P[c.lang]['desc'], SITE + pre(c.lang), alts, home_ld(c))
    if c.lang != 'fr':
        skip = soup.select_one('a.skip')
        if skip is not None:
            skip.string = P[c.lang]['skip']
    absolutize(soup)
    return str(soup)


def footer_from(home_soup, c):
    """Pied de page de l'accueil, adapté aux pages autonomes."""
    foot = home_soup.find('footer')
    foot = BeautifulSoup(str(foot), 'html.parser').footer
    for a in foot.find_all('a'):
        h = a.get('href', '')
        if h.startswith('#'):
            a['href'] = pre(c.lang) + h
        if a.has_attr('data-route'):
            del a['data-route']
    for el in foot.select('[data-t]'):
        del el['data-t']
    return str(foot)


def shell(c, title, desc, url, alternates, ld, body, footer, og_image, og_type='website'):
    other = 'en' if c.lang == 'fr' else 'fr'
    lang_link = (f'<a class="back" href="{alternates[other].replace(SITE, "")}" hreflang="{other}" lang="{other}">'
                 f'{P[c.lang]["other"]}</a>') if other in alternates else ''
    page = f'''<!DOCTYPE html>
<html lang="{c.lang}" dir="ltr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; media-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-src 'none'; manifest-src 'self'">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title></title>
<meta name="theme-color" content="#4e2832">
<meta property="og:site_name" content="Dar El Jem">
<meta property="og:locale:alternate" content="">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/assets/icons/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/assets/icons/apple-touch-icon.png">
<link rel="stylesheet" href="/assets/css/style.css">
<link rel="stylesheet" href="/assets/css/pages.css">
</head>
<body>
<a class="skip" href="#contenu">{P[c.lang]["skip"]}</a>
<header class="lp-head"><div class="wrap">
  <a href="{pre(c.lang)}" aria-label="Dar El Jem"><img src="/assets/img/logo.png" alt="Dar El Jem" width="160" height="107"></a>
  <span class="lp-links">{lang_link}<a class="back" href="{pre(c.lang)}">{P[c.lang]["back"]}</a></span>
</div></header>
<main id="contenu" class="wrap">{body}</main>
{footer}
</body>
</html>'''
    soup = BeautifulSoup(page, 'html.parser')
    set_head(soup, c.lang, title, desc, url, alternates, ld, og_type, og_image)
    return str(soup)


def build_experience(c, x, footer):
    lg, e, t = c.lang, lambda s: esc(s, c.lang), c.t
    l = L(x, lg)
    if x.get('tiers'):
        rows = ''.join(f'<tr><td>{e(L(r["dur"], lg))}</td><td><b>{e(L(r["price"], lg))}</b></td><td>{e(L(r["who"], lg))}</td></tr>'
                       for r in x['tiers'])
        keys = (f'<table class="xp-table"><thead><tr><th>{t("s.duration")}</th><th>{t("s.price")}</th>'
                f'<th>{t("s.for")}</th></tr></thead><tbody>{rows}</tbody></table>')
    else:
        pp = f' {t("pp")}' if x.get('perPerson') else ''
        who = f'<dt>{t("s.for")}</dt><dd>{e(l["who"])}</dd>' if l.get('who') else ''
        keys = (f'<dl><dt>{t("s.duration")}</dt><dd>{e(L(x["dur"], lg))}</dd>'
                f'<dt>{t("s.price")}</dt><dd><b>{e(c.price_txt(x))}{pp}</b></dd>{who}</dl>')
    menus = ''
    if x.get('menus'):
        menus = f'<h2>{t("s.menus")}</h2><ul class="xp-menus">' + ''.join(
            f'<li><b>{e(L(m, lg)[0])}</b><br>{e(L(m, lg)[1])}</li>' for m in x['menus']) + '</ul>'
    extra = f'<h2>{e(L(x["extra"], lg)["t"])}</h2><p>{e(L(x["extra"], lg)["d"])}</p>' if x.get('extra') else ''
    gallery = ''.join(f'<img src="/assets/img/{g}" alt="{e(l["t"])}" loading="lazy">' for g in x['gallery'])
    others = ''.join(f'<li><a href="{c.exp_url(y)}">{e(L(y, lg)["t"])}</a> · {e(c.price_txt(y))}</li>'
                     for y in c.d['EXP'] if y['id'] != x['id'])
    wa = f'https://wa.me/{WA_NUM}?text=' + ('Bonjour%20Dar%20El%20Jem%2C%20' if lg == 'fr' else 'Hello%20Dar%20El%20Jem%2C%20')
    body = f'''<article class="lp xp">
<nav class="crumbs" aria-label="Fil d’Ariane"><a href="{pre(lg)}">{P[lg]["home"]}</a> › <a href="{pre(lg)}#experiences">{P[lg]["exps"]}</a> › <span>{e(l["t"])}</span></nav>
<div class="kicker">{x["n"]} · {e(l["s"])}</div>
<h1>{e(l["t"])}</h1>
<p class="xp-tag">{e(l["tag"])}</p>
<img class="xp-cover" src="/assets/img/{x["img"]}" alt="{e(l["t"])}" width="1200" height="800">
<p>{e(l["d"])}</p>
<h2>{P[lg]["keys"]}</h2>
{keys}
<h2>{t("s.expect")}</h2>
<ul>{"".join(f"<li>{e(h)}</li>" for h in l["h"])}</ul>
{menus}{extra}
<p class="updated">{e(l["note"])}</p>
<p class="xp-cta"><a class="btn btn-primary" href="{pre(lg)}#reserver">{t("s.book")}</a> <a class="btn btn-ghost" href="{wa}" target="_blank" rel="noopener">{P[lg]["wa"]}</a></p>
<h2>{t("s.gallery")}</h2>
<div class="xp-gal">{gallery}</div>
<h2>{P[lg]["info"]}</h2>
<dl><dt>{t("inf.where")}</dt><dd>{e(t("inf.where.v"))}</dd>
<dt>{t("inf.hours")}</dt><dd>{e(t("inf.hours.v"))}</dd>
<dt>GPS</dt><dd><a href="{MAP_URL}" target="_blank" rel="noopener">{LAT}, {LNG}</a> · {t("inf.route")}</dd>
<dt>{t("inf.access")}</dt><dd>{e(t("inf.access.v"))}</dd>
<dt>{t("c.wa")}</dt><dd><a href="https://wa.me/{WA_NUM}" target="_blank" rel="noopener">{PHONE}</a></dd>
<dt>{t("c.mail")}</dt><dd><a href="mailto:{EMAIL}">{EMAIL}</a></dd></dl>
<h2>{P[lg]["others"]}</h2>
<ul>{others}</ul>
</article>'''
    url = SITE + c.exp_url(x)
    alts = {k: f'{SITE}{pre(k)}experiences/{x["id"]}.html' for k in LANGS}
    service = {'@type': 'Service', 'name': l['t'], 'description': l['d'], 'url': url,
               'image': f'{SITE}/assets/img/{x["img"]}', 'provider': org_ref(), 'areaServed': 'El Jem, Tunisie'}
    of = offers(c, x)
    if of:
        service['offers'] = of
    ld = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'TouristAttraction', '@id': f'{SITE}/#dareljem', 'name': 'Dar El Jem', 'url': SITE + '/',
         'address': address(), 'telephone': PHONE.replace(' ', ''), 'geo': GEO, 'openingHoursSpecification': HOURS},
        service,
        crumbs_ld([(P[lg]['home'], pre(lg)), (P[lg]['exps'], pre(lg) + '#experiences'), (l['t'], c.exp_url(x))])]}
    title = f'{l["t"]} · {P[lg]["exp_suffix"]}'
    desc = (l['tag'] + ' ' + l['d'])[:155].rsplit(' ', 1)[0] + '…' if len(l['tag'] + ' ' + l['d']) > 158 else l['tag'] + ' ' + l['d']
    return shell(c, title, desc, url, alts, ld, body, footer, f'{SITE}/assets/img/{x["img"]}')


def build_article(c, p, footer):
    lg, e, t = c.lang, lambda s: esc(s, c.lang), c.t
    l = L(p, lg)
    cat = L(c.d['CATS'].get(p['cat'], c.d['CATS']['vie']), lg)
    figs = ''.join(f'<img src="/{e(f)}" alt="{e(l["t"])}" loading="lazy">' for f in p.get('fig') or [])
    cta = ''
    x = next((y for y in c.d['EXP'] if y['id'] == p.get('cta')), None)
    if x:
        cta = (f'<p class="xp-cta"><a class="btn btn-primary" href="{c.exp_url(x)}">{e(L(x, lg)["t"])} →</a> '
               f'<a class="btn btn-ghost" href="{pre(lg)}#reserver">{t("s.book")}</a></p>')
    related = ''.join(f'<li><a href="{c.post_url(q)}">{e(L(q, lg)["t"])}</a></li>' for q in c.posts if q['id'] != p['id'])
    body = f'''<article class="lp xp">
<nav class="crumbs" aria-label="Fil d’Ariane"><a href="{pre(lg)}">{P[lg]["home"]}</a> › <a href="{pre(lg)}#chroniques">{P[lg]["blog"]}</a> › <span>{e(l["t"])}</span></nav>
<div class="kicker">{e(cat)}</div>
<h1>{e(l["t"])}</h1>
<p class="updated">Ridus · <time datetime="{p["date"]}">{fmt_date(p["date"], lg)}</time> · {p["min"]} {t("art.min")}</p>
{f'<img class="xp-cover" src="/{e(p["img"])}" alt="{e(l["t"])}">' if p.get("img") else ""}
<div class="xp-body">{l["body"]}</div>
{f'<div class="xp-gal">{figs}</div>' if figs else ""}
{cta}
<h2>{t("art.more")}</h2>
<ul>{related}</ul>
</article>'''
    url = SITE + c.post_url(p)
    alts = {k: f'{SITE}{pre(k)}chroniques/{p["id"]}.html' for k in LANGS}
    image = f'{SITE}/{p["img"]}' if p.get('img') else f'{SITE}/assets/img/og-image.jpg'
    ld = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'BlogPosting', 'headline': l['t'], 'description': l['x'], 'datePublished': p['date'],
         'inLanguage': lg, 'image': image, 'url': url, 'mainEntityOfPage': url, 'articleSection': cat,
         'author': {'@type': 'Organization', 'name': 'Dar El Jem', 'url': SITE + '/'},
         'publisher': {'@type': 'Organization', 'name': 'Dar El Jem', 'logo': {'@type': 'ImageObject', 'url': f'{SITE}/assets/img/logo.png'}}},
        crumbs_ld([(P[lg]['home'], pre(lg)), (P[lg]['blog'], pre(lg) + '#chroniques'), (l['t'], c.post_url(p))])]}
    return shell(c, f'{l["t"]} · {P[lg]["blog_suffix"]}', l['x'] or P[lg]['desc'], url, alts, ld, body, footer, image, 'article')


# ------------------------------------------------------------------ sitemap et llms.txt
def sitemap(data, posts, today):
    def entry(path_by_lang, lastmod, prio):
        alts = ''.join(f'<xhtml:link rel="alternate" hreflang="{k}" href="{SITE}{v}"/>' for k, v in path_by_lang.items())
        return ''.join(f'  <url><loc>{SITE}{v}</loc><lastmod>{lastmod}</lastmod><priority>{prio}</priority>{alts}</url>\n'
                       for v in path_by_lang.values())
    out = entry({lg: pre(lg) for lg in LANGS}, today, '1.0')
    for x in data['EXP']:
        out += entry({lg: f'{pre(lg)}experiences/{x["id"]}.html' for lg in LANGS}, today, '0.8')
    for p in posts:
        out += entry({lg: f'{pre(lg)}chroniques/{p["id"]}.html' for lg in LANGS}, p['date'], '0.6')
    for page in ('mentions-legales.html', 'confidentialite.html'):
        out += f'  <url><loc>{SITE}/{page}</loc><lastmod>{today}</lastmod><priority>0.2</priority></url>\n'
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
            + out + '</urlset>\n')


def llms(data, posts):
    fr, en = Ctx(data, posts, 'fr'), Ctx(data, posts, 'en')
    lines = ['# Dar El Jem', '',
             f'> {fr.t("ft.about")} {fr.t("intro.text")}', '',
             f'> {en.t("ft.about")} {en.t("intro.text")}', '',
             '## Infos clés / Key facts', '',
             f'- Adresse / Address : {fr.t("inf.where.v")}',
             f'- {fr.t("inf.hours")} : {fr.t("inf.hours.v")} / {en.t("inf.hours.v")}',
             f'- GPS : {LAT}, {LNG} ({MAP_URL})',
             f'- {fr.t("inf.access")} : {fr.t("inf.access.v")}',
             f'- WhatsApp : {PHONE} · E-mail : {EMAIL}',
             f'- Réservation / Booking : {fr.t("bk.lead")}',
             '- Langues de visite / Visit languages : français, English, العربية',
             f'- Site : {SITE}/ (français) · {SITE}/en/ (English)', '',
             '## Expériences et tarifs (DT, dinars tunisiens)', '']
    for x in data['EXP']:
        l = L(x, 'fr')
        detail = '; '.join(f"{L(r['dur'], 'fr')} : {L(r['price'], 'fr')} ({L(r['who'], 'fr')})" for r in x['tiers']) if x.get('tiers') \
            else f"{L(x['dur'], 'fr')} · {fr.price_txt(x)}{' par personne' if x.get('perPerson') else ''}"
        lines.append(f'- [{l["t"]}]({SITE}{fr.exp_url(x)}) : {l["tag"]} {detail}. {l["note"]}')
    lines += ['', '## Experiences and prices (TND, Tunisian dinars)', '']
    for x in data['EXP']:
        l = L(x, 'en')
        detail = '; '.join(f"{L(r['dur'], 'en')}: {L(r['price'], 'en')} ({L(r['who'], 'en')})" for r in x['tiers']) if x.get('tiers') \
            else f"{L(x['dur'], 'en')} · {en.price_txt(x)}{' per person' if x.get('perPerson') else ''}"
        lines.append(f'- [{l["t"]}]({SITE}{en.exp_url(x)}): {l["tag"]} {detail}. {l["note"]}')
    lines += ['', '## Groupes, agences et tour-opérateurs / Travel trade', '',
              f'- {fr.t("pro.lead")} {fr.t("pro.note")}',
              f'- {en.t("pro.lead")} {en.t("pro.note")}', '',
              '## Questions fréquentes / FAQ', '']
    lines += [f'- {q} {a}' for q, a in data['FAQ']['fr'] + data['FAQ']['en']]
    lines += ['', '## Les Chroniques de Ridus (blog)', '']
    lines += [f'- [{p["fr"]["t"]}]({SITE}{fr.post_url(p)}) · [EN]({SITE}{en.post_url(p)}) : {p["fr"]["x"]}' for p in posts]
    return '\n'.join(lines) + '\n'


# ------------------------------------------------------------------ point d'entrée
def build(root, out, posts):
    data = load_data(root)
    today = datetime.date.today().isoformat()
    index_html = (root / 'index.html').read_text(encoding='utf-8')
    count = 0
    for lg in LANGS:
        c = Ctx(data, posts, lg)
        home = build_home(index_html, c)
        dest = out / pre(lg).strip('/') / 'index.html' if lg != 'fr' else out / 'index.html'
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(home, encoding='utf-8')
        footer = footer_from(BeautifulSoup(home, 'html.parser'), c)
        base = out / pre(lg).strip('/') if lg != 'fr' else out
        for x in data['EXP']:
            f = base / 'experiences' / f'{x["id"]}.html'
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(build_experience(c, x, footer), encoding='utf-8')
            count += 1
        for p in posts:
            f = base / 'chroniques' / f'{p["id"]}.html'
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(build_article(c, p, footer), encoding='utf-8')
            count += 1
    (out / 'sitemap.xml').write_text(sitemap(data, posts, today), encoding='utf-8')
    (out / 'llms.txt').write_text(llms(data, posts), encoding='utf-8')
    print(f'SEO : accueil FR/EN + {count} page(s) générée(s), sitemap.xml et llms.txt')
