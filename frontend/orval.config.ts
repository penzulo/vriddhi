import { defineConfig } from "orval";

export default defineConfig({
	api: {
		input: {
			target: "http://localhost:8000/openapi.json",
		},
		output: {
			target: "src/lib/api/endpoints.ts",
			schemas: "src/lib/api/model",
			client: "react-query",
			httpClient: "axios",
			clean: true,
			override: {
				mutator: {
					path: "./src/lib/api-mutator.ts",
					name: "customInstance",
				},
				query: {
					useQuery: true,
					useSuspenseQuery: true,
				},
				operations: {
					triggerPipeline: {
						query: { useQuery: false, useMutation: true },
					},
					triggerPipelineRange: {
						query: { useQuery: false, useMutation: true },
					},
				},
			},
		},
		hooks: {
			afterAllFilesWrite: [
				"biome check --write --unsafe .",
				"biome format --write .",
			],
		},
	},
});
