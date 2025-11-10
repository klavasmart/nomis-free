import { test, expect } from '@playwright/test';

const API_URL = process.env.NOMIS_API || 'http://127.0.0.1:8081';
const WEB_URL = process.env.NOMIS_WEB || 'http://127.0.0.1:3000';

test('home renders and health is green', async ({ page }) => {
  await page.goto(WEB_URL, { waitUntil: 'domcontentloaded' });
  await expect(page.getByRole('heading')).toBeVisible();

  const ready = await page.request.get(`${API_URL}/api/health/ready`);
  expect(ready.ok()).toBeTruthy();
  const data = await ready.json();
  expect(data.ok).toBeTruthy();
});
