const fs = require("node:fs");
const path = require("node:path");
const readline = require("node:readline");

const [moduleName, channel, mode] = process.argv.slice(2);
const remote = mode === "headless";
const { chromium } = require(moduleName);
const helperPath = path.join(__dirname, "../skill/scripts/browser_step.js");
const helper = new Function("return (" + fs.readFileSync(helperPath, "utf8") + ")")();
const officialOrigin = "https://id1.cloud.huawei.com";

async function main() {
  const browser = await chromium.launch({
    channel: channel || undefined,
    headless: remote || mode === "check",
    timeout: 15000
  });
  const reply = value => process.stdout.write(JSON.stringify(value) + "\n");
  try {
    const context = await browser.newContext();
    context.setDefaultTimeout(5000);
    context.setDefaultNavigationTimeout(20000);
    const page = await context.newPage();
    reply({ ready: true });
    if (mode === "check") return;

    // Keep the credential flow and OAuth state checks in the existing helper.
    const run = input => {
      page.__huaweiHealthInput = input;
      return helper(page);
    };
    const exact = text => page.getByText(text, { exact: true }).filter({ visible: true });
    const sms = page.getByPlaceholder("短信验证码", { exact: true });
    let maskedPhone;
    let openedMethods = false;
    let selectedMethod = false;
    let sendAttempted = false;

    async function selectSmsMethod() {
      if (selectedMethod || await sms.isVisible()) return;
      const methods = exact("选择其他验证方式");
      if (!openedMethods && await exact("需要验证您的身份").count() === 1 && await methods.count() === 1) {
        openedMethods = true;
        await methods.click();
      }
      const usePhone = exact("使用 " + maskedPhone);
      if (await usePhone.count() === 1) {
        await usePhone.click();
        selectedMethod = true;
      }
    }

    async function inspect() {
      const flow = page.__huaweiHealthFlow;
      if (flow.error) return { error: "authorization_failed" };
      if (page.isClosed()) return { error: "browser_closed" };
      if (!flow.code && !flow.session && new URL(page.url()).origin === officialOrigin) {
        const distrust = exact("不信任");
        if (await distrust.count() === 1) await distrust.click();
      }
      if (flow.code && !flow.session) {
        try {
          if (!(await run({ action: "exchange" })).sessionReady) {
            return { error: "authorization_failed" };
          }
        } catch {
          return { error: "authorization_failed" };
        }
      }
      if (flow.session) return { session: await run({ action: "session" }) };
      if (new URL(page.url()).origin !== officialOrigin) return { step: "waiting" };
      if (remote) await selectSmsMethod();
      if (await sms.isVisible()) {
        if (remote && await exact(maskedPhone).count() !== 1) {
          return { step: "verification_required" };
        }
        const send = exact("获取验证码");
        const state = { step: "sms", canSend: !sendAttempted && await send.count() === 1 && await send.isEnabled() };
        if (remote) state.phone = maskedPhone;
        return state;
      }
      if (remote && openedMethods && !selectedMethod && await exact("选择验证方式").count() === 1) {
        return { step: "verification_required" };
      }
      return { step: "waiting" };
    }

    for await (const line of readline.createInterface({ input: process.stdin, terminal: false })) {
      try {
        const input = JSON.parse(line);
        if (input.action === "start") {
          maskedPhone = input.phone.slice(0, 3) + "******" + input.phone.slice(-2);
          await run({ action: "start" });
          await page.waitForURL(url => url.origin === officialOrigin, { timeout: 10000 });
          await run({ action: "credentials", account: input.phone, password: input.password });
          input.password = null;
        } else if (input.action === "send") {
          const current = await inspect();
          if (current.session || current.error) {
            reply(current);
            continue;
          }
          if (!current.canSend) {
            reply({ error: "sms_unavailable" });
            continue;
          }
          sendAttempted = true;
          await exact("获取验证码").click();
        } else if (input.action === "verify") {
          if (new URL(page.url()).origin !== officialOrigin || !await sms.isVisible() ||
              (remote && (!sendAttempted || await exact(maskedPhone).count() !== 1))) {
            reply({ error: "sms_unavailable" });
            continue;
          }
          await run(input);
        }
        reply(await inspect());
      } catch {
        reply({ error: page.isClosed() ? "browser_closed" : "browser_step_failed" });
      }
    }
  } finally {
    await browser.close();
  }
}

main().catch(() => { process.exitCode = 1; });
