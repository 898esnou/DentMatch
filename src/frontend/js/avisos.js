/**
 * avisos.js
 * ---------------------------------------------------------------------
 * Avisos para el usuario (ej. "tu postulación fue cancelada porque la otra persona ya no está
 * disponible"). Hacen dos cosas:
 *  - Aviso flotante: cuando llega uno nuevo se muestra unos segundos arriba a la derecha y se va
 *    desvaneciendo solo (no hace falta cerrarlo). El servidor lo entrega una sola vez.
 *  - Campanita: guarda TODOS los avisos en un panel. Siguen ahí hasta que la persona los borra con su ×.
 * Se consultan al entrar y cada 30 segundos. Requiere session.js, api.js (apiJson) y utils.js (esc).
 * ---------------------------------------------------------------------
 */
(function () {
  const REFRESCO_MS = 30000;
  const DURACION_MS = 5000;        // cuánto se ve un aviso nuevo antes de empezar a desvanecerse
  const DESVANECER_MS = 1200;      // lo que dura el desvanecimiento (el mismo tiempo que en el CSS)
  const CLAVE_VISTO = "dm_avisos_visto";

  const campana = document.getElementById("btn-campana");
  const badge = document.getElementById("badge-notificaciones");
  let historial = [];

  /* ---------- aviso flotante ---------- */
  let caja = document.getElementById("avisos-persistentes");
  if (!caja) {
    caja = document.createElement("div");
    caja.id = "avisos-persistentes";
    caja.className = "avisos-persistentes";
    caja.setAttribute("aria-live", "polite");
    document.body.appendChild(caja);
  }

  caja.addEventListener("click", (e) => {
    if (e.target.closest("[data-cerrar-aviso]")) e.target.closest(".avisos-persistentes__item").remove();
  });

  function mostrarFlotante(texto) {
    const item = document.createElement("div");
    item.className = "avisos-persistentes__item";
    item.innerHTML = `<span>${esc(texto)}</span>
      <button type="button" data-cerrar-aviso aria-label="Cerrar aviso">×</button>`;
    caja.appendChild(item);
    setTimeout(() => {
      item.classList.add("avisos-persistentes__item--saliendo");
      setTimeout(() => item.remove(), DESVANECER_MS);
    }, DURACION_MS);
  }

  /* ---------- panel de la campanita ---------- */
  let panel = null;
  if (campana) {
    panel = document.createElement("div");
    panel.className = "campana-panel";
    panel.id = "campana-panel";
    panel.hidden = true;
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-label", "Notificaciones");
    panel.innerHTML = `
      <div class="campana-panel__cabecera">
        <strong>Notificaciones</strong>
        <button type="button" class="campana-panel__limpiar" data-limpiar-avisos>Borrar todas</button>
      </div>
      <ul class="campana-panel__lista"></ul>
      <p class="campana-panel__vacio">No tienes notificaciones.</p>`;
    document.body.appendChild(panel);
    campana.setAttribute("aria-haspopup", "dialog");
    campana.setAttribute("aria-expanded", "false");
  }

  // Los avisos que llegaron después de la última vez que se abrió el panel cuentan como "nuevos" en el globito.
  function ultimoVisto() {
    try { return Number(localStorage.getItem(CLAVE_VISTO)) || 0; } catch (e) { return 0; }
  }
  function marcarVistos() {
    const mayor = historial.reduce((m, a) => Math.max(m, a.id), 0);
    try { localStorage.setItem(CLAVE_VISTO, String(mayor)); } catch (e) { /* sin almacenamiento: no pasa nada */ }
  }

  function fechaAviso(iso) {
    const f = new Date(iso);
    const hora = f.toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" });
    if (f.toDateString() === new Date().toDateString()) return `Hoy · ${hora}`;
    return `${f.toLocaleDateString("es-CL", { day: "2-digit", month: "short" })} · ${hora}`;
  }

  function pintar() {
    if (!panel) return;
    const visto = ultimoVisto();
    const nuevos = panel.hidden ? historial.filter((a) => a.id > visto).length : 0;
    if (badge) {
      badge.textContent = nuevos > 9 ? "9+" : nuevos;
      badge.hidden = !nuevos;
    }
    panel.querySelector(".campana-panel__lista").innerHTML = historial.map((a) => `
      <li class="campana-panel__item">
        <div><p>${esc(a.texto)}</p><small>${esc(fechaAviso(a.fecha))}</small></div>
        <button type="button" data-borrar-aviso="${a.id}" aria-label="Borrar notificación">×</button>
      </li>`).join("");
    panel.querySelector(".campana-panel__vacio").hidden = historial.length > 0;
    panel.querySelector("[data-limpiar-avisos]").hidden = !historial.length;
  }

  function abrir(abierto) {
    panel.hidden = !abierto;
    campana.setAttribute("aria-expanded", String(abierto));
    if (abierto) marcarVistos();
    pintar();
  }

  if (panel) {
    campana.addEventListener("click", (e) => {
      e.stopPropagation();
      abrir(panel.hidden);
    });
    document.addEventListener("click", (e) => {
      if (!panel.hidden && !panel.contains(e.target)) abrir(false);
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !panel.hidden) abrir(false);
    });
    panel.addEventListener("click", async (e) => {
      const borrar = e.target.closest("[data-borrar-aviso]");
      if (borrar) {
        const id = Number(borrar.dataset.borrarAviso);
        historial = historial.filter((a) => a.id !== id);       // se quita al tiro; el servidor lo confirma después
        pintar();
        await apiJson(`/api/avisos/${id}`, "DELETE");
      } else if (e.target.closest("[data-limpiar-avisos]")) {
        historial = [];
        pintar();
        await apiJson("/api/avisos", "DELETE");
      }
    });
  }

  /* ---------- consulta al servidor ---------- */
  async function consultar() {
    if (document.hidden) return;
    const nuevos = await apiJson("/api/avisos");
    if (nuevos.ok && Array.isArray(nuevos.data)) nuevos.data.forEach((a) => mostrarFlotante(a.texto));
    if (!panel) return;
    const todos = await apiJson("/api/avisos/todos");
    if (todos.ok && Array.isArray(todos.data)) {
      historial = todos.data;
      if (!panel.hidden) marcarVistos();
      pintar();
    }
  }

  consultar().catch(() => {});
  setInterval(() => consultar().catch(() => {}), REFRESCO_MS);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) consultar().catch(() => {}); });
})();
