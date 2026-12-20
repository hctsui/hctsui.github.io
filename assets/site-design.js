(() => {
  "use strict";
  // Apply the approved presentation to the current CMS-rendered content.
  // Keep the original nodes and links so delegated interactions still work.
  const zh = document.documentElement.lang.toLowerCase().startsWith("zh");
  document.querySelectorAll(".site-header .site-nav").forEach(nav => {
    const search = nav.querySelector(":scope > .site-search");
    const language = nav.querySelector(":scope > .language-toggle");
    if (!search || !language) return;
    const tools = document.createElement("div");
    tools.className = "f07-header-tools";
    nav.append(tools);
    tools.append(search, language);
  });
  document.querySelectorAll(".site-footer .footer-center").forEach(center => {
    const foot = center.closest(".site-footer");
    const panel = foot.closest(".not-found-language");
    const lang = panel ? panel.dataset.language === "zh" : zh;
    const target = panel ? panel.querySelector(".site-header, main") :
      document.getElementById("top") || document.querySelector(".site-header, main");
    if (!target) return;
    if (!target.id) target.id = panel ? "top-" + panel.dataset.language : "top";
    const link = document.createElement("a");
    link.href = "#" + target.id;
    link.textContent = lang ? "回到頁首" : "Back to top";
    center.append(link);
  });

  const publicationPage = document.querySelector("body[data-page=publications] main");
  if (publicationPage) {
    publicationPage.classList.add("studio-papers");
    decoratePublications(publicationPage);
  }
  const main = document.querySelector("body[data-page=home] main");
  if (!main) return;
  const hero = main.querySelector(".home-hero");
  const copy = hero?.querySelector(".home-hero-copy");
  const image = hero?.querySelector("figure.home-portrait");
  if (!copy || !image) return;
  const overview = main.querySelector(".home-overview");
  const contact = main.querySelector("#contact");
  const papers = overview?.querySelector(".home-publications");
  const events = overview?.querySelector(".home-upcoming");

  let about = main.querySelector("#about");
  if (!about) {
    about = document.createElement("section");
    about.id = "about";
    const heading = document.createElement("h2");
    heading.className = "sr-only";
    heading.textContent = zh ? "關於我" : "About me";
    const text = document.createElement("p");
    text.innerHTML = zh
      ? "我的研究興趣包括算術幾何、超越數論、函數體算術與多重 zeta 值，尤其關注這些領域的交會。我用 <i>t</i>-模組與 <i>t</i>-動機研究函數體上自然出現的算術結構，以及相關的特殊函數與特殊值，例如多重 polylogarithms 和 zeta 值。"
      : "I am interested in arithmetic geometry, transcendence theory, function field arithmetic, and multiple zeta values, especially where these areas intersect. I use <i>t</i>-modules and <i>t</i>-motives to study the arithmetic structures that arise over function fields, as well as related special functions and values, such as multiple polylogarithms and zeta values.";
    about.append(heading, text);
  }
  copy.classList.add("studio-intro");
  copy.querySelector("h1")?.classList.add("studio-name");
  image.classList.add("studio-photo");
  about.classList.add("studio-about");
  contact?.classList.add("studio-contact");
  if (hero.id && !copy.id) copy.id = hero.id;
  const mast = document.createElement("div");
  mast.className = "v23-masthead";
  hero.before(mast);
  mast.append(copy, image);
  const actions = copy.querySelector(".home-actions");
  const role = copy.querySelector(".home-role");
  const dept = copy.querySelector(".home-affiliation");
  const advisor = copy.querySelector(".home-advisor");
  const kicker = copy.querySelector(".home-kicker");
  if (dept) kicker?.remove();
  const byline = document.createElement("div");
  byline.className = "h07-ident";
  const details = [role, dept, advisor].filter(Boolean);
  if (details.length) {
    details[0].before(byline);
    byline.append(...details);
  }
  if (actions) actions.before(about);
  else copy.append(about);
  hero.remove();
  main.dataset.studio = "";
  if (papers) {
    papers.classList.add("studio-papers");
    overview.before(papers);
  }
  if (events) {
    events.classList.add("studio-events");
    overview.before(events);
  }
  // The overview wrapper is structural. Preserve it if future templates add content.
  if (overview && !overview.querySelector(".home-overview-grid")?.children.length &&
      !overview.querySelector(".home-publications, .home-upcoming")) {
    const grid = overview.querySelector(".home-overview-grid");
    if (grid && !grid.textContent.trim() && !overview.textContent.trim()) overview.remove();
  }
  const heading = events?.querySelector(":scope > h2");
  const all = events?.querySelector(':scope > a.text-link[href="activities.html"]');
  if (heading && all) {
    const row = document.createElement("div");
    row.className = "home-section-head e07-events-head";
    heading.before(row);
    row.append(heading, all);
  }
  decoratePublications(papers);

  function decoratePublications(scope) {
    scope?.querySelectorAll(".publication").forEach(article => {
      const title = article.querySelector("h3");
      if (!title) return;
      const venue = article.querySelector(".venue");
      const journal = venue?.querySelector(":scope > strong");
      const label = document.createElement("p");
      label.className = "t07-journal";
      if (journal?.textContent.trim()) {
        label.dataset.kind = "journal";
        label.append(journal);
        if (!venue.textContent.trim() && !venue.children.length) venue.remove();
      } else {
        label.dataset.kind = "preprint";
        label.textContent = "Preprint";
      }
      const meta = document.createElement("div");
      meta.className = "t07-paper-meta";
      const year = article.querySelector(":scope > .pub-year");
      if (year) meta.append(year);
      meta.append(label);
      title.before(meta);
      const pdf = [...article.querySelectorAll(".pub-links a[href]")].find(link => {
        const url = new URL(link.href);
        return /^https?:$/.test(url.protocol) && /\.pdf$/i.test(url.pathname);
      });
      if (pdf && !title.querySelector("a")) {
        const link = document.createElement("a");
        link.className = "t07-pdf-title";
        for (const name of ["href", "target", "rel", "download"]) {
          if (pdf.hasAttribute(name)) link.setAttribute(name, pdf.getAttribute(name));
        }
        link.append(...title.childNodes);
        title.append(link);
      }
    });
    scope?.querySelectorAll(".citation-panel").forEach(panel => {
      const tabs = panel.querySelector(".citation-format-tabs");
      const close = panel.querySelector("[data-citation-close]");
      const header = panel.querySelector(".citation-panel-header");
      if (!tabs || !close || !header) return;
      const copies = [...panel.querySelectorAll("[data-copy-citation]")];
      for (const copy of copies) {
        const format = copy.closest("[data-citation-view]")?.dataset.citationView;
        if (format) copy.dataset.t07Copy = format;
      }
      header.classList.add("t07-citation-tools");
      const actions = document.createElement("div");
      actions.className = "t07-citation-actions";
      actions.append(...copies, close);
      header.replaceChildren(tabs, actions);
    });
  }
})();
