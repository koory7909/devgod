// 상세페이지를 네이버 스마트에디터에 올릴 JPG로 만듭니다.
//   node render.js           → output/ 에 섹션별 JPG (노란 표시 없이, 업로드용)
//   node render.js --preview → preview/ 에 노란 표시가 보이는 확인용 JPG
const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright');

const preview = process.argv.includes('--preview');
const outDir = path.join(__dirname, preview ? 'preview' : 'output');

(async () => {
  fs.rmSync(outDir, { recursive: true, force: true });
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 860, height: 1200 }, deviceScaleFactor: 1 });
  await page.goto('file://' + path.join(__dirname, 'detail.html'));
  await page.evaluate(() => document.fonts.ready);
  if (!preview) {
    await page.addStyleTag({ content: '.ph,.tmp{background:none!important;color:inherit!important;padding:0!important}' });
  }
  const slices = await page.$$('section.slice');
  for (let i = 0; i < slices.length; i++) {
    const file = path.join(outDir, `상세_${String(i + 1).padStart(2, '0')}.jpg`);
    await slices[i].screenshot({ path: file, type: 'jpeg', quality: 92 });
    console.log(file);
  }
  await page.screenshot({ path: path.join(outDir, '전체미리보기.jpg'), type: 'jpeg', quality: 80, fullPage: true });
  await browser.close();
})();
