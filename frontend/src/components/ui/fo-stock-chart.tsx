import {
	Bar,
	ComposedChart,
	CartesianGrid,
	Line,
	ResponsiveContainer,
	Tooltip,
	XAxis,
	YAxis,
} from "recharts";
import type { FoEodRow } from "#/lib/api/model/foEodRow.ts";

interface FoStockChartProps {
	data: FoEodRow[];
}

interface ChartPoint {
	date: string;
	settle: number;
	prevClose: number;
	volume: number;
	openInterest: number;
	oiChange: number;
	underlyingClose: number | null;
}

function toChartData(rows: FoEodRow[]): ChartPoint[] {
	return rows
		.filter((r) => r.settle_price != null)
		.map((r) => ({
			date: r.trade_date.slice(0, 10),
			settle: Number(r.settle_price),
			prevClose: Number(r.prev_close),
			volume: r.volume,
			openInterest: r.open_interest,
			oiChange: r.oi_change,
			underlyingClose: r.underlying_close != null
				? Number(r.underlying_close)
				: null,
		}));
}

const formatter = new Intl.NumberFormat("en-IN", {
	maximumFractionDigits: 2,
});

function formatPrice(n: number): string {
	return `₹${formatter.format(n)}`;
}

function formatOI(n: number): string {
	if (n >= 1e7) return `${(n / 1e7).toFixed(1)}Cr`;
	if (n >= 1e5) return `${(n / 1e5).toFixed(1)}L`;
	if (n >= 1e3) return `${(n / 1e3).toFixed(1)}K`;
	return formatter.format(n);
}

export function FoStockChart({ data }: FoStockChartProps) {
	const chartData = toChartData(data);

	if (chartData.length === 0) {
		return (
			<div className="flex h-64 items-center justify-center text-sm text-muted-foreground">
				No settlement data available for this contract.
			</div>
		);
	}

	const last = chartData[chartData.length - 1];
	const first = chartData[0];
	const isUp = last.settle >= first.settle;
	const lineColor = isUp ? "#22c55e" : "#ef4444";
	const maxOI = Math.max(...chartData.map((d) => d.openInterest));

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
						yAxisId="oi"
						orientation="left"
						tick={{ fontSize: 10 }}
						tickLine={false}
						axisLine={false}
						tickFormatter={formatOI}
						domain={[0, maxOI * 4]}
						width={48}
					/>
					<Tooltip
						content={({ active, payload }) => {
							if (!active || !payload?.length) return null;
							const d = payload[0].payload as ChartPoint;
							return (
								<div className="rounded-md border bg-popover px-3 py-2 text-xs shadow-md">
									<div className="mb-1 font-medium">{d.date}</div>
									<div className="space-y-0.5">
										<p>
											Settle:{" "}
											<span
												className={
													d.settle >= d.prevClose
														? "text-green-500"
														: "text-red-500"
												}
											>
												{formatPrice(d.settle)}
											</span>
										</p>
										<p>
											OI: {formatOI(d.openInterest)}
											{d.oiChange !== 0 && (
												<span
													className={
														d.oiChange > 0 ? "text-green-500" : "text-red-500"
													}
												>
													{" "}
													({d.oiChange > 0 ? "+" : ""}
													{d.oiChange.toLocaleString("en-IN")})
												</span>
											)}
										</p>
										<p>Vol: {d.volume.toLocaleString("en-IN")}</p>
										{d.underlyingClose != null && (
											<p className="text-muted-foreground">
												Underlying: {formatPrice(d.underlyingClose)}
											</p>
										)}
									</div>
								</div>
							);
						}}
					/>
					<Line
						yAxisId="price"
						type="monotone"
						dataKey="settle"
						stroke={lineColor}
						strokeWidth={1.5}
						dot={false}
					/>
					<Bar
						yAxisId="oi"
						dataKey="openInterest"
						fill={lineColor}
						opacity={0.15}
					/>
				</ComposedChart>
			</ResponsiveContainer>
		</div>
	);
}
