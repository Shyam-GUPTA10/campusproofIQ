import { expect, test } from '@playwright/test';

const demoPassword = process.env.DEMO_ACCOUNT_PASSWORD;

if (!demoPassword) {
  throw new Error('DEMO_ACCOUNT_PASSWORD must be set by the Playwright configuration.');
}

test('Next.js proxies FastAPI and a student can sign in and restore a session', async ({ page, request }) => {
  const health = await request.get('/api/health');
  expect(health.ok()).toBeTruthy();
  expect(await health.json()).toMatchObject({ ok: true, platform: 'CampusProof IQ' });

  await page.goto('/');
  const signIn = page.getByRole('button', { name: 'Sign In', exact: true });
  await expect(signIn).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Explore the public demo' })).toBeVisible();
  await expect(page.getByText(demoPassword, { exact: true })).toBeVisible();
  const login = page.waitForResponse(response => response.url().endsWith('/api/auth/login'));
  await page.getByRole('button', { name: 'Sign in as Demo Student 01' }).click();
  expect(await (await login).json()).toMatchObject({ user: { role: 'student' } });
  await expect(page.getByRole('button', { name: 'Demo Student 01', exact: true })).toBeVisible({ timeout: 20_000 });

  await page.reload({ waitUntil: 'domcontentloaded' });
  await expect(page.getByRole('button', { name: 'Demo Student 01', exact: true })).toBeVisible({ timeout: 20_000 });
  await expect(signIn).toHaveCount(0);
});

test('a wrong password leaves the visitor at sign-in', async ({ page }) => {
  await page.goto('/');
  const signIn = page.getByRole('button', { name: 'Sign In', exact: true });
  await expect(signIn).toBeVisible();
  await page.locator('input[type=email]').first().fill('student01@example.test');
  await page.locator('input[type=password]').first().fill('incorrect-password');
  await signIn.click();
  await expect(page.getByText('Invalid email or password.')).toBeVisible();
});
