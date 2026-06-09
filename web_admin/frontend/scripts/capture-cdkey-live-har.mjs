#!/usr/bin/env node
import { chromium } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import readline from "node:readline/promises";
import { stdin as input, stdout as output } from "node:process";

function parseArgs(argv) {
  const result = {};
  for (let i = 0; i < argv.length; i += 1) {
    const item = argv[i];
    if (item === "--url") {
      result.url = argv[i + 1];
      i += 1;
    } else if (item === "--output") {
      result.output = argv[i + 1];
      i += 1;
    }
  }
  return result;
}

const args = parseArgs(process.argv.slice(2));
if (!args.url || !args.output) {
  console.error("Usage: node scripts/capture-cdkey-live-har.mjs --url <receive-url> --output <raw.har.json>");
  process.exit(2);
}

fs.mkdirSync(path.dirname(args.output), { recursive: true });

const browser = await chromium.launch({ headless: false });
const context = await browser.newContext({
  recordHar: {
    path: args.output,
    mode: "full",
    content: "embed",
  },
});

const page = await context.newPage();
await page.goto("about:blank");

const rl = readline.createInterface({ input, output });
console.log(`Manually visit this receive URL in the opened browser: ${args.url}`);
await rl.question("After the manual receive-page visit is complete, press Enter to save HAR...");
rl.close();

await context.close();
await browser.close();
console.log(`HAR saved to ${args.output}`);
