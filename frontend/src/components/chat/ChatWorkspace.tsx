"use client";

import { useEffect, useRef, useState } from "react";
import { Send, Loader2, FileText, BookOpen } from "lucide-react";
import {
  api,
  Citation,
  DocumentItem,
  getAuthHeaders,
  MessageItem,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface ChatWorkspaceProps {
  conversationId: string | null;
  onConversationCreated?: (id: string) => void;
  onCitationClick?: (citation: Citation) => void;
  initialSelectedDocIds?: string[];
  initialMessages?: MessageItem[];
}

export function ChatWorkspace({
  conversationId,
  onConversationCreated,
  onCitationClick,
  initialSelectedDocIds = [],
  initialMessages = [],
}: ChatWorkspaceProps) {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>(initialSelectedDocIds);
  const [messages, setMessages] = useState<MessageItem[]>(initialMessages);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api
      .listDocuments()
      .then((docs) => {
        const ready = docs.filter((d) => d.status === "ready");
        setDocuments(ready);
        if (initialSelectedDocIds.length === 0 && ready.length > 0 && selectedDocIds.length === 0) {
          setSelectedDocIds([ready[0].id]);
        }
      })
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load documents")
      );
  }, []);

  useEffect(() => {
    setMessages(initialMessages);
  }, [initialMessages]);

  useEffect(() => {
    if (initialSelectedDocIds.length > 0) {
      setSelectedDocIds(initialSelectedDocIds);
    }
  }, [initialSelectedDocIds]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  function toggleDoc(id: string) {
    setSelectedDocIds((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= 10) return prev;
      return [...prev, id];
    });
  }

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || streaming || selectedDocIds.length === 0) return;

    setError(null);
    setInput("");
    setStreaming(true);

    const tempUserId = `user-${Date.now()}`;
    const tempAssistantId = `assistant-${Date.now()}`;

    setMessages((prev) => [
      ...prev,
      {
        id: tempUserId,
        conversation_id: conversationId || "",
        role: "user",
        content: trimmed,
        citations: [],
        created_at: new Date().toISOString(),
      },
      {
        id: tempAssistantId,
        conversation_id: conversationId || "",
        role: "assistant",
        content: "",
        citations: [],
        created_at: new Date().toISOString(),
      },
    ]);

    try {
      const headers = await getAuthHeaders();
      const res = await fetch(`${api.baseUrl}/chat`, {
        method: "POST",
        headers: {
          ...headers,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          conversation_id: conversationId,
          document_ids: selectedDocIds,
          message: trimmed,
        }),
      });

      if (!res.ok || !res.body) {
        throw new Error(`Chat failed (${res.status})`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split("\n\n");
        buffer = lines.pop() || "";

        for (const block of lines) {
          const dataLine = block
            .split("\n")
            .find((l) => l.startsWith("data: "));
          if (!dataLine) continue;
          const payload = JSON.parse(dataLine.slice(6)) as {
            type: "token" | "done" | "error";
            text?: string;
            conversation_id?: string;
            citations?: Citation[];
            message?: string;
          };

          if (payload.type === "token" && payload.text) {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? { ...m, content: m.content + payload.text }
                  : m
              )
            );
          } else if (payload.type === "done") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? { ...m, citations: payload.citations || [] }
                  : m
              )
            );
            if (!conversationId && payload.conversation_id) {
              onConversationCreated?.(payload.conversation_id);
            }
          } else if (payload.type === "error") {
            setError(payload.message || "Streaming error");
          }
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setStreaming(false);
    }
  }

  return (
    <div className="flex flex-col h-full">
      {/* Document selector bar */}
      <div className="border-b border-slate-200 bg-white px-4 py-2.5 flex items-center gap-2 flex-wrap">
        <span className="text-xs font-medium text-slate-500 mr-1">
          Sources ({selectedDocIds.length}/10):
        </span>
        {documents.length === 0 ? (
          <span className="text-xs text-slate-400">
            No ready papers. Upload PDFs in the Documents tab.
          </span>
        ) : (
          documents.map((doc) => {
            const active = selectedDocIds.includes(doc.id);
            return (
              <button
                key={doc.id}
                type="button"
                onClick={() => toggleDoc(doc.id)}
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition-colors cursor-pointer ${
                  active
                    ? "bg-slate-900 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                <FileText className="h-3 w-3" />
                <span className="max-w-[160px] truncate">{doc.title}</span>
              </button>
            );
          })
        )}
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center text-slate-400 py-12">
            <BookOpen className="h-10 w-10 mb-3 text-slate-300" />
            <p className="text-sm font-medium text-slate-600">
              Ask a question about your selected papers
            </p>
            <p className="text-xs text-slate-400 mt-1 max-w-sm">
              Answers are strictly grounded in your uploaded PDFs with clickable page-level citations.
            </p>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex ${
                msg.role === "user" ? "justify-end" : "justify-start"
              }`}
            >
              <div
                className={`max-w-[80%] rounded-xl px-4 py-3 text-sm whitespace-pre-wrap ${
                  msg.role === "user"
                    ? "bg-slate-900 text-white"
                    : "bg-white border border-slate-200 text-slate-800 shadow-sm"
                }`}
              >
                {msg.content || (streaming && msg.role === "assistant" ? "..." : "")}

                {msg.role === "assistant" && msg.citations.length > 0 && (
                  <div className="mt-3 pt-2 border-t border-slate-100 flex flex-wrap gap-1.5">
                    {msg.citations.map((cit, idx) => (
                      <button
                        key={`${cit.doc_id}-${cit.page}-${idx}`}
                        type="button"
                        onClick={() => onCitationClick?.(cit)}
                        className="inline-flex items-center gap-1 rounded-md bg-slate-100 hover:bg-slate-200 px-2 py-1 text-xs font-medium text-slate-700 transition-colors cursor-pointer"
                        title={cit.snippet}
                      >
                        <FileText className="h-3 w-3 text-slate-500" />
                        <span className="max-w-[140px] truncate">{cit.title}</span>
                        <span className="text-slate-500">p.{cit.page}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>

      {error && (
        <div className="mx-4 mb-2 rounded-md bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      {/* Input */}
      <form
        onSubmit={handleSend}
        className="border-t border-slate-200 bg-white p-3 flex items-center gap-2"
      >
        <Input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            selectedDocIds.length === 0
              ? "Select at least one ready PDF above..."
              : "Ask a question about the selected papers..."
          }
          disabled={streaming || selectedDocIds.length === 0}
        />
        <Button
          type="submit"
          disabled={streaming || !input.trim() || selectedDocIds.length === 0}
        >
          {streaming ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Send className="h-4 w-4" />
          )}
        </Button>
      </form>
    </div>
  );
}
