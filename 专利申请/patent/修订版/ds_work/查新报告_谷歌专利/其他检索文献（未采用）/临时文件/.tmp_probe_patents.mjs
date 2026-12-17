import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require(
  'C:\\Users\\Administrator\\.cache\\codex-runtimes\\codex-primary-runtime\\dependencies\\node\\node_modules\\.pnpm\\playwright@1.61.1\\node_modules\\playwright'
);

const waitArg = process.argv.find((arg) => arg.startsWith('--wait='));
const waitMs = waitArg ? Number(waitArg.slice('--wait='.length)) : 3000;
const urls = process.argv.slice(2).filter((arg) => !arg.startsWith('--'));
const browser = await chromium.launch({
  executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  headless: true,
});
const context = await browser.newContext({
  acceptDownloads: true,
  locale: 'zh-CN',
  userAgent:
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ' +
    '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
  viewport: { width: 1440, height: 1000 },
});

for (const url of urls) {
  const page = await context.newPage();
  let status = null;
  try {
    const response = await page.goto(url, {
      waitUntil: 'domcontentloaded',
      timeout: 45000,
    });
    status = response?.status() ?? null;
    await page.waitForTimeout(waitMs);
    const snapshot = await page.evaluate(() => {
      const links = Array.from(document.querySelectorAll('a[href], iframe[src], embed[src]'))
        .map((node) => node.getAttribute('href') || node.getAttribute('src'))
        .filter(Boolean)
        .filter((href) => /pdf|download|publication|patent\/|docs2|document|CN1|WO2026|EP474/i.test(href));
      const html = document.documentElement.innerHTML;
      const pdfMatches = [
        ...new Set(
          (html.match(/https?:[^"'<> ]+?\.pdf|https?:[^"'<> ]+pdf[^"'<> ]*/gi) || []).map((item) =>
            item.replaceAll('&amp;', '&')
          )
        ),
      ].slice(0, 40);
      const relevantAnchors = Array.from(document.querySelectorAll('a[href]'))
        .map((node) => ({
          text: (node.textContent || '').replace(/\s+/g, ' ').trim(),
          href: node.href,
        }))
        .filter(({ text, href }) => /专利公布|专利检索|数据开放|公共服务平台|Download|PDF|全文/i.test(`${text} ${href}`))
        .slice(0, 80);
      const imageResources = [
        ...new Set(
          performance
            .getEntriesByType('resource')
            .map((entry) => entry.name)
            .filter((name) => /patentimages|\.png|\.tif|\.pdf|document|download/i.test(name))
        ),
      ].slice(0, 100);
      const imageNodes = Array.from(document.querySelectorAll('img, object, iframe, embed'))
        .map((node) => ({
          tag: node.tagName,
          src: node.src || node.data || '',
          alt: node.alt || '',
        }))
        .filter(({ src, alt }) => /patentimages|\.png|\.tif|\.pdf|document|download/i.test(`${src} ${alt}`))
        .slice(0, 100);
      const idContext = (html.match(/.{0,180}(?:patentimages|pdfLink|citation_pdf|WO2026049839|EP4742079|CN121118790).{0,260}/gi) || [])
        .map((item) => item.replaceAll('&amp;', '&'))
        .slice(0, 80);
      return {
        title: document.title,
        text: document.body?.innerText?.slice(0, 2500) ?? '',
        citationPdfUrl:
          document.querySelector('meta[name="citation_pdf_url"]')?.getAttribute('content') ?? null,
        pdfMatches,
        relevantAnchors,
        imageResources,
        imageNodes,
        idContext,
        links: [...new Set(links)].slice(0, 80),
      };
    });
    console.log(JSON.stringify({ requested: url, finalUrl: page.url(), status, ...snapshot }, null, 2));
  } catch (error) {
    console.log(JSON.stringify({ requested: url, finalUrl: page.url(), status, error: String(error) }, null, 2));
  } finally {
    await page.close();
  }
}

await browser.close();
