"use client";

import { useCallback, useEffect, useState } from "react";
import { FileText, Trash2, AlertCircle, Loader2, CheckCircle2 } from "lucide-react";
import { api, DocumentItem } from "@/lib/api";
import { DocumentDropzone } from "@/components/documents/DocumentDropzone";
import { DocumentSummaryTabs } from "@/components/documents/DocumentSummaryTabs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDoc, setSelectedDoc] = useState<DocumentItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDocuments = useCallback(async () => {
    try {
      const docs = await api.listDocuments();
      setDocuments(docs);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load documents");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  useEffect(() => {
    const hasPending = documents.some(
      (d) => d.status === "uploading" || d.status === "processing"
    );
    if (!hasPending) return;

    const timer = setInterval(() => {
      void loadDocuments();
    }, 3000);
    return () => clearInterval(timer);
  }, [documents, loadDocuments]);

  async function handleDelete(id: string) {
    try {
      await api.deleteDocument(id);
      setDocuments((prev) => prev.filter((d) => d.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete document");
    }
  }

  function statusBadge(status: DocumentItem["status"]) {
    switch (status) {
      case "ready":
        return (
          <Badge variant="success" className="gap-1">
            <CheckCircle2 className="h-3 w-3" /> Ready
          </Badge>
        );
      case "failed":
        return (
          <Badge variant="destructive" className="gap-1">
            <AlertCircle className="h-3 w-3" /> Failed
          </Badge>
        );
      default:
        return (
          <Badge variant="warning" className="gap-1">
            <Loader2 className="h-3 w-3 animate-spin" /> {status}
          </Badge>
        );
    }
  }

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Research Library</h1>
        <p className="text-sm text-slate-500 mt-1">
          Upload academic PDFs to index them for grounded Q&amp;A, summaries, and comparison.
        </p>
      </div>

      <DocumentDropzone
        onUploaded={(created) => {
          setDocuments((prev) => [...created, ...prev]);
        }}
      />

      {error && (
        <div className="rounded-md bg-red-50 border border-red-200 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Uploaded Papers ({documents.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="flex items-center gap-2 text-sm text-slate-500 py-6">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading documents...
            </div>
          ) : documents.length === 0 ? (
            <p className="text-sm text-slate-500 py-6 text-center">
              No PDFs uploaded yet. Drop a file above to get started.
            </p>
          ) : (
            <div className="divide-y divide-slate-100">
              {documents.map((doc) => (
                <div
                  key={doc.id}
                  className="py-3.5 flex items-start justify-between gap-4"
                >
                  <div className="flex items-start gap-3 min-w-0">
                    <FileText className="h-5 w-5 text-slate-400 mt-0.5 shrink-0" />
                    <div className="min-w-0">
                      <p className="font-medium text-sm text-slate-900 truncate">
                        {doc.title}
                      </p>
                      <p className="text-xs text-slate-500">
                        {doc.filename} {doc.page_count > 0 ? `• ${doc.page_count} pages` : ""}
                      </p>
                      {doc.error && (
                        <p className="text-xs text-red-600 mt-1">{doc.error}</p>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {doc.status === "ready" && (
                      <Button
                        variant={selectedDoc?.id === doc.id ? "default" : "outline"}
                        size="sm"
                        onClick={() =>
                          setSelectedDoc(selectedDoc?.id === doc.id ? null : doc)
                        }
                      >
                        Analyze
                      </Button>
                    )}
                    {statusBadge(doc.status)}
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => void handleDelete(doc.id)}
                      title="Delete document"
                    >
                      <Trash2 className="h-4 w-4 text-slate-500 hover:text-red-600" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {selectedDoc && (
        <DocumentSummaryTabs
          documentId={selectedDoc.id}
          documentTitle={selectedDoc.title}
        />
      )}
    </div>
  );
}
