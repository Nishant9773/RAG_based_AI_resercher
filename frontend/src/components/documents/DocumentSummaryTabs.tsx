"use client";

import { useEffect, useState } from "react";
import { Loader2, RefreshCw } from "lucide-react";
import { api, SummaryContent } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

type SummaryKind = "summary" | "findings" | "limitations" | "methodology";

const TABS: { kind: SummaryKind; label: string }[] = [
  { kind: "summary", label: "Summary" },
  { kind: "findings", label: "Key Findings" },
  { kind: "methodology", label: "Methodology" },
  { kind: "limitations", label: "Limitations" },
];

export function DocumentSummaryTabs({
  documentId,
  documentTitle,
}: {
  documentId: string;
  documentTitle: string;
}) {
  const [activeKind, setActiveKind] = useState<SummaryKind>("summary");
  const [cache, setCache] = useState<Partial<Record<SummaryKind, SummaryContent>>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadTab(kind: SummaryKind, regenerate = false) {
    if (!regenerate && cache[kind]) return;
    setLoading(true);
    setError(null);
    try {
      const record = await api.generateSummary(documentId, kind, regenerate);
      setCache((prev) => ({ ...prev, [kind]: record.content }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate summary");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    setCache({});
    setActiveKind("summary");
    void loadTab("summary", false);
  }, [documentId]);

  function handleTabClick(kind: SummaryKind) {
    setActiveKind(kind);
    void loadTab(kind, false);
  }

  const current = cache[activeKind];

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-4 pb-3">
        <div>
          <CardTitle className="text-base">{documentTitle}</CardTitle>
          <p className="text-xs text-slate-500 mt-0.5">
            Structured AI Analysis
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          disabled={loading}
          onClick={() => void loadTab(activeKind, true)}
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Regenerate
        </Button>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex gap-1.5 border-b border-slate-200 pb-2 flex-wrap">
          {TABS.map((tab) => (
            <button
              key={tab.kind}
              type="button"
              onClick={() => handleTabClick(tab.kind)}
              className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                activeKind === tab.kind
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {loading ? (
          <div className="flex items-center gap-2 text-sm text-slate-500 py-8 justify-center">
            <Loader2 className="h-4 w-4 animate-spin" /> Generating {activeKind}...
          </div>
        ) : error ? (
          <div className="rounded-md bg-red-50 border border-red-200 px-3 py-2 text-sm text-red-700">
            {error}
          </div>
        ) : current ? (
          <div className="space-y-4">
            <p className="text-sm text-slate-700 leading-relaxed bg-slate-50 rounded-lg p-3.5 border border-slate-100">
              {current.overview}
            </p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {current.items.map((item, idx) => (
                <div
                  key={idx}
                  className="rounded-lg border border-slate-200 p-3.5 bg-white space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="text-sm font-semibold text-slate-900">
                      {item.heading}
                    </h4>
                    {item.page && (
                      <span className="text-xs text-slate-500 shrink-0">
                        p.{item.page}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-600 leading-relaxed">
                    {item.detail}
                  </p>
                </div>
              ))}
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
