/**
 * Accessibility gate for Bugout's screens, in the style of Sane's
 * core/frontend/e2e/a11y.spec.ts (tortu-community/sane, core/docs/ACCESSIBILITY.md).
 *
 * Every page below is scanned by axe-core with the WCAG 2.0 and 2.1 A and AA
 * rules, with the browser in the light and the dark color scheme, and any
 * violation fails the test. WCAG 2.1 AA is the gate. The run is in demo mode
 * (playwright.a11y.config.ts reuses the smoke tests' servers): fictional
 * data, demo logins and the made-up fire.
 *
 * There are no exceptions. If one is ever needed (a design call nobody has
 * made yet), scope it to one rule on one selector with `.exclude()` or
 * `.disableRules()` on that page only, with a comment saying why and who
 * owns the decision, and call it out in the pull request.
 */
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page, type TestInfo } from "@playwright/test";

const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
const THEMES = ["light", "dark"] as const;

/** Keeps the run hermetic: nothing leaves localhost (map tiles, for one). */
async function stayLocal(page: Page) {
  await page.route(/^https?:\/\/(?!localhost[:/]|127\.0\.0\.1[:/])/, (route) =>
    route.abort("blockedbyclient"),
  );
}

async function expectNoViolations(page: Page, testInfo: TestInfo, label: string) {
  await page.waitForLoadState("networkidle");
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  if (results.violations.length > 0) {
    await testInfo.attach(`axe-${label}.json`, {
      body: JSON.stringify(results.violations, null, 2),
      contentType: "application/json",
    });
  }
  const found = results.violations.map((v) => ({
    rule: v.id,
    impact: v.impact,
    help: v.help,
    nodes: v.nodes.map((n) => ({
      target: n.target.join(" "),
      summary: n.failureSummary,
    })),
  }));
  expect(found, `axe found WCAG A/AA violations on ${label}`).toEqual([]);
}

/** Signs in with the demo admin (the demo login button) and waits for the map. */
async function enterAsAdmin(page: Page) {
  await page.goto("/login");
  await page.getByRole("button", { name: "Enter as Admin" }).click();
  await expect(page).toHaveURL(/\/map$/);
  await expect(page.getByRole("region", { name: /Map of evacuation zones/ })).toBeVisible();
}

for (const theme of THEMES) {
  test.describe(`signed out, ${theme}`, () => {
    test.use({ colorScheme: theme });

    test.beforeEach(async ({ page }) => {
      await stayLocal(page);
    });

    test("login", async ({ page }, testInfo) => {
      await page.goto("/login");
      await expect(page.getByRole("heading", { name: "Bugout", level: 1 })).toBeVisible();
      await expect(page.getByRole("button", { name: "Enter as Admin" })).toBeVisible();
      await expectNoViolations(page, testInfo, `login-${theme}`);
    });

    test("login, a sign-in notice", async ({ page }, testInfo) => {
      await page.goto("/login?notice=oauth_invalid");
      await expect(page.getByText("Google sign-in expired")).toBeVisible();
      await expectNoViolations(page, testInfo, `login-notice-${theme}`);
    });

    test("map, browsing without an account", async ({ page }, testInfo) => {
      await page.goto("/map");
      await expect(page.getByRole("region", { name: /Map of evacuation zones/ })).toBeVisible();
      await expect(page.getByRole("link", { name: "Sign in or create an account" })).toBeVisible();
      await expect(page.getByRole("note")).toContainText("Demo", { timeout: 20_000 });
      await expectNoViolations(page, testInfo, `map-guest-${theme}`);
    });

    test("preparedness, without an account", async ({ page }, testInfo) => {
      await page.goto("/prepare");
      await expect(page.getByRole("heading", { name: "Preparedness", level: 1 })).toBeVisible();
      await expectNoViolations(page, testInfo, `prepare-guest-${theme}`);
    });

    test("sign-in link page", async ({ page }, testInfo) => {
      await page.goto("/auth/verify?token=not-a-real-token");
      await expect(page.getByRole("button", { name: "Sign in to Bugout" })).toBeVisible();
      await expectNoViolations(page, testInfo, `verify-${theme}`);
    });

    test("sign-in link page, an expired link", async ({ page }, testInfo) => {
      await page.goto("/auth/verify?token=not-a-real-token");
      await page.getByRole("button", { name: "Sign in to Bugout" }).click();
      await expect(page.getByText("expired or was already used")).toBeVisible();
      await expectNoViolations(page, testInfo, `verify-expired-${theme}`);
    });
  });

  test.describe(`signed in, ${theme}`, () => {
    test.use({ colorScheme: theme });

    test.beforeEach(async ({ page }) => {
      await stayLocal(page);
      await enterAsAdmin(page);
    });

    test("map, with the demo fire", async ({ page }, testInfo) => {
      // The map opens on live data; the made-up fire is one press away.
      await page.getByRole("button", { name: "Simulate a fire" }).click();
      const banner = page.getByRole("status").filter({ hasText: "HOME" });
      await expect(banner).toContainText("LEVEL 2", { timeout: 20_000 });
      await expectNoViolations(page, testInfo, `map-${theme}`);
    });

    test("map, adding a place", async ({ page }, testInfo) => {
      await page.getByRole("button", { name: "+ Tap map" }).click();
      const map = page.getByRole("region", { name: /Map of evacuation zones/ });
      const box = await map.boundingBox();
      if (!box) throw new Error("map has no size");
      // Open ground south-west of the demo places (see smoke.spec.ts).
      await map.click({ position: { x: box.width * 0.2, y: box.height * 0.65 } });
      await expect(page.getByPlaceholder("Name (e.g. Home, Rally 1)")).toBeVisible();
      await expectNoViolations(page, testInfo, `map-add-${theme}`);
    });

    test("preparedness", async ({ page }, testInfo) => {
      await page.goto("/prepare");
      await expect(page.getByRole("heading", { name: "Preparedness", level: 1 })).toBeVisible();
      await expectNoViolations(page, testInfo, `prepare-${theme}`);
    });

    test("admin, members", async ({ page }, testInfo) => {
      await page.goto("/admin");
      await expect(page.getByRole("heading", { name: "Admin · Members", level: 1 })).toBeVisible();
      await expectNoViolations(page, testInfo, `admin-${theme}`);
    });
  });
}
