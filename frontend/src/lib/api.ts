import { createClient } from "@/lib/supabase";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface DocumentItem {
  id: string;
  user_id: string;
  title: string;
  filename: string;
  storage_path: string;
  page_count: number;
  status: "uploading" | "processing" | "ready" | "failed";
  error: string | null;
  created_at: string;
}

export interface Citation {
  doc_id: string;
  title: string;
  page: number;
  snippet: string;
}

export interface SummaryCardItem {
  heading: string;
  detail: string;
  page?: number | null;
}

export interface SummaryContent {
  overview: string;
  items: SummaryCardItem[];
}

export interface SummaryRecord {
  id: string;
  document_id: string;
  kind: "summary" | "findings" | "limitations" | "methodology";
  content: SummaryContent;
  created_at: string;
}

export interface ConversationItem {
  id: string;
  user_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  document_ids: string[];
}

export interface MessageItem {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  created_at: string;
}

export interface CompareCell {
  text: string;
  citations: Citation[];
}

export interface CompareAspectRow {
  aspect: string;
  papers: Record<string, CompareCell>;
}

export interface CompareResponse {
  document_titles: Record<string, string>;
  rows: CompareAspectRow[];
  narrative: string;
}

export async function getAuthHeaders(): Promise<Record<string, string>> {
  const supabase = createClient();
  const {
    data: { session },
  } = await supabase.auth.getSession();
  if (!session?.access_token) {
    throw new Error("Not authenticated");
  }
  return {
    Authorization: `Bearer ${session.access_token}`,
  };
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const authHeaders = await getAuthHeaders();
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...authHeaders,
      ...(init.headers || {}),
    },
  });
  if (!res.ok) {
    const errText = await res.text();
    let detail = errText;
    try {
      const parsed = JSON.parse(errText);
      detail = parsed.detail || errText;
    } catch {
      // ignore
    }
    throw new Error(detail || `Request failed (${res.status})`);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  baseUrl: API_URL,

  listDocuments: () => apiFetch<DocumentItem[]>("/documents"),

  uploadDocuments: async (files: File[]): Promise<DocumentItem[]> => {
    const formData = new FormData();
    files.forEach((f) => formData.append("files", f));
    return apiFetch<DocumentItem[]>("/documents", {
      method: "POST",
      body: formData,
    });
  },

  deleteDocument: (id: string) =>
    apiFetch<void>(`/documents/${id}`, { method: "DELETE" }),

  getDocumentFileUrl: (id: string) =>
    apiFetch<{ url: string }>(`/documents/${id}/file`),

  generateSummary: (
    id: string,
    kind: "summary" | "findings" | "limitations" | "methodology",
    regenerate = false
  ) =>
    apiFetch<SummaryRecord>(
      `/documents/${id}/summary?kind=${kind}&regenerate=${regenerate}`,
      { method: "POST" }
    ),

  compareDocuments: (document_ids: string[], aspects?: string[]) =>
    apiFetch<CompareResponse>("/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ document_ids, aspects }),
    }),

  listConversations: () => apiFetch<ConversationItem[]>("/conversations"),

  createConversation: (title = "New Chat", document_ids: string[] = []) =>
    apiFetch<ConversationItem>("/conversations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, document_ids }),
    }),

  renameConversation: (id: string, title: string) =>
    apiFetch<ConversationItem>(`/conversations/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    }),

  deleteConversation: (id: string) =>
    apiFetch<void>(`/conversations/${id}`, { method: "DELETE" }),

  getConversationMessages: (id: string) =>
    apiFetch<MessageItem[]>(`/conversations/${id}/messages`),
};
