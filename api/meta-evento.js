// API de conversiones de Meta (Vercel Serverless Function)
//
// La web manda cada evento (PageView, ViewContent, AddToCart, InitiateCheckout...) al píxel desde el
// navegador y, con el mismo event_id, a esta función, que lo reenvía a Meta desde el servidor.
// Así los eventos llegan aunque haya bloqueadores, y Meta no los cuenta dos veces.
//
// Configuración en Vercel (Settings -> Environment Variables):
//   META_CAPI_TOKEN        (obligatorio) token de acceso generado en el Administrador de eventos
//   META_TEST_EVENT_CODE   (opcional) código de "Probar eventos", para ver los eventos en modo prueba
//   META_GRAPH_VERSION     (opcional) versión de la API, ej: "v24.0". Sin esto se usa la versión por defecto.
// Sin META_CAPI_TOKEN la función no hace nada (responde 204) y la web sigue funcionando solo con el píxel.

const PIXEL_ID = '1051525704673708';
const EVENTOS_PERMITIDOS = new Set(['PageView', 'ViewContent', 'AddToCart', 'InitiateCheckout', 'Purchase', 'Contact', 'Lead']);

function limpiar(obj) {
  // Saca los campos vacíos para no mandarle basura a Meta
  return Object.fromEntries(Object.entries(obj).filter(([, v]) => v !== undefined && v !== null && v !== ''));
}

module.exports = async (req, res) => {
  if (req.method !== 'POST') {
    res.status(405).json({ error: 'Usar POST' });
    return;
  }
  const token = process.env.META_CAPI_TOKEN;
  if (!token) {
    res.status(204).end();
    return;
  }

  let body = req.body;
  if (typeof body === 'string') {
    try { body = JSON.parse(body); } catch (e) { body = {}; }
  }
  body = body || {};
  const eventName = String(body.event_name || '');
  if (!EVENTOS_PERMITIDOS.has(eventName)) {
    res.status(400).json({ error: 'Evento no permitido' });
    return;
  }

  const ip = String(req.headers['x-forwarded-for'] || '').split(',')[0].trim() || undefined;
  const evento = limpiar({
    event_name: eventName,
    event_time: Math.floor(Date.now() / 1000),
    event_id: String(body.event_id || '').slice(0, 100),
    action_source: 'website',
    event_source_url: String(body.event_source_url || '').slice(0, 500),
    user_data: limpiar({
      client_ip_address: ip,
      client_user_agent: req.headers['user-agent'],
      fbp: body.fbp,
      fbc: body.fbc,
    }),
    custom_data: body.custom_data && typeof body.custom_data === 'object' ? body.custom_data : undefined,
  });

  const version = process.env.META_GRAPH_VERSION ? `${process.env.META_GRAPH_VERSION}/` : '';
  const payload = limpiar({ data: [evento], test_event_code: process.env.META_TEST_EVENT_CODE });

  try {
    const r = await fetch(`https://graph.facebook.com/${version}${PIXEL_ID}/events?access_token=${encodeURIComponent(token)}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const respuesta = await r.json().catch(() => ({}));
    if (!r.ok) {
      console.error('Meta CAPI error', r.status, JSON.stringify(respuesta));
      res.status(502).json({ ok: false });
      return;
    }
    res.status(200).json({ ok: true });
  } catch (e) {
    console.error('Meta CAPI fallo', e && e.message);
    res.status(502).json({ ok: false });
  }
};
