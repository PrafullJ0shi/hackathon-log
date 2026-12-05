/* Assemble the ledger from data/hackathons.json and data/github.json. */

(function () {
  const app = document.getElementById("app");
  const asOf = document.getElementById("as-of");
  const foot = document.getElementById("foot-stamp");

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function link(href, label, extra) {
    if (!href) return esc(label || "");
    const text = label || href;
    return '<a href="' + esc(href) + '"' + (extra ? " " + extra : "") + ">" + esc(text) + "</a>";
  }

  function byIds(events, ids) {
    const map = new Map(events.map(function (e) { return [e.id, e]; }));
    return (ids || []).map(function (id) { return map.get(id); }).filter(Boolean);
  }

  function statusLabel(status) {
    return status || "";
  }

  function emptyRow(cols, text) {
    return "<tr><td class=\"muted\" colspan=\"" + cols + "\">" + esc(text) + "</td></tr>";
  }

  function table(caption, headers, rowsHtml, emptyText) {
    const head = headers.map(function (h) { return "<th scope=\"col\">" + esc(h) + "</th>"; }).join("");
    const body = rowsHtml || emptyRow(headers.length, emptyText || "None yet.");
    return (
      '<div class="scroll"><table>' +
      (caption ? "<caption>" + esc(caption) + "</caption>" : "") +
      "<thead><tr>" + head + "</tr></thead>" +
      "<tbody>" + body + "</tbody></table></div>"
    );
  }

  function projectCell(ev) {
    if (ev.project && ev.project_url) return link(ev.project_url, ev.project);
    if (ev.project_url) return link(ev.project_url, ev.project_url.replace(/^https?:\/\//, ""));
    if (ev.project) return esc(ev.project);
    return "<span class=\"muted\">—</span>";
  }

  function nameCell(ev) {
    return ev.url ? link(ev.url, ev.name) : esc(ev.name);
  }

  function deadlineKind(ev) {
    const kind = ev.deadline_kind;
    if (!ev.deadline) return "<span class=\"muted\">—</span>";
    if (!kind) return esc(ev.deadline);
    const label = ({
      registration: "Registration",
      submission: "Submission",
      results: "Results",
      other: ""
    })[kind] || "";
    if (!label) return esc(ev.deadline);
    return esc(ev.deadline) + " <span class=\"muted\">" + esc(label) + "</span>";
  }

  function eventRows(list, columns) {
    if (!list.length) return "";
    return list.map(function (ev) {
      const cells = columns.map(function (col) {
        if (col === "name") return nameCell(ev);
        if (col === "platform") return esc(ev.platform || "—");
        if (col === "deadline") return deadlineKind(ev);
        if (col === "status") return esc(statusLabel(ev.status));
        if (col === "project") return projectCell(ev);
        if (col === "result") return ev.result ? esc(ev.result) : "<span class=\"muted\">None yet</span>";
        if (col === "certificate") {
          if (ev.certificate_url) return link(ev.certificate_url, "Certificate");
          return "<span class=\"muted\">None yet</span>";
        }
        if (col === "followup") {
          if (!ev.followup_asked_on) return "<span class=\"muted\">—</span>";
          return "Follow-up requested " + esc(ev.followup_asked_on);
        }
        if (col === "skip") return esc(ev.skip_reason || "Skipped");
        return "";
      });
      return "<tr>" + cells.map(function (c) { return "<td>" + c + "</td>"; }).join("") + "</tr>";
    }).join("");
  }

  function countsList(counts) {
    const items = [
      ["entered", "Entered"],
      ["planned", "Planned"],
      ["registered", "Registered"],
      ["building", "Building"],
      ["submitted", "Submitted"],
      ["result_pending", "Result pending"],
      ["won", "Won"],
      ["certificates", "Certificates"],
      ["followups_sent", "Follow-ups sent"]
    ];
    return (
      '<ul class="counts" aria-label="Summary counts">' +
      items.map(function (pair) {
        const n = counts[pair[0]];
        const value = n == null ? "—" : String(n);
        return "<li><span class=\"num\">" + esc(value) + "</span><span class=\"lbl\">" + esc(pair[1]) + "</span></li>";
      }).join("") +
      "</ul>"
    );
  }

  function timelineSvg(marks) {
    if (!marks || !marks.length) return "";
    const width = 1120;
    const height = 120;
    const left = 8;
    const right = width - 8;
    const axis = 52;
    const span = marks.length === 1 ? 1 : marks.length - 1;
    const points = marks.map(function (m, i) {
      const x = left + (right - left) * (i / span);
      return Object.assign({ x: x }, m);
    });
    const ticks = points.map(function (m, i) {
      const hi = m.highlight;
      const color = hi ? "#2B40B0" : "rgba(27,27,31,0.32)";
      const tickH = hi ? 10 : 6;
      const y2 = axis + tickH;
      const labelY = i % 2 === 0 ? axis - 16 : axis + tickH + 16;
      const anchor = i === 0 ? "start" : i === points.length - 1 ? "end" : "middle";
      const weight = hi ? "600" : "400";
      const fill = hi ? "#2B40B0" : "#5D5B56";
      const date = esc(m.date.replace(/ 20\d{2}$/, "").trim()); // "5 Dec" to save width; year is in the caption
      const name = esc(m.label);
      return (
        '<g>' +
        '<line x1="' + m.x + '" y1="' + axis + '" x2="' + m.x + '" y2="' + y2 + '" stroke="' + color + '" stroke-width="' + (hi ? 2 : 1) + '"/>' +
        (hi ? '<circle cx="' + m.x + '" cy="' + axis + '" r="3.5" fill="#2B40B0"/>' : "") +
        '<text x="' + m.x + '" y="' + labelY + '" text-anchor="' + anchor + '" fill="' + fill + '" font-size="11" font-weight="' + weight + '" font-family="IBM Plex Sans, system-ui, sans-serif">' +
        date + (hi ? " · " + name : "") +
        "</text>" +
        "</g>"
      );
    }).join("");
    const hi = marks.filter(function (m) { return m.highlight; });
    const desc = "Upcoming dates from " + marks[0].date + " to " + marks[marks.length - 1].date +
      (hi.length ? ". Highlighted: " + hi.map(function (m) { return m.label + " on " + m.date; }).join(", ") + "." : ".");
    return (
      '<figure class="timeline">' +
      '<div class="timeline-scroll">' +
      '<svg viewBox="0 0 ' + width + " " + height + '" role="img" aria-labelledby="tl-title tl-desc">' +
      '<title id="tl-title">Upcoming hackathon dates</title>' +
      '<desc id="tl-desc">' + esc(desc) + "</desc>" +
      '<line x1="' + left + '" y1="' + axis + '" x2="' + right + '" y2="' + axis + '" stroke="rgba(27,27,31,0.16)" stroke-width="1"/>' +
      ticks +
      "</svg></div>" +
      "<figcaption>" + esc(desc) + "</figcaption>" +
      "</figure>"
    );
  }

  function followupRows(items, events) {
    if (!items.length) return "";
    const byName = new Map(events.map(function (e) { return [e.name, e]; }));
    return items.map(function (f) {
      const ev = byName.get(f.event);
      const name = ev && ev.url ? link(ev.url, f.event) : esc(f.event);
      return (
        "<tr><td>" + name + "</td>" +
        "<td>" + esc(f.asked_on) + "</td>" +
        "<td>" + esc(f.kind) + "</td>" +
        "<td>" + esc(f.reply) + "</td></tr>"
      );
    }).join("");
  }

  function githubSection(gh) {
    if (!gh || !gh.user) {
      return '<section id="github"><h2>GitHub</h2><p class="section-note">GitHub data has not been generated yet. Run scripts/fetch_github.py.</p></section>';
    }
    const u = gh.user;
    const origin = gh.repos_origin === "pinned" ? "Pinned public repositories." : "Top public repositories (no pins were returned).";
    const repoRows = (gh.repos || []).map(function (r) {
      return (
        "<tr><td>" + link(r.url, r.name) + "</td>" +
        "<td>" + (r.description ? esc(r.description) : "<span class=\"muted\">—</span>") + "</td>" +
        "<td>" + esc(r.language || "—") + "</td>" +
        "<td>" + esc(r.updated || "—") + "</td></tr>"
      );
    }).join("");
    const actRows = (gh.activity || []).map(function (a) {
      const what = a.detail ? a.action + ", " + a.detail : a.action;
      return (
        "<tr><td>" + esc(a.date) + "</td>" +
        "<td>" + esc(what) + "</td>" +
        "<td>" + (a.repo_url ? link(a.repo_url, a.repo) : esc(a.repo)) + "</td></tr>"
      );
    }).join("");
    const avatar = u.avatar
      ? '<img src="' + esc(u.avatar) + '" width="56" height="56" alt="GitHub avatar of ' + esc(u.name || u.login) + '">'
      : "";
    const bio = u.bio ? '<p class="bio">' + esc(u.bio) + "</p>" : "";
    const meta = [
      u.public_repos != null ? u.public_repos + " public repositories" : "",
      u.joined ? "on GitHub since " + u.joined.replace(/, .+$/, "") : "",
      gh.generated_at_label ? "profile data from " + gh.generated_at_label : ""
    ].filter(Boolean).join(". ") + ".";
    return (
      '<section id="github">' +
      "<h2>GitHub</h2>" +
      '<div class="gh-id">' + avatar +
      "<div>" +
      "<h3>" + esc(u.name || u.login) + "</h3>" +
      '<p class="handle">' + link(u.url, "@" + u.login) + "</p>" +
      bio +
      '<p class="meta">' + esc(meta) + "</p>" +
      "</div></div>" +
      table(origin, ["Repository", "Description", "Language", "Updated"], repoRows, "No public repositories were returned.") +
      "<h2 style=\"margin-top:48px;font-size:var(--t20)\">Recent public activity</h2>" +
      '<p class="section-note">New repositories, pushes and releases, from the public events API. Dates are in Asia/Calcutta (IST).</p>' +
      table("Recent public activity", ["Date", "Action", "Repository"], actRows, "No recent public pushes, releases or new repositories were returned.") +
      "</section>"
    );
  }

  function render(data, gh) {
    const events = data.events || [];
    const c = data.counts || {};
    if (asOf) {
      asOf.textContent = "Data as of " + data.generated_at_label + ". " + (data.timezone_note || "Times are in Asia/Calcutta (IST).");
    }
    if (foot) {
      foot.textContent = "Maintained as a public record. Last built " + data.generated_at_label + ".";
    }

    const upNext = byIds(events, data.up_next_ids);
    const active = byIds(events, data.active_ids);
    const done = byIds(events, data.done_ids);
    const certs = byIds(events, data.certificate_ids);
    const planned = byIds(events, data.planned_ids);
    const skipped = byIds(events, data.skipped_ids);

    const html = [
      countsList(c),

      '<section id="timeline">' +
      "<h2>Coming dates</h2>" +
      '<p class="section-note">The next two weeks of recorded deadlines. The accent marks the next deadline and the next scheduled result.</p>' +
      timelineSvg(data.timeline || []) +
      "</section>",

      '<section id="up-next">' +
      "<h2>Up next</h2>" +
      '<p class="section-note">Deadlines in the next 14 days, earliest first.</p>' +
      table("Upcoming deadlines", ["Event", "Platform", "Deadline", "Status", "Project"],
        eventRows(upNext, ["name", "platform", "deadline", "status", "project"]),
        "No upcoming deadlines in the next 14 days.") +
      "</section>",

      '<section id="active">' +
      "<h2>Active</h2>" +
      '<p class="section-note">Registered, being built, or already submitted, and still open.</p>' +
      table("Active entries", ["Event", "Platform", "Deadline", "Status", "Project"],
        eventRows(active, ["name", "platform", "deadline", "status", "project"]),
        "No active entries.") +
      "</section>",

      '<section id="follow-ups">' +
      "<h2>Follow-ups</h2>" +
      '<p class="section-note">Where an update or a certificate was requested. Only the date and the reply state are shown. ' +
      (c.followups_replied === 0 ? "No replies have arrived yet." : "") +
      "</p>" +
      table("Follow-ups sent", ["Event", "Asked on", "Request", "Reply"],
        followupRows(data.followups || [], events),
        "No follow-ups have been sent.") +
      "</section>",

      '<section id="done">' +
      "<h2>Done</h2>" +
      '<p class="section-note">' + esc(data.notes && data.notes.results ? data.notes.results : "") + "</p>" +
      table("Closed or judging", ["Event", "Platform", "Status", "Result", "Project"],
        eventRows(done, ["name", "platform", "status", "result", "project"]),
        "No closed entries yet.") +
      "</section>",

      '<section id="certificates">' +
      "<h2>Certificates</h2>" +
      '<p class="section-note">' + esc(data.notes && data.notes.certificates ? data.notes.certificates : "Certificate links, when they exist, appear in the last column.") + "</p>" +
      table("Certificate record", ["Event", "Project", "Certificate"],
        eventRows(certs, ["name", "project", "certificate"]),
        "No certificate slots yet.") +
      "</section>",

      githubSection(gh),

      '<section id="planned">' +
      "<h2>To enter</h2>" +
      '<p class="section-note">Events on the list that have not been registered yet, sorted by deadline.</p>' +
      table("Planned entries", ["Event", "Platform", "Deadline"],
        eventRows(planned, ["name", "platform", "deadline"]),
        "Nothing else is queued.") +
      "</section>",

      '<section id="skipped">' +
      "<h2>Skipped</h2>" +
      '<p class="section-note">Events that were not entered.</p>' +
      "<details><summary>Show " + skipped.length + " skipped " + (skipped.length === 1 ? "event" : "events") + "</summary>" +
      table("Skipped events", ["Event", "Platform", "Reason"],
        eventRows(skipped, ["name", "platform", "skip"]),
        "None.") +
      "</details></section>"
    ].join("\n");

    app.innerHTML = html;
  }

  function fail(err) {
    app.innerHTML = '<p class="err">The ledger data could not be loaded. ' + esc(err && err.message ? err.message : "Unknown error.") + "</p>";
  }

  Promise.all([
    fetch("data/hackathons.json", { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error("hackathons.json returned " + r.status);
      return r.json();
    }),
    fetch("data/github.json", { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error("github.json returned " + r.status);
      return r.json();
    }).catch(function () { return null; })
  ]).then(function (pair) {
    render(pair[0], pair[1]);
  }).catch(fail);
})();
