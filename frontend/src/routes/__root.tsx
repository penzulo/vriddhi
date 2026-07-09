import { TanStackDevtools } from "@tanstack/react-devtools";
import type { QueryClient } from "@tanstack/react-query";
import {
	createRootRouteWithContext,
	HeadContent,
	Link,
	Outlet,
	Scripts,
	useRouter,
} from "@tanstack/react-router";
import {
	Sidebar,
	SidebarContent,
	SidebarFooter,
	SidebarGroup,
	SidebarHeader,
	SidebarInset,
	SidebarMenu,
	SidebarMenuButton,
	SidebarMenuItem,
	SidebarProvider,
	SidebarTrigger,
} from "#/components/ui/sidebar.tsx";
import appCss from "../styles.css?url";

interface MyRouterContext {
	queryClient: QueryClient;
}

export const Route = createRootRouteWithContext<MyRouterContext>()({
	head: () => ({
		meta: [
			{ charSet: "utf-8" },
			{ name: "viewport", content: "width=device-width, initial-scale=1" },
			{ title: "vriddhi — NSE end-of-day data" },
			{
				name: "description",
				content: "NSE end-of-day data pipeline, archive, and screener.",
			},
		],
		links: [{ rel: "stylesheet", href: appCss }],
	}),
	component: RootDocument,
	notFoundComponent: NotFound,
	errorComponent: ErrorBoundary,
});

function NotFound() {
	return (
		<div className="flex min-h-[60vh] flex-col items-center justify-center gap-3 p-6 text-center">
			<h1 className="font-bold text-4xl text-muted-foreground/30">404</h1>
			<p className="text-muted-foreground text-sm">This page does not exist.</p>
			<Link
				to="/"
				className="text-lagoon-deep text-sm no-underline hover:underline"
			>
				Go home
			</Link>
		</div>
	);
}

function ErrorBoundary({ error, reset }: { error: Error; reset: () => void }) {
	return (
		<div className="flex min-h-[60vh] flex-col items-center justify-center gap-3 p-6 text-center">
			<h1 className="font-bold text-4xl text-red-500/30">Error</h1>
			<p className="max-w-prose text-muted-foreground text-sm">
				{error.message}
			</p>
			<button
				type="button"
				onClick={reset}
				className="text-lagoon-deep text-sm hover:underline"
			>
				Try again
			</button>
		</div>
	);
}

const navItems = [
	{ to: "/", label: "Home", icon: "⟁" },
	{ to: "/cm", label: "CM Equity", icon: "CM" },
	{ to: "/fo/eod", label: "F&O Contracts", icon: "FO" },
	{ to: "/fo/participant-oi", label: "Participant OI", icon: "OI" },
	{ to: "/indices", label: "Indices", icon: "IX" },
	{ to: "/pipeline", label: "Pipeline", icon: "⬡" },
];

function RootDocument() {
	const router = useRouter();

	return (
		<html lang="en">
			<head>
				<HeadContent />
			</head>
			<body>
				<SidebarProvider>
					<Sidebar>
						<SidebarHeader className="border-sidebar-border border-b px-4 py-3">
							<Link
								to="/"
								className="display-title font-semibold text-lg tracking-tight no-underline"
							>
								vriddhi
							</Link>
						</SidebarHeader>
						<SidebarContent>
							<SidebarGroup>
								<SidebarMenu>
									{navItems.map((item) => {
										const isActive =
											item.to === "/"
												? router.state.location.pathname === "/"
												: router.state.location.pathname.startsWith(item.to);
										return (
											<SidebarMenuItem key={item.to}>
												<SidebarMenuButton asChild isActive={isActive}>
													<Link to={item.to} className="no-underline">
														<span className="w-5 font-mono text-xs opacity-60">
															{item.icon}
														</span>
														<span>{item.label}</span>
													</Link>
												</SidebarMenuButton>
											</SidebarMenuItem>
										);
									})}
								</SidebarMenu>
							</SidebarGroup>
						</SidebarContent>
						<SidebarFooter className="border-sidebar-border border-t px-4 py-3 text-sidebar-foreground/50 text-xs">
							growth · increase
						</SidebarFooter>
					</Sidebar>
					<SidebarInset>
						<div className="flex items-center gap-2 border-sidebar-border border-b px-4 py-2">
							<SidebarTrigger />
							<span className="text-sidebar-foreground/40 text-xs">
								vriddhi
							</span>
						</div>
						<main className="flex-1">
							<Outlet />
						</main>
					</SidebarInset>
				</SidebarProvider>
				<TanStackDevtools config={{ position: "bottom-right" }} />
				<Scripts />
			</body>
		</html>
	);
}
