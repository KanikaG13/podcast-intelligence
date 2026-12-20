
const guestASelect = document.getElementById("guest-a");
const guestBSelect = document.getElementById("guest-b");
const compareButton = document.getElementById("compare-button");
const statusMessage = document.getElementById("compare-status");
const resultsSection = document.getElementById("comparison-results");

let topicChart = null;

function setStatus(message, isError = false) {
    statusMessage.textContent = message;
    statusMessage.style.color = isError ? "#f87171" : "#a5a0b5";
}

function updateCompareButton() {
    compareButton.disabled =
        !guestASelect.value ||
        !guestBSelect.value ||
        guestASelect.value === guestBSelect.value;
}

async function loadGuests() {
    try {
        setStatus("Loading guest list...");

        const response = await fetch("/api/guests");

        if (!response.ok) {
            throw new Error("Unable to load guests.");
        }

        const data = await response.json();
        const guests = data.guests;

        if (!Array.isArray(guests)) {
            throw new Error("Invalid guest list received from API.");
        }

        [guestASelect, guestBSelect].forEach((select) => {
            select.replaceChildren();

            const placeholder = document.createElement("option");
            placeholder.value = "";
            placeholder.textContent = "Select a guest";
            select.appendChild(placeholder);

            guests.forEach((guest) => {
                const option = document.createElement("option");
                option.value = guest;
                option.textContent = guest;
                select.appendChild(option);
            });
        });

        if (guests.length >= 2) {
            guestASelect.value = guests[0];
            guestBSelect.value = guests[1];
        }

        updateCompareButton();
        setStatus(`${guests.length} guests loaded successfully.`);
    } catch (error) {
        setStatus(error.message, true);
    }
}

function addText(parent, tag, value, className = "") {
    const element = document.createElement(tag);
    element.textContent = value ?? "—";

    if (className) {
        element.className = className;
    }

    parent.appendChild(element);
    return element;
}

function renderEpisodes(container, episodes) {
    container.replaceChildren();

    if (!episodes.length) {
        addText(container, "p", "No episodes available.", "muted");
        return;
    }

    episodes.forEach((episode) => {
        const card = document.createElement("div");
        card.className = "profile-episode";

        addText(card, "h3", episode.title);
        addText(card, "small", `Episode ID: ${episode.episode_id}`);

        container.appendChild(card);
    });
}

function renderTopics(container, topics) {
    container.replaceChildren();

    if (!topics.length) {
        addText(container, "p", "No topics available.", "muted");
        return;
    }

    topics.forEach((topic) => {
        const item = document.createElement("div");
        item.className = "topic-item";

        addText(item, "span", topic.topic);
        addText(
            item,
            "span",
            Number(topic.score).toFixed(3),
            "topic-score"
        );

        container.appendChild(item);
    });
}

function renderEntities(container, entities) {
    container.replaceChildren();

    if (!entities.length) {
        addText(container, "p", "No entities available.", "muted");
        return;
    }

    entities.forEach((entity) => {
        const item = document.createElement("div");
        item.className = "entity-item";

        addText(item, "span", entity.entity);

        addText(
            item,
            "span",
            `${entity.entity_type} · ${entity.mention_count} mentions`,
            "entity-type"
        );

        container.appendChild(item);
    });
}

function renderStringList(container, items) {
    container.replaceChildren();

    if (!items.length) {
        addText(container, "p", "No matching items found.", "muted");
        return;
    }

    items.forEach((item) => {
        const element = document.createElement("div");
        element.className = "topic-item";
        addText(element, "span", item);
        container.appendChild(element);
    });
}

function renderProfile(profile, prefix) {
    document.getElementById(`${prefix}-name`).textContent =
        profile.guest;

    document.getElementById(`${prefix}-episodes`).textContent =
        profile.episode_count;

    const container = document.getElementById(`${prefix}-profile`);
    container.replaceChildren();

    addText(container, "h3", "Episodes");
    const episodesContainer = document.createElement("div");
    container.appendChild(episodesContainer);
    renderEpisodes(episodesContainer, profile.episodes);

    addText(container, "h3", "Top Discussion Topics");
    const topicsContainer = document.createElement("div");
    container.appendChild(topicsContainer);
    renderTopics(topicsContainer, profile.top_topics);

    const entityHeading = document.getElementById(
        prefix === "guest-a" ? "entity-a-heading" : "entity-b-heading"
    );
    entityHeading.textContent = `${profile.guest} Entities`;

    const entityContainer = document.getElementById(
        prefix === "guest-a" ? "entity-list-a" : "entity-list-b"
    );
    renderEntities(entityContainer, profile.top_entities);
}

function renderTopicChart(profileA, profileB) {
    const scoresA = new Map(
        profileA.top_topics.map((item) => [item.topic, item.score])
    );

    const scoresB = new Map(
        profileB.top_topics.map((item) => [item.topic, item.score])
    );

    const labels = [
        ...new Set([...scoresA.keys(), ...scoresB.keys()])
    ];

    const canvas = document.getElementById("topic-chart");

    if (topicChart) {
        topicChart.destroy();
    }

    topicChart = new Chart(canvas, {
        type: "bar",
        data: {
            labels,
            datasets: [
                {
                    label: profileA.guest,
                    data: labels.map((topic) => scoresA.get(topic) ?? 0),
                    backgroundColor: "#8b5cf6"
                },
                {
                    label: profileB.guest,
                    data: labels.map((topic) => scoresB.get(topic) ?? 0),
                    backgroundColor: "#06b6d4"
                }
            ]
        },
        options: {
            indexAxis: "y",
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: {
                    beginAtZero: true,
                    ticks: { color: "#c4b5fd" },
                    grid: { color: "rgba(148,130,190,0.15)" }
                },
                y: {
                    ticks: { color: "#e9e5f5" },
                    grid: { display: false }
                }
            },
            plugins: {
                legend: {
                    labels: { color: "#f5f3ff" }
                }
            }
        }
    });
}

async function compareGuests() {
    const guestA = guestASelect.value;
    const guestB = guestBSelect.value;

    if (!guestA || !guestB || guestA === guestB) {
        setStatus("Please select two different guests.", true);
        return;
    }

    compareButton.disabled = true;
    setStatus("Comparing guest profiles...");
    resultsSection.hidden = true;

    try {
        const params = new URLSearchParams({
            guest_a: guestA,
            guest_b: guestB
        });

        const response = await fetch(
            `/api/compare-guests?${params.toString()}`
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Guest comparison failed.");
        }

        renderProfile(data.guest_a, "guest-a");
        renderProfile(data.guest_b, "guest-b");

        document.getElementById("common-topics").textContent =
            data.comparison.common_topic_count;

        document.getElementById("topic-similarity").textContent =
            `${(data.comparison.topic_similarity * 100).toFixed(1)}%`;

        renderStringList(
            document.getElementById("common-topic-list"),
            data.comparison.common_topics
        );

        renderStringList(
            document.getElementById("unique-topic-a"),
            data.comparison.unique_topics_a
        );

        renderStringList(
            document.getElementById("unique-topic-b"),
            data.comparison.unique_topics_b
        );

        document.getElementById("unique-a-heading").textContent =
            `${data.guest_a.guest} — Unique Topics`;

        document.getElementById("unique-b-heading").textContent =
            `${data.guest_b.guest} — Unique Topics`;

        renderTopicChart(data.guest_a, data.guest_b);

        resultsSection.hidden = false;
        setStatus("Guest comparison completed successfully.");
    } catch (error) {
        setStatus(error.message, true);
    } finally {
        updateCompareButton();
    }
}

guestASelect.addEventListener("change", updateCompareButton);
guestBSelect.addEventListener("change", updateCompareButton);
compareButton.addEventListener("click", compareGuests);

loadGuests();
