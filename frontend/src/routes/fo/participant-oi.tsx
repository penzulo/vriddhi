import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { ParticipantOiPage } from "#/features/fo/pages/ParticipantOiPage.tsx";
import { getListParticipantOiQueryOptions } from "#/lib/api/endpoints.ts";

export const participantOiSearchSchema = z.object({
	page: z.number().catch(1),
	size: z.number().catch(50),
	participant: z.enum(["CLIENT", "PRO", "FII", "DII"]).optional(),
	sort: z.string().optional(),
	desc: z.boolean().catch(false),
});

export const Route = createFileRoute("/fo/participant-oi")({
	validateSearch: participantOiSearchSchema,
	loaderDeps: ({ search: { page, size, participant, sort, desc } }) => ({
		page,
		size,
		participant,
		sort,
		desc,
	}),
	loader: ({ deps, context: { queryClient }, abortController }) => {
		const options = getListParticipantOiQueryOptions({
			page: deps.page,
			size: deps.size,
			participant: deps.participant || undefined,
		});

		abortController.signal.addEventListener("abort", () => {
			queryClient.cancelQueries({ queryKey: options.queryKey });
		});

		queryClient.ensureQueryData(options);
	},
	component: ParticipantOiPage,
});
