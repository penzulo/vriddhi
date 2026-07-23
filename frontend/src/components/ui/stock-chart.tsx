import {
	Bar,
	CartesianGrid,
	ComposedChart,
	Line,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
} from "recharts";
import { useGetCmEodSymbol } from "#/lib/api/endpoints.ts";
import type { CmEodRow } from "#/lib/api/model/cmEodRow.ts";

interface StockChartProps {
	symbol: string;
}

interface ChartPoint {
	date: string;
	close: number;
	volume: number;
	open: number;
	high: number;
	low: number;
	prevClose: number;
}

function toChartData(rows: CmEodRow[]): ChartPoint[] {
	return rows
		.filter((r) => r.close != null)
		.map((r) => ({
			date: r.trade_date.slice(0, 10),
			close: Number(r.close),
			volume: r.volume,
			open: Number(r.open),
			high: Number(r.high),
			low: Number(r.low),
			prevClose: Number(r.prev_close),
		}));
}

const formatter = new Intl.NumberFormat("en-IN", {
	maximumFractionDigits: 2,
});

function formatPrice(n: number): string {
	return `₹${formatter.format(n)}`;
}

function formatVol(n: number): string {
	if (n >= 1e7) return `${(n / 1e7).toFixed(1)}Cr`;
	if (n >= 1e5) return `${(n / 1e5).toFixed(1)}L`;
	return formatter.format(n);
}

export function StockChart({ symbol }: StockChartProps) {
	const { data, isLoading, isError } = useGetCmEodSymbol(symbol);

	const chartData = data ? toChartData(data) : [];
	const isUp =
		chartData.length > 0
			? chartData[chartData.length - 1].close >= chartData[0].close
			: true;
	const lineColor = isUp ? "#22c55e" : "#ef4444";

	if (isLoading) {
		return (
			<div className="flex h-64 items-center justify-center text-muted-foreground text-sm">
				Loading chart data…
			</div>
		);
	}

	if (isError) {
		return (
			<div className="flex h-64 items-center justify-center text-destructive text-sm">
				Failed to load chart data.
			</div>
		);
	}

	if (chartData.length === 0) {
		return (
			<div className="flex h-64 items-center justify-center text-muted-foreground text-sm">
				No data available for {symbol}.
			</div>
		);
	}

	const maxVol = Math.max(...chartData.map((d) => d.volume));

	return (
		<div className="h-64 w-full">
			<ResponsiveContainer width="100%" height="100%">
				<ComposedChart
					data={chartData}
					margin={{ top: 4, right: 4, bottom: 0, left: 0 }}
				>
					<CartesianGrid strokeDasharray="3 3" className="stroke-border/50" />
					<XAxis
						dataKey="date"
						tick={{ fontSize: 10 }}
						tickLine={false}
						axisLine={false}
						minTickGap={40}
					/>
					<YAxis
						yAxisId="price"
						orientation="right"
						tick={{ fontSize: 10 }}
						tickLine={false}
						axisLine={false}
						tickFormatter={formatPrice}
						domain={["auto", "auto"]}
						width={72}
					/>
					<YAxis
						yAxisId="volume"
						orientation="left"
						tick={{ fontSize: 10 }}
						tickLine={false}
						axisLine={false}
						tickFormatter={formatVol}
						domain={[0, maxVol * 4]}
						width={48}
					/>
					<Tooltip
						content={({ active, payload }) => {
							if (!active || !payload?.length) return null;
							const d = payload[0].payload as ChartPoint;
							return (
								<div className="space-y-1 rounded-md border bg-popover px-3 py-2 text-xs shadow-md">
									<p className="font-medium">{d.date}</p>
									<p>
										O: {formatPrice(d.open)} &nbsp; H: {formatPrice(d.high)}
									</p>
									<p>
										L: {formatPrice(d.low)} &nbsp; C:{" "}
										<span
											className={
												d.close >= d.prevClose
													? "text-green-500"
													: "text-red-500"
											}
										>
											{formatPrice(d.close)}
										</span>
									</p>
									<p className="text-muted-foreground">
										Vol: {formatVol(d.volume)}
									</p>
								</div>
							);
						}}
					/>
					<Line
						yAxisId="price"
						type="monotone"
						dataKey="close"
						stroke={lineColor}
						strokeWidth={1.5}
						dot={false}
					/>
					<Bar
						yAxisId="volume"
						dataKey="volume"
						fill={lineColor}
						opacity={0.15}
					/>
				</ComposedChart>
			</ResponsiveContainer>
		</div>
	);
}
