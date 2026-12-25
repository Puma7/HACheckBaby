// Picks the language, unlocks the button after the tick and shows the version.

const TEXT = {
  en: {
    title: "CheckBaby radar installer",
    connect: "Connect the kit and install",
    unsupported: "This browser cannot reach USB devices. Open this page in Chrome or Edge on a computer.",
    missing: "The firmware could not be loaded. Reload the page or try again later.",
  },
  de: {
    title: "CheckBaby-Radar installieren",
    connect: "Gerät verbinden und installieren",
    unsupported: "Dieser Browser kommt nicht an USB-Geräte heran. Öffne diese Seite in Chrome oder Edge auf einem Computer.",
    missing: "Die Firmware ließ sich nicht laden. Lade die Seite neu oder versuch es später noch einmal.",
  },
};
// What the firmware calls itself (esphome.project.name). It is recognised by this name when
// the kit is connected again, and then updated without erasing the Wi-Fi and the key.
const FIRMWARE = "checkbaby.mr60bha2";
const MANIFEST = "firmware/manifest.json";

function choose(language) {
  document.documentElement.lang = language;
  document.documentElement.dataset.lang = language;
  document.title = TEXT[language].title;
  for (const button of document.querySelectorAll("nav button")) {
    button.setAttribute("aria-pressed", String(button.dataset.lang === language));
  }
}

function paragraph(text) {
  const element = document.createElement("p");
  element.textContent = text;
  return element;
}

/** The installer's own element looks for a button in its slot; it stays locked until the tick. */
function installButton(page, text) {
  const button = document.createElement("button");
  button.slot = "activate";
  button.textContent = text.connect;
  button.disabled = true;
  const tick = page.querySelector(".consent input");
  tick.checked = false;
  tick.addEventListener("change", () => {
    button.disabled = !tick.checked;
  });
  const installer = document.createElement("esp-web-install-button");
  installer.setAttribute("manifest", MANIFEST);
  installer.overrides = { checkSameFirmware: (_, device) => device.firmware === FIRMWARE };
  installer.append(button);
  // A click on a locked button still reaches the element around it.
  installer.addEventListener("click", (event) => button.disabled && event.stopImmediatePropagation(), true);
  return installer;
}

async function version() {
  try {
    const response = await fetch(MANIFEST, { cache: "no-cache" });
    return response.ok ? (await response.json()).version : undefined;
  } catch {
    return undefined;
  }
}

for (const button of document.querySelectorAll("nav button")) {
  button.addEventListener("click", () => choose(button.dataset.lang));
}
for (const link of document.querySelectorAll('a[href^="#"]')) {
  link.addEventListener("click", () => {
    document.querySelector(link.hash).open = true;
  });
}
choose(navigator.language.toLowerCase().startsWith("de") ? "de" : "en");

const found = await version();
for (const page of document.querySelectorAll("main")) {
  const text = TEXT[page.lang];
  const place = page.querySelector(".install");
  if (!("serial" in navigator)) {
    place.append(paragraph(text.unsupported));
  } else if (!found) {
    place.append(paragraph(text.missing));
  } else {
    place.append(installButton(page, text));
    page.querySelector(".version").textContent = found;
  }
}
