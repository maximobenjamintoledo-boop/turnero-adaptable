# Turnero Adaptable · Backend

API REST multi-tenant para alquiler de canchas. Python 3.11+, Pyramid, SQLAlchemy 2 y PostgreSQL (Supabase).

- [Puesta en marcha](#puesta-en-marcha)
- [1. Conectar Supabase](#1-conectar-supabase-postgresql)
- [2. Crear tu complejo y arrancar](#2-crear-tu-complejo-y-arrancar)
- [3. Conectar Mercado Pago](#3-conectar-mercado-pago)
- [4. Conectar Gmail](#4-conectar-gmail)
- [Estructura](#estructura)
- [Endpoints](#endpoints)
- [Decisiones de diseño](#decisiones-de-diseño)
- [Antes de producción](#antes-de-producción)

## Puesta en marcha

Todos los comandos van en PowerShell desde la carpeta raíz (`turnero adaptable`), no desde `backend`.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
Copy-Item backend/.env.example backend/.env
python -m backend.scripts.generar_claves
```

El último comando imprime `JWT_SECRET`, `CLAVE_CIFRADO` y `TAREAS_TOKEN`: pegalos en `backend/.env`.

Si PowerShell no deja activar el entorno, ejecutá antes
`Set-ExecutionPolicy -Scope Process RemoteSigned`.

> **Guardá una copia de `CLAVE_CIFRADO`.** Con ella se cifran las credenciales de Mercado Pago. Si se
> pierde, cada complejo tiene que volver a cargarlas.

## 1. Conectar Supabase (PostgreSQL)

1. Entrá a <https://supabase.com/dashboard> y creá un proyecto (**New project**). Región sugerida:
   *South America (São Paulo)*. Anotá la **Database password**.
2. Abrí **SQL Editor**, pegá todo el contenido de
   `backend/database/migraciones/001_esquema_inicial.sql` y tocá **Run**. Se ejecuta una sola vez.
3. Tocá **Connect** (arriba) y copiá la cadena de **Session pooler**. La conexión directa suele fallar
   en redes sin IPv6.
4. Pegala en `backend/.env` como `DATABASE_URL`, con tu contraseña en lugar de `[YOUR-PASSWORD]`:

   ```
   DATABASE_URL=postgresql://postgres.abcd1234:MiClave@aws-0-sa-east-1.pooler.supabase.com:5432/postgres
   ```

   Si la contraseña tiene símbolos hay que codificarlos (`@` → `%40`, `#` → `%23`, `/` → `%2F`). Lo más
   simple es usar una contraseña de letras y números.

En **Table Editor** tenés que ver 10 tablas con RLS activado. Es intencional que no tengan políticas:
así nadie puede leer los datos con la clave pública de Supabase. Solo entra este backend.

## 2. Crear tu complejo y arrancar

```powershell
python -m backend.scripts.crear_complejo --slug la-canchita-fc --nombre "La Canchita FC" --email tu@gmail.com --demo
python -m backend.app
```

El primero pide la contraseña del dueño. `--demo` carga 4 canchas y los recargos de noche y fin de semana.

Abrí <http://localhost:6543/api/salud>: si responde `{"ok": true}`, la API y la base están conectadas.

Para iniciar sesión y guardar el token en `$h` (se usa en el paso 3):

```powershell
$login = Invoke-RestMethod http://localhost:6543/api/auth/login -Method Post -ContentType application/json `
  -Body (@{ slug = "la-canchita-fc"; email = "tu@gmail.com"; password = "TU_CLAVE" } | ConvertTo-Json)
$h = @{ Authorization = "Bearer $($login.token)" }
```

## 3. Conectar Mercado Pago

Cada complejo cobra en **su propia cuenta**. Estos pasos se repiten por complejo.

### 3.1 Crear la aplicación

1. Entrá a <https://www.mercadopago.com.ar/developers/panel/app> con la cuenta que va a cobrar.
2. **Crear aplicación** → pagos online → **Checkout Pro**.
3. En **Credenciales de prueba** (o de producción) copiá el **Access Token**.

### 3.2 Darle a la API una dirección pública

Mercado Pago no puede llamar a `localhost`. Para probar, abrí un túnel con
[cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/):

```powershell
cloudflared tunnel --url http://localhost:6543
```

Poné la dirección `https://....trycloudflare.com` en `API_URL` de `backend/.env` y reiniciá la API.
La dirección cambia cada vez que abrís el túnel.

### 3.3 Configurar el webhook

1. Pedí la URL exacta de tu complejo (campo `webhook_mercado_pago`):

   ```powershell
   (Invoke-RestMethod http://localhost:6543/api/admin/complejo -Headers $h).webhook_mercado_pago
   ```

2. En tu aplicación de Mercado Pago: **Webhooks** → **Configurar notificaciones**. Pegá esa URL, elegí
   el evento **Pagos** y guardá.
3. Copiá la **clave secreta** que aparece.

### 3.4 Guardar las credenciales

```powershell
Invoke-RestMethod http://localhost:6543/api/admin/complejo/credenciales-pago -Method Put -Headers $h `
  -ContentType application/json `
  -Body (@{ access_token = "TU_ACCESS_TOKEN"; webhook_secret = "TU_CLAVE_SECRETA" } | ConvertTo-Json)
```

Se guardan cifradas y ningún endpoint las devuelve.

### 3.5 Probar

- **Simular notificación** en el panel de Webhooks tiene que dar **200**. Un **401** indica que la clave
  secreta no coincide.
- Para un pago completo, creá una cuenta de prueba **comprador** en la aplicación y pagá con las
  [tarjetas de prueba](https://www.mercadopago.com.ar/developers/es/docs/checkout-pro/additional-content/your-integrations/test/cards).
  No pagues con la misma cuenta que cobra.
- Sin túnel también se puede probar: después de pagar, llamá a `POST .../pago/verificar`, que consulta
  el pago directamente.

## 4. Conectar Gmail

1. Activá la **verificación en dos pasos** en <https://myaccount.google.com/security>.
2. Creá una contraseña en <https://myaccount.google.com/apppasswords>.
3. En `backend/.env` completá `SMTP_USUARIO` (tu Gmail) y `SMTP_PASSWORD` (los 16 caracteres).

Gmail personal limita los envíos (unos 500 por día). Para más volumen, usá un proveedor transaccional:
solo cambian las variables `SMTP_*`.

## Estructura

```
backend/
├── app.py                 arranque, CORS y JSON
├── config.py              variables de entorno
├── esquemas.py            validación de entrada
├── database/
│   ├── connection.py      motor y sesión por request
│   └── migraciones/       scripts SQL, numerados
├── models/                tablas (SQLAlchemy)
├── services/              reglas de negocio
│   ├── reserva_service.py       bloqueo de 20 min, estados, disponibilidad
│   ├── turno_fijo_service.py    semanales y regla de 48 h
│   ├── precio_service.py        tarifas dinámicas y seña
│   ├── mercadopago_service.py   preferencia, firma y pagos
│   ├── email_service.py         confirmaciones con reintento
│   ├── tareas_service.py        limpieza periódica
│   └── seguridad.py             contraseñas, JWT, cifrado
├── routes/                endpoints
├── scripts/               alta de complejos y claves
└── tests/
```

Un cambio en la base va en un archivo nuevo (`002_...sql`); no se edita el que ya se ejecutó.

## Endpoints

### Cliente

Al crear una reserva se devuelve un `token` por única vez. Los demás pedidos sobre ella lo llevan en el
header `X-Reserva-Token`.

| Método | Ruta | Uso |
|---|---|---|
| GET | `/api/complejos` | Directorio |
| GET | `/api/c/{slug}` | Datos, marca y canchas |
| GET | `/api/c/{slug}/disponibilidad?fecha=AAAA-MM-DD&tipo=F5` | Grilla con precios |
| POST | `/api/c/{slug}/reservas` | Reservar (retiene 20 minutos) |
| GET | `/api/c/{slug}/reservas/{id}` | Estado |
| POST | `/api/c/{slug}/reservas/{id}/pago` | Link de Mercado Pago por el 50% |
| POST | `/api/c/{slug}/reservas/{id}/pago/verificar` | Consultar si se acreditó |
| POST | `/api/c/{slug}/reservas/{id}/cancelar` | Cancelar si está pendiente |
| GET, POST | `/api/c/{slug}/reservas/{id}/mensajes?desde_id=N` | Chat |
| POST | `/api/c/{slug}/turnos-fijos/{id}/ausencias` | Avisar que no van (48 h) |

```json
POST /api/c/la-canchita-fc/reservas
{"cancha_id": "...", "fecha": "2027-01-15", "hora_inicio": "20:00", "nombre": "Lucas Fernández",
 "telefono": "11 6789-2311", "email": "lucas@gmail.com", "documento": "40128733", "metodo_pago": "pasarela"}
```

### Panel

`POST /api/auth/login` con `slug`, `email` y `password`; después, header `Authorization: Bearer <token>`
(dura 8 horas). Lo marcado con * es solo para el dueño.

| Método | Ruta (`/api/admin/...`) | Uso |
|---|---|---|
| GET, PATCH* | `complejo` | Marca, horarios y políticas |
| PUT* | `complejo/credenciales-pago` | Mercado Pago |
| GET*, POST* | `usuarios` | Empleados |
| GET, POST, PATCH `/{id}` | `canchas` | Canchas y precio base |
| GET, POST, DELETE `/{id}` | `tarifas` | Recargos por hora, día o feriado |
| GET, POST, DELETE `/{id}` | `dias-bloqueados` | Días cerrados |
| GET, POST | `reservas?desde=&hasta=&estado=` | Agenda, turno manual o bloqueo |
| POST | `reservas/{id}/aprobar` | `{"condicion": "sena_recibida"}` o `"paga_al_llegar"` |
| POST | `reservas/{id}/cancelar` | `{"motivo": "...", "reembolsar": true}` |
| POST | `reservas/{id}/reprogramar` | Nueva fecha, hora o cancha |
| GET | `chats` | Bandeja con no leídos |
| GET, POST | `reservas/{id}/mensajes` | Chat |
| GET, POST, DELETE `/{id}` | `turnos-fijos` | Semanales |
| POST | `turnos-fijos/{id}/ausencias` | Registrar una ausencia |
| GET | `pagos?estado=a_reembolsar` | Pagos que hay que devolver |

Los errores tienen siempre la forma `{"error": "horario_ocupado", "mensaje": "..."}`.
Días de la semana: 0 = domingo … 6 = sábado.

## Decisiones de diseño

- **Dos reservas a la vez.** Se bloquea la fila de la cancha mientras se reserva y, además, la constraint
  `reservas_sin_superposicion` impide en la base que se pisen dos turnos vivos.
- **Vencimiento.** Un turno vencido se muestra libre y se puede tomar al instante, aunque la limpieza
  (cada 60 s) todavía no haya corrido.
- **Pago tardío.** Si el pago llega vencidos los 20 minutos y el horario sigue libre, se confirma. Si lo
  tomó otro, queda como `a_reembolsar`. La devolución la hace el dueño desde Mercado Pago: el sistema
  no mueve dinero por su cuenta.
- **Sin Rapipago, Pago Fácil ni cajero.** Se acreditan mucho después de los 20 minutos.
- **Webhook.** Se valida la firma y el pago se vuelve a leer de Mercado Pago; el contenido recibido
  nunca se usa para confirmar.
- **Aislamiento.** El panel toma el complejo del JWT, no de la URL. En la base, las claves foráneas
  compuestas impiden cruzar datos de dos complejos.
- **Turnos fijos.** Se guardan como reservas de las próximas 8 semanas. Con menos de 48 h de aviso la
  ausencia se registra con `cancelacion_fuera_de_termino`.
- **Recargos.** Se suman (20% + 15% = 35%).

## Antes de producción

- Limitar intentos de login y de reservas por IP en el proxy o CDN: la API no lo hace.
- Servir la API por HTTPS y cargar `API_URL`, `FRONTEND_URL` y `CORS_ORIGENES` reales.
- Conectar el frontend, que hoy guarda los datos en `localStorage`.
- Subir los logos a un almacenamiento (por ejemplo Supabase Storage) y guardar la URL: `logo_url` no
  acepta la imagen embebida que genera hoy el panel.

## Tests

Necesitan un PostgreSQL de prueba, **nunca** el de Supabase, porque escriben datos.

```powershell
pip install -r backend/requirements-dev.txt
$env:TEST_DATABASE_URL = "postgresql://postgres:clave@localhost:5432/turnero_test"
python -m pytest backend/tests
```
