import type { WsConnectionStatus } from "../hooks/use-pipeline-ws.ts";

const CONFIG: Record<WsConnectionStatus, { dot: string; label: string }> = {
	connected: {
		dot: "bg-green-500",
		label: "Connected",
	},
	connecting: {
		dot: "bg-yellow-400 animate-pulse",
		label: "Connecting...",
	},
	disconnected: {
		dot: "bg-red-500",
		label: "Disconnected",
	},
};

export function WsConnectionIndicator({
	status,
}: {
	status: WsConnectionStatus;
}) {
	const cfg = CONFIG[status];
	return (
		<span
			className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-medium text-[11px] text-muted-foreground"
			title={`WebSocket: ${cfg.label}`}
		>
			<span className={`h-2 w-2 rounded-full ${cfg.dot}`} />
			{cfg.label}
		</span>
	);
}
