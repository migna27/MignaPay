(() => {
  "use strict";

  const state = {
    merchantName: "MignaPay",
    rawAmount: "",
    soundEnabled: true,
    activeFilter: "ALL",
    cobros: [],
    activeCobro: null,
    eventSource: null,
    pollTimer: null,
    countdownTimer: null,
  };

  // Referencias del DOM
  const els = {
    merchantTitle: document.getElementById("merchantTitle"),
    envDot: document.getElementById("envDot"),
    envLabel: document.getElementById("envLabel"),
    configWarningBanner: document.getElementById("configWarningBanner"),
    configWarningText: document.getElementById("configWarningText"),
    soundToggleBtn: document.getElementById("soundToggleBtn"),
    soundIconOn: document.getElementById("soundIconOn"),
    soundIconOff: document.getElementById("soundIconOff"),
    soundLabel: document.getElementById("soundLabel"),

    cobroForm: document.getElementById("cobroForm"),
    amountDisplay: document.getElementById("amountDisplay"),
    clearAmountBtn: document.getElementById("clearAmountBtn"),
    conceptInput: document.getElementById("conceptInput"),
    conceptCounter: document.getElementById("conceptCounter"),
    numRefInput: document.getElementById("numRefInput"),
    expirationSelect: document.getElementById("expirationSelect"),
    formErrorBox: document.getElementById("formErrorBox"),
    submitCobroBtn: document.getElementById("submitCobroBtn"),
    submitBtnLabel: document.getElementById("submitBtnLabel"),

    kpiTotalRecaudado: document.getElementById("kpiTotalRecaudado"),
    kpiTotalPagados: document.getElementById("kpiTotalPagados"),
    kpiTicketPromedio: document.getElementById("kpiTicketPromedio"),
    kpiTotalPendientes: document.getElementById("kpiTotalPendientes"),
    kpiTotalExpirados: document.getElementById("kpiTotalExpirados"),
    ledgerTableBody: document.getElementById("ledgerTableBody"),
    refreshLedgerBtn: document.getElementById("refreshLedgerBtn"),

    checkoutModal: document.getElementById("checkoutModal"),
    modalPendingView: document.getElementById("modalPendingView"),
    modalPaidView: document.getElementById("modalPaidView"),
    modalMerchantPending: document.getElementById("modalMerchantPending"),
    modalCountdown: document.getElementById("modalCountdown"),
    closeModalBtn: document.getElementById("closeModalBtn"),
    modalAmount: document.getElementById("modalAmount"),
    modalConcept: document.getElementById("modalConcept"),
    qrContainer: document.getElementById("qrContainer"),
    modalCodiId: document.getElementById("modalCodiId"),
    modalNumRef: document.getElementById("modalNumRef"),
    sseStatusBar: document.getElementById("sseStatusBar"),
    sseStatusText: document.getElementById("sseStatusText"),
    createPaymentLinkBtn: document.getElementById("createPaymentLinkBtn"),
    paymentLinkBtnLabel: document.getElementById("paymentLinkBtnLabel"),
    manualSyncBtn: document.getElementById("manualSyncBtn"),
    copyQrStringBtn: document.getElementById("copyQrStringBtn"),
    modalFeedbackMsg: document.getElementById("modalFeedbackMsg"),

    receiptAmount: document.getElementById("receiptAmount"),
    receiptMerchant: document.getElementById("receiptMerchant"),
    receiptConcept: document.getElementById("receiptConcept"),
    receiptTxId: document.getElementById("receiptTxId"),
    receiptCodiId: document.getElementById("receiptCodiId"),
    receiptNumRef: document.getElementById("receiptNumRef"),
    receiptPaidAt: document.getElementById("receiptPaidAt"),
    printReceiptBtn: document.getElementById("printReceiptBtn"),
    newCobroBtn: document.getElementById("newCobroBtn"),
  };

  function formatMXN(amount) {
    return new Intl.NumberFormat("es-MX", {
      style: "currency",
      currency: "MXN",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(Number(amount || 0));
  }

  function formatTime(isoString) {
    if (!isoString) return "—";
    const dt = new Date(isoString);
    return dt.toLocaleTimeString("es-MX", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  }

  function formatDateTime(isoString) {
    if (!isoString) return "—";
    const dt = new Date(isoString);
    return dt.toLocaleString("es-MX", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  }

  function playSuccessChime() {
    if (!state.soundEnabled) return;
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const ctx = new AudioCtx();
      const now = ctx.currentTime;

      const notes = [587.33, 880.0]; // D5 -> A5 (tono sobrio tipo terminal bancaria)
      notes.forEach((freq, idx) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(freq, now + idx * 0.11);
        gain.gain.setValueAtTime(0.001, now + idx * 0.11);
        gain.gain.exponentialRampToValueAtTime(0.14, now + idx * 0.11 + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + idx * 0.11 + 0.28);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + idx * 0.11);
        osc.stop(now + idx * 0.11 + 0.3);
      });
    } catch (_) {
      // Ignorar si el navegador bloquea Web Audio
    }
  }

  function showFormError(message) {
    if (!message) {
      els.formErrorBox.classList.add("hidden");
      els.formErrorBox.textContent = "";
      return;
    }
    els.formErrorBox.textContent = message;
    els.formErrorBox.classList.remove("hidden");
  }

  function showModalFeedback(message, isError = false) {
    els.modalFeedbackMsg.textContent = message;
    els.modalFeedbackMsg.className = isError
      ? "text-xs font-medium text-red-600"
      : "text-xs font-medium text-emerald-700";
    els.modalFeedbackMsg.classList.remove("hidden");
    setTimeout(() => {
      els.modalFeedbackMsg.classList.add("hidden");
    }, 3500);
  }

  function syncAmountInput() {
    if (!state.rawAmount) {
      els.amountDisplay.value = "0.00";
      return;
    }
    els.amountDisplay.value = state.rawAmount;
  }

  function getParsedAmount() {
    const cleaned = (els.amountDisplay.value || "").replace(/[^0-9.]/g, "");
    const num = parseFloat(cleaned);
    return Number.isFinite(num) ? Math.round(num * 100) / 100 : 0;
  }

  function handleKeyInput(key) {
    showFormError("");
    if (key === "backspace") {
      state.rawAmount = state.rawAmount.slice(0, -1);
      syncAmountInput();
      return;
    }
    if (key === ".") {
      if (state.rawAmount.includes(".")) return;
      state.rawAmount = state.rawAmount ? `${state.rawAmount}.` : "0.";
      syncAmountInput();
      return;
    }
    if (/^[0-9]$/.test(key)) {
      if (state.rawAmount.includes(".")) {
        const [, decimals] = state.rawAmount.split(".");
        if (decimals.length >= 2) return;
      }
      if (state.rawAmount === "0") {
        state.rawAmount = key;
      } else if (state.rawAmount.length < 9) {
        state.rawAmount += key;
      }
      syncAmountInput();
    }
  }

  function updateConceptCounter() {
    const len = els.conceptInput.value.length;
    els.conceptCounter.textContent = `${len}/40`;
  }

  async function loadPublicConfig() {
    try {
      const res = await fetch("/api/config");
      if (!res.ok) return;
      const cfg = await res.json();
      state.merchantName = cfg.merchant_name || "MignaPay";
      els.merchantTitle.textContent = state.merchantName;
      els.modalMerchantPending.textContent = state.merchantName;
      els.receiptMerchant.textContent = state.merchantName;
      els.envLabel.textContent = cfg.environment || "Producción · api.pey.mx";

      if (!cfg.api_configured || !cfg.webhook_configured) {
        els.configWarningBanner.classList.remove("hidden");
        const missing = [];
        if (!cfg.api_configured) missing.push("PEY_API_KEY");
        if (!cfg.webhook_configured) missing.push("PEY_WEBHOOK_SECRET");
        els.configWarningText.innerHTML =
          `Falta configurar <strong>${missing.join(" y ")}</strong> en las variables de entorno para operar en producción.`;
        els.envDot.className = "w-2 h-2 rounded-full bg-amber-400";
      } else {
        els.configWarningBanner.classList.add("hidden");
        els.envDot.className = "w-2 h-2 rounded-full bg-emerald-400";
      }
    } catch (_) {
      // Silencioso en arranque
    }
  }

  async function loadResumen() {
    try {
      const res = await fetch("/api/cobros/resumen");
      if (!res.ok) return;
      const data = await res.json();
      state.cobros = data.cobros || [];

      els.kpiTotalRecaudado.textContent = formatMXN(data.total_recaudado);
      els.kpiTotalPagados.textContent = String(data.total_pagados);
      els.kpiTicketPromedio.textContent = `Ticket promedio: ${formatMXN(data.ticket_promedio)}`;
      els.kpiTotalPendientes.textContent = String(data.total_pendientes);
      els.kpiTotalExpirados.textContent = `Expirados: ${data.total_expirados}`;

      renderLedger();
    } catch (_) {
      // Silencioso
    }
  }

  function statusBadgeHtml(status) {
    if (status === "PAGADO") {
      return `<span class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
        <span class="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>Pagado
      </span>`;
    }
    if (status === "EXPIRADO") {
      return `<span class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-slate-100 text-slate-600 border border-slate-200">
        <span class="w-1.5 h-1.5 rounded-full bg-slate-400"></span>Expirado
      </span>`;
    }
    return `<span class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-200">
      <span class="w-1.5 h-1.5 rounded-full bg-amber-500"></span>Pendiente
    </span>`;
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderLedger() {
    const filtered = state.activeFilter === "ALL"
      ? state.cobros
      : state.cobros.filter((c) => c.status === state.activeFilter);

    if (!filtered.length) {
      els.ledgerTableBody.innerHTML = `
        <tr>
          <td colspan="5" class="py-10 px-5 text-center text-slate-400 text-sm">
            No hay movimientos en esta categoría.
          </td>
        </tr>`;
      return;
    }

    els.ledgerTableBody.innerHTML = filtered
      .map((c) => {
        const actionLabel = c.status === "PAGADO" ? "Comprobante" : "Ver QR";
        return `
          <tr class="hover:bg-slate-50/80 transition">
            <td class="py-3.5 px-5">
              <div class="font-medium text-slate-900">${escapeHtml(c.concept)}</div>
              <div class="text-[11px] font-mono text-slate-400 mt-0.5">
                Ref. ${escapeHtml(c.num_ref)} · ID ${escapeHtml(c.codi_qr_id)}
              </div>
            </td>
            <td class="py-3.5 px-3 text-xs text-slate-500 tabular-nums whitespace-nowrap">
              ${formatTime(c.paid_at || c.created_at)}
            </td>
            <td class="py-3.5 px-3 whitespace-nowrap">
              ${statusBadgeHtml(c.status)}
            </td>
            <td class="py-3.5 px-3 text-right font-semibold text-slate-900 tabular-nums whitespace-nowrap">
              ${formatMXN(c.amount)}
            </td>
            <td class="py-3.5 px-5 text-right whitespace-nowrap">
              <button
                type="button"
                data-open-order="${escapeHtml(c.id)}"
                class="open-order-btn text-xs font-semibold text-bank-700 hover:text-bank-900 transition"
              >
                ${actionLabel}
              </button>
            </td>
          </tr>`;
      })
      .join("");
  }

  function cleanupRealtime() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
    if (state.countdownTimer) {
      clearInterval(state.countdownTimer);
      state.countdownTimer = null;
    }
  }

  function renderQRCode(cobro) {
    els.qrContainer.innerHTML = "";
    if (cobro.qr_image) {
      const img = document.createElement("img");
      img.src = cobro.qr_image.startsWith("data:")
        ? cobro.qr_image
        : `data:image/png;base64,${cobro.qr_image}`;
      img.alt = "Código QR CoDi";
      img.className = "w-[200px] h-[200px] object-contain";
      els.qrContainer.appendChild(img);
      return;
    }

    if (typeof window.QRCode === "function") {
      new window.QRCode(els.qrContainer, {
        text: cobro.qr_string,
        width: 200,
        height: 200,
        colorDark: "#0B1F3A",
        colorLight: "#FFFFFF",
        correctLevel: window.QRCode.CorrectLevel.M,
      });
    } else {
      els.qrContainer.innerHTML = `<p class="text-xs font-mono text-slate-600 p-2 break-all">${escapeHtml(cobro.qr_string)}</p>`;
    }
  }

  function startCountdown(expiresAtIso) {
    if (!expiresAtIso) {
      els.modalCountdown.textContent = "Sin límite";
      return;
    }

    const updateTimer = () => {
      const remainingMs = new Date(expiresAtIso).getTime() - Date.now();
      if (remainingMs <= 0) {
        els.modalCountdown.textContent = "Expirado";
        els.sseStatusText.textContent = "Este código QR ha expirado. Genera un nuevo cobro.";
        cleanupRealtime();
        loadResumen();
        return;
      }
      const totalSec = Math.floor(remainingMs / 1000);
      const mins = String(Math.floor(totalSec / 60)).padStart(2, "0");
      const secs = String(totalSec % 60).padStart(2, "0");
      els.modalCountdown.textContent = `${mins}:${secs}`;
    };

    updateTimer();
    state.countdownTimer = setInterval(updateTimer, 1000);
  }

  function showPaidReceipt(cobro, withChime = false) {
    cleanupRealtime();
    state.activeCobro = cobro;

    els.modalPendingView.classList.add("hidden");
    els.modalPaidView.classList.remove("hidden");

    els.receiptAmount.textContent = `${formatMXN(cobro.amount)} MXN`;
    els.receiptMerchant.textContent = state.merchantName;
    els.receiptConcept.textContent = cobro.concept;
    els.receiptTxId.textContent = cobro.transaction_id || "Confirmado SPEI";
    els.receiptCodiId.textContent = cobro.codi_qr_id;
    els.receiptNumRef.textContent = cobro.num_ref;
    els.receiptPaidAt.textContent = formatDateTime(cobro.paid_at || new Date().toISOString());

    if (withChime) {
      playSuccessChime();
    }
    loadResumen();
  }

  function subscribeOrderRealtime(orderId) {
    cleanupRealtime();

    // Canal primario: Server-Sent Events (SSE)
    if (typeof window.EventSource === "function") {
      const es = new EventSource(`/api/cobros/${orderId}/stream`);
      state.eventSource = es;

      es.addEventListener("status", (evt) => {
        try {
          const data = JSON.parse(evt.data);
          if (data.status === "PAGADO") {
            showPaidReceipt({ ...state.activeCobro, ...data }, true);
          } else if (data.status === "EXPIRADO") {
            els.modalCountdown.textContent = "Expirado";
            els.sseStatusText.textContent = "El código QR expiró sin recibir pago.";
            cleanupRealtime();
            loadResumen();
          }
        } catch (_) {
          // Ignorar errores de parseo
        }
      });

      es.onerror = () => {
        els.sseStatusText.textContent = "Verificando liquidación automáticamente...";
      };
    }

    // Respaldo: sondeo ligero cada 6 segundos por si un proxy interrumpe SSE
    state.pollTimer = setInterval(async () => {
      try {
        const res = await fetch(`/api/cobros/${orderId}/status`);
        if (!res.ok) return;
        const data = await res.json();
        if (data.status === "PAGADO") {
          showPaidReceipt({ ...state.activeCobro, ...data }, true);
        } else if (data.status === "EXPIRADO") {
          els.modalCountdown.textContent = "Expirado";
          cleanupRealtime();
          loadResumen();
        }
      } catch (_) {
        // Silencioso
      }
    }, 6000);
  }

  function openCheckoutModal(cobro) {
    state.activeCobro = cobro;
    els.checkoutModal.classList.remove("hidden");
    els.checkoutModal.classList.add("flex");

    if (cobro.status === "PAGADO") {
      showPaidReceipt(cobro, false);
      return;
    }

    els.modalPaidView.classList.add("hidden");
    els.modalPendingView.classList.remove("hidden");
    els.modalMerchantPending.textContent = state.merchantName;
    els.modalAmount.textContent = `${formatMXN(cobro.amount)} MXN`;
    els.modalConcept.textContent = cobro.concept;
    els.modalCodiId.textContent = cobro.codi_qr_id;
    els.modalNumRef.textContent = cobro.num_ref;
    els.paymentLinkBtnLabel.textContent = cobro.payment_link_url
      ? "Copiar Link de Pago"
      : "Generar Link de Pago";
    els.sseStatusText.textContent =
      cobro.status === "EXPIRADO"
        ? "Este código QR ha expirado."
        : "Esperando confirmación bancaria en tiempo real...";

    renderQRCode(cobro);

    if (cobro.status === "PENDIENTE") {
      subscribeOrderRealtime(cobro.id);
      startCountdown(cobro.expires_at);
    } else {
      els.modalCountdown.textContent = "Expirado";
    }
  }

  function closeCheckoutModal() {
    cleanupRealtime();
    els.checkoutModal.classList.add("hidden");
    els.checkoutModal.classList.remove("flex");
    state.activeCobro = null;
  }

  async function handleCreateCobro(event) {
    event.preventDefault();
    showFormError("");

    const amount = getParsedAmount();
    if (amount < 0.01) {
      showFormError("Ingresa un importe mayor o igual a $0.01 MXN.");
      return;
    }

    const concept = els.conceptInput.value.trim();
    if (!concept) {
      showFormError("Ingresa un concepto para el cobro.");
      return;
    }

    const numRef = els.numRefInput.value.trim();
    if (numRef && !/^[0-9]{1,7}$/.test(numRef)) {
      showFormError("La referencia numérica debe contener entre 1 y 7 dígitos.");
      return;
    }

    const expiration = parseInt(els.expirationSelect.value, 10);

    els.submitCobroBtn.disabled = true;
    els.submitBtnLabel.textContent = "Solicitando QR a pey...";

    try {
      const response = await fetch("/api/cobros/crear", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          amount,
          concept,
          num_ref: numRef || null,
          expiration,
          generate_image: false,
        }),
      });

      const data = await response.json();
      if (!response.ok) {
        const detail = typeof data.detail === "string"
          ? data.detail
          : "No se pudo generar el código QR CoDi.";
        showFormError(detail);
        return;
      }

      await loadResumen();
      openCheckoutModal(data);
    } catch (err) {
      showFormError(`Error de red al contactar el servidor: ${err.message}`);
    } finally {
      els.submitCobroBtn.disabled = false;
      els.submitBtnLabel.textContent = "Generar Cobro CoDi®";
    }
  }

  async function copyToClipboard(text, successMsg) {
    try {
      await navigator.clipboard.writeText(text);
      showModalFeedback(successMsg);
    } catch (_) {
      showModalFeedback("No se pudo copiar automáticamente al portapapeles.", true);
    }
  }

  // Eventos del teclado y formulario
  document.querySelectorAll(".keypad-btn").forEach((btn) => {
    btn.addEventListener("click", () => handleKeyInput(btn.dataset.key));
  });

  document.querySelectorAll(".quick-amt").forEach((btn) => {
    btn.addEventListener("click", () => {
      const current = getParsedAmount();
      const increment = parseFloat(btn.dataset.add || "0");
      const next = Math.round((current + increment) * 100) / 100;
      state.rawAmount = next.toFixed(2);
      syncAmountInput();
      showFormError("");
    });
  });

  els.clearAmountBtn.addEventListener("click", () => {
    state.rawAmount = "";
    syncAmountInput();
    showFormError("");
  });

  els.amountDisplay.addEventListener("input", (e) => {
    const cleaned = e.target.value.replace(/[^0-9.]/g, "");
    const parts = cleaned.split(".");
    const normalized = parts.length > 2
      ? `${parts[0]}.${parts.slice(1).join("")}`
      : cleaned;
    state.rawAmount = normalized;
    e.target.value = normalized;
  });

  els.conceptInput.addEventListener("input", updateConceptCounter);
  els.numRefInput.addEventListener("input", (e) => {
    e.target.value = e.target.value.replace(/[^0-9]/g, "").slice(0, 7);
  });

  els.cobroForm.addEventListener("submit", handleCreateCobro);

  // Filtros de movimientos
  document.querySelectorAll(".filter-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      state.activeFilter = tab.dataset.filter;
      document.querySelectorAll(".filter-tab").forEach((t) => {
        t.className = "filter-tab px-2.5 py-1 rounded-md text-slate-600 hover:text-slate-900";
      });
      tab.className = "filter-tab px-2.5 py-1 rounded-md bg-white text-slate-900 shadow-xs";
      renderLedger();
    });
  });

  els.refreshLedgerBtn.addEventListener("click", loadResumen);

  els.ledgerTableBody.addEventListener("click", (e) => {
    const btn = e.target.closest(".open-order-btn");
    if (!btn) return;
    const orderId = btn.dataset.openOrder;
    const cobro = state.cobros.find((c) => c.id === orderId);
    if (cobro) openCheckoutModal(cobro);
  });

  // Botones del modal
  els.closeModalBtn.addEventListener("click", closeCheckoutModal);

  els.newCobroBtn.addEventListener("click", () => {
    closeCheckoutModal();
    state.rawAmount = "";
    syncAmountInput();
    els.numRefInput.value = "";
  });

  els.printReceiptBtn.addEventListener("click", () => window.print());

  els.copyQrStringBtn.addEventListener("click", () => {
    if (!state.activeCobro) return;
    copyToClipboard(state.activeCobro.qr_string, "Cadena qrString copiada al portapapeles.");
  });

  els.createPaymentLinkBtn.addEventListener("click", async () => {
    if (!state.activeCobro) return;
    if (state.activeCobro.payment_link_url) {
      copyToClipboard(state.activeCobro.payment_link_url, "Link de Pago copiado al portapapeles.");
      return;
    }

    els.createPaymentLinkBtn.disabled = true;
    els.paymentLinkBtnLabel.textContent = "Generando...";
    try {
      const res = await fetch(`/api/cobros/${state.activeCobro.id}/payment-link`, {
        method: "POST",
      });
      const data = await res.json();
      if (!res.ok) {
        showModalFeedback(data.detail || "No se pudo generar el Link de Pago.", true);
        return;
      }
      state.activeCobro.payment_link_id = data.payment_link_id;
      state.activeCobro.payment_link_url = data.payment_link_url;
      els.paymentLinkBtnLabel.textContent = "Copiar Link de Pago";
      copyToClipboard(data.payment_link_url, "Link de Pago generado y copiado.");
    } catch (_) {
      showModalFeedback("Error al generar Link de Pago.", true);
    } finally {
      els.createPaymentLinkBtn.disabled = false;
    }
  });

  els.manualSyncBtn.addEventListener("click", async () => {
    if (!state.activeCobro) return;
    els.manualSyncBtn.disabled = true;
    try {
      const res = await fetch(`/api/cobros/${state.activeCobro.id}/sync`, {
        method: "POST",
      });
      const data = await res.json();
      if (!res.ok) {
        showModalFeedback(data.detail || "No se pudo consultar pey.", true);
        return;
      }
      if (data.status === "PAGADO") {
        showPaidReceipt({ ...state.activeCobro, ...data }, true);
      } else {
        showModalFeedback("El cobro aún aparece como pendiente en pey.");
      }
    } catch (_) {
      showModalFeedback("Error al consultar estatus en pey.", true);
    } finally {
      els.manualSyncBtn.disabled = false;
    }
  });

  // Toggle de sonido
  els.soundToggleBtn.addEventListener("click", () => {
    state.soundEnabled = !state.soundEnabled;
    els.soundIconOn.classList.toggle("hidden", !state.soundEnabled);
    els.soundIconOff.classList.toggle("hidden", state.soundEnabled);
    els.soundLabel.textContent = state.soundEnabled ? "Sonido activo" : "Silenciado";
  });

  // Inicialización
  updateConceptCounter();
  loadPublicConfig();
  loadResumen();
})();
