"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  FileText,
  GitCompare,
  LogOut,
  MessageSquare,
  Pencil,
  Plus,
  Trash2,
  Check,
  X,
} from "lucide-react";
import { api, ConversationItem } from "@/lib/api";
import { createClient } from "@/lib/supabase";
import { normalizePath } from "@/lib/utils";
import { Button } from "@/components/ui/button";

export function Sidebar() {
  const pathname = normalizePath(usePathname());
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeConvId = searchParams.get("c");

  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");

  const loadConversations = useCallback(async () => {
    if (pathname === "/login") return;
    try {
      const list = await api.listConversations();
      setConversations(list);
    } catch {
      // ignore if not yet signed in
    }
  }, [pathname]);

  useEffect(() => {
    void loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    const handler = () => void loadConversations();
    window.addEventListener("conversations-updated", handler);
    return () => window.removeEventListener("conversations-updated", handler);
  }, [loadConversations]);

  if (pathname === "/login") {
    return null;
  }

  async function handleRename(id: string) {
    const trimmed = editTitle.trim();
    if (!trimmed) {
      setEditingId(null);
      return;
    }
    try {
      const updated = await api.renameConversation(id, trimmed);
      setConversations((prev) => prev.map((c) => (c.id === id ? updated : c)));
    } finally {
      setEditingId(null);
    }
  }

  async function handleDelete(id: string) {
    await api.deleteConversation(id);
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeConvId === id) {
      router.push("/");
    }
  }

  async function handleSignOut() {
    const supabase = createClient();
    await supabase.auth.signOut();
    router.push("/login");
    router.refresh();
  }

  const navItems = [
    { href: "/", label: "Chat", icon: MessageSquare },
    { href: "/documents", label: "Documents", icon: FileText },
    { href: "/compare", label: "Compare", icon: GitCompare },
  ];

  return (
    <aside className="w-64 shrink-0 border-r border-slate-200 bg-white flex flex-col h-screen">
      <div className="p-4 border-b border-slate-200 flex items-center gap-2.5">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
          <BookOpen className="h-4 w-4" />
        </div>
        <span className="font-semibold text-sm text-slate-900">
          AI Research Assistant
        </span>
      </div>

      <nav className="p-2.5 space-y-1 border-b border-slate-200">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = pathname === item.href && !(item.href === "/" && activeConvId);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                active
                  ? "bg-slate-900 text-white"
                  : "text-slate-700 hover:bg-slate-100"
              }`}
            >
              <Icon className="h-4 w-4" />
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="p-2.5 flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-400 px-2">
          Conversations
        </span>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => router.push("/")}
          title="New Chat"
        >
          <Plus className="h-3.5 w-3.5" /> New
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto px-2.5 space-y-1">
        {conversations.length === 0 ? (
          <p className="text-xs text-slate-400 px-2 py-4">No saved chats yet.</p>
        ) : (
          conversations.map((conv) => {
            const isActive = pathname === "/" && activeConvId === conv.id;
            return (
              <div
                key={conv.id}
                className={`group flex items-center justify-between rounded-lg px-2.5 py-2 text-xs transition-colors ${
                  isActive
                    ? "bg-slate-100 text-slate-900 font-medium"
                    : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                {editingId === conv.id ? (
                  <div className="flex items-center gap-1 w-full">
                    <input
                      value={editTitle}
                      onChange={(e) => setEditTitle(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") void handleRename(conv.id);
                        if (e.key === "Escape") setEditingId(null);
                      }}
                      autoFocus
                      className="flex-1 min-w-0 rounded border border-slate-300 px-1.5 py-0.5 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => void handleRename(conv.id)}
                      className="text-emerald-600 cursor-pointer"
                    >
                      <Check className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingId(null)}
                      className="text-slate-400 cursor-pointer"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ) : (
                  <>
                    <Link
                      href={`/?c=${conv.id}`}
                      className="flex-1 min-w-0 truncate pr-1"
                    >
                      {conv.title}
                    </Link>
                    <div className="hidden group-hover:flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        onClick={() => {
                          setEditingId(conv.id);
                          setEditTitle(conv.title);
                        }}
                        className="text-slate-400 hover:text-slate-700 cursor-pointer"
                        title="Rename"
                      >
                        <Pencil className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDelete(conv.id)}
                        className="text-slate-400 hover:text-red-600 cursor-pointer"
                        title="Delete"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </>
                )}
              </div>
            );
          })
        )}
      </div>

      <div className="p-3 border-t border-slate-200">
        <Button
          variant="ghost"
          size="sm"
          className="w-full justify-start text-slate-600"
          onClick={() => void handleSignOut()}
        >
          <LogOut className="h-4 w-4" /> Sign Out
        </Button>
      </div>
    </aside>
  );
}
