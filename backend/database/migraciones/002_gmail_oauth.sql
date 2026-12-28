-- =============================================================================
-- Turnero Adaptable · Migración 002: Gmail OAuth 2.0 por complejo
-- Ejecutar completo en Supabase > SQL Editor.
-- Guarda el refresh_token de Google cifrado (Fernet) por el backend para que
-- cada complejo envíe confirmaciones desde su propio Gmail sin compartir clave.
-- =============================================================================
begin;

create table if not exists public.credenciales_gmail (
  complejo_id           uuid primary key references public.complejos (id) on delete cascade,
  email                 text not null check (email = lower(email)),
  refresh_token_cifrado text not null,
  actualizado_en        timestamptz not null default now()
);

-- Misma protección RLS que el resto del esquema (Supabase API REST bloqueada).
alter table public.credenciales_gmail enable row level security;
do $$
begin
  if exists (select from pg_roles where rolname = 'anon') then
    revoke all on public.credenciales_gmail from anon, authenticated;
  end if;
end $$;

commit;
