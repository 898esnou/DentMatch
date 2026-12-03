/**
 * datos-personales.js
 * ---------------------------------------------------------------------
 * Aviso de datos personales en el navegador: lo usan la búsqueda, la publicación de solicitudes y el chat
 * (los dos portales). Requiere utils.js (esc), session.js (obtenerRol) y nombres-comunes.js.
 * ---------------------------------------------------------------------
 */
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
    // "me atiende perez", "dr soto", "apellido muñoz": el apellido cuenta aunque vaya en minúscula
    if (N.antesDeApellido.has(t.n) && sig && N.apellidos.has(sig.n) && /^[.:,]?[ ]{1,2}$/.test(entre(t, sig))) return true;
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

// En el chat saludar por el nombre es normal ("Hola Benjamín"), así que un nombre o un apellido sueltos pasan. Se
// avisa solo ante un nombre completo: nombre + apellido, dos apellidos, o una presentación ("me llamo ana quilaqueo").
// El filtro del servidor sigue ocultando también los nombres sueltos antes de enviar el mensaje a la IA.
function hayNombreCompleto(texto) {
  if (typeof NOMBRES_PRIVACIDAD === "undefined") return false;
  const N = NOMBRES_PRIVACIDAD;
  const noEsNombre = (p) => N.noNombre.has(p) || ["pero", "porque", "vivo", "como", "estoy", "y"].includes(p);
  const presentacion = /\b(?:me llamo|mi nombre(?: completo)? es|mi nombre:)\s+[a-záéíóúüñ]+\s+([a-záéíóúüñ]+)/i.exec(texto);
  if (presentacion && !noEsNombre(sinTildes(presentacion[1]))) return true;
  if (/\bmi(?:s)? apellidos? (?:es|son)\s+\S/i.test(texto)) return true;
  const tokens = [...texto.matchAll(/[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+/g)].map((m) => ({
    n: sinTildes(m[0]), mayus: m[0][0] !== m[0][0].toLowerCase(), ini: m.index, fin: m.index + m[0].length,
  }));
  return tokens.some((t, i) => {
    const sig = tokens[i + 1];
    if (!sig || !/^[ ]{1,2}$/.test(texto.slice(t.fin, sig.ini))) return false;
    const esNombre = N.seguros.has(t.n) || (N.ambiguos.has(t.n) && t.mayus);
    const esApellido = N.apellidos.has(sig.n);
    if (esNombre && esApellido) return N.seguros.has(t.n) || sig.mayus;
    // un apellido que no está en la lista: "Matías Quilaqueo" (dos nombres de pila, como "Juan Pablo", pasan)
    if (esNombre && t.mayus && sig.mayus && sig.n.length > 2 && !noEsNombre(sig.n) && !N.seguros.has(sig.n) && !N.ambiguos.has(sig.n)) return true;
    return t.mayus && sig.mayus && N.apellidos.has(t.n) && esApellido;
  });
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
    /\b(?:me llamo|mi nombre(?: completo)? es|mi nombre:|mi apellido es)/i.test(t)
    || /\b[Ss]oy [A-ZÁÉÍÓÚÑ][a-záéíóúñ]+ [A-ZÁÉÍÓÚÑ]/.test(t)      // con mayúsculas: "soy la paciente" no es un nombre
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
 * `modo` es "buscar", "publicar" o "chat". Devuelve una promesa: true = enviar, false = volver a corregir.
 */
const ESPERA_CONFIRMACION_S = 3;
function textosDeConfirmacion(modo) {
  if (modo === "publicar") {
    return {
      paraQue: "publicar tu solicitud", consecuencia: "Si la publicas así, los estudiantes verán ese dato.",
      pregunta: "publicarla", boton: "Sí, publicar",
    };
  }
  if (modo === "chat") {
    const donde = obtenerRol() === "estudiante"
      ? "Si necesitas datos del paciente, pídelos en la nota de la atención acordada: la respuesta es privada."
      : "Si el estudiante necesita datos tuyos, te los pedirá al confirmar la atención.";
    return {
      paraQue: "coordinar por el chat",
      consecuencia: "La otra persona verá el mensaje tal como lo escribiste. El chat se revisa automáticamente, a veces con IA "
        + "(Google Gemini); intentamos ocultar esos datos antes, pero el filtro no es perfecto. " + donde,
      pregunta: "enviarlo", boton: "Sí, enviar",
    };
  }
  return {
    paraQue: "buscar", consecuencia: "DentMatch intenta ocultarlo antes de enviar tu texto a Google (Gemini), pero el filtro no es perfecto.",
    pregunta: "enviarlo", boton: "Sí, enviar",
  };
}

// En el chat se avisa igual que en la búsqueda (RUT, correo, teléfono, dirección, cuentas...), salvo en dos cosas
// que son parte normal de coordinar: los nombres sueltos y las fechas (se avisa si parece una fecha de nacimiento).
function datosQueConfirmar(texto, modo) {
  const encontrados = detectarDatosPersonales(texto);
  if (modo !== "chat") return encontrados;
  const nacimiento = /\bnac(?:i|í|imiento|ido|ida)/i.test(texto);
  const completo = hayNombreCompleto(texto);
  return encontrados
    .filter((dato) => (dato !== "un nombre o apellido" || completo) && (!dato.startsWith("una fecha") || nacimiento))
    .map((dato) => (dato === "un nombre o apellido" ? "un nombre completo" : dato))
    // "me llamo ana quilaqueo" (apellido fuera de la lista y en minúsculas) no lo ve el detector general
    .concat(completo && !encontrados.includes("un nombre o apellido") ? ["un nombre completo"] : []);
}

function confirmarDatosPersonales(texto, modo) {
  const encontrados = datosQueConfirmar(texto, modo);
  if (!encontrados.length) return Promise.resolve(true);
  const t = textosDeConfirmacion(modo);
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
        <p>Parece que escribiste <strong>${esc(encontrados.join(", "))}</strong>. No hace falta para ${t.paraQue}.</p>
        <p>${t.consecuencia}</p>
        <p class="dialogo-datos__nota">Te recomendamos borrarlo. ¿Quieres ${t.pregunta} igual?</p>
      </div>
      <div class="dialogo-datos__pie">
        <button type="button" class="btn btn--outline" data-confirmar="no">Voy a corregirlo</button>
        <button type="button" class="btn btn--primary" data-confirmar="si" disabled aria-live="polite"></button>
      </div>`;
    const botonSi = dialogo.querySelector('[data-confirmar="si"]');
    const etiqueta = t.boton;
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

function vincularAvisoDeDatos(idTexto, idAviso, modo) {
  const texto = document.getElementById(idTexto);
  const aviso = document.getElementById(idAviso);
  if (!texto || !aviso) return;
  texto.addEventListener("input", () => {
    const encontrados = datosQueConfirmar(texto.value, modo);
    aviso.hidden = !encontrados.length;
    if (!encontrados.length) return;
    aviso.innerHTML = `<span class="material-symbols-rounded" aria-hidden="true">privacy_tip</span>
      <span>Parece que escribiste ${esc(encontrados.join(", "))}. No hace falta para ${modo === "chat" ? "tu mensaje" : "tu consulta"}: bórralo para cuidar la privacidad.</span>`;
  });
}
