import { keepPreviousData, useQueryClient } from "@tanstack/react-query";
import { getRouteApi, useNavigate } from "@tanstack/react-router";
import { type ReactNode, useEffect, useState } from "react";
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
	getListIndicesQueryOptions,
	useListIndices,
} from "#/lib/api/endpoints.ts";
import type { IndexSnapshotRow } from "#/lib/api/model/indexSnapshotRow.ts";

const routeApi = getRouteApi("/indices/");

function fmt(val: unknown): string {
	if (val === null || val === undefined) return "-";
	if (typeof val === "number") return val.toFixed(2);
	if (typeof val === "string") {
		const n = Number(val);
		if (!Number.isNaN(n)) return n.toFixed(2);
		return val;
	}
	return String(val);
}

type Column<T> = {
	key: keyof T | string;
	header: string;
	sortable?: boolean;
	render: (row: T) => ReactNode;
};

const COLUMNS: Column<IndexSnapshotRow>[] = [
	{
		key: "index_name",
		header: "Index",
		sortable: true,
		render: (row) => row.index_name,
	},
	{
		key: "trade_date",
		header: "Date",
		sortable: true,
		render: (row) => fmt(row.trade_date),
	},
	{
		key: "open",
		header: "Open",
		sortable: true,
		render: (row) => fmt(row.open),
	},
	{
		key: "high",
		header: "High",
		sortable: true,
		render: (row) => fmt(row.high),
	},
	{
		key: "low",
		header: "Low",
		sortable: true,
		render: (row) => fmt(row.low),
	},
	{
		key: "close",
		header: "Close",
		sortable: true,
		render: (row) => fmt(row.close),
	},
	{
		key: "points_change",
		header: "Chg",
		sortable: true,
		render: (row) => fmt(row.points_change),
	},
	{
		key: "percent_change",
		header: "Chg %",
		sortable: true,
		render: (row) => fmt(row.percent_change),
	},
	{
		key: "volume",
		header: "Vol",
		sortable: true,
		render: (row) => fmt(row.volume),
	},
	{
		key: "turnover",
		header: "T/O",
		sortable: true,
		render: (row) => fmt(row.turnover),
	},
];

export function IndicesPage() {
	const search = routeApi.useSearch();
	const navigate = useNavigate({ from: "/indices/" });
	const queryClient = useQueryClient();

	const {
		data: resp,
		isFetching,
		refetch,
	} = useListIndices(
		{
			page: search.page,
			size: search.size,
			index_name: search.index_name || undefined,
		},
		{ query: { placeholderData: keepPreviousData } },
	);

	useEffect(() => {
		if (resp && search.page < resp.pages) {
			queryClient.prefetchQuery(
				getListIndicesQueryOptions({
					page: search.page + 1,
					size: search.size,
					index_name: search.index_name || undefined,
				}),
			);
		}
	}, [search.page, search.size, search.index_name, resp, queryClient]);

	const [inputValue, setInputValue] = useState(search.index_name ?? "");
	const debouncedIndex = useDebounce(inputValue, 300);

	useEffect(() => {
		if (debouncedIndex !== (search.index_name ?? "")) {
			navigate({
				search: (prev) => ({
					...prev,
					index_name: debouncedIndex || undefined,
					page: 1,
				}),
			});
		}
	}, [debouncedIndex, search.index_name, navigate]);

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

	function renderArrow(column: Column<IndexSnapshotRow>) {
		if (!column.sortable || search.sort !== column.key) return null;
		return search.desc ? " ↓" : " ↑";
	}

	return (
		<div className="space-y-4 p-4">
			<div className="flex items-center gap-2">
				<h1 className="font-semibold text-lg">Index Snapshots</h1>
				<RefreshButton refetch={refetch} isFetching={isFetching} />
			</div>

			<div className="flex flex-wrap items-center gap-3">
				<Input
					placeholder="Filter index…"
					className="w-48"
					value={inputValue}
					onChange={(e) => setInputValue(e.target.value)}
				/>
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
						{items.map((row) => (
							<TableRow key={`${row.index_name}-${row.trade_date}`}>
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
									No results found.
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
						navigate({
							search: (prev) => ({ ...prev, page }),
						})
					}
				/>
				<span className="text-muted-foreground text-xs">
					{items.length} records shown
				</span>
			</div>
		</div>
	);
}
