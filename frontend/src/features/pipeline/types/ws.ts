/** Server → client: file-level progress update */
export interface WsProgress {
	type: "progress";
	job_id: string;
	trade_date: string;
	file_key: string;
	status: string;
	rows_inserted: number;
}

/** Server → client: job lifecycle transition */
export interface WsStatusChange {
	type: "status_change";
	job_id: string;
	trade_date: string;
	status: string;
	error?: string | null;
}

/** Server → client: acknowledgment of cancel/pause/resume/subscribe */
export interface WsAck {
	type: "cancel_ack" | "pause_ack" | "resume_ack" | "subscribe_ack";
	job_id?: string;
	job_ids?: string[];
	detail: string;
}

export type WsServerMessage =
	| WsProgress
	| WsStatusChange
	| WsAck
	| { type: "error"; detail: string };
