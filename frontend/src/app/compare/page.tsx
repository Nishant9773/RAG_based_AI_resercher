"use client";

import { useEffect, useState } from "react";
import { Download, GitCompare, Loader2 } from "lucide-react";
import { api, CompareResponse, DocumentItem } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function ComparePage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<CompareResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listDocuments()
      .then((docs) => setDocuments(docs.filter((d) => d.status === "ready")))
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load documents")
      );
  }, []);

  function toggleDoc(id: string) {
    setSelectedIds((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= 5) return prev;
      return [...prev, id];
    });
  }

  async function handleCompare() {
    if (selectedIds.length < 2) return;
    setLoading(true);
    setError(null);
    try {
      const data = await api.compareDocuments(selectedIds);
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison failed");
    } finally {
      setLoading(false);
    }
  }

  function exportMarkdown() {
    if (!result) return;
    const docIds = Object.keys(result.document_titles);
    const headers = ["Aspect", ...docIds.map((id) => result.document_titles[id])];
    const lines = [
      `# Paper Comparison`,
      "",
      `| ${headers.join(" | ")} |`,
      `| ${headers.map(() => "---").join(" | ")} |`,
      ...result.rows.map((row) => {
        const cells = docIds.map((id) =>
          (row.papers[id]?.text || "N/A").replace(/\n+/g, " ").replace(/\|/g, "\\|")
        );
        return `| ${row.aspect} | ${cells.join(" | ")} |`;
      }),
      "",
      "## Synthesis",
      "",
      result.narrative,
    ];

    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "paper-comparison.md";
    a.click();
    URL.revokeObjectURL(url);
  }

  const docIds = result ? Object.keys(result.document_titles) : [];

  return (
    <div className="max-w-6xl mx-auto p-6 space-y-6">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Compare Papers</h1>
          <p className="text-sm text-slate-500 mt-1">
            Select 2 to 5 ready papers to compare across objective, method, dataset, results, and limitations.
          </p>
        </div>
        {result && (
          <Button variant="outline" onClick={exportMarkdown}>
            <Download className="h-4 w-4" /> Export Markdown
          </Button>
        )}
      </div>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Select Papers ({selectedIds.length}/5)</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {documents.length < 2 ? (
            <p className="text-sm text-slate-500">
              You need at least 2 ready PDFs in your library to compare.
            </p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {documents.map((doc) => {
                const active = selectedIds.includes(doc.id);
                return (
                  <button
                    key={doc.id}
                    type="button"
                    onClick={() => toggleDoc(doc.id)}
                    className={`rounded-full px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                      active
                        ? "bg-slate-900 text-white"
                        : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                    }`}
                  >
                    {doc.title}
                  </button>
                );
              })}
            </div>
          )}

          <Button
            disabled={selectedIds.length < 2 || loading}
            onClick={() => void handleCompare()}
          >
            {loading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <GitCompare className="h-4 w-4" />
            )}
            Compare Selected
          </Button>
        </CardContent>
      </Card>

      {error && (
        <div className="rounded-md bg-red-50 border border-red-200 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-6">
          <Card>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full text-sm text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50">
                    <th className="p-3.5 font-semibold text-slate-700 w-36">Aspect</th>
                    {docIds.map((id) => (
                      <th key={id} className="p-3.5 font-semibold text-slate-900 min-w-[220px]">
                        {result.document_titles[id]}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {result.rows.map((row) => (
                    <tr key={row.aspect} className="align-top">
                      <td className="p-3.5 font-medium capitalize text-slate-900 bg-slate-50/50">
                        {row.aspect}
                      </td>
                      {docIds.map((id) => {
                        const cell = row.papers[id];
                        return (
                          <td key={id} className="p-3.5 text-slate-700 space-y-1.5">
                            <p className="leading-relaxed">{cell?.text || "Not found"}</p>
                            {cell?.citations && cell.citations.length > 0 && (
                              <div className="flex flex-wrap gap-1">
                                {cell.citations.map((c, i) => (
                                  <span
                                    key={i}
                                    className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-600"
                                  >
                                    p.{c.page}
                                  </span>
                                ))}
                              </div>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Comparative Narrative</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-slate-700 whitespace-pre-wrap leading-relaxed">
                {result.narrative}
              </p>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
