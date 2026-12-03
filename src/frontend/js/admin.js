/**
 * admin.js
 * ---------------------------------------------------------------------
 * Panel de administración (Admin.html): Reportes, Verificaciones, Cuentas y Resumen.
 *
 * - Cada sección se pinta dentro de <main id="admin-contenido"> según el # de la URL.
 * - Los contadores del menú (reportes y verificaciones pendientes) se actualizan solos cada
 *   30 segundos; la bandeja de reportes también, sin perder el reporte que se está leyendo.
 * - Toda decisión pasa por un cuadro de confirmación con una nota interna opcional.
 *
 * Requiere session.js, api.js, utils.js y formulario-modal.js (abrirFormulario).
 * ---------------------------------------------------------------------
 */
(function () {
  const REFRESCO_MS = 30000;
  const contenido = document.getElementById("admin-contenido");

  /* ---------- estado ---------- */
  let seccion = "reportes";
  let filtroReportes = "Pendiente";
  let reportes = [];
  let reporteActivo = null;      // id del reporte abierto
  let detalle = null;            // su detalle completo
  let recienResuelto = null;     // reporte que acabo de resolver: sigue a la vista con su resolución
  let filtroVerif = "En Verificación";
  let busquedaCuentas = "";
  let filtroCuentas = "";

  const CATEGORIAS = { insulto: "Insulto", acoso: "Acoso o insinuación", fuera_de_tema: "Fuera de tema" };
  const FUENTES = { reglas: "Detectado por reglas", ia: "Detectado por IA" };

  /* ---------- utilidades (esc, iniciales y mostrarAviso vienen de utils.js) ---------- */
  function fechaRel(iso) {
    const f = new Date(iso);
    const min = Math.round((Date.now() - f.getTime()) / 60000);
    if (min < 1) return "ahora";
    if (min < 60) return `hace ${min} min`;
    if (min < 60 * 24) return `hace ${Math.round(min / 60)} h`;
    if (min < 60 * 48) return "ayer";
    return f.toLocaleDateString("es-CL", { day: "2-digit", month: "short" });
  }
  const fechaLarga = (iso) => new Date(iso).toLocaleString("es-CL", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });

  const tag = (texto, color, icono) =>
    `<span class="tag tag--${color}">${icono ? `<span class="material-symbols-rounded">${icono}</span>` : ""}${esc(texto)}</span>`;

  function tagCuenta(estado) {
    if (estado === "baneado") return tag("Baneada", "rojo", "block");
    if (estado === "suspendido") return tag("En time-out", "ambar", "schedule");
    return tag("Activa", "verde", "check_circle");
  }
  const tagRol = (rol) => tag(rol === "estudiante" ? "Estudiante" : "Paciente", "azul");

  const vacio = (icono, texto) => `<p class="vacio-admin"><span class="material-symbols-rounded">${icono}</span>${esc(texto)}</p>`;

  function cabecera(titulo, subtitulo, extra = "") {
    return `<div class="admin__cabecera"><div><h1>${esc(titulo)}</h1><p>${esc(subtitulo)}</p></div>${extra}</div>`;
  }

  async function llamar(ruta, metodo, cuerpo) {
    try {
      return await apiJson(ruta, metodo, cuerpo);
    } catch (e) {
      return { ok: false, status: 0, data: null };
    }
  }

  /* ---------- navegación ---------- */
  function irA(nombre) {
    seccion = nombre;
    document.querySelectorAll(".admin__link").forEach((b) =>
      b.classList.toggle("admin__link--activo", b.dataset.seccion === nombre));
    if (location.hash !== `#${nombre}`) history.replaceState(null, "", `#${nombre}`);
    pintarSeccion();
  }

  function pintarSeccion() {
    if (seccion === "reportes") return verReportes();
    if (seccion === "inasistencias") return verInasistencias();
    if (seccion === "publicaciones") return verPublicaciones();
    if (seccion === "verificaciones") return verVerificaciones();
    if (seccion === "cuentas") return verCuentas();
    return verResumen();
  }

  document.querySelector(".admin__menu").addEventListener("click", (e) => {
    const b = e.target.closest("[data-seccion]");
    if (b) irA(b.dataset.seccion);
  });

  /* ---------- contadores del menú ---------- */
  function contador(id, n) {
    const el = document.getElementById(id);
    el.textContent = n > 99 ? "99+" : n;
    el.hidden = n === 0;
  }

  async function actualizarContadores() {
    const r = await llamar("/api/admin/resumen");
    if (!r.ok) return null;
    contador("cnt-reportes", r.data.reportes_pendientes);
    contador("cnt-verificaciones", r.data.verificaciones_pendientes);
    contador("cnt-inasistencias", r.data.inasistencias_pendientes || 0);
    contador("cnt-publicaciones", r.data.publicaciones_pendientes || 0);
    return r.data;
  }

  /* =====================================================================
     INASISTENCIAS (pacientes o estudiantes que cancelaron tarde o no llegaron a una atención acordada)
  ===================================================================== */
  let filtroInasistencias = "Pendiente";

  const TIPOS_INASISTENCIA = { cancelacion_tardia: "Canceló con menos de 1 hora", no_asistio: "No asistió" };

  function tarjetaInasistencia(i) {
    const resuelta = i.estado === "Resuelto";
    const decision = resuelta
      ? tag(i.decision === "strike" ? "Strike aplicado" : "Descartada", i.decision === "strike" ? "rojo" : "gris", i.decision === "strike" ? "gavel" : "check")
      : "";
    const conteo = `${i.inasistencias_responsable} inasistencia${i.inasistencias_responsable === 1 ? "" : "s"} · ${i.strikes_responsable} strike${i.strikes_responsable === 1 ? "" : "s"}`;
    const rol = i.responsable_rol === "estudiante" ? "Estudiante" : "Paciente";
    const otro = i.responsable_rol === "estudiante" ? "Paciente" : "Estudiante";
    return `
      <article class="fila fila--inasistencia">
        <div class="fila__persona"><span class="avatar">${esc(iniciales(i.responsable_nombre))}</span>
          <div><strong>${esc(i.responsable_nombre)}</strong>
            <small>${rol} · ${otro}: ${esc(i.contraparte_nombre)}${i.solicitud_codigo ? ` · ${esc(i.solicitud_codigo)}` : ""}</small></div></div>
        <div class="fila__datos">
          ${tag(TIPOS_INASISTENCIA[i.tipo] || i.tipo, "ambar", "event_busy")}
          <span>Atención: ${esc(fechaLarga(i.cita_fecha_hora))}${i.cita_lugar ? ` · ${esc(i.cita_lugar)}` : ""}</span>
          ${tag(conteo, i.strikes_responsable ? "rojo" : "gris")}
          ${decision}
        </div>
        <div class="versiones">
          <div class="version"><small>Estudiante</small><p>${i.nota_estudiante ? esc(i.nota_estudiante) : "No escribió nada."}</p></div>
          <div class="version"><small>Paciente</small><p>${i.explicacion_paciente ? esc(i.explicacion_paciente) : "No escribió nada."}</p></div>
          ${i.nota_admin ? `<div class="version"><small>Nota interna</small><p>${esc(i.nota_admin)}</p></div>` : ""}
        </div>
        ${resuelta ? "" : `
        <div class="fila__acciones">
          <button type="button" class="btn btn--primary btn--sm" data-inasistencia="strike" data-id="${i.id}" data-nombre="${esc(i.responsable_nombre)}"><span class="material-symbols-rounded">gavel</span> Dar strike</button>
          <button type="button" class="btn btn--ghost btn--sm" data-inasistencia="descartar" data-id="${i.id}" data-nombre="${esc(i.responsable_nombre)}"><span class="material-symbols-rounded">close</span> Descartar</button>
        </div>`}
      </article>`;
  }

  async function verInasistencias() {
    const filtros = ["Pendiente", "Resuelto"].map((e) =>
      `<button type="button" class="filtro ${filtroInasistencias === e ? "filtro--activo" : ""}" data-filtro-inasistencias="${e}">${e === "Pendiente" ? "Pendientes" : "Resueltas"}</button>`).join("");
    const titulo = "Inasistencias";
    const sub = "Pacientes o estudiantes que cancelaron con menos de 1 hora o no llegaron. Lee las dos versiones y decide si cuenta como strike.";
    contenido.innerHTML = cabecera(titulo, sub, `<div class="admin__filtros">${filtros}</div>`) + `<p class="vacio-admin">Cargando…</p>`;
    const r = await llamar(`/api/admin/inasistencias?estado=${encodeURIComponent(filtroInasistencias)}`);
    if (seccion !== "inasistencias") return;
    const lista = !r.ok ? vacio("sync_problem", textoDeError(r, "No se pudieron cargar las inasistencias."))
      : r.data.length ? `<div class="filas">${r.data.map(tarjetaInasistencia).join("")}</div>`
      : vacio("task_alt", filtroInasistencias === "Pendiente" ? "No hay inasistencias por revisar." : "Aún no hay inasistencias resueltas.");
    contenido.innerHTML = cabecera(titulo, sub, `<div class="admin__filtros">${filtros}</div>`) + lista;
  }

  function decidirInasistencia(id, decision, nombre) {
    const strike = decision === "strike";
    abrirFormulario({
      titulo: strike ? "Dar strike" : "Descartar inasistencia",
      descripcion: strike
        ? `Se registra un strike para ${nombre}: cuenta como una advertencia (se ve en Cuentas) y recibe un aviso. Al llegar a 3 en 30 días, la cuenta se banea automáticamente.`
        : `No se registra ningún strike. ${nombre} recibe un aviso de que se revisó y se descartó.`,
      textoBoton: strike ? "Dar strike" : "Descartar",
      campos: [{ nombre: "nota", etiqueta: "Nota interna (opcional)", tipo: "textarea", maxlength: 500 }],
      onEnviar: async (v) => {
        const r = await llamar(`/api/admin/inasistencias/${id}/resolver`, "POST", { decision, nota: v.nota });
        if (!r.ok) return { ok: false, error: textoDeError(r) };
        mostrarAviso(strike ? "Strike registrado." : "Inasistencia descartada.");
        actualizarContadores();
        verInasistencias();
        return { ok: true };
      },
    });
  }

  /* =====================================================================
     REPORTES
  ===================================================================== */
  async function verReportes(mantener = false) {
    if (!mantener) {
      contenido.innerHTML = cabecera("Reportes", "Revisa la evidencia y decide qué hacer con cada caso.") + `<p class="vacio-admin">Cargando…</p>`;
    }
    const r = await llamar(`/api/admin/reportes?estado=${encodeURIComponent(filtroReportes)}`);
    if (seccion !== "reportes") return;
    if (!r.ok) {
      contenido.innerHTML = cabecera("Reportes", "") + vacio("sync_problem", textoDeError(r, "No se pudieron cargar los reportes."));
      return;
    }
    reportes = r.data;
    if (!reportes.some((x) => x.id === reporteActivo) && reporteActivo !== recienResuelto) { reporteActivo = null; detalle = null; }
    pintarReportes();
    if (reporteActivo) await cargarDetalle(reporteActivo, true);
  }

  function pintarReportes() {
    const filtros = ["Pendiente", "Resuelto"].map((e) =>
      `<button type="button" class="filtro ${filtroReportes === e ? "filtro--activo" : ""}" data-filtro-reportes="${e}">${e === "Pendiente" ? "Pendientes" : "Resueltos"}</button>`).join("");
    const visibles = detalle && detalle.id === recienResuelto && !reportes.some((x) => x.id === detalle.id)
      ? [detalle, ...reportes] : reportes;
    const lista = visibles.length ? visibles.map((x) => `
      <button type="button" class="rep-item ${x.id === reporteActivo ? "rep-item--activo" : ""}" data-reporte="${x.id}">
        <span class="rep-item__fila">
          ${x.estado === "Resuelto" ? tag(etiquetaDecision(x.decision), "gris")
            : x.origen === "automatico" ? tag("Automático", "rojo", "smart_toy") : tag("Reporte", "ambar", "flag")}
          <span class="rep-item__fecha">${esc(fechaRel(x.fecha_creacion))}</span>
        </span>
        <span class="rep-item__nombre">${esc(x.reportado.nombre)}</span>
        <span class="rep-item__fila">${tagRol(x.reportado.rol)} ${tagCuenta(x.reportado.estado_cuenta)}</span>
        <span class="rep-item__motivo">${esc(x.motivo)}</span>
      </button>`).join("")
      : vacio("task_alt", filtroReportes === "Pendiente" ? "No hay reportes pendientes. Todo en orden." : "Aún no hay reportes resueltos.");

    contenido.innerHTML = cabecera(
      "Reportes",
      "Los automáticos (3 advertencias) aparecen primero: la cuenta ya está bloqueada esperando tu decisión.",
      `<div class="admin__filtros">${filtros}</div>`,
    ) + `<div class="reportes"><div class="reportes__lista">${lista}</div><article class="card detalle" id="rep-detalle">${htmlDetalle()}</article></div>`;
  }

  const etiquetaDecision = (d) => ({ baneo: "Baneada", suspension: "Time-out", descartar: "Descartado" }[d] || "Resuelto");

  async function cargarDetalle(id, silencioso = false) {
    reporteActivo = id;
    if (!silencioso) {
      detalle = null;
      document.querySelectorAll(".rep-item").forEach((b) => b.classList.toggle("rep-item--activo", Number(b.dataset.reporte) === id));
      const caja = document.getElementById("rep-detalle");
      if (caja) caja.innerHTML = `<p class="vacio-admin">Cargando…</p>`;
    }
    const r = await llamar(`/api/admin/reportes/${id}`);
    if (id !== reporteActivo || seccion !== "reportes") return;
    if (!r.ok) {
      const caja = document.getElementById("rep-detalle");
      if (caja) caja.innerHTML = vacio("sync_problem", textoDeError(r, "No se pudo abrir el reporte."));
      return;
    }
    detalle = r.data;
    const caja = document.getElementById("rep-detalle");
    if (caja) caja.innerHTML = htmlDetalle();
  }

  function htmlDetalle() {
    if (!detalle) return vacio("flag", "Elige un reporte de la lista para ver la evidencia.");
    const d = detalle;
    const rep = d.reportado;
    const quien = d.origen === "automatico" ? "Lo generó el sistema" : `Lo envió ${esc(d.reportante || "otra persona")}`;

    const bloqueados = d.bloqueados.length ? d.bloqueados.map((b) => `
      <div class="bloqueado">
        ${tag(CATEGORIAS[b.categoria] || b.categoria, "rojo")}
        <q>${esc(b.contenido)}</q>
        <small>${esc(FUENTES[b.fuente] || b.fuente)} · ${esc(fechaLarga(b.fecha))}</small>
      </div>`).join("") : `<div class="detalle__caja">La moderación no bloqueó ningún mensaje de esta persona en esta conversación.</div>`;

    const hilo = d.mensajes.length ? `<div class="hilo">${d.mensajes.map((m) => `
      <div class="hilo__msg ${m.de_reportado ? "hilo__msg--reportado" : ""}">
        <span class="hilo__burbuja">${esc(m.contenido)}</span>
        <small>${esc(m.autor)}${m.de_reportado ? " (reportado)" : ""} · ${esc(fechaLarga(m.fecha))}</small>
      </div>`).join("")}</div>`
      : `<div class="detalle__caja">No hay mensajes guardados en la copia de esta conversación.</div>`;

    let pie;
    if (d.estado === "Pendiente") {
      const baneada = rep.estado_cuenta === "baneado";
      const reactiva = d.origen === "automatico" && rep.estado_cuenta !== "activo";
      pie = `<div class="acciones">
        <button type="button" class="accion accion--peligro" data-decision="baneo">
          <strong><span class="material-symbols-rounded">block</span>${baneada ? "Mantener baneo" : "Banear cuenta"}</strong>
          <span class="accion__texto">La cuenta queda bloqueada sin fecha de término.</span>
        </button>
        <button type="button" class="accion accion--aviso" data-decision="suspension">
          <strong><span class="material-symbols-rounded">schedule</span>Dar time-out</strong>
          <span class="accion__texto">Bloquea la cuenta unos días y deja un mensaje para la persona.</span>
        </button>
        <button type="button" class="accion" data-decision="descartar">
          <strong><span class="material-symbols-rounded">check_circle</span>Descartar</strong>
          <span class="accion__texto">${reactiva ? "No hubo falta: se reactiva la cuenta." : "No hubo falta: la cuenta no cambia."}</span>
        </button>
      </div>`;
    } else {
      const x = d.resolucion || {};
      const detalleDecision = x.decision === "suspension" ? `Time-out de ${x.dias} día(s)` : etiquetaDecision(x.decision);
      pie = `<div class="resolucion"><strong>Resuelto: ${esc(detalleDecision)}</strong>
        Por ${esc(x.resuelto_por || "un administrador")}${x.fecha ? ` · ${esc(fechaLarga(x.fecha))}` : ""}
        ${x.nota ? `<br>Nota interna: ${esc(x.nota)}` : ""}</div>`;
    }

    return `
      <div class="detalle__cabecera">
        <span class="avatar">${esc(iniciales(rep.nombre))}</span>
        <div>
          <div class="detalle__nombre">${esc(rep.nombre)}</div>
          <div class="detalle__meta">${tagRol(rep.rol)} ${tagCuenta(rep.estado_cuenta)}
            <span>${rep.advertencias} advertencia(s) vigente(s)</span><span>·</span><span>${d.reportes_previos} reporte(s) previo(s)</span></div>
        </div>
      </div>
      <div class="detalle__bloque"><h3>Por qué se creó</h3>
        <div class="detalle__caja">${esc(d.motivo)}
          <small>${quien} · ${esc(fechaLarga(d.fecha_creacion))}${d.conversacion ? ` · Conversación sobre «${esc(d.conversacion)}»` : ""}${d.otra_persona ? ` con ${esc(d.otra_persona)}` : ""}</small></div></div>
      <div class="detalle__bloque"><h3>Mensajes que la moderación bloqueó</h3>${bloqueados}</div>
      <div class="detalle__bloque"><h3>Conversación (últimos mensajes)</h3>${hilo}</div>
      <div class="detalle__bloque"><h3>${d.estado === "Pendiente" ? "¿Qué quieres hacer?" : "Resolución"}</h3>${pie}</div>`;
  }

  /* ---------- decisiones sobre un reporte ---------- */
  function decidir(decision) {
    if (!detalle) return;
    const d = detalle;
    const nombre = d.reportado.nombre;
    const campoNota = { nombre: "nota", etiqueta: "Nota interna (opcional, solo la ven los administradores)", tipo: "textarea" };
    const enviar = async (valores) => {
      const cuerpo = { decision, nota: valores.nota };
      if (decision === "suspension") { cuerpo.dias = Number(valores.dias); cuerpo.mensaje = valores.mensaje; }
      const r = await llamar(`/api/admin/reportes/${d.id}/resolver`, "POST", cuerpo);
      if (!r.ok) return { ok: false, error: textoDeError(r) };
      mostrarAviso("Decisión guardada.");
      detalle = r.data;
      recienResuelto = d.id;
      actualizarContadores();
      await verReportes(true);
      return { ok: true };
    };

    if (decision === "baneo") {
      abrirFormulario({
        titulo: d.reportado.estado_cuenta === "baneado" ? "Mantener el baneo" : "Banear cuenta",
        descripcion: `${nombre} quedará bloqueado sin fecha de término. Se cancelan sus postulaciones activas y se avisa a las otras personas.`,
        textoBoton: "Confirmar baneo", campos: [campoNota], onEnviar: enviar,
      });
    } else if (decision === "suspension") {
      abrirFormulario({
        titulo: "Dar time-out",
        descripcion: `${nombre} no podrá entrar durante ese tiempo y luego volverá a tener acceso con sus advertencias en cero. Se cancelan sus postulaciones activas.`,
        textoBoton: "Aplicar time-out",
        campos: [
          { nombre: "dias", etiqueta: "Duración", tipo: "select", requerido: true, valor: "7",
            opciones: [1, 3, 7, 15, 30].map((n) => ({ valor: String(n), texto: n === 1 ? "1 día" : `${n} días` })) },
          { nombre: "mensaje", etiqueta: "Mensaje para la persona (lo verá al intentar entrar)", tipo: "textarea",
            placeholder: "Ej.: Te pedimos mantener un trato respetuoso con los pacientes." },
          campoNota,
        ],
        onEnviar: enviar,
      });
    } else {
      const reactiva = d.origen === "automatico" && d.reportado.estado_cuenta !== "activo";
      abrirFormulario({
        titulo: "Descartar reporte",
        descripcion: reactiva
          ? `No se encontró una falta: la cuenta de ${nombre} se reactiva y sus advertencias vuelven a cero. Los chats que se detuvieron no se reabren, pero se avisa a ambas personas.`
          : "No se encontró una falta: la cuenta no cambia. Quien reportó recibirá un aviso de que se revisó.",
        textoBoton: "Descartar", campos: [campoNota], onEnviar: enviar,
      });
    }
  }

  contenido.addEventListener("click", (e) => {
    const f = e.target.closest("[data-filtro-reportes]");
    if (f) { filtroReportes = f.dataset.filtroReportes; reporteActivo = null; detalle = null; recienResuelto = null; return verReportes(); }
    const item = e.target.closest("[data-reporte]");
    if (item) { recienResuelto = null; return cargarDetalle(Number(item.dataset.reporte)); }
    const accion = e.target.closest("[data-decision]");
    if (accion) decidir(accion.dataset.decision);
  });

  /* =====================================================================
     PUBLICACIONES (lo que publican pacientes y estudiantes, y los reportes de publicaciones)
  ===================================================================== */
  let vistaPublicaciones = "Pendiente";         // "Pendiente" | "Resuelto" | "todas"
  let tipoPublicacion = "";
  let busquedaPublicaciones = "";
  let usuarioPublicaciones = null;              // { id, nombre } si se llegó desde Cuentas
  let temporizadorPublicaciones = null;
  let reportadas = [];

  const DECISIONES_PUB = {
    descartar: ["Sin medidas", "gris"], advertencia: ["Advertencia", "ambar"], suspension: ["Time-out", "ambar"],
    baneo: ["Baneada", "rojo"], agrupado: ["Cerrado junto a otro reporte", "gris"],
  };

  function tarjetaReportada(x) {
    const resuelta = x.estado === "Resuelto";
    const [texto, color] = DECISIONES_PUB[x.decision] || ["", "gris"];
    const veces = x.reportes_de_esta_publicacion > 1 ? tag(`${x.reportes_de_esta_publicacion} reportes de esta publicación`, "rojo") : "";
    const boton = (decision, icono, etiqueta, clase) =>
      `<button type="button" class="btn ${clase} btn--sm" data-publicacion="${decision}" data-id="${x.id}"><span class="material-symbols-rounded">${icono}</span> ${etiqueta}</button>`;
    return `
      <article class="fila">
        <div class="fila__persona"><span class="avatar">${esc(iniciales(x.reportado.nombre))}</span>
          <div><strong>${esc(x.reportado.nombre)}</strong>
            <small>Paciente${x.codigo ? ` · ${esc(x.codigo)} (${esc(x.estado_publicacion)})` : " · publicación eliminada"} · reportó ${esc(x.reportante || "una cuenta eliminada")} · ${esc(fechaRel(x.fecha_creacion))}</small></div></div>
        <div class="fila__datos">
          ${tag(x.motivo, "ambar", "flag")} ${tagCuenta(x.reportado.estado_cuenta)}
          <span>${x.reportado.advertencias} advertencia(s) vigente(s)</span> ${veces}
          ${resuelta ? tag(x.decision === "suspension" ? `Time-out de ${x.dias} día(s)` : texto, color) : ""}
        </div>
        <div class="versiones">
          <div class="version"><small>Publicación reportada</small><p>${esc(x.publicacion)}</p></div>
          ${x.publicacion_actual ? `<div class="version"><small>La cambió después</small><p>${esc(x.publicacion_actual)}</p></div>` : ""}
          ${x.detalle ? `<div class="version"><small>Lo que dice quien reporta</small><p>${esc(x.detalle)}</p></div>` : ""}
          ${x.nota_admin ? `<div class="version"><small>Nota interna</small><p>${esc(x.nota_admin)}</p></div>` : ""}
        </div>
        ${resuelta ? "" : `<div class="fila__acciones">
          ${boton("advertencia", "warning", "Advertencia", "btn--primary")}
          ${boton("suspension", "schedule", "Time-out", "btn--outline")}
          ${boton("baneo", "block", "Banear", "btn--outline")}
          ${boton("descartar", "check", "No hacer nada", "btn--ghost")}
        </div>`}
      </article>`;
  }

  function tarjetaPublicacion(p) {
    return `
      <article class="fila">
        <div class="fila__persona"><span class="avatar">${esc(iniciales(p.autor))}</span>
          <div><strong>${esc(p.autor)}</strong><small>${esc(p.codigo)}${p.fecha ? ` · ${esc(fechaRel(p.fecha))}` : ""}</small></div></div>
        <div class="fila__datos">${tagRol(p.tipo)} ${tag(p.estado, "gris")} <span>${esc(p.area_nombre)}</span></div>
        <div class="versiones"><div class="version"><small>${esc(p.titulo)}</small><p>${esc(p.texto)}</p></div></div>
      </article>`;
  }

  function filtrosPublicaciones() {
    return [["Pendiente", "Reportadas"], ["Resuelto", "Resueltas"], ["todas", "Todas las publicaciones"]].map(([valor, texto]) =>
      `<button type="button" class="filtro ${vistaPublicaciones === valor ? "filtro--activo" : ""}" data-vista-publicaciones="${valor}">${texto}</button>`).join("");
  }

  async function verPublicaciones(soloLista = false) {
    const todas = vistaPublicaciones === "todas";
    const subtitulo = todas
      ? "Solicitudes de pacientes y requerimientos de estudiantes, lo más nuevo primero."
      : "Publicaciones de pacientes reportadas por estudiantes. Una advertencia dura 30 días; a la tercera la cuenta se bloquea.";
    if (!soloLista || !document.getElementById("lista-publicaciones")) {
      const buscador = todas ? `
        <input type="search" class="admin__buscar" id="buscar-publicaciones" placeholder="Nombre, correo o texto" aria-label="Buscar publicaciones" value="${esc(busquedaPublicaciones)}" />
        <select class="admin__select" id="tipo-publicacion" aria-label="Quién publicó">
          <option value="">Todos</option><option value="paciente">Pacientes</option><option value="estudiante">Estudiantes</option>
        </select>
        ${usuarioPublicaciones ? `<button type="button" class="filtro filtro--activo" data-quitar-usuario>Solo ${esc(usuarioPublicaciones.nombre)} ✕</button>` : ""}` : "";
      contenido.innerHTML = cabecera("Publicaciones", subtitulo, `<div class="admin__filtros">${filtrosPublicaciones()}${buscador}</div>`)
        + `<div id="lista-publicaciones"><p class="vacio-admin">Cargando…</p></div>`;
      if (todas) document.getElementById("tipo-publicacion").value = tipoPublicacion;
    }
    const vista = vistaPublicaciones;
    const params = new URLSearchParams();
    if (todas) {
      if (tipoPublicacion) params.set("tipo", tipoPublicacion);
      if (busquedaPublicaciones.trim()) params.set("q", busquedaPublicaciones.trim());
      if (usuarioPublicaciones) params.set("usuario_id", usuarioPublicaciones.id);
    } else params.set("estado", vista);
    const r = await llamar(`/api/admin/publicaciones${todas ? "" : "/reportes"}?${params}`);
    const caja = document.getElementById("lista-publicaciones");
    if (seccion !== "publicaciones" || vista !== vistaPublicaciones || !caja) return;
    if (r.ok && !todas) reportadas = r.data;
    caja.innerHTML = !r.ok ? vacio("sync_problem", textoDeError(r, "No se pudieron cargar las publicaciones."))
      : r.data.length ? `<div class="filas">${r.data.map(todas ? tarjetaPublicacion : tarjetaReportada).join("")}</div>`
      : vacio("task_alt", todas ? "No hay publicaciones que coincidan." : vista === "Pendiente" ? "No hay publicaciones reportadas por revisar." : "Aún no hay reportes resueltos.");
  }

  function decidirPublicacion(id, decision) {
    const x = reportadas.find((y) => y.id === id);
    if (!x) return;
    const nombre = x.reportado.nombre;
    const nota = { nombre: "nota", etiqueta: "Nota interna (opcional, solo la ven los administradores)", tipo: "textarea", maxlength: 500 };
    const mensaje = { nombre: "mensaje", etiqueta: "Mensaje para el paciente (opcional)", tipo: "textarea", maxlength: 300 };
    const opciones = {
      advertencia: { titulo: "Registrar advertencia", boton: "Dar advertencia",
        descripcion: `${nombre} lleva ${x.reportado.advertencias} advertencia(s) vigente(s). Con 3 en 30 días la cuenta se bloquea. Se le avisará.`,
        campos: [{ nombre: "retirar", etiqueta: "Retirar además la publicación", tipo: "checkbox", valor: true }, mensaje, nota] },
      suspension: { titulo: "Dar time-out", boton: "Aplicar time-out",
        descripcion: `${nombre} no podrá entrar durante ese tiempo. Sus publicaciones y postulaciones activas se cancelan.`,
        campos: [{ nombre: "dias", etiqueta: "Duración", tipo: "select", requerido: true, valor: "7",
          opciones: [1, 3, 7, 15, 30].map((n) => ({ valor: String(n), texto: n === 1 ? "1 día" : `${n} días` })) }, mensaje, nota] },
      baneo: { titulo: "Banear cuenta", boton: "Confirmar baneo",
        descripcion: `${nombre} quedará bloqueado sin fecha de término. Sus publicaciones y postulaciones activas se cancelan.`, campos: [nota] },
      descartar: { titulo: "No hacer nada", boton: "Cerrar reporte",
        descripcion: "La publicación y la cuenta no cambian. Quien reportó recibirá un aviso de que se revisó.", campos: [nota] },
    }[decision];
    abrirFormulario({
      titulo: opciones.titulo, descripcion: opciones.descripcion, textoBoton: opciones.boton, campos: opciones.campos,
      onEnviar: async (v) => {
        const cuerpo = { decision, nota: v.nota, mensaje: v.mensaje };
        if (decision === "suspension") cuerpo.dias = Number(v.dias);
        if (decision === "advertencia") cuerpo.retirar = v.retirar;
        const r = await llamar(`/api/admin/publicaciones/reportes/${id}/resolver`, "POST", cuerpo);
        if (!r.ok) return { ok: false, error: textoDeError(r) };
        mostrarAviso("Decisión guardada.");
        actualizarContadores();
        verPublicaciones(true);
        return { ok: true };
      },
    });
  }

  contenido.addEventListener("click", (e) => {
    const vista = e.target.closest("[data-vista-publicaciones]");
    if (vista) { vistaPublicaciones = vista.dataset.vistaPublicaciones; usuarioPublicaciones = null; return verPublicaciones(); }
    if (e.target.closest("[data-quitar-usuario]")) { usuarioPublicaciones = null; return verPublicaciones(); }
    const d = e.target.closest("[data-publicacion]");
    if (d) return decidirPublicacion(Number(d.dataset.id), d.dataset.publicacion);
    const ver = e.target.closest("[data-ver-publicaciones]");
    if (ver) {
      vistaPublicaciones = "todas"; tipoPublicacion = ""; busquedaPublicaciones = "";
      usuarioPublicaciones = { id: ver.dataset.verPublicaciones, nombre: ver.dataset.nombre };
      return irA("publicaciones");
    }
  });
  contenido.addEventListener("change", (e) => {
    if (e.target.id === "tipo-publicacion") { tipoPublicacion = e.target.value; verPublicaciones(true); }
  });
  contenido.addEventListener("input", (e) => {
    if (e.target.id !== "buscar-publicaciones") return;
    busquedaPublicaciones = e.target.value;
    clearTimeout(temporizadorPublicaciones);
    temporizadorPublicaciones = setTimeout(() => verPublicaciones(true), 350);
  });

  /* =====================================================================
     VERIFICACIONES (certificados de alumno regular)
  ===================================================================== */
  const ESTADOS_VERIF = ["En Verificación", "No verificado", "Activo", "Rechazado", ""];
  const COLOR_VERIF = { "En Verificación": "ambar", "No verificado": "gris", Activo: "verde", Rechazado: "rojo" };

  let listaVerif = [];

  // Solo se decide sobre un certificado subido, y no se repite la decisión que ya tiene.
  const puedeAprobar = (u) => Boolean(u.certificado_documento) && u.estado_verificacion !== "Activo";
  const puedeRechazar = (u) => Boolean(u.certificado_documento) && u.estado_verificacion !== "Rechazado";

  async function verVerificaciones() {
    const filtros = `<select class="admin__select" id="filtro-verif" aria-label="Estado">
      ${ESTADOS_VERIF.map((e) => `<option value="${e}" ${e === filtroVerif ? "selected" : ""}>${e || "Todos los estados"}</option>`).join("")}</select>`;
    contenido.innerHTML = cabecera("Verificaciones", "Estudiantes que subieron su certificado de alumno regular. Revísalo y apruébalo o recházalo.", filtros)
      + `<p class="vacio-admin">Cargando…</p>`;
    const r = await llamar(`/api/admin/estudiantes${filtroVerif ? `?estado=${encodeURIComponent(filtroVerif)}` : ""}`);
    if (seccion !== "verificaciones") return;
    listaVerif = r.ok ? r.data : [];
    const lista = !r.ok ? vacio("sync_problem", textoDeError(r, "No se pudo cargar la lista."))
      : r.data.length ? `<div class="filas">${r.data.map((u) => `
        <div class="fila">
          <div class="fila__persona"><span class="avatar">${esc(iniciales(u.nombre_completo))}</span>
            <div><strong>${esc(u.nombre_completo)}</strong><small>${esc(u.correo)}${u.rut ? ` · ${esc(u.rut)}` : ""}</small></div></div>
          <div class="fila__datos"><span>${esc(u.universidad)} · ${u.ano_carrera}º año</span>${tag(u.estado_verificacion, COLOR_VERIF[u.estado_verificacion] || "gris")}</div>
          <div class="fila__acciones">
            <button type="button" class="btn btn--ghost btn--sm" data-revisar="${u.id}"><span class="material-symbols-rounded">fact_check</span> Revisar solicitud</button>
            ${puedeAprobar(u) ? `<button type="button" class="btn btn--primary btn--sm" data-verif="Activo" data-id="${u.id}" data-nombre="${esc(u.nombre_completo)}"><span class="material-symbols-rounded">check</span> Aprobar</button>` : ""}
            ${puedeRechazar(u) ? `<button type="button" class="btn btn--ghost btn--sm" data-verif="Rechazado" data-id="${u.id}" data-nombre="${esc(u.nombre_completo)}"><span class="material-symbols-rounded">close</span> Rechazar</button>` : ""}
          </div>
        </div>`).join("")}</div>`
        : vacio("task_alt", filtroVerif === "En Verificación" ? "No hay certificados esperando revisión." : "No hay estudiantes con ese estado.");
    contenido.innerHTML = cabecera("Verificaciones", "Estudiantes que subieron su certificado de alumno regular. Revísalo y apruébalo o recházalo.", filtros) + lista;
  }

  /** Revisión con todo a la vista: los datos que ingresó el estudiante y su certificado, lado a lado. */
  async function revisarSolicitud(id) {
    const u = listaVerif.find((x) => String(x.id) === String(id));
    if (!u) return;
    const fila = (etiqueta, valor) => `<div><dt>${etiqueta}</dt><dd>${valor}</dd></div>`;
    const auto = u.certificado_revision
      ? (u.certificado_resuelto_por === "sistema"
          ? (u.certificado_revision === "Aprobada" ? "El sistema validó el certificado (QR)."
            : `El sistema lo rechazó: ${esc(u.certificado_motivo || "los datos no corresponden")}.`)
          : u.certificado_revision === "Pendiente" ? "Pendiente de revisión manual."
          : `Resuelto por un administrador (${esc(u.certificado_revision.toLowerCase())}).`)
      : "Todavía no sube un certificado.";
    const dialogo = document.createElement("dialog");
    dialogo.className = "rev";
    dialogo.innerHTML = `
      <header class="rev__cab">
        <div><h2>Solicitud de ${esc(u.nombre_completo)}</h2><small>Compara los datos con el certificado antes de decidir.</small></div>
        <button type="button" class="btn btn--ghost btn--sm" data-rev="cerrar" aria-label="Cerrar"><span class="material-symbols-rounded">close</span></button>
      </header>
      <div class="rev__cuerpo">
        <dl class="rev__datos">
          ${fila("Nombre", esc(u.nombre_completo))}
          ${fila("RUT", esc(u.rut || "—"))}
          ${fila("Correo", esc(u.correo))}
          ${fila("Universidad", esc(u.universidad))}
          ${fila("Año de carrera", `${esc(u.ano_carrera)}º año`)}
          ${fila("Cuenta creada", u.fecha_registro ? esc(fechaLarga(u.fecha_registro)) : "—")}
          ${fila("Estado", tag(u.estado_verificacion, COLOR_VERIF[u.estado_verificacion] || "gris"))}
          ${fila("Certificado subido", u.certificado_fecha ? esc(fechaLarga(u.certificado_fecha)) : "—")}
          ${fila("Revisión automática", auto)}
        </dl>
        <div class="rev__visor" id="rev-visor"><p class="vacio-admin">Cargando certificado…</p></div>
      </div>
      <footer class="rev__pie">
        ${puedeRechazar(u) ? `<button type="button" class="btn btn--ghost" data-rev="rechazar"><span class="material-symbols-rounded">close</span> Rechazar</button>` : ""}
        ${puedeAprobar(u) ? `<button type="button" class="btn btn--primary" data-rev="aprobar"><span class="material-symbols-rounded">check</span> Aprobar</button>` : ""}
      </footer>`;
    document.body.appendChild(dialogo);
    let urlBlob = null;
    const cerrar = () => { if (urlBlob) URL.revokeObjectURL(urlBlob); dialogo.close(); dialogo.remove(); };
    dialogo.addEventListener("click", (e) => {
      const b = e.target.closest("[data-rev]");
      if (!b) return;
      cerrar();
      if (b.dataset.rev === "aprobar") decidirVerificacion(u.id, "Activo", u.nombre_completo);
      if (b.dataset.rev === "rechazar") decidirVerificacion(u.id, "Rechazado", u.nombre_completo);
    });
    dialogo.addEventListener("cancel", (e) => { e.preventDefault(); cerrar(); });
    dialogo.showModal();

    const visor = dialogo.querySelector("#rev-visor");
    if (!u.certificado_documento) { visor.innerHTML = vacio("description", "Este estudiante todavía no subió su certificado."); return; }
    const respuesta = await apiFetch(`/api/admin/estudiantes/${u.id}/certificado`);
    if (!respuesta.ok) { visor.innerHTML = vacio("sync_problem", "No se pudo abrir el certificado."); return; }
    const blob = await respuesta.blob();
    urlBlob = URL.createObjectURL(blob);
    const documento = blob.type.startsWith("image/")
      ? `<img src="${urlBlob}" alt="Certificado de alumno regular de ${esc(u.nombre_completo)}" />`
      : `<iframe src="${urlBlob}" title="Certificado de alumno regular de ${esc(u.nombre_completo)}"></iframe>`;
    // Si el navegador no muestra el PDF dentro de la ventana, queda el enlace para abrirlo aparte.
    visor.innerHTML = `<a class="rev__abrir" href="${urlBlob}" target="_blank" rel="noopener"><span class="material-symbols-rounded">open_in_new</span> Abrir en una pestaña nueva</a>${documento}`;
  }

  function decidirVerificacion(id, estado, nombre) {
    const rechazo = estado === "Rechazado";
    abrirFormulario({
      titulo: rechazo ? "Rechazar certificado" : "Aprobar certificado",
      descripcion: rechazo
        ? `${nombre} verá el motivo para corregirlo y volver a subir su certificado.`
        : `${nombre} quedará verificado y podrá postular a casos y chatear con pacientes.`,
      textoBoton: rechazo ? "Rechazar" : "Aprobar",
      campos: rechazo ? [{ nombre: "motivo", etiqueta: "Qué debe corregir", tipo: "textarea", requerido: true }] : [],
      onEnviar: async (valores) => {
        const r = await llamar(`/api/admin/estudiantes/${id}/verificacion`, "PATCH", { estado, motivo: valores.motivo });
        if (!r.ok) return { ok: false, error: textoDeError(r) };
        mostrarAviso(rechazo ? "Certificado rechazado." : "Estudiante verificado.");
        actualizarContadores();
        verVerificaciones();
        return { ok: true };
      },
    });
  }

  contenido.addEventListener("change", (e) => {
    if (e.target.id === "filtro-verif") { filtroVerif = e.target.value; verVerificaciones(); }
    if (e.target.id === "filtro-cuentas") { filtroCuentas = e.target.value; verCuentas(true); }
  });
  contenido.addEventListener("click", (e) => {
    const rev = e.target.closest("[data-revisar]");
    if (rev) return revisarSolicitud(rev.dataset.revisar);
    const v = e.target.closest("[data-verif]");
    if (v) decidirVerificacion(v.dataset.id, v.dataset.verif, v.dataset.nombre);
  });

  /* =====================================================================
     CUENTAS
  ===================================================================== */
  let temporizadorBusqueda = null;

  async function verCuentas(sinRepintar = false) {
    if (!sinRepintar || !document.getElementById("buscar-cuentas")) {
      contenido.innerHTML = cabecera("Cuentas", "Busca a una persona para ver su estado y levantar una sanción si corresponde.",
        `<div class="admin__filtros">
          <input type="search" class="admin__buscar" id="buscar-cuentas" placeholder="Buscar por nombre o correo" aria-label="Buscar" value="${esc(busquedaCuentas)}" />
          <select class="admin__select" id="filtro-cuentas" aria-label="Estado de la cuenta">
            <option value="">Todas</option><option value="baneado">Baneadas</option><option value="suspendido">En time-out</option><option value="activo">Activas</option>
          </select></div>`) + `<div id="lista-cuentas"><p class="vacio-admin">Cargando…</p></div>`;
      document.getElementById("filtro-cuentas").value = filtroCuentas;
    }
    const params = new URLSearchParams();
    if (busquedaCuentas.trim()) params.set("q", busquedaCuentas.trim());
    if (filtroCuentas) params.set("estado", filtroCuentas);
    const r = await llamar(`/api/admin/cuentas?${params}`);
    if (seccion !== "cuentas") return;
    const caja = document.getElementById("lista-cuentas");
    if (!caja) return;
    caja.innerHTML = !r.ok ? vacio("sync_problem", textoDeError(r, "No se pudo cargar la lista."))
      : r.data.length ? `<div class="filas">${r.data.map((c) => `
        <div class="fila">
          <div class="fila__persona"><span class="avatar">${esc(iniciales(c.nombre_completo))}</span>
            <div><strong>${esc(c.nombre_completo)}</strong><small>${esc(c.correo)}</small></div></div>
          <div class="fila__datos">${tagRol(c.rol)} ${tagCuenta(c.estado_cuenta)}
            ${c.suspendido_hasta ? `<span>hasta el ${esc(new Date(c.suspendido_hasta).toLocaleDateString("es-CL"))}</span>` : ""}
            <span>${c.advertencias} advertencia(s)</span><span>·</span><span>${c.reportes_recibidos} reporte(s)</span></div>
          <div class="fila__acciones"><button type="button" class="btn btn--ghost btn--sm" data-ver-publicaciones="${c.id}" data-nombre="${esc(c.nombre_completo)}"><span class="material-symbols-rounded">article</span> Ver publicaciones</button></div>
          ${c.estado_cuenta !== "activo" ? `<div class="fila__acciones"><button type="button" class="btn btn--ghost btn--sm" data-levantar="${c.id}" data-nombre="${esc(c.nombre_completo)}"><span class="material-symbols-rounded">lock_open</span> Levantar sanción</button></div>` : ""}
        </div>`).join("")}</div>`
      : vacio("search_off", "No hay cuentas que coincidan.");
  }

  function levantarSancion(id, nombre) {
    abrirFormulario({
      titulo: "Levantar sanción",
      descripcion: `${nombre} podrá volver a entrar y sus advertencias vuelven a cero. Los chats que se cancelaron no se reabren, pero se avisa a ambas personas.`,
      textoBoton: "Levantar sanción", campos: [],
      onEnviar: async () => {
        const r = await llamar(`/api/admin/cuentas/${id}/levantar-sancion`, "POST");
        if (!r.ok) return { ok: false, error: textoDeError(r) };
        mostrarAviso("Sanción levantada.");
        actualizarContadores();
        verCuentas(true);
        return { ok: true };
      },
    });
  }

  contenido.addEventListener("input", (e) => {
    if (e.target.id !== "buscar-cuentas") return;
    busquedaCuentas = e.target.value;
    clearTimeout(temporizadorBusqueda);
    temporizadorBusqueda = setTimeout(() => verCuentas(true), 350);
  });
  contenido.addEventListener("click", (e) => {
    const b = e.target.closest("[data-levantar]");
    if (b) levantarSancion(b.dataset.levantar, b.dataset.nombre);
  });

  /* =====================================================================
     RESUMEN
  ===================================================================== */
  async function verResumen() {
    contenido.innerHTML = cabecera("Resumen", "Cómo va la convivencia en la plataforma.") + `<p class="vacio-admin">Cargando…</p>`;
    const r = await actualizarContadores();
    if (seccion !== "resumen") return;
    if (!r) { contenido.innerHTML = cabecera("Resumen", "") + vacio("sync_problem", "No se pudo cargar el resumen."); return; }
    const m = (icono, titulo, valor, destino, alerta) => `
      <button type="button" class="metrica ${alerta && valor ? "metrica--alerta" : ""}" data-ir="${destino}">
        <small><span class="material-symbols-rounded">${icono}</span>${esc(titulo)}</small><strong>${valor}</strong></button>`;
    contenido.innerHTML = cabecera("Resumen", "Cómo va la convivencia en la plataforma.") + `
      <div class="metricas">
        ${m("flag", "Reportes pendientes", r.reportes_pendientes, "reportes", true)}
        ${m("smart_toy", "Automáticos pendientes", r.reportes_automaticos_pendientes, "reportes", true)}
        ${m("task_alt", "Resueltos en 30 días", r.reportes_resueltos_30d, "reportes", false)}
        ${m("article", "Publicaciones reportadas", r.publicaciones_pendientes || 0, "publicaciones", true)}
        ${m("block", "Cuentas baneadas", r.cuentas_baneadas, "cuentas", false)}
        ${m("schedule", "Cuentas en time-out", r.cuentas_suspendidas, "cuentas", false)}
        ${m("school", "Certificados por revisar", r.verificaciones_pendientes, "verificaciones", true)}
      </div>
      <div class="nota-info"><strong>Cómo funciona la moderación.</strong> Los mensajes con insultos, insinuaciones o fuera de tema
        se bloquean antes de llegar a la otra persona. Insultos e insinuaciones suman una advertencia durante 30 días; a la tercera
        la cuenta se banea sola y aparece aquí como un reporte automático. Las personas también pueden reportar una conversación
        desde el chat.</div>`;
  }

  contenido.addEventListener("click", (e) => {
    const f = e.target.closest("[data-filtro-inasistencias]");
    if (f) { filtroInasistencias = f.dataset.filtroInasistencias; return verInasistencias(); }
    const d = e.target.closest("[data-inasistencia]");
    if (d) return decidirInasistencia(Number(d.dataset.id), d.dataset.inasistencia, d.dataset.nombre);
  });

  contenido.addEventListener("click", (e) => {
    const m = e.target.closest("[data-ir]");
    if (m) irA(m.dataset.ir);
  });

  /* ---------- arranque y refresco ---------- */
  window.addEventListener("hashchange", () => {
    const destino = location.hash.slice(1);
    if (["reportes", "inasistencias", "publicaciones", "verificaciones", "cuentas", "resumen"].includes(destino) && destino !== seccion) irA(destino);
  });

  setInterval(async () => {
    if (document.hidden || document.querySelector("dialog.pm")) return;   // no molestar si hay un cuadro abierto
    await actualizarContadores();
    if (seccion === "reportes") verReportes(true);
  }, REFRESCO_MS);

  const inicial = location.hash.slice(1);
  actualizarContadores();
  irA(["reportes", "inasistencias", "publicaciones", "verificaciones", "cuentas", "resumen"].includes(inicial) ? inicial : "reportes");
})();
