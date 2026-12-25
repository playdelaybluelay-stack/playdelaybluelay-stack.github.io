const blocks = [...document.querySelectorAll<HTMLElement>("pre:has(> .language-mermaid)")].map((pre) => ({
  source: pre.textContent ?? "",
  current: pre as HTMLElement,
}));

/** 테마에 따라 달라지는 CSS 변수를 Mermaid가 읽을 수 있는 색으로 푼다 */
function color(name: string) {
  const probe = document.createElement("span");
  probe.style.color = `var(${name})`;
  document.body.append(probe);
  const value = getComputedStyle(probe).color;
  probe.remove();
  return value;
}

let run = 0;
async function draw() {
  const id = ++run;
  const { default: mermaid } = await import("mermaid");
  await document.fonts.ready;
  const [background, foreground, muted, secondary, brand] = ["--background", "--foreground", "--muted", "--secondary", "--brand"].map(color);
  mermaid.initialize({
    startOnLoad: false,
    suppressErrorRendering: true,
    theme: "base",
    themeVariables: {
      fontFamily: getComputedStyle(document.body).fontFamily,
      fontSize: "14px",
      background: muted,
      primaryColor: background,
      primaryTextColor: foreground,
      primaryBorderColor: brand,
      secondaryColor: secondary,
      tertiaryColor: secondary,
      lineColor: brand,
      textColor: foreground,
      edgeLabelBackground: muted,
    },
  });
  for (const [i, block] of blocks.entries()) {
    try {
      const { svg } = await mermaid.render(`mermaid-${id}-${i}`, block.source);
      if (id !== run) return;
      const figure = document.createElement("div");
      figure.className = "mermaid";
      figure.innerHTML = svg;
      figure.tabIndex = 0;
      figure.setAttribute("role", "group");
      figure.setAttribute("aria-label", "다이어그램");
      const image = figure.querySelector("svg")!;
      // accTitle을 쓰지 않은 다이어그램은 안에 적힌 글자를 이름으로 읽는다
      if (!image.hasAttribute("aria-labelledby")) {
        const labels = [...image.querySelectorAll("foreignObject, text")].map((e) => e.textContent?.trim()).filter(Boolean);
        image.setAttribute("aria-label", labels.join(", ") || "다이어그램");
      }
      // 좁은 화면에서는 글자가 읽힐 만큼만 줄이고 옆으로 스크롤한다
      image.style.minWidth = `min(${image.style.maxWidth || "100%"}, 560px)`;
      block.current.replaceWith(figure);
      block.current = figure;
    } catch (error) {
      // 문법이 틀리면 코드를 그대로 둔다
      console.error(error);
    }
  }
}

draw();
document.addEventListener("themechange", draw);
