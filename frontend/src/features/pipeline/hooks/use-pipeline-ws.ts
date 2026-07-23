import { useCallback, useEffect, useRef, useState } from "react";
import type { WsServerMessage } from "../types/ws.ts";

const WS_URL = "ws://localhost:8000/api/v1/pipeline/ws";
const RECONNECT_DELAY = 3_000;
const MAX_RECONNECT_ATTEMPTS = 20;

export type WsConnectionStatus =
	| "connecting"
	| "connected"
	| "disconnected";

function toStatus(ws: WebSocket | null): WsConnectionStatus {
	if (!ws) return "disconnected";
	switch (ws.readyState) {
		case WebSocket.CONNECTING:
			return "connecting";
		case WebSocket.OPEN:
			return "connected";
		default:
			return "disconnected";
	}
}

export function usePipelineWs(
	onMessage?: (msg: WsServerMessage) => void,
) {
	const [connectionStatus, setConnectionStatus] =
		useState<WsConnectionStatus>("disconnected");
	const wsRef = useRef<WebSocket | null>(null);
	const attemptRef = useRef(0);
	const onMessageRef = useRef(onMessage);
	onMessageRef.current = onMessage;

	const connect = useCallback(() => {
		if (
			wsRef.current &&
			(wsRef.current.readyState === WebSocket.OPEN ||
				wsRef.current.readyState === WebSocket.CONNECTING)
		) {
			return;
		}

		attemptRef.current += 1;
		const ws = new WebSocket(WS_URL);
		wsRef.current = ws;
		setConnectionStatus("connecting");

		ws.onopen = () => {
			attemptRef.current = 0;
			setConnectionStatus("connected");
		};

		ws.onmessage = (event: MessageEvent<string>) => {
			try {
				const msg = JSON.parse(event.data) as WsServerMessage;
				onMessageRef.current?.(msg);
			} catch {
				// ignore malformed messages
			}
		};

		ws.onclose = () => {
			setConnectionStatus("disconnected");
			if (attemptRef.current < MAX_RECONNECT_ATTEMPTS) {
				setTimeout(connect, RECONNECT_DELAY);
			}
		};

		ws.onerror = () => {
			// onclose will fire after this, triggering reconnect logic
		};
	}, []);

	useEffect(() => {
		connect();
		return () => {
			attemptRef.current = MAX_RECONNECT_ATTEMPTS; // stop reconnecting
			wsRef.current?.close();
			wsRef.current = null;
		};
	}, [connect]);

	const send = useCallback((data: unknown) => {
		if (wsRef.current?.readyState === WebSocket.OPEN) {
			wsRef.current.send(JSON.stringify(data));
		}
	}, []);

	const sendCancel = useCallback(
		(jobId: string) => {
			send({ action: "cancel", job_id: jobId });
		},
		[send],
	);

	const sendPause = useCallback(
		(jobId: string) => {
			send({ action: "pause", job_id: jobId });
		},
		[send],
	);

	const sendResume = useCallback(
		(jobId: string) => {
			send({ action: "resume", job_id: jobId });
		},
		[send],
	);

	const sendSubscribe = useCallback(
		(jobIds: string[]) => {
			send({ action: "subscribe", job_ids: jobIds });
		},
		[send],
	);

	return {
		connectionStatus,
		sendCancel,
		sendPause,
		sendResume,
		sendSubscribe,
	} as const;
}
