import { useNavigate } from "@tanstack/react-router";
import { addDays, format } from "date-fns";
import { useState } from "react";
import { Button } from "#/components/ui/button.tsx";
import { Input } from "#/components/ui/input.tsx";
import {
	Sheet,
	SheetContent,
	SheetDescription,
	SheetHeader,
	SheetTitle,
} from "#/components/ui/sheet.tsx";
import {
	useTriggerPipeline,
	useTriggerPipelineRange,
} from "#/lib/api/endpoints.ts";

export function TriggerSheet() {
	const navigate = useNavigate();

	const triggerMutation = useTriggerPipeline();
	const triggerRangeMutation = useTriggerPipelineRange();

	const [singleDate, setSingleDate] = useState(
		format(new Date(), "yyyy-MM-dd"),
	);
	const [fromDate, setFromDate] = useState(
		format(addDays(new Date(), -7), "yyyy-MM-dd"),
	);
	const [toDate, setToDate] = useState(format(new Date(), "yyyy-MM-dd"));

	function handleClose() {
		navigate({ to: "/pipeline", search: {} as any });
	}

	return (
		<Sheet
			open
			onOpenChange={(open) => {
				if (!open) handleClose();
			}}
		>
			<SheetContent>
				<SheetHeader>
					<SheetTitle>Trigger Pipeline</SheetTitle>
					<SheetDescription>
						Manually trigger ingestion for a single date or a date range. Jobs
						appear in the audit table below with live WebSocket updates.
					</SheetDescription>
				</SheetHeader>

				<div className="mt-6 space-y-6">
					{/* Single date trigger */}
					<div className="space-y-2">
						<p className="font-medium text-sm">Single date</p>
						<div className="flex flex-wrap items-center gap-2">
							<Input
								type="date"
								value={singleDate}
								onChange={(e) => setSingleDate(e.target.value)}
								className="w-44"
							/>
							<Button
								size="sm"
								disabled={triggerMutation.isPending}
								onClick={() =>
									triggerMutation.mutate({ data: { trade_date: singleDate } })
								}
							>
								{triggerMutation.isPending ? "Triggering…" : "Trigger"}
							</Button>
						</div>
						{triggerMutation.isSuccess && (
							<div className="space-y-1 rounded-md border border-green-200 bg-green-50 p-2 text-green-700 text-xs dark:border-green-800 dark:bg-green-950 dark:text-green-400">
								<p>{triggerMutation.data.message}</p>
								<p className="font-mono">
									Job ID: {triggerMutation.data.job_id.slice(0, 12)}…
								</p>
								<p>
									Status:{" "}
									<span className="font-medium">
										{triggerMutation.data.status ?? "PENDING"}
									</span>
								</p>
							</div>
						)}
						{triggerMutation.isError && (
							<p className="text-red-600 text-xs">
								{String(triggerMutation.error)}
							</p>
						)}
					</div>

					{/* Date range trigger */}
					<div className="space-y-2">
						<p className="font-medium text-sm">Date range</p>
						<div className="flex flex-wrap items-center gap-2">
							<div className="flex items-center gap-1">
								<span className="text-muted-foreground text-xs">From</span>
								<Input
									type="date"
									value={fromDate}
									onChange={(e) => setFromDate(e.target.value)}
									className="w-44"
								/>
							</div>
							<div className="flex items-center gap-1">
								<span className="text-muted-foreground text-xs">To</span>
								<Input
									type="date"
									value={toDate}
									onChange={(e) => setToDate(e.target.value)}
									className="w-44"
								/>
							</div>
						</div>
						<Button
							size="sm"
							disabled={triggerRangeMutation.isPending}
							onClick={() =>
								triggerRangeMutation.mutate({
									data: {
										from_date: fromDate,
										to_date: toDate,
										concurrency: 4,
									},
								})
							}
						>
							{triggerRangeMutation.isPending ? "Triggering…" : "Trigger Range"}
						</Button>
						{triggerRangeMutation.isSuccess && (
							<div className="space-y-1 rounded-md border border-green-200 bg-green-50 p-2 text-green-700 text-xs dark:border-green-800 dark:bg-green-950 dark:text-green-400">
								<p>{triggerRangeMutation.data.message}</p>
								<p className="font-mono">
									Jobs:{" "}
									{triggerRangeMutation.data.job_ids
										.map((id: string) => id.slice(0, 12))
										.join(", ")}
								</p>
							</div>
						)}
						{triggerRangeMutation.isError && (
							<p className="text-red-600 text-xs">
								{String(triggerRangeMutation.error)}
							</p>
						)}
					</div>
				</div>
			</SheetContent>
		</Sheet>
	);
}
