import { createFileRoute } from "@tanstack/react-router";
import { TriggerSheet } from "#/features/pipeline/components/TriggerSheet.tsx";

export const Route = createFileRoute("/pipeline/trigger")({
	component: TriggerSheet,
});
