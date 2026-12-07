import { adminFetch } from "./adminApi";
import type {
  QueryLogRow,
  RequestDetail,
  LatencyHourlyRow,
  StageBreakdownDailyRow,
  ErrorStatsDailyRow,
  ErrorBreakdownDailyRow,
  OpenAIRetryStatsDailyRow,
  SystemOverview,
} from "./monitoringTypes";

interface MetricsEnvelope<T> {
  data: T;
  error?: string;
}

const inFlightMetrics = new Map<string, Promise<MetricsEnvelope<unknown>>>();

/**
 * Deduplicate identical GET requests. React Strict Mode mounts effects twice
 * in development; sharing the in-flight promise keeps that behavior from
 * producing duplicate requests to Supabase.
 */
async function metricsFetch<T>(path: string): Promise<MetricsEnvelope<T>> {
  let request = inFlightMetrics.get(path);
  if (!request) {
    request = adminFetch<MetricsEnvelope<unknown>>(`/metrics${path}`, {
      method: "GET",
    });
    inFlightMetrics.set(path, request);
    void request.then(
      () => inFlightMetrics.delete(path),
      () => inFlightMetrics.delete(path),
    );
  }

  const response = (await request) as MetricsEnvelope<T>;
  if (response.error) throw new Error(response.error);
  return response;
}

async function metricsListFetch<T>(
  path: string,
): Promise<MetricsEnvelope<T[]>> {
  const response = await metricsFetch<unknown>(path);
  if (!Array.isArray(response.data)) {
    throw new Error(
      "Format data monitoring tidak valid. Muat ulang backend lalu coba lagi.",
    );
  }
  return { data: response.data as T[] };
}

const qs = (params: Record<string, string | number | boolean | undefined>) => {
  const usp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined) usp.set(k, String(v));
  });
  const s = usp.toString();
  return s ? `?${s}` : "";
};

export const getSystemOverview = (days = 7) =>
  metricsFetch<SystemOverview | null>(`/system/overview${qs({ days })}`);

export const getLatencyStats = (days = 7) =>
  metricsListFetch<LatencyHourlyRow>(`/latency${qs({ days })}`);

export const getStageBreakdown = (days = 7) =>
  metricsListFetch<StageBreakdownDailyRow>(`/stage-breakdown${qs({ days })}`);

export const getErrorStats = (days = 7) =>
  metricsListFetch<ErrorStatsDailyRow>(`/errors${qs({ days })}`);

export const getErrorBreakdown = (days = 7) =>
  metricsListFetch<ErrorBreakdownDailyRow>(`/errors/breakdown${qs({ days })}`);

export const getOpenAIRetryStats = (days = 7) =>
  metricsListFetch<OpenAIRetryStatsDailyRow>(`/openai-retry${qs({ days })}`);

// ---- Investigasi / drill-down ----
export const getQueryLog = (days = 7, limit = 500) =>
  metricsListFetch<QueryLogRow>(`/query-log${qs({ days, limit })}`);

export const getRequestDetail = (requestId: string) =>
  metricsFetch<RequestDetail>(`/request/${encodeURIComponent(requestId)}`);
