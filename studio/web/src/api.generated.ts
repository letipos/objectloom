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
    "/api/v1/capabilities": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Capabilities */
        get: operations["capabilities_api_v1_capabilities_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/backgrounds": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Backgrounds */
        get: operations["backgrounds_api_v1_backgrounds_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/uploads": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Upload */
        post: operations["upload_api_v1_uploads_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/uploads/{upload_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Uploaded Image */
        get: operations["uploaded_image_api_v1_uploads__upload_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/generations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Generate */
        post: operations["generate_api_v1_generations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Jobs */
        get: operations["list_jobs_api_v1_jobs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Job */
        get: operations["get_job_api_v1_jobs__job_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/{job_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cancel Job */
        post: operations["cancel_job_api_v1_jobs__job_id__cancel_post"];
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
        /** AlphaPolicyInput */
        AlphaPolicyInput: {
            /**
             * Opaque Threshold
             * @default 250
             */
            opaque_threshold: number;
            /**
             * Transparent Threshold
             * @default 0
             */
            transparent_threshold: number;
        };
        /** Artifact */
        Artifact: {
            /** Key */
            key: string;
            /** Width */
            width: number;
            /** Height */
            height: number;
        };
        /** BackendCapabilityInfo */
        BackendCapabilityInfo: {
            /** Id */
            id: string;
            /** Label */
            label: string;
            /** Enabled */
            enabled: boolean;
            /** Reason */
            reason?: string | null;
            /** Supported Models */
            supported_models?: string[];
            /**
             * Supports Text To Image
             * @default true
             */
            supports_text_to_image: boolean;
            /**
             * Supports Reference Edit
             * @default false
             */
            supports_reference_edit: boolean;
            /**
             * Max Reference Images
             * @default 0
             */
            max_reference_images: number;
            /** Supported Quantizations */
            supported_quantizations?: string[];
            /** Verified Quantizations */
            verified_quantizations?: string[];
            /** Unverified Quantizations */
            unverified_quantizations?: string[];
            /** Default Quantization */
            default_quantization?: string | null;
            /**
             * Default Model
             * @default
             */
            default_model: string;
            /**
             * Default Steps
             * @default 16
             */
            default_steps: number;
            /** Default Dimensions */
            default_dimensions?: number[];
            /**
             * Requires Dimensions Multiple Of
             * @default 16
             */
            requires_dimensions_multiple_of: number;
        };
        /** BackgroundOption */
        BackgroundOption: {
            /** Run Id */
            run_id: string;
            /** Artifact Key */
            artifact_key: string;
            /** Label */
            label: string;
            /** Title */
            title: string;
            /** Width */
            width: number;
            /** Height */
            height: number;
            /** Source Kind */
            source_kind: string;
        };
        /** BriefInput */
        BriefInput: {
            /**
             * Scene
             * @default
             */
            scene: string;
            /**
             * Surface
             * @default
             */
            surface: string;
            /**
             * Lighting
             * @default
             */
            lighting: string;
            /**
             * Composition
             * @default
             */
            composition: string;
            /**
             * Mood
             * @default
             */
            mood: string;
            /** Raw Prompt */
            raw_prompt?: string | null;
        };
        /** Capabilities */
        Capabilities: {
            /** Modes */
            modes: ("fidelity" | "creative" | "hybrid")[];
            /** Backends */
            backends: components["schemas"]["BackendCapabilityInfo"][];
            /**
             * Default Mode
             * @default creative
             * @enum {string}
             */
            default_mode: "fidelity" | "creative" | "hybrid";
            /** Max Reference Images */
            max_reference_images: number;
            /** Max Upload Bytes */
            max_upload_bytes: number;
            /** Max Image Pixels */
            max_image_pixels: number;
            /** Max Job Input Bytes */
            max_job_input_bytes: number;
            /** Max Job Input Pixels */
            max_job_input_pixels: number;
            /** Min Dimension */
            min_dimension: number;
            /** Max Dimension */
            max_dimension: number;
            /** Dimension Multiple */
            dimension_multiple: number;
            /** Upload Media Types */
            upload_media_types: string[];
            /** Shadow Defaults */
            shadow_defaults: {
                [key: string]: unknown;
            };
            /** Alpha Defaults */
            alpha_defaults: {
                [key: string]: number;
            };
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
        /** GenerationJob */
        GenerationJob: {
            /** Id */
            id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
            /**
             * Mode
             * @enum {string}
             */
            mode: "fidelity" | "creative" | "hybrid";
            /** Created At */
            created_at: string;
            /** Started At */
            started_at?: string | null;
            /** Finished At */
            finished_at?: string | null;
            /** Elapsed Seconds */
            elapsed_seconds?: number | null;
            /** Queue Position */
            queue_position?: number | null;
            /** Run Id */
            run_id?: string | null;
            /** Background Run Id */
            background_run_id?: string | null;
            error?: components["schemas"]["JobError"] | null;
            summary: components["schemas"]["JobSummary"];
        };
        /** GenerationRequest */
        GenerationRequest: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "fidelity" | "creative" | "hybrid";
            /** Reference Upload Ids */
            reference_upload_ids?: string[];
            brief?: components["schemas"]["BriefInput"];
            /** Backend */
            backend?: string | null;
            /** Model */
            model?: string | null;
            /** Quantization */
            quantization?: string | null;
            /**
             * Seed
             * @default 42
             */
            seed: number;
            /**
             * Steps
             * @default 16
             */
            steps: number;
            /**
             * Width
             * @default 1024
             */
            width: number;
            /**
             * Height
             * @default 1024
             */
            height: number;
            /** Background Upload Id */
            background_upload_id?: string | null;
            historical_background?: components["schemas"]["HistoricalBackgroundInput"] | null;
            shadow?: components["schemas"]["ShadowInput"];
            support_anchor?: components["schemas"]["SupportAnchorInput"] | null;
            alpha_policy?: components["schemas"]["AlphaPolicyInput"];
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** HistoricalBackgroundInput */
        HistoricalBackgroundInput: {
            /** Run Id */
            run_id: string;
            /** Artifact Key */
            artifact_key: string;
        };
        /** JobError */
        JobError: {
            /** Code */
            code: string;
            /** Message */
            message: string;
        };
        /** JobSummary */
        JobSummary: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "fidelity" | "creative" | "hybrid";
            /** Backend */
            backend?: string | null;
            /** Model */
            model?: string | null;
            /** Quantization */
            quantization?: string | null;
            /** Seed */
            seed?: number | null;
            /** Steps */
            steps?: number | null;
            /** Width */
            width?: number | null;
            /** Height */
            height?: number | null;
            /** Prompt */
            prompt?: string | null;
            /** Reference Names */
            reference_names?: string[];
            /** Background */
            background?: string | null;
            /** Shadow Enabled */
            shadow_enabled?: boolean | null;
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
            /** Quantization */
            quantization?: string | null;
            /** Background Run Id */
            background_run_id?: string | null;
            /** Composition Backend */
            composition_backend?: string | null;
            /** Scene Backend */
            scene_backend?: string | null;
            /** Background Origin Run Id */
            background_origin_run_id?: string | null;
            /** Artifacts */
            artifacts?: components["schemas"]["Artifact"][];
        };
        /** ShadowInput */
        ShadowInput: {
            /**
             * Enabled
             * @default true
             */
            enabled: boolean;
            /**
             * Opacity
             * @default 0.5
             */
            opacity: number;
            /**
             * Offset X
             * @default 0
             */
            offset_x: number;
            /**
             * Offset Y
             * @default 8
             */
            offset_y: number;
            /**
             * Spread
             * @default 0.85
             */
            spread: number;
            /**
             * Softness
             * @default 24
             */
            softness: number;
        };
        /** SupportAnchorInput */
        SupportAnchorInput: {
            /** Y */
            y: number;
            /** X */
            x: number;
            /** Width */
            width: number;
        };
        /** UploadInfo */
        UploadInfo: {
            /** Id */
            id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "reference" | "background";
            /** Display Name */
            display_name: string;
            /** Width */
            width: number;
            /** Height */
            height: number;
            /** Size Bytes */
            size_bytes: number;
            /** Sha256 */
            sha256: string;
            /** Media Type */
            media_type: string;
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
    capabilities_api_v1_capabilities_get: {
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
                    "application/json": components["schemas"]["Capabilities"];
                };
            };
        };
    };
    backgrounds_api_v1_backgrounds_get: {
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
                    "application/json": components["schemas"]["BackgroundOption"][];
                };
            };
        };
    };
    upload_api_v1_uploads_post: {
        parameters: {
            query?: {
                kind?: string;
                filename?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UploadInfo"];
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
    uploaded_image_api_v1_uploads__upload_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                upload_id: string;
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
                    "application/json": unknown;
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
    generate_api_v1_generations_post: {
        parameters: {
            query?: never;
            header?: {
                "Idempotency-Key"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GenerationRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GenerationJob"];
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
    list_jobs_api_v1_jobs_get: {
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
                    "application/json": components["schemas"]["GenerationJob"][];
                };
            };
        };
    };
    get_job_api_v1_jobs__job_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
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
                    "application/json": components["schemas"]["GenerationJob"];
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
    cancel_job_api_v1_jobs__job_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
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
                    "application/json": components["schemas"]["GenerationJob"];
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
