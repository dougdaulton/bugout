import { expect, test, type Page } from "@playwright/test";

// Signs in with the demo admin and waits for the map to settle.
async function enterAsAdmin(page: Page) {
  await page.goto("/login");
  await page.getByRole("button", { name: "Enter as Admin" }).click();
  await expect(page).toHaveURL(/\/map$/);
  await expect(page.getByRole("region", { name: /Map of evacuation zones/ })).toBeVisible();
}

const banner = (page: Page) => page.getByRole("status").filter({ hasText: "HOME" });

test("signed-out visitors land on the login page", async ({ page }) => {
  await page.goto("/map");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("button", { name: "Enter as Admin" })).toBeVisible();
});

test("demo admin sees the made-up fire put home at Level 2", async ({ page }) => {
  await enterAsAdmin(page);
  await expect(banner(page)).toContainText("LEVEL 2", { timeout: 20_000 });
  await expect(page.getByRole("note")).toContainText("DEMO");
  await page.screenshot({ path: "test-results/screenshots/map-level-2.png" });
});

test("an evacuation data outage reads as unknown, never as safe", async ({ page }) => {
  await page.route("**/api/v1/landmarks/status", (route) =>
    route.fulfill({ status: 502, contentType: "application/json", body: "{}" })
  );
  await enterAsAdmin(page);
  await expect(banner(page)).toContainText("STATUS UNKNOWN", { timeout: 20_000 });
  await expect(banner(page)).toContainText("Don't read this as safe");
  await expect(banner(page)).not.toContainText("No active evacuation order");
  await page.screenshot({ path: "test-results/screenshots/map-status-unknown.png" });
});

test("adding a place by tapping the map lists it with a status", async ({ page }) => {
  await enterAsAdmin(page);
  const name = `Smoke test ${Date.now()}`;
  await page.getByRole("button", { name: "+ Tap map" }).click();
  // The map opens centred on the demo admin's home, so a click in the middle
  // lands on the home marker, not the map. Tap open ground to the south-west,
  // clear of the demo places, the demo fire and the side panel.
  const map = page.getByRole("region", { name: /Map of evacuation zones/ });
  const box = await map.boundingBox();
  if (!box) throw new Error("map has no size");
  await map.click({ position: { x: box.width * 0.2, y: box.height * 0.65 } });
  await page.getByPlaceholder("Name (e.g. Home, Rally 1)").fill(name);
  await page.getByRole("combobox", { name: "Kind of place" }).selectOption("rally");
  await page.getByRole("button", { name: "Save" }).click();

  const row = page.getByRole("listitem").filter({ hasText: name });
  await expect(row).toBeVisible();
  await expect(row).not.toContainText("Checking…", { timeout: 20_000 });

  await page.getByRole("button", { name: `Delete ${name}` }).click();
  await expect(row).toHaveCount(0);
});

test("the sign-in link page doesn't sign in until its button is pressed", async ({ page }) => {
  await page.goto("/auth/verify?token=not-a-real-token");
  await expect(page.getByRole("button", { name: "Sign in to Bugout" })).toBeVisible();
  await expect(page).toHaveURL(/\/auth\/verify\?token=/);
  await page.getByRole("button", { name: "Sign in to Bugout" }).click();
  await expect(page.getByText("expired or was already used")).toBeVisible();
  await page.goto("/map");
  await expect(page).toHaveURL(/\/login$/); // still signed out
});
