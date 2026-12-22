import { test, expect, type Page } from "@playwright/test";
import { deflateSync } from "node:zlib";

const CLOUD = "http://127.0.0.1:8792";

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

function makePng(width: number, height: number): Buffer {
  const signature = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8; // bit depth
  ihdr[9] = 2; // RGB
  const rows: Buffer[] = [];
  for (let y = 0; y < height; y += 1) {
    const row = Buffer.alloc(1 + width * 3);
    for (let x = 0; x < width; x += 1) {
      row[1 + x * 3] = 80 + Math.floor((160 * x) / width);
      row[2 + x * 3] = 90 + Math.floor((120 * y) / height);
      row[3 + x * 3] = 150;
    }
    rows.push(row);
  }
  const idat = deflateSync(Buffer.concat(rows));
  return Buffer.concat([
    signature,
    chunk("IHDR", ihdr),
    chunk("IDAT", idat),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

async function waitCloudReady(page: Page) {
  await expect
    .poll(
      async () => {
        const response = await page.request.get(`${CLOUD}/api/v1/capabilities`);
        return response.ok();
      },
      { timeout: 20000 },
    )
    .toBe(true);
}

const PREVIEW_VIEWPORTS = [
  { width: 1280, height: 720 },
  { width: 1440, height: 900 },
  { width: 1440, height: 1000 },
  { width: 1920, height: 1080 },
] as const;

const PREVIEW_SHAPES = [
  ["portrait", 300, 600],
  ["landscape", 600, 300],
  ["square", 420, 420],
  ["small-portrait", 60, 120],
] as const;

test("reference preview fits portrait, landscape and square without cropping or upscaling at all target viewports", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .locator(".appbar nav")
    .getByRole("button", { name: "Create", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Photography collection" }),
  ).toBeVisible();

  for (const viewport of PREVIEW_VIEWPORTS) {
    await page.setViewportSize(viewport);
    await page.evaluate(
      () =>
        new Promise<void>((resolve) =>
          requestAnimationFrame(() => resolve()),
        ),
    );
    for (const [name, width, height] of PREVIEW_SHAPES) {
      const filename = `${name}-${viewport.width}x${viewport.height}.png`;
      await page
        .getByLabel("Upload product reference")
        .setInputFiles({
          name: filename,
          mimeType: "image/png",
          buffer: makePng(width, height),
        });
      await expect(page.locator(".reference-card")).toContainText(filename);
      await page.waitForFunction(
        ({ expectedName, expectedWidth, expectedHeight }) => {
          const img = document.querySelector(
            ".reference-card-image img",
          ) as HTMLImageElement | null;
          return (
            !!img &&
            img.alt.includes(expectedName) &&
            img.complete &&
            img.naturalWidth === expectedWidth &&
            img.naturalHeight === expectedHeight
          );
        },
        { expectedName: filename, expectedWidth: width, expectedHeight: height },
      );
      const metrics = await page.evaluate(() => {
        const wrap = document.querySelector(".reference-card-image")!;
        const img = wrap.querySelector("img") as HTMLImageElement;
        const wrapRect = wrap.getBoundingClientRect();
        const imgRect = img.getBoundingClientRect();
        const style = getComputedStyle(img);
        const naturalRatio = img.naturalWidth / img.naturalHeight;
        const boxRatio = imgRect.width / imgRect.height;
        const renderedWidth =
          boxRatio > naturalRatio
            ? imgRect.height * naturalRatio
            : imgRect.width;
        const renderedHeight =
          boxRatio > naturalRatio
            ? imgRect.height
            : imgRect.width / naturalRatio;
        return {
          naturalWidth: img.naturalWidth,
          naturalHeight: img.naturalHeight,
          objectFit: style.objectFit,
          wrapWidth: wrapRect.width,
          wrapHeight: wrapRect.height,
          imgWidth: imgRect.width,
          imgHeight: imgRect.height,
          renderedWidth,
          renderedHeight,
          naturalRatio,
          viewportWidth: window.innerWidth,
          viewportHeight: window.innerHeight,
        };
      });
      expect(metrics.viewportWidth).toBe(viewport.width);
      expect(metrics.viewportHeight).toBe(viewport.height);
      expect(metrics.objectFit).toBe("contain");
      expect(metrics.imgHeight).toBeLessThanOrEqual(metrics.wrapHeight + 1);
      expect(metrics.imgWidth).toBeLessThanOrEqual(metrics.wrapWidth + 1);
      expect(metrics.renderedWidth).toBeLessThanOrEqual(metrics.wrapWidth + 1);
      expect(metrics.renderedHeight).toBeLessThanOrEqual(
        metrics.wrapHeight + 1,
      );
      // Fit-to-viewport must not upscale small references.
      expect(metrics.renderedWidth).toBeLessThanOrEqual(
        metrics.naturalWidth + 1,
      );
      expect(metrics.renderedHeight).toBeLessThanOrEqual(
        metrics.naturalHeight + 1,
      );
      expect(metrics.renderedWidth).toBeGreaterThan(0);
      expect(metrics.renderedHeight).toBeGreaterThan(0);
      expect(metrics.renderedWidth / metrics.renderedHeight).toBeCloseTo(
        metrics.naturalRatio,
        2,
      );
    }
  }
});

test("FLUX 3.1 Quality UI: capability-aware model, no seed/steps controls, auth and provenance", async ({
  page,
}) => {
  await waitCloudReady(page);
  await page.goto(`${CLOUD}/`);
  await page
    .locator(".appbar nav")
    .getByRole("button", { name: "Lab", exact: true })
    .click();
  await page
    .locator(".lab-grid")
    .getByRole("button", { name: "New Generation", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "New Generation" }),
  ).toBeVisible();
  const advanced = page.getByTestId("advanced-parameters");
  await advanced.locator("summary").click();
  await page.getByLabel("Backend").selectOption("cloud");
  const modelSelect = page.getByLabel("Model");
  const fluxOption = modelSelect.locator('option[value="flux-3.1-image"]');
  await expect(fluxOption).toBeDisabled();
  await expect(fluxOption).toContainText("requires a reference image");

  await page
    .getByLabel("Upload reference image")
    .setInputFiles({
      name: "flux31-reference.png",
      mimeType: "image/png",
      buffer: makePng(96, 128),
    });
  await expect(page.locator(".generation-reference")).toContainText(
    "flux31-reference.png",
  );
  await page.getByLabel("Scene").fill("Cloud FLUX 3.1 fixture reference edit");
  await expect(fluxOption).toBeEnabled();
  await modelSelect.selectOption("flux-3.1-image");
  await expect(page.getByLabel("Seed")).toHaveCount(0);
  await expect(page.getByLabel("Steps")).toHaveCount(0);
  await expect(page.getByText(/no seed or steps controls/)).toBeVisible();
  await expect(page.getByText(/no seed, steps or guidance controls/).first()).toBeVisible();

  await page.getByLabel("Width").fill("1000");
  await page.getByLabel("Height").fill("1300");
  await expect(page.locator(".cloud-estimate")).toContainText(
    "4.2 BFL credits",
  );
  await expect(page.locator(".cloud-estimate")).toContainText("USD 0.0420");
  await expect(page.locator(".cloud-estimate")).toContainText(
    "output tier 1.5K",
  );

  await page.getByRole("button", { name: "Generate", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Authorize the estimated cloud cost",
  );
  await page
    .getByLabel("Authorize cloud reference image transfer")
    .check();
  await page.getByLabel("Authorize estimated cloud cost").check();
  await page.getByLabel("Max authorized USD").fill("0.042");
  await page.getByRole("button", { name: "Generate", exact: true }).click();

  await expect(page).toHaveURL(/view=Studio/, { timeout: 20000 });
  const inspector = page.locator(".inspector");
  await expect(inspector).toContainText("flux-3.1-image", {
    timeout: 20000,
  });
  await expect(inspector).toContainText(
    "None (no seed, steps or guidance sent)",
  );
  await expect(inspector).toContainText("Measured · 2.5 credits · USD 0.0250");
  await expect(inspector).toContainText("req-cloud31-test-1000-1300");

  const jobs = await (await page.request.get(`${CLOUD}/api/v1/jobs`)).json();
  const latest = jobs[0];
  expect(latest.status).toBe("succeeded");
  expect(latest.summary.model).toBe("flux-3.1-image");
  expect(latest.summary.seed).toBeNull();
  expect(latest.summary.steps).toBeNull();
  expect(latest.cost.estimated_credits).toBe(4.2);
  expect(latest.cost.estimated_usd).toBe(0.042);
  expect(latest.cost.actual_provider_credits).toBe(2.5);
  expect(latest.cost.actual_cost_usd).toBe(0.025);
  expect(latest.cost.reference_transfer_acknowledged).toBe(true);
  expect(latest.cost.provider_request_id).toBe(
    "req-cloud31-test-1000-1300",
  );
  expect(JSON.stringify(jobs)).not.toContain("fixture-cloud-test-key");
});

test("FLUX 3.1 Quality collection planning, generation and Review integration", async ({
  page,
}) => {
  await waitCloudReady(page);
  await page.goto(`${CLOUD}/#view=Create`);
  await expect(
    page.getByRole("heading", { name: "Photography collection" }),
  ).toBeVisible();
  await page
    .getByLabel("Upload product reference")
    .setInputFiles({
      name: "collection-flux31.png",
      mimeType: "image/png",
      buffer: makePng(96, 128),
    });
  await expect(page.locator(".reference-card")).toContainText(
    "collection-flux31.png",
  );
  await page.getByRole("button", { name: /Continue to scene/ }).click();
  await page.getByRole("button", { name: /Continue to methods/ }).click();
  await page.getByRole("checkbox", { name: "Creative · BFL FLUX 3.1 Quality" }).check();
  await expect(page.locator(".method-card.selected")).toContainText(
    "No seed controls",
  );
  await expect(page.locator(".method-card.selected")).toContainText(
    "No steps controls",
  );
  const advanced = page.locator(".collection-advanced");
  await advanced.locator("summary").click();
  await page.getByLabel("Advanced width").fill("1000");
  await page.getByLabel("Advanced height").fill("1300");
  await advanced.locator("summary").click();
  await page.getByRole("button", { name: /Continue to plan/ }).click();
  await expect(
    page.getByRole("heading", { name: "Plan", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".plan-summary-grid")).toContainText(
    "USD 0.0420",
  );
  await expect(page.getByTestId("collection-plan")).toContainText(
    "Creative · BFL FLUX 3.1 Quality",
  );
  await expect(page.getByTestId("collection-plan")).toContainText(
    "flux-3.1-image",
  );
  await expect(page.getByTestId("collection-plan")).not.toContainText("Seed");
  await expect(page.locator(".cloud-auth-panel")).toContainText(
    "4.20 BFL credits · USD 0.0420",
  );
  await expect(page.locator(".cloud-auth-panel")).toContainText(
    "transmit the selected product reference image",
  );
  await page.getByRole("button", { name: "Generate collection" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Authorize the estimated cloud cost",
  );
  await page
    .getByLabel("Authorize product reference transfer to BFL")
    .check();
  await page
    .getByLabel("Authorize estimated collection cloud cost")
    .check();
  await page.getByLabel("Max authorized collection USD").fill("0.042");
  await page.getByRole("button", { name: "Generate collection" }).click();
  await expect(page).toHaveURL(/view=Collections&collection=/);
  await expect
    .poll(
      async () => page.locator(".collection-candidate-image .photo-img").count(),
      { timeout: 25000 },
    )
    .toBe(1);
  await expect(page.locator(".collection-review-pane")).toContainText(
    "flux-3.1-image",
  );
  await expect(page.locator(".collection-review-pane")).toContainText(
    "No seed/steps controls (not sent)",
  );
  await expect(page.locator(".collection-review-pane")).toContainText(
    "req-cloud31-test-1000-1300",
  );
  await expect(page.locator(".collection-review-pane")).not.toContainText(
    "fixture-cloud-test-key",
  );

  await page
    .locator(".appbar nav")
    .getByRole("button", { name: "Review", exact: true })
    .click();
  await expect(page.locator(".review-page")).toBeVisible();
  await page.waitForFunction(() => {
    const imgs = Array.from(
      document.querySelectorAll(".review-compare-pane img"),
    );
    return (
      imgs.length >= 2 &&
      imgs.every(
        (img) => (img as HTMLImageElement).complete && (img as HTMLImageElement).naturalWidth > 0,
      )
    );
  });
  await expect(page.locator(".review-glance-grid")).toContainText(
    "None (not sent)",
  );
  await page.locator(".review-provenance summary").click();
  await expect(page.locator(".review-provenance")).toContainText(
    "FLUX 3.1 Image Quality",
  );
  await expect(page.locator(".review-provenance")).toContainText(
    "req-cloud31-test-1000-1300",
  );
  await expect(page.locator(".review-provenance")).toContainText(
    "Explicit scene-only",
  );
});
