import { test, expect, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const screenshots = fileURLToPath(
  new URL("../screenshots/m6.1/", import.meta.url),
);
mkdirSync(screenshots, { recursive: true });

// TEST FIXTURE IMAGE ONLY — synthetic PNG, never a product asset.
const REFERENCE_PNG = Buffer.from(
  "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",
  "base64",
);

async function waitForDecodedImages(page: Page) {
  await page.waitForFunction(
    () => document.querySelectorAll(".photo-loading").length === 0,
  );
  await page.evaluate(async () => {
    const visible = Array.from(document.images).filter((img) => {
      const rect = img.getBoundingClientRect();
      return (
        rect.width > 0 &&
        rect.height > 0 &&
        rect.bottom > 0 &&
        rect.right > 0 &&
        rect.top < window.innerHeight &&
        rect.left < window.innerWidth
      );
    });
    await Promise.all(
      visible.map(async (img) => {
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

async function shot(page: Page, name: string) {
  await waitForDecodedImages(page);
  await page.screenshot({ path: join(screenshots, name) });
}

async function openCreate(page: Page) {
  await page.goto("/");
  await expect(page.locator(".wordmark")).toContainText("Objectloom");
  await page
    .locator(".appbar nav")
    .getByRole("button", { name: "Create", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Photography collection" }),
  ).toBeVisible();
  await expect(page.getByLabel("Upload product reference")).toBeAttached();
  await expect(page.locator(".appbar nav button")).toHaveCount(4);
  await expect(page.locator(".appbar nav")).toContainText("Create");
  await expect(page.locator(".appbar nav")).toContainText("Collections");
  await expect(page.locator(".appbar nav")).toContainText("Review");
  await expect(page.locator(".appbar nav")).toContainText("Lab");
  await expect(page.locator(".workflow-steps")).toHaveCount(0);
  await expect(page.getByLabel("Collection name")).toBeVisible();
  await expect(page.locator(".collection-step-rail")).toHaveCount(0);
  await expect(page.locator(".create-steps")).toBeVisible();
  await expect(page.locator(".create-steps button")).toHaveCount(4);
  await expect(page.locator(".create-actionbar")).toBeVisible();
  await expect(page.getByRole("button", { name: "Back" })).toBeDisabled();
}

test("collection workflow: upload, scene, multi-method plan, generation, compare, review, regenerate", async ({
  page,
}) => {
  await openCreate(page);
  await expect(page.getByText("Reference", { exact: true }).first()).toBeVisible();
  await shot(page, "01-create-reference.png");
  await page.getByLabel("Collection name").fill("Fixture natural canvas");

  await page
    .getByLabel("Upload product reference")
    .setInputFiles({
      name: "ceramic-cup-reference.png",
      mimeType: "image/png",
      buffer: REFERENCE_PNG,
    });
  await expect(page.locator(".reference-card")).toContainText(
    "ceramic-cup-reference.png",
  );
  await expect(page.locator(".reference-dims")).toContainText("Original");
  await expect(page.locator(".reference-dims")).toContainText("Working reference");
  await expect(page.locator(".technical-details")).not.toHaveAttribute("open", "");
  await page.locator(".technical-details summary").click();
  await expect(page.locator(".technical-details")).toContainText(
    "Original SHA-256",
  );
  await expect(page.locator(".technical-details")).toContainText(
    "Exact-pixel preservation checks are relative to the normalized working reference.",
  );
  await page.locator(".technical-details summary").click();
  await page.getByRole("button", { name: /Continue to scene/ }).click();
  await expect(page.getByRole("heading", { name: "Scene", exact: true })).toBeVisible();
  await expect(page.locator(".scene-card")).toHaveCount(5);
  await expect(page.locator(".scene-preview img")).toHaveCount(5);
  await expect(page.locator(".scene-custom-action")).toContainText("Custom scene");
  await expect(page.locator(".scene-library-note")).toContainText(
    "do not guarantee the same background pixels",
  );
  await expect(
    page.getByRole("button", { name: /Quiet Craft — Natural Canvas V3\.1/ }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(
    page.locator(".scene-card").first().locator(".scene-preview img"),
  ).toBeVisible();
  const guided = page.getByRole("button", { name: /Scene-guided/ });
  await expect(guided).toBeDisabled();
  await expect(page.locator(".scene-mode-note").filter({ hasText: "Unavailable in this preview" })).toBeVisible();
  await page.locator(".scene-custom-action").click();
  await expect(page.getByLabel("Custom scene prompt")).toBeVisible();
  await page.locator(".scene-card").first().click();
  await shot(page, "02-create-scene.png");

  await page.getByRole("button", { name: /Continue to methods/ }).click();
  await expect(page.getByRole("heading", { name: "Models & methods" })).toBeVisible();
  const cloud = page.getByLabel("Creative · BFL Cloud");
  await expect(cloud).toBeDisabled();
  await expect(
    page.getByText(/Cloud inference is disabled by default/).first(),
  ).toBeVisible();
  await page.getByLabel("Creative · MFLUX Local").check();
  await page.getByRole("button", { name: "Increase candidates for Creative · MFLUX Local" }).click();
  await expect(
    page.getByLabel("Candidate count for Creative · MFLUX Local"),
  ).toHaveValue("2");
  await page.getByRole("tab", { name: /Hybrid/ }).click();
  await page.getByLabel("Hybrid · MFLUX Local scene").check();
  await expect(page.locator(".model-row.selected")).toHaveCount(1);
  await expect(page.locator(".method-selection-summary")).toContainText("2 methods selected");
  await page.getByRole("tab", { name: /Creative/ }).click();
  const advanced = page.locator(".collection-advanced");
  await expect(advanced).not.toHaveAttribute("open", "");
  await advanced.locator("summary").click();
  await page.getByLabel("Advanced steps").fill("2");
  await page.getByLabel("Advanced width").fill("128");
  await page.getByLabel("Advanced height").fill("160");
  await advanced.locator("summary").click();
  await expect(advanced).not.toHaveAttribute("open", "");
  await shot(page, "03-create-methods.png");

  // Horizontal step navigation preserves form state across steps.
  await page.locator(".create-steps button").nth(0).click();
  await expect(page.getByLabel("Collection name")).toHaveValue(
    "Fixture natural canvas",
  );
  await expect(page.locator(".reference-card")).toContainText(
    "ceramic-cup-reference.png",
  );
  await page.locator(".create-steps button").nth(1).click();
  await expect(
    page.getByRole("button", { name: /Quiet Craft — Natural Canvas V3\.1/ }),
  ).toHaveAttribute("aria-pressed", "true");
  await page.locator(".create-steps button").nth(2).click();
  await expect(
    page.getByRole("checkbox", { name: "Creative · MFLUX Local" }),
  ).toBeChecked();
  await page.getByRole("tab", { name: /Hybrid/ }).click();
  await expect(
    page.getByRole("checkbox", { name: "Hybrid · MFLUX Local scene" }),
  ).toBeChecked();
  await page.getByRole("tab", { name: /Creative/ }).click();

  await page.getByRole("button", { name: /Continue to plan/ }).click();
  await expect(page.getByRole("heading", { name: "Plan", exact: true })).toBeVisible();
  const plan = page.getByTestId("collection-plan");
  await expect(plan.locator(".plan-candidate-row")).toHaveCount(3);
  await expect(page.locator(".plan-hash code")).toHaveText(/^[a-f0-9]{64}$/);
  await expect(page.locator(".plan-warnings")).toContainText(
    "Creative and composite methods",
  );
  await shot(page, "04-create-plan.png");

  await page.getByRole("button", { name: "Generate collection" }).click();
  await expect(page).toHaveURL(/view=Collections&collection=/);
  await expect(page.getByRole("heading", { name: "Fixture natural canvas" })).toBeVisible();
  await expect(page.locator(".overview-reference")).toContainText(
    "ceramic-cup-reference.png",
  );
  await expect(page.locator(".collection-candidate-card")).toHaveCount(3, {
    timeout: 20000,
  });
  await expect
    .poll(
      async () => page.locator(".collection-candidate-image .photo-img").count(),
      { timeout: 25000 },
    )
    .toBe(3);
  await expect(page.locator(".collection-overview-strip")).toContainText(
    "3 / 3 ready",
  );
  await shot(page, "05-collection-gallery.png");

  // Candidate review: side-by-side comparison with synchronized zoom.
  const review = page.locator(".collection-review-pane");
  await expect(review.getByRole("heading", { name: /Creative · MFLUX Local · 01/ })).toBeVisible();
  await expect(page.locator(".collection-compare-frame")).toHaveCount(2);
  await page.locator(".collection-compare .zoom").getByRole("button", { name: "200%" }).click();
  await expect(page.locator(".collection-compare .viewport.can-pan")).toHaveCount(2);
  await page.locator(".collection-compare .zoom").getByRole("button", { name: /Fit/ }).click();
  await expect(review).toContainText("No evaluation evidence recorded yet");
  await expect(review).toContainText("No aggregate identity score");
  await shot(page, "06-candidate-review.png");

  // Explicit human decision, bound to immutable candidate hash.
  await page.getByLabel("Collection reviewer identity").fill("fixture-curator");
  await page.getByRole("button", { name: "Approve candidate" }).click();
  await expect(review.getByText("Approved identity review")).toBeVisible();
  await expect(review).toContainText("not commercial publication approval");
  await expect(review).toContainText("fixture-curator");
  await shot(page, "07-approved-candidate.png");

  // Reject with a required reason.
  await page.locator(".collection-candidate-card").nth(1).click();
  await expect(review.getByRole("heading", { name: /Creative · MFLUX Local · 02/ })).toBeVisible();
  await page.getByRole("button", { name: "Reject candidate" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Describe the rejection reason" })).toBeVisible();
  await page.getByLabel("Collection review reason").fill("Fixture rejection: glaze details drifted.");
  await page.getByRole("button", { name: "Reject candidate" }).click();
  await expect(review.getByText("Rejected identity review")).toBeVisible();
  await shot(page, "08-rejected-candidate.png");

  // Regenerate appends a new candidate without overwriting the original.
  await page.locator(".collection-candidate-card").first().click();
  const originalRunText = await page
    .locator(".collection-candidate-card")
    .first()
    .locator(".collection-candidate-bottom code")
    .textContent();
  await page.getByRole("button", { name: "Regenerate as new candidate" }).click();
  await expect(page.locator(".collection-candidate-card")).toHaveCount(4, {
    timeout: 10000,
  });
  await expect(page.locator(".candidate-origin")).toContainText("Regenerated");
  await expect(page.locator(".collection-candidate-card").last()).toContainText("c04");
  await expect
    .poll(
      async () => page.locator(".collection-candidate-image .photo-img").count(),
      { timeout: 25000 },
    )
    .toBe(4);
  await expect(
    page.locator(".collection-candidate-card").first().locator(".collection-candidate-bottom code"),
  ).toHaveText(originalRunText ?? "");
  await expect(page.locator(".collection-overview-strip")).toContainText(
    "4 / 4 ready",
  );
  await shot(page, "09-regenerated-candidate.png");

  // Persistence and collection gallery list.
  await page.reload();
  await expect(page.locator(".collection-candidate-card")).toHaveCount(4, {
    timeout: 15000,
  });
  await expect
    .poll(
      async () => page.locator(".collection-candidate-image .photo-img").count(),
      { timeout: 15000 },
    )
    .toBe(4);
  await page.locator(".appbar nav").getByRole("button", { name: "Review", exact: true }).click();
  await expect(page.locator(".review-page")).toBeVisible();
  await expect(page.locator(".review-header-title")).toContainText(
    "Fixture natural canvas",
  );
  await expect(page.locator(".review-film-item")).toHaveCount(4, {
    timeout: 15000,
  });
  await expect(page.locator(".review-compare-pane")).toHaveCount(2);
  await page.waitForFunction(() => {
    const imgs = Array.from(document.querySelectorAll(".review-compare-pane img"));
    return imgs.length >= 2 && imgs.every((img) => (img as HTMLImageElement).complete && (img as HTMLImageElement).naturalWidth > 0);
  });
  await expect(page.locator(".review-actions-row")).toContainText("Approve");
  await expect(page.locator(".review-actions-row")).toContainText("Reject");
  await expect(page.locator(".review-actions-row")).toContainText("Regenerate");
  await expect(page.locator(".review-action-dock")).toBeVisible();
  await expect(page.locator(".review-side-scroll")).toBeVisible();
  await expect(page.locator(".review-header-meta")).toContainText("1 approved");
  await expect(page.locator(".review-header-meta")).toContainText("2 unreviewed");
  await expect(page.locator(".review-header-meta")).toContainText("1 rejected");
  await expect(page.locator(".review-decision-badge").last()).toContainText(
    "Unreviewed",
  );
  await expect(page.locator(".review-compare-toolbar .context")).toContainText(
    "1 / 4",
  );
  // Keyboard navigation between candidates and measured elapsed status.
  await page.keyboard.press("ArrowRight");
  await expect(page.locator(".review-compare-toolbar .context")).toContainText(
    "2 / 4",
  );
  await page.keyboard.press("ArrowRight");
  await expect(page.locator(".review-compare-toolbar .context")).toContainText(
    "3 / 4",
  );
  await expect(page.locator(".review-compare-toolbar .candidate-status")).toContainText(
    "Ready",
  );
  await expect(page.locator(".review-provenance")).not.toHaveAttribute("open", "");
  await page.locator(".review-provenance summary").click();
  await expect(page.locator(".review-provenance")).toContainText("Candidate SHA-256");
  await expect(page.locator(".review-provenance")).toContainText("Plan hash");
  await shot(page, "15-review-workspace.png");
  await page.getByRole("button", { name: "Collections", exact: true }).first().click();
  await expect(page.getByRole("heading", { name: "Collections", exact: true })).toBeVisible();
  await expect(page.locator(".collection-card")).toHaveCount(1);
  await shot(page, "10-collections-gallery.png");
});


const CLOUD = "http://127.0.0.1:8792";

test("cloud collection requires explicit cost and reference-transfer authorization", async ({
  page,
}) => {
  await expect
    .poll(
      async () => {
        const response = await page.request.get(`${CLOUD}/api/v1/capabilities`);
        return response.ok();
      },
      { timeout: 20000 },
    )
    .toBe(true);
  await page.goto(`${CLOUD}/`);
  await page
    .locator(".appbar nav")
    .getByRole("button", { name: "Create", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Photography collection" }),
  ).toBeVisible();
  await page
    .getByLabel("Upload product reference")
    .setInputFiles({
      name: "cloud-reference.png",
      mimeType: "image/png",
      buffer: REFERENCE_PNG,
    });
  await expect(page.locator(".reference-card")).toContainText("cloud-reference.png");
  await page.getByRole("button", { name: /Continue to scene/ }).click();
  await page.getByRole("button", { name: /Continue to methods/ }).click();
  const cloud = page.getByLabel("Creative · BFL Cloud");
  await expect(cloud).toBeEnabled();
  await cloud.check();
  await expect(page.locator(".cloud-auth-panel")).toContainText(
    "Creative cloud candidates transmit the selected product reference image to Black Forest Labs (BFL)",
  );
  await expect(page.locator(".cloud-auth-panel")).toContainText(
    "USD 0.0090",
  );
  const advanced = page.locator(".collection-advanced");
  await advanced.locator("summary").click();
  await page.getByLabel("Advanced steps").fill("2");
  await page.getByLabel("Advanced width").fill("128");
  await page.getByLabel("Advanced height").fill("160");
  await advanced.locator("summary").click();
  await page.getByRole("button", { name: /Continue to plan/ }).click();
  await expect(page.getByRole("heading", { name: "Plan", exact: true })).toBeVisible();
  await expect(page.getByTestId("collection-plan")).toContainText("USD 0.0090");
  await expect(page.locator(".plan-warnings")).toContainText(
    "Cloud candidates require explicit per-collection cost authorization",
  );
  await shot(page, "11-cloud-plan.png");
  await page.getByRole("button", { name: "Generate collection" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Authorize the estimated cloud cost",
  );
  await page.getByLabel("Authorize estimated collection cloud cost").check();
  await page.getByRole("button", { name: "Generate collection" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Authorize the product reference transfer",
  );
  await page
    .getByLabel("Authorize product reference transfer to BFL")
    .check();
  await page.getByLabel("Max authorized collection USD").fill("0.01");
  await page.getByRole("button", { name: "Generate collection" }).click();
  await expect(page).toHaveURL(/view=Collections&collection=/);
  await expect(page.locator(".collection-candidate-card")).toHaveCount(1, {
    timeout: 20000,
  });
  await expect
    .poll(
      async () => page.locator(".collection-candidate-image .photo-img").count(),
      { timeout: 25000 },
    )
    .toBe(1);
  await expect(page.locator(".collection-overview-strip")).toContainText(
    "1 / 1 ready",
  );
  await expect(page.locator(".collection-review-pane")).toContainText("flux-3-image-klein");
  await shot(page, "12-cloud-collection-review.png");
});


test("scene-locked mode reuses an uploaded background with deterministic methods", async ({
  page,
}) => {
  await openCreate(page);
  await page
    .getByLabel("Upload product reference")
    .setInputFiles({
      name: "locked-reference.png",
      mimeType: "image/png",
      buffer: REFERENCE_PNG,
    });
  await expect(page.locator(".reference-card")).toContainText("locked-reference.png");
  await page.getByRole("button", { name: /Continue to scene/ }).click();
  await page.getByRole("button", { name: /Scene-locked/ }).click();
  await expect(page.locator(".locked-background-panel")).toBeVisible();
  await page.getByLabel("Upload scene background").setInputFiles({
    name: "locked-background.png",
    mimeType: "image/png",
    buffer: REFERENCE_PNG,
  });
  await expect(page.locator(".background-selected")).toContainText(
    "locked-background.png",
  );
  await page.getByRole("button", { name: /Continue to methods/ }).click();
  await expect(page.getByLabel("Hybrid · Locked background")).toBeVisible();
  await expect(page.getByLabel("Fidelity · Locked background")).toBeVisible();
  await expect(page.getByLabel("Creative · MFLUX Local")).toHaveCount(0);
  await page.getByLabel("Hybrid · Locked background").check();
  await page.getByRole("button", { name: /Continue to plan/ }).click();
  await expect(page.getByRole("heading", { name: "Plan", exact: true })).toBeVisible();
  await expect(page.locator(".plan-background-note")).toContainText(
    "locked-background.png",
  );
  await expect(page.getByTestId("collection-plan")).toContainText(
    "Hybrid · Locked background",
  );
  await shot(page, "13-scene-locked-plan.png");
  await page.getByRole("button", { name: "Generate collection" }).click();
  await expect(page).toHaveURL(/view=Collections&collection=/);
  await expect
    .poll(
      async () => page.locator(".collection-candidate-image .photo-img").count(),
      { timeout: 25000 },
    )
    .toBe(1);
  await expect(page.locator(".collection-overview-strip")).toContainText(
    "1 / 1 ready",
  );
  await expect(
    page.getByRole("button", { name: "Regenerate as new candidate" }),
  ).toBeDisabled();
  await shot(page, "14-scene-locked-review.png");
});
