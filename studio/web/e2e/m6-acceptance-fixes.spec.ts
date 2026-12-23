import { test, expect, type Page } from "@playwright/test";
import { deflateSync } from "node:zlib";

const CLOUD = "http://127.0.0.1:8792";
const MAIN = "http://127.0.0.1:8791";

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
      row[3 + x * 3] = 140;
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

const PNG_BASE64 = makePng().toString("base64");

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

async function openCreate(page: Page, base = CLOUD) {
  await page.goto(`${base}/#view=Create`);
  await expect(
    page.getByRole("heading", { name: "Photography collection" }),
  ).toBeVisible();
}

async function uploadReferencePicker(
  page: Page,
  name = "fixture-reference.png",
) {
  await page.getByLabel("Upload product reference").setInputFiles({
    name,
    mimeType: "image/png",
    buffer: makePng(),
  });
  await expect(page.locator(".reference-card")).toContainText(name);
}

async function dispatchFileDrag(
  page: Page,
  selector: string,
  files: { name: string; type: string; base64: string }[],
  includeDrop = true,
) {
  await page.evaluate(
    ({ selector, files, includeDrop }) => {
      const target = document.querySelector(selector);
      if (!target) throw new Error(`drop target not found: ${selector}`);
      const dt = new DataTransfer();
      for (const file of files) {
        const binary = atob(file.base64);
        const bytes = new Uint8Array(binary.length);
        for (let i = 0; i < binary.length; i += 1) {
          bytes[i] = binary.charCodeAt(i);
        }
        dt.items.add(new File([bytes], file.name, { type: file.type }));
      }
      target.dispatchEvent(
        new DragEvent("dragenter", {
          bubbles: true,
          cancelable: true,
          dataTransfer: dt,
        }),
      );
      target.dispatchEvent(
        new DragEvent("dragover", {
          bubbles: true,
          cancelable: true,
          dataTransfer: dt,
        }),
      );
      if (includeDrop) {
        target.dispatchEvent(
          new DragEvent("drop", {
            bubbles: true,
            cancelable: true,
            dataTransfer: dt,
          }),
        );
      }
    },
    { selector, files, includeDrop },
  );
}

test("editable V3.1 scene prompts initialize by default, persist across steps and reset while V2 history stays intact", async ({
  page,
}) => {
  const scenesResponse = await page.request.get(`${CLOUD}/api/v1/scenes`);
  const scenes = await scenesResponse.json();
  const quiet = scenes.find(
    (scene: { id: string }) =>
      scene.id === "quiet-craft-natural-canvas-v3-1",
  );
  const quietV2 = scenes.find(
    (scene: { id: string }) =>
      scene.id === "quiet-craft-natural-canvas-v2",
  );
  await openCreate(page);
  await uploadReferencePicker(page);
  await page.getByRole("button", { name: /Continue to scene/ }).click();
  await expect(
    page.getByRole("button", { name: /Quiet Craft — Natural Canvas V3\.1/ }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".scene-detail")).toContainText(
    "Creative shadow direction",
  );
  await expect(page.locator(".scene-detail")).toContainText(
    "not a verified V3.1 output",
  );
  await expect(page.locator(".scene-prompt-status")).toContainText(
    "Using preset prompt",
  );
  await page.getByRole("button", { name: "Edit prompt" }).click();
  const creativeField = page.getByLabel("Creative / style-consistent prompt");
  const sceneOnlyField = page.getByLabel("Hybrid scene-only prompt");
  await expect(creativeField).toHaveValue(quiet.compiled_prompt);
  await expect(sceneOnlyField).toHaveValue(quiet.scene_only_compiled_prompt);
  await expect(page.locator(".scene-prompt-status")).toContainText(
    "Using preset prompt",
  );

  const editedCreative = `${quiet.compiled_prompt} Fixture collection-only edit.`;
  await creativeField.fill(editedCreative);
  await expect(page.locator(".scene-prompt-status")).toContainText(
    "Prompt edited for this collection",
  );
  await expect(page.locator(".prompt-modified-tag")).toContainText("Modified");

  // Navigating workflow steps and presets preserves the draft for this collection.
  await page.getByRole("button", { name: /Continue to methods/ }).click();
  await page.locator(".create-steps button").nth(1).click();
  await expect(creativeField).toHaveValue(editedCreative);
  await page.getByRole("button", { name: /Quiet Gallery/ }).click();
  await expect(creativeField).toHaveValue(scenes.find((s: { id: string }) => s.id === "quiet-gallery").compiled_prompt);
  await page
    .getByRole("button", { name: /Quiet Craft — Natural Canvas V2/ })
    .click();
  await expect(creativeField).toHaveValue(quietV2.compiled_prompt);
  await page
    .getByRole("button", { name: /Quiet Craft — Natural Canvas V3\.1/ })
    .click();
  await expect(creativeField).toHaveValue(editedCreative);

  // Scene-locked note clearly explains prompt edits do not modify the locked artifact.
  await page.locator(".scene-mode-card").filter({ hasText: "Scene-locked" }).click();
  await expect(page.locator("#scene-prompt-editor")).toContainText(
    "does not modify or regenerate that background",
  );
  await page.locator(".scene-mode-card").filter({ hasText: "Style-consistent" }).click();
  await expect(creativeField).toHaveValue(editedCreative);

  // Reset to preset restores both original prompts without touching global presets.
  await page.getByRole("button", { name: "Reset to preset" }).click();
  await expect(creativeField).toHaveValue(quiet.compiled_prompt);
  await expect(sceneOnlyField).toHaveValue(quiet.scene_only_compiled_prompt);
  await expect(page.locator(".scene-prompt-status")).toContainText(
    "Using preset prompt",
  );
  const afterScenes = await (
    await page.request.get(`${CLOUD}/api/v1/scenes`)
  ).json();
  expect(
    afterScenes.find(
      (scene: { id: string }) =>
        scene.id === "quiet-craft-natural-canvas-v3-1",
    ).compiled_prompt,
  ).toBe(quiet.compiled_prompt);
  expect(
    afterScenes.find(
      (scene: { id: string }) =>
        scene.id === "quiet-craft-natural-canvas-v2",
    ).compiled_prompt,
  ).toBe(quietV2.compiled_prompt);
});

test("edited Creative and Hybrid prompts persist into immutable plan and generated candidates", async ({
  page,
}) => {
  const scenes = await (await page.request.get(`${CLOUD}/api/v1/scenes`)).json();
  const quiet = scenes.find(
    (scene: { id: string }) =>
      scene.id === "quiet-craft-natural-canvas-v3-1",
  );
  await openCreate(page);
  await page.getByLabel("Collection name").fill("Fixture prompt override plan");
  await uploadReferencePicker(page);
  await page.getByRole("button", { name: /Continue to scene/ }).click();
  await page.getByRole("button", { name: "Edit prompt" }).click();
  const editedCreative = `${quiet.compiled_prompt} Browser creative override fixture.`;
  const editedSceneOnly = `${quiet.scene_only_compiled_prompt} Browser empty-set override fixture.`;
  await page.getByLabel("Creative / style-consistent prompt").fill(editedCreative);
  await page.getByLabel("Hybrid scene-only prompt").fill(editedSceneOnly);
  await expect(page.locator(".scene-prompt-status")).toContainText(
    "Prompt edited for this collection",
  );
  await page.getByRole("button", { name: /Continue to methods/ }).click();

  // Creative tab: select local, increase candidate count to 2.
  await expect(page.getByRole("tab", { name: /Creative/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.getByLabel("Creative · MFLUX Local").check();
  await page
    .getByRole("button", {
      name: "Increase candidates for Creative · MFLUX Local",
    })
    .click();
  await expect(
    page.getByLabel("Candidate count for Creative · MFLUX Local"),
  ).toHaveValue("2");
  await expect(page.getByRole("tab", { name: /Creative/ })).toContainText(
    "1 selected",
  );

  // Switch to Hybrid tab; Creative selections and counts remain intact.
  await page.getByRole("tab", { name: /Hybrid/ }).click();
  await expect(page.getByRole("tab", { name: /Hybrid/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.getByRole("tab", { name: /Creative/ })).toContainText(
    "1 selected",
  );
  await page.getByLabel("Hybrid · MFLUX Local scene").check();
  await expect(page.locator(".method-selection-summary")).toContainText(
    "2 methods selected · 3 candidates",
  );
  await expect(page.locator(".method-selection-chips")).toContainText(
    "FLUX Klein — Local × 2",
  );
  await expect(page.locator(".method-selection-chips")).toContainText(
    "FLUX Klein — Local scene generation × 1",
  );
  await page.getByRole("tab", { name: /Creative/ }).click();
  await expect(page.getByRole("checkbox", { name: "Creative · MFLUX Local", exact: true })).toBeChecked();
  await expect(
    page.getByLabel("Candidate count for Creative · MFLUX Local"),
  ).toHaveValue("2");
  await page.getByRole("tab", { name: /Hybrid/ }).click();
  await expect(page.getByRole("checkbox", { name: "Hybrid · MFLUX Local scene", exact: true })).toBeChecked();

  // Advanced parameters remain collapsed by default, then set fixture-fast dimensions.
  const advanced = page.locator(".collection-advanced");
  await expect(advanced).not.toHaveAttribute("open", "");
  await advanced.locator("summary").click();
  await page.getByLabel("Advanced steps").fill("2");
  await page.getByLabel("Advanced width").fill("128");
  await page.getByLabel("Advanced height").fill("160");
  await advanced.locator("summary").click();
  await page.getByRole("button", { name: /Continue to plan/ }).click();
  await expect(page.locator(".plan-warnings")).toContainText(
    "Per-collection scene prompt edited (Creative and Hybrid scene-only)",
  );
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
  const collection = await (
    await page.request.get(`${CLOUD}/api/v1/collections/${collectionId}`)
  ).json();
  expect(collection.plan.scene.id).toBe(
    "quiet-craft-natural-canvas-v3-1",
  );
  expect(collection.plan.scene.version).toBe("3.1");
  expect(collection.plan.scene.prompt_source).toBe("preset_edited");
  expect(collection.plan.scene.creative_prompt_modified).toBe(true);
  expect(collection.plan.scene.scene_only_prompt_modified).toBe(true);
  expect(collection.plan.scene.compiled_prompt).toBe(editedCreative);
  expect(collection.plan.scene.original_compiled_prompt).toBe(
    quiet.compiled_prompt,
  );
  expect(collection.plan.scene.scene_only_compiled_prompt).toBe(
    editedSceneOnly,
  );
  expect(collection.plan.scene.original_scene_only_compiled_prompt).toBe(
    quiet.scene_only_compiled_prompt,
  );
  expect(collection.candidates).toHaveLength(3);
  expect(
    collection.candidates.filter(
      (candidate: { method_id: string }) => candidate.method_id === "creative_local",
    ),
  ).toHaveLength(2);
  expect(
    collection.candidates.filter(
      (candidate: { method_id: string }) => candidate.method_id === "hybrid_local",
    ),
  ).toHaveLength(1);
});

test("reference drag-and-drop upload supports valid single file, rejects invalid/multiple without losing upload, and picker remains", async ({
  page,
}) => {
  await openCreate(page);
  await dispatchFileDrag(
    page,
    ".reference-dropzone",
    [{ name: "dropped-reference.png", type: "image/png", base64: PNG_BASE64 }],
    false,
  );
  await expect(page.locator(".reference-dropzone")).toContainText(
    "Drop image to upload reference",
  );
  await dispatchFileDrag(page, ".reference-dropzone", [
    { name: "dropped-reference.png", type: "image/png", base64: PNG_BASE64 },
  ]);
  await expect(page.locator(".reference-card")).toContainText(
    "dropped-reference.png",
  );
  await expect(page.locator(".reference-upload-status")).toContainText(
    "original preserved",
  );
  await expect(page.locator(".reference-card")).toContainText("Working reference");

  // Invalid dropped file shows actionable error and preserves existing upload.
  await dispatchFileDrag(page, ".reference-drop-area", [
    {
      name: "not-an-image.txt",
      type: "text/plain",
      base64: Buffer.from("not an image").toString("base64"),
    },
  ]);
  await expect(page.getByRole("alert")).toContainText(
    /cannot be decoded|not supported|not a supported image|PNG, JPEG or WebP/i,
  );
  await expect(page.locator(".reference-card")).toContainText(
    "dropped-reference.png",
  );

  // Multiple files are rejected cleanly in the single-reference collection flow.
  await dispatchFileDrag(page, ".reference-drop-area", [
    { name: "second-a.png", type: "image/png", base64: PNG_BASE64 },
    { name: "second-b.png", type: "image/png", base64: PNG_BASE64 },
  ]);
  await expect(page.getByRole("alert")).toContainText(
    "accepts one product reference",
  );
  await expect(page.locator(".reference-card")).toContainText(
    "dropped-reference.png",
  );

  // Existing file picker/replacement remains functional.
  await page.getByLabel("Upload product reference").setInputFiles({
    name: "picker-replacement.png",
    mimeType: "image/png",
    buffer: makePng(),
  });
  await expect(page.locator(".reference-card")).toContainText(
    "picker-replacement.png",
  );
});

test("New Generation multiple reference drag-and-drop preserves ordering and existing uploads on invalid drop", async ({
  page,
}) => {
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
  await dispatchFileDrag(page, ".generation-reference-drop-area", [
    { name: "ordered-1.png", type: "image/png", base64: PNG_BASE64 },
    { name: "ordered-2.png", type: "image/png", base64: PNG_BASE64 },
  ]);
  await expect(page.locator(".generation-reference")).toHaveCount(2, {
    timeout: 15000,
  });
  await expect(page.locator(".generation-reference").nth(0)).toContainText(
    "ordered-1.png",
  );
  await expect(page.locator(".generation-reference").nth(1)).toContainText(
    "ordered-2.png",
  );
  await expect(page.locator(".generation-reference-drop-area")).toContainText(
    "original bytes preserved",
  );
  await dispatchFileDrag(page, ".generation-reference-drop-area", [
    {
      name: "bad.txt",
      type: "text/plain",
      base64: Buffer.from("bad").toString("base64"),
    },
  ]);
  await expect(page.getByRole("alert")).toContainText(
    /cannot be decoded|not supported|not a supported image|PNG, JPEG or WebP/i,
  );
  await expect(page.locator(".generation-reference")).toHaveCount(2);
  await expect(page.getByLabel("Upload reference image")).toBeAttached();
});

test("Models & methods tabs preserve selection counts, cloud estimates and technical details without execution", async ({
  page,
}) => {
  const jobsBefore = await (
    await page.request.get(`${CLOUD}/api/v1/jobs`)
  ).json();
  await openCreate(page);
  await uploadReferencePicker(page);
  await page.getByRole("button", { name: /Continue to scene/ }).click();
  await page.getByRole("button", { name: /Continue to methods/ }).click();

  await expect(page.getByRole("tab", { name: /Creative/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.locator(".method-tab-explanation")).toHaveCount(1);
  await expect(page.locator(".model-row").filter({ hasText: "FLUX Klein — Local" })).toBeVisible();
  await expect(page.locator(".model-row").filter({ hasText: "FLUX Klein — Cloud" })).toBeVisible();
  const fluxRow = page.locator(".model-row").filter({ hasText: "FLUX 3.1 Quality — Cloud" });
  await expect(fluxRow).toContainText("Cloud");
  await expect(fluxRow).toContainText("USD 0.0300");
  await expect(fluxRow.locator(".method-technical-details")).not.toHaveAttribute(
    "open",
    "",
  );
  await fluxRow.locator(".method-technical-details summary").click();
  await expect(fluxRow.locator(".method-technical-details")).toContainText(
    "flux-3.1-image",
  );
  await fluxRow.locator(".method-technical-details summary").click();

  // Select local Creative and cloud FLUX 3.1; check plan preview estimate and auth, no job.
  await page.getByLabel("Creative · MFLUX Local").check();
  await page.getByLabel("Creative · BFL FLUX 3.1 Quality").check();
  await expect(page.locator(".method-selection-summary")).toContainText(
    "2 methods selected · 2 candidates",
  );
  await expect(page.locator(".cloud-auth-panel")).toContainText("USD 0.0300");
  await page.getByRole("tab", { name: /Hybrid/ }).click();
  await expect(page.getByRole("tab", { name: /Creative/ })).toContainText(
    "2 selected",
  );
  await page.getByRole("tab", { name: /Creative/ }).click();
  await expect(page.getByRole("checkbox", { name: "Creative · MFLUX Local", exact: true })).toBeChecked();
  await expect(
    page.getByRole("checkbox", { name: "Creative · BFL FLUX 3.1 Quality", exact: true }),
  ).toBeChecked();
  await page.getByRole("button", { name: /Continue to plan/ }).click();
  await expect(page.getByRole("heading", { name: "Plan", exact: true })).toBeVisible();
  await expect(page.locator(".cloud-auth-panel")).toContainText("USD 0.0300");
  await expect(page.locator(".cloud-auth-panel")).toContainText(
    "transmit the selected product reference image",
  );
  const jobsAfter = await (
    await page.request.get(`${CLOUD}/api/v1/jobs`)
  ).json();
  expect(jobsAfter.length).toBe(jobsBefore.length);
});

test("scene-locked methods expose deterministic Fidelity/Hybrid without generative model", async ({
  page,
}) => {
  await openCreate(page);
  await uploadReferencePicker(page, "locked-fix-reference.png");
  await page.getByRole("button", { name: /Continue to scene/ }).click();
  await page.locator(".scene-mode-card").filter({ hasText: "Scene-locked" }).click();
  await page.getByLabel("Upload scene background").setInputFiles({
    name: "locked-fix-background.png",
    mimeType: "image/png",
    buffer: makePng(),
  });
  await expect(page.locator(".background-selected")).toContainText(
    "locked-fix-background.png",
  );
  await page.getByRole("button", { name: /Continue to methods/ }).click();
  await expect(page.getByRole("tab", { name: /Hybrid/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.locator(".method-panel")).toContainText(
    "no generative model is required",
  );
  const fidelityRow = page.locator(".model-row").filter({
    hasText: "Fidelity — Locked background",
  });
  const hybridRow = page.locator(".model-row").filter({
    hasText: "Hybrid — Locked background",
  });
  await expect(fidelityRow).toContainText("Deterministic");
  await expect(hybridRow).toContainText("Deterministic");
  await expect(hybridRow).toContainText("no generative model");
  await expect(page.getByRole("checkbox", { name: "Fidelity · Locked background", exact: true })).toBeEnabled();
  await expect(page.getByRole("checkbox", { name: "Hybrid · Locked background", exact: true })).toBeEnabled();
  await page.getByRole("tab", { name: /Creative/ }).click();
  await expect(page.locator(".method-panel")).toContainText(
    "No Creative methods are compatible with this scene mode",
  );
  await page.getByRole("tab", { name: /Hybrid/ }).click();
  await page.getByLabel("Hybrid · Locked background").check();
  await page.getByRole("button", { name: /Continue to plan/ }).click();
  await expect(page.getByRole("heading", { name: "Plan", exact: true })).toBeVisible();
  await expect(page.getByTestId("collection-plan")).toContainText(
    "Hybrid · Locked background",
  );
});

test("cloud-disabled server shows one concise notice and unavailable cloud options stay disabled", async ({
  page,
}) => {
  await openCreate(page, MAIN);
  await uploadReferencePicker(page, "cloud-disabled-reference.png");
  await page.getByRole("button", { name: /Continue to scene/ }).click();
  await page.getByRole("button", { name: /Continue to methods/ }).click();
  const notices = page.locator(".method-runtime-notice");
  await expect(notices).toHaveCount(1);
  await expect(notices).toContainText("Cloud inference is disabled by default");
  await expect(notices).toContainText("OBJECTLOOM_STUDIO_ALLOW_CLOUD=1");
  const cloudRow = page.locator(".model-row").filter({
    hasText: "FLUX Klein — Cloud",
  });
  await expect(cloudRow).toContainText("Unavailable");
  await expect(page.getByRole("checkbox", { name: "Creative · BFL Cloud", exact: true })).toBeDisabled();
  await cloudRow.locator(".method-availability-details summary").click();
  await expect(cloudRow.locator(".method-availability-details")).toContainText(
    "disabled by default",
  );
  await expect(page.getByRole("checkbox", { name: "Creative · MFLUX Local", exact: true })).toBeEnabled();
});
