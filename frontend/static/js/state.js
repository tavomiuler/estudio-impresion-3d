/**
 * Estado único centralizado de ESTUDIO 3D y utilidades DOM ligeras.
 */
export const state = {
  rol: 'admin',
  auth_habilitada: false,
  producto: 'llavero',
  forma: 'silueta_logo',
  tipo_cara_frontal: 'imagen',
  caras: 2,
  tipo_cara_trasera: 'qr_y_texto',
  estilo_argolla: 'orejeta_arriba',
  modo_nfc: 'embutido_interno',
  orientacion: 'normal',
  usar_paleta_fija: false,
  imagen_frontal_b64: null,
  imagen_trasera_b64: null,
  silueta_b64: null,
  csv_texto: '',
  csv_count: 0,
  costos: null,
  ultimo_resultado: null,
};

export const $ = (id) => document.getElementById(id);

let toastTimer = null;
export function showToast(msg, isError = false) {
  const banner = $('toast-banner');
  $('toast-text').textContent = msg;
  banner.classList.toggle('bg-light-error-container', isError);
  banner.classList.toggle('text-light-on-error-container', isError);
  banner.classList.toggle('bg-comic-yellow', !isError);
  banner.classList.toggle('text-on-comic-yellow', !isError);
  banner.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    banner.hidden = true;
  }, isError ? 5200 : 3400);
}

export function setActiveCard(selector, activeBtn) {
  document.querySelectorAll(selector).forEach((b) => {
    const isAct = b === activeBtn;
    b.setAttribute('aria-pressed', String(isAct));
    b.classList.toggle('bg-light-primary', isAct);
    b.classList.toggle('text-light-on-primary', isAct);
    b.classList.toggle('hover:bg-light-primary-container', isAct);
    b.classList.toggle('bg-light-surface-container-lowest', !isAct);
    b.classList.toggle('text-light-on-surface', !isAct);
    b.classList.toggle('hover:bg-light-surface-container', !isAct);
    const sub = b.querySelector('.card-subtitle');
    if (sub) {
      sub.classList.toggle('text-light-on-primary-container', isAct);
      sub.classList.toggle('text-light-on-surface-variant', !isAct);
    }
  });
}

export function getSpoolHexes() {
  return [1, 2, 3, 4].map((i) => document.querySelector(`[data-spool="${i}"]`).value.toUpperCase());
}
