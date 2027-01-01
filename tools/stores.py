#!/usr/bin/env python3
"""Mantiene al día los botones de App Store y Google Play de broboxstudio.com.

1) Comprueba en las tiendas (datos públicos) qué juegos de tools/games.json están publicados.
2) Guarda el resultado en tools/stores.json.
3) En todas las páginas (portadas de cada idioma y fichas g/<juego>.html) convierte
   «Muy pronto» en botón de descarga cuando el juego ya está publicado, y al revés si
   un juego deja de estar disponible.

Uso: python3 tools/stores.py            (consulta las tiendas y actualiza)
     python3 tools/stores.py --offline  (solo aplica tools/stores.json)
"""
import glob, json, os, re, sys, time, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = json.load(open(os.path.join(ROOT, 'tools', 'games.json')))
STORES = os.path.join(ROOT, 'tools', 'stores.json')
UA = {'User-Agent': 'Mozilla/5.0 (broboxstudio.com store check)'}


def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.status, r.read().decode('utf8', 'ignore')
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, ''
        except Exception:
            pass
        time.sleep(2 + i * 3)
    return None, ''


def check():
    old = json.load(open(STORES)) if os.path.exists(STORES) else {}
    res = {}
    for g, v in GAMES.items():
        r = {}
        st, body = get('https://itunes.apple.com/lookup?bundleId=%s&country=%s' % (v['bundle'], v.get('country', 'us')))
        if st == 200:
            try:
                items = json.loads(body).get('results', [])
                if items:
                    r['ios'] = str(items[0]['trackId'])
            except Exception:
                st = None
        if st is None and old.get(g, {}).get('ios'):
            r['ios'] = old[g]['ios']          # tienda sin respuesta: se mantiene lo último conocido
        st, _ = get('https://play.google.com/store/apps/details?id=%s&hl=en' % v.get('play', v['bundle']))
        if st == 200:
            r['play'] = v.get('play', v['bundle'])
        elif st is None and old.get(g, {}).get('play'):
            r['play'] = old[g]['play']
        # Solo se añaden botones automáticamente; uno ya puesto no se quita por un fallo puntual de la tienda.
        for k in ('ios', 'play'):
            if k not in r and old.get(g, {}).get(k):
                r[k] = old[g][k]
        res[g] = r
        time.sleep(.3)
    json.dump(res, open(STORES, 'w'), indent=1, sort_keys=True)
    return res


APPLE = re.compile(r'<(a|span) class="bd(?: off)?"[^>]*>(<svg viewBox="0 0 24 24" fill="#fff">(?:(?!</svg>).)*</svg>)<span><small>[^<]*</small><b>App Store</b></span></\1>', re.S)
PLAY = re.compile(r'<(a|span) class="bd(?: off)?"[^>]*>(<svg viewBox="0 0 24 24"><path fill="#34a853"(?:(?!</svg>).)*</svg>)<span><small>[^<]*</small><b>Google Play</b></span></\1>', re.S)
LIVE_APPLE = re.compile(r'<a class="bd" href="https://apps\.apple\.com[^>]*><svg viewBox="0 0 24 24" fill="#fff">.*?</svg><span><small>([^<]*)</small><b>App Store</b>', re.S)
LIVE_PLAY = re.compile(r'<a class="bd" href="https://play\.google\.com[^>]*><svg viewBox="0 0 24 24"><path fill="#34a853".*?</svg><span><small>([^<]*)</small><b>Google Play</b>', re.S)
OFF_APPLE = re.compile(r'<span class="bd off"><svg viewBox="0 0 24 24" fill="#fff">.*?</svg><span><small>([^<]*)</small><b>App Store</b>', re.S)
OFF_PLAY = re.compile(r'<span class="bd off"><svg viewBox="0 0 24 24"><path fill="#34a853".*?</svg><span><small>([^<]*)</small><b>Google Play</b>', re.S)


def labels(lang_dir):
    """Textos del botón en ese idioma, sacados de su portada."""
    idx = os.path.join(ROOT, lang_dir, 'index.html') if lang_dir else os.path.join(ROOT, 'index.html')
    s = open(idx).read() if os.path.exists(idx) else ''
    def first(rx, d):
        m = rx.search(s)
        return m.group(1) if m else d
    return {'ios': first(LIVE_APPLE, 'Download on the'), 'play': first(LIVE_PLAY, 'Get it on'),
            'ios_off': first(OFF_APPLE, 'Coming soon'), 'play_off': first(OFF_PLAY, 'Coming soon')}


def badges(seg, info, lab):
    def apple(m):
        svg = m.group(2)
        if info.get('ios'):
            return ('<a class="bd" href="https://apps.apple.com/app/id%s" target="_blank" rel="noopener">%s'
                    '<span><small>%s</small><b>App Store</b></span></a>') % (info['ios'], svg, lab['ios'])
        return '<span class="bd off">%s<span><small>%s</small><b>App Store</b></span></span>' % (svg, lab['ios_off'])

    def play(m):
        svg = m.group(2)
        if info.get('play'):
            return ('<a class="bd" href="https://play.google.com/store/apps/details?id=%s" target="_blank" rel="noopener">%s'
                    '<span><small>%s</small><b>Google Play</b></span></a>') % (info['play'], svg, lab['play'])
        return '<span class="bd off">%s<span><small>%s</small><b>Google Play</b></span></span>' % (svg, lab['play_off'])
    return PLAY.sub(play, APPLE.sub(apple, seg))


def apply(res):
    changed = 0
    for f in glob.glob(os.path.join(ROOT, '**', '*.html'), recursive=True):
        rel = os.path.relpath(f, ROOT)
        parts = rel.split(os.sep)
        lang = '' if len(parts) == 1 or parts[0] == 'g' else parts[0]
        s = open(f, encoding='utf8').read()
        if 'class="bd' not in s:
            continue
        lab = labels(lang)
        m = re.search(r'(?:^|/)g/([a-z0-9]+)\.html$', rel.replace(os.sep, '/'))
        if m and m.group(1) in res:                      # ficha del juego
            n = badges(s, res[m.group(1)], lab)
        else:                                            # portadas: una tarjeta por juego
            def art(a):
                g = re.search(r'g/([a-z0-9]+)\.html', a.group(0))
                k = g.group(1) if g else ('oficinafacil' if 'oficinafacilapp.es' in a.group(0) else None)
                return badges(a.group(0), res[k], lab) if k in res else a.group(0)
            n = re.sub(r'<article class="gc.*?</article>', art, s, flags=re.S)
        if n != s:
            open(f, 'w', encoding='utf8').write(n)
            changed += 1
    return changed


def order():
    """Portadas: arriba «disponibles» (con algún botón de descarga), ordenados por tiendas y descargas;
    abajo, en «Muy pronto», los que aún no están en ninguna tienda."""
    dl_path = os.path.join(ROOT, 'tools', 'downloads.json')
    dl = json.load(open(dl_path)) if os.path.exists(dl_path) else {}
    def game(a):
        m = re.search(r'g/([a-z0-9]+)\.html', a)
        return m.group(1) if m else ''
    def key(a):
        return (-dl.get(game(a), 0), -min(a.count('<a class="bd" href='), 2), game(a))
    n = 0
    for f in [os.path.join(ROOT, 'index.html')] + glob.glob(os.path.join(ROOT, '*', 'index.html')):
        if not os.path.exists(f):
            continue
        s = open(f, encoding='utf8').read()
        tag = '<div class="grid big">'
        if tag not in s:
            continue
        i = s.index(tag)
        j = s.find('</div></section>', i)
        seg = s[i:j]
        h = re.search(r'</div>\s*(<h3 class="lbl">.*?</h3>)<div class="grid">', seg, re.S)
        if not h:
            continue
        arts = re.findall(r'<article class="gc.*?</article>', seg, flags=re.S)
        norm = lambda a, big: re.sub(r'^<article class="gc(?: big)?"', '<article class="gc big"' if big else '<article class="gc"', a)
        live = sorted([norm(a, True) for a in arts if '<a class="bd" href=' in a], key=key)
        soon = sorted([norm(a, False) for a in arts if '<a class="bd" href=' not in a], key=game)
        new = tag + ''.join(live) + '</div>\n' + h.group(1) + '<div class="grid">' + ''.join(soon)
        if new != seg:
            open(f, 'w', encoding='utf8').write(s[:i] + new + s[j:]); n += 1
    return n


if __name__ == '__main__':
    res = json.load(open(STORES)) if '--offline' in sys.argv else check()
    live_i = sum(1 for v in res.values() if v.get('ios'))
    live_p = sum(1 for v in res.values() if v.get('play'))
    print('App Store: %d · Google Play: %d · páginas cambiadas: %d · portadas ordenadas: %d' % (live_i, live_p, apply(res), order()))
