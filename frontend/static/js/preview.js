/**
 * Vista previa SVG dual en vivo y cálculo visual estimado antes de generar el .3MF real.
 */
import { $, getSpoolHexes, state } from './state.js';

export function updateLivePreviewSVG() {
  const [cBase, cClaro, cAcento, cExtra] = getSpoolHexes();
  const isCircle = state.forma === 'circulo' || (state.forma === 'silueta_logo' && state.producto !== 'tarjeta');
  const isShield = state.forma === 'personalizado';
  const line1 = ($('input-front-line1').value || 'SOFÍA').toUpperCase().slice(0, 14);
  const line2 = ($('input-front-line2').value || '').toUpperCase().slice(0, 18);
  const backLabel = ($('input-back-label').value || 'WHATSAPP').toUpperCase().slice(0, 12);
  const backT1 = ($('input-back-text1').value || '55-1234-5678').toUpperCase().slice(0, 14);

  const shapeMarkup = isCircle
    ? `<circle cx="90" cy="66" r="44" fill="${cBase}" stroke="#111827" stroke-width="3"/><circle cx="90" cy="66" r="37" fill="none" stroke="${cAcento}" stroke-width="2.5"/>`
    : isShield
      ? `<path d="M90 22 L145 32 V70 C145 96 90 112 90 112 C90 112 35 96 35 70 V32 Z" fill="${cBase}" stroke="#111827" stroke-width="3"/>`
      : `<rect x="20" y="24" width="140" height="84" rx="14" fill="${cBase}" stroke="#111827" stroke-width="3"/><rect x="27" y="31" width="126" height="70" rx="9" fill="none" stroke="${cAcento}" stroke-width="2.5"/>`;

  let holeMarkup = '';
  if (state.producto === 'llavero' || (state.producto === 'personalizado' && $('select-custom-hardware').value === 'argolla_llavero')) {
    if (state.estilo_argolla === 'orejeta_arriba') {
      holeMarkup = `<circle cx="90" cy="14" r="9" fill="${cBase}" stroke="#111827" stroke-width="2.5"/><circle cx="90" cy="14" r="4" fill="#FFFDF5" stroke="#111827" stroke-width="2"/>`;
    } else if (state.estilo_argolla === 'orejeta_izquierda') {
      holeMarkup = `<circle cx="14" cy="66" r="9" fill="${cBase}" stroke="#111827" stroke-width="2.5"/><circle cx="14" cy="66" r="4" fill="#FFFDF5" stroke="#111827" stroke-width="2"/>`;
    } else if (state.estilo_argolla === 'agujero_esquina_sup_izq') {
      holeMarkup = `<circle cx="34" cy="38" r="5" fill="#FFFDF5" stroke="#111827" stroke-width="2"/>`;
    } else if (state.estilo_argolla === 'agujero_interno_izquierda') {
      holeMarkup = `<circle cx="34" cy="66" r="5" fill="#FFFDF5" stroke="#111827" stroke-width="2"/>`;
    } else {
      holeMarkup = `<circle cx="90" cy="35" r="5" fill="#FFFDF5" stroke="#111827" stroke-width="2"/>`;
    }
  }

  const frontArt = state.tipo_cara_frontal === 'solo_texto'
    ? `<text x="90" y="${line2 ? 64 : 72}" text-anchor="middle" fill="${cClaro}" font-family="Boogaloo,sans-serif" font-size="22">${line1}</text>${line2 ? `<text x="90" y="82" text-anchor="middle" fill="${cAcento}" font-family="Truculenta,sans-serif" font-size="11" font-weight="bold">${line2}</text>` : ''}`
    : state.tipo_cara_frontal === 'imagen_y_texto'
      ? `<circle cx="90" cy="52" r="16" fill="${cExtra}" stroke="${cClaro}" stroke-width="2.5"/><text x="90" y="57" text-anchor="middle" fill="#FFF" font-family="Boogaloo,sans-serif" font-size="11">LOGO</text><text x="90" y="86" text-anchor="middle" fill="${cClaro}" font-family="Boogaloo,sans-serif" font-size="17">${line1}</text>`
      : `<circle cx="90" cy="66" r="24" fill="${cClaro}" stroke="${cAcento}" stroke-width="3"/><circle cx="90" cy="66" r="12" fill="${cExtra}"/><text x="90" y="70" text-anchor="middle" fill="#FFF" font-family="Boogaloo,sans-serif" font-size="11">LOGO</text>`;

  let backArt = '';
  if (state.producto === 'iman' || (state.producto === 'personalizado' && $('select-custom-hardware').value === 'iman_neodimio')) {
    backArt = `<circle cx="90" cy="66" r="14" fill="#9CA3AF" stroke="#111827" stroke-width="2" stroke-dasharray="3 2"/><text x="90" y="70" text-anchor="middle" fill="#111827" font-family="Xanh Mono,monospace" font-size="9">IMÁN</text>`;
  } else if (state.caras === 1) {
    backArt = state.modo_nfc === 'bolsillo_trasero'
      ? `<circle cx="90" cy="66" r="18" fill="#E5E7EB" stroke="#111827" stroke-width="2" stroke-dasharray="3 2"/><text x="90" y="70" text-anchor="middle" fill="#111827" font-family="Xanh Mono,monospace" font-size="9">NFC</text>`
      : `<text x="90" y="70" text-anchor="middle" fill="${cClaro}" opacity="0.65" font-family="Truculenta,sans-serif" font-size="12">RESPALDO LISO</text>`;
  } else if (state.tipo_cara_trasera === 'codigo_qr' || state.tipo_cara_trasera === 'qr_y_texto') {
    backArt = `<rect x="68" y="40" width="44" height="44" rx="3" fill="${cClaro}" stroke="#111827" stroke-width="2"/><rect x="73" y="45" width="11" height="11" fill="${cBase}"/><rect x="96" y="45" width="11" height="11" fill="${cBase}"/><rect x="73" y="68" width="11" height="11" fill="${cBase}"/><rect x="88" y="60" width="8" height="8" fill="${cBase}"/>`
      + (state.tipo_cara_trasera === 'qr_y_texto' ? `<text x="90" y="97" text-anchor="middle" fill="${cClaro}" font-family="Boogaloo,sans-serif" font-size="12">${backLabel}</text>` : '');
  } else if (state.tipo_cara_trasera === 'texto') {
    backArt = `<text x="90" y="70" text-anchor="middle" fill="${cClaro}" font-family="Boogaloo,sans-serif" font-size="15">${backT1}</text>`;
  } else {
    backArt = `<polygon points="90,42 108,82 72,82" fill="${cAcento}" stroke="${cClaro}" stroke-width="2"/><text x="90" y="76" text-anchor="middle" fill="#FFF" font-family="Boogaloo,sans-serif" font-size="10">IMG 2</text>`;
  }

  const frontOnBottom = (state.caras === 1 && state.orientacion === 'boca_abajo');
  $('preview-top-svg').innerHTML = holeMarkup + shapeMarkup + (frontOnBottom ? backArt : frontArt);
  $('preview-pei-svg').innerHTML = holeMarkup + shapeMarkup + (frontOnBottom ? frontArt : backArt);
}

export function applyEconomyToUI(eco) {
  $('stat-per-bed').textContent = `${eco.por_cama} pzs`;
  $('stat-grams').textContent = `${eco.gramos_unidad} g`;
  $('stat-time').textContent = eco.tiempo_cama_txt;
  if (eco.costo_real_unit !== null && eco.costo_real_unit !== undefined && state.rol === 'admin') {
    $('price-cost').textContent = `$${Number(eco.costo_real_unit).toFixed(2)}`;
  }
  $('price-retail').textContent = `$${Math.round(eco.precio_menudeo)}`;
  $('price-dozen').textContent = `$${Math.round(eco.precio_docena)}`;
  $('price-bulk').textContent = `$${Math.round(eco.precio_mayoreo)}`;
}

export function updateEstimateUI() {
  const q = state.csv_count > 0 ? state.csv_count : Math.max(1, parseInt($('input-qty').value || '1', 10));
  const L = Math.max(25, parseFloat($('input-length').value || '65'));
  const W = $('width-field-wrap').hidden ? L : Math.max(20, parseFloat($('input-width').value || '40'));
  const H = Math.max(1.8, parseFloat($('input-thickness').value || '3.2'));
  const cols = Math.max(1, Math.floor(214 / (L + 4)));
  const rows = Math.max(1, Math.floor(214 / (W + 4)));
  const perBed = cols * rows;
  $('stat-per-bed').textContent = `${perBed} pzs`;

  const c = {
    filamento_kg: 380, electricidad_hora: 1.5, desgaste_hora: 3.5,
    argolla_unidad: 1.8, iman_unidad: 3.0, nfc_unidad: 7.5,
    mult_menudeo: 4.2, mult_docena: 3.0, mult_mayoreo: 2.2,
    minimo_menudeo: 55, minimo_docena: 38, minimo_mayoreo: 28,
    ...(state.costos || {}),
  };
  const volCm3 = (L * W * H * 0.72) / 1000.0;
  const gUnit = +(volCm3 * 1.24 * 1.12 + 12.0 / Math.min(q, perBed)).toFixed(1);
  $('stat-grams').textContent = `${gUnit} g`;
  const hBed = Math.max(0.35, ((gUnit * Math.min(q, perBed)) / 1.24) / 12.5);
  const hInt = Math.floor(hBed);
  const mInt = Math.round((hBed - hInt) * 60);
  $('stat-time').textContent = hInt > 0 ? `${hInt}h ${String(mInt).padStart(2, '0')}m` : `${Math.max(15, mInt)}m`;

  const magQty = parseInt($('select-magnet-qty').value || '1', 10);
  const hw = state.producto === 'iman'
    ? { lbl: 'Imanes', txt: `${q * magQty} uds`, u: c.iman_unidad * magQty }
    : state.producto === 'tarjeta'
      ? { lbl: 'NFC', txt: state.modo_nfc === 'ninguno' ? '0' : `${q}`, u: state.modo_nfc === 'ninguno' ? 0 : c.nfc_unidad }
      : { lbl: 'Aros / NFC', txt: state.modo_nfc === 'ninguno' ? `${q} + 0` : `${q} + ${q}`, u: c.argolla_unidad + (state.modo_nfc === 'ninguno' ? 0 : c.nfc_unidad) };
  $('stat-supplies-label').textContent = hw.lbl;
  $('stat-supplies').textContent = hw.txt;

  const costoReal = +((gUnit / 1000) * c.filamento_kg + (hBed / Math.min(q, perBed)) * (c.electricidad_hora + c.desgaste_hora) + hw.u).toFixed(2);
  if (state.rol === 'admin') {
    $('price-cost').textContent = `$${costoReal.toFixed(2)}`;
  }
  $('price-retail').textContent = `$${Math.round(Math.max(c.minimo_menudeo, costoReal * c.mult_menudeo))}`;
  $('price-dozen').textContent = `$${Math.round(Math.max(c.minimo_docena, costoReal * c.mult_docena))}`;
  $('price-bulk').textContent = `$${Math.round(Math.max(c.minimo_mayoreo, costoReal * c.mult_mayoreo))}`;
}
