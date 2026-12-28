-- =============================================================================
-- Turnero Adaptable · Esquema inicial (PostgreSQL 15+ / Supabase)
-- Ejecutar completo, una sola vez, en Supabase > SQL Editor.
-- Es transaccional: si algo falla no queda nada a medias.
-- =============================================================================
begin;

create schema if not exists extensions;
-- btree_gist permite combinar "=" (cancha) con "&&" (rango horario) en EXCLUDE.
create extension if not exists btree_gist with schema extensions;
set local search_path = public, extensions;

-- ---------------------------------------------------------------- complejos --
create table public.complejos (
  id                    uuid primary key default gen_random_uuid(),
  slug                  text not null unique check (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  nombre                text not null,
  descripcion           text not null default '',
  direccion             text not null default '',
  telefono              text not null default '',
  email_contacto        text,
  servicios             text[] not null default '{}',
  -- Marca
  logo_url              text,
  color_primario        text not null default '#0f9d6e' check (color_primario ~ '^#[0-9a-fA-F]{6}$'),
  color_secundario      text not null default '#0f2922' check (color_secundario ~ '^#[0-9a-fA-F]{6}$'),
  tema                  text not null default 'light' check (tema in ('light', 'dark')),
  -- Agenda. hora_cierre = 00:00 significa medianoche (24 hs).
  zona_horaria          text not null default 'America/Argentina/Buenos_Aires',
  hora_apertura         time not null default '14:00',
  hora_cierre           time not null default '23:00',
  duracion_turno_min    smallint not null default 60 check (duracion_turno_min between 30 and 180),
  -- Máximo 56: es el horizonte con el que se generan los turnos fijos.
  dias_anticipacion_max smallint not null default 30 check (dias_anticipacion_max between 1 and 56),
  -- Políticas de pago
  acepta_pasarela       boolean not null default true,
  acepta_efectivo       boolean not null default true,
  horas_aviso_fijos     smallint not null default 48 check (horas_aviso_fijos >= 0),
  activo                boolean not null default true,
  creado_en             timestamptz not null default now(),
  check (hora_cierre > hora_apertura or hora_cierre = '00:00')
);

-- Aparte de `complejos` para que un SELECT del complejo nunca arrastre secretos.
-- Los valores se guardan cifrados (Fernet) por el backend.
create table public.credenciales_pago (
  complejo_id              uuid primary key references public.complejos (id) on delete cascade,
  mp_access_token_cifrado  text not null,
  mp_webhook_secret_cifrado text not null,
  actualizado_en           timestamptz not null default now()
);

-- ----------------------------------------------------------- usuarios_admin --
create table public.usuarios_admin (
  id            uuid primary key default gen_random_uuid(),
  complejo_id   uuid not null references public.complejos (id) on delete cascade,
  email         text not null check (email = lower(email)),
  nombre        text not null,
  password_hash text not null,
  rol           text not null default 'empleado' check (rol in ('dueno', 'empleado')),
  activo        boolean not null default true,
  creado_en     timestamptz not null default now(),
  unique (complejo_id, email)
);

-- ------------------------------------------------------------------ canchas --
create table public.canchas (
  id          uuid primary key default gen_random_uuid(),
  complejo_id uuid not null references public.complejos (id) on delete cascade,
  nombre      text not null,
  tipo        text not null check (tipo in ('F5', 'F7', 'F11')),
  superficie  text not null default '',
  techada     boolean not null default false,
  precio_base numeric(12, 2) not null check (precio_base >= 0),
  activa      boolean not null default true,
  creado_en   timestamptz not null default now(),
  unique (complejo_id, nombre),
  -- Destino de las FK compuestas: impide mezclar datos de dos complejos.
  unique (complejo_id, id)
);

-- -------------------------------------------------------- tarifas_dinamicas --
-- Un filtro NULL significa "aplica a todos". dias_semana: 0=domingo ... 6=sábado.
create table public.tarifas_dinamicas (
  id          uuid primary key default gen_random_uuid(),
  complejo_id uuid not null references public.complejos (id) on delete cascade,
  cancha_id   uuid,
  tipo_cancha text check (tipo_cancha in ('F5', 'F7', 'F11')),
  nombre      text not null,
  dias_semana smallint[] check (dias_semana <@ array[0,1,2,3,4,5,6]::smallint[] and cardinality(dias_semana) > 0),
  fecha       date,                       -- feriados o fechas especiales
  hora_desde  time,
  hora_hasta  time,                       -- <= hora_desde: cruza la medianoche
  tipo_ajuste text not null check (tipo_ajuste in ('porcentaje', 'monto', 'precio_fijo')),
  valor       numeric(12, 2) not null,
  prioridad   smallint not null default 0, -- desempata entre varios 'precio_fijo'
  activa      boolean not null default true,
  foreign key (complejo_id, cancha_id) references public.canchas (complejo_id, id) on delete cascade,
  check ((hora_desde is null) = (hora_hasta is null)),
  check (tipo_ajuste <> 'precio_fijo' or valor >= 0)
);
create index on public.tarifas_dinamicas (complejo_id) where activa;

-- ---------------------------------------------------------- dias_bloqueados --
create table public.dias_bloqueados (
  id          uuid primary key default gen_random_uuid(),
  complejo_id uuid not null references public.complejos (id) on delete cascade,
  fecha       date not null,
  motivo      text not null default '',
  unique (complejo_id, fecha)
);

-- ------------------------------------------------------------- turnos_fijos --
create table public.turnos_fijos (
  id                uuid primary key default gen_random_uuid(),
  complejo_id       uuid not null references public.complejos (id) on delete cascade,
  cancha_id         uuid not null,
  equipo            text not null,
  cliente_nombre    text not null,
  cliente_telefono  text not null,
  cliente_email     text,
  dia_semana        smallint not null check (dia_semana between 0 and 6),
  hora_inicio       time not null,
  hora_fin          time not null,
  precio_por_turno  numeric(12, 2) check (precio_por_turno >= 0), -- NULL: según tarifas
  fecha_desde       date not null default current_date,
  token_hash        text not null,
  activo            boolean not null default true,
  creado_en         timestamptz not null default now(),
  franja            int4range not null generated always as (int4range(
                      (extract(hour from hora_inicio) * 60 + extract(minute from hora_inicio))::int,
                      (extract(hour from hora_fin) * 60 + extract(minute from hora_fin))::int
                        + case when hora_fin <= hora_inicio then 1440 else 0 end)) stored,
  unique (complejo_id, id),
  foreign key (complejo_id, cancha_id) references public.canchas (complejo_id, id),
  constraint turnos_fijos_sin_superposicion
    exclude using gist (cancha_id with =, dia_semana with =, franja with &&) where (activo)
);
create index on public.turnos_fijos (complejo_id) where activo;

-- ----------------------------------------------------------------- reservas --
create table public.reservas (
  id                 uuid primary key default gen_random_uuid(),
  numero             bigint generated always as identity (start with 1001) unique,
  complejo_id        uuid not null references public.complejos (id) on delete cascade,
  cancha_id          uuid not null,
  origen             text not null default 'online' check (origen in ('online', 'manual', 'fijo', 'bloqueo')),
  turno_fijo_id      uuid,
  fecha_turno_fijo   date,                -- fecha original, aunque se reprograme
  cliente_nombre     text not null,
  cliente_telefono   text not null default '',
  cliente_email      text,
  cliente_documento  text,
  fecha              date not null,
  hora_inicio        time not null,
  hora_fin           time not null,       -- 00:00 = medianoche del día siguiente
  periodo            tsrange not null generated always as (tsrange(
                       fecha + hora_inicio,
                       fecha + hora_fin
                         + case when hora_fin <= hora_inicio then interval '1 day' else interval '0' end
                     )) stored,
  precio_total       numeric(12, 2) not null check (precio_total >= 0),
  sena_monto         numeric(12, 2) not null,
  monto_abonado      numeric(12, 2) not null default 0 check (monto_abonado >= 0),
  metodo_pago        text check (metodo_pago in ('pasarela', 'efectivo')),
  estado             text not null default 'pendiente_pago'
                       check (estado in ('pendiente_pago', 'confirmado', 'cancelado', 'expirado')),
  expira_en          timestamptz,
  confirmado_en      timestamptz,
  cancelacion_fuera_de_termino boolean not null default false,
  token_hash         text,                -- sha256 del token que recibe el cliente
  mp_preferencia_id  text,
  mp_init_point      text,
  -- Bandeja de salida del correo de confirmación
  email_estado       text not null default 'no_aplica'
                       check (email_estado in ('no_aplica', 'pendiente', 'enviado', 'fallido')),
  email_intentos     smallint not null default 0,
  email_proximo_intento timestamptz not null default now(),
  creado_en          timestamptz not null default now(),

  unique (complejo_id, id),
  unique (turno_fijo_id, fecha_turno_fijo),
  foreign key (complejo_id, cancha_id) references public.canchas (complejo_id, id),
  foreign key (complejo_id, turno_fijo_id) references public.turnos_fijos (complejo_id, id),
  constraint sena_es_50_por_ciento check (sena_monto = round(precio_total * 0.5, 2)),
  check (estado <> 'pendiente_pago' or expira_en is not null),
  check (origen <> 'online' or (cliente_email is not null and cliente_documento is not null
                                and token_hash is not null)),
  check (origen = 'bloqueo' or metodo_pago is not null),
  check ((turno_fijo_id is null) = (fecha_turno_fijo is null)),

  -- GARANTÍA ANTI-SUPERPOSICIÓN: dos reservas vivas no pueden pisarse en una
  -- cancha, sin importar cuántos procesos escriban a la vez.
  constraint reservas_sin_superposicion
    exclude using gist (cancha_id with =, periodo with &&)
    where (estado in ('pendiente_pago', 'confirmado'))
);
create index on public.reservas (complejo_id, fecha);
create index on public.reservas (expira_en) where estado = 'pendiente_pago';
create index on public.reservas (email_proximo_intento) where email_estado = 'pendiente';

-- -------------------------------------------------------------------- pagos --
-- Un registro por pago de Mercado Pago. UNIQUE hace idempotente al webhook.
create table public.pagos (
  id             uuid primary key default gen_random_uuid(),
  complejo_id    uuid not null references public.complejos (id) on delete cascade,
  reserva_id     uuid not null,
  mp_payment_id  text not null,
  monto          numeric(12, 2) not null,
  estado         text not null check (estado in ('pendiente', 'acreditado', 'rechazado', 'a_reembolsar', 'reembolsado')),
  estado_mp      text not null,
  detalle        text not null default '',
  creado_en      timestamptz not null default now(),
  actualizado_en timestamptz not null default now(),
  unique (complejo_id, mp_payment_id),
  foreign key (complejo_id, reserva_id) references public.reservas (complejo_id, id) on delete cascade
);
create index on public.pagos (reserva_id);

-- ------------------------------------------------------------ mensajes_chat --
create table public.mensajes_chat (
  id          bigint generated always as identity primary key,
  complejo_id uuid not null references public.complejos (id) on delete cascade,
  reserva_id  uuid not null,
  remitente   text not null check (remitente in ('cliente', 'dueno', 'sistema')),
  tipo        text not null default 'texto' check (tipo in ('texto', 'cancelacion', 'reprogramacion')),
  texto       text not null check (char_length(texto) between 1 and 2000),
  leido       boolean not null default false,
  creado_en   timestamptz not null default now(),
  foreign key (complejo_id, reserva_id) references public.reservas (complejo_id, id) on delete cascade
);
create index on public.mensajes_chat (reserva_id, id);
create index on public.mensajes_chat (complejo_id) where not leido;

-- ---------------------------------------------------------------- seguridad --
-- Supabase publica el esquema `public` en su API REST. Con RLS activo y sin
-- políticas, las claves anon/authenticated no pueden leer ni escribir nada.
-- El backend entra con el rol dueño de las tablas, al que RLS no afecta.
do $$
declare t text;
begin
  foreach t in array array['complejos', 'credenciales_pago', 'usuarios_admin', 'canchas',
                           'tarifas_dinamicas', 'dias_bloqueados', 'turnos_fijos', 'reservas',
                           'pagos', 'mensajes_chat'] loop
    execute format('alter table public.%I enable row level security', t);
    if exists (select from pg_roles where rolname = 'anon') then
      execute format('revoke all on public.%I from anon, authenticated', t);
    end if;
  end loop;
end $$;

commit;
