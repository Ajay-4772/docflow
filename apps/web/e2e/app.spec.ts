import { expect, test } from "@playwright/test";

test.describe("DocuFlow Web E2E", () => {
  test("home page renders specimen toggle and fits without horizontal overflow", async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));

    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: /Invoice data you can audit and post to Tally/i }),
    ).toBeVisible();

    await page.getByRole("button", { name: "Tally XML" }).click();
    await expect(page.locator("pre")).toContainText("<VOUCHER");

    await page.getByRole("button", { name: "Fields" }).click();
    await expect(page.getByText("27AABCU9603R1ZM")).toBeVisible();

    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(hasOverflow).toBe(false);
    expect(errors).toEqual([]);
  });

  test("login and signup pages support password visibility toggle and redirect to dashboard", async ({
    page,
  }) => {
    await page.route("**/api/v1/auth/login", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ csrf_token: "test-csrf" }),
      });
    });
    await page.route("**/api/v1/documents/stats/summary", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          total_documents: 1,
          by_status: { APPROVED: 1 },
          approved_total_amount: "11800.00",
        }),
      });
    });
    await page.route("**/api/v1/usage/summary", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          billing_month: "2026-12",
          pages_used: 3,
          monthly_page_quota: 500,
          llm_cost_usd: "0.0021",
          llm_monthly_spend_cap_usd: "25.00",
          active_jobs: 0,
          max_concurrent_jobs: 5,
          llm_kill_switch: false,
          global_llm_kill_switch: false,
        }),
      });
    });
    await page.route("**/api/v1/documents?limit=8&offset=0", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          items: [
            {
              id: "11111111-1111-1111-1111-111111111111",
              original_filename: "acme-gst.pdf",
              status: "APPROVED",
              vendor_name: "Acme Traders",
              invoice_number: "INV-001",
              total_amount: "11800.00",
              currency: "INR",
              created_at: "2026-12-02T10:00:00Z",
            },
          ],
          total: 1,
        }),
      });
    });

    await page.goto("/login");
    const pwdInput = page.locator("#login-password");
    await expect(pwdInput).toHaveAttribute("type", "password");
    await page.getByRole("button", { name: "Show password" }).click();
    await expect(pwdInput).toHaveAttribute("type", "text");

    await page.fill("#login-email", "owner@acme.in");
    await page.fill("#login-password", "StrongPass!123");
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(page).toHaveURL(/\/dashboard$/);
    await expect(page.getByText("acme-gst.pdf")).toBeVisible();
    await expect(page.getByText("INR 11,800")).toBeVisible();
  });

  test("signup page creates workspace and redirects to dashboard", async ({ page }) => {
    await page.route("**/api/v1/auth/signup", async (route) => {
      await route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({ csrf_token: "test-csrf" }),
      });
    });
    await page.route("**/api/v1/documents/stats/summary", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ total_documents: 0, by_status: {}, approved_total_amount: "0" }),
      });
    });
    await page.route("**/api/v1/usage/summary", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          billing_month: "2026-12",
          pages_used: 0,
          monthly_page_quota: 500,
          llm_cost_usd: "0",
          llm_monthly_spend_cap_usd: "25.00",
          active_jobs: 0,
          max_concurrent_jobs: 5,
          llm_kill_switch: false,
          global_llm_kill_switch: false,
        }),
      });
    });
    await page.route("**/api/v1/documents?limit=8&offset=0", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: [], total: 0 }),
      });
    });

    await page.goto("/signup");
    await page.fill("#signup-name", "Ajay M");
    await page.fill("#signup-org", "DocFlow Demo");
    await page.fill("#signup-email", "ajay@example.com");
    await page.fill("#signup-password", "StrongPassword!123");
    await page.getByRole("button", { name: "Create account" }).click();

    await expect(page).toHaveURL(/\/dashboard$/);
  });

  test("usage page toggles kill switch", async ({ page }) => {
    let killSwitch = false;
    await page.route("**/api/v1/usage/summary", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          billing_month: "2026-12",
          pages_used: 25,
          monthly_page_quota: 500,
          llm_cost_usd: "0.0175",
          llm_monthly_spend_cap_usd: "25.00",
          active_jobs: 1,
          max_concurrent_jobs: 5,
          llm_kill_switch: killSwitch,
          global_llm_kill_switch: false,
        }),
      });
    });
    await page.route("**/api/v1/usage/controls", async (route) => {
      killSwitch = !killSwitch;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          billing_month: "2026-12",
          pages_used: 25,
          monthly_page_quota: 500,
          llm_cost_usd: "0.0175",
          llm_monthly_spend_cap_usd: "25.00",
          active_jobs: 1,
          max_concurrent_jobs: 5,
          llm_kill_switch: killSwitch,
          global_llm_kill_switch: false,
        }),
      });
    });

    await page.goto("/settings/usage");
    await expect(page.getByText("25 / 500")).toBeVisible();
    await page.getByRole("button", { name: "Pause" }).click();
    await expect(page.getByRole("button", { name: "Resume" })).toBeVisible();
  });
});
