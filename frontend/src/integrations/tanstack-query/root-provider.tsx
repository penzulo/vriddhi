import { QueryClient } from "@tanstack/react-query";

export function getContext() {
	const queryClient = new QueryClient({
		defaultOptions: {
			queries: {
				// Bhavcopy data is historical and immutable — never refetch
				// automatically. Data only changes once per day; hard-refresh
				// to see the next day's data.
				staleTime: Infinity,
			},
		},
	});

	return {
		queryClient,
	};
}
export default function TanstackQueryProvider() {}
