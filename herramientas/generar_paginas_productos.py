#!/usr/bin/env python3
"""
Genera una página por cada modelo de producto en /producto/<slug>/index.html
y una por cada sección de la tienda (/tienda, /gorros, /pareos, /elasticos, /pinzas, /antiviento).
También genera catalogo-meta.csv: el catálogo de productos para Meta (Commerce Manager), con el mismo
identificador por modelo que usan los eventos del píxel (ej: pareo-tenerife).

Para qué sirve: cuando alguien comparte un link como
https://www.calamar.com.uy/producto/pareo-lanzarote por WhatsApp, Instagram o Facebook,
esas apps leen esta página y muestran la foto, el nombre, el precio y la descripción
de ese modelo (no la vista previa general de la web). Cuando una persona abre el link,
la página la lleva al instante al detalle del producto en la web (/?producto=<slug>).

Los datos salen del catálogo de index.html (el bloque <div id="catalogo">), así que
hay que volver a correr este script cada vez que se agregue, cambie o saque un producto,
un modelo, un precio, una descripción o la primera foto de un modelo:

    python3 herramientas/generar_paginas_productos.py

Necesita Pillow (pip install pillow) para armar las imágenes de vista previa.
"""
import csv
import html
import os
import re
import shutil
import unicodedata

from PIL import Image, ImageOps

SITIO = 'https://www.calamar.com.uy'
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETA = os.path.join(RAIZ, 'producto')
# Mismo nombre base que usa la web (PRODUCT_SLUGS en index.html)
PRODUCT_SLUGS = {'gorro': 'gorro-surf', 'pareos': 'pareo', 'elasticos': 'elastico', 'pinza': 'pinza'}


def slugify(texto):
    texto = unicodedata.normalize('NFD', texto)
    texto = ''.join(c for c in texto if unicodedata.category(c) != 'Mn').lower()
    return re.sub(r'[^a-z0-9]+', '-', texto).strip('-')


def leer_catalogo():
    s = open(os.path.join(RAIZ, 'index.html'), encoding='utf-8').read()
    inicio = s.index('<div id="catalogo" hidden>')
    fin = s.index('<script>', inicio)
    bloque = s[inicio:fin]
    productos = []
    for parte in bloque.split('<div class="product-card"')[1:]:
        cabecera = parte[:parte.index('>')]
        datos = {k: ' '.join(html.unescape(v).split()) for k, v in re.findall(r'data-([a-z-]+)="([^"]*)"', cabecera)}
        if 'id' not in datos:
            continue
        datos['fotos'] = re.findall(r'class="product-media-slide" src="/?([^"]+)"', parte)
        productos.append(datos)
    return productos


def precio_de(datos):
    if datos.get('option-prices'):
        precios = datos['option-prices'].split('|')
        return ' / '.join(sorted(precios, key=lambda p: int(re.sub(r'\D', '', p) or 0)))
    return datos.get('price', '')


def imagen_vista_previa(foto, destino):
    """Imagen cuadrada de 1080 px (JPG, la lee cualquier app) a partir de la primera foto del modelo."""
    im = ImageOps.exif_transpose(Image.open(os.path.join(RAIZ, foto))).convert('RGB')
    lado = min(im.size)
    x = (im.width - lado) // 2
    y = int((im.height - lado) * 0.35)   # en fotos verticales, un poco más arriba del centro
    im = im.crop((x, y, x + lado, y + lado)).resize((1080, 1080), Image.LANCZOS)
    im.save(destino, quality=84, optimize=True, progressive=True)


def pagina(ruta, destino, titulo, descripcion, imagen=None, lado=1080, alto=None):
    """ruta: '/producto/pareo-lanzarote' o '/pareos'. imagen: URL absoluta (por defecto <ruta>/og.jpg)."""
    url = f'{SITIO}{ruta}'
    imagen = imagen or f'{url}/og.jpg'
    alto = alto or lado
    e = lambda t: html.escape(t, quote=True)
    return f'''<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{e(titulo)}</title>
  <meta name="description" content="{e(descripcion)}" />
  <link rel="canonical" href="{url}" />
  <link rel="icon" type="image/png" href="/favicon.png" />
  <!-- Vista previa al compartir este producto -->
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="Cala Mar" />
  <meta property="og:locale" content="es_UY" />
  <meta property="og:url" content="{url}" />
  <meta property="og:title" content="{e(titulo)}" />
  <meta property="og:description" content="{e(descripcion)}" />
  <meta property="og:image" content="{imagen}" />
  <meta property="og:image:width" content="{lado}" />
  <meta property="og:image:height" content="{alto}" />
  <meta property="og:image:alt" content="{e(titulo)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{e(titulo)}" />
  <meta name="twitter:description" content="{e(descripcion)}" />
  <meta name="twitter:image" content="{imagen}" />
  <!-- Las personas van directo al producto en la web -->
  <script>location.replace('{destino}');</script>
  <noscript><meta http-equiv="refresh" content="0; url={destino}" /></noscript>
</head>
<body>
  <p><a href="{destino}">Ver {e(titulo)}</a></p>
</body>
</html>
'''


def main():
    shutil.rmtree(CARPETA, ignore_errors=True)   # todo lo de /producto se genera desde cero
    generadas = []
    productos = leer_catalogo()
    for p in productos:
        if p.get('proximamente') == 'true':
            continue   # productos en "Próximamente" no tienen link propio todavía
        modelos = p['sizes'].split('|') if p.get('sizes') else ['']
        inicios = [int(v) if v.strip() else None for v in p.get('variant-starts', '').split('|')] if p.get('variant-starts') else [0]
        descs = p['variant-descs'].split('|') if p.get('variant-descs') else []
        base = PRODUCT_SLUGS.get(p['id'], slugify(p['id']))
        for i, modelo in enumerate(modelos):
            slug = f'{base}-{slugify(modelo)}' if modelo else base
            foto_idx = inicios[i] if i < len(inicios) and inicios[i] is not None else 0
            if not p['fotos']:
                continue
            titulo = f"{p['name']} - {modelo} | Cala Mar" if modelo else f"{p['name']} | Cala Mar"
            texto = descs[i] if i < len(descs) and descs[i] else p.get('desc', '')
            descripcion = f'{precio_de(p)} · {texto}'.strip(' ·')
            carpeta = os.path.join(CARPETA, slug)
            os.makedirs(carpeta)
            imagen_vista_previa(p['fotos'][foto_idx], os.path.join(carpeta, 'og.jpg'))
            with open(os.path.join(carpeta, 'index.html'), 'w', encoding='utf-8') as f:
                f.write(pagina(f'/producto/{slug}', f'/?producto={slug}', titulo, descripcion))
            generadas.append(f'/producto/{slug}  ({p["fotos"][foto_idx]})')
    generadas += generar_retirados()
    generadas += generar_secciones(productos)
    generadas.append(generar_catalogo_meta(productos))
    print(f'{len(generadas)} páginas generadas:')
    for g in generadas:
        print('  ' + g)


# Modelos que ya no se venden: su link /producto/<slug> sigue funcionando (por anuncios o links compartidos)
# y lleva a la sección de la tienda que se indica.
RETIRADOS = {
    'pareo-lanzarote': ('pareos', 'Pareos pollera con toalla | Cala Mar'),
    'pareo-flower': ('pareos', 'Pareos pollera con toalla | Cala Mar'),
}


def generar_retirados():
    hechas = []
    for slug, (seccion, titulo) in RETIRADOS.items():
        carpeta = os.path.join(CARPETA, slug)
        if os.path.exists(carpeta):
            continue   # si el modelo vuelve al catálogo, gana su página normal
        os.makedirs(carpeta)
        with open(os.path.join(carpeta, 'index.html'), 'w', encoding='utf-8') as f:
            f.write(pagina(f'/producto/{slug}', f'/?categoria={seccion}', titulo,
                           'Prenda 100% artesanal diseñada y creada en Uruguay. Exterior en lino e interior en toalla. Perfecto para una tarde de paseo o un día de playa.',
                           imagen=f'{SITIO}/{seccion}/og.jpg'))
        hechas.append(f'/producto/{slug}  (retirado -> /{seccion})')
    return hechas


# Secciones de la tienda: ruta -> (productos que muestra, título, texto, producto cuya foto se usa)
SECCIONES = {
    'tienda':     (None, 'Tienda | Cala Mar',
                   'Pareos pollera con toalla, elásticos y pinzas antiviento para tu reposera, y gorros de surf. Diseñados en Punta del Este.', None),
    'gorros':     (['gorro'], 'Gorros de surf | Cala Mar', None, 'gorro'),
    'pareos':     (['pareos'], 'Pareos pollera con toalla | Cala Mar', None, 'pareos'),
    'elasticos':  (['elasticos'], 'Elásticos antiviento | Cala Mar', None, 'elasticos'),
    'pinzas':     (['pinza'], 'Pinzas antiviento | Cala Mar', None, 'pinza'),
    'antiviento': (['elasticos', 'pinza'], 'Antiviento: elásticos y pinzas | Cala Mar',
                   'Elásticos y pinzas para que el viento no te vuele la toalla ni el pareo de la reposera.', 'elasticos'),
}


def generar_secciones(productos):
    por_id = {p['id']: p for p in productos}
    hechas = []
    for ruta, (ids, titulo, texto, foto_de) in SECCIONES.items():
        partes = []
        for i in ids or []:
            p = por_id.get(i)
            if not p:
                continue
            modelos = p['sizes'].split('|') if p.get('sizes') else []
            if p.get('proximamente') == 'true':
                partes.append('Próximamente')
            elif modelos:
                nombres = ', '.join(modelos[:-1]) + ' y ' + modelos[-1] if len(modelos) > 1 else modelos[0]
                partes.append(f'{len(modelos)} modelos: {nombres} · {precio_de(p)}' if len(ids) == 1 else f'{p["name"]}: {precio_de(p)}')
        desc = texto or (por_id[ids[0]].get('desc', '') if ids and ids[0] in por_id else '')
        descripcion = ' · '.join(partes + [desc]) if partes else desc
        carpeta = os.path.join(RAIZ, ruta)
        shutil.rmtree(carpeta, ignore_errors=True)
        os.makedirs(carpeta)
        if foto_de and por_id.get(foto_de, {}).get('fotos'):
            imagen_vista_previa(por_id[foto_de]['fotos'][0], os.path.join(carpeta, 'og.jpg'))
            extra = {}
        else:
            extra = {'imagen': f'{SITIO}/og-image.jpg', 'lado': 1200, 'alto': 630}   # imagen general de la web
        with open(os.path.join(carpeta, 'index.html'), 'w', encoding='utf-8') as f:
            f.write(pagina(f'/{ruta}', f'/?categoria={ruta}', titulo, descripcion, **extra))
        hechas.append(f'/{ruta}')
    return hechas


# Datos fijos del catálogo de Meta por producto
CATEGORIAS_META = {
    'gorro': 'Gorros de surf',
    'pareos': 'Pareos pollera con toalla',
    'elasticos': 'Antiviento > Elásticos para reposera',
    'pinza': 'Antiviento > Pinzas para reposera',
}


def generar_catalogo_meta(productos):
    """Catálogo para Meta: una fila por modelo. id = mismo identificador que mandan los eventos del píxel.
    Se publica en https://www.calamar.com.uy/catalogo-meta.csv y Meta lo lee todos los días."""
    filas = []
    for p in productos:
        if p.get('proximamente') == 'true' or not p.get('fotos'):
            continue
        modelos = p['sizes'].split('|') if p.get('sizes') else ['']
        descs = p['variant-descs'].split('|') if p.get('variant-descs') else []
        base = PRODUCT_SLUGS.get(p['id'], slugify(p['id']))
        # Precio: si tiene opciones (ej: con o sin casco) se usa el más bajo; las opciones van en la descripción
        if p.get('option-prices'):
            precios = [int(re.sub(r'\D', '', x)) for x in p['option-prices'].split('|')]
            opciones = p.get('options', '').split('|')
            precio = min(precios)
            detalle_opciones = ' · '.join(f'{o}: ${n:,}'.replace(',', '.') for o, n in zip(opciones, precios))
        else:
            precio = int(re.sub(r'\D', '', p.get('price', '')) or 0)
            detalle_opciones = ''
        if not precio:
            continue
        for i, modelo in enumerate(modelos):
            slug = f'{base}-{slugify(modelo)}' if modelo else base
            texto = descs[i] if i < len(descs) and descs[i] else p.get('desc', '')
            partes = [texto]
            if detalle_opciones:
                partes.append(detalle_opciones)
            if p.get('talles'):
                medidas = p.get('talle-medidas', '').split('|')
                partes.append('Talles: ' + ', '.join(f'{t} ({m})' if m else t for t, m in zip(p['talles'].split('|'), medidas + [''] * 9)))
            filas.append({
                'id': slug,
                'title': f"{p['name']} - {modelo}" if modelo else p['name'],
                'description': ' '.join((x.strip() if x.strip().endswith('.') else x.strip() + '.') for x in partes if x.strip())[:5000],
                'availability': 'out of stock' if modelo in p.get('agotados', '').split('|') else 'in stock',
                'condition': 'new',
                'price': f'{precio} UYU',
                'link': f'{SITIO}/producto/{slug}',
                'image_link': f'{SITIO}/producto/{slug}/og.jpg',   # JPG cuadrado, el formato que mejor acepta Meta
                'brand': 'Cala Mar',
                'item_group_id': base,
                'product_type': CATEGORIAS_META.get(p['id'], p.get('sub', '')),
                'pattern': modelo,
            })
    ruta = os.path.join(RAIZ, 'catalogo-meta.csv')
    with open(ruta, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)
    return f'/catalogo-meta.csv  ({len(filas)} productos)'


if __name__ == '__main__':
    main()
