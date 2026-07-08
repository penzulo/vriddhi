import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { CmPage } from "#/features/cm/pages/CmPage.tsx";
import {
	getListCmEodQueryOptions,
	getListCmEodSymbolsQueryOptions,
} from "#/lib/api/endpoints.ts";

export const cmSearchSchema = z.object({
	page: z.number().catch(1),
	size: z.number().catch(50),
	symbol: z.string().optional(),
	sort: z.string().optional(),
	desc: z.boolean().catch(false),
});

export const Route = createFileRoute("/cm")({
	validateSearch: cmSearchSchema,
	loaderDeps: ({ search: { page, size, symbol, sort, desc } }) => ({
		page,
		size,
		symbol,
		sort,
		desc,
	}),
	loader: ({ deps, context: { queryClient } }) => {
		queryClient.ensureQueryData(getListCmEodSymbolsQueryOptions());

		const options = getListCmEodQueryOptions({
			page: deps.page,
			size: deps.size,
			symbol: deps.symbol || undefined,
		});

		queryClient.cancelQueries(options);
		queryClient.ensureQueryData(options);
	},
	component: CmPage,
});
