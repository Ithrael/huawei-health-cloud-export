const el = id => document.getElementById(id);
const base = new URL(".", window.location.href);
el("query-path").textContent = new URL("api/v1/health", base).pathname;

let state = {step: "idle"};
let attempt = "", apiKey = "", phone = "", busy = false;
let reachedSms = false, needsStatus = false, downloadURL = "";

const messages = {
  invalid_phone: "请输入本人的中国大陆手机号。",
  invalid_password: "请重新输入华为账号密码。",
  invalid_code: "请输入短信里的 6 位验证码。",
  login_in_progress: "本次登录正在处理，请稍后再试。",
  no_login: "当前登录已结束，请重新开始。",
  login_expired: "登录已过期，请重新开始。",
  verification_limit: "验证码尝试次数已达上限，请重新登录。",
  authorization_failed: "华为未完成本次授权，请重新登录。",
  browser_closed: "本次登录已关闭，请重新开始。",
  browser_timeout: "华为验证响应超时，请重新登录。",
  browser_unavailable: "登录服务暂不可用，请稍后重试。",
  invalid_attempt_token: "当前登录已结束，请重新开始。",
  sms_unavailable: "短信验证暂不可用，请先获取本人验证码。",
  rate_limited: "操作次数过多，请稍后再试。",
  account_mismatch: "华为返回的账号与已有绑定不一致。",
  account_not_found: "此 API Key 与手机号不匹配。请清除此页凭据后重新填写。",
  reauth_required: "华为会话需要重新验证，请重新登录。",
  invalid_api_key: "此 API Key 无效。请清除此页凭据，再输入已有 Key 或重新登录。",
  server_busy: "服务正在处理其他请求，请稍后再试。",
  account_busy: "此账号正在查询或续期，请稍后重试。",
  query_timeout: "查询超时，可以缩短查询天数后重试。",
  response_too_large: "结果超过下载上限，请缩短查询天数。",
  upstream_unavailable: "华为接口暂时不可用，请稍后再试。"
};

function notice(message, error = false) {
  el("notice").textContent = message;
  el("notice").dataset.error = String(error);
}

async function post(path, data, token = "", {download = false} = {}) {
  const headers = {"Content-Type": "application/json"};
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch(new URL(path, base), {
    method: "POST", headers, body: JSON.stringify(data), cache: "no-store", credentials: "omit",
    mode: "same-origin", redirect: "error"
  });
  if (download && response.ok) {
    const blob = await response.blob();
    return {data: JSON.parse(await blob.text()), blob};
  }
  const result = await response.json().catch(() => null);
  if (!response.ok || !result) throw new Error(result?.error || "request_failed");
  return result;
}

function clearDownload() {
  if (downloadURL) URL.revokeObjectURL(downloadURL);
  downloadURL = "";
  el("download").removeAttribute("href");
  el("results").hidden = true;
  el("available").hidden = false;
}

function accountStatus(state, label) {
  el("account").dataset.status = state;
  el("account").textContent = label;
}

function switchEntry(useKey) {
  el("choose-login").setAttribute("aria-pressed", String(!useKey));
  el("choose-key").setAttribute("aria-pressed", String(useKey));
  el("login").hidden = useKey;
  el("reuse-form").hidden = !useKey;
  el("password").value = "";
  el("saved-key").value = "";
  notice("");
}

function showKey(visible) {
  el("api-key").type = visible ? "text" : "password";
  el("show-key").setAttribute("aria-pressed", String(visible));
  el("show-key").textContent = visible ? "隐藏" : "显示";
}

function render(result, reuse = false) {
  const previous = state;
  state = result;
  const {step, canSend, smsRequested} = result;
  const idle = step === "idle";
  const connected = step === "connected";
  const sms = step === "sms";
  if (idle) reachedSms = needsStatus = false;
  if (sms || step === "verification_required") reachedSms = true;
  const stage = connected ? 3 : reachedSms ? 2 : 1;

  el("entry").hidden = !idle;
  el("pending").hidden = idle || connected;
  el("connected").hidden = !connected;
  el("panel-title").textContent = connected ? "查询我的数据" : reachedSms ? "验证华为账号" : "连接华为账号";
  el("flow-icon").setAttribute("href", connected ? "#key" : "#person");
  el("send").hidden = !sms || !canSend;
  el("verify").hidden = !sms || !smsRequested;
  el("progress").dataset.step = String(stage);
  el("progress").dataset.reuse = String(reuse);
  el("progress-number").textContent = `0${stage}`;
  for (let index = 1; index <= 3; index++) {
    const item = el(`stage-${index}`);
    if (index === stage) item.setAttribute("aria-current", "step");
    else item.removeAttribute("aria-current");
  }

  if (sms) {
    let instructions = `正在等待 ${result.phone} 的短信验证可用。`;
    if (canSend) instructions = `核对本人手机号 ${result.phone}，然后获取短信验证码。`;
    if (smsRequested) instructions = `输入 ${result.phone} 收到的 6 位验证码。`;
    if (el("instructions").textContent !== instructions) el("instructions").textContent = instructions;
  } else if (step === "verification_required") {
    el("instructions").textContent = "华为要求额外身份验证。请在华为官方页面完成验证后重试。";
  } else {
    el("instructions").textContent = "正在等待华为返回验证状态。";
  }

  if (connected) {
    apiKey = result.apiKey;
    attempt = "";
    needsStatus = false;
    el("api-key").value = apiKey;
    showKey(false);
    el("query-phone").value = result.account.phone;
    el("key-label").textContent = reuse ? "查询 API Key" : "已签发的查询 API Key";
    el("key-help").textContent = reuse ? "查询时会核验此 Key 与绑定手机号。" : "请保存本次签发的 Key。再次通过华为验证登录会换发新 Key。";
    accountStatus(reuse ? "pending" : "ready", reuse ? "待核验 " + result.account.phone : result.account.phone);
  } else {
    accountStatus(idle ? "idle" : "pending", idle ? "账号未连接" : "账号验证中");
  }
  if (sms && smsRequested && !(previous.step === "sms" && previous.smsRequested)) el("code").focus();
  else if (step !== previous.step && !idle) el("panel-title").focus({preventScroll: true});
}

async function run(work, quiet = false) {
  if (busy) return;
  busy = true;
  const buttons = quiet ? [] : document.querySelectorAll("button");
  for (const button of buttons) button.disabled = true;
  if (!quiet) notice("");
  try {
    await work();
  } catch (error) {
    if (["no_login", "login_expired", "verification_limit", "browser_closed", "browser_timeout",
         "browser_unavailable", "invalid_attempt_token", "authorization_failed"].includes(error.message)) {
      attempt = "";
      render({step: "idle"});
    }
    notice(messages[error.message] || "暂时无法完成操作，请稍后再试。", true);
  } finally {
    busy = false;
    for (const button of buttons) button.disabled = false;
  }
}

function normalizedPhone(input) {
  return input.trim().match(/^(?:\+?86)?(1[3-9][0-9]{9})$/)?.[1];
}

el("choose-login").addEventListener("click", () => switchEntry(false));
el("choose-key").addEventListener("click", () => switchEntry(true));

el("login").addEventListener("submit", event => {
  event.preventDefault();
  run(async () => {
    phone = normalizedPhone(el("phone").value);
    if (!phone) throw new Error("invalid_phone");
    const password = el("password").value;
    el("password").value = "";
    notice("正在连接华为账号。");
    const result = await post("api/auth/start", {phone, password});
    attempt = result.attemptToken;
    render(result);
    notice("");
  });
});

el("reuse-form").addEventListener("submit", event => {
  event.preventDefault();
  const number = normalizedPhone(el("bound-phone").value);
  if (!number) return notice(messages.invalid_phone, true);
  const key = el("saved-key").value.trim();
  if (!/^hh_[A-Za-z0-9_-]{43}$/.test(key)) return notice("请核对查询 API Key 的格式。", true);
  phone = number;
  el("saved-key").value = "";
  notice("");
  render({step: "connected", apiKey: key, account: {phone: phone.slice(0, 3) + "****" + phone.slice(-4)}}, true);
});

el("send").addEventListener("click", () => run(async () => {
  needsStatus = true;
  notice("正在请求短信验证码。");
  const result = await post("api/auth/send", {}, attempt);
  needsStatus = false;
  render(result);
  notice(result.smsRequested ? "已请求短信，请查看本人手机。" : "");
}));

el("verify").addEventListener("submit", event => {
  event.preventDefault();
  run(async () => {
    const code = el("code").value;
    el("code").value = "";
    needsStatus = true;
    notice("正在验证短信验证码。");
    const result = await post("api/auth/verify", {code}, attempt);
    needsStatus = false;
    render(result);
    notice(result.step === "sms" ? "请核对验证码和有效期，再试一次。" : "", result.step === "sms");
  });
});

el("cancel").addEventListener("click", () => run(async () => {
  await post("api/auth/cancel", {}, attempt);
  attempt = "";
  el("code").value = "";
  render({step: "idle"});
}));

el("show-key").addEventListener("click", () => showKey(el("api-key").type === "password"));
el("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(apiKey);
    notice("已复制查询 API Key。");
  } catch {
    if (!apiKey) return;
    showKey(true);
    el("api-key").select();
    notice("查询 API Key 已选中，可以手动复制。");
  }
});

el("query").addEventListener("submit", event => {
  event.preventDefault();
  run(async () => {
    clearDownload();
    notice("正在读取华为数据，可能需要几分钟。");
    const body = {phone, days: Number(el("days").value)};
    if (el("types").value === "common") body.types = [7, 9, 500044];
    const {data, blob} = await post("api/v1/health", body, apiKey, {download: true});
    const result = data.manifest;
    const complete = result.status === "complete";
    downloadURL = URL.createObjectURL(blob);
    el("download").href = downloadURL;
    el("coverage").dataset.coverage = complete ? "complete" : "partial";
    el("coverage").textContent = complete ? "完整覆盖" : "部分覆盖";
    el("result-range").textContent = result.rangeStart && result.rangeEnd
      ? `${result.rangeStart.slice(0, 10)} 至 ${result.rangeEnd.slice(0, 10)}（北京时间）` : "";
    el("datasets-count").textContent = Object.keys(data.datasets).length;
    el("issues-count").textContent = Array.isArray(result.issues) ? result.issues.length : "—";
    el("available").hidden = true;
    el("results").hidden = false;
    accountStatus("ready", el("query-phone").value);
    notice(complete ? "查询结果已就绪。" : "查询结果已就绪，覆盖范围见 JSON 中的 manifest。");
    el("download").focus();
  });
});

el("reset").addEventListener("click", () => {
  apiKey = "";
  phone = "";
  for (const input of ["api-key", "query-phone", "phone", "bound-phone", "code"]) el(input).value = "";
  showKey(false);
  clearDownload();
  notice("");
  render({step: "idle"});
  el(el("login").hidden ? "bound-phone" : "phone").focus();
});

setInterval(() => {
  const {step, canSend, smsRequested} = state;
  if (attempt && (needsStatus || step === "waiting" || (step === "sms" && !canSend && !smsRequested))) {
    run(async () => {
      const result = await post("api/auth/status", {}, attempt);
      needsStatus = false;
      render(result);
      if (result.step === "connected" || (result.smsRequested && !smsRequested)) notice("");
    }, true);
  }
}, 3000);
