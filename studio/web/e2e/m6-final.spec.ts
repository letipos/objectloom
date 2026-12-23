import { test, expect, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { deflateSync } from "node:zlib";

function crc32(data: Buffer): number {
  let crc = 0xffffffff;
  for (const byte of data) {
    crc ^= byte;
    for (let i = 0; i < 8; i += 1) {
      crc = crc & 1 ? 0xedb88320 ^ (crc >>> 1) : crc >>> 1;
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function chunk(type: string, data: Buffer): Buffer {
  const length = Buffer.alloc(4);
  length.writeUInt32BE(data.length, 0);
  const name = Buffer.from(type, "ascii");
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([name, data])), 0);
  return Buffer.concat([length, name, data, crc]);
}

function makePng(width = 96, height = 128): Buffer {
  const signature = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8;
  ihdr[9] = 2;
  const rows: Buffer[] = [];
  for (let y = 0; y < height; y += 1) {
    const row = Buffer.alloc(1 + width * 3);
    for (let x = 0; x < width; x += 1) {
      row[1 + x * 3] = 80 + Math.floor((120 * x) / width);
      row[2 + x * 3] = 100 + Math.floor((100 * y) / height);
      row[3 + x * 3] = 150;
    }
    rows.push(row);
  }
  return Buffer.concat([
    signature,
    chunk("IHDR", ihdr),
    chunk("IDAT", deflateSync(Buffer.concat(rows))),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

const REFERENCE_PNG = makePng();
const CLOUD = "http://127.0.0.1:8792";

test.beforeEach(async ({ page }) => {
  await expect
    .poll(
      async () => {
        const response = await page.request.get(`${CLOUD}/api/v1/capabilities`);
        return response.ok();
      },
      { timeout: 20000 },
    )
    .toBe(true);
});

async function waitForDecodedImages(page: Page) {
  await page.waitForFunction(
    () => document.querySelectorAll(".photo-loading").length === 0,
  );
  await page.evaluate(async () => {
    const imgs = Array.from(document.images).filter((img) => {
      const rect = img.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0;
    });
    await Promise.all(
      imgs.map(async (img) => {
        if (!img.complete) {
          await new Promise<void>((resolve) => {
            img.addEventListener("load", () => resolve(), { once: true });
            img.addEventListener("error", () => resolve(), { once: true });
          });
        }
        if (typeof img.decode === "function") {
          await img.decode().catch(() => undefined);
        }
      }),
    );
  });
}

async function openCreate(page: Page) {
  await page.goto(`${CLOUD}/`);
  await page
    .locator(".appbar nav")
    .getByRole("button", { name: "Create", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Photography collection" }),
  ).toBeVisible();
}

async function unzipList(path: string): Promise<string[]> {
  return execFileSync("unzip", ["-Z1", path], { encoding: "utf8" })
    .trim()
    .split("\n")
    .filter(Boolean);
}

function unzipEntry(path: string, name: string): Buffer {
  return execFileSync("unzip", ["-p", path, name]);
}

test("Create → Collection → Review approves/rejects, exports approved-only ZIP and persists", async ({
  page,
}, testInfo) => {
  await openCreate(page);
  await expect(page.getByTestId("runtime-status")).toContainText(
    "Fixture mode · synthetic preview",
  );
  await page.getByLabel("Collection name").fill("Fixture final export");
  await page.getByLabel("Upload product reference").setInputFiles({
    name: "fixture-final-reference.png",
    mimeType: "image/png",
    buffer: REFERENCE_PNG,
  });
  await expect(page.locator(".reference-card")).toContainText(
    "fixture-final-reference.png",
  );
  await page.getByRole("button", { name: /Continue to scene/ }).click();
  await page.getByRole("button", { name: /Continue to methods/ }).click();
  await page.getByRole("checkbox", { name: "Creative · MFLUX Local" }).check();
  await page
    .getByRole("button", { name: "Increase candidates for Creative · MFLUX Local" })
    .click();
  await page
    .getByRole("button", { name: "Increase candidates for Creative · MFLUX Local" })
    .click();
  const advanced = page.locator(".collection-advanced");
  await advanced.locator("summary").click();
  await page.getByLabel("Advanced steps").fill("2");
  await page.getByLabel("Advanced width").fill("128");
  await page.getByLabel("Advanced height").fill("160");
  await advanced.locator("summary").click();
  await page.getByRole("button", { name: /Continue to plan/ }).click();
  await page.getByRole("heading", { name: "Plan", exact: true }).waitFor();
  await page.getByRole("button", { name: "Generate collection" }).click();
  await expect(page).toHaveURL(/view=Collections&collection=/);
  const collectionId = new URL(page.url()).hash
    .slice(1)
    .split("&")
    .find((part) => part.startsWith("collection="))!
    .slice("collection=".length);
  await expect
    .poll(
      async () => page.locator(".collection-candidate-image .photo-img").count(),
      { timeout: 25000 },
    )
    .toBe(3);
  await expect(page.locator(".collection-overview-strip")).toContainText(
    "3 / 3 ready",
  );
  await expect(page.locator(".export-panel")).toContainText(
    "No approved candidates",
  );
  await expect(
    page.getByRole("button", { name: "Export approved images" }),
  ).toBeDisabled();

  await page
    .locator(".appbar nav")
    .getByRole("button", { name: "Review", exact: true })
    .click();
  await expect(page.locator(".review-page")).toBeVisible();
  await expect(page.locator(".review-film-item")).toHaveCount(3, {
    timeout: 15000,
  });
  await waitForDecodedImages(page);

  // Approve c01 with optional qualitative checklist (not preselected).
  const checklistSummary = page.getByText(
    "Optional observation checklist (qualitative)",
  );
  await checklistSummary.click();
  const shapeSelect = page.getByLabel("Shape and proportions observation");
  await expect(shapeSelect).toHaveValue("");
  await expect(
    page.getByLabel("Color and material appearance observation"),
  ).toHaveValue("");
  await shapeSelect.selectOption("consistent");
  await page
    .getByLabel("Color and material appearance observation")
    .selectOption("concern");
  await page.getByLabel("Collection reviewer identity").fill("fixture-curator");
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.locator(".review-decision-state")).toHaveText("Approved");
  await expect(page.locator(".review-latest-decision")).toContainText(
    "fixture-curator",
  );
  await expect(page.locator(".decision-checklist-summary")).toContainText(
    "Color and material appearance",
  );
  await expect(page.locator(".decision-checklist-summary")).toContainText(
    "Concern noted",
  );

  // Reject c02 with required meaningful reason.
  await page.keyboard.press("ArrowRight");
  await expect(page.locator(".review-compare-toolbar .context")).toContainText(
    "2 / 3",
  );
  await page.getByRole("button", { name: "Reject", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Describe the rejection reason",
  );
  await page
    .getByLabel("Collection review reason")
    .fill("Fixture rejection: surface details changed.");
  await page.getByRole("button", { name: "Reject", exact: true }).click();
  await expect(page.locator(".review-decision-state")).toHaveText("Rejected");

  // c03 remains unreviewed.
  await page.keyboard.press("ArrowRight");
  await expect(page.locator(".review-compare-toolbar .context")).toContainText(
    "3 / 3",
  );
  await expect(page.locator(".review-decision-state")).toHaveText("Unreviewed");
  await expect(page.locator(".review-header-meta")).toContainText("1 approved");
  await expect(page.locator(".review-header-meta")).toContainText("1 unreviewed");
  await expect(page.locator(".review-header-meta")).toContainText("1 rejected");

  // Eligible export count updates from persisted decisions.
  const exportPanel = page.locator(".review-side-scroll .export-panel");
  await expect(exportPanel).toContainText("1 eligible approved candidate", {
    timeout: 15000,
  });
  await expect(exportPanel).toContainText("Estimated image payload");
  await expect(exportPanel).toContainText("Does not authorize commercial publication");
  await exportPanel.locator(".export-exclusions summary").click();
  await expect(exportPanel.locator(".export-exclusions")).toContainText("c02");
  await expect(exportPanel.locator(".export-exclusions")).toContainText("rejected");
  await expect(exportPanel.locator(".export-exclusions")).toContainText("c03");
  await expect(exportPanel.locator(".export-exclusions")).toContainText(
    "unreviewed",
  );

  const collection = await (
    await page.request.get(`${CLOUD}/api/v1/collections/${collectionId}`)
  ).json();
  const c01 = collection.candidates[0];
  expect(c01.id).toBe("c01");
  const c01Decision = collection.decisions.find(
    (item: { candidate_id: string }) => item.candidate_id === "c01",
  );
  expect(c01Decision.review_checklist.shape_and_proportions).toBe("consistent");
  expect(c01Decision.review_checklist.color_and_material_appearance).toBe(
    "concern",
  );
  expect(c01Decision.review_checklist.distinctive_surface_details).toBeNull();
  expect(c01Decision.commercial_publication_approval).toBe(false);

  // Download actual approved-only ZIP and verify contents/checksums.
  const downloadPromise = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Export approved images" })
    .click();
  const download = await downloadPromise;
  const zipPath = testInfo.outputPath("fixture-approved-export.zip");
  await download.saveAs(zipPath);
  const entries = await unzipList(zipPath);
  expect(entries).toContain("objectloom-export/images/candidate-001.png");
  expect(entries).toContain("objectloom-export/evidence/candidate-001.json");
  expect(entries).toContain("objectloom-export/export-manifest.json");
  expect(entries).toContain("objectloom-export/review-decisions.json");
  expect(entries).toContain("objectloom-export/SHA256SUMS");
  expect(entries).toContain("objectloom-export/README.txt");
  expect(entries.filter((name) => name.endsWith(".png"))).toEqual([
    "objectloom-export/images/candidate-001.png",
  ]);
  expect(entries.some((name) => name.includes("candidate-002"))).toBe(false);
  expect(entries.some((name) => name.includes("candidate-003"))).toBe(false);
  const manifest = JSON.parse(
    unzipEntry(zipPath, "objectloom-export/export-manifest.json").toString(
      "utf8",
    ),
  );
  expect(manifest.collection.id).toBe(collectionId);
  expect(manifest.candidates).toHaveLength(1);
  expect(manifest.candidates[0].candidate_id).toBe("c01");
  expect(manifest.selection.approved_eligible_count).toBe(1);
  expect(manifest.selection.excluded_count).toBe(2);
  expect(manifest.candidates[0].output.sha256).toBe(c01.output_sha256);
  const decisionsDoc = JSON.parse(
    unzipEntry(zipPath, "objectloom-export/review-decisions.json").toString(
      "utf8",
    ),
  );
  expect(decisionsDoc.candidates).toHaveLength(1);
  expect(decisionsDoc.candidates[0].candidate_id).toBe("c01");
  const exportedImage = unzipEntry(
    zipPath,
    "objectloom-export/images/candidate-001.png",
  );
  const exportedSha = createHash("sha256").update(exportedImage).digest("hex");
  expect(exportedSha).toBe(c01.output_sha256);
  const runtimeImage = await page.request.get(
    `${CLOUD}/api/v1/runs/${c01.run_id}/artifacts/output`,
  );
  expect(exportedImage.equals(await runtimeImage.body())).toBe(true);
  const checksumLines = unzipEntry(
    zipPath,
    "objectloom-export/SHA256SUMS",
  )
    .toString("utf8")
    .trim()
    .split("\n");
  expect(checksumLines.length).toBe(entries.length - 1);
  for (const line of checksumLines) {
    const [digest, relative] = line.split("  ");
    const data = unzipEntry(zipPath, `objectloom-export/${relative}`);
    expect(createHash("sha256").update(data).digest("hex")).toBe(digest);
  }
  const textFiles = entries
    .filter((name) => !name.endsWith(".png"))
    .map((name) => unzipEntry(zipPath, name).toString("utf8"))
    .join("\n");
  expect(textFiles).not.toContain("reference.png");
  expect(textFiles).not.toContain("https://");
  expect(textFiles).not.toContain("/Users/");

  // Reload/reopen collection and verify persisted decisions and export state.
  await page.reload();
  await expect(page.locator(".review-page")).toBeVisible();
  await expect(page.locator(".review-header-meta")).toContainText("1 approved", {
    timeout: 15000,
  });
  await expect(page.locator(".review-header-meta")).toContainText("1 rejected");
  await expect(page.locator(".review-header-meta")).toContainText("1 unreviewed");
  await page.goto(`${CLOUD}/#view=Collections&collection=${collectionId}`);
  await expect(page.locator(".collection-candidate-card")).toHaveCount(3);
  await expect(page.locator(".collection-review-pane")).toContainText(
    "Approved identity review",
  );
  await expect(page.locator(".export-panel")).toContainText(
    "1 eligible approved candidate",
  );

  // Responsive + keyboard accessibility checks at 1280×720.
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto(`${CLOUD}/#view=Review&collection=${collectionId}`);
  await expect(page.locator(".review-page")).toBeVisible();
  await waitForDecodedImages(page);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflow).toBeLessThanOrEqual(2);
  const exportButton = page.getByRole("button", {
    name: "Export approved images",
  });
  await exportButton.scrollIntoViewIfNeeded();
  await exportButton.focus();
  await expect(exportButton).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(page.locator(".review-compare-toolbar .context")).toContainText(
    "2 / 3",
  );
});

test("failed local fixture candidate retry UI and lineage", async ({ page, request }) => {
  const upload = await request.post(
    `${CLOUD}/api/v1/uploads?kind=reference&filename=fixture-fail-reference.png`,
    { data: REFERENCE_PNG, headers: { "Content-Type": "application/octet-stream" } },
  );
  expect(upload.status()).toBe(201);
  const uploaded = await upload.json();
  const created = await request.post(`${CLOUD}/api/v1/collections`, {
    data: {
      name: "Fixture failed recovery UI",
      reference_upload_id: uploaded.id,
      scene: {
        scene_id: "custom-scene",
        mode: "style_consistent",
        custom_prompt: { scene: "Fixture FAIL_SEED_42 recovery scene" },
      },
      methods: [{ method_id: "creative_local", candidate_count: 2 }],
      advanced: {
        seed: 42,
        steps: 2,
        width: 128,
        height: 160,
        quantization: "q8",
      },
    },
  });
  expect(created.status()).toBe(201);
  const collection = await created.json();
  await expect
    .poll(
      async () => {
        const res = await request.get(`${CLOUD}/api/v1/collections/${collection.id}`);
        const data = await res.json();
        return data.status;
      },
      { timeout: 20000 },
    )
    .toBe("partial");
  await page.goto(`${CLOUD}/#view=Review&collection=${collection.id}`);
  await expect(page.locator(".review-page")).toBeVisible();
  await page.locator(".review-film-item").filter({ hasText: "c01" }).click();
  await expect(page.locator(".review-compare-toolbar .candidate-status")).toContainText(
    "Failed",
  );
  await expect(page.locator(".review-compare-waiting")).toContainText(
    "Generation failed",
  );
  await expect(
    page.getByRole("button", { name: "Retry as new candidate" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Approve", exact: true }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Retry as new candidate" }).click();
  await expect(page.locator(".review-film-item")).toHaveCount(3, {
    timeout: 15000,
  });
  await expect(page.locator(".review-compare-toolbar .context")).toContainText(
    "3 / 3",
  );
  await expect(page.locator(".review-glance-grid")).toContainText(
    "New candidate from c01",
  );
  await expect(
    page.locator(".review-film-item").filter({ hasText: "c01" }),
  ).toContainText("Failed");
  await expect(
    page.locator(".review-film-item").filter({ hasText: "c03" }),
  ).toContainText("Unreviewed");
  const refreshed = await (
    await request.get(`${CLOUD}/api/v1/collections/${collection.id}`)
  ).json();
  expect(refreshed.candidates).toHaveLength(3);
  expect(refreshed.candidates[2].regenerated_from).toBe("c01");
  expect(refreshed.candidates[0].status).toBe("failed");
  expect(refreshed.decisions).toHaveLength(0);
});

test("runtime status indicators derive from authoritative capability state", async ({
  page,
}) => {
  let override: Record<string, unknown> | null = null;
  const baseCapabilities = {
    modes: ["fidelity", "creative", "hybrid"],
    default_mode: "creative",
    max_reference_images: 10,
    max_upload_bytes: 26214400,
    max_image_pixels: 12000000,
    max_source_image_pixels: 64000000,
    max_job_input_bytes: 104857600,
    max_job_input_pixels: 48000000,
    min_dimension: 16,
    max_dimension: 4096,
    dimension_multiple: 16,
    upload_media_types: ["image/png", "image/jpeg", "image/webp"],
    shadow_defaults: {
      enabled: true,
      opacity: 0.5,
      offset_x: 0,
      offset_y: 8,
      spread: 0.85,
      softness: 24,
      color: [0, 0, 0],
      blending_space: "linear_sRGB",
    },
    alpha_defaults: { opaque_threshold: 250, transparent_threshold: 0 },
    fixture_mode: false,
    runtime_status: null,
    backends: [],
  };
  await page.route("**/api/v1/capabilities", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ ...baseCapabilities, ...(override ?? {}) }),
    });
  });
  const scenarios = [
    {
      label: "Real local inference · cloud disabled",
      runtime_status: {
        fixture_mode: false,
        local_available: true,
        cloud_status: "disabled_by_default",
        cloud_enabled: false,
        cloud_reason: "Cloud disabled",
      },
    },
    {
      label: "Real local inference · cloud enabled",
      runtime_status: {
        fixture_mode: false,
        local_available: true,
        cloud_status: "enabled",
        cloud_enabled: true,
        cloud_models_available: true,
      },
    },
    {
      label: "Real local inference · cloud opt-in · credentials missing",
      runtime_status: {
        fixture_mode: false,
        local_available: true,
        cloud_status: "missing_credentials",
        cloud_enabled: false,
        cloud_credentials_available: false,
      },
    },
    {
      label: "Local backend unavailable · cloud disabled",
      runtime_status: {
        fixture_mode: false,
        local_available: false,
        local_reason: "Local MFLUX CLI missing; see docs/QUICKSTART.md",
        cloud_status: "disabled_by_default",
        cloud_enabled: false,
      },
    },
  ];
  for (const [scenarioIndex, scenario] of scenarios.entries()) {
    override = {
      fixture_mode: false,
      runtime_status: scenario.runtime_status,
      backends: [
        {
          id: "local",
          label: "MFLUX Local",
          enabled: scenario.runtime_status.local_available,
          reason: scenario.runtime_status.local_reason ?? null,
          supported_models: [],
          supports_text_to_image: true,
          supports_reference_edit: true,
          max_reference_images: 10,
          supported_quantizations: [],
          verified_quantizations: [],
          unverified_quantizations: [],
          default_quantization: "q8",
          default_model: "",
          default_steps: 16,
          default_dimensions: [1024, 1024],
          requires_dimensions_multiple_of: 16,
          model_capabilities: [],
        },
        {
          id: "cloud",
          label: "BFL Cloud",
          enabled: scenario.runtime_status.cloud_enabled,
          reason: scenario.runtime_status.cloud_reason ?? null,
          supported_models: [],
          supports_text_to_image: true,
          supports_reference_edit: true,
          max_reference_images: 10,
          supported_quantizations: [],
          verified_quantizations: [],
          unverified_quantizations: [],
          default_quantization: null,
          default_model: "",
          default_steps: 16,
          default_dimensions: [1024, 1024],
          requires_dimensions_multiple_of: 16,
          model_capabilities: [],
        },
      ],
    };
    await page.goto(`${CLOUD}/?scenario=${scenarioIndex}#view=Create`);
    await expect(page.getByTestId("runtime-status")).toHaveText(
      new RegExp(scenario.label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")),
    );
    if (scenario.label.includes("cloud enabled")) {
      await expect(page.getByTestId("runtime-status")).toHaveAttribute(
        "title",
        /does not authorize/,
      );
    }
  }
});
