import { keepPreviousData, useQueryClient } from "@tanstack/react-query";
import { getRouteApi, useNavigate } from "@tanstack/react-router";
import { Loader2 } from "lucide-react";
import { type ReactNode, useEffect } from "react";
import { ServerPagination } from "#/components/ui/server-pagination.tsx";
import { SymbolCombobox } from "#/components/ui/symbol-combobox.tsx";
import {
	Table,
	TableBody,
	TableCell,
	TableHead,
	TableHeader,
	TableRow,
} from "#/components/ui/table.tsx";
import {
	getListCmEodQueryOptions,
	useListCmEod,
	useListCmEodSymbols,
} from "#/lib/api/endpoints.ts";
import type { CmEodRow } from "#/lib/api/model/cmEodRow.ts";
import { StockChart } from "#/components/ui/stock-chart.tsx";

const routeApi = getRouteApi("/cm");

// Formatting helpers
const priceCols = new Set([
	"open",
	"high",
	"low",
	"close",
	"prev_close",
	"last_price",
	"week52_high",
	"week52_low",
]);
const numCols = new Set(["volume", "delivery_qty", "trades"]);

function fmt(val: unknown, key: string): string {
	if (val === null || val === undefined) return "-";
	if (typeof val === "number") {
		if (numCols.has(key)) return val.toLocaleString("en-IN");
		return val.toFixed(2);
	}
	if (typeof val === "string") {
		const n = Number(val);
		if (!Number.isNaN(n)) {
			if (priceCols.has(key)) return n.toFixed(2);
			return n.toLocaleString("en-IN", { maximumFractionDigits: 2 });
		}
		if (key === "trade_date") return val.slice(0, 10);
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

const COLUMNS: Column<CmEodRow>[] = [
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
		render: (row) => fmt(row.trade_date, "trade_date"),
	},
	{
		key: "open",
		header: "Open",
		sortable: true,
		render: (row) => fmt(row.open, "open"),
	},
	{
		key: "high",
		header: "High",
		sortable: true,
		render: (row) => fmt(row.high, "high"),
	},
	{
		key: "low",
		header: "Low",
		sortable: true,
		render: (row) => fmt(row.low, "low"),
	},
	{
		key: "close",
		header: "Close",
		sortable: true,
		render: (row) => fmt(row.close, "close"),
	},
	{
		key: "prev_close",
		header: "Prev",
		sortable: true,
		render: (row) => fmt(row.prev_close, "prev_close"),
	},
	{
		key: "last_price",
		header: "LTP",
		sortable: true,
		render: (row) => fmt(row.last_price, "last_price"),
	},
	{
		key: "volume",
		header: "Vol",
		sortable: true,
		render: (row) => fmt(row.volume, "volume"),
	},
	{
		key: "delivery_qty",
		header: "Del",
		sortable: true,
		render: (row) => fmt(row.delivery_qty, "delivery_qty"),
	},
	{
		key: "delivery_pct",
		header: "Del%",
		sortable: true,
		render: (row) => fmt(row.delivery_pct, "delivery_pct"),
	},
	{
		key: "trades",
		header: "Trd",
		sortable: true,
		render: (row) => fmt(row.trades, "trades"),
	},
	{
		key: "week52_high",
		header: "52H",
		sortable: true,
		render: (row) => fmt(row.week52_high, "week52_high"),
	},
	{
		key: "week52_low",
		header: "52L",
		sortable: true,
		render: (row) => fmt(row.week52_low, "week52_low"),
	},
];

export function CmPage() {
	const search = routeApi.useSearch();
	const navigate = useNavigate({ from: "/cm" });
	const queryClient = useQueryClient();

	const { data: cmResp, isFetching } = useListCmEod(
		{
			page: search.page,
			size: search.size,
			symbol: search.symbol || undefined,
		},
		{ query: { placeholderData: keepPreviousData } },
	);

	useEffect(() => {
		if (cmResp && search.page < cmResp.pages) {
			queryClient.prefetchQuery(
				getListCmEodQueryOptions({
					page: search.page + 1,
					size: search.size,
					symbol: search.symbol || undefined,
				}),
			);
		}
	}, [search.page, search.size, search.symbol, cmResp, queryClient]);

	const { data: symbolsData } = useListCmEodSymbols({
		query: { staleTime: 24 * 60 * 60 * 1000 },
	});
	const symbols = symbolsData?.symbols ?? [];

	const items = cmResp?.items ?? [];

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

	function renderArrow(column: Column<CmEodRow>) {
		if (!column.sortable || search.sort !== column.key) return null;
		return search.desc ? " ↓" : " ↑";
	}

	return (
		<div className="space-y-4 p-4">
			<div className="flex items-center gap-2">
				<h1 className="font-semibold text-lg">CM Equity — Daily Bhavcopy</h1>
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
							search: (prev) => ({ ...prev, symbol, page: 1 }),
						})
					}
				/>
				<span className="text-muted-foreground text-xs">
					{cmResp?.total ?? 0} total records
				</span>
			</div>

			{search.symbol && (
				<div className="rounded-md border p-4">
					<h2 className="mb-2 text-xs font-medium text-muted-foreground">
						{search.symbol} — Price History
					</h2>
					<StockChart symbol={search.symbol} />
				</div>
			)}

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
							<TableRow key={`${row.symbol}-${row.trade_date}`}>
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
					pages={cmResp?.pages ?? 1}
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
