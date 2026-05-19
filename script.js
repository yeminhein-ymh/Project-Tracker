const projects = [
  {
    id: "denka",
    name: "25010 Denka Tuas South",
    client: "Denka Singapore",
    owner: "Ye Min Hein",
    status: "On track",
    due: "Aug 28, 2026",
    priority: "High",
    overview:
      "Engineering, procurement, installation, and handover tracking for the Denka Tuas South package. Current focus is closing material approvals and sequencing site installation works.",
    tasks: [
      { name: "Project kickoff and baseline schedule", owner: "PM", due: "May 24", status: "Done", completion: 100 },
      { name: "Material submittal approval", owner: "Design", due: "Jun 07", status: "In progress", completion: 70 },
      { name: "Procurement release", owner: "Procurement", due: "Jun 18", status: "In progress", completion: 52 },
      { name: "Site access and permit coordination", owner: "Site", due: "Jun 21", status: "At risk", completion: 38 },
      { name: "Testing and commissioning plan", owner: "QA/QC", due: "Jul 26", status: "Planned", completion: 10 }
    ],
    majorTasks: [
      { name: "Engineering design package", target: "Jun 14", blocker: "Client drawing markups", completion: 68 },
      { name: "Procurement and fabrication", target: "Jul 03", blocker: "Vendor lead time", completion: 49 },
      { name: "Site installation", target: "Aug 10", blocker: "Permit window", completion: 28 },
      { name: "Commissioning and handover", target: "Aug 28", blocker: "None", completion: 8 }
    ]
  },
  {
    id: "singport",
    name: "24038 SingPort Retrofit",
    client: "SingPort Operations",
    owner: "Alicia Tan",
    status: "At risk",
    due: "Jul 12, 2026",
    priority: "Medium",
    overview: "Retrofit workstream for operational facilities with live-site access constraints and phased commissioning.",
    tasks: [
      { name: "Existing condition survey", owner: "Site", due: "May 22", status: "Done", completion: 100 },
      { name: "Shutdown method statement", owner: "PM", due: "May 31", status: "At risk", completion: 44 },
      { name: "Panel delivery", owner: "Procurement", due: "Jun 10", status: "Blocked", completion: 30 },
      { name: "Night installation team roster", owner: "Site", due: "Jun 14", status: "Planned", completion: 12 }
    ],
    majorTasks: [
      { name: "Survey and design validation", target: "May 29", blocker: "None", completion: 82 },
      { name: "Procurement", target: "Jun 10", blocker: "Supplier confirmation", completion: 30 },
      { name: "Installation", target: "Jul 01", blocker: "Shutdown approval", completion: 14 }
    ]
  },
  {
    id: "orchard",
    name: "26002 Orchard Controls",
    client: "Orchard Estate",
    owner: "Marcus Lim",
    status: "On track",
    due: "Sep 03, 2026",
    priority: "Low",
    overview: "Controls upgrade, documentation cleanup, and staged deployment across tenant-facing service zones.",
    tasks: [
      { name: "Functional design spec", owner: "Design", due: "Jun 05", status: "Done", completion: 100 },
      { name: "Controller programming", owner: "Controls", due: "Jun 29", status: "In progress", completion: 64 },
      { name: "Factory acceptance test", owner: "QA/QC", due: "Jul 16", status: "Planned", completion: 20 }
    ],
    majorTasks: [
      { name: "Design and programming", target: "Jun 29", blocker: "None", completion: 76 },
      { name: "Testing", target: "Jul 16", blocker: "Test bench booking", completion: 20 },
      { name: "Rollout", target: "Sep 03", blocker: "Tenant access", completion: 6 }
    ]
  },
  {
    id: "jurong",
    name: "25044 Jurong Utility Works",
    client: "Jurong Industrial",
    owner: "Nora Chua",
    status: "Blocked",
    due: "Jun 30, 2026",
    priority: "High",
    overview: "Utility relocation package waiting on authority response and revised access drawings.",
    tasks: [
      { name: "Authority submission", owner: "PM", due: "May 20", status: "Blocked", completion: 42 },
      { name: "Revised access drawings", owner: "Design", due: "May 28", status: "In progress", completion: 55 },
      { name: "Temporary works plan", owner: "Site", due: "Jun 05", status: "Planned", completion: 15 }
    ],
    majorTasks: [
      { name: "Authority clearance", target: "Jun 03", blocker: "External approval", completion: 42 },
      { name: "Access preparation", target: "Jun 16", blocker: "Drawing revision", completion: 35 },
      { name: "Relocation works", target: "Jun 30", blocker: "Clearance dependency", completion: 4 }
    ]
  }
];

const state = {
  selectedId: "denka",
  query: "",
  hideCompleted: false,
  tab: "overview"
};

const average = (items, selector) => {
  if (!items.length) return 0;
  return Math.round(items.reduce((sum, item) => sum + selector(item), 0) / items.length);
};

const projectProgress = (project) => average(project.majorTasks, (task) => task.completion);
const statusClass = (status) => `status-${status.toLowerCase().replaceAll(" ", "-")}`;

function visibleProjects() {
  const query = state.query.trim().toLowerCase();
  return projects.filter((project) => {
    const haystack = [project.name, project.client, project.owner, project.status, project.priority].join(" ").toLowerCase();
    const matchesQuery = !query || haystack.includes(query);
    const matchesCompleted = !state.hideCompleted || projectProgress(project) < 100;
    return matchesQuery && matchesCompleted;
  });
}

function renderSidebar(list) {
  document.getElementById("projectCount").textContent = projects.length;
  document.getElementById("projectNav").innerHTML = projects
    .map((project) => {
      const progress = projectProgress(project);
      return `
        <button class="project-link ${project.id === state.selectedId ? "active" : ""}" type="button" data-project="${project.id}">
          <span class="project-name">${project.name}</span>
          <span class="project-chip">${progress}%</span>
        </button>
      `;
    })
    .join("");
}

function renderSummary(list) {
  const portfolioProgress = average(projects, projectProgress);
  const allTasks = projects.flatMap((project) => project.tasks);
  const completed = allTasks.filter((task) => task.completion === 100).length;
  const atRisk = projects.filter((project) => project.status !== "On track").length;
  const doneDegrees = Math.round((completed / allTasks.length) * 360);

  document.getElementById("portfolioPercent").textContent = `${portfolioProgress}%`;
  document.getElementById("portfolioBar").style.width = `${portfolioProgress}%`;
  document.getElementById("totalProjects").textContent = projects.length;
  document.getElementById("onTrackProjects").textContent = projects.length - atRisk;
  document.getElementById("atRiskProjects").textContent = atRisk;
  document.getElementById("completedTasks").textContent = completed;
  document.querySelector(".task-ring").style.setProperty("--task-deg", `${doneDegrees}deg`);
  document.getElementById("taskSummary").innerHTML = [
    ["Total tasks", allTasks.length],
    ["In progress", allTasks.filter((task) => task.status === "In progress").length],
    ["Blocked / at risk", allTasks.filter((task) => ["Blocked", "At risk"].includes(task.status)).length]
  ]
    .map(([label, value]) => `<div class="mini-line"><span>${label}</span><strong>${value}</strong></div>`)
    .join("");
  document.getElementById("filterLabel").textContent = state.query ? `${list.length} matches` : "All active";
}

function renderProjects(list) {
  const selected = projects.find((project) => project.id === state.selectedId);
  document.getElementById("projectRows").innerHTML = list.length
    ? list
        .map((project) => {
          const progress = projectProgress(project);
          return `
            <tr class="${project.id === selected.id ? "selected" : ""}" data-project="${project.id}">
              <td>
                <div class="name-cell">
                  <strong>${project.name}</strong>
                  <small>${project.client}</small>
                </div>
              </td>
              <td>${project.owner}</td>
              <td><span class="status-pill ${statusClass(project.status)}">${project.status}</span></td>
              <td>${project.due}</td>
              <td>${project.priority}</td>
              <td>
                <div class="progress-cell">
                  <strong>${progress}%</strong>
                  <div class="progress-track"><span style="width: ${progress}%"></span></div>
                </div>
              </td>
            </tr>
          `;
        })
        .join("")
    : `<tr><td colspan="6"><div class="empty-state">No projects match the current search.</div></td></tr>`;
}

function renderDetail() {
  const project = projects.find((item) => item.id === state.selectedId) || projects[0];
  const progress = projectProgress(project);
  const tabs = [
    ["overview", "Overview"],
    ["tasks", "Tasks"],
    ["major", "Major Tasks"]
  ];

  let body = "";
  if (state.tab === "overview") {
    body = `
      <p class="overview-text">${project.overview}</p>
      <table class="compact-table">
        <thead><tr><th>Major Task</th><th>Target</th><th>%</th></tr></thead>
        <tbody>
          ${project.majorTasks
            .map(
              (task) => `
                <tr>
                  <td>${task.name}<small>${task.blocker}</small></td>
                  <td>${task.target}</td>
                  <td>
                    <div class="progress-cell">
                      <strong>${task.completion}%</strong>
                      <div class="progress-track"><span style="width: ${task.completion}%"></span></div>
                    </div>
                  </td>
                </tr>
              `
            )
            .join("")}
        </tbody>
      </table>
    `;
  } else if (state.tab === "tasks") {
    body = `
      <table class="compact-table">
        <thead><tr><th>Task</th><th>Owner</th><th>Status</th><th>%</th></tr></thead>
        <tbody>
          ${project.tasks
            .map(
              (task) => `
                <tr>
                  <td>${task.name}<small>Due ${task.due}</small></td>
                  <td>${task.owner}</td>
                  <td><span class="status-pill ${statusClass(task.status)}">${task.status}</span></td>
                  <td>${task.completion}%</td>
                </tr>
              `
            )
            .join("")}
        </tbody>
      </table>
    `;
  } else {
    body = `
      <table class="compact-table">
        <thead><tr><th>Major Task</th><th>Blocker</th><th>Target</th><th>%</th></tr></thead>
        <tbody>
          ${project.majorTasks
            .map(
              (task) => `
                <tr>
                  <td>${task.name}</td>
                  <td>${task.blocker}</td>
                  <td>${task.target}</td>
                  <td>${task.completion}%</td>
                </tr>
              `
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  document.getElementById("projectDetail").innerHTML = `
    <div class="detail-title">
      <div>
        <p class="eyebrow">Individual Project</p>
        <h3>${project.name}</h3>
      </div>
      <span class="status-pill ${statusClass(project.status)}">${project.status}</span>
    </div>
    <div class="meta-grid">
      <div><span>Overall Progress</span><strong>${progress}%</strong></div>
      <div><span>Owner</span><strong>${project.owner}</strong></div>
      <div><span>Due Date</span><strong>${project.due}</strong></div>
      <div><span>Priority</span><strong>${project.priority}</strong></div>
    </div>
    <div class="large-progress"><span style="width: ${progress}%"></span></div>
    <div class="tab-list">
      ${tabs.map(([id, label]) => `<button class="tab-button ${state.tab === id ? "active" : ""}" type="button" data-tab="${id}">${label}</button>`).join("")}
    </div>
    ${body}
  `;
}

function render() {
  const list = visibleProjects();
  if (!projects.some((project) => project.id === state.selectedId)) {
    state.selectedId = projects[0].id;
  }
  renderSidebar(list);
  renderSummary(list);
  renderProjects(list);
  renderDetail();
}

document.addEventListener("click", (event) => {
  const projectButton = event.target.closest("[data-project]");
  const tabButton = event.target.closest("[data-tab]");

  if (projectButton) {
    state.selectedId = projectButton.dataset.project;
    state.tab = "overview";
    render();
  }

  if (tabButton) {
    state.tab = tabButton.dataset.tab;
    renderDetail();
  }
});

document.getElementById("searchInput").addEventListener("input", (event) => {
  state.query = event.target.value;
  render();
});

document.getElementById("toggleCompleted").addEventListener("click", () => {
  state.hideCompleted = !state.hideCompleted;
  document.getElementById("toggleCompleted").classList.toggle("is-active", state.hideCompleted);
  document.getElementById("toggleCompleted").textContent = state.hideCompleted ? "Showing active" : "Hide completed";
  render();
});

document.getElementById("todayButton").addEventListener("click", () => {
  state.query = "";
  state.selectedId = "denka";
  state.tab = "overview";
  document.getElementById("searchInput").value = "";
  render();
});

render();
