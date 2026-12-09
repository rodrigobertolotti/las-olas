#!/usr/bin/env python3
"""
Genera una página por cada modelo de producto en /producto/<slug>/index.html.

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
        datos = {k: html.unescape(v) for k, v in re.findall(r'data-([a-z-]+)="([^"]*)"', cabecera)}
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


def pagina(slug, titulo, descripcion):
    url = f'{SITIO}/producto/{slug}'
    destino = f'/?producto={slug}'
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
  <meta property="og:type" content="product" />
  <meta property="og:site_name" content="Cala Mar" />
  <meta property="og:locale" content="es_UY" />
  <meta property="og:url" content="{url}" />
  <meta property="og:title" content="{e(titulo)}" />
  <meta property="og:description" content="{e(descripcion)}" />
  <meta property="og:image" content="{url}/og.jpg" />
  <meta property="og:image:width" content="1080" />
  <meta property="og:image:height" content="1080" />
  <meta property="og:image:alt" content="{e(titulo)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{e(titulo)}" />
  <meta name="twitter:description" content="{e(descripcion)}" />
  <meta name="twitter:image" content="{url}/og.jpg" />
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
    for p in leer_catalogo():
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
                f.write(pagina(slug, titulo, descripcion))
            generadas.append(f'/producto/{slug}  ({p["fotos"][foto_idx]})')
    print(f'{len(generadas)} páginas generadas:')
    for g in generadas:
        print('  ' + g)


if __name__ == '__main__':
    main()
