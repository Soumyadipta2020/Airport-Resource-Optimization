document.addEventListener("DOMContentLoaded", () => {
  document.addEventListener("click", (event) => {
    const configTab = event.target.closest(".config-tab-button");
    if (!configTab) return;
    const selected = configTab.dataset.tab;
    document.querySelectorAll(".config-tab-button").forEach((button) => {
      button.classList.toggle("active", button.dataset.tab === selected);
    });
    document.querySelectorAll(".config-tab-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.dataset.tab === selected);
    });
  });

  const drawer = document.getElementById("decision-drawer");
  const queueButtons = document.querySelectorAll(".queue-toggle, .queue-caret");

  queueButtons.forEach((button) => {
    button.addEventListener("click", () => {
      drawer.classList.toggle("expanded");
      const expanded = drawer.classList.contains("expanded");
      drawer.querySelector(".queue-toggle")?.setAttribute("aria-expanded", String(expanded));
    });
  });

  document.getElementById("trigger-disruption")?.addEventListener("click", () => {
    document.getElementById("airport-map")?.classList.add("disruption-pulse");
    drawer.classList.add("expanded");
    window.setTimeout(() => {
      document.getElementById("airport-map")?.classList.remove("disruption-pulse");
    }, 900);
  });

  document.getElementById("staff-toggle")?.addEventListener("click", (event) => {
    const button = event.currentTarget;
    button.classList.toggle("active");
    button.textContent = button.classList.contains("active")
      ? "♙  Staff overlay on"
      : "♙  Staff overlay off";
    document.body.classList.toggle("staff-overlay-off", !button.classList.contains("active"));
  });

  const timeline = document.querySelector(".timeline-range");
  const paintTimeline = () => {
    if (!timeline) return;
    const min = Number(timeline.min);
    const max = Number(timeline.max);
    const value = Number(timeline.value);
    const progress = ((value - min) / (max - min)) * 100;
    timeline.style.setProperty("--progress", `${progress}%`);
  };
  timeline?.addEventListener("input", paintTimeline);
  paintTimeline();

  document.addEventListener("click", (event) => {
    const timeButton = event.target.closest(".time-mark");
    if (timeButton) {
      document.querySelectorAll(".time-mark").forEach((button) => button.classList.remove("active"));
      timeButton.classList.add("active");
      const label = document.querySelector(".current-time-label");
      if (label) label.textContent = timeButton.dataset.label;
      if (timeline && timeButton.dataset.value) {
        timeline.value = timeButton.dataset.value;
        paintTimeline();
      }
    }

    const solutionToggle = event.target.closest(".solution-toggle");
    if (solutionToggle) {
      const card = solutionToggle.closest(".solution-card");
      card?.classList.toggle("expanded");
      solutionToggle.textContent = card?.classList.contains("expanded") ? "⌃" : "⌄";
    }
  });
});
