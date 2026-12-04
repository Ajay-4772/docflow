import { expect, test } from "@playwright/test";

test.describe("Vorzon Docs Web E2E", () => {
  test("landing page renders Figma layout, video preview, and has no overflow", async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));

    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: /Invoices in\.\s*Answers out\./i }),
    ).toBeVisible();

    await expect(page.getByRole("link", { name: "Start processing free" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Log in" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Overview" })).toHaveCount(0);

    await page.getByRole("button", { name: /Watch product preview/i }).click();
    await expect(page.locator('video[src="/demo.mp4"]')).toBeVisible();

    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(hasOverflow).toBe(false);
    expect(errors).toEqual([]);
  });

  test("login opens workspace sidebar, exports page, user profile, and logs out", async ({
    page,
  }) => {
    let fullName = "Ajay M";
    const userPayload = () => ({
      user_id: "11111111-1111-1111-1111-111111111111",
      email: "owner@acme.in",
      full_name: fullName,
      organization_id: "22222222-2222-2222-2222-222222222222",
      organization_name: "Artha & Co.",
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
          total_documents: 2,
          by_status: { APPROVED: 1, NEEDS_REVIEW: 1 },
          approved_total_amount: "8496.00",
        }),
      });
    });
    await page.route("**/api/v1/documents?*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          items: [
            {
              id: "11111111-1111-1111-1111-111111111111",
              original_filename: "KPP_Invoice.pdf",
              status: "NEEDS_REVIEW",
              vendor_name: "Kaveri Paper Products",
              invoice_number: "KPP/24-25/1842",
              total_amount: "48320.00",
              currency: "INR",
              created_at: "2026-12-02T10:00:00Z",
            },
          ],
          total: 1,
          limit: 20,
          offset: 0,
        }),
      });
    });

    await page.goto("/login");
    await page.fill("#login-email", "owner@acme.in");
    await page.fill("#login-password", "StrongPass!123");
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(page).toHaveURL(/\/dashboard$/);
    await expect(page.getByText("Kaveri Paper Products").first()).toBeVisible();

    await page.getByRole("link", { name: "Exports" }).click();
    await expect(page).toHaveURL(/\/exports$/);
    await page.getByRole("button", { name: /Tally XML/i }).click();
    await expect(page.getByRole("button", { name: /Continue with Tally XML/i })).toBeVisible();

    await page.getByRole("button", { name: "User profile menu" }).click();
    await expect(page.getByText("owner@acme.in").first()).toBeVisible();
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
    await page.route("**/api/v1/documents?*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }),
      });
    });

    await page.goto("/signup");
    await page.fill("#signup-name", "Ajay M");
    await page.fill("#signup-org", "Vorzon Docs Demo");
    await page.fill("#signup-email", "ajay@example.com");
    await page.fill("#signup-password", "StrongPassword!123");
    await page.getByRole("button", { name: "Create account" }).click();

    await expect(page).toHaveURL(/\/dashboard$/);
  });

  test("mobile viewport has drawer, bottom navbar, back/forward controls, and no overflow", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          user_id: "11111111-1111-1111-1111-111111111111",
          email: "owner@acme.in",
          full_name: "Ajay M",
          organization_id: "22222222-2222-2222-2222-222222222222",
          organization_name: "Artha & Co.",
          role: "owner",
          csrf_token: "test-csrf",
        }),
      });
    });
    await page.route("**/api/v1/documents/stats/summary", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ total_documents: 1, by_status: { APPROVED: 1 }, approved_total_amount: "1000" }),
      });
    });
    await page.route("**/api/v1/documents?*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }),
      });
    });

    await page.goto("/dashboard");
    await expect(page.getByRole("navigation", { name: "Mobile navigation" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Go back" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Go forward" })).toBeVisible();

    await page.getByRole("button", { name: "Open workspace menu" }).click();
    await expect(page.getByRole("button", { name: "Close navigation" })).toBeVisible();
    await page.getByRole("button", { name: "Close navigation" }).click();

    await page.getByRole("navigation", { name: "Mobile navigation" }).getByRole("link", { name: "Exports" }).click();
    await expect(page).toHaveURL(/\/exports$/);
    await page.getByRole("button", { name: "Go back" }).click();
    await expect(page).toHaveURL(/\/dashboard$/);

    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    expect(hasOverflow).toBe(false);
  });
});
