import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { PipelinePage } from "#/features/pipeline/pages/PipelinePage.tsx";
import { getGetPipelineStatusQueryOptions } from "#/lib/api/endpoints.ts";
import { IngestStatus } from "#/lib/api/model/index.ts";

export const pipelineSearchSchema = z.object({
	page: z.number().catch(1),
	size: z.number().catch(50),
	trade_date: z.string().optional(),
	status: z
		.enum(Object.values(IngestStatus) as [string, ...string[]])
		.optional(),
	sort: z.string().optional(),
	desc: z.boolean().catch(false),
});

export const Route = createFileRoute("/pipeline")({
	validateSearch: pipelineSearchSchema,
	loaderDeps: ({ search: { page, size, trade_date, status } }) => ({
		page,
		size,
		trade_date,
		status,
	}),
	loader: ({ deps, context: { queryClient }, abortController }) => {
		const options = getGetPipelineStatusQueryOptions({
			page: deps.page,
			size: deps.size,
			trade_date: deps.trade_date || undefined,
			status: deps.status || undefined,
		});

		abortController.signal.addEventListener("abort", () => {
			queryClient.cancelQueries({ queryKey: options.queryKey });
		});

		queryClient.ensureQueryData(options);
	},
	component: PipelinePage,
});
