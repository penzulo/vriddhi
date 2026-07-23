import { keepPreviousData, useQueryClient } from "@tanstack/react-query";
import { getRouteApi, Outlet, useNavigate } from "@tanstack/react-router";
import {
  ChevronDown,
  ChevronRight,
  Loader2,
  Pause,
  Play,
  Square,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "#/components/ui/button.tsx";
import { Input } from "#/components/ui/input.tsx";
import { RefreshButton } from "#/components/ui/refresh-button.tsx";
import { ServerPagination } from "#/components/ui/server-pagination.tsx";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "#/components/ui/table.tsx";
import { useDebounce } from "#/hooks/use-debounce.ts";
import {
  getGetPipelineStatusQueryOptions,
  useGetPipelineStatus,
} from "#/lib/api/endpoints.ts";
import {
  IngestStatus,
  type PaginatedResponsePipelineStatusRow,
  type PipelineStatusRow,
} from "#/lib/api/model/index.ts";
import { JobStatus } from "#/lib/api/model/jobStatus.ts";
import { WsConnectionIndicator } from "../components/WsConnectionIndicator.tsx";
import { usePipelineWs } from "../hooks/use-pipeline-ws.ts";
import type { WsServerMessage } from "../types/ws.ts";

const routeApi = getRouteApi("/pipeline");

const ACTIVE_STATUSES = new Set<string>([
  IngestStatus.DOWNLOADING,
  IngestStatus.PARSING,
  IngestStatus.LOADING,
]);

const ACTIVE_JOB_STATUSES = new Set<string>([
  JobStatus.PENDING,
  JobStatus.RUNNING,
  JobStatus.PAUSED,
]);

const JOB_STATUS_COLORS: Record<string, string> = {
  [JobStatus.PENDING]: "text-blue-500",
  [JobStatus.RUNNING]: "text-blue-500",
  [JobStatus.PAUSED]: "text-orange-500",
  [JobStatus.CANCELLED]: "text-red-600",
  [JobStatus.COMPLETED]: "text-green-600",
  [JobStatus.FAILED]: "text-red-600",
};

const STATUS_COLORS: Record<string, string> = {
  [IngestStatus.SUCCESS]: "text-green-600",
  [IngestStatus.FAILED]: "text-red-600",
  [IngestStatus.PARTIAL]: "text-orange-500",
  [IngestStatus.SKIPPED]: "text-muted-foreground",
  [IngestStatus.MANUAL]: "text-muted-foreground",
  [IngestStatus.CANCELLED]: "text-red-600",
  [IngestStatus.DOWNLOADING]: "text-blue-500",
  [IngestStatus.PARSING]: "text-yellow-500",
  [IngestStatus.LOADING]: "text-yellow-500",
};

function fmt(val: unknown): string {
  if (val === null || val === undefined) return "-";
  if (typeof val === "number") {
    if (val > 10_000) return val.toLocaleString("en-IN");
    return String(val);
  }
  return String(val);
}

type FileKeyCol = {
  key: string;
  header: string;
  render: (row: PipelineStatusRow) => React.ReactNode;
};

const FILE_COLUMNS: FileKeyCol[] = [
  {
    key: "file_key",
    header: "File",
    render: (row) => row.file_key,
  },
  {
    key: "status",
    header: "Status",
    render: (row) => (
      <span className={STATUS_COLORS[row.status] ?? ""}>
        {ACTIVE_STATUSES.has(row.status) ? (
          <span className="inline-flex items-center gap-1">
            <Loader2 className="h-3 w-3 animate-spin" />
            {row.status}
          </span>
        ) : (
          row.status
        )}
      </span>
    ),
  },
  {
    key: "rows_inserted",
    header: "Inserted",
    render: (row) => fmt(row.rows_inserted),
  },
  {
    key: "rows_downloaded",
    header: "Downloaded",
    render: (row) => fmt(row.rows_downloaded),
  },
  {
    key: "rows_skipped",
    header: "Skipped",
    render: (row) => fmt(row.rows_skipped),
  },
  {
    key: "rows_rejected",
    header: "Rejected",
    render: (row) => fmt(row.rows_rejected),
  },
  {
    key: "error_message",
    header: "Error",
    render: (row) =>
      row.error_message ? (
        <span
          className="block max-w-[200px] truncate text-red-500 text-xs"
          title={row.error_message}
        >
          {row.error_message}
        </span>
      ) : null,
  },
  {
    key: "created_at",
    header: "Created",
    render: (row) => row.created_at?.slice(0, 19).replace("T", " ") ?? "-",
  },
];

function shortJobId(id: string) {
  if (!id) return "-";
  return id.slice(0, 8);
}

interface GroupedRow {
  trade_date: string;
  job_id: string | null;
  children: PipelineStatusRow[];
}

function groupByDate(items: PipelineStatusRow[]): GroupedRow[] {
  const map = new Map<string, GroupedRow>();
  for (const row of items) {
    const key = row.trade_date;
    let g = map.get(key);
    if (!g) {
      g = { trade_date: key, job_id: row.job_id ?? null, children: [] };
      map.set(key, g);
    }
    if (row.job_id) g.job_id = row.job_id;
    g.children.push(row);
  }
  return [...map.values()];
}

/** Derive an aggregate status label for a trade-date group. */
function groupStatus(
  group: GroupedRow,
  wsJobStatuses: Map<string, string>,
): { label: string; color: string } {
  if (group.job_id && wsJobStatuses.has(group.job_id)) {
    const js = wsJobStatuses.get(group.job_id)!;
    return {
      label: js,
      color: JOB_STATUS_COLORS[js] ?? "text-muted-foreground",
    };
  }

  const statuses = group.children.map((c) => c.status);
  const allSuccess = statuses.every((s) => s === IngestStatus.SUCCESS);
  const anyFailed = statuses.some((s) => s === IngestStatus.FAILED);
  const anyActive = statuses.some((s) => ACTIVE_STATUSES.has(s));

  if (allSuccess) return { label: "SUCCESS", color: "text-green-600" };
  if (anyActive) return { label: "RUNNING", color: "text-blue-500" };
  if (anyFailed) return { label: "FAILED", color: "text-red-600" };

  const allSkipped = statuses.every((s) => s === IngestStatus.SKIPPED);
  if (allSkipped) return { label: "SKIPPED", color: "text-muted-foreground" };
  return { label: "PARTIAL", color: "text-orange-500" };
}

function fileProgress(group: GroupedRow): string {
  const total = group.children.length;
  const done = group.children.filter(
    (c) =>
      c.status === IngestStatus.SUCCESS ||
      c.status === IngestStatus.FAILED ||
      c.status === IngestStatus.SKIPPED ||
      c.status === IngestStatus.CANCELLED,
  ).length;
  return `${done}/${total}`;
}

function sumRows<K extends keyof PipelineStatusRow>(
  group: GroupedRow,
  key: K,
): number {
  return group.children.reduce((acc, c) => acc + ((c[key] as number) || 0), 0);
}

export function PipelinePage() {
  const search = routeApi.useSearch();
  const navigate = useNavigate({ from: "/pipeline" });
  const queryClient = useQueryClient();

  const {
    data: resp,
    isFetching,
    refetch,
  } = useGetPipelineStatus(
    {
      page: search.page,
      size: search.size,
      trade_date: search.trade_date || undefined,
      status: (search.status as IngestStatus) || undefined,
    },
    {
      query: {
        placeholderData: keepPreviousData,
        refetchInterval: (query) =>
          query.state.data?.items.some((r) => ACTIVE_STATUSES.has(r.status))
            ? 10_000
            : false,
      },
    },
  );

  // ── WS integration ──

  const wsJobStatuses = useRef(new Map<string, string>());
  const [, forceUpdate] = useState(0);

  const onWsMessage = useCallback(
    (msg: WsServerMessage) => {
      if (msg.type === "status_change") {
        wsJobStatuses.current.set(msg.job_id, msg.status);
        forceUpdate((n) => n + 1);
        // Refresh the list on every job lifecycle transition so the table
        // reflects the latest DB state (new rows, updated statuses, etc.).
        queryClient.invalidateQueries({
          queryKey: ["/api/v1/pipeline/status"],
        });
      }

      if (msg.type === "progress") {
        queryClient.setQueriesData<
          PaginatedResponsePipelineStatusRow | undefined
        >({ queryKey: ["/api/v1/pipeline/status"], exact: false }, (old) => {
          if (!old) return old;
          const idx = old.items.findIndex(
            (r) =>
              r.trade_date === msg.trade_date && r.file_key === msg.file_key,
          );
          if (idx === -1) return old;
          const next = [...old.items];
          next[idx] = {
            ...next[idx],
            status: msg.status as IngestStatus,
            rows_inserted: msg.rows_inserted,
          };
          return { ...old, items: next };
        });
      }
    },
    [queryClient],
  );

  const { connectionStatus, sendCancel, sendPause, sendResume, sendSubscribe } =
    usePipelineWs(onWsMessage);

  // ── Subscribe WS to visible job IDs ──
  // Re-run whenever the connection opens or the page data changes so that
  // the server (and any future filter-by-subscription logic) knows which
  // jobs this client cares about.
  // Note: we depend on `resp` (stable TanStack Query reference) rather than
  // the derived `groups` array (new reference on every render) to avoid
  // redundant subscribe calls.
  useEffect(() => {
    if (connectionStatus !== "connected" || !resp) return;
    const jobIds = [
      ...new Set(
        resp.items
          .map((r) => r.job_id)
          .filter((id): id is string => id !== null && id !== undefined),
      ),
    ];
    if (jobIds.length > 0) {
      sendSubscribe(jobIds);
    }
  }, [connectionStatus, resp, sendSubscribe]);

  // ── Prefetch next page ──

  useEffect(() => {
    if (resp && search.page < resp.pages) {
      queryClient.prefetchQuery(
        getGetPipelineStatusQueryOptions({
          page: search.page + 1,
          size: search.size,
          trade_date: search.trade_date || undefined,
          status: (search.status as IngestStatus) || undefined,
        }),
      );
    }
  }, [
    search.page,
    search.size,
    search.trade_date,
    search.status,
    resp,
    queryClient,
  ]);

  // ── Date filter ──

  const [dateInput, setDateInput] = useState(search.trade_date ?? "");
  const debouncedDate = useDebounce(dateInput, 300);

  useEffect(() => {
    if (debouncedDate !== (search.trade_date ?? "")) {
      navigate({
        search: (prev) => ({
          ...prev,
          trade_date: debouncedDate || undefined,
          page: 1,
        }),
      });
    }
  }, [debouncedDate, search.trade_date, navigate]);

  // ── Expand / collapse ──

  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  function toggleExpand(date: string) {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(date)) next.delete(date);
      else next.add(date);
      return next;
    });
  }

  const items = resp?.items ?? [];
  const groups = groupByDate(items);

  function toggleSort(column: string) {
    navigate({
      search: (prev) => ({
        ...prev,
        page: 1,
        sort: prev.sort === column && !prev.desc ? undefined : column,
        desc: prev.sort === column ? !prev.desc : false,
      }),
    });
  }

  return (
    <div className="space-y-4 p-4">
      {/* Outlet renders /pipeline/trigger Sheet */}
      <Outlet />

      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <h1 className="font-semibold text-lg">Pipeline — Ingestion Audit</h1>
          <RefreshButton refetch={refetch} isFetching={isFetching} />
          <WsConnectionIndicator status={connectionStatus} />
        </div>
        <Button
          size="sm"
          onClick={() =>
            navigate({
              to: "/pipeline/trigger",
              search: {
                page: search.page,
                size: search.size,
                desc: search.desc,
                trade_date: search.trade_date,
                status: search.status,
                sort: search.sort,
              },
            })
          }
        >
          <Play className="mr-1.5 h-3.5 w-3.5" />
          Trigger
        </Button>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Input
          type="date"
          className="w-44"
          value={dateInput}
          onChange={(e) => setDateInput(e.target.value)}
        />
        <select
          className="h-9 rounded border bg-background px-2 py-1 text-xs"
          value={search.status ?? ""}
          onChange={(e) => {
            navigate({
              search: (prev) => ({
                ...prev,
                status: (e.target.value as string) || undefined,
                page: 1,
              }),
            });
          }}
        >
          <option value="">All statuses</option>
          {Object.values(IngestStatus).map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <span className="text-muted-foreground text-xs">
          {resp?.total ?? 0} total records
        </span>
      </div>

      <div className="overflow-x-auto rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-8" />
              <TableHead className="whitespace-nowrap text-xs">
                <button
                  type="button"
                  onClick={() => toggleSort("trade_date")}
                  className="-mx-1 w-full rounded px-1 text-left hover:bg-muted/50"
                >
                  Date
                  {search.sort === "trade_date"
                    ? search.desc
                      ? " ↓"
                      : " ↑"
                    : null}
                </button>
              </TableHead>
              <TableHead className="whitespace-nowrap text-muted-foreground text-xs">
                Job ID
              </TableHead>
              <TableHead className="whitespace-nowrap text-xs">
                Status
              </TableHead>
              <TableHead className="whitespace-nowrap text-xs">Files</TableHead>
              <TableHead className="whitespace-nowrap text-xs">
                Inserted
              </TableHead>
              <TableHead className="whitespace-nowrap text-xs">
                Downloaded
              </TableHead>
              <TableHead className="whitespace-nowrap text-xs">
                Skipped
              </TableHead>
              <TableHead className="whitespace-nowrap text-xs">
                Rejected
              </TableHead>
              <TableHead className="whitespace-nowrap text-xs">Error</TableHead>
              <TableHead className="whitespace-nowrap text-xs">
                Created
              </TableHead>
              <TableHead className="w-24 whitespace-nowrap text-xs">
                Actions
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {groups.map((group) => {
              const gs = groupStatus(group, wsJobStatuses.current);
              const isActive = ACTIVE_JOB_STATUSES.has(gs.label);
              const isExpanded = expanded.has(group.trade_date);
              return (
                <Fragment key={group.trade_date}>
                  <TableRow className="cursor-pointer hover:bg-muted/30">
                    <TableCell
                      className="text-muted-foreground"
                      onClick={() => toggleExpand(group.trade_date)}
                    >
                      {isExpanded ? (
                        <ChevronDown className="h-3.5 w-3.5" />
                      ) : (
                        <ChevronRight className="h-3.5 w-3.5" />
                      )}
                    </TableCell>
                    <TableCell
                      className="whitespace-nowrap font-medium text-xs"
                      onClick={() => toggleExpand(group.trade_date)}
                    >
                      {group.trade_date}
                    </TableCell>
                    <TableCell
                      className="whitespace-nowrap font-mono text-muted-foreground text-xs"
                      title={group.job_id ?? undefined}
                    >
                      {shortJobId(group.job_id ?? "")}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs">
                      <span className={gs.color}>
                        {isActive ? (
                          <span className="inline-flex items-center gap-1">
                            <Loader2 className="h-3 w-3 animate-spin" />
                            {gs.label}
                          </span>
                        ) : (
                          gs.label
                        )}
                      </span>
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-muted-foreground text-xs">
                      {fileProgress(group)}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs">
                      {fmt(sumRows(group, "rows_inserted"))}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs">
                      {fmt(sumRows(group, "rows_downloaded"))}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs">
                      {fmt(sumRows(group, "rows_skipped"))}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs">
                      {fmt(sumRows(group, "rows_rejected"))}
                    </TableCell>
                    <TableCell className="max-w-[160px] truncate text-xs">
                      {gs.label === JobStatus.FAILED &&
                      group.children.find((c) => c.error_message)
                        ?.error_message ? (
                        <span
                          className="block truncate text-red-500 text-xs"
                          title={
                            group.children.find((c) => c.error_message)
                              ?.error_message ?? undefined
                          }
                        >
                          {group.children.find((c) => c.error_message)
                            ?.error_message ?? null}
                        </span>
                      ) : null}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-muted-foreground text-xs">
                      {group.children[0]?.created_at
                        ?.slice(0, 19)
                        .replace("T", " ") ?? "-"}
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      {group.job_id && isActive ? (
                        <div className="flex items-center gap-0.5">
                          <Button
                            variant="ghost"
                            size="icon"
                            className="h-6 w-6"
                            title="Cancel job"
                            onClick={() => sendCancel(group.job_id!)}
                          >
                            <Square className="h-3 w-3 text-red-500" />
                          </Button>
                          {gs.label === JobStatus.PAUSED ? (
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-6 w-6"
                              title="Resume job"
                              onClick={() => sendResume(group.job_id!)}
                            >
                              <Play className="h-3 w-3 text-green-500" />
                            </Button>
                          ) : (
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-6 w-6"
                              title="Pause job"
                              onClick={() => sendPause(group.job_id!)}
                            >
                              <Pause className="h-3 w-3 text-orange-500" />
                            </Button>
                          )}
                        </div>
                      ) : null}
                    </TableCell>
                  </TableRow>
                  {isExpanded &&
                    group.children.map((child) => (
                      <TableRow
                        key={`${child.trade_date}-${child.file_key}`}
                        className="bg-muted/10"
                      >
                        <TableCell />
                        <TableCell className="text-muted-foreground text-xs" />
                        <TableCell className="font-mono text-muted-foreground text-xs" />
                        {FILE_COLUMNS.map((col) => (
                          <TableCell
                            key={col.key}
                            className="whitespace-nowrap text-xs"
                          >
                            {col.render(child)}
                          </TableCell>
                        ))}
                        <TableCell />
                      </TableRow>
                    ))}
                </Fragment>
              );
            })}
            {groups.length === 0 && (
              <TableRow>
                <TableCell
                  colSpan={12}
                  className="h-24 text-center text-muted-foreground"
                >
                  No records found.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>

      <div className="flex items-center justify-between">
        <ServerPagination
          page={search.page}
          pages={resp?.pages ?? 1}
          onPageChange={(page) =>
            navigate({ search: (prev) => ({ ...prev, page }) })
          }
        />
        <span className="text-muted-foreground text-xs">
          {items.length} records shown
        </span>
      </div>
    </div>
  );
}

function Fragment({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
