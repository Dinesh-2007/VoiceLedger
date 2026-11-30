import { expect, test } from '@playwright/test';

test('voice assistant saves a complete sale without a second confirmation', async ({ page, request }) => {
  test.skip(!process.env.VOICELEDGER_ISOLATED_E2E, 'Run only against an isolated demo API');
  const api = process.env.VOICELEDGER_ISOLATED_API!;
  const before = (await (await request.get(`${api}/transactions`)).json()).total;

  await page.goto('/');
  await page.getByRole('button', { name: 'Try Demo Shop' }).click();
  await page.getByText('English', { exact: true }).click();
  await page.getByRole('button', { name: 'Continue with manual entry' }).click();
  await page.getByRole('tab', { name: 'Voice' }).click();
  await page.getByRole('button', { name: 'Type instead' }).click();
  await page.getByLabel('Type a shop command').fill('Sold 1 kg sugar to Voice Test Person on credit');
  await page.getByRole('button', { name: 'Understand command' }).click();

  await expect(page.getByText(/Transaction recorded\./)).toBeVisible();
  await expect(page.getByText(/Say "Confirm" or "Cancel"/)).toHaveCount(0);
  const after = await (await request.get(`${api}/transactions`)).json();
  expect(after.total).toBe(before + 1);
  expect(after.items[0].customer_name).toBe('Voice Test Person');
});
