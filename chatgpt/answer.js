// Keep a single scroll surface while the site replaces streaming responses.
(() => {
    const site = globalThis.webAssistant;
    if (site ? !site.onChatPage() : location.origin !== "https://chatgpt.com") return false;
    if (globalThis.noctaliaReply) return globalThis.noctaliaReply();

    const root = document.documentElement;
    if (getComputedStyle(root).getPropertyValue("--noctalia-mask").trim() !== "ready")
        return false;
    const thread = document.createElement("div");
    thread.setAttribute("data-noctalia-answer", "");
    thread.setAttribute("role", "log");
    let current = null, reply = null;
    let previous = 0;
    function candidates() {
        if (site) return site.answers();
        const signed = [...document.querySelectorAll("main [data-chatgpt-assistant-response]")]
            .map(turn => turn.querySelector("[data-response-body]") ||
                (turn.closest("[data-turn-response][data-local-conversation-final-assistant]") &&
                 turn.querySelector("[data-dil-response]"))).filter(Boolean);
        return signed.length ? signed : [...document.querySelectorAll(
            '[data-message-role="assistant"], [data-message-author-role="assistant"], ' +
            'li:has(> [data-assistant-message-actions])')];
    }
    // Copy readable markup only. Never duplicate site handlers, forms, IDs,
    // model controls or selectors used to find the next response.
    const tags = new Set("a b blockquote br code dd del div dl dt em h1 h2 h3 h4 h5 h6 hr i kbd li ol p pre s small span strong sub sup table tbody td th thead tr u ul".split(" "));
    function copy(source, target) {
        for (const node of source.childNodes) {
            if (node.nodeType === Node.TEXT_NODE) {
                target.append(node.data);
                continue;
            }
            if (node.nodeType !== Node.ELEMENT_NODE ||
                node.matches('script, style, template, svg, form, input, [hidden], [aria-hidden=true], [data-assistant-message-actions]')) continue;
            if (node.localName === "img") {
                target.append(node.alt || "");
                continue;
            }
            const link = node.matches("a[href]") && /^https?:$/.test(node.protocol);
            const tag = tags.has(node.localName) && (node.localName !== "a" || link)
                ? node.localName : "span";
            const child = document.createElement(tag);
            if (link) child.href = node.href;
            if (tag === "ol") child.start = node.start;
            copy(node, child);
            target.append(child);
        }
    }
    function appendQuestion() {
        const question = document.createElement("div");
        question.className = "noctalia-question";
        question.textContent = globalThis.launcherQuestion || "";
        reply = document.createElement("div");
        reply.className = "noctalia-reply";
        thread.append(question, reply);
        thread.scrollTop = question.offsetTop - 14;
    }
    function present() {
        const answer = candidates()[previous];
        if (!answer || !answer.hasChildNodes()) return false;
        const fresh = !current;
        if (!reply) appendQuestion();
        current = answer;
        site?.rememberChat();
        globalThis.launcherPath = location.pathname;
        const contents = document.createDocumentFragment();
        copy(answer, contents);
        reply.replaceChildren(contents);
        if (!thread.isConnected) document.body.append(thread);
        root.removeAttribute("data-noctalia-composing");
        root.setAttribute("data-noctalia-present", "");
        if (fresh) thread.scrollTop = reply.previousElementSibling.offsetTop - 14;
        return getComputedStyle(document.body).visibility === "hidden"
            && getComputedStyle(thread).visibility === "visible"
            && getComputedStyle(root).opacity === "1";
    }
    if (!present()) return false;
    globalThis.noctaliaReply = present;
    // Only expose the rendered assistant turn. next() clears it before a follow-up.
    present.text = () => reply?.isConnected ? reply.innerText : "";
    present.sent = appendQuestion;
    present.streaming = () => site ? site.busy() : current?.hasAttribute("data-dil-response");
    present.next = () => {
        previous = candidates().length;
        current = reply = null;
        root.setAttribute("data-noctalia-composing", "");
    };
    new MutationObserver(changes => {
        if (!current) return;
        const updated = changes.some(change => !thread.contains(change.target) &&
            (current.contains(change.target) || present.streaming()));
        if (!current.isConnected || updated) present();
    }).observe(root, {childList: true, subtree: true, characterData: true,
        attributes: true, attributeFilter: ["data-response-body", "href"]});
    return true;
})()
