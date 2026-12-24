import { copyText } from "./copy-text";

for (const pre of document.querySelectorAll<HTMLPreElement>(".body pre:not(:has(.language-mermaid))")) {
  const box = document.createElement("div");
  box.className = "code";
  pre.replaceWith(box);

  const button = document.createElement("button");
  button.type = "button";
  button.className = "copy";
  button.textContent = "복사";
  button.setAttribute("aria-label", "코드 복사");
  const status = document.createElement("span");
  status.className = "sr-only";
  status.setAttribute("role", "status");
  box.append(pre, button, status);

  let timer = 0;
  button.addEventListener("click", async () => {
    let message = "복사됨";
    try {
      await navigator.clipboard.writeText(copyText(pre.textContent ?? "", pre.dataset.language));
    } catch {
      message = "복사 실패";
    }
    button.textContent = status.textContent = message;
    clearTimeout(timer);
    timer = window.setTimeout(() => {
      button.textContent = "복사";
      status.textContent = "";
    }, 1500);
  });
}
