(function () {
    const selectEspecialista = document.getElementById("id_especialista");
    const inputFecha = document.getElementById("id_fecha");
    const inputHora = document.getElementById("id_hora_inicio");
    const contenedorTurnos = document.getElementById("turnos-container");
    const estadoTurnos = document.getElementById("turnos-estado");
    const resumenSeleccion = document.getElementById("resumen-turno-seleccionado");
    const endpoint = contenedorTurnos ? contenedorTurnos.dataset.endpoint : null;

    if (!selectEspecialista || !inputFecha || !inputHora || !contenedorTurnos || !endpoint) {
        return;
    }

    function seleccionarTurno(horaInicio, horaFin, boton) {
        inputHora.value = horaInicio;
        const botones = contenedorTurnos.querySelectorAll(".slot-btn");
        botones.forEach((btn) => {
            btn.classList.remove("selected");
            btn.setAttribute("aria-pressed", "false");
        });
        if (boton) {
            boton.classList.add("selected");
            boton.setAttribute("aria-pressed", "true");
        }
        if (resumenSeleccion) {
            resumenSeleccion.textContent = `Turno seleccionado: ${horaInicio} a ${horaFin}`;
            resumenSeleccion.className = "alert alert-info";
        }
    }

    function renderTurnos(data) {
        contenedorTurnos.innerHTML = "";
        inputHora.value = "";
        if (resumenSeleccion) {
            resumenSeleccion.textContent = "";
            resumenSeleccion.className = "";
        }

        if (estadoTurnos) {
            estadoTurnos.textContent = data.mensaje || "";
        }

        if (!data.turnos || data.turnos.length === 0) {
            return;
        }

        const grid = document.createElement("div");
        grid.className = "slots-grid";
        grid.setAttribute("role", "group");
        grid.setAttribute("aria-label", "Horarios disponibles para la fecha seleccionada");

        data.turnos.forEach((turno) => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "slot-btn";
            btn.setAttribute("aria-pressed", "false");

            const etiquetaHora = document.createElement("span");
            etiquetaHora.textContent = `${turno.hora_inicio} - ${turno.hora_fin}`;
            btn.appendChild(etiquetaHora);

            const meta = document.createElement("span");
            meta.className = "slot-meta";
            meta.textContent = turno.estado;
            btn.appendChild(meta);

            if (!turno.libre) {
                btn.disabled = true;
                btn.setAttribute("aria-label", `${turno.hora_inicio} a ${turno.hora_fin}: ${turno.estado}`);
            } else {
                btn.setAttribute("aria-label", `Seleccionar turno libre de ${turno.hora_inicio} a ${turno.hora_fin}`);
                btn.addEventListener("click", () => seleccionarTurno(turno.hora_inicio, turno.hora_fin, btn));
            }

            grid.appendChild(btn);
        });

        contenedorTurnos.appendChild(grid);
    }

    async function cargarDisponibilidad() {
        const especialistaId = selectEspecialista.value;
        const fecha = inputFecha.value;

        if (!especialistaId || !fecha) {
            contenedorTurnos.innerHTML = "";
            if (estadoTurnos) {
                estadoTurnos.textContent = "Seleccione un especialista y una fecha para ver los turnos disponibles.";
            }
            return;
        }

        if (estadoTurnos) {
            estadoTurnos.textContent = "Consultando disponibilidad real del especialista...";
        }

        try {
            const url = `${endpoint}?especialista_id=${encodeURIComponent(especialistaId)}&fecha=${encodeURIComponent(fecha)}`;
            const resp = await fetch(url, {
                headers: { "Accept": "application/json" },
                credentials: "same-origin",
            });
            const data = await resp.json();
            if (!resp.ok) {
                if (estadoTurnos) {
                    estadoTurnos.textContent = data.error || "No se pudo consultar la disponibilidad.";
                }
                contenedorTurnos.innerHTML = "";
                return;
            }
            renderTurnos(data);
        } catch (err) {
            if (estadoTurnos) {
                estadoTurnos.textContent = "Error de conexión al verificar la agenda.";
            }
        }
    }

    selectEspecialista.addEventListener("change", cargarDisponibilidad);
    inputFecha.addEventListener("change", cargarDisponibilidad);

    // Wire pre-rendered server-side buttons if present
    const botonesIniciales = contenedorTurnos.querySelectorAll(".slot-btn:not(:disabled)");
    botonesIniciales.forEach((btn) => {
        btn.addEventListener("click", () => {
            seleccionarTurno(btn.dataset.inicio, btn.dataset.fin, btn);
        });
    });
})();
