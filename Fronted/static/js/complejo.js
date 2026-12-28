/* ==========================================================================
   COMPLEJO.JS — Lógica interactiva de la Vista del Jugador
   - Multi-tenant dinámico (/c/<slug>)
   - Filtro F5 / F7 / F11 y strip de días
   - Grilla responsiva (tabla desktop + cards móvil)
   - Temporizador regresivo en vivo de 20 minutos
   - Modal de reserva rápida validado (Nombre, Teléfono, Gmail, DNI)
   - Flujo Mercado Pago (50% seña) vs Efectivo (abre chat directo)
   - Widget de chat en vivo vinculado a cada reserva
   ========================================================================== */

(function () {
  'use strict';

  const HOLD_DURATION_MS = 20 * 60 * 1000;
  const { AppStore, ThemeEngine, UI } = window;

  const state = {
    slug: AppStore.getQuerySlug(),
    selectedDate: AppStore.isoDateOffset(0),
    selectedType: 'ALL',
    pendingSlot: null,       // { courtId, date, hour, total, deposit }
    lastMpBookingId: null,
    activeBookingId: null,   // reserva vinculada al widget de chat / banner
    countdownTimerId: null
  };

  // --- Referencias DOM ---
  const els = {
    topbarBrandName: document.getElementById('topbarBrandName'),
    tenantSwitcher: document.getElementById('tenantSwitcher'),
    themeToggle: document.getElementById('playerThemeToggle'),
    goToAdminLink: document.getElementById('goToAdminLink'),
    venueLogo: document.getElementById('venueLogo'),
    venueSlugPill: document.getElementById('venueSlugPill'),
    venueName: document.getElementById('venueName'),
    venueAddress: document.getElementById('venueAddress'),
    venueHours: document.getElementById('venueHours'),
    venueAmenities: document.getElementById('venueAmenities'),
    footerVenueInfo: document.getElementById('footerVenueInfo'),
    activeHoldBanner: document.getElementById('activeHoldBanner'),
    activeHoldCountdown: document.getElementById('activeHoldCountdown'),
    activeHoldTitle: document.getElementById('activeHoldTitle'),
    activeHoldDesc: document.getElementById('activeHoldDesc'),
    activeHoldChatBtn: document.getElementById('activeHoldChatBtn'),
    activeHoldCancelBtn: document.getElementById('activeHoldCancelBtn'),
    courtTypeSelector: document.getElementById('courtTypeSelector'),
    dateStrip: document.getElementById('dateStrip'),
    blockedDayAlert: document.getElementById('blockedDayAlert'),
    scheduleSection: document.getElementById('scheduleSection'),
    scheduleHeading: document.getElementById('scheduleHeading'),
    pricingRuleBadge: document.getElementById('pricingRuleBadge'),
    desktopHead: document.getElementById('desktopScheduleHead'),
    desktopBody: document.getElementById('desktopScheduleBody'),
    mobileList: document.getElementById('mobileScheduleList'),
    // Booking modal
    bookingForm: document.getElementById('bookingForm'),
    bookingSummaryBox: document.getElementById('bookingSummaryBox'),
    paymentBreakdown: document.getElementById('paymentBreakdown'),
    bookingSubmitBtn: document.getElementById('bookingSubmitBtn'),
    playerName: document.getElementById('playerName'),
    playerPhone: document.getElementById('playerPhone'),
    playerEmail: document.getElementById('playerEmail'),
    playerDni: document.getElementById('playerDni'),
    // MP modal
    mpCheckoutBody: document.getElementById('mpCheckoutBody'),
    mpHoldOnlyBtn: document.getElementById('mpHoldOnlyBtn'),
    mpConfirmPayBtn: document.getElementById('mpConfirmPayBtn'),
    // Chat
    chatFab: document.getElementById('chatFab'),
    chatFabBadge: document.getElementById('chatFabBadge'),
    chatWidget: document.getElementById('chatWidget'),
    chatCloseBtn: document.getElementById('chatCloseBtn'),
    chatVenueLogo: document.getElementById('chatVenueLogo'),
    chatVenueName: document.getElementById('chatVenueName'),
    chatBookingBar: document.getElementById('chatBookingBar'),
    chatMessages: document.getElementById('chatMessages'),
    chatForm: document.getElementById('chatForm'),
    chatInput: document.getElementById('chatInput')
  };

  function getTenant() {
    return AppStore.getTenant(state.slug);
  }

  function init() {
    const tenant = getTenant();
    state.slug = tenant.slug;

    // Si hay una reserva pendiente con chat previo, la vinculamos inicialmente
    const myLastKey = `last_booking_${state.slug}`;
    const storedLast = localStorage.getItem(myLastKey);
    if (storedLast && tenant.bookings.some((b) => b.id === storedLast)) {
      state.activeBookingId = storedLast;
    } else {
      const pending = tenant.bookings.find((b) => b.status === 'pending');
      state.activeBookingId = pending ? pending.id : (Object.keys(tenant.chats)[0] || null);
    }

    ThemeEngine.applyTenantTheme(tenant.branding);
    updateThemeIcon(tenant.branding.mode);

    UI.populateTenantSwitcher(els.tenantSwitcher, state.slug, (newSlug) => {
      window.location.search = `?slug=${encodeURIComponent(newSlug)}`;
    });

    bindEvents();
    renderAll();
    startLiveCountdownLoop();
  }

  function updateThemeIcon(mode) {
    els.themeToggle.innerHTML = UI.icon(mode === 'dark' ? 'sun' : 'moon');
  }

  function renderAll() {
    AppStore.purgeExpiredHolds(state.slug);
    const tenant = getTenant();
    document.title = `${tenant.name} · Reservar Cancha`;
    els.topbarBrandName.textContent = tenant.name;
    els.goToAdminLink.href = `./admin.html?slug=${encodeURIComponent(tenant.slug)}`;

    // Hero
    els.venueLogo.src = tenant.logo;
    els.venueLogo.alt = `Logo de ${tenant.name}`;
    els.venueSlugPill.textContent = `/c/${tenant.slug}`;
    els.venueName.textContent = tenant.name;
    els.venueAddress.innerHTML = `${UI.icon('mapPin')} ${UI.escapeHtml(tenant.address)}`;
    els.venueHours.innerHTML = `${UI.icon('clock')} ${UI.formatHour(tenant.schedule.openHour)} a ${UI.formatHour(tenant.schedule.closeHour)} hs`;
    els.venueAmenities.innerHTML = tenant.services
      .map((s) => `<span class="amenity-pill">${UI.escapeHtml(s)}</span>`)
      .join('');
    els.footerVenueInfo.textContent = `${tenant.name} · ${tenant.phone} · Seña ${tenant.pricing.depositPct}%`;

    // Chat header
    els.chatVenueLogo.src = tenant.logo;
    els.chatVenueName.textContent = tenant.name;

    renderCourtTypeSelector(tenant);
    renderDateStrip(tenant);
    renderSchedule(tenant);
    renderActiveHoldBanner(tenant);
    renderChat();
  }

  function renderCourtTypeSelector(tenant) {
    const counts = {
      ALL: tenant.courts.length,
      F5: tenant.courts.filter((c) => c.type === 'F5').length,
      F7: tenant.courts.filter((c) => c.type === 'F7').length,
      F11: tenant.courts.filter((c) => c.type === 'F11').length
    };

    const options = [
      { key: 'ALL', label: 'Todas' },
      { key: 'F5', label: 'Fútbol 5' },
      { key: 'F7', label: 'Fútbol 7' },
      { key: 'F11', label: 'Fútbol 11' }
    ].filter((o) => o.key === 'ALL' || counts[o.key] > 0);

    els.courtTypeSelector.innerHTML = options.map((opt) => `
      <button class="type-pill ${state.selectedType === opt.key ? 'is-active' : ''}"
              role="tab"
              aria-selected="${state.selectedType === opt.key}"
              data-type-filter="${opt.key}"
              type="button">
        ${opt.label}
        <span class="type-pill__count">${counts[opt.key]}</span>
      </button>
    `).join('');
  }

  function renderDateStrip(tenant) {
    const blockedSet = new Set(tenant.blockedDays.map((d) => d.date));
    let html = '';
    for (let i = 0; i < 7; i++) {
      const dateStr = AppStore.isoDateOffset(i);
      const parts = UI.formatDateParts(dateStr);
      const isBlocked = blockedSet.has(dateStr);
      const isActive = dateStr === state.selectedDate;
      const dayLabel = i === 0 ? 'Hoy' : i === 1 ? 'Mañ' : parts.weekday;

      html += `
        <button class="date-chip ${isActive ? 'is-active' : ''} ${isBlocked ? 'is-blocked' : ''}"
                type="button"
                role="listitem"
                data-date="${dateStr}">
          <div class="date-chip__weekday">${dayLabel}</div>
          <div class="date-chip__day tabular">${parts.day}</div>
          <div class="date-chip__month">${parts.month}</div>
          ${isBlocked
            ? '<div class="date-chip__tag" style="color:var(--color-danger-text);">Cerrado</div>'
            : (parts.isWeekend ? `<div class="date-chip__tag">+${tenant.pricing.weekendSurchargePct}%</div>` : '')}
        </button>
      `;
    }
    els.dateStrip.innerHTML = html;
  }

  function renderSchedule(tenant) {
    const dateParts = UI.formatDateParts(state.selectedDate);
    els.scheduleHeading.textContent = `Turnos · ${dateParts.full}`;

    const ruleText = [];
    if (tenant.pricing.nightSurchargePct > 0) {
      ruleText.push(`Nocturno +${tenant.pricing.nightSurchargePct}% desde ${UI.formatHour(tenant.pricing.nightCutoffHour)}`);
    }
    if (dateParts.isWeekend && tenant.pricing.weekendSurchargePct > 0) {
      ruleText.push(`Finde +${tenant.pricing.weekendSurchargePct}%`);
    }
    els.pricingRuleBadge.textContent = ruleText.join(' · ') || 'Tarifa estándar';

    const blockedDay = tenant.blockedDays.find((d) => d.date === state.selectedDate);
    if (blockedDay) {
      els.blockedDayAlert.classList.remove('hidden');
      els.scheduleSection.classList.add('hidden');
      els.blockedDayAlert.innerHTML = `
        <div style="font-size:1.6rem; margin-bottom:0.4rem;">🚫</div>
        <h3 style="color:var(--text-primary); font-weight:800;">Complejo cerrado el ${UI.escapeHtml(dateParts.full)}</h3>
        <p style="margin-top:0.3rem;">Motivo: <strong>${UI.escapeHtml(blockedDay.reason)}</strong>. Elegí otro día en el calendario superior.</p>
      `;
      return;
    }

    els.blockedDayAlert.classList.add('hidden');
    els.scheduleSection.classList.remove('hidden');

    const courts = tenant.courts.filter((c) => state.selectedType === 'ALL' || c.type === state.selectedType);
    const hours = [];
    for (let h = tenant.schedule.openHour; h < tenant.schedule.closeHour; h++) {
      hours.push(h);
    }

    // Desktop header
    els.desktopHead.innerHTML = `
      <tr>
        <th class="schedule-grid__time-col">Hora</th>
        ${courts.map((c) => `
          <th>
            <div class="court-col-header__top">
              <span class="court-col-header__name">${UI.escapeHtml(c.name)}</span>
              <span class="badge badge--brand">${c.type}</span>
            </div>
            <div class="court-col-header__meta">${UI.escapeHtml(c.surface)}${c.roofed ? ' · Techada' : ''}</div>
          </th>
        `).join('')}
      </tr>
    `;

    // Desktop rows
    els.desktopBody.innerHTML = hours.map((hour) => {
      const isNight = hour >= tenant.pricing.nightCutoffHour;
      return `
        <tr>
          <th class="schedule-grid__time-col" scope="row">
            <span class="time-label">${UI.formatHour(hour)}</span>
            ${isNight ? '<span class="time-label__sub">Noct.</span>' : ''}
          </th>
          ${courts.map((court) => `<td>${renderSlotButton(tenant, court, state.selectedDate, hour, false)}</td>`).join('')}
        </tr>
      `;
    }).join('');

    // Mobile cards grouped by court
    els.mobileList.innerHTML = courts.map((court) => `
      <div class="mobile-court-group">
        <div class="mobile-court-group__head">
          <div>
            <strong style="font-size:0.98rem;">${UI.escapeHtml(court.name)}</strong>
            <div style="font-size:0.76rem; color:var(--text-muted);">${UI.escapeHtml(court.surface)}${court.roofed ? ' · Techada' : ''}</div>
          </div>
          <span class="badge badge--brand">${court.type}</span>
        </div>
        <div class="mobile-slots-grid">
          ${hours.map((hour) => renderSlotButton(tenant, court, state.selectedDate, hour, true)).join('')}
        </div>
      </div>
    `).join('');
  }

  function renderSlotButton(tenant, court, dateStr, hour, isMobile) {
    const booking = tenant.bookings.find(
      (b) => b.courtId === court.id && b.date === dateStr && b.hour === hour
    );
    const { total, isNight } = AppStore.computeSlotPrice(tenant, court.type, dateStr, hour);
    const hourLabel = isMobile ? `<span class="tabular" style="font-weight:800; font-size:0.86rem;">${UI.formatHour(hour)}</span>` : '';

    if (!booking) {
      return `
        <button class="slot-btn slot-btn--available"
                type="button"
                data-slot-action="book"
                data-court-id="${court.id}"
                data-hour="${hour}"
                aria-label="Reservar ${UI.escapeHtml(court.name)} a las ${UI.formatHour(hour)} por ${UI.formatARS(total)}">
          <div class="slot-btn__top">
            ${isMobile ? hourLabel : `<span class="slot-btn__status">Disponible</span>`}
            ${isNight && !isMobile ? '<span style="font-size:0.65rem; color:var(--color-warning); font-weight:700;">🌙</span>' : ''}
          </div>
          <div class="slot-btn__price tabular">${UI.formatARS(total)}</div>
          <div class="slot-btn__meta">
            <span>${isMobile ? 'Libre' : 'Reservar →'}</span>
          </div>
        </button>
      `;
    }

    if (booking.status === 'pending') {
      const remaining = (booking.holdExpiresAt || Date.now()) - Date.now();
      const isMine = booking.id === state.activeBookingId;
      return `
        <button class="slot-btn slot-btn--pending"
                type="button"
                data-slot-action="${isMine ? 'open-chat' : 'info-pending'}"
                data-booking-id="${booking.id}">
          <div class="slot-btn__top">
            ${isMobile ? hourLabel : `<span class="slot-btn__status"><span class="pulse-dot"></span>En espera</span>`}
            <span class="slot-btn__timer" data-countdown-expires="${booking.holdExpiresAt || ''}">${UI.formatCountdown(remaining)}</span>
          </div>
          <div class="slot-btn__meta">
            <span>${isMine ? 'Tu reserva · Chat' : '20 min retención'}</span>
          </div>
        </button>
      `;
    }

    if (booking.status === 'confirmed') {
      return `
        <div class="slot-btn slot-btn--confirmed" aria-label="Confirmado">
          <div class="slot-btn__top">
            ${isMobile ? hourLabel : `<span class="slot-btn__status">${UI.icon('check')} Confirmado</span>`}
          </div>
          <div class="slot-btn__meta">
            <span>${isMobile ? 'Confirmado' : 'Ocupado'}</span>
          </div>
        </div>
      `;
    }

    if (booking.status === 'fixed') {
      return `
        <div class="slot-btn slot-btn--fixed" aria-label="Turno fijo semanal">
          <div class="slot-btn__top">
            ${isMobile ? hourLabel : `<span class="slot-btn__status">${UI.icon('repeat')} Turno Fijo</span>`}
          </div>
          <div class="slot-btn__meta">
            <span>${isMobile ? 'Fijo' : 'Semanal'}</span>
          </div>
        </div>
      `;
    }

    return `
      <div class="slot-btn slot-btn--blocked" aria-label="Bloqueado">
        <div class="slot-btn__top">
          ${isMobile ? hourLabel : `<span class="slot-btn__status">${UI.icon('ban')} Bloqueado</span>`}
        </div>
        <div class="slot-btn__meta">
          <span>No disponible</span>
        </div>
      </div>
    `;
  }

  // --- Banner superior cuando hay una reserva temporal retenida ---
  function renderActiveHoldBanner(tenant) {
    const booking = tenant.bookings.find(
      (b) => b.id === state.activeBookingId && b.status === 'pending'
    );
    if (!booking) {
      els.activeHoldBanner.classList.add('hidden');
      return;
    }

    const court = tenant.courts.find((c) => c.id === booking.courtId);
    const remaining = (booking.holdExpiresAt || Date.now()) - Date.now();
    els.activeHoldBanner.classList.remove('hidden');
    els.activeHoldCountdown.textContent = UI.formatCountdown(remaining);
    els.activeHoldCountdown.setAttribute('data-countdown-expires', booking.holdExpiresAt || '');
    els.activeHoldTitle.textContent = `Reserva ${booking.id} en espera (${booking.paymentMethod === 'cash' ? 'Efectivo' : 'Mercado Pago'})`;
    els.activeHoldDesc.textContent = `${court ? court.name : 'Cancha'} · ${UI.formatDateParts(booking.date).full} ${UI.formatHour(booking.hour)} · Seña 50%: ${UI.formatARS(booking.depositAmount)}`;
  }

  // --- Loop de temporizador regresivo en vivo (1 seg) ---
  function startLiveCountdownLoop() {
    if (state.countdownTimerId) clearInterval(state.countdownTimerId);
    state.countdownTimerId = setInterval(() => {
      const nodes = document.querySelectorAll('[data-countdown-expires]');
      let anyExpired = false;
      const now = Date.now();

      nodes.forEach((node) => {
        const exp = Number(node.getAttribute('data-countdown-expires'));
        if (!exp) return;
        const diff = exp - now;
        if (diff <= 0) {
          anyExpired = true;
          node.textContent = '00:00';
        } else {
          node.textContent = UI.formatCountdown(diff);
        }
      });

      if (anyExpired) {
        const released = AppStore.purgeExpiredHolds(state.slug);
        if (released > 0) {
          UI.toast('Reserva temporal liberada', 'Venció el plazo de 20 minutos y el horario volvió a estar disponible.', 'warning');
          renderAll();
        }
      }
    }, 1000);
  }

  // --- Apertura del modal de reserva rápida ---
  function openBookingModal(courtId, hour) {
    const tenant = getTenant();
    const court = tenant.courts.find((c) => c.id === courtId);
    if (!court) return;

    const price = AppStore.computeSlotPrice(tenant, court.type, state.selectedDate, hour);
    const dateParts = UI.formatDateParts(state.selectedDate);
    state.pendingSlot = {
      courtId,
      courtName: court.name,
      courtType: court.type,
      date: state.selectedDate,
      hour,
      total: price.total,
      deposit: price.deposit,
      isNight: price.isNight,
      isWeekend: price.isWeekend
    };

    els.bookingSummaryBox.innerHTML = `
      <div class="booking-summary__row">
        <span style="color:var(--text-secondary);">Complejo / Cancha</span>
        <strong>${UI.escapeHtml(tenant.name)} · ${UI.escapeHtml(court.name)} (${court.type})</strong>
      </div>
      <div class="booking-summary__row">
        <span style="color:var(--text-secondary);">Fecha y horario</span>
        <strong>${dateParts.full} · ${UI.formatHour(hour)} a ${UI.formatHour(hour + 1)} hs</strong>
      </div>
      <div class="booking-summary__row">
        <span style="color:var(--text-secondary);">Tarifa aplicada</span>
        <span>${price.isNight ? 'Horario nocturno' : 'Horario estándar'}${price.isWeekend ? ' · Fin de semana' : ''}</span>
      </div>
      <div class="booking-summary__price-box">
        <span style="font-weight:700;">Total del turno</span>
        <strong class="tabular" style="font-size:1.15rem; color:var(--brand-primary);">${UI.formatARS(price.total)}</strong>
      </div>
    `;

    clearFormErrors();
    updatePaymentUI('mercadopago');
    UI.openModal('bookingModal');
  }

  function clearFormErrors() {
    ['playerName', 'playerPhone', 'playerEmail', 'playerDni'].forEach((id) => {
      document.getElementById(id).classList.remove('is-invalid');
      document.getElementById(`err-${id}`).textContent = '';
    });
  }

  function updatePaymentUI(method) {
    if (!state.pendingSlot) return;
    const { total, deposit } = state.pendingSlot;
    const remaining = total - deposit;
    const tenant = getTenant();

    document.querySelectorAll('[data-pay-card]').forEach((card) => {
      const isSelected = card.getAttribute('data-pay-card') === method;
      card.classList.toggle('is-selected', isSelected);
      card.querySelector('input[type="radio"]').checked = isSelected;
    });

    if (method === 'mercadopago') {
      els.paymentBreakdown.className = 'payment-breakdown payment-breakdown--mp';
      els.paymentBreakdown.innerHTML = `
        <div class="booking-summary__row">
          <span>Seña obligatoria (${tenant.pricing.depositPct}%) ahora</span>
          <strong class="tabular">${UI.formatARS(deposit)}</strong>
        </div>
        <div class="booking-summary__row">
          <span style="color:var(--text-muted);">Saldo restante en la cancha</span>
          <span class="tabular">${UI.formatARS(remaining)}</span>
        </div>
        <div class="payment-breakdown__highlight">
          <span>Total a pagar en Mercado Pago</span>
          <span class="tabular" style="color:var(--color-mp);">${UI.formatARS(deposit)}</span>
        </div>
      `;
      els.bookingSubmitBtn.className = 'btn btn--mp';
      els.bookingSubmitBtn.textContent = `Ir a Mercado Pago · ${UI.formatARS(deposit)}`;
    } else {
      els.paymentBreakdown.className = 'payment-breakdown';
      els.paymentBreakdown.innerHTML = `
        <div class="booking-summary__row">
          <span>Seña estimada (${tenant.pricing.depositPct}%)</span>
          <strong class="tabular">${UI.formatARS(deposit)}</strong>
        </div>
        <div class="booking-summary__row">
          <span style="color:var(--text-muted);">Modalidad de pago</span>
          <strong>A acordar con el dueño por chat</strong>
        </div>
        <p style="font-size:0.78rem; color:var(--text-secondary); margin-top:0.2rem;">
          Al enviar la solicitud, abriremos el <strong>chat en vivo</strong> automáticamente para coordinar si dejás la seña antes o al llegar al predio.
        </p>
      `;
      els.bookingSubmitBtn.className = 'btn btn--primary';
      els.bookingSubmitBtn.textContent = 'Solicitar turno y abrir chat';
    }
  }

  function validateBookingForm() {
    const checks = [
      { id: 'playerName', fn: UI.Validators.name },
      { id: 'playerPhone', fn: UI.Validators.phone },
      { id: 'playerEmail', fn: UI.Validators.email },
      { id: 'playerDni', fn: UI.Validators.dni }
    ];
    let valid = true;
    checks.forEach(({ id, fn }) => {
      const input = document.getElementById(id);
      const err = fn(input.value);
      document.getElementById(`err-${id}`).textContent = err;
      input.classList.toggle('is-invalid', Boolean(err));
      if (err) valid = false;
    });
    return valid;
  }

  function createBookingRecord(method) {
    const slot = state.pendingSlot;
    const bookingId = 'RES-' + Math.floor(4000 + Math.random() * 5999);
    const player = {
      name: els.playerName.value.trim(),
      phone: els.playerPhone.value.trim(),
      email: els.playerEmail.value.trim(),
      dni: els.playerDni.value.replace(/\D/g, '')
    };

    const newBooking = {
      id: bookingId,
      courtId: slot.courtId,
      date: slot.date,
      hour: slot.hour,
      status: 'pending',
      player,
      paymentMethod: method,
      totalPrice: slot.total,
      depositAmount: slot.deposit,
      depositPaid: false,
      holdExpiresAt: Date.now() + HOLD_DURATION_MS,
      createdAt: Date.now()
    };

    AppStore.updateTenant(state.slug, (tenant) => {
      tenant.bookings.push(newBooking);

      const sysMsg = method === 'cash'
        ? `Solicitud en efectivo creada (${bookingId}). Turno retenido por 20 minutos mientras coordinás la seña con el dueño.`
        : `Reserva ${bookingId} iniciada con Mercado Pago. Esperando acreditación del 50% (${UI.formatARS(slot.deposit)}).`;

      const messages = [{ sender: 'system', text: sysMsg, time: AppStore.formatTimeNow() }];

      if (method === 'cash') {
        messages.push({
          sender: 'player',
          text: `Hola! Reservé ${slot.courtName} (${slot.courtType}) el ${UI.formatDateParts(slot.date).full} a las ${UI.formatHour(slot.hour)} hs en efectivo. ¿Puedo dejar la seña al llegar o prefieren antes?`,
          time: AppStore.formatTimeNow()
        });
      }

      tenant.chats[bookingId] = {
        bookingId,
        tag: method === 'cash' ? 'pending_cash' : 'pending_mp',
        unreadByOwner: 1,
        unreadByPlayer: 0,
        messages
      };
    });

    state.activeBookingId = bookingId;
    localStorage.setItem(`last_booking_${state.slug}`, bookingId);
    return newBooking;
  }

  function openMpCheckout(booking) {
    const slot = state.pendingSlot;
    state.lastMpBookingId = booking.id;
    els.mpCheckoutBody.innerHTML = `
      <div style="text-align:center; padding:0.5rem 0 1rem;">
        <div style="font-size:0.8rem; color:var(--text-muted);">Seña obligatoria (50%)</div>
        <div class="tabular" style="font-size:2rem; font-weight:800; color:var(--color-mp); margin:0.2rem 0;">${UI.formatARS(booking.depositAmount)}</div>
        <div style="font-size:0.84rem; color:var(--text-secondary);">Reserva <strong>${booking.id}</strong> · ${UI.escapeHtml(slot.courtName)}</div>
      </div>
      <div class="booking-summary" style="margin-bottom:0;">
        <div class="booking-summary__row"><span>Titular</span><strong>${UI.escapeHtml(booking.player.name)}</strong></div>
        <div class="booking-summary__row"><span>Gmail</span><span>${UI.escapeHtml(booking.player.email)}</span></div>
        <div class="booking-summary__row"><span>DNI</span><span class="tabular">${UI.escapeHtml(booking.player.dni)}</span></div>
        <div class="booking-summary__row"><span>Retención actual</span><strong style="color:var(--status-pending-accent);">20:00 min en curso</strong></div>
      </div>
    `;
    UI.openModal('mpCheckoutModal');
  }

  // --- Widget de Chat en Vivo ---
  function renderChat() {
    const tenant = getTenant();
    const booking = tenant.bookings.find((b) => b.id === state.activeBookingId);
    const thread = state.activeBookingId ? tenant.chats[state.activeBookingId] : null;

    // Unread badge
    const unread = thread ? (thread.unreadByPlayer || 0) : 0;
    els.chatFabBadge.textContent = unread;
    els.chatFabBadge.classList.toggle('hidden', unread === 0);

    if (!booking && !thread) {
      els.chatBookingBar.innerHTML = `
        <span>Consultas generales a ${UI.escapeHtml(tenant.name)}</span>
        <span class="badge badge--neutral">Sin reserva activa</span>
      `;
      els.chatMessages.innerHTML = `
        <div class="chat-bubble chat-bubble--system">
          Seleccioná un turno disponible para vincular el chat a tu reserva o hacé una consulta rápida abajo.
        </div>
      `;
      return;
    }

    const court = booking ? tenant.courts.find((c) => c.id === booking.courtId) : null;
    const statusMap = {
      pending: '<span class="badge badge--pending">En espera</span>',
      confirmed: '<span class="badge badge--confirmed">Confirmado</span>',
      fixed: '<span class="badge badge--fixed">Turno Fijo</span>'
    };

    els.chatBookingBar.innerHTML = booking
      ? `<div><strong>${booking.id}</strong> · ${court ? UI.escapeHtml(court.name) : ''} ${UI.formatHour(booking.hour)}hs</div>${statusMap[booking.status] || ''}`
      : `<span>Conversación ${UI.escapeHtml(state.activeBookingId)}</span>`;

    const messages = thread ? thread.messages : [];
    els.chatMessages.innerHTML = messages.map((m) => `
      <div class="chat-bubble chat-bubble--${m.sender}">
        ${UI.escapeHtml(m.text)}
        ${m.time ? `<span class="chat-bubble__time">${UI.escapeHtml(m.time)}</span>` : ''}
      </div>
    `).join('');

    els.chatMessages.scrollTop = els.chatMessages.scrollHeight;
  }

  function openChatWidget() {
    els.chatWidget.classList.add('is-open');
    els.chatFab.classList.add('hidden');
    if (state.activeBookingId) {
      AppStore.updateTenant(state.slug, (tenant) => {
        if (tenant.chats[state.activeBookingId]) {
          tenant.chats[state.activeBookingId].unreadByPlayer = 0;
        }
      });
    }
    renderChat();
    setTimeout(() => els.chatInput.focus(), 180);
  }

  function closeChatWidget() {
    els.chatWidget.classList.remove('is-open');
    els.chatFab.classList.remove('hidden');
  }

  function sendPlayerMessage(text) {
    const clean = text.trim();
    if (!clean) return;

    AppStore.updateTenant(state.slug, (tenant) => {
      if (!state.activeBookingId) {
        const genId = 'GEN-' + Math.floor(100 + Math.random() * 899);
        state.activeBookingId = genId;
        tenant.chats[genId] = {
          bookingId: genId,
          tag: 'general',
          unreadByOwner: 0,
          unreadByPlayer: 0,
          messages: [
            { sender: 'system', text: 'Consulta general enviada al dueño del complejo.', time: AppStore.formatTimeNow() }
          ]
        };
      }
      if (!tenant.chats[state.activeBookingId]) {
        tenant.chats[state.activeBookingId] = {
          bookingId: state.activeBookingId,
          tag: 'pending_cash',
          unreadByOwner: 0,
          unreadByPlayer: 0,
          messages: []
        };
      }
      const thread = tenant.chats[state.activeBookingId];
      thread.messages.push({ sender: 'player', text: clean, time: AppStore.formatTimeNow() });
      thread.unreadByOwner = (thread.unreadByOwner || 0) + 1;
      if (/reprogramar/i.test(clean)) thread.tag = 'reschedule';
      if (/cancel/i.test(clean)) thread.tag = 'cancellation';
    });

    els.chatInput.value = '';
    renderChat();
  }

  // --- Eventos ---
  function bindEvents() {
    els.themeToggle.addEventListener('click', () => {
      const next = ThemeEngine.toggleThemeMode();
      updateThemeIcon(next);
    });

    els.courtTypeSelector.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-type-filter]');
      if (!btn) return;
      state.selectedType = btn.getAttribute('data-type-filter');
      renderCourtTypeSelector(getTenant());
      renderSchedule(getTenant());
    });

    els.dateStrip.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-date]');
      if (!btn) return;
      state.selectedDate = btn.getAttribute('data-date');
      renderDateStrip(getTenant());
      renderSchedule(getTenant());
    });

    // Delegación para ambas grillas (desktop & mobile)
    const handleSlotClick = (e) => {
      const btn = e.target.closest('[data-slot-action]');
      if (!btn) return;
      const action = btn.getAttribute('data-slot-action');
      if (action === 'book') {
        openBookingModal(btn.getAttribute('data-court-id'), Number(btn.getAttribute('data-hour')));
      } else if (action === 'open-chat') {
        openChatWidget();
      } else if (action === 'info-pending') {
        UI.toast('Turno en espera', 'Otro jugador está completando su seña. Si no confirma en 20 min se libera automáticamente.', 'warning');
      }
    };
    els.desktopBody.addEventListener('click', handleSlotClick);
    els.mobileList.addEventListener('click', handleSlotClick);

    // Banner de reserva retenida
    els.activeHoldChatBtn.addEventListener('click', openChatWidget);
    els.activeHoldCancelBtn.addEventListener('click', () => {
      if (!state.activeBookingId) return;
      AppStore.updateTenant(state.slug, (tenant) => {
        tenant.bookings = tenant.bookings.filter((b) => b.id !== state.activeBookingId);
      });
      state.activeBookingId = null;
      localStorage.removeItem(`last_booking_${state.slug}`);
      UI.toast('Turno liberado', 'El horario vuelve a estar disponible para otros jugadores.', 'info');
      renderAll();
    });

    // Cerrar modales
    document.querySelectorAll('[data-close-modal]').forEach((btn) => {
      btn.addEventListener('click', () => UI.closeModal(btn.getAttribute('data-close-modal')));
    });

    // Radio selector de pago
    document.querySelectorAll('[data-pay-card]').forEach((card) => {
      card.addEventListener('click', () => {
        updatePaymentUI(card.getAttribute('data-pay-card'));
      });
    });

    // Validación en vivo al escribir
    ['playerName', 'playerPhone', 'playerEmail', 'playerDni'].forEach((id) => {
      const input = document.getElementById(id);
      input.addEventListener('input', () => {
        if (input.classList.contains('is-invalid')) {
          const key = id.replace('player', '').toLowerCase();
          const err = UI.Validators[key](input.value);
          document.getElementById(`err-${id}`).textContent = err;
          input.classList.toggle('is-invalid', Boolean(err));
        }
      });
    });

    // Submit reserva rápida
    els.bookingForm.addEventListener('submit', (e) => {
      e.preventDefault();
      if (!validateBookingForm()) {
        UI.toast('Revisá tus datos', 'Hay campos obligatorios incompletos o inválidos.', 'danger');
        return;
      }
      const method = els.bookingForm.querySelector('input[name="paymentMethod"]:checked').value;
      const booking = createBookingRecord(method);
      UI.closeModal('bookingModal');
      renderAll();

      if (method === 'mercadopago') {
        openMpCheckout(booking);
      } else {
        UI.toast('Solicitud enviada · 20 min de espera', 'Te abrimos el chat con el dueño para coordinar la seña en efectivo.', 'success');
        openChatWidget();
      }
    });

    // Checkout simulado Mercado Pago
    els.mpHoldOnlyBtn.addEventListener('click', () => {
      UI.closeModal('mpCheckoutModal');
      UI.toast('Turno retenido por 20 minutos', 'Podés volver a pagarlo antes de que expire el contador.', 'warning');
      renderAll();
    });

    els.mpConfirmPayBtn.addEventListener('click', () => {
      const targetId = state.lastMpBookingId;
      AppStore.updateTenant(state.slug, (tenant) => {
        const b = tenant.bookings.find((item) => item.id === targetId);
        if (b) {
          b.status = 'confirmed';
          b.depositPaid = true;
          delete b.holdExpiresAt;
        }
        if (tenant.chats[targetId]) {
          tenant.chats[targetId].tag = 'confirmed';
          tenant.chats[targetId].messages.push({
            sender: 'system',
            text: `¡Pago aprobado! Seña del 50% acreditada vía Mercado Pago. Turno confirmado.`,
            time: AppStore.formatTimeNow()
          });
        }
      });
      UI.closeModal('mpCheckoutModal');
      UI.toast('¡Turno confirmado!', 'La seña del 50% fue acreditada. ¡Buen partido!', 'success');
      renderAll();
    });

    // Chat events
    els.chatFab.addEventListener('click', openChatWidget);
    els.chatCloseBtn.addEventListener('click', closeChatWidget);

    els.chatForm.addEventListener('submit', (e) => {
      e.preventDefault();
      sendPlayerMessage(els.chatInput.value);
    });

    document.querySelectorAll('[data-quick-msg]').forEach((chip) => {
      chip.addEventListener('click', () => {
        sendPlayerMessage(chip.getAttribute('data-quick-msg'));
      });
    });

    // Sincronizar si el Admin hace cambios en otra pestaña
    window.addEventListener('storage', () => {
      const updated = getTenant();
      ThemeEngine.applyTenantTheme(updated.branding);
      renderAll();
    });
  }

  init();
})();
