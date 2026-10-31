import { test, expect, Page } from '@playwright/test';

async function loginMobile(page: Page, name = 'mobile-user') {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill(name);
  await page.getByLabel('密碼', { exact: true }).fill('study-test-password');
  await page.getByRole('button', { name: '進入 Study' }).click();
  await expect(page.getByRole('heading', { name: '今天，往前一點點。' })).toBeVisible();
}

test('mobile viewport displays bottom tab bar and hides desktop sidebar elements', async ({ page }) => {
  await loginMobile(page, 'mobile-nav');

  // Verify desktop brand and bottom panel are hidden on mobile
  await expect(page.locator('.sidebar .brand')).toBeHidden();
  await expect(page.locator('.sidebar-bottom')).toBeHidden();

  // Verify mobile bottom nav bar is visible
  const navBar = page.locator('.sidebar nav');
  await expect(navBar).toBeVisible();

  // Navigate to 學習分析 via bottom bar
  await page.getByRole('link', { name: '學習分析' }).click();
  await expect(page).toHaveURL(/.*#analytics/);

  // Navigate to 機車 via bottom bar
  await page.getByRole('link', { name: '機車筆試' }).click();
  await expect(page).toHaveURL(/.*#motorcycle/);

  // Navigate back to 學習首頁 via bottom bar
  await page.getByRole('link', { name: '學習首頁' }).click();
  await expect(page).toHaveURL(/.*#home/);
  await expect(page.getByRole('heading', { name: '今天，往前一點點。' })).toBeVisible();

  // Take mobile screenshot
  await page.screenshot({ path: 'test-results/mobile-home-tabbar.png', fullPage: false });
});

test('pwa metadata and safe-area variables are present', async ({ page }) => {
  await page.goto('/study/');

  // Check PWA meta tags and link
  const manifestLink = page.locator('link[rel="manifest"]');
  await expect(manifestLink).toHaveAttribute('href', '/study/manifest.webmanifest');

  const appleCapable = page.locator('meta[name="apple-mobile-web-app-capable"]');
  await expect(appleCapable).toHaveAttribute('content', 'yes');

  const viewport = page.locator('meta[name="viewport"]');
  await expect(viewport).toHaveAttribute('content', /viewport-fit=cover/);

  // Fetch manifest directly
  const manifestRes = await page.request.get('/study/manifest.webmanifest');
  expect(manifestRes.status()).toBe(200);
  const manifest = await manifestRes.json();
  expect(manifest.display).toBe('standalone');
  expect(manifest.name).toContain('Study');
  expect(manifest.icons.length).toBeGreaterThanOrEqual(2);
});

test('mobile practice session supports swipe left and right to navigate questions', async ({ page }) => {
  await loginMobile(page, 'mobile-swipe');

  // Start practice session
  await page.goto('/study/#practice');
  const response = page.waitForResponse(r => /\/api\/sessions\/[^/]+$/.test(new URL(r.url()).pathname) && r.request().method() === 'GET');
  await page.getByRole('button', { name: '開始練習', exact: true }).click();
  await response;

  await expect(page.locator('.session-swipe-area')).toBeVisible();
  await expect(page.locator('.progress-meta')).toContainText('第 1 /');

  const swipeArea = page.locator('.session-swipe-area');
  const box = await swipeArea.boundingBox();
  expect(box).toBeTruthy();

  if (box) {
    const startX = box.x + box.width * 0.8;
    const endX = box.x + box.width * 0.2;
    const centerY = box.y + box.height * 0.4;

    // Simulate touch swipe left: from right to left (next question)
    await page.evaluate(({ sX, eX, y }) => {
      const el = document.querySelector('.session-swipe-area') || document.body;
      const t1 = new Touch({ identifier: 1, target: el, clientX: sX, clientY: y });
      const t2 = new Touch({ identifier: 1, target: el, clientX: eX, clientY: y });

      el.dispatchEvent(new TouchEvent('touchstart', { touches: [t1], changedTouches: [t1], bubbles: true }));
      el.dispatchEvent(new TouchEvent('touchend', { touches: [], changedTouches: [t2], bubbles: true }));
    }, { sX: startX, eX: endX, y: centerY });

    // Should navigate to question 2
    await expect(page.locator('.progress-meta')).toContainText('第 2 /');

    // Simulate touch swipe right: from left to right (previous question)
    await page.evaluate(({ sX, eX, y }) => {
      const el = document.querySelector('.session-swipe-area') || document.body;
      const t1 = new Touch({ identifier: 2, target: el, clientX: eX, clientY: y });
      const t2 = new Touch({ identifier: 2, target: el, clientX: sX, clientY: y });

      el.dispatchEvent(new TouchEvent('touchstart', { touches: [t1], changedTouches: [t1], bubbles: true }));
      el.dispatchEvent(new TouchEvent('touchend', { touches: [], changedTouches: [t2], bubbles: true }));
    }, { sX: startX, eX: endX, y: centerY });

    // Should navigate back to question 1
    await expect(page.locator('.progress-meta')).toContainText('第 1 /');
  }

  await page.screenshot({ path: 'test-results/mobile-session-swipe.png', fullPage: false });
});

test('desktop homepage displays centered QR code card that links to instant apk download', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill('qr-test-user');
  await page.getByLabel('密碼', { exact: true }).fill('study-test-password');
  await page.getByRole('button', { name: '進入 Study' }).click();
  await expect(page.getByRole('heading', { name: '今天，往前一點點。' })).toBeVisible();

  // Check QR Code card
  const qrSection = page.locator('.app-qr-section');
  await expect(qrSection).toBeVisible();
  await expect(qrSection.locator('.app-qr-image')).toBeVisible();
  await expect(qrSection).toContainText('相機掃描 QR Code，即刻開始下載');

  // Verify manual download button links to /study/api/app-download
  const downloadLink = qrSection.locator('a.app-qr-manual-btn');
  await expect(downloadLink).toHaveAttribute('href', '/study/api/app-download');

  // Take screenshot of desktop with centered QR code
  await page.screenshot({ path: 'test-results/desktop-qr-code.png', fullPage: false });
});

