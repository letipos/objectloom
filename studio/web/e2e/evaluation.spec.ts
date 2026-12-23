import { test, expect, type Page } from "@playwright/test";

const BASE = "http://127.0.0.1:8791";

// TEST FIXTURE IMAGES ONLY — synthetic PNGs for browser evaluation tests.
const REFERENCE_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAIAAABMXPacAAACyElEQVR42u2dPU4kQQyFB2sizrERByAg4CSIExBvREhEzAkQJyHgFJyDCCGClRYCGI3crvJz+XsRATPt8lfP9TPd1SdnF+c7lCcjBQAAAAIAABAAAIAAAAAEAAAgAAAAAQAAaLz2tcK9v7o45t/+Pr3gAAQAACAAAAABAAAIAKo60b8x6+H68v/fbx/vx3zk1L4WmDePzwDYmvctAMRJyAH4Me8hADRJCAE4nPpAAFIYJAAck/pwACIYrFD217t6sgMcjQ93QLoVrG3XE4nHyH5uVLNL0MZGjitBWeXI6Pi5cRrZz43WyH5uzOyGNlgJV+z+0wbk4QBGZP/u9de50O2ffS0GYwEEZv9A0ifAGMegwJ1xjtR//+AIT9RwwPbu7079CDcMMoF1yH7Itw2aSuxXqjkVK5Kpdf9B2Q/5/hEmsA59P+UqaQDc3WRmXtzXCjeBter7gj5gL2gtAD6HZnVG33Vjq5A1LD5ShYgStFAJcnhTYSR0xBBYhXBA41mQzoIoMRIcsIoDSv/umNheHNB1DJDaEUuMBwewFwQABAAAIAAAAAEAANOkdn9OVjw4YBUHiB9KslO9Zx0HNB6EdYaBxEhwwEIOcJRFBRM4Yggc8HBA+4VYrgnSLWgKk7OsLPiuGzvhpgSxF5RkApFJsOksEWdmxH2t8AW/NdwRk9oHNLV9ktHZ2fL9I/a7FB9T/Zej8Bt1NB+ZN9nNwth8yT4pX+Cwjo1WCAHZ+rAOd0USP6aD84IanBfEiVkS64C6v1ZOiJy9oB57QRVNMCdmW6w95aK1JVtVKM6c9wfIzovmdxFr0k7ZqKxVawXjyX+JT3o5yu0K1rbriRix2HvE1quBxd6kt97wU+xdkutNvYq9TXW91V8BAA4YhbY9igHYsRuKAAAABAAAIAAAAAEAAAgAAEAAAAACAAAQAACAAAAABAAAIACU0CeVfg55nQnR6gAAAABJRU5ErkJggg==",
  "base64",
);
const BACKGROUND_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAIAAABMXPacAAAA6UlEQVR42u3VwQkAIAwEQRX7L8qHL3u6lKHgbAkZjvR9VtO9hhMAACAA3zaTuIIFABAAAPKELUAAAAiAJywLACAAAOQJW4AAABAAT1gWAEAAAMgTtgABACAAnrAsAIAAAJAnbAECAEAAPGFZAAABACBP2AIEAIAAeMKyAAACAECesAUIAAAB8IRlAQAAOAEAT1gWAEAAAMgTtgABACAAnrAsAIAAAJAnbAECAEAAPGFZAAABACBP2AIEAIAAeMKyAAACAECesAUIAAAB8IRlAQAEAIA8YQsQAAAC4AnLAgAIAAB5whYgAM9UBKBOO/osheEAAAAASUVORK5CYII=",
  "base64",
);


async function openLabWorkspace(page: Page, name: string) {
  await page
    .locator(".appbar nav")
    .getByRole("button", { name: "Lab", exact: true })
    .click();
  await expect(page.getByRole("heading", { name: "Lab", exact: true })).toBeVisible();
  await page
    .locator(".lab-grid")
    .getByRole("button", { name, exact: true })
    .click();
}

async function openNewGeneration(page: Page) {
  await page.goto("/");
  await openLabWorkspace(page, "New Generation");
  await expect(
    page.getByRole("heading", { name: "New Generation" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Generate", exact: true })).toBeEnabled({
    timeout: 15000,
  });
}

async function uploadReference(page: Page, name = "fixture-reference.png") {
  await page
    .getByLabel("Upload reference image")
    .setInputFiles({ name, mimeType: "image/png", buffer: REFERENCE_PNG });
  await expect(page.locator(".generation-reference")).toContainText(name);
}

async function generateCreativeCandidate(page: Page) {
  await openNewGeneration(page);
  await uploadReference(page, "eval-reference.png");
  await page.getByLabel("Scene").fill("Evaluation fixture studio scene");
  const advanced = page.getByTestId("advanced-parameters");
  await advanced.locator("summary").click();
  await page.getByLabel("Width").fill("256");
  await page.getByLabel("Height").fill("256");
  await page.getByLabel("Steps").fill("2");
  await page.getByRole("button", { name: "Generate", exact: true }).click();
  await expect(page).toHaveURL(/view=Studio/, { timeout: 20000 });
  await expect(
    page.getByRole("heading", { name: "Reference edit · MFLUX Local" }),
  ).toBeVisible({ timeout: 20000 });
  return new URL(page.url()).hash
    .slice(1)
    .split("&")
    .find((part) => part.startsWith("run="))!
    .slice(4);
}

async function openEvidence(page: Page) {
  await openLabWorkspace(page, "Evidence");
  await expect(page.getByRole("heading", { name: "Evidence" })).toBeVisible();
  await expect(page.locator(".evaluation-workbench")).toBeVisible({
    timeout: 15000,
  });
  await expect(page.getByLabel("Reference artifact")).toBeEnabled();
}

async function planeBox(page: Page, side: "reference" | "candidate") {
  const plane = page.locator(`.annotation-plane[data-side="${side}"]`);
  await expect(plane).toBeVisible();
  await expect
    .poll(() => plane.evaluate((el: HTMLImageElement) => el.querySelector("img")?.complete))
    .toBe(true);
  const box = await plane.boundingBox();
  if (!box) throw new Error(`no bounding box for ${side} plane`);
  return box;
}

async function drawPolygon(
  page: Page,
  side: "reference" | "candidate",
  points: [number, number][],
) {
  const box = await planeBox(page, side);
  for (const [x, y] of points) {
    await page.mouse.click(box.x + x * box.width, box.y + y * box.height);
  }
  const finish = page.getByRole("button", { name: "Finish polygon" });
  await expect(finish).toBeEnabled();
  await finish.click();
}

async function dragBox(
  page: Page,
  side: "reference" | "candidate",
  coords: [number, number, number, number],
) {
  const box = await planeBox(page, side);
  const [x0, y0, x1, y1] = coords;
  await page.mouse.move(box.x + x0 * box.width, box.y + y0 * box.height);
  await page.mouse.down();
  await page.mouse.move(box.x + x1 * box.width, box.y + y1 * box.height, {
    steps: 6,
  });
  await page.mouse.up();
}

async function annotationsForRun(page: Page, runId: string) {
  const response = await page.request.get(
    `${BASE}/api/v1/runs/${encodeURIComponent(runId)}/annotations`,
  );
  expect(response.ok()).toBeTruthy();
  return (await response.json()) as Array<{
    id: string;
    status: string;
    reference_polygon?: { outer: number[][]; holes: number[][][] } | null;
    candidate_polygon?: { outer: number[][]; holes: number[][][] } | null;
    patches?: Record<string, { reference: number[]; candidate: number[] }>;
  }>;
}

async function waitForSavedAnnotation(
  page: Page,
  runId: string,
  predicate: (records: Awaited<ReturnType<typeof annotationsForRun>>) => boolean = (records) => records.length > 0,
) {
  await expect
    .poll(async () => predicate(await annotationsForRun(page, runId)), {
      timeout: 15000,
    })
    .toBe(true);
  return (await annotationsForRun(page, runId))[0];
}

test("annotation workspace, coordinate accuracy, evaluation and review", async ({
  page,
}) => {
  const runId = await generateCreativeCandidate(page);
  await openEvidence(page);
  await expect(page.getByText("No evaluation recorded")).toBeVisible();
  await page.getByRole("button", { name: "Annotate", exact: true }).click();
  await expect(page.getByTestId("annotation-status")).toHaveText("Draft");

  // Draw image-specific silhouettes on both images with a reference hole.
  const refRow = page.locator(".annotation-side-row").nth(0);
  const candRow = page.locator(".annotation-side-row").nth(1);
  await refRow.getByRole("button", { name: "Draw silhouette" }).click();
  await drawPolygon(page, "reference", [
    [0.2, 0.2],
    [0.8, 0.2],
    [0.8, 0.8],
    [0.2, 0.8],
  ]);
  await expect(
    page.locator('.annotation-fill[data-polygon="reference"]'),
  ).toBeVisible();
  await candRow.getByRole("button", { name: "Draw silhouette" }).click();
  await drawPolygon(page, "candidate", [
    [0.22, 0.22],
    [0.78, 0.22],
    [0.78, 0.78],
    [0.22, 0.78],
  ]);
  await expect(
    page.locator('.annotation-fill[data-polygon="candidate"]'),
  ).toBeVisible();

  await refRow.getByRole("button", { name: "Add hole" }).click();
  await drawPolygon(page, "reference", [
    [0.3, 0.3],
    [0.42, 0.3],
    [0.36, 0.42],
  ]);
  await expect(page.locator(".annotation-hole-outline")).toHaveCount(1);

  // Named corresponding material regions.
  await page.getByLabel("New region name").fill("glaze");
  await page.getByRole("button", { name: "Add region" }).click();
  await dragBox(page, "reference", [0.45, 0.45, 0.7, 0.7]);
  await dragBox(page, "candidate", [0.45, 0.45, 0.7, 0.7]);
  await expect(
    page.locator('.annotation-patch[data-patch="glaze"][data-side="reference"]'),
  ).toBeVisible();
  await expect(
    page.locator('.annotation-patch[data-patch="glaze"][data-side="candidate"]'),
  ).toBeVisible();
  await expect(page.locator(".patch-item")).toContainText("glaze");

  // Zoom to 200% and draw a second region; coordinates remain normalized.
  await page.locator(".zoom").getByRole("button", { name: "200%" }).click();
  await page.getByLabel("New region name").fill("zoom_region");
  await page.getByRole("button", { name: "Add region" }).click();
  await dragBox(page, "reference", [0.35, 0.35, 0.65, 0.65]);
  await dragBox(page, "candidate", [0.35, 0.35, 0.65, 0.65]);
  const saved = await waitForSavedAnnotation(
    page,
    runId,
    (records) => records.length > 0 && !!records[0].patches?.zoom_region,
  );
  expect(saved.status).toBe("draft");
  expect(saved.reference_polygon?.outer.length).toBe(4);
  expect(saved.reference_polygon?.holes.length).toBe(1);
  expect(saved.candidate_polygon?.outer.length).toBe(4);
  const zoomRef = saved.patches?.zoom_region.reference ?? [];
  const zoomCand = saved.patches?.zoom_region.candidate ?? [];
  for (const value of [...zoomRef, ...zoomCand]) {
    expect(value).toBeGreaterThan(0.33);
    expect(value).toBeLessThan(0.67);
  }
  expect(zoomRef[0]).toBeCloseTo(0.35, 1);
  expect(zoomRef[2]).toBeCloseTo(0.65, 1);

  // Editing coordinates on an existing draft updates that draft without
  // approving it or mutating the other stored draft geometry.
  const draftId = saved.id;
  const draftPolygon = JSON.stringify(saved.reference_polygon);
  const draftZoomPatch = JSON.stringify(saved.patches?.zoom_region);
  await page.getByLabel("glaze candidate coordinate 1").fill("0.46");
  await expect(page.getByTestId("annotation-status")).toHaveText("Draft");
  const editedDraft = await waitForSavedAnnotation(
    page,
    runId,
    (records) =>
      records.length === 1 &&
      Math.abs((records[0].patches?.glaze.candidate[0] ?? 0) - 0.46) < 1e-6,
  );
  expect(editedDraft.id).toBe(draftId);
  expect(editedDraft.status).toBe("draft");
  expect(JSON.stringify(editedDraft.reference_polygon)).toBe(draftPolygon);
  expect(JSON.stringify(editedDraft.patches?.zoom_region)).toBe(draftZoomPatch);

  // Resize the browser viewport: overlay stays aligned to normalized coordinates.
  await page.setViewportSize({ width: 1100, height: 800 });
  const plane = page.locator('.annotation-plane[data-side="candidate"]');
  const planeRect = await plane.boundingBox();
  const patch = page.locator(
    '.annotation-patch[data-patch="zoom_region"][data-side="candidate"]',
  );
  const patchRect = await patch.boundingBox();
  expect(planeRect).not.toBeNull();
  expect(patchRect).not.toBeNull();
  const normalizedLeft =
    ((patchRect?.x ?? 0) - (planeRect?.x ?? 0)) / (planeRect?.width ?? 1);
  const normalizedTop =
    ((patchRect?.y ?? 0) - (planeRect?.y ?? 0)) / (planeRect?.height ?? 1);
  expect(normalizedLeft).toBeCloseTo(zoomCand[0], 1);
  expect(normalizedTop).toBeCloseTo(zoomCand[1], 1);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.locator(".zoom").getByRole("button", { name: /Fit/ }).click();

  // Exact hash/dimension binding was server-derived and stored.
  const context = await (
    await page.request.get(`${BASE}/api/v1/runs/${runId}/evaluation-context`)
  ).json();
  const ref = context.references[0];
  expect(saved.reference_polygon).toBeTruthy();
  expect(context.output.sha256).toHaveLength(64);

  // Approved vs draft status: edits after approval reset to draft.
  await page.getByRole("button", { name: "Approve annotations" }).click();
  await expect(page.getByTestId("annotation-status")).toHaveText("Approved");
  await expect
    .poll(async () => (await annotationsForRun(page, runId))[0].status)
    .toBe("approved");
  const coord = page.getByLabel("glaze candidate coordinate 1");
  await coord.fill("0.47");
  await expect(page.getByTestId("annotation-status")).toHaveText("Draft");
  await expect
    .poll(async () => (await annotationsForRun(page, runId))[0].status)
    .toBe("draft");

  // Execute the existing M4 evaluator through the supervised job API.
  await page.getByRole("button", { name: "Results", exact: true }).click();
  await page.getByRole("button", { name: "Run evaluation" }).click();
  const jobPanel = page.getByTestId("evaluation-job-panel");
  await expect(jobPanel).toHaveAttribute("data-status", "succeeded", {
    timeout: 30000,
  });
  await expect(page.locator(".evaluation-results")).toBeVisible({
    timeout: 15000,
  });
  await expect(page.getByText("Per-region CIEDE2000")).toBeVisible();
  await expect(page.getByText("Geometry proxies")).toBeVisible();
  await expect(page.getByText("Shared-mask consistency controls")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Human assessment" })).toBeVisible();
  await expect(page.locator(".evaluation-results")).toContainText(
    "Not reviewed",
  );
  const contextAfter = await (
    await page.request.get(`${BASE}/api/v1/runs/${runId}/evaluation-context`)
  ).json();
  expect(contextAfter.evaluations.length).toBe(1);
  const firstEvalId = contextAfter.evaluations[0].id;
  const firstDetail = await (
    await page.request.get(`${BASE}/api/v1/evaluations/${firstEvalId}`)
  ).json();
  expect(firstDetail.binding).toBe("matched");
  expect(firstDetail.human_review).toBeNull();
  expect(firstDetail.annotations.mask_status).toBe("draft");
  expect(firstDetail.annotations.candidate_sha256).toBe(context.output.sha256);
  expect(firstDetail.annotations.reference_sha256).toBe(ref.artifact_sha256);
  const detailMetrics = Object.fromEntries(
    firstDetail.metrics.map((metric: { name: string }) => [metric.name, metric]),
  );
  expect(detailMetrics["delta_e00_glaze"].status).toBe("draft");
  expect(detailMetrics["delta_e00_glaze"].value).not.toBeNull();
  expect(firstDetail.verified_preservation).toBeNull();

  // Human review form starts genuinely unreviewed.
  await page.getByRole("button", { name: "Human review", exact: true }).click();
  await expect(page.getByLabel("Reviewer identity")).toHaveValue("");
  await expect(page.getByLabel("Geometry fidelity")).toHaveValue("");
  await expect(page.getByLabel("Color fidelity")).toHaveValue("");
  await expect(page.getByLabel("Photorealism (optional)")).toHaveValue("");
  await expect(
    page.getByLabel("Not reviewed", { exact: true }),
  ).toBeChecked();
  await expect(page.getByLabel("Feature handle status")).toHaveValue(
    "unreviewed",
  );
  await expect(page.getByLabel("Feature lid and knob status")).toHaveValue(
    "unreviewed",
  );
  await page.getByRole("button", { name: "Save human review" }).click();
  await expect(page.getByText(/Enter a reviewer identity/)).toBeVisible();

  // Rejection requires a reason.
  await page.getByLabel("Reviewer identity").fill("fixture-reviewer");
  await page
    .getByLabel("Unacceptable identity change observed", { exact: true })
    .check();
  await page.getByRole("button", { name: "Save human review" }).click();
  await expect(page.getByText(/Describe the identity failure reason/)).toBeVisible();
  await page
    .getByLabel("No unacceptable identity change observed", { exact: true })
    .check();
  await page.getByLabel("Geometry fidelity").selectOption("4");
  await page.getByLabel("Color fidelity").selectOption("3");
  await page.getByLabel("Feature handle status").selectOption("observed");
  await page
    .getByLabel("Feature handle evidence")
    .fill("Handle contour visible in fixture image");
  await page
    .getByLabel("Review notes")
    .fill("Isolated fixture review — not a real product assessment.");
  await page.getByRole("button", { name: "Save human review" }).click();
  await expect(jobPanel).toHaveAttribute("data-status", "succeeded", {
    timeout: 30000,
  });
  await expect(page.locator(".evaluation-results")).toContainText(
    "No unacceptable identity change observed.",
  );
  await expect(page.locator(".evaluation-results")).toContainText(
    "fixture-reviewer",
  );
  const contextFinal = await (
    await page.request.get(`${BASE}/api/v1/runs/${runId}/evaluation-context`)
  ).json();
  expect(contextFinal.evaluations.length).toBe(2);
  const latestId = contextFinal.evaluations[0].id;
  expect(latestId).not.toBe(firstEvalId);
  const latest = await (
    await page.request.get(`${BASE}/api/v1/evaluations/${latestId}`)
  ).json();
  expect(latest.human_review_valid).toBe(true);
  expect(latest.human_review.review_type).toBe("human_expert");
  expect(latest.human_review.candidate_run_id).toBe(runId);
  expect(latest.human_review.candidate_sha256).toBe(context.output.sha256);
  expect(latest.human_review.geometry).toBe(4);
  expect(latest.human_review.color).toBe(3);
  expect(latest.human_review.unacceptable_identity_change).toBe(false);
  expect(latest.human_review.feature_ratings.handle.status).toBe("observed");
  expect(latest.human_review.feature_ratings.spout.status).toBe("unreviewed");
  expect(latest.human_review.photorealism).toBeNull();
  const firstAgain = await (
    await page.request.get(`${BASE}/api/v1/evaluations/${firstEvalId}`)
  ).json();
  expect(firstAgain.human_review).toBeNull();
});

test("fidelity evaluation without annotations uses verified preservation", async ({
  page,
}) => {
  await openNewGeneration(page);
  await page.getByRole("button", { name: "Fidelity", exact: true }).click();
  await uploadReference(page, "fidelity-reference.png");
  await page
    .getByLabel("Upload background image")
    .setInputFiles({
      name: "fidelity-background.png",
      mimeType: "image/png",
      buffer: BACKGROUND_PNG,
    });
  await expect(page.locator(".background-tile")).toContainText(
    "fidelity-background.png",
  );
  await page.getByRole("button", { name: "Generate", exact: true }).click();
  await expect(page).toHaveURL(/view=Studio/, { timeout: 20000 });
  await expect(
    page.getByRole("heading", {
      name: "Pixel-preserving composite · Supplied background",
    }),
  ).toBeVisible({ timeout: 20000 });
  const runId = new URL(page.url()).hash
    .slice(1)
    .split("&")
    .find((part) => part.startsWith("run="))!
    .slice(4);
  await openEvidence(page);
  await expect(
    page.getByText(/No regions required: verified preservation/),
  ).toBeVisible();
  await page.getByRole("button", { name: "Run evaluation" }).click();
  const jobPanel = page.getByTestId("evaluation-job-panel");
  await expect(jobPanel).toHaveAttribute("data-status", "succeeded", {
    timeout: 30000,
  });
  await expect(page.locator(".evaluation-results")).toContainText(
    "Verified exact opaque-pixel preservation",
  );
  await expect(page.locator(".evaluation-results")).toContainText(
    "Shared-mask consistency controls",
  );
  await expect(page.locator(".evaluation-results")).toContainText(
    "Exploratory silhouette measurements",
  );
  await expect(page.locator(".evaluation-results")).toContainText(
    "No region patches annotated",
  );
  const context = await (
    await page.request.get(`${BASE}/api/v1/runs/${runId}/evaluation-context`)
  ).json();
  expect(context.effective_mask_available).toBe(true);
  expect(context.evaluations.length).toBe(1);
  const detail = await (
    await page.request.get(
      `${BASE}/api/v1/evaluations/${context.evaluations[0].id}`,
    )
  ).json();
  expect(detail.verified_preservation.invariant_satisfied).toBe(true);
  expect(detail.verified_preservation.opaque_rgb_mismatch_pixels).toBe(0);
  expect(detail.human_review).toBeNull();
  expect(detail.human_review_valid).toBe(false);
  const metrics = Object.fromEntries(
    detail.metrics.map((metric: { name: string }) => [metric.name, metric]),
  );
  expect(metrics.pixel_preservation_invariant.status).toBe("verified_invariant");
  expect(metrics.frame_iou.status).toBe("shared_mask_control");
  expect(metrics.mean_delta_e00.value).toBeNull();
  expect(metrics.mean_delta_e00.status).toBe("missing");
  expect(metrics.mean_delta_e00.limitation).toContain("No region patches");
});
