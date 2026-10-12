// GreenGrid 2026-09-11 蒙西统一版 全功能走查截图
const { chromium } = require('D:/GreenGrid/apps/web/node_modules/playwright');
const fs = require('fs');
const OUT = 'D:/GreenGrid/docs/tr_0911';
fs.mkdirSync(OUT, { recursive: true });
const BASE = 'http://127.0.0.1:5173';
const log = [];
function L(m){ console.log(m); log.push(m); }

(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const page = await browser.newPage({ viewport: { width: 1360, height: 900 } });
  page.on('console', m => { if (m.type()==='error') L('CONSOLE-ERR: '+m.text().slice(0,140)); });
  page.on('pageerror', e => L('PAGE-ERR: '+String(e).slice(0,140)));

  const go = async (u, w=2200) => { await page.goto(BASE+u, { waitUntil: 'networkidle' }).catch(()=>{}); await page.waitForTimeout(w); };
  const shot = async (name) => { await page.screenshot({ path: `${OUT}/${name}`, fullPage:false }); L('shot '+name); };
  const scrollTo = async (y) => { await page.evaluate(y=>window.scrollTo(0,y), y); await page.waitForTimeout(700); };
  const clickText = async (txt) => {
    const b = page.getByRole('button', { name: txt }).first();
    if (await b.count()) { await b.scrollIntoViewIfNeeded().catch(()=>{}); await b.click({timeout:5000}).catch(e=>L('click fail['+txt+'] '+String(e).slice(0,60))); await page.waitForTimeout(1800); return true; }
    L('no button['+txt+']'); return false;
  };

  // 1 驾驶舱
  await go('/'); await shot('01_dashboard.png');

  // 2 智能管家 输入/输出
  await go('/chat'); await shot('02a_chat_input.png');
  try {
    const ta = page.locator('textarea').first();
    if (await ta.count()){ await ta.fill('帮我分析一个在线推理客服任务用什么模型最省电'); }
    await clickText(''); // 发送按钮通常无文字，尝试回车
    await page.keyboard.press('Enter'); await page.waitForTimeout(2200);
  } catch(e){ L('chat act fail '+String(e).slice(0,60)); }
  await shot('02b_chat_reply.png');

  // 3 智能选型 输入/输出
  await go('/recommend'); await shot('03a_recommend_input.png');
  try {
    const ta = page.locator('textarea').first();
    if (await ta.count()){ await ta.fill('对500条用户评论做情感分类'); }
    await clickText('智能推荐'); await page.waitForTimeout(2200);
  } catch(e){ L('rec fail '+String(e).slice(0,60)); }
  await shot('03b_recommend_out.png');

  // 4 模型试跑 输入/输出
  await go('/preview'); await shot('04a_preview_input.png');
  try {
    const ta = page.locator('textarea').first();
    if (await ta.count()){ await ta.fill('绿色算力让数据中心跟着绿电跑'); }
    // 运行按钮文字含“模型”
    const btn = page.getByRole('button').filter({ hasText: /运行.*模型/ }).first();
    if (await btn.count()){ await btn.click().catch(()=>{}); await page.waitForTimeout(6000); }
  } catch(e){ L('preview fail '+String(e).slice(0,60)); }
  await shot('04b_preview_out.png');

  // 5 RL路由 6 碳信号 7 批量下单 8 订单
  await go('/rl-router'); await shot('05_rlrouter.png');
  await go('/carbon'); await shot('06_carbon.png');
  await go('/orders/new'); await shot('07_batch_order.png');
  await go('/orders'); await shot('08_orders.png');

  // 9 工作台
  await go('/electricity?tab=workbench'); await shot('09_workbench.png');

  // 10 自动驾驶 输入/输出(上/下)
  await go('/electricity?tab=autopilot', 2600); await shot('10a_autopilot_input.png');
  await clickText('一键运行全流程'); await page.waitForTimeout(4500);
  await scrollTo(0); await shot('10b_autopilot_out_top.png');
  await scrollTo(1400); await shot('10c_autopilot_out_bottom.png');
  await scrollTo(0);

  // 11 市场 12 电价 13 负荷
  await go('/electricity?tab=market'); await shot('11_market.png');
  await go('/electricity?tab=price', 2400); await shot('12_price.png');
  await go('/electricity?tab=load', 2400); await shot('13_load.png');

  // 14 协同优化：载入蒙西电价+乌兰察布绿电+集群负荷，再优化
  await go('/electricity?tab=coordination', 2600);
  await clickText('载入电价曲线');
  await clickText('生成绿电曲线');
  await clickText('回放为负荷曲线');
  await page.waitForTimeout(1500); await scrollTo(0); await shot('14a_coord_loaded.png');
  await shot('14c_coord_state.png');
  await clickText('运行日前优化'); await page.waitForTimeout(3000);
  await shot('14b_coord_out.png');
  await scrollTo(900); await shot('23_coordination_full.png');
  await scrollTo(0);

  // 15 策略
  await go('/electricity?tab=strategy', 2400); await shot('15_strategy.png');

  // 16 绿电合规（尽量触发自查/碳账单）
  await go('/electricity?tab=green', 2600);
  await clickText('开始自查');
  const cb = page.getByRole('button', { name: /生成碳账单/ }).first();
  if (await cb.count()){ await cb.click().catch(()=>{}); await page.waitForTimeout(1800); }
  await shot('16_green.png');

  // 17 DR
  await go('/electricity?tab=dr', 2400); await shot('17b_dr_out.png');

  // 18 结算（公开数据模拟演练）
  await go('/electricity?tab=settlement', 2400);
  await clickText('用公开数据模拟演练'); await page.waitForTimeout(2500);
  await shot('18_settlement.png');

  // 19 飞书
  await go('/electricity?tab=feishu', 2600); await shot('19_feishu.png');

  // 20 合规 21 设置
  await go('/compliance', 2800); await shot('20_compliance.png');
  await go('/settings', 2200); await shot('21_settings.png');

  fs.writeFileSync(OUT+'/_capture.log', log.join('\n'), 'utf8');
  L('ALL DONE');
  await browser.close();
})().catch(e=>{ console.error('FATAL', e); process.exit(1); });
