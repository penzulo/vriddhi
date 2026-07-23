/**
 * Manually maintained (Orval not yet regenerated).
 * backend
 * OpenAPI spec version: 0.1.0
 */

/**
 * Lifecycle status of a pipeline job.
 */
export type JobStatus = (typeof JobStatus)[keyof typeof JobStatus];

export const JobStatus = {
	PENDING: "PENDING",
	RUNNING: "RUNNING",
	PAUSED: "PAUSED",
	CANCELLED: "CANCELLED",
	COMPLETED: "COMPLETED",
	FAILED: "FAILED",
} as const;
