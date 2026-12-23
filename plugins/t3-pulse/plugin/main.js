const base = "http://127.0.0.1:47381";
const modes = {
    waiting: ["Needs attention", "🟠", "FFA832"],
    running: ["Running", "🟢", "34C783"],
    queued: ["Starting or queued", "🔵", "619BFF"],
    failed: ["Failed in the last hour", "🔴", "FF5964"],
    completed: ["Completed in the last 10 minutes", "✓", "9398AA"]
};
return {
    describe() {
        return {
            folderTitle: "T3 Pulse", menuTitle: "T3 Pulse", icon: "icon.svg",
            groups: {title: "Projects", description: "Choose which T3 projects to follow."},
            defaultRefreshInterval: 15, refreshIntervals: [15, 30, 60, 120],
            filters: Object.keys(modes).map(id => ({
                id, title: modes[id][0], enabledByDefault: id !== "completed"
            })),
            statusMessages: {network: "T3 Pulse helper is offline", unexpectedPage: "Cannot read T3 run status"}
        };
    },
    signIn() {
        return {title: "Open T3 Pulse", url: base, warning: "Check the local T3 Pulse helper.",
            emptyText: "All quiet · No matching threads", failureURL: base,
            failureText: "Check the local T3 Pulse helper."};
    },
    refresh(input) {
        const response = cra.session.fetch(base + "/feed/__KEY__");
        if (response.status !== 200) throw new Error("network");
        const rows = JSON.parse(response.body);
        if (!Array.isArray(rows)) throw new Error("unexpectedPage");
        const items = rows.filter(r => input.filters.includes(r.mode)).map(r => {
            const [, mark, color] = modes[r.mode];
            const minutes = Math.floor(r.seconds / 60);
            const age = minutes < 1 ? "<1m" : minutes < 60 ? minutes + "m" :
                Math.floor(minutes / 60) + "h " + minutes % 60 + "m";
            return {id: r.id, url: base + "/thread/" + r.id, group: r.project,
                title: mark + " " + r.title, subtitle: [r.project, r.status, age].join(" · "),
                createdAt: r.start, updatedAt: r.end || r.start,
                details: {labels: [{name: r.status, color}]}};
        });
        return {items, actions: [], preservedGroups: []};
    },
    pageChanged() { return {state: {}, refreshAfter: [], checkSignIn: false}; }
};
