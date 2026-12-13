-- Enable pgvector extension
create extension if not exists vector;

-- 1. Documents
create table if not exists public.documents (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    title text not null,
    filename text not null,
    storage_path text not null,
    page_count int not null default 0,
    status text not null default 'uploading',
    error text,
    created_at timestamptz not null default now()
);

create index if not exists idx_documents_user_id on public.documents (user_id);

-- 2. Chunks
create table if not exists public.chunks (
    id uuid primary key default gen_random_uuid(),
    document_id uuid not null references public.documents (id) on delete cascade,
    user_id uuid not null,
    content text not null,
    page_start int not null,
    page_end int not null,
    chunk_index int not null,
    embedding vector(768) not null
);

create index if not exists idx_chunks_user_id on public.chunks (user_id);
create index if not exists idx_chunks_document_id on public.chunks (document_id);
create index if not exists idx_chunks_embedding_hnsw
    on public.chunks using hnsw (embedding vector_cosine_ops);

-- 3. Conversations
create table if not exists public.conversations (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    title text not null default 'New Chat',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_conversations_user_id on public.conversations (user_id);

-- 4. Conversation <-> Documents join table
create table if not exists public.conversation_documents (
    conversation_id uuid not null references public.conversations (id) on delete cascade,
    document_id uuid not null references public.documents (id) on delete cascade,
    primary key (conversation_id, document_id)
);

-- 5. Messages
create table if not exists public.messages (
    id uuid primary key default gen_random_uuid(),
    conversation_id uuid not null references public.conversations (id) on delete cascade,
    role text not null,
    content text not null,
    citations jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists idx_messages_conversation_id on public.messages (conversation_id);

-- 6. Summaries
create table if not exists public.summaries (
    id uuid primary key default gen_random_uuid(),
    document_id uuid not null references public.documents (id) on delete cascade,
    user_id uuid not null,
    kind text not null,
    content jsonb not null,
    created_at timestamptz not null default now(),
    unique (document_id, kind)
);

create index if not exists idx_summaries_user_id on public.summaries (user_id);
create index if not exists idx_summaries_document_id on public.summaries (document_id);

-- Enable Row-Level Security (RLS) on all tables
alter table public.documents enable row level security;
alter table public.chunks enable row level security;
alter table public.conversations enable row level security;
alter table public.conversation_documents enable row level security;
alter table public.messages enable row level security;
alter table public.summaries enable row level security;

-- RLS Policies (scoped by auth.uid())
create policy "Users manage own documents"
    on public.documents for all
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

create policy "Users manage own chunks"
    on public.chunks for all
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

create policy "Users manage own conversations"
    on public.conversations for all
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

create policy "Users manage own conversation_documents"
    on public.conversation_documents for all
    using (
        exists (
            select 1 from public.conversations c
            where c.id = conversation_id and c.user_id = auth.uid()
        )
    )
    with check (
        exists (
            select 1 from public.conversations c
            where c.id = conversation_id and c.user_id = auth.uid()
        )
    );

create policy "Users manage own messages"
    on public.messages for all
    using (
        exists (
            select 1 from public.conversations c
            where c.id = conversation_id and c.user_id = auth.uid()
        )
    )
    with check (
        exists (
            select 1 from public.conversations c
            where c.id = conversation_id and c.user_id = auth.uid()
        )
    );

create policy "Users manage own summaries"
    on public.summaries for all
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);
