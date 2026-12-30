// Musings page: topics from /api/musings, filtered in the browser.
(function () {
  "use strict";
  const list = document.getElementById("mu-topics");
  const search = document.getElementById("mu-search");
  const space = document.getElementById("mu-space");
  const category = document.getElementById("mu-category");
  const tag = document.getElementById("mu-tag");
  const count = document.getElementById("mu-count");
  let topics = [];

  // Text is only ever set with textContent: the words are not trusted as HTML.
  function element(name, className, text) {
    const node = document.createElement(name);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function options(select, label, values) {
    select.replaceChildren(new Option(label, ""));
    [...new Set(values.filter(Boolean))].sort().forEach((v) => select.add(new Option(v, v)));
  }

  function matches(topic) {
    const text = [topic.title, topic.category, topic.tags.join(" "), topic.abstract,
      ...topic.entries.map((e) => e.words)].join("\n").toLowerCase();
    return (!space.value || topic.space === space.value)
      && (!category.value || topic.category === category.value)
      && (!tag.value || topic.tags.includes(tag.value))
      && search.value.toLowerCase().split(/\s+/).every((word) => text.includes(word));
  }

  function card(topic) {
    const node = element("article", "panel mu-topic");
    node.append(
      element("h2", "", topic.title),
      element("div", "mu-meta", [topic.space, topic.category, topic.tags.map((t) => "#" + t).join(" "),
        "updated " + topic.updated.slice(0, 10)].filter(Boolean).join(" \u00b7 ")),
      element("p", "mu-abstract", topic.abstract),
    );
    const details = element("details");
    details.open = Boolean(search.value);
    details.append(element("summary", "", topic.entries.length + (topic.entries.length === 1 ? " entry" : " entries")));
    topic.entries.forEach((entry) => {
      const block = element("div", "mu-entry");
      block.append(element("div", "mu-meta", entry.when.slice(0, 16)), element("div", "", entry.words));
      details.append(block);
    });
    node.append(details);
    return node;
  }

  function show() {
    const found = topics.filter(matches);
    count.textContent = found.length + " of " + topics.length;
    list.replaceChildren(...found.map(card));
    if (!found.length) list.append(element("p", "cl-muted", topics.length ? "Nothing matches." : "No musings yet."));
  }

  [search, space, category, tag].forEach((control) => control.addEventListener("input", show));

  fetch("/api/musings", { cache: "no-store" })
    .then((response) => response.json())
    .then((data) => {
      if (data.error) throw new Error(data.error);
      topics = data.topics;
      options(category, "All categories", topics.map((t) => t.category));
      options(tag, "All tags", topics.flatMap((t) => t.tags));
      show();
    })
    .catch((error) => list.replaceChildren(element("p", "cl-muted", error.message)));
})();
