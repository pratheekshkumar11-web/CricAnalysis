import { API_BASE_URL, apiFetch, apiUpload } from "@/lib/api";
import type {
  ConnectorDescriptor,
  DataSource,
  DataSourceCreateInput,
  DatasetSchemaSpec,
  ImportConfirmResponse,
  IngestionJob,
  UploadBatchResponse,
} from "@/types/ingestion";

export async function fetchSchemaSpecs(): Promise<DatasetSchemaSpec[]> {
  return apiFetch<DatasetSchemaSpec[]>("/api/v1/ingestion/schemas");
}

export async function fetchDataSources(): Promise<DataSource[]> {
  return apiFetch<DataSource[]>("/api/v1/ingestion/sources");
}

export async function createDataSource(payload: DataSourceCreateInput): Promise<DataSource> {
  return apiFetch<DataSource>("/api/v1/ingestion/sources", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchConnectors(): Promise<ConnectorDescriptor[]> {
  return apiFetch<ConnectorDescriptor[]>("/api/v1/ingestion/connectors");
}

export async function fetchIngestionJobs(): Promise<IngestionJob[]> {
  return apiFetch<IngestionJob[]>("/api/v1/ingestion/jobs");
}

export async function fetchIngestionJobDetail(jobId: string): Promise<IngestionJob> {
  return apiFetch<IngestionJob>(`/api/v1/ingestion/jobs/${jobId}`);
}

export async function uploadDatasetFiles(params: {
  files: File[];
  sourceId?: string;
  datasetType?: string;
  collectionDate?: string;
}): Promise<UploadBatchResponse> {
  const form = new FormData();
  for (const file of params.files) {
    form.append("files", file);
  }
  if (params.sourceId) {
    form.append("source_id", params.sourceId);
  }
  if (params.datasetType) {
    form.append("dataset_type", params.datasetType);
  }
  if (params.collectionDate) {
    form.append("collection_date", params.collectionDate);
  }
  return apiUpload<UploadBatchResponse>("/api/v1/ingestion/upload", form);
}

export async function remapJobColumns(
  jobId: string,
  datasetType: string,
  columnMapping: Record<string, string>
): Promise<IngestionJob> {
  return apiFetch<IngestionJob>(`/api/v1/ingestion/jobs/${jobId}/remap`, {
    method: "POST",
    body: JSON.stringify({
      dataset_type: datasetType,
      column_mapping: columnMapping,
    }),
  });
}

export async function confirmJobImport(
  jobId: string,
  allowPartial = true
): Promise<ImportConfirmResponse> {
  return apiFetch<ImportConfirmResponse>(`/api/v1/ingestion/jobs/${jobId}/confirm`, {
    method: "POST",
    body: JSON.stringify({ allow_partial: allowPartial }),
  });
}

export function getErrorReportDownloadUrl(jobId: string, format: "csv" | "json"): string {
  return `${API_BASE_URL}/api/v1/ingestion/jobs/${jobId}/errors/download?format=${format}`;
}
