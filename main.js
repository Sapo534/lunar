"use strict";

const paths = {
  book: "M12 6Q8 3 2 5v15q6-2 10 1 4-3 10-1V5q-6-2-10 1v15",
  terminal: "M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2ZM6 9l3 3-3 3m6 0h5",
  image: "M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2ZM3 17l5-5 4 4 4-5 5 5M14 8a1 1 0 1 0 2 0 1 1 0 1 0-2 0",
  spark: "M10 3Q9 12 2 13q7 1 8 9 1-8 8-9-7-1-8-10Zm9-1v6m-3-3h6m-3 12v4m-2-2h4",
  keyboard: "M4 5h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2Zm2 4h.1M10 9h.1M14 9h.1M18 9h.1M6 12h.1M10 12h.1M14 12h.1M18 12h.1M8 15h8",
  palette: "M12 22A10 10 0 1 1 22 12q0 4-4 4h-3q-2 0-1 3t-2 3ZM6 12h.6M9 7.5h.6M14 6.5h.6M17 11h.6",
  layers: "m2 7 10-5 10 5-10 5Zm0 5 10 5 10-5M2 17l10 5 10-5",
  panel: "M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2ZM3 9h18",
  windows: "M8 8V4h13v13h-4M3 8h13v13H3Zm0 4h13",
  mountains: "M2 20 9 6l4 8 3-5 6 11ZM15 4a1.5 1.5 0 1 0 3 0 1.5 1.5 0 1 0-3 0",
  monitor: "M4 3h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V5q0-2 2-2ZM12 17v4m-5 0h10",
  curve: "M3 18h3v3H3zM18 3h3v3h-3zM6 19C14 19 10 5 18 5M4 18V7m-2 0h4m14-1v11m-2 0h4",
  grid: "M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z",
  type: "M4 8V4h16v4m-8-4v16m-4 0h8",
  clipboard: "M8 4H5v18h14V4h-3M8 2h8v5H8Zm1 10h6m-6 4h4",
  shield: "M12 2q4 3 8 3v7q0 6-8 10-8-4-8-10V5q4 0 8-3Z",
  refresh: "M21 4v6h-6m6 0a9 9 0 0 0-16-4M3 20v-6h6m-6 0a9 9 0 0 0 16 4",
  archive: "M2 3h20v5H2Zm2 5v13h16V8m-11 5h6",
  trash: "M3 6h18M9 6V3h6v3m-10 0 1 15h12l1-15m-9 4v7m4-7v7",
  help: "M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0m7-3a3 3 0 1 1 5 2q-2 1-2 3m0 3h.1",
  down: "m6 9 6 6 6-6",
  copy: "M9 9h12v12H9zM5 15H3V3h12v2",
  done: "m4 12 5 5L20 6",
};

const $ = selector => document.querySelector(selector);
const articles = [...document.querySelectorAll("article")];
const sidebar = $("#sidebar");
const contents = $("#contents");
const finder = $("#finder");
const viewer = $("#viewer");
const input = $("#finder input");
const root = document.documentElement;
const t = (en, ru) => root.lang === "ru" ? ru : en;
const title = page => page.querySelector("h1").textContent;

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", paths[name]);
  svg.append(path);
  return svg;
}

function link(parent, target, label) {
  const a = document.createElement("a");
  a.href = "#" + target.id;
  a.textContent = label;
  parent.append(a);
  return a;
}

function menu(open) {
  sidebar.classList.toggle("open", open);
  $("#menu").setAttribute("aria-expanded", String(open));
}

function highlight() {
  const links = [...contents.children];
  const active = links.findLast(a => $(a.hash).getBoundingClientRect().top <= 110) || links[0];
  // On short pages the last few headings cannot scroll up to the header.
  const atBottom = window.scrollY + innerHeight >= root.scrollHeight - 1;
  const target = atBottom && links.find(a => a.hash === location.hash);
  for (const a of links) {
    if (a === (target || active)) a.setAttribute("aria-current", "location");
    else a.removeAttribute("aria-current");
  }
}

function navigate() {
  const target = document.getElementById(location.hash.slice(1));
  const page = target?.closest("article") || articles[0];
  for (const article of articles) article.hidden = article !== page;
  document.title = `${title(page)} · Lunar`;
  menu(false);
  const selected = sidebar.querySelector(`[href="#${page.id}"]`);
  sidebar.querySelector("[aria-current]")?.removeAttribute("aria-current");
  selected.setAttribute("aria-current", "page");
  selected.parentElement.open = true;
  selected.scrollIntoView({block: "nearest"});

  contents.replaceChildren();
  for (const h of page.querySelectorAll("h2")) link(contents, h, h.textContent);
  const i = articles.indexOf(page);
  const pager = $("#pager");
  pager.replaceChildren();
  if (i > 0) link(pager, articles[i - 1], "← " + title(articles[i - 1]));
  if (articles[i + 1]) link(pager, articles[i + 1], title(articles[i + 1]) + " →").className = "next";
  if (target?.matches("h2")) target.scrollIntoView();
  else window.scrollTo(0, 0);
  highlight();
}

function language(lang) {
  root.lang = lang;
  $("#lang span").textContent = lang.toUpperCase();
  $("#lang").ariaLabel = t("Switch to Russian", "Переключить на английский");
  $("#theme").ariaLabel = t("Toggle theme", "Сменить тему");
  $("#menu").ariaLabel = t("Menu", "Меню");
  $("#viewer").ariaLabel = t("Screenshot", "Снимок экрана");
  $("#viewer button").ariaLabel = t("Close", "Закрыть");
  $("#sidebar").ariaLabel = t("Documentation", "Документация");
  $("#pager").ariaLabel = t("Adjacent pages", "Соседние страницы");
  $("#contents").ariaLabel = t("On this page", "На этой странице");
  input.placeholder = t("Search docs", "Поиск по сайту");
  input.ariaLabel = finder.ariaLabel = $("#search").ariaLabel = input.placeholder;
  for (const element of document.querySelectorAll("[data-ru]")) {
    element.dataset.en ??= element.textContent;
    element.textContent = t(element.dataset.en, element.dataset.ru);
  }
  for (const button of document.querySelectorAll("pre button")) {
    button.ariaLabel = t("Copy command", "Скопировать команду");
  }
  sidebar.replaceChildren();
  let group;
  for (const page of articles) {
    if (page.dataset.group) {
      group = document.createElement("details");
      group.open = true;
      const summary = document.createElement("summary");
      summary.append(t(page.dataset.group, page.dataset.groupRu), icon("down"));
      group.append(summary);
      sidebar.append(group);
    }
    link(group, page, title(page)).prepend(icon(page.dataset.icon));
  }
  navigate();
}

function search() {
  const matches = $("#finder nav");
  matches.replaceChildren();
  const q = input.value.trim().toLowerCase();
  for (const page of articles) {
    if (page.textContent.toLowerCase().includes(q)) link(matches, page, title(page));
  }
  if (!matches.childElementCount) matches.textContent = t("No matches", "Ничего не найдено");
}

$("#search").onclick = () => {
  menu(false);
  input.value = "";
  search();
  finder.showModal();
  input.focus();
};
input.oninput = search;
input.onkeydown = event => {
  const first = $("#finder a");
  if (event.key === "Enter") first?.click();
  if (event.key === "ArrowDown" && first) {
    event.preventDefault();
    first.focus();
  }
};
finder.onclick = event => {
  if (event.target === finder || event.target.closest("a")) finder.close();
};
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && sidebar.classList.contains("open")) {
    menu(false);
    $("#menu").focus();
  }
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    if (!viewer.open && !finder.open) $("#search").click();
  }
});

for (const image of document.querySelectorAll("article img")) {
  image.tabIndex = 0;
  image.role = "button";
  image.onclick = () => {
    $("#viewer img").src = image.src;
    $("#viewer img").alt = image.alt;
    viewer.showModal();
  };
  image.onkeydown = event => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      image.click();
    }
  };
}
viewer.onclick = () => viewer.close();

for (const code of document.querySelectorAll("pre code")) {
  code.classList.toggle("multi", code.textContent.includes("\n"));
  const button = document.createElement("button");
  button.append(icon("copy"));
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(code.textContent);
      button.replaceChildren(icon("done"));
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      button.textContent = "Ctrl+C";
    }
    setTimeout(() => button.replaceChildren(icon("copy")), 1800);
  };
  code.after(button);
}

$("#menu").onclick = () => {
  menu(!sidebar.classList.contains("open"));
  if (sidebar.classList.contains("open")) sidebar.querySelector("[aria-current]").focus();
};
document.addEventListener("click", event => {
  if (!event.target.closest("#menu, #sidebar") || event.target.closest("a")) menu(false);
});
window.addEventListener("hashchange", navigate);
window.addEventListener("scroll", highlight, {passive: true});
$("#lang").onclick = () => {
  language(t("ru", "en"));
  try { localStorage.setItem("lunar.lang", root.lang); } catch {}
};
$("#theme").onclick = () => {
  const light = root.classList.toggle("light");
  $("#theme").setAttribute("aria-pressed", String(light));
  try { localStorage.setItem("lunar.light", String(light)); } catch {}
};
for (const svg of document.querySelectorAll("svg:not([viewBox])")) svg.setAttribute("viewBox", "0 0 24 24");
let initialLanguage = "en";
try {
  if (localStorage.getItem("lunar.lang") === "ru") initialLanguage = "ru";
  if (localStorage.getItem("lunar.light") === "true") $("#theme").click();
} catch {}
language(initialLanguage);
