/**
 * chat.js
 * ---------------------------------------------------------------------
 * Sección "Mensajes" de los dos portales (paciente y estudiante).
 * Una conversación por postulación aceptada: lista a la izquierda, hilo a la derecha.
 *
 * - Se pinta dentro de <div id="chat-app"> (ver los HTML de los portales).
 * - Cualquier botón con data-accion="chatear" data-id="<id postulación>" lleva
 *   a la sección y abre esa conversación.
 * - Sin WebSockets: se consulta la API cada pocos segundos (polling), más seguido
 *   con una conversación abierta. Lista e hilo se piden en paralelo.
 * - Lo que escribe la persona aparece al instante ("Enviando…") mientras el
 *   servidor lo modera y lo guarda; si se rechaza, se quita y se explica por qué.
 * - Si la conversación está cerrada (cancelada o terminada) es solo lectura y
 *   se avisa cuándo se borra el historial (30 días después del cierre).
 *
 * Requiere session.js, api.js, utils.js, formulario-modal.js (abrirFormulario), nombres-comunes.js y
 * datos-personales.js (aviso antes de enviar datos personales).
 * ---------------------------------------------------------------------
 */
(function () {
  const REFRESCO_HILO_MS = 2500;   // con una conversación abierta: los mensajes nuevos llegan rápido
  const REFRESCO_LISTA_MS = 6000;  // sin conversación abierta: solo la lista y el contador
  const DIAS_HISTORIAL = 30;  // debe coincidir con DIAS_HISTORIAL del backend (app/routers/chat.py)
  const MIN_MENSAJES_REPORTAR = 3;  // debe coincidir con MIN_MENSAJES_REPORTAR de app/sanciones.py

  /* ---------- estado ---------- */
  let conversaciones = [];
  let activa = null;          // id de la postulación abierta (o null)
  let hilo = null;            // última respuesta del hilo abierto
  let errorHilo = "";         // por qué no se pudo cargar el hilo abierto (se reintenta solo)
  let verInapropiados = false; // el usuario decidió leer los mensajes bloqueados de la otra persona
  const hilosVistos = new Map();  // id -> último hilo cargado: al volver a una conversación se muestra al tiro
  let enviando = [];          // mensajes propios que el servidor aún no confirma: { clave, contenido, desdeId }
  let siguienteClave = 0;

  const app = document.getElementById("chat-app");
  if (!app) return;

  /* ---------- utilidades de formato (iniciales y esc vienen de utils.js) ---------- */
  // Hora si es de hoy; si no, día y mes.
  function fechaCorta(iso) {
    const f = new Date(iso);
    if (f.toDateString() === new Date().toDateString()) {
      return f.toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" });
    }
    return f.toLocaleDateString("es-CL", { day: "2-digit", month: "short" });
  }

  function hora(iso) {
    return new Date(iso).toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" });
  }

  const ETIQUETA_CATEGORIA = { insulto: "Insulto", acoso: "Acoso" };

  function diasHasta(iso) {
    return Math.max(Math.ceil((new Date(iso) - new Date()) / 86400000), 0);
  }

  /* ---------- estructura fija (se crea una sola vez) ---------- */
  app.innerHTML = `
    <div class="chat__aviso-privacidad">
      <span class="material-symbols-rounded">schedule</span>
      Por tu privacidad, cuando una conversación se cancela o el tratamiento termina,
      el historial se elimina automáticamente <strong>${DIAS_HISTORIAL} días</strong> después.
    </div>
    <div class="chat">
      <aside class="chat__lista" id="chat-lista" aria-label="Conversaciones"></aside>
      <section class="chat__hilo">
        <header class="chat__cabecera" id="chat-cabecera"></header>
        <div class="chat__acuerdo" id="chat-acuerdo" hidden></div>
        <div class="chat__mensajes" id="chat-mensajes" aria-live="polite"></div>
        <p class="chat__alerta" id="chat-alerta" role="alert" hidden></p>
        <p class="aviso-datos chat__aviso-datos" id="chat-aviso-datos" role="status" hidden></p>
        <form class="chat__form" id="chat-form" autocomplete="off" hidden>
          <input id="chat-texto" type="text" maxlength="1000" placeholder="Escribe un mensaje…" aria-label="Mensaje" />
          <button type="submit" class="btn btn--primary btn--pill" id="chat-enviar">Enviar</button>
        </form>
        <p class="chat__nota" id="chat-nota" hidden>
          <span class="material-symbols-rounded">shield</span>
          Los mensajes se revisan automáticamente. No escribas datos personales. Si algo te incomoda, usa «Reportar».
        </p>
      </section>
    </div>`;

  const elLista = document.getElementById("chat-lista");
  const elCabecera = document.getElementById("chat-cabecera");
  const elAcuerdo = document.getElementById("chat-acuerdo");
  const elMensajes = document.getElementById("chat-mensajes");
  const elForm = document.getElementById("chat-form");
  const elTexto = document.getElementById("chat-texto");
  const elAlerta = document.getElementById("chat-alerta");
  const elNota = document.getElementById("chat-nota");
  const elAvisoDatos = document.getElementById("chat-aviso-datos");
  let confirmando = false;    // hay una ventana de «tu mensaje tiene datos personales» abierta
  vincularAvisoDeDatos("chat-texto", "chat-aviso-datos", "chat");

  /* ---------- pintado ---------- */
  function pintarLista() {
    if (!conversaciones.length) {
      elLista.innerHTML = `<p class="chat__vacio">Aún no tienes conversaciones. Cuando una postulación sea aceptada, podrás coordinar aquí la atención.</p>`;
      return;
    }
    elLista.innerHTML = conversaciones.map((c) => `
      <div class="chat__item ${c.puede_escribir ? "" : "chat__item--cerrada"}">
      <button type="button" class="chat__conv ${c.postulacion_id === activa ? "chat__conv--activa" : ""}"
              data-conversacion="${c.postulacion_id}">
        <span class="avatar chat__avatar">${esc(iniciales(c.otra_parte.nombre))}</span>
        <span class="chat__conv-texto">
          <strong>${esc(c.otra_parte.nombre)}</strong>
          <small>${esc(c.solicitud_codigo)} · ${esc(c.titulo)}</small>
          <span class="chat__previa">${esc(c.cerrada_por_moderacion ? "Chat detenido" : (c.ultimo_mensaje || "Aún sin mensajes"))}</span>
        </span>
        <span class="chat__lateral">
          ${c.ultima_fecha ? `<small>${esc(fechaCorta(c.ultima_fecha))}</small>` : ""}
          ${c.no_leidos ? `<span class="chat__nuevos">${c.no_leidos}</span>` : ""}
        </span>
      </button>
      ${c.puede_escribir ? "" : `<button type="button" class="chat__quitar ${c.postulacion_id === activa ? "chat__quitar--activa" : ""}"
        data-quitar="${c.postulacion_id}" title="Quitar de la lista" aria-label="Quitar esta conversación de la lista">
        <span class="material-symbols-rounded">close</span></button>`}
      </div>`).join("");
  }

  /* ---------- quitar chats cerrados ----------
     Un chat cerrado se puede sacar de la lista sin esperar los 30 días. La clave incluye la fecha de borrado:
     si la conversación se reabre y se vuelve a cerrar, aparece de nuevo. */
  const listaOcultos = () => `chats_${obtenerRol()}`;
  const claveChat = (c) => `${c.postulacion_id}:${c.se_borra_el || ""}`;

  function sinLosQuitados(lista) {
    const ocultos = leerOcultos(listaOcultos());
    return lista.filter((c) => c.puede_escribir || !ocultos.includes(claveChat(c)));
  }

  function quitarConversacion(id) {
    const c = conversaciones.find((x) => x.postulacion_id === id);
    if (!c || c.puede_escribir) return;
    if (!confirm("¿Quitar esta conversación de tu lista? Dejará de mostrarse en este navegador. " +
                 "La otra persona la sigue viendo y el historial se borra a los 30 días.")) return;
    ocultarElemento(listaOcultos(), claveChat(c));
    conversaciones = conversaciones.filter((x) => x !== c);
    if (activa === id) {
      activa = null;
      hilo = null;
      errorHilo = "";
      mostrarAlerta("");
      pintarHilo();
      programarRefresco();
    }
    pintarLista();
    pintarContador();
  }

  // Por qué el botón «Reportar» está desactivado (se mantiene visible para que se sepa que existe).
  function motivoSinReporte() {
    if (hilo.puede_reportar) return "Reportar a la otra persona";
    return hilo.mensajes.length < MIN_MENSAJES_REPORTAR
      ? `Podrás reportar cuando la conversación tenga al menos ${MIN_MENSAJES_REPORTAR} mensajes`
      : "Ya reportaste esta conversación: un administrador la está revisando";
  }

  // Mensajes bloqueados de la otra persona (cuenta sancionada): ocultos hasta que quien los recibe decida leerlos.
  function bloqueInapropiados() {
    const lista = hilo.mensajes_inapropiados || [];
    if (!lista.length) return "";
    const resumen = `<p class="chat__inap-titulo"><span class="material-symbols-rounded">visibility_off</span>
      La otra persona escribió ${lista.length === 1 ? "1 mensaje" : `${lista.length} mensajes`} con lenguaje inapropiado.
      La moderación los bloqueó y no te llegaron.</p>`;
    if (!verInapropiados) {
      return `<div class="chat__inap">${resumen}
        <button type="button" class="btn btn--outline btn--sm" data-accion="mostrar-inapropiados">
          <span class="material-symbols-rounded">visibility</span> Leer mensajes inapropiados</button></div>`;
    }
    const burbujas = lista.map((m) => `
      <div class="chat__msg">
        <div class="chat__burbuja chat__burbuja--inap">${esc(m.contenido)}</div>
        <small>${esc(ETIQUETA_CATEGORIA[m.categoria] || "Inapropiado")} · ${esc(hora(m.fecha))}</small>
      </div>`).join("");
    return `<div class="chat__inap chat__inap--abierto">${resumen}
      <p class="chat__inap-aviso"><span class="material-symbols-rounded">warning</span>
        Este es lenguaje inapropiado. Lo lees bajo tu responsabilidad.</p>
      ${burbujas}
      <button type="button" class="btn btn--outline btn--sm" data-accion="ocultar-inapropiados">
        <span class="material-symbols-rounded">visibility_off</span> Ocultar mensajes</button></div>`;
  }

  // Un mensaje «Enviando…» que el refresco ya trajo guardado (llegó antes que la respuesta del envío).
  function yaLlego(pendiente) {
    return hilo.mensajes.some((m) => m.mio && m.id > pendiente.desdeId && m.contenido === pendiente.contenido);
  }

  /* ---------- atención acordada ----------
     La atención viaja dentro del hilo (hilo.cita): no hay consultas extra ni temporizadores nuevos.
     El servidor dice qué puede hacer cada persona (cita.acciones), así aquí solo se dibujan los botones. */
  const ROL = obtenerRol();
  const ESTADOS_CITA = {
    "Propuesta": { icono: "event_upcoming", clase: "propuesta", titulo: "Propuesta de atención" },
    "Aceptada": { icono: "event_available", clase: "aceptada", titulo: "Atención acordada" },
    "Realizada": { icono: "task_alt", clase: "cerrada", titulo: "Atención realizada" },
    "Rechazada": { icono: "event_busy", clase: "cerrada", titulo: "Propuesta rechazada" },
    "Retirada": { icono: "event_busy", clase: "cerrada", titulo: "Propuesta retirada" },
    "Cancelada": { icono: "event_busy", clase: "problema", titulo: "Atención cancelada por el estudiante" },
    "Cancelada paciente": { icono: "event_busy", clase: "problema", titulo: "Atención cancelada por el paciente" },
    "No asistió": { icono: "person_off", clase: "problema", titulo: "El paciente no asistió" },
  };

  function textoCita(c) {
    const dia = new Date(c.fecha_hora).toLocaleDateString("es-CL", { weekday: "long", day: "numeric", month: "long" });
    return `${dia.charAt(0).toUpperCase()}${dia.slice(1)} · ${hora(c.fecha_hora)}`;
  }

  // Título de la tarjeta: "No asistió" depende de quién faltó.
  function tituloDeCita(c) {
    if ((c.estado === "Cancelada" || c.estado === "Cancelada paciente") && !hilo.conversacion.puede_escribir) {
      return "Atención cancelada";
    }
    if (c.estado === "No asistió") {
      return c.inasistencia && c.inasistencia.responsable_rol === "estudiante" ? "El estudiante no asistió" : "El paciente no asistió";
    }
    return (ESTADOS_CITA[c.estado] || ESTADOS_CITA["Realizada"]).titulo;
  }

  // Mensaje que acompaña a cada estado, según quién lo lee. La regla es la misma para las dos partes.
  function mensajeDeCita(c) {
    const estudiante = ROL === "estudiante";
    const i = c.inasistencia;
    if (c.estado === "Propuesta") {
      if (!c.acciones.length) return "La propuesta venció. Pueden acordar otra fecha.";
      return estudiante ? "Esperando la respuesta del paciente."
        : "Si aceptas, te comprometes a asistir. Si no puedes, cancela con al menos 1 hora de anticipación.";
    }
    if (c.estado === "Aceptada") {
      if (c.acciones.includes("realizada")) return "Ya pasó la hora acordada: cuéntanos cómo resultó.";
      if (c.acciones.includes("no_asistio")) return "Ya pasó la hora acordada. Si el estudiante no llegó, puedes informarlo.";
      return c.cancelacion_tardia
        ? "Falta menos de 1 hora: si cancelas ahora se registrará una inasistencia y un administrador podría sancionarte."
        : "Puedes cancelar sin consecuencias hasta 1 hora antes: así la otra persona no gasta su tiempo en ir.";
    }
    if (i) {
      if (i.estado === "Resuelto") return "Un administrador ya revisó este caso.";
      if (i.contra_mi) {
        if (i.puede_explicar) {
          return estudiante
            ? "Es una mala práctica: el paciente pierde su tiempo y la oportunidad de atenderse con otro estudiante, y podrías ser sancionado. Contar qué pasó es opcional."
            : "Es una mala práctica: el estudiante pierde la oportunidad de atender a otro paciente y podrías ser sancionado. Contar qué pasó es opcional.";
        }
        return "Enviaste tu explicación. Un administrador la leerá antes de decidir.";
      }
      return estudiante
        ? "Registramos la inasistencia. Un administrador la revisará y decidirá."
        : "Registramos la inasistencia del estudiante. Lamentamos el inconveniente: te sugerimos buscar a otro estudiante. Un administrador la revisará.";
    }
    // Si la conversación completa se cerró (solicitud cancelada o retirada, sanción), no se atribuye un aviso a tiempo.
    if ((c.estado === "Cancelada" || c.estado === "Cancelada paciente") && !hilo.conversacion.puede_escribir) {
      return "La atención quedó cancelada porque la conversación se cerró.";
    }
    if (c.estado === "Cancelada paciente") {
      return estudiante ? "El paciente canceló con anticipación: ya puedes aceptar a otros pacientes."
        : "Cancelaste con anticipación. Si aún necesitas atención, busca a otro estudiante y acuerda otro día.";
    }
    if (c.estado === "Cancelada") {
      return estudiante ? "Cancelaste con anticipación: gracias por avisar a tiempo."
        : "Lamentamos el inconveniente. Te sugerimos buscar a otro estudiante.";
    }
    return "";
  }

  const BOTONES_CITA = {
    retirar: { icono: "undo", texto: "Retirar propuesta", clase: "btn--ghost" },
    cancelar: { icono: "event_busy", texto: "Cancelar atención", clase: "btn--ghost" },
    realizada: { icono: "task_alt", texto: "Se realizó", clase: "btn--primary" },
    no_asistio: { icono: "person_off", clase: "btn--ghost" },
  };

  function botonesDeCita(c) {
    const botones = c.acciones.map((a) => {
      if (a === "responder") {
        return `<button type="button" class="btn btn--primary btn--sm" data-cita="aceptar"><span class="material-symbols-rounded">check</span> Aceptar</button>
          <button type="button" class="btn btn--ghost btn--sm" data-cita="rechazar"><span class="material-symbols-rounded">close</span> Rechazar</button>`;
      }
      const b = BOTONES_CITA[a];
      const texto = a === "no_asistio" ? (ROL === "estudiante" ? "El paciente no asistió" : "El estudiante no asistió") : (b && b.texto);
      return b ? `<button type="button" class="btn ${b.clase} btn--sm" data-cita="${a}"><span class="material-symbols-rounded">${b.icono}</span> ${texto}</button>` : "";
    });
    if (c.inasistencia && c.inasistencia.puede_explicar) {
      botones.push(`<button type="button" class="btn btn--primary btn--sm" data-cita="explicar"><span class="material-symbols-rounded">edit_note</span> Explicar lo ocurrido</button>`);
    }
    if (hilo.puede_proponer) {
      botones.push(`<button type="button" class="btn btn--outline btn--sm" data-cita="proponer"><span class="material-symbols-rounded">event</span> Proponer otra fecha</button>`);
    }
    return botones.join("");
  }

  /* ----- la nota de la atención y la respuesta del paciente (la IA no lee nada de esto) ----- */
  function cuando(iso) {
    return `${new Date(iso).toLocaleDateString("es-CL", { day: "2-digit", month: "short" })}, ${hora(iso)}`;
  }

  // Lo que ya se respondió (o se borró). Los botones van en la misma fila que los demás de la tarjeta.
  function bloqueRespuesta(c) {
    const r = c.respuesta_nota;
    const paciente = ROL === "paciente";
    if (!r) {
      return !paciente && c.descripcion && (c.estado === "Propuesta" || c.estado === "Aceptada")
        ? `<p class="acuerdo__mensaje">El paciente aún no responde la nota.</p>` : "";
    }
    let contenido;
    if (r.texto) {
      const vista = !paciente ? "" : r.vista_en ? ` · el estudiante la vio el ${cuando(r.vista_en)}` : " · el estudiante aún no la ve";
      contenido = `<strong class="acuerdo__resp-titulo"><span class="material-symbols-rounded">lock</span>${paciente ? "Tu respuesta" : "Respuesta del paciente"}</strong>
        <p class="acuerdo__resp-texto">${esc(r.texto)}</p><small>${esc(`Enviada el ${cuando(r.enviada_en)}${vista}`)}</small>`;
    } else if (r.borrada_en) {
      contenido = `<small>${paciente ? "Borraste tu respuesta" : "El paciente borró su respuesta"} el ${esc(cuando(r.borrada_en))}.</small>`;
    } else {
      contenido = "<small>La respuesta del paciente ya no está disponible.</small>";
    }
    return `<div class="acuerdo__resp">${contenido}</div>`;
  }

  function botonesDeDatos(c) {
    const hayTexto = c.respuesta_nota && c.respuesta_nota.texto;
    return (c.puede_responder_nota
      ? `<button type="button" class="btn btn--outline btn--sm" data-cita="datos" title="Solo la ve el estudiante de esta conversación."><span class="material-symbols-rounded">lock</span> ${hayTexto ? "Cambiar respuesta" : "Responder la nota"}</button>` : "")
      + (c.puede_borrar_respuesta
        ? `<button type="button" class="btn btn--ghost btn--sm" data-cita="borrar-datos"><span class="material-symbols-rounded">delete</span> Borrar mis datos</button>` : "");
  }

  function pieDeReporte() {
    return hilo.puede_reportar_atencion
      ? `<button type="button" class="acuerdo__reportar" data-cita="reportar" title="Reportar mal uso de la atención o su nota"><span class="material-symbols-rounded">flag</span> Reportar mal uso</button>`
      : "";
  }

  function pintarAcuerdo() {
    const c = hilo.cita;
    if (!c) {
      // Sin atención acordada: el estudiante ve una invitación discreta; el paciente no ve nada.
      elAcuerdo.hidden = !hilo.puede_proponer;
      elAcuerdo.innerHTML = hilo.puede_proponer ? `
        <div class="acuerdo acuerdo--vacio">
          <span>Cuando se pongan de acuerdo, dejen la atención por escrito.</span>
          <button type="button" class="btn btn--outline btn--sm" data-cita="proponer"><span class="material-symbols-rounded">event</span> Acordar atención</button>
        </div>` : "";
      return;
    }
    const e = ESTADOS_CITA[c.estado] || ESTADOS_CITA["Realizada"];
    const mensaje = mensajeDeCita(c);
    const titulo = tituloDeCita(c);
    elAcuerdo.hidden = false;
    elAcuerdo.innerHTML = `
      <div class="acuerdo acuerdo--${e.clase}">
        <div class="acuerdo__cab"><span class="material-symbols-rounded">${e.icono}</span><strong>${esc(titulo)}</strong>${pieDeReporte()}</div>
        <p class="acuerdo__fecha">${esc(textoCita(c))}</p>
        ${c.lugar ? `<p class="acuerdo__lugar"><span class="material-symbols-rounded">place</span>${esc(c.lugar)}</p>` : ""}
        ${c.descripcion ? `<p class="acuerdo__nota">${esc(c.descripcion)}</p>` : ""}
        ${mensaje ? `<p class="acuerdo__mensaje">${esc(mensaje)}</p>` : ""}
        ${bloqueRespuesta(c)}
        <div class="acuerdo__acciones">${botonesDeCita(c)}${botonesDeDatos(c)}</div>
      </div>`;
  }

  // Llama al servidor, avisa si algo falla y deja el hilo al día.
  async function accionCita(ruta, cuerpo, exito, metodo = "POST") {
    const r = await apiJson(ruta, metodo, cuerpo);
    if (!r.ok) {
      mostrarAviso(textoDeError(r), true);
      await actualizarTodo();               // quizá cambió mientras tanto (se venció, ya la respondieron...)
      return { ok: false, error: textoDeError(r) };
    }
    if (exito) mostrarAviso(exito);
    await actualizarTodo();
    return { ok: true };
  }

  const dos = (n) => String(n).padStart(2, "0");

  // "2026-12-03": el día de hoy en la hora local del navegador (el calendario no deja elegir días pasados).
  function fechaDeHoy() {
    const f = new Date();
    return `${f.getFullYear()}-${dos(f.getMonth() + 1)}-${dos(f.getDate())}`;
  }

  // La hora se escribe a mano. Acepta "15:30", "15.30", "1530" o "9" (= 09:00); devuelve "HH:MM" o null si no es válida.
  function normalizarHora(texto) {
    const t = String(texto || "").trim().replace(".", ":");
    const m = /^(\d{1,2})(?::?(\d{2}))?$/.exec(t);
    if (!m) return null;
    const horas = Number(m[1]);
    const minutos = m[2] === undefined ? 0 : Number(m[2]);
    if (horas > 23 || minutos > 59) return null;
    return `${dos(horas)}:${dos(minutos)}`;
  }

  // Mientras se escribe: solo números (4 como máximo) y, si se quiere, un separador entre la hora y los minutos.
  function limitarHora(texto) {
    const t = String(texto).replace(/[^\d:.]/g, "");
    const partes = /^(\d{1,2})[:.](.*)$/.exec(t);
    if (partes) return `${partes[1]}:${partes[2].replace(/\D/g, "").slice(0, 2)}`;
    return t.replace(/\D/g, "").slice(0, 4);
  }

  function proponerAtencion() {
    if (activa == null) return;
    const id = activa;
    abrirFormulario({
      titulo: "Acordar atención",
      descripcion: "Propón el día, la hora y el lugar. El paciente debe aceptar para que quede por escrito. Al proponer te comprometes a asistir; si no puedes, cancela con al menos 1 hora de anticipación.",
      textoBoton: "Enviar propuesta",
      campos: [
        { nombre: "fecha", etiqueta: "Día", tipo: "date", requerido: true, min: fechaDeHoy() },
        { nombre: "hora", etiqueta: "Hora", tipo: "text", requerido: true, maxlength: 5, inputmode: "numeric", filtrar: limitarHora, ayuda: "De 1 a 4 números, en formato de 24 horas." },
        { nombre: "lugar", etiqueta: "Lugar", tipo: "text", requerido: true, maxlength: 150 },
        { nombre: "descripcion", etiqueta: "Nota o datos que necesitas (opcional)", tipo: "textarea", maxlength: 300,
          ayuda: "El paciente puede responderla en privado y la IA no la lee. Pide solo lo necesario y no escribas aquí datos de ninguna persona." },
      ],
      onEnviar: (v) => {
        const hora = normalizarHora(v.hora);
        if (!hora) return { ok: false, error: "Escribe la hora con números, por ejemplo 15:30." };
        const fechaHora = `${v.fecha}T${hora}`;
        if (new Date(fechaHora) <= new Date()) return { ok: false, error: "Esa fecha y hora ya pasaron. Elige una futura." };
        return accionCita("/api/citas", { postulacion_id: id, fecha_hora: fechaHora, lugar: v.lugar, descripcion: v.descripcion }, "Propuesta enviada.");
      },
    });
  }

  function responderNota(c) {
    const base = `/api/citas/${c.id}`;
    const actual = c.respuesta_nota && c.respuesta_nota.texto;
    abrirFormulario({
      titulo: "Responder la nota",
      descripcion: `Nota del estudiante: «${c.descripcion}». Tu respuesta solo la verá ese estudiante y la IA no la lee. Escribe únicamente lo que quieras compartir; nunca claves ni datos de tarjetas o cuentas. Puedes borrarla cuando quieras.`,
      textoBoton: "Enviar respuesta",
      campos: [
        { nombre: "texto", etiqueta: "Tu respuesta", tipo: "textarea", requerido: true, maxlength: 500, valor: actual || "" },
        { nombre: "consentimiento", etiqueta: "Autorizo que el estudiante vea estos datos para mi atención.", tipo: "checkbox" },
      ],
      onEnviar: (v) => {
        if (!v.consentimiento) return { ok: false, error: "Marca la autorización para enviar tu respuesta." };
        return accionCita(`${base}/datos`, { texto: v.texto, consentimiento: true }, "Respuesta enviada.");
      },
    });
  }

  function confirmarCita(titulo, descripcion, textoBoton, ruta, exito, cuerpo) {
    abrirFormulario({ titulo, descripcion, textoBoton, campos: [], onEnviar: () => accionCita(ruta, cuerpo, exito) });
  }

  function atenderCita(accion) {
    const c = hilo && hilo.cita;
    if (accion === "proponer") return proponerAtencion();
    if (!c) return;
    const base = `/api/citas/${c.id}`;
    if (accion === "datos") return responderNota(c);
    if (accion === "borrar-datos") {
      return abrirFormulario({
        titulo: "Borrar mis datos",
        descripcion: "Se elimina lo que respondiste en esta nota. Se le avisará al estudiante. Lo que ya haya leído o anotado fuera de DentMatch no se puede borrar desde aquí.",
        textoBoton: "Borrar",
        campos: [],
        onEnviar: () => accionCita(`${base}/datos`, undefined, "Respuesta borrada.", "DELETE"),
      });
    }
    if (accion === "reportar") {
      return abrirFormulario({
        titulo: "Reportar mal uso de la atención",
        descripcion: "Úsalo si te piden datos que no corresponden (claves, datos bancarios), si escriben algo indebido o si usan tus datos para otra cosa. Un administrador verá tu motivo y una copia de lo que escribió la otra persona, con los datos personales ocultos.",
        textoBoton: "Enviar reporte",
        campos: [{ nombre: "motivo", etiqueta: "¿Qué ocurrió?", tipo: "textarea", requerido: true, maxlength: 300, placeholder: "Describe brevemente el problema…" }],
        onEnviar: async (v) => {
          const r = await apiJson(`${base}/reportar`, "POST", { motivo: v.motivo });
          if (!r.ok) return { ok: false, error: textoDeError(r) };
          mostrarAviso(r.data.mensaje);
          await actualizarTodo();
          return { ok: true };
        },
      });
    }
    if (accion === "aceptar") {
      return confirmarCita("Aceptar la atención", `${textoCita(c)}${c.lugar ? ` en ${c.lugar}` : ""}. Al aceptar te comprometes a asistir; si no puedes, cancela con al menos 1 hora de anticipación para que el estudiante pueda atender a otra persona.`,
        "Aceptar", `${base}/responder`, "Atención acordada.", { accion: "aceptar" });
    }
    if (accion === "rechazar") {
      return confirmarCita("Rechazar la propuesta", "El estudiante podrá proponer otro día u hora.", "Rechazar", `${base}/responder`, "Propuesta rechazada.", { accion: "rechazar" });
    }
    if (accion === "retirar") return accionCita(`${base}/retirar`, undefined, "Propuesta retirada.");
    if (accion === "realizada") return accionCita(`${base}/realizada`, undefined, "Atención marcada como realizada.");
    if (accion === "cancelar") {
      const tardia = c.cancelacion_tardia;
      return confirmarCita(
        "Cancelar la atención",
        tardia
          ? "Falta menos de 1 hora: se registrará una inasistencia y un administrador podría sancionarte. ¿Cancelar igual?"
          : ROL === "estudiante"
            ? "Se le avisará al paciente y se le sugerirá buscar a otro estudiante. Gracias por avisar con tiempo."
            : "Gracias por avisar con tiempo: así el estudiante puede atender a otra persona.",
        tardia ? "Cancelar igual" : "Cancelar atención", `${base}/cancelar`, "Atención cancelada.");
    }
    if (accion === "no_asistio") {
      const otro = ROL === "estudiante" ? "paciente" : "estudiante";
      return abrirFormulario({
        titulo: ROL === "estudiante" ? "El paciente no asistió" : "El estudiante no asistió",
        descripcion: `Se avisará al ${otro} y un administrador revisará el caso. Hazlo solo si no llegó ni canceló.`,
        textoBoton: "Informar inasistencia",
        campos: [{ nombre: "nota", etiqueta: "Nota (opcional)", tipo: "textarea", maxlength: 300, placeholder: "Ej: Esperé 30 minutos" }],
        onEnviar: (v) => accionCita(`${base}/no-asistio`, { nota: v.nota }, "Inasistencia informada."),
      });
    }
    if (accion === "explicar") {
      return abrirFormulario({
        titulo: "Explicar lo ocurrido",
        descripcion: "Es opcional. Un administrador leerá tu explicación antes de decidir. Solo puedes enviarla una vez.",
        textoBoton: "Enviar explicación",
        campos: [{ nombre: "texto", etiqueta: "¿Qué pasó?", tipo: "textarea", requerido: true, maxlength: 500, placeholder: "Cuéntanos brevemente qué pasó…" }],
        onEnviar: (v) => accionCita(`${base}/explicacion`, { texto: v.texto }, "Explicación enviada."),
      });
    }
  }

  function pintarHilo() {
    if (activa == null || !hilo) {
      elCabecera.innerHTML = "";
      elAcuerdo.hidden = true;
      const texto = activa == null ? "Elige una conversación para ver los mensajes."
        : errorHilo ? `${esc(errorHilo)}<br><small>Reintentando automáticamente…</small>`
        : "Cargando conversación…";
      elMensajes.innerHTML = `<p class="chat__vacio chat__vacio--centro"><span class="material-symbols-rounded">${errorHilo ? "sync_problem" : "forum"}</span><br>${texto}</p>`;
      elForm.hidden = true;
      elNota.hidden = true;
      elAvisoDatos.hidden = true;
      return;
    }
    const c = hilo.conversacion;
    elCabecera.innerHTML = `
      <span class="avatar chat__avatar">${esc(iniciales(c.otra_parte.nombre))}</span>
      <div class="chat__cabecera-datos"><strong>${esc(c.otra_parte.nombre)}</strong>
        <small>${esc(c.solicitud_codigo)} · ${esc(c.titulo)}</small></div>
      <div class="chat__acciones">
        ${c.puede_escribir ? `<button type="button" class="btn btn--ghost chat__reportar" data-accion="archivar">
          <span class="material-symbols-rounded">inventory_2</span> Archivar</button>` : ""}
        ${c.puede_escribir ? `<button type="button" class="btn btn--ghost chat__reportar" data-accion="bloquear">
          <span class="material-symbols-rounded">block</span> Bloquear</button>` : ""}
        ${c.bloqueada_por_mi ? `<button type="button" class="btn btn--ghost chat__reportar" data-accion="desbloquear">
          <span class="material-symbols-rounded">lock_open</span> Desbloquear</button>` : ""}
        <button type="button" class="btn btn--ghost chat__reportar" data-accion="reportar"
                ${hilo.puede_reportar ? "" : "disabled"} title="${esc(motivoSinReporte())}">
          <span class="material-symbols-rounded">flag</span> Reportar</button>
      </div>`;

    pintarAcuerdo();

    // Solo bajamos al final si ya estaba abajo (para no molestar a quien lee mensajes antiguos).
    const estabaAbajo = elMensajes.scrollHeight - elMensajes.scrollTop - elMensajes.clientHeight < 80;
    const mensajes = hilo.mensajes.map((m) => `
      <div class="chat__msg ${m.mio ? "chat__msg--mio" : ""}">
        <div class="chat__burbuja">${esc(m.contenido)}</div>
        <small>${esc(hora(m.fecha_creacion))}${m.mio ? ` · ${m.leido ? "Visto" : "Enviado"}` : ""}</small>
      </div>`).join("") + enviando.filter((m) => !yaLlego(m)).map((m) => `
      <div class="chat__msg chat__msg--mio chat__msg--enviando">
        <div class="chat__burbuja">${esc(m.contenido)}</div>
        <small>Enviando…</small>
      </div>`).join("");
    const vacio = hilo.mensajes.length || enviando.length ? "" :
      `<p class="chat__vacio chat__vacio--centro">Aún no hay mensajes. Coordinen aquí fecha, hora y detalles de la atención.</p>`;
    const cerrada = c.puede_escribir ? "" : (c.cerrada_por_moderacion ? `
      <p class="chat__sistema chat__sistema--detenido">
        <span class="material-symbols-rounded">block</span>${esc(c.mensaje_cierre)}
      </p>` : c.bloqueada ? `
      <p class="chat__cerrada">
        <span class="material-symbols-rounded">block</span>
        ${c.bloqueada_por_mi ? "Bloqueaste esta conversación" : "La otra persona bloqueó esta conversación"}: nadie puede enviar mensajes.
        El historial se eliminará ${c.se_borra_el ? `en ${diasHasta(c.se_borra_el)} día(s)` : `a los ${DIAS_HISTORIAL} días`}.
        ${c.bloqueada_por_mi ? `<button type="button" class="btn btn--outline btn--sm" data-accion="desbloquear">Desbloquear</button>` : ""}
      </p>` : c.archivada ? `
      <p class="chat__cerrada">
        <span class="material-symbols-rounded">inventory_2</span>
        ${c.archivada_por_mi ? "Archivaste esta conversación" : "La otra persona archivó esta conversación"}: nadie puede enviar mensajes.
        El historial se eliminará ${c.se_borra_el ? `en ${diasHasta(c.se_borra_el)} día(s)` : `a los ${DIAS_HISTORIAL} días`}.
        ${c.archivada_por_mi ? `<button type="button" class="btn btn--outline btn--sm" data-accion="reabrir">Reabrir</button>` : ""}
      </p>` : `
      <p class="chat__cerrada">
        <span class="material-symbols-rounded">lock</span>
        Conversación cerrada: solo puedes leerla. El historial se eliminará
        ${c.se_borra_el ? `en ${diasHasta(c.se_borra_el)} día(s)` : `a los ${DIAS_HISTORIAL} días`}.
      </p>`);
    const moderacion = hilo.aviso_moderacion ? `
      <p class="chat__sistema">
        <span class="material-symbols-rounded">shield</span>${esc(hilo.aviso_moderacion)}
      </p>` : "";
    const inicio = `
      <p class="chat__sistema chat__sistema--privacidad">
        <span class="material-symbols-rounded">privacy_tip</span>
        <span><strong>Cuida tus datos:</strong> ${ROL === "estudiante"
          ? "no escribas en el chat nombres completos, RUT, teléfono, dirección ni datos que identifiquen a alguien. Si necesitas datos del paciente, pídelos en la nota de la atención acordada."
          : "no ingreses datos como tu nombre completo, RUT, teléfono o direcciones. Si el estudiante los considera necesarios, te los pedirá más adelante al confirmar la atención."}</span>
      </p>`;
    elMensajes.innerHTML = inicio + vacio + mensajes + bloqueInapropiados() + moderacion + cerrada;
    elForm.hidden = !c.puede_escribir;
    elNota.hidden = !c.puede_escribir;
    if (!c.puede_escribir) elAvisoDatos.hidden = true;
    if (estabaAbajo) elMensajes.scrollTop = elMensajes.scrollHeight;
  }

  /* ---------- datos ---------- */
  // La conversación abierta se está leyendo (el hilo la marca como leída en el servidor):
  // no muestra "no leídos" aunque la lista haya llegado antes que el hilo.
  function sinNoLeidosEnLaAbierta() {
    conversaciones.forEach((c) => { if (c.postulacion_id === activa) c.no_leidos = 0; });
  }

  async function cargarLista() {
    let r;
    try {
      r = await apiJson("/api/chat/conversaciones");
    } catch (error) {
      return;                             // sin conexión: se reintenta en el próximo refresco
    }
    if (!r.ok) return;
    conversaciones = sinLosQuitados(r.data);
    sinNoLeidosEnLaAbierta();
    pintarLista();
    pintarContador();
  }

  async function cargarHilo() {
    if (activa == null) return;
    const id = activa;
    let r;
    try {
      r = await apiJson(`/api/chat/${id}/mensajes`);
    } catch (error) {
      r = { ok: false, data: null };      // sin conexión
    }
    if (id !== activa) return;            // cambió de conversación mientras cargaba
    if (!r.ok) {
      // Un fallo pasajero no debe vaciar el chat: se avisa y el refresco automático reintenta.
      if (!hilo) {
        errorHilo = textoDeError(r, "No se pudo cargar la conversación.");
        pintarHilo();
      }
      return;
    }
    errorHilo = "";
    if (hilo && hilo.aviso_moderacion && !r.data.aviso_moderacion) {
      r.data.aviso_moderacion = hilo.aviso_moderacion;  // el servidor lo entrega una sola vez
    }
    hilosVistos.set(id, r.data);
    // Solo se repinta si algo cambió (evita parpadeos y saltos de scroll).
    if (!hilo || JSON.stringify(hilo) !== JSON.stringify(r.data)) {
      const eraNueva = !hilo;
      hilo = r.data;
      pintarHilo();
      if (eraNueva) elMensajes.scrollTop = elMensajes.scrollHeight;
    }
  }

  // Mensajes sin leer en total, junto al enlace "Mensajes" del menú.
  function pintarContador() {
    const insignia = document.getElementById("chat-contador");
    if (!insignia) return;
    const total = conversaciones.reduce((suma, c) => suma + c.no_leidos, 0);
    insignia.textContent = total > 99 ? "99+" : total;
    insignia.hidden = total === 0;
  }

  /* ---------- refresco automático ----------
     Lista e hilo se piden EN PARALELO (antes iban uno tras otro y la lista dos veces).
     Se usa setTimeout encadenado en vez de setInterval: si la red está lenta, una
     consulta nunca se encima con la siguiente. Con la pestaña oculta no se consulta. */
  let temporizador = null;
  let refrescando = null;   // la promesa del refresco en curso (para no duplicarlo)

  function refrescar() {
    if (refrescando) return refrescando;
    refrescando = Promise.all([cargarLista(), cargarHilo()])
      .catch(() => {})
      .finally(() => { refrescando = null; });
    return refrescando;
  }

  function programarRefresco() {
    clearTimeout(temporizador);
    temporizador = setTimeout(async () => {
      if (!document.hidden) await refrescar();
      programarRefresco();
    }, activa == null ? REFRESCO_LISTA_MS : REFRESCO_HILO_MS);
  }

  // Tras una acción del usuario (archivar, bloquear...): hilo y lista frescos, a la vez.
  // No reutiliza un refresco en curso, porque ese pudo empezar antes de la acción.
  function actualizarTodo() {
    return Promise.all([cargarHilo(), cargarLista()]);
  }

  // Al volver a la pestaña se actualiza al tiro, sin esperar al próximo ciclo.
  function refrescarAhora() {
    if (document.hidden) return;
    refrescar().finally(programarRefresco);
  }

  /* ---------- acciones ---------- */
  function mostrarAlerta(texto) {
    elAlerta.textContent = texto;
    elAlerta.hidden = !texto;
  }

  function archivar() {
    if (activa == null) return;
    const id = activa;
    abrirFormulario({
      titulo: "Archivar conversación",
      descripcion: "Nadie podrá enviar mensajes aquí, pero el historial se conserva 30 días y solo tú podrás reabrir la conversación. La postulación no cambia.",
      textoBoton: "Archivar",
      campos: [],
      onEnviar: async () => {
        const r = await apiJson(`/api/chat/${id}/archivar`, "POST");
        if (!r.ok) return { ok: false, error: textoDeError(r) };
        mostrarAviso("Conversación archivada.");
        await actualizarTodo();
        return { ok: true };
      },
    });
  }

  async function reabrir() {
    if (activa == null) return;
    const r = await apiJson(`/api/chat/${activa}/reabrir`, "POST");
    if (!r.ok) return mostrarAviso(textoDeError(r), true);
    mostrarAviso("Conversación reabierta.");
    await actualizarTodo();
  }

  function bloquear() {
    if (activa == null) return;
    const id = activa;
    abrirFormulario({
      titulo: "Bloquear conversación",
      descripcion: "Nadie podrá enviar mensajes en este chat y solo tú podrás desbloquearlo. Si la persona se portó mal, también puedes reportarla.",
      textoBoton: "Bloquear",
      campos: [],
      onEnviar: async () => {
        const r = await apiJson(`/api/chat/${id}/bloquear`, "POST");
        if (!r.ok) return { ok: false, error: textoDeError(r) };
        mostrarAviso("Conversación bloqueada.");
        await actualizarTodo();
        return { ok: true };
      },
    });
  }

  async function desbloquear() {
    if (activa == null) return;
    const r = await apiJson(`/api/chat/${activa}/desbloquear`, "POST");
    if (!r.ok) return mostrarAviso(textoDeError(r), true);
    mostrarAviso("Conversación desbloqueada.");
    await actualizarTodo();
  }

  function reportar() {
    if (activa == null) return;
    const id = activa;
    abrirFormulario({
      titulo: "Reportar esta conversación",
      descripcion: "Un administrador revisará la conversación. Cuéntanos qué pasó.",
      textoBoton: "Enviar reporte",
      campos: [{ nombre: "motivo", etiqueta: "¿Qué ocurrió?", tipo: "textarea", requerido: true,
                 placeholder: "Describe brevemente el problema…" }],
      onEnviar: async (valores) => {
        const r = await apiJson(`/api/chat/${id}/reportar`, "POST", { motivo: valores.motivo });
        if (!r.ok) return { ok: false, error: textoDeError(r) };
        mostrarAviso(r.data.mensaje);
        await cargarHilo();
        return { ok: true };
      },
    });
  }
  async function abrirConversacion(id) {
    const cambia = id !== activa;
    activa = id;
    if (cambia) {
      // Si ya se había abierto antes, se muestra lo último que se vio mientras llega lo nuevo.
      hilo = hilosVistos.get(id) || null;
      enviando = [];
      verInapropiados = false;
      mostrarAlerta("");
      elTexto.value = "";                       // lo escrito para una persona no pasa a otra conversación
      elAvisoDatos.hidden = true;
    }
    errorHilo = "";
    sinNoLeidosEnLaAbierta();
    pintarLista();
    pintarContador();
    pintarHilo();
    elMensajes.scrollTop = elMensajes.scrollHeight;
    await actualizarTodo();
    programarRefresco();  // con una conversación abierta se consulta más seguido
    if (!elForm.hidden) elTexto.focus();
  }

  /**
   * Envío "optimista": el mensaje se ve al instante como «Enviando…» y el cuadro queda libre
   * para seguir escribiendo. La moderación (que puede tardar un poco si consulta a la IA)
   * corre en el servidor; si lo rechaza, el mensaje se quita y vuelve al cuadro de texto.
   */
  async function enviar(evento) {
    evento.preventDefault();
    const contenido = elTexto.value.trim();
    if (!contenido || activa == null || confirmando) return;
    const id = activa;
    confirmando = true;
    const seguro = await confirmarDatosPersonales(contenido, "chat");
    confirmando = false;
    if (id !== activa) return;
    if (!seguro) return elTexto.focus();
    elAvisoDatos.hidden = true;
    const ultimo = hilo && hilo.mensajes.length ? hilo.mensajes[hilo.mensajes.length - 1].id : 0;
    const pendiente = { clave: siguienteClave++, contenido, desdeId: ultimo };
    enviando.push(pendiente);
    elTexto.value = "";
    mostrarAlerta("");
    pintarHilo();
    elMensajes.scrollTop = elMensajes.scrollHeight;

    let r;
    try {
      r = await apiJson(`/api/chat/${id}/mensajes`, "POST", { contenido });
    } catch (error) {
      r = null;                             // sin conexión
    }
    if (id !== activa) return;              // se cambió de conversación mientras se enviaba
    enviando = enviando.filter((m) => m.clave !== pendiente.clave);

    if (r && r.ok) {
      // Se agrega la respuesta del servidor (si el refresco no la trajo ya) sin esperar otra consulta.
      if (hilo && !hilo.mensajes.some((m) => m.id === r.data.id)) hilo.mensajes.push(r.data);
      pintarHilo();
      elMensajes.scrollTop = elMensajes.scrollHeight;
      refrescar();                          // actualiza vista previa y orden de la lista
      return;
    }
    // No se envió: se devuelve el texto al cuadro para que no se pierda.
    if (!elTexto.value) elTexto.value = contenido;
    pintarHilo();
    if (!r) {
      mostrarAviso("No se pudo enviar el mensaje. Revisa tu conexión.", true);
    } else if (!(r.status === 403 && /suspendida/i.test(textoDeError(r)))) {
      // 422 = bloqueado por la moderación; 409 = conversación cerrada.
      // (403 por suspensión: api.js ya muestra el cuadro de "Tu cuenta fue suspendida")
      mostrarAlerta(textoDeError(r));
      if (r.status === 409) refrescar();    // se cerró mientras tanto: se actualiza la vista
    }
    elTexto.focus();
  }

  /* ---------- eventos ---------- */
  elLista.addEventListener("click", (e) => {
    const quitar = e.target.closest("[data-quitar]");
    if (quitar) return quitarConversacion(Number(quitar.dataset.quitar));
    const fila = e.target.closest("[data-conversacion]");
    if (fila) abrirConversacion(Number(fila.dataset.conversacion));
  });
  elForm.addEventListener("submit", enviar);
  elTexto.addEventListener("input", () => { if (!elAlerta.hidden) mostrarAlerta(""); });
  elCabecera.addEventListener("click", (e) => {
    if (e.target.closest('[data-accion="reportar"]')) reportar();
    if (e.target.closest('[data-accion="archivar"]')) archivar();
    if (e.target.closest('[data-accion="bloquear"]')) bloquear();
    if (e.target.closest('[data-accion="desbloquear"]')) desbloquear();
  });
  elAcuerdo.addEventListener("click", (e) => {
    const boton = e.target.closest("[data-cita]");
    if (boton) atenderCita(boton.dataset.cita);
  });
  elMensajes.addEventListener("click", (e) => {
    if (e.target.closest('[data-accion="reabrir"]')) reabrir();
    if (e.target.closest('[data-accion="desbloquear"]')) desbloquear();
    if (e.target.closest('[data-accion="mostrar-inapropiados"]')) { verInapropiados = true; pintarHilo(); }
    if (e.target.closest('[data-accion="ocultar-inapropiados"]')) { verInapropiados = false; pintarHilo(); }
  });

  // Botones "Chatear" de las postulaciones: llevan a la sección y abren la conversación.
  document.addEventListener("click", (e) => {
    const boton = e.target.closest('[data-accion="chatear"]');
    if (!boton) return;
    document.getElementById("mensajes").scrollIntoView({ behavior: "smooth", block: "start" });
    volverAMostrar(listaOcultos(), (clave) => clave.startsWith(`${boton.dataset.id}:`));   // pidió verla de nuevo
    abrirConversacion(Number(boton.dataset.id));  // ya pide la lista y el hilo a la vez
  });

  document.addEventListener("visibilitychange", refrescarAhora);
  window.addEventListener("focus", refrescarAhora);

  /* ---------- inicio ---------- */
  pintarLista();
  pintarHilo();
  refrescarAhora();
})();
