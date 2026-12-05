/* =========================================================================
   UTILIDADES COMPARTIDAS - funciones pequeñas que usan los portales y el panel
   - esc(texto): escapa texto antes de meterlo en innerHTML
   - mostrarAviso(texto, esError): mensaje flotante breve
   - poner(id, texto), iniciales(nombre)
   - enlazarActualizar(boton, recargar): botón "Actualizar" con el ícono girando mientras carga
   - conVerMas(...): lista con botón "Mostrar más / menos"
   - claseEstado(estado): color del chip según el estado
   No depende de ningún otro archivo.
   ========================================================================= */

// Evita que un texto rompa el HTML (o inyecte código): todo dato que venga de la API o del usuario pasa
// por aquí antes de ir a innerHTML. Las comillas también se escapan porque se usa dentro de atributos.
const ENTIDADES_HTML = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

function esc(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, (c) => ENTIDADES_HTML[c]);
}

/** Mensaje flotante que desaparece solo. */
function mostrarAviso(texto, esError = false) {
  const aviso = document.createElement("div");
  aviso.className = "aviso" + (esError ? " aviso--error" : "");
  aviso.setAttribute("role", "status");
  aviso.textContent = texto;
  document.body.appendChild(aviso);
  setTimeout(() => aviso.remove(), 3500);
}

/**
 * Botón "Actualizar": al hacer clic corre `recargar`, hace girar el ícono mientras carga y avisa si falla.
 * Sirve para traer lo más reciente (casos nuevos, respuestas...) sin recargar toda la página.
 */
function enlazarActualizar(boton, recargar) {
  boton.addEventListener("click", async () => {
    if (boton.disabled) return;
    boton.disabled = true;
    boton.classList.add("btn-actualizar--cargando");
    try {
      await recargar();
    } catch (e) {
      mostrarAviso("No se pudo actualizar. Intenta de nuevo.", true);
    } finally {
      boton.disabled = false;
      boton.classList.remove("btn-actualizar--cargando");
    }
  });
}

/** Escribe texto plano dentro del elemento con ese id. */
function poner(id, texto) {
  document.getElementById(id).textContent = texto;
}

/** "Matías Rojas V." -> "MR" (para los avatares). */
function iniciales(nombre) {
  return (nombre || "").trim().split(/\s+/).slice(0, 2).map((p) => p[0] || "").join("").toUpperCase();
}

/**
 * HTML de los primeros `limite` elementos y, si sobran, un botón "Mostrar más / menos".
 * El botón lleva data-accion="ver-mas" y data-lista=clave: cada portal decide cómo repintar.
 * @param {string} clave       nombre de la lista (ej. "casos")
 * @param {Array} items        todos los elementos
 * @param {number} limite      cuántos se ven sin expandir
 * @param {Function} fila      elemento -> HTML
 * @param {boolean} expandida  si la lista está desplegada completa
 */
function conVerMas(clave, items, limite, fila, expandida) {
  const visibles = expandida ? items : items.slice(0, limite);
  const boton = items.length <= limite ? "" :
    `<button type="button" class="ver-mas" data-accion="ver-mas" data-lista="${clave}">
      ${expandida ? "Mostrar menos" : `Mostrar más (${items.length - limite})`}</button>`;
  return visibles.map(fila).join("") + boton;
}

// Estados que se pintan en verde o en rojo; cualquier otro (pendiente, en revisión...) va en ámbar.
const ESTADOS_POSITIVOS = ["Aceptada", "Asignada", "Completado", "Completada", "Realizada", "Activo"];
const ESTADOS_NEGATIVOS = ["Rechazada", "Rechazado", "Cancelada", "Cancelado"];

/** Clase CSS del chip de un estado (verde, rojo o ámbar). */
function claseEstado(estado) {
  if (ESTADOS_POSITIVOS.includes(estado)) return "chip-tag chip-tag--green";
  if (ESTADOS_NEGATIVOS.includes(estado)) return "chip-tag chip-tag--danger";
  return "chip-tag chip-tag--warn";
}

/* Lo que la persona cerró con la X (casos con postulación cancelada y chats cerrados). No se borra nada en el
   servidor: solo deja de mostrarse en este navegador. */
function leerOcultos(lista) {
  try {
    return JSON.parse(localStorage.getItem(`dentmatch_ocultos_${lista}`)) || [];
  } catch (error) {
    return [];
  }
}

function guardarOcultos(lista, claves) {
  localStorage.setItem(`dentmatch_ocultos_${lista}`, JSON.stringify(claves.slice(-300)));
}

function ocultarElemento(lista, clave) {
  guardarOcultos(lista, [...leerOcultos(lista).filter((c) => c !== clave), clave]);
}

function volverAMostrar(lista, coincide) {
  guardarOcultos(lista, leerOcultos(lista).filter((c) => !coincide(c)));
}
