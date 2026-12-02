const el = id => document.getElementById(id);
const errors = {
  invalid_phone: "请输入中国大陆手机号，可带 +86 区号。",
  invalid_password: "请输入华为账号密码。",
  invalid_code: "请输入本次收到的六位短信验证码。",
  account_mismatch: "手机号或华为账号与已绑定账号不一致。",
  login_in_progress: "已有一次登录正在进行。",
  no_login: "登录已结束，请重新开始。",
  login_expired: "这次登录已超时，请重新开始。",
  browser_unavailable: "无法启动华为登录窗口，请检查 Node.js、Playwright 和浏览器。",
  browser_timeout: "华为登录窗口响应超时，请重新开始。",
  browser_closed: "华为登录窗口已关闭，请重新开始。",
  browser_step_failed: "请在华为窗口检查登录或验证提示。",
  authorization_failed: "华为授权失败，请重新登录。",
  session_validation_failed: "华为会话校验未完成，请检查网络和账号区域后重试。",
  sms_unavailable: "请在华为窗口查看短信验证状态。",
  query_in_progress: "有查询或续期正在进行，请稍后再试。",
};

let view = "login";
let busy = false;
let connected = false;
const dateFormat = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
  hourCycle: "h23",
});

function notice(message, error = false) {
  el("notice").hidden = !message;
  el("notice").textContent = message;
  el("notice").dataset.error = error;
}

function show(next) {
  view = next;
  for (const id of ["login", "pending", "connected"]) el(id).hidden = id !== next;
  el("back").hidden = next !== "login" || !connected;
  el("panel-title").textContent = {
    login: "连接华为账号", pending: "完成华为验证", connected: "查询接口",
  }[next];
}

async function request(action, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const response = await fetch("/api/manage/" + action, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function account(status) {
  connected = status.connected;
  el("account").textContent = status.connected ? status.phone : "未连接";
  el("renewal").textContent = status.connected ? {
    ready: "已安排", retrying: "等待重试", reauth_required: "需要重新登录",
  }[status.renewal] : "等待登录";
  el("refresh-at").textContent = status.renewal === "ready" ? dateFormat.format(status.refreshAt * 1000) : "—";
}

function showKey(key) {
  el("api-key").value = key;
  el("key-row").hidden = false;
}

function update(result) {
  if (result.step === "connected") {
    account(result.account);
    show("connected");
    if (result.apiKey) showKey(result.apiKey);
    notice("华为会话已保存。");
    return;
  }
  if (result.step === "idle") {
    show(connected ? "connected" : "login");
    return;
  }
  show("pending");
  const sms = result.step === "sms";
  el("verify").hidden = !sms;
  el("send").hidden = !result.canSend;
  el("instructions").textContent = sms
    ? "在华为窗口确认掩码对应本人手机号。收到短信后，在这里填写验证码。"
    : "请在弹出的华为窗口查看验证要求。选择本人手机号后，回这里填写短信验证码。";
}

async function run(action, body = {}, quiet = false) {
  if (busy) return;
  busy = true;
  const buttons = [...document.querySelectorAll("button")];
  buttons.forEach(button => { button.disabled = true; });
  if (!quiet) notice(action === "start" ? "正在打开华为登录窗口…" : "");
  try {
    const result = await request(action, body);
    if (action === "rotate-key") {
      showKey(result.apiKey);
      notice("新 API Key 已签发，原 Key 已失效。");
    } else {
      update(result);
      if (action === "send" && result.step === "sms") notice("已请求短信，请查看本人手机。");
    }
  } catch (error) {
    if (["no_login", "login_expired", "browser_closed", "authorization_failed",
         "browser_timeout", "browser_unavailable", "session_validation_failed"].includes(error.message)) {
      show("login");
    }
    notice(errors[error.message] ?? "本地服务暂时无法完成请求，请稍后重试。", true);
  } finally {
    busy = false;
    buttons.forEach(button => { button.disabled = false; });
  }
}

el("login").addEventListener("submit", event => {
  event.preventDefault();
  if (busy) return;
  const password = el("password").value;
  el("password").value = "";
  run("start", { phone: el("phone").value, password });
});
el("verify").addEventListener("submit", event => {
  event.preventDefault();
  if (busy) return;
  const code = el("code").value;
  el("code").value = "";
  run("verify", { code });
});
el("send").addEventListener("click", () => run("send"));
el("cancel").addEventListener("click", () => {
  el("code").value = "";
  run("cancel");
});
el("rotate").addEventListener("click", () => run("rotate-key"));
el("back").addEventListener("click", () => {
  notice("");
  show("connected");
});
el("reconnect").addEventListener("click", () => {
  show("login");
  el("phone").focus();
});
el("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(el("api-key").value);
    notice("API Key 已复制。");
  } catch {
    el("api-key").select();
    notice("请选择并手动复制 API Key。", true);
  }
});

async function readStatus(initial = false) {
  try {
    const status = await request("status");
    account(status);
    if (initial && status.loginInProgress) {
      show("pending");
      await run("status", {}, true);
    } else if (initial && status.connected) {
      show("connected");
    }
  } catch {
    if (initial) notice("无法读取本地服务状态。", true);
  }
}

readStatus(true);
setInterval(() => {
  if (view === "pending") run("status", {}, true);
}, 1800);
setInterval(() => {
  if (!busy) readStatus();
}, 10000);
