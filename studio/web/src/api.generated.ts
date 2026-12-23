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
    "/api/v1/scenes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Scenes */
        get: operations["scenes_api_v1_scenes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/methods": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Methods */
        get: operations["methods_api_v1_methods_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/collections/plan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Collection Plan */
        post: operations["collection_plan_api_v1_collections_plan_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/collections": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Collections */
        get: operations["list_collections_api_v1_collections_get"];
        put?: never;
        /** Create Collection */
        post: operations["create_collection_api_v1_collections_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/collections/{collection_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Collection */
        get: operations["get_collection_api_v1_collections__collection_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/collections/{collection_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cancel Collection */
        post: operations["cancel_collection_api_v1_collections__collection_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/collections/{collection_id}/candidates/{candidate_id}/decision": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Collection Decision */
        post: operations["collection_decision_api_v1_collections__collection_id__candidates__candidate_id__decision_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/collections/{collection_id}/candidates/{candidate_id}/regenerate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Collection Regenerate */
        post: operations["collection_regenerate_api_v1_collections__collection_id__candidates__candidate_id__regenerate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/collections/{collection_id}/export/plan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Collection Export Plan */
        get: operations["collection_export_plan_api_v1_collections__collection_id__export_plan_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/collections/{collection_id}/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Collection Export */
        post: operations["collection_export_api_v1_collections__collection_id__export_post"];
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
    "/api/v1/runs/{run_id}/evaluation-context": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Evaluation Context */
        get: operations["evaluation_context_api_v1_runs__run_id__evaluation_context_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/evaluations/{evaluation_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Evaluation */
        get: operations["get_evaluation_api_v1_evaluations__evaluation_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/runs/{run_id}/annotations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Annotations */
        get: operations["list_annotations_api_v1_runs__run_id__annotations_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/annotations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Annotation */
        post: operations["create_annotation_api_v1_annotations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/annotations/{annotation_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Update Annotation */
        put: operations["update_annotation_api_v1_annotations__annotation_id__put"];
        post?: never;
        /** Delete Annotation */
        delete: operations["delete_annotation_api_v1_annotations__annotation_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/evaluations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Evaluate */
        post: operations["evaluate_api_v1_evaluations_post"];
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
        /** AnnotationDraftRequest */
        AnnotationDraftRequest: {
            /** Candidate Run Id */
            candidate_run_id: string;
            /** Reference Artifact Key */
            reference_artifact_key: string;
            /** Reference Sha256 */
            reference_sha256: string;
            /** Reference Size */
            reference_size: number[];
            /** Candidate Sha256 */
            candidate_sha256: string;
            /** Candidate Size */
            candidate_size: number[];
            /**
             * Status
             * @default draft
             * @enum {string}
             */
            status: "draft" | "approved";
            /**
             * Same Viewpoint
             * @default true
             */
            same_viewpoint: boolean;
            reference_polygon?: components["schemas"]["PolygonGeometry"] | null;
            candidate_polygon?: components["schemas"]["PolygonGeometry"] | null;
            /** Patches */
            patches?: {
                [key: string]: components["schemas"]["PatchPair"];
            };
        };
        /** AnnotationRecord */
        AnnotationRecord: {
            /** Id */
            id: string;
            /** Candidate Run Id */
            candidate_run_id: string;
            /** Reference Artifact Key */
            reference_artifact_key: string;
            /** Reference Sha256 */
            reference_sha256: string;
            /** Reference Size */
            reference_size: number[];
            /** Candidate Sha256 */
            candidate_sha256: string;
            /** Candidate Size */
            candidate_size: number[];
            /**
             * Status
             * @enum {string}
             */
            status: "draft" | "approved";
            /** Same Viewpoint */
            same_viewpoint: boolean;
            reference_polygon?: components["schemas"]["PolygonGeometry"] | null;
            candidate_polygon?: components["schemas"]["PolygonGeometry"] | null;
            /** Patches */
            patches?: {
                [key: string]: components["schemas"]["PatchPair"];
            };
            /** Feature Checklist */
            feature_checklist?: string[];
            /** Created At */
            created_at: string;
            /** Updated At */
            updated_at: string;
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
            pricing?: components["schemas"]["CloudPricing"] | null;
            /** Disclosure */
            disclosure?: string | null;
            /** Model Capabilities */
            model_capabilities?: components["schemas"]["CloudModelCapability"][];
        };
        /** BackgroundFitInfo */
        BackgroundFitInfo: {
            /**
             * Policy
             * @enum {string}
             */
            policy: "unchanged_matching_dimensions" | "cover_crop";
            /** Source Size */
            source_size: number[];
            /** Target Size */
            target_size: number[];
            /** Resized */
            resized: boolean;
            /**
             * Stretched
             * @default false
             */
            stretched: boolean;
            /** Alignment */
            alignment?: string | null;
            /** Interpolation */
            interpolation?: string | null;
            /**
             * Retained Source Area Fraction
             * @default 1
             */
            retained_source_area_fraction: number;
            /**
             * Cropped Source Area Fraction
             * @default 0
             */
            cropped_source_area_fraction: number;
            /**
             * Note
             * @default
             */
            note: string;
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
        /** CandidateOutput */
        CandidateOutput: {
            /** Artifact Key */
            artifact_key: string;
            /** File Name */
            file_name: string;
            /** Sha256 */
            sha256: string;
            /** Width */
            width: number;
            /** Height */
            height: number;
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
            /**
             * Max Source Image Pixels
             * @default 64000000
             */
            max_source_image_pixels: number;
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
            /**
             * Fixture Mode
             * @default false
             */
            fixture_mode: boolean;
            runtime_status?: components["schemas"]["RuntimeStatus"] | null;
        };
        /** CloudCostAuthorization */
        CloudCostAuthorization: {
            /**
             * Provider
             * @constant
             */
            provider: "bfl";
            /**
             * Acknowledged
             * @default false
             */
            acknowledged: boolean;
            /** Estimated Credits */
            estimated_credits: number;
            /** Estimated Usd */
            estimated_usd: number;
            /** Max Authorized Usd */
            max_authorized_usd: number;
            /**
             * Reference Transfer Acknowledged
             * @default false
             */
            reference_transfer_acknowledged: boolean;
        };
        /** CloudModelCapability */
        CloudModelCapability: {
            /** Model */
            model: string;
            /** Label */
            label: string;
            /** Modes */
            modes?: string[];
            /** Operations */
            operations?: string[];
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
             * Supports Mask
             * @default false
             */
            supports_mask: boolean;
            /**
             * Max Reference Images
             * @default 0
             */
            max_reference_images: number;
            /**
             * Supports Seed
             * @default false
             */
            supports_seed: boolean;
            /**
             * Supports Steps
             * @default false
             */
            supports_steps: boolean;
            /**
             * Supports Guidance
             * @default false
             */
            supports_guidance: boolean;
            /**
             * Supports Quantization
             * @default false
             */
            supports_quantization: boolean;
            /** Min Width */
            min_width?: number | null;
            /** Max Width */
            max_width?: number | null;
            /** Min Height */
            min_height?: number | null;
            /** Max Height */
            max_height?: number | null;
            /** Min Pixels */
            min_pixels?: number | null;
            /** Max Pixels */
            max_pixels?: number | null;
            /** Max Aspect Ratio */
            max_aspect_ratio?: number | null;
            /** Dimension Multiple Of */
            dimension_multiple_of?: number | null;
            /** Output Formats */
            output_formats?: string[];
            pricing?: components["schemas"]["CloudPricing"] | null;
            /** Pricing Tiers */
            pricing_tiers?: components["schemas"]["PricingTier"][];
            /** Notes */
            notes?: string[];
        };
        /** CloudPricing */
        CloudPricing: {
            /** Provider */
            provider: string;
            /** Model */
            model: string;
            /** Estimated Credits Per Image */
            estimated_credits_per_image: number;
            /** Estimated Usd Per Image */
            estimated_usd_per_image: number;
            /**
             * Currency
             * @default USD
             */
            currency: string;
            /** Basis */
            basis: string;
            /** Pricing Tiers */
            pricing_tiers?: components["schemas"]["PricingTier"][];
        };
        /** Collection */
        Collection: {
            /** Id */
            id: string;
            /**
             * Name
             * @default Untitled collection
             */
            name: string;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "succeeded" | "partial" | "failed" | "cancelled";
            /** Created At */
            created_at: string;
            /** Started At */
            started_at?: string | null;
            /** Finished At */
            finished_at?: string | null;
            plan: components["schemas"]["CollectionPlan"];
            cloud_authorization?: components["schemas"]["CollectionCloudAuthorization"] | null;
            /** Candidates */
            candidates: components["schemas"]["CollectionCandidate"][];
            /** Decisions */
            decisions?: components["schemas"]["CollectionDecisionRecord"][];
            /** Events */
            events?: components["schemas"]["CollectionEvent"][];
            /** Current Candidate Id */
            current_candidate_id?: string | null;
        };
        /** CollectionAdvancedInput */
        CollectionAdvancedInput: {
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
             * @default 768
             */
            width: number;
            /**
             * Height
             * @default 1024
             */
            height: number;
            /**
             * Quantization
             * @default q8
             * @enum {string}
             */
            quantization: "q8" | "q4" | "bf16";
            shadow?: components["schemas"]["ShadowInput"];
            alpha_policy?: components["schemas"]["AlphaPolicyInput"];
        };
        /** CollectionBackgroundInfo */
        CollectionBackgroundInfo: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "upload" | "archive";
            /** Label */
            label: string;
            /** Width */
            width: number;
            /** Height */
            height: number;
            /** Sha256 */
            sha256: string;
            fit_preview?: components["schemas"]["BackgroundFitInfo"] | null;
        };
        /** CollectionCandidate */
        CollectionCandidate: {
            /** Id */
            id: string;
            /** Position */
            position: number;
            /** Label */
            label: string;
            /** Method Id */
            method_id: string;
            /** Method Label */
            method_label: string;
            /**
             * Mode
             * @enum {string}
             */
            mode: "fidelity" | "creative" | "hybrid";
            /** Backend */
            backend: string;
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
            /** Scene Id */
            scene_id: string;
            /** Scene Name */
            scene_name: string;
            /** Scene Version */
            scene_version: string;
            /**
             * Scene Mode
             * @enum {string}
             */
            scene_mode: "style_consistent" | "scene_guided" | "scene_locked";
            /**
             * Estimated Credits
             * @default 0
             */
            estimated_credits: number;
            /**
             * Estimated Usd
             * @default 0
             */
            estimated_usd: number;
            /**
             * Requires Reference Transfer
             * @default false
             */
            requires_reference_transfer: boolean;
            /**
             * Deterministic
             * @default false
             */
            deterministic: boolean;
            /**
             * Origin
             * @default planned
             * @enum {string}
             */
            origin: "planned" | "regenerated";
            /** Regenerated From */
            regenerated_from?: string | null;
            /**
             * Status
             * @default pending
             * @enum {string}
             */
            status: "pending" | "queued" | "running" | "succeeded" | "failed" | "cancelled";
            /** Job Id */
            job_id?: string | null;
            /** Run Id */
            run_id?: string | null;
            /** Output Sha256 */
            output_sha256?: string | null;
            /** Output Width */
            output_width?: number | null;
            /** Output Height */
            output_height?: number | null;
            error?: components["schemas"]["JobError"] | null;
            cost?: components["schemas"]["JobCost"] | null;
            /** Started At */
            started_at?: string | null;
            /** Finished At */
            finished_at?: string | null;
        };
        /** CollectionCandidatePlanItem */
        CollectionCandidatePlanItem: {
            /** Id */
            id: string;
            /** Position */
            position: number;
            /** Label */
            label: string;
            /** Method Id */
            method_id: string;
            /** Method Label */
            method_label: string;
            /**
             * Mode
             * @enum {string}
             */
            mode: "fidelity" | "creative" | "hybrid";
            /** Backend */
            backend: string;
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
            /** Scene Id */
            scene_id: string;
            /** Scene Name */
            scene_name: string;
            /** Scene Version */
            scene_version: string;
            /**
             * Scene Mode
             * @enum {string}
             */
            scene_mode: "style_consistent" | "scene_guided" | "scene_locked";
            /**
             * Estimated Credits
             * @default 0
             */
            estimated_credits: number;
            /**
             * Estimated Usd
             * @default 0
             */
            estimated_usd: number;
            /**
             * Requires Reference Transfer
             * @default false
             */
            requires_reference_transfer: boolean;
            /**
             * Deterministic
             * @default false
             */
            deterministic: boolean;
        };
        /** CollectionCloudAuthorization */
        CollectionCloudAuthorization: {
            /**
             * Provider
             * @constant
             */
            provider: "bfl";
            /**
             * Acknowledged
             * @default false
             */
            acknowledged: boolean;
            /** Max Authorized Usd */
            max_authorized_usd: number;
            /**
             * Reference Transfer Acknowledged
             * @default false
             */
            reference_transfer_acknowledged: boolean;
        };
        /** CollectionCreateRequest */
        CollectionCreateRequest: {
            /** Name */
            name?: string | null;
            /** Reference Upload Id */
            reference_upload_id: string;
            scene: components["schemas"]["CollectionSceneInput"];
            /** Methods */
            methods: components["schemas"]["CollectionMethodSelection"][];
            advanced?: components["schemas"]["CollectionAdvancedInput"];
            /** Background Upload Id */
            background_upload_id?: string | null;
            historical_background?: components["schemas"]["HistoricalBackgroundInput"] | null;
            cloud_cost_authorization?: components["schemas"]["CollectionCloudAuthorization"] | null;
            /** Expected Plan Hash */
            expected_plan_hash?: string | null;
        };
        /** CollectionDecisionRecord */
        CollectionDecisionRecord: {
            /** Id */
            id: string;
            /** Collection Id */
            collection_id: string;
            /** Candidate Id */
            candidate_id: string;
            /** Candidate Run Id */
            candidate_run_id: string;
            /** Candidate Sha256 */
            candidate_sha256: string;
            /**
             * Decision
             * @enum {string}
             */
            decision: "approved" | "rejected";
            /** Reviewer */
            reviewer: string;
            /**
             * Reason
             * @default
             */
            reason: string;
            review_checklist?: components["schemas"]["ReviewChecklist"];
            /** Created At */
            created_at: string;
            /**
             * Scope
             * @default collection_identity_review
             * @constant
             */
            scope: "collection_identity_review";
            /**
             * Commercial Publication Approval
             * @default false
             * @constant
             */
            commercial_publication_approval: false;
        };
        /** CollectionDecisionRequest */
        CollectionDecisionRequest: {
            /**
             * Decision
             * @enum {string}
             */
            decision: "approved" | "rejected";
            /** Reviewer */
            reviewer: string;
            /**
             * Reason
             * @default
             */
            reason: string;
            review_checklist?: components["schemas"]["ReviewChecklist"] | null;
        };
        /** CollectionEvent */
        CollectionEvent: {
            /** Seq */
            seq: number;
            /** At */
            at: string;
            /** Type */
            type: string;
            /** Candidate Id */
            candidate_id?: string | null;
            /**
             * Message
             * @default
             */
            message: string;
        };
        /** CollectionExportPlan */
        CollectionExportPlan: {
            /**
             * Schema Version
             * @default objectloom.export.plan.v1
             * @constant
             */
            schema_version: "objectloom.export.plan.v1";
            /** Collection Id */
            collection_id: string;
            /** Collection Name */
            collection_name: string;
            /** Snapshot Hash */
            snapshot_hash: string;
            /** Eligible Count */
            eligible_count: number;
            /** Excluded Count */
            excluded_count: number;
            /** Estimated Image Payload Bytes */
            estimated_image_payload_bytes: number;
            /** Max Image Payload Bytes */
            max_image_payload_bytes: number;
            /** Can Export */
            can_export: boolean;
            /** Eligible */
            eligible?: components["schemas"]["ExportCandidateSummary"][];
            /** Exclusions */
            exclusions?: components["schemas"]["ExportExclusion"][];
            /** State */
            state: string;
            /** Disclaimer */
            disclaimer: string;
            /** Generated At */
            generated_at: string;
        };
        /** CollectionExportRequest */
        CollectionExportRequest: {
            /** Expected Snapshot Hash */
            expected_snapshot_hash?: string | null;
        };
        /** CollectionMethodSelection */
        CollectionMethodSelection: {
            /** Method Id */
            method_id: string;
            /** Candidate Count */
            candidate_count: number;
        };
        /** CollectionPlan */
        CollectionPlan: {
            /** Plan Hash */
            plan_hash: string;
            /**
             * Name
             * @default Untitled collection
             */
            name: string;
            reference: components["schemas"]["CollectionReferenceInfo"];
            scene: components["schemas"]["CollectionSceneSnapshot"];
            background?: components["schemas"]["CollectionBackgroundInfo"] | null;
            /** Methods */
            methods: components["schemas"]["CollectionMethodSelection"][];
            /** Candidates */
            candidates: components["schemas"]["CollectionCandidatePlanItem"][];
            /** Candidate Count */
            candidate_count: number;
            /**
             * Estimated Credits
             * @default 0
             */
            estimated_credits: number;
            /**
             * Estimated Usd
             * @default 0
             */
            estimated_usd: number;
            /**
             * Cloud Authorization Required
             * @default false
             */
            cloud_authorization_required: boolean;
            /**
             * Reference Transfer Required
             * @default false
             */
            reference_transfer_required: boolean;
            /** Warnings */
            warnings?: string[];
        };
        /** CollectionReferenceInfo */
        CollectionReferenceInfo: {
            /** Upload Id */
            upload_id: string;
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
            /**
             * Original Width
             * @default 0
             */
            original_width: number;
            /**
             * Original Height
             * @default 0
             */
            original_height: number;
            /**
             * Normalized Width
             * @default 0
             */
            normalized_width: number;
            /**
             * Normalized Height
             * @default 0
             */
            normalized_height: number;
            /**
             * Original Sha256
             * @default
             */
            original_sha256: string;
            /**
             * Normalized Sha256
             * @default
             */
            normalized_sha256: string;
            /**
             * Original Size Bytes
             * @default 0
             */
            original_size_bytes: number;
            /**
             * Normalized Size Bytes
             * @default 0
             */
            normalized_size_bytes: number;
            normalization?: components["schemas"]["UploadNormalizationInfo"] | null;
        };
        /** CollectionRegenerateRequest */
        CollectionRegenerateRequest: {
            /** Expected Candidate Sha256 */
            expected_candidate_sha256?: string | null;
            cloud_cost_authorization?: components["schemas"]["CollectionCloudAuthorization"] | null;
        };
        /** CollectionSceneInput */
        CollectionSceneInput: {
            /** Scene Id */
            scene_id: string;
            /**
             * Mode
             * @default style_consistent
             * @enum {string}
             */
            mode: "style_consistent" | "scene_guided" | "scene_locked";
            custom_prompt?: components["schemas"]["BriefInput"] | null;
            scene_only_prompt?: components["schemas"]["SceneOnlyPromptInput"] | null;
        };
        /** CollectionSceneSnapshot */
        CollectionSceneSnapshot: {
            /** Id */
            id: string;
            /** Version */
            version: string;
            /** Name */
            name: string;
            /** Tagline */
            tagline: string;
            /**
             * Mode
             * @enum {string}
             */
            mode: "style_consistent" | "scene_guided" | "scene_locked";
            /** Custom */
            custom: boolean;
            prompt: components["schemas"]["BriefInput"];
            /** Compiled Prompt */
            compiled_prompt: string;
            /**
             * Original Compiled Prompt
             * @default
             */
            original_compiled_prompt: string;
            /**
             * Creative Prompt Modified
             * @default false
             */
            creative_prompt_modified: boolean;
            scene_only_prompt?: components["schemas"]["SceneOnlyPromptInput"];
            /**
             * Scene Only Compiled Prompt
             * @default
             */
            scene_only_compiled_prompt: string;
            /**
             * Original Scene Only Compiled Prompt
             * @default
             */
            original_scene_only_compiled_prompt: string;
            /**
             * Scene Only Prompt Modified
             * @default false
             */
            scene_only_prompt_modified: boolean;
            /**
             * Prompt Source
             * @default preset_default
             * @enum {string}
             */
            prompt_source: "preset_default" | "preset_edited" | "custom";
        };
        /** EvaluationAnnotationSnapshot */
        EvaluationAnnotationSnapshot: {
            /** Annotation Id */
            annotation_id?: string | null;
            /** Mask Status */
            mask_status?: string | null;
            /** Patches Status */
            patches_status?: string | null;
            /** Same Viewpoint */
            same_viewpoint?: boolean | null;
            /** Reference Sha256 */
            reference_sha256?: string | null;
            /** Reference Size */
            reference_size?: number[] | null;
            /** Candidate Sha256 */
            candidate_sha256?: string | null;
            /** Candidate Size */
            candidate_size?: number[] | null;
            /** Candidate Run Id */
            candidate_run_id?: string | null;
            /** Reference Polygon */
            reference_polygon?: {
                [key: string]: unknown;
            } | null;
            /** Candidate Polygon */
            candidate_polygon?: {
                [key: string]: unknown;
            } | null;
            /** Patches */
            patches?: {
                [key: string]: unknown;
            };
            /** Feature Checklist */
            feature_checklist?: string[];
        };
        /** EvaluationContext */
        EvaluationContext: {
            /** Run Id */
            run_id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "creative" | "hybrid" | "fidelity" | "evaluation" | "legacy" | "unknown";
            /** Title */
            title: string;
            /** Status */
            status: string;
            output: components["schemas"]["CandidateOutput"];
            /** References */
            references?: components["schemas"]["ReferenceOption"][];
            /** Evaluations */
            evaluations?: components["schemas"]["Evidence"][];
            /** Annotations */
            annotations?: components["schemas"]["AnnotationRecord"][];
            /** Feature Checklist */
            feature_checklist?: string[];
            /**
             * Effective Mask Available
             * @default false
             */
            effective_mask_available: boolean;
            /** Mask Control Note */
            mask_control_note?: string | null;
            /**
             * Has Reference
             * @default true
             */
            has_reference: boolean;
            /** Reference Note */
            reference_note?: string | null;
        };
        /** EvaluationDetail */
        EvaluationDetail: {
            /** Id */
            id: string;
            /** Status */
            status: string;
            /** Started At */
            started_at?: string | null;
            /** Finished At */
            finished_at?: string | null;
            candidate: components["schemas"]["EvaluationImageInfo"];
            reference: components["schemas"]["EvaluationImageInfo"];
            annotations?: components["schemas"]["EvaluationAnnotationSnapshot"] | null;
            /** Metrics */
            metrics?: components["schemas"]["Metric"][];
            human_review?: components["schemas"]["HumanReviewRecord"] | null;
            /**
             * Human Review Valid
             * @default false
             */
            human_review_valid: boolean;
            /** Verified Preservation */
            verified_preservation?: {
                [key: string]: unknown;
            } | null;
            /**
             * Binding
             * @default unavailable
             * @enum {string}
             */
            binding: "matched" | "unavailable" | "mismatch";
            /**
             * Annotations Binding
             * @default missing
             * @enum {string}
             */
            annotations_binding: "bound" | "partial" | "mismatch" | "missing";
            /** Overlays */
            overlays?: string[];
        };
        /** EvaluationImageInfo */
        EvaluationImageInfo: {
            /** Run Id */
            run_id?: string | null;
            /** Kind */
            kind?: string | null;
            /** File Name */
            file_name?: string | null;
            /** Sha256 */
            sha256?: string | null;
            /** Size */
            size?: number[] | null;
            /** Original Mode */
            original_mode?: string | null;
            /** Color Policy */
            color_policy?: string | null;
        };
        /** EvaluationJobRequest */
        EvaluationJobRequest: {
            /** Candidate Run Id */
            candidate_run_id: string;
            /** Reference Artifact Key */
            reference_artifact_key: string;
            /** Reference Sha256 */
            reference_sha256: string;
            /** Candidate Sha256 */
            candidate_sha256: string;
            /** Annotation Id */
            annotation_id?: string | null;
            human_review?: components["schemas"]["HumanReviewInput"] | null;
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
        /** ExportCandidateSummary */
        ExportCandidateSummary: {
            /** Candidate Id */
            candidate_id: string;
            /** Label */
            label: string;
            /** Export File */
            export_file: string;
            /** Method Id */
            method_id: string;
            /** Method Label */
            method_label: string;
            /**
             * Mode
             * @enum {string}
             */
            mode: "fidelity" | "creative" | "hybrid";
            /** Backend */
            backend: string;
            /** Model */
            model?: string | null;
            /** Output Width */
            output_width: number;
            /** Output Height */
            output_height: number;
            /** Output Bytes */
            output_bytes: number;
            /** Output Sha256 */
            output_sha256: string;
            /** Decision Id */
            decision_id: string;
            /** Reviewer */
            reviewer: string;
            /** Approved At */
            approved_at: string;
        };
        /** ExportExclusion */
        ExportExclusion: {
            /** Candidate Id */
            candidate_id: string;
            /** Label */
            label: string;
            /** Status */
            status: string;
            /** Reason Code */
            reason_code: string;
            /** Reason */
            reason: string;
        };
        /** FeatureRatingInput */
        FeatureRatingInput: {
            /**
             * Status
             * @default unreviewed
             * @enum {string}
             */
            status: "unreviewed" | "observed" | "missing" | "changed" | "uncertain";
            /**
             * Evidence
             * @default
             */
            evidence: string;
        };
        /**
         * GeneratedSceneProvenance
         * @description Provenance for a privately generated scene-library photograph.
         */
        GeneratedSceneProvenance: {
            /** Generation Id */
            generation_id?: string | null;
            /** Run Id */
            run_id: string;
            /**
             * Artifact Key
             * @default output
             */
            artifact_key: string;
            /** Seed */
            seed?: number | null;
            /** Steps */
            steps?: number | null;
            /** Width */
            width?: number | null;
            /** Height */
            height?: number | null;
            /** Model */
            model?: string | null;
            /** Quantization */
            quantization?: string | null;
            /** Prompt Sha256 */
            prompt_sha256?: string | null;
            /** Generated At */
            generated_at?: string | null;
            /**
             * Visibility
             * @default private_review_pending_publication_rights_review
             */
            visibility: string;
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
            mode: "fidelity" | "creative" | "hybrid" | "evaluation";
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
            /** Evaluation Id */
            evaluation_id?: string | null;
            error?: components["schemas"]["JobError"] | null;
            cost?: components["schemas"]["JobCost"] | null;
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
            scene_only_brief?: components["schemas"]["SceneOnlyPromptInput"] | null;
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
            cloud_cost_authorization?: components["schemas"]["CloudCostAuthorization"] | null;
            prompt_lineage?: components["schemas"]["PromptLineage"] | null;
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
        /** HumanReviewInput */
        HumanReviewInput: {
            /** Rater Id */
            rater_id: string;
            /** Geometry */
            geometry?: number | null;
            /** Color */
            color?: number | null;
            /** Texture */
            texture?: number | null;
            /** Distinctive Details */
            distinctive_details?: number | null;
            /** Creative Adherence */
            creative_adherence?: number | null;
            /** Photorealism */
            photorealism?: number | null;
            /** Unacceptable Identity Change */
            unacceptable_identity_change?: boolean | null;
            /**
             * Identity Failure Reason
             * @default
             */
            identity_failure_reason: string;
            /** Feature Ratings */
            feature_ratings?: {
                [key: string]: components["schemas"]["FeatureRatingInput"];
            };
            /**
             * Notes
             * @default
             */
            notes: string;
        };
        /** HumanReviewRecord */
        HumanReviewRecord: {
            /** Rater Id */
            rater_id?: string | null;
            /** Timestamp Utc */
            timestamp_utc?: string | null;
            /** Review Type */
            review_type?: string | null;
            /** Candidate Sha256 */
            candidate_sha256?: string | null;
            /** Candidate Run Id */
            candidate_run_id?: string | null;
            /** Geometry */
            geometry?: number | null;
            /** Color */
            color?: number | null;
            /** Texture */
            texture?: number | null;
            /** Distinctive Details */
            distinctive_details?: number | null;
            /** Creative Adherence */
            creative_adherence?: number | null;
            /** Photorealism */
            photorealism?: number | null;
            /** Unacceptable Identity Change */
            unacceptable_identity_change?: boolean | null;
            /** Identity Failure Reason */
            identity_failure_reason?: string | null;
            /** Feature Ratings */
            feature_ratings?: {
                [key: string]: {
                    [key: string]: string;
                };
            };
            /** Notes */
            notes?: string | null;
        };
        /** JobCost */
        JobCost: {
            /** Provider */
            provider?: string | null;
            /** Status */
            status?: string | null;
            /** Estimated Credits */
            estimated_credits?: number | null;
            /** Estimated Usd */
            estimated_usd?: number | null;
            /** Max Authorized Usd */
            max_authorized_usd?: number | null;
            /** Reference Transfer Acknowledged */
            reference_transfer_acknowledged?: boolean | null;
            /** Actual Provider Credits */
            actual_provider_credits?: number | null;
            /** Actual Cost Usd */
            actual_cost_usd?: number | null;
            /** Reconciled Usd */
            reconciled_usd?: number | null;
            /** Currency */
            currency?: string | null;
            /** Provider Request Id */
            provider_request_id?: string | null;
            /** Provider Backend */
            provider_backend?: string | null;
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
            mode: "fidelity" | "creative" | "hybrid" | "evaluation";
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
            /** Candidate Run Id */
            candidate_run_id?: string | null;
        };
        /** MethodOption */
        MethodOption: {
            /** Id */
            id: string;
            /** Label */
            label: string;
            /** Description */
            description: string;
            /**
             * Mode
             * @enum {string}
             */
            mode: "fidelity" | "creative" | "hybrid";
            /** Backend */
            backend: string;
            /** Model */
            model?: string | null;
            /** Quantization */
            quantization?: string | null;
            /** Enabled */
            enabled: boolean;
            /** Reason */
            reason?: string | null;
            /**
             * Max Candidates
             * @default 4
             */
            max_candidates: number;
            /** Scene Modes */
            scene_modes: ("style_consistent" | "scene_guided" | "scene_locked")[];
            /**
             * Requires Background
             * @default false
             */
            requires_background: boolean;
            /**
             * Requires Reference Transfer Authorization
             * @default false
             */
            requires_reference_transfer_authorization: boolean;
            /**
             * Requires Cost Authorization
             * @default false
             */
            requires_cost_authorization: boolean;
            pricing?: components["schemas"]["CloudPricing"] | null;
            /**
             * Deterministic
             * @default false
             */
            deterministic: boolean;
            /**
             * Supports Seed
             * @default true
             */
            supports_seed: boolean;
            /**
             * Supports Steps
             * @default true
             */
            supports_steps: boolean;
            /**
             * Supports Guidance
             * @default false
             */
            supports_guidance: boolean;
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
            /** Definition */
            definition?: string | null;
            /** Applicability */
            applicability?: string | null;
            /** Details */
            details?: {
                [key: string]: unknown;
            } | null;
        };
        /** PatchPair */
        PatchPair: {
            /** Reference */
            reference: number[];
            /** Candidate */
            candidate: number[];
        };
        /** PolygonGeometry */
        PolygonGeometry: {
            /** Outer */
            outer: number[][];
            /** Holes */
            holes?: number[][][];
        };
        /** PricingTier */
        PricingTier: {
            /** Tier */
            tier: string;
            /** Max Output Pixels */
            max_output_pixels: number;
            /** Credits */
            credits: number;
            /** Usd */
            usd: number;
            /**
             * Currency
             * @default USD
             */
            currency: string;
        };
        /** PromptLineage */
        PromptLineage: {
            /**
             * Contract
             * @default objectloom.prompt_lineage.v1
             * @constant
             */
            contract: "objectloom.prompt_lineage.v1";
            /** Original Preset Id */
            original_preset_id: string;
            /** Original Preset Version */
            original_preset_version: string;
            /**
             * Prompt Source
             * @enum {string}
             */
            prompt_source: "preset_default" | "preset_edited" | "custom";
            creative_prompt: components["schemas"]["PromptLineageEntry"];
            scene_only_prompt: components["schemas"]["PromptLineageEntry"];
        };
        /** PromptLineageEntry */
        PromptLineageEntry: {
            /** Effective Prompt */
            effective_prompt: string;
            /**
             * Original Prompt
             * @default
             */
            original_prompt: string;
            /**
             * Modified
             * @default false
             */
            modified: boolean;
            /**
             * Sha256
             * @default
             */
            sha256: string;
        };
        /** ReferenceOption */
        ReferenceOption: {
            /** Artifact Key */
            artifact_key: string;
            /** Artifact File Name */
            artifact_file_name: string;
            /** Artifact Sha256 */
            artifact_sha256: string;
            /** Width */
            width: number;
            /** Height */
            height: number;
            /**
             * Source
             * @default normalized_artifact
             * @constant
             */
            source: "normalized_artifact";
            /** Original Input File Name */
            original_input_file_name?: string | null;
            /** Original Input Sha256 */
            original_input_sha256?: string | null;
            /** Original Size */
            original_size?: number[] | null;
            /** Original Mode */
            original_mode?: string | null;
            /**
             * Supported
             * @default true
             */
            supported: boolean;
            /** Unsupported Reason */
            unsupported_reason?: string | null;
        };
        /**
         * ReviewChecklist
         * @description Optional qualitative human observations (never scientific scores).
         */
        ReviewChecklist: {
            /** Shape And Proportions */
            shape_and_proportions?: ("consistent" | "concern") | null;
            /** Color And Material Appearance */
            color_and_material_appearance?: ("consistent" | "concern") | null;
            /** Distinctive Surface Details */
            distinctive_surface_details?: ("consistent" | "concern") | null;
            /** Missing Or Additional Components */
            missing_or_additional_components?: ("consistent" | "concern") | null;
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
            /** Provider Request Id */
            provider_request_id?: string | null;
            /** Cost Status */
            cost_status?: string | null;
            /** Provider Credits */
            provider_credits?: number | null;
            /** Cost Usd */
            cost_usd?: number | null;
            /** Opaque Coverage Of Image */
            opaque_coverage_of_image?: number | null;
            /** Opaque Coverage Of Nontransparent Mask */
            opaque_coverage_of_nontransparent_mask?: number | null;
            /** Artifacts */
            artifacts?: components["schemas"]["Artifact"][];
        };
        /**
         * RuntimeStatus
         * @description Authoritative runtime readiness for honest Studio indicators/preflight.
         */
        RuntimeStatus: {
            /**
             * Fixture Mode
             * @default false
             */
            fixture_mode: boolean;
            /**
             * Environment
             * @default system
             * @enum {string}
             */
            environment: "fixture" | "virtualenv" | "system";
            /**
             * Python Version
             * @default
             */
            python_version: string;
            /**
             * Local Available
             * @default false
             */
            local_available: boolean;
            /** Local Reason */
            local_reason?: string | null;
            /** Local Components */
            local_components?: {
                [key: string]: boolean;
            };
            /**
             * Cloud Opt In
             * @default false
             */
            cloud_opt_in: boolean;
            /**
             * Cloud Credentials Available
             * @default false
             */
            cloud_credentials_available: boolean;
            /**
             * Cloud Enabled
             * @default false
             */
            cloud_enabled: boolean;
            /**
             * Cloud Status
             * @default disabled_by_default
             * @enum {string}
             */
            cloud_status: "disabled_by_default" | "missing_credentials" | "enabled" | "no_models";
            /** Cloud Reason */
            cloud_reason?: string | null;
            /**
             * Cloud Models Available
             * @default false
             */
            cloud_models_available: boolean;
        };
        /** SceneModeSupport */
        SceneModeSupport: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "style_consistent" | "scene_guided" | "scene_locked";
            /** Label */
            label: string;
            /** Supported */
            supported: boolean;
            /** Reason */
            reason?: string | null;
        };
        /**
         * SceneOnlyPromptInput
         * @description Explicit product-free empty-scene description (M6.2 contract).
         */
        SceneOnlyPromptInput: {
            /**
             * Contract
             * @default objectloom.scene_only_brief.v1
             * @constant
             */
            contract: "objectloom.scene_only_brief.v1";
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
        /** ScenePreset */
        ScenePreset: {
            /** Id */
            id: string;
            /** Version */
            version: string;
            /** Name */
            name: string;
            /** Tagline */
            tagline: string;
            /** Description */
            description: string;
            /**
             * Material
             * @default
             */
            material: string;
            /**
             * Atmosphere
             * @default
             */
            atmosphere: string;
            /**
             * Lighting
             * @default
             */
            lighting: string;
            /**
             * Shadow Direction
             * @default
             */
            shadow_direction: string;
            /**
             * Preview Image
             * @default
             */
            preview_image: string;
            /**
             * Preview Kind
             * @default procedural_illustration
             * @enum {string}
             */
            preview_kind: "procedural_illustration" | "generated_photograph";
            /**
             * Preview Note
             * @default Original procedural illustration of scene direction; not a fixed background.
             */
            preview_note: string;
            generated_scene?: components["schemas"]["GeneratedSceneProvenance"] | null;
            /**
             * Custom
             * @default false
             */
            custom: boolean;
            /**
             * Default Mode
             * @default style_consistent
             * @enum {string}
             */
            default_mode: "style_consistent" | "scene_guided" | "scene_locked";
            prompt: components["schemas"]["BriefInput"];
            /**
             * Compiled Prompt
             * @default
             */
            compiled_prompt: string;
            scene_only_prompt?: components["schemas"]["SceneOnlyPromptInput"];
            /**
             * Scene Only Compiled Prompt
             * @default
             */
            scene_only_compiled_prompt: string;
            /** Modes */
            modes: components["schemas"]["SceneModeSupport"][];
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
            /**
             * Original Width
             * @default 0
             */
            original_width: number;
            /**
             * Original Height
             * @default 0
             */
            original_height: number;
            /**
             * Normalized Width
             * @default 0
             */
            normalized_width: number;
            /**
             * Normalized Height
             * @default 0
             */
            normalized_height: number;
            /**
             * Original Sha256
             * @default
             */
            original_sha256: string;
            /**
             * Normalized Sha256
             * @default
             */
            normalized_sha256: string;
            /**
             * Original Size Bytes
             * @default 0
             */
            original_size_bytes: number;
            /**
             * Normalized Size Bytes
             * @default 0
             */
            normalized_size_bytes: number;
            /**
             * Normalized Media Type
             * @default
             */
            normalized_media_type: string;
            /**
             * Normalized Display Name
             * @default
             */
            normalized_display_name: string;
            normalization?: components["schemas"]["UploadNormalizationInfo"] | null;
        };
        /** UploadNormalizationInfo */
        UploadNormalizationInfo: {
            /** Applied */
            applied: boolean;
            /** Resized */
            resized: boolean;
            /** Exif Transposed */
            exif_transposed: boolean;
            /** Original Width */
            original_width: number;
            /** Original Height */
            original_height: number;
            /** Oriented Width */
            oriented_width: number;
            /** Oriented Height */
            oriented_height: number;
            /** Normalized Width */
            normalized_width: number;
            /** Normalized Height */
            normalized_height: number;
            /** Scale */
            scale: number;
            /** Resampling */
            resampling?: string | null;
            /** Exif Orientation */
            exif_orientation?: number | null;
            /** Source Mode */
            source_mode: string;
            /** Color Policy */
            color_policy: string;
            /** Output Media Type */
            output_media_type: string;
            /** Max Source Pixels */
            max_source_pixels: number;
            /** Max Working Pixels */
            max_working_pixels: number;
            /** Max Dimension */
            max_dimension: number;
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
    scenes_api_v1_scenes_get: {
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
                    "application/json": components["schemas"]["ScenePreset"][];
                };
            };
        };
    };
    methods_api_v1_methods_get: {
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
                    "application/json": components["schemas"]["MethodOption"][];
                };
            };
        };
    };
    collection_plan_api_v1_collections_plan_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CollectionCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionPlan"];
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
    list_collections_api_v1_collections_get: {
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
                    "application/json": components["schemas"]["Collection"][];
                };
            };
        };
    };
    create_collection_api_v1_collections_post: {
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
                "application/json": components["schemas"]["CollectionCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Collection"];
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
    get_collection_api_v1_collections__collection_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                collection_id: string;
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
                    "application/json": components["schemas"]["Collection"];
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
    cancel_collection_api_v1_collections__collection_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                collection_id: string;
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
                    "application/json": components["schemas"]["Collection"];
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
    collection_decision_api_v1_collections__collection_id__candidates__candidate_id__decision_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                collection_id: string;
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CollectionDecisionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Collection"];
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
    collection_regenerate_api_v1_collections__collection_id__candidates__candidate_id__regenerate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                collection_id: string;
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["CollectionRegenerateRequest"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Collection"];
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
    collection_export_plan_api_v1_collections__collection_id__export_plan_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                collection_id: string;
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
                    "application/json": components["schemas"]["CollectionExportPlan"];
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
    collection_export_api_v1_collections__collection_id__export_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                collection_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["CollectionExportRequest"] | null;
            };
        };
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
    evaluation_context_api_v1_runs__run_id__evaluation_context_get: {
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
                    "application/json": components["schemas"]["EvaluationContext"];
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
    get_evaluation_api_v1_evaluations__evaluation_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                evaluation_id: string;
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
                    "application/json": components["schemas"]["EvaluationDetail"];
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
    list_annotations_api_v1_runs__run_id__annotations_get: {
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
                    "application/json": components["schemas"]["AnnotationRecord"][];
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
    create_annotation_api_v1_annotations_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnnotationDraftRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnnotationRecord"];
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
    update_annotation_api_v1_annotations__annotation_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                annotation_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnnotationDraftRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnnotationRecord"];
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
    delete_annotation_api_v1_annotations__annotation_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                annotation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
    evaluate_api_v1_evaluations_post: {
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
                "application/json": components["schemas"]["EvaluationJobRequest"];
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
