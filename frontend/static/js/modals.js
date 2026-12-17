/**
 * Gestión de Autenticación PIN (Admin / Socio), visibilidad por rol y modales (Historial y Costos).
 */
import { api } from './api.js';
import { updateEstimateUI } from './preview.js';
import { $, showToast, state } from './state.js';

export function applyRoleUI() {
  const isAdmin = state.rol === 'admin';
  $('btn-costs').hidden = !isAdmin;
  $('card-price-cost').hidden = !isAdmin;
  $('prices-grid').classList.toggle('grid-cols-4', isAdmin);
  $('prices-grid').classList.toggle('grid-cols-3', !isAdmin);

  const badge = $('role-badge');
  if (state.auth_habilitada) {
    badge.hidden = false;
    badge.textContent = isAdmin ? 'ADMIN' : 'SOCIO';
    $('btn-logout').hidden = false;
  } else {
    badge.hidden = true;
    $('btn-logout').hidden = true;
  }
}

export async function cargarCostosDesdeServidor() {
  const { ok, data } = await api.getCostos();
  if (ok && data.costos) {
    state.costos = data.costos;
    const form = $('form-costs');
    Object.entries(data.costos).forEach(([k, v]) => {
      if (form.elements[k]) form.elements[k].value = v;
    });
    updateEstimateUI();
  }
}

export async function initAuthAndModals() {
  // Cerrar modales
  document.querySelectorAll('[data-close-modal]').forEach((b) => {
    b.addEventListener('click', () => {
      $(b.dataset.closeModal).hidden = true;
    });
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      $('modal-history').hidden = true;
      $('modal-costs').hidden = true;
    }
  });

  // Historial
  $('btn-history').addEventListener('click', async () => {
    $('modal-history').hidden = false;
    const cont = $('history-list');
    cont.innerHTML = '<div class="font-body text-body-md">Cargando pedidos del taller...</div>';
    const { ok, data } = await api.getHistorial();
    if (!ok || !data.pedidos || !data.pedidos.length) {
      cont.innerHTML = '<div class="font-body text-body-md">Aún no hay pedidos guardados.</div>';
      return;
    }
    cont.innerHTML = data.pedidos
      .map(
        (p) => `
      <div class="bg-white border-[2px] border-comic-ink rounded p-3 flex flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-3">
          ${p.url_png ? `<img src="${p.url_png}" alt="${p.nombre}" class="w-24 h-12 object-contain border border-comic-ink rounded bg-light-surface-container-low">` : ''}
          <div>
            <div class="font-title text-title-md leading-tight">${p.nombre}</div>
            <div class="font-mono text-mono-sm text-light-on-surface-variant">${String(p.producto || '').toUpperCase()} · ${(p.dimensiones_mm || []).join('×')} mm · ${(p.colores || []).length} colores</div>
          </div>
        </div>
        <div class="flex flex-wrap gap-2">
          ${p.url_3mf ? `<a href="${p.url_3mf}" class="px-3 py-1 bg-comic-yellow text-on-comic-yellow border-[2px] border-comic-ink rounded font-label text-label-lg">Pieza .3MF</a>` : ''}
          ${p.url_glb ? `<a href="${p.url_glb}" class="px-3 py-1 bg-light-surface-container-lowest text-light-on-surface border-[2px] border-comic-ink rounded font-label text-label-lg">3D Color .GLB</a>` : ''}
          ${p.url_cama ? `<a href="${p.url_cama}" class="px-3 py-1 bg-light-primary text-light-on-primary border-[2px] border-comic-ink rounded font-label text-label-lg">Cama .3MF</a>` : ''}
        </div>
      </div>
    `
      )
      .join('');
  });

  // Costos (solo Admin)
  $('btn-costs').addEventListener('click', async () => {
    await cargarCostosDesdeServidor();
    $('modal-costs').hidden = false;
  });

  $('form-costs').addEventListener('submit', async (e) => {
    e.preventDefault();
    const obj = {};
    new FormData(e.target).forEach((v, k) => {
      obj[k] = v;
    });
    const { ok, data } = await api.saveCostos(obj);
    if (ok) {
      state.costos = data.costos;
      updateEstimateUI();
      $('modal-costs').hidden = true;
      showToast('¡Costos del taller guardados correctamente!');
    } else {
      showToast(data.error || 'No se pudieron guardar los costos.', true);
    }
  });

  // Login por PIN
  window.addEventListener('estudio:auth-required', () => {
    $('pin-gate-modal').hidden = false;
    $('input-pin-login').focus();
  });

  $('form-pin-login').addEventListener('submit', async (e) => {
    e.preventDefault();
    const pin = $('input-pin-login').value.trim();
    const errBox = $('pin-login-error');
    errBox.hidden = true;
    const { ok, data } = await api.login(pin);
    if (!ok) {
      errBox.textContent = data.error || 'PIN incorrecto.';
      errBox.hidden = false;
      return;
    }
    state.rol = data.rol || 'socio';
    state.auth_habilitada = Boolean(data.auth_habilitada);
    $('input-pin-login').value = '';
    $('pin-gate-modal').hidden = true;
    applyRoleUI();
    await cargarCostosDesdeServidor();
    showToast(state.rol === 'admin' ? 'Bienvenido Administrador' : 'Acceso de Socio activado');
  });

  $('btn-logout').addEventListener('click', async () => {
    await api.logout();
    $('pin-gate-modal').hidden = false;
    $('input-pin-login').focus();
    showToast('Sesión cerrada.');
  });

  // Comprobar sesión inicial
  const ses = await api.getSesion();
  if (ses.ok) {
    state.auth_habilitada = Boolean(ses.data.auth_habilitada);
    if (ses.data.autenticado) {
      state.rol = ses.data.rol || 'admin';
      $('pin-gate-modal').hidden = true;
      applyRoleUI();
      await cargarCostosDesdeServidor();
    } else {
      $('pin-gate-modal').hidden = false;
      $('input-pin-login').focus();
    }
  }
}
