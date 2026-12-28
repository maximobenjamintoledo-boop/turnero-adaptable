/* ==========================================================================
   ADMIN.JS — Panel de Gestión para Dueños de Complejos
   - Dashboard KPI + Calendario Diario y Semanal
   - Acciones sobre reservas (confirmar, bloquear, liberar, ir al chat)
   - Bandeja de Chat integrada (aprobar/rechazar seña en efectivo, reprogramar)
   - Turnos fijos semanales con regla visible de cancelación 48 horas
   - Configuración White-Label con subida de logo, paletas y Preview en vivo
   ========================================================================== */

(function () {
  'use strict';

  const { AppStore, ThemeEngine, UI } = window;

  const state = {
    slug: AppStore.getQuerySlug(),
    section: 'dashboard',
    calView: 'daily',
    selectedDate: AppStore.isoDateOffset(0),
    chatFilter: 'all',
    chatSearch: '',
    activeThreadId: null,
    draftLogo: null,
    draftMode: 'light'
  };

  const els = {
    switcher: document.getElementById('adminTenantSwitcher'),
    themeToggle: document.getElementById('adminThemeToggle'),
    viewPublicBtn: document.getElementById('viewPublicBtn'),
    sidebarPublicLink: document.getElementById('sidebarPublicLink'),
    sidebarLogo: document.getElementById('sidebarLogo'),
    sidebarVenueName: document.getElementById('sidebarVenueName'),
    sidebarChatBadge: document.getElementById('sidebarChatBadge'),
    kpiGrid: document.getElementById('kpiGrid'),
    adminDatePicker: document.getElementById('adminDatePicker'),
    adminCalendarContainer: document.getElementById('adminCalendarContainer'),
    // Chat Inbox
    inboxLayout: document.getElementById('inboxLayout'),
    inboxSearch: document.getElementById('inboxSearch'),
    inboxThreadsList: document.getElementById('inboxThreadsList'),
    inboxChatPane: document.getElementById('inboxChatPane'),
    // Fixed turns
    fixedTurnsBody: document.getElementById('fixedTurnsBody'),
    // Settings
    cfgLogoPreview: document.getElementById('cfgLogoPreview'),
    cfgLogoInput: document.getElementById('cfgLogoInput'),
    cfgName: document.getElementById('cfgName'),
    cfgAddress: document.getElementById('cfgAddress'),
    cfgPrimaryColor: document.getElementById('cfgPrimaryColor'),
    cfgPrimaryHex: document.getElementById('cfgPrimaryHex'),
    cfgSecondaryColor: document.getElementById('cfgSecondaryColor'),
    cfgSecondaryHex: document.getElementById('cfgSecondaryHex'),
    palettePresets: document.getElementById('palettePresets'),
    cfgOpenHour: document.getElementById('cfgOpenHour'),
    cfgCloseHour: document.getElementById('cfgCloseHour'),
    cfgPriceF5: document.getElementById('cfgPriceF5'),
    cfgPriceF7: document.getElementById('cfgPriceF7'),
    cfgPriceF11: document.getElementById('cfgPriceF11'),
    cfgNightCutoff: document.getElementById('cfgNightCutoff'),
    cfgNightPct: document.getElementById('cfgNightPct'),
    cfgWeekendPct: document.getElementById('cfgWeekendPct'),
    pricingPreviewGrid: document.getElementById('pricingPreviewGrid'),
    blockedDateInput: document.getElementById('blockedDateInput'),
    blockedReasonInput: document.getElementById('blockedReasonInput'),
    blockedDaysList: document.getElementById('blockedDaysList'),
    addBlockedDayForm: document.getElementById('addBlockedDayForm'),
    saveSettingsBtn: document.getElementById('saveSettingsBtn'),
    // Preview
    livePreviewFrame: document.getElementById('livePreviewFrame'),
    previewUrlBar: document.getElementById('previewUrlBar'),
    previewLogo: document.getElementById('previewLogo'),
    previewVenueName: document.getElementById('previewVenueName'),
    previewVenueAddress: document.getElementById('previewVenueAddress'),
    previewPriceF5: document.getElementById('previewPriceF5'),
    // Modals
    slotActionTitle: document.getElementById('slotActionTitle'),
    slotActionSubtitle: document.getElementById('slotActionSubtitle'),
    slotActionBody: document.getElementById('slotActionBody'),
    slotActionFooter: document.getElementById('slotActionFooter'),
    manualBookingForm: document.getElementById('manualBookingForm'),
    newFixedForm: document.getElementById('newFixedForm')
  };

  function getTenant() {
    return AppStore.getTenant(state.slug);
  }

  function init() {
    const tenant = getTenant();
    state.slug = tenant.slug;
    state.draftLogo = tenant.logo;
    state.draftMode = tenant.branding.mode || 'light';

    ThemeEngine.applyTenantTheme(tenant.branding);
    els.themeToggle.innerHTML = UI.icon(tenant.branding.mode === 'dark' ? 'sun' : 'moon');
    els.adminDatePicker.value = state.selectedDate;
    els.blockedDateInput.value = AppStore.isoDateOffset(3);

    UI.populateTenantSwitcher(els.switcher, state.slug, (newSlug) => {
      window.location.search = `?slug=${encodeURIComponent(newSlug)}`;
    });

    populateHourSelects();
    renderPalettePresets();
    loadSettingsForm(tenant);
    bindEvents();
    renderAll();

    // Actualiza contadores regresivos en vivo cada segundo
    setInterval(() => {
      let expired = false;
      document.querySelectorAll('[data-admin-expires]').forEach((el) => {
        const exp = Number(el.getAttribute('data-admin-expires'));
        if (!exp) return;
        const diff = exp - Date.now();
        if (diff <= 0) {
          expired = true;
          el.textContent = '00:00';
        } else {
          el.textContent = UI.formatCountdown(diff);
        }
      });
      if (expired) {
        AppStore.purgeExpiredHolds(state.slug);
        renderAll();
      }
    }, 1000);
  }

  function populateHourSelects() {
    const hourOpts = [];
    for (let h = 8; h <= 24; h++) {
      hourOpts.push(`<option value="${h}">${UI.formatHour(h)}</option>`);
    }
    els.cfgOpenHour.innerHTML = hourOpts.slice(0, 14).join('');
    els.cfgCloseHour.innerHTML = hourOpts.slice(8).join('');
    els.cfgNightCutoff.innerHTML = hourOpts.slice(8, 16).join('');
  }

  function renderAll() {
    AppStore.purgeExpiredHolds(state.slug);
    const tenant = getTenant();
    document.title = `Admin · ${tenant.name}`;

    els.sidebarLogo.src = tenant.logo;
    els.sidebarVenueName.textContent = tenant.name;
    els.viewPublicBtn.href = `./complejo.html?slug=${encodeURIComponent(tenant.slug)}`;
    els.sidebarPublicLink.href = `./complejo.html?slug=${encodeURIComponent(tenant.slug)}`;

    const totalUnread = Object.values(tenant.chats).reduce((sum, c) => sum + (c.unreadByOwner || 0), 0);
    els.sidebarChatBadge.textContent = totalUnread;
    els.sidebarChatBadge.classList.toggle('hidden', totalUnread === 0);

    renderKPIs(tenant);
    renderCalendar(tenant);
    renderInboxList(tenant);
    renderInboxThread(tenant);
    renderFixedTurns(tenant);
    renderBlockedDays(tenant);
  }

  // ==================== KPIs ====================
  function renderKPIs(tenant) {
    const todayBookings = tenant.bookings.filter((b) => b.date === state.selectedDate);
    const confirmedCount = todayBookings.filter((b) => b.status === 'confirmed' || b.status === 'fixed').length;
    const pendingCount = todayBookings.filter((b) => b.status === 'pending').length;
    const collectedDeposits = todayBookings
      .filter((b) => b.depositPaid)
      .reduce((acc, b) => acc + (b.depositAmount || 0), 0);
    const unreadChats = Object.values(tenant.chats).reduce((acc, c) => acc + (c.unreadByOwner || 0), 0);

    els.kpiGrid.innerHTML = `
      <div class="kpi-card">
        <div class="kpi-card__label"><span>Turnos confirmados</span><span>✓</span></div>
        <div class="kpi-card__value tabular">${confirmedCount}</div>
        <div class="kpi-card__meta">${UI.formatDateParts(state.selectedDate).full}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-card__label"><span>En espera (20 min)</span><span style="color:var(--status-pending-accent);">●</span></div>
        <div class="kpi-card__value tabular" style="color:var(--status-pending-accent);">${pendingCount}</div>
        <div class="kpi-card__meta">Pendientes de seña</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-card__label"><span>Señas acreditadas</span><span>$</span></div>
        <div class="kpi-card__value tabular" style="color:var(--brand-primary);">${UI.formatARS(collectedDeposits)}</div>
        <div class="kpi-card__meta">50% del día seleccionado</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-card__label"><span>Chats sin leer</span><span>💬</span></div>
        <div class="kpi-card__value tabular">${unreadChats}</div>
        <div class="kpi-card__meta">${tenant.fixedTurns.length} turnos fijos activos</div>
      </div>
    `;
  }

  // ==================== CALENDARIO DIARIO & SEMANAL ====================
  function renderCalendar(tenant) {
    if (state.calView === 'daily') {
      const hours = [];
      for (let h = tenant.schedule.openHour; h < tenant.schedule.closeHour; h++) hours.push(h);

      els.adminCalendarContainer.innerHTML = `
        <table class="admin-cal-table">
          <thead>
            <tr>
              <th style="width:82px;">Hora</th>
              ${tenant.courts.map((c) => `<th>${UI.escapeHtml(c.name)} <span class="badge badge--brand" style="margin-left:0.3rem;">${c.type}</span></th>`).join('')}
            </tr>
          </thead>
          <tbody>
            ${hours.map((h) => `
              <tr>
                <th style="font-family:var(--font-mono); font-size:0.8rem; text-align:center; background:var(--bg-surface-muted);">${UI.formatHour(h)}</th>
                ${tenant.courts.map((court) => {
                  const b = tenant.bookings.find((item) => item.courtId === court.id && item.date === state.selectedDate && item.hour === h);
                  if (!b) {
                    return `<td>
                      <button class="admin-slot admin-slot--available" type="button" data-admin-empty="${court.id}|${h}">
                        <span>Libre</span>
                        <span style="font-size:0.68rem;">+ Asignar</span>
                      </button>
                    </td>`;
                  }
                  const timer = b.status === 'pending' && b.holdExpiresAt
                    ? `<span class="tabular" data-admin-expires="${b.holdExpiresAt}" style="font-family:var(--font-mono); font-weight:700;">${UI.formatCountdown(b.holdExpiresAt - Date.now())}</span>`
                    : '';
                  const tagMap = {
                    pending: 'Espera',
                    confirmed: 'Confirmado',
                    fixed: 'Fijo',
                    blocked: 'Bloqueado'
                  };
                  return `<td>
                    <button class="admin-slot admin-slot--${b.status}" type="button" data-admin-booking="${b.id}">
                      <div style="display:flex; justify-content:space-between; gap:0.25rem; width:100%;">
                        <span style="font-weight:700;">${tagMap[b.status] || b.status}</span>
                        ${timer}
                      </div>
                      <span class="admin-slot__name">${UI.escapeHtml(b.player.name)}</span>
                    </button>
                  </td>`;
                }).join('')}
              </tr>
            `).join('')}
          </tbody>
        </table>
      `;
    } else {
      // Vista semanal: ocupación por cancha x 7 días
      const days = Array.from({ length: 7 }, (_, i) => AppStore.isoDateOffset(i));
      const totalSlotsPerDay = Math.max(1, tenant.schedule.closeHour - tenant.schedule.openHour);

      els.adminCalendarContainer.innerHTML = `
        <table class="admin-cal-table">
          <thead>
            <tr>
              <th style="width:140px;">Cancha</th>
              ${days.map((d) => {
                const p = UI.formatDateParts(d);
                return `<th>${p.weekday} ${p.day}</th>`;
              }).join('')}
            </tr>
          </thead>
          <tbody>
            ${tenant.courts.map((court) => `
              <tr>
                <th>
                  <div>${UI.escapeHtml(court.name)}</div>
                  <span class="badge badge--brand" style="margin-top:0.2rem;">${court.type}</span>
                </th>
                ${days.map((d) => {
                  const isBlockedDay = tenant.blockedDays.some((bd) => bd.date === d);
                  if (isBlockedDay) {
                    return `<td><div class="badge badge--blocked">Cerrado</div></td>`;
                  }
                  const list = tenant.bookings.filter((b) => b.courtId === court.id && b.date === d && b.status !== 'blocked');
                  const pct = Math.min(100, Math.round((list.length / totalSlotsPerDay) * 100));
                  return `
                    <td>
                      <div class="week-cell" style="cursor:pointer;" data-jump-date="${d}">
                        <div style="display:flex; justify-content:space-between; font-size:0.75rem; font-weight:700;">
                          <span>${list.length} / ${totalSlotsPerDay}</span>
                          <span style="color:var(--brand-primary);">${pct}%</span>
                        </div>
                        <div class="week-bar"><div class="week-bar__fill" style="width:${pct}%;"></div></div>
                        <div class="week-pill-list">
                          ${list.slice(0, 3).map((b) => `<span class="badge badge--${b.status}">${UI.formatHour(b.hour)}</span>`).join('')}
                          ${list.length > 3 ? `<span class="badge badge--neutral">+${list.length - 3}</span>` : ''}
                        </div>
                      </div>
                    </td>
                  `;
                }).join('')}
              </tr>
            `).join('')}
          </tbody>
        </table>
      `;
    }
  }

  function openBookingDetailModal(bookingId) {
    const tenant = getTenant();
    const b = tenant.bookings.find((item) => item.id === bookingId);
    if (!b) return;
    const court = tenant.courts.find((c) => c.id === b.courtId);

    els.slotActionTitle.textContent = `Reserva ${b.id}`;
    els.slotActionSubtitle.textContent = `${court ? court.name : ''} · ${UI.formatDateParts(b.date).full} ${UI.formatHour(b.hour)} hs`;
    els.slotActionBody.innerHTML = `
      <div class="booking-summary" style="margin-bottom:0;">
        <div class="booking-summary__row"><span>Estado</span><span class="badge badge--${b.status}">${b.status.toUpperCase()}</span></div>
        <div class="booking-summary__row"><span>Jugador / Motivo</span><strong>${UI.escapeHtml(b.player.name)}</strong></div>
        <div class="booking-summary__row"><span>Teléfono</span><span>${UI.escapeHtml(b.player.phone)}</span></div>
        <div class="booking-summary__row"><span>Gmail</span><span>${UI.escapeHtml(b.player.email)}</span></div>
        <div class="booking-summary__row"><span>DNI</span><span class="tabular">${UI.escapeHtml(b.player.dni)}</span></div>
        <div class="booking-summary__row"><span>Pago</span><span>${b.paymentMethod === 'cash' ? 'Efectivo' : b.paymentMethod === 'mercadopago' ? 'Mercado Pago' : '-'}</span></div>
        <div class="booking-summary__price-box">
          <span>Seña (50%)</span>
          <strong>${UI.formatARS(b.depositAmount)} ${b.depositPaid ? '✅ Pagada' : '⏳ Pendiente'}</strong>
        </div>
      </div>
    `;

    const actions = [];
    if (tenant.chats[b.id]) {
      actions.push(`<button class="btn btn--secondary btn--sm" type="button" data-slot-op="chat" data-id="${b.id}">Abrir chat</button>`);
    }
    if (b.status === 'pending') {
      actions.push(`<button class="btn btn--success btn--sm" type="button" data-slot-op="confirm" data-id="${b.id}">Aprobar seña</button>`);
    }
    actions.push(`<button class="btn btn--danger-soft btn--sm" type="button" data-slot-op="delete" data-id="${b.id}">Liberar turno</button>`);
    els.slotActionFooter.innerHTML = actions.join('');

    UI.openModal('slotActionModal');
  }

  // ==================== BANDEJA DE CHAT INTEGRADA ====================
  function renderInboxList(tenant) {
    const query = state.chatSearch.toLowerCase();
    const threads = Object.values(tenant.chats).filter((t) => {
      const booking = tenant.bookings.find((b) => b.id === t.bookingId);
      if (state.chatFilter !== 'all' && t.tag !== state.chatFilter) return false;
      if (query) {
        const hay = `${t.bookingId} ${booking ? booking.player.name : ''}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });

    if (threads.length === 0) {
      els.inboxThreadsList.innerHTML = `<div class="empty-state"><p>Sin conversaciones para este filtro.</p></div>`;
      return;
    }

    if (!state.activeThreadId || !tenant.chats[state.activeThreadId]) {
      state.activeThreadId = threads[0].bookingId;
    }

    const tagLabels = {
      pending_cash: { cls: 'badge--pending', text: 'Seña efectivo' },
      pending_mp: { cls: 'badge--pending', text: 'MP pendiente' },
      reschedule: { cls: 'badge--fixed', text: 'Reprogramar' },
      cancellation: { cls: 'badge--danger', text: 'Cancelación' },
      confirmed: { cls: 'badge--confirmed', text: 'Confirmada' },
      general: { cls: 'badge--neutral', text: 'Consulta' }
    };

    els.inboxThreadsList.innerHTML = threads.map((t) => {
      const b = tenant.bookings.find((item) => item.id === t.bookingId);
      const last = t.messages[t.messages.length - 1];
      const tag = tagLabels[t.tag] || tagLabels.general;
      const isActive = t.bookingId === state.activeThreadId;
      return `
        <button class="thread-item ${isActive ? 'is-active' : ''}" type="button" data-thread-id="${t.bookingId}">
          <div class="thread-item__top">
            <span class="thread-item__name">${UI.escapeHtml(b ? b.player.name : t.bookingId)}</span>
            ${t.unreadByOwner > 0 ? `<span class="admin-nav__count">${t.unreadByOwner}</span>` : `<span style="font-size:0.7rem; color:var(--text-muted);">${last ? UI.escapeHtml(last.time) : ''}</span>`}
          </div>
          <div style="display:flex; align-items:center; gap:0.4rem;">
            <span class="badge ${tag.cls}">${tag.text}</span>
            <span style="font-family:var(--font-mono); font-size:0.68rem; color:var(--text-muted);">${t.bookingId}</span>
          </div>
          <div class="thread-item__preview">${last ? UI.escapeHtml(last.text) : ''}</div>
        </button>
      `;
    }).join('');
  }

  function renderInboxThread(tenant) {
    const thread = state.activeThreadId ? tenant.chats[state.activeThreadId] : null;
    if (!thread) return;
    const b = tenant.bookings.find((item) => item.id === thread.bookingId);
    const court = b ? tenant.courts.find((c) => c.id === b.courtId) : null;

    els.inboxChatPane.innerHTML = `
      <div class="inbox-chat-head">
        <div style="display:flex; align-items:center; gap:0.6rem;">
          <button class="btn-icon inbox-back-btn" type="button" id="inboxBackBtn" aria-label="Volver">←</button>
          <div>
            <strong style="font-size:0.95rem;">${UI.escapeHtml(b ? b.player.name : thread.bookingId)}</strong>
            <div style="font-size:0.78rem; color:var(--text-muted);">
              ${b ? `${thread.bookingId} · ${court ? UI.escapeHtml(court.name) : ''} · ${UI.formatDateParts(b.date).full} ${UI.formatHour(b.hour)}hs · Seña: ${UI.formatARS(b.depositAmount)}` : 'Consulta general'}
            </div>
          </div>
        </div>
        ${b ? `<span class="badge badge--${b.status}">${b.status.toUpperCase()}</span>` : ''}
      </div>

      ${b ? `
        <div class="inbox-action-bar">
          ${b.status === 'pending' ? `<button class="btn btn--success btn--sm" type="button" data-chat-op="approve">✓ Aprobar seña</button>` : ''}
          ${b.status === 'pending' ? `<button class="btn btn--danger-soft btn--sm" type="button" data-chat-op="reject">✕ Rechazar y liberar</button>` : ''}
          <button class="btn btn--secondary btn--sm" type="button" data-chat-op="reschedule">↻ Mover +1 hora</button>
        </div>
      ` : ''}

      <div class="inbox-messages" id="ownerInboxMessages">
        ${thread.messages.map((m) => `
          <div class="chat-bubble chat-bubble--${m.sender === 'owner' ? 'player' : m.sender === 'player' ? 'owner' : 'system'}">
            ${UI.escapeHtml(m.text)}
            ${m.time ? `<span class="chat-bubble__time">${UI.escapeHtml(m.time)}</span>` : ''}
          </div>
        `).join('')}
      </div>

      <form class="chat-composer" id="ownerChatForm">
        <input type="text" id="ownerChatInput" placeholder="Responder al jugador..." autocomplete="off" />
        <button class="btn btn--primary btn--sm" type="submit">Enviar</button>
      </form>
    `;

    const box = document.getElementById('ownerInboxMessages');
    if (box) box.scrollTop = box.scrollHeight;

    const backBtn = document.getElementById('inboxBackBtn');
    if (backBtn) backBtn.addEventListener('click', () => els.inboxLayout.classList.remove('show-thread'));

    const form = document.getElementById('ownerChatForm');
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const input = document.getElementById('ownerChatInput');
      const txt = input.value.trim();
      if (!txt) return;
      AppStore.updateTenant(state.slug, (t) => {
        const th = t.chats[thread.bookingId];
        th.messages.push({ sender: 'owner', text: txt, time: AppStore.formatTimeNow() });
        th.unreadByOwner = 0;
        th.unreadByPlayer = (th.unreadByPlayer || 0) + 1;
      });
      renderAll();
    });
  }

  // ==================== TURNOS FIJOS (REGLA 48HS) ====================
  function renderFixedTurns(tenant) {
    if (tenant.fixedTurns.length === 0) {
      els.fixedTurnsBody.innerHTML = `<tr><td colspan="6"><div class="empty-state">No hay turnos fijos cargados.</div></td></tr>`;
      return;
    }

    els.fixedTurnsBody.innerHTML = tenant.fixedTurns.map((fx) => {
      const court = tenant.courts.find((c) => c.id === fx.courtId);
      const hoursLeft = Math.round((fx.nextOccurrenceTs - Date.now()) / (1000 * 60 * 60));
      const under48h = hoursLeft < 48;

      return `
        <tr>
          <td>
            <strong>${UI.escapeHtml(fx.teamName)}</strong>
            <div style="font-size:0.78rem; color:var(--text-muted);">${UI.escapeHtml(fx.contactName)} · ${UI.escapeHtml(fx.phone)}</div>
          </td>
          <td><span class="badge badge--brand">${court ? UI.escapeHtml(court.name) : fx.courtId}</span></td>
          <td><strong>${fx.weekday}</strong> · ${UI.formatHour(fx.hour)} hs</td>
          <td class="tabular"><strong>${UI.formatARS(fx.pricePerTurn)}</strong></td>
          <td>
            ${under48h
              ? `<span class="badge badge--danger">${UI.icon('alert')} En ${Math.max(1, hoursLeft)}h (&lt;48h · Retener seña)</span>`
              : `<span class="badge badge--confirmed">${UI.icon('check')} En ${hoursLeft}h (Apto cancelación)</span>`}
          </td>
          <td style="text-align:right;">
            <button class="btn btn--danger-soft btn--sm" type="button" data-cancel-fixed="${fx.id}" data-under48="${under48h}">Dar de baja</button>
          </td>
        </tr>
      `;
    }).join('');
  }

  // ==================== CONFIGURACIÓN WHITE-LABEL ====================
  function renderPalettePresets() {
    els.palettePresets.innerHTML = ThemeEngine.PALETTE_PRESETS.map((p, idx) => `
      <button class="preset-swatch" type="button" data-preset-idx="${idx}">
        <span class="preset-swatch__dots">
          <span style="background:${p.primaryColor};"></span>
          <span style="background:${p.secondaryColor};"></span>
        </span>
        ${p.name}
      </button>
    `).join('');
  }

  function loadSettingsForm(tenant) {
    state.draftLogo = tenant.logo;
    state.draftMode = tenant.branding.mode || 'light';

    els.cfgLogoPreview.src = tenant.logo;
    els.cfgName.value = tenant.name;
    els.cfgAddress.value = tenant.address;
    els.cfgPrimaryColor.value = tenant.branding.primaryColor;
    els.cfgPrimaryHex.value = tenant.branding.primaryColor;
    els.cfgSecondaryColor.value = tenant.branding.secondaryColor;
    els.cfgSecondaryHex.value = tenant.branding.secondaryColor;
    els.cfgOpenHour.value = String(tenant.schedule.openHour);
    els.cfgCloseHour.value = String(tenant.schedule.closeHour);
    els.cfgPriceF5.value = tenant.pricing.base.F5;
    els.cfgPriceF7.value = tenant.pricing.base.F7;
    els.cfgPriceF11.value = tenant.pricing.base.F11;
    els.cfgNightCutoff.value = String(tenant.pricing.nightCutoffHour);
    els.cfgNightPct.value = tenant.pricing.nightSurchargePct;
    els.cfgWeekendPct.value = tenant.pricing.weekendSurchargePct;

    updateModeButtons();
    updateLivePreview();
    renderPricingPreview();
  }

  function updateModeButtons() {
    document.querySelectorAll('[data-cfg-mode]').forEach((btn) => {
      btn.classList.toggle('is-active', btn.getAttribute('data-cfg-mode') === state.draftMode);
    });
  }

  function updateLivePreview() {
    const tenant = getTenant();
    const primary = els.cfgPrimaryColor.value;
    const secondary = els.cfgSecondaryColor.value;
    ThemeEngine.applyPreviewTheme(els.livePreviewFrame, {
      primaryColor: primary,
      secondaryColor: secondary,
      mode: state.draftMode
    });
    els.previewUrlBar.textContent = `/c/${tenant.slug}`;
    els.previewLogo.src = state.draftLogo || tenant.logo;
    els.previewVenueName.textContent = els.cfgName.value || tenant.name;
    els.previewVenueAddress.textContent = els.cfgAddress.value || tenant.address;

    const baseF5 = Number(els.cfgPriceF5.value) || 0;
    const nightPct = Number(els.cfgNightPct.value) || 0;
    const f5Night = Math.round((baseF5 * (1 + nightPct / 100)) / 100) * 100;
    els.previewPriceF5.textContent = UI.formatARS(f5Night);
  }

  function renderPricingPreview() {
    const nightMult = 1 + (Number(els.cfgNightPct.value) || 0) / 100;
    const wkMult = 1 + (Number(els.cfgWeekendPct.value) || 0) / 100;
    const types = [
      { k: 'F5', v: Number(els.cfgPriceF5.value) || 0 },
      { k: 'F7', v: Number(els.cfgPriceF7.value) || 0 },
      { k: 'F11', v: Number(els.cfgPriceF11.value) || 0 }
    ];
    els.pricingPreviewGrid.innerHTML = types.map((t) => `
      <div class="pricing-mini-card">
        <span>${t.k} Nocturno / Finde</span>
        <strong class="tabular">${UI.formatARS(Math.round((t.v * nightMult) / 100) * 100)}</strong>
        <span style="color:var(--text-muted); font-size:0.7rem;">Finde: ${UI.formatARS(Math.round((t.v * nightMult * wkMult) / 100) * 100)}</span>
      </div>
    `).join('');
  }

  function renderBlockedDays(tenant) {
    if (tenant.blockedDays.length === 0) {
      els.blockedDaysList.innerHTML = `<p style="font-size:0.84rem; color:var(--text-muted); margin-top:0.75rem;">No hay días bloqueados actualmente.</p>`;
      return;
    }
    els.blockedDaysList.innerHTML = tenant.blockedDays.map((bd) => `
      <div class="blocked-item">
        <div>
          <strong>${UI.formatDateParts(bd.date).full}</strong>
          <span style="color:var(--text-secondary);"> · ${UI.escapeHtml(bd.reason)}</span>
        </div>
        <button class="btn btn--danger-soft btn--sm" type="button" data-unblock-date="${bd.date}">Quitar</button>
      </div>
    `).join('');
  }

  // ==================== EVENTOS ====================
  function bindEvents() {
    els.themeToggle.addEventListener('click', () => {
      const next = ThemeEngine.toggleThemeMode();
      els.themeToggle.innerHTML = UI.icon(next === 'dark' ? 'sun' : 'moon');
    });

    // Navegación sidebar
    document.querySelectorAll('.admin-nav__btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = btn.getAttribute('data-section');
        state.section = target;
        document.querySelectorAll('.admin-nav__btn').forEach((b) => b.classList.toggle('is-active', b === btn));
        document.querySelectorAll('.admin-section').forEach((s) => s.classList.toggle('is-active', s.id === `section-${target}`));
      });
    });

    // Cambio vista diario / semanal
    document.querySelectorAll('[data-cal-view]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.calView = btn.getAttribute('data-cal-view');
        document.querySelectorAll('[data-cal-view]').forEach((b) => b.classList.toggle('is-active', b === btn));
        renderCalendar(getTenant());
      });
    });

    els.adminDatePicker.addEventListener('change', (e) => {
      state.selectedDate = e.target.value;
      renderAll();
    });

    // Click en calendario
    els.adminCalendarContainer.addEventListener('click', (e) => {
      const bookingBtn = e.target.closest('[data-admin-booking]');
      if (bookingBtn) {
        openBookingDetailModal(bookingBtn.getAttribute('data-admin-booking'));
        return;
      }
      const emptyBtn = e.target.closest('[data-admin-empty]');
      if (emptyBtn) {
        const [courtId, hour] = emptyBtn.getAttribute('data-admin-empty').split('|');
        openManualBookingModal(courtId, Number(hour));
        return;
      }
      const jump = e.target.closest('[data-jump-date]');
      if (jump) {
        state.selectedDate = jump.getAttribute('data-jump-date');
        state.calView = 'daily';
        els.adminDatePicker.value = state.selectedDate;
        document.querySelectorAll('[data-cal-view]').forEach((b) => b.classList.toggle('is-active', b.getAttribute('data-cal-view') === 'daily'));
        renderAll();
      }
    });

    // Acciones del modal de detalle de reserva
    els.slotActionFooter.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-slot-op]');
      if (!btn) return;
      const op = btn.getAttribute('data-slot-op');
      const id = btn.getAttribute('data-id');

      if (op === 'confirm') {
        AppStore.updateTenant(state.slug, (t) => {
          const b = t.bookings.find((item) => item.id === id);
          if (b) { b.status = 'confirmed'; b.depositPaid = true; delete b.holdExpiresAt; }
        });
        UI.toast('Seña aprobada', `La reserva ${id} quedó confirmada.`, 'success');
      } else if (op === 'delete') {
        AppStore.updateTenant(state.slug, (t) => {
          t.bookings = t.bookings.filter((item) => item.id !== id);
        });
        UI.toast('Turno liberado', 'El horario volvió a estar disponible.', 'info');
      } else if (op === 'chat') {
        state.activeThreadId = id;
        document.querySelector('[data-section="inbox"]').click();
        els.inboxLayout.classList.add('show-thread');
      }
      UI.closeModal('slotActionModal');
      renderAll();
    });

    // Nuevo turno manual
    document.getElementById('openManualBookingBtn').addEventListener('click', () => openManualBookingModal());

    function openManualBookingModal(courtId, hour) {
      const tenant = getTenant();
      document.getElementById('mbCourt').innerHTML = tenant.courts.map((c) => `<option value="${c.id}">${UI.escapeHtml(c.name)} (${c.type})</option>`).join('');
      const hrs = [];
      for (let h = tenant.schedule.openHour; h < tenant.schedule.closeHour; h++) {
        hrs.push(`<option value="${h}">${UI.formatHour(h)}</option>`);
      }
      document.getElementById('mbHour').innerHTML = hrs.join('');
      document.getElementById('mbDate').value = state.selectedDate;
      if (courtId) document.getElementById('mbCourt').value = courtId;
      if (hour != null) document.getElementById('mbHour').value = String(hour);
      document.getElementById('mbName').value = '';
      document.getElementById('mbPhone').value = '';
      UI.openModal('manualBookingModal');
    }

    els.manualBookingForm.addEventListener('submit', (e) => {
      e.preventDefault();
      const courtId = document.getElementById('mbCourt').value;
      const hour = Number(document.getElementById('mbHour').value);
      const date = document.getElementById('mbDate').value;
      const status = document.getElementById('mbStatus').value;
      const name = document.getElementById('mbName').value.trim();
      const phone = document.getElementById('mbPhone').value.trim() || '-';

      AppStore.updateTenant(state.slug, (t) => {
        const court = t.courts.find((c) => c.id === courtId);
        const price = AppStore.computeSlotPrice(t, court.type, date, hour);
        t.bookings = t.bookings.filter((b) => !(b.courtId === courtId && b.date === date && b.hour === hour));
        t.bookings.push({
          id: 'MAN-' + Math.floor(100 + Math.random() * 899),
          courtId,
          date,
          hour,
          status,
          player: { name, phone, email: '-', dni: '-' },
          paymentMethod: status === 'blocked' ? 'none' : 'cash',
          totalPrice: status === 'blocked' ? 0 : price.total,
          depositAmount: status === 'blocked' ? 0 : price.deposit,
          depositPaid: status === 'confirmed',
          holdExpiresAt: status === 'pending' ? Date.now() + 20 * 60 * 1000 : undefined
        });
      });

      UI.closeModal('manualBookingModal');
      UI.toast('Agenda actualizada', `Turno cargado en ${UI.formatHour(hour)} hs.`, 'success');
      renderAll();
    });

    // Chat Inbox filters & selection
    els.inboxSearch.addEventListener('input', (e) => {
      state.chatSearch = e.target.value;
      renderInboxList(getTenant());
    });

    document.querySelectorAll('[data-chat-filter]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.chatFilter = btn.getAttribute('data-chat-filter');
        document.querySelectorAll('[data-chat-filter]').forEach((b) => {
          const active = b === btn;
          b.style.background = active ? 'var(--brand-primary-soft)' : '';
          b.style.color = active ? 'var(--brand-primary)' : '';
          b.style.borderColor = active ? 'var(--brand-primary)' : '';
        });
        renderInboxList(getTenant());
      });
    });

    els.inboxThreadsList.addEventListener('click', (e) => {
      const item = e.target.closest('[data-thread-id]');
      if (!item) return;
      state.activeThreadId = item.getAttribute('data-thread-id');
      AppStore.updateTenant(state.slug, (t) => {
        if (t.chats[state.activeThreadId]) t.chats[state.activeThreadId].unreadByOwner = 0;
      });
      els.inboxLayout.classList.add('show-thread');
      renderAll();
    });

    els.inboxChatPane.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-chat-op]');
      if (!btn) return;
      const op = btn.getAttribute('data-chat-op');
      const id = state.activeThreadId;
      AppStore.updateTenant(state.slug, (t) => {
        const b = t.bookings.find((item) => item.id === id);
        const th = t.chats[id];
        if (!b || !th) return;
        if (op === 'approve') {
          b.status = 'confirmed';
          b.depositPaid = true;
          delete b.holdExpiresAt;
          th.tag = 'confirmed';
          th.unreadByPlayer = (th.unreadByPlayer || 0) + 1;
          th.messages.push({ sender: 'system', text: 'El dueño aprobó la seña en efectivo. ¡Turno confirmado!', time: AppStore.formatTimeNow() });
        } else if (op === 'reject') {
          t.bookings = t.bookings.filter((item) => item.id !== id);
          th.tag = 'cancellation';
          th.unreadByPlayer = (th.unreadByPlayer || 0) + 1;
          th.messages.push({ sender: 'system', text: 'La reserva fue rechazada y el horario volvió a liberarse.', time: AppStore.formatTimeNow() });
        } else if (op === 'reschedule') {
          if (b.hour + 1 < t.schedule.closeHour) {
            b.hour += 1;
            th.tag = 'confirmed';
            th.unreadByPlayer = (th.unreadByPlayer || 0) + 1;
            th.messages.push({ sender: 'system', text: `Turno reprogramado para las ${UI.formatHour(b.hour)} hs.`, time: AppStore.formatTimeNow() });
          }
        }
      });
      UI.toast('Acción aplicada', 'Se actualizó el estado de la reserva y se notificó en el chat.', 'success');
      renderAll();
    });

    // Turnos fijos
    document.getElementById('openNewFixedBtn').addEventListener('click', () => {
      const tenant = getTenant();
      document.getElementById('fxCourt').innerHTML = tenant.courts.map((c) => `<option value="${c.id}">${UI.escapeHtml(c.name)} (${c.type})</option>`).join('');
      const hrs = [];
      for (let h = tenant.schedule.openHour; h < tenant.schedule.closeHour; h++) hrs.push(`<option value="${h}">${UI.formatHour(h)}</option>`);
      document.getElementById('fxHour').innerHTML = hrs.join('');
      UI.openModal('newFixedModal');
    });

    els.newFixedForm.addEventListener('submit', (e) => {
      e.preventDefault();
      const courtId = document.getElementById('fxCourt').value;
      const hour = Number(document.getElementById('fxHour').value);
      AppStore.updateTenant(state.slug, (t) => {
        const court = t.courts.find((c) => c.id === courtId);
        const price = AppStore.computeSlotPrice(t, court.type, state.selectedDate, hour);
        t.fixedTurns.push({
          id: 'FIX-' + Math.floor(40 + Math.random() * 59),
          courtId,
          weekday: document.getElementById('fxWeekday').value,
          hour,
          teamName: document.getElementById('fxTeam').value.trim(),
          contactName: document.getElementById('fxContact').value.trim(),
          phone: document.getElementById('fxPhone').value.trim(),
          email: '-',
          pricePerTurn: price.total,
          status: 'active',
          nextOccurrenceTs: Date.now() + 96 * 60 * 60 * 1000
        });
      });
      UI.closeModal('newFixedModal');
      els.newFixedForm.reset();
      UI.toast('Turno fijo creado', 'Quedó activo con la regla de cancelación de 48 horas.', 'success');
      renderAll();
    });

    els.fixedTurnsBody.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-cancel-fixed]');
      if (!btn) return;
      const id = btn.getAttribute('data-cancel-fixed');
      const under48 = btn.getAttribute('data-under48') === 'true';
      const msg = under48
        ? 'ATENCIÓN: Faltan menos de 48 horas para el próximo partido. Según la política del complejo corresponde retener la seña. ¿Dar de baja igualmente?'
        : '¿Confirmás dar de baja este turno fijo semanal?';
      if (!confirm(msg)) return;
      AppStore.updateTenant(state.slug, (t) => {
        t.fixedTurns = t.fixedTurns.filter((fx) => fx.id !== id);
      });
      UI.toast('Turno fijo dado de baja', under48 ? 'Se registró cancelación fuera de término (<48h).' : 'Cancelación dentro del plazo permitido.', under48 ? 'warning' : 'info');
      renderAll();
    });

    // Settings live preview listeners
    els.cfgLogoInput.addEventListener('change', (e) => {
      const file = e.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        state.draftLogo = reader.result;
        els.cfgLogoPreview.src = state.draftLogo;
        updateLivePreview();
      };
      reader.readAsDataURL(file);
    });

    const syncColor = (picker, hexInput) => {
      picker.addEventListener('input', () => {
        hexInput.value = picker.value;
        updateLivePreview();
      });
      hexInput.addEventListener('input', () => {
        if (/^#[0-9a-fA-F]{6}$/.test(hexInput.value)) {
          picker.value = hexInput.value;
          updateLivePreview();
        }
      });
    };
    syncColor(els.cfgPrimaryColor, els.cfgPrimaryHex);
    syncColor(els.cfgSecondaryColor, els.cfgSecondaryHex);

    [els.cfgName, els.cfgAddress, els.cfgPriceF5, els.cfgPriceF7, els.cfgPriceF11, els.cfgNightPct, els.cfgWeekendPct].forEach((el) => {
      el.addEventListener('input', () => {
        updateLivePreview();
        renderPricingPreview();
      });
    });

    document.querySelectorAll('[data-cfg-mode]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.draftMode = btn.getAttribute('data-cfg-mode');
        updateModeButtons();
        updateLivePreview();
      });
    });

    els.palettePresets.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-preset-idx]');
      if (!btn) return;
      const preset = ThemeEngine.PALETTE_PRESETS[Number(btn.getAttribute('data-preset-idx'))];
      els.cfgPrimaryColor.value = preset.primaryColor;
      els.cfgPrimaryHex.value = preset.primaryColor;
      els.cfgSecondaryColor.value = preset.secondaryColor;
      els.cfgSecondaryHex.value = preset.secondaryColor;
      state.draftMode = preset.mode;
      updateModeButtons();
      updateLivePreview();
    });

    els.saveSettingsBtn.addEventListener('click', () => {
      const openH = Number(els.cfgOpenHour.value);
      const closeH = Number(els.cfgCloseHour.value);
      if (closeH <= openH) {
        UI.toast('Horario inválido', 'La hora de cierre debe ser posterior a la apertura.', 'danger');
        return;
      }

      const updated = AppStore.updateTenant(state.slug, (t) => {
        t.name = els.cfgName.value.trim() || t.name;
        t.address = els.cfgAddress.value.trim() || t.address;
        t.logo = state.draftLogo || t.logo;
        t.branding = {
          primaryColor: els.cfgPrimaryColor.value,
          secondaryColor: els.cfgSecondaryColor.value,
          mode: state.draftMode
        };
        t.schedule.openHour = openH;
        t.schedule.closeHour = closeH;
        t.pricing.base.F5 = Math.max(0, Number(els.cfgPriceF5.value) || 0);
        t.pricing.base.F7 = Math.max(0, Number(els.cfgPriceF7.value) || 0);
        t.pricing.base.F11 = Math.max(0, Number(els.cfgPriceF11.value) || 0);
        t.pricing.nightCutoffHour = Number(els.cfgNightCutoff.value);
        t.pricing.nightSurchargePct = Math.max(0, Number(els.cfgNightPct.value) || 0);
        t.pricing.weekendSurchargePct = Math.max(0, Number(els.cfgWeekendPct.value) || 0);
      });

      ThemeEngine.applyTenantTheme(updated.branding);
      els.themeToggle.innerHTML = UI.icon(updated.branding.mode === 'dark' ? 'sun' : 'moon');
      renderAll();
      UI.toast('Identidad guardada', 'Las variables CSS :root ya se aplicaron al sitio público del complejo.', 'success');
    });

    // Días bloqueados
    els.addBlockedDayForm.addEventListener('submit', (e) => {
      e.preventDefault();
      const date = els.blockedDateInput.value;
      const reason = els.blockedReasonInput.value.trim();
      if (!date || !reason) return;
      AppStore.updateTenant(state.slug, (t) => {
        if (!t.blockedDays.some((d) => d.date === date)) {
          t.blockedDays.push({ date, reason });
        }
      });
      els.blockedReasonInput.value = '';
      UI.toast('Día bloqueado', 'El complejo figurará cerrado ese día en la vista pública.', 'warning');
      renderAll();
    });

    els.blockedDaysList.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-unblock-date]');
      if (!btn) return;
      const d = btn.getAttribute('data-unblock-date');
      AppStore.updateTenant(state.slug, (t) => {
        t.blockedDays = t.blockedDays.filter((item) => item.date !== d);
      });
      UI.toast('Día desbloqueado', 'Ya se pueden recibir reservas en esa fecha.', 'info');
      renderAll();
    });

    // Cerrar modales
    document.querySelectorAll('[data-close-modal]').forEach((btn) => {
      btn.addEventListener('click', () => UI.closeModal(btn.getAttribute('data-close-modal')));
    });
  }

  init();
})();
