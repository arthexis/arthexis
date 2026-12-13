"use strict";
(() => {
    const prompt = document.getElementById("drive-prompt");
    const feedback = document.getElementById("drive-feedback");
    const open = document.getElementById("drive-open");
    function copy() {
        if (!navigator.clipboard || !navigator.clipboard.writeText) {
            return Promise.reject(new Error("Clipboard unavailable"));
        }
        try {
            return navigator.clipboard.writeText(prompt.value);
        } catch (error) {
            return Promise.reject(error);
        }
    }
    function showCopy(result, launch) {
        const suffix = launch ? " If no chat opened, use Open chat. Nothing was submitted." : "";
        result.then(() => {
            feedback.textContent = "Prompt copied. Paste and submit it yourself." + suffix;
        }, () => {
            feedback.textContent = "Clipboard unavailable. Select and copy the prompt manually." + suffix;
        });
    }
    document.getElementById("drive-copy").addEventListener("click", () => showCopy(copy(), false));
    document.getElementById("drive-launch").addEventListener("click", () => {
        const result = copy();
        // Both requests are initiated during the same explicit user gesture.
        open.click();
        showCopy(result, true);
    });
})();
