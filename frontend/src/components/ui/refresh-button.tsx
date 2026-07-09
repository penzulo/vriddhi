import { Loader2, RefreshCw } from "lucide-react";
import { Button } from "#/components/ui/button.tsx";

export function RefreshButton({
	refetch,
	isFetching,
}: {
	refetch: () => void;
	isFetching: boolean;
}) {
	return (
		<Button
			variant="ghost"
			size="icon"
			className="h-7 w-7"
			onClick={() => refetch()}
			disabled={isFetching}
			title="Refresh data"
		>
			{isFetching ? (
				<Loader2 className="h-4 w-4 animate-spin" />
			) : (
				<RefreshCw className="h-4 w-4" />
			)}
		</Button>
	);
}
