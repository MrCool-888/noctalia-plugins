// Run in the isolated WebKit world. Keep the site's live nodes and return
// only whether the masked answer is ready to display.
(() => {
    if (location.origin !== "https://chatgpt.com") return false;
    if (globalThis.noctaliaReply) return globalThis.noctaliaReply();

    const root = document.documentElement;
    if (getComputedStyle(root).getPropertyValue("--noctalia-mask").trim() !== "ready")
        return false;
    let current = null, top = 0;
    function remember() {
        if (this === current && current.isConnected) top = current.scrollTop;
    }
    function present() {
        // The signed-in site creates data-response-body only when done.
        // During generation, restrict the match to the final assistant turn.
        const answer = document.querySelector("main [data-chatgpt-assistant-response] [data-response-body]")
            || document.querySelector("main [data-turn-response][data-local-conversation-final-assistant] " +
                "[data-chatgpt-assistant-response] [data-dil-response]")
            || document.querySelector('[data-message-role="assistant"], [data-message-author-role="assistant"], ' +
                'li:has(> [data-assistant-message-actions])');
        if (!answer || !answer.hasChildNodes()) return false;
        if (answer !== current) {
            if (current) {
                current.removeEventListener("scroll", remember);
                current.removeAttribute("data-noctalia-answer");
            }
            current = answer;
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
    // The site can replace the streaming subtree with the finished reply.
    // Reattach the mask without opening another window or resetting the reader.
    new MutationObserver(() => {
        if (!current.isConnected || current.hasAttribute("data-dil-response")) present();
    }).observe(root, {childList: true, subtree: true, attributes: true, attributeFilter: ["data-response-body"]});
    return true;
})()
