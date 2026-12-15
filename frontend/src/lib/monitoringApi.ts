// Panggilan API untuk halaman monitoring.
import { adminFetch } from './adminApi';
import type {
  DomainCount, Period, ProblemPage, RequestDetail, Summary, TopSections,
} from './monitoringTypes';

const period = ({ start, end }: Period) => `start=${start}&end=${end}`;

export const getSummary = (range: Period) =>
  adminFetch<{ data: Summary }>(`/metrics/summary?${period(range)}`);

export const getProblems = (range: Period, offset: number) =>
  adminFetch<ProblemPage>(`/metrics/problems?${period(range)}&offset=${offset}`);

export const getTopSections = (range: Period) =>
  adminFetch<{ data: TopSections }>(`/metrics/top-sections?${period(range)}`);

export const getDomains = (range: Period) =>
  adminFetch<{ data: DomainCount[] }>(`/metrics/domains?${period(range)}`);

export const getRequestDetail = (requestId: string) =>
  adminFetch<{ data: RequestDetail }>(`/metrics/request/${encodeURIComponent(requestId)}`);
