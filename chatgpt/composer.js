// Executed in a private WebKit world. Only continue the conversation started by this view.
((question, turn = 0) => {
    const path = location.pathname;
    if (location.origin !== "https://chatgpt.com" ||
        (path !== "/" && !(turn && /^\/c\/[\w-]+$/.test(path))))
        return "other";
    if (turn && turn !== globalThis.launcherTurn) {
        if (!globalThis.sentByLauncher || !globalThis.noctaliaReply ||
            (globalThis.launcherPath !== path && globalThis.launcherPath !== "/")) return "other";
        if (document.querySelector('[data-testid="stop-button"], button[aria-label="Stop streaming"]') ||
            globalThis.noctaliaReply.streaming()) return "busy";
        globalThis.noctaliaReply.next();
        document.querySelectorAll("[data-noctalia-verified-until]").forEach(
            picker => delete picker.dataset.noctaliaVerifiedUntil);
        globalThis.launcherTurn = turn;
        globalThis.sentByLauncher = null;
    }
    if (globalThis.sentByLauncher) return globalThis.sentByLauncher;
    const visible = e => e.getClientRects().length && getComputedStyle(e).visibility !== "hidden";
    const editor = [...document.querySelectorAll(
        "#prompt-textarea, #mobile-composer-prompt, [contenteditable=true][role=textbox]"
    )].find(visible);
    if (!editor) return "loading";
    const form = editor.closest("form") || editor.closest('[data-testid*="composer"]') || editor.parentElement;
    const label = e => [e.innerText, e.title, e.ariaLabel, e.getAttribute("aria-valuetext")]
        .filter(Boolean).join(" ").replace(/[‐‑‒–—]/g, "-").trim();
    const controls = [...new Set([
        ...form.querySelectorAll('button, [role=slider], [aria-checked=true], [aria-selected=true]'),
        ...document.querySelectorAll('header button, [data-testid*="model-switcher"], [data-testid*="model-picker"]')
    ])].filter(e => visible(e) && !e.closest('[role=menu], [role=listbox], [role=dialog]'));
    const labels = controls.map(label).filter(Boolean);
    const model = labels.some(t => /\bGPT[- ]?6\.2(?:\s+Sol\b|(?=\s*(?:$|[·,]|Instant\b)))/i.test(t));
    const instant = labels.some(t => /\bInstant\b/i.test(t));
    const conflicting = labels.some(t =>
        /\b(Astra|Work|Thinking|Medium|High|Heavy|Light|Pro|Auto|Default|Ultra)\b/i.test(t)
        && /GPT|reasoning|thinking|model|instant|^(?:medium|high|light|auto|default|work)$/i.test(t));
    const guest = [...document.querySelectorAll('button, a[href*="/auth/login"]')].some(e =>
        /log in|sign in/i.test(e.textContent) && visible(e) && /^(log in|sign in)$/i.test(e.innerText.trim()));
    if ([...document.querySelectorAll('[role=dialog][aria-modal=true]')].some(visible))
        return "dialog";

    // The compact composer says only "Instant". Its associated menu shows the
    // active model and level together, even when the checked option is Default.
    const picker = [...form.querySelectorAll('button[aria-label="Select ChatGPT model"]')].find(visible);
    if (guest) {
        if (model || conflicting || instant || picker) return "choose";
    } else if (picker && !model) {
        const now = performance.now();
        const expanded = picker.getAttribute("aria-expanded");
        if (expanded === "true") {
            const menu = document.getElementById(picker.getAttribute("aria-controls") || "");
            const summary = menu?.querySelector('[role=menuitem][aria-label="Select model"]');
            if (!summary || !visible(summary)) return "checking";
            const selected = summary.innerText.trim().replace(/[‐‑‒–—]/g, "-").replace(/\s+/g, " ");
            const matches = /^(?:GPT[- ]?)?6\.2 Sol Instant$/i.test(selected);
            menu.dispatchEvent(new KeyboardEvent("keydown", {
                key: "Escape", code: "Escape", bubbles: true, cancelable: true
            }));
            if (!matches) return "wrong-model";
            picker.dataset.noctaliaVerifiedUntil = String(now + 3000);
            return "checking";
        }
        if (expanded !== "false") return "checking";
        if (picker.innerText.trim() !== "Instant" || conflicting) return "choose";
        if (!(Number(picker.dataset.noctaliaVerifiedUntil) > now)) {
            // A click during hydration can be ignored. Retry the picker only.
            if (!(Number(picker.dataset.noctaliaOpenAfter) > now)) {
                picker.dataset.noctaliaOpenAfter = String(now + 175);
                picker.click();
            }
            return "checking";
        }
    } else if (!model || !instant || conflicting) {
        return "choose";
    }

    // The preflight call cannot edit the composer or click Send.
    if (question === null) return "ready";
    const draft = () => (editor.isContentEditable ? editor.innerText : editor.value || "").trim();
    if (draft() && draft() !== question) return "draft";
    if (!draft()) {
        editor.focus();
        if (editor.isContentEditable) {
            document.execCommand("insertText", false, question);
        } else if (editor instanceof HTMLTextAreaElement) {
            Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(editor, question);
            editor.dispatchEvent(new Event("input", {bubbles: true}));
        } else return "draft";
        return "filled";
    }
    const send = [...form.querySelectorAll(
        'button[data-testid="send-button"], button[aria-label="Send message"], button[aria-label="Send prompt"], button[aria-label="Send"]'
    )].find(e => visible(e) && !e.disabled && e.getAttribute("aria-disabled") !== "true");
    if (!send || draft() !== question) return "filled";
    globalThis.sentByLauncher = guest ? "guest" : "sol";
    globalThis.launcherQuestion = question;
    send.click();
    if (turn) globalThis.noctaliaReply.sent();
    return globalThis.sentByLauncher;
})
