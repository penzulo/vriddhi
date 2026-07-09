import { Button } from "./button.tsx";

interface ServerPaginationProps {
	page: number;
	pages: number;
	onPageChange: (page: number) => void;
}

export function ServerPagination({
	page,
	pages,
	onPageChange,
}: ServerPaginationProps) {
	return (
		<div className="flex items-center gap-2">
			<Button
				variant="outline"
				size="sm"
				onClick={() => onPageChange(1)}
				disabled={page <= 1}
			>
				««
			</Button>
			<Button
				variant="outline"
				size="sm"
				onClick={() => onPageChange(Math.max(1, page - 1))}
				disabled={page <= 1}
			>
				«
			</Button>
			<Button
				variant="outline"
				size="sm"
				onClick={() => onPageChange(page + 1)}
				disabled={pages === 0 || page >= pages}
			>
				»
			</Button>
			<Button
				variant="outline"
				size="sm"
				onClick={() => onPageChange(Math.max(1, pages))}
				disabled={pages === 0 || page >= pages}
			>
				»»
			</Button>
			<span className="text-muted-foreground text-xs">
				P. {page}/{Math.max(1, pages)}
			</span>
		</div>
	);
}
