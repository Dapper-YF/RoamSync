import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { chromium } from '@playwright/test';

const base = new URL(process.env.ROAMSYNC_WEB_TEST_URL ?? 'http://127.0.0.1:4193/roamsync/');
const output = process.env.ROAMSYNC_WEB_TEST_SCREENSHOTS;
if (output) await mkdir(output, { recursive: true });

// This visual check stubs API responses. Server authorization is covered separately.
const browser = await chromium.launch({ executablePath: process.env.ROAMSYNC_WEB_TEST_BROWSER });
try {
  for (const [name, viewport] of [['desktop', { width: 1440, height: 900 }], ['mobile', { width: 390, height: 844 }]]) {
    const page = await browser.newPage({ viewport, isMobile: name === 'mobile', hasTouch: name === 'mobile' });
    const errors = [], apiPaths = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/api/v1/**', async route => {
      const pathname = new URL(route.request().url()).pathname;
      apiPaths.push(pathname);
      if (pathname.endsWith('/auth/me')) return route.fulfill({ json: { user: null, registration_enabled: true, recovery_enabled: false } });
      if (pathname.endsWith('/auth/challenges')) return route.fulfill({ json: { challenge_id: 'mock-challenge', expires_in: 600 } });
      if (pathname.endsWith('/auth/login')) return route.fulfill({ status: 401, json: { detail: { message: '账号或密码不正确。' } } });
      if (pathname.endsWith('/auth/register')) {
        assert.equal(route.request().postDataJSON().code, '111111');
        assert.equal(route.request().postDataJSON().challenge_id, 'mock-challenge');
        return route.fulfill({ status: 422, json: { detail: { code: 'invalid_challenge', field: 'code' } } });
      }
      return route.fulfill({ status: 404 });
    });
    await page.goto(new URL('login', base).href);
    await page.getByRole('heading', { name: '欢迎回来' }).waitFor();
    assert.equal(await page.getByText('登录后，继续你的旅行计划。', { exact: true }).count(), 0);
    assert.equal(await page.getByRole('link', { name: '查看示例行程' }).count(), 0);
    if (output) await page.screenshot({ path: join(output, `login-${name}.png`), fullPage: true });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), viewport.width);
    await page.getByLabel('邮箱地址').fill('browser-test@example.com');
    await page.getByLabel('密码', { exact: true }).fill('test-only passphrase');
    await page.getByLabel('密码', { exact: true }).press('Enter');
    await page.getByRole('alert').waitFor();
    assert.equal(await page.getByLabel('邮箱地址').inputValue(), 'browser-test@example.com');
    await page.getByRole('link', { name: '创建账号' }).click();
    await page.getByRole('heading', { name: '创建账号' }).waitFor();
    assert.equal(await page.getByText('收藏灵感，在电脑和手机上接续行程。', { exact: true }).count(), 0);
    assert.equal(await page.getByText('公网测试版。请使用测试联系方式', { exact: false }).count(), 0);
    assert.equal(await page.getByRole('button', { name: '获取测试码' }).count(), 0);
    if (output) await page.screenshot({ path: join(output, `registration-${name}.png`), fullPage: true });
    await page.getByRole('radio', { name: '手机号' }).click();
    const phone = page.getByRole('textbox', { name: '手机号（+86）' });
    assert.equal(await phone.getAttribute('inputmode'), 'tel');
    await phone.fill('13800000019');
    assert.equal(await page.getByLabel('验证码').getAttribute('inputmode'), 'numeric');
    assert.equal(await page.getByLabel('验证码').inputValue(), '111111');
    assert.equal(apiPaths.some(path => path.endsWith('/auth/challenges')), false);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), viewport.width);
    await page.getByLabel('设置密码', { exact: true }).fill('test-only passphrase');
    await page.getByRole('checkbox').check();
    await page.getByRole('button', { name: '创建账号' }).click();
    await page.getByText('验证码不正确或已失效，请检查后重试。').waitFor();
    assert.equal(apiPaths.filter(path => path.endsWith('/auth/challenges')).length, 1);
    assert.equal(apiPaths.filter(path => path.endsWith('/auth/register')).length, 1);
    await page.goto(new URL('trips/placeholder', base).href);
    await page.getByRole('heading', { name: '登录后继续' }).waitFor();
    assert.equal(apiPaths.some(path => path.includes('/trips')), false);
    await page.goto(new URL('example', base).href);
    await page.getByRole('heading', { name: '周末两天，慢走杭州' }).waitFor();
    assert(apiPaths.every(path => path.startsWith(`${base.pathname}api/v1/`)));
    assert.deepEqual(errors, []);
    await page.close();
    console.log(`${name} account UI passed`);
  }
} finally {
  await browser.close();
}
