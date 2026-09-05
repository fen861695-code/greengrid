const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

const OUT_DIR = path.join(__dirname, 'screenshots');
if (!fs.existsSync(OUT_DIR)) fs.mkdirSync(OUT_DIR, { recursive: true });

const BASE = 'http://127.0.0.1:8000';

// 电力交易标签页（按显示顺序）
const ELEC_TABS = [
  { key: 'workbench', label: '交易工作台' },
  { key: 'market', label: '市场总览' },
  { key: 'price', label: '电价分析' },
  { key: 'load', label: '负荷调度' },
  { key: 'strategy', label: '交易策略' },
  { key: 'green', label: '绿电合规' },
  { key: 'dr', label: '需求响应' },
  { key: 'settlement', label: '结算对账' },
  { key: 'feishu', label: '飞书联动' },
];

// 独立页面
const PAGES = [
  { url: '/', name: '01_AI工作台' },
  { url: '/preview', name: '02_模型试跑' },
  { url: '/carbon', name: '03_碳信号' },
  { url: '/orders/new', name: '13_批量下单' },
  { url: '/orders', name: '14_订单管理' },
  { url: '/chat', name: '15_智能管家' },
  { url: '/settings', name: '16_设置' },
];

(async () => {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 1600, height: 1000 },
    deviceScaleFactor: 2,
    bypassCSP: true,
  });
  const page = await context.newPage();

  // 捕获控制台错误
  page.on('console', msg => {
    if (msg.type() === 'error') console.log('CONSOLE ERROR:', msg.text());
  });
  page.on('pageerror', err => console.log('PAGE ERROR:', err.message));

  // 截图独立页面
  for (const p of PAGES) {
    console.log(`截图: ${p.name} -> ${BASE}${p.url}`);
    await page.goto(`${BASE}${p.url}`, { waitUntil: 'networkidle', timeout: 30000 });
    await page.waitForTimeout(1500); // 等待动画/数据加载
    await page.screenshot({ path: path.join(OUT_DIR, `${p.name}.png`), fullPage: false });
    console.log(`  已保存 ${p.name}.png`);
  }

  // 电力交易页面 - 逐个标签页
  console.log(`截图: 电力交易页面`);
  await page.goto(`${BASE}/electricity`, { waitUntil: 'networkidle', timeout: 30000 });
  await page.waitForTimeout(2000);

  for (let i = 0; i < ELEC_TABS.length; i++) {
    const tab = ELEC_TABS[i];
    const idx = String(i + 4).padStart(2, '0');
    const name = `${idx}_电力交易_${tab.label}`;
    console.log(`  切换标签: ${tab.label}`);

    // 点击标签页 - 尝试多种选择器
    let clicked = false;
    // 方式1: 通过文本匹配按钮
    try {
      const tabBtn = page.getByRole('tab', { name: tab.label });
      if (await tabBtn.count() > 0) {
        await tabBtn.click();
        clicked = true;
      }
    } catch (e) {}
    // 方式2: 通过包含文本的元素
    if (!clicked) {
      try {
        await page.click(`text=${tab.label}`, { timeout: 3000 });
        clicked = true;
      } catch (e) {}
    }
    // 方式3: 通过CSS类名
    if (!clicked) {
      try {
        const tabs = await page.$$('[class*="tab"], [role="tab"]');
        for (const t of tabs) {
          const text = await t.textContent();
          if (text && text.includes(tab.label)) {
            await t.click();
            clicked = true;
            break;
          }
        }
      } catch (e) {}
    }

    await page.waitForTimeout(1500);
    await page.screenshot({ path: path.join(OUT_DIR, `${name}.png`), fullPage: false });
    console.log(`  已保存 ${name}.png`);
  }

  await browser.close();
  console.log('\n全部截图完成！');
  console.log(`输出目录: ${OUT_DIR}`);
})();
