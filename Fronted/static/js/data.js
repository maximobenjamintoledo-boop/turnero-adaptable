/* ==========================================================================
   DATA.JS — Store multi-tenant compartido (localStorage)
   --------------------------------------------------------------------------
   Simula el backend SaaS para que la Vista del Jugador (complejo.html) y el
   Panel Admin (admin.html) compartan en tiempo real reservas, temporizadores
   de 20 minutos, turnos fijos, días bloqueados, branding y mensajes de chat.
   ========================================================================== */

(function (global) {
  'use strict';

  const STORAGE_KEY = 'turnero_adaptable_saas_v1';

  function isoDateOffset(offsetDays) {
    const d = new Date();
    d.setHours(12, 0, 0, 0);
    d.setDate(d.getDate() + offsetDays);
    return d.toISOString().slice(0, 10);
  }

  function minutesFromNow(min) {
    return Date.now() + min * 60 * 1000;
  }

  function hoursFromNow(h) {
    return Date.now() + h * 60 * 60 * 1000;
  }

  function formatTimeNow() {
    const d = new Date();
    return d.toTimeString().slice(0, 5);
  }

  function buildSeedData() {
    const today = isoDateOffset(0);
    const tomorrow = isoDateOffset(1);
    const day2 = isoDateOffset(2);
    const day5 = isoDateOffset(5);

    return {
      tenants: {
        'la-canchita-fc': {
          slug: 'la-canchita-fc',
          name: 'La Canchita FC',
          tagline: 'Césped sintético FIFA Quality · Iluminación LED',
          address: 'Av. del Libertador 4820, Palermo, CABA',
          phone: '+54 9 11 5542-8810',
          logo: '../static/images/logo-canchita.svg',
          services: ['Estacionamiento', 'Vestuarios', 'Cantina', 'Parrilla', 'Wi-Fi', 'Iluminación LED'],
          branding: {
            primaryColor: '#0f9d6e',
            secondaryColor: '#0f2922',
            mode: 'light'
          },
          schedule: {
            openHour: 14,
            closeHour: 23,
            slotDurationMin: 60
          },
          pricing: {
            base: { F5: 28000, F7: 38000, F11: 68000 },
            nightCutoffHour: 19,
            nightSurchargePct: 20,
            weekendSurchargePct: 15,
            depositPct: 50
          },
          courts: [
            { id: 'c1', name: 'Cancha 1', type: 'F5', surface: 'Sintético Pro', roofed: true },
            { id: 'c2', name: 'Cancha 2', type: 'F5', surface: 'Sintético', roofed: false },
            { id: 'c3', name: 'Cancha 3', type: 'F7', surface: 'Sintético Pro', roofed: false },
            { id: 'c4', name: 'Cancha 4', type: 'F11', surface: 'Césped Natural', roofed: false }
          ],
          blockedDays: [
            { date: day5, reason: 'Mantenimiento y resembrado general' }
          ],
          bookings: [
            {
              id: 'RES-1041',
              courtId: 'c1',
              date: today,
              hour: 18,
              status: 'confirmed', // pending | confirmed | fixed | blocked
              player: { name: 'Martín Gómez', phone: '11 4521-9034', email: 'martingomez@gmail.com', dni: '38451209' },
              paymentMethod: 'mercadopago',
              totalPrice: 28000,
              depositAmount: 14000,
              depositPaid: true,
              createdAt: Date.now() - 3600 * 1000 * 3
            },
            {
              id: 'RES-1042',
              courtId: 'c1',
              date: today,
              hour: 20,
              status: 'pending',
              player: { name: 'Lucas Fernández', phone: '11 6789-2311', email: 'lucas.fdez@gmail.com', dni: '40128733' },
              paymentMethod: 'cash',
              totalPrice: 33600,
              depositAmount: 16800,
              depositPaid: false,
              holdExpiresAt: minutesFromNow(16), // 16 min restantes en vivo
              createdAt: Date.now() - 4 * 60 * 1000
            },
            {
              id: 'RES-1043',
              courtId: 'c3',
              date: today,
              hour: 19,
              status: 'fixed',
              player: { name: 'Los Amigos de Lunes', phone: '11 3340-1122', email: 'capitan.lunes@gmail.com', dni: '34990211' },
              paymentMethod: 'cash',
              totalPrice: 45600,
              depositAmount: 22800,
              depositPaid: true,
              fixedTurnId: 'FIX-01'
            },
            {
              id: 'RES-1044',
              courtId: 'c2',
              date: today,
              hour: 21,
              status: 'confirmed',
              player: { name: 'Valentina Ríos', phone: '11 5987-4402', email: 'valen.rios@gmail.com', dni: '41209341' },
              paymentMethod: 'mercadopago',
              totalPrice: 33600,
              depositAmount: 16800,
              depositPaid: true
            },
            {
              id: 'RES-1045',
              courtId: 'c2',
              date: today,
              hour: 16,
              status: 'blocked',
              player: { name: 'Arreglo de red', phone: '-', email: '-', dni: '-' },
              paymentMethod: 'none',
              totalPrice: 0,
              depositAmount: 0,
              depositPaid: false
            },
            {
              id: 'RES-1046',
              courtId: 'c4',
              date: today,
              hour: 20,
              status: 'pending',
              player: { name: 'FC Deportivo Sur', phone: '11 2298-7761', email: 'deportivosur@gmail.com', dni: '36781234' },
              paymentMethod: 'mercadopago',
              totalPrice: 81600,
              depositAmount: 40800,
              depositPaid: false,
              holdExpiresAt: minutesFromNow(9),
              createdAt: Date.now() - 11 * 60 * 1000
            },
            {
              id: 'RES-1047',
              courtId: 'c3',
              date: tomorrow,
              hour: 20,
              status: 'confirmed',
              player: { name: 'Sofía Méndez', phone: '11 4120-9910', email: 'sofia.mendez@gmail.com', dni: '39812400' },
              paymentMethod: 'mercadopago',
              totalPrice: 45600,
              depositAmount: 22800,
              depositPaid: true
            },
            {
              id: 'RES-1048',
              courtId: 'c1',
              date: day2,
              hour: 19,
              status: 'fixed',
              player: { name: 'Equipo La Banda', phone: '11 6610-3391', email: 'labanda.f5@gmail.com', dni: '35123890' },
              paymentMethod: 'cash',
              totalPrice: 33600,
              depositAmount: 16800,
              depositPaid: true,
              fixedTurnId: 'FIX-02'
            }
          ],
          fixedTurns: [
            {
              id: 'FIX-01',
              courtId: 'c3',
              weekday: 'Lunes',
              hour: 19,
              teamName: 'Los Amigos de Lunes',
              contactName: 'Nicolás Vega',
              phone: '11 3340-1122',
              email: 'capitan.lunes@gmail.com',
              pricePerTurn: 45600,
              status: 'active',
              // Próxima fecha a 28 hs (dentro de la regla de 48hs!)
              nextOccurrenceTs: hoursFromNow(28)
            },
            {
              id: 'FIX-02',
              courtId: 'c1',
              weekday: 'Miércoles',
              hour: 19,
              teamName: 'Equipo La Banda',
              contactName: 'Diego Pérez',
              phone: '11 6610-3391',
              email: 'labanda.f5@gmail.com',
              pricePerTurn: 33600,
              status: 'active',
              // Próxima fecha a 76 hs (fuera de penalidad de 48hs)
              nextOccurrenceTs: hoursFromNow(76)
            },
            {
              id: 'FIX-03',
              courtId: 'c4',
              weekday: 'Viernes',
              hour: 21,
              teamName: 'Inter del Barrio',
              contactName: 'Federico Luna',
              phone: '11 5509-2214',
              email: 'interbarrio@gmail.com',
              pricePerTurn: 81600,
              status: 'active',
              nextOccurrenceTs: hoursFromNow(120)
            }
          ],
          chats: {
            'RES-1042': {
              bookingId: 'RES-1042',
              tag: 'pending_cash',
              unreadByOwner: 2,
              unreadByPlayer: 1,
              messages: [
                {
                  sender: 'system',
                  text: 'Turno bloqueado temporalmente por 20 minutos. Acordá la seña en efectivo para confirmarlo.',
                  time: '15:48'
                },
                {
                  sender: 'player',
                  text: 'Hola! Reservé Cancha 1 hoy a las 20hs en efectivo. ¿Puedo dejar la seña directamente cuando llegamos o paso antes?',
                  time: '15:49'
                },
                {
                  sender: 'owner',
                  text: 'Hola Lucas! Si ya jugaste antes con nosotros podés abonar al llegar, avisame si confirmás los 10 jugadores.',
                  time: '15:51'
                },
                {
                  sender: 'player',
                  text: 'Sí, somos los 10 confirmados! Llegamos 19:50.',
                  time: '15:52'
                }
              ]
            },
            'RES-1046': {
              bookingId: 'RES-1046',
              tag: 'reschedule',
              unreadByOwner: 1,
              unreadByPlayer: 0,
              messages: [
                {
                  sender: 'system',
                  text: 'Reserva F11 iniciada con transferencia pendiente (50% seña: $40.800).',
                  time: '15:45'
                },
                {
                  sender: 'player',
                  text: 'Buenas, el link de pago nos tiró error. ¿Podemos pasar el turno a las 21hs mientras probamos?',
                  time: '15:47'
                }
              ]
            },
            'RES-1041': {
              bookingId: 'RES-1041',
              tag: 'confirmed',
              unreadByOwner: 0,
              unreadByPlayer: 0,
              messages: [
                {
                  sender: 'system',
                  text: 'Seña del 50% ($14.000) acreditada vía Mercado Pago.',
                  time: '12:15'
                },
                {
                  sender: 'owner',
                  text: '¡Gracias Martín! Tu turno en Cancha 1 hoy a las 18hs está confirmado.',
                  time: '12:16'
                }
              ]
            }
          }
        },

        'arena-nocturna': {
          slug: 'arena-nocturna',
          name: 'Arena Nocturna',
          tagline: 'Complejo indoor techado · Ambiente nocturno 4K',
          address: 'Av. Colón 2150, Córdoba Capital',
          phone: '+54 9 351 440-9918',
          logo: '../static/images/logo-arena.svg',
          services: ['Techado', 'Bar Nocturno', 'Estacionamiento', 'Vestuarios VIP', 'Streaming'],
          branding: {
            primaryColor: '#06b6d4',
            secondaryColor: '#0f172a',
            mode: 'dark'
          },
          schedule: {
            openHour: 15,
            closeHour: 24,
            slotDurationMin: 60
          },
          pricing: {
            base: { F5: 32000, F7: 44000, F11: 76000 },
            nightCutoffHour: 20,
            nightSurchargePct: 25,
            weekendSurchargePct: 20,
            depositPct: 50
          },
          courts: [
            { id: 'a1', name: 'Arena 1 Indoor', type: 'F5', surface: 'Caucho Negro Pro', roofed: true },
            { id: 'a2', name: 'Arena 2 Indoor', type: 'F5', surface: 'Caucho Negro Pro', roofed: true },
            { id: 'a3', name: 'Arena 3 Estadio', type: 'F7', surface: 'Sintético FIFA', roofed: true }
          ],
          blockedDays: [],
          bookings: [
            {
              id: 'RES-2001',
              courtId: 'a1',
              date: today,
              hour: 21,
              status: 'confirmed',
              player: { name: 'Mateo Quiroga', phone: '351 601-2231', email: 'mateoquiroga@gmail.com', dni: '39112004' },
              paymentMethod: 'mercadopago',
              totalPrice: 40000,
              depositAmount: 20000,
              depositPaid: true
            },
            {
              id: 'RES-2002',
              courtId: 'a3',
              date: today,
              hour: 22,
              status: 'pending',
              player: { name: 'Camila Sosa', phone: '351 778-9012', email: 'camisosa@gmail.com', dni: '42310988' },
              paymentMethod: 'cash',
              totalPrice: 55000,
              depositAmount: 27500,
              depositPaid: false,
              holdExpiresAt: minutesFromNow(18),
              createdAt: Date.now() - 2 * 60 * 1000
            }
          ],
          fixedTurns: [
            {
              id: 'FIX-21',
              courtId: 'a2',
              weekday: 'Jueves',
              hour: 22,
              teamName: 'Cuervos Nocturnos',
              contactName: 'Ramiro Díaz',
              phone: '351 555-7810',
              email: 'ramiro.cuervos@gmail.com',
              pricePerTurn: 40000,
              status: 'active',
              nextOccurrenceTs: hoursFromNow(32)
            }
          ],
          chats: {
            'RES-2002': {
              bookingId: 'RES-2002',
              tag: 'pending_cash',
              unreadByOwner: 1,
              unreadByPlayer: 0,
              messages: [
                {
                  sender: 'system',
                  text: 'Turno retenido por 20 minutos. Esperando confirmación de seña en efectivo.',
                  time: '15:54'
                },
                {
                  sender: 'player',
                  text: 'Hola! Te puedo acercar la seña en efectivo en 15 min o transferir?',
                  time: '15:55'
                }
              ]
            }
          }
        },

        'el-potrero': {
          slug: 'el-potrero',
          name: 'Complejo El Potrero',
          tagline: 'Tercer tiempo, parrillas y fútbol entre amigos',
          address: 'Bv. Oroño 3290, Rosario, Santa Fe',
          phone: '+54 9 341 512-6601',
          logo: '../static/images/logo-potrero.svg',
          services: ['Quinchos', 'Parrilla', 'Torneos', 'Estacionamiento', 'Cantina'],
          branding: {
            primaryColor: '#ea580c',
            secondaryColor: '#1e293b',
            mode: 'light'
          },
          schedule: {
            openHour: 13,
            closeHour: 23,
            slotDurationMin: 60
          },
          pricing: {
            base: { F5: 25000, F7: 34000, F11: 60000 },
            nightCutoffHour: 19,
            nightSurchargePct: 18,
            weekendSurchargePct: 15,
            depositPct: 50
          },
          courts: [
            { id: 'p1', name: 'Potrero 1', type: 'F5', surface: 'Sintético', roofed: false },
            { id: 'p2', name: 'Potrero 2', type: 'F7', surface: 'Sintético', roofed: false },
            { id: 'p3', name: 'Potrero 3', type: 'F7', surface: 'Sintético Pro', roofed: true },
            { id: 'p4', name: 'Cancha Mayor', type: 'F11', surface: 'Césped Natural', roofed: false }
          ],
          blockedDays: [],
          bookings: [
            {
              id: 'RES-3001',
              courtId: 'p2',
              date: today,
              hour: 18,
              status: 'fixed',
              player: { name: 'Veteranos Rosario', phone: '341 612-3044', email: 'veteranos.ros@gmail.com', dni: '29445102' },
              paymentMethod: 'cash',
              totalPrice: 34000,
              depositAmount: 17000,
              depositPaid: true,
              fixedTurnId: 'FIX-31'
            }
          ],
          fixedTurns: [
            {
              id: 'FIX-31',
              courtId: 'p2',
              weekday: 'Lunes',
              hour: 18,
              teamName: 'Veteranos Rosario',
              contactName: 'Jorge Benítez',
              phone: '341 612-3044',
              email: 'veteranos.ros@gmail.com',
              pricePerTurn: 34000,
              status: 'active',
              nextOccurrenceTs: hoursFromNow(84)
            }
          ],
          chats: {}
        }
      }
    };
  }

  function loadStore() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        return JSON.parse(raw);
      }
    } catch (e) {
      console.warn('No se pudo leer localStorage, se cargan datos demo:', e);
    }
    const seed = buildSeedData();
    saveStore(seed);
    return seed;
  }

  function saveStore(store) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
    } catch (e) {
      console.warn('No se pudo guardar en localStorage:', e);
    }
  }

  function getTenantsList() {
    const store = loadStore();
    return Object.values(store.tenants);
  }

  function getTenant(slug) {
    const store = loadStore();
    if (slug && store.tenants[slug]) {
      return store.tenants[slug];
    }
    const first = Object.values(store.tenants)[0];
    return first;
  }

  function updateTenant(slug, updater) {
    const store = loadStore();
    const tenant = store.tenants[slug];
    if (!tenant) return null;
    updater(tenant);
    saveStore(store);
    return tenant;
  }

  function getQuerySlug() {
    const params = new URLSearchParams(window.location.search);
    return params.get('slug') || 'la-canchita-fc';
  }

  function computeSlotPrice(tenant, courtType, dateStr, hour) {
    const base = tenant.pricing.base[courtType] || 30000;
    let multiplier = 1;
    const isNight = hour >= tenant.pricing.nightCutoffHour;
    const d = new Date(`${dateStr}T12:00:00`);
    const dayOfWeek = d.getDay();
    const isWeekend = dayOfWeek === 0 || dayOfWeek === 6;

    if (isNight) multiplier += tenant.pricing.nightSurchargePct / 100;
    if (isWeekend) multiplier += tenant.pricing.weekendSurchargePct / 100;

    const total = Math.round((base * multiplier) / 100) * 100;
    const deposit = Math.round((total * (tenant.pricing.depositPct / 100)) / 100) * 100;
    return { total, deposit, isNight, isWeekend };
  }

  /**
   * Libera automáticamente reservas temporales cuya ventana de 20 min venció
   */
  function purgeExpiredHolds(slug) {
    let releasedCount = 0;
    updateTenant(slug, (tenant) => {
      const now = Date.now();
      tenant.bookings = tenant.bookings.filter((b) => {
        if (b.status === 'pending' && b.holdExpiresAt && b.holdExpiresAt <= now) {
          releasedCount++;
          return false;
        }
        return true;
      });
    });
    return releasedCount;
  }

  function resetDemoData() {
    const seed = buildSeedData();
    saveStore(seed);
    return seed;
  }

  global.AppStore = {
    isoDateOffset,
    formatTimeNow,
    loadStore,
    saveStore,
    getTenantsList,
    getTenant,
    updateTenant,
    getQuerySlug,
    computeSlotPrice,
    purgeExpiredHolds,
    resetDemoData
  };
})(window);
