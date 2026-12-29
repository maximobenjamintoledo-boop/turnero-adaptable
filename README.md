# ⚽ Turnero Adaptable

Plataforma SaaS multi-tenant (white-label) para la gestión y reserva online de canchas de **Fútbol 5, 7 y 11**.

🌐 **Demo online:** [https://turnero-adaptable-lilac.vercel.app/](https://turnero-adaptable-lilac.vercel.app/)  
🩺 **Estado de la API:** [https://turnero-adaptable-lilac.vercel.app/api/salud](https://turnero-adaptable-lilac.vercel.app/api/salud)

---

## ¿Qué es?

**Turnero Adaptable** es una plataforma web única donde distintos complejos deportivos pueden tener su propia página personalizada —con su logo, colores, modo claro/oscuro, horarios y precios— para gestionar sus alquileres desde un solo lugar.

## ¿Para qué sirve?

Sirve para terminar con el desorden de agendar turnos por WhatsApp:

- **Para los jugadores:** ver al instante qué canchas están libres y reservar en segundos desde el celular, sin registro obligatorio.
- **Para los dueños de complejos:** ahorrar tiempo, evitar reservas duplicadas en el mismo horario y reducir las cancelaciones a último momento.

## ¿Qué hace?

- **Disponibilidad en tiempo real:** muestra por día y cancha (`F5`, `F7`, `F11`) qué horarios están libres, ocupados o fijos.
- **Seña del 50% y retención de 20 min:** reserva con datos básicos (nombre, teléfono, Gmail y DNI); si no se paga, el lugar se libera solo a los 20 minutos.
- **Efectivo con chat integrado:** abre un chat directo con el dueño para acordar el pago, avisar cancelaciones o pedir cambios de horario.
- **Turnos fijos y precios dinámicos:** permite fijar tarifas por cancha, día o noche, bloquear fechas y gestionar turnos semanales (con aviso de 48 hs).
- **Confirmación por Gmail:** envía automáticamente el comprobante al cliente cuando se aprueba el turno.
- **Diseño adaptable:** cada complejo personaliza su logo, colores y modo claro/oscuro.

---

## Arquitectura del proyecto

```text
turnero-adaptable/
├── api/
│   └── index.py               # Entrypoint WSGI para Vercel (sirve Fronted/ y /api/*)
├── Fronted/
│   ├── templates/             # index.html, complejo.html, admin.html
│   └── static/
│       ├── css/               # tokens.css (:root), base.css, complejo.css, admin.css
│       ├── js/                # theme.js, data.js, components.js, complejo.js, admin.js
│       └── images/            # Logos y gráficos SVG
├── backend/
│   ├── app.py                 # Aplicación Pyramid WSGI + CORS + tareas en segundo plano
│   ├── config.py              # Configuración desde variables de entorno
│   ├── database/              # Conexión SQLAlchemy y migraciones SQL (Supabase)
│   ├── models/                # Complejo, CredencialesPago, CredencialesGmail, Cancha, Reserva, etc.
│   ├── routes/                # Endpoints públicos, admin, pagos, chat, turnos fijos y Gmail OAuth
│   ├── services/              # Lógica de reservas, precios, Mercado Pago, Gmail API y SMTP
│   └── scripts/               # Scripts de alta de complejos y generación de claves
├── pyproject.toml             # Dependencias y entrypoint para Vercel
├── requirements.txt           # Dependencias Python en la raíz
└── vercel.json                # Configuración de despliegue en Vercel
```

---

## Tecnologías principales

- **Frontend:** HTML5 semántico, CSS3 moderno (variables `:root`, mobile-first) y JavaScript vanilla modular.
- **Backend:** Python, Pyramid WSGI, SQLAlchemy 2, Pydantic, PyJWT, Argon2 y Fernet (`cryptography`).
- **Base de datos:** PostgreSQL alojado en **Supabase** (con migraciones SQL y RLS habilitado).
- **Integraciones:** **Google OAuth 2.0 / Gmail API** (con respaldo SMTP) y **Mercado Pago** (preferencias, webhook y verificación de pagos).
- **Despliegue:** **Vercel** (Python Serverless WSGI + entrega de frontend).

---

## Estado actual y próximos pasos

- [x] Interfaz SaaS multi-tenant white-label responsive (vista jugador + panel admin).
- [x] API Pyramid desplegada en Vercel y conectada a Supabase (`/api/salud` operativo).
- [x] Envío de correos por SMTP verificado e integración de Google OAuth 2.0 / Gmail API en el backend.
- [ ] Conectar las vistas del frontend con los endpoints reales de la API (login JWT, reservas, chat y botón *Conectar mi Gmail*).
- [ ] Configurar y probar el flujo completo de pagos con **Mercado Pago** en entorno HTTPS.
- [ ] Verificación de la app en Google Cloud para habilitar OAuth de Gmail en producción sin límite de usuarios de prueba.
