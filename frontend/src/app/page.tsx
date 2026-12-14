"use client";

import dynamic from "next/dynamic";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ChatWorkspace } from "@/components/chat/ChatWorkspace";
import { api, Citation, MessageItem } from "@/lib/api";

const PdfViewerPanel = dynamic(
  () => import("@/components/pdf/PdfViewerPanel"),
  { ssr: false }
);

function ChatPageInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const convParam = searchParams.get("c");

  const [conversationId, setConversationId] = useState<string | null>(convParam);
  const [initialMessages, setInitialMessages] = useState<MessageItem[]>([]);
  const [initialDocIds, setInitialDocIds] = useState<string[]>([]);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);

  useEffect(() => {
    setConversationId(convParam);
    if (!convParam) {
      setInitialMessages([]);
      setInitialDocIds([]);
      return;
    }

    Promise.all([
      api.getConversationMessages(convParam),
      api.listConversations(),
    ])
      .then(([msgs, convs]) => {
        setInitialMessages(msgs);
        const match = convs.find((c) => c.id === convParam);
        if (match) {
          setInitialDocIds(match.document_ids);
        }
      })
      .catch(() => {
        setInitialMessages([]);
      });
  }, [convParam]);

  return (
    <div className="flex h-full w-full overflow-hidden">
      <div className="flex-1 min-w-0 h-full">
        <ChatWorkspace
          conversationId={conversationId}
          initialMessages={initialMessages}
          initialSelectedDocIds={initialDocIds}
          onConversationCreated={(id) => {
            setConversationId(id);
            window.dispatchEvent(new Event("conversations-updated"));
            router.replace(`/?c=${id}`);
          }}
          onCitationClick={(cit) => setActiveCitation(cit)}
        />
      </div>
      {activeCitation && (
        <PdfViewerPanel
          docId={activeCitation.doc_id}
          title={activeCitation.title}
          targetPage={activeCitation.page}
          onClose={() => setActiveCitation(null)}
        />
      )}
    </div>
  );
}

export default function HomePage() {
  return (
    <Suspense fallback={null}>
      <ChatPageInner />
    </Suspense>
  );
}
