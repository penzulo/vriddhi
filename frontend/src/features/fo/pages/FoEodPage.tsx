import { keepPreviousData, useQueryClient } from "@tanstack/react-query";
import { getRouteApi, useNavigate } from "@tanstack/react-router";
import { Loader2 } from "lucide-react";
import { type ReactNode, useEffect, useMemo } from "react";
import { ServerPagination } from "#/components/ui/server-pagination.tsx";
import {
	Select,
	SelectContent,
	SelectItem,
	SelectTrigger,
	SelectValue,
} from "#/components/ui/select.tsx";
import { SymbolCombobox } from "#/components/ui/symbol-combobox.tsx";
import {
	Table,
	TableBody,
	TableCell,
	TableHead,
	TableHeader,
	TableRow,
} from "#/components/ui/table.tsx";
import { Button } from "#/components/ui/button.tsx";
import { FoStockChart } from "#/components/ui/fo-stock-chart.tsx";
import {
	getListFoEodQueryOptions,
	useGetFoEodSymbol,
	useListFoEod,
	useListFoEodSymbols,
} from "#/lib/api/endpoints.ts";
import type { FoEodRow } from "#/lib/api/model/foEodRow.ts";

const routeApi = getRouteApi("/fo/eod");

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

const COLUMNS: Column<FoEodRow>[] = [
	{
		key: "symbol",
		header: "Symbol",
		sortable: true,
		render: (row) => row.symbol,
	},
	{
		key: "trade_date",
		header: "Date",
		sortable: true,
		render: (row) => fmt(row.trade_date),
	},
	{
		key: "expiry_date",
		header: "Expiry",
		sortable: true,
		render: (row) => fmt(row.expiry_date),
	},
	{
		key: "option_type",
		header: "Type",
		sortable: true,
		render: (row) => fmt(row.option_type),
	},
	{
		key: "strike_price",
		header: "Strike",
		sortable: true,
		render: (row) => fmt(row.strike_price),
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
		key: "settle_price",
		header: "Settle",
		sortable: true,
		render: (row) => fmt(row.settle_price),
	},
	{
		key: "volume",
		header: "Vol",
		sortable: true,
		render: (row) => fmt(row.volume),
	},
	{
		key: "open_interest",
		header: "OI",
		sortable: true,
		render: (row) => fmt(row.open_interest),
	},
	{
		key: "oi_change",
		header: "OI Chg",
		sortable: true,
		render: (row) => fmt(row.oi_change),
	},
	{
		key: "is_in_ban",
		header: "Ban",
		sortable: true,
		render: (row) =>
			row.is_in_ban ? (
				<span className="font-bold text-[11px] text-red-500">BAN</span>
			) : null,
	},
];

export function FoEodPage() {
	const search = routeApi.useSearch();
	const navigate = useNavigate({ from: "/fo/eod" });
	const queryClient = useQueryClient();

	const { data: resp, isFetching } = useListFoEod(
		{
			page: search.page,
			size: search.size,
			symbol: search.symbol || undefined,
			instrument_type: search.instrument_type || undefined,
			expiry_date: search.expiry_date || undefined,
		},
		{ query: { placeholderData: keepPreviousData } },
	);

	useEffect(() => {
		if (resp && search.page < resp.pages) {
			queryClient.prefetchQuery(
				getListFoEodQueryOptions({
					page: search.page + 1,
					size: search.size,
					symbol: search.symbol || undefined,
					instrument_type: search.instrument_type || undefined,
					expiry_date: search.expiry_date || undefined,
				}),
			);
		}
	}, [
		search.page,
		search.size,
		search.symbol,
		search.instrument_type,
		search.expiry_date,
		resp,
		queryClient,
	]);

	const { data: symbolsData } = useListFoEodSymbols({
		query: { staleTime: 60 * 60 * 1000 },
	});
	const symbols = symbolsData?.symbols ?? [];

	/* ── Chart data (futures) ── */
	const { data: chartDataRaw, isLoading: chartLoading } = useGetFoEodSymbol(
		search.symbol ?? "",
		search.instrument_type === "OPTIDX" || search.instrument_type === "OPTSTK"
			? undefined
			: { instrument_type: search.instrument_type || undefined },
		{ query: { enabled: !!search.symbol } },
	);

	const expiries = useMemo(() => {
		if (!chartDataRaw) return [];
		const seen = new Set<string>();
		const result: string[] = [];
		for (const r of chartDataRaw) {
			const key = r.expiry_date.slice(0, 10);
			if (!seen.has(key)) {
				seen.add(key);
				result.push(key);
			}
		}
		return result.sort();
	}, [chartDataRaw]);

	const chartData = useMemo(() => {
		if (!chartDataRaw || !search.expiry_date) return [];
		return chartDataRaw.filter((r) => r.expiry_date.startsWith(search.expiry_date!));
	}, [chartDataRaw, search.expiry_date]);

	const isOptionsTab =
		search.instrument_type === "OPTIDX" ||
		search.instrument_type === "OPTSTK";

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

	function renderArrow(column: Column<FoEodRow>) {
		if (!column.sortable || search.sort !== column.key) return null;
		return search.desc ? " ↓" : " ↑";
	}

	return (
		<div className="space-y-4 p-4">
			<div className="flex items-center gap-2">
				<h1 className="font-semibold text-lg">
					F&O Contracts — Daily Bhavcopy
				</h1>
				{isFetching && (
					<Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
				)}
			</div>

			<div className="flex flex-wrap items-center gap-3">
				<SymbolCombobox
					symbols={symbols}
					value={search.symbol}
					onValueChange={(symbol) =>
						navigate({
							search: (prev) => ({
								...prev,
								symbol,
								instrument_type: undefined,
								expiry_date: undefined,
								page: 1,
							}),
						})
					}
				/>

				<div className="flex items-center gap-1 rounded-md border p-0.5">
					<Button
						variant={
							!search.instrument_type || search.instrument_type === "FUTSTK"
								? "default"
								: "ghost"
						}
						size="sm"
						className="h-7 px-3 text-xs"
						onClick={() =>
							navigate({
								search: (prev) => ({
									...prev,
									instrument_type: "FUTSTK",
									expiry_date: undefined,
									page: 1,
								}),
							})
						}
					>
						Futures
					</Button>
					<Button
						variant={
							search.instrument_type === "OPTIDX" ||
							search.instrument_type === "OPTSTK"
								? "default"
								: "ghost"
						}
						size="sm"
						className="h-7 px-3 text-xs"
						onClick={() =>
							navigate({
								search: (prev) => ({
									...prev,
									instrument_type: "OPTIDX",
									expiry_date: undefined,
									page: 1,
								}),
							})
						}
					>
						Options
					</Button>
				</div>

				{/* TODO: add strike + option_type selectors when Options tab is live */}

				{search.symbol && expiries.length > 0 && (
					<Select
						value={search.expiry_date ?? ""}
						onValueChange={(v) =>
							navigate({
								search: (prev) => ({
									...prev,
									expiry_date: v || undefined,
									page: 1,
								}),
							})
						}
					>
						<SelectTrigger className="w-36 text-xs font-mono">
							<SelectValue placeholder="Select expiry…" />
						</SelectTrigger>
						<SelectContent>
							{expiries.map((e) => (
								<SelectItem key={e} value={e} className="font-mono text-xs">
									{e}
								</SelectItem>
							))}
						</SelectContent>
					</Select>
				)}

				<span className="text-muted-foreground text-xs">
					{resp?.total ?? 0} total records
				</span>
			</div>

			{search.symbol && search.expiry_date && !isOptionsTab && chartData.length > 0 && (
				<div className="rounded-md border p-4">
					<h2 className="mb-2 text-xs font-medium text-muted-foreground">
						{search.symbol} — {search.expiry_date} — Settle Price & OI
					</h2>
					{chartLoading ? (
						<div className="flex h-64 items-center justify-center text-sm text-muted-foreground">
							Loading chart data…
						</div>
					) : (
						<FoStockChart data={chartData} />
					)}
				</div>
			)}

			{/* TODO: Options chart — add LayerChart once strike/type selectors are wired.
			     For now the table shows options rows when OPTIDX/OPTSTK is selected. */}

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
							<TableRow
								key={`${row.symbol}-${row.trade_date}-${row.expiry_date}-${row.strike_price}-${i}`}
							>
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
