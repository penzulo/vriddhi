/**
 * Manually maintained (Orval not yet regenerated).
 * backend
 * OpenAPI spec version: 0.1.0
 */

/**
 * Summary of a single pipeline job.
 */
export interface PipelineJobRow {
	/** Unique job identifier. */
	id: string;
	/** Trading date being processed. */
	trade_date: string;
	/** Current job lifecycle status. */
	status: string;
	/** Number of file keys processed so far. */
	file_keys_done: number;
	/** Total number of file keys to process. */
	file_keys_total: number;
	/** Error message if the job failed. */
	error_message?: string | null;
	/** Timestamp when the job was created. */
	created_at?: string | null;
	/** Timestamp when the job started running. */
	started_at?: string | null;
	/** Timestamp when the job reached a terminal status. */
	finished_at?: string | null;
}
