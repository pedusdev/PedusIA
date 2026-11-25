-- =====================================================================
-- PedusGPT — Esquema completo de Supabase
-- Ejecuta este archivo ENTERO en: Supabase → SQL Editor → New query → Run
-- Es idempotente: puedes volver a ejecutarlo sin romper nada.
--
-- Mejoras respecto al esquema base:
--  * Las políticas de admin usan una función SECURITY DEFINER (is_admin)
--    para evitar el error "infinite recursion detected in policy".
--  * Un trigger impide que un usuario se cambie a sí mismo el rol, el
--    baneo o los contadores usando la anon key directamente.
--  * Incremento ATÓMICO del contador diario de PRO ULTRA (sin carreras).
--  * Columnas extra: default_model, last_seen_at, file_text, extracted_text.
-- =====================================================================

create extension if not exists pgcrypto;

-- ---------------------------------------------------------------------
-- TABLAS
-- ---------------------------------------------------------------------
create table if not exists public.profiles (
    id uuid references auth.users(id) on delete cascade primary key,
    email text not null,
    display_name text default 'Usuario',
    avatar_url text default null,
    bio text default '',
    favorite_animal text default '',
    interests text default '',
    role text default 'user' check (role in ('user', 'max', 'admin', 'owner')),
    daily_405b_requests integer default 0,
    last_405b_reset date default ((now() at time zone 'utc')::date),
    preferred_language text default 'es',
    preferred_theme text default 'light',
    default_model text default 'pedus-gpt-2',
    is_banned boolean default false,
    ban_reason text default null,
    last_seen_at timestamptz default null,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- Columnas nuevas (por si la tabla ya existía con el esquema base)
alter table public.profiles add column if not exists default_model text default 'pedus-gpt-2';
alter table public.profiles add column if not exists last_seen_at timestamptz default null;
-- Contador diario de PedusCode (agente de código, Plan MAX)
alter table public.profiles add column if not exists daily_code_runs integer default 0;
alter table public.profiles add column if not exists last_code_reset date default ((now() at time zone 'utc')::date);
-- PedusNotes (acciones de IA al día) y avisos/actualizaciones vistos
alter table public.profiles add column if not exists daily_notes_actions integer default 0;
alter table public.profiles add column if not exists last_notes_reset date default ((now() at time zone 'utc')::date);
alter table public.profiles add column if not exists announcements_seen_at timestamptz default null;
-- Contador diario del esfuerzo UltraMAX (borrador + revisión + respuesta final)
alter table public.profiles add column if not exists daily_ultramax_runs integer default 0;
alter table public.profiles add column if not exists last_ultramax_reset date default ((now() at time zone 'utc')::date);
-- Contador diario de la búsqueda web automática
alter table public.profiles add column if not exists daily_search_requests integer default 0;
alter table public.profiles add column if not exists last_search_reset date default ((now() at time zone 'utc')::date);

create table if not exists public.conversations (
    id uuid default gen_random_uuid() primary key,
    user_id uuid references public.profiles(id) on delete cascade,
    title text default 'Nueva conversación',
    model_used text default 'pedus-gpt-2',
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

create table if not exists public.messages (
    id uuid default gen_random_uuid() primary key,
    conversation_id uuid references public.conversations(id) on delete cascade,
    role text not null check (role in ('user', 'assistant', 'system')),
    content text not null,
    file_url text default null,
    file_type text default null,
    file_name text default null,
    file_text text default null,        -- texto extraído del PDF/TXT adjunto (contexto del modelo)
    liked boolean default null,
    created_at timestamptz default now()
);
alter table public.messages add column if not exists file_text text default null;
-- Modo pensar: razonamiento visible, tiempo pensando y nivel de esfuerzo; skills usadas
alter table public.messages add column if not exists reasoning text default null;
alter table public.messages add column if not exists thinking_ms integer default null;
alter table public.messages add column if not exists effort text default null;
alter table public.messages add column if not exists skills jsonb default null;
-- Fuentes de la búsqueda web usadas en la respuesta
alter table public.messages add column if not exists sources jsonb default null;
-- Varios adjuntos por mensaje (imágenes, PDF, texto): [{id, file_url, file_type, file_name, file_size, has_text}]
alter table public.messages add column if not exists files jsonb default null;

create table if not exists public.uploaded_files (
    id uuid default gen_random_uuid() primary key,
    user_id uuid references public.profiles(id) on delete cascade,
    message_id uuid references public.messages(id) on delete cascade,
    file_name text not null,
    file_url text not null,
    file_type text not null,
    file_size integer,
    extracted_text text default null,
    created_at timestamptz default now()
);
alter table public.uploaded_files add column if not exists extracted_text text default null;

-- Skills: instrucciones especializadas creadas por el usuario o importadas de GitHub (Plan MAX)
create table if not exists public.skills (
    id uuid default gen_random_uuid() primary key,
    user_id uuid not null references public.profiles(id) on delete cascade,
    name text not null check (name ~ '^[a-z0-9][a-z0-9-]{0,39}$'),   -- identificador: profe-mates
    title text not null check (char_length(title) between 1 and 60),
    emoji text not null default '🧩',
    description text not null default '' check (char_length(description) <= 500),
    instructions text not null check (char_length(instructions) <= 30000),
    resources jsonb not null default '[]'::jsonb,                      -- [{path, content}] de referencia
    source_url text default null,                                      -- origen en GitHub (si se importó)
    enabled boolean not null default true,                             -- activa en el chat
    auto boolean not null default true,                                -- la IA la elige sola si encaja
    uses integer not null default 0,
    created_at timestamptz default now(),
    updated_at timestamptz default now(),
    unique (user_id, name)
);

-- Sugerencias y bugs que envían los usuarios (las gestionan admin y owner)
create table if not exists public.feedback (
    id uuid default gen_random_uuid() primary key,
    user_id uuid references public.profiles(id) on delete set null,
    user_email text,
    user_name text,
    kind text not null default 'suggestion' check (kind in ('suggestion', 'bug', 'other')),
    title text not null check (char_length(title) between 3 and 120),
    message text not null check (char_length(message) between 10 and 4000),
    context jsonb not null default '{}'::jsonb,                        -- navegador, página, modelo...
    status text not null default 'new' check (status in ('new', 'reviewing', 'planned', 'done', 'rejected')),
    admin_note text default null check (admin_note is null or char_length(admin_note) <= 1000),
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- Índices
create index if not exists idx_feedback_created on public.feedback (created_at desc);
create index if not exists idx_feedback_user on public.feedback (user_id, created_at desc);
create index if not exists idx_feedback_status on public.feedback (status);
create index if not exists idx_conversations_user_updated on public.conversations (user_id, updated_at desc);
create index if not exists idx_messages_conversation_created on public.messages (conversation_id, created_at);
create index if not exists idx_uploaded_files_user on public.uploaded_files (user_id);
create index if not exists idx_profiles_role on public.profiles (role);
create index if not exists idx_profiles_last_seen on public.profiles (last_seen_at);
create index if not exists idx_skills_user on public.skills (user_id, enabled);

-- ---------------------------------------------------------------------
-- FUNCIONES AUXILIARES
-- ---------------------------------------------------------------------

-- ¿El usuario actual es admin u owner? (SECURITY DEFINER evita recursión en RLS)
create or replace function public.is_admin()
returns boolean
language sql
security definer
stable
set search_path = public
as $$
    select exists (
        select 1 from public.profiles
        where id = auth.uid() and role in ('admin', 'owner')
    );
$$;

-- updated_at automático
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at := now();
    return new;
end;
$$;

-- Protege columnas sensibles: un usuario normal (anon/authenticated) no puede
-- cambiar su rol, baneo, contadores ni email. El backend usa la service key.
create or replace function public.protect_profile_columns()
returns trigger
language plpgsql
as $$
begin
    if current_user in ('anon', 'authenticated') then
        new.role := old.role;
        new.is_banned := old.is_banned;
        new.ban_reason := old.ban_reason;
        new.daily_405b_requests := old.daily_405b_requests;
        new.last_405b_reset := old.last_405b_reset;
        new.daily_code_runs := old.daily_code_runs;
        new.last_code_reset := old.last_code_reset;
        new.daily_ultramax_runs := old.daily_ultramax_runs;
        new.last_ultramax_reset := old.last_ultramax_reset;
        new.daily_search_requests := old.daily_search_requests;
        new.last_search_reset := old.last_search_reset;
        new.daily_notes_actions := old.daily_notes_actions;
        new.last_notes_reset := old.last_notes_reset;
        new.email := old.email;
        new.id := old.id;
    end if;
    new.updated_at := now();
    return new;
end;
$$;

drop trigger if exists protect_profile_columns on public.profiles;
create trigger protect_profile_columns
    before update on public.profiles
    for each row execute function public.protect_profile_columns();

drop trigger if exists skills_updated_at on public.skills;
create trigger skills_updated_at
    before update on public.skills
    for each row execute function public.set_updated_at();

drop trigger if exists conversations_updated_at on public.conversations;
create trigger conversations_updated_at
    before update on public.conversations
    for each row
    when (new.updated_at is not distinct from old.updated_at)
    execute function public.set_updated_at();

-- ---------------------------------------------------------------------
-- PERMISOS DE LA DATA API (obligatorio desde 2026)
-- Supabase ya no da permisos automáticos sobre las tablas nuevas de
-- "public" (proyectos nuevos desde el 30/05/2026 y todos desde el
-- 30/10/2026). Sin esto el backend recibe: "permission denied for table".
-- El backend usa la secret key (rol service_role) para todo; el navegador
-- nunca lee las tablas directamente, así que anon/authenticated no
-- necesitan acceso (más seguro).
-- ---------------------------------------------------------------------
grant usage on schema public to service_role;
grant select, insert, update, delete on table
    public.profiles, public.conversations, public.messages, public.uploaded_files, public.skills, public.feedback
    to service_role;
grant usage, select on all sequences in schema public to service_role;

revoke all on table
    public.profiles, public.conversations, public.messages, public.uploaded_files, public.skills, public.feedback
    from anon, authenticated;

-- ---------------------------------------------------------------------
-- ROW LEVEL SECURITY
-- ---------------------------------------------------------------------
alter table public.profiles enable row level security;
alter table public.conversations enable row level security;
alter table public.messages enable row level security;
alter table public.uploaded_files enable row level security;
alter table public.skills enable row level security;
-- feedback: sin políticas -> solo el backend (service_role) puede leerla y escribirla
alter table public.feedback enable row level security;

-- Perfiles
drop policy if exists "Users can view own profile" on public.profiles;
create policy "Users can view own profile" on public.profiles
    for select using (auth.uid() = id);

drop policy if exists "Users can update own profile" on public.profiles;
create policy "Users can update own profile" on public.profiles
    for update using (auth.uid() = id);

drop policy if exists "Admins can view all profiles" on public.profiles;
create policy "Admins can view all profiles" on public.profiles
    for select using (public.is_admin());

-- (Las modificaciones de admin pasan por el backend con la service key,
--  que aplica las reglas de jerarquía. No se permite UPDATE directo de admins.)
drop policy if exists "Admins can update all profiles" on public.profiles;

-- Conversaciones
drop policy if exists "Users can view own conversations" on public.conversations;
create policy "Users can view own conversations" on public.conversations
    for select using (auth.uid() = user_id);

drop policy if exists "Users can create conversations" on public.conversations;
create policy "Users can create conversations" on public.conversations
    for insert with check (auth.uid() = user_id);

drop policy if exists "Users can delete own conversations" on public.conversations;
create policy "Users can delete own conversations" on public.conversations
    for delete using (auth.uid() = user_id);

drop policy if exists "Users can update own conversations" on public.conversations;
create policy "Users can update own conversations" on public.conversations
    for update using (auth.uid() = user_id);

-- Mensajes
drop policy if exists "Users can view own messages" on public.messages;
create policy "Users can view own messages" on public.messages
    for select using (
        conversation_id in (select id from public.conversations where user_id = auth.uid())
    );

drop policy if exists "Users can create messages" on public.messages;
create policy "Users can create messages" on public.messages
    for insert with check (
        conversation_id in (select id from public.conversations where user_id = auth.uid())
    );

drop policy if exists "Users can update own messages" on public.messages;
create policy "Users can update own messages" on public.messages
    for update using (
        conversation_id in (select id from public.conversations where user_id = auth.uid())
    );

drop policy if exists "Users can delete own messages" on public.messages;
create policy "Users can delete own messages" on public.messages
    for delete using (
        conversation_id in (select id from public.conversations where user_id = auth.uid())
    );

-- Archivos
drop policy if exists "Users can view own files" on public.uploaded_files;
create policy "Users can view own files" on public.uploaded_files
    for select using (auth.uid() = user_id);

drop policy if exists "Users can create own files" on public.uploaded_files;
create policy "Users can create own files" on public.uploaded_files
    for insert with check (auth.uid() = user_id);

drop policy if exists "Users can delete own files" on public.uploaded_files;
create policy "Users can delete own files" on public.uploaded_files
    for delete using (auth.uid() = user_id);

-- Skills (el backend usa la service key; estas políticas solo protegen el acceso directo)
drop policy if exists "Users can view own skills" on public.skills;
create policy "Users can view own skills" on public.skills
    for select using (auth.uid() = user_id);

-- ---------------------------------------------------------------------
-- PERFIL AUTOMÁTICO AL REGISTRARSE (email o Google)
-- ---------------------------------------------------------------------
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    -- Nunca bloquear el registro: si el perfil no se puede crear aquí, el backend lo crea
    -- automáticamente en el primer inicio de sesión (get_or_create_profile).
    begin
        insert into public.profiles (id, email, display_name, avatar_url)
        values (
            new.id,
            new.email,
            left(coalesce(
                nullif(new.raw_user_meta_data->>'full_name', ''),
                nullif(new.raw_user_meta_data->>'name', ''),
                split_part(new.email, '@', 1)
            ), 60),
            coalesce(new.raw_user_meta_data->>'avatar_url', new.raw_user_meta_data->>'picture')
        )
        on conflict (id) do nothing;
    exception when others then
        raise warning 'handle_new_user: no se pudo crear el perfil de %: %', new.email, sqlerrm;
    end;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();

-- ---------------------------------------------------------------------
-- LÍMITE DIARIO DE PEDUSGPT 2 PRO ULTRA (reinicio 00:00 UTC)
-- ---------------------------------------------------------------------

-- Consume 1 petición de forma atómica. Devuelve el nuevo contador,
-- o -1 si el usuario ya alcanzó el límite de hoy.
create or replace function public.consume_405b_request(p_user_id uuid, p_limit integer)
returns integer
language plpgsql
security definer
set search_path = public
as $$
declare
    v_today date := (now() at time zone 'utc')::date;
    v_count integer;
begin
    update public.profiles
    set daily_405b_requests = case
            when last_405b_reset is null or last_405b_reset < v_today then 1
            else daily_405b_requests + 1
        end,
        last_405b_reset = v_today
    where id = p_user_id
      and (last_405b_reset is null or last_405b_reset < v_today or daily_405b_requests < p_limit)
    returning daily_405b_requests into v_count;

    if not found then
        return -1;
    end if;
    return v_count;
end;
$$;

-- Devuelve una petición (si Groq falló antes de responder)
create or replace function public.refund_405b_request(p_user_id uuid)
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
    update public.profiles
    set daily_405b_requests = greatest(0, daily_405b_requests - 1)
    where id = p_user_id
      and last_405b_reset = (now() at time zone 'utc')::date;
end;
$$;

-- Resetea todos los contadores de días anteriores
create or replace function public.reset_daily_405b_requests()
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
    update public.profiles
    set daily_405b_requests = 0,
        last_405b_reset = (now() at time zone 'utc')::date
    where last_405b_reset < (now() at time zone 'utc')::date;
end;
$$;

-- Solo el backend (service_role) puede ejecutar estas funciones
revoke execute on function public.consume_405b_request(uuid, integer) from public, anon, authenticated;
revoke execute on function public.refund_405b_request(uuid) from public, anon, authenticated;
revoke execute on function public.reset_daily_405b_requests() from public, anon, authenticated;
grant execute on function public.consume_405b_request(uuid, integer) to service_role;
grant execute on function public.refund_405b_request(uuid) to service_role;
grant execute on function public.reset_daily_405b_requests() to service_role;

-- ---------------------------------------------------------------------
-- LÍMITE DIARIO DE PEDUSCODE (reinicio 00:00 UTC)
-- ---------------------------------------------------------------------

-- Consume 1 ejecución de forma atómica. Devuelve el nuevo contador,
-- o -1 si el usuario ya alcanzó el límite de hoy.
create or replace function public.consume_code_run(p_user_id uuid, p_limit integer)
returns integer
language plpgsql
security definer
set search_path = public
as $$
declare
    v_today date := (now() at time zone 'utc')::date;
    v_count integer;
begin
    update public.profiles
    set daily_code_runs = case
            when last_code_reset is null or last_code_reset < v_today then 1
            else coalesce(daily_code_runs, 0) + 1
        end,
        last_code_reset = v_today
    where id = p_user_id
      and (last_code_reset is null or last_code_reset < v_today or coalesce(daily_code_runs, 0) < p_limit)
    returning daily_code_runs into v_count;

    if not found then
        return -1;
    end if;
    return v_count;
end;
$$;

-- Devuelve una ejecución (si el organizador falló y no se hizo nada)
create or replace function public.refund_code_run(p_user_id uuid)
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
    update public.profiles
    set daily_code_runs = greatest(0, coalesce(daily_code_runs, 0) - 1)
    where id = p_user_id
      and last_code_reset = (now() at time zone 'utc')::date;
end;
$$;

revoke execute on function public.consume_code_run(uuid, integer) from public, anon, authenticated;
revoke execute on function public.refund_code_run(uuid) from public, anon, authenticated;
grant execute on function public.consume_code_run(uuid, integer) to service_role;
grant execute on function public.refund_code_run(uuid) to service_role;

-- ---------------------------------------------------------------------
-- LÍMITE DIARIO DE ULTRAMAX (incremento atómico, reinicio a las 00:00 UTC)
-- ---------------------------------------------------------------------
create or replace function public.consume_ultramax_run(p_user_id uuid, p_limit integer)
returns integer
language plpgsql
security definer
set search_path = public
as $$
declare
    v_today date := (now() at time zone 'utc')::date;
    v_count integer;
begin
    update public.profiles
    set daily_ultramax_runs = case
            when last_ultramax_reset is null or last_ultramax_reset < v_today then 1
            else coalesce(daily_ultramax_runs, 0) + 1
        end,
        last_ultramax_reset = v_today
    where id = p_user_id
      and (last_ultramax_reset is null or last_ultramax_reset < v_today or coalesce(daily_ultramax_runs, 0) < p_limit)
    returning daily_ultramax_runs into v_count;

    if not found then
        return -1;
    end if;
    return v_count;
end;
$$;

-- Devuelve un uso (si Groq falló antes de escribir la respuesta)
create or replace function public.refund_ultramax_run(p_user_id uuid)
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
    update public.profiles
    set daily_ultramax_runs = greatest(0, coalesce(daily_ultramax_runs, 0) - 1)
    where id = p_user_id
      and last_ultramax_reset = (now() at time zone 'utc')::date;
end;
$$;

revoke execute on function public.consume_ultramax_run(uuid, integer) from public, anon, authenticated;
revoke execute on function public.refund_ultramax_run(uuid) from public, anon, authenticated;
grant execute on function public.consume_ultramax_run(uuid, integer) to service_role;
grant execute on function public.refund_ultramax_run(uuid) to service_role;

-- ---------------------------------------------------------------------
-- LÍMITE DIARIO DE BÚSQUEDA WEB (incremento atómico, reinicio a las 00:00 UTC)
-- ---------------------------------------------------------------------
create or replace function public.consume_search_request(p_user_id uuid, p_limit integer)
returns integer
language plpgsql
security definer
set search_path = public
as $$
declare
    v_today date := (now() at time zone 'utc')::date;
    v_count integer;
begin
    update public.profiles
    set daily_search_requests = case
            when last_search_reset is null or last_search_reset < v_today then 1
            else coalesce(daily_search_requests, 0) + 1
        end,
        last_search_reset = v_today
    where id = p_user_id
      and (last_search_reset is null or last_search_reset < v_today or coalesce(daily_search_requests, 0) < p_limit)
    returning daily_search_requests into v_count;

    if not found then
        return -1;
    end if;
    return v_count;
end;
$$;

-- Devuelve una búsqueda (si los buscadores no dieron resultados)
create or replace function public.refund_search_request(p_user_id uuid)
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
    update public.profiles
    set daily_search_requests = greatest(0, coalesce(daily_search_requests, 0) - 1)
    where id = p_user_id
      and last_search_reset = (now() at time zone 'utc')::date;
end;
$$;

revoke execute on function public.consume_search_request(uuid, integer) from public, anon, authenticated;
revoke execute on function public.refund_search_request(uuid) from public, anon, authenticated;
grant execute on function public.consume_search_request(uuid, integer) to service_role;
grant execute on function public.refund_search_request(uuid) to service_role;

-- (Opcional) Reset programado a las 00:00 UTC con pg_cron.
-- No es imprescindible: el backend ya reinicia el contador al detectar un día nuevo.
-- Activa la extensión pg_cron en Database → Extensions y descomenta:
-- select cron.schedule('reset-405b-daily', '0 0 * * *', $$select public.reset_daily_405b_requests();$$);

-- =====================================================================
-- PEDUSNOTES · MODERACIÓN AUTOMÁTICA · AVISOS Y ACTUALIZACIONES
-- (se puede ejecutar varias veces: no borra datos)
-- =====================================================================

-- Cuadernos de estudio
create table if not exists public.notebooks (
    id uuid default gen_random_uuid() primary key,
    user_id uuid not null references public.profiles(id) on delete cascade,
    title text not null default 'Nuevo cuaderno' check (char_length(title) between 1 and 80),
    emoji text default '📒' check (emoji is null or char_length(emoji) <= 8),
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- Fuentes de cada cuaderno: documento, texto pegado o página web (solo el texto extraído)
create table if not exists public.notebook_sources (
    id uuid default gen_random_uuid() primary key,
    notebook_id uuid not null references public.notebooks(id) on delete cascade,
    user_id uuid not null references public.profiles(id) on delete cascade,
    kind text not null check (kind in ('file', 'text', 'url')),
    title text not null check (char_length(title) between 1 and 200),
    url text check (url is null or char_length(url) <= 2000),
    content text not null default '',
    chars integer not null default 0,
    created_at timestamptz default now()
);

-- Resultados de la IA (el último de cada tipo) y el chat con el tutor
create table if not exists public.notebook_outputs (
    id uuid default gen_random_uuid() primary key,
    notebook_id uuid not null references public.notebooks(id) on delete cascade,
    user_id uuid not null references public.profiles(id) on delete cascade,
    kind text not null check (kind in ('summary', 'quiz', 'flashcards', 'questions', 'tutor')),
    data jsonb not null default '{}'::jsonb,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

-- Eventos de la moderación automática (los revisan admin y owner)
create table if not exists public.moderation_events (
    id uuid default gen_random_uuid() primary key,
    user_id uuid references public.profiles(id) on delete set null,
    user_email text,
    source text not null default 'chat' check (source in ('chat', 'notes', 'code')),
    category text not null default 'other',
    severity smallint not null default 0 check (severity between 0 and 3),
    action text not null check (action in ('warn', 'block', 'ban', 'support')),
    points smallint not null default 0,
    excerpt text check (excerpt is null or char_length(excerpt) <= 300),
    reason text check (reason is null or char_length(reason) <= 300),
    detector text default 'local',
    reviewed boolean not null default false,
    created_at timestamptz default now()
);

-- Avisos (admin/owner) y actualizaciones (solo owner)
create table if not exists public.announcements (
    id uuid default gen_random_uuid() primary key,
    kind text not null default 'notice' check (kind in ('notice', 'update')),
    level text not null default 'info' check (level in ('info', 'success', 'warning', 'critical')),
    title text not null check (char_length(title) between 3 and 120),
    body text not null default '' check (char_length(body) <= 4000),
    version text check (version is null or char_length(version) <= 30),
    items jsonb not null default '[]'::jsonb,           -- novedades: [{emoji, title, text, action}]
    action text check (action is null or char_length(action) <= 300),   -- botón "Probar"
    action_label text check (action_label is null or char_length(action_label) <= 40),
    published boolean not null default true,
    pinned boolean not null default false,
    expires_at timestamptz default null,
    created_by uuid references public.profiles(id) on delete set null,
    created_by_name text,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

create index if not exists idx_notebooks_user on public.notebooks (user_id, updated_at desc);
create index if not exists idx_notebook_sources_nb on public.notebook_sources (notebook_id, created_at);
create index if not exists idx_notebook_outputs_nb on public.notebook_outputs (notebook_id, kind);
create index if not exists idx_moderation_user on public.moderation_events (user_id, created_at desc);
create index if not exists idx_moderation_created on public.moderation_events (created_at desc);
create index if not exists idx_announcements_created on public.announcements (created_at desc);

-- Permisos: solo el backend (service_role). El navegador nunca lee estas tablas.
grant select, insert, update, delete on table
    public.notebooks, public.notebook_sources, public.notebook_outputs, public.moderation_events, public.announcements
    to service_role;
revoke all on table
    public.notebooks, public.notebook_sources, public.notebook_outputs, public.moderation_events, public.announcements
    from anon, authenticated;
alter table public.notebooks enable row level security;
alter table public.notebook_sources enable row level security;
alter table public.notebook_outputs enable row level security;
alter table public.moderation_events enable row level security;
alter table public.announcements enable row level security;

-- Límite diario de PedusNotes (incremento atómico, reinicio a las 00:00 UTC)
create or replace function public.consume_notes_action(p_user_id uuid, p_limit integer)
returns integer
language plpgsql
security definer
set search_path = public
as $$
declare
    v_today date := (now() at time zone 'utc')::date;
    v_count integer;
begin
    update public.profiles
    set daily_notes_actions = case
            when last_notes_reset is null or last_notes_reset < v_today then 1
            else coalesce(daily_notes_actions, 0) + 1
        end,
        last_notes_reset = v_today
    where id = p_user_id
      and (last_notes_reset is null or last_notes_reset < v_today or coalesce(daily_notes_actions, 0) < p_limit)
    returning daily_notes_actions into v_count;

    if not found then
        return -1;
    end if;
    return v_count;
end;
$$;

-- Devuelve una acción (si la IA falló y no se generó nada)
create or replace function public.refund_notes_action(p_user_id uuid)
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
    update public.profiles
    set daily_notes_actions = greatest(coalesce(daily_notes_actions, 0) - 1, 0)
    where id = p_user_id
      and last_notes_reset = (now() at time zone 'utc')::date;
end;
$$;

revoke execute on function public.consume_notes_action(uuid, integer) from public, anon, authenticated;
revoke execute on function public.refund_notes_action(uuid) from public, anon, authenticated;
grant execute on function public.consume_notes_action(uuid, integer) to service_role;
grant execute on function public.refund_notes_action(uuid) to service_role;

-- ---------------------------------------------------------------------
-- STORAGE: buckets para avatares y archivos del chat
-- (rutas con UUID aleatorio, imposibles de adivinar; el backend sube con la service key)
-- ---------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
    ('avatars', 'avatars', true, 5242880, array['image/jpeg', 'image/png', 'image/gif', 'image/webp']),
    ('uploads', 'uploads', true, 10485760, array[
        'image/jpeg', 'image/png', 'image/gif', 'image/webp',
        'application/pdf', 'text/plain', 'text/markdown', 'text/csv'
    ])
on conflict (id) do update
    set public = excluded.public,
        file_size_limit = excluded.file_size_limit,
        allowed_mime_types = excluded.allowed_mime_types;

-- ---------------------------------------------------------------------
-- OWNER (alternativa a la variable OWNER_EMAIL): descomenta y pon tu email
-- ---------------------------------------------------------------------
-- update public.profiles set role = 'owner' where email = 'tu-email@ejemplo.com';
