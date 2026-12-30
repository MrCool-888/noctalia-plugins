// Run in the isolated WebKit world. Keep the site's live nodes and return
// only whether the masked answer is ready to display.
(() => {
    if (location.origin !== "https://chatgpt.com") return false;
    if (globalThis.noctaliaReply) return globalThis.noctaliaReply();

    const root = document.documentElement;
    if (getComputedStyle(root).getPropertyValue("--noctalia-mask").trim() !== "ready")
        return false;
    let current = null, top = 0;
    let previous = 0;
    function candidates() {
        const signed = [...document.querySelectorAll("main [data-chatgpt-assistant-response]")]
            .map(turn => turn.querySelector("[data-response-body]") ||
                (turn.closest("[data-turn-response][data-local-conversation-final-assistant]") &&
                 turn.querySelector("[data-dil-response]"))).filter(Boolean);
        return signed.length ? signed : [...document.querySelectorAll(
            '[data-message-role="assistant"], [data-message-author-role="assistant"], ' +
            'li:has(> [data-assistant-message-actions])')];
    }
    function remember() {
        if (this === current && current.isConnected) top = current.scrollTop;
    }
    function present() {
        // The signed-in site creates data-response-body only when done.
        // During generation, restrict the match to the final assistant turn.
        const answers = candidates();
        const answer = answers[previous];
        if (!answer || !answer.hasChildNodes()) return false;
        if (answer !== current) {
            if (current) {
                current.removeEventListener("scroll", remember);
                current.removeAttribute("data-noctalia-answer");
            }
            current = answer;
            globalThis.launcherPath = location.pathname;
            current.setAttribute("data-noctalia-answer", "");
            root.setAttribute("data-noctalia-present", "");
            current.scrollTop = top;
            current.addEventListener("scroll", remember);
        }
        return getComputedStyle(document.body).visibility === "hidden"
            && getComputedStyle(current).visibility === "visible"
            && getComputedStyle(root).opacity === "1";
    }
    if (!present()) return false;
    globalThis.noctaliaReply = present;
    present.next = () => {
        previous = candidates().length;
        current.removeEventListener("scroll", remember);
        current.removeAttribute("data-noctalia-answer");
        current = null;
        top = 0;
        // Restore the real composer for model verification under the opaque mask.
        root.removeAttribute("data-noctalia-present");
    };
    // The site can replace the streaming subtree with the finished reply.
    // Reattach the mask without opening another window or resetting the reader.
    new MutationObserver(() => {
        if (current && (!current.isConnected || current.hasAttribute("data-dil-response"))) present();
    }).observe(root, {childList: true, subtree: true, attributes: true, attributeFilter: ["data-response-body"]});
    return true;
})()
