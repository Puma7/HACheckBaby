/* The parents' view of CheckBaby: a dashboard card and the page in the sidebar.
 *
 * Everything it says is decided in Home Assistant (overview.py); this file only
 * shows it. Its own duty is to notice when nothing new arrives: a picture or a
 * sentence that stands still must not look like a quiet night.
 */

// The server sends at least every 20 s.
const STALE_MS = 50_000;
const RETRY_MS = 10_000;
const TALK_SECONDS = 15;
const TALK_RATE = 16_000;
const CONTEXT_WAIT_MS = 2_000;
const PICTURE_PAUSE_MS = 1_000;
const PICTURE_TIMEOUT_MS = 10_000;
const PICTURE_OLD_MS = 15_000;

const ICONS = {
  ok: "mdi:check-circle",
  wait: "mdi:timer-sand",
  notice: "mdi:information",
  off: "mdi:bell-off",
  warning: "mdi:alert",
  critical: "mdi:alarm-light",
};
const FACT_ICONS = {
  temperature: "mdi:thermometer",
  humidity: "mdi:water-percent",
  slept: "mdi:sleep",
  wakeups: "mdi:weather-night",
};
// Only until the first message has brought the words in the right language.
const FALLBACK = {
  offline: "No connection to Home Assistant",
  offline_detail: "What you see here is no longer up to date.",
  silent: "CheckBaby does not answer. Is it set up and running?",
  loading: "…",
};

const STYLE = `
  :host { display: block; color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --cb-ok: var(--success-color, #2e7d32); --cb-notice: var(--warning-color, #b26a00);
    --cb-warning: var(--warning-color, #b26a00); --cb-critical: var(--error-color, #c62828);
    --cb-off: var(--secondary-text-color, #616161); --cb-wait: var(--info-color, #0277bd); }
  * { box-sizing: border-box; }
  .child { background: var(--ha-card-background, var(--card-background-color, #fff)); overflow: hidden;
    border-radius: var(--ha-card-border-radius, 12px); border: 1px solid var(--divider-color, #e0e0e0); }
  .child + .child { margin-top: 16px; }
  .child[data-tone="critical"] { border: 3px solid var(--cb-critical); }
  .name { padding: 12px 16px 0; font-size: .95rem; font-weight: 500; color: var(--secondary-text-color); }
  .picture { position: relative; aspect-ratio: 16 / 9; background: #111; color: #fff; }
  .picture img { width: 100%; height: 100%; object-fit: contain; display: block; }
  .picture.old img { opacity: .35; }
  .hint { position: absolute; inset: 0; display: grid; place-items: center; padding: 16px; text-align: center;
    font-size: 1.1rem; font-weight: 500; }
  .live { position: absolute; right: 8px; bottom: 8px; min-height: 40px; padding: 0 14px; border: 0; border-radius: 20px;
    background: rgba(0, 0, 0, .65); color: #fff; font: inherit; display: flex; align-items: center; gap: 6px; cursor: pointer; }
  .status { display: flex; gap: 14px; padding: 16px; align-items: flex-start; }
  .status ha-icon { --mdc-icon-size: 40px; flex: none; color: var(--tone); }
  .headline { font-size: 1.45rem; line-height: 1.25; font-weight: 600; margin: 0; overflow-wrap: anywhere; }
  .detail { margin: 6px 0 0; line-height: 1.45; }
  .actions { display: flex; gap: 10px; padding: 0 16px 16px; }
  .actions:empty { display: none; }
  .actions p { flex: 2; margin: 0; line-height: 1.45; }
  .actions button { min-height: 64px; border-radius: 14px; border: 0; font: inherit; font-size: 1.25rem; font-weight: 600;
    cursor: pointer; padding: 0 16px; }
  .seen { flex: 2; background: var(--cb-critical); color: #fff; }
  .quiet { flex: 1; background: transparent; color: inherit; box-shadow: inset 0 0 0 2px var(--divider-color, #bdbdbd); }
  .part { border-top: 1px solid var(--divider-color, #e0e0e0); padding: 14px 16px; }
  .part h3 { margin: 0 0 8px; font-size: 1rem; font-weight: 600; }
  .item + .item { margin-top: 12px; }
  .item b { display: block; font-weight: 600; }
  .item b::first-letter { text-transform: uppercase; }
  .todo { display: flex; gap: 12px; align-items: center; justify-content: space-between; }
  .step { display: flex; gap: 10px; align-items: center; padding: 4px 0; }
  .step.done ha-icon { color: var(--cb-ok); }
  .small { min-height: 44px; border-radius: 22px; padding: 0 18px; border: 0; font: inherit; font-weight: 600; flex: none;
    /* The text colour of the theme on a tint: white on the default blue is hard to read. */
    background: color-mix(in srgb, var(--primary-color, #0277bd) 20%, transparent); color: inherit; cursor: pointer;
    box-shadow: inset 0 0 0 2px var(--primary-color, #0277bd); }
  .row { display: flex; width: 100%; min-height: 52px; align-items: center; justify-content: space-between; gap: 12px;
    padding: 0 16px; border: 0; border-top: 1px solid var(--divider-color, #e0e0e0); background: none; color: inherit;
    font: inherit; font-size: 1.05rem; text-align: start; cursor: pointer; }
  .row .value { color: var(--secondary-text-color); text-align: end; }
  .knob { flex: none; width: 52px; height: 30px; border-radius: 15px; background: var(--disabled-color, #9e9e9e); position: relative; }
  .knob::after { content: ""; position: absolute; top: 3px; left: 3px; width: 24px; height: 24px; border-radius: 50%;
    background: #fff; transition: transform .15s; }
  [aria-checked="true"] .knob { background: var(--cb-ok); }
  [aria-checked="true"] .knob::after { transform: translateX(22px); }
  .switch { display: flex; align-items: center; gap: 10px; }
  .facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 12px; }
  .fact { display: flex; gap: 8px; align-items: center; }
  .fact ha-icon { color: var(--secondary-text-color); flex: none; }
  .fact span { display: block; font-size: .85rem; color: var(--secondary-text-color); }
  details summary { cursor: pointer; padding: 16px; font-size: 1.05rem; font-weight: 600; border-top: 1px solid var(--divider-color, #e0e0e0); }
  .nights { padding: 0 16px 16px; }
  .nights p { margin: 0 0 8px; line-height: 1.45; }
  .chart { position: relative; display: flex; align-items: stretch; height: 150px; margin: 16px 0 8px; padding-inline-start: 34px; }
  .line { position: absolute; inset-inline: 0; border-top: 1px solid var(--divider-color, #e0e0e0); font-size: .75rem;
    line-height: 1; color: var(--secondary-text-color); pointer-events: none; }
  .night { flex: 1; min-width: 0; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; gap: 4px;
    padding: 0; border: 0; border-radius: 6px; background: none; color: var(--secondary-text-color); font: inherit; font-size: .75rem;
    cursor: pointer; position: relative; }
  .bar { width: min(18px, 70%); border-radius: 4px 4px 0 0; background: var(--primary-color, #0277bd); }
  .bar.gap { height: 2px; border-radius: 0; background: var(--disabled-color, #9e9e9e); }
  .night[aria-pressed="false"] .bar { opacity: .55; }
  .night[aria-pressed="true"] { color: inherit; font-weight: 700; }
  .buttons { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
  .talk p { margin: 0; line-height: 1.45; }
  .talk p:empty { display: none; }
  .talk .small { display: inline-flex; align-items: center; gap: 8px; }
  .talk .small + p { margin-top: 10px; }
  .plain { background: transparent; color: inherit; box-shadow: inset 0 0 0 2px var(--divider-color, #bdbdbd); }
  .note { margin: 0; font-size: .85rem; line-height: 1.45; color: var(--secondary-text-color); }
  .error { color: color-mix(in srgb, var(--cb-critical) 70%, var(--primary-text-color, #212121)); padding: 0 16px 16px; margin: 0; font-weight: 500; }
  button:focus-visible, summary:focus-visible { outline: 3px solid var(--primary-color, #0277bd); outline-offset: 2px; }
  button:disabled { opacity: .6; }
  @media (prefers-reduced-motion: reduce) { .knob::after { transition: none; } }
`;

/** Build an element. Texts are always set as text, never as HTML. */
const el = (tag, props = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
};
const icon = (name) => el("ha-icon", { icon: name, "aria-hidden": "true" });

/** The parts of a node by name. A part whose own data did not change stays the same, and keeps the focus. */
class Parts {
  constructor(node) {
    this.node = node;
    this.parts = new Map();
  }

  /** Each part is [name, everything it is drawn from, how to draw it]. */
  show(wanted) {
    const before = this.parts;
    this.parts = new Map(wanted.map(([name, data, build]) => {
      const drawn = JSON.stringify(data);
      const old = before.get(name);
      return [name, old?.drawn === drawn ? old : { drawn, node: build() }];
    }));
    const nodes = [...this.parts.values()].map((part) => part.node);
    for (const { node } of before.values()) if (!nodes.includes(node)) node.remove();
    // Moving a node would take its focus away.
    nodes.forEach((node, index) => {
      const there = this.node.children[index];
      if (there !== node) this.node.insertBefore(node, there ?? null);
    });
  }
}

/** The newest picture of a camera, with an honest word when there is none. */
class Picture {
  constructor(card) {
    this.card = card;
    this.img = el("img", { alt: "" });
    this.hint = el("div", { class: "hint" });
    this.liveText = el("span");
    this.live = el("button", { class: "live", type: "button", onclick: () => card.moreInfo(this.entity) },
      icon("mdi:volume-high"), this.liveText);
    this.node = el("div", { class: "picture" }, this.img, this.hint, this.live);
    this.taken = 0;
  }

  show(entity) {
    this.liveText.textContent = this.card.labels.live;
    if (entity === this.entity) return;
    this.stop();
    this.entity = entity;
    this.taken = 0;
    this.img.removeAttribute("src");
    this.node.hidden = !entity;
    if (entity) this.load();
  }

  async load() {
    clearTimeout(this.timer);
    const entity = this.entity;
    const request = (this.request = new AbortController());
    const url = this.card.hass?.states[entity]?.attributes.entity_picture;
    const timeout = setTimeout(() => request.abort(), PICTURE_TIMEOUT_MS);
    try {
      if (url && !document.hidden) {
        const response = await fetch(this.card.hass.hassUrl(url), { cache: "no-store", signal: request.signal });
        if (!response.ok) throw new Error(String(response.status));
        const blob = await response.blob();
        if (request !== this.request) return;
        if (this.url) URL.revokeObjectURL(this.url);
        this.url = URL.createObjectURL(blob);
        this.img.src = this.url;
        await this.img.decode();
        this.taken = Date.now();
      }
    } catch (_) {
      // The hint says how old the picture is; the next attempt follows.
    } finally {
      clearTimeout(timeout);
    }
    if (request !== this.request) return;
    this.age();
    this.timer = setTimeout(() => this.load(), PICTURE_PAUSE_MS);
  }

  /** Say it when the picture is missing or old. */
  age() {
    const labels = this.card.labels;
    const age = Date.now() - this.taken;
    const old = age > PICTURE_OLD_MS;
    this.node.classList.toggle("old", old);
    this.started ??= Date.now();
    let hint = "";
    if (old && this.taken) hint = labels.old_picture.replace("{seconds}", Math.round(age / 1000));
    else if (old) hint = Date.now() - this.started > PICTURE_OLD_MS || !this.available() ? labels.no_picture : labels.loading;
    if (this.hint.textContent !== hint) this.hint.textContent = hint;
  }

  available() {
    const state = this.card.hass?.states[this.entity];
    return Boolean(state) && state.state !== "unavailable";
  }

  stop() {
    clearTimeout(this.timer);
    this.request?.abort();
    this.request = this.started = undefined;
    if (this.url) URL.revokeObjectURL(this.url);
    this.url = undefined;
  }
}

/** The samples at TALK_RATE. Each new one is the average of the time it covers, which also dampens what is too high for it. */
const resample = (samples, rate) => {
  if (rate === TALK_RATE) return samples;
  const step = rate / TALK_RATE;
  return Float32Array.from({ length: Math.floor(samples.length / step) }, (_, index) => {
    const from = index * step;
    const to = Math.min(from + step, samples.length);
    let sum = 0;
    for (let at = Math.floor(from); at < to; at += 1) sum += samples[at] * (Math.min(to, at + 1) - Math.max(from, at));
    return sum / step;
  });
};

/** The recording as a WAV file, 16 bit mono: every speaker can play that. */
const wavFile = (chunks, rate) => {
  const recorded = new Float32Array(chunks.reduce((sum, chunk) => sum + chunk.length, 0));
  let filled = 0;
  for (const chunk of chunks) {
    recorded.set(chunk, filled);
    filled += chunk.length;
  }
  const samples = resample(recorded, rate);
  const { length } = samples;
  const view = new DataView(new ArrayBuffer(44 + length * 2));
  const word = (offset, letters) => [...letters].forEach((letter, index) => view.setUint8(offset + index, letter.charCodeAt(0)));
  word(0, "RIFF");
  view.setUint32(4, 36 + length * 2, true);
  word(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, TALK_RATE, true);
  view.setUint32(28, TALK_RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  word(36, "data");
  view.setUint32(40, length * 2, true);
  samples.forEach((sample, index) => view.setInt16(44 + index * 2, Math.max(-1, Math.min(1, sample)) * 32767, true));
  return new Blob([view], { type: "audio/wav" });
};

/** Records one sentence. The microphone is on only between start and stop. */
class Recorder {
  /** Call it from the tap itself; `full` is told once TALK_SECONDS are recorded. */
  async start(full) {
    this.chunks = [];
    this.samples = 0;
    try {
      // Before any waiting: later a browser may no longer count it as wanted, and leave it suspended.
      // At its own rate: Firefox refuses a microphone that runs at another one.
      const context = (this.context = new AudioContext());
      // Where the browser holds it back, this promise waits instead of failing.
      context.resume().catch(() => {});
      // Missing without https; the caller explains it.
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
      await context.audioWorklet.addModule(new URL("recorder.js", import.meta.url));
      const tap = new AudioWorkletNode(context, "checkbaby-recorder", { numberOfOutputs: 0 });
      tap.port.onmessage = (event) => this.take(event.data, full);
      context.createMediaStreamSource(this.stream).connect(tap);
      if (context.state !== "running") {
        await Promise.race([context.resume(), new Promise((resolve) => setTimeout(resolve, CONTEXT_WAIT_MS))]);
      }
      // Without a running clock nothing would ever be recorded.
      if (context.state !== "running") throw new Error(context.state);
    } catch (error) {
      this.stop();
      throw error;
    }
  }

  /** Counted in samples: in a tab in the background the clock of the page stands still, the microphone does not. */
  take(chunk, full) {
    const most = TALK_SECONDS * (this.context?.sampleRate ?? 0);
    if (this.samples >= most) return;
    this.chunks.push(chunk);
    this.samples += chunk.length;
    if (this.samples >= most) full();
  }

  stop() {
    for (const track of this.stream?.getTracks() ?? []) track.stop();
    const rate = this.context?.sampleRate;
    this.context?.close();
    this.stream = this.context = undefined;
    return this.chunks.length ? wavFile(this.chunks, rate) : null;
  }
}

/** Talk to the child: one tap to speak, one to send. It is sent by itself after TALK_SECONDS. */
class Talk {
  constructor(card) {
    this.card = card;
    this.node = el("div", { class: "part talk" });
    this.node.hidden = true;
  }

  show(view, offline) {
    this.view = view;
    this.node.hidden = offline || !view.talk;
    if (this.node.hidden) this.cancel();
    else if (!this.node.hasChildNodes()) this.idle();
  }

  idle(message = "") {
    const { labels } = this.card;
    this.node.replaceChildren(
      el("button", { class: "small", type: "button", onclick: () => this.start() }, icon("mdi:microphone"), labels.talk),
      el("p", { role: "status" }, message));
  }

  async start() {
    const { labels } = this.card;
    const recorder = (this.recorder = new Recorder());
    this.node.replaceChildren(el("p", { role: "status" }, labels.loading));
    try {
      await recorder.start(() => this.recorder === recorder && this.send());
    } catch (error) {
      // Without https the browser has no microphone to ask for.
      const denied = !navigator.mediaDevices || ["NotAllowedError", "SecurityError"].includes(error.name);
      if (this.recorder === recorder) this.idle(denied ? labels.talk_no_microphone : labels.failed);
      return;
    }
    // Closed or cut off while the browser was still asking for permission.
    if (this.recorder !== recorder) {
      recorder.stop();
      return;
    }
    const started = Date.now();
    const text = el("p", { role: "status" });
    const tell = () => {
      const left = TALK_SECONDS - Math.round((Date.now() - started) / 1_000);
      if (left > 0) text.textContent = labels.talk_recording.replace("{seconds}", left);
      else this.send();
    };
    tell();
    this.timer = setInterval(tell, 1_000);
    this.node.replaceChildren(text, el("div", { class: "buttons" },
      el("button", { class: "small", type: "button", onclick: () => this.send() }, icon("mdi:send"), labels.talk_send),
      el("button", { class: "small plain", type: "button", onclick: () => this.cancel() }, labels.talk_cancel)));
  }

  /** End the recording; nothing leaves the browser unless it is sent. */
  end() {
    clearInterval(this.timer);
    const sound = this.recorder?.stop() ?? null;
    this.recorder = undefined;
    return sound;
  }

  cancel() {
    if (!this.recorder) return;
    this.end();
    this.idle();
  }

  async send() {
    const { hass, labels } = this.card;
    const body = this.end();
    this.node.replaceChildren(el("p", { role: "status" }, labels.talk_sending));
    let sent = false;
    try {
      sent = body !== null && (await hass.fetchWithAuth(`/api/checkbaby/talk/${this.view.entry_id}`, { method: "POST", body })).ok;
    } catch (_) {
      // Said below.
    }
    this.idle(sent ? labels.talk_sent : labels.talk_failed);
  }
}

const WEEKDAY_ROOM_PX = 14;

/** The last two weeks: one bar per night, asked for when somebody opens it. */
class Nights {
  constructor(card) {
    this.card = card;
    this.title = el("summary");
    this.body = el("div", { class: "nights" });
    this.node = el("details", { ontoggle: () => this.node.open && this.load() }, this.title, this.body);
    this.node.hidden = true;
  }

  show(view, offline) {
    this.view = view;
    // A child that is not running has no nights; its view names no entity but the state.
    this.node.hidden = !this.card.withSettings || offline || !("seen" in view.entities);
    this.title.textContent = this.card.labels.nights;
  }

  async load() {
    const { hass, labels } = this.card;
    const language = hass.language ?? "en";
    try {
      const { nights, summary } = await hass.callWS({ type: "checkbaby/nights", entry_id: this.view.entry_id, language });
      const chosen = el("p", { role: "status" });
      this.body.replaceChildren(...summary.map((sentence) => el("p", {}, sentence)),
        ...(nights.length ? [this.chart(nights, language, chosen), chosen] : []),
        el("div", { class: "buttons" }, this.link(labels.nights_report, "report.html"), this.link(labels.nights_csv, "nights.csv")));
    } catch (_) {
      this.body.replaceChildren(el("p", { class: "error", role: "alert" }, labels.failed));
    }
  }

  chart(nights, language, chosen) {
    // The date is a day, not a moment: read and shown in the same zone.
    const day = (night, style) => new Date(`${night.evening}T00:00Z`).toLocaleDateString(language, { ...style, timeZone: "UTC" });
    const hours = Math.max(10, ...nights.map((night) => night.slept_s / 3600));
    const height = (value) => `calc((100% - ${WEEKDAY_ROOM_PX + 4}px) * ${value / hours})`;
    const bars = nights.map((night) => {
      const bar = el("span", { class: night.slept_s === null ? "bar gap" : "bar" });
      if (night.slept_s !== null) bar.style.height = height(night.slept_s / 3600);
      const label = `${day(night, { weekday: "long", day: "numeric", month: "long" })}: ${night.text}`;
      return el("button", {
        class: "night", type: "button", title: label, "aria-label": label, "aria-pressed": "false",
        onclick: (event) => choose(event.currentTarget, label),
      }, bar, el("span", { "aria-hidden": "true" }, day(night, { weekday: "narrow" })));
    });
    const choose = (button, label) => {
      for (const other of bars) other.setAttribute("aria-pressed", String(other === button));
      chosen.textContent = label;
    };
    const lines = [5, 10].map((value) => {
      const line = el("div", { class: "line", "aria-hidden": "true" }, `${value} h`);
      line.style.bottom = `calc(${WEEKDAY_ROOM_PX}px + ${height(value)})`;
      return line;
    });
    const newest = bars.at(-1);
    choose(newest, newest.getAttribute("aria-label"));
    return el("div", { class: "chart", role: "group", "aria-label": this.card.labels.nights_chart }, ...lines, ...bars);
  }

  /** The address is signed for a short time, so that it also opens outside of this page. */
  link(label, name) {
    return el("button", {
      class: "small", type: "button",
      onclick: async (event) => {
        const { hass } = this.card;
        const button = event.currentTarget;
        // Opened before waiting: afterwards the browser would take it for an advertisement.
        const page = name.endsWith(".html") ? window.open("", "_blank") : null;
        button.disabled = true;
        this.error?.remove();
        try {
          const path = `/api/checkbaby/nights/${this.view.entry_id}/${name}?language=${encodeURIComponent(hass.language ?? "en")}`;
          const signed = await hass.callWS({ type: "auth/sign_path", path });
          const url = hass.hassUrl(signed.path);
          if (page) page.location.replace(url);
          // In this tab: a new one would be blocked here, and the browser only saves the file.
          else el("a", { href: url, download: name }).click();
        } catch (_) {
          page?.close();
          this.error?.remove();
          this.error = el("p", { class: "error", role: "alert" }, this.card.labels.failed);
          this.body.append(this.error);
        } finally {
          button.disabled = false;
        }
      },
    }, label);
  }
}

/** One child. The sentence and the picture stay in place; the rest is drawn anew. */
class Child {
  constructor(card) {
    this.card = card;
    this.picture = new Picture(card);
    this.name = el("div", { class: "name" });
    this.icon = icon(ICONS.wait);
    this.headline = el("h2", { class: "headline" });
    this.detail = el("p", { class: "detail" });
    this.status = el("div", { class: "status" }, this.icon, el("div", { role: "status" }, this.headline, this.detail));
    this.actions = new Parts(el("div", { class: "actions" }));
    this.rest = new Parts(el("div"));
    this.talk = new Talk(card);
    this.nights = new Nights(card);
    this.settings = el("details");
    this.settings.hidden = true;
    this.settingParts = new Parts(this.settings);
    this.noteText = el("p", { class: "note" });
    this.node = el("section", { class: "child" }, this.name, this.picture.node, this.status, this.actions.node, this.talk.node, this.rest.node,
      this.nights.node, this.settings, el("div", { class: "part" }, this.noteText));
  }

  update(view, { offline, many }) {
    const labels = this.card.labels;
    this.view = view;
    const tone = offline ? "warning" : view.tone;
    const answer = view.answer && !offline;
    // What did not work belongs to the alert it was said about.
    if (tone !== this.node.dataset.tone || (this.answer && !answer)) this.error?.remove();
    this.answer = answer;
    this.node.dataset.tone = tone;
    this.status.style.setProperty("--tone", `var(--cb-${tone})`);
    this.icon.setAttribute("icon", offline ? "mdi:lan-disconnect" : ICONS[tone]);
    this.name.textContent = view.name;
    this.name.hidden = !many;
    this.say(this.headline, offline ? labels.offline : view.headline);
    this.say(this.detail, offline ? labels.offline_detail : view.detail);
    // Without news nobody knows whether this is still the right bed, or whether privacy mode is on by now.
    this.picture.show(this.card.withCamera && !offline ? view.camera : null);
    this.actions.show(answer ? this.answers(view) : []);
    this.rest.show(offline ? [] : this.parts(view));
    this.say(this.noteText, view.note);
    this.talk.show(view, offline);
    this.nights.show(view, offline);
    this.drawSettings(view, offline);
  }

  /** Set a text only when it changed, so that a screen reader reads it once. */
  say(node, value) {
    if (node.textContent !== value) node.textContent = value;
  }

  answers(view) {
    const { labels } = this.card;
    const { seen, quiet } = view.entities;
    const button = (role) => [role, labels[role], () =>
      el("button", { class: role, type: "button", onclick: (event) => this.press(event, role) }, labels[role])];
    // An entity that is switched off in Home Assistant is missing here.
    const parts = [seen ? button("seen") : ["seen_off", labels.seen_off, () => el("p", {}, labels.seen_off)]];
    if (view.can_wait && quiet) parts.push(button("quiet"));
    return parts;
  }

  parts(view) {
    const { labels } = this.card;
    const parts = [];
    if (view.test) {
      parts.push(["test", view.test, () => el("div", { class: "part" }, el("h3", {}, view.test.title), ...view.test.steps.map((step) =>
        el("div", { class: step.done ? "step done" : "step" },
          icon(step.done ? "mdi:check-circle" : "mdi:circle-outline"), el("span", {}, step.text))))]);
    }
    if (view.faults.length) {
      parts.push(["faults", [view.faults, labels], () => el("div", { class: "part" }, el("h3", {}, labels.faults), ...view.faults.map((fault) =>
        el("div", { class: "item" }, el("b", {}, fault.name), fault.fix)))]);
    }
    if (view.todo.length) {
      parts.push(["todo", [view.todo, view.entities, labels], () => el("div", { class: "part" }, ...view.todo.map((todo) => this.todo(todo)))]);
    }
    // The way out of "nothing is monitored" comes first; otherwise the switch is out of the way.
    const power = view.privacy ? "privacy" : "monitoring";
    if (view.entities[power]) parts[view.monitoring && !view.privacy ? "push" : "unshift"](this.toggle(power));
    if (view.facts.length) {
      parts.push(["facts", view.facts, () => el("div", { class: "part facts" }, ...view.facts.map((fact) =>
        el("div", { class: "fact" }, icon(FACT_ICONS[fact.key]), el("div", {}, el("span", {}, fact.label), fact.value))))]);
    }
    return parts;
  }

  todo(todo) {
    const { labels, hass } = this.card;
    const { entities } = this.view;
    const actions = {
      function_test: entities.function_test && [labels.start, (event) => this.press(event, "function_test")],
      auto_arm: entities.auto_arm && [labels.open, () => this.card.moreInfo(entities.auto_arm)],
      // Only an administrator can open the integration.
      phone: hass.user?.is_admin ? [labels.open, () => this.card.navigate("/config/integrations/integration/checkbaby")] : null,
    };
    const action = actions[todo.key];
    return el("div", { class: "item todo" }, el("div", {}, el("b", {}, todo.title), todo.text),
      action ? el("button", { class: "small", type: "button", onclick: action[1] }, action[0]) : null);
  }

  toggle(role) {
    const { labels } = this.card;
    const entity = this.view.entities[role];
    const on = this.view[role] === true;
    return [role, [entity, on, labels], () => el("button", {
      class: "row", type: "button", role: "switch", "aria-checked": String(on),
      onclick: (event) => this.call(event, "switch", on ? "turn_off" : "turn_on", entity),
    }, labels[role], el("span", { class: "switch" }, el("span", { class: "value" }, on ? labels.on : labels.off), el("span", { class: "knob" })))];
  }

  /** The few settings a family changes now and then, and the way to all the others. */
  drawSettings(view, offline) {
    const { labels, hass, withSettings } = this.card;
    this.settings.hidden = !withSettings || offline || !view.settings.length;
    if (this.settings.hidden) return;
    const row = (state) => {
      const full = state.attributes.friendly_name ?? state.entity_id;
      const label = full.startsWith(`${view.name} `) ? full.slice(view.name.length + 1) : full;
      return el("button", { class: "row", type: "button", onclick: () => this.card.moreInfo(state.entity_id) },
        label, el("span", { class: "value" }, hass.formatEntityState?.(state) ?? state.state));
    };
    const rows = view.settings.map((id) => hass.states[id]).filter(Boolean)
      .map((state) => [state.entity_id, [view.name, labels, state.state, state.attributes], () => row(state)]);
    if (view.entities.privacy && !view.privacy) rows.push(this.toggle("privacy"));
    if (view.device_id && hass.user?.is_admin) {
      rows.push(["expert", [view.device_id, labels], () =>
        el("button", { class: "row", type: "button", onclick: () => this.card.navigate(`/config/devices/device/${view.device_id}`) },
          labels.expert, icon("mdi:chevron-right"))]);
    }
    this.settingParts.show([["summary", labels.settings, () => el("summary", {}, labels.settings)], ...rows]);
  }

  press(event, role) {
    return this.call(event, "button", "press", this.view.entities[role]);
  }

  async call(event, domain, service, entity) {
    const button = event.currentTarget;
    button.disabled = true;
    this.error?.remove();
    try {
      await this.card.hass.callService(domain, service, { entity_id: entity });
    } catch (_) {
      this.error?.remove();
      this.error = el("p", { class: "error", role: "alert" }, this.card.labels.failed);
      this.actions.node.after(this.error);
    } finally {
      button.disabled = false;
    }
  }

  stop() {
    this.picture.stop();
    this.talk.cancel();
  }
}

/** What the card and the page share: the live connection and the children. */
class CheckBabyView extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.labels = FALLBACK;
    this.children_ = new Map();
    this.withCamera = true;
    this.withSettings = false;
    this.message = el("div", { class: "child" }, el("p", { class: "detail", style: "padding: 0 16px 10px" }));
    this.list = el("div");
    this.shadowRoot.append(el("style", {}, STYLE), ...this.frame());
  }

  frame() {
    return [this.list];
  }

  set hass(hass) {
    this._hass = hass;
    const moved = this.isConnected && hass.connection !== this.connection;
    if (moved) this.follow();
    if (moved || (this.withSettings && this.views)) this.draw();
  }

  get hass() {
    return this._hass;
  }

  connectedCallback() {
    this.watch = setInterval(() => this.check(), 1_000);
    if (this._hass) this.follow();
    this.draw();
  }

  disconnectedCallback() {
    clearInterval(this.watch);
    this.leave();
    // Whatever happens from now on goes unnoticed, so nothing of this may be shown again.
    this.views = this.heard = this.waiting = undefined;
    for (const child of this.children_.values()) child.stop();
    this.children_.clear();
    this.list.replaceChildren();
  }

  /** Stay with the connection of Home Assistant, through its restarts. */
  follow() {
    this.leave();
    this.waiting ??= Date.now();
    this.connection = this._hass.connection;
    this.connection.addEventListener("ready", this.subscribe);
    this.connection.addEventListener("disconnected", this.lost);
    this.subscribe();
  }

  leave() {
    this.connection?.removeEventListener("ready", this.subscribe);
    this.connection?.removeEventListener("disconnected", this.lost);
    this.unsubscribe();
    this.connection = undefined;
    this.outdated();
  }

  /** What is shown counts for nothing until the next message. */
  outdated() {
    if (this.heard !== undefined) this.heard = -Infinity;
  }

  lost = () => {
    // Home Assistant has forgotten the subscription, and its number may soon belong to somebody else: nothing to end.
    this.subscription = undefined;
    this.unsubscribe();
    this.outdated();
    this.draw();
  };

  /** Ask for the view. The connection must not ask again by itself: right after a restart
   *  CheckBaby is not loaded yet, and the connection would give up for good. */
  subscribe = () => {
    this.unsubscribe();
    this.asked = Date.now();
    // `ready` comes back here.
    if (this.connection.connected === false) return;
    const subscription = this.connection.subscribeMessage((event) => {
      if (this.subscription !== subscription) return;
      this.heard = Date.now();
      this.labels = event.labels;
      this.views = event.children;
      this.draw();
    }, { type: "checkbaby/view", language: this._hass.language ?? "en" }, { resubscribe: false });
    this.subscription = subscription;
    subscription.catch(() => {
      // CheckBaby is not running (yet): ask again.
      if (this.subscription === subscription) this.retry = setTimeout(this.subscribe, RETRY_MS);
    });
  };

  unsubscribe() {
    clearTimeout(this.retry);
    this.subscription?.then((unsubscribe) => unsubscribe()).catch(() => {});
    this.subscription = undefined;
  }

  /** Nothing new for too long, or no connection: what is shown proves nothing. */
  get offline() {
    return this._hass?.connected === false || Date.now() - (this.heard ?? this.waiting ?? Infinity) > STALE_MS;
  }

  check() {
    if (this.connection && Date.now() - Math.max(this.asked, this.heard ?? 0) > STALE_MS) this.subscribe();
    if (this.offline !== this.wasOffline) this.draw();
    for (const child of this.children_.values()) if (child.picture.entity) child.picture.age();
  }

  shown() {
    return this.views ?? [];
  }

  draw() {
    if (!this.isConnected) return;
    this.wasOffline = this.offline;
    const views = this.shown();
    const seen = new Set(views.map((view) => view.entry_id));
    for (const [id, child] of this.children_) {
      if (!seen.has(id)) {
        child.stop();
        this.children_.delete(id);
      }
    }
    if (!views.length) {
      const { offline, silent, none, loading } = this.labels;
      const gone = this._hass?.connected === false || this.views ? offline : silent;
      this.message.firstChild.textContent = this.offline ? gone : (this.views ? none : loading);
      this.list.replaceChildren(this.message);
      return;
    }
    const nodes = views.map((view) => {
      if (!this.children_.has(view.entry_id)) this.children_.set(view.entry_id, new Child(this));
      const child = this.children_.get(view.entry_id);
      child.update(view, { offline: this.offline, many: views.length > 1 });
      return child.node;
    });
    // Moving a node would interrupt the picture and the focus: only when the list changed.
    if (nodes.length !== this.list.children.length || nodes.some((node, index) => node !== this.list.children[index])) {
      this.list.replaceChildren(...nodes);
    }
  }

  moreInfo(entityId) {
    this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
  }

  navigate(path) {
    history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }
}

class CheckBabyCard extends CheckBabyView {
  setConfig(config) {
    this.config = config;
    this.withCamera = config.camera !== false;
    this.withSettings = config.settings === true;
    this.draw();
  }

  shown() {
    const child = this.config?.child;
    return super.shown().filter((view) => !child || view.entry_id === child);
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  static getStubConfig() {
    return {};
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "child", selector: { config_entry: { integration: "checkbaby" } } },
        { name: "camera", default: true, selector: { boolean: {} } },
        { name: "settings", selector: { boolean: {} } },
      ],
    };
  }
}

class CheckBabyPanel extends CheckBabyView {
  frame() {
    this.withSettings = true;
    this.menu = el("button", {
      class: "menu", type: "button", "aria-label": "Menu",
      onclick: () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })),
    }, icon("mdi:menu"));
    const style = el("style", {}, `
      :host { min-height: 100vh; background: var(--primary-background-color); }
      header { display: flex; align-items: center; gap: 8px; height: var(--header-height, 56px); padding: 0 12px;
        position: sticky; top: 0; z-index: 2; background: var(--app-header-background-color, var(--primary-color));
        color: var(--app-header-text-color, var(--text-primary-color)); font-size: 1.25rem; }
      .menu { width: 48px; height: 48px; border: 0; background: none; color: inherit; cursor: pointer; }
      main { max-width: 640px; margin: 0 auto; padding: 12px 12px 32px; }
    `);
    return [style, el("header", {}, this.menu, el("span", {}, "CheckBaby")), el("main", {}, this.list)];
  }

  set narrow(narrow) {
    this._narrow = narrow;
    this.drawMenu();
  }

  get hass() {
    return super.hass;
  }

  set hass(hass) {
    super.hass = hass;
    this.drawMenu();
  }

  /** Whoever hides the sidebar for good has no other way to it. */
  drawMenu() {
    this.menu.hidden = this._narrow === false && this.hass?.dockedSidebar !== "always_hidden";
  }
}

if (!customElements.get("checkbaby-card")) {
  customElements.define("checkbaby-card", CheckBabyCard);
  customElements.define("checkbaby-panel", CheckBabyPanel);
  window.customCards = window.customCards ?? [];
  window.customCards.push({
    type: "checkbaby-card",
    name: "CheckBaby",
    description: "How is the child? One sentence, the picture and a big “Seen” button.",
    preview: false,
    documentationURL: "https://github.com/Puma7/HACheckBaby",
  });
}
