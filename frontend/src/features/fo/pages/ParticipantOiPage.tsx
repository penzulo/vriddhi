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
	getListParticipantOiQueryOptions,
	useListParticipantOi,
} from "#/lib/api/endpoints.ts";
import type { ParticipantOiRow } from "#/lib/api/model/participantOiRow.ts";

const routeApi = getRouteApi("/fo/participant-oi");

function fmt(val: unknown): string {
	if (val === null || val === undefined) return "-";
	if (typeof val === "number") return val.toLocaleString("en-IN");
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

const COLUMNS: Column<ParticipantOiRow>[] = [
	{
		key: "trade_date",
		header: "Date",
		sortable: true,
		render: (row) => fmt(row.trade_date),
	},
	{
		key: "participant",
		header: "Participant",
		sortable: true,
		render: (row) => fmt(row.participant),
	},
	{
		key: "future_long",
		header: "Fut Long",
		sortable: true,
		render: (row) => fmt(row.future_long),
	},
	{
		key: "future_short",
		header: "Fut Short",
		sortable: true,
		render: (row) => fmt(row.future_short),
	},
	{
		key: "option_call_long",
		header: "Opt Call Long",
		sortable: true,
		render: (row) => fmt(row.option_call_long),
	},
	{
		key: "option_call_short",
		header: "Opt Call Short",
		sortable: true,
		render: (row) => fmt(row.option_call_short),
	},
	{
		key: "option_put_long",
		header: "Opt Put Long",
		sortable: true,
		render: (row) => fmt(row.option_put_long),
	},
	{
		key: "option_put_short",
		header: "Opt Put Short",
		sortable: true,
		render: (row) => fmt(row.option_put_short),
	},
	{
		key: "total_long",
		header: "Total Long",
		sortable: true,
		render: (row) => fmt(row.total_long),
	},
	{
		key: "total_short",
		header: "Total Short",
		sortable: true,
		render: (row) => fmt(row.total_short),
	},
];

export function ParticipantOiPage() {
	const search = routeApi.useSearch();
	const navigate = useNavigate({ from: "/fo/participant-oi" });
	const queryClient = useQueryClient();

	const {
		data: resp,
		isFetching,
		refetch,
	} = useListParticipantOi(
		{
			page: search.page,
			size: search.size,
			participant: search.participant || undefined,
		},
		{ query: { placeholderData: keepPreviousData } },
	);

	useEffect(() => {
		if (resp && search.page < resp.pages) {
			queryClient.prefetchQuery(
				getListParticipantOiQueryOptions({
					page: search.page + 1,
					size: search.size,
					participant: search.participant || undefined,
				}),
			);
		}
	}, [search.page, search.size, search.participant, resp, queryClient]);

	const [inputValue, setInputValue] = useState(search.participant ?? "");
	const debouncedParticipant = useDebounce(inputValue, 300);

	useEffect(() => {
		const val = debouncedParticipant.toUpperCase();
		if (val !== (search.participant ?? "")) {
			navigate({
				search: (prev) => ({
					...prev,
					participant: val ? (val as any) : undefined,
					page: 1,
				}),
			});
		}
	}, [debouncedParticipant, search.participant, navigate]);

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

	function renderArrow(column: Column<ParticipantOiRow>) {
		if (!column.sortable || search.sort !== column.key) return null;
		return search.desc ? " ↓" : " ↑";
	}

	return (
		<div className="space-y-4 p-4">
			<div className="flex items-center gap-2">
				<h1 className="font-semibold text-lg">Participant Open Interest</h1>
				<RefreshButton refetch={refetch} isFetching={isFetching} />
			</div>

			<div className="flex flex-wrap items-center gap-3">
				<Input
					placeholder="Filter participant…"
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
						{items.map((row, _i) => (
							<TableRow key={`${row.trade_date}-${row.participant}`}>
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
