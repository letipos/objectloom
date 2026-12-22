import { test, expect, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const screenshots = fileURLToPath(new URL("../screenshots/", import.meta.url));
mkdirSync(screenshots, { recursive: true });

// TEST FIXTURE IMAGES ONLY — synthetic PNGs, never product assets.
const REFERENCE_PNG = Buffer.from(
  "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",
  "base64",
);
const BACKGROUND_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAQAAAAEACAIAAADTED8xAAAClUlEQVR42u3dwW2EQBBE0QHBiQP5p8OBEzkNaXRPvRfCSl89ZXnt7f2eAal2HwECAAGAACDKMacPgeAAxlAAnkAgABAAGMHgAoCfAoELAMtuAJ8B0U8gBeAJBEYwuABgBIMRDJ5AIABYeAN4A+ECgBEMLgAIAIxgcAHACAYXAPwyHLgA4AsxYASDJxAYweACgBEMRjDYAGADgABAAFBxBFsBGMHgCQQCAAFAzP8JtgJwAUAAIAAQAMSMYB8CvhADnkAgABAAGMHgAoCfAoELAL4RBv4wFngCgREMLgAYwWAEgycQCAC6bABvIFwAMILBBQABgBEMLgAYweACgF+GAxcAfCEGjGDwBAIjGFwAMILBCAYbAGwAEAAIACqOYCsAIxg8gUAAIACI+T/BVgAuAAgABAACgJgR7EPAF2LAEwgEAAIAIxhcAPBTIHABwDfCwB/GAk8gMILBBQAjGIxg8AQCAUCXDeANhAsARjC4ACAAMILBBQAjGFwA8Mtw4AKAL8SAEQyeQGAEgwsARjAYwWADgA0AAgABQMURbAVgBIMnEAgABAAx/yfYCsAFAAGAAEAAEDOCfQj4Qgx4AoEAQABgBIMLAH4KBC4A+EYY+MNY4AkERjC4AGAEgxEMnkAgAOiyAbyBcAHACAYXAAQARjC4AGAEgwsAfhkOXADwhRgwgsETCIxgcAHACAYjGGwAsAFAACAAqDiCrQCMYPAEAgGAACBkA9zX6VPABQABgABAACAAEAAIAAQAAgABgABAACAAEAAIAAQAAgABgABAACAAEAAIAAQAAgABgABAACAAEAAIAAQAAgABgABAACAAEAAIAAQAAgABgABAACAAEAAIAAQAAgABIAAfAQIAAYAAQACQ4geqcnm2rfFxgAAAAABJRU5ErkJggg==",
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
  await expect(page.locator(".wordmark")).toContainText("Objectloom");
  await openLabWorkspace(page, "New Generation");
  await expect(
    page.getByRole("heading", { name: "New Generation" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Generate", exact: true })).toBeEnabled({
    timeout: 15000,
  });
}

async function uploadReference(page: Page, name = "reference.png") {
  await page
    .getByLabel("Upload reference image")
    .setInputFiles({ name, mimeType: "image/png", buffer: REFERENCE_PNG });
  await expect(page.locator(".generation-reference")).toContainText(name);
  await expect(
    page.locator(".generation-preview img").first(),
  ).toBeVisible();
}

test("creative workflow: running, completed, compare, evidence, gallery, failed draft", async ({
  page,
}) => {
  await openNewGeneration(page);
  await shot(page, "01-new-generation-empty.png");
  await uploadReference(page, "ceramic-reference.png");
  await page
    .getByLabel("Scene")
    .fill("Running state fixture SLEEP_2.0 on a limestone podium");
  await page.getByLabel("Surface").fill("Warm limestone pedestal");
  await page.getByLabel("Lighting").fill("Soft morning light from frame-left");
  const advanced = page.getByTestId("advanced-parameters");
  await expect(advanced).not.toHaveAttribute("open", "");
  await advanced.locator("summary").click();
  await expect(page.getByLabel("Backend")).toHaveValue("local");
  await expect(
    page.getByLabel("Backend").locator('option[value="cloud"]'),
  ).toBeDisabled();
  await expect(page.getByLabel("Quantization")).toHaveValue("q8");
  await page.getByLabel("Seed").fill("7");
  await page.getByLabel("Steps").fill("4");
  await page.getByLabel("Width").fill("256");
  await page.getByLabel("Height").fill("256");
  await page
    .getByLabel("Model")
    .selectOption("mflux-community/flux-3-image-klein-mflux-q4");
  await expect(page.getByLabel("Quantization")).toHaveValue("q4");
  await page.getByLabel("Quantization").selectOption("q8");
  await expect(page.getByLabel("Model")).toHaveValue("");
  await advanced.locator("summary").click();
  await expect(advanced).not.toHaveAttribute("open", "");
  await shot(page, "02-new-generation-configured.png");

  await page.getByRole("button", { name: "Generate", exact: true }).click();
  const panel = page.getByTestId("job-panel");
  await expect(panel).toHaveAttribute("data-status", "running", {
    timeout: 15000,
  });
  await expect(panel).toContainText("Running local inference");
  await expect(panel).toContainText(/Elapsed \d+\.\d s/);
  await expect(page.getByText(/%/)).toHaveCount(0);
  await shot(page, "03-running.png");

  await expect(page).toHaveURL(/view=Studio/);
  await expect(
    page.getByRole("heading", { name: "Reference edit · MFLUX Local" }),
  ).toBeVisible({ timeout: 20000 });
  const output = page.locator('.image-plane img[alt="Output"]');
  await expect(output).toBeVisible();
  await expect
    .poll(() => output.evaluate((el: HTMLImageElement) => el.naturalWidth))
    .toBeGreaterThan(0);
  await expect(
    page.getByRole("button", { name: /Compare with reference/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Inspect evidence/ }),
  ).toBeVisible();
  await shot(page, "04-completed-studio.png");

  await page.getByRole("button", { name: /Compare with reference/ }).click();
  await expect(page.getByRole("heading", { name: "Compare" })).toBeVisible();
  await expect(page.locator(".compare-frame")).toHaveCount(2);
  await openLabWorkspace(page, "Evidence");
  await expect(page.getByRole("heading", { name: "Evidence" })).toBeVisible();
  await openLabWorkspace(page, "Gallery");
  await expect(page.getByRole("heading", { name: "Gallery" })).toBeVisible();
  await expect(
    page
      .locator(".contact")
      .filter({ hasText: "Reference edit · MFLUX Local" })
      .first(),
  ).toBeVisible();

  await openLabWorkspace(page, "New Generation");
  await expect(page.getByLabel("Scene")).toHaveValue(
    /Running state fixture SLEEP_2.0/,
  );
  await expect(page.getByTestId("job-panel")).toHaveAttribute(
    "data-status",
    "succeeded",
  );
  await shot(page, "05-succeeded-panel.png");

  await page
    .getByLabel("Scene")
    .fill("FAIL_TEST deterministic failure fixture");
  await expect(page.getByRole("button", { name: "Generate", exact: true })).toBeEnabled();
  await page.getByRole("button", { name: "Generate", exact: true }).click();
  await expect(page.getByTestId("job-panel")).toHaveAttribute(
    "data-status",
    "failed",
    { timeout: 15000 },
  );
  await expect(page.getByTestId("job-panel")).toContainText(
    "Test backend fixture failure.",
  );
  await expect(page.getByText("Your draft is preserved")).toBeVisible();
  await expect(page.getByLabel("Scene")).toHaveValue(
    "FAIL_TEST deterministic failure fixture",
  );
  await expect(page.locator(".generation-reference")).toHaveCount(1);
  await shot(page, "06-failed.png");
  await page.reload();
  await expect(page.getByLabel("Scene")).toHaveValue(
    "FAIL_TEST deterministic failure fixture",
  );
  await expect(page.locator(".generation-reference")).toHaveCount(1);
  await expect(page.getByTestId("job-panel")).toHaveAttribute(
    "data-status",
    "failed",
  );
});

test("cancelled draft preserved; hybrid shadow and historical background", async ({
  page,
}) => {
  await openNewGeneration(page);
  await uploadReference(page, "reference.png");
  await page.getByLabel("Scene").fill("Slow cancellation fixture SLEEP_5.0");
  await page.getByRole("button", { name: "Generate", exact: true }).click();
  const panel = page.getByTestId("job-panel");
  await expect(panel).toHaveAttribute("data-status", "running", {
    timeout: 15000,
  });
  await panel.getByRole("button", { name: "Cancel" }).click();
  await expect(panel).toHaveAttribute("data-status", "cancelled", {
    timeout: 15000,
  });
  await expect(panel).toContainText("Generation cancelled");
  await expect(page.getByText("Your draft is preserved")).toBeVisible();
  await expect(page.getByLabel("Scene")).toHaveValue(
    "Slow cancellation fixture SLEEP_5.0",
  );
  await expect(page.locator(".generation-reference")).toHaveCount(1);
  await shot(page, "07-cancelled.png");

  await page.getByRole("button", { name: "Hybrid", exact: true }).click();
  await expect(page.getByText("Background source")).toBeVisible();
  await page.getByRole("button", { name: "Use background", exact: true }).click();
  await page
    .getByLabel("Upload background image")
    .setInputFiles({
      name: "studio-background.png",
      mimeType: "image/png",
      buffer: BACKGROUND_PNG,
    });
  await expect(page.locator(".background-tile")).toContainText(
    "studio-background.png",
  );
  await page.getByRole("checkbox", { name: "Contact shadow" }).check();
  await page.getByLabel("Shadow opacity").fill("0.35");
  await shot(page, "08-hybrid-configured.png");
  await page.getByRole("button", { name: "Generate", exact: true }).click();
  await expect(page).toHaveURL(/view=Studio/);
  await expect(
    page.getByRole("heading", { name: /Contact shadow · Supplied background · Composition: Local CPU/ }),
  ).toBeVisible({ timeout: 20000 });
  const firstRunUrl = page.url();
  await expect(page.locator('.image-plane img[alt="Output"]')).toBeVisible();

  await openLabWorkspace(page, "New Generation");
  await expect(
    page.getByRole("heading", { name: "New Generation" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Hybrid", exact: true }).click();
  await page.getByRole("button", { name: "Use background", exact: true }).click();
  const historical = page.getByLabel("Historical background");
  await expect
    .poll(() => historical.locator("option").count())
    .toBeGreaterThan(1);
  const value = await historical.locator("option").nth(1).getAttribute("value");
  expect(value).toBeTruthy();
  await historical.selectOption(value as string);
  await expect(page.locator(".background-tile")).toContainText(
    "Hybrid background",
  );
  await shot(page, "09-hybrid-historical-background.png");
  await page.getByRole("button", { name: "Generate", exact: true }).click();
  await expect(page).toHaveURL(/view=Studio/);
  await expect(
    page.getByRole("heading", { name: /Contact shadow · Background: Hybrid · Composition: Local CPU/ }),
  ).toBeVisible({ timeout: 20000 });
  expect(page.url()).not.toBe(firstRunUrl);
  await expect(page.locator('.image-plane img[alt="Output"]')).toBeVisible();
  await shot(page, "10-hybrid-completed-studio.png");
});

test("fidelity workflow through the browser", async ({ page }) => {
  await openNewGeneration(page);
  await page.getByRole("button", { name: "Fidelity", exact: true }).click();
  await uploadReference(page, "product-front.png");
  await page
    .getByLabel("Upload background image")
    .setInputFiles({
      name: "paper-backdrop.png",
      mimeType: "image/png",
      buffer: BACKGROUND_PNG,
    });
  await expect(page.locator(".background-tile")).toContainText(
    "paper-backdrop.png",
  );
  await expect(page.getByLabel("Scene")).toHaveCount(0);
  await page.getByRole("button", { name: "Generate", exact: true }).click();
  await expect(page).toHaveURL(/view=Studio/);
  await expect(
    page.getByRole("heading", {
      name: "Pixel-preserving composite · Supplied background",
    }),
  ).toBeVisible({ timeout: 20000 });
  const output = page.locator('.image-plane img[alt="Output"]');
  await expect(output).toBeVisible();
  await expect
    .poll(() => output.evaluate((el: HTMLImageElement) => el.naturalWidth))
    .toBeGreaterThan(0);
});

test("ordered references and raw prompt option", async ({ page }) => {
  await openNewGeneration(page);
  await uploadReference(page, "first-reference.png");
  await page
    .getByLabel("Upload reference image")
    .setInputFiles({
      name: "second-reference.png",
      mimeType: "image/png",
      buffer: REFERENCE_PNG,
    });
  await expect(page.locator(".generation-reference")).toHaveCount(2);
  await page.getByRole("button", { name: "Move reference 2 up" }).click();
  await expect(page.locator(".generation-reference").first()).toContainText(
    "second-reference.png",
  );
  await page.getByRole("button", { name: "Raw prompt", exact: true }).click();
  await expect(page.getByLabel("Scene")).toHaveCount(0);
  await page
    .getByLabel("Raw prompt")
    .fill("Raw prompt fixture on a sage backdrop");
  const advanced = page.getByTestId("advanced-parameters");
  await advanced.locator("summary").click();
  await page.getByLabel("Width").fill("128");
  await page.getByLabel("Height").fill("128");
  await page.getByLabel("Steps").fill("2");
  await shot(page, "11-ordered-references-raw-prompt.png");
  await page.getByRole("button", { name: "Generate", exact: true }).click();
  await expect(page).toHaveURL(/view=Studio/);
  await expect(
    page.getByRole("heading", { name: "Reference edit · MFLUX Local" }),
  ).toBeVisible({ timeout: 20000 });
  await expect(page.locator(".source-rail").first()).toContainText(
    "second-reference.png",
  );
});
