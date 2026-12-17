/**
 * Orquestador principal de la interfaz cómic ESTUDIO 3D (Escritorio + PWA Móvil).
 */
import { api } from './api.js';
import { initAuthAndModals } from './modals.js';
import { applyEconomyToUI, updateEstimateUI, updateLivePreviewSVG } from './preview.js';
import { $, getSpoolHexes, setActiveCard, showToast, state } from './state.js';

function syncVisibilityForProductAndShape() {
  const p = state.producto;
  const titles = {
    llavero: 'ELIGE LA FORMA DEL LLAVERO',
    tarjeta: 'ELIGE EL FORMATO DE LA TARJETA',
    iman: 'ELIGE LA FORMA DEL IMÁN',
    personalizado: 'DEFINE LA FORMA PERSONALIZADA',
  };
  $('step2-title').textContent = titles[p];

  const sBtns = document.querySelectorAll('.shape-card');
  if (p === 'tarjeta') {
    sBtns[0].dataset.shape = 'iso_estandar';
    sBtns[0].querySelector('.shape-title').textContent = '1. Tarjeta ISO (85.6×54)';
    sBtns[1].dataset.shape = 'cuadrada';
    sBtns[1].querySelector('.shape-title').textContent = '2. Cuadrada (65×65)';
    sBtns[2].dataset.shape = 'placa_mostrador';
    sBtns[2].querySelector('.shape-title').textContent = '3. Placa Mostrador';
    sBtns[3].dataset.shape = 'personalizado';
    if (!['iso_estandar', 'cuadrada', 'placa_mostrador', 'personalizado'].includes(state.forma)) {
      state.forma = 'iso_estandar';
      setActiveCard('.shape-card', sBtns[0]);
      $('input-length').value = '85.6';
      $('input-width').value = '54';
    }
  } else {
    sBtns[0].dataset.shape = 'silueta_logo';
    sBtns[0].querySelector('.shape-title').textContent = '1. Silueta de logo / nombre';
    sBtns[1].dataset.shape = 'rectangulo';
    sBtns[1].querySelector('.shape-title').textContent = '2. Rectángulo';
    sBtns[2].dataset.shape = 'circulo';
    sBtns[2].querySelector('.shape-title').textContent = '3. Círculo';
    sBtns[3].dataset.shape = 'personalizado';
    if (['iso_estandar', 'cuadrada', 'placa_mostrador'].includes(state.forma)) {
      state.forma = 'silueta_logo';
      setActiveCard('.shape-card', sBtns[0]);
    }
  }

  $('custom-shape-drawer').hidden = (state.forma !== 'personalizado' && p !== 'personalizado');
  $('custom-hardware-panel').hidden = (p !== 'personalizado');

  const hideWidth = (state.forma === 'silueta_logo' || state.forma === 'circulo' || state.forma === 'cuadrada');
  $('width-field-wrap').hidden = hideWidth;
  $('label-length').textContent = state.forma === 'circulo' ? 'Diámetro (mm)' : (state.forma === 'silueta_logo' ? 'Tamaño máx. (mm)' : 'Largo (mm)');

  const customHw = $('select-custom-hardware').value;
  $('hole-panel').hidden = !(p === 'llavero' || (p === 'personalizado' && customHw === 'argolla_llavero'));
  $('magnet-panel').hidden = !(p === 'iman' || (p === 'personalizado' && customHw === 'iman_neodimio'));
  $('nfc-panel').hidden = (p === 'iman');

  if (p === 'iman' && state.caras === 2) {
    setSides(1);
    showToast('En Imanes la cara trasera lleva el neodimio (cambiado a 1 lado).');
  }
  $('btn-2-sides').disabled = (p === 'iman');
  $('btn-2-sides').classList.toggle('opacity-40', p === 'iman');

  const qrActive = state.caras === 2 && (state.tipo_cara_trasera === 'codigo_qr' || state.tipo_cara_trasera === 'qr_y_texto');
  $('qr-validation-badge').hidden = !qrActive;

  updateLivePreviewSVG();
  updateEstimateUI();
}

function setNfc(mode) {
  state.modo_nfc = mode;
  const activeBtn = document.querySelector(`[data-nfc="${mode}"]`);
  document.querySelectorAll('.nfc-btn').forEach((b) => {
    const act = b === activeBtn;
    b.setAttribute('aria-pressed', String(act));
    b.classList.toggle('bg-light-primary', act);
    b.classList.toggle('text-light-on-primary', act);
    b.classList.toggle('bg-light-surface-container-low', !act);
    b.classList.toggle('text-light-on-surface', !act);
  });
  $('nfc-pause-alert').hidden = (mode !== 'embutido_interno');
  if (mode === 'embutido_interno' && parseFloat($('input-thickness').value || '0') < 3.4) {
    $('input-thickness').value = '3.6';
  }
  updateLivePreviewSVG();
  updateEstimateUI();
}

function setSides(n) {
  state.caras = n;
  const two = n === 2;
  $('face2-block').hidden = !two;
  $('btn-2-sides').setAttribute('aria-pressed', String(two));
  $('btn-1-side').setAttribute('aria-pressed', String(!two));
  $('btn-2-sides').classList.toggle('bg-light-secondary', two);
  $('btn-2-sides').classList.toggle('text-light-on-secondary', two);
  $('btn-2-sides').classList.toggle('bg-light-surface-container-lowest', !two);
  $('btn-2-sides').classList.toggle('text-light-on-surface', !two);
  $('btn-1-side').classList.toggle('bg-light-secondary', !two);
  $('btn-1-side').classList.toggle('text-light-on-secondary', !two);
  $('btn-1-side').classList.toggle('bg-light-surface-container-lowest', two);
  $('btn-1-side').classList.toggle('text-light-on-surface', two);

  const pocketBtn = document.querySelector('[data-nfc="bolsillo_trasero"]');
  pocketBtn.disabled = two;
  pocketBtn.classList.toggle('opacity-40', two);
  if (two && state.modo_nfc === 'bolsillo_trasero') {
    setNfc('embutido_interno');
    showToast('En 2 lados el chip NFC pasa a Embutido Invisible en núcleo (Pausa Z=2.0 mm).');
  }
  syncVisibilityForProductAndShape();
}

function syncBackModePanels() {
  const m = state.tipo_cara_trasera;
  $('back-img2-panel').hidden = (m !== 'imagen');
  $('back-qr-panel').hidden = !(m === 'codigo_qr' || m === 'qr_y_texto');
  $('back-label-wrap').hidden = (m !== 'qr_y_texto');
  $('back-text-panel').hidden = (m !== 'texto');
  syncVisibilityForProductAndShape();
}

function wireImageDropzone(dropEl, inputEl, btnEl, onLoaded) {
  function handleFile(file) {
    if (!file || !file.type.startsWith('image/')) {
      showToast('Por favor selecciona una imagen PNG, JPG o WEBP.', true);
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      showToast('La imagen supera los 10 MB permitidos.', true);
      return;
    }
    const reader = new FileReader();
    reader.onload = () => onLoaded(file.name, reader.result);
    reader.readAsDataURL(file);
  }
  btnEl.addEventListener('click', () => inputEl.click());
  inputEl.addEventListener('change', () => { if (inputEl.files[0]) handleFile(inputEl.files[0]); });
  dropEl.addEventListener('dragover', (e) => { e.preventDefault(); dropEl.classList.add('drop-active'); });
  dropEl.addEventListener('dragleave', () => dropEl.classList.remove('drop-active'));
  dropEl.addEventListener('drop', (e) => {
    e.preventDefault();
    dropEl.classList.remove('drop-active');
    if (e.dataTransfer.files[0]) handleFile(e.dataTransfer.files[0]);
  });
}

async function runGeneration() {
  const btn = $('btn-generate-3mf');
  const mobBtn = $('btn-mobile-generate');
  if (state.tipo_cara_frontal !== 'solo_texto' && !state.imagen_frontal_b64) {
    showToast('Primero sube una imagen PNG/JPG en Cara 1 (o pulsa "Usar ejemplo Ehecachichtli").', true);
    return;
  }
  if (state.caras === 2 && state.tipo_cara_trasera === 'imagen' && !state.imagen_trasera_b64) {
    showToast('Sube la segunda imagen en Cara 2 (o elige QR / Texto).', true);
    return;
  }

  btn.disabled = true;
  if (mobBtn) mobBtn.disabled = true;
  $('gen-icon').textContent = 'progress_activity';
  $('gen-icon').classList.add('spin-fast');
  $('gen-label').textContent = 'GENERANDO .3MF MULTICOLOR...';

  try {
    const hexes = getSpoolHexes();
    const payload = {
      producto: state.producto,
      forma: state.forma,
      tipo_cara_frontal: state.tipo_cara_frontal,
      imagen_frontal_data_url: state.imagen_frontal_b64,
      texto_frontal_linea1: $('input-front-line1').value,
      texto_frontal_linea2: $('input-front-line2').value,
      caras: state.caras,
      tipo_cara_trasera: state.tipo_cara_trasera,
      imagen_trasera_data_url: state.imagen_trasera_b64,
      contenido_qr_trasero: $('input-back-url').value,
      texto_trasero_linea1: state.tipo_cara_trasera === 'qr_y_texto' ? $('input-back-label').value : $('input-back-text1').value,
      texto_trasero_linea2: $('input-back-text2').value,
      largo_mm: parseFloat($('input-length').value || '65'),
      ancho_mm: $('width-field-wrap').hidden ? null : parseFloat($('input-width').value || '40'),
      grosor_mm: parseFloat($('input-thickness').value || '3.2'),
      descripcion_forma: $('input-custom-shape').value,
      silueta_molde_data_url: state.silueta_b64,
      herraje_personalizado: $('select-custom-hardware').value,
      estilo_argolla: state.estilo_argolla,
      medida_neodimio: $('select-neodimio').value,
      cantidad_imanes: parseInt($('select-magnet-qty').value || '1', 10),
      modo_nfc: state.modo_nfc,
      orientacion: state.orientacion,
      num_colores: 4,
      paleta_forzada_hex: state.usar_paleta_fija ? hexes : null,
      color_base_hex: state.usar_paleta_fija ? hexes[0] : null,
      cantidad: parseInt($('input-qty').value || '1', 10),
      csv_texto: state.csv_texto,
    };

    const { ok, data } = await api.generar(payload);
    if (!ok) {
      throw new Error(data.error || 'Error generando el archivo .3MF');
    }

    state.ultimo_resultado = data;
    $('real-preview-img').src = `${data.urls.preview_png}&t=${Date.now()}`;
    $('real-preview-box').hidden = false;
    $('live-svg-box').hidden = true;

    (data.resumen.filamentos_3mf || []).forEach((f, idx) => {
      const slot = idx + 1;
      const cIn = document.querySelector(`[data-spool="${slot}"]`);
      const hIn = document.querySelector(`[data-spool-hex="${slot}"]`);
      if (cIn && hIn) { cIn.value = f.hex; hIn.value = f.hex; }
    });

    if (data.resumen.info_qr_trasero) {
      const qInfo = data.resumen.info_qr_trasero;
      $('qr-validation-badge').hidden = false;
      $('qr-validation-text').textContent = qInfo.apto_boquilla_04mm
        ? `QR validado 0.4 mm (píxel ${qInfo.ancho_modulo_mm} mm)`
        : `QR fino (${qInfo.ancho_modulo_mm} mm): usa URL más corta`;
    }

    applyEconomyToUI(data.economia);
    $('btn-download-unit').href = data.urls.descargar_3mf_unitario;
    $('btn-download-unit').hidden = false;
    if (data.urls.descargar_glb_color) {
      $('btn-download-glb').href = data.urls.descargar_glb_color;
      $('btn-download-glb').hidden = false;
    }

    if (window.innerWidth < 1024) {
      $('preview-aside').scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    showToast(`¡Listo! .3MF generado (${data.resumen.total_colores_usados} colores, ${data.resumen.dimensiones_mm.join('×')} mm)`);
  } catch (err) {
    showToast(err.message || 'Error al generar el archivo', true);
  } finally {
    btn.disabled = false;
    if (mobBtn) mobBtn.disabled = false;
    $('gen-icon').textContent = 'bolt';
    $('gen-icon').classList.remove('spin-fast');
    $('gen-label').textContent = '¡GENERAR .3MF CON COLORES PREDEFINIDOS!';
  }
}

function wireEvents() {
  // Paso 1: Producto
  document.querySelectorAll('.product-card').forEach((btn) => {
    btn.addEventListener('click', () => {
      const prev = state.producto;
      state.producto = btn.dataset.product;
      setActiveCard('.product-card', btn);
      if (state.producto === 'personalizado') {
        state.forma = 'personalizado';
        setActiveCard('.shape-card', document.querySelectorAll('.shape-card')[3]);
      } else if (state.producto === 'llavero' && prev !== 'llavero') {
        state.forma = 'silueta_logo';
        setActiveCard('.shape-card', document.querySelectorAll('.shape-card')[0]);
        $('input-length').value = '65';
        $('input-thickness').value = state.modo_nfc === 'embutido_interno' ? '3.6' : '3.2';
      } else if (state.producto === 'iman' && prev !== 'iman') {
        state.forma = 'silueta_logo';
        setActiveCard('.shape-card', document.querySelectorAll('.shape-card')[0]);
        $('input-length').value = '70';
        $('input-thickness').value = '4.0';
      }
      syncVisibilityForProductAndShape();
    });
  });

  // Paso 2: Forma
  document.querySelectorAll('.shape-card').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.forma = btn.dataset.shape;
      setActiveCard('.shape-card', btn);
      syncVisibilityForProductAndShape();
    });
  });
  $('select-custom-hardware').addEventListener('change', syncVisibilityForProductAndShape);

  // Paso 3: Cara 1 Tabs
  document.querySelectorAll('.face1-tab').forEach((tab) => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.face1-tab').forEach((t) => {
        t.setAttribute('aria-selected', 'false');
        t.classList.remove('bg-comic-yellow', 'text-on-comic-yellow', 'border-[2px]', 'border-comic-ink');
      });
      tab.setAttribute('aria-selected', 'true');
      tab.classList.add('bg-comic-yellow', 'text-on-comic-yellow', 'border-[2px]', 'border-comic-ink');
      state.tipo_cara_frontal = tab.dataset.face1Tab;
      $('face1-dropzone').hidden = (state.tipo_cara_frontal === 'solo_texto');
      $('face1-text-fields').hidden = (state.tipo_cara_frontal === 'imagen');
      updateLivePreviewSVG();
    });
  });

  // Uploads & Demos
  const setFace1Image = (name, dataUrl) => {
    state.imagen_frontal_b64 = dataUrl;
    $('face1-filename').textContent = `Cargada: ${name}`;
    $('face1-thumb-box').innerHTML = `<img src="${dataUrl}" alt="Cara 1" class="w-full h-full object-contain">`;
  };
  const setFace2Image = (name, dataUrl) => {
    state.imagen_trasera_b64 = dataUrl;
    $('face2-filename').textContent = `Cargada: ${name}`;
    $('face2-thumb-box').innerHTML = `<img src="${dataUrl}" alt="Cara 2" class="w-full h-full object-contain">`;
  };

  wireImageDropzone($('face1-dropzone'), $('file-face1'), $('btn-choose-face1'), (n, d) => {
    setFace1Image(n, d);
    showToast(`Imagen frontal lista: ${n}`);
  });
  wireImageDropzone($('face2-dropzone'), $('file-face2'), $('btn-choose-face2'), (n, d) => {
    setFace2Image(n, d);
    showToast(`Imagen trasera lista: ${n}`);
  });

  $('btn-load-demo-azteca').addEventListener('click', async () => {
    const { ok, data } = await api.getDemoImagen('azteca');
    if (ok) {
      setFace1Image(data.nombre, data.data_url);
      showToast('Ejemplo EHECACHICHTLI cargado listo para generar .3MF');
    }
  });
  $('btn-load-demo-cohete').addEventListener('click', async () => {
    const { ok, data } = await api.getDemoImagen('cohete');
    if (ok) {
      setFace2Image(data.nombre, data.data_url);
      showToast('Ejemplo Cohete cargado en Cara 2');
    }
  });

  // Molde y CSV
  $('btn-upload-mold').addEventListener('click', () => $('file-mold').click());
  $('file-mold').addEventListener('change', () => {
    const f = $('file-mold').files[0];
    if (!f) return;
    const r = new FileReader();
    r.onload = () => {
      state.silueta_b64 = r.result;
      $('mold-btn-label').textContent = `Molde: ${f.name.slice(0, 14)}`;
      showToast(`Silueta personalizada cargada: ${f.name}`);
    };
    r.readAsDataURL(f);
  });

  $('btn-csv-upload').addEventListener('click', () => $('file-csv').click());
  $('file-csv').addEventListener('change', () => {
    const f = $('file-csv').files[0];
    if (!f) return;
    const r = new FileReader();
    r.onload = () => {
      state.csv_texto = String(r.result || '');
      const lines = state.csv_texto.trim().split(/\r?\n/).filter((l) => l.trim());
      state.csv_count = Math.max(0, lines.length - 1);
      $('csv-btn-label').textContent = `CSV listo (${state.csv_count} nombres)`;
      $('btn-csv-clear').hidden = false;
      updateEstimateUI();
      showToast(`Lista CSV cargada con ${state.csv_count} piezas personalizadas`);
    };
    r.readAsText(f, 'UTF-8');
  });
  $('btn-csv-clear').addEventListener('click', () => {
    state.csv_texto = '';
    state.csv_count = 0;
    $('file-csv').value = '';
    $('csv-btn-label').textContent = 'Subir lista CSV de nombres distintos';
    $('btn-csv-clear').hidden = true;
    updateEstimateUI();
  });

  // 1 o 2 lados + Cara 2 + Herrajes + Orientación
  $('btn-1-side').addEventListener('click', () => setSides(1));
  $('btn-2-sides').addEventListener('click', () => setSides(2));

  document.querySelectorAll('.back-mode-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.back-mode-btn').forEach((b) => {
        const act = b === btn;
        b.setAttribute('aria-pressed', String(act));
        b.classList.toggle('bg-comic-yellow', act);
        b.classList.toggle('text-on-comic-yellow', act);
        b.classList.toggle('bg-light-surface-container-lowest', !act);
        b.classList.toggle('text-light-on-surface', !act);
      });
      state.tipo_cara_trasera = btn.dataset.backMode;
      syncBackModePanels();
    });
  });

  document.querySelectorAll('.hole-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.estilo_argolla = btn.dataset.hole;
      setActiveCard('.hole-btn', btn);
      updateLivePreviewSVG();
    });
  });

  document.querySelectorAll('.nfc-btn').forEach((btn) => {
    btn.addEventListener('click', () => setNfc(btn.dataset.nfc));
  });

  document.querySelectorAll('.orient-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.orientacion = btn.dataset.orient;
      setActiveCard('.orient-btn', btn);
      updateLivePreviewSVG();
    });
  });

  // 4 Filamentos AMS
  const syncPaletteButton = () => {
    const b = $('btn-palette-mode');
    b.setAttribute('aria-pressed', String(state.usar_paleta_fija));
    b.textContent = state.usar_paleta_fija ? 'Usar mis 4 rollos fijados' : 'Auto-detectar de imagen';
    b.classList.toggle('bg-comic-yellow', state.usar_paleta_fija);
    b.classList.toggle('bg-light-surface-container', !state.usar_paleta_fija);
  };
  $('btn-palette-mode').addEventListener('click', () => {
    state.usar_paleta_fija = !state.usar_paleta_fija;
    syncPaletteButton();
    showToast(state.usar_paleta_fija ? 'El .3MF usará exactamente tus 4 rollos AMS.' : 'El .3MF extraerá los 4 colores automáticamente de la imagen.');
  });
  document.querySelectorAll('.spool-color').forEach((inp) => {
    inp.addEventListener('input', () => {
      document.querySelector(`[data-spool-hex="${inp.dataset.spool}"]`).value = inp.value.toUpperCase();
      updateLivePreviewSVG();
    });
  });
  document.querySelectorAll('.spool-hex').forEach((inp) => {
    inp.addEventListener('change', () => {
      const val = inp.value.trim().toUpperCase();
      if (/^#[0-9A-F]{6}$/.test(val)) {
        document.querySelector(`[data-spool="${inp.dataset.spoolHex}"]`).value = val;
        updateLivePreviewSVG();
      }
    });
  });
  document.querySelectorAll('.spool-lock-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const locked = btn.getAttribute('aria-pressed') === 'true';
      btn.setAttribute('aria-pressed', String(!locked));
      btn.textContent = !locked ? 'Fijado' : 'Auto';
      btn.classList.toggle('bg-comic-yellow', !locked);
      btn.classList.toggle('bg-light-surface-container-lowest', locked);
      state.usar_paleta_fija = Array.from(document.querySelectorAll('.spool-lock-btn')).some((x) => x.getAttribute('aria-pressed') === 'true');
      syncPaletteButton();
    });
  });

  ['input-front-line1', 'input-front-line2', 'input-back-label', 'input-back-text1', 'input-back-text2'].forEach((id) => {
    $(id).addEventListener('input', updateLivePreviewSVG);
  });
  ['input-length', 'input-width', 'input-thickness', 'input-qty', 'select-magnet-qty'].forEach((id) => {
    $(id).addEventListener('input', updateEstimateUI);
  });

  $('btn-toggle-live-svg').addEventListener('click', () => {
    $('real-preview-box').hidden = true;
    $('live-svg-box').hidden = false;
  });

  // Botones principales + barra móvil
  $('btn-generate-3mf').addEventListener('click', runGeneration);
  $('btn-mobile-generate').addEventListener('click', runGeneration);
  $('btn-mobile-preview').addEventListener('click', () => {
    $('preview-aside').scrollIntoView({ behavior: 'smooth', block: 'start' });
  });

  $('btn-download-bed').addEventListener('click', () => {
    if (!state.ultimo_resultado) {
      showToast('Primero haz clic en "¡GENERAR .3MF CON COLORES PREDEFINIDOS!" para construir la cama.', true);
      return;
    }
    window.location.href = state.ultimo_resultado.urls.descargar_3mf_cama;
    showToast('Descargando archivo .3MF de la cama completa...');
  });

  $('btn-copy-wa').addEventListener('click', async () => {
    const qty = state.csv_count > 0 ? state.csv_count : Math.max(1, parseInt($('input-qty').value || '1', 10));
    const unitPrice = qty >= 30 ? $('price-bulk').textContent : (qty >= 10 ? $('price-dozen').textContent : $('price-retail').textContent);
    const unitNum = parseFloat(unitPrice.replace(/[^0-9.]/g, '')) || 0;
    const dimsTxt = state.ultimo_resultado ? `${state.ultimo_resultado.resumen.dimensiones_mm.join(' × ')} mm` : `${$('input-length').value} mm`;
    const moneda = (state.costos && state.costos.moneda) || 'MXN';
    const msg = [
      '*COTIZACIÓN ESTUDIO 3D*',
      `• Producto: ${state.producto.toUpperCase()} (${state.caras} lado${state.caras > 1 ? 's' : ''}, multicolor hasta 4 tonos)`,
      `• Medidas: ${dimsTxt}`,
      `• Cantidad: ${qty} pza(s)`,
      `• Precio unitario: ${unitPrice} ${moneda}`,
      `• *Total estimado: $${Math.round(unitNum * qty)} ${moneda}*`,
    ].join('\n');
    try {
      await navigator.clipboard.writeText(msg);
      showToast('¡Cotización copiada al portapapeles para pegar en WhatsApp!');
    } catch {
      prompt('Copia tu cotización de WhatsApp:', msg);
    }
  });
}

// Arranque limpio
wireEvents();
syncBackModePanels();
syncVisibilityForProductAndShape();
initAuthAndModals();
