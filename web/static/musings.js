// Musings page: topics from /api/musings, filtered in the browser.
(function () {
  "use strict";
  const list = document.getElementById("mu-topics");
  const search = document.getElementById("mu-search");
  const space = document.getElementById("mu-space");
  const category = document.getElementById("mu-category");
  const tag = document.getElementById("mu-tag");
  const priority = document.getElementById("mu-priority");
  const state = document.getElementById("mu-status");
  const sort = document.getElementById("mu-sort");
  const hideProgress = document.getElementById("mu-hide-progress");
  const count = document.getElementById("mu-count");
  // Highest first.
  const priorities = ["urgent", "high", "medium", "low", "none"];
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

  function inProgress(topic) {
    return Boolean(topic.started) && !topic.completed;
  }

  function matches(topic) {
    // "#5" finds that musing only, whatever the dropdowns are set to.
    const wanted = /^#(\d+)$/.exec(search.value.trim());
    if (wanted) return topic.id === Number(wanted[1]);
    const text = [topic.title, topic.category, topic.tags.join(" "), topic.abstract,
      ...topic.entries.map((e) => e.words)].join("\n").toLowerCase();
    return (!space.value || topic.space === space.value)
      && (!category.value || topic.category === category.value)
      && (!tag.value || topic.tags.includes(tag.value))
      && (!priority.value || topic.priority === priority.value)
      // "Open" is everything not done, in progress included.
      && (!state.value || states[state.value](topic))
      && !(hideProgress.checked && !hideProgress.disabled && inProgress(topic))
      && search.value.toLowerCase().split(/\s+/).every((word) => text.includes(word));
  }

  // The status filter's choices.
  const states = {
    open: (topic) => !topic.completed,
    progress: inProgress,
    done: (topic) => Boolean(topic.completed),
  };

  // Sorting is stable and the server sends newest update first, so other ties stay that way.
  const orders = {
    // Within a priority, the longest waiting comes first.
    priority: (a, b) => priorities.indexOf(a.priority) - priorities.indexOf(b.priority)
      || a.created.localeCompare(b.created),
    newest: () => 0,
    oldest: (a, b) => a.updated.localeCompare(b.updated),
    // A musing without a number goes last.
    number: (a, b) => (a.id || Infinity) - (b.id || Infinity) || 0,
    title: (a, b) => a.title.localeCompare(b.title),
  };

  // The button that copies the musing's Claude Code prompt.
  function promptButton(topic) {
    const label = "Copy Claude Code prompt";
    const button = element("button", "mu-copy", label);
    button.type = "button";
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(topic.prompt);
        button.textContent = "Copied";
        setTimeout(() => { button.textContent = label; }, 1500);
      } catch (_) {
        // No clipboard access (e.g. plain HTTP): show it, selected, to copy by hand.
        const box = element("textarea", "mu-prompt", topic.prompt);
        box.readOnly = true;
        box.setAttribute("aria-label", "Claude Code prompt");
        button.replaceWith(box);
        box.select();
      }
    });
    return button;
  }

  function card(topic) {
    const node = element("article", topic.completed ? "panel mu-topic mu-done" : "panel mu-topic");
    const title = element("h2", "");
    if (topic.id) title.append(element("span", "mu-id", "#" + topic.id), " ");
    title.append(topic.title, " ", element("span", "mu-badge mu-priority-" + topic.priority,
      topic.priority[0].toUpperCase() + topic.priority.slice(1)));
    if (inProgress(topic)) title.append(" ", element("span", "mu-badge mu-started", "In progress"));
    if (topic.completed) title.append(" ", element("span", "mu-badge", "Done " + topic.completed.slice(0, 10)));
    node.append(
      title,
      element("div", "mu-meta", [topic.space, topic.category, topic.tags.map((t) => "#" + t).join(" "),
        "updated " + topic.updated.slice(0, 10)].filter(Boolean).join(" \u00b7 ")),
      element("p", "mu-abstract", topic.abstract),
      topic.prompt ? promptButton(topic) : element("p", "cl-muted", "Claude Code prompt not written yet."),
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
    // Only a list with open musings in it can have in progress ones to hide.
    hideProgress.disabled = !["", "open"].includes(state.value);
    const found = topics.filter(matches).sort(orders[sort.value]);
    count.textContent = found.length + " of " + topics.length;
    list.replaceChildren(...found.map(card));
    if (!found.length) list.append(element("p", "cl-muted", topics.length ? "Nothing matches." : "No musings yet."));
  }

  [search, space, state, hideProgress, priority, category, tag, sort].forEach((control) => control.addEventListener("input", show));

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
