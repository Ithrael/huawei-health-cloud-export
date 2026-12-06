const statusMessage = document.querySelector("#copy-status");
const apiBase = new URL(".", window.location.href);

if (apiBase.pathname !== "/") {
  const onlineApi = document.querySelector("#online-api");
  onlineApi.querySelector("code").textContent = apiBase.href.slice(0, -1);
  onlineApi.hidden = false;
}

for (const button of document.querySelectorAll(".copy")) {
  let reset;
  button.addEventListener("click", async () => {
    const code = button.closest("figure").querySelector("code");
    try {
      await navigator.clipboard.writeText(code.textContent);
      button.textContent = "已复制";
      statusMessage.textContent = "已复制请求示例";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      button.textContent = "已选中";
      statusMessage.textContent = "已选中请求示例，请手动复制";
    }
    clearTimeout(reset);
    reset = setTimeout(() => {
      button.textContent = "复制";
      statusMessage.textContent = "";
    }, 1800);
  });
}
