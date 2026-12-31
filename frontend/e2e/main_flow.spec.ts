import { expect, test } from "@playwright/test";

test("showcase demo, BUILD studio, TEST workbench, and keyboard chrome", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });

  // 1. Showcase live 15-payload demo
  await page.goto("/");
  await expect(page.getByRole("button", { name: /Run Live 15-Payload Attack Demo/i })).toBeVisible();
  await page.getByRole("button", { name: /Run Live 15-Payload Attack Demo/i }).click();
  await expect(page.getByText(/GitHub PR Comment/i)).toBeVisible({ timeout: 20_000 });

  // 2. Navigate to workbench app
  await page.goto("/#/app");
  await expect(page.getByRole("button", { name: /BUILD/i })).toBeVisible();

  // 3. Verify BUILD studio sub-tabs render cleanly
  await page.getByRole("button", { name: /^BUILD$/i }).click();
  await page.getByRole("tab", { name: /Models/i }).click();
  await expect(page.getByText(/CONNECTED MODELS/i)).toBeVisible();
  await page.getByRole("tab", { name: /Connection Map/i }).click();
  await page.getByRole("tab", { name: /Orchestration/i }).click();

  // 4. Switch to TEST, toggle polarity, collapse sidebar, open shortcuts modal
  await page.getByRole("button", { name: /^TEST$/i }).click();
  await page.getByRole("button", { name: /Obsidian Mode/i }).click();
  await expect(page.locator("html")).toHaveAttribute("data-polarity", "dark");

  await page.keyboard.press("Control+b");
  await expect(page.locator(".app-shell")).toHaveAttribute("data-sidebar-collapsed", "true");
  await page.keyboard.press("Control+b");

  await page.getByRole("button", { name: /More utilities/i }).click();
  await page.getByRole("menuitem", { name: /Keyboard Shortcuts/i }).click();
  await expect(page.getByRole("dialog", { name: /Keyboard Shortcuts/i })).toBeVisible();

  expect(consoleErrors).toEqual([]);
});
