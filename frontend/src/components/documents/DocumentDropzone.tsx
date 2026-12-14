"use client";

import { useRef, useState } from "react";
import { Upload, Loader2 } from "lucide-react";
import { api, DocumentItem } from "@/lib/api";
import { Button } from "@/components/ui/button";

interface DocumentDropzoneProps {
  onUploaded: (docs: DocumentItem[]) => void;
}

export function DocumentDropzone({ onUploaded }: DocumentDropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleFiles(fileList: FileList | null) {
    if (!fileList || fileList.length === 0) return;
    const files = Array.from(fileList);

    const invalid = files.find((f) => f.type !== "application/pdf" && !f.name.toLowerCase().endsWith(".pdf"));
    if (invalid) {
      setError(`"${invalid.name}" is not a PDF file.`);
      return;
    }

    const oversized = files.find((f) => f.size > 20 * 1024 * 1024);
    if (oversized) {
      setError(`"${oversized.name}" exceeds the 20MB limit.`);
      return;
    }

    setError(null);
    setUploading(true);
    try {
      const created = await api.uploadDocuments(files);
      onUploaded(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  return (
    <div className="space-y-2">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          void handleFiles(e.dataTransfer.files);
        }}
        className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
          dragging ? "border-slate-900 bg-slate-100" : "border-slate-300 bg-white"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf,.pdf"
          multiple
          className="hidden"
          onChange={(e) => void handleFiles(e.target.files)}
        />
        {uploading ? (
          <Loader2 className="h-8 w-8 animate-spin text-slate-600 mb-3" />
        ) : (
          <Upload className="h-8 w-8 text-slate-500 mb-3" />
        )}
        <p className="text-sm font-medium text-slate-800">
          {uploading ? "Uploading PDFs..." : "Drag & drop research PDFs here"}
        </p>
        <p className="text-xs text-slate-500 mt-1 mb-4">
          Up to 20MB per PDF. Multiple files supported.
        </p>
        <Button
          type="button"
          variant="outline"
          disabled={uploading}
          onClick={() => inputRef.current?.click()}
        >
          Select PDFs
        </Button>
      </div>
      {error && (
        <div className="rounded-md bg-red-50 border border-red-200 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      )}
    </div>
  );
}
