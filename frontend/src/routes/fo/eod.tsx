import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { FoEodPage } from "#/features/fo/pages/FoEodPage.tsx";
import {
	getListFoEodQueryOptions,
	getListFoEodSymbolsQueryOptions,
} from "#/lib/api/endpoints.ts";

export const foEodSearchSchema = z.object({
	page: z.number().catch(1),
	size: z.number().catch(50),
	symbol: z.string().optional(),
	instrument_type: z.string().catch("FUTSTK"),
	expiry_date: z.string().optional(),
	sort: z.string().optional(),
	desc: z.boolean().catch(false),
});

export const Route = createFileRoute("/fo/eod")({
	validateSearch: foEodSearchSchema,
	loaderDeps: ({
		search: { page, size, symbol, instrument_type, expiry_date, sort, desc },
	}) => ({
		page,
		size,
		symbol,
		instrument_type,
		expiry_date,
		sort,
		desc,
	}),
	loader: ({ deps, context: { queryClient }, abortController }) => {
		queryClient.ensureQueryData(getListFoEodSymbolsQueryOptions());

		const options = getListFoEodQueryOptions({
			page: deps.page,
			size: deps.size,
			symbol: deps.symbol || undefined,
			instrument_type: deps.instrument_type || undefined,
			expiry_date: deps.expiry_date || undefined,
		});

		abortController.signal.addEventListener("abort", () => {
			queryClient.cancelQueries({ queryKey: options.queryKey });
		});

		queryClient.ensureQueryData(options);
	},
	component: FoEodPage,
});
