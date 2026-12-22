import { test, expect, type Page } from "@playwright/test";

const CLOUD = "http://127.0.0.1:8792";

// TEST FIXTURE IMAGE ONLY — synthetic PNG.
const REFERENCE_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAIAAABMXPacAAACyElEQVR42u2dPU4kQQyFB2sizrERByAg4CSIExBvREhEzAkQJyHgFJyDCCGClRYCGI3crvJz+XsRATPt8lfP9TPd1SdnF+c7lCcjBQAAAAIAABAAAIAAAAAEAAAgAAAAAQAAaLz2tcK9v7o45t/+Pr3gAAQAACAAAAABAAAIAKo60b8x6+H68v/fbx/vx3zk1L4WmDePzwDYmvctAMRJyAH4Me8hADRJCAE4nPpAAFIYJAAck/pwACIYrFD217t6sgMcjQ93QLoVrG3XE4nHyH5uVLNL0MZGjitBWeXI6Pi5cRrZz43WyH5uzOyGNlgJV+z+0wbk4QBGZP/u9de50O2ffS0GYwEEZv9A0ifAGMegwJ1xjtR//+AIT9RwwPbu7079CDcMMoF1yH7Itw2aSuxXqjkVK5Kpdf9B2Q/5/hEmsA59P+UqaQDc3WRmXtzXCjeBter7gj5gL2gtAD6HZnVG33Vjq5A1LD5ShYgStFAJcnhTYSR0xBBYhXBA41mQzoIoMRIcsIoDSv/umNheHNB1DJDaEUuMBwewFwQABAAAIAAAAAEAANOkdn9OVjw4YBUHiB9KslO9Zx0HNB6EdYaBxEhwwEIOcJRFBRM4Yggc8HBA+4VYrgnSLWgKk7OsLPiuGzvhpgSxF5RkApFJsOksEWdmxH2t8AW/NdwRk9oHNLV9ktHZ2fL9I/a7FB9T/Zej8Bt1NB+ZN9nNwth8yT4pX+Cwjo1WCAHZ+rAOd0USP6aD84IanBfEiVkS64C6v1ZOiJy9oB57QRVNMCdmW6w95aK1JVtVKM6c9wfIzovmdxFr0k7ZqKxVawXjyX+JT3o5yu0K1rbriRix2HvE1quBxd6kt97wU+xdkutNvYq9TXW91V8BAA4YhbY9igHYsRuKAAAABAAAIAAAAAEAAAgAAEAAAAACAAAQAACAAAAABAAAIACU0CeVfg55nQnR6gAAAABJRU5ErkJggg==",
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

async function waitCloudReady(page: Page) {
  await expect
    .poll(
      async () => {
        const response = await page.request.get(
          `${CLOUD}/api/v1/capabilities`,
        );
        return response.ok();
      },
      { timeout: 20000 },
    )
    .toBe(true);
}

test("controlled cloud execution: disclosure, cost authorization, provenance", async ({
  page,
}) => {
  await waitCloudReady(page);
  await page.goto(`${CLOUD}/`);
  await openLabWorkspace(page, "New Generation");
  await expect(
    page.getByRole("heading", { name: "New Generation" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Generate", exact: true }),
  ).toBeEnabled({ timeout: 15000 });

  await page
    .getByLabel("Upload reference image")
    .setInputFiles({
      name: "cloud-reference.png",
      mimeType: "image/png",
      buffer: REFERENCE_PNG,
    });
  await expect(page.locator(".generation-reference")).toContainText(
    "cloud-reference.png",
  );
  await page.getByLabel("Scene").fill("Cloud fixture studio scene");
  const advanced = page.getByTestId("advanced-parameters");
  await advanced.locator("summary").click();
  const backend = page.getByLabel("Backend");
  await expect(backend.locator('option[value="cloud"]')).toBeEnabled();
  await backend.selectOption("cloud");

  await expect(page.getByText("Cloud execution & cost authorization")).toBeVisible();
  await expect(page.locator(".cloud-estimate")).toContainText(
    "0.9 BFL credits",
  );
  await expect(page.locator(".cloud-estimate")).toContainText("USD 0.0090");
  await expect(page.locator(".cloud-disclosure")).toContainText(
    "transmits the selected reference image(s) to Black Forest Labs (BFL)",
  );
  await expect(advanced.locator("summary")).toBeVisible();

  // Client-side guard: explicit cost and reference-transfer acknowledgements.
  await page.getByRole("button", { name: "Generate", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Authorize the estimated cloud cost",
  );
  await page.getByLabel("Authorize cloud reference image transfer").check();
  await page.getByRole("button", { name: "Generate", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Authorize the estimated cloud cost",
  );
  await page.getByLabel("Authorize estimated cloud cost").check();
  await page.getByLabel("Max authorized USD").fill("0.01");
  await page.getByRole("button", { name: "Generate", exact: true }).click();

  await expect(page).toHaveURL(/view=Studio/, { timeout: 20000 });
  await expect(
    page.getByRole("heading", { name: "Reference edit · BFL Cloud" }),
  ).toBeVisible({ timeout: 20000 });
  const output = page.locator('.image-plane img[alt="Output"]');
  await expect(output).toBeVisible();
  await expect
    .poll(() => output.evaluate((el: HTMLImageElement) => el.naturalWidth))
    .toBeGreaterThan(0);
  const inspector = page.locator(".inspector");
  await expect(inspector).toContainText("BFL Cloud");
  await expect(inspector).toContainText("Measured · 0.8 credits · USD 0.0080");
  await expect(inspector).toContainText("req-cloud-test-42");

  const jobs = await (
    await page.request.get(`${CLOUD}/api/v1/jobs`)
  ).json();
  const latest = jobs[0];
  expect(latest.status).toBe("succeeded");
  expect(latest.summary.backend).toBe("cloud");
  expect(latest.cost.provider).toBe("bfl");
  expect(latest.cost.status).toBe("measured");
  expect(latest.cost.estimated_credits).toBe(0.9);
  expect(latest.cost.estimated_usd).toBe(0.009);
  expect(latest.cost.actual_provider_credits).toBe(0.8);
  expect(latest.cost.actual_cost_usd).toBe(0.008);
  expect(latest.cost.max_authorized_usd).toBe(0.01);
  expect(latest.cost.reference_transfer_acknowledged).toBe(true);
  expect(latest.cost.provider_request_id).toBe("req-cloud-test-42");
  expect(latest.cost.provider_backend).toBe("bfl-api");
  expect(JSON.stringify(jobs)).not.toContain("fixture-cloud-test-key");

  // The per-job authorization is consumed and must be given again for a new job.
  await openLabWorkspace(page, "New Generation");
  await expect(
    page.getByRole("heading", { name: "New Generation" }),
  ).toBeVisible();
  await expect(page.getByLabel("Authorize estimated cloud cost")).not.toBeChecked();
});
