/**
 * Capa de comunicación HTTP con `backend/app.py` (con soporte de sesión PIN).
 */

async function requestJson(url, options = {}) {
  const resp = await fetch(url, {
    credentials: 'same-origin',
    ...options,
  });
  const data = await resp.json().catch(() => ({ ok: false, error: 'Respuesta inválida del servidor.' }));
  if (resp.status === 401) {
    window.dispatchEvent(new CustomEvent('estudio:auth-required'));
  }
  return { status: resp.status, ok: resp.ok && Boolean(data.ok), data };
}

export const api = {
  getSesion: () => requestJson('/api/sesion'),
  login: (pin) =>
    requestJson('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pin }),
    }),
  logout: () => requestJson('/api/logout', { method: 'POST', body: '{}' }),
  getCostos: () => requestJson('/api/costos'),
  saveCostos: (payload) =>
    requestJson('/api/costos', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getHistorial: () => requestJson('/api/historial'),
  getDemoImagen: (tipo) => requestJson(`/api/demo-imagen?tipo=${encodeURIComponent(tipo)}`),
  generar: (payload) =>
    requestJson('/api/generar', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
};
