/**
 * Manually maintained (Orval not yet regenerated).
 * backend
 * OpenAPI spec version: 0.1.0
 */
import type { PipelineJobRow } from "./pipelineJobRow.ts";

export interface PaginatedResponsePipelineJobRow {
	/** List of items for the current page. */
	items: PipelineJobRow[];
	/**
	 * Total number of items matching the query across all pages.
	 * @minimum 0
	 */
	total: number;
	/**
	 * Current page number (1-indexed).
	 * @minimum 1
	 */
	page: number;
	/**
	 * Number of items requested per page.
	 * @minimum 1
	 * @maximum 500
	 */
	size: number;
	/**
	 * Total number of pages (``ceil(total / size)``).
	 * @minimum 0
	 */
	pages: number;
}
