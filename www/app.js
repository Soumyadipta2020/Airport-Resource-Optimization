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

  const timeline = document.querySelector(".timeline-range");
  let playTimer = null;

  const stepToLabel = (step) => {
    const totalMinutes = Number(step) * 15;
    const hours = Math.floor(totalMinutes / 60);
    const minutes = totalMinutes % 60;
    return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}`;
  };

  const syncTimelineToShiny = () => {
    if (!timeline || !window.Shiny?.setInputValue) return;
    window.Shiny.setInputValue("timeline", Number(timeline.value), { priority: "event" });
  };

  const updateTimelineLabel = () => {
    const label = document.querySelector(".current-time-label");
    if (label && timeline) label.textContent = stepToLabel(timeline.value);
  };

  const updateTimeMarks = () => {
    if (!timeline) return;
    document.querySelectorAll(".time-mark").forEach((button) => {
      button.classList.toggle("active", Number(button.dataset.value) === Number(timeline.value));
    });
  };

  const paintTimeline = () => {
    if (!timeline) return;
    const min = Number(timeline.min);
    const max = Number(timeline.max);
    const value = Number(timeline.value);
    const progress = ((value - min) / (max - min)) * 100;
    timeline.style.setProperty("--progress", `${progress}%`);
    updateTimelineLabel();
    updateTimeMarks();
  };

  const emitTimelineChange = () => {
    paintTimeline();
    syncTimelineToShiny();
  };

  timeline?.addEventListener("input", emitTimelineChange);
  paintTimeline();
  window.addEventListener("shiny:connected", syncTimelineToShiny);
  window.setTimeout(syncTimelineToShiny, 0);

  document.addEventListener("click", (event) => {
    const disruptionButton = event.target.closest("#trigger-disruption");
    if (disruptionButton) {
      document.getElementById("airport-map")?.classList.add("disruption-pulse");
      drawer?.classList.add("expanded");
      window.setTimeout(() => {
        document.getElementById("airport-map")?.classList.remove("disruption-pulse");
      }, 900);
    }

    const staffButton = event.target.closest("#staff-toggle");
    if (staffButton) {
      staffButton.classList.toggle("active");
      staffButton.textContent = staffButton.classList.contains("active")
        ? "♙  Staff overlay on"
        : "♙  Staff overlay off";
      document.body.classList.toggle("staff-overlay-off", !staffButton.classList.contains("active"));
    }

    const playButton = event.target.closest(".play-button");
    if (playButton && timeline) {
      if (playTimer) {
        window.clearInterval(playTimer);
        playTimer = null;
        playButton.classList.remove("active");
      } else {
        playButton.classList.add("active");
        playTimer = window.setInterval(() => {
          const min = Number(timeline.min);
          const max = Number(timeline.max);
          const next = Number(timeline.value) >= max ? min : Number(timeline.value) + 1;
          timeline.value = String(next);
          emitTimelineChange();
        }, 700);
      }
    }

    const timeButton = event.target.closest(".time-mark");
    if (timeButton) {
      if (timeline && timeButton.dataset.value) {
        timeline.value = timeButton.dataset.value;
        emitTimelineChange();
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
