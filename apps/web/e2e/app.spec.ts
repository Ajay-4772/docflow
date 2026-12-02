import { expect, test } from "@playwright/test";

test.describe("DocuFlow Web E2E", () => {
  test("landing page hides workspace nav, renders interactive demo, and has no overflow", async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));

    await page.goto("/");
    await expect(
      page.getByRole("heading", {
        name: /Audit-ready GST invoice extraction for accounting teams/i,
      }),
    ).toBeVisible();

    await expect(page.getByRole("main").getByRole("link", { name: "Get started" })).toBeVisible();
    await expect(page.getByRole("main").getByRole("link", { name: "Log in" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Dashboard" })).toHaveCount(0);

    await expect(page.locator('video[src="/demo.mp4"]')).toBeVisible();
    await page.getByRole("button", { name: "Interactive" }).click();
    await page.getByRole("button", { name: "3. Export to Tally" }).first().click();
    await expect(page.locator("pre")).toContainText("<VOUCHER");

    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(hasOverflow).toBe(false);
    expect(errors).toEqual([]);
  });

  test("login redirects to dashboard and top-right user menu opens profile and logs out", async ({
    page,
  }) => {
    let fullName = "Ajay M";
    const userPayload = () => ({
      user_id: "11111111-1111-1111-1111-111111111111",
      email: "owner@acme.in",
      full_name: fullName,
      organization_id: "22222222-2222-2222-2222-222222222222",
      organization_name: "Acme Practice",
      role: "owner",
      csrf_token: "test-csrf",
    });

    await page.route("**/api/v1/auth/login", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(userPayload()),
      });
    });
    await page.route("**/api/v1/auth/me", async (route) => {
      if (route.request().method() === "PATCH") {
        const body = route.request().postDataJSON() as { full_name: string };
        fullName = body.full_name;
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(userPayload()),
      });
    });
    await page.route("**/api/v1/auth/logout", async (route) => {
      await route.fulfill({ status: 204 });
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
    await page.fill("#login-email", "owner@acme.in");
    await page.fill("#login-password", "StrongPass!123");
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(page).toHaveURL(/\/dashboard$/);
    await expect(page.getByText("acme-gst.pdf")).toBeVisible();

    await page.getByRole("button", { name: "User profile menu" }).click();
    await expect(page.getByText("owner@acme.in")).toBeVisible();
    await page.getByRole("link", { name: "Profile" }).click();

    await expect(page).toHaveURL(/\/profile$/);
    await page.fill("#profile-name", "Ajay Updated");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByText("Profile updated")).toBeVisible();

    await page.getByRole("button", { name: "Log out" }).click();
    await expect(page).toHaveURL(/\/login$/);
  });

  test("signup page creates workspace and redirects to dashboard", async ({ page }) => {
    await page.route("**/api/v1/auth/signup", async (route) => {
      await route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({ csrf_token: "test-csrf" }),
      });
    });
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({ status: 401 });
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
});
