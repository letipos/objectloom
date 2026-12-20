// Generated from the local FastAPI schema.
export interface paths {
    "/api/v1/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Runs */
        get: operations["list_runs_api_v1_runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/runs/{run_id}/artifacts/{key}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Artifact */
        get: operations["artifact_api_v1_runs__run_id__artifacts__key__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/runs/{run_id}/evaluations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Evaluations */
        get: operations["evaluations_api_v1_runs__run_id__evaluations_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** Artifact */
        Artifact: {
            /** Key */
            key: string;
            /** Width */
            width: number;
            /** Height */
            height: number;
        };
        /** Evidence */
        Evidence: {
            /** Id */
            id: string;
            /** Candidate Id */
            candidate_id: string;
            /** Candidate Hash */
            candidate_hash: string | null;
            /** Reference Hash */
            reference_hash: string | null;
            /**
             * Binding
             * @enum {string}
             */
            binding: "matched" | "unavailable" | "mismatch";
            /**
             * Annotations
             * @enum {string}
             */
            annotations: "bound" | "partial" | "mismatch" | "missing";
            /** Patches */
            patches: string;
            /**
             * Preservation
             * @enum {string}
             */
            preservation: "verified" | "failed" | "unavailable";
            /** Opaque Pixels */
            opaque_pixels: number | null;
            /** Mismatches */
            mismatches: number | null;
            /** Definition */
            definition: string | null;
            /**
             * Review
             * @enum {string}
             */
            review: "unreviewed" | "accepted" | "rejected";
            /** Reviewer */
            reviewer: string | null;
            /** Reason */
            reason: string | null;
            /** Metrics */
            metrics: components["schemas"]["Metric"][];
            /** Overlays */
            overlays: string[];
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** Metric */
        Metric: {
            /** Name */
            name: string;
            /** Value */
            value: number | null;
            /** Unit */
            unit?: string | null;
            /** Method */
            method: string;
            /** Status */
            status: string;
            /** Limitation */
            limitation?: string | null;
        };
        /** Run */
        Run: {
            /** Id */
            id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "creative" | "hybrid" | "fidelity" | "evaluation" | "legacy" | "unknown";
            /** Title */
            title: string;
            /** Status */
            status: string;
            /** Started */
            started?: string | null;
            /** Backend */
            backend?: string | null;
            /** Model */
            model?: string | null;
            /** Seed */
            seed?: number | null;
            /** Steps */
            steps?: number | null;
            /** Seconds */
            seconds?: number | null;
            /** Reference Name */
            reference_name?: string | null;
            /** Prompt */
            prompt?: string | null;
            /** Shadow */
            shadow?: boolean | null;
            /** Background */
            background?: string | null;
            /** Artifacts */
            artifacts?: components["schemas"]["Artifact"][];
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    list_runs_api_v1_runs_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Run"][];
                };
            };
        };
    };
    artifact_api_v1_runs__run_id__artifacts__key__get: {
        parameters: {
            query?: {
                preview?: boolean;
            };
            header?: never;
            path: {
                run_id: string;
                key: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "image/png": string;
                    "image/jpeg": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    evaluations_api_v1_runs__run_id__evaluations_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Evidence"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
