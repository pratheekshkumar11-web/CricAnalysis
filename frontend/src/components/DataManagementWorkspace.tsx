"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Database,
  Download,
  FileSpreadsheet,
  FileWarning,
  Plus,
  RefreshCw,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { ErrorState, LoadingState } from "@/components/StatusStates";
import {
  fetchIdentityQueue,
  resolveIdentityQueueItem,
  type IdentityQueueItem,
} from "@/services/identityService";
import {
  confirmJobImport,
  createDataSource,
  fetchConnectors,
  fetchDataSources,
  fetchIngestionJobDetail,
  fetchIngestionJobs,
  fetchSchemaSpecs,
  getErrorReportDownloadUrl,
  remapJobColumns,
  uploadDatasetFiles,
} from "@/services/ingestionService";
import type {
  ConnectorDescriptor,
  DataSource,
  DatasetSchemaSpec,
  IngestionJob,
} from "@/types/ingestion";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function JobStatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    VALIDATED: "bg-lime-500/15 text-lime-400 border-lime-500/30",
    IMPORTED: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
    VALID_WITH_WARNINGS: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
    PARTIAL: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    AWAITING_MAPPING: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    QUARANTINED: "bg-orange-500/15 text-orange-300 border-orange-500/30",
    REJECTED: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-semibold ${
        styles[status] ?? "border-slate-600 bg-slate-700/40 text-slate-300"
      }`}
    >
      {status}
    </span>
  );
}

export function DataManagementWorkspace() {
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [schemas, setSchemas] = useState<DatasetSchemaSpec[]>([]);
  const [sources, setSources] = useState<DataSource[]>([]);
  const [connectors, setConnectors] = useState<ConnectorDescriptor[]>([]);
  const [jobs, setJobs] = useState<IngestionJob[]>([]);
  const [selectedJob, setSelectedJob] = useState<IngestionJob | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  // Upload staging state
  const [queuedFiles, setQueuedFiles] = useState<File[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [selectedSourceId, setSelectedSourceId] = useState<string>("");
  const [forcedDatasetType, setForcedDatasetType] = useState<string>("");
  const [collectionDate, setCollectionDate] = useState<string>("");
  const [uploading, setUploading] = useState(false);

  // New source modal/panel state
  const [showNewSource, setShowNewSource] = useState(false);
  const [sourceName, setSourceName] = useState("");
  const [sourceType, setSourceType] = useState<"MANUAL" | "API" | "ARCHIVE">("MANUAL");
  const [sourceProvider, setSourceProvider] = useState("");
  const [sourceLicense, setSourceLicense] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [creatingSource, setCreatingSource] = useState(false);

  // Mapping & confirmation state for active job
  const [mappingDatasetType, setMappingDatasetType] = useState<string>("");
  const [mappingDraft, setMappingDraft] = useState<Record<string, string>>({});
  const [remapping, setRemapping] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [allowPartial, setAllowPartial] = useState(true);
  const [identityQueue, setIdentityQueue] = useState<IdentityQueueItem[]>([]);
  const [resolvingQueueId, setResolvingQueueId] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [schemaList, sourceList, connectorList, jobList, queueList] = await Promise.all([
        fetchSchemaSpecs(),
        fetchDataSources(),
        fetchConnectors(),
        fetchIngestionJobs(),
        fetchIdentityQueue("PENDING").catch(() => [] as IdentityQueueItem[]),
      ]);
      setSchemas(schemaList);
      setSources(sourceList);
      setConnectors(connectorList);
      setJobs(jobList);
      setIdentityQueue(queueList);
      if (jobList.length > 0 && !selectedJob) {
        const detail = await fetchIngestionJobDetail(jobList[0].id);
        setSelectedJob(detail);
        setMappingDatasetType(detail.dataset_type || schemaList[0]?.dataset_type || "ball_by_ball");
        setMappingDraft(detail.column_mapping || {});
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Data Management workspace.");
    } finally {
      setLoading(false);
    }
  }, [selectedJob]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const inspectJob = async (jobId: string) => {
    setError(null);
    try {
      const detail = await fetchIngestionJobDetail(jobId);
      setSelectedJob(detail);
      setMappingDatasetType(detail.dataset_type || schemas[0]?.dataset_type || "ball_by_ball");
      setMappingDraft(detail.column_mapping || {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load job details.");
    }
  };

  const addFiles = (incoming: FileList | File[]) => {
    const arr = Array.from(incoming);
    setQueuedFiles((prev) => {
      const existingKeys = new Set(prev.map((f) => `${f.name}:${f.size}`));
      const unique = arr.filter((f) => !existingKeys.has(`${f.name}:${f.size}`));
      return [...prev, ...unique];
    });
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files?.length) {
      addFiles(e.dataTransfer.files);
    }
  };

  const handleUpload = async () => {
    if (queuedFiles.length === 0) return;
    setUploading(true);
    setError(null);
    setActionMessage(null);
    try {
      const res = await uploadDatasetFiles({
        files: queuedFiles,
        sourceId: selectedSourceId || undefined,
        datasetType: forcedDatasetType || undefined,
        collectionDate: collectionDate || undefined,
      });
      setQueuedFiles([]);
      const refreshedJobs = await fetchIngestionJobs();
      setJobs(refreshedJobs);
      if (res.jobs.length > 0) {
        await inspectJob(res.jobs[0].id);
      }
      setActionMessage(
        `Uploaded batch (${res.jobs.length} file job(s) created). Review schema mapping and validation summary below before confirming import.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleCreateSource = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sourceName.trim()) return;
    setCreatingSource(true);
    setError(null);
    try {
      const created = await createDataSource({
        name: sourceName.trim(),
        source_type: sourceType,
        provider: sourceProvider.trim() || undefined,
        license_name: sourceLicense.trim() || undefined,
        source_url: sourceUrl.trim() || undefined,
      });
      setSources((prev) => [created, ...prev]);
      setSelectedSourceId(created.id);
      setSourceName("");
      setSourceProvider("");
      setSourceLicense("");
      setSourceUrl("");
      setShowNewSource(false);
      setActionMessage(`Registered data source "${created.name}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not register data source.");
    } finally {
      setCreatingSource(false);
    }
  };

  const handleRemap = async () => {
    if (!selectedJob || !mappingDatasetType) return;
    setRemapping(true);
    setError(null);
    setActionMessage(null);
    try {
      await remapJobColumns(selectedJob.id, mappingDatasetType, mappingDraft);
      await inspectJob(selectedJob.id);
      setJobs(await fetchIngestionJobs());
      setActionMessage("Applied column mapping and re-ran validation.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remap columns.");
    } finally {
      setRemapping(false);
    }
  };

  const handleConfirmImport = async () => {
    if (!selectedJob) return;
    setConfirming(true);
    setError(null);
    setActionMessage(null);
    try {
      const result = await confirmJobImport(selectedJob.id, allowPartial);
      await inspectJob(selectedJob.id);
      setJobs(await fetchIngestionJobs());
      setIdentityQueue(await fetchIdentityQueue("PENDING").catch(() => []));
      setActionMessage(result.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import confirmation failed.");
    } finally {
      setConfirming(false);
    }
  };

  const handleResolveIdentity = async (
    queueId: string,
    action: "LINK_EXISTING" | "CREATE_NEW",
    targetPlayerId?: string
  ) => {
    setResolvingQueueId(queueId);
    setError(null);
    setActionMessage(null);
    try {
      const resolved = await resolveIdentityQueueItem(queueId, action, targetPlayerId);
      setIdentityQueue(await fetchIdentityQueue("PENDING").catch(() => []));
      setActionMessage(
        `Resolved identity "${resolved.raw_name}" (${resolved.status}).`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve player identity.");
    } finally {
      setResolvingQueueId(null);
    }
  };

  const activeSchemaSpec = useMemo(
    () => schemas.find((s) => s.dataset_type === mappingDatasetType) ?? null,
    [schemas, mappingDatasetType]
  );

  const canonicalFieldOptions = useMemo(() => {
    if (!activeSchemaSpec) return [];
    return [...activeSchemaSpec.required_fields, ...activeSchemaSpec.optional_fields];
  }, [activeSchemaSpec]);

  const canConfirmImport =
    selectedJob !== null &&
    ["VALIDATED", "VALID_WITH_WARNINGS", "PARTIAL"].includes(selectedJob.status) &&
    selectedJob.records_valid > 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 border-b border-[var(--border-subtle)] pb-4 sm:flex-row sm:items-center">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
            Phase 2 — Ingestion, Validation &amp; Provenance
          </span>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Data Management
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Upload CSV, XLSX, JSON, or ZIP datasets, inspect detected schemas, resolve mappings, and verify quality before importing.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowNewSource((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-elevated)]"
          >
            <Plus className="h-3.5 w-3.5 text-[var(--accent-cyan)]" />
            <span>Register Source</span>
          </button>
          <button
            type="button"
            onClick={() => void loadWorkspace()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-elevated)]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {loading && jobs.length === 0 && <LoadingState label="Loading Data Management workspace..." />}
      {error && <ErrorState title="Ingestion Error" message={error} onRetry={() => void loadWorkspace()} />}
      {actionMessage && (
        <div className="flex items-center gap-2.5 rounded-lg border border-lime-500/35 bg-lime-500/10 px-4 py-3 text-sm text-[var(--text-primary)]">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-[var(--accent-lime)]" />
          <span>{actionMessage}</span>
        </div>
      )}

      {/* Optional Register New Source Form */}
      {showNewSource && (
        <form
          onSubmit={(e) => void handleCreateSource(e)}
          className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5"
        >
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Register Data Source Provenance
          </h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <input
              type="text"
              required
              placeholder="Source Name (e.g., Cricsheet IPL 2024)"
              value={sourceName}
              onChange={(e) => setSourceName(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-sm text-[var(--text-primary)]"
            />
            <select
              value={sourceType}
              onChange={(e) => setSourceType(e.target.value as "MANUAL" | "API" | "ARCHIVE")}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-sm text-[var(--text-primary)]"
            >
              <option value="MANUAL">MANUAL</option>
              <option value="ARCHIVE">ARCHIVE</option>
              <option value="API">API</option>
            </select>
            <input
              type="text"
              placeholder="Provider (e.g., Cricsheet)"
              value={sourceProvider}
              onChange={(e) => setSourceProvider(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-sm text-[var(--text-primary)]"
            />
            <input
              type="text"
              placeholder="License / Usage Terms"
              value={sourceLicense}
              onChange={(e) => setSourceLicense(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-sm text-[var(--text-primary)]"
            />
            <input
              type="url"
              placeholder="Permitted Source URL (optional)"
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-sm text-[var(--text-primary)]"
            />
            <div className="flex items-center gap-2">
              <button
                type="submit"
                disabled={creatingSource}
                className="rounded-md bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-60"
              >
                {creatingSource ? "Saving..." : "Save Source"}
              </button>
              <button
                type="button"
                onClick={() => setShowNewSource(false)}
                className="rounded-md border border-[var(--border-subtle)] px-3 py-2 text-xs text-[var(--text-secondary)]"
              >
                Cancel
              </button>
            </div>
          </div>
        </form>
      )}

      {/* Upload & Source Configuration Card */}
      <section className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              Upload Cricket Datasets
            </h2>
            <span className="font-mono text-xs text-[var(--text-muted)]">
              CSV · XLSX · JSON · ZIP
            </span>
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
            }}
            className={`cursor-pointer rounded-lg border-2 border-dashed p-6 text-center transition-colors ${
              isDragging
                ? "border-[var(--accent-cyan)] bg-[var(--accent-cyan-soft)]"
                : "border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] hover:border-[var(--accent-cyan)]"
            }`}
          >
            <UploadCloud className="mx-auto h-8 w-8 text-[var(--accent-cyan)]" />
            <p className="mt-2 text-sm font-medium text-[var(--text-primary)]">
              Drag &amp; drop cricket files here, or click to browse
            </p>
            <p className="mt-1 text-xs text-[var(--text-muted)]">
              Supports multiple files per batch. ZIP archives are verified against traversal and size limits before extraction.
            </p>
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".csv,.xlsx,.json,.zip"
              className="hidden"
              onChange={(e) => {
                if (e.target.files?.length) addFiles(e.target.files);
                e.target.value = "";
              }}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
                Data Source
              </label>
              <select
                value={selectedSourceId}
                onChange={(e) => setSelectedSourceId(e.target.value)}
                className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
              >
                <option value="">Default Manual Upload Source</option>
                {sources.map((src) => (
                  <option key={src.id} value={src.id}>
                    {src.name} ({src.source_type})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
                Dataset Type
              </label>
              <select
                value={forcedDatasetType}
                onChange={(e) => setForcedDatasetType(e.target.value)}
                className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
              >
                <option value="">Auto-Detect Schema</option>
                {schemas.map((s) => (
                  <option key={s.dataset_type} value={s.dataset_type}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
                Collection Date (Optional)
              </label>
              <input
                type="date"
                value={collectionDate}
                onChange={(e) => setCollectionDate(e.target.value)}
                className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
              />
            </div>
          </div>

          {queuedFiles.length > 0 && (
            <div className="space-y-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
              <div className="text-xs font-semibold text-[var(--text-secondary)]">
                Selected Files ({queuedFiles.length})
              </div>
              <ul className="divide-y divide-[var(--border-subtle)]">
                {queuedFiles.map((file, idx) => (
                  <li key={`${file.name}-${idx}`} className="flex items-center justify-between py-1.5 text-xs">
                    <span className="flex items-center gap-2 font-mono text-[var(--text-primary)]">
                      <FileSpreadsheet className="h-3.5 w-3.5 text-[var(--accent-cyan)]" />
                      <span>{file.name}</span>
                      <span className="text-[var(--text-muted)]">({formatBytes(file.size)})</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setQueuedFiles((prev) => prev.filter((_, i) => i !== idx))}
                      className="rounded p-1 text-[var(--text-muted)] hover:text-rose-400"
                      aria-label={`Remove ${file.name}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
              <button
                type="button"
                disabled={uploading}
                onClick={() => void handleUpload()}
                className="mt-2 inline-flex items-center gap-2 rounded-md bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-60"
              >
                <UploadCloud className="h-3.5 w-3.5" />
                <span>{uploading ? "Uploading & Validating..." : "Upload & Validate Batch"}</span>
              </button>
            </div>
          )}
        </div>

        {/* Permitted Automated Connectors Panel */}
        <div className="space-y-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-[var(--accent-cyan)]" />
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              Automated Connectors
            </h2>
          </div>
          <p className="text-xs text-[var(--text-muted)]">
            Permitted archives &amp; licensed APIs only. Never scrapes restricted sites.
          </p>
          <div className="space-y-3">
            {connectors.map((c) => (
              <div
                key={c.key}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[var(--text-primary)]">{c.name}</span>
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                      c.configured
                        ? "bg-lime-500/15 text-lime-400"
                        : "bg-slate-500/20 text-[var(--text-muted)]"
                    }`}
                  >
                    {c.configured ? "Configured" : "Unconfigured"}
                  </span>
                </div>
                <p className="mt-1 text-[var(--text-secondary)]">{c.license_note}</p>
                {!c.configured && (
                  <p className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
                    {c.configuration_hint}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Active Job Inspection Workspace */}
      {selectedJob && (
        <section className="space-y-5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <div className="flex flex-col justify-between gap-3 border-b border-[var(--border-subtle)] pb-4 sm:flex-row sm:items-center">
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="text-base font-semibold text-[var(--text-primary)]">
                  Inspecting: {selectedJob.file_name}
                </h2>
                <JobStatusBadge status={selectedJob.status} />
              </div>
              <p className="mt-1 font-mono text-xs text-[var(--text-muted)]">
                SHA-256: {selectedJob.file_hash_sha256?.slice(0, 16) || "—"} · Size:{" "}
                {formatBytes(selectedJob.file_size_bytes)} · Type: {selectedJob.dataset_type || "Uncertain"}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <a
                href={getErrorReportDownloadUrl(selectedJob.id, "csv")}
                className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-elevated)]"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Error Report (CSV)</span>
              </a>
              <a
                href={getErrorReportDownloadUrl(selectedJob.id, "json")}
                className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-elevated)]"
              >
                <Download className="h-3.5 w-3.5" />
                <span>JSON</span>
              </a>
            </div>
          </div>

          {/* Data Quality Report Summary */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              Data Quality Report
            </h3>
            <div className="mt-2.5 grid grid-cols-2 gap-2.5 sm:grid-cols-5">
              {[
                { label: "Total Rows", val: selectedJob.records_total },
                { label: "Accepted Rows", val: selectedJob.records_valid },
                { label: "Quarantined", val: selectedJob.records_quarantined },
                { label: "Rejected", val: selectedJob.records_rejected },
                { label: "Duplicates", val: selectedJob.records_duplicate },
                { label: "Warnings", val: selectedJob.records_warning },
                { label: "Unmatched Players", val: selectedJob.unmatched_players },
                { label: "Unmatched Teams", val: selectedJob.unmatched_teams },
                { label: "Missing Matches", val: selectedJob.missing_match_records },
                { label: "Reconciliation Issues", val: selectedJob.reconciliation_issues },
              ].map((m) => (
                <div
                  key={m.label}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2"
                >
                  <div className="text-[11px] text-[var(--text-muted)]">{m.label}</div>
                  <div className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">
                    {m.val}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Schema Detection & Interactive Column Mapping */}
          {selectedJob.detected_schema && (
            <div className="space-y-3 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-4">
              <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                    Detected Schema &amp; Manual Column Mapping
                  </h3>
                  <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                    Keep batter runs, extra runs, total delivery runs, and innings total strictly distinct.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <select
                    value={mappingDatasetType}
                    disabled={selectedJob.status === "IMPORTED"}
                    onChange={(e) => setMappingDatasetType(e.target.value)}
                    className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                  >
                    {schemas.map((s) => (
                      <option key={s.dataset_type} value={s.dataset_type}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={remapping || selectedJob.status === "IMPORTED"}
                    onClick={() => void handleRemap()}
                    className="rounded bg-cyan-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-cyan-500 disabled:opacity-50"
                  >
                    {remapping ? "Re-Validating..." : "Apply Mapping & Re-Validate"}
                  </button>
                </div>
              </div>

              {selectedJob.detected_schema.missing_required_fields.length > 0 && (
                <div className="flex items-center gap-2 rounded border border-amber-500/35 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  <span>
                    Missing required canonical fields:{" "}
                    <strong className="font-mono">
                      {selectedJob.detected_schema.missing_required_fields.join(", ")}
                    </strong>
                  </span>
                </div>
              )}

              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                      <th className="py-2 pr-3 font-medium">Source Column</th>
                      <th className="py-2 pr-3 font-medium">Type</th>
                      <th className="py-2 pr-3 font-medium">Sample Values</th>
                      <th className="py-2 pr-3 font-medium">Confidence</th>
                      <th className="py-2 font-medium">Canonical Target Field</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {selectedJob.detected_schema.columns.map((col) => (
                      <tr key={col.source_column}>
                        <td className="py-2 pr-3 font-mono text-[var(--text-primary)]">
                          {col.source_column}
                        </td>
                        <td className="py-2 pr-3 font-mono text-[var(--text-muted)]">
                          {col.inferred_dtype}
                        </td>
                        <td className="py-2 pr-3 text-[var(--text-secondary)]">
                          {col.sample_values.join(", ") || "—"}
                        </td>
                        <td className="py-2 pr-3 font-mono text-[11px]">{col.confidence}</td>
                        <td className="py-2">
                          <select
                            disabled={selectedJob.status === "IMPORTED"}
                            value={mappingDraft[col.source_column] || ""}
                            onChange={(e) =>
                              setMappingDraft((prev) => ({
                                ...prev,
                                [col.source_column]: e.target.value,
                              }))
                            }
                            className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-[var(--text-primary)]"
                          >
                            <option value="">-- Ignore / Unmapped --</option>
                            {canonicalFieldOptions.map((field) => (
                              <option key={field} value={field}>
                                {field}
                                {activeSchemaSpec?.required_fields.includes(field) ? " *" : ""}
                              </option>
                            ))}
                          </select>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Dataset Preview Rows */}
          {selectedJob.preview_rows && selectedJob.preview_rows.length > 0 && (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Dataset Preview (First {selectedJob.preview_rows.length} Rows)
              </h3>
              <div className="mt-2 overflow-x-auto rounded-md border border-[var(--border-subtle)]">
                <table className="w-full border-collapse text-left text-xs tabular-nums">
                  <thead className="bg-[var(--bg-surface-elevated)]">
                    <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                      {Object.keys(selectedJob.preview_rows[0]).map((col) => (
                        <th key={col} className="whitespace-nowrap px-3 py-2 font-mono font-medium">
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {selectedJob.preview_rows.map((row, idx) => (
                      <tr key={idx}>
                        {Object.values(row).map((val, cIdx) => (
                          <td
                            key={cIdx}
                            className="whitespace-nowrap px-3 py-1.5 text-[var(--text-secondary)]"
                          >
                            {val === null || val === undefined ? "—" : String(val)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Validation & Quarantine Issues */}
          {selectedJob.issues && selectedJob.issues.length > 0 && (
            <div>
              <div className="flex items-center gap-2">
                <FileWarning className="h-4 w-4 text-amber-400" />
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Validation &amp; Quarantine Issues ({selectedJob.issues.length} shown)
                </h3>
              </div>
              <div className="mt-2 max-h-64 overflow-auto rounded-md border border-[var(--border-subtle)]">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="sticky top-0 bg-[var(--bg-surface-elevated)]">
                    <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                      <th className="px-3 py-2 font-medium">Row</th>
                      <th className="px-3 py-2 font-medium">Severity</th>
                      <th className="px-3 py-2 font-medium">Rule</th>
                      <th className="px-3 py-2 font-medium">Field</th>
                      <th className="px-3 py-2 font-medium">Message</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {selectedJob.issues.map((issue) => (
                      <tr key={issue.id}>
                        <td className="px-3 py-1.5 font-mono tabular-nums">
                          {issue.row_number ?? "File"}
                        </td>
                        <td className="px-3 py-1.5 font-mono">{issue.severity}</td>
                        <td className="px-3 py-1.5 font-mono text-[var(--text-muted)]">
                          {issue.rule_code}
                        </td>
                        <td className="px-3 py-1.5 font-mono">{issue.field_name || "—"}</td>
                        <td className="px-3 py-1.5 text-[var(--text-secondary)]">
                          {issue.message}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Import Confirmation Action Bar */}
          <div className="flex flex-col justify-between gap-3 border-t border-[var(--border-subtle)] pt-4 sm:flex-row sm:items-center">
            <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
              <input
                type="checkbox"
                checked={allowPartial}
                onChange={(e) => setAllowPartial(e.target.checked)}
                className="rounded border-[var(--border-subtle)]"
              />
              <span>Allow importing valid rows when dataset status is PARTIAL (quarantined rows excluded)</span>
            </label>

            <button
              type="button"
              disabled={!canConfirmImport || confirming}
              onClick={() => void handleConfirmImport()}
              className="inline-flex items-center justify-center gap-2 rounded-md bg-lime-600 px-4 py-2 text-xs font-semibold text-white hover:bg-lime-500 disabled:cursor-not-allowed disabled:opacity-45"
            >
              <CheckCircle2 className="h-4 w-4" />
              <span>
                {selectedJob.status === "IMPORTED"
                  ? "Already Imported"
                  : confirming
                    ? "Committing Validated Data..."
                    : `Confirm & Import (${selectedJob.records_valid} Valid Rows)`}
              </span>
            </button>
          </div>
        </section>
      )}

      {/* Import History */}
      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
          Import History
        </h2>
        {jobs.length === 0 ? (
          <p className="mt-3 text-sm text-[var(--text-muted)]">
            No dataset uploads recorded yet. Upload a CSV, XLSX, JSON, or ZIP file above to begin.
          </p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs tabular-nums">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                  <th className="py-2 pr-3 font-medium">File Name</th>
                  <th className="py-2 pr-3 font-medium">Dataset Type</th>
                  <th className="py-2 pr-3 font-medium">Status</th>
                  <th className="py-2 pr-3 font-medium">Valid / Total</th>
                  <th className="py-2 pr-3 font-medium">Quarantined</th>
                  <th className="py-2 pr-3 font-medium">Uploaded</th>
                  <th className="py-2 font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {jobs.map((job) => (
                  <tr
                    key={job.id}
                    className={`hover:bg-[var(--bg-surface-elevated)] ${
                      selectedJob?.id === job.id ? "bg-[var(--bg-surface-elevated)]" : ""
                    }`}
                  >
                    <td className="py-2.5 pr-3 font-mono text-[var(--text-primary)]">
                      {job.file_name}
                    </td>
                    <td className="py-2.5 pr-3">{job.dataset_type || "Uncertain"}</td>
                    <td className="py-2.5 pr-3">
                      <JobStatusBadge status={job.status} />
                    </td>
                    <td className="py-2.5 pr-3 font-mono">
                      {job.records_valid} / {job.records_total}
                    </td>
                    <td className="py-2.5 pr-3 font-mono">{job.records_quarantined}</td>
                    <td className="py-2.5 pr-3 text-[var(--text-muted)]">
                      {new Date(job.created_at).toLocaleString()}
                    </td>
                    <td className="py-2.5">
                      <button
                        type="button"
                        onClick={() => void inspectJob(job.id)}
                        className="font-medium text-[var(--accent-cyan)] hover:underline"
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Player Identity Resolution Queue */}
      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              Ambiguous Player Identity Queue ({identityQueue.length})
            </h2>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              Uncertain player matches are held as PROVISIONAL and never merged automatically without human confirmation.
            </p>
          </div>
        </div>
        {identityQueue.length === 0 ? (
          <p className="mt-3 text-sm text-[var(--text-muted)]">
            No pending ambiguous player identities.
          </p>
        ) : (
          <div className="mt-3 space-y-3">
            {identityQueue.map((item) => (
              <div
                key={item.id}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3.5 text-xs"
              >
                <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
                  <div>
                    <span className="font-mono text-sm font-semibold text-[var(--text-primary)]">
                      {item.raw_name}
                    </span>
                    <p className="mt-0.5 text-[var(--text-secondary)]">{item.resolution_reason}</p>
                  </div>
                  <button
                    type="button"
                    disabled={resolvingQueueId === item.id}
                    onClick={() => void handleResolveIdentity(item.id, "CREATE_NEW")}
                    className="self-start rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 font-medium text-[var(--text-primary)] hover:border-cyan-500 disabled:opacity-50"
                  >
                    Confirm Distinct New Player
                  </button>
                </div>
                {Array.isArray(item.candidate_matches) && item.candidate_matches.length > 0 && (
                  <div className="mt-2.5 flex flex-wrap gap-2">
                    {item.candidate_matches.map((cand) => (
                      <button
                        key={cand.player_id}
                        type="button"
                        disabled={resolvingQueueId === item.id}
                        onClick={() =>
                          void handleResolveIdentity(item.id, "LINK_EXISTING", cand.player_id)
                        }
                        className="rounded border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-medium text-cyan-300 hover:bg-cyan-500/20 disabled:opacity-50"
                      >
                        Link to {cand.canonical_name}
                        {cand.country ? ` (${cand.country})` : ""}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
