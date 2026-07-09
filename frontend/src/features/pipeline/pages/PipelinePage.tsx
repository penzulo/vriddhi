import { keepPreviousData, useQueryClient } from "@tanstack/react-query";
import { getRouteApi, Link, Outlet, useNavigate } from "@tanstack/react-router";
import { Loader2, Play } from "lucide-react";
import { RefreshButton } from "#/components/ui/refresh-button.tsx";
import { type ReactNode, useEffect, useState } from "react";
import { Button } from "#/components/ui/button.tsx";
import { Input } from "#/components/ui/input.tsx";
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
import { IngestStatus, type PipelineStatusRow } from "#/lib/api/model/index.ts";

const routeApi = getRouteApi("/pipeline");

// Active (non-terminal) statuses that should trigger polling
const ACTIVE_STATUSES = new Set<string>([
	IngestStatus.DOWNLOADING,
	IngestStatus.PARSING,
	IngestStatus.LOADING,
]);

const STATUS_COLORS: Record<string, string> = {
	[IngestStatus.SUCCESS]: "text-green-600",
	[IngestStatus.FAILED]: "text-red-600",
	[IngestStatus.PARTIAL]: "text-orange-500",
	[IngestStatus.SKIPPED]: "text-muted-foreground",
	[IngestStatus.MANUAL]: "text-muted-foreground",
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

type Column<T> = {
	key: keyof T | string;
	header: string;
	sortable?: boolean;
	render: (row: T) => ReactNode;
};

const COLUMNS: Column<PipelineStatusRow>[] = [
	{
		key: "trade_date",
		header: "Date",
		sortable: true,
		render: (row) => row.trade_date,
	},
	{
		key: "file_key",
		header: "File Key",
		sortable: true,
		render: (row) => row.file_key,
	},
	{
		key: "status",
		header: "Status",
		sortable: true,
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
		sortable: true,
		render: (row) => fmt(row.rows_inserted),
	},
	{
		key: "rows_downloaded",
		header: "Downloaded",
		sortable: true,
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
					className="block max-w-[240px] truncate text-red-500 text-xs"
					title={row.error_message}
				>
					{row.error_message}
				</span>
			) : null,
	},
	{
		key: "created_at",
		header: "Created",
		sortable: true,
		render: (row) => row.created_at?.slice(0, 19).replace("T", " ") ?? "-",
	},
];

export function PipelinePage() {
	const search = routeApi.useSearch();
	const navigate = useNavigate({ from: "/pipeline" });
	const queryClient = useQueryClient();

	const { data: resp, isFetching, refetch } = useGetPipelineStatus(
		{
			page: search.page,
			size: search.size,
			trade_date: search.trade_date || undefined,
			status: search.status || undefined,
		},
		{
			query: {
				placeholderData: keepPreviousData,
				// Poll every 3 s while any row is in a non-terminal state.
				// React Query stops polling automatically when this returns false.
				refetchInterval: (query) =>
					query.state.data?.items.some((r) => ACTIVE_STATUSES.has(r.status))
						? 3_000
						: false,
			},
		},
	);

	// TODO: when polling detects a transition from active → terminal status
	// (SUCCESS/PARTIAL), invalidate the corresponding EoD query keys so that
	// CM/FO/indices/participant-OI pages fetch fresh data on next visit.
	// Map file_key → query key:
	//   CM_BHAVCOPY_UDIFF   → ["/api/v1/cm/eod"]
	//   FO_BHAVCOPY_UDIFF   → ["/api/v1/fo/eod"]
	//   FO_PARTICIPANT_OI   → ["/api/v1/fo/participant-oi"]
	//   INDEX_SNAPSHOT      → ["/api/v1/indices"]

	useEffect(() => {
		if (resp && search.page < resp.pages) {
			queryClient.prefetchQuery(
				getGetPipelineStatusQueryOptions({
					page: search.page + 1,
					size: search.size,
					trade_date: search.trade_date || undefined,
					status: search.status || undefined,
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

	const items = resp?.items ?? [];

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

	function renderArrow(column: Column<PipelineStatusRow>) {
		if (!column.sortable || search.sort !== column.key) return null;
		return search.desc ? " ↓" : " ↑";
	}

	return (
		<div className="space-y-4 p-4">
			{/* The Outlet renders the /pipeline/trigger Sheet on top of this page */}
			<Outlet />

			<div className="flex items-center justify-between">
				<div className="flex items-center gap-2">
					<h1 className="font-semibold text-lg">Pipeline — Ingestion Audit</h1>
					<RefreshButton refetch={refetch} isFetching={isFetching} />
				</div>
				{/* Navigate to child route to open the trigger Sheet */}
				<Button size="sm" asChild>
					<Link to="/pipeline/trigger">
						<Play className="mr-1.5 h-3.5 w-3.5" />
						Trigger
					</Link>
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
								status: (e.target.value as any) || undefined,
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
							{COLUMNS.map((column) => (
								<TableHead
									key={column.key}
									className="whitespace-nowrap text-xs"
								>
									{column.sortable ? (
										<button
											type="button"
											onClick={() => toggleSort(column.key as string)}
											className="-mx-1 w-full rounded px-1 text-left hover:bg-muted/50"
										>
											{column.header}
											{renderArrow(column)}
										</button>
									) : (
										column.header
									)}
								</TableHead>
							))}
						</TableRow>
					</TableHeader>
					<TableBody>
						{items.map((row, i) => (
							<TableRow key={`${row.trade_date}-${row.file_key}-${i}`}>
								{COLUMNS.map((column) => (
									<TableCell
										key={column.key}
										className="whitespace-nowrap text-xs"
									>
										{column.render(row)}
									</TableCell>
								))}
							</TableRow>
						))}
						{items.length === 0 && (
							<TableRow>
								<TableCell
									colSpan={COLUMNS.length}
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
