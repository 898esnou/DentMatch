/* =========================================================================
   PORTAL DEL PACIENTE - lógica de la página (datos reales desde la API)
   1. Ayudas y catálogos
   2. Perfil y resumen
   3. Publicar una solicitud (buscador)
   4. Estudiantes disponibles y "Solicitar atención"
   5. Interruptor del buscador (consultar / publicar)
   6. Haz tu consulta (búsqueda semántica)
   7. Mis solicitudes con sus candidatos (postulaciones)
   8. Acciones (un solo oyente para todos los botones)
   Requiere session.js, api.js, utils.js y formulario-modal.js cargados antes.
   ========================================================================= */

/* ---------- 1. AYUDAS Y CATÁLOGOS ---------- */
let AREAS = [];
let solicitudes = [];
let postulaciones = [];
let estudiantes = [];
let filtroActual = "todos";                   // pestaña activa de "Estudiantes disponibles"
let avisoSinEstudiantes = "";                 // texto cuando la lista de estudiantes queda vacía
const solicitudesDesplegadas = new Set();     // ids de solicitudes con sus candidatos a la vista

// "Mostrar más / menos": cuántos elementos se ven al inicio en cada lista.
const LIMITE_ESTUDIANTES = 3;
const LIMITE_SOLICITUDES = 5;
const expandido = {};
const listaConVerMas = (clave, items, limite, fila) => conVerMas(clave, items, limite, fila, expandido[clave]);

const botonEliminar = (accion, id, etiqueta) =>
  `<button class="icon-btn" aria-label="${etiqueta}" title="${etiqueta}" data-accion="${accion}" data-id="${id}">
    <span class="material-symbols-rounded">delete</span>
  </button>`;

const nombreArea = (clave) => (AREAS.find((a) => a.clave === clave) || {}).nombre || clave;

function hace(iso) {
  const dias = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);
  if (dias <= 0) return "Creada hoy";
  return dias === 1 ? "Creada hace 1 día" : `Creada hace ${dias} días`;
}

const solicitudesAbiertas = () => solicitudes.filter((s) => ["Abierta", "En Revisión"].includes(s.estado));
const solicitudActiva = () => solicitudes.find((s) => String(s.id) === document.getElementById("solicitud-activa").value);

/* ---------- 2. PERFIL Y RESUMEN ---------- */
async function cargarPerfil() {
  const datos = await obtenerJson("/api/perfil");
  const comuna = datos.paciente && datos.paciente.comuna;
  poner("perfil-comuna", comuna || "sin definir");
}

async function cargarResumen() {
  const r = await obtenerJson("/api/resumen");
  poner("stat-activas", r.solicitudes_activas);
  poner("stat-completados", r.tratamientos_completados);
  poner("stat-por-responder", r.notificaciones);
}

/* ---------- AVISO DE DATOS PERSONALES (mientras se escribe) ---------- */
// Revisión rápida en el navegador: no sustituye al filtro del servidor, solo le da al paciente la oportunidad
// de borrar lo que no hace falta (RUT, correo, teléfono, nombre, tarjeta, dirección...) antes de enviarlo.
const sinTildes = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

// Dígito verificador de un RUT chileno (módulo 11): "12345678" -> "5". Igual que digito_verificador() en privacidad.py.
function digitoVerificadorRut(cuerpo) {
  let suma = 0, factor = 2;
  for (const d of [...cuerpo].reverse()) {
    suma += Number(d) * factor;
    factor = factor === 7 ? 2 : factor + 1;
  }
  const resto = 11 - (suma % 11);
  return resto === 11 ? "0" : resto === 10 ? "K" : String(resto);
}
// "123456785" o "12345678k" pegados: cuenta como RUT si el último dígito es el verificador correcto o es una K.
const hayRutPegado = (texto) =>
  [...texto.matchAll(/(?<![\w.])(\d{7,8})([\dkK])(?![\w])/g)]
    .some((m) => m[2].toUpperCase() === "K" || digitoVerificadorRut(m[1]) === m[2].toUpperCase());

function cumpleLuhn(digitos) {
  let suma = 0;
  [...digitos].reverse().forEach((c, i) => {
    let d = Number(c);
    if (i % 2 === 1) d = d * 2 > 9 ? d * 2 - 9 : d * 2;
    suma += d;
  });
  return suma % 10 === 0;
}
const hayTarjeta = (texto) =>
  [...texto.matchAll(/(?<![\w.])(?:\d[ -]?){12,18}\d(?![\w])/g)].some((m) => {
    const solo = m[0].replace(/\D/g, "");
    return solo.length >= 13 && solo.length <= 19 && cumpleLuhn(solo);
  });
const hayTelefonoConEtiqueta = (texto) =>
  [...texto.matchAll(/\b(?:tel[eé]fono|tel|fono|celular|cel|whatsapp|wsp|wasap|contacto|n[uú]mero)\b[\s:.-]{0,6}(\+?\(?\d[\d\s.\-()]{5,18}\d)/gi)]
    .some((m) => m[1].replace(/\D/g, "").length >= 7);

// Nombres y apellidos: usa las listas de nombres-comunes.js (generadas desde el servidor). Los nombres sin otro
// significado ("Benjamín", "felipe") avisan siempre; los que también son palabras ("Rosa", "Clara", "Tomás") solo
// con mayúscula y una señal (un apellido al lado o "mi hijo", "la señora"...).
function hayNombre(texto) {
  if (typeof NOMBRES_PRIVACIDAD === "undefined") return false;
  const N = NOMBRES_PRIVACIDAD;
  const tokens = [...texto.matchAll(/[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+/g)].map((m) => ({
    n: sinTildes(m[0]), mayus: m[0][0] !== m[0][0].toLowerCase(), ini: m.index, fin: m.index + m[0].length,
  }));
  const entre = (a, b) => texto.slice(a.fin, b.ini);
  for (let i = 0; i < tokens.length; i++) {
    const t = tokens[i], ant = tokens[i - 1], sig = tokens[i + 1];
    if (N.seguros.has(t.n)) return true;
    if (N.titulos.has(t.n) && sig && sig.mayus && !N.noNombre.has(sig.n) && /^\.?[ ]{1,2}$/.test(entre(t, sig))) return true;
    if (!t.mayus) continue;
    if (N.apellidos.has(t.n)) return true;
    if (N.ambiguos.has(t.n)) {
      const trasAviso = ant && N.contexto.has(ant.n) && /^,?[ ]{1,2}$/.test(entre(ant, t));
      const juntoAOtro = sig && /^[ ]{1,2}$/.test(entre(t, sig))
        && (N.apellidos.has(sig.n) || (sig.mayus && !N.noNombre.has(sig.n) && sig.n.length > 2));
      if (trasAviso || juntoAOtro) return true;
    }
  }
  return false;
}

const PATRONES_DATOS = [
  ["un RUT", (t) =>
    /(?<![\w.])\d{1,2}\.\d{3}\.\d{3}\s?-?\s?[\dkK]\b|(?<![\w.])\d{7,8}\s?-\s?[\dkK]\b|\b(?:rut|run)\b\D{0,6}\d/i.test(t)
    || /(?<![\w.])\d{1,2}[ .]\d{3}[ .]\d{3}\s*-?\s*[\dkK]\b/.test(t)
    || /(?<![\w.$])(?<!\$ )[1-9]\d\.\d{3}\.\d{3}(?![\w.,])/.test(t)
    || hayRutPegado(t)],
  ["un correo", /[\w.+-]+\s*(?:@|\(\s*at\s*\)|\[\s*at\s*\]|\barroba\b)\s*[\w-]+/i],
  ["un teléfono", (t) =>
    /(?:\+?56[\s-]?)?9[\s-]?\d{4}[\s-]?\d{4}|(?<![\w])\d{8,9}(?![\w])/.test(t)
    || /(?<![\w])(?:\+?\s?56[\s\-.]?)?9(?:[\s\-.]?\d){8}(?![\w])/.test(t)
    || /(?<![\w])(?:\+?\s?56[\s\-.]?)?\(?(?:2\)?(?:[\s\-.]?\d){8}|(?:3[2-5]|4[1-5]|5[1-8]|6[1-5]|7[1-5])\)?(?:[\s\-.]?\d){7})(?![\w])/.test(t)
    || /(?<![\w])\+\d{1,3}(?:[\s\-.]?\d){8,11}(?![\w])/.test(t)
    || /(?:\b(?:cero|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)\b[\s,.-]*){7,}/i.test(t)
    || hayTelefonoConEtiqueta(t)],
  ["un nombre o apellido", (t) =>
    /\b(?:me llamo|mi nombre(?: completo)? es|mi nombre:|mi apellido es|soy [A-ZÁÉÍÓÚÑ][a-záéíóúñ]+ [A-ZÁÉÍÓÚÑ])/i.test(t)
    || hayNombre(t)],
  ["una dirección", /\b(?:vivo en|mi direcci[oó]n es|calle|avenida|pasaje)\s+\S+.*\d|\b(?:villa|poblaci[oó]n|condominio|residencial)\s+[A-ZÁÉÍÓÚÑ]/i],
  ["una tarjeta o cuenta bancaria", (t) =>
    hayTarjeta(t) || /\b(?:n[uú]mero de cuenta|n[°º]? de cuenta|cuenta(?: rut| vista| corriente| de ahorros?)?|cta\.?)\b[\s:.-]{0,6}\d[\d\s.-]{5,20}\d/i.test(t)],
  ["una patente", /(?<![\w])(?:[BCDFGHJKLPRSTVWXYZ]{4}[\s-]?\d{2}|[A-Z]{2}[\s-]?\d{4})(?![\w])|\bpatente\b[\s:.-]{0,4}[A-Za-z]{2,4}[\s-]?\d{2,4}\b/],
  ["una fecha de nacimiento u otra fecha completa",
    /\b\d{1,2}\s+de\s+(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)\s+(?:de|del)\s+\d{4}\b|\b\d{1,2}[/.-]\d{1,2}[/.-]\d{4}\b/i],
  ["un enlace o usuario de red social", /(?:https?:\/\/|www\.)\S+|(?<![\w])@[A-Za-z0-9_.]{3,}|\b(?:instagram|insta|ig|facebook|tiktok|twitter|telegram)\s*[:=]\s*@?[A-Za-z0-9_.]{3,}/i],
];

const detectarDatosPersonales = (texto) =>
  PATRONES_DATOS.filter(([, patron]) => (typeof patron === "function" ? patron(texto) : patron.test(texto))).map(([nombre]) => nombre);

/**
 * Antes de enviar, si el texto parece traer datos personales se le pregunta a la persona si quiere enviarlo igual.
 * El botón "Sí" se habilita a los 3 segundos, para que lea el aviso y no lo confirme sin querer.
 * `modo` es "buscar" o "publicar". Devuelve una promesa: true = enviar, false = volver a corregir.
 */
const ESPERA_CONFIRMACION_S = 3;
function confirmarDatosPersonales(texto, modo) {
  const encontrados = detectarDatosPersonales(texto);
  if (!encontrados.length) return Promise.resolve(true);
  const publicar = modo === "publicar";
  return new Promise((resolver) => {
    const dialogo = document.createElement("dialog");
    dialogo.className = "dialogo-datos";
    dialogo.setAttribute("aria-labelledby", "confirmar-datos-titulo");
    dialogo.innerHTML = `
      <div class="dialogo-datos__cabecera">
        <span class="boton-datos__signo" aria-hidden="true">!</span>
        <h2 id="confirmar-datos-titulo">Tu texto parece tener datos personales</h2>
      </div>
      <div class="dialogo-datos__cuerpo">
        <p>Parece que escribiste <strong>${esc(encontrados.join(", "))}</strong>. No hace falta para ${publicar ? "publicar tu solicitud" : "buscar"}.</p>
        <p>${publicar
          ? "Si la publicas así, los estudiantes verán ese dato."
          : "DentMatch intenta ocultarlo antes de enviar tu texto a Google (Gemini), pero el filtro no es perfecto."}</p>
        <p class="dialogo-datos__nota">Te recomendamos borrarlo. ¿Quieres ${publicar ? "publicarla" : "enviarlo"} igual?</p>
      </div>
      <div class="dialogo-datos__pie">
        <button type="button" class="btn btn--outline" data-confirmar="no">Voy a corregirlo</button>
        <button type="button" class="btn btn--primary" data-confirmar="si" disabled aria-live="polite"></button>
      </div>`;
    const botonSi = dialogo.querySelector('[data-confirmar="si"]');
    const etiqueta = publicar ? "Sí, publicar" : "Sí, enviar";
    let restante = ESPERA_CONFIRMACION_S;
    botonSi.textContent = `${etiqueta} (${restante})`;
    const reloj = setInterval(() => {
      restante -= 1;
      if (restante > 0) {
        botonSi.textContent = `${etiqueta} (${restante})`;
        return;
      }
      clearInterval(reloj);
      botonSi.textContent = etiqueta;
      botonSi.disabled = false;
    }, 1000);
    const cerrar = (respuesta) => {
      clearInterval(reloj);
      if (dialogo.open) dialogo.close();
      dialogo.remove();
      resolver(respuesta);
    };
    dialogo.addEventListener("click", (e) => {
      const boton = e.target.closest("[data-confirmar]");
      if (boton && !boton.disabled) cerrar(boton.dataset.confirmar === "si");
      else if (e.target === dialogo) cerrar(false);                       // clic en el fondo = volver a corregir
    });
    dialogo.addEventListener("cancel", (e) => { e.preventDefault(); cerrar(false); });   // tecla Esc
    document.body.appendChild(dialogo);
    dialogo.showModal();
    dialogo.querySelector('[data-confirmar="no"]').focus();
  });
}

function vincularAvisoDeDatos(idTexto, idAviso) {
  const texto = document.getElementById(idTexto);
  const aviso = document.getElementById(idAviso);
  if (!texto || !aviso) return;
  texto.addEventListener("input", () => {
    const encontrados = detectarDatosPersonales(texto.value);
    aviso.hidden = !encontrados.length;
    if (!encontrados.length) return;
    aviso.innerHTML = `<span class="material-symbols-rounded" aria-hidden="true">privacy_tip</span>
      <span>Parece que escribiste ${esc(encontrados.join(", "))}. No hace falta para tu consulta: bórralo para cuidar tu privacidad.</span>`;
  });
}
vincularAvisoDeDatos("consulta-semantica", "aviso-datos-consulta-semantica");
vincularAvisoDeDatos("consulta", "aviso-datos-consulta");

/* ---------- 3. PUBLICAR UNA SOLICITUD ---------- */
function llenarAreas() {
  document.getElementById("area").innerHTML = AREAS
    .map((a) => `<option value="${esc(a.clave)}"${a.clave === "diagnostico" ? " selected" : ""}>${esc(a.nombre)}</option>`)
    .join("");
}

// Contador de la descripción (máximo 500 caracteres, igual que en la API).
function actualizarContador() {
  document.getElementById("contador-consulta").textContent = `${document.getElementById("consulta").value.length} / 500`;
}
document.getElementById("consulta").addEventListener("input", actualizarContador);
document.getElementById("search-form").addEventListener("reset", () => setTimeout(actualizarContador));

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.getElementById("consulta").value = chip.dataset.consulta;
    actualizarContador();
    if (chip.dataset.area) document.getElementById("area").value = chip.dataset.area;
    document.getElementById("urgente").checked = chip.dataset.urgente === "1";
  });
});

document.getElementById("search-form").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const texto = document.getElementById("consulta").value.trim();
  if (texto.length < 10) return mostrarAviso("Cuéntanos un poco más (mínimo 10 caracteres).", true);
  if (!(await confirmarDatosPersonales(texto, "publicar"))) return document.getElementById("consulta").focus();

  const distancia = document.getElementById("distancia").value;
  const boton = document.getElementById("boton-publicar");
  boton.disabled = true;
  try {
    const r = await apiJson("/api/solicitudes", "POST", {
      titulo: texto.length > 60 ? `${texto.slice(0, 57)}…` : texto,
      descripcion: texto,
      area: document.getElementById("area").value,
      urgente: document.getElementById("urgente").checked,
      distancia_max_km: distancia ? Number(distancia) : undefined,
    });
    if (!r.ok) return mostrarAviso(textoDeError(r), true);
    mostrarAviso(`Solicitud ${r.data.codigo} publicada.`);
    document.getElementById("search-form").reset();
    document.getElementById("area").value = "diagnostico";
    await recargarTodo(r.data.id);
    document.getElementById("resultados").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    mostrarAviso("No se pudo conectar con el servidor.", true);
  } finally {
    boton.disabled = false;
  }
});

/* ---------- 4. ESTUDIANTES DISPONIBLES ---------- */
function llenarSelectorSolicitud(seleccionarId) {
  const select = document.getElementById("solicitud-activa");
  const actual = seleccionarId ? String(seleccionarId) : select.value;
  const disponibles = solicitudesAbiertas();
  select.innerHTML = disponibles.length
    ? disponibles.map((s) => `<option value="${s.id}">${esc(s.codigo)} · ${esc(s.titulo)}</option>`).join("")
    : `<option value="">Crea una solicitud para poder pedir atención</option>`;
  if (disponibles.some((s) => String(s.id) === actual)) select.value = actual;
}

// Porcentaje de coincidencia (viene cuando hay una solicitud activa o en los resultados de "Haz tu consulta").
// El color y la frase acompañan al número, para que no dependa solo del color.
// Cuatro tramos: hasta 20 % naranja, hasta 50 % amarillo, hasta 70 % verde lima y hasta 100 % verde.
function nivelAfinidad(puntaje) {
  if (puntaje <= 20) return { clase: "naranja", frase: "Coincidencia baja" };
  if (puntaje <= 50) return { clase: "amarillo", frase: "Coincidencia parcial" };
  if (puntaje <= 70) return { clase: "lima", frase: "Buena coincidencia" };
  return { clase: "verde", frase: "Muy buena coincidencia" };
}

function bloqueAfinidad(e) {
  if (e.puntaje === undefined || e.puntaje === null) return "";
  const puntaje = Math.max(0, Math.min(100, Number(e.puntaje) || 0));
  const nivel = nivelAfinidad(puntaje);
  // Lo que coincide va primero; lo que no coincide (la disponibilidad) va al final, con otro icono.
  const motivos = (e.motivos || [])
    .map((m) => `<li><span class="material-symbols-rounded">check_circle</span>${esc(m)}</li>`)
    .concat((e.desajustes || []).map((m) => `<li class="no"><span class="material-symbols-rounded">cancel</span>${esc(m)}</li>`))
    .join("");
  return `<div class="afinidad afinidad--${nivel.clase}" title="Calculado según el procedimiento, la comuna y el horario">
      <div class="afinidad__anillo" style="--pct:${puntaje}"><strong>${puntaje}%</strong></div>
      <div class="afinidad__info">
        <strong>${nivel.frase}</strong>
        ${motivos ? `<ul class="afinidad__motivos">${motivos}</ul>` : ""}
      </div>
    </div>`;
}

function tarjetaEstudiante(e) {
  const verificado = e.estado_verificacion === "Activo";
  const necesidades = e.requerimientos_abiertos.length
    ? "Busca pacientes para: " + e.requerimientos_abiertos.map((r) => `${r.tratamiento} (${r.restantes} por realizar)`).join(", ")
    : "Aún no ha publicado requerimientos clínicos.";
  const estado = e.mi_postulacion_estado;
  const boton = estado
    ? `<button class="btn btn--soft" disabled>Solicitud ${esc(estado.toLowerCase())}</button>`
    : `<button class="btn btn--green" data-accion="solicitar" data-id="${e.id}">
         Solicitar atención <span class="material-symbols-rounded" style="color:inherit">arrow_forward</span>
       </button>`;
  return `
    <article class="card cand" data-id="${e.id}">
      <div class="cand__side">
        <div class="cand__photo">
          <span class="avatar">${esc(iniciales(e.nombre))}</span>
          <span class="cand__year">${esc(e.ano_carrera)}° Año</span>
        </div>
        <strong class="cand__name">${esc(e.nombre)}</strong>
        <span class="cand__uni">${esc(e.universidad)}</span>
        <span class="${verificado ? "chip-tag chip-tag--green" : "chip-tag chip-tag--warn"} cand__match">
          <span class="material-symbols-rounded">verified</span> ${verificado ? "Alumno verificado" : "En verificación"}
        </span>
      </div>
      <div class="cand__body">
        <div class="cand__tags">
          <span class="chip-tag"><span class="material-symbols-rounded">bookmark</span> ${e.ramos.length ? `Ramos: ${esc(e.ramos.join(", "))}` : "Sin ramos registrados"}</span>
          <span class="chip-tag chip-tag--soft"><span class="material-symbols-rounded">location_on</span> ${esc(e.comuna_atencion)}</span>
        </div>
        ${bloqueAfinidad(e)}
        <p class="cand__desc">${esc(necesidades)}</p>
        <div class="cand__avail"><span class="material-symbols-rounded">calendar_month</span><strong>${esc(e.disponibilidad || "Disponibilidad por definir")}</strong></div>
        <div class="cand__foot">
          <span><span class="material-symbols-rounded">verified_user</span> ${e.tutores.length ? `Supervisado por ${esc(e.tutores.join(", "))}` : "Tutor por definir"}</span>
          ${boton}
        </div>
      </div>
    </article>`;
}

async function cargarEstudiantes() {
  const params = new URLSearchParams();
  const activa = solicitudActiva();
  if (activa) params.set("solicitud_id", activa.id);
  if (filtroActual === "manana" || filtroActual === "tarde") params.set("turno", filtroActual);
  if (filtroActual === "coincidentes" && activa) params.set("area", activa.area);

  estudiantes = await obtenerJson(`/api/estudiantes?${params}`);
  avisoSinEstudiantes = filtroActual === "coincidentes" && !activa
    ? `<p class="empty">Crea una solicitud para ver estudiantes de tu tipo de tratamiento.</p>`
    : `<p class="empty">No hay estudiantes disponibles con ese filtro.</p>`;
  pintarEstudiantes();
  const n = estudiantes.length;
  poner("contador", `${n} Estudiante${n === 1 ? "" : "s"}`);
}

function pintarEstudiantes() {
  document.getElementById("lista-estudiantes").innerHTML = estudiantes.length
    ? listaConVerMas("estudiantes", estudiantes, LIMITE_ESTUDIANTES, tarjetaEstudiante)
    : avisoSinEstudiantes;
}

async function solicitar(estudianteId) {
  const activa = solicitudActiva();
  if (!activa) {
    mostrarAviso("Primero publica una solicitud para poder pedir atención.", true);
    cambiarModo("publicar");
    document.getElementById("buscador").scrollIntoView({ behavior: "smooth" });
    return;
  }
  const est = [...estudiantes, ...estudiantesDeConsulta()].find((e) => e.id === estudianteId);
  // Si el estudiante tiene un requerimiento abierto de tu misma área, se vincula automáticamente.
  const req = est && est.requerimientos_abiertos.find((r) => r.area === activa.area);
  const r = await apiJson("/api/postulaciones", "POST", {
    solicitud_id: activa.id,
    estudiante_id: estudianteId,
    requerimiento_id: req ? req.id : undefined,
  });
  if (!r.ok) return mostrarAviso(textoDeError(r), true);
  mostrarAviso("Solicitud enviada. El estudiante debe aceptarla.");
  marcarSolicitadoEnConsulta(estudianteId);
  await recargarTodo(activa.id);
}

document.getElementById("tabs").addEventListener("click", async (evento) => {
  const tab = evento.target.closest(".tab");
  if (!tab) return;
  document.querySelectorAll("#tabs .tab").forEach((t) => t.classList.toggle("tab--active", t === tab));
  filtroActual = tab.dataset.filtro;
  try { await cargarEstudiantes(); } catch (e) { mostrarAviso(e.message, true); }
});

document.getElementById("solicitud-activa").addEventListener("change", () => {
  cargarEstudiantes().catch((e) => mostrarAviso(e.message, true));
});

/* ---------- 5. INTERRUPTOR: CONSULTAR / PUBLICAR ---------- */
// El recuadro del buscador tiene dos modos. Cada uno conserva su propio campo de texto;
// al cambiar de modo, si el campo de destino está vacío, se le copia lo ya escrito.
let modoActual = "consultar";

function cambiarModo(modo) {
  if (modo === modoActual) return;
  const desde = document.getElementById(modo === "publicar" ? "consulta-semantica" : "consulta");
  const hacia = document.getElementById(modo === "publicar" ? "consulta" : "consulta-semantica");
  const texto = desde.value.trim();
  if (texto && !hacia.value.trim()) {
    hacia.value = hacia.maxLength > 0 ? texto.slice(0, hacia.maxLength) : texto;
  }
  modoActual = modo;
  document.getElementById("panel-consultar").hidden = modo !== "consultar";
  document.getElementById("panel-publicar").hidden = modo !== "publicar";
  document.querySelectorAll("#modo-buscador [data-modo]").forEach((boton) => {
    const activo = boton.dataset.modo === modo;
    boton.classList.toggle("btn--primary", activo);
    boton.classList.toggle("btn--outline", !activo);
    boton.setAttribute("aria-pressed", String(activo));
  });
}

// Sirve para el interruptor y para los botones "Nueva solicitud" del encabezado y del perfil.
document.addEventListener("click", (evento) => {
  const el = evento.target.closest("[data-modo]");
  if (el) cambiarModo(el.dataset.modo);
});

/* ---------- 6. HAZ TU CONSULTA (búsqueda semántica) ---------- */
// Respuesta de la última consulta: { procedimientos, area_sugerida, estudiantes, mensaje,
// aviso_urgencia, pagina, paginas, total_estudiantes }.
let consultaActual = null;
let consultaTexto = "";      // texto con el que se hizo la consulta (para pedir más páginas)
let opinionEnviada = false;  // una opinión por consulta
let consultaProcedimiento = null; // procedimiento que el paciente eligió en una tarjeta (si lo hizo)
const estudiantesDeConsulta = () => (consultaActual ? consultaActual.estudiantes : []);

// Qué tan parecido es lo escrito al procedimiento (no es un diagnóstico ni una probabilidad).
// Las barras y el color ayudan, pero lo que informa es la palabra (Alta / Media / Baja).
const NIVELES_COINCIDENCIA = {
  alta: { etiqueta: "Alta", barras: 3 },
  media: { etiqueta: "Media", barras: 2 },
  baja: { etiqueta: "Baja", barras: 1 },
};

function tarjetaProcedimiento(p) {
  const clave = NIVELES_COINCIDENCIA[p.coincidencia] ? p.coincidencia : "baja"; // si falta el dato, lo más prudente
  const nivel = NIVELES_COINCIDENCIA[clave];
  const barras = [1, 2, 3].map((n) => `<i class="${n <= nivel.barras ? "on" : ""}"></i>`).join("");
  // "Se parece a": la frase del catálogo que coincidió, para que se entienda por qué se sugiere.
  const motivo = p.coincide_con ? `<small>Se parece a: “${esc(p.coincide_con)}”</small>` : "";
  return `<div class="proc proc--${clave}">
    <span class="proc__icono"><span class="material-symbols-rounded">medical_services</span></span>
    <div class="proc__texto">
      <strong>${esc(p.nombre)}</strong>
      <span>${esc(p.area_nombre)}</span>
      ${motivo}
    </div>
    <div class="proc__nivel" aria-label="Coincidencia ${esc(nivel.etiqueta.toLowerCase())}">
      <span class="proc__barras" aria-hidden="true">${barras}</span>
      <b>${esc(nivel.etiqueta)}</b>
      <small>coincidencia</small>
    </div>
  </div>`;
}

// Aviso de posible urgencia: va primero y con rol "alert" para que lo lea un lector de pantalla.
function bloqueUrgencia(consulta) {
  if (!consulta.aviso_urgencia) return "";
  return `<div class="alerta-urgencia" role="alert">
    <span class="material-symbols-rounded">emergency</span>
    <p>${esc(consulta.aviso_urgencia)}</p>
  </div>`;
}

// "¿Te sirvió esta sugerencia?": opinión anónima, una vez por consulta.
function bloqueOpinion() {
  if (opinionEnviada) {
    return `<p class="opinion opinion--gracias"><span class="material-symbols-rounded">favorite</span> ¡Gracias por tu opinión!</p>`;
  }
  return `<div class="opinion">
    <span>¿Te sirvió esta sugerencia?</span>
    <button type="button" class="opinion__voto" data-accion="opinion" data-util="1" aria-label="Sí, me sirvió">
      <span class="material-symbols-rounded">thumb_up</span> Sí
    </button>
    <button type="button" class="opinion__voto" data-accion="opinion" data-util="0" aria-label="No me sirvió">
      <span class="material-symbols-rounded">thumb_down</span> No
    </button>
  </div>`;
}

function bloqueMas(consulta) {
  const total = consulta.total_estudiantes;
  const resumen = `<small>Mostrando ${consulta.estudiantes.length} de ${total} estudiante${total === 1 ? "" : "s"}, ordenados por afinidad.</small>`;
  if (consulta.pagina >= consulta.paginas) return `<div class="consulta__mas">${resumen}</div>`;
  return `<div class="consulta__mas">
    ${resumen}
    <button type="button" class="btn btn--outline" data-accion="mas-resultados">Ver más estudiantes</button>
  </div>`;
}

// Botón que lleva la consulta al formulario de publicar (lo atiende el oyente de "usar-consulta").
function botonPublicar(etiqueta, principal) {
  return `<div class="consulta__publicar">
    <button type="button" class="btn ${principal ? "btn--primary btn--lg" : "btn--outline"}" data-accion="usar-consulta">
      <span class="material-symbols-rounded">edit_note</span> ${etiqueta}
    </button>
  </div>`;
}

// Tarjetas de elección: aparecen solo cuando la búsqueda no está segura. Un toque y se afina el resultado.
function bloquePreguntas(consulta) {
  const preguntas = consulta.preguntas || [];
  if (!preguntas.length) return "";
  const titulo = consulta.procedimientos.length ? "¿Cuál se parece más a lo tuyo? Elige una para afinar los resultados" : "¿Se parece a alguna de estas? Elige una";
  const tarjetas = preguntas.map((p) => `
    <button type="button" class="pregunta" data-accion="elegir-procedimiento" data-id="${esc(p.id)}">
      <strong>${esc(p.nombre)}</strong>
      <small>${esc(p.descripcion)}</small>
      ${(p.cuando || []).length ? `<span class="pregunta__cuando-titulo">Suele hacerse cuando:</span>
        <ul class="pregunta__cuando">${p.cuando.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>` : ""}
    </button>`).join("");
  return `<div class="preguntas"><p class="preguntas__titulo">${titulo}</p><div class="preguntas__lista">${tarjetas}</div></div>`;
}

// Aviso discreto cuando se quitó algún dato personal del texto antes de enviarlo a la IA.
function bloqueDatosOcultos(consulta) {
  if (!consulta.datos_ocultados) return "";
  return `<p class="consulta__datos-ocultos"><span class="material-symbols-rounded">shield</span>
    Ocultamos datos personales de tu texto antes de analizarlo.</p>`;
}

// Tarjeta vacía con icono, título corto y una línea de apoyo.
function estadoVacio(icono, titulo, detalle) {
  return `<div class="consulta__vacio">
    <span class="consulta__vacio-icono"><span class="material-symbols-rounded">${icono}</span></span>
    <h3>${titulo}</h3>
    <p>${detalle}</p>
  </div>`;
}

function pintarConsulta() {
  const caja = document.getElementById("consulta-resultados");
  if (!consultaActual) {
    caja.innerHTML = "";
    return;
  }
  const { procedimientos, estudiantes: lista } = consultaActual;
  const urgencia = bloqueUrgencia(consultaActual);
  const ocultos = bloqueDatosOcultos(consultaActual);

  // Caso 1: no se reconoció ningún procedimiento.
  if (!procedimientos.length) {
    caja.innerHTML = `${urgencia}<div class="consulta">${ocultos}
      ${estadoVacio("search_off", "No encontramos algo parecido",
        esc(consultaActual.mensaje || "Prueba con otras palabras o publica tu solicitud para que los estudiantes interesados puedan postular."))}
      ${bloquePreguntas(consultaActual)}
      ${botonPublicar("Publicar mi solicitud con este texto", true)}
      ${bloqueOpinion()}
    </div>`;
    return;
  }

  // Mensaje del servidor cuando la coincidencia es débil: sugiere hablar con el estudiante.
  const mensaje = consultaActual.mensaje
    ? `<p class="consulta__mensaje"><span class="material-symbols-rounded">lightbulb</span>${esc(consultaActual.mensaje)}</p>`
    : "";
  const encabezado = `
    <div class="consulta__encabezado">
      <h3><span class="material-symbols-rounded">auto_awesome</span> Esto entendimos de tu consulta</h3>
      <details class="consulta__ayuda">
        <summary><span class="material-symbols-rounded">info</span> ¿Cómo se lee?</summary>
        <p>Relacionamos tus palabras con procedimientos. No es un diagnóstico, solo una sugerencia: si no es lo que buscabas, prueba con otras palabras.</p>
      </details>
    </div>
    ${(consultaActual.preguntas || []).length
      ? bloquePreguntas(consultaActual)   // la búsqueda no está segura: se pregunta en vez de mostrar las mismas opciones dos veces
      : `<div class="consulta__procs">${procedimientos.map(tarjetaProcedimiento).join("")}</div>`}
    ${mensaje}`;

  // Caso 2: hay procedimientos, pero ningún estudiante busca pacientes para ellos -> invitar a publicar.
  if (!lista.length) {
    const nombres = procedimientos.map((p) => p.nombre).join(", ");
    caja.innerHTML = `${urgencia}<div class="consulta">${ocultos}${encabezado}
      ${estadoVacio("person_search", "Aún no hay estudiantes para esto",
        `Nadie busca pacientes de <strong>${esc(nombres)}</strong> por ahora. Publica tu solicitud y los estudiantes interesados postularán a ella.`)}
      ${botonPublicar(`Publicar mi solicitud de ${esc(procedimientos[0].nombre)}`, true)}
      ${bloqueOpinion()}
    </div>`;
    return;
  }

  // Caso 3: hay estudiantes -> tarjetas ordenadas por coincidencia, y la opción de publicar como alternativa.
  caja.innerHTML = `${urgencia}<div class="consulta">${ocultos}${encabezado}
    <h3 class="consulta__subtitulo"><span class="material-symbols-rounded">groups</span> Estudiantes recomendados</h3>
    ${lista.map(tarjetaEstudiante).join("")}
    ${bloqueMas(consultaActual)}
    ${bloqueOpinion()}
    ${botonPublicar("Usar esta consulta para publicar mi solicitud", false)}
  </div>`;
}

// Tras pedir atención desde los resultados, el botón pasa a "Solicitud pendiente" sin volver a consultar la IA.
function marcarSolicitadoEnConsulta(estudianteId) {
  const estudiante = estudiantesDeConsulta().find((e) => e.id === estudianteId);
  if (!estudiante) return;
  estudiante.mi_postulacion_estado = "Pendiente";
  pintarConsulta();
}

document.getElementById("consulta-form").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const texto = document.getElementById("consulta-semantica").value.trim();
  if (texto.length < 4) return mostrarAviso("Escribe al menos unas palabras sobre lo que necesitas.", true);
  if (!(await confirmarDatosPersonales(texto, "buscar"))) return document.getElementById("consulta-semantica").focus();

  const boton = document.getElementById("boton-consulta");
  boton.disabled = true; // cada consulta usa la API de IA: evitamos envíos repetidos
  try {
    const activa = solicitudActiva();
    const r = await apiJson("/api/busqueda", "POST", {
      texto,
      solicitud_id: activa ? activa.id : undefined,
    });
    if (!r.ok) return mostrarAviso(textoDeError(r), true);
    consultaActual = r.data;
    consultaTexto = texto;
    consultaProcedimiento = null;
    opinionEnviada = false;
    pintarConsulta();
  } catch (error) {
    mostrarAviso("No se pudo conectar con el servidor.", true);
  } finally {
    boton.disabled = false;
  }
});

// "Ver más estudiantes": pide la página siguiente con el mismo texto y la agrega a la lista.
async function cargarMasResultados(boton) {
  if (!consultaActual || consultaActual.pagina >= consultaActual.paginas) return;
  boton.disabled = true;
  try {
    const activa = solicitudActiva();
    const r = await apiJson("/api/busqueda", "POST", {
      texto: consultaTexto,
      solicitud_id: activa ? activa.id : undefined,
      procedimiento_id: consultaProcedimiento || undefined,
      pagina: consultaActual.pagina + 1,
    });
    if (!r.ok) return mostrarAviso(textoDeError(r), true);
    const yaMostrados = new Set(consultaActual.estudiantes.map((e) => e.id));
    consultaActual = {
      ...r.data,
      estudiantes: [...consultaActual.estudiantes, ...r.data.estudiantes.filter((e) => !yaMostrados.has(e.id))],
    };
    pintarConsulta();
  } catch (error) {
    mostrarAviso("No se pudo conectar con el servidor.", true);
  } finally {
    boton.disabled = false;
  }
}

// El paciente eligió una tarjeta: se buscan estudiantes para ese procedimiento, sin volver a consultar a la IA.
async function elegirProcedimiento(boton) {
  boton.disabled = true;
  try {
    const activa = solicitudActiva();
    const r = await apiJson("/api/busqueda", "POST", {
      texto: consultaTexto,
      solicitud_id: activa ? activa.id : undefined,
      procedimiento_id: boton.dataset.id,
    });
    if (!r.ok) return mostrarAviso(textoDeError(r), true);
    consultaActual = r.data;
    consultaProcedimiento = boton.dataset.id;
    opinionEnviada = false;
    pintarConsulta();
  } catch (error) {
    mostrarAviso("No se pudo conectar con el servidor.", true);
  } finally {
    boton.disabled = false;
  }
}

// Opinión anónima: solo se envía si fue útil y qué procedimiento se sugirió; nunca el texto escrito.
async function enviarOpinion(util) {
  const primero = consultaActual && consultaActual.procedimientos[0];
  const r = await apiJson("/api/busqueda/retroalimentacion", "POST", {
    util,
    procedimiento_id: primero ? primero.id : undefined,
    coincidencia: primero ? primero.coincidencia : undefined,
  });
  if (!r.ok) return mostrarAviso(textoDeError(r), true);
  opinionEnviada = true;
  pintarConsulta();
}

// Lleva la consulta (y el área sugerida) al formulario de "publicar solicitud".
function usarConsultaParaPublicar() {
  cambiarModo("publicar"); // el formulario de publicar está oculto en el modo consulta
  document.getElementById("consulta").value = document.getElementById("consulta-semantica").value.trim();
  actualizarContador();
  if (consultaActual && consultaActual.area_sugerida) {
    document.getElementById("area").value = consultaActual.area_sugerida;
  }
  document.getElementById("buscador").scrollIntoView({ behavior: "smooth", block: "start" });
  document.getElementById("consulta").focus();
}

// Acciones propias de los resultados de la consulta (las demás, como "solicitar", las atiende el oyente general).
document.getElementById("consulta-resultados").addEventListener("click", (evento) => {
  const mas = evento.target.closest('[data-accion="mas-resultados"]');
  if (mas) return cargarMasResultados(mas);
  const opinion = evento.target.closest('[data-accion="opinion"]');
  if (opinion) return enviarOpinion(opinion.dataset.util === "1").catch(() => mostrarAviso("No se pudo enviar tu opinión.", true));
  const eleccion = evento.target.closest('[data-accion="elegir-procedimiento"]');
  if (eleccion) return elegirProcedimiento(eleccion);
  if (evento.target.closest('[data-accion="usar-consulta"]')) usarConsultaParaPublicar();
});

// Ventana "Tus datos y esta búsqueda" (botón "!").
const dialogoDatos = document.getElementById("dialogo-datos");
document.getElementById("abrir-aviso-datos").addEventListener("click", () => dialogoDatos.showModal());
document.getElementById("cerrar-aviso-datos").addEventListener("click", () => dialogoDatos.close());
dialogoDatos.addEventListener("click", (evento) => { if (evento.target === dialogoDatos) dialogoDatos.close(); }); // clic en el fondo

/* ---------- 7. MIS SOLICITUDES Y CANDIDATOS ---------- */
function botonesPostulacion(p) {
  if (p.puede_responder) {
    return `<button class="btn btn--primary btn--sm" data-accion="responder" data-respuesta="aceptar" data-id="${p.id}">Aceptar</button>
            <button class="btn btn--danger-soft btn--sm" data-accion="responder" data-respuesta="rechazar" data-id="${p.id}">Rechazar</button>`;
  }
  // Aceptada: se puede chatear (también después, para leer el historial) y cancelar si sigue en curso.
  const chat = p.estado === "Aceptada" ? `<button class="btn btn--outline btn--sm" data-accion="chatear" data-id="${p.id}"><span class="material-symbols-rounded">chat</span> Chatear</button>` : "";
  if (p.estado === "Pendiente" || (p.estado === "Aceptada" && p.solicitud.estado !== "Completada")) {
    return chat + `<button class="btn btn--outline btn--sm" data-accion="cancelar-postulacion" data-id="${p.id}">Cancelar</button>`;
  }
  if (chat) return chat;
  return "";
}

function filaCandidato(p) {
  const origen = p.iniciada_por === "estudiante" ? "Postuló a tu solicitud" : "Se lo solicitaste tú";
  return `
    <div class="fila fila--sub">
      <div class="fila__top">
        <div>
          <span class="fila__titulo">${esc(p.estudiante.nombre)}</span>
          <span class="${claseEstado(p.estado)}">${esc(p.estado)}</span>
          <div class="fila__meta">
            <span>${esc(origen)}</span>
            ${p.requerimiento ? `<span>•</span><span>Tratamiento: ${esc(p.requerimiento.tratamiento)} (tutor ${esc(p.requerimiento.tutor)})</span>` : ""}
          </div>
          ${p.mensaje ? `<p class="fila__texto">"${esc(p.mensaje)}"</p>` : ""}
        </div>
        <div class="fila__acciones">${botonesPostulacion(p)}</div>
      </div>
    </div>`;
}

function filaSolicitud(s) {
  const candidatos = postulaciones.filter((p) => p.solicitud.id === s.id && p.estado !== "Cancelada");
  const desplegada = solicitudesDesplegadas.has(s.id);
  const activa = !["Completada", "Cancelada"].includes(s.estado);
  return `
    <div class="fila" data-id="${s.id}">
      <div class="fila__top">
        <div>
          <span class="fila__titulo">${esc(s.titulo)}</span>
          <span class="${claseEstado(s.estado)}">${esc(s.estado)}${s.postulaciones_pendientes ? ` · ${s.postulaciones_pendientes} pendiente(s)` : ""}</span>
          <div class="fila__meta">
            <span>Código <strong>${esc(s.codigo)}</strong></span><span>•</span>
            <span>${esc(hace(s.fecha_creacion))}</span><span>•</span>
            <span>${esc(nombreArea(s.area))}${s.urgente ? " · Urgente" : ""}</span>
            ${s.comuna ? `<span>•</span><span>${esc(s.comuna)}</span>` : ""}
          </div>
        </div>
        <div class="fila__acciones">
          <button class="btn btn--outline btn--sm" data-accion="candidatos" data-id="${s.id}">
            Candidatos (${candidatos.length}) <span class="material-symbols-rounded">${desplegada ? "expand_less" : "expand_more"}</span>
          </button>
          ${["Abierta", "En Revisión"].includes(s.estado) ? `<button class="btn btn--outline btn--sm" data-accion="editar-solicitud" data-id="${s.id}"><span class="material-symbols-rounded">edit</span> Editar</button>` : ""}
          ${activa ? `<button class="btn btn--danger-soft btn--sm" data-accion="cancelar-solicitud" data-id="${s.id}">Cancelar</button>` : ""}
          ${s.estado === "Cancelada" ? botonEliminar("eliminar-solicitud", s.id, "Eliminar solicitud") : ""}
        </div>
      </div>
      ${desplegada ? `<div class="fila__sub">${candidatos.length ? candidatos.map(filaCandidato).join("") : `<p class="vacio">Aún no hay candidatos. Los estudiantes pueden postular o puedes solicitarles atención arriba.</p>`}</div>` : ""}
    </div>`;
}

async function cargarSolicitudes() {
  [solicitudes, postulaciones] = await Promise.all([obtenerJson("/api/solicitudes"), obtenerJson("/api/postulaciones")]);
  // Las solicitudes con postulaciones por responder se muestran desplegadas.
  postulaciones.filter((p) => p.puede_responder).forEach((p) => solicitudesDesplegadas.add(p.solicitud.id));
  poner("total-solicitudes", solicitudes.length);
  pintarSolicitudes();
}

function pintarSolicitudes() {
  document.getElementById("lista-solicitudes").innerHTML = solicitudes.length
    ? listaConVerMas("solicitudes", solicitudes, LIMITE_SOLICITUDES, filaSolicitud)
    : `<p class="vacio">Aún no has publicado solicitudes. Cuéntanos qué necesitas en el recuadro de arriba.</p>`;
}

/* ---------- 8. ACCIONES ---------- */
async function recargarTodo(seleccionarSolicitudId) {
  await Promise.all([cargarSolicitudes(), cargarResumen()]);
  llenarSelectorSolicitud(seleccionarSolicitudId);
  await cargarEstudiantes();
}

/** Trae las solicitudes y postulaciones más recientes sin volver a hacer la búsqueda de estudiantes. */
async function actualizarSolicitudes() {
  await Promise.all([cargarSolicitudes(), cargarResumen()]);
  llenarSelectorSolicitud();
}

document.querySelectorAll("[data-actualizar]").forEach((b) => enlazarActualizar(b, actualizarSolicitudes));

/** Editar una solicitud abierta: permite corregir la descripción y la clasificación (tipo de tratamiento). */
function editarSolicitud(id) {
  const s = solicitudes.find((x) => x.id === id);
  if (!s) return;
  abrirFormulario({
    titulo: `Editar solicitud ${s.codigo}`,
    descripcion: "Puedes corregir la descripción y el tipo de tratamiento mientras la solicitud siga abierta.",
    textoBoton: "Guardar cambios",
    campos: [
      { nombre: "titulo", etiqueta: "Título", tipo: "text", requerido: true, valor: s.titulo, maxlength: 200 },
      { nombre: "descripcion", etiqueta: "Descripción (máx. 500 caracteres)", tipo: "textarea", requerido: true, valor: s.descripcion, maxlength: 500 },
      { nombre: "area", etiqueta: "Tipo de tratamiento (clasificación)", tipo: "select", requerido: true, valor: s.area,
        opciones: AREAS.map((a) => ({ valor: a.clave, texto: a.nombre })) },
      { nombre: "urgente", etiqueta: "Tengo dolor / es urgente", tipo: "checkbox", valor: s.urgente },
      { nombre: "comuna", etiqueta: "Comuna (opcional)", tipo: "text", valor: s.comuna || "", maxlength: 100 },
    ],
    onEnviar: async (v) => {
      const r = await apiJson(`/api/solicitudes/${id}`, "PATCH", {
        titulo: v.titulo, descripcion: v.descripcion, area: v.area, urgente: Boolean(v.urgente), comuna: v.comuna || null,
      });
      if (!r.ok) return { ok: false, error: textoDeError(r) };
      mostrarAviso("Solicitud actualizada.");
      await recargarTodo();
      return { ok: true };
    },
  });
}

async function accion(ruta, metodo, cuerpo, mensaje) {
  const r = await apiJson(ruta, metodo, cuerpo);
  if (!r.ok) return mostrarAviso(textoDeError(r), true);
  mostrarAviso(mensaje);
  await recargarTodo();
}

document.addEventListener("click", (evento) => {
  const el = evento.target.closest("[data-accion]");
  if (!el) return;
  const id = Number(el.dataset.id);
  switch (el.dataset.accion) {
    case "solicitar": return solicitar(id);
    case "candidatos":
      if (solicitudesDesplegadas.has(id)) solicitudesDesplegadas.delete(id); else solicitudesDesplegadas.add(id);
      pintarSolicitudes();
      return;
    case "responder":
      return accion(`/api/postulaciones/${id}/responder`, "POST", { accion: el.dataset.respuesta },
        el.dataset.respuesta === "aceptar" ? "Candidato aceptado. Ya pueden coordinar por el chat." : "Candidato rechazado.");
    case "cancelar-postulacion":
      if (confirm("¿Cancelar esta postulación?")) accion(`/api/postulaciones/${id}/cancelar`, "POST", undefined, "Postulación cancelada.");
      return;
    case "editar-solicitud": return editarSolicitud(id);
    case "cancelar-solicitud":
      if (confirm("¿Cancelar esta solicitud? También se cancelarán sus postulaciones.")) accion(`/api/solicitudes/${id}/cancelar`, "POST", undefined, "Solicitud cancelada.");
      return;
    case "ver-mas": {
      const clave = el.dataset.lista;
      expandido[clave] = !expandido[clave];
      return { estudiantes: pintarEstudiantes, solicitudes: pintarSolicitudes }[clave]();
    }
    case "eliminar-solicitud":
      if (confirm("¿Eliminar esta solicitud cancelada? Dejará de aparecer en tu lista.")) accion(`/api/solicitudes/${id}/definitivo`, "DELETE", undefined, "Solicitud eliminada.");
      return;
  }
});

document.addEventListener("perfil-actualizado", () => cargarPerfil().catch(() => {}));

/* ---------- INICIO ---------- */
async function iniciar() {
  AREAS = (await obtenerJson("/api/catalogos")).areas;
  llenarAreas();
  const resultados = await Promise.allSettled([cargarPerfil(), recargarTodo()]);
  if (resultados.some((r) => r.status === "rejected")) {
    mostrarAviso("Algunos datos no se pudieron cargar. Recarga la página.", true);
  }
}

iniciar().catch(() => mostrarAviso("No se pudo conectar con el servidor.", true));
