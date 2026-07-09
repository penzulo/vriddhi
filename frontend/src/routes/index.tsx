import { createFileRoute, Link } from "@tanstack/react-router";

export const Route = createFileRoute("/")({ component: Home });

const datasets = [
	{
		to: "/cm",
		title: "CM Equity",
		desc: "Daily bhavcopy — OHLCV, delivery %, 52-week high/low.",
		icon: "CM",
	},
	{
		to: "/fo/eod",
		title: "F&O Contracts",
		desc: "Futures and options — expiry, strike, open interest.",
		icon: "FO",
	},
	{
		to: "/fo/participant-oi",
		title: "Participant OI",
		desc: "FII / DII / Client / Pro open interest by contract type.",
		icon: "OI",
	},
	{
		to: "/indices",
		title: "Index Snapshots",
		desc: "Nifty 50, Bank Nifty, sectoral indices.",
		icon: "IX",
	},
	{
		to: "/pipeline",
		title: "Pipeline",
		desc: "Ingestion audit log, status, and manual trigger.",
		icon: "⬡",
	},
];

function Home() {
	return (
		<div className="p-6">
			<section className="mb-8">
				<p className="island-kicker mb-3">Project</p>
				<h1 className="display-title mb-3 text-[clamp(2.2rem,5vw,3.4rem)] leading-tight">
					vriddhi
					<br />
					<span className="text-[var(--lagoon-deep)] italic">वृद्धि</span>
				</h1>
				<p className="max-w-lg text-[var(--sea-ink-soft)] text-sm leading-relaxed">
					NSE end-of-day data pipeline, archive, and screener.
				</p>
			</section>

			<section>
				<h2 className="island-kicker mb-4">Datasets</h2>
				<div className="grid gap-3 sm:grid-cols-2">
					{datasets.map((ds) => (
						<Link
							key={ds.to}
							to={ds.to}
							className="feature-card block rounded-lg border border-[var(--line)] p-4 no-underline hover:border-[var(--lagoon-deep)]"
						>
							<span className="mb-1 block font-mono text-[var(--lagoon-deep)] text-xs">
								{ds.icon}
							</span>
							<h3 className="mb-0.5 font-semibold text-[var(--sea-ink)] text-sm">
								{ds.title}
							</h3>
							<p className="text-[var(--sea-ink-soft)] text-xs leading-relaxed">
								{ds.desc}
							</p>
						</Link>
					))}
				</div>
			</section>
		</div>
	);
}
