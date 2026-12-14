"use client";

import { useEffect, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import { ChevronLeft, ChevronRight, Loader2, X } from "lucide-react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";

import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";

pdfjs.GlobalWorkerOptions.workerSrc = `https://unpkg.com/pdfjs-dist@${pdfjs.version}/build/pdf.worker.min.mjs`;

interface PdfViewerPanelProps {
  docId: string;
  title: string;
  targetPage: number;
  onClose: () => void;
}

export default function PdfViewerPanel({
  docId,
  title,
  targetPage,
  onClose,
}: PdfViewerPanelProps) {
  const [fileUrl, setFileUrl] = useState<string | null>(null);
  const [numPages, setNumPages] = useState<number>(0);
  const [pageNumber, setPageNumber] = useState<number>(targetPage || 1);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPageNumber(targetPage || 1);
  }, [targetPage, docId]);

  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    setLoading(true);
    setError(null);
    setFileUrl(null);

    api
      .getDocumentFile(docId)
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setFileUrl(objectUrl);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load PDF");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [docId]);

  return (
    <div className="flex flex-col h-full w-[460px] shrink-0 border-l border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-slate-900 truncate">{title}</p>
          <p className="text-xs text-slate-500">
            Page {pageNumber} {numPages > 0 ? `of ${numPages}` : ""}
          </p>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <Button
            variant="ghost"
            size="icon"
            disabled={pageNumber <= 1}
            onClick={() => setPageNumber((p) => Math.max(1, p - 1))}
            title="Previous page"
          >
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            disabled={numPages > 0 && pageNumber >= numPages}
            onClick={() => setPageNumber((p) => (numPages ? Math.min(numPages, p + 1) : p + 1))}
            title="Next page"
          >
            <ChevronRight className="h-4 w-4" />
          </Button>
          <Button variant="ghost" size="icon" onClick={onClose} title="Close PDF">
            <X className="h-4 w-4" />
          </Button>
        </div>
      </div>

      <div className="flex-1 overflow-auto bg-slate-100 p-4 flex justify-center">
        {loading ? (
          <div className="flex items-center gap-2 text-sm text-slate-500 mt-10">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading PDF...
          </div>
        ) : error ? (
          <div className="text-sm text-red-600 mt-10 px-4 text-center">{error}</div>
        ) : fileUrl ? (
          <Document
            file={fileUrl}
            onLoadSuccess={({ numPages: total }) => setNumPages(total)}
            onLoadError={(err) => setError(err.message)}
            loading={
              <div className="flex items-center gap-2 text-sm text-slate-500 mt-10">
                <Loader2 className="h-4 w-4 animate-spin" /> Rendering page...
              </div>
            }
          >
            <Page pageNumber={pageNumber} width={410} />
          </Document>
        ) : null}
      </div>
    </div>
  );
}
