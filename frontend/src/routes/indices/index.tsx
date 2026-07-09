import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { IndicesPage } from "#/features/indices/pages/IndicesPage.tsx";
import { getListIndicesQueryOptions } from "#/lib/api/endpoints.ts";

export const indicesSearchSchema = z.object({
	page: z.number().catch(1),
	size: z.number().catch(50),
	index_name: z.string().optional(),
	sort: z.string().optional(),
	desc: z.boolean().catch(false),
});

export const Route = createFileRoute("/indices/")({
	validateSearch: indicesSearchSchema,
	loaderDeps: ({ search: { page, size, index_name, sort, desc } }) => ({
		page,
		size,
		index_name,
		sort,
		desc,
	}),
	loader: ({ deps, context: { queryClient }, abortController }) => {
		const options = getListIndicesQueryOptions({
			page: deps.page,
			size: deps.size,
			index_name: deps.index_name || undefined,
		});

		abortController.signal.addEventListener("abort", () => {
			queryClient.cancelQueries({ queryKey: options.queryKey });
		});

		queryClient.ensureQueryData(options);
	},
	component: IndicesPage,
});
