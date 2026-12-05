import { expect, test, type Page } from "@playwright/test";

// Signs in with the demo admin and waits for the map to settle.
async function enterAsAdmin(page: Page) {
  await page.goto("/login");
  await page.getByRole("button", { name: "Enter as Admin" }).click();
  await expect(page).toHaveURL(/\/map$/);
  await expect(page.getByRole("region", { name: /Map of evacuation zones/ })).toBeVisible();
}

const banner = (page: Page) => page.getByRole("status").filter({ hasText: "HOME" });

test("signed-out visitors browse the map without an account", async ({ page }) => {
  // A guest's map makes no personal calls: no landmarks, no status, no lookups.
  const personal: string[] = [];
  page.on("request", (req) => {
    if (/\/api\/v1\/(landmarks|geocode|route-danger)/.test(req.url())) personal.push(req.url());
  });
  await page.goto("/login");
  await page.getByRole("link", { name: "View the map without signing in" }).click();
  await expect(page).toHaveURL(/\/map$/);
  await expect(page.getByRole("region", { name: /Map of evacuation zones/ })).toBeVisible();
  // A demo site opens on the live layers and offers its made-up fire, labelled as such.
  await expect(page.getByRole("note")).toContainText("Demo site: live data", { timeout: 20_000 });
  await page.getByRole("button", { name: "Simulate a fire" }).click();
  await expect(page.getByRole("note")).toContainText("simulated fire, not a live alert");
  // No home to place it around: it is placed around the fixed public place.
  await expect(page.locator('[title="Safeway: the simulated fire is placed around here"]')).toBeVisible({
    timeout: 20_000,
  });
  await expect(page.getByText(/not an official alert/)).toBeVisible();
  // Where their own places would be, a prompt to sign in instead.
  await expect(page.getByRole("link", { name: "Sign in or create an account" })).toBeVisible();
  await expect(page.getByRole("button", { name: "+ Tap map" })).toHaveCount(0);
  await expect(banner(page)).toHaveCount(0);
  // No error line in the panel (Next's own route announcer is also role=alert).
  await expect(page.locator("aside").getByRole("alert")).toHaveCount(0);
  expect(personal).toEqual([]);
  await page.screenshot({ path: "test-results/screenshots/map-signed-out.png" });

  await page.getByRole("link", { name: "Sign in or create an account" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("button", { name: "Enter as Admin" })).toBeVisible();
});

test("signed-out visitors still can't open admin", async ({ page }) => {
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/login$/);
});

test("Simulate places the made-up fire around the demo admin's home", async ({ page }) => {
  await enterAsAdmin(page);
  await expect(banner(page)).not.toContainText("Checking", { timeout: 20_000 });
  await page.getByRole("button", { name: "Simulate a fire" }).click();
  await expect(banner(page)).toContainText("LEVEL 2", { timeout: 20_000 });
  await expect(page.getByRole("note")).toContainText("simulated fire, not a live alert");
  await expect(page.getByRole("button", { name: "Back to live data" })).toHaveAttribute(
    "aria-pressed",
    "true"
  );
  await page.screenshot({ path: "test-results/screenshots/map-level-2.png" });
});

test("Replay plays the August 2026 fire under its own label", async ({ page }) => {
  await enterAsAdmin(page);
  await expect(banner(page)).not.toContainText("Checking", { timeout: 20_000 });
  await page.getByRole("button", { name: "Replay Aug 2026" }).click();
  await expect(page.getByRole("note")).toContainText(
    "replay of the August 2026 fire using historical data, not a live alert"
  );
  await page.getByRole("button", { name: "Pause the replay" }).click();
  await expect(page.getByRole("button", { name: "Play the replay" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Back to live data" })).toHaveAttribute(
    "aria-pressed",
    "true"
  );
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
  // Still signed out: the map opens as a guest's, asking them to sign in.
  await expect(page.getByRole("link", { name: "Sign in or create an account" })).toBeVisible();
});
